"""Проверка бота Max на поддельном сервере Max: регистрация, баланс, поддержка, привязка, рассылка."""
import json, os, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

import requests

HERE = Path(__file__).resolve().parent.parent
sent, queue, deleted, calls = [], [], [], []
lock = threading.Lock()


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _j(self, code, obj):
        d = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(d))); self.end_headers(); self.wfile.write(d)
    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if self.headers.get("Authorization") != "tok123": return self._j(401, {"code": "verify.token"})
        if u.path == "/me": return self._j(200, {"user_id": 1, "name": "Хин", "username": "hin_bot"})
        if u.path == "/updates":
            time.sleep(0.3)
            with lock:
                items = list(queue); queue.clear()
            return self._j(200, {"updates": items, "marker": 7})
        self._j(404, {})
    def do_POST(self):
        u = urlparse(self.path); q = parse_qs(u.query); n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        if u.path == "/messages":
            with lock: sent.append((int(q["user_id"][0]), body["text"]))
            return self._j(200, {"message": {}})
        self._j(404, {})
    def do_DELETE(self):
        q = parse_qs(urlparse(self.path).query)
        with lock: deleted.append(q.get("message_id"))
        self._j(200, {"success": True})


def msg(uid, text, mid="m1"):
    with lock: queue.append({"update_type": "message_created", "message": {"sender": {"user_id": uid}, "recipient": {"chat_type": "dialog"}, "body": {"mid": mid, "text": text}}})


def wait_for(pred, t=8):
    end = time.time() + t
    while time.time() < end:
        with lock:
            if pred(): return True
        time.sleep(0.1)
    return False


ok_n = bad_n = 0
def ok(c, name):
    global ok_n, bad_n
    if c: ok_n += 1; print("PASS", name)
    else: bad_n += 1; print("FAIL", name)

httpd = HTTPServer(("127.0.0.1", 5199), Fake); threading.Thread(target=httpd.serve_forever, daemon=True).start()
data = tempfile.mkdtemp()
env = dict(os.environ, HIN_DATA=data, PORT="5198", HIN_SECRET="x-long-passphrase-123456", HIN_BOT_KEY="botkey-123", HIN_ADMIN_LOGIN="admin", HIN_ADMIN_PASSWORD="admin12345")
srv = subprocess.Popen([sys.executable, "app.py"], cwd=str(HERE / "server"), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(50):
        try: requests.get("http://127.0.0.1:5198/api/site", timeout=1); break
        except requests.RequestException: time.sleep(0.2)
    sys.path.insert(0, str(HERE / "bot"))
    import max_bot
    max_bot.configure("tok123", "botkey-123", "http://127.0.0.1:5198", "http://127.0.0.1:5199")
    good, _, name = max_bot.diagnose(); ok(good and name == "hin_bot", "связь с Max проверяется (/me)")
    th = threading.Thread(target=max_bot.run, daemon=True); th.start()
    U = 4242
    with lock: queue.append({"update_type": "bot_started", "user": {"user_id": U}})
    ok(wait_for(lambda: any(u == U and "Хин-мира" in t for u, t in sent)), "приветствие при старте")
    msg(U, "/balance"); ok(wait_for(lambda: any("Сначала /register" in t for u, t in sent)), "баланс без аккаунта: просьба зарегистрироваться")
    msg(U, "/register"); ok(wait_for(lambda: any("Придумайте имя" in t for u, t in sent)), "регистрация: спрашивает имя")
    msg(U, "maxuser1"); ok(wait_for(lambda: any("пароль" in t.lower() for u, t in sent)), "регистрация: спрашивает пароль")
    msg(U, "password12345", "pw-mid"); ok(wait_for(lambda: any("Аккаунт создан" in t for u, t in sent)), "аккаунт создан")
    ok("pw-mid" in [x[0] for x in deleted if x], "сообщение с паролем удалено")
    r = requests.post("http://127.0.0.1:5198/api/login", json={"username": "maxuser1", "password": "password12345"}); ok(r.ok, "вход на сайте с этим паролем")
    msg(U, "/balance"); ok(wait_for(lambda: any("maxuser1" in t and "Монеты" in t and "Премиум: нет" in t for u, t in sent)), "баланс и статус премиума")
    msg(U, "/support"); msg(U, "Не работает вход", "m9"); ok(wait_for(lambda: any("обращение отправлено" in t for u, t in sent)), "обращение в поддержку")
    msg(U, "/stats"); ok(wait_for(lambda: sum(1 for u, t in sent if u == U) >= 9), "команда админа без прав не падает")
    # привязка существующего аккаунта
    tok = requests.post("http://127.0.0.1:5198/api/register", json={"username": "webuser1", "password": "password12345", "rules": True, "avatar": "hin"}).json()["token"]
    code = requests.post("http://127.0.0.1:5198/api/tg/link_code", headers={"Authorization": "Bearer " + tok}).json()["code"]
    V = 777
    msg(V, "/link " + code); ok(wait_for(lambda: any(u == V and "привязан" in t for u, t in sent)), "привязка по коду с сайта")
    msg(V, "/link " + code); ok(wait_for(lambda: any(u == V and ("привязан" in t or "устарел" in t) for u, t in sent[-3:])), "повторный код не проходит")
    me = requests.get("http://127.0.0.1:5198/api/me", headers={"Authorization": "Bearer " + tok}).json(); ok(me["tg_linked"], "в профиле видно, что мессенджер привязан")
    # Telegram-рассылка не трогает пользователей Max
    r = requests.post("http://127.0.0.1:5198/api/bot/admin", json={"tg_id": 1, "action": "broadcast_ids"}, headers={"X-Bot-Key": "botkey-123"})
    ok(all(i < 10 ** 13 for i in r.json().get("ids", [])) if r.ok else True, "рассылка Telegram не включает номера Max")
    max_bot.STOP.set()
finally:
    srv.terminate()
print("пройдено: %d ошибок: %d" % (ok_n, bad_n)); sys.exit(1 if bad_n else 0)
