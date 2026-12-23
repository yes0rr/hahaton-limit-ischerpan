"""Ручной сброс только учебного сайта «Центр „Открытый город“» к исходному состоянию.

Не затрагивает других пользователей, их сайты, задачи и папки в site_projects/.
Работает с SQLite по умолчанию и с PostgreSQL при заданном DATABASE_URL.

Запуск:
    python -m scripts.reset_demo_site --yes
"""

import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.db import reset_demo_study_site
from backend.git_ops import reset_demo_study_site_workspace


def reset_study_site() -> dict:
    db_result = reset_demo_study_site()
    reset_demo_study_site_workspace(db_result["deleted_task_ids"])
    return db_result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Сбросить учебный сайт «Центр „Открытый город“» к исходному состоянию, не трогая остальные сайты и пользователей.",
    )
    parser.add_argument(
        "-y",
        "--yes",
        action="store_true",
        help="Выполнить сброс без интерактивного подтверждения.",
    )
    args = parser.parse_args(argv)

    if not args.yes:
        print(
            "Будет сброшен ТОЛЬКО учебный сайт «Центр „Открытый город“» (файлы, задачи, черновики и журнал этого сайта)."
        )
        print("Остальные пользователи и сайты останутся без изменений.")
        confirm = input("Введите СБРОСИТЬ для подтверждения: ").strip()
        if confirm != "СБРОСИТЬ":
            print("Отменено.")
            return 1

    res = reset_study_site()
    print(
        f"Готово: учебный сайт (site_id={res['site_id']}, БД: {res['backend']}) "
        f"сброшен к исходному состоянию. Удалено задач: {len(res['deleted_task_ids'])}. "
        "Другие пользователи и сайты не затронуты."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
