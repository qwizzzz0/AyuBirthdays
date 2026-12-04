# Установка AyuBirthdays из GitHub

Актуальная версия проекта: **0.4.1 — Settings Context Hotfix**. Репозиторий проекта: [qwizzzz0/AyuBirthdays](https://github.com/qwizzzz0/AyuBirthdays). Ветка публикации — `main`; дистрибутив `.plugin` представляет собой самодостаточный Python-файл, индекс хранится в `extera-plugins.json`.

## Добавить репозиторий в AyuGram

1. Откройте в AyuGram настройки плагинов и раздел каталогов/репозиториев.
2. Добавьте URL `https://github.com/qwizzzz0/AyuBirthdays` либо откройте ссылку каталога Telegram:

   `https://t.me/exteraPluginRepo?git=https%3A%2F%2Fgithub.com%2Fqwizzzz0%2FAyuBirthdays`

3. Обновите список плагинов. Откройте AyuBirthdays и проверьте, что каталог показывает **0.4.1**.
4. Установите плагин, подтвердив экран анализа AyuGram.
5. Проверьте карточку, поиск, календарь и разделы. Данные хранятся локально и отдельно для Telegram-аккаунта.

Для локальной установки используйте `plugins/ayubirthdays/ayubirthdays.plugin`. Перед установкой проверьте экран анализа самого AyuGram. Требования SDK `>=1.4.5.0` и приложения `>=12.5.1` указаны отдельно; номер AyuGram `2026.11.04` сам по себе не подтверждает встроенную версию SDK.

## Проверки и ограничения релиза

Пользователь подтвердил работу основных разделов и переходов последней локальной сборки на AyuGram Full 2026.11.04. Календарь и некоторые визуальные детали требуют доработки. Массовый импорт Telegram-контактов, фоновые уведомления и автоматический бэкап не входят в реализованные возможности.

Команда `python verify_project.py` проверяет синтаксис, тесты, сборку, metadata и индекс. GitHub Actions выполняет проверки на push и pull request. Workflow `Prepare AyuBirthdays release candidate` формирует артефакт, но не создаёт GitHub Release и теги.

## Официальные источники формата

- [Plugin repositories](https://plugins.exteragram.app/docs/plugin-repositories)
- [Plugin Class и metadata](https://plugins.exteragram.app/docs/plugin-class)
- [Setup и требования SDK/приложения](https://plugins.exteragram.app/docs/setup)
