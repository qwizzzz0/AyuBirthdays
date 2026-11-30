"""Собирает самодостаточный однофайловый Python-плагин для импорта в клиент."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
core = (ROOT / "src" / "ayubirthdays_core.py").read_text(encoding="utf-8")
plugin = (ROOT / "src" / "ayubirthdays.py").read_text(encoding="utf-8")
plugin = plugin.replace(
    "from ayubirthdays_core import LocalStore, age_on, display_birthday, format_birthday, parse_birthday\n",
    "",
)
target = ROOT / "dist" / "ayubirthdays.py"
target.parent.mkdir(parents=True, exist_ok=True)
bundle = "# Встроенный модуль ayubirthdays_core.py\n" + core + "\n\n# Точка входа плагина\n" + plugin
target.write_text(bundle, encoding="utf-8", newline="\n")

# По документации ExteraGram .plugin — Python source с AST metadata.
# Каталог репозитория принимает именно это расширение.
distribution = ROOT / "plugins" / "ayubirthdays" / "ayubirthdays.plugin"
distribution.parent.mkdir(parents=True, exist_ok=True)
distribution.write_text(bundle, encoding="utf-8", newline="\n")
print("Создан", target)
print("Создан", distribution)
