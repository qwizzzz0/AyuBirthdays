# Встроенный модуль ayubirthdays_core.py
"""Модели, валидация и локальное хранилище AyuBirthdays."""

import calendar
import calendar
import json
import os
import tempfile
import uuid
from datetime import date

SCHEMA_VERSION = 2
MAX_AGE = 150
DEFAULT_CATEGORIES = ("birthday", "anniversary", "other")


def new_id():
    return uuid.uuid4().hex


def validate_birthday(birthday, on_date=None):
    """Проверяет {day, month, year?}; без года проверяет 29 февраля через високосный 2000."""
    if birthday is None:
        return None
    if not isinstance(birthday, dict) or "day" not in birthday or "month" not in birthday:
        raise ValueError("Дата рождения должна содержать день и месяц")
    try:
        day = int(birthday["day"])
        month = int(birthday["month"])
        year = birthday.get("year")
        year = int(year) if year not in (None, "") else None
        date(year or 2000, month, day)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Указана несуществующая дата рождения")
    if year is not None:
        if year < 1:
            raise ValueError("Год рождения должен быть положительным")
        reference = on_date or date.today()
        if year > reference.year:
            raise ValueError("Год рождения не может быть в будущем")
        anniversary = ((3, 1) if month == 2 and day == 29
                       and not _is_leap(reference.year) and reference.month < 3
                       else (month, day))
        age = reference.year - year - ((reference.month, reference.day) < anniversary)
        if age < 0:
            raise ValueError("Дата рождения не может быть в будущем")
        if age > MAX_AGE:
            raise ValueError("Возраст не может превышать 150 лет")
    return {"day": day, "month": month, **({"year": year} if year is not None else {})}


def parse_birthday(text, on_date=None):
    """Парсит ДД.ММ или ДД.ММ.ГГГГ; пустая строка снимает дату."""
    text = (text or "").strip()
    if not text:
        return None
    parts = text.split(".")
    if len(parts) not in (2, 3) or not all(part.isdigit() for part in parts):
        raise ValueError("Введите дату как ДД.ММ или ДД.ММ.ГГГГ")
    values = {"day": int(parts[0]), "month": int(parts[1])}
    if len(parts) == 3:
        values["year"] = int(parts[2])
    return validate_birthday(values, on_date)


def format_birthday(birthday):
    if not birthday:
        return "не указана"
    return "%02d.%02d%s" % (birthday["day"], birthday["month"],
                             (".%04d" % birthday["year"]) if birthday.get("year") else "")


def display_birthday(person):
    """Порядок отображения: ручная > ранее сохранённая > текущая Telegram."""
    return (person.get("manual_birthday") or person.get("saved_birthday")
            or person.get("telegram_birthday"))


def age_on(birthday, on_date=None):
    birthday = validate_birthday(birthday, on_date)
    if not birthday or not birthday.get("year"):
        return None
    on_date = on_date or date.today()
    month, day = birthday["month"], birthday["day"]
    # Для 29 февраля возраст меняется 1 марта в невисокосные годы.
    if month == 2 and day == 29 and not _is_leap(on_date.year):
        anniversary = (3, 1)
    else:
        anniversary = (month, day)
    return on_date.year - birthday["year"] - ((on_date.month, on_date.day) < anniversary)


def _is_leap(year):
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def validate_event_date(value):
    try:
        parsed = date.fromisoformat(str(value))
    except (TypeError, ValueError):
        raise ValueError("Дата события должна существовать и иметь формат ГГГГ-ММ-ДД")
    return parsed.isoformat()


def event_occurs_on(event, target_date):
    """Проверяет одно событие на дату; ежегодный 29 февраля пропускает невисокосные годы."""
    target_date = target_date if isinstance(target_date, date) else date.fromisoformat(str(target_date))
    original = date.fromisoformat(validate_event_date(event["date"]))
    if target_date == original:
        return True
    if not event.get("repeat_yearly") or target_date.year < original.year:
        return False
    if (target_date.month, target_date.day) != (original.month, original.day):
        return False
    return not (original.month == 2 and original.day == 29 and not _is_leap(target_date.year))


def month_occurrences(people, events, year, month):
    """Возвращает видимые даты календарного месяца с приоритетной датой карточки."""
    if not 1 <= int(month) <= 12:
        raise ValueError("Месяц должен быть от 1 до 12")
    month_days = calendar.monthrange(int(year), int(month))[1]
    result = []
    for person in people:
        birthday = display_birthday(person)
        if birthday and birthday["month"] == month and birthday["day"] <= month_days:
            result.append({"day": birthday["day"], "kind": "person", "id": person["id"],
                           "label": (person.get("first_name", "") + " " +
                                     person.get("last_name", "")).strip(),
                           "source": ("manual" if person.get("manual_birthday") else
                                      "saved" if person.get("saved_birthday") else "telegram")})
    for event in events:
        original = date.fromisoformat(validate_event_date(event["date"]))
        if original.month == month and original.day <= month_days and (
                original.year == year or event.get("repeat_yearly")):
            result.append({"day": original.day, "kind": "event", "id": event["id"],
                           "label": event["title"], "source": event["category"]})
    return sorted(result, key=lambda item: (item["day"], item["kind"], item["label"].casefold()))


def calendar_grid(year, month):
    """Матрица месяца: недели с понедельника, 0 обозначает пустую ячейку."""
    year, month = int(year), int(month)
    first_weekday, days = calendar.monthrange(year, month)
    cells = [0] * first_weekday + list(range(1, days + 1))
    cells += [0] * ((-len(cells)) % 7)
    return [cells[index:index + 7] for index in range(0, len(cells), 7)]


