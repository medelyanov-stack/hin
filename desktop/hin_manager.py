"""Хин-мир: менеджер сервера. Запускает сервер, создаёт аккаунты, выдаёт монеты, банит, открывает админ-панель."""
import tkinter as tk
from tkinter import messagebox, ttk

from manager_base import BaseManager, ask
from manager_core import ApiError, EmbeddedServer, add_server_path, app_data_dir

add_server_path()

HELP = """Хин-мир: менеджер сервера

ПЕРВЫЙ ЗАПУСК
1. Вкладка «Сервер», кнопка «Запустить сервер». Программа попросит создать администратора: логин и пароль (от 12 символов).
2. «Открыть админ-панель» откроет сайт управления в браузере. Сайт для пользователей открывается по адресу сервера (кнопка не нужна, адрес указан на вкладке).

АККАУНТЫ (вкладка «Аккаунты»)
 - «Создать»: логин, пароль (можно оставить пустым, тогда создастся случайный) и стартовые монеты.
 - «Сбросить пароль»: выдаёт новый пароль, старые входы закрываются.
 - «Выдать монеты»: положительное число добавляет, отрицательное списывает.
 - «Бан / разбан» и «Мут в чате» (минуты, 0 снимает мут).
Войти в менеджер нужно один раз: логин и пароль администратора.

ТЕЛЕГРАМ-БОТ И ОПЛАТА
Вкладка «Настройки»: имя бота и ключ (кнопка «Сгенерировать ключ бота»). Этот же ключ укажите у бота в HIN_BOT_KEY. Платёжный токен вводится только у бота (HIN_PAY_TOKEN). Подробности в README.

ДОСТУП ИЗ ИНТЕРНЕТА
На вашем компьютере сервер видят только устройства в вашей сети. Для всех пользователей нужен постоянный сервер с HTTPS: запустите там server/app.py, а эту программу используйте для первоначальной настройки.

РЕЗЕРВНЫЕ КОПИИ
Кнопка «Папка с данными»: в ней база, фото и файл secret.key. Копируйте папку целиком. Без secret.key история чата не читается.

БЕЗ ДОМЕНА
 - Telegram-бот домена не требует вообще: он сам опрашивает Telegram. Запускайте его на вкладке «Telegram-бот».
 - Телефонам нужен адрес сервера, доступный из интернета. Без покупки домена есть три способа:
   1) Cloudflare Tunnel «быстрый туннель»: на компьютере с сервером выполните  cloudflared tunnel --url http://localhost:PORT  - программа выдаст адрес https://что-то.trycloudflare.com. Он бесплатный, с HTTPS, но меняется при каждом запуске.
   2) Tailscale: бесплатная частная сеть. Установите на компьютер и телефоны, подключайтесь по адресу вида http://имя-компьютера:PORT. Подходит для небольшой группы.
   3) Та же домашняя сеть Wi-Fi: адрес вида http://192.168.x.x:PORT (узнайте командой ipconfig). Для сборок Android нужен флаг -PallowHttp=true.
 - Для постоянной работы всей школы лучше дешёвый VPS и домен (см. инструкцию).
"""


