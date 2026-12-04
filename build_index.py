"""Создаёт или проверяет Git-индекс репозитория ExteraGram."""

import argparse
import ast
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PLUGINS_DIR = ROOT / "plugins"
INDEX_PATH = ROOT / "extera-plugins.json"
PLUGIN_SUFFIX = ".plugin"
MAX_PLUGIN_BYTES = 2 * 1024 * 1024
MAX_INDEX_BYTES = 1024 * 1024
META_FIELDS = ("id", "name", "description", "author", "version", "icon",
               "app_version", "sdk_version", "requirements", "category")
REQUIRED_PLUGIN_FIELDS = ("id", "name", "version", "category")
CATEGORIES = {"appearance", "chats", "media", "privacy", "tools", "integrations", "fun", "libraries"}


def fail(message):
    raise ValueError(message)


def read_metadata(path):
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
    except (OSError, UnicodeError, SyntaxError) as error:
        fail("%s: не удалось прочитать Python .plugin: %s" % (path, error))
    metadata = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            key = name[2:-2] if name.startswith("__") and name.endswith("__") else None
            if key in META_FIELDS:
                try:
                    metadata[key] = ast.literal_eval(node.value)
                except (ValueError, TypeError):
                    fail("%s: metadata %s должна быть простой константой" % (path, name))
    missing = [key for key in REQUIRED_PLUGIN_FIELDS if not metadata.get(key)]
    if missing:
        fail("%s: отсутствуют metadata: %s" % (path, ", ".join(missing)))
    if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{1,31}", metadata["id"]):
        fail("%s: недопустимый plugin id %r" % (path, metadata["id"]))
    if path.stem != metadata["id"]:
        fail("%s: имя файла должно совпадать с plugin id %s" % (path, metadata["id"]))
    if not isinstance(metadata["version"], str) or not re.match(r"^\d+(?:\.\d+)*", metadata["version"]):
        fail("%s: версия должна начинаться с числовой версии" % path)
    categories = metadata["category"]
    categories = [categories] if isinstance(categories, str) else categories
    if not isinstance(categories, (list, tuple)) or not categories or len(categories) > 3:
        fail("%s: category должна быть одним значением или списком до трёх категорий" % path)
    invalid = [item for item in categories if item not in CATEGORIES]
    if invalid:
        fail("%s: неизвестные категории: %s" % (path, ", ".join(invalid)))
    if not isinstance(metadata.get("sdk_version"), str) or not metadata["sdk_version"].startswith(">="):
        fail("%s: ожидается явное минимальное sdk_version" % path)
    if not isinstance(metadata.get("app_version"), str) or not metadata["app_version"].startswith(">="):
        fail("%s: ожидается явное минимальное app_version" % path)
    # Это приложение использует документированный account-scoped helper API.
    if metadata["sdk_version"] != ">=1.4.5.0":
        fail("%s: SDK requirement AyuBirthdays должен оставаться >=1.4.5.0" % path)
    if path.stat().st_size > MAX_PLUGIN_BYTES:
        fail("%s: .plugin превышает лимит 2 MiB" % path)
    # Проверяем, что дистрибутив не ссылается на локальную core-библиотеку.
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.level or node.module == "ayubirthdays_core"):
            fail("%s: .plugin зависит от внешнего локального модуля" % path)
    return metadata


