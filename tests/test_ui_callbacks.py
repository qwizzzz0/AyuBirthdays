"""Тесты callback-обвязки без Android runtime."""

import ast
import logging
import types
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "src" / "ayubirthdays.py"


class _FakeView:
    def setOnClickListener(self, listener):
        self.listener = listener


class _FakeBulletin:
    errors = []

    @classmethod
    def show_error(cls, message):
        cls.errors.append(message)


def _load_methods(*names):
    tree = ast.parse(PLUGIN.read_text(encoding="utf-8"))
    plugin_class = next(node for node in tree.body
                        if isinstance(node, ast.ClassDef) and node.name == "AyuBirthdaysPlugin")
    methods = [node for node in plugin_class.body
               if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
               and node.name in names]
    namespace = {
        "OnClickListener": lambda callback: callback,
        "run_on_ui_thread": lambda callback: callback(),
        "BulletinHelper": _FakeBulletin,
        "PluginSettingsText": lambda **kwargs: kwargs,
        "PluginSettingsHeader": lambda **kwargs: kwargs,
    }
    exec(compile(ast.Module(body=methods, type_ignores=[]), str(PLUGIN), "exec"), namespace)
    return namespace


class UiCallbackTests(unittest.TestCase):
    def setUp(self):
        _FakeBulletin.errors.clear()
        namespace = _load_methods("_set_action_listener", "_page_link")
        self.plugin = types.SimpleNamespace(logger=logging.getLogger("test.ui"))
        self.plugin.logger.disabled = True
        self.plugin._set_action_listener = types.MethodType(
            namespace["_set_action_listener"], self.plugin)
        self.plugin._page_link = types.MethodType(namespace["_page_link"], self.plugin)

    def test_view_click_runs_bound_action(self):
        calls = []
        view = _FakeView()
        self.plugin._set_action_listener(view, "Тест", lambda: calls.append("called"))
        view.listener(view)
        self.assertEqual(calls, ["called"])

    def test_view_click_reports_action_exception(self):
        view = _FakeView()

        def fail():
            raise ValueError("bad action")

        self.plugin._set_action_listener(view, "Тест ошибки", fail)
        view.listener(view)
        self.assertEqual(len(_FakeBulletin.errors), 1)
        self.assertIn("bad action", _FakeBulletin.errors[0])

    def test_settings_page_factory_is_zero_argument_and_calls_route(self):
        calls = []
        row = self.plugin._page_link("Люди", "contacts", "Карточки",
                                     lambda: calls.append("opened") or ["page"])
        self.assertEqual(row["create_sub_fragment"](), ["page"])
        self.assertEqual(calls, ["opened"])


if __name__ == "__main__":
    unittest.main()
