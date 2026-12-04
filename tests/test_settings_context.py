"""Проверки декларативного Settings API и отложенного Android Context."""

import ast
import inspect
import logging
import types
import unittest
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PLUGIN_FILE = ROOT / "src" / "ayubirthdays.py"


class _Logger:
    def __init__(self):
        self.records = []

    def _add(self, level, message, *args):
        self.records.append((level, message % args if args else message))

    def info(self, message, *args):
        self._add("info", message, *args)

    def error(self, message, *args):
        self._add("error", message, *args)

    def exception(self, message, *args):
        self._add("exception", message, *args)


class _FakeFactory:
    created = []

    def __init__(self, create_view, bind_view, **kwargs):
        self.create_view = create_view
        self.bind_view = bind_view
        self.kwargs = kwargs
        self.instance = types.SimpleNamespace(java=self)
        self.created.append(self)


def _methods(*names):
    tree = ast.parse(PLUGIN_FILE.read_text(encoding="utf-8"))
    cls = next(node for node in tree.body
               if isinstance(node, ast.ClassDef) and node.name == "AyuBirthdaysPlugin")
    selected = [node for node in cls.body if isinstance(node, ast.FunctionDef)
                and node.name in names]
    ns = {
        "PluginSettingsCustom": lambda **kw: {"kind": "custom", **kw},
        "PluginSettingsHeader": lambda **kw: {"kind": "header", **kw},
        "PluginSettingsText": lambda **kw: {"kind": "text", **kw},
        "SimpleSettingFactory": _FakeFactory,
        "inspect": inspect,
        "date": date,
    }
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(PLUGIN_FILE), "exec"), ns)
    return ns


