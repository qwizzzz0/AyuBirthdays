# Техническое исследование SDK (30.11.2026)

Исследованы опубликованные официальные страницы документации ExteraGram и актуальные страницы Telegram API. В рабочей папке не было checkout исходников SDK; подтверждение выполнено по официальной документации, а не по локальному исходному коду или работающему AyuGram.

## Подтверждено документацией ExteraGram

- Плагины выполняются на Python внутри приложения через Chaquopy 16; версия Python 3.11. Документированный базовый SDK — 1.4.4.3, приложение — 12.5.1+.
- Для локальной установки setup guide использует `.py` файл с именем `__id__.py`. Для каталога Git-репозиториев repository guide явно поддерживает `.plugin`: это тот же UTF-8 Python source с простыми top-level metadata, читаемыми через AST, а не переименованный ZIP/архив.
- Для Git-репозитория документирован корневой `extera-plugins.json` schema 1. Обязательны `schema`, `name`, `plugins`; запись плагина требует `id`, `name`, `version`, `file`, `sha256`, `size`. Каталог ожидает также category для фильтрации. Относительный file path считается от URL индекса; размер и нижнерегистровый SHA-256 сверяются с файлом до установки. Plugin metadata в записи индекса должна совпадать с самим `.plugin`.
- Для GitHub repository указывают URL вида `https://github.com/{owner}/{repo}`; клиент забирает raw contents. До создания репозитория относительный путь в индексе валиден и рабочая ссылка не выдумывается. `homepage` — необязательное поле.
- Размер `.plugin` в официальном repository guide ограничен 2 MiB при Telegram channel distribution; для этой сборки дополнительно используется тот же консервативный предел. Index ограничен 1 MiB.
- `BasePlugin`, хуки жизненного цикла, настройки, logger, `MenuItemData` и меню `MAIN_MENU`, `DRAWER_MENU`, `PROFILE_ACTION_MENU`, `CHAT_ACTION_MENU`, `MESSAGE_CONTEXT_MENU` описаны публичным Plugin Class API.
- Для собственного экрана можно использовать Android Views/Telegram UI из Python; SDK предоставляет настройки, `AlertDialogBuilder`, очереди `run_on_queue`, Telegram-клиентские helper-функции и plugin-private directory (`get_plugins_dir`, `ensure_dir_exists`, file read/write).
- В callback меню документация указывает контекстные поля `account`, `user`, `userId`, `userFull`, `fragment`, `dialog_id` и другие; конкретный набор зависит от меню.
- SDK рекомендует фоновые очереди для сети, диска и тяжёлой работы.
- На диске: путь плагинов ExteraGram обычно `/data/user/0/com.exteragram.messenger/files/plugins/`; DevServer через `adb forward tcp:42690 localabstract:exteragram_devserver`. Для AyuGram package ID и наличие сервера отдельно не подтверждены.

## Версии и аккаунты

Документация общей страницы говорит 1.4.4.3, но раздел Multi-account прямо требует SDK 1.4.5.0+ для account-scoped `AccountClient`, `get_client`, `get_hook_account`, `get_selected_account` и account-параметров. Текущая точка входа вызывает документированный `get_user_config(account)`, поэтому выставлен `__sdk_version__ >=1.4.5.0`. Отдельный `__app_version__ >=12.5.1` соответствует минимуму приложения из SDK docs; это не утверждение, что AyuGram build N содержит SDK N. Проверить фактическую версию SDK целевого билда можно только на конкретной сборке. Индекс аккаунта используется только для выбора client config в callback, не как постоянный ключ данных. Хранилища разделены по устойчивому Telegram ID владельца.

## Telegram API и дни рождения

- `contacts.getContacts` выдаёт список текущих Telegram-контактов.
- Telegram `User` содержит `birthday`, если он доступен этому аккаунту; `UserFull` также содержит опциональное поле `birthday`.
- `users.getFullUser` получает расширенный профиль конкретного пользователя, но документация метода сама по себе не обещает, что поле birthday будет раскрыто этому вызывающему аккаунту. Это зависит от видимости/приватности и реальной модели пользователя.
- `contacts.getBirthdays` возвращает только записи в окне ±1 день от текущего дня. Это не ежегодный каталог дней рождений.
- Поэтому сканер может проверять контакты через `users.getFullUser` только как экспериментально проверяемый последовательный процесс. Полный охват и доступность для всех контактов нельзя обещать до проверки на живом клиенте/аккаунте.
- Успешно отсутствующее birthday поле, временная RPC/сетевая ошибка и отказ/ограничение приватности должны обрабатываться раздельно.

## Возможности и ограничения

