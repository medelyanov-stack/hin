"""Окно менеджера: вкладки «Сервер», «Аккаунты» (в наследнике) и «Помощь»."""
import json
import os
import secrets
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from manager_core import AdminApi, ApiError, BotRunner, lan_ips, public_ip
from manager_theme import BAD, CARD, MUTED, OK, apply_theme


class FormDialog(tk.Toplevel):
    """Простая форма. fields: (ключ, подпись, вид) где вид: text | secret | список вариантов [(значение, подпись), ...]."""

    def __init__(self, parent, title, fields, ok_text="Готово", hint=""):
        super().__init__(parent)
        self.title(title)
        self.resizable(False, False)
        self.transient(parent)
        self.result = None
        self.vars, self.choices = {}, {}
        body = ttk.Frame(self, padding=14)
        body.pack(fill="both", expand=True)
        if hint:
            ttk.Label(body, text=hint, wraplength=380, style="CardMuted.TLabel").grid(columnspan=2, sticky="w", pady=(0, 8))
        first = None
        for i, (key, label, kind) in enumerate(fields, start=1):
            ttk.Label(body, text=label).grid(row=i, column=0, sticky="e", padx=(0, 8), pady=4)
            var = tk.StringVar()
            self.vars[key] = var
            if isinstance(kind, list):
                self.choices[key] = {t: v for v, t in kind}
                w = ttk.Combobox(body, textvariable=var, values=[t for _, t in kind], state="readonly", width=34)
                if kind:
                    var.set(kind[0][1])
            else:
                w = ttk.Entry(body, textvariable=var, width=36, show="*" if kind == "secret" else "")
            w.grid(row=i, column=1, pady=4)
            first = first or w
        row = ttk.Frame(body)
        row.grid(row=len(fields) + 1, columnspan=2, pady=(12, 0))
        ttk.Button(row, text=ok_text, command=self.ok).pack(side="left", padx=4)
        ttk.Button(row, text="Отмена", command=self.destroy).pack(side="left", padx=4)
        self.bind("<Return>", lambda _e: self.ok())
        self.bind("<Escape>", lambda _e: self.destroy())
        if first:
            first.focus_set()
        self.grab_set()
        self.wait_window(self)

    def ok(self):
        out = {}
        for k, v in self.vars.items():
            val = v.get()
            out[k] = self.choices[k].get(val, val) if k in self.choices else val
        self.result = out
        self.destroy()


def ask(parent, title, fields, **kw):
    return FormDialog(parent, title, fields, **kw).result


