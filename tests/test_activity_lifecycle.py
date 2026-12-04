"""Mock-проверки актуального Fragment/Activity без запуска Android."""

import ast
import inspect
import logging
import types
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "src" / "ayubirthdays.py"


class _Looper:
    current = "main"

    @classmethod
    def myLooper(cls):
        return cls.current

    @staticmethod
    def getMainLooper():
        return "main"


class _Activity:
    def __init__(self, *, finishing=False, destroyed=False):
        self.finishing = finishing
        self.destroyed = destroyed

    def isFinishing(self):
        return self.finishing

    def isDestroyed(self):
        return self.destroyed


class _Fragment:
    def __init__(self, activity=None, *, added=True, detached=False, removing=False,
                 getter_error=None):
        self.activity = activity
        self.added = added
        self.detached = detached
        self.removing = removing
        self.getter_error = getter_error

    def isAdded(self):
        return self.added

    def isDetached(self):
        return self.detached

    def isRemoving(self):
        return self.removing

    def getParentActivity(self):
        if self.getter_error:
            raise self.getter_error
        return self.activity


class _Logger:
    def __init__(self):
        self.lines = []

    def _write(self, level, message, *args):
        self.lines.append((level, message % args if args else message))

    def info(self, message, *args):
        self._write("info", message, *args)

    def error(self, message, *args):
        self._write("error", message, *args)

    def exception(self, message, *args):
        self._write("exception", message, *args)


def _plugin_with_methods(*names):
    tree = ast.parse(PLUGIN.read_text(encoding="utf-8"))
    cls = next(node for node in tree.body
               if isinstance(node, ast.ClassDef) and node.name == "AyuBirthdaysPlugin")
    methods = [node for node in cls.body if isinstance(node, ast.FunctionDef)
               and node.name in names]
    namespace = {"Looper": _Looper, "get_last_fragment": lambda: None,
                 "inspect": inspect, "PluginSettingsHeader": lambda **kw: kw,
                 "PluginSettingsText": lambda **kw: kw}
    exec(compile(ast.Module(body=methods, type_ignores=[]), str(PLUGIN), "exec"), namespace)
    plugin = types.SimpleNamespace(logger=_Logger())
    for name in names:
        if name in {"_runtime_class_name", "_account_context"}:
            setattr(plugin, name, namespace[name])
        else:
            setattr(plugin, name, types.MethodType(namespace[name], plugin))
    return plugin


class ActivityLifecycleTests(unittest.TestCase):
    def setUp(self):
        _Looper.current = "main"
        self.current = None
        self.lookups = 0
        self.plugin = _plugin_with_methods("_runtime_class_name", "_resolve_live_activity",
                                           "_activity", "_account_context", "_page_link")
        def lookup():
            self.lookups += 1
            return self.current
        # Mimic the module-level SDK getter resolved by the extracted method globals.
        self.plugin._resolve_live_activity.__func__.__globals__["get_last_fragment"] = lookup

    def test_stale_fragment_rejected_then_new_fragment_used(self):
        stale = _Fragment(_Activity(), added=False)
        live_activity = _Activity()
        self.current = stale
        with self.assertRaisesRegex(RuntimeError, "больше не добавлен"):
            self.plugin._activity({"fragment": stale})
        self.current = _Fragment(live_activity)
        self.assertIs(self.plugin._activity({"fragment": stale}), live_activity)
        self.assertEqual(self.lookups, 2)

    def test_nested_settings_factory_resolves_fragment_when_invoked(self):
        stale = _Fragment(_Activity(), detached=True)
        fresh_activity = _Activity()
        self.current = stale
        captured_context = {"fragment": stale}
        row = self.plugin._page_link("Люди", "contacts", "Карточки",
                                     lambda: [self.plugin._activity(captured_context)])
        self.current = _Fragment(fresh_activity)
        result = row["create_sub_fragment"]()
        self.assertEqual(result, [fresh_activity])
        self.assertEqual(self.lookups, 1)

    def test_absent_fragment_or_activity_is_reported(self):
        self.current = None
        with self.assertRaisesRegex(RuntimeError, "не вернул текущий Fragment"):
            self.plugin._activity()
        self.current = _Fragment(None)
        with self.assertRaisesRegex(RuntimeError, "отсутствует Activity"):
            self.plugin._activity()

    def test_destroyed_or_finishing_activity_is_rejected(self):
        for activity, message in ((_Activity(destroyed=True), "уже уничтожена"),
                                  (_Activity(finishing=True), "завершается")):
            with self.subTest(message=message):
                self.current = _Fragment(activity)
                with self.assertRaisesRegex(RuntimeError, message):
                    self.plugin._activity()

    def test_activity_getter_failure_is_logged_and_reported(self):
        self.current = _Fragment(getter_error=ValueError("fragment detached"))
        with self.assertRaisesRegex(RuntimeError, "fragment detached"):
            self.plugin._activity()
        self.assertTrue(any("getParentActivity() завершился ошибкой" in line
                            for _, line in self.plugin.logger.lines))

    def test_non_ui_thread_is_rejected(self):
        _Looper.current = "worker"
        with self.assertRaisesRegex(RuntimeError, "только в UI-потоке"):
            self.plugin._activity()
        self.assertEqual(self.lookups, 0)

    def test_sdk_context_is_reduced_to_account_id(self):
        self.assertEqual(self.plugin._account_context(
            {"account": "3", "fragment": object(), "activity": object()}), {"account": 3})
        self.assertEqual(self.plugin._account_context({"fragment": object()}), {})


if __name__ == "__main__":
    unittest.main()