Технически реализуемы как локальная логика: ручные даты, события, календарная сетка/список/поиск, JSON backup, приоритет дат, напоминания внутри приложения при запуске/возврате, отдельные аккаунтные хранилища. Профильные и чатовые меню подтверждены SDK и могут добавлять человека по числовому Telegram ID.

Требуют проверки на конкретной сборке AyuGram/SDK: поддержка меню, точные контексты callback, получение актуального self user ID, вызовы MTProto для контактов/full user, доступность birthday через `UserFull`, импорт/экспорт через Android document picker, реальный файловый путь, ADB/DevServer.

SDK-документация, изученная здесь, подтверждает удобные JSON/file helpers, но не даёт гарантии работы Python `sqlite3` в конкретно собранном Chaquopy runtime. Проект использует JSON с временным файлом, `fsync` и атомарным `replace`; это позволяет начать без неподтверждённой SQLite-зависимости. Для очень больших объёмов это менее эффективно, чем SQLite.

## Источники

- [ExteraGram Introduction](https://plugins.exteragram.app/docs)
- [Setup](https://plugins.exteragram.app/docs/setup)
- [Plugin Class](https://plugins.exteragram.app/docs/plugin-class)
- [Multi-account](https://plugins.exteragram.app/docs/multi-account)
- [Client Utilities](https://plugins.exteragram.app/docs/client-utils)
- [File Utilities](https://plugins.exteragram.app/docs/file-utils)
- [Plugin Settings](https://plugins.exteragram.app/docs/plugin-settings)
- [Alert Dialog Builder](https://plugins.exteragram.app/docs/alert-dialog-builder)
- [Plugin Repositories](https://plugins.exteragram.app/docs/plugin-repositories)
- [Telegram user profile and birthday API](https://core.telegram.org/api/profile)
- [contacts.getContacts](https://core.telegram.org/method/contacts.getContacts)
- [users.getFullUser](https://core.telegram.org/method/users.getFullUser)
# Дополнение от 04.12.2026

- Для главного раздела используется уже зарегистрированный `MenuItemType.MAIN_MENU`. Это документированная точка входа плагина; добавление собственного пункта в боковую панель AyuGram без подтверждённого SDK API не заявляется.
- Требование SDK остаётся `>=1.4.5.0`, потому что код вызывает `get_user_config(account)` для account-scoped доступа. `__app_version__ >=12.5.1` — отдельное поле. Целевая надпись AyuGram Full 2026.11.04 не была сопоставлена с фактической версией SDK на устройстве.
- Массовое получение birthday всех контактов не было обнаружено/подтверждено для конкретной SDK-сборки и остаётся выключенным. До реализации нужно проверить TL method/type из установленного SDK и реальную приватность профилей.
- Построенная версия 0.3.0 добавляет локальный календарь, JSON резервные копии и список ближайших локальных дат. Это не меняет указанных выше ограничений Android runtime.

## Перепроверка доступа к интерфейсу и теме

- Официальный Plugin Class API перечисляет `MAIN_MENU` и `DRAWER_MENU` отдельно, описывает `on_plugin_load` как lifecycle регистрации и подтверждает callback с контекстом-словарём. На странице нет точного описания экранной позиции `MAIN_MENU` и нет обещания, что форк AyuGram той же версии приложения реализует обе точки одинаково.
- Резервный action подключён к документированному `create_settings()` + `ui.settings.Text(on_click=...)`. Это маршрут через экран настроек установленного плагина; актуальный fragment берётся через `get_last_fragment()`.
- Официальные примеры SDK используют `org.telegram.ui.ActionBar.Theme.getColor(Theme.key_windowBackgroundWhiteBlackText/GrayText)`; исходники Telegram также применяют `Theme.key_windowBackgroundWhiteHintText` и задают отдельно цвета текста и подсказки у `EditText`. Плагин теперь читает динамические ключи текста, подсказки, фона и обводки при создании форм.
- Значения цветов не захардкожены. Уже открытые Android Views не имеют подтверждённого callback-а наблюдения за Theme в общедоступном API SDK, поэтому на открытой форме смена темы требует её пересоздания; это нужно проверить в целевом клиенте.
- Источники: [Plugin Class](https://plugins.exteragram.app/docs/plugin-class), [Plugin Settings](https://plugins.exteragram.app/docs/plugin-settings), [Alert Dialog Builder](https://plugins.exteragram.app/docs/alert-dialog-builder), [официальный пример Telegram EditText с theme colors](https://github.com/TelegramMessenger/Telegram-Android/blob/master/TMessagesProj/src/main/java/org/telegram/ui/ThemeSetUrlActivity.java).