class BaseManager:
    TITLE = "Менеджер сервера"
    PANEL_PATH = "/admin"
    HELP = ""
    DATA_DIR_NAME = "Server"
    SETTINGS_FIELDS = []  # (переменная окружения, подпись, подсказка)
    ACCENT = "#3b6cf6"
    BOT_ENV = ""  # приставка переменных бота: RKSH или HIN; пусто - вкладки бота нет

    def __init__(self, root, server):
        self.root = root
        self.server = server
        self.settings_path = os.path.join(server.data_dir, "settings.json")
        self.apply_settings()
        self.api = AdminApi(server.url)
        apply_theme(root, self.ACCENT)
        root.title(self.TITLE)
        root.geometry("980x700")
        root.minsize(820, 560)
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        head = ttk.Frame(root, padding=(24, 18, 24, 6), style="Bg.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text=self.TITLE, style="Title.TLabel").pack(side="left")
        self.btn_master = ttk.Button(head, text="Запустить всё", command=self.toggle_all)
        self.btn_master.pack(side="right")
        self.pill = ttk.Label(head, text="", style="Pill.TLabel")
        self.pill.pack(side="right", padx=14)
        self.nb = ttk.Notebook(root)
        self.nb.pack(fill="both", expand=True, padx=24, pady=(6, 20))
        self.bot = BotRunner()
        self.build_server_tab(self.add_tab("Главная"))
        self.build_accounts(self.add_tab("Аккаунты"))
        if self.SETTINGS_FIELDS:
            self.build_settings(self.add_tab("Настройки"))
        self.build_help(self.add_tab("Помощь"))
        self.refresh_status()
        self.pump_log()

    def add_tab(self, name):
        f = ttk.Frame(self.nb, padding=20, style="Card.TFrame")
        self.nb.add(f, text=name)
        return f

    # ------------------------------------------------------------ сервер

    def build_server_tab(self, page):
        """Главная: слева сервер, справа бот, ниже адреса для телефонов и общий журнал."""
        saved = self.load_settings()
        page.columnconfigure(0, weight=1, uniform="cols")
        page.columnconfigure(1, weight=1, uniform="cols")
        page.rowconfigure(2, weight=1)
        # сервер
        left = ttk.Frame(page, style="Card.TFrame")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        ttk.Label(left, text="Сервер", style="CardH2.TLabel").pack(anchor="w")
        self.status = ttk.Label(left, style="Ok.TLabel")
        self.status.pack(anchor="w", pady=(4, 0))
        self.url_label = ttk.Label(left, style="CardMuted.TLabel", wraplength=380, justify="left")
        self.url_label.pack(anchor="w", pady=(0, 10))
        row = ttk.Frame(left, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text="Порт", style="Card.TLabel").pack(side="left")
        self.port = tk.StringVar(value=str(self.server.port))
        self.port_entry = ttk.Entry(row, textvariable=self.port, width=7)
        self.port_entry.pack(side="left", padx=(8, 16))
        ttk.Button(row, text="Админ-панель", style="Ghost.TButton", command=self.open_panel).pack(side="left")
        ttk.Button(row, text="Данные", style="Ghost.TButton", command=self.open_data).pack(side="left", padx=8)
        self.share = tk.BooleanVar(value=saved.get("_share", True))
        ttk.Checkbutton(left, text="Пускать телефоны и другие компьютеры по IP (без домена)", variable=self.share,
                        style="Card.TCheckbutton", command=lambda: self.save_bot_setting(_share=bool(self.share.get()))).pack(anchor="w", pady=(10, 0))
        # бот
        right = ttk.Frame(page, style="Card.TFrame")
        right.grid(row=0, column=1, sticky="nsew")
        self.build_bot(right, saved)
        # адреса
        self.addr_box = ttk.Frame(page, style="Card.TFrame")
        self.addr_box.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        self.addr_widgets = []
        # журнал
        logbox = ttk.Frame(page, style="Card.TFrame")
        logbox.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=(10, 0))
        ttk.Label(logbox, text="Журнал", style="CardH2.TLabel").pack(anchor="w", pady=(0, 4))
        self.log = ScrolledText(logbox, height=10, state="disabled", font=("Consolas", 9))
        self.log.pack(fill="both", expand=True)

    # адреса, по которым сервер виден телефонам
    def address_rows(self, public=None):
        port = self.server.port
        rows = [("На этом компьютере", "http://127.0.0.1:%d" % port)]
        if self.share.get():
            for ip in lan_ips():
                rows.append(("В вашей Wi-Fi сети", "http://%s:%d" % (ip, port)))
            if public:
                rows.append(("Из интернета (нужно открыть порт на роутере)", "http://%s:%d" % (public, port)))
        return rows

    def draw_addresses(self, public=None):
        for w in self.addr_widgets:
            w.destroy()
        self.addr_widgets = []
        if not self.server.running:
            return
        for title, url in self.address_rows(public):
            line = ttk.Frame(self.addr_box, style="Card.TFrame")
            line.pack(fill="x", pady=2)
            a = ttk.Label(line, text=title, style="CardMuted.TLabel", width=44)
            b = ttk.Label(line, text=url, style="Card.TLabel", font=("Consolas", 10, "bold"))
            c = ttk.Button(line, text="Копировать", style="Ghost.TButton", command=lambda u=url: self.copy_text(u))
            a.pack(side="left")
            b.pack(side="left")
            c.pack(side="right")
            self.addr_widgets += [line, a, b, c]
        if self.share.get():
            hint = ttk.Label(self.addr_box, style="CardMuted.TLabel", wraplength=860, justify="left",
                             text="Введите такой адрес в приложении. Если телефон не подключается, нажмите «Открыть порт в Windows». Телефонам вне вашей сети нужен публичный адрес: "
                                  "открытый порт на роутере или туннель (см. «Помощь»). Без https пароли идут по сети открытым текстом, поэтому не используйте один пароль везде.")
            hint.pack(anchor="w", pady=(6, 0))
            fw = ttk.Button(self.addr_box, text="Открыть порт в Windows", style="Ghost.TButton", command=self.open_firewall)
            fw.pack(anchor="w", pady=(6, 0))
            self.addr_widgets += [hint, fw]

    def copy_text(self, text):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)

    def open_firewall(self):
        if not sys.platform.startswith("win"):
            return messagebox.showinfo("Порт", "Эта кнопка работает только в Windows.")
        port = self.server.port
        ps = ("Start-Process netsh -Verb RunAs -ArgumentList 'advfirewall firewall add rule name=\"%s %d\" dir=in action=allow protocol=TCP localport=%d'"
              % (self.TITLE, port, port))
        try:
            subprocess.Popen(["powershell", "-NoProfile", "-Command", ps])
            messagebox.showinfo("Порт", "Подтвердите запрос Windows. После этого телефоны в вашей сети смогут подключиться.")
        except OSError as e:
            messagebox.showerror("Порт", str(e))

    def fetch_public(self):
        def work():
            ip = public_ip()
            self.root.after(0, lambda: self.server.running and self.draw_addresses(ip))
        threading.Thread(target=work, daemon=True).start()

    def refresh_status(self):
        on = self.server.running
        self.status.config(text="● Работает" if on else "○ Остановлен", foreground=OK if on else BAD)
        self.pill.config(text="Сервер включён" if on else "Сервер выключен", foreground=OK if on else BAD)
        self.btn_master.config(text="Остановить всё" if on else "Запустить всё")
        self.url_label.config(text=("Адрес на этом компьютере: " + self.server.url) if on else "Данные хранятся на этом компьютере. Закрытие программы остановит сервер.")
        self.port_entry.state(["disabled"] if on else ["!disabled"])
        self.draw_addresses()

    def toggle_all(self):
        if self.server.running:
            self.stop_server()
        else:
            self.start_server()

    def pump_log(self):
        self.drain(self.server.log, "")
        self.drain(self.bot.log, "[бот] ")
        self.root.after(500, self.pump_log)

    def drain(self, q, prefix):
        try:
            while True:
                line = q.get_nowait()
                self.log.config(state="normal")
                self.log.insert("end", prefix + line + "\n")
                self.log.see("end")
                self.log.config(state="disabled")
        except Exception:
            pass

    def start_server(self):
        try:
            self.server.port = int(self.port.get())
            self.server.host = "0.0.0.0" if self.share.get() else "127.0.0.1"
        except ValueError:
            return messagebox.showerror("Порт", "Порт должен быть числом, например 5000")
        try:
            mod = self.server.load()
            if not self.has_admin(mod):
                if not self.first_admin(mod):
                    return
            self.server.start()
        except OSError as e:
            return messagebox.showerror("Не удалось запустить", "Порт %d занят или недоступен.\n%s" % (self.server.port, e))
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("Ошибка запуска", str(e))
        self.api = AdminApi(self.server.url)
        self.refresh_status()
        if self.share.get():
            self.fetch_public()
        if self.BOT_ENV and self.load_settings().get("_bot_auto", True) and self.load_settings().get("_bot_token"):
            self.start_bot(quiet=True)

    def stop_server(self):
        if self.bot.running:
            self.bot.stop()
            self.refresh_bot()
        self.server.stop()
        self.api.token = None
        self.refresh_status()

    def open_panel(self):
        if not self.server.running:
            return messagebox.showinfo("Админ-панель", "Сначала запустите сервер.")
        self.server.open_panel(self.PANEL_PATH)

    def open_data(self):
        path = self.server.data_dir
        try:
            if sys.platform.startswith("win"):
                os.startfile(path)  # noqa: S606
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except OSError:
            messagebox.showinfo("Папка с данными", path)

    def on_close(self):
        if self.server.running and not messagebox.askyesno("Выход", "Сервер работает. Закрыть программу и остановить сервер?"):
            return
        if self.bot.running:
            self.bot.stop()
        self.server.stop()
        self.root.destroy()

    # ------------------------------------------------------------ вход в API

    def ensure_login(self):
        if not self.server.running:
            messagebox.showinfo("Аккаунты", "Сначала запустите сервер (кнопка «Запустить всё»).")
            return False
        if self.api.token:
            return True
        data = ask(self.root, "Вход администратора", [("u", "Логин", "text"), ("p", "Пароль", "secret")], ok_text="Войти")
        if not data:
            return False
        try:
            self.login(self.api, data["u"].strip(), data["p"])
        except ApiError as e:
            messagebox.showerror("Вход", str(e))
            return False
        return True

    def call(self, fn):
        """Выполняет запрос с входом; при ошибке показывает сообщение. Вернёт результат или None."""
        if not self.ensure_login():
            return None
        try:
            return fn(self.api)
        except ApiError as e:
            if e.status in (401, 403):
                self.api.token = None
            messagebox.showerror("Ошибка", str(e))
            return None

    def show_creds(self, rows, title="Данные для входа"):
        """rows: список (имя, логин, пароль). Пароль показывается один раз."""
        w = tk.Toplevel(self.root)
        w.title(title)
        w.geometry("560x380")
        ttk.Label(w, text="Сохраните данные: пароль больше не покажут.", foreground=BAD).pack(anchor="w", padx=10, pady=(10, 4))
        box = ScrolledText(w, font=("Consolas", 10))
        box.pack(fill="both", expand=True, padx=10, pady=4)
        text = "\n".join("%s | логин: %s | пароль: %s" % r for r in rows)
        box.insert("1.0", text)
        row = ttk.Frame(w)
        row.pack(pady=8)

        def copy():
            self.root.clipboard_clear()
            self.root.clipboard_append(text)

        def save():
            path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="accounts.csv", filetypes=[("CSV", "*.csv")])
            if path:
                with open(path, "w", encoding="utf-8-sig") as f:
                    f.write("Имя;Логин;Пароль\n" + "\n".join(";".join(r) for r in rows))
        ttk.Button(row, text="Скопировать", command=copy).pack(side="left", padx=4)
        ttk.Button(row, text="Сохранить в CSV", command=save).pack(side="left", padx=4)
        ttk.Button(row, text="Закрыть", command=w.destroy).pack(side="left", padx=4)

    # ------------------------------------------------------------ настройки

    def load_settings(self):
        try:
            with open(self.settings_path, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def apply_settings(self):
        """Настройки из файла становятся переменными окружения до загрузки сервера."""
        for k, v in self.load_settings().items():
            if v and not k.startswith("_") and k not in os.environ:
                os.environ[k] = str(v)

    def build_settings(self, page):
        saved = self.load_settings()
        self.setting_vars = {}
        ttk.Label(page, text="Изменения применятся после перезапуска программы.", style="CardMuted.TLabel").grid(columnspan=2, sticky="w", pady=(0, 10))
        for i, (env, label, hint) in enumerate(self.SETTINGS_FIELDS, start=1):
            ttk.Label(page, text=label).grid(row=i * 2 - 1, column=0, sticky="ne", padx=(0, 10), pady=(6, 0))
            var = tk.StringVar(value=saved.get(env, ""))
            self.setting_vars[env] = var
            ttk.Entry(page, textvariable=var, width=52).grid(row=i * 2 - 1, column=1, sticky="w", pady=(6, 0))
            ttk.Label(page, text=hint, style="CardMuted.TLabel", wraplength=480).grid(row=i * 2, column=1, sticky="w")
        row = ttk.Frame(page)
        row.grid(columnspan=2, pady=14, sticky="w")
        ttk.Button(row, text="Сохранить", command=self.save_settings).pack(side="left")
        if "RKSH_BOT_KEY" in self.setting_vars or "HIN_BOT_KEY" in self.setting_vars:
            ttk.Button(row, text="Сгенерировать ключ бота", command=self.gen_key).pack(side="left", padx=8)

    def gen_key(self):
        for env, var in self.setting_vars.items():
            if env.endswith("BOT_KEY"):
                var.set(secrets.token_urlsafe(32))

    def save_settings(self):
        data = self.load_settings()
        data.update({k: v.get().strip() for k, v in self.setting_vars.items()})
        with open(self.settings_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        messagebox.showinfo("Настройки", "Сохранено. Перезапустите программу, чтобы изменения вступили в силу.")

    # ------------------------------------------------------------ Telegram-бот

    def save_bot_setting(self, **kw):
        data = self.load_settings()
        data.update(kw)
        with open(self.settings_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def build_bot(self, page, s=None):
        s = s or self.load_settings()
        ttk.Label(page, text="Telegram-бот", style="CardH2.TLabel").pack(anchor="w")
        self.bot_status = ttk.Label(page, style="Ok.TLabel")
        self.bot_status.pack(anchor="w", pady=(4, 8))
        form = ttk.Frame(page, style="Card.TFrame")
        form.pack(fill="x")
        form.columnconfigure(1, weight=1)
        self.bot_token = tk.StringVar(value=s.get("_bot_token", ""))
        self.bot_proxy = tk.StringVar(value=s.get("_tg_proxy", ""))
        self.bot_api = tk.StringVar(value=s.get("_tg_api", ""))
        for i, (label, var, secret) in enumerate((("Токен", self.bot_token, True), ("Прокси", self.bot_proxy, False), ("Зеркало API", self.bot_api, False))):
            ttk.Label(form, text=label, style="CardMuted.TLabel").grid(row=i, column=0, sticky="w", pady=3, padx=(0, 10))
            ttk.Entry(form, textvariable=var, show="*" if secret else "").grid(row=i, column=1, sticky="ew", pady=3)
        ttk.Label(page, text="Если Telegram у вас заблокирован, укажите прокси (http://адрес:порт или socks5://адрес:порт) или зеркало API.",
                  style="CardMuted.TLabel", wraplength=380, justify="left").pack(anchor="w", pady=(4, 6))
        self.bot_auto = tk.BooleanVar(value=bool(s.get("_bot_auto", True)))
        ttk.Checkbutton(page, text="Включать бота вместе с сервером", variable=self.bot_auto, style="Card.TCheckbutton",
                        command=lambda: self.save_bot_setting(_bot_auto=bool(self.bot_auto.get()))).pack(anchor="w")
        row = ttk.Frame(page, style="Card.TFrame")
        row.pack(fill="x", pady=(8, 0))
        self.btn_bot_toggle = ttk.Button(row, text="Включить бота", command=self.toggle_bot)
        self.btn_bot_toggle.pack(side="left")
        ttk.Button(row, text="Проверить связь", style="Ghost.TButton", command=self.check_bot).pack(side="left", padx=8)
        self.btn_bot_open = ttk.Button(row, text="Открыть", style="Ghost.TButton", command=lambda: __import__("webbrowser").open("https://t.me/" + self.bot.username))
        self.btn_bot_open.pack(side="left")
        self.refresh_bot()

    def refresh_bot(self):
        on = self.bot.running
        self.bot_status.config(text=("● @%s работает" % self.bot.username) if on else "○ Выключен", foreground=OK if on else BAD)
        self.btn_bot_toggle.config(text="Выключить бота" if on else "Включить бота")
        self.btn_bot_open.state(["!disabled"] if on else ["disabled"])

    def toggle_bot(self):
        if self.bot.running:
            self.stop_bot()
        else:
            self.start_bot()

    def net_settings(self):
        return self.bot_proxy.get().strip(), self.bot_api.get().strip()

    def check_bot(self):
        """Проверка связи с Telegram в фоне, чтобы окно не зависало."""
        token = self.bot_token.get().strip()
        if not token:
            return messagebox.showinfo("Бот", "Вставьте токен от @BotFather.")
        proxy, api = self.net_settings()

        def work():
            try:
                good, text = self.bot.check(token, proxy, api)
            except Exception as e:  # noqa: BLE001
                good, text = False, str(e)
            self.bot.log.put(("Проверка связи: " if good else "Проверка связи не прошла: ") + text)
            self.root.after(0, lambda: (messagebox.showinfo if good else messagebox.showwarning)("Связь с Telegram", text))
        threading.Thread(target=work, daemon=True).start()

    def start_bot(self, quiet=False):
        if not self.server.running:
            if not quiet:
                messagebox.showinfo("Бот", "Сначала запустите сервер (кнопка «Запустить всё»).")
            return
        s = self.load_settings()
        key = s.get(self.BOT_ENV + "_BOT_KEY") or os.environ.get(self.BOT_ENV + "_BOT_KEY") or secrets.token_urlsafe(32)
        token = self.bot_token.get().strip() if hasattr(self, "bot_token") else s.get("_bot_token", "")
        proxy, api = self.net_settings() if hasattr(self, "bot_proxy") else (s.get("_tg_proxy", ""), s.get("_tg_api", ""))
        try:
            self.bot.start(token, key, self.server.url, self.server.module, pay=s.get(self.BOT_ENV + "_PAY_TOKEN", ""), proxy=proxy, api=api)
        except ApiError as e:
            self.bot.log.put("Бот не запущен: " + str(e))
            if not quiet:
                messagebox.showerror("Бот", str(e))
            return
        self.save_bot_setting(_bot_token=token, _tg_proxy=proxy, _tg_api=api, **{self.BOT_ENV + "_BOT_KEY": key})
        self.refresh_bot()

    def stop_bot(self):
        self.bot.stop()
        self.refresh_bot()

    # ------------------------------------------------------------ помощь

    def build_help(self, page):
        box = ScrolledText(page, wrap="word", font=("Segoe UI", 10))
        box.pack(fill="both", expand=True)
        box.insert("1.0", self.HELP)
        box.config(state="disabled")

    # ------------------------------------------------------------ для наследников

    def has_admin(self, mod):
        raise NotImplementedError

    def first_admin(self, mod):
        raise NotImplementedError

    def login(self, api, user, password):
        raise NotImplementedError

    def build_accounts(self, page):
        raise NotImplementedError
