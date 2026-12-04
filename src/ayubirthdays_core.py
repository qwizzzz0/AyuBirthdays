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
