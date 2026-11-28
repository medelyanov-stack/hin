"""Служебные команды. Логин и пароль админа нигде не лежат в коде:
пароль вводится здесь и сохраняется только в виде хэша в базе.

    python manage.py create-admin
    python manage.py set-password ИМЯ
"""
import getpass
import sys

import app as hin


def ask_password():
    while True:
        p1 = getpass.getpass("Пароль (от 12 символов): ")
        p2 = getpass.getpass("Ещё раз: ")
        if p1 != p2:
            print("Не совпадают.")
        elif len(p1) < 12:
            print("Слишком короткий.")
        else:
            return p1


def create_admin():
    name = input("Логин админа: ").strip()
    if not hin.NAME_RE.match(name):
        sys.exit("Логин: 3-20 символов, буквы, цифры, _")
    pw = ask_password()
    c = hin.connect()
    try:
        c.execute("INSERT INTO users(username,username_lc,pass_hash,created,coins,is_admin) VALUES(?,?,?,?,0,1)",
                  (name, name.lower(), hin.hash_pw(pw), hin.now()))
        c.commit()
    except Exception:
        # такой пользователь есть - делаем его админом и меняем пароль
        c.execute("UPDATE users SET is_admin=1, pass_hash=? WHERE username_lc=?", (hin.hash_pw(pw), name.lower()))
        c.commit()
    print("Готово. Вход в панель: /admin")


def set_password(name):
    pw = ask_password()
    c = hin.connect()
    cur = c.execute("UPDATE users SET pass_hash=? WHERE username_lc=?", (hin.hash_pw(pw), name.lower()))
    c.execute("DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE username_lc=?)", (name.lower(),))
    c.commit()
    print("Пароль обновлён" if cur.rowcount else "Пользователь не найден")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "create-admin":
        create_admin()
    elif cmd == "set-password" and len(sys.argv) > 2:
        set_password(sys.argv[2])
    else:
        print(__doc__)
