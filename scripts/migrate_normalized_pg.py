"""Copy the normalized PostgreSQL deployment into an isolated main-schema.

SOURCE_DATABASE_URL must be supplied through the environment. The source
schema is never changed. Run with --keep only after the application is stopped.
"""

import argparse
import json
import os
import subprocess
import sys
from datetime import date, datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import psycopg
from psycopg import sql

TABLES = (
    ("users", "users"),
    ("sites", "sites"),
    ("tasks", "tasks"),
    ("attempts", "attempts"),
    ("audit_log", "task_audit_logs"),
    ("site_audit_log", "site_audit_logs"),
    ("task_questions", "task_questions"),
    ("attempt_files", "attempt_files"),
    ("archived_sites", "archived_sites"),
    ("constructor_drafts", "constructor_drafts"),
    ("sessions", "sessions"),
)


def scoped_url(url, schema):
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    if "options" in query:
        raise ValueError("SOURCE_DATABASE_URL already contains options")
    query["options"] = "-csearch_path=" + schema
    return urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment)
    )


def convert(value, target_type, nullable, default):
    if value is None:
        if nullable == "YES":
            return None
        if target_type in ("integer", "bigint"):
            return 0
        if target_type == "text":
            if default and default.startswith("'"):
                return default.split("'", 2)[1]
            return ""
        raise ValueError(f"Unsupported NULL in {target_type}")
    if target_type == "text":
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False)
        if isinstance(value, (date, datetime)):
            return value.isoformat()
        return str(value)
    if target_type in ("integer", "bigint"):
        return int(value)
    return value


def migrate(source_url, target_schema, keep):
    if (
        not target_schema.startswith("notamedia_main_")
        or not target_schema.replace("_", "").isalnum()
    ):
        raise ValueError(
            "Target schema must start with notamedia_main_ and contain only letters, digits and underscores"
        )
    with psycopg.connect(source_url, autocommit=True, connect_timeout=10) as admin:
        exists = admin.execute(
            "SELECT 1 FROM information_schema.schemata WHERE schema_name=%s",
            (target_schema,),
        ).fetchone()
        if exists:
            raise ValueError("Target schema already exists")
        admin.execute(
            sql.SQL("CREATE SCHEMA {} ").format(sql.Identifier(target_schema))
        )
        success = False
        try:
            env = os.environ.copy()
            env["DATABASE_URL"] = scoped_url(source_url, target_schema)
            subprocess.run(
                [sys.executable, "-c", "from backend.db import init_db; init_db()"],
                env=env,
                check=True,
                timeout=90,
            )
            with psycopg.connect(source_url, connect_timeout=10) as conn:
                conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
                for target, source in TABLES:
                    source_cols = {
                        r[0]
                        for r in conn.execute(
                            "SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name=%s",
                            (source,),
                        )
                    }
                    columns = conn.execute(
                        "SELECT column_name,data_type,is_nullable,column_default FROM information_schema.columns "
                        "WHERE table_schema=%s AND table_name=%s ORDER BY ordinal_position",
                        (target_schema, target),
                    ).fetchall()
                    if not source_cols or not columns:
                        raise ValueError(
                            f"Missing source or destination table: {source} -> {target}"
                        )
                    mapping = []
                    for column in columns:
                        name = column[0]
                        source_name = (
                            name
                            if name in source_cols
                            else (name.removesuffix("_json"))
                        )
                        if source_name in source_cols:
                            mapping.append((column, source_name))
                        elif column[2] == "NO" and not column[3]:
                            raise ValueError(
                                f"Cannot map required column {target}.{name}"
                            )
                    names = [entry[0][0] for entry in mapping]
                    old_names = [entry[1] for entry in mapping]
                    select = sql.SQL("SELECT {} FROM public.{}").format(
                        sql.SQL(",").join(map(sql.Identifier, old_names)),
                        sql.Identifier(source),
                    )
                    rows = conn.execute(select).fetchall()
                    insert = sql.SQL("INSERT INTO {}.{} ({}) VALUES ({})").format(
                        sql.Identifier(target_schema),
                        sql.Identifier(target),
                        sql.SQL(",").join(map(sql.Identifier, names)),
                        sql.SQL(",").join(sql.Placeholder() for _ in names),
                    )
                    for row in rows:
                        values = [
                            convert(value, spec[0][1], spec[0][2], spec[0][3])
                            for value, spec in zip(row, mapping)
                        ]
                        conn.execute(insert, values)
                    count = conn.execute(
                        sql.SQL("SELECT count(*) FROM {}.{}").format(
                            sql.Identifier(target_schema), sql.Identifier(target)
                        )
                    ).fetchone()[0]
                    if count != len(rows):
                        raise ValueError(f"Row count mismatch for {target}")
                    if "id" in names:
                        seq = conn.execute(
                            "SELECT pg_get_serial_sequence(%s, %s)",
                            (target_schema + "." + target, "id"),
                        ).fetchone()[0]
                        if seq:
                            max_id = conn.execute(
                                sql.SQL("SELECT max(id) FROM {}.{}").format(
                                    sql.Identifier(target_schema),
                                    sql.Identifier(target),
                                )
                            ).fetchone()[0]
                            if max_id is not None:
                                conn.execute(
                                    "SELECT setval(%s::regclass, %s, true)",
                                    (seq, max_id),
                                )
                    print(f"{target}: {count} rows", flush=True)
            check = """
from backend import db, server
db.init_db()
db.seed_preset_messages()
sites = db.list_sites()
assert any(site['slug'] == 'open-city' for site in sites), 'Missing open-city'
for site in sites:
    db.list_tasks(site_id=site['id'], include_details=True)
print('Application can read migrated sites and tasks', flush=True)
"""
            subprocess.run(
                [sys.executable, "-c", check], env=env, check=True, timeout=90
            )
            success = True
            print("Migration verified:", target_schema, flush=True)
        finally:
            if not (success and keep):
                admin.execute(
                    sql.SQL("DROP SCHEMA {} CASCADE").format(
                        sql.Identifier(target_schema)
                    )
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("schema")
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()
    migrate(os.environ["SOURCE_DATABASE_URL"], args.schema, args.keep)
