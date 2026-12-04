"""Собирает самодостаточный однофайловый Python-плагин для импорта в клиент."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
core = (ROOT / "src" / "ayubirthdays_core.py").read_text(encoding="utf-8")
plugin = (ROOT / "src" / "ayubirthdays.py").read_text(encoding="utf-8")
plugin = "\n".join(line for line in plugin.splitlines()
                    if not line.startswith("from ayubirthdays_core import ")) + "\n"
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
