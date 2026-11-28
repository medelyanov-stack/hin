"""Хин-мир: настольный клиент. Запуск: python hin_desktop.py"""
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from manager_theme import apply_theme
from hin_api import ApiError, Client, DEFAULT_SERVER, load_settings, save_settings

KINDS = {"Вопрос": "question", "Ошибка": "bug", "Предложение": "idea"}
STATUS = {"open": "открыто", "answered": "есть ответ", "closed": "закрыто"}


def pfx(p):
    return "[%s] " % p["title"] if p else ""


class App:
    def __init__(self, root):
        self.root = root
        apply_theme(root, "#d2382b")
        root.title("Хин-мир")
        root.geometry("980x680")
        root.minsize(760, 520)
        s = load_settings()
        self.api = Client(s.get("server", DEFAULT_SERVER), s.get("token"))
        self.me = None
        self.chat_last = 0
        self.chat_job = None
        self.frame = None
        self.boot()

    # ------------------------------------------------------------ служебное

    def bg(self, fn, ok=None):
        """Сетевой вызов в потоке, чтобы окно не зависало."""
        def run():
            try:
                res = fn()
            except ApiError as e:
                self.root.after(0, lambda err=e: self.fail(err))
                return
            if ok:
                self.root.after(0, lambda: ok(res))
        threading.Thread(target=run, daemon=True).start()

    def fail(self, e):
        if e.status == 401:
            # устаревший токен: тихо возвращаем на экран входа
            self.api.token = None
            was_in = self.me is not None
            self.me = None
            self.login_screen("Сессия закончилась, войдите снова" if was_in else "")
            return
        messagebox.showerror("Ошибка", str(e))

    def swap(self):
        if self.chat_job:
            self.root.after_cancel(self.chat_job)
            self.chat_job = None
        if self.frame:
            self.frame.destroy()
        self.frame = ttk.Frame(self.root, padding=12)
        self.frame.pack(fill="both", expand=True)
        return self.frame

    def boot(self):
        if self.api.token:
            self.bg(self.api.me, self.main_screen)
            # пока ждём ответ - показываем форму входа; успешный вход её заменит
        self.login_screen()

    # ------------------------------------------------------------ вход

    def login_screen(self, msg=""):
        f = self.swap()
        box = ttk.Frame(f)
        box.place(relx=0.5, rely=0.45, anchor="center")
        ttk.Label(box, text="Хин-мир", font=("Georgia", 26, "bold")).grid(columnspan=2, pady=(0, 12))
        if msg:
            ttk.Label(box, text=msg, foreground="#b3261e").grid(columnspan=2)
        srv, name, pw = tk.StringVar(value=self.api.server), tk.StringVar(), tk.StringVar()
        for i, (label, var, hide) in enumerate((("Сервер", srv, False), ("Имя", name, False), ("Пароль", pw, True))):
            ttk.Label(box, text=label).grid(row=i + 2, column=0, sticky="e", padx=6, pady=4)
            e = ttk.Entry(box, textvariable=var, width=32, show="*" if hide else "")
            e.grid(row=i + 2, column=1, pady=4)
        def go(mode):
            self.api.server = srv.get().strip().rstrip("/")
            def done(_):
                save_settings({"server": self.api.server, "token": self.api.token})
                self.bg(self.api.me, self.main_screen)
            self.bg(lambda: self.api.auth(mode, name.get().strip(), pw.get()), done)
        row = ttk.Frame(box)
        row.grid(row=5, columnspan=2, pady=12)
        ttk.Button(row, text="Войти", command=lambda: go("login")).pack(side="left", padx=4)
        ttk.Button(row, text="Регистрация", command=lambda: go("register")).pack(side="left", padx=4)

    # ------------------------------------------------------------ главное окно

    def main_screen(self, me):
        self.me = me
        f = self.swap()
        top = ttk.Frame(f)
        top.pack(fill="x")
        self.who = ttk.Label(top, font=("Segoe UI", 10, "bold"))
        self.who.pack(side="right")
        self.refresh_who()
        nb = ttk.Notebook(f)
        nb.pack(fill="both", expand=True, pady=(6, 0))
        self.tabs = {}
        for title, build in (("Хины", self.tab_info), ("Чат", self.tab_chat), ("Магазин", self.tab_shop),
                             ("Галерея", self.tab_gallery), ("Викторина", self.tab_quiz), ("Опросы", self.tab_polls),
                             ("Поддержка", self.tab_support), ("Профиль", self.tab_profile)):
            page = ttk.Frame(nb, padding=8)
            nb.add(page, text=title)
            self.tabs[title] = page
            build(page)

    def refresh_who(self):
        self.who.config(text="%s%s    %d монет" % (pfx(self.me.get("prefix")), self.me["username"], self.me["coins"]))

    def reload_me(self):
        def ok(me):
            self.me = me
            self.refresh_who()
        self.bg(self.api.me, ok)

    # ------------------------------------------------------------ вкладки

    def tab_info(self, page):
        box = ScrolledText(page, wrap="word", font=("Segoe UI", 10))
        box.pack(fill="both", expand=True)
        box.tag_config("h", font=("Georgia", 14, "bold"), spacing1=10, spacing3=4)
        def fill(d):
            for sec in d["info"] + d["care"]:
                box.insert("end", sec["title"] + "\n", "h")
                for t in sec["text"]:
                    box.insert("end", t + "\n\n")
                for p in sec["points"]:
                    box.insert("end", "  • " + p + "\n")
            box.config(state="disabled")
        self.bg(self.api.info, fill)

    def tab_chat(self, page):
        box = ScrolledText(page, wrap="word", state="disabled", height=18)
        box.pack(fill="both", expand=True)
        box.tag_config("name", font=("Segoe UI", 10, "bold"))
        box.tag_config("time", foreground="#888888")
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(6, 0))
        text = tk.StringVar()
        entry = ttk.Entry(row, textvariable=text)
        entry.pack(side="left", fill="x", expand=True)

        def show(msgs):
            if msgs:
                box.config(state="normal")
                for m in msgs:
                    self.chat_last = max(self.chat_last, m["id"])
                    box.insert("end", pfx(m["prefix"]) + m["user"], "name")
                    box.insert("end", "  " + time.strftime("%H:%M", time.localtime(m["ts"])) + "\n", "time")
                    box.insert("end", m["text"] + "\n\n")
                box.config(state="disabled")
                box.see("end")

        def poll():
            if self.tabs.get("Чат") is None:
                return
            self.bg(lambda: self.api.chat(self.chat_last), show)
            self.chat_job = self.root.after(3000, poll)

        def send(_=None):
            t = text.get().strip()
            if t:
                text.set("")
                self.bg(lambda: self.api.send_chat(t), lambda _: self.bg(lambda: self.api.chat(self.chat_last), show))
        entry.bind("<Return>", send)
        ttk.Button(row, text="Отправить", command=send).pack(side="left", padx=(6, 0))
        poll()

    def tab_shop(self, page):
        ttk.Label(page, text="Префиксы", font=("Georgia", 13, "bold")).pack(anchor="w")
        pt = ttk.Treeview(page, columns=("price", "state"), height=5, selectmode="browse")
        pt.heading("#0", text="Префикс"); pt.heading("price", text="Цена"); pt.heading("state", text="Статус")
        pt.pack(fill="x")
        ttk.Label(page, text="Подарки", font=("Georgia", 13, "bold")).pack(anchor="w", pady=(10, 0))
        gt = ttk.Treeview(page, columns=("price",), height=6, selectmode="browse")
        gt.heading("#0", text="Подарок"); gt.heading("price", text="Цена")
        gt.pack(fill="x")
        to, note = tk.StringVar(), tk.StringVar()
        row = ttk.Frame(page)
        row.pack(fill="x", pady=6)
        ttk.Label(row, text="Кому:").pack(side="left")
        ttk.Entry(row, textvariable=to, width=16).pack(side="left", padx=4)
        ttk.Label(row, text="Подпись:").pack(side="left")
        ttk.Entry(row, textvariable=note, width=28).pack(side="left", padx=4)
        data = {}

        def load():
            def fill(d):
                data.update(d)
                pt.delete(*pt.get_children()); gt.delete(*gt.get_children())
                for p in d["prefixes"]:
                    st = "надет" if d["equipped"] == p["id"] else ("куплен" if p["owned"] else "")
                    pt.insert("", "end", iid="p%d" % p["id"], text=p["title"], values=(p["price"], st))
                for g in d["gifts"]:
                    gt.insert("", "end", iid="g%d" % g["id"], text="%s %s" % (g["emoji"], g["title"]), values=(g["price"],))
                self.reload_me()
            self.bg(self.api.shop, fill)

        def pid():
            s = pt.selection()
            return int(s[0][1:]) if s else None

        def buy():
            i = pid()
            if i: self.bg(lambda: self.api.buy_prefix(i), lambda _: load())

        def equip():
            i = pid()
            if i:
                eq = data.get("equipped") == i
                self.bg(lambda: self.api.equip_prefix(None if eq else i), lambda _: load())

        def gift():
            s = gt.selection()
            if not s:
                return messagebox.showinfo("Подарок", "Выберите подарок в списке")
            g = int(s[0][1:])
            self.bg(lambda: self.api.send_gift(g, to.get(), note.get()),
                    lambda _: (messagebox.showinfo("Готово", "Подарок отправлен"), load()))

        b = ttk.Frame(page)
        b.pack(fill="x")
        ttk.Button(b, text="Купить префикс", command=buy).pack(side="left")
        ttk.Button(b, text="Надеть / снять", command=equip).pack(side="left", padx=6)
        ttk.Button(row, text="Подарить", command=gift).pack(side="left", padx=6)
        load()

    def tab_gallery(self, page):
        tv = ttk.Treeview(page, columns=("user", "likes", "state"), selectmode="browse")
        tv.heading("#0", text="Подпись"); tv.heading("user", text="Автор"); tv.heading("likes", text="Лайки"); tv.heading("state", text="")
        tv.pack(fill="both", expand=True)
        photos = {}
        mine = tk.BooleanVar()

        def load():
            def fill(lst):
                tv.delete(*tv.get_children()); photos.clear()
                for p in lst:
                    photos[str(p["id"])] = p
                    tv.insert("", "end", iid=str(p["id"]), text=p["caption"] or "(без подписи)",
                              values=(p["user"], p["likes"], "" if p["approved"] else "на проверке"))
            self.bg(lambda: self.api.gallery(mine.get()), fill)

        def sel():
            s = tv.selection()
            return photos.get(s[0]) if s else None

        def open_it():
            p = sel()
            if p: webbrowser.open(self.api.server + p["url"])

        def like():
            p = sel()
            if p and p["approved"]: self.bg(lambda: self.api.like(p["id"]), lambda _: load())

        def upload():
            path = filedialog.askopenfilename(filetypes=[("Изображения", "*.jpg *.jpeg *.png *.webp")])
            if path:
                self.bg(lambda: self.api.upload_photo(path, ""),
                        lambda r: (messagebox.showinfo("Фото", "Опубликовано" if r["approved"] else "Отправлено на проверку"), load()))
        b = ttk.Frame(page)
        b.pack(fill="x", pady=(6, 0))
        ttk.Button(b, text="Открыть в браузере", command=open_it).pack(side="left")
        ttk.Button(b, text="Лайк", command=like).pack(side="left", padx=6)
        ttk.Button(b, text="Загрузить фото", command=upload).pack(side="left")
        ttk.Checkbutton(b, text="Только мои", variable=mine, command=load).pack(side="left", padx=10)
        load()

    def tab_quiz(self, page):
        holder = ttk.Frame(page)
        holder.pack(fill="both", expand=True)

        def start():
            for w in holder.winfo_children():
                w.destroy()
            def draw(qs):
                vars_ = {}
                for q in qs:
                    ttk.Label(holder, text=q["q"], font=("Segoe UI", 10, "bold"), wraplength=780).pack(anchor="w", pady=(8, 0))
                    v = tk.IntVar(value=-1)
                    vars_[q["id"]] = v
                    for i, o in enumerate(q["o"]):
                        ttk.Radiobutton(holder, text=o, variable=v, value=i).pack(anchor="w", padx=16)
                res = ttk.Label(holder)
                def check():
                    ans = {str(k): v.get() for k, v in vars_.items()}
                    if -1 in ans.values():
                        return messagebox.showinfo("Викторина", "Ответьте на все вопросы")
                    def done(r):
                        res.config(text="Результат: %d из %d. %s" % (r["score"], r["total"],
                                   "Награда: %d монет." % r["reward"] if r["reward"] else "Награда выдаётся раз в день."))
                        self.reload_me()
                    self.bg(lambda: self.api.quiz_check(ans), done)
                b = ttk.Frame(holder)
                b.pack(anchor="w", pady=10)
                ttk.Button(b, text="Проверить", command=check).pack(side="left")
                ttk.Button(b, text="Другие вопросы", command=start).pack(side="left", padx=6)
                res.pack(anchor="w")
            self.bg(self.api.quiz, draw)
        start()

    def tab_polls(self, page):
        holder = ttk.Frame(page)
        holder.pack(fill="both", expand=True)

        def load():
            def draw(polls):
                for w in holder.winfo_children():
                    w.destroy()
                for p in polls:
                    ttk.Label(holder, text=p["question"] + ("" if p["active"] else " (закрыт)"),
                              font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(10, 2))
                    total = sum(p["counts"]) or 1
                    for i, o in enumerate(p["options"]):
                        if p["mine"] is None and p["active"]:
                            ttk.Button(holder, text=o, command=lambda pid=p["id"], i=i:
                                       self.bg(lambda: self.api.vote(pid, i), lambda _: load())).pack(anchor="w", padx=16, pady=1)
                        else:
                            mark = " (ваш выбор)" if p["mine"] == i else ""
                            ttk.Label(holder, text="%s%s - %d (%d%%)" % (o, mark, p["counts"][i], round(p["counts"][i] * 100 / total))).pack(anchor="w", padx=16)
            self.bg(self.api.polls, draw)
        load()

    def tab_support(self, page):
        ttk.Label(page, text="Написать разработчику", font=("Georgia", 13, "bold")).pack(anchor="w")
        kind = ttk.Combobox(page, values=list(KINDS), state="readonly", width=16)
        kind.set("Вопрос")
        kind.pack(anchor="w", pady=4)
        subj = tk.StringVar()
        ttk.Entry(page, textvariable=subj).pack(fill="x")
        text = tk.Text(page, height=5, wrap="word")
        text.pack(fill="x", pady=4)
        tv = ttk.Treeview(page, columns=("kind", "status"), height=6, selectmode="browse")
        tv.heading("#0", text="Мои обращения"); tv.heading("kind", text="Тип"); tv.heading("status", text="Статус")

        def load():
            def fill(lst):
                tv.delete(*tv.get_children())
                for t in lst:
                    tv.insert("", "end", iid=str(t["id"]), text=t["subject"], values=(t["kind"], STATUS[t["status"]]))
            self.bg(self.api.tickets, fill)

        def send():
            body = text.get("1.0", "end").strip()
            self.bg(lambda: self.api.new_ticket(KINDS[kind.get()], subj.get(), body),
                    lambda _: (subj.set(""), text.delete("1.0", "end"), load()))

        def open_thread(_=None):
            s = tv.selection()
            if s:
                self.bg(lambda: self.api.ticket(int(s[0])), self.thread_window)
        ttk.Button(page, text="Отправить", command=send).pack(anchor="w")
        tv.pack(fill="both", expand=True, pady=8)
        tv.bind("<Double-1>", open_thread)
        ttk.Label(page, text="Двойной щелчок по обращению откроет переписку").pack(anchor="w")
        load()

    def thread_window(self, t):
        w = tk.Toplevel(self.root)
        w.title(t["subject"])
        w.geometry("560x460")
        box = ScrolledText(w, wrap="word")
        box.pack(fill="both", expand=True, padx=8, pady=8)
        for m in t["messages"]:
            box.insert("end", ("Разработчик" if m["from_admin"] else "Вы") + "\n", "")
            box.insert("end", m["body"] + "\n\n")
        box.config(state="disabled")
        if t["status"] != "closed":
            r = tk.StringVar()
            row = ttk.Frame(w)
            row.pack(fill="x", padx=8, pady=(0, 8))
            ttk.Entry(row, textvariable=r).pack(side="left", fill="x", expand=True)
            def send():
                if r.get().strip():
                    self.bg(lambda: self.api.ticket_reply(t["id"], r.get()),
                            lambda _: (w.destroy(), self.bg(lambda: self.api.ticket(t["id"]), self.thread_window)))
            ttk.Button(row, text="Ответить", command=send).pack(side="left", padx=6)

    def tab_profile(self, page):
        ttk.Label(page, text=self.me["username"], font=("Georgia", 18, "bold")).pack(anchor="w")
        ttk.Label(page, text="Монеты: %d" % self.me["coins"]).pack(anchor="w", pady=4)
        out = ttk.Label(page, wraplength=700, foreground="#2f6b3c")
        if self.me["tg_linked"]:
            ttk.Label(page, text="Telegram-бот привязан.").pack(anchor="w")
        else:
            def code():
                self.bg(self.api.link_code, lambda r: out.config(
                    text="Отправьте боту @%s команду: /link %s (код действует 10 минут)" % (r["bot"], r["code"])))
            ttk.Button(page, text="Привязать Telegram", command=code).pack(anchor="w", pady=4)
        out.pack(anchor="w")
        def pay():
            self.bg(self.api.packs, lambda r: webbrowser.open("https://t.me/%s?start=pay" % r["bot"]))
        ttk.Button(page, text="Пополнить / поддержать (Telegram)", command=pay).pack(anchor="w", pady=4)
        ttk.Button(page, text="Открыть сайт", command=lambda: webbrowser.open(self.api.server)).pack(anchor="w", pady=4)
        def logout():
            self.api.logout()
            save_settings({"server": self.api.server})
            self.me = None
            self.login_screen()
        ttk.Button(page, text="Выйти", command=logout).pack(anchor="w", pady=14)


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
