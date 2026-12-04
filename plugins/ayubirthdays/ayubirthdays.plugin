# Встроенный модуль ayubirthdays_core.py
"""Модели, валидация и локальное хранилище AyuBirthdays."""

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

import calendar
import json
import os
from datetime import date, timedelta

from android.widget import EditText, LinearLayout, ScrollView, TextView
from base_plugin import BasePlugin, MenuItemData, MenuItemType
from client_utils import get_last_fragment, get_user_config
from file_utils import ensure_dir_exists, get_plugins_dir
from ui.alert import AlertDialogBuilder


__id__ = "ayubirthdays"
__name__ = "AyuBirthdays"
__description__ = "Локальные карточки людей, дни рождения и важные события"
__author__ = "AyuBirthdays"
__version__ = "0.3.0"
__icon__ = "exteraPlugins/1"
__app_version__ = ">=12.5.1"
__sdk_version__ = ">=1.4.5.0"
__category__ = "tools"


class AyuBirthdaysPlugin(BasePlugin):
    def on_plugin_load(self):
        self.add_menu_item(MenuItemData(menu_type=MenuItemType.MAIN_MENU,
            text="AyuBirthdays", on_click=self.open_home, icon="calendar", priority=10))
        self.add_menu_item(MenuItemData(menu_type=MenuItemType.PROFILE_ACTION_MENU,
            text="Добавить в AyuBirthdays", on_click=self.add_from_telegram,
            icon="user_search", priority=10))
        self.add_menu_item(MenuItemData(menu_type=MenuItemType.CHAT_ACTION_MENU,
            text="Добавить в AyuBirthdays", on_click=self.add_from_telegram,
            icon="user_search", priority=10))
        self.logger.info("AyuBirthdays загружен")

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
    def _activity(context):
        fragment = (context or {}).get("fragment") or get_last_fragment()
        activity = fragment.getParentActivity() if fragment else None
        if activity is None:
            raise RuntimeError("Экран AyuGram недоступен")
        return activity

    def _message(self, context, title, message):
        builder = AlertDialogBuilder(self._activity(context))
        builder.set_title(title)
        builder.set_message(message)
        builder.set_positive_button("Закрыть", lambda dialog, which: dialog.dismiss())
        builder.show()

    def open_home(self, context):
        try:
            store = self._store(context)
            builder = AlertDialogBuilder(self._activity(context))
            builder.set_title("AyuBirthdays")
            builder.set_message("Людей: %d   Событий: %d" %
                                (len(store.people()), len(store.events())))
            options = ["Календарь", "Люди и карточки", "Добавить человека",
                       "Создать событие", "События", "Напоминания", "Резервная копия", "Настройки"]
            def selected(dialog, index):
                dialog.dismiss()
                if index == 0:
                    today = date.today()
                    self.show_calendar(context, store, today.year, today.month)
                elif index == 1:
                    self.show_people(context, store)
                elif index == 2:
                    self.person_form(context, store)
                elif index == 3:
                    self.event_form(context, store)
                elif index == 4:
                    self.show_events(context, store)
                elif index == 5:
                    self.show_reminders(context, store)
                elif index == 6:
                    self.backup_menu(context, store)
                else:
                    self.settings_menu(context, store)
            builder.set_items(options, selected)
            builder.set_negative_button("Закрыть", lambda dialog, which: dialog.dismiss())
            builder.show()
        except Exception as error:
            self.logger.exception("Не удалось открыть AyuBirthdays")
            self._safe_error(context, error)

    def _safe_error(self, context, error):
        try:
            self._message(context, "AyuBirthdays", "Не удалось выполнить действие: %s" % error)
        except Exception:
            self.logger.exception("Не удалось показать ошибку AyuBirthdays")

    def _form(self, context, title, fields, on_save):
        """Показывает прокручиваемую Android-форму; поля описаны как (key,label,value,hint)."""
        activity = self._activity(context)
        scroll = ScrollView(activity)
        layout = LinearLayout(activity)
        layout.setOrientation(LinearLayout.VERTICAL)
        pad = int(16 * activity.getResources().getDisplayMetrics().density)
        layout.setPadding(pad, pad, pad, pad)
        controls = {}
        for key, label, value, hint in fields:
            caption = TextView(activity)
            caption.setText(label)
            layout.addView(caption, LinearLayout.LayoutParams(-1, -2))
            control = EditText(activity)
            control.setSingleLine(False)
            control.setMinLines(1)
            control.setText(value or "")
            control.setHint(hint or "")
            layout.addView(control, LinearLayout.LayoutParams(-1, -2))
            controls[key] = control
        scroll.addView(layout)
        builder = AlertDialogBuilder(activity)
        builder.set_title(title)
        builder.set_view(scroll)
        def submit(dialog, which):
            values = {key: str(view.getText()) for key, view in controls.items()}
            try:
                on_save(values)
                dialog.dismiss()
            except Exception as error:
                self._message(context, "Проверьте данные", str(error))
        builder.set_positive_button("Сохранить", submit)
        builder.set_negative_button("Отмена", lambda dialog, which: dialog.dismiss())
        builder.show()

    def show_calendar(self, context, store, year, month):
        """Помесячный список дат: недели начинаются с понедельника."""
        first = date(year, month, 1)
        days = calendar.monthrange(year, month)[1]
        entries = []
        for occurrence in month_occurrences(store.people(), store.events(), year, month):
            kind = occurrence["kind"]
            icon = "🎂" if kind == "person" else "◆"
            label = "%s %02d.%02d · %s · %s" % (icon, occurrence["day"], month,
                occurrence["label"], ("ручная" if occurrence["source"] == "manual" else
                "сохранённая" if occurrence["source"] == "saved" else
                "Telegram" if occurrence["source"] == "telegram" else occurrence["source"]))
            entries.append((occurrence["day"], label, kind, occurrence["id"]))
        offset = first.weekday()
        weeks = (offset + days + 6) // 7
        month_names = ("", "январь", "февраль", "март", "апрель", "май", "июнь",
                       "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь")
        heading = "%s %d · Пн Вт Ср Чт Пт Сб Вс" % (month_names[month], year)
        grid = "\n".join(" ".join("%2d" % (week * 7 + col - offset + 1)
                                   if 1 <= week * 7 + col - offset + 1 <= days else "  "
                                   for col in range(7)) for week in range(weeks))
        lines = [heading, grid, "", "События месяца:"]
        lines.extend(item[1] for item in entries)
        if not entries:
            lines.append("В этом месяце дат нет.")
        builder = AlertDialogBuilder(self._activity(context))
        builder.set_title("Календарь")
        builder.set_message("\n".join(lines))
        def open_entry(dialog, index):
            dialog.dismiss()
            if 0 <= index < len(entries):
                kind, item_id = entries[index][2], entries[index][3]
                if kind == "person":
                    self.show_person(context, store, item_id)
                else:
                    self.show_event(context, store, item_id)
        builder.set_items([item[1] for item in entries], open_entry)
        def move(delta):
            target_month = month + delta
            target_year = year
            if target_month < 1:
                target_month, target_year = 12, year - 1
            elif target_month > 12:
                target_month, target_year = 1, year + 1
            self.show_calendar(context, store, target_year, target_month)
        builder.set_positive_button("Следующий месяц", lambda dialog, which: (dialog.dismiss(), move(1)))
        builder.set_negative_button("Предыдущий", lambda dialog, which: (dialog.dismiss(), move(-1)))
        builder.show()

    def show_reminders(self, context, store):
        """Показывает внутри плагина ближайшие даты в настроенном окне."""
        today = date.today()
        days_ahead = int(store.data.get("settings", {}).get("reminder_days", 7))
        until = today + timedelta(days=days_ahead)
        upcoming = []
        for person in store.people():
            birthday = display_birthday(person)
            if birthday:
                candidate = date(today.year, birthday["month"], min(birthday["day"],
                                 __import__("calendar").monthrange(today.year, birthday["month"])[1]))
                if birthday["month"] == 2 and birthday["day"] == 29 and not calendar.isleap(today.year):
                    candidate = date(today.year, 3, 1)
                if candidate < today:
                    next_year = today.year + 1
                    while True:
                        try:
                            candidate = date(next_year, birthday["month"], birthday["day"])
                            break
                        except ValueError:
                            next_year += 1
                if candidate <= until:
                    upcoming.append((candidate, "День рождения: %s" % person["first_name"],
                                     "person", person["id"]))
        for event in store.events():
            original = date.fromisoformat(event["date"])
            candidate = original
            if event.get("repeat_yearly"):
                next_year = today.year
                while True:
                    try:
                        candidate = date(next_year, original.month, original.day)
                    except ValueError:
                        next_year += 1
                        continue
                    if candidate >= today:
                        break
                    next_year += 1
            if today <= candidate <= until:
                upcoming.append((candidate, event["title"], "event", event["id"]))
        upcoming.sort(key=lambda item: item[0])
        if not upcoming:
            self._message(context, "Напоминания", "На ближайшие %d дн. дат нет." % days_ahead)
            return
        builder = AlertDialogBuilder(self._activity(context))
        builder.set_title("Ближайшие даты · %d дн." % days_ahead)
        builder.set_items(["%s · %s" % (item[0].strftime("%d.%m.%Y"), item[1]) for item in upcoming],
            lambda dialog, index: (dialog.dismiss(), self.show_person(context, store, upcoming[index][3])
                if upcoming[index][2] == "person" else self.show_event(context, store, upcoming[index][3])))
        builder.set_negative_button("Закрыть", lambda dialog, which: dialog.dismiss())
        builder.show()

    def settings_menu(self, context, store):
        self._form(context, "Настройки напоминаний", [("days", "Показывать даты на сколько дней вперёд",
            str(store.data.get("settings", {}).get("reminder_days", 7)), "Число от 0 до 365")],
            lambda values: self._save_settings(context, store, values))

    def _save_settings(self, context, store, values):
        try:
            days = int(values["days"])
        except ValueError:
            raise ValueError("Введите целое число от 0 до 365")
        if not 0 <= days <= 365:
            raise ValueError("Введите целое число от 0 до 365")
        store.data.setdefault("settings", {})["reminder_days"] = days
        store.save()
        self._message(context, "Настройки", "Окно напоминаний сохранено: %d дней." % days)

    def backup_menu(self, context, store):
        builder = AlertDialogBuilder(self._activity(context))
        builder.set_title("Резервная копия")
        builder.set_items(["Показать JSON для экспорта", "Восстановить из JSON"],
            lambda dialog, index: (dialog.dismiss(), self.export_backup(context, store)
                if index == 0 else self.import_backup_form(context, store)))
        builder.set_negative_button("Закрыть", lambda dialog, which: dialog.dismiss())
        builder.show()

    def export_backup(self, context, store):
        control = EditText(self._activity(context))
        control.setText(json.dumps(store.export_backup(), ensure_ascii=False, indent=2))
        control.setSelectAllOnFocus(True)
        builder = AlertDialogBuilder(self._activity(context))
        builder.set_title("Скопируйте JSON резервной копии")
        builder.set_view(control)
        builder.set_positive_button("Готово", lambda dialog, which: dialog.dismiss())
        builder.show()

    def import_backup_form(self, context, store):
        self._form(context, "Восстановить резервную копию", [("json", "JSON AyuBirthdays",
            "", "Вставьте полное содержимое резервной копии")],
            lambda values: self._import_backup(context, store, values["json"]))

    def _import_backup(self, context, store, raw):
        try:
            result = store.import_backup(json.loads(raw))
        except json.JSONDecodeError as error:
            raise ValueError("JSON не распознан: %s" % error)
        self._message(context, "Импорт завершён", "Добавлено карточек: %d; событий: %d." %
                      (result["people"], result["events"]))

    def show_people(self, context, store):
        people = store.people()
        if not people:
            self._message(context, "Люди", "Карточек пока нет. Выберите «Добавить человека».")
            return
        labels = []
        for person in people:
            name = (person.get("first_name", "") + " " + person.get("last_name", "")).strip()
            labels.append("%s  ·  %s" % (name, format_birthday(display_birthday(person))))
        builder = AlertDialogBuilder(self._activity(context))
        builder.set_title("Люди и карточки")
        def selected(dialog, index):
            dialog.dismiss()
            if 0 <= index < len(people):
                self.show_person(context, store, people[index]["id"])
        builder.set_items(labels, selected)
        builder.set_positive_button("Добавить", lambda dialog, which: self.person_form(context, store))
        builder.set_negative_button("Закрыть", lambda dialog, which: dialog.dismiss())
        builder.show()

    def show_person(self, context, store, person_id):
        person = store.get_person(person_id)
        if not person:
            self._message(context, "Карточка", "Человек больше не найден.")
            return
        name = (person.get("first_name", "") + " " + person.get("last_name", "")).strip()
        birthday = display_birthday(person)
        age = age_on(birthday) if birthday and birthday.get("year") else None
        lines = [name]
        if person.get("username"):
            lines.append("@" + person["username"])
        lines.append("Telegram ID: " + (person.get("telegram_user_id") or "не привязан"))
        lines.append("Внутренний ID карточки: " + person["id"])
        lines.append("Дата в календаре: " + format_birthday(birthday))
        lines.append("Официальная дата Telegram: " + format_birthday(person.get("telegram_birthday")))
        lines.append("Ручная дата: " + format_birthday(person.get("manual_birthday")))
        lines.append("Сохранённая дата: " + format_birthday(person.get("saved_birthday")))
        if age is not None:
            lines.append("Возраст: %d" % age)
        lines.extend(["Заметки: " + (person.get("notes") or "—"),
                      "Идеи подарков: " + (", ".join(person.get("gift_ideas", [])) or "—"),
                      "Любимые вещи: " + (", ".join(person.get("favorite_things", [])) or "—")])
        linked = store.events(person["id"])
        lines.append("События: " + (", ".join(event["title"] for event in linked) or "—"))
        builder = AlertDialogBuilder(self._activity(context))
        builder.set_title("Карточка человека")
        builder.set_message("\n".join(lines))
        choices = ["Редактировать", "Добавить событие", "Удалить карточку"]
        def selected(dialog, index):
            dialog.dismiss()
            if index == 0:
                self.person_form(context, store, person["id"])
            elif index == 1:
                self.event_form(context, store, person["id"])
            elif index == 2:
                self.confirm_delete_person(context, store, person["id"])
        builder.set_items(choices, selected)
        builder.set_positive_button("Готово", lambda dialog, which: dialog.dismiss())
        builder.show()

    def person_form(self, context, store, person_id=None, telegram_profile=None):
        person = store.get_person(person_id) if person_id else None
        profile = telegram_profile or {}
        def val(key, default=""):
            return (person or {}).get(key, profile.get(key, default)) or ""
        birthday = (person or {}).get("manual_birthday")
        fields = [
            ("first_name", "Имя", val("first_name"), "Обязательное поле"),
            ("last_name", "Фамилия", val("last_name"), "Необязательно"),
            ("telegram_user_id", "Telegram ID", val("telegram_user_id"), "Можно оставить пустым"),
            ("username", "Username", val("username"), "Без @ или с @"),
            ("birthday", "Ручной день рождения", format_birthday(birthday) if birthday else "", "ДД.ММ или ДД.ММ.ГГГГ; пусто — убрать"),
            ("saved_birthday", "Сохранённая дата Telegram", format_birthday((person or {}).get("saved_birthday")) if (person or {}).get("saved_birthday") else "", "ДД.ММ или ДД.ММ.ГГГГ; пусто — убрать"),
            ("notes", "Личные заметки", val("notes"), ""),
            ("gift_ideas", "Идеи подарков", ", ".join(val("gift_ideas", [])), "Перечислите через запятую"),
            ("favorite_things", "Любимые вещи", ", ".join(val("favorite_things", [])), "Перечислите через запятую"),
        ]
        def save(values):
            birthday_value = parse_birthday(values["birthday"])
            data = {"first_name": values["first_name"], "last_name": values["last_name"],
                    "telegram_user_id": values["telegram_user_id"], "username": values["username"],
                    "manual_birthday": birthday_value, "notes": values["notes"],
                    "gift_ideas": values["gift_ideas"], "favorite_things": values["favorite_things"]}
            data["saved_birthday"] = parse_birthday(values["saved_birthday"])
            if person:
                store.update_person(person["id"], **data)
                updated_id = person["id"]
            else:
                created = store.create_person(data.pop("first_name"), data.pop("last_name"), **data)
                updated_id = created["id"]
            self.show_person(context, store, updated_id)
        self._form(context, "Редактировать карточку" if person else "Новый человек", fields, save)

    def confirm_delete_person(self, context, store, person_id):
        person = store.get_person(person_id)
        builder = AlertDialogBuilder(self._activity(context))
        builder.set_title("Удалить карточку?")
        builder.set_message("Связанные события останутся в списке без привязки к человеку.")
        def remove(dialog, which):
            store.delete_person(person_id)
            dialog.dismiss()
            self._message(context, "Карточка удалена", "Данные человека удалены; связанные события сохранены.")
        builder.set_positive_button("Удалить", remove)
        builder.set_negative_button("Отмена", lambda dialog, which: dialog.dismiss())
        builder.show()

    def event_form(self, context, store, person_id=None, event_id=None, person_chosen=False):
        event = store.data["events"].get(str(event_id)) if event_id else None
        people = store.people()
        if person_id is None and event_id is None and not person_chosen:
            builder = AlertDialogBuilder(self._activity(context))
            builder.set_title("Связать событие с человеком?")
            choices = ["Без привязки"] + [
                (p.get("first_name", "") + " " + p.get("last_name", "")).strip()
                + (" (@" + p["username"] + ")" if p.get("username") else "")
                for p in people]
            def choose(dialog, index):
                dialog.dismiss()
                chosen_id = people[index - 1]["id"] if index > 0 else None
                self.event_form(context, store, person_id=chosen_id, person_chosen=True)
            builder.set_items(choices, choose)
            builder.set_negative_button("Отмена", lambda dialog, which: dialog.dismiss())
            builder.show()
            return
        if person_id:
            linked = store.get_person(person_id)
            person_key = linked["id"] if linked else ""
        elif event:
            person_key = event.get("person_id") or ""
        else:
            person_key = ""
        fields = [
            ("title", "Название", (event or {}).get("title", ""), "Например, годовщина знакомства"),
            ("date", "Дата", (event or {}).get("date", ""), "ГГГГ-ММ-ДД"),
            ("category", "Категория", (event or {}).get("category", "other"), "birthday / anniversary / other или своё название"),
            ("person_id", "ID карточки человека", person_key, "Не меняйте, чтобы оставить выбранную связь; пусто — без связи"),
            ("note", "Заметка", (event or {}).get("note", ""), ""),
            ("repeat_yearly", "Повторять каждый год (да/нет)", "да" if (event or {}).get("repeat_yearly") else "нет", "Для 29 февраля событие есть только в високосный год"),
        ]
        def save(values):
            repeated = values["repeat_yearly"].strip().casefold() in ("да", "д", "yes", "y", "true", "1")
            saved = store.upsert_event(values["title"], values["date"], values["category"],
                values["person_id"].strip() or None, values["note"], repeated,
                event_id=event["id"] if event else None)
            self.show_event(context, store, saved["id"])
        self._form(context, "Редактировать событие" if event else "Новое событие", fields, save)

    def show_events(self, context, store):
        events = store.events()
        if not events:
            builder = AlertDialogBuilder(self._activity(context))
            builder.set_title("События")
            builder.set_message("Событий пока нет.")
            builder.set_positive_button("Добавить", lambda dialog, which: (dialog.dismiss(),
                self.event_form(context, store)))
            builder.set_negative_button("Закрыть", lambda dialog, which: dialog.dismiss())
            builder.show()
            return
        labels = ["%s — %s (%s)%s" % (event["date"], event["title"], event["category"],
                                      " · ежегодно" if event["repeat_yearly"] else "")
                  for event in events]
        builder = AlertDialogBuilder(self._activity(context))
        builder.set_title("Список событий")
        def selected(dialog, index):
            dialog.dismiss()
            if 0 <= index < len(events):
                self.show_event(context, store, events[index]["id"])
        builder.set_items(labels, selected)
        builder.set_positive_button("Добавить", lambda dialog, which: self.event_form(context, store))
        builder.set_negative_button("Закрыть", lambda dialog, which: dialog.dismiss())
        builder.show()

    def show_event(self, context, store, event_id):
        event = store.data["events"].get(str(event_id))
        if not event:
            self._message(context, "Событие", "Событие не найдено.")
            return
        person = store.get_person(event.get("person_id")) if event.get("person_id") else None
        message = "%s\nДата: %s\nКатегория: %s\nПовтор: %s\nЧеловек: %s\nЗаметка: %s" % (
            event["title"], event["date"], event["category"],
            "ежегодно" if event["repeat_yearly"] else "один раз",
            ((person.get("first_name", "") + " " + person.get("last_name", "")).strip()
             if person else "нет"), event.get("note") or "—")
        builder = AlertDialogBuilder(self._activity(context))
        builder.set_title("Событие")
        builder.set_message(message)
        def selected(dialog, index):
            dialog.dismiss()
            if index == 0:
                self.event_form(context, store, event_id=event["id"])
            elif index == 1:
                store.delete_event(event["id"])
                self._message(context, "Событие удалено", "Событие удалено из локального календаря.")
        builder.set_items(["Редактировать", "Удалить"], selected)
        builder.set_positive_button("Готово", lambda dialog, which: dialog.dismiss())
        builder.show()

    def add_from_telegram(self, context):
        try:
            user = context.get("user") or context.get("userFull")
            user_id = context.get("userId")
            if user_id is None and user is not None:
                user_id = getattr(user, "id", None)
            if user_id is None or int(user_id) <= 0:
                raise RuntimeError("В контексте меню нет Telegram ID пользователя")
            fields = {"first_name": getattr(user, "first_name", "") if user else "",
                      "last_name": getattr(user, "last_name", "") if user else "",
                      "username": getattr(user, "username", "") if user else "",
                      "telegram_user_id": str(int(user_id))}
            store = self._store(context)
            existing = store.get_person(user_id)
            if existing:
                self.show_person(context, store, existing["id"])
            else:
                self.person_form(context, store, telegram_profile=fields)
        except Exception as error:
            self.logger.exception("Не удалось добавить пользователя из меню Telegram")
            self._safe_error(context, error)

