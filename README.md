# AyuBirthdays

Локальный менеджер дней рождения и памятных событий для Android-клиента AyuGram на SDK ExteraGram.

## Состояние

Версия 0.2.0 подготовлена для первого тестирования: карточки людей, дни рождения, события и отдельное JSON-хранилище по аккаунтам. Android-экраны и совместимость конкретной сборки AyuGram пока не проверялись на телефоне. Календарь, сканирование Telegram, напоминания и резервные копии относятся к будущим этапам.

## Установка разработческой сборки

Для установки через Git-репозиторий используйте распространяемый исходный файл `plugins/ayubirthdays/ayubirthdays.plugin` и корневой `extera-plugins.json`. Плагину требуется SDK не ниже 1.4.5.0; приложение ExteraGram 12.5.1 указано отдельно. Совместимость конкретной версии AyuGram не подтверждена. Пошаговая инструкция находится в [docs/GITHUB_INSTALLATION_RU.md](docs/GITHUB_INSTALLATION_RU.md).

Для отладки на Windows подключите устройство с включённой USB-отладкой и выполните в PowerShell:

```powershell
adb devices
adb logcat -s plugin.ayubirthdays
```

Установка через ADB возможна только после проверки точного application ID, наличия ADB и доступности DevServer у конкретной сборки. Не используйте путь ExteraGram вслепую для AyuGram.

## Текущие файлы

- `dist/ayubirthdays.py` — самодостаточная сборка для локальной разработки и проверки.
- `plugins/ayubirthdays/ayubirthdays.plugin` — файл для каталога Git-репозитория ExteraGram.
- `extera-plugins.json` — индекс с рассчитанными SHA-256 и размером.
- `src/` — плагин и независимая логика моделей/хранилища.
- `tests/` — локальные проверки бизнес-логики.
- `docs/` — исследование SDK, архитектура и ограничения.

## Сборка и проверка

Нужен Python 3.11 или новее. В PowerShell из папки проекта запустите:

```powershell
python build_plugin.py
python build_index.py
python -m unittest discover -s tests -v
python build_index.py --check
```

GitHub Actions проверяет изменения при push и pull request. Ручной workflow собирает release candidate как скачиваемый артефакт, но не публикует релиз.

Подробности прогресса и неподтверждённых возможностей находятся в `WORKLOG.md`, `NEXT_STEPS.md` и `docs/TECHNICAL_LIMITATIONS.md`.