class SettingsContextTests(unittest.TestCase):
    def setUp(self):
        _FakeFactory.created.clear()

    def test_create_settings_does_not_require_activity(self):
        ns = _methods("create_settings")
        plugin = types.SimpleNamespace(logger=_Logger())
        plugin._store = lambda context: object()
        plugin._home_settings = lambda context, store: ["settings-row"]
        plugin._resolve_live_activity = lambda source: self.fail(
            "create_settings must not resolve Fragment/Activity")
        plugin.create_settings = types.MethodType(ns["create_settings"], plugin)
        self.assertEqual(plugin.create_settings(), ["settings-row"])

    def test_home_settings_returns_factory_row_without_constructing_view(self):
        ns = _methods("_home_settings")
        plugin = types.SimpleNamespace(logger=_Logger())
        plugin._upcoming_dates = lambda store, today, days: []
        plugin._factory_setting = lambda screen_id: {"factory_for": screen_id}
        plugin._page_link = lambda *args: {"link": args[0]}
        plugin._home_settings = types.MethodType(ns["_home_settings"], plugin)
        store = types.SimpleNamespace(people=lambda: [], events=lambda: [])
        rows = plugin._home_settings({}, store)
        self.assertEqual(rows[0], {"factory_for": "home"})
        self.assertEqual(len(rows), 11)

    def test_factory_create_view_receives_sdk_context_and_is_cached(self):
        ns = _methods("_factory_setting")
        plugin = types.SimpleNamespace(logger=_Logger(), _settings_factories={})
        plugin._runtime_class_name = lambda value: value.__class__.__name__
        plugin._create_settings_view = lambda *args: args
        plugin._factory_setting = types.MethodType(ns["_factory_setting"], plugin)
        setting = plugin._factory_setting("people")
        self.assertIs(setting["factory"], _FakeFactory.created[0])
        context = object()
        result = setting["factory"].create_view(context, object(), 2, 9, object())
        self.assertEqual(result, ("people", context, 2))
        self.assertIs(plugin._factory_setting("people")["factory"], setting["factory"])
        self.assertEqual(len(_FakeFactory.created), 1)

    def test_factory_view_builder_passes_android_context_to_user_view_builder(self):
        ns = _methods("_create_settings_view")
        class FakeContext:
            def getResources(self):
                return object()
        class FakeStore:
            def people(self):
                return []
            def events(self):
                return []
        captured = {}
        plugin = types.SimpleNamespace(logger=_Logger())
        plugin._account_context = lambda context: context
        plugin._store = lambda context: FakeStore()
        plugin._upcoming_dates = lambda store, today, days: []
        plugin._hero_card = lambda context, title, subtitle: captured.update(
            context=context, title=title, subtitle=subtitle) or "android-view"
        plugin._create_settings_view = types.MethodType(ns["_create_settings_view"], plugin)
        supplied_context = FakeContext()
        self.assertEqual(plugin._create_settings_view("home", supplied_context, 1),
                         "android-view")
        self.assertIs(captured["context"]["_android_context"], supplied_context)
        self.assertEqual(captured["context"]["account"], 1)

    def test_hero_android_views_are_constructed_from_factory_context(self):
        class FakeContext:
            class Metrics:
                density = 1.0
            class Resources:
                def getDisplayMetrics(self):
                    return FakeContext.Metrics()
            def getResources(self):
                return FakeContext.Resources()

        class FakeView:
            def __init__(self, context):
                self.context = context
            def setOrientation(self, value): pass
            def setPadding(self, *args): pass
            def setBackground(self, value): pass
            def setText(self, value): pass
            def setTextSize(self, value): pass
            def setTypeface(self, *args): pass
            def setTextColor(self, value): pass
            def addView(self, child, params):
                if not hasattr(self, "children"):
                    self.children = []
                self.children.append(child)

        class FakeLayout(FakeView):
            VERTICAL = 1
            class LayoutParams:
                def __init__(self, *args): pass

        class FakeDrawable:
            def setColor(self, value): pass
            def setCornerRadius(self, value): pass
            def setStroke(self, *args): pass

        class FakeTheme:
            key_windowBackgroundWhite = 1
            key_windowBackgroundWhiteGrayText = 2
            key_windowBackgroundWhiteBlackText = 3
            @staticmethod
            def getColor(key): return key

        ns = _methods("_hero_card")
        ns.update({"LinearLayout": FakeLayout, "TextView": FakeView,
                   "GradientDrawable": FakeDrawable, "Theme": FakeTheme})
        plugin = types.SimpleNamespace(logger=_Logger())
        plugin._activity = lambda context: context["_android_context"]
        plugin._hero_card = types.MethodType(ns["_hero_card"], plugin)
        context = FakeContext()
        card = plugin._hero_card({"_android_context": context}, "AyuBirthdays", "0 человек")
        self.assertIs(card.context, context)
        self.assertEqual([child.context for child in card.children], [context, context])

    def test_nested_page_returns_settings_rows_before_factory_view_creation(self):
        ns = _methods("_page_link", "_screen")
        plugin = types.SimpleNamespace(logger=_Logger())
        plugin._screen = types.MethodType(ns["_screen"], plugin)
        plugin._factory_setting = lambda screen_id: {"factory_for": screen_id}
        plugin._page_link = types.MethodType(ns["_page_link"], plugin)
        row = plugin._page_link("Люди", "contacts", "Карточки",
                                lambda: plugin._screen({}, "Люди", "people"))
        nested = row["create_sub_fragment"]()
        self.assertEqual(nested[0]["text"], "Люди")
        self.assertEqual(nested[1], {"factory_for": "people"})

    def test_missing_or_invalid_factory_context_is_rejected(self):
        ns = _methods("_activity")
        plugin = types.SimpleNamespace(logger=_Logger())
        plugin._runtime_class_name = lambda value: value.__class__.__name__
        plugin._resolve_live_activity = lambda source: self.fail(
            "Factory Context path must not use get_last_fragment")
        plugin._activity = types.MethodType(ns["_activity"], plugin)
        with self.assertRaisesRegex(RuntimeError, "недействительный Android Context"):
            plugin._activity({"_android_context": object()})
        with self.assertRaisesRegex(RuntimeError, "не передал Android Context"):
            plugin._activity({"_android_context": None})


if __name__ == "__main__":
    unittest.main()