class HinManager(BaseManager):
    TITLE = "Хин-мир: менеджер сервера"
    ACCENT = "#d2382b"
    HELP = HELP
    BOT_ENV = "HIN"
    SETTINGS_FIELDS = [
        ("HIN_BOT_USERNAME", "Имя Telegram-бота", "Без @, например hin_world_bot"),
        ("HIN_PAY_TOKEN", "Платёжный токен", "Токен провайдера платежей из @BotFather (нужен для приёма оплаты)"),
        ("HIN_BOT_KEY", "Ключ бота", "Общий секрет сервера и бота. Нажмите «Сгенерировать ключ бота»."),
    ]

    def has_admin(self, mod):
        c = mod.connect()
        try:
            return c.execute("SELECT 1 FROM users WHERE is_admin=1 LIMIT 1").fetchone() is not None
        finally:
            c.close()

    def first_admin(self, mod):
        data = ask(self.root, "Первый запуск: создайте администратора", [
            ("login", "Логин", "text"), ("pw", "Пароль (от 12 символов)", "secret"), ("pw2", "Пароль ещё раз", "secret")], ok_text="Создать")
        if not data:
            return False
        name = data["login"].strip()
        if not mod.NAME_RE.match(name):
            messagebox.showerror("Логин", "Логин: 3-20 символов, буквы, цифры и _")
            return False
        if data["pw"] != data["pw2"] or len(data["pw"]) < 12:
            messagebox.showerror("Пароль", "Пароли должны совпадать и быть от 12 символов")
            return False
        c = mod.connect()
        try:
            c.execute("INSERT INTO users(username,username_lc,pass_hash,created,coins,is_admin) VALUES(?,?,?,?,0,1)",
                      (name, name.lower(), mod.hash_pw(data["pw"]), mod.now()))
            c.commit()
        except Exception:  # noqa: BLE001
            messagebox.showerror("Администратор", "Такой логин уже существует")
            return False
        finally:
            c.close()
        return True

    def login(self, api, user, password):
        api.token = api.post("/api/admin/login", {"username": user, "password": password})["token"]

    def build_accounts(self, page):
        top = ttk.Frame(page)
        top.pack(fill="x")
        self.q = tk.StringVar()
        e = ttk.Entry(top, textvariable=self.q, width=28)
        e.pack(side="left")
        e.bind("<Return>", lambda _e: self.refresh())
        ttk.Button(top, text="Найти / обновить", command=self.refresh).pack(side="left", padx=6)
        self.tree = ttk.Treeview(page, columns=("coins", "state"), selectmode="browse", height=16)
        for col, text, w in (("#0", "Имя", 240), ("coins", "Монеты", 100), ("state", "Статус", 260)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w)
        self.tree.pack(fill="both", expand=True, pady=8)
        row = ttk.Frame(page)
        row.pack(fill="x")
        for text, fn in (("Создать", self.create), ("Сбросить пароль", self.reset), ("Выдать монеты", self.grant),
                         ("Бан / разбан", self.ban), ("Мут в чате", self.mute)):
            ttk.Button(row, text=text, command=fn).pack(side="left", padx=(0, 6))
        self.users = {}

    def refresh(self):
        from urllib.parse import quote
        d = self.call(lambda a: a.get("/api/admin/users?q=" + quote(self.q.get().strip())))
        if d is None:
            return
        import time
        self.tree.delete(*self.tree.get_children())
        self.users = {}
        for u in d["users"]:
            self.users[str(u["id"])] = u
            if u["banned"]:
                state = "заблокирован"
            elif u["muted_until"] > time.time():
                state = "мут в чате"
            else:
                state = "активен"
            if u["is_admin"]:
                state += " · админ"
            if u["donor"]:
                state += " · покровитель"
            self.tree.insert("", "end", iid=str(u["id"]), text=u["username"], values=(u["coins"], state))

    def selected(self):
        s = self.tree.selection()
        if not s:
            messagebox.showinfo("Аккаунты", "Выберите аккаунт в списке.")
            return None
        return self.users.get(s[0])

    def create(self):
        data = ask(self.root, "Новый аккаунт", [("u", "Логин", "text"), ("p", "Пароль (пусто = случайный)", "text"), ("c", "Стартовые монеты", "text")], ok_text="Создать")
        if not data:
            return
        try:
            coins = int(data["c"] or 20)
        except ValueError:
            return messagebox.showerror("Монеты", "Введите число")
        r = self.call(lambda a: a.post("/api/admin/users", {"username": data["u"].strip(), "password": data["p"], "coins": coins}))
        if r:
            self.show_creds([(r["username"], r["username"], r["password"])])
            self.refresh()

    def reset(self):
        u = self.selected()
        if u and messagebox.askyesno("Сброс пароля", "Выдать %s новый пароль?" % u["username"]):
            r = self.call(lambda a: a.post("/api/admin/users/%d/reset" % u["id"]))
            if r:
                self.show_creds([(u["username"], u["username"], r["password"])], "Новый пароль")

    def grant(self):
        u = self.selected()
        if not u:
            return
        data = ask(self.root, "Выдать монеты: " + u["username"], [("n", "Количество (минус - списать)", "text")], ok_text="Выдать")
        if data:
            try:
                n = int(data["n"])
            except ValueError:
                return messagebox.showerror("Монеты", "Введите целое число")
            if self.call(lambda a: a.post("/api/admin/users/%d/grant" % u["id"], {"amount": n})):
                self.refresh()

    def ban(self):
        u = self.selected()
        if u:
            action = "unban" if u["banned"] else "ban"
            if self.call(lambda a: a.post("/api/admin/users/%d/%s" % (u["id"], action))):
                self.refresh()

    def mute(self):
        u = self.selected()
        if not u:
            return
        data = ask(self.root, "Мут в чате: " + u["username"], [("m", "Минут (0 - снять)", "text")], ok_text="Применить")
        if data:
            try:
                m = int(data["m"])
            except ValueError:
                return messagebox.showerror("Минуты", "Введите число")
            if self.call(lambda a: a.post("/api/admin/users/%d/mute" % u["id"], {"minutes": m})):
                self.refresh()


def main():
    root = tk.Tk()
    server = EmbeddedServer("HIN_DATA", app_data_dir("HinWorld-Server"), port=5000)
    HinManager(root, server)
    root.mainloop()


if __name__ == "__main__":
    main()
