"""Задать логин и пароль администратора из командной строки (если забыли пароль или не знаете его).

    python admin_tool.py ЛОГИН ПАРОЛЬ

Данные берутся из той же папки data, что и у сервера (переменная HIN_DATA, если она задана). Сервер можно не останавливать.
"""
import sys

import app

if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Использование: python admin_tool.py ЛОГИН ПАРОЛЬ")
        sys.exit(2)
    ok, msg = app.set_admin(sys.argv[1], sys.argv[2])
    print(msg)
    sys.exit(0 if ok else 1)
