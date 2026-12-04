import ast
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

from src.ayubirthdays_core import (LocalStore, age_on, display_birthday, event_occurs_on,
                                  calendar_grid, month_occurrences, parse_birthday, validate_birthday,
                                  validate_event_date)

ROOT = Path(__file__).resolve().parents[1]


class BirthdaySyncTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.temp.name, "data.json")
        self.store = LocalStore(self.path, 1001)

    def tearDown(self):
        self.temp.cleanup()

    def test_manual_birthday_always_wins(self):
        person = self.store.create_person("Аня", telegram_user_id=55,
                                          manual_birthday={"day": 2, "month": 3})
        self.store.sync_official_birthday(55, {"day": 4, "month": 5}, "present")
        self.assertEqual(display_birthday(person), {"day": 2, "month": 3})
        self.store.sync_official_birthday(55, None, "success_absent")
        self.assertEqual(display_birthday(person), {"day": 2, "month": 3})
        self.assertEqual(person["saved_birthday"], {"day": 4, "month": 5})

    def test_successful_absence_saves_old_official_and_displays_it(self):
        self.store.sync_official_birthday(55, {"day": 4, "month": 5}, "present")
        person = self.store.get_person(55)
        self.store.sync_official_birthday(55, None, "success_absent")
        self.assertIsNone(person["telegram_birthday"])
        self.assertEqual(person["saved_birthday"], {"day": 4, "month": 5})
        self.assertEqual(display_birthday(person), {"day": 4, "month": 5})

    def test_reappearing_official_date_does_not_override_saved_date(self):
        self.store.sync_official_birthday(55, {"day": 4, "month": 5}, "present")
        person = self.store.get_person(55)
        self.store.sync_official_birthday(55, None, "success_absent")
        self.store.sync_official_birthday(55, {"day": 6, "month": 7}, "present")
        self.assertEqual(person["telegram_birthday"], {"day": 6, "month": 7})
        self.assertEqual(display_birthday(person), {"day": 4, "month": 5})

    def test_network_and_rpc_errors_do_not_mutate_memory_or_disk(self):
        self.store.sync_official_birthday(55, {"day": 4, "month": 5}, "present")
        with open(self.path, "rb") as handle:
            before = handle.read()
        for status in ("network_error", "rpc_error", "api_error", "privacy_unavailable"):
            self.store.sync_official_birthday(55, None, status)
            with open(self.path, "rb") as handle:
                self.assertEqual(handle.read(), before)
        self.assertEqual(self.store.get_person(55)["telegram_birthday"], {"day": 4, "month": 5})

    def test_successful_absence_does_not_infer_reason(self):
        self.store.sync_official_birthday(55, {"day": 4, "month": 5}, "present")
        person = self.store.sync_official_birthday(55, None, "success_absent")
        self.assertNotIn("absence_reason", person)


