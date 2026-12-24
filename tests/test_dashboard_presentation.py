import ast
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from i18n import translate  # noqa: E402

from database.repository import SQLiteRepository  # noqa: E402

PERSIAN = re.compile("[\u0600-\u06ff]")


class PresentationTests(unittest.TestCase):
    def test_every_dashboard_string_has_english(self):
        source = (ROOT / "app" / "main_nicegui.py").read_text(encoding="utf-8")
        cls = next(n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == "Dashboard")
        for node in ast.walk(cls):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value != "فارسی":
                self.assertIsNone(PERSIAN.search(translate(node.value, "en")), node.value)

    def test_persian_is_unchanged(self):
        self.assertEqual(translate("فرز ۰۱", "fa"), "فرز ۰۱")
        self.assertEqual(translate("فرز ۰۱", "en"), "Mill 01")

    def test_history_is_filtered_and_ordered(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = SQLiteRepository(Path(folder) / "t.db")
            repo.create_run(run_id="r", seed=1, total_steps=5, repair_mode="manual", threshold=0.5, features=["a"])
            with repo._connection() as con:
                for step in (1, 0, 2):
                    for machine in (1, 2):
                        con.execute(
                            "INSERT INTO simulation_readings (run_id,step,machine_id,machine_type,status,created_at)"
                            " VALUES ('r',?,?,'L','active','now')", (step, machine))
                con.commit()
            self.assertEqual([r["step"] for r in repo.get_machine_history("r", 1, limit=2)], [1, 2])


if __name__ == "__main__":
    unittest.main()
