"""Regression tests: training/analysis modules must be safe to import."""
from __future__ import annotations

import contextlib
import importlib
import io
import unittest


class TrainingScriptImportTests(unittest.TestCase):
    def test_imports_have_no_execution_side_effects(self) -> None:
        module_names = (
            "src.prepare",
            "src.train",
            "src.eda",
            "src.evaluate",
        )
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            modules = [importlib.import_module(name) for name in module_names]

        self.assertEqual(output.getvalue(), "")
        for module in modules:
            self.assertTrue(callable(getattr(module, "main", None)))

    def test_feature_calculations_remain_available(self) -> None:
        module = importlib.import_module("src.features")
        self.assertTrue(callable(module.add_features))


if __name__ == "__main__":
    unittest.main()
