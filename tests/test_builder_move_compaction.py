import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

NODE_LOADER = r"""
const fs = require("fs");
const vm = require("vm");
const src = fs.readFileSync(process.argv[1], "utf8");
const win = {
  crypto: require("crypto").webcrypto,
  addEventListener() {},
  removeEventListener() {},
  location: { href: "http://localhost/" },
};
const doc = {
  addEventListener() {},
  getElementById() { return null; },
  querySelector() { return null; },
  querySelectorAll() { return []; },
  documentElement: { classList: { add() {}, remove() {}, toggle() {} } },
};
const ctx = { window: win, document: doc, console, setTimeout, clearTimeout, Math, Date, JSON, Set, Map, Promise };
ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(src, ctx);
const compact = win.NMBuilder.compactChanges;
const input = JSON.parse(fs.readFileSync(0, "utf8"));
process.stdout.write(JSON.stringify(input.map((c) => compact(c).map((x) => x.summary))));
"""


def mv(direction, selector, builder_id="", after="", kind="move"):
    item = {
        "selector": selector,
        "kind": kind,
        "summary": "Блок перемещён " + ("выше" if direction == "up" else "ниже"),
        "before": "",
        "after": "",
        "builderId": builder_id,
    }
    if after:
        item["selectorAfter"] = after
    return item


def other(summary, kind="text", selector="p"):
    return {"selector": selector, "kind": kind, "summary": summary, "before": "a", "after": "b"}


class BuilderMoveCompactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.loader = ROOT / "tests" / "_builder_compact_loader.js"

    def compact(self, *lists):
        proc = subprocess.run(
            ["node", "-e", NODE_LOADER, str(ROOT / "frontend" / "builder.js")],
            input=json.dumps(list(lists)),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_opposite_moves_cancel_even_when_nth_of_type_changes(self):
        seq = [
            mv("up", "main > section:nth-of-type(3)", "nmb-1", "main > section:nth-of-type(2)"),
            mv("down", "main > section:nth-of-type(2)", "nmb-1", "main > section:nth-of-type(3)"),
            mv("up", "main > section:nth-of-type(3)", "nmb-1", "main > section:nth-of-type(2)"),
            mv("down", "main > section:nth-of-type(2)", "nmb-1", "main > section:nth-of-type(3)"),
            mv("up", "main > section:nth-of-type(3)", "nmb-1", "main > section:nth-of-type(2)"),
            mv("down", "main > section:nth-of-type(2)", "nmb-1", "main > section:nth-of-type(3)"),
        ]
        self.assertEqual(self.compact(seq), [[]])

    def test_selector_chain_without_builder_id(self):
        seq = [
            mv("up", "section:nth-of-type(3)", "", "section:nth-of-type(2)"),
            mv("down", "section:nth-of-type(2)", "", "section:nth-of-type(3)"),
        ]
        self.assertEqual(self.compact(seq), [[]])

    def test_net_shift_collapses_to_one_row(self):
        up3_down1 = [
            mv("up", "s:nth-of-type(5)", "nmb-2", "s:nth-of-type(4)"),
            mv("up", "s:nth-of-type(4)", "nmb-2", "s:nth-of-type(3)"),
            mv("up", "s:nth-of-type(3)", "nmb-2", "s:nth-of-type(2)"),
            mv("down", "s:nth-of-type(2)", "nmb-2", "s:nth-of-type(3)"),
        ]
        single_up = [mv("up", "s:nth-of-type(2)", "nmb-3", "s:nth-of-type(1)")]
        two_down = [
            mv("down", "s:nth-of-type(1)", "nmb-4", "s:nth-of-type(2)"),
            mv("down", "s:nth-of-type(2)", "nmb-4", "s:nth-of-type(3)"),
        ]
        self.assertEqual(
            self.compact(up3_down1, single_up, two_down),
            [["Блок перемещён выше (на 2 позиции)"], ["Блок перемещён выше"], ["Блок перемещён ниже (на 2 позиции)"]],
        )

    def test_different_blocks_and_other_edits_are_not_merged(self):
        seq = [
            mv("up", "s:nth-of-type(2)", "nmb-a", "s:nth-of-type(1)"),
            mv("down", "s:nth-of-type(2)", "nmb-b", "s:nth-of-type(3)"),
            other("Изменён текст"),
            mv("up", "s:nth-of-type(3)", "nmb-b", "s:nth-of-type(2)"),
        ]
        self.assertEqual(
            self.compact(seq),
            [["Блок перемещён выше", "Блок перемещён ниже", "Изменён текст", "Блок перемещён выше"]],
        )

    def test_ai_moves_of_same_block_compact(self):
        a = mv("up", "h2", "nmb-c", kind="move")
        a["aiOperation"] = {"op": "move", "direction": "up"}
        b = mv("down", "h2", "nmb-c", kind="move")
        b["aiOperation"] = {"op": "move", "direction": "down"}
        self.assertEqual(self.compact([a, b]), [[]])

    def test_raw_history_kept_for_undo_and_views_use_compacted(self):
        src = (ROOT / "frontend" / "builder.js").read_text(encoding="utf-8")
        self.assertIn("if (bState.changes.length) bState.changes.pop();", src)
        self.assertIn("changes: bState.changes,", src)
        self.assertIn("Изменений: ' + visibleChanges().length", src)
        self.assertIn("const taskChanges = visibleChanges();", src)
        self.assertIn("shownChanges.map(function (c, i)", src)
        self.assertIn("builderId: builderIdOf(el)", src)


if __name__ == "__main__":
    unittest.main()
