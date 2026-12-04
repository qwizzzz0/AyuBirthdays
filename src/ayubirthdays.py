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

from ayubirthdays_core import LocalStore, age_on, display_birthday, format_birthday, month_occurrences, parse_birthday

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