class ValidationAndAgeTests(unittest.TestCase):
    def test_calendar_grid_has_seven_columns_monday_start_and_valid_rows(self):
        # 2026-02-01 — воскресенье: воскресенье должно оказаться в последней колонке.
        grid = calendar_grid(2026, 2)
        self.assertEqual(len(grid[0]), 7)
        self.assertEqual(grid[0], [0, 0, 0, 0, 0, 0, 1])
        self.assertEqual(grid[-1][-1], 0)
        flat = [day for week in grid for day in week if day]
        self.assertEqual(flat, list(range(1, 29)))
        leap = calendar_grid(2024, 2)
        self.assertEqual([day for week in leap for day in week if day][-1], 29)

    def test_validates_real_dates_and_birth_year_range(self):
        self.assertEqual(validate_birthday({"day": 29, "month": 2, "year": 2000}, date(2026, 1, 1)),
                         {"day": 29, "month": 2, "year": 2000})
        for invalid in ({"day": 29, "month": 2, "year": 1900},
                        {"day": 31, "month": 4}, {"day": 0, "month": 1},
                        {"day": 1, "month": 13}, {"day": 1, "month": 1, "year": 2027},
                        {"day": 1, "month": 1, "year": 1875},
                        {"day": 31, "month": 12, "year": 2026}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                validate_birthday(invalid, date(2026, 1, 1))
        self.assertEqual(validate_birthday({"day": 29, "month": 2, "year": 1876},
                                           date(2026, 2, 28))["year"], 1876)

    def test_february_29_without_year_and_bad_text_input(self):
        self.assertEqual(parse_birthday("29.02"), {"day": 29, "month": 2})
        for value in ("29.02.1900", "31.04", "abc", "1.1.2027"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_birthday(value, date(2026, 1, 1))

    def test_age_boundaries_and_leap_birthday(self):
        birthday = {"day": 15, "month": 6, "year": 2000}
        self.assertEqual(age_on(birthday, date(2026, 6, 14)), 25)
        self.assertEqual(age_on(birthday, date(2026, 6, 15)), 26)
        self.assertIsNone(age_on({"day": 15, "month": 6}, date(2026, 6, 15)))
        leap = {"day": 29, "month": 2, "year": 2000}
        self.assertEqual(age_on(leap, date(2025, 2, 28)), 24)
        self.assertEqual(age_on(leap, date(2025, 3, 1)), 25)
        self.assertEqual(age_on(leap, date(2024, 2, 29)), 24)

    def test_event_date_validation(self):
        self.assertEqual(validate_event_date("2024-02-29"), "2024-02-29")
        for value in ("2023-02-29", "2026-04-31", "29.02.2024"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_event_date(value)


class PeopleEventsAndPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.temp.name, "data.json")
        self.store = LocalStore(self.path, 1001)

    def tearDown(self):
        self.temp.cleanup()

    def test_create_edit_and_delete_person_with_telegram_identity(self):
        person = self.store.create_person("Аня", "Иванова", 55, "@anya",
            manual_birthday={"day": 1, "month": 1}, notes="Коллега",
            gift_ideas=["книга", "книга"], favorite_things="кофе, книги")
        self.assertEqual(person["telegram_user_id"], "55")
        self.assertEqual(person["username"], "anya")
        self.assertEqual(person["gift_ideas"], ["книга"])
        self.store.update_person(person["id"], first_name="Анна", manual_birthday=None)
        self.assertEqual(person["first_name"], "Анна")
        event = self.store.upsert_event("Поездка", "2026-08-12", person_id=person["id"])
        self.assertEqual(event["telegram_user_id"], "55")
        self.assertEqual(event["account_user_id"], "1001")
        self.assertTrue(self.store.delete_person(person["id"]))
        self.assertIsNone(event["person_id"])
        self.assertIn(event["id"], self.store.data["events"])

    def test_multiple_categorized_recurring_events_per_person(self):
        person = self.store.create_person("Лев")
        first = self.store.upsert_event("День рождения", "2024-02-29", "birthday",
                                        person["id"], repeat_yearly=True)
        second = self.store.upsert_event("Годовщина", "2024-09-05", "anniversary",
                                         person["id"], note="10 лет", repeat_yearly=False)
        self.assertEqual(len(self.store.events(person["id"])), 2)
        self.assertTrue(first["repeat_yearly"])
        self.assertEqual(second["category"], "anniversary")
        self.assertTrue(self.store.delete_event(second["id"]))

    def test_annual_event_and_february_29_occurrences(self):
        recurring = {"date": "2024-02-29", "repeat_yearly": True}
        one_time = {"date": "2024-02-29", "repeat_yearly": False}
        self.assertTrue(event_occurs_on(recurring, "2024-02-29"))
        self.assertFalse(event_occurs_on(recurring, "2025-02-28"))
        self.assertFalse(event_occurs_on(recurring, "2025-03-01"))
        self.assertTrue(event_occurs_on(recurring, "2028-02-29"))
        self.assertFalse(event_occurs_on(one_time, "2028-02-29"))

    def test_reload_and_schema_v1_migration_preserve_data(self):
        person = self.store.create_person("Аня", telegram_user_id=55,
            manual_birthday={"day": 29, "month": 2, "year": 2000}, notes="Заметка")
        event = self.store.upsert_event("Праздник", "2026-10-12", "custom", person["id"],
                                        "идея", True)
        reopened = LocalStore(self.path, 1001)
        self.assertEqual(reopened.get_person(person["id"])["notes"], "Заметка")
        self.assertEqual(reopened.events(person["id"])[0]["id"], event["id"])
        self.assertEqual(reopened.data["schema_version"], 2)
        legacy_path = os.path.join(self.temp.name, "legacy.json")
        with open(legacy_path, "w", encoding="utf-8") as handle:
            json.dump({"schema_version": 1, "account_user_id": "1001",
                       "people": {"77": {"telegram_user_id": "77", "first_name": "Старый",
                                           "telegram_birthday": {"day": 8, "month": 7}}},
                       "events": {}, "reminders": {}, "scan": {}, "history": []}, handle)
        migrated = LocalStore(legacy_path, 1001)
        self.assertEqual(migrated.get_person(77)["first_name"], "Старый")
        self.assertEqual(migrated.data["schema_version"], 2)

    def test_account_data_isolation_and_invalid_person_values(self):
        self.store.create_person("Аня")
        other = LocalStore(os.path.join(self.temp.name, "other.json"), 1002)
        self.assertEqual(other.people(), [])
        with self.assertRaises(ValueError):
            LocalStore(self.path, 1002)
        with self.assertRaises(ValueError):
            self.store.create_person("")
        with self.assertRaises(ValueError):
            self.store.create_person("Борис", telegram_user_id=0)

    def test_calendar_month_priority_recurrence_and_february_29(self):
        person = self.store.create_person("Аня", manual_birthday={"day": 5, "month": 2},
            telegram_user_id=50)
        self.store.sync_official_birthday(50, {"day": 8, "month": 2}, "present")
        self.store.upsert_event("Юбилей", "2020-02-29", "anniversary", repeat_yearly=True)
        self.store.upsert_event("Встреча", "2026-02-10", "other")
        regular = month_occurrences(self.store.people(), self.store.events(), 2025, 2)
        self.assertIn((5, "person", person["id"], "manual"),
                      [(x["day"], x["kind"], x["id"], x["source"]) for x in regular])
        self.assertNotIn("Встреча", [x["label"] for x in regular])
        self.assertNotIn("Юбилей", [x["label"] for x in regular])
        leap = month_occurrences(self.store.people(), self.store.events(), 2024, 2)
        self.assertIn("Юбилей", [x["label"] for x in leap])

    def test_backup_round_trip_validation_and_deduplication(self):
        person = self.store.create_person("Аня", telegram_user_id=55,
            manual_birthday={"day": 29, "month": 2, "year": 2000}, notes="подарок")
        event = self.store.upsert_event("Годовщина", "2024-06-01", "anniversary", person["id"],
                                        "заметка", True)
        self.store.data.setdefault("settings", {})["reminder_days"] = 14
        self.store.save()
        backup = self.store.export_backup()
        second = LocalStore(os.path.join(self.temp.name, "second.json"), 1001)
        result = second.import_backup(backup)
        self.assertEqual(result, {"people": 1, "events": 1})
        restored = second.get_person(55)
        self.assertEqual(restored["notes"], "подарок")
        self.assertEqual(second.events(restored["id"])[0]["id"], event["id"])
        self.assertEqual(second.data["settings"]["reminder_days"], 14)
        self.assertEqual(second.import_backup(backup), {"people": 0, "events": 0})
        self.assertEqual(len(second.people()), 1)
        bad = json.loads(json.dumps(backup))
        bad["data"]["people"][person["id"]]["manual_birthday"] = {"day": 31, "month": 2}
        before = json.dumps(second.data, sort_keys=True)
        with self.assertRaises(ValueError):
            second.import_backup(bad)
        self.assertEqual(json.dumps(second.data, sort_keys=True), before)
        bad["account_user_id"] = "999"
        with self.assertRaises(ValueError):
            second.import_backup(bad)


class BundleTests(unittest.TestCase):
    def test_android_entry_and_theme_use_documented_apis(self):
        plugin_source = (ROOT / "src" / "ayubirthdays.py").read_text(encoding="utf-8")
        self.assertIn('getattr(MenuItemType, "MAIN_MENU", None)', plugin_source)
        self.assertIn('getattr(MenuItemType, "DRAWER_MENU", None)', plugin_source)
        self.assertIn("def create_settings(self):", plugin_source)
        self.assertIn("return self._home_settings(context, store)", plugin_source)
        self.assertIn("create_sub_fragment=create_page", plugin_source)
        self.assertIn("context_keys=%s", plugin_source)
        self.assertIn("Theme.key_windowBackgroundWhiteBlackText", plugin_source)
        self.assertIn("Theme.key_windowBackgroundWhiteHintText", plugin_source)
        self.assertIn("Theme.key_windowBackgroundWhiteGrayText", plugin_source)
        self.assertIn("Theme.key_windowBackgroundWhite)", plugin_source)
        self.assertIn("GradientDrawable()", plugin_source)
        self.assertIn("calendar_grid(year, month)", plugin_source)
        self.assertGreaterEqual(plugin_source.count("self._apply_theme_to_edit_text(control)"), 1)
        self.assertIn("def _render_events(", plugin_source)
        self.assertIn("def _render_event_form(", plugin_source)
        self.assertIn("def _backup_content(", plugin_source)
        self.assertIn("def _show_custom_panel(", plugin_source)
        self.assertIn("def _person_form_page(", plugin_source)
        self.assertIn("def _event_form_page(", plugin_source)
        self.assertIn("run_on_ui_thread(execute)", plugin_source)
        self.assertEqual(plugin_source.count("setOnClickListener("), 1)
        self.assertNotIn("def _form(", plugin_source)
        self.assertNotIn("self._form(", plugin_source)
        self.assertNotRegex(plugin_source, r"set(?:Text|HintText|Background)Color\(0x[0-9a-fA-F]+\)")

    def test_bundle_is_reproducible_self_contained_and_metadata_is_valid(self):
        build = [sys.executable, str(ROOT / "build_plugin.py")]
        subprocess.run(build, cwd=ROOT, check=True, capture_output=True)
        bundle = ROOT / "dist" / "ayubirthdays.py"
        first = bundle.read_bytes()
        plugin_file = ROOT / "plugins" / "ayubirthdays" / "ayubirthdays.plugin"
        self.assertEqual(plugin_file.read_bytes(), first)
        subprocess.run(build, cwd=ROOT, check=True, capture_output=True)
        second = bundle.read_bytes()
        self.assertEqual(first, second)
        self.assertEqual(plugin_file.read_bytes(), second)
        source = first.decode("utf-8")
        self.assertNotIn("from ayubirthdays_core", source)
        tree = ast.parse(source)
        metadata = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                if node.targets[0].id.startswith("__"):
                    metadata[node.targets[0].id] = ast.literal_eval(node.value)
        self.assertEqual(metadata["__id__"], "ayubirthdays")
        self.assertEqual(metadata["__sdk_version__"], ">=1.4.5.0")
        self.assertEqual(metadata["__app_version__"], ">=12.5.1")
        self.assertNotEqual(metadata["__sdk_version__"], metadata["__app_version__"])
        compile(source, str(bundle), "exec")

    def test_sdk_floor_matches_account_scoped_helper_usage(self):
        plugin_source = (ROOT / "src" / "ayubirthdays.py").read_text(encoding="utf-8")
        self.assertIn("get_user_config(account)", plugin_source)
        self.assertIn('__sdk_version__ = ">=1.4.5.0"', plugin_source)
        self.assertIn('__app_version__ = ">=12.5.1"', plugin_source)

    def test_index_generation_verification_and_actual_hash_size(self):
        subprocess.run([sys.executable, str(ROOT / "build_index.py")], cwd=ROOT, check=True,
                       capture_output=True)
        subprocess.run([sys.executable, str(ROOT / "build_index.py"), "--check"], cwd=ROOT,
                       check=True, capture_output=True)
        index = json.loads((ROOT / "extera-plugins.json").read_text(encoding="utf-8"))
        self.assertEqual(index["schema"], 1)
        self.assertEqual(len(index["plugins"]), 1)
        item = index["plugins"][0]
        file_path = ROOT / item["file"]
        data = file_path.read_bytes()
        import hashlib
        self.assertEqual(item["size"], len(data))
        self.assertEqual(item["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(item["version"], "0.4.0")
        self.assertEqual(item["sdk_version"], ">=1.4.5.0")


if __name__ == "__main__":
    unittest.main()