def validate_dependencies(path):
    """Разрешает только Python stdlib и импорты SDK, предоставляемые клиентом."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    sdk_roots = {"android", "android_utils", "base_plugin", "client_utils", "file_utils", "ui", "org"}
    stdlib = getattr(sys, "stdlib_module_names", set())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots = [alias.name.split(".", 1)[0] for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots = [node.module.split(".", 1)[0]]
        else:
            continue
        for root in roots:
            if root not in sdk_roots and root not in stdlib:
                fail("%s: неизвестная внешняя Python-зависимость %r" % (path, root))


def repository_config(previous=None):
    config = {"schema": 1, "name": "AyuBirthdays", "description":
              "Тестовые плагины и сборки AyuBirthdays для ExteraGram/AyuGram"}
    homepage = os.environ.get("AYUBIRTHDAYS_REPOSITORY_URL", "").strip()
    if not homepage and isinstance(previous, dict):
        homepage = str(previous.get("homepage", "")).strip()
    if homepage:
        if not re.fullmatch(r"https://github\.com/[^/\s]+/[^/\s]+/?", homepage):
            fail("AYUBIRTHDAYS_REPOSITORY_URL должен быть HTTPS URL вида https://github.com/owner/repository")
        config["homepage"] = homepage.rstrip("/")
    return config


def create_index(previous=None):
    if not PLUGINS_DIR.is_dir():
        fail("Не найдена папка plugins")
    previous = previous or {}
    previous_plugins = {entry.get("id"): entry for entry in previous.get("plugins", [])
                        if isinstance(entry, dict)}
    entries = []
    files = sorted(PLUGINS_DIR.rglob("*.plugin"))
    if not files:
        fail("В plugins/ нет распространяемых файлов .plugin")
    for path in files:
        metadata = read_metadata(path)
        validate_dependencies(path)
        raw = path.read_bytes()
        entry = dict(metadata)
        if isinstance(entry.get("requirements"), (list, tuple)):
            entry["requirements"] = ", ".join(entry["requirements"])
        entry.update({"file": path.relative_to(ROOT).as_posix(),
                      "sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw)})
        old = previous_plugins.get(metadata["id"], {})
        if old.get("sha256") == entry["sha256"] and old.get("updated_at"):
            entry["updated_at"] = old["updated_at"]
        else:
            entry["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        entries.append(entry)
    ids = [entry["id"] for entry in entries]
    if len(ids) != len(set(ids)):
        duplicates = sorted({plugin_id for plugin_id in ids if ids.count(plugin_id) > 1})
        fail("Повторяются plugin id: " + ", ".join(duplicates))
    index = {**repository_config(previous), "plugins": entries}
    encoded = (json.dumps(index, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if len(encoded) > MAX_INDEX_BYTES:
        fail("extera-plugins.json превышает лимит 1 MiB")
    return index, encoded


def validate_index(index):
    if not isinstance(index, dict) or index.get("schema") != 1 or not index.get("name"):
        fail("Индекс должен иметь schema=1 и name")
    plugins = index.get("plugins")
    if not isinstance(plugins, list):
        fail("Поле plugins должно быть списком")
    ids = []
    for entry in plugins:
        required = ("id", "name", "version", "file", "sha256", "size")
        if not isinstance(entry, dict) or any(not entry.get(key) for key in required):
            fail("В записи плагина отсутствует обязательное поле")
        ids.append(entry["id"])
        relative = Path(entry["file"])
        if relative.is_absolute() or ".." in relative.parts:
            fail("file path должен быть безопасным относительным путём: %s" % entry["file"])
        path = (ROOT / relative).resolve()
        if not path.is_relative_to(ROOT) or not path.is_file():
            fail("Файл из индекса отсутствует или выходит за границы проекта: %s" % entry["file"])
        raw = path.read_bytes()
        metadata = read_metadata(path)
        validate_dependencies(path)
        if entry["id"] != metadata["id"] or entry["version"] != metadata["version"]:
            fail("ID или версия в индексе не совпадают с файлом %s" % entry["file"])
        if entry["size"] != len(raw) or entry["sha256"] != hashlib.sha256(raw).hexdigest():
            fail("Размер/SHA-256 в индексе не совпадает с %s" % entry["file"])
        for key in META_FIELDS:
            if key in metadata:
                expected = metadata[key]
                if key == "requirements" and isinstance(expected, (list, tuple)):
                    expected = ", ".join(expected)
                if entry.get(key) != expected:
                    fail("Metadata %s в индексе не совпадает с %s" % (key, entry["file"]))
        if not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]):
            fail("SHA-256 должен быть lowercase hex")
        if not isinstance(entry["size"], int) or entry["size"] <= 0:
            fail("Размер файла должен быть положительным целым числом")
    if len(ids) != len(set(ids)):
        fail("В индексе дублируются plugin id")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="проверить индекс, не записывая его")
    args = parser.parse_args(argv)
    try:
        previous = json.loads(INDEX_PATH.read_text(encoding="utf-8")) if INDEX_PATH.exists() else {}
        index, expected = create_index(previous)
        validate_index(index)
        if args.check:
            if not INDEX_PATH.exists() or INDEX_PATH.read_bytes() != expected:
                fail("Индекс устарел. Запустите: python build_index.py")
            print("extera-plugins.json: OK (%d plugin)" % len(index["plugins"]))
        else:
            INDEX_PATH.write_bytes(expected)
            print("Создан и проверен extera-plugins.json (%d plugin)" % len(index["plugins"]))
    except (OSError, json.JSONDecodeError, ValueError) as error:
        print("Ошибка индекса: %s" % error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
