"""Клиент для сервера Хин-мира. Не зависит от tkinter, поэтому его можно
использовать и из других скриптов."""
import json
import os
from pathlib import Path

import requests

SETTINGS_FILE = Path(os.environ.get("APPDATA") or Path.home()) / "HinWorld" / "settings.json"
DEFAULT_SERVER = "http://127.0.0.1:5000"


class ApiError(Exception):
    def __init__(self, message, status=0):
        super().__init__(message)
        self.status = status


def load_settings():
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_settings(data):
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


class Client:
    def __init__(self, server=DEFAULT_SERVER, token=None):
        self.server = server.rstrip("/")
        self.token = token
        self.http = requests.Session()

    def call(self, method, path, **kw):
        headers = {}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        try:
            r = self.http.request(method, self.server + path, headers=headers, timeout=15, **kw)
        except requests.RequestException:
            raise ApiError("Нет связи с сервером " + self.server)
        try:
            data = r.json()
        except ValueError:
            data = {}
        if not r.ok:
            raise ApiError(data.get("error") or "Ошибка %d" % r.status_code, r.status_code)
        return data

    def get(self, path):
        return self.call("GET", path)

    def post(self, path, payload=None):
        return self.call("POST", path, json=payload or {})

    # --- аккаунт
    def auth(self, mode, username, password):
        self.token = self.post("/api/" + mode, {"username": username, "password": password})["token"]
        return self.token

    def logout(self):
        try:
            self.post("/api/logout")
        except ApiError:
            pass
        self.token = None

    def me(self):
        return self.get("/api/me")

    def link_code(self):
        return self.post("/api/tg/link_code")

    # --- контент
    def info(self):
        return self.get("/api/info")

    def packs(self):
        return self.get("/api/packs")

    # --- чат
    def chat(self, after=0):
        return self.get("/api/chat?after=%d" % after)["messages"]

    def send_chat(self, text):
        return self.post("/api/chat", {"text": text})

    # --- магазин
    def shop(self):
        return self.get("/api/shop")

    def buy_prefix(self, pid):
        return self.post("/api/shop/buy_prefix", {"id": pid})

    def equip_prefix(self, pid):
        return self.post("/api/shop/equip_prefix", {"id": pid})

    def send_gift(self, gift_id, to, note=""):
        return self.post("/api/shop/send_gift", {"gift_id": gift_id, "to": to, "note": note})

    # --- викторина и опросы
    def quiz(self):
        return self.get("/api/quiz")["questions"]

    def quiz_check(self, answers):
        return self.post("/api/quiz/check", {"answers": answers})

    def polls(self):
        return self.get("/api/polls")["polls"]

    def vote(self, poll_id, option):
        return self.post("/api/polls/%d/vote" % poll_id, {"option": option})

    # --- галерея
    def gallery(self, mine=False):
        return self.get("/api/gallery" + ("?mine=1" if mine else ""))["photos"]

    def like(self, photo_id):
        return self.post("/api/gallery/%d/like" % photo_id)

    def upload_photo(self, path, caption=""):
        with open(path, "rb") as f:
            return self.call("POST", "/api/gallery", files={"file": (os.path.basename(path), f)},
                             data={"caption": caption})

    # --- поддержка
    def tickets(self):
        return self.get("/api/tickets")["tickets"]

    def new_ticket(self, kind, subject, body):
        return self.post("/api/tickets", {"kind": kind, "subject": subject, "body": body})

    def ticket(self, tid):
        return self.get("/api/tickets/%d" % tid)

    def ticket_reply(self, tid, body):
        return self.post("/api/tickets/%d/reply" % tid, {"body": body})