class LocalStore:
    """Версионируемый JSON snapshot. Каждый экземпляр хранит только один Telegram-аккаунт."""

    def __init__(self, path, account_user_id):
        if not str(account_user_id).isdigit() or int(account_user_id) <= 0:
            raise ValueError("Нужен положительный Telegram ID владельца аккаунта")
        self.path = path
        self.account_user_id = str(account_user_id)
        self.data = self._load()

    def _empty(self):
        return {"schema_version": SCHEMA_VERSION, "account_user_id": self.account_user_id,
                "people": {}, "events": {}, "reminders": {}, "scan": {}, "history": []}

    def _load(self):
        if not os.path.exists(self.path):
            return self._empty()
        with open(self.path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        version = data.get("schema_version")
        if str(data.get("account_user_id")) != self.account_user_id:
            raise ValueError("Файл принадлежит другому аккаунту Telegram")
        if version == 1:
            # v1 записывала карточки под Telegram ID. Переносим их в поля нового schema v2.
            migrated = self._empty()
            for telegram_id, old in data.get("people", {}).items():
                person = self._person_defaults(telegram_id)
                person.update(old)
                person["id"] = "tg:" + str(telegram_id)
                person["telegram_user_id"] = str(telegram_id)
                person["account_user_id"] = self.account_user_id
                migrated["people"][person["id"]] = person
            migrated["events"] = data.get("events", {})
            for event in migrated["events"].values():
                if event.get("person_id"):
                    event["person_id"] = "tg:" + str(event["person_id"])
            migrated["reminders"] = data.get("reminders", {})
            migrated["scan"] = data.get("scan", {})
            migrated["history"] = data.get("history", [])
            self.data = migrated
            self.save()
            return migrated
        if version != SCHEMA_VERSION:
            raise ValueError("Версия структуры хранилища не поддерживается")
        for key in ("people", "events", "reminders", "scan", "history"):
            if key not in data:
                data[key] = [] if key == "history" else {}
        return data

    @staticmethod
    def _person_defaults(person_id, telegram_user_id=None, **fields):
        return {"id": str(person_id), "telegram_user_id": (str(telegram_user_id)
                if telegram_user_id not in (None, "") else None), "account_user_id": None,
                "first_name": "", "last_name": "", "username": None,
                "telegram_birthday": None, "manual_birthday": None, "saved_birthday": None,
                "notes": "", "gift_ideas": [], "favorite_things": [], **fields}

    def save(self):
        parent = os.path.dirname(self.path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".ayubirthdays-", suffix=".tmp", dir=parent or ".")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(self.data, handle, ensure_ascii=False, sort_keys=True, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.path)
        finally:
            if os.path.exists(temporary):
                os.remove(temporary)

    def people(self):
        return sorted(self.data["people"].values(),
                      key=lambda item: ((item.get("first_name") or "").casefold(), item["id"]))

    def get_person(self, person_id):
        key = str(person_id)
        if key in self.data["people"]:
            return self.data["people"][key]
        # Compatibility for callers that still identify a linked card by Telegram ID.
        for person in self.data["people"].values():
            if person.get("telegram_user_id") == key:
                return person
        return None

    def create_person(self, first_name, last_name="", telegram_user_id=None, username=None,
                      manual_birthday=None, saved_birthday=None, notes="", gift_ideas=None,
                      favorite_things=None):
        first_name = (first_name or "").strip()
        if not first_name:
            raise ValueError("Укажите имя человека")
        if telegram_user_id not in (None, ""):
            telegram_user_id = str(telegram_user_id).strip()
            if not telegram_user_id.isdigit() or int(telegram_user_id) <= 0:
                raise ValueError("Telegram ID должен быть положительным числом")
            for existing in self.people():
                if existing.get("telegram_user_id") == telegram_user_id:
                    raise ValueError("Человек с таким Telegram ID уже есть в этой базе")
        manual_birthday = validate_birthday(manual_birthday)
        saved_birthday = validate_birthday(saved_birthday)
        person_id = new_id()
        person = self._person_defaults(person_id, telegram_user_id,
            account_user_id=self.account_user_id, first_name=first_name,
            last_name=(last_name or "").strip(), username=(username or "").strip().lstrip("@") or None,
            manual_birthday=manual_birthday, saved_birthday=saved_birthday,
            notes=(notes or "").strip(),
            gift_ideas=_list_value(gift_ideas), favorite_things=_list_value(favorite_things))
        self.data["people"][person_id] = person
        self.save()
        return person

    def update_person(self, person_id, **fields):
        person = self.get_person(person_id)
        if not person:
            raise KeyError("Карточка человека не найдена")
        allowed = {"first_name", "last_name", "username", "telegram_user_id", "manual_birthday",
                   "saved_birthday",
                   "notes", "gift_ideas", "favorite_things"}
        unknown = set(fields) - allowed
        if unknown:
            raise ValueError("Нельзя менять поля: " + ", ".join(sorted(unknown)))
        if "first_name" in fields:
            fields["first_name"] = (fields["first_name"] or "").strip()
            if not fields["first_name"]:
                raise ValueError("Укажите имя человека")
        for date_field in ("manual_birthday", "saved_birthday"):
            if date_field in fields:
                fields[date_field] = validate_birthday(fields[date_field])
        if "telegram_user_id" in fields:
            value = fields["telegram_user_id"]
            value = str(value).strip() if value not in (None, "") else None
            if value and (not value.isdigit() or int(value) <= 0):
                raise ValueError("Telegram ID должен быть положительным числом")
            if value and any(p["id"] != person["id"] and p.get("telegram_user_id") == value
                             for p in self.people()):
                raise ValueError("Человек с таким Telegram ID уже есть в этой базе")
            fields["telegram_user_id"] = value
        if "username" in fields:
            fields["username"] = (fields["username"] or "").strip().lstrip("@") or None
        for key in ("last_name", "notes"):
            if key in fields:
                fields[key] = (fields[key] or "").strip()
        for key in ("gift_ideas", "favorite_things"):
            if key in fields:
                fields[key] = _list_value(fields[key])
        person.update(fields)
        self.save()
        return person

    def upsert_person(self, telegram_user_id, **fields):
        """Сохраняет профиль, не перезаписывая поля пользовательской карточки."""
        key = str(telegram_user_id)
        person = self.get_person(key)
        if person is None:
            return self.create_person(fields.pop("first_name", "Пользователь Telegram"),
                                      fields.pop("last_name", ""), telegram_user_id=key, **fields)
        for field in ("first_name", "last_name", "username"):
            if field in fields and fields[field] is not None:
                person[field] = fields[field]
        self.save()
        return person

    def delete_person(self, person_id):
        person = self.get_person(person_id)
        if not person:
            return False
        # События остаются в календаре как несвязанные, пользовательский контент не удаляется.
        for event in self.data["events"].values():
            if event.get("person_id") == person["id"]:
                event["person_id"] = None
        del self.data["people"][person["id"]]
        self.save()
        return True

    def sync_official_birthday(self, telegram_user_id, birthday, status="present"):
        """Изменяет официальную дату только при успешном ответе с датой/без даты."""
        if status == "present":
            birthday = validate_birthday(birthday)
            if birthday is None:
                raise ValueError("Для статуса present нужна дата")
        elif status not in ("success_absent", "network_error", "rpc_error", "api_error",
                            "privacy_unavailable"):
            raise ValueError("Неизвестный результат синхронизации")
        person = self.get_person(telegram_user_id)
        if person is None:
            if status != "present":
                return None
            person = self.create_person("Пользователь Telegram", telegram_user_id=telegram_user_id)
        if status in ("network_error", "rpc_error", "api_error", "privacy_unavailable"):
            return person
        previous = person.get("telegram_birthday")
        if status == "success_absent":
            if previous:
                person["saved_birthday"] = previous
            person["telegram_birthday"] = None
        else:
            person["telegram_birthday"] = birthday
        self.save()
        return person

    def events(self, person_id=None):
        values = list(self.data["events"].values())
        if person_id is not None:
            person = self.get_person(person_id)
            key = person["id"] if person else str(person_id)
            values = [item for item in values if item.get("person_id") == key]
        return sorted(values, key=lambda item: (item["date"], item["title"].casefold()))

    def upsert_event(self, title, event_date, category="other", person_id=None,
                     note="", repeat_yearly=False, event_id=None):
        title = (title or "").strip()
        if not title:
            raise ValueError("Укажите название события")
        event_date = validate_event_date(event_date)
        category = (category or "other").strip()
        if not category:
            raise ValueError("Укажите категорию события")
        person = self.get_person(person_id) if person_id not in (None, "") else None
        if person_id not in (None, "") and not person:
            raise ValueError("Связанная карточка человека не найдена")
        event_id = str(event_id or new_id())
        if event_id in self.data["events"] and self.data["events"][event_id].get("id") != event_id:
            raise ValueError("Некорректный ID события")
        self.data["events"][event_id] = {"id": event_id, "title": title,
            "date": event_date, "category": category,
            "person_id": person["id"] if person else None,
            "telegram_user_id": person.get("telegram_user_id") if person else None,
            "account_user_id": self.account_user_id, "note": (note or "").strip(),
            "repeat_yearly": bool(repeat_yearly)}
        self.save()
        return self.data["events"][event_id]

    def delete_event(self, event_id):
        existed = self.data["events"].pop(str(event_id), None) is not None
        if existed:
            self.save()
        return existed

    def export_backup(self):
        """Возвращает переносимый снимок данных только текущего аккаунта."""
        return {"format": "ayubirthdays-backup", "format_version": 1,
                "account_user_id": self.account_user_id, "data": self.data}

    def import_backup(self, backup):
        """Проверяет резервную копию целиком и безопасно объединяет без дубликатов."""
        if not isinstance(backup, dict) or backup.get("format") != "ayubirthdays-backup" or backup.get("format_version") != 1:
            raise ValueError("Формат резервной копии AyuBirthdays не поддерживается")
        if str(backup.get("account_user_id")) != self.account_user_id:
            raise ValueError("Резервная копия принадлежит другому Telegram-аккаунту")
        incoming = backup.get("data")
        if not isinstance(incoming, dict) or incoming.get("schema_version") != SCHEMA_VERSION or str(incoming.get("account_user_id")) != self.account_user_id:
            raise ValueError("Структура резервной копии повреждена или несовместима")
        people = incoming.get("people")
        events = incoming.get("events")
        if not isinstance(people, dict) or not isinstance(events, dict):
            raise ValueError("В копии отсутствует список карточек или событий")
        staged_people = {}
        seen_tg = set()
        for key, raw in people.items():
            if not isinstance(raw, dict) or str(raw.get("id")) != str(key) or not str(raw.get("first_name", "")).strip():
                raise ValueError("В копии найдена некорректная карточка человека")
            person = dict(raw)
            for field in ("manual_birthday", "saved_birthday", "telegram_birthday"):
                person[field] = validate_birthday(person.get(field))
            tg_id = person.get("telegram_user_id")
            if tg_id not in (None, ""):
                tg_id = str(tg_id)
                if not tg_id.isdigit() or int(tg_id) <= 0 or tg_id in seen_tg:
                    raise ValueError("В копии повторяется или неверно задан Telegram ID")
                seen_tg.add(tg_id)
                person["telegram_user_id"] = tg_id
            person["account_user_id"] = self.account_user_id
            staged_people[str(key)] = person
        staged_events = {}
        for key, raw in events.items():
            if not isinstance(raw, dict) or str(raw.get("id")) != str(key):
                raise ValueError("В копии найдено некорректное событие")
            event = dict(raw)
            event["date"] = validate_event_date(event.get("date"))
            if not str(event.get("title", "")).strip() or not str(event.get("category", "")).strip():
                raise ValueError("У события в копии нет названия или категории")
            if event.get("person_id") and str(event["person_id"]) not in staged_people:
                raise ValueError("Событие связано с отсутствующей карточкой")
            event["account_user_id"] = self.account_user_id
            staged_events[str(key)] = event
        # Merge into a copy first so validation or serialization failures don't partially apply.
        merged = json.loads(json.dumps(self.data))
        existing_tg = {p.get("telegram_user_id"): key for key, p in merged["people"].items()
                       if p.get("telegram_user_id")}
        remap = {}
        added_people = 0
        for key, person in staged_people.items():
            duplicate = existing_tg.get(person.get("telegram_user_id")) if person.get("telegram_user_id") else None
            if duplicate:
                remap[key] = duplicate
                continue
            dest = key if key not in merged["people"] else new_id()
            remap[key] = dest
            person["id"] = dest
            merged["people"][dest] = person
            if person.get("telegram_user_id"):
                existing_tg[person["telegram_user_id"]] = dest
            added_people += 1
        fingerprints = {(e.get("title"), e.get("date"), e.get("category"), e.get("person_id"))
                        for e in merged["events"].values()}
        added_events = 0
        for key, event in staged_events.items():
            event["person_id"] = remap.get(str(event.get("person_id")), event.get("person_id"))
            fingerprint = (event.get("title"), event.get("date"), event.get("category"), event.get("person_id"))
            if fingerprint in fingerprints:
                continue
            dest = key if key not in merged["events"] else new_id()
            event["id"] = dest
            merged["events"][dest] = event
            fingerprints.add(fingerprint)
            added_events += 1
        merged["reminders"].update(incoming.get("reminders", {}) if isinstance(incoming.get("reminders", {}), dict) else {})
        merged["scan"].update(incoming.get("scan", {}) if isinstance(incoming.get("scan", {}), dict) else {})
        if isinstance(incoming.get("settings"), dict):
            merged.setdefault("settings", {}).update(incoming["settings"])
        merged["history"] = list(merged.get("history", [])) + list(incoming.get("history", []))
        self.data = merged
        self.save()
        return {"people": added_people, "events": added_events}


def _list_value(value):
    if value is None:
        return []
    if isinstance(value, str):
        values = value.replace("\n", ",").split(",")
    else:
        values = value
    return list(dict.fromkeys(item.strip() for item in values if str(item).strip()))


# Точка входа плагина
"""Загрузочная точка ExteraGram/AyuGram; основной интерфейс раздела людей и событий."""

import json
import inspect
import os
import traceback
from datetime import date, timedelta

from android.graphics.drawable import GradientDrawable
from android.os import Looper
from android.view import Gravity
from android.widget import Button, EditText, LinearLayout, ScrollView, TextView
from android_utils import OnClickListener, copy_to_clipboard, run_on_ui_thread
from base_plugin import BasePlugin, MenuItemData, MenuItemType
from client_utils import get_last_fragment, get_user_config
from file_utils import ensure_dir_exists, get_plugins_dir
from org.telegram.ui.ActionBar import Theme
from ui.alert import AlertDialogBuilder
from ui.bulletin import BulletinHelper
from ui.settings import Custom as PluginSettingsCustom
from ui.settings import Header as PluginSettingsHeader
from ui.settings import SimpleSettingFactory
from ui.settings import Text as PluginSettingsText


__id__ = "ayubirthdays"
__name__ = "AyuBirthdays"
__description__ = "Локальные карточки людей, дни рождения и важные события"
__author__ = "AyuBirthdays"
__version__ = "0.4.1"
__icon__ = "exteraPlugins/1"
__app_version__ = ">=12.5.1"
__sdk_version__ = ">=1.4.5.0"
__category__ = "tools"


class AyuBirthdaysPlugin(BasePlugin):
    def on_plugin_load(self):
        self._entry_ids = []
        # MAIN_MENU не показывается в части форков/сборок; DRAWER_MENU — отдельная
        # документированная точка входа. Оставляем обе, чтобы callback был доступен.
        menu_types = (("main", getattr(MenuItemType, "MAIN_MENU", None)),
                      ("drawer", getattr(MenuItemType, "DRAWER_MENU", None)))
        for suffix, menu_type in menu_types:
            if menu_type is None:
                self.logger.warning("SDK не предоставляет MenuItemType для входа (%s)", suffix)
                continue
            try:
                item_id = self.add_menu_item(MenuItemData(menu_type=menu_type,
                    text="AyuBirthdays", on_click=self.open_home,
                    icon="calendar", priority=10))
                self._entry_ids.append(item_id)
                self.logger.info("Зарегистрирован вход AyuBirthdays (%s): %s", suffix, item_id)
            except Exception:
                self.logger.exception("Не удалось зарегистрировать вход AyuBirthdays (%s)", suffix)
        self.add_menu_item(MenuItemData(menu_type=MenuItemType.PROFILE_ACTION_MENU,
            text="Добавить в AyuBirthdays", on_click=self.add_from_telegram,
            icon="user_search", priority=10))
        self.add_menu_item(MenuItemData(menu_type=MenuItemType.CHAT_ACTION_MENU,
            text="Добавить в AyuBirthdays", on_click=self.add_from_telegram,
            icon="user_search", priority=10))
        self.logger.info("AyuBirthdays загружен; menu entries=%d", len(self._entry_ids))

    def create_settings(self):
        """Главная страница и вложенные экраны на поддерживаемом settings API SDK."""
        self.logger.info("create_settings: построение главной страницы AyuBirthdays")
        context = {}
        try:
            store = self._store(context)
        except Exception as error:
            self._log_full_exception("Не удалось открыть локальное хранилище", error)
            return [PluginSettingsHeader(text="AyuBirthdays"),
                    PluginSettingsText(text="Не удалось открыть хранилище",
                                       subtext=str(error))]
        try:
            # Здесь собираются только dataclass-настройки SDK. Android View создаёт
            # SimpleSettingFactory позже, когда SDK передаст ему актуальный Context.
            return self._home_settings(context, store)
        except Exception as error:
            self._log_full_exception("Не удалось собрать список настроек", error)
            return [PluginSettingsHeader(text="AyuBirthdays"),
                    PluginSettingsText(text="Не удалось построить настройки",
                                       subtext=str(error))]

    def _home_settings(self, context, store):
        today = date.today()
        next_dates = self._upcoming_dates(store, today, 30)[:3]
        subtitle = "%d человек · %d событий" % (len(store.people()), len(store.events()))
        if next_dates:
            subtitle += "\nБлижайшее: " + " · ".join(
                "%s %s" % (item[0].strftime("%d.%m"), item[1]) for item in next_dates)
        return [
            self._factory_setting("home"),
            PluginSettingsHeader(text="Быстрый доступ"),
            self._page_link("Календарь", "calendar", "Сетка месяца и события по дням",
                            lambda: self._calendar_page(context, store, today.year, today.month)),
            self._page_link("Люди", "msg_contacts", "%d карточек" % len(store.people()),
                            lambda: self._people_page(context, store)),
            self._page_link("События", "msg_calendar", "%d записей" % len(store.events()),
                            lambda: self._events_page(context, store)),
            self._page_link("Напоминания", "msg_notifications", "Ближайшие даты внутри плагина",
                            lambda: self._reminders_page(context, store)),
            PluginSettingsHeader(text="Действия"),
            self._page_link("Добавить человека", "msg_addcontact",
                            "Создать локальную карточку",
                            lambda: self._person_form_page(context, store)),
            self._page_link("Создать событие", "msg_add",
                            "Важная дата с категорией и повтором",
                            lambda: self._event_form_page(context, store)),
            self._page_link("Резервная копия", "msg_backup",
                            "Экспорт и восстановление JSON",
                            lambda: self._backup_page(context, store)),
            self._page_link("Настройки", "msg_settings",
                            "Горизонт ближайших дат",
                            lambda: self._settings_page(context, store)),
        ]

    def _page_link(self, title, icon, subtext, page):
        def create_page():
            self.logger.info("create_sub_fragment: экран='%s' factory вызвана", title)
            try:
                result = page()
                self.logger.info("create_sub_fragment: экран='%s' factory завершена", title)
                return result
            except Exception as error:
                self._log_full_exception(
                    "create_sub_fragment: экран='%s' завершилась ошибкой" % title, error)
                return [PluginSettingsHeader(text=title),
                        PluginSettingsText(text="Не удалось открыть экран",
                                           subtext=str(error))]
        return PluginSettingsText(text=title, icon=icon, subtext=subtext,
                                  create_sub_fragment=create_page)

    def _factory_setting(self, screen_id):
        """Factory is cached per plugin/screen; callback captures no Android Context."""
        factories = getattr(self, "_settings_factories", None)
        if factories is None:
            factories = {}
            self._settings_factories = factories
        factory = factories.get(screen_id)
        if factory is None:
            def create_view(context, list_view, current_account, class_guid, resources_provider):
                self.logger.info("SimpleSettingFactory.create_view: экран=%s context=%s account=%s",
                    screen_id, self._runtime_class_name(context), current_account)
                try:
                    return self._create_settings_view(screen_id, context, current_account)
                except Exception as error:
                    self._log_full_exception(
                        "SimpleSettingFactory.create_view: экран=%s не создан" % screen_id,
                        error)
                    if context is None or not callable(getattr(context, "getResources", None)):
                        # Без Context SDK невозможно построить даже диагностическую Android View.
                        return None
                    return self._factory_error_view(context, error)

            def bind_view(view, item, divider, adapter, list_view):
                self.logger.info("SimpleSettingFactory.bind_view: экран=%s", screen_id)

            factory = SimpleSettingFactory(create_view, bind_view, is_clickable=False,
                                           is_shadow=False)
            factories[screen_id] = factory
            self.logger.info("Зарегистрирована SimpleSettingFactory для экрана=%s", screen_id)
        return PluginSettingsCustom(factory=factory.instance.java)

    def _create_settings_view(self, screen_id, android_context, current_account):
        """Вызывается только SDK factory callback с Android Context от settings host."""
        if android_context is None or not callable(getattr(android_context, "getResources", None)):
            raise RuntimeError("SDK SimpleSettingFactory передал недействительный Android Context")
        account_context = self._account_context({"account": current_account})
        render_context = dict(account_context)
        render_context["_android_context"] = android_context
        store = self._store(account_context)
        if screen_id == "home":
            today = date.today()
            subtitle = "%d человек · %d событий" % (len(store.people()), len(store.events()))
            next_dates = self._upcoming_dates(store, today, 30)[:3]
            if next_dates:
                subtitle += "\nБлижайшее: " + " · ".join(
                    "%s %s" % (item[0].strftime("%d.%m"), item[1]) for item in next_dates)
            return self._hero_card(render_context, "AyuBirthdays", subtitle)

        activity = self._activity(render_context)
        root = self._column(activity, 12)
        if screen_id == "calendar":
            today = date.today()
            self._render_calendar(root, render_context, store, today.year, today.month,
                                  today.day)
        elif screen_id == "people":
            self._render_people(root, render_context, store)
        elif screen_id == "person_form":
            self._render_person_form(root, render_context, store,
                on_cancel=lambda: self._render_people(root, render_context, store))
        elif screen_id == "events":
            self._render_events(root, render_context, store)
        elif screen_id == "event_form":
            self._render_event_form(root, render_context, store,
                on_cancel=lambda: self._render_events(root, render_context, store))
        elif screen_id == "reminders":
            self._render_reminders(root, render_context, store)
        elif screen_id == "backup":
            backup = self._backup_content(render_context, store)
            while backup.getChildCount():
                child = backup.getChildAt(0)
                backup.removeViewAt(0)
                root.addView(child, LinearLayout.LayoutParams(-1, -2))
        elif screen_id == "settings":
            def render_form():
                self._render_edit_screen(root, render_context, "Настройки", [
                    ("reminder_days", "Показывать события на дней вперёд",
                     str(store.data.get("settings", {}).get("reminder_days", 7)), False)],
                    lambda values: self._save_settings_screen(
                        root, render_context, store, values), render_form)
            render_form()
        else:
            raise RuntimeError("Неизвестный settings экран: %s" % screen_id)

        scroll = ScrollView(android_context)
        scroll.setFillViewport(True)
        scroll.addView(root)
        return scroll

    def _factory_error_view(self, context, error):
        """Показывает ошибку внутри factory view, не маскируя её под storage error."""
        view = LinearLayout(context)
        view.setOrientation(LinearLayout.VERTICAL)
        view.setPadding(24, 24, 24, 24)
        label = TextView(context)
        label.setText("Не удалось создать экран AyuBirthdays: %s" % error)
        label.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteBlackText))
        view.addView(label, LinearLayout.LayoutParams(-1, -2))
        return view

    def _log_full_exception(self, message, error):
        """Пишет traceback построчно, чтобы logcat не терял конец длинной записи."""
        self.logger.exception("%s: %s", message, error)
        for line in traceback.format_exc().rstrip().splitlines():
            self.logger.error("%s", line)

    def _hero_card(self, context, title, subtitle):
        activity = self._activity(context)
        density = activity.getResources().getDisplayMetrics().density
        card = LinearLayout(activity)
        card.setOrientation(LinearLayout.VERTICAL)
        pad = int(18 * density)
        card.setPadding(pad, pad, pad, pad)
        background = GradientDrawable()
        background.setColor(Theme.getColor(Theme.key_windowBackgroundWhite))
        background.setCornerRadius(18 * density)
        background.setStroke(max(1, int(density)),
                             Theme.getColor(Theme.key_windowBackgroundWhiteGrayText))
        card.setBackground(background)
        heading = TextView(activity)
        heading.setText(title)
        heading.setTextSize(22)
        heading.setTypeface(None, 1)
        heading.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteBlackText))
        detail = TextView(activity)
        detail.setText(subtitle)
        detail.setTextSize(14)
        detail.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteGrayText))
        card.addView(heading, LinearLayout.LayoutParams(-1, -2))
        detail_pad = int(6 * density)
        detail.setPadding(0, detail_pad, 0, 0)
        card.addView(detail, LinearLayout.LayoutParams(-1, -2))
        return card

    def _surface(self, activity, radius=12):
        density = activity.getResources().getDisplayMetrics().density
        background = GradientDrawable()
        background.setColor(Theme.getColor(Theme.key_windowBackgroundWhite))
        background.setCornerRadius(radius * density)
        background.setStroke(max(1, int(density)),
                             Theme.getColor(Theme.key_windowBackgroundWhiteGrayText))
        return background

    @staticmethod
    def _add_settings_custom(view):
        return PluginSettingsCustom(view=view)

    def _refresh_settings(self):
        """Обновляет маркер данных, не уничтожая открытый экран/его callback-и."""
        try:
            self._ui_revision = getattr(self, "_ui_revision", 0) + 1
            self.set_setting("_ui_refresh_nonce", str(self._ui_revision), reload_settings=False)
        except Exception:
            self.logger.exception("Не удалось обновить маркер настроек")

    @staticmethod
    def _upcoming_dates(store, today, days_ahead):
        until = today + timedelta(days=days_ahead)
        result = []
        for person in store.people():
            birthday = display_birthday(person)
            if not birthday:
                continue
            year = today.year
            while True:
                try:
                    occurrence = date(year, birthday["month"], birthday["day"])
                except ValueError:
                    year += 1
                    continue
                if occurrence >= today:
                    break
                year += 1
            if occurrence <= until:
                label = (person.get("first_name", "") + " " +
                         person.get("last_name", "")).strip()
                result.append((occurrence, label, "person", person["id"]))
        for event in store.events():
            original = date.fromisoformat(event["date"])
            occurrence = original
            if event.get("repeat_yearly"):
                year = today.year
                while True:
                    try:
                        occurrence = date(year, original.month, original.day)
                    except ValueError:
                        year += 1
                        continue
                    if occurrence >= today:
                        break
                    year += 1
            if today <= occurrence <= until:
                result.append((occurrence, event["title"], "event", event["id"]))
        return sorted(result, key=lambda item: (item[0], item[1].casefold()))

    @staticmethod
    def _column(activity, pad=0):
        layout = LinearLayout(activity)
        layout.setOrientation(LinearLayout.VERTICAL)
        if pad:
            density = activity.getResources().getDisplayMetrics().density
            edge = int(pad * density)
            layout.setPadding(edge, edge, edge, edge)
        return layout

    @staticmethod
    def _label(activity, text, secondary=False, size=16):
        view = TextView(activity)
        view.setText(text)
        view.setTextSize(size)
        key = (Theme.key_windowBackgroundWhiteGrayText if secondary else
               Theme.key_windowBackgroundWhiteBlackText)
        view.setTextColor(Theme.getColor(key))
        return view

    def _button(self, activity, title, action, secondary=False):
        button = Button(activity)
        button.setText(title)
        button.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteBlackText))
        button.setBackground(self._surface(activity, 12))
        self._set_action_listener(button, title, action)
        return button

    def _set_action_listener(self, view, label, action):
        """Подключает Android click callback с UI dispatch и диагностикой."""
        def on_click(clicked_view):
            self.logger.info("Нажатие UI: %s", label)
            def execute():
                try:
                    action()
                    self.logger.info("Действие UI завершено: %s", label)
                except Exception as error:
                    self.logger.exception("Ошибка действия UI: %s", label)
                    try:
                        BulletinHelper.show_error("Не удалось выполнить «%s»: %s" %
                                                  (label, error))
                    except Exception:
                        self.logger.exception("Не удалось показать ошибку действия UI")
            try:
                run_on_ui_thread(execute)
            except Exception:
                self.logger.exception("Не удалось запланировать действие UI: %s", label)
        listener = OnClickListener(on_click)
        view.setOnClickListener(listener)

    def _guard_dialog_action(self, label, action):
        def guarded(*args):
            self.logger.info("Действие диалога: %s", label)
            try:
                result = action(*args)
                self.logger.info("Действие диалога завершено: %s", label)
                return result
            except Exception as error:
                self.logger.exception("Ошибка действия диалога: %s", label)
                try:
                    BulletinHelper.show_error("Не удалось выполнить «%s»: %s" %
                                              (label, error))
                except Exception:
                    self.logger.exception("Не удалось показать ошибку диалога")
                return None
        return guarded

    def _card(self, activity, title, subtitle="", action=None):
        density = activity.getResources().getDisplayMetrics().density
        card = self._column(activity, 14)
        card.setBackground(self._surface(activity, 16))
        card.setElevation(2 * density)
        card.addView(self._label(activity, title, size=16),
                     LinearLayout.LayoutParams(-1, -2))
        if subtitle:
            extra = self._label(activity, subtitle, secondary=True, size=13)
            extra_pad = int(4 * density)
            extra.setPadding(0, extra_pad, 0, 0)
            card.addView(extra, LinearLayout.LayoutParams(-1, -2))
        if action:
            self._set_action_listener(card, title, action)
        return card

    def _screen(self, context, title, screen_id, store=None, allow_home=True):
        """Returns SDK rows; the Android View is deferred to SimpleSettingFactory."""
        items = [PluginSettingsHeader(text=title)]
        if store is not None and allow_home:
            items.append(self._page_link("⌂ Главная", "msg_home", "Вернуться к разделам",
                lambda: self._home_settings(context, store)))
        items.append(self._factory_setting(screen_id))
        return items

    def _people_page(self, context, store):
        return self._screen(context, "Люди", "people", store)

    def _person_form_page(self, context, store):
        return self._screen(context, "Новый человек", "person_form", store,
                            allow_home=False)

    def _render_people(self, root, context, store, query=""):
        root.removeAllViews()
        activity = self._activity(context)
        query_box = EditText(activity)
        query_box.setSingleLine(True)
        query_box.setHint("Поиск по имени или username")
        query_box.setText(query)
        self._apply_theme_to_edit_text(query_box)
        root.addView(query_box, LinearLayout.LayoutParams(-1, -2))
        result_list = self._column(activity)
        root.addView(result_list, LinearLayout.LayoutParams(-1, -2))

        def display_results(search):
            result_list.removeAllViews()
            search = (search or "").strip().casefold()
            upcoming = {item[3]: item[0] for item in self._upcoming_dates(store, date.today(), 366)
                        if item[2] == "person"}
            people = [person for person in store.people()
                      if search in (person.get("first_name", "") + " " +
                                    person.get("last_name", "") + " " +
                                    (person.get("username") or "")).casefold()]
            for person in people:
                birthday = display_birthday(person)
                age = age_on(birthday) if birthday and birthday.get("year") else None
                detail = format_birthday(birthday)
                if age is not None:
                    detail += " · %d лет" % age
                if person["id"] in upcoming:
                    detail += " · через %d дн." % (upcoming[person["id"]] - date.today()).days
                label = (person.get("first_name", "") + " " +
                         person.get("last_name", "")).strip()
                result_list.addView(self._card(activity, label, detail,
                    lambda selected=person: self._render_person_detail(
                        root, context, store, selected["id"])),
                    LinearLayout.LayoutParams(-1, -2))
            if not people:
                result_list.addView(self._label(activity, "Ничего не найдено", True),
                                    LinearLayout.LayoutParams(-1, -2))

        root.addView(self._button(activity, "Найти", lambda: display_results(str(query_box.getText()))),
                     LinearLayout.LayoutParams(-1, -2))
        root.addView(self._button(activity, "＋ Добавить человека",
            lambda: self._render_person_form(root, context, store), secondary=True),
            LinearLayout.LayoutParams(-1, -2))
        display_results(query)

    def _render_person_detail(self, root, context, store, person_id, on_back=None):
        person = store.get_person(person_id)
        if not person:
            self._render_people(root, context, store)
            return
        root.removeAllViews()
        activity = self._activity(context)
        root.addView(self._button(activity, "‹ К списку людей",
            on_back or (lambda: self._render_people(root, context, store))),
            LinearLayout.LayoutParams(-1, -2))
        name = (person.get("first_name", "") + " " + person.get("last_name", "")).strip()
        birthday = display_birthday(person)
        age = age_on(birthday) if birthday and birthday.get("year") else None
        date_text = format_birthday(birthday)
        if age is not None:
            date_text += " · %d лет" % age
        details = ["Официальная Telegram: " + format_birthday(person.get("telegram_birthday")),
                   "Ручная дата: " + format_birthday(person.get("manual_birthday")),
                   "Сохранённая: " + format_birthday(person.get("saved_birthday")),
                   "Заметки: " + (person.get("notes") or "—"),
                   "Подарки: " + (", ".join(person.get("gift_ideas", [])) or "—"),
                   "Любимые вещи: " + (", ".join(person.get("favorite_things", [])) or "—")]
        root.addView(self._card(activity, name, "День рождения · " + date_text),
                     LinearLayout.LayoutParams(-1, -2))
        for line in details:
            root.addView(self._card(activity, line), LinearLayout.LayoutParams(-1, -2))
        linked = store.events(person["id"])
        root.addView(self._label(activity, "Связанные события · %d" % len(linked)),
                     LinearLayout.LayoutParams(-1, -2))
        for event in linked:
            root.addView(self._card(activity, event["title"], event["date"],
                lambda selected=event: self._render_event_detail(
                    root, context, store, selected["id"],
                    on_back=lambda: self._render_person_detail(
                        root, context, store, person_id))), LinearLayout.LayoutParams(-1, -2))
        root.addView(self._button(activity, "Редактировать",
            lambda: self._render_person_form(root, context, store, person["id"])),
            LinearLayout.LayoutParams(-1, -2))
        root.addView(self._button(activity, "＋ Добавить событие",
            lambda: self._render_event_form(root, context, store, person["id"])),
            LinearLayout.LayoutParams(-1, -2))
        root.addView(self._button(activity, "Удалить карточку",
            lambda: self._delete_person_inline(root, context, store, person["id"])),
            LinearLayout.LayoutParams(-1, -2))

    def _delete_person_inline(self, root, context, store, person_id):
        builder = AlertDialogBuilder(self._activity(context))
        builder.set_title("Удалить карточку?")
        builder.set_message("Связанные события останутся без привязки.")
        def remove(dialog, which):
            store.delete_person(person_id)
            dialog.dismiss()
            self._refresh_settings()
            self._render_people(root, context, store)
        builder.set_positive_button("Удалить",
                                    self._guard_dialog_action("Удалить карточку", remove))
        builder.set_negative_button("Отмена", lambda dialog, which: dialog.dismiss())
        builder.show()

    def _render_person_form(self, root, context, store, person_id=None, on_cancel=None):
        person = store.get_person(person_id) if person_id else None
        fields = [
            ("first_name", "Имя", (person or {}).get("first_name", ""), False),
            ("last_name", "Фамилия", (person or {}).get("last_name", ""), False),
            ("telegram_user_id", "Telegram ID", (person or {}).get("telegram_user_id") or "", False),
            ("username", "Username", (person or {}).get("username") or "", False),
            ("birthday", "Ручная дата · ДД.ММ или ДД.ММ.ГГГГ",
             format_birthday((person or {}).get("manual_birthday"))
             if (person or {}).get("manual_birthday") else "", False),
            ("saved_birthday", "Сохранённая дата · ДД.ММ или ДД.ММ.ГГГГ",
             format_birthday((person or {}).get("saved_birthday"))
             if (person or {}).get("saved_birthday") else "", False),
            ("notes", "Личные заметки", (person or {}).get("notes", ""), True),
            ("gift_ideas", "Идеи подарков · через запятую",
             ", ".join((person or {}).get("gift_ideas", [])), True),
            ("favorite_things", "Любимые вещи · через запятую",
             ", ".join((person or {}).get("favorite_things", [])), True),
        ]
        def save(values):
            data = {"last_name": values["last_name"],
                    "telegram_user_id": values["telegram_user_id"],
                    "username": values["username"],
                    "manual_birthday": parse_birthday(values["birthday"]),
                    "saved_birthday": parse_birthday(values["saved_birthday"]),
                    "notes": values["notes"], "gift_ideas": values["gift_ideas"],
                    "favorite_things": values["favorite_things"]}
            if person:
                store.update_person(person["id"], first_name=values["first_name"], **data)
                saved = person["id"]
            else:
                created = store.create_person(values["first_name"], **data)
                saved = created["id"]
            self._refresh_settings()
            BulletinHelper.show_success("Карточка сохранена")
            self._render_person_detail(root, context, store, saved)
        self._render_edit_screen(root, context, "Карточка человека", fields, save,
            on_cancel or (lambda: self._render_person_detail(root, context, store, person["id"])
            if person else self._render_people(root, context, store)))

    def _render_edit_screen(self, root, context, title, fields, on_save, on_cancel, extras=None):
        root.removeAllViews()
        activity = self._activity(context)
        controls = {}
        original_values = {key: value or "" for key, label, value, multiline in fields}
        root.addView(self._label(activity, title, size=20), LinearLayout.LayoutParams(-1, -2))
        if on_cancel is not None:
            root.addView(self._button(activity, "‹ Назад", lambda: self._request_form_cancel(
                context, controls, original_values, on_cancel)),
                         LinearLayout.LayoutParams(-1, -2))
        for key, label, value, multiline in fields:
            root.addView(self._label(activity, label, secondary=True, size=13),
                         LinearLayout.LayoutParams(-1, -2))
            control = EditText(activity)
            control.setSingleLine(not multiline)
            if multiline:
                control.setMinLines(3)
            control.setText(value or "")
            self._apply_theme_to_edit_text(control)
            root.addView(control, LinearLayout.LayoutParams(-1, -2))
            controls[key] = control
        if extras:
            extras(root, controls)
        def submit():
            try:
                on_save({key: str(control.getText()) for key, control in controls.items()})
            except Exception as error:
                self.logger.exception("Не удалось сохранить форму '%s'", title)
                BulletinHelper.show_error(str(error))
        root.addView(self._button(activity, "Сохранить", submit),
                     LinearLayout.LayoutParams(-1, -2))

    def _request_form_cancel(self, context, controls, original_values, on_cancel):
        changed = any(str(controls[key].getText()) != str(original_values[key])
                      for key in controls)
        if not changed:
            on_cancel()
            return
        builder = AlertDialogBuilder(self._activity(context))
        builder.set_title("Отменить изменения?")
        builder.set_message("Введённые данные формы будут потеряны.")
        builder.set_positive_button("Отменить изменения", self._guard_dialog_action(
            "Подтвердить отмену формы", lambda dialog, which:
                (dialog.dismiss(), on_cancel())))
        builder.set_negative_button("Продолжить редактирование",
                                    lambda dialog, which: dialog.dismiss())
        builder.show()

    def _calendar_page(self, context, store, year, month):
        return self._screen(context, "Календарь", "calendar", store)

    def _render_calendar(self, root, context, store, year, month, selected_day):
        root.removeAllViews()
        activity = self._activity(context)
        density = activity.getResources().getDisplayMetrics().density
        month_names = ("", "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
                       "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь")
        nav = LinearLayout(activity)
        nav.setGravity(Gravity.CENTER_VERTICAL)
        previous = self._button(activity, "‹", lambda: self._shift_calendar(
            root, context, store, year, month, -1), True)
        following = self._button(activity, "›", lambda: self._shift_calendar(
            root, context, store, year, month, 1), True)
        nav.addView(previous, LinearLayout.LayoutParams(0, -2, 1.0))
        nav.addView(self._label(activity, "%s %d" % (month_names[month], year), size=20),
                    LinearLayout.LayoutParams(0, -2, 5.0))
        nav.addView(following, LinearLayout.LayoutParams(0, -2, 1.0))
        root.addView(nav, LinearLayout.LayoutParams(-1, -2))
        weekday_row = LinearLayout(activity)
        weekdays = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")
        for day_name in weekdays:
            cell = self._label(activity, day_name, True, 12)
            cell.setGravity(Gravity.CENTER)
            weekday_row.addView(cell, LinearLayout.LayoutParams(0, int(34 * density), 1.0))
        root.addView(weekday_row, LinearLayout.LayoutParams(-1, -2))
        occurrences = month_occurrences(store.people(), store.events(), year, month)
        by_day = {}
        for item in occurrences:
            by_day.setdefault(item["day"], []).append(item)
        root.addView(self._label(activity, "🎂 день рождения   ◆ событие", True, 12),
                     LinearLayout.LayoutParams(-1, -2))
        grid = calendar_grid(year, month)
        for week in grid:
            row = LinearLayout(activity)
            for day in week:
                cell = TextView(activity)
                cell.setGravity(Gravity.CENTER)
                cell.setTextSize(15)
                cell.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteBlackText))
                cell.setBackground(self._surface(activity, 10))
                if day:
                    marks = "\n" + (("🎂" if any(x["kind"] == "person" for x in by_day.get(day, [])) else "") +
                                      ("◆" if any(x["kind"] == "event" for x in by_day.get(day, [])) else ""))
                    if day == date.today().day and (year, month) == (date.today().year, date.today().month):
                        cell.setTypeface(None, 1)
                    cell.setText("%d%s" % (day, marks))
                    self._set_action_listener(cell, "Календарная дата %02d.%02d.%04d" %
                        (day, month, year), lambda chosen=day: self._render_calendar_details(
                            root, context, store, year, month, chosen, by_day.get(chosen, [])))
                else:
                    cell.setText("")
                cell.setPadding(0, int(4 * density), 0, int(4 * density))
                row.addView(cell, LinearLayout.LayoutParams(0, int(48 * density), 1.0))
            root.addView(row, LinearLayout.LayoutParams(-1, -2))
        detail = self._column(activity)
        detail.setTag("ayubirthdays_calendar_detail")
        root.addView(detail, LinearLayout.LayoutParams(-1, -2))
        self._render_calendar_details(root, context, store, year, month, selected_day,
                                      by_day.get(selected_day, []))

    def _shift_calendar(self, root, context, store, year, month, delta):
        month += delta
        if month < 1:
            month, year = 12, year - 1
        elif month > 12:
            month, year = 1, year + 1
        self._render_calendar(root, context, store, year, month, 1)

    def _render_calendar_details(self, root, context, store, year, month, day, occurrences):
        detail = root.findViewWithTag("ayubirthdays_calendar_detail")
        if detail is None:
            return
        detail.removeAllViews()
        activity = self._activity(context)
        detail.addView(self._label(activity, "%02d.%02d.%04d" % (day, month, year), size=18),
                       LinearLayout.LayoutParams(-1, -2))
        if not occurrences:
            detail.addView(self._label(activity, "На эту дату записей нет", True),
                           LinearLayout.LayoutParams(-1, -2))
        for item in occurrences:
            title = ("🎂 " if item["kind"] == "person" else "◆ ") + item["label"]
            source = ("Ручная дата" if item["source"] == "manual" else
                      "Сохранённая дата" if item["source"] == "saved" else
                      "Telegram" if item["source"] == "telegram" else item["source"])
            detail.addView(self._card(activity, title, source,
                lambda selected=item: self._render_person_detail(
                    root, context, store, selected["id"],
                    on_back=lambda: self._render_calendar(root, context, store, year, month, day))
                if selected["kind"] == "person" else self._render_event_detail(
                    root, context, store, selected["id"],
                    on_back=lambda: self._render_calendar(root, context, store, year, month, day))),
                LinearLayout.LayoutParams(-1, -2))

    def _events_page(self, context, store):
        return self._screen(context, "События", "events", store)

    def _event_form_page(self, context, store):
        return self._screen(context, "Новое событие", "event_form", store,
                            allow_home=False)

    def _render_events(self, root, context, store):
        root.removeAllViews()
        activity = self._activity(context)
        root.addView(self._button(activity, "＋ Создать событие",
            lambda: self._render_event_form(root, context, store)), LinearLayout.LayoutParams(-1, -2))
        events = store.events()
        if not events:
            root.addView(self._card(activity, "Пока нет событий",
                "Добавьте важную дату или событие."), LinearLayout.LayoutParams(-1, -2))
        for event in events:
            person = store.get_person(event.get("person_id")) if event.get("person_id") else None
            linked = (" · " + person["first_name"]) if person else ""
            repeated = " · ежегодно" if event.get("repeat_yearly") else ""
            root.addView(self._card(activity, event["title"], "%s · %s%s%s" %
                (event["date"], event["category"], linked, repeated),
                lambda selected=event: self._render_event_detail(
                    root, context, store, selected["id"])), LinearLayout.LayoutParams(-1, -2))

    def _render_event_detail(self, root, context, store, event_id, on_back=None):
        event = store.data["events"].get(str(event_id))
        if not event:
            self._render_events(root, context, store)
            return
        activity = self._activity(context)
        root.removeAllViews()
        root.addView(self._button(activity, "‹ К событиям",
            on_back or (lambda: self._render_events(root, context, store))),
            LinearLayout.LayoutParams(-1, -2))
        person = store.get_person(event.get("person_id")) if event.get("person_id") else None
        root.addView(self._card(activity, event["title"],
            "%s · %s%s" % (event["date"], event["category"],
             " · ежегодно" if event["repeat_yearly"] else "")), LinearLayout.LayoutParams(-1, -2))
        if person:
            root.addView(self._card(activity, "Связанный человек", person["first_name"],
                lambda: self._render_person_detail(root, context, store, person["id"],
                    on_back=lambda: self._render_event_detail(
                        root, context, store, event_id))),
                LinearLayout.LayoutParams(-1, -2))
        root.addView(self._card(activity, "Заметка", event.get("note") or "—"),
                     LinearLayout.LayoutParams(-1, -2))
        root.addView(self._button(activity, "Редактировать",
            lambda: self._render_event_form(root, context, store, event_id=event_id)),
            LinearLayout.LayoutParams(-1, -2))
        root.addView(self._button(activity, "Удалить событие",
            lambda: self._delete_event_inline(root, context, store, event_id)),
            LinearLayout.LayoutParams(-1, -2))

    def _delete_event_inline(self, root, context, store, event_id):
        builder = AlertDialogBuilder(self._activity(context))
        builder.set_title("Удалить событие?")
        builder.set_positive_button("Удалить", self._guard_dialog_action(
            "Удалить событие", lambda dialog, which: self._confirm_delete_event(
                dialog, root, context, store, event_id)))
        builder.set_negative_button("Отмена", lambda dialog, which: dialog.dismiss())
        builder.show()

    def _confirm_delete_event(self, dialog, root, context, store, event_id):
        store.delete_event(event_id)
        dialog.dismiss()
        self._refresh_settings()
        self._render_events(root, context, store)

    def _render_event_form(self, root, context, store, person_id=None, event_id=None, on_cancel=None):
        event = store.data["events"].get(str(event_id)) if event_id else None
        people = store.people()
        selected_person = [person_id or (event or {}).get("person_id")]
        fields = [("title", "Название", (event or {}).get("title", ""), False),
                  ("date", "Дата · ГГГГ-ММ-ДД", (event or {}).get("date", ""), False),
                  ("category", "Категория", (event or {}).get("category", "other"), False),
                  ("note", "Заметка", (event or {}).get("note", ""), True),
                  ("repeat_yearly", "Ежегодно · да/нет", "да" if (event or {}).get("repeat_yearly") else "нет", False)]
        def add_person_picker(view, controls):
            activity = self._activity(context)
            current = store.get_person(selected_person[0]) if selected_person[0] else None
            selected_label = self._card(activity, "Связанный человек",
                current["first_name"] if current else "Без привязки")
            view.addView(selected_label, LinearLayout.LayoutParams(-1, -2))
            def choose_person():
                picker = AlertDialogBuilder(activity)
                picker.set_title("Связать с человеком")
                choices = ["Без привязки"] + [p["first_name"] for p in people]
                def selected(dialog, index):
                    selected_person[0] = people[index - 1]["id"] if index else None
                    selected_label.getChildAt(1).setText(
                        people[index - 1]["first_name"] if index else "Без привязки")
                    dialog.dismiss()
                picker.set_items(choices, self._guard_dialog_action(
                    "Связать событие с человеком", selected))
                picker.set_negative_button("Отмена", lambda dialog, which: dialog.dismiss())
                picker.show()
            view.addView(self._button(activity, "Выбрать человека", choose_person),
                         LinearLayout.LayoutParams(-1, -2))
        def save(values):
            repeated = values["repeat_yearly"].strip().casefold() in ("да", "д", "yes", "y", "true", "1")
            store.upsert_event(values["title"], values["date"], values["category"],
                selected_person[0], values["note"], repeated,
                event_id=event["id"] if event else None)
            self._refresh_settings()
            BulletinHelper.show_success("Событие сохранено")
            self._render_events(root, context, store)
        self._render_edit_screen(root, context, "Событие", fields, save,
            on_cancel or (lambda: self._render_event_detail(root, context, store, event["id"])
            if event else self._render_events(root, context, store)), extras=add_person_picker)

    def _reminders_page(self, context, store):
        return self._screen(context, "Ближайшие даты", "reminders", store)

    def _settings_page(self, context, store):
        return self._screen(context, "Настройки", "settings", store, allow_home=False)

    def _save_settings_screen(self, root, context, store, values):
        days = int(values["reminder_days"])
        if not 0 <= days <= 365:
            raise ValueError("Укажите число от 0 до 365")
        store.data.setdefault("settings", {})["reminder_days"] = days
        store.save()
        self._refresh_settings()
        BulletinHelper.show_success("Настройки сохранены")

    def _backup_page(self, context, store):
        return self._screen(context, "Резервная копия", "backup", store,
                            allow_home=False)

    def _backup_content(self, context, store):
        activity = self._activity(context)
        root = self._column(activity, 12)
        root.addView(self._card(activity, "Резервная копия",
            "JSON включает карточки, даты, события и настройки."), LinearLayout.LayoutParams(-1, -2))
        root.addView(self._button(activity, "Копировать резервную копию",
            lambda: self.export_backup(context, store)),
            LinearLayout.LayoutParams(-1, -2))
        root.addView(self._label(activity, "Восстановление", size=18), LinearLayout.LayoutParams(-1, -2))
        editor = EditText(activity)
        editor.setHint("Вставьте JSON резервной копии")
        editor.setSingleLine(False)
        editor.setMinLines(6)
        self._apply_theme_to_edit_text(editor)
        root.addView(editor, LinearLayout.LayoutParams(-1, -2))
        root.addView(self._button(activity, "Восстановить данные", lambda: self._restore_backup_inline(
            context, store, str(editor.getText()))), LinearLayout.LayoutParams(-1, -2))
        return root

    def _restore_backup_inline(self, context, store, raw):
        try:
            result = store.import_backup(json.loads(raw))
            self._refresh_settings()
            BulletinHelper.show_success("Добавлено карточек: %d · событий: %d" %
                                        (result["people"], result["events"]))
        except Exception as error:
            self.logger.exception("Не удалось восстановить резервную копию")
            BulletinHelper.show_error(str(error))

    def _open_from_plugin_settings(self, view):
        self.logger.info("Вход из настроек плагина; актуальный Fragment будет разрешён при открытии")
        self.open_home({})

    def _store(self, context):
        account = context.get("account") if context else None
        config = get_user_config(account) if account is not None else get_user_config()
        current = config.getCurrentUser() if config else None
        if current is None or int(current.id) <= 0:
            raise RuntimeError("Не удалось определить Telegram ID активного аккаунта")
        account_id = str(int(current.id))
        root = os.path.join(get_plugins_dir(), "ayubirthdays", account_id)
        ensure_dir_exists(root)
        return LocalStore(os.path.join(root, "data.json"), account_id)

    @staticmethod
    def _runtime_class_name(value):
        if value is None:
            return "<нет>"
        try:
            return str(value.getClass().getName())
        except Exception:
            return type(value).__name__

    def _resolve_live_activity(self, source):
        """Получает и валидирует Activity только для текущей операции создания UI."""
        try:
            on_main_thread = Looper.myLooper() == Looper.getMainLooper()
        except Exception as error:
            self.logger.exception("Activity lookup [%s]: не удалось проверить UI thread", source)
            raise RuntimeError("Не удалось определить UI-поток Android: %s" % error)
        if not on_main_thread:
            self.logger.error("Activity lookup [%s]: callback пришёл не из главного UI-потока", source)
            raise RuntimeError("Экран AyuBirthdays можно создать только в UI-потоке")

        try:
            fragment = get_last_fragment()
        except Exception as error:
            self.logger.exception("Activity lookup [%s]: get_last_fragment() завершился ошибкой", source)
            raise RuntimeError("SDK не смог получить текущий Fragment: %s" % error)

        fragment_class = self._runtime_class_name(fragment)
        self.logger.info("Activity lookup [%s]: get_last_fragment() -> %s",
                         source, fragment_class)
        if fragment is None:
            self.logger.error("Activity lookup [%s]: get_last_fragment() вернул None", source)
            raise RuntimeError("SDK не вернул текущий Fragment")

        for method_name, invalid_value, reason in (
                ("isAdded", False, "Fragment больше не добавлен"),
                ("isDetached", True, "Fragment отсоединён"),
                ("isRemoving", True, "Fragment удаляется")):
            try:
                method = getattr(fragment, method_name, None)
            except Exception as error:
                self.logger.exception("Activity lookup [%s]: не удалось прочитать Fragment.%s",
                                      source, method_name)
                raise RuntimeError("Не удалось проверить состояние Fragment (%s): %s" %
                                   (method_name, error))
            if not callable(method):
                self.logger.info("Activity lookup [%s]: %s() недоступен у %s",
                                 source, method_name, fragment_class)
                continue
            try:
                state = bool(method())
                self.logger.info("Activity lookup [%s]: Fragment.%s()=%s",
                                 source, method_name, state)
            except Exception as error:
                self.logger.exception("Activity lookup [%s]: Fragment.%s() завершился ошибкой",
                                      source, method_name)
                raise RuntimeError("Не удалось проверить состояние Fragment (%s): %s" %
                                   (method_name, error))
            if state == invalid_value:
                self.logger.error("Activity lookup [%s]: недействительный Fragment: %s",
                                  source, reason)
                raise RuntimeError(reason)

        try:
            getter = getattr(fragment, "getParentActivity", None)
        except Exception as error:
            self.logger.exception("Activity lookup [%s]: не удалось прочитать getParentActivity",
                                  source)
            raise RuntimeError("Не удалось получить Activity у текущего Fragment: %s" % error)
        if not callable(getter):
            self.logger.error("Activity lookup [%s]: у %s нет getParentActivity()",
                              source, fragment_class)
            raise RuntimeError("Текущий Fragment не предоставляет getParentActivity()")
        try:
            activity = getter()
        except Exception as error:
            self.logger.exception("Activity lookup [%s]: %s.getParentActivity() завершился ошибкой",
                                  source, fragment_class)
            raise RuntimeError("Не удалось получить Activity у текущего Fragment: %s" % error)

        activity_class = self._runtime_class_name(activity)
        self.logger.info("Activity lookup [%s]: %s.getParentActivity() -> %s",
                         source, fragment_class, activity_class)
        if activity is None:
            self.logger.error("Activity lookup [%s]: getParentActivity() вернул None", source)
            raise RuntimeError("У текущего Fragment отсутствует Activity")

        for method_name, reason in (("isFinishing", "Activity завершается"),
                                    ("isDestroyed", "Activity уже уничтожена")):
            try:
                method = getattr(activity, method_name, None)
            except Exception as error:
                self.logger.exception("Activity lookup [%s]: не удалось прочитать Activity.%s",
                                      source, method_name)
                raise RuntimeError("Не удалось проверить состояние Activity (%s): %s" %
                                   (method_name, error))
            if not callable(method):
                self.logger.info("Activity lookup [%s]: Activity.%s() недоступен у %s",
                                 source, method_name, activity_class)
                continue
            try:
                state = bool(method())
                self.logger.info("Activity lookup [%s]: Activity.%s()=%s",
                                 source, method_name, state)
            except Exception as error:
                self.logger.exception("Activity lookup [%s]: Activity.%s() завершился ошибкой",
                                      source, method_name)
                raise RuntimeError("Не удалось проверить состояние Activity (%s): %s" %
                                   (method_name, error))
            if state:
                self.logger.error("Activity lookup [%s]: недействительная Activity: %s",
                                  source, reason)
                raise RuntimeError(reason)
        return activity

    def _activity(self, context=None):
        """Использует Context от SimpleSettingFactory; меню получает Fragment через SDK."""
        has_factory_context = (isinstance(context, dict) and "_android_context" in context)
        supplied = (context.get("_android_context") if has_factory_context else
                    None if isinstance(context, dict) else context)
        if has_factory_context and supplied is None:
            self.logger.error("Activity lookup: SimpleSettingFactory передал пустой Context")
            raise RuntimeError("Settings SDK не передал Android Context")
        if supplied is not None:
            if not callable(getattr(supplied, "getResources", None)):
                self.logger.error("Activity lookup: получен недействительный factory Context (%s)",
                                  self._runtime_class_name(supplied))
                raise RuntimeError("Settings SDK передал недействительный Android Context")
            self.logger.info("Activity lookup: использую Context от SimpleSettingFactory (%s)",
                             self._runtime_class_name(supplied))
            return supplied
        caller = inspect.currentframe().f_back
        source = "%s.%s" % (caller.f_code.co_name, caller.f_lineno) if caller else "view"
        return self._resolve_live_activity(source)

    @staticmethod
    def _account_context(context):
        """Не сохраняет Fragment/Activity из SDK context между экранами."""
        if not isinstance(context, dict):
            return {}
        account = context.get("account")
        if isinstance(account, bool):
            return {}
        try:
            return {"account": int(account)} if account is not None else {}
        except (TypeError, ValueError):
            return {}

    def _message(self, context, title, message):
        builder = AlertDialogBuilder(self._activity(context))
        builder.set_title(title)
        builder.set_message(message)
        builder.set_positive_button("Закрыть", lambda dialog, which: dialog.dismiss())
        builder.show()

    def _show_custom_panel(self, context, title, content):
        """Показывает кастомный экранный контент; формы/списки не строятся из set_items."""
        activity = self._activity(context)
        scroll = ScrollView(activity)
        scroll.setFillViewport(True)
        scroll.addView(content)
        builder = AlertDialogBuilder(activity)
        builder.set_title(title)
        builder.set_view(scroll)
        builder.set_negative_button("Закрыть", lambda dialog, which: dialog.dismiss())
        builder.show()
        return builder

    def open_home(self, context):
        # Menu callbacks не обязаны приходить с UI thread; сохраняем только account ID.
        safe_context = self._account_context(context)
        try:
            run_on_ui_thread(lambda: self._open_home_ui(safe_context))
        except Exception as error:
            self.logger.exception("Не удалось запланировать открытие AyuBirthdays в UI-потоке")
            self._safe_error(safe_context, error)

    def _open_home_ui(self, context):
        try:
            self.logger.info("Вызван вход AyuBirthdays; сохранённые context keys=%s",
                             list(context.keys()))
            store = self._store(context)
            activity = self._activity(context)
            root = self._column(activity, 12)
            self._render_home_panel(root, context, store)
            self._show_custom_panel(context, "AyuBirthdays", root)
        except Exception as error:
            self.logger.exception("Не удалось открыть AyuBirthdays")
            self._safe_error(context, error)

    def _render_home_panel(self, root, context, store):
            root.removeAllViews()
            activity = self._activity(context)
            today = date.today()
            upcoming = self._upcoming_dates(store, today, 30)[:3]
            summary = "%d человек · %d событий" % (len(store.people()), len(store.events()))
            if upcoming:
                summary += "\nБлижайшее: " + " · ".join(
                    "%s %s" % (item[0].strftime("%d.%m"), item[1]) for item in upcoming)
            root.addView(self._hero_card(context, "AyuBirthdays", summary),
                         LinearLayout.LayoutParams(-1, -2))
            actions = [
                ("Календарь", "Месячная сетка", lambda page: self._render_calendar(
                    page, context, store, today.year, today.month, today.day)),
                ("Люди", "%d карточек · поиск" % len(store.people()),
                 lambda page: self._render_people(page, context, store)),
                ("Добавить человека", "Создать локальную карточку",
                 lambda page: self._render_person_form(page, context, store)),
                ("События", "%d записей" % len(store.events()),
                 lambda page: self._render_events(page, context, store)),
                ("Новое событие", "Добавить важную дату",
                 lambda page: self._render_event_form(page, context, store)),
                ("Ближайшие даты", "Дни рождения и события",
                 lambda page: self._render_reminders(page, context, store)),
                ("Резервная копия", "Экспорт или восстановление JSON",
                 lambda page: self._render_backup_panel(page, context, store)),
                ("Настройки", "Горизонт напоминаний",
                 lambda page: self._render_settings_panel(page, context, store)),
            ]
            for title, subtitle, render in actions:
                root.addView(self._card(activity, title, subtitle,
                    lambda create=render, label=title: self._navigate_panel(
                        root, context, store, label, create)),
                    LinearLayout.LayoutParams(-1, -2))

    def _navigate_panel(self, panel, context, store, title, render_page):
        panel.removeAllViews()
        activity = self._activity(context)
        panel.addView(self._button(activity, "⌂ Главная",
            lambda: self._render_home_panel(panel, context, store)),
            LinearLayout.LayoutParams(-1, -2))
        page = self._column(activity, 12)
        panel.addView(page, LinearLayout.LayoutParams(-1, -2))
        self.logger.info("Навигация панели: %s", title)
        render_page(page)

    def _render_reminders(self, root, context, store):
        root.removeAllViews()
        activity = self._activity(context)
        days = int(store.data.get("settings", {}).get("reminder_days", 7))
        upcoming = self._upcoming_dates(store, date.today(), days)
        root.addView(self._label(activity, "Период: %d дней" % days, secondary=True),
                     LinearLayout.LayoutParams(-1, -2))
        if not upcoming:
            root.addView(self._card(activity, "Ближайших дат нет"),
                         LinearLayout.LayoutParams(-1, -2))
        for item in upcoming:
            action = (lambda selected=item: self._render_person_detail(
                root, context, store, selected[3], on_back=lambda: self._render_reminders(
                    root, context, store))) if item[2] == "person" else (
                lambda selected=item: self._render_event_detail(root, context, store, selected[3],
                    on_back=lambda: self._render_reminders(root, context, store)))
            root.addView(self._card(activity, item[1], item[0].strftime("%d.%m.%Y"), action),
                         LinearLayout.LayoutParams(-1, -2))

    def _render_backup_panel(self, root, context, store):
        root.removeAllViews()
        content = self._backup_content(context, store)
        while content.getChildCount():
            child = content.getChildAt(0)
            content.removeViewAt(0)
            root.addView(child, LinearLayout.LayoutParams(-1, -2))

    def _render_settings_panel(self, root, context, store):
        self._render_edit_screen(root, context, "Настройки", [
            ("reminder_days", "Показывать события на дней вперёд",
             str(store.data.get("settings", {}).get("reminder_days", 7)), False)],
            lambda values: self._save_settings_screen(root, context, store, values), None)

    def _safe_error(self, context, error):
        try:
            safe_context = self._account_context(context)
            run_on_ui_thread(lambda: self._message(
                safe_context, "AyuBirthdays", "Не удалось выполнить действие: %s" % error))
        except Exception:
            self.logger.exception("Не удалось показать ошибку AyuBirthdays")

    @staticmethod
    def _apply_theme_to_edit_text(control):
        """Использует текущие цвета Telegram вместо цветов базовой Android-темы."""
        control.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteBlackText))
        control.setHintTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteHintText))
        density = control.getResources().getDisplayMetrics().density
        background = GradientDrawable()
        background.setColor(Theme.getColor(Theme.key_windowBackgroundWhite))
        background.setCornerRadius(8 * density)
        background.setStroke(max(1, int(density)),
                             Theme.getColor(Theme.key_windowBackgroundWhiteGrayText))
        control.setBackground(background)
        inset = int(10 * density)
        control.setPadding(inset, inset, inset, inset)

    def show_calendar(self, context, store, year, month):
        """Открывает ту же настоящую календарную сетку, что и экран настроек."""
        activity = self._activity(context)
        content = self._column(activity, 12)
        selected = date.today().day if (year, month) == (date.today().year, date.today().month) else 1
        self._render_calendar(content, context, store, year, month, selected)
        self._show_custom_panel(context, "Календарь", content)

    def show_reminders(self, context, store):
        """Показывает ближайшие даты карточками с переходом к записи."""
        today = date.today()
        days_ahead = int(store.data.get("settings", {}).get("reminder_days", 7))
        upcoming = self._upcoming_dates(store, today, days_ahead)
        activity = self._activity(context)
        root = self._column(activity, 12)
        if not upcoming:
            root.addView(self._card(activity, "Ближайших дат нет",
                "На горизонте %d дней записей не найдено." % days_ahead),
                LinearLayout.LayoutParams(-1, -2))
        for item in upcoming:
            root.addView(self._card(activity, item[1], item[0].strftime("%d.%m.%Y"),
                lambda selected=item: self._render_person_detail(root, context, store, selected[3])
                if selected[2] == "person" else self._render_event_detail(
                    root, context, store, selected[3])), LinearLayout.LayoutParams(-1, -2))
        self._show_custom_panel(context, "Ближайшие даты", root)

    def settings_menu(self, context, store):
        root = self._column(self._activity(context), 12)
        self._render_edit_screen(root, context, "Настройки", [
            ("reminder_days", "Показывать события на дней вперёд",
             str(store.data.get("settings", {}).get("reminder_days", 7)), False)],
            lambda values: self._save_settings_screen(root, context, store, values), None)
        self._show_custom_panel(context, "Настройки", root)

    def backup_menu(self, context, store):
        self._show_custom_panel(context, "Резервная копия",
                                self._backup_content(context, store))

    def export_backup(self, context, store):
        copy_to_clipboard(json.dumps(store.export_backup(), ensure_ascii=False, indent=2))
        BulletinHelper.show_success("Резервная копия скопирована")

    def import_backup_form(self, context, store):
        root = self._column(self._activity(context), 12)
        self._render_edit_screen(root, context, "Восстановить резервную копию", [
            ("json", "JSON AyuBirthdays", "", True)],
            lambda values: self._import_backup(context, store, values["json"]), None)
        self._show_custom_panel(context, "Импорт резервной копии", root)

    def _import_backup(self, context, store, raw):
        try:
            result = store.import_backup(json.loads(raw))
        except json.JSONDecodeError as error:
            raise ValueError("JSON не распознан: %s" % error)
        self._message(context, "Импорт завершён", "Добавлено карточек: %d; событий: %d." %
                      (result["people"], result["events"]))
        self._refresh_settings()

    def show_people(self, context, store):
        root = self._column(self._activity(context), 12)
        self._render_people(root, context, store)
        self._show_custom_panel(context, "Люди", root)

    def show_person(self, context, store, person_id):
        root = self._column(self._activity(context), 12)
        self._render_person_detail(root, context, store, person_id)
        self._show_custom_panel(context, "Карточка человека", root)

    def person_form(self, context, store, person_id=None, telegram_profile=None):
        person = store.get_person(person_id) if person_id else None
        profile = telegram_profile or {}
        birthday = (person or {}).get("manual_birthday")
        fields = [("first_name", "Имя", (person or {}).get("first_name", profile.get("first_name", "")), False),
            ("last_name", "Фамилия", (person or {}).get("last_name", profile.get("last_name", "")), False),
            ("telegram_user_id", "Telegram ID", (person or {}).get("telegram_user_id") or profile.get("telegram_user_id", ""), False),
            ("username", "Username", (person or {}).get("username") or profile.get("username", ""), False),
            ("birthday", "Ручная дата · ДД.ММ или ДД.ММ.ГГГГ",
             format_birthday(birthday) if birthday else "", False),
            ("saved_birthday", "Сохранённая дата · ДД.ММ или ДД.ММ.ГГГГ",
             format_birthday((person or {}).get("saved_birthday"))
             if (person or {}).get("saved_birthday") else "", False),
            ("notes", "Личные заметки", (person or {}).get("notes", ""), True),
            ("gift_ideas", "Идеи подарков · через запятую",
             ", ".join((person or {}).get("gift_ideas", [])), True),
            ("favorite_things", "Любимые вещи · через запятую",
             ", ".join((person or {}).get("favorite_things", [])), True)]
        def save(values):
            data = {"last_name": values["last_name"],
                    "telegram_user_id": values["telegram_user_id"], "username": values["username"],
                    "manual_birthday": parse_birthday(values["birthday"]),
                    "saved_birthday": parse_birthday(values["saved_birthday"]),
                    "notes": values["notes"], "gift_ideas": values["gift_ideas"],
                    "favorite_things": values["favorite_things"]}
            if person:
                store.update_person(person["id"], first_name=values["first_name"], **data)
                saved = person["id"]
            else:
                saved = store.create_person(values["first_name"], **data)["id"]
            self._refresh_settings()
            BulletinHelper.show_success("Карточка сохранена")
            self._render_person_detail(root, context, store, saved)
        activity = self._activity(context)
        root = self._column(activity, 12)
        self._render_edit_screen(root, context,
            "Редактировать карточку" if person else "Новый человек", fields, save,
            lambda: self._render_person_detail(root, context, store, person["id"])
            if person else self._render_people(root, context, store))
        self._show_custom_panel(context, "Карточка человека", root)

    def confirm_delete_person(self, context, store, person_id):
        person = store.get_person(person_id)
        builder = AlertDialogBuilder(self._activity(context))
        builder.set_title("Удалить карточку?")
        builder.set_message("Связанные события останутся в списке без привязки к человеку.")
        def remove(dialog, which):
            store.delete_person(person_id)
            dialog.dismiss()
            self._message(context, "Карточка удалена", "Данные человека удалены; связанные события сохранены.")
        builder.set_positive_button("Удалить",
                                    self._guard_dialog_action("Удалить карточку", remove))
        builder.set_negative_button("Отмена", lambda dialog, which: dialog.dismiss())
        builder.show()

    def event_form(self, context, store, person_id=None, event_id=None, person_chosen=False):
        root = self._column(self._activity(context), 12)
        self._render_event_form(root, context, store, person_id=person_id, event_id=event_id)
        self._show_custom_panel(context, "Событие", root)

    def show_events(self, context, store):
        root = self._column(self._activity(context), 12)
        self._render_events(root, context, store)
        self._show_custom_panel(context, "События", root)

    def show_event(self, context, store, event_id):
        root = self._column(self._activity(context), 12)
        self._render_event_detail(root, context, store, event_id)
        self._show_custom_panel(context, "Событие", root)

    def add_from_telegram(self, context):
        try:
            user = context.get("user") or context.get("userFull")
            user_id = context.get("userId")
            if user_id is None and user is not None:
                user_id = getattr(user, "id", None)
            if user_id is None or int(user_id) <= 0:
                raise RuntimeError("В контексте меню нет Telegram ID пользователя")
            fields = {"first_name": str(getattr(user, "first_name", "") or "") if user else "",
                      "last_name": str(getattr(user, "last_name", "") or "") if user else "",
                      "username": str(getattr(user, "username", "") or "") if user else "",
                      "telegram_user_id": str(int(user_id))}
            safe_context = self._account_context(context)
            self.logger.info("Добавление из Telegram: профиль считан; запуск UI с очищенным контекстом")
            def open_profile():
                try:
                    store = self._store(safe_context)
                    existing = store.get_person(int(user_id))
                    if existing:
                        self.show_person(safe_context, store, existing["id"])
                    else:
                        self.person_form(safe_context, store, telegram_profile=fields)
                except Exception as error:
                    self.logger.exception("Не удалось открыть карточку из Telegram")
                    self._safe_error(safe_context, error)
            run_on_ui_thread(open_profile)
        except Exception as error:
            self.logger.exception("Не удалось добавить пользователя из меню Telegram")
            self._safe_error(context, error)

