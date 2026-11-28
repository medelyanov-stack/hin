import base64
import hashlib
import hmac
import json
import os
import random
import re
import secrets
import sqlite3
import time
from datetime import date as _date, datetime, timezone
from functools import wraps

from cryptography.fernet import Fernet, InvalidToken
import base64
import struct
from flask import Flask, Response, abort, g, jsonify, make_response, request, send_from_directory

import config
import content

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = config.MAX_VIDEO + 1024 * 1024
from werkzeug.middleware.proxy_fix import ProxyFix
if os.environ.get("TRUST_PROXY"):
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
else:
    # Туннель или обратный прокси на этом же устройстве подключается с 127.0.0.1.
    # Только тогда доверяем заголовкам X-Forwarded-*: подделать их из сети нельзя.
    _proxy_fix = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
    _plain_wsgi = app.wsgi_app

    def _local_proxy(environ, start_response):
        if environ.get("REMOTE_ADDR") in ("127.0.0.1", "::1") and environ.get("HTTP_X_FORWARDED_FOR"):
            return _proxy_fix(environ, start_response)
        return _plain_wsgi(environ, start_response)
    app.wsgi_app = _local_proxy

NAME_RE = re.compile(r"^[A-Za-z0-9_А-Яа-яЁё]{3,20}$")
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

# ---------------------------------------------------------------- крипто

def _load_key():
    env = os.environ.get("HIN_SECRET")
    if env:
        raw = env.strip().encode()
        try:
            Fernet(raw)
            return raw
        except ValueError:  # любая длинная фраза тоже подходит: из неё получается ключ
            return base64.urlsafe_b64encode(hashlib.sha256(raw).digest())
    p = config.DATA / "secret.key"
    if p.exists():
        return p.read_bytes().strip()
    key = Fernet.generate_key()
    p.write_bytes(key)
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass
    return key


KEY = _load_key()
fernet = Fernet(KEY)
PEPPER = hashlib.sha256(b"hin-pepper" + KEY).digest()


def hash_pw(pw, salt=None):
    salt = salt or secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    h = hmac.new(PEPPER, h, "sha256").digest()
    return base64.b64encode(salt + h).decode()


def check_pw(pw, stored):
    try:
        salt = base64.b64decode(stored)[:16]
    except Exception:
        return False
    return hmac.compare_digest(hash_pw(pw, salt), stored)


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def enc(text):
    return fernet.encrypt(text.encode()).decode()


def dec(token):
    try:
        return fernet.decrypt(token.encode()).decode()
    except InvalidToken:
        return "[не удалось расшифровать]"


# ---------------------------------------------------------------- база

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT NOT NULL, username_lc TEXT NOT NULL UNIQUE,
  pass_hash TEXT NOT NULL, created INTEGER NOT NULL, coins INTEGER NOT NULL DEFAULT 0,
  prefix_id INTEGER, banned INTEGER NOT NULL DEFAULT 0, muted_until INTEGER NOT NULL DEFAULT 0,
  tg_id INTEGER UNIQUE, is_admin INTEGER NOT NULL DEFAULT 0, donor INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions(
  token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, created INTEGER, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS ledger(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, delta INTEGER NOT NULL, reason TEXT, ts INTEGER);
CREATE TABLE IF NOT EXISTS prefixes(
  id INTEGER PRIMARY KEY, title TEXT NOT NULL UNIQUE, price INTEGER NOT NULL,
  color TEXT NOT NULL, hidden INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS user_prefixes(
  user_id INTEGER NOT NULL, prefix_id INTEGER NOT NULL, PRIMARY KEY(user_id, prefix_id));
CREATE TABLE IF NOT EXISTS gifts(
  id INTEGER PRIMARY KEY, title TEXT NOT NULL UNIQUE, emoji TEXT NOT NULL, price INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS user_gifts(
  id INTEGER PRIMARY KEY, to_user INTEGER NOT NULL, from_user INTEGER NOT NULL,
  gift_id INTEGER NOT NULL, note TEXT, ts INTEGER);
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, body TEXT NOT NULL, ts INTEGER);
CREATE TABLE IF NOT EXISTS chat_react(
  msg_id INTEGER NOT NULL, user_id INTEGER NOT NULL, emoji TEXT NOT NULL, PRIMARY KEY(msg_id, user_id, emoji));
CREATE TABLE IF NOT EXISTS game_day(
  user_id INTEGER NOT NULL, game TEXT NOT NULL, day TEXT NOT NULL, plays INTEGER NOT NULL DEFAULT 0, earned INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(user_id, game, day));
CREATE TABLE IF NOT EXISTS game_best(
  user_id INTEGER NOT NULL, game TEXT NOT NULL, best INTEGER NOT NULL, PRIMARY KEY(user_id, game));
CREATE TABLE IF NOT EXISTS rooms(
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL, about TEXT, owner INTEGER NOT NULL, code TEXT UNIQUE, created INTEGER);
CREATE TABLE IF NOT EXISTS room_members(room_id INTEGER NOT NULL, user_id INTEGER NOT NULL, PRIMARY KEY(room_id, user_id));
CREATE TABLE IF NOT EXISTS room_msgs(
  id INTEGER PRIMARY KEY, room_id INTEGER NOT NULL, user_id INTEGER NOT NULL, body TEXT NOT NULL, ts INTEGER);
CREATE INDEX IF NOT EXISTS room_msgs_room ON room_msgs(room_id, id);
CREATE TABLE IF NOT EXISTS video_likes(
  video_id INTEGER NOT NULL, user_id INTEGER NOT NULL, PRIMARY KEY(video_id, user_id));
CREATE TABLE IF NOT EXISTS stories(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, kind TEXT NOT NULL, filename TEXT NOT NULL, caption TEXT,
  ts INTEGER NOT NULL, hidden INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS story_views(
  story_id INTEGER NOT NULL, user_id INTEGER NOT NULL, PRIMARY KEY(story_id, user_id));
CREATE TABLE IF NOT EXISTS calls(
  id INTEGER PRIMARY KEY, caller INTEGER NOT NULL, callee INTEGER NOT NULL, state TEXT NOT NULL,
  offer TEXT, answer TEXT, ts INTEGER NOT NULL, ended INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS call_ice(
  id INTEGER PRIMARY KEY, call_id INTEGER NOT NULL, from_user INTEGER NOT NULL, cand TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS user_perks(
  user_id INTEGER NOT NULL, kind TEXT NOT NULL, until INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(user_id, kind));
CREATE TABLE IF NOT EXISTS dm_day(
  user_id INTEGER NOT NULL, day TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(user_id, day));
CREATE TABLE IF NOT EXISTS videos(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, filename TEXT NOT NULL, caption TEXT,
  approved INTEGER NOT NULL DEFAULT 0, ts INTEGER, paid INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS photos(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, filename TEXT NOT NULL,
  caption TEXT, approved INTEGER NOT NULL DEFAULT 0, ts INTEGER);
CREATE TABLE IF NOT EXISTS likes(
  photo_id INTEGER NOT NULL, user_id INTEGER NOT NULL, PRIMARY KEY(photo_id, user_id));
CREATE TABLE IF NOT EXISTS polls(
  id INTEGER PRIMARY KEY, question TEXT NOT NULL, options TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 1, ts INTEGER);
CREATE TABLE IF NOT EXISTS votes(
  poll_id INTEGER NOT NULL, user_id INTEGER NOT NULL, option INTEGER NOT NULL,
  PRIMARY KEY(poll_id, user_id));
CREATE TABLE IF NOT EXISTS quiz_q(
  id INTEGER PRIMARY KEY, q TEXT NOT NULL, opts TEXT NOT NULL, a INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS quiz_runs(
  user_id INTEGER NOT NULL, day TEXT NOT NULL, score INTEGER NOT NULL, PRIMARY KEY(user_id, day));
CREATE TABLE IF NOT EXISTS tickets(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, kind TEXT NOT NULL, subject TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open', ts INTEGER, updated INTEGER);
CREATE TABLE IF NOT EXISTS ticket_msgs(
  id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL, from_admin INTEGER NOT NULL,
  body TEXT NOT NULL, ts INTEGER);
CREATE TABLE IF NOT EXISTS tg_links(
  code TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS dm(
  id INTEGER PRIMARY KEY, sender INTEGER NOT NULL, recipient INTEGER NOT NULL, body TEXT NOT NULL,
  ts INTEGER, read INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS dm_pair ON dm(sender, recipient);
CREATE TABLE IF NOT EXISTS blocks(user_id INTEGER NOT NULL, blocked_id INTEGER NOT NULL, PRIMARY KEY(user_id, blocked_id));
CREATE TABLE IF NOT EXISTS reports(
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, target_id INTEGER NOT NULL, author_id INTEGER,
  reporter_id INTEGER NOT NULL, reason TEXT NOT NULL, note TEXT, snapshot TEXT,
  status TEXT NOT NULL DEFAULT 'open', ts INTEGER, UNIQUE(kind, target_id, reporter_id));
CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS mod_log(id INTEGER PRIMARY KEY, admin TEXT, action TEXT, ts INTEGER);
CREATE TABLE IF NOT EXISTS payments(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, charge_id TEXT NOT NULL UNIQUE,
  kind TEXT NOT NULL, amount INTEGER NOT NULL, currency TEXT NOT NULL, coins INTEGER NOT NULL, ts INTEGER);
CREATE TABLE IF NOT EXISTS subs(
  user_id INTEGER PRIMARY KEY, plan TEXT NOT NULL, months INTEGER NOT NULL DEFAULT 1, auto INTEGER NOT NULL DEFAULT 0, updated INTEGER);
CREATE TABLE IF NOT EXISTS promos(
  code TEXT PRIMARY KEY, kind TEXT NOT NULL, amount INTEGER NOT NULL, max_uses INTEGER NOT NULL DEFAULT 0,
  used INTEGER NOT NULL DEFAULT 0, expires INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1, created INTEGER);
CREATE TABLE IF NOT EXISTS promo_uses(
  code TEXT NOT NULL, user_id INTEGER NOT NULL, ts INTEGER, PRIMARY KEY(code, user_id));
CREATE TABLE IF NOT EXISTS pets(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, name TEXT NOT NULL, born TEXT, note TEXT, created INTEGER);
CREATE INDEX IF NOT EXISTS pets_user ON pets(user_id);
CREATE TABLE IF NOT EXISTS pet_weights(
  id INTEGER PRIMARY KEY, pet_id INTEGER NOT NULL, day TEXT NOT NULL, grams INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS pet_weights_pet ON pet_weights(pet_id);
CREATE TABLE IF NOT EXISTS pet_events(
  id INTEGER PRIMARY KEY, pet_id INTEGER NOT NULL, day TEXT NOT NULL, title TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS pet_events_pet ON pet_events(pet_id);
"""


def now():
    return int(time.time())


def connect():
    c = sqlite3.connect(config.DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    c = connect()
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript(SCHEMA)
    have = {r["name"] for r in c.execute("PRAGMA table_info(users)")}
    for col, ddl in (("bio", "TEXT"), ("pet_name", "TEXT"), ("pet_age", "TEXT"), ("pet_color", "TEXT"),
                     ("last_bonus", "TEXT"), ("streak", "INTEGER NOT NULL DEFAULT 0"), ("last_seen", "INTEGER NOT NULL DEFAULT 0")):
        if col not in have:
            c.execute("ALTER TABLE users ADD COLUMN %s %s" % (col, ddl))
    have = {r["name"] for r in c.execute("PRAGMA table_info(users)")}
    for col, ddl in (("badge_text", "TEXT"), ("badge_color", "TEXT"), ("badge_icon", "TEXT"), ("ref_code", "TEXT"), ("referred_by", "INTEGER")):
        if col not in {r["name"] for r in c.execute("PRAGMA table_info(users)")}:
            c.execute("ALTER TABLE users ADD COLUMN %s %s" % (col, ddl))
    for col, ddl in (("phone_hash", "TEXT"), ("phone_mask", "TEXT"), ("totp_secret", "TEXT"), ("totp_on", "INTEGER NOT NULL DEFAULT 0"), ("totp_backup", "TEXT")):
        if col not in have:
            c.execute("ALTER TABLE users ADD COLUMN %s %s" % (col, ddl))
    vh = {r["name"] for r in c.execute("PRAGMA table_info(videos)")}
    if "views" not in vh:
        c.execute("ALTER TABLE videos ADD COLUMN views INTEGER NOT NULL DEFAULT 0")
    have = {r["name"] for r in c.execute("PRAGMA table_info(dm)")}
    for col, ddl in (("audio", "TEXT"), ("dur", "INTEGER NOT NULL DEFAULT 0")):
        if col not in have:
            c.execute("ALTER TABLE dm ADD COLUMN %s %s" % (col, ddl))
    if "avatar" not in {r["name"] for r in c.execute("PRAGMA table_info(users)")}:
        c.execute("ALTER TABLE users ADD COLUMN avatar TEXT")
    if "reply_to" not in {r["name"] for r in c.execute("PRAGMA table_info(messages)")}:
        c.execute("ALTER TABLE messages ADD COLUMN reply_to INTEGER")
    if "hidden" not in {r["name"] for r in c.execute("PRAGMA table_info(gifts)")}:
        c.execute("ALTER TABLE gifts ADD COLUMN hidden INTEGER NOT NULL DEFAULT 0")
    for emo, ident in LEGACY_EMOJI.items():
        c.execute("UPDATE chat_react SET emoji=? WHERE emoji=?", (ident, emo))
        c.execute("UPDATE gifts SET emoji=? WHERE emoji=?", (ident, emo))
    c.execute("UPDATE gifts SET emoji='blossom' WHERE emoji NOT GLOB '[a-z]*'")
    c.execute("UPDATE users SET avatar='hin' WHERE avatar IS NOT NULL AND avatar!='' AND avatar NOT IN (%s)" % ",".join("?" * len(AVATARS)), AVATARS)
    if not c.execute("SELECT 1 FROM quiz_q").fetchone():
        c.executemany("INSERT INTO quiz_q(q,opts,a) VALUES(?,?,?)",
                      [(x["q"], json.dumps(x["o"], ensure_ascii=False), x["a"]) for x in content.QUIZ])
    if not c.execute("SELECT 1 FROM prefixes").fetchone():
        c.executemany("INSERT INTO prefixes(title,price,color,hidden) VALUES(?,?,?,?)", content.PREFIXES)
    if not c.execute("SELECT 1 FROM gifts").fetchone():
        c.executemany("INSERT INTO gifts(title,emoji,price) VALUES(?,?,?)", content.GIFTS)
    if not c.execute("SELECT 1 FROM polls").fetchone():
        c.execute("INSERT INTO polls(question,options,ts) VALUES(?,?,?)",
                  ("Какой окрас вам нравится больше?",
                   json.dumps(["Чёрно-белый", "Красно-белый", "С подпалом"], ensure_ascii=False), now()))
    c.commit()
    c.close()


def db():
    if "db" not in g:
        g.db = connect()
    return g.db


@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d is not None:
        d.close()


# ---------------------------------------------------------------- утилиты

_hits = {}


def limited(key, limit, window):
    t = time.time()
    lst = [x for x in _hits.get(key, []) if t - x < window]
    if len(lst) >= limit:
        _hits[key] = lst
        return True
    lst.append(t)
    _hits[key] = lst
    return False


def ip():
    return request.remote_addr or "?"


def body():
    d = request.get_json(silent=True)
    return d if isinstance(d, dict) else {}


def err(msg, code=400):
    return jsonify(error=msg), code


def new_session(uid, hours=24 * 14):
    tok = secrets.token_urlsafe(32)
    db().execute("INSERT INTO sessions VALUES(?,?,?,?)", (sha(tok), uid, now(), now() + hours * 3600))
    db().execute("DELETE FROM sessions WHERE expires<?", (now(),))
    db().commit()
    return tok


def current_user():
    h = request.headers.get("Authorization", "")
    if not h.startswith("Bearer "):
        return None
    s = db().execute("SELECT user_id FROM sessions WHERE token_hash=? AND expires>?",
                     (sha(h[7:].strip()), now())).fetchone()
    if not s:
        return None
    return db().execute("SELECT * FROM users WHERE id=?", (s["user_id"],)).fetchone()


def auth(admin=False):
    def deco(fn):
        @wraps(fn)
        def wrap(*a, **kw):
            u = current_user()
            if not u:
                return err("Нужно войти", 401)
            if u["banned"]:
                return err("Аккаунт заблокирован", 403)
            if admin and not u["is_admin"]:
                return err("Нет доступа", 403)
            g.user = u
            if now() - u["last_seen"] > 60:
                db().execute("UPDATE users SET last_seen=? WHERE id=?", (now(), u["id"]))
                db().commit()
            return fn(*a, **kw)
        return wrap
    return deco


def bot_only(fn):
    @wraps(fn)
    def wrap(*a, **kw):
        sent = request.headers.get("X-Bot-Key", "")
        if not config.BOT_KEY or not hmac.compare_digest(sent, config.BOT_KEY):
            return err("Нет доступа", 403)
        return fn(*a, **kw)
    return wrap


def add_coins(uid, delta, reason):
    """Вернёт False, если списание уходит в минус. У администратора списаний нет."""
    if delta < 0:
        r = db().execute("SELECT is_admin FROM users WHERE id=?", (uid,)).fetchone()
        if r and r["is_admin"]:
            db().execute("INSERT INTO ledger(user_id,delta,reason,ts) VALUES(?,?,?,?)", (uid, 0, "бесплатно для админа: " + reason, now()))
            return True
    cur = db().execute("UPDATE users SET coins=coins+? WHERE id=? AND coins+?>=0", (delta, uid, delta))
    if cur.rowcount == 0:
        return False
    db().execute("INSERT INTO ledger(user_id,delta,reason,ts) VALUES(?,?,?,?)", (uid, delta, reason, now()))
    return True


def prefix_of(pid):
    """Значок рядом с именем. Отрицательный номер - личный значок премиума пользователя -pid (виден, пока премиум действует)."""
    if not pid:
        return None
    if pid < 0:
        r = db().execute("SELECT badge_text,badge_color,badge_icon FROM users WHERE id=?", (-pid,)).fetchone()
        if not r or not r["badge_text"] or not has_perk(-pid, "premium"):
            return None
        return {"title": r["badge_text"], "color": r["badge_color"] or BADGE_COLORS[0], "icon": r["badge_icon"] or "crown"}
    p = db().execute("SELECT title,color FROM prefixes WHERE id=?", (pid,)).fetchone()
    return {"title": p["title"], "color": p["color"], "icon": None} if p else None


# Картинки лежат в static/stk (аватары) и static/ico (реакции, подарки); в базе хранятся только имена.
AVATARS = ["hin", "hin_happy", "hin_love", "hin_sleep", "hin_wow", "hin_cool", "sakura", "ume", "kiku", "tsubaki", "ayame", "hasu", "koi", "daruma", "onigiri", "mount"]
REACTIONS = ["heart", "laugh", "paw", "blossom", "like", "wow"]
REACTIONS_PREMIUM = ["flame", "party", "gem", "crown", "star", "clover"]
LEGACY_EMOJI = {"\u2764\ufe0f": "heart", "\U0001f602": "laugh", "\U0001f436": "paw", "\U0001f338": "blossom", "\U0001f44d": "like", "\U0001f62e": "wow", "\U0001f525": "flame", "\U0001f973": "party", "\U0001f48e": "gem", "\U0001f451": "crown", "\U0001f984": "star", "\U0001f340": "clover",
                "\U0001f43e": "paw", "\U0001f36a": "cookie", "\U0001f380": "bow", "\U0001f514": "bell"}
BADGE_COLORS = ["#d2382b", "#e0507a", "#3b6fd4", "#2e8b57", "#7a4fd0", "#e08a1e", "#1f2937", "#0e9aa7"]
GIFT_ICONS = ["paw", "cookie", "bow", "blossom", "bell", "crown", "heart", "star", "gem", "flame", "clover", "leaf"]
BADGE_ICONS = ["crown", "star", "paw", "blossom", "flame", "gem", "heart", "leaf"]


def int_or_none(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def today_utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def bonus_for(u):
    yesterday = datetime.fromtimestamp(time.time() - 86400, timezone.utc).strftime("%Y-%m-%d")
    nxt = u["streak"] + 1 if u["last_bonus"] == yesterday else 1
    return num_setting("bonus_base") + min(nxt, 7)


def me_dict(u):
    owned = db().execute(
        "SELECT p.id,p.title,p.color FROM user_prefixes up JOIN prefixes p ON p.id=up.prefix_id WHERE up.user_id=?",
        (u["id"],)).fetchall()
    gifts = db().execute(
        "SELECT g.emoji,g.title,u.username AS sender,ug.note,ug.ts FROM user_gifts ug "
        "JOIN gifts g ON g.id=ug.gift_id JOIN users u ON u.id=ug.from_user "
        "WHERE ug.to_user=? ORDER BY ug.id DESC LIMIT 50", (u["id"],)).fetchall()
    return {
        "id": u["id"], "username": u["username"], "coins": u["coins"],
        "prefix": prefix_of(u["prefix_id"]), "donor": bool(u["donor"]),
        "is_admin": bool(u["is_admin"]), "tg_linked": u["tg_id"] is not None, "phone": u["phone_mask"], "totp": bool(u["totp_on"]), "bot": config.BOT_USERNAME,
        "owned_prefixes": [dict(r) for r in owned], "gifts": [dict(r) for r in gifts],
        "avatar": u["avatar"] or "", "bio": u["bio"] or "", "pet_name": u["pet_name"] or "", "pet_age": u["pet_age"] or "", "pet_color": u["pet_color"] or "",
        "premium": is_premium(u), "pro": is_pro(u), "premium_until": premium_until(u["id"]),
        "streak": u["streak"], "bonus_ready": u["last_bonus"] != today_utc(), "bonus_amount": bonus_for(u),
    }


def clean_text(s, limit):
    s = str(s or "")
    s = "".join(ch for ch in s if ch == "\n" or ch >= " ")
    return s.strip()[:limit]


# ---------------------------------------------------------------- аккаунты

@app.post("/api/register")
def register():
    if limited("reg:" + ip(), 5, 3600):
        return err("Слишком много попыток, попробуйте позже", 429)
    d = body()
    name = str(d.get("username", "")).strip()
    pw = str(d.get("password", ""))
    if not NAME_RE.match(name):
        return err("Имя: 3-20 символов, буквы, цифры и _")
    if not 8 <= len(pw) <= 128:
        return err("Пароль должен быть от 8 символов")
    if d.get("rules") is False:
        return err("Нужно согласиться с правилами сообщества")
    avatar = str(d.get("avatar", "")).strip()
    if avatar and avatar not in AVATARS:
        return err("Выберите аватар из списка")
    extra = {"bio": clean_text(d.get("bio"), 200), "pet_name": clean_text(d.get("pet_name"), 30),
             "pet_age": clean_text(d.get("pet_age"), 20), "pet_color": clean_text(d.get("pet_color"), 30)}
    for v in extra.values():
        if v and rule_violation(v, {"is_admin": 0}):
            return err("В тексте запрещённые слова или ссылка")
    try:
        cur = db().execute(
            "INSERT INTO users(username,username_lc,pass_hash,created,coins,avatar,bio,pet_name,pet_age,pet_color) VALUES(?,?,?,?,0,?,?,?,?,?)",
            (name, name.lower(), hash_pw(pw), now(), avatar or None, extra["bio"], extra["pet_name"], extra["pet_age"], extra["pet_color"]))
    except sqlite3.IntegrityError:
        return err("Это имя уже занято", 409)
    add_coins(cur.lastrowid, num_setting("start_coins"), "приветственный бонус")
    apply_referral(cur.lastrowid, d.get("ref"))
    db().commit()
    return jsonify(token=new_session(cur.lastrowid))


# ---------------------------------------------------------------- двухфакторная защита (приложение-аутентификатор)

def totp_code(secret, at=None, step=30):
    key = base64.b32decode(secret + "=" * ((-len(secret)) % 8))
    n = int((at if at is not None else time.time()) // step)
    mac = hmac.new(key, struct.pack(">Q", n), "sha1").digest()
    o = mac[-1] & 15
    return "%06d" % ((struct.unpack(">I", mac[o:o + 4])[0] & 0x7FFFFFFF) % 1000000)


def totp_ok(secret, code):
    code = "".join(ch for ch in str(code or "") if ch.isdigit())
    if len(code) != 6 or not secret:
        return False
    t0 = time.time()
    return any(hmac.compare_digest(totp_code(secret, t0 + d * 30), code) for d in (-1, 0, 1))


def second_factor(u, code):
    """Проверка кода из приложения или одноразового резервного кода."""
    code = str(code or "").strip()
    if totp_ok(u["totp_secret"], code):
        return True
    h_ = sha(code.lower().replace("-", "").replace(" ", ""))
    backup = json.loads(u["totp_backup"] or "[]")
    if h_ in backup:
        backup.remove(h_)
        db().execute("UPDATE users SET totp_backup=? WHERE id=?", (json.dumps(backup), u["id"]))
        db().commit()
        return True
    return False


@app.post("/api/2fa/setup")
@auth()
def tfa_setup():
    if g.user["totp_on"]:
        return err("Защита уже включена", 409)
    sec = base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")
    db().execute("UPDATE users SET totp_secret=? WHERE id=?", (sec, g.user["id"]))
    db().commit()
    name = site_values()["site_name"]
    return jsonify(secret=sec, uri="otpauth://totp/%s:%s?secret=%s&issuer=%s" % (name, g.user["username"], sec, name))


@app.post("/api/2fa/enable")
@auth()
def tfa_enable():
    u = g.user
    if u["totp_on"] or not u["totp_secret"]:
        return err("Сначала нажмите «Включить»", 409)
    if limited("tfa:%d" % u["id"], 8, 600):
        return err("Слишком много попыток", 429)
    if not totp_ok(u["totp_secret"], body().get("code")):
        return err("Код не подошёл. Проверьте время на телефоне и попробуйте снова.")
    codes = ["-".join(secrets.token_hex(2) for _ in range(2)) for _ in range(6)]
    db().execute("UPDATE users SET totp_on=1, totp_backup=? WHERE id=?", (json.dumps([sha(c.replace("-", "")) for c in codes]), u["id"]))
    db().commit()
    return jsonify(ok=True, backup=codes)


@app.post("/api/2fa/disable")
@auth()
def tfa_disable():
    u = g.user
    d = body()
    if not u["totp_on"]:
        return jsonify(ok=True)
    if limited("tfa:%d" % u["id"], 8, 600):
        return err("Слишком много попыток", 429)
    if not check_pw(str(d.get("password", "")), u["pass_hash"]) or not second_factor(u, d.get("code")):
        return err("Неверный пароль или код")
    db().execute("UPDATE users SET totp_on=0, totp_secret=NULL, totp_backup=NULL WHERE id=?", (u["id"],))
    db().commit()
    return jsonify(ok=True)


def do_login(d, admin_only=False):
    name = str(d.get("username", "")).strip().lower()
    pw = str(d.get("password", ""))
    u = db().execute("SELECT * FROM users WHERE username_lc=?", (name,)).fetchone()
    # хэшируем в любом случае, чтобы по времени нельзя было понять, есть ли такой логин
    ok = check_pw(pw, u["pass_hash"]) if u else (hash_pw(pw) and False)
    if not ok or (admin_only and not u["is_admin"]):
        return None, err("Неверный логин или пароль", 401)
    if u["banned"]:
        return None, err("Аккаунт заблокирован", 403)
    if u["totp_on"]:
        if limited("tfa-login:%d" % u["id"], 8, 600):
            return None, err("Слишком много попыток, подождите несколько минут", 429)
        if not d.get("code"):
            return None, (jsonify(error="Введите код из приложения-аутентификатора", need_code=True), 401)
        if not second_factor(u, d.get("code")):
            return None, (jsonify(error="Неверный код", need_code=True), 401)
    return u, None


@app.post("/api/login")
def login():
    d = body()
    if limited("login:" + ip(), 10, 600) or limited("loginu:" + str(d.get("username", "")).lower(), 10, 600):
        return err("Слишком много попыток, подождите несколько минут", 429)
    u, e = do_login(d)
    if e:
        return e
    return jsonify(token=new_session(u["id"]))


@app.post("/api/admin/login")
def admin_login():
    d = body()
    if limited("alogin:" + ip(), 5, 900):
        return err("Слишком много попыток, подождите 15 минут", 429)
    u, e = do_login(d, admin_only=True)
    if e:
        return e
    return jsonify(token=new_session(u["id"], hours=8))


@app.post("/api/logout")
@auth()
def logout():
    tok = request.headers["Authorization"][7:].strip()
    db().execute("DELETE FROM sessions WHERE token_hash=?", (sha(tok),))
    db().commit()
    return jsonify(ok=True)


_ALPHA = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789"


def temp_password():
    return "".join(secrets.choice(_ALPHA) for _ in range(10))


@app.post("/api/password")
@auth()
def change_password():
    d = body()
    new = str(d.get("new", ""))
    if not check_pw(str(d.get("old", "")), g.user["pass_hash"]):
        return err("Текущий пароль неверный", 403)
    if not 8 <= len(new) <= 128:
        return err("Новый пароль должен быть от 8 символов")
    db().execute("UPDATE users SET pass_hash=? WHERE id=?", (hash_pw(new), g.user["id"]))
    cur = sha(request.headers["Authorization"][7:].strip())
    db().execute("DELETE FROM sessions WHERE user_id=? AND token_hash!=?", (g.user["id"], cur))
    db().commit()
    return jsonify(ok=True)


@app.get("/api/me")
@auth()
def me():
    return jsonify(me_dict(g.user))


@app.post("/api/tg/link_code")
@auth()
def tg_link_code():
    code = secrets.token_hex(3).upper()
    db().execute("DELETE FROM tg_links WHERE user_id=? OR expires<?", (g.user["id"], now()))
    db().execute("INSERT INTO tg_links VALUES(?,?,?)", (code, g.user["id"], now() + 600))
    db().commit()
    return jsonify(code=code, bot=config.BOT_USERNAME)


@app.get("/api/users/<name>")
@auth()
def public_profile(name):
    u = db().execute("SELECT * FROM users WHERE username_lc=?", (name.lower(),)).fetchone()
    if not u:
        return err("Пользователь не найден", 404)
    gifts = db().execute(
        "SELECT g.emoji,g.title FROM user_gifts ug JOIN gifts g ON g.id=ug.gift_id "
        "WHERE ug.to_user=? ORDER BY ug.id DESC LIMIT 30", (u["id"],)).fetchall()
    likes = db().execute("SELECT COUNT(*) c FROM likes l JOIN photos p ON p.id=l.photo_id WHERE p.user_id=? AND p.approved=1", (u["id"],)).fetchone()["c"]
    photos = db().execute("SELECT id,filename,caption FROM photos WHERE user_id=? AND approved=1 ORDER BY id DESC LIMIT 6", (u["id"],)).fetchall()
    return jsonify(username=u["username"], prefix=prefix_of(u["prefix_id"]), donor=bool(u["donor"]),
                   gifts=[dict(x) for x in gifts], since=u["created"], bio=u["bio"] or "", avatar=u["avatar"] or "",
                   pet={"name": u["pet_name"] or "", "age": u["pet_age"] or "", "color": u["pet_color"] or ""},
                   likes=likes, online=now() - u["last_seen"] < 120, last_seen=u["last_seen"],
                   photos=[{"id": p["id"], "url": "/media/" + p["filename"], "caption": p["caption"]} for p in photos],
                   blocked=bool(db().execute("SELECT 1 FROM blocks WHERE user_id=? AND blocked_id=?", (g.user["id"], u["id"])).fetchone()))


@app.post("/api/profile")
@auth()
def profile_update():
    d = body()
    av = str(d.get("avatar", g.user["avatar"] or "")).strip()
    if av and av not in AVATARS:
        return err("Выберите аватар из списка")
    db().execute("UPDATE users SET avatar=? WHERE id=?", (av or None, g.user["id"]))
    vals = {"bio": clean_text(d.get("bio"), 200), "pet_name": clean_text(d.get("pet_name"), 30),
            "pet_age": clean_text(d.get("pet_age"), 20), "pet_color": clean_text(d.get("pet_color"), 30)}
    for v in vals.values():
        if v and rule_violation(v, g.user):
            return err("В тексте запрещённые слова или ссылка")
    db().execute("UPDATE users SET bio=?,pet_name=?,pet_age=?,pet_color=? WHERE id=?",
                 (vals["bio"], vals["pet_name"], vals["pet_age"], vals["pet_color"], g.user["id"]))
    db().commit()
    return jsonify(ok=True)


@app.post("/api/bonus")
@auth()
def daily_bonus():
    u = g.user
    if u["last_bonus"] == today_utc():
        return err("Сегодняшний бонус уже получен. Приходите завтра", 409)
    yesterday = datetime.fromtimestamp(time.time() - 86400, timezone.utc).strftime("%Y-%m-%d")
    streak = u["streak"] + 1 if u["last_bonus"] == yesterday else 1
    amount = num_setting("bonus_base") + min(streak, 7)
    db().execute("UPDATE users SET last_bonus=?,streak=? WHERE id=?", (today_utc(), streak, u["id"]))
    add_coins(u["id"], amount, "ежедневный бонус")
    db().commit()
    return jsonify(ok=True, amount=amount, streak=streak)


@app.get("/api/top")
@auth()
def top():
    week = now() - 7 * 86400
    photos = db().execute(
        "SELECT p.id,p.filename,p.caption,u.username,(SELECT COUNT(*) FROM likes l WHERE l.photo_id=p.id) AS likes "
        "FROM photos p JOIN users u ON u.id=p.user_id WHERE p.approved=1 AND p.ts>? ORDER BY likes DESC, p.id DESC LIMIT 5", (week,)).fetchall()
    people = db().execute(
        "SELECT u.username,u.donor,u.prefix_id,COUNT(l.user_id) AS likes FROM likes l JOIN photos p ON p.id=l.photo_id "
        "JOIN users u ON u.id=p.user_id WHERE p.approved=1 AND u.banned=0 GROUP BY u.id ORDER BY likes DESC LIMIT 10").fetchall()
    return jsonify(photos=[{"id": r["id"], "url": "/media/" + r["filename"], "caption": r["caption"], "user": r["username"], "likes": r["likes"]} for r in photos if r["likes"] > 0],
                   people=[{"user": r["username"], "likes": r["likes"], "prefix": prefix_of(r["prefix_id"]), "donor": bool(r["donor"])} for r in people])


# ---------------------------------------------------------------- личные сообщения

def other_user(name):
    return db().execute("SELECT * FROM users WHERE username_lc=? AND banned=0", (name.lower(),)).fetchone()


def is_blocked(by_id, who_id):
    return bool(db().execute("SELECT 1 FROM blocks WHERE user_id=? AND blocked_id=?", (by_id, who_id)).fetchone())


@app.get("/api/dm/threads")
@auth()
def dm_threads():
    me_id = g.user["id"]
    rows = db().execute(
        "SELECT CASE WHEN sender=? THEN recipient ELSE sender END AS peer, MAX(id) AS last_id, "
        "SUM(CASE WHEN recipient=? AND read=0 THEN 1 ELSE 0 END) AS unread FROM dm WHERE sender=? OR recipient=? GROUP BY peer ORDER BY last_id DESC LIMIT 60",
        (me_id, me_id, me_id, me_id)).fetchall()
    out = []
    for r in rows:
        u = db().execute("SELECT username,prefix_id,last_seen,avatar FROM users WHERE id=?", (r["peer"],)).fetchone()
        m = db().execute("SELECT body,ts,sender FROM dm WHERE id=?", (r["last_id"],)).fetchone()
        out.append({"user": u["username"], "avatar": u["avatar"] or "", "prefix": prefix_of(u["prefix_id"]), "unread": r["unread"], "last": dec(m["body"])[:80],
                    "ts": m["ts"], "mine": m["sender"] == me_id, "online": now() - u["last_seen"] < 120})
    return jsonify(items=out, unread=sum(x["unread"] for x in out))


@app.get("/api/dm/<name>")
@auth()
def dm_get(name):
    peer = other_user(name)
    if not peer:
        return err("Пользователь не найден", 404)
    after = request.args.get("after", 0, type=int)
    me_id = g.user["id"]
    rows = db().execute("SELECT id,sender,body,ts,read,audio,dur FROM dm WHERE ((sender=? AND recipient=?) OR (sender=? AND recipient=?)) AND id>? ORDER BY id LIMIT 200",
                        (me_id, peer["id"], peer["id"], me_id, after)).fetchall()
    db().execute("UPDATE dm SET read=1 WHERE sender=? AND recipient=? AND read=0", (peer["id"], me_id))
    db().commit()
    return jsonify(peer={"user": peer["username"], "prefix": prefix_of(peer["prefix_id"]), "online": now() - peer["last_seen"] < 120, "last_seen": peer["last_seen"],
                         "blocked": is_blocked(me_id, peer["id"])},
                   quota=dm_quota(me_id),
                   can_write=g.user["muted_until"] <= now() and not is_blocked(peer["id"], me_id) and not is_blocked(me_id, peer["id"]),
                   items=[{"id": r["id"], "mine": r["sender"] == me_id, "text": dec(r["body"]), "ts": r["ts"], "read": bool(r["read"]),
                          "voice": ("/api/voice/%d" % r["id"]) if r["audio"] else None, "dur": r["dur"]} for r in rows])


@app.post("/api/dm/<name>")
@auth()
def dm_send(name):
    u = g.user
    peer = other_user(name)
    if not peer:
        return err("Пользователь не найден", 404)
    if peer["id"] == u["id"]:
        return err("Себе писать нельзя")
    if u["muted_until"] > now():
        return err("Вам временно запрещено писать", 403)
    if is_blocked(peer["id"], u["id"]) or is_blocked(u["id"], peer["id"]):
        return err("Писать этому человеку нельзя", 403)
    if limited("dm:%d" % u["id"], 15, 30):
        return err("Не так быстро", 429)
    text = clean_text(body().get("text"), 1000)
    if not text:
        return err("Пустое сообщение")
    bad = check_rules(text, u)
    if bad:
        return err(bad)
    bad = sticker_gate(text, u["id"])
    if bad:
        return err(bad, 402)
    cost = dm_cost(u["id"])
    if cost and not add_coins(u["id"], -cost, "личное сообщение"):
        return err("Бесплатные сообщения на сегодня закончились. Нужно %d ◎ или безлимит в разделе «Возможности»" % cost, 402)
    db().execute("INSERT INTO dm_day VALUES(?,?,1) ON CONFLICT(user_id,day) DO UPDATE SET n=n+1", (u["id"], today_utc()))
    db().execute("INSERT INTO dm(sender,recipient,body,ts) VALUES(?,?,?,?)", (u["id"], peer["id"], enc(text), now()))
    db().commit()
    return jsonify(ok=True, cost=cost, **dm_quota(u["id"]))


@app.post("/api/block/<name>")
@auth()
def block_toggle(name):
    peer = other_user(name)
    if not peer or peer["id"] == g.user["id"]:
        return err("Пользователь не найден", 404)
    if peer["is_admin"]:
        return err("Администратора заблокировать нельзя")
    if is_blocked(g.user["id"], peer["id"]):
        db().execute("DELETE FROM blocks WHERE user_id=? AND blocked_id=?", (g.user["id"], peer["id"]))
        res = False
    else:
        db().execute("INSERT INTO blocks VALUES(?,?)", (g.user["id"], peer["id"]))
        res = True
    db().commit()
    return jsonify(blocked=res)


# ---------------------------------------------------------------- контент

def load_page(key, default):
    raw = get_setting("page_" + key)
    if raw:
        try:
            return json.loads(raw)
        except ValueError:
            pass
    return default


def pages_to_text(pages):
    out = []
    for p in pages:
        out.append("# " + p["title"])
        out.append("\n\n".join(p.get("text", [])))
        out.extend("- " + x for x in p.get("points", []))
        out.append("")
    return "\n".join(out).strip() + "\n"


def text_to_pages(text):
    pages, cur, para = [], None, []

    def flush_para():
        if cur is not None and para:
            cur["text"].append(" ".join(para))
        para.clear()
    for line in text.replace("\r", "").split("\n"):
        s = line.strip()
        if s.startswith("# "):
            flush_para()
            cur = {"title": s[2:].strip()[:100], "text": [], "points": []}
            pages.append(cur)
        elif cur is None:
            continue
        elif s.startswith("- "):
            flush_para()
            cur["points"].append(s[2:].strip()[:300])
        elif not s:
            flush_para()
        else:
            para.append(s[:1000])
    flush_para()
    return [p for p in pages if p["title"]]


@app.get("/api/info")
def info():
    return jsonify(info=load_page("info", content.INFO), care=load_page("care", content.CARE))


# ---------------------------------------------------------------- магазин

@app.get("/api/shop")
@auth()
def shop():
    owned = {r["prefix_id"] for r in db().execute(
        "SELECT prefix_id FROM user_prefixes WHERE user_id=?", (g.user["id"],))}
    prefixes = [dict(r, owned=r["id"] in owned) for r in db().execute(
        "SELECT id,title,price,color FROM prefixes WHERE hidden=0 ORDER BY price")]
    gifts = [dict(r) for r in db().execute("SELECT id,title,emoji,price FROM gifts WHERE hidden=0 ORDER BY price")]
    return jsonify(prefixes=prefixes, gifts=gifts, coins=g.user["coins"], equipped=g.user["prefix_id"])


@app.post("/api/shop/buy_prefix")
@auth()
def buy_prefix():
    pid = body().get("id")
    p = db().execute("SELECT * FROM prefixes WHERE id=? AND hidden=0", (pid,)).fetchone()
    if not p:
        return err("Префикс не найден", 404)
    if db().execute("SELECT 1 FROM user_prefixes WHERE user_id=? AND prefix_id=?", (g.user["id"], p["id"])).fetchone():
        return err("Уже куплено")
    if not add_coins(g.user["id"], -p["price"], "префикс: " + p["title"]):
        db().rollback()
        return err("Не хватает монет")
    db().execute("INSERT INTO user_prefixes VALUES(?,?)", (g.user["id"], p["id"]))
    db().commit()
    return jsonify(ok=True)


@app.post("/api/shop/equip_prefix")
@auth()
def equip_prefix():
    pid = body().get("id")
    if pid is not None:
        if not db().execute("SELECT 1 FROM user_prefixes WHERE user_id=? AND prefix_id=?",
                            (g.user["id"], pid)).fetchone():
            return err("Этот префикс вам не принадлежит", 403)
    db().execute("UPDATE users SET prefix_id=? WHERE id=?", (pid, g.user["id"]))
    db().commit()
    return jsonify(ok=True)


@app.post("/api/shop/send_gift")
@auth()
def send_gift():
    d = body()
    gift = db().execute("SELECT * FROM gifts WHERE id=? AND hidden=0", (d.get("gift_id"),)).fetchone()
    to = db().execute("SELECT * FROM users WHERE username_lc=?", (str(d.get("to", "")).strip().lower(),)).fetchone()
    if not gift:
        return err("Подарок не найден", 404)
    if not to:
        return err("Получатель не найден", 404)
    if to["id"] == g.user["id"]:
        return err("Подарок самому себе отправить нельзя")
    if limited("gift:%d" % g.user["id"], 20, 3600):
        return err("Слишком много подарков за час", 429)
    if not add_coins(g.user["id"], -gift["price"], "подарок для " + to["username"]):
        db().rollback()
        return err("Не хватает монет")
    db().execute("INSERT INTO user_gifts(to_user,from_user,gift_id,note,ts) VALUES(?,?,?,?,?)",
                 (to["id"], g.user["id"], gift["id"], clean_text(d.get("note"), 100), now()))
    db().commit()
    return jsonify(ok=True)


# ---------------------------------------------------------------- модерация

# Начала слов, которые нельзя в чате и подписях. Администратор дополняет список сам.
BASE_STOP = ["хуй", "хуе", "хуя", "пизд", "ебан", "ебат", "ебал", "заеб", "поеб", "бляд", "блят", "мудак", "гандон", "залуп", "долбоеб"]
LINK_RE = re.compile(r"(https?://|www\.|t\.me/|\b[\w-]{2,}\.(ru|com|net|org|io|me|su|рф|xyz|top|cc|ly)\b)", re.I)
REPORT_REASONS = {"spam": "спам или реклама", "abuse": "оскорбления", "adult": "неприемлемое содержание", "other": "другое"}
AUTO_HIDE_AT = 3  # столько разных жалоб прячут сообщение или фото до решения администратора


def get_setting(key, default=""):
    r = db().execute("SELECT v FROM settings WHERE k=?", (key,)).fetchone()
    return r["v"] if r else default


SETTING_DEFAULTS = {"start_coins": 20, "bonus_base": 3, "quiz_reward": 2,
                    "video_price": 0, "coin_kop": 100,
                    "price_premium": 150, "price_react_pack": 25, "price_pack_matsuri": 30,
                    "price_pro": 350, "disc_3": 10, "disc_12": 25, "ref_bonus": 30, "ref_max": 50}


def num_setting(key):
    try:
        return max(0, min(100000 if key == "coin_kop" else 1000, int(get_setting(key, str(SETTING_DEFAULTS[key])))))
    except ValueError:
        return SETTING_DEFAULTS[key]


def stop_words():
    extra = [w.strip().lower().replace("ё", "е") for w in get_setting("stopwords").split("\n") if w.strip()]
    return BASE_STOP + extra


def norm_text(s):
    s = s.lower().replace("ё", "е")
    # «х у й», «х.у.й» и замены латиницей считаем так же
    tr = str.maketrans("axyeopcm", "ахуеорсм")
    return s.translate(tr)


def rule_violation(text, user):
    """Вернёт причину отказа ("words" или "link") или None. Администраторов не проверяем."""
    if user["is_admin"]:
        return None
    n = norm_text(text)
    # «х у й» и «х.у.й»: склеиваем цепочки одиночных букв
    n2 = re.sub(r"\b(?:[а-я][\s.\-_*]+){2,}[а-я]\b", lambda m: re.sub(r"[\s.\-_*]+", "", m.group(0)), n)
    for w in stop_words():
        p = re.compile(r"(?<![а-я])" + re.escape(w))
        if p.search(n) or p.search(n2):
            return "words"
    if LINK_RE.search(text):
        return "link"
    return None


def punish_strike(user):
    """Три нарушения за 10 минут: автоматический мут на 10 минут."""
    if limited_strict("strike:%d" % user["id"], 3, 600):
        db().execute("UPDATE users SET muted_until=? WHERE id=?", (now() + 600, user["id"]))
        db().commit()
        return True
    return False


def limited_strict(key, limit, window):
    """Считает событие и вернёт True, когда оно случилось limit раз за window секунд."""
    t = time.time()
    lst = [x for x in _hits.get(key, []) if t - x < window] + [t]
    _hits[key] = lst
    return len(lst) >= limit


def check_rules(text, user):
    why = rule_violation(text, user)
    if not why:
        return None
    muted = punish_strike(user)
    if muted:
        return "Нарушения правил. Писать можно будет через 10 минут."
    return "Без ссылок и рекламы в чате." if why == "link" else "Сообщение не прошло проверку: так в чате писать нельзя."


def log_mod(action):
    db().execute("INSERT INTO mod_log(admin,action,ts) VALUES(?,?,?)", (g.user["username"], action, now()))


@app.post("/api/report")
@auth()
def report():
    d = body()
    kind, tid = d.get("kind"), d.get("id")
    reason = d.get("reason") if d.get("reason") in REPORT_REASONS else "other"
    if kind not in ("chat", "photo", "dm", "video", "story", "room") or not isinstance(tid, int):
        return err("Неверная жалоба")
    if limited("report:%d" % g.user["id"], 10, 3600):
        return err("Слишком много жалоб за час", 429)
    if kind == "chat":
        row = db().execute("SELECT user_id,body FROM messages WHERE id=?", (tid,)).fetchone()
        snap = dec(row["body"]) if row else ""
    elif kind == "dm":
        # жаловаться можно только на сообщение, адресованное тебе; админ увидит только его текст
        m = db().execute("SELECT sender,body FROM dm WHERE id=? AND recipient=?", (tid, g.user["id"])).fetchone()
        row = {"user_id": m["sender"]} if m else None
        snap = dec(m["body"]) if m else ""
    elif kind == "room":
        m = db().execute("SELECT rm.user_id,rm.body FROM room_msgs rm JOIN room_members mb ON mb.room_id=rm.room_id AND mb.user_id=? WHERE rm.id=?", (g.user["id"], tid)).fetchone()
        row = {"user_id": m["user_id"]} if m else None
        snap = dec(m["body"]) if m else ""
    elif kind == "video":
        row = db().execute("SELECT user_id,caption FROM videos WHERE id=? AND approved=1", (tid,)).fetchone()
        snap = row["caption"] or "" if row else ""
    elif kind == "story":
        row = db().execute("SELECT user_id,caption FROM stories WHERE id=? AND hidden=0", (tid,)).fetchone()
        snap = row["caption"] or "" if row else ""
    else:
        row = db().execute("SELECT user_id,caption FROM photos WHERE id=? AND approved=1", (tid,)).fetchone()
        snap = row["caption"] or "" if row else ""
    if not row:
        return err("Не найдено", 404)
    if row["user_id"] == g.user["id"]:
        return err("На своё жаловаться нельзя")
    try:
        db().execute("INSERT INTO reports(kind,target_id,author_id,reporter_id,reason,note,snapshot,ts) VALUES(?,?,?,?,?,?,?,?)",
                     (kind, tid, row["user_id"], g.user["id"], reason, clean_text(d.get("note"), 200), enc(snap), now()))
    except sqlite3.IntegrityError:
        return jsonify(ok=True, repeat=True)
    n = db().execute("SELECT COUNT(*) c FROM reports WHERE kind=? AND target_id=? AND status='open'", (kind, tid)).fetchone()["c"]
    if n >= AUTO_HIDE_AT:
        hide_target(kind, tid)
        db().execute("UPDATE reports SET status='hidden' WHERE kind=? AND target_id=? AND status='open'", (kind, tid))
    db().commit()
    return jsonify(ok=True)


def hide_target(kind, tid):
    if kind == "dm":
        db().execute("DELETE FROM dm WHERE id=?", (tid,))
    elif kind == "room":
        db().execute("DELETE FROM room_msgs WHERE id=?", (tid,))
    elif kind == "chat":
        db().execute("DELETE FROM messages WHERE id=?", (tid,))
    elif kind == "video":
        db().execute("UPDATE videos SET approved=0 WHERE id=?", (tid,))
    elif kind == "story":
        db().execute("UPDATE stories SET hidden=1 WHERE id=?", (tid,))
    else:
        db().execute("UPDATE photos SET approved=0 WHERE id=?", (tid,))


@app.get("/api/admin/reports")
@auth(admin=True)
def a_reports():
    rows = db().execute("SELECT r.*,u.username AS author,ru.username AS reporter FROM reports r "
                        "LEFT JOIN users u ON u.id=r.author_id JOIN users ru ON ru.id=r.reporter_id "
                        "WHERE r.status IN ('open','hidden') ORDER BY r.id DESC LIMIT 200").fetchall()
    groups = {}
    for r in rows:
        k = (r["kind"], r["target_id"])
        gr = groups.setdefault(k, {"id": r["id"], "kind": r["kind"], "target": r["target_id"], "author": r["author"], "author_id": r["author_id"],
                                   "text": dec(r["snapshot"]) if r["snapshot"] else "", "hidden": r["status"] == "hidden", "reasons": [], "reporters": []})
        gr["reasons"].append(REPORT_REASONS.get(r["reason"], r["reason"]))
        gr["reporters"].append(r["reporter"])
        if r["kind"] in ("photo", "video", "story"):
            tbl = {"photo": "photos", "video": "videos", "story": "stories"}[r["kind"]]
            p = db().execute("SELECT filename FROM %s WHERE id=?" % tbl, (r["target_id"],)).fetchone()
            gr["url"] = "/media/" + p["filename"] if p else None
            gr["media"] = "video" if (r["kind"] == "video" or (p and p["filename"].endswith((".mp4", ".webm")))) else "image"
    log = [dict(x) for x in db().execute("SELECT admin,action,ts FROM mod_log ORDER BY id DESC LIMIT 15")]
    return jsonify(items=list(groups.values()), log=log)


@app.post("/api/admin/reports/<int:rid>/<action>")
@auth(admin=True)
def a_report_action(rid, action):
    r = db().execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
    if not r:
        return err("Жалоба не найдена", 404)
    kind, tid, author = r["kind"], r["target_id"], r["author_id"]
    who = db().execute("SELECT username,is_admin FROM users WHERE id=?", (author,)).fetchone()
    name = who["username"] if who else "?"
    if action == "dismiss":
        if kind == "photo":
            db().execute("UPDATE photos SET approved=1 WHERE id=?", (tid,))
        elif kind == "video":
            db().execute("UPDATE videos SET approved=1 WHERE id=?", (tid,))
        elif kind == "story":
            db().execute("UPDATE stories SET hidden=0 WHERE id=?", (tid,))
        log_mod("жалоба отклонена: %s #%d (%s)" % (kind, tid, name))
    elif action in ("delete", "mute", "ban"):
        if kind in ("chat", "dm", "room"):
            db().execute({"chat": "DELETE FROM messages WHERE id=?", "dm": "DELETE FROM dm WHERE id=?", "room": "DELETE FROM room_msgs WHERE id=?"}[kind], (tid,))
        elif kind in ("video", "story"):
            tbl = "videos" if kind == "video" else "stories"
            p = db().execute("SELECT filename FROM %s WHERE id=?" % tbl, (tid,)).fetchone()
            db().execute("DELETE FROM %s WHERE id=?" % tbl, (tid,))
            if p:
                try:
                    (config.MEDIA / p["filename"]).unlink()
                except OSError:
                    pass
        else:
            p = db().execute("SELECT filename FROM photos WHERE id=?", (tid,)).fetchone()
            db().execute("DELETE FROM photos WHERE id=?", (tid,))
            db().execute("DELETE FROM likes WHERE photo_id=?", (tid,))
            if p:
                try:
                    (config.MEDIA / p["filename"]).unlink()
                except OSError:
                    pass
        if action != "delete" and who and not who["is_admin"]:
            if action == "mute":
                db().execute("UPDATE users SET muted_until=? WHERE id=?", (now() + 3600, author))
            else:
                db().execute("UPDATE users SET banned=1 WHERE id=?", (author,))
                db().execute("DELETE FROM sessions WHERE user_id=?", (author,))
        log_mod({"delete": "удалено", "mute": "удалено и мут на час", "ban": "удалено и бан"}[action] + ": %s #%d (%s)" % (kind, tid, name))
    else:
        return err("Неизвестное действие", 404)
    db().execute("UPDATE reports SET status='done' WHERE kind=? AND target_id=?", (kind, tid))
    db().commit()
    return jsonify(ok=True)


@app.get("/api/admin/stopwords")
@auth(admin=True)
def a_stop_get():
    return jsonify(base=BASE_STOP, words=[w for w in get_setting("stopwords").split("\n") if w.strip()])


@app.post("/api/admin/stopwords")
@auth(admin=True)
def a_stop_set():
    words = body().get("words")
    if not isinstance(words, list) or len(words) > 500:
        return err("Список слов неверный")
    clean = sorted({clean_text(w, 30).lower() for w in words if isinstance(w, str) and len(clean_text(w, 30)) >= 3})
    db().execute("INSERT INTO settings VALUES('stopwords',?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", ("\n".join(clean),))
    log_mod("обновлён список запрещённых слов (%d)" % len(clean))
    db().commit()
    return jsonify(words=clean)


# ---------------------------------------------------------------- чат

def chat_rows(after=0, limit=50, me_id=0):
    rows = db().execute(
        "SELECT m.id,m.body,m.ts,m.reply_to,u.username,u.prefix_id,u.donor,u.avatar FROM messages m JOIN users u ON u.id=m.user_id "
        "WHERE m.id>? ORDER BY m.id DESC LIMIT ?", (after, limit)).fetchall()
    ids = [r["id"] for r in rows]
    react = {}
    if ids:
        q = ",".join("?" * len(ids))
        for r in db().execute("SELECT msg_id,emoji,COUNT(*) c,SUM(user_id=?) mine FROM chat_react WHERE msg_id IN (%s) GROUP BY msg_id,emoji" % q, [me_id] + ids):
            react.setdefault(r["msg_id"], []).append({"e": r["emoji"], "n": r["c"], "mine": bool(r["mine"])})
    out = []
    for r in reversed(rows):
        reply = None
        if r["reply_to"]:
            o = db().execute("SELECT m.body,u.username FROM messages m JOIN users u ON u.id=m.user_id WHERE m.id=?", (r["reply_to"],)).fetchone()
            if o:
                reply = {"id": r["reply_to"], "user": o["username"], "text": dec(o["body"])[:80]}
        out.append({"id": r["id"], "user": r["username"], "prefix": prefix_of(r["prefix_id"]), "avatar": r["avatar"] or "",
                    "text": dec(r["body"]), "ts": r["ts"], "reply": reply, "reactions": react.get(r["id"], [])})
    return out


@app.get("/api/chat")
@auth()
def chat_get():
    after = request.args.get("after", 0, type=int)
    return jsonify(messages=chat_rows(after, me_id=g.user["id"]), reactions=REACTIONS,
                   premium=REACTIONS_PREMIUM, premium_owned=has_perk(g.user["id"], "react_pack"))


@app.post("/api/chat")
@auth()
def chat_post():
    u = g.user
    if u["muted_until"] > now():
        return err("Вам временно запрещено писать в чат", 403)
    if limited("chat:%d" % u["id"], 8, 20):
        return err("Не так быстро", 429)
    text = clean_text(body().get("text"), 500)
    if not text:
        return err("Пустое сообщение")
    bad = check_rules(text, u)
    if bad:
        return err(bad, 400)
    bad = sticker_gate(text, u["id"])
    if bad:
        return err(bad, 402)
    reply = int_or_none(body().get("reply_to"))
    if reply and not db().execute("SELECT 1 FROM messages WHERE id=?", (reply,)).fetchone():
        reply = None
    db().execute("INSERT INTO messages(user_id,body,ts,reply_to) VALUES(?,?,?,?)", (u["id"], enc(text), now(), reply))
    db().commit()
    return jsonify(ok=True)


@app.post("/api/chat/<int:mid>/react")
@auth()
def chat_react(mid):
    u = g.user
    e = str(body().get("emoji", ""))
    if e in REACTIONS_PREMIUM:
        if not has_perk(u["id"], "react_pack"):
            return err("Эта реакция входит в набор «Премиум-реакции» (раздел «Возможности»)", 402)
    elif e not in REACTIONS:
        return err("Такой реакции нет")
    if not db().execute("SELECT 1 FROM messages WHERE id=?", (mid,)).fetchone():
        return err("Сообщение не найдено", 404)
    if limited("react:%d" % u["id"], 30, 60):
        return err("Не так быстро", 429)
    if db().execute("SELECT 1 FROM chat_react WHERE msg_id=? AND user_id=? AND emoji=?", (mid, u["id"], e)).fetchone():
        db().execute("DELETE FROM chat_react WHERE msg_id=? AND user_id=? AND emoji=?", (mid, u["id"], e))
    else:
        db().execute("INSERT INTO chat_react VALUES(?,?,?)", (mid, u["id"], e))
    db().commit()
    return jsonify(ok=True)


# ---------------------------------------------------------------- галерея

def sniff_image(data):
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


@app.get("/api/gallery")
def gallery():
    u = current_user()
    mine = request.args.get("mine") and u
    if mine:
        rows = db().execute(
            "SELECT p.*,us.username,(SELECT COUNT(*) FROM likes l WHERE l.photo_id=p.id) AS likes "
            "FROM photos p JOIN users us ON us.id=p.user_id WHERE p.user_id=? ORDER BY p.id DESC", (u["id"],)).fetchall()
    else:
        rows = db().execute(
            "SELECT p.*,us.username,(SELECT COUNT(*) FROM likes l WHERE l.photo_id=p.id) AS likes "
            "FROM photos p JOIN users us ON us.id=p.user_id WHERE p.approved=1 ORDER BY p.id DESC LIMIT 100").fetchall()
    liked = set()
    if u:
        liked = {r["photo_id"] for r in db().execute("SELECT photo_id FROM likes WHERE user_id=?", (u["id"],))}
    return jsonify(photos=[{
        "id": r["id"], "url": "/media/" + r["filename"], "caption": r["caption"], "user": r["username"],
        "likes": r["likes"], "liked": r["id"] in liked, "approved": bool(r["approved"]), "ts": r["ts"],
    } for r in rows])


@app.post("/api/gallery")
@auth()
def gallery_upload():
    if limited("up:%d" % g.user["id"], 10, 3600):
        return err("Лимит загрузок: 10 в час", 429)
    f = request.files.get("file")
    if not f:
        return err("Нет файла")
    data = f.read(config.MAX_UPLOAD + 1)
    if len(data) > config.MAX_UPLOAD:
        return err("Файл больше 5 МБ")
    ext = sniff_image(data)
    if not ext:
        return err("Поддерживаются JPG, PNG и WEBP")
    name = secrets.token_hex(12) + "." + ext
    (config.MEDIA / name).write_bytes(data)
    approved = 1 if g.user["is_admin"] else 0
    cap = clean_text(request.form.get("caption"), 120)
    if cap and rule_violation(cap, g.user):
        return err("В подписи есть запрещённые слова или ссылка")
    db().execute("INSERT INTO photos(user_id,filename,caption,approved,ts) VALUES(?,?,?,?,?)",
                 (g.user["id"], name, cap, approved, now()))
    db().commit()
    return jsonify(ok=True, approved=bool(approved))


@app.post("/api/gallery/<int:pid>/like")
@auth()
def gallery_like(pid):
    if not db().execute("SELECT 1 FROM photos WHERE id=? AND approved=1", (pid,)).fetchone():
        return err("Фото не найдено", 404)
    if db().execute("SELECT 1 FROM likes WHERE photo_id=? AND user_id=?", (pid, g.user["id"])).fetchone():
        db().execute("DELETE FROM likes WHERE photo_id=? AND user_id=?", (pid, g.user["id"]))
    else:
        db().execute("INSERT INTO likes VALUES(?,?)", (pid, g.user["id"]))
    db().commit()
    n = db().execute("SELECT COUNT(*) c FROM likes WHERE photo_id=?", (pid,)).fetchone()["c"]
    return jsonify(likes=n)


@app.get("/media/<path:name>")
def media(name):
    return send_from_directory(config.MEDIA, name)


# ---------------------------------------------------------------- опросы и викторина

# ---------------------------------------------------------------- дневник питомца

MAX_PETS, MAX_WEIGHTS, MAX_EVENTS = 10, 500, 100
_DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _valid_day(s):
    if not isinstance(s, str) or not _DAY_RE.match(s):
        return None
    try:
        d = _date.fromisoformat(s)
    except ValueError:
        return None
    return s if 1990 <= d.year <= 2100 else None


def _my_pet(pid):
    return db().execute("SELECT * FROM pets WHERE id=? AND user_id=?", (pid, g.user["id"])).fetchone()


def _pet_json(p):
    ws = db().execute("SELECT id, day, grams FROM pet_weights WHERE pet_id=? ORDER BY day, id", (p["id"],)).fetchall()
    ev = db().execute("SELECT id, day, title, done FROM pet_events WHERE pet_id=? ORDER BY done, day, id", (p["id"],)).fetchall()
    return {"id": p["id"], "name": p["name"], "born": p["born"] or "", "note": p["note"] or "",
            "weights": [dict(x) for x in ws], "events": [dict(x) for x in ev]}


@app.get("/api/pets")
@auth()
def pets_list():
    rows = db().execute("SELECT * FROM pets WHERE user_id=? ORDER BY id", (g.user["id"],)).fetchall()
    return jsonify(pets=[_pet_json(p) for p in rows], today=_date.today().isoformat())


@app.post("/api/pets")
@auth()
def pets_add():
    b = body()
    name = clean_text(b.get("name"), 40)
    if not name:
        return err("Введите кличку")
    born = b.get("born") or ""
    if born and not _valid_day(born):
        return err("Дата рождения в формате ГГГГ-ММ-ДД")
    if db().execute("SELECT COUNT(*) FROM pets WHERE user_id=?", (g.user["id"],)).fetchone()[0] >= MAX_PETS:
        return err("Можно завести не больше %d питомцев" % MAX_PETS, 409)
    cur = db().execute("INSERT INTO pets(user_id, name, born, note, created) VALUES(?,?,?,?,?)",
                       (g.user["id"], name, born, clean_text(b.get("note"), 300), now()))
    db().commit()
    return jsonify(id=cur.lastrowid)


@app.delete("/api/pets/<int:pid>")
@auth()
def pets_del(pid):
    if not _my_pet(pid):
        return err("Питомец не найден", 404)
    for tb in ("pet_weights", "pet_events"):
        db().execute("DELETE FROM %s WHERE pet_id=?" % tb, (pid,))
    db().execute("DELETE FROM pets WHERE id=?", (pid,))
    db().commit()
    return jsonify(ok=True)


@app.post("/api/pets/<int:pid>/weights")
@auth()
def pets_weight(pid):
    if not _my_pet(pid):
        return err("Питомец не найден", 404)
    b = body()
    day = _valid_day(b.get("day"))
    grams = b.get("grams")
    if not day:
        return err("Дата в формате ГГГГ-ММ-ДД")
    if isinstance(grams, bool) or not isinstance(grams, int) or not 20 <= grams <= 20000:
        return err("Вес в граммах от 20 до 20000")
    if db().execute("SELECT COUNT(*) FROM pet_weights WHERE pet_id=?", (pid,)).fetchone()[0] >= MAX_WEIGHTS:
        return err("Слишком много записей веса", 409)
    db().execute("INSERT INTO pet_weights(pet_id, day, grams) VALUES(?,?,?)", (pid, day, grams))
    db().commit()
    return jsonify(ok=True)


@app.delete("/api/pets/<int:pid>/weights/<int:wid>")
@auth()
def pets_weight_del(pid, wid):
    if not _my_pet(pid):
        return err("Питомец не найден", 404)
    db().execute("DELETE FROM pet_weights WHERE id=? AND pet_id=?", (wid, pid))
    db().commit()
    return jsonify(ok=True)


@app.post("/api/pets/<int:pid>/events")
@auth()
def pets_event(pid):
    if not _my_pet(pid):
        return err("Питомец не найден", 404)
    b = body()
    day = _valid_day(b.get("day"))
    title = clean_text(b.get("title"), 80)
    if not day or not title:
        return err("Нужны дата и название")
    if db().execute("SELECT COUNT(*) FROM pet_events WHERE pet_id=?", (pid,)).fetchone()[0] >= MAX_EVENTS:
        return err("Слишком много напоминаний", 409)
    db().execute("INSERT INTO pet_events(pet_id, day, title) VALUES(?,?,?)", (pid, day, title))
    db().commit()
    return jsonify(ok=True)


@app.post("/api/pets/<int:pid>/events/<int:eid>/toggle")
@auth()
def pets_event_toggle(pid, eid):
    if not _my_pet(pid):
        return err("Питомец не найден", 404)
    db().execute("UPDATE pet_events SET done=1-done WHERE id=? AND pet_id=?", (eid, pid))
    db().commit()
    return jsonify(ok=True)


@app.delete("/api/pets/<int:pid>/events/<int:eid>")
@auth()
def pets_event_del(pid, eid):
    if not _my_pet(pid):
        return err("Питомец не найден", 404)
    db().execute("DELETE FROM pet_events WHERE id=? AND pet_id=?", (eid, pid))
    db().commit()
    return jsonify(ok=True)


@app.get("/api/polls")
@auth()
def polls():
    out = []
    for p in db().execute("SELECT * FROM polls ORDER BY id DESC LIMIT 20"):
        opts = json.loads(p["options"])
        counts = [0] * len(opts)
        for v in db().execute("SELECT option,COUNT(*) c FROM votes WHERE poll_id=? GROUP BY option", (p["id"],)):
            if 0 <= v["option"] < len(opts):
                counts[v["option"]] = v["c"]
        mine = db().execute("SELECT option FROM votes WHERE poll_id=? AND user_id=?", (p["id"], g.user["id"])).fetchone()
        out.append({"id": p["id"], "question": p["question"], "options": opts, "counts": counts,
                    "active": bool(p["active"]), "mine": mine["option"] if mine else None})
    return jsonify(polls=out)


@app.post("/api/polls/<int:pid>/vote")
@auth()
def poll_vote(pid):
    p = db().execute("SELECT * FROM polls WHERE id=? AND active=1", (pid,)).fetchone()
    if not p:
        return err("Опрос закрыт или не найден", 404)
    opt = body().get("option")
    if not isinstance(opt, int) or not 0 <= opt < len(json.loads(p["options"])):
        return err("Неверный вариант")
    try:
        db().execute("INSERT INTO votes VALUES(?,?,?)", (pid, g.user["id"], opt))
        db().commit()
    except sqlite3.IntegrityError:
        return err("Вы уже голосовали", 409)
    return jsonify(ok=True)


@app.get("/api/quiz")
@auth()
def quiz():
    rows = db().execute("SELECT id,q,opts FROM quiz_q").fetchall()
    rows = random.sample(rows, min(5, len(rows)))
    return jsonify(questions=[{"id": r["id"], "q": r["q"], "o": json.loads(r["opts"])} for r in rows])


@app.post("/api/quiz/check")
@auth()
def quiz_check():
    answers = body().get("answers")
    if not isinstance(answers, dict) or not 0 < len(answers) <= 10:
        return err("Нет ответов")
    score, right = 0, {}
    for k, v in answers.items():
        q = db().execute("SELECT a FROM quiz_q WHERE id=?", (int_or_none(k),)).fetchone()
        if not q:
            return err("Неверный вопрос")
        right[k] = q["a"]
        if v == q["a"]:
            score += 1
    reward = 0
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    try:
        db().execute("INSERT INTO quiz_runs VALUES(?,?,?)", (g.user["id"], day, score))
        reward = score * num_setting("quiz_reward")
        if reward:
            add_coins(g.user["id"], reward, "викторина")
        db().commit()
    except sqlite3.IntegrityError:
        db().rollback()
    return jsonify(score=score, total=len(answers), right=right, reward=reward)


# ---------------------------------------------------------------- поддержка

def add_ticket(uid, kind, subject, text):
    kind = kind if kind in ("question", "bug", "idea") else "question"
    subject, text = clean_text(subject, 100), clean_text(text, 2000)
    if not subject or not text:
        return None
    cur = db().execute("INSERT INTO tickets(user_id,kind,subject,ts,updated) VALUES(?,?,?,?,?)",
                       (uid, kind, subject, now(), now()))
    db().execute("INSERT INTO ticket_msgs(ticket_id,from_admin,body,ts) VALUES(?,0,?,?)",
                 (cur.lastrowid, text, now()))
    db().commit()
    return cur.lastrowid


@app.get("/api/tickets")
@auth()
def tickets():
    rows = db().execute("SELECT id,kind,subject,status,updated FROM tickets WHERE user_id=? ORDER BY updated DESC",
                        (g.user["id"],)).fetchall()
    return jsonify(tickets=[dict(r) for r in rows])


@app.post("/api/tickets")
@auth()
def ticket_new():
    if limited("tk:%d" % g.user["id"], 5, 3600):
        return err("Слишком много обращений, подождите", 429)
    d = body()
    tid = add_ticket(g.user["id"], d.get("kind"), d.get("subject"), d.get("body"))
    if not tid:
        return err("Заполните тему и текст")
    return jsonify(id=tid)


def ticket_thread(t):
    msgs = db().execute("SELECT from_admin,body,ts FROM ticket_msgs WHERE ticket_id=? ORDER BY id", (t["id"],)).fetchall()
    return {"id": t["id"], "kind": t["kind"], "subject": t["subject"], "status": t["status"],
            "messages": [dict(m) for m in msgs]}


@app.get("/api/tickets/<int:tid>")
@auth()
def ticket_get(tid):
    t = db().execute("SELECT * FROM tickets WHERE id=? AND user_id=?", (tid, g.user["id"])).fetchone()
    if not t:
        return err("Обращение не найдено", 404)
    return jsonify(ticket_thread(t))


@app.post("/api/tickets/<int:tid>/reply")
@auth()
def ticket_reply(tid):
    t = db().execute("SELECT * FROM tickets WHERE id=? AND user_id=?", (tid, g.user["id"])).fetchone()
    if not t:
        return err("Обращение не найдено", 404)
    text = clean_text(body().get("body"), 2000)
    if not text:
        return err("Пустое сообщение")
    db().execute("INSERT INTO ticket_msgs(ticket_id,from_admin,body,ts) VALUES(?,0,?,?)", (tid, text, now()))
    db().execute("UPDATE tickets SET status='open',updated=? WHERE id=?", (now(), tid))
    db().commit()
    return jsonify(ok=True)


# ---------------------------------------------------------------- оплата и донат

@app.get("/api/packs")
def packs():
    return jsonify(packs=config.COIN_PACKS, stars=config.STAR_PACKS, donate=config.DONATE_AMOUNTS, bot=config.BOT_USERNAME)


def credit_payment(user, charge_id, kind, pack_id, amount):
    """Идемпотентно по charge_id. Возвращает (dict, ошибка)."""
    if db().execute("SELECT 1 FROM payments WHERE charge_id=?", (charge_id,)).fetchone():
        return {"duplicate": True}, None
    coins = 0
    currency = "RUB"
    if kind == "coins":
        pack = next((p for p in config.COIN_PACKS if p["id"] == pack_id), None)
        if not pack or amount != pack["price"]:
            return None, "Сумма не совпадает с пакетом"
        coins = pack["coins"]
        add_coins(user["id"], coins, "пополнение " + pack["title"])
    elif kind == "stars":
        pack = next((p for p in config.STAR_PACKS if p["id"] == pack_id), None)
        if not pack or amount != pack["stars"]:
            return None, "Сумма не совпадает с пакетом"
        if not user["is_admin"] and not user["phone_hash"]:
            return None, "Сначала привяжите номер телефона через бота"
        coins = pack["coins"]
        currency = "XTR"
        add_coins(user["id"], coins, "пополнение звёздами " + pack["title"])
    elif kind == "donate":
        if amount < min(config.DONATE_AMOUNTS):
            return None, "Слишком маленькая сумма"
        coins = amount // 100  # 1 монета за рубль в благодарность
        add_coins(user["id"], coins, "донат")
        db().execute("UPDATE users SET donor=1 WHERE id=?", (user["id"],))
        p = db().execute("SELECT id FROM prefixes WHERE title='Покровитель'").fetchone()
        if p:
            db().execute("INSERT OR IGNORE INTO user_prefixes VALUES(?,?)", (user["id"], p["id"]))
    else:
        return None, "Неизвестный тип платежа"
    db().execute("INSERT INTO payments(user_id,charge_id,kind,amount,currency,coins,ts) VALUES(?,?,?,?,?,?,?)",
                 (user["id"], charge_id, kind, amount, currency, coins, now()))
    db().commit()
    return {"coins": coins}, None


# ---------------------------------------------------------------- API для бота

def user_by_tg(tg_id):
    return db().execute("SELECT * FROM users WHERE tg_id=?", (tg_id,)).fetchone()


@app.post("/api/bot/register")
@bot_only
def bot_register():
    d = body()
    tg = d.get("tg_id")
    name, pw = str(d.get("username", "")).strip(), str(d.get("password", ""))
    if user_by_tg(tg):
        return err("Этот Telegram уже привязан к аккаунту", 409)
    if not NAME_RE.match(name):
        return err("Имя: 3-20 символов, буквы, цифры и _")
    if not 8 <= len(pw) <= 128:
        return err("Пароль должен быть от 8 символов")
    try:
        cur = db().execute(
            "INSERT INTO users(username,username_lc,pass_hash,created,coins,tg_id) VALUES(?,?,?,?,0,?)",
            (name, name.lower(), hash_pw(pw), now(), tg))
    except sqlite3.IntegrityError:
        return err("Это имя уже занято", 409)
    add_coins(cur.lastrowid, num_setting("start_coins"), "приветственный бонус")
    db().commit()
    return jsonify(ok=True)


@app.post("/api/bot/link")
@bot_only
def bot_link():
    d = body()
    tg = d.get("tg_id")
    if user_by_tg(tg):
        return err("Этот Telegram уже привязан", 409)
    row = db().execute("SELECT * FROM tg_links WHERE code=? AND expires>?",
                       (str(d.get("code", "")).strip().upper(), now())).fetchone()
    if not row:
        return err("Код неверный или устарел")
    db().execute("UPDATE users SET tg_id=? WHERE id=?", (tg, row["user_id"]))
    db().execute("DELETE FROM tg_links WHERE code=?", (row["code"],))
    db().commit()
    return jsonify(ok=True)


@app.post("/api/bot/me")
@bot_only
def bot_me():
    u = user_by_tg(body().get("tg_id"))
    if not u:
        return err("Не зарегистрирован", 404)
    return jsonify(username=u["username"], coins=u["coins"], prefix=prefix_of(u["prefix_id"]),
                   donor=bool(u["donor"]), is_admin=bool(u["is_admin"]), phone=u["phone_mask"], premium=is_premium(u))


@app.post("/api/bot/packs")
@bot_only
def bot_packs():
    return jsonify(packs=config.COIN_PACKS, stars=config.STAR_PACKS, donate=config.DONATE_AMOUNTS)


@app.post("/api/bot/credit")
@bot_only
def bot_credit():
    d = body()
    u = user_by_tg(d.get("tg_id"))
    if not u:
        return err("Не зарегистрирован", 404)
    charge = str(d.get("charge_id", ""))
    if not charge:
        return err("Нет charge_id")
    res, e = credit_payment(u, charge, d.get("kind"), d.get("pack_id"), int(d.get("amount", 0)))
    if e:
        return err(e)
    return jsonify(res)


@app.post("/api/bot/ticket")
@bot_only
def bot_ticket():
    d = body()
    u = user_by_tg(d.get("tg_id"))
    if not u:
        return err("Не зарегистрирован", 404)
    tid = add_ticket(u["id"], d.get("kind", "question"), "Из Max" if d.get("source") == "max" else "Из Telegram", d.get("body"))
    if not tid:
        return err("Пустое сообщение")
    return jsonify(id=tid)


@app.post("/api/bot/admin")
@bot_only
def bot_admin():
    d = body()
    adm = user_by_tg(d.get("tg_id"))
    if not adm or not adm["is_admin"]:
        return err("Нет доступа", 403)
    act = d.get("action")
    if act == "stats":
        return jsonify(admin_stats())
    if act in ("grant", "ban", "unban"):
        t = db().execute("SELECT * FROM users WHERE username_lc=?", (str(d.get("username", "")).lower(),)).fetchone()
        if not t:
            return err("Пользователь не найден", 404)
        if act == "grant":
            amount = int(d.get("amount", 0))
            if not amount or not add_coins(t["id"], amount, "выдано администратором"):
                db().rollback()
                return err("Не удалось изменить баланс")
        else:
            if t["is_admin"]:
                return err("Администратора заблокировать нельзя")
            db().execute("UPDATE users SET banned=? WHERE id=?", (1 if act == "ban" else 0, t["id"]))
        db().commit()
        return jsonify(ok=True)
    if act == "tickets":
        rows = db().execute("SELECT t.id,t.kind,t.subject,u.username FROM tickets t JOIN users u ON u.id=t.user_id "
                            "WHERE t.status='open' ORDER BY t.updated DESC LIMIT 15").fetchall()
        return jsonify(tickets=[dict(r) for r in rows])
    if act == "reply":
        return admin_reply(int(d.get("id", 0)), d.get("text"), adm)
    if act == "broadcast_ids":
        rows = db().execute("SELECT tg_id FROM users WHERE tg_id IS NOT NULL AND banned=0").fetchall()
        want_max = d.get("channel") == "max"
        return jsonify(ids=[r["tg_id"] - MAX_ID_OFFSET if want_max else r["tg_id"] for r in rows if (r["tg_id"] >= MAX_ID_OFFSET) == want_max])
    return err("Неизвестное действие")


# ---------------------------------------------------------------- админ-панель

def admin_stats():
    q = lambda s: db().execute(s).fetchone()[0]
    return {
        "users": q("SELECT COUNT(*) FROM users"),
        "new_today": db().execute("SELECT COUNT(*) FROM users WHERE created>?", (now() - 86400,)).fetchone()[0],
        "messages": q("SELECT COUNT(*) FROM messages"),
        "photos_pending": q("SELECT COUNT(*) FROM photos WHERE approved=0"),
        "tickets_open": q("SELECT COUNT(*) FROM tickets WHERE status='open'"),
        "revenue_rub": (q("SELECT COALESCE(SUM(amount),0) FROM payments WHERE currency='RUB'") // 100),
        "revenue_stars": q("SELECT COALESCE(SUM(amount),0) FROM payments WHERE currency='XTR'"),
        "coins_total": q("SELECT COALESCE(SUM(coins),0) FROM users"),
    }


def admin_reply(tid, text, adm):
    t = db().execute("SELECT * FROM tickets WHERE id=?", (tid,)).fetchone()
    text = clean_text(text, 2000)
    if not t or not text:
        return err("Обращение не найдено или пустой ответ", 404)
    db().execute("INSERT INTO ticket_msgs(ticket_id,from_admin,body,ts) VALUES(?,1,?,?)", (tid, text, now()))
    db().execute("UPDATE tickets SET status='answered',updated=? WHERE id=?", (now(), tid))
    db().commit()
    return jsonify(ok=True)


@app.get("/api/admin/stats")
@auth(admin=True)
def a_stats():
    s = admin_stats()
    s["reports_open"] = db().execute("SELECT COUNT(DISTINCT kind||target_id) c FROM reports WHERE status IN ('open','hidden')").fetchone()["c"]
    return jsonify(s)


@app.get("/api/admin/users")
@auth(admin=True)
def a_users():
    q = "%" + request.args.get("q", "").lower().replace("%", "") + "%"
    rows = db().execute(
        "SELECT id,username,coins,banned,muted_until,tg_id IS NOT NULL AS tg,is_admin,donor,created "
        "FROM users WHERE username_lc LIKE ? ORDER BY id DESC LIMIT 100", (q,)).fetchall()
    return jsonify(users=[dict(r) for r in rows])


@app.post("/api/admin/users")
@auth(admin=True)
def a_user_create():
    d = body()
    name = str(d.get("username", "")).strip()
    pw = str(d.get("password", "")) or temp_password()
    if not NAME_RE.match(name):
        return err("Имя: 3-20 символов, буквы, цифры и _")
    if len(pw) < 8:
        return err("Пароль должен быть от 8 символов")
    try:
        cur = db().execute("INSERT INTO users(username,username_lc,pass_hash,created,coins,is_admin) VALUES(?,?,?,?,0,?)",
                           (name, name.lower(), hash_pw(pw), now(), 1 if d.get("is_admin") else 0))
    except sqlite3.IntegrityError:
        return err("Это имя уже занято", 409)
    coins = int(d.get("coins", config.START_COINS) or 0)
    if coins > 0:
        add_coins(cur.lastrowid, coins, "стартовые монеты")
    db().commit()
    return jsonify(id=cur.lastrowid, username=name, password=pw)


@app.post("/api/admin/users/<int:uid>/<action>")
@auth(admin=True)
def a_user_action(uid, action):
    t = db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not t:
        return err("Нет такого пользователя", 404)
    d = body()
    if action in ("ban", "unban", "mute") and t["is_admin"]:
        return err("Администраторов трогать нельзя")
    if action == "ban":
        db().execute("UPDATE users SET banned=1 WHERE id=?", (uid,))
        db().execute("DELETE FROM sessions WHERE user_id=?", (uid,))
    elif action == "unban":
        db().execute("UPDATE users SET banned=0 WHERE id=?", (uid,))
    elif action == "mute":
        minutes = max(0, min(int(d.get("minutes", 0)), 60 * 24 * 30))
        db().execute("UPDATE users SET muted_until=? WHERE id=?", (now() + minutes * 60 if minutes else 0, uid))
    elif action == "grant":
        amount = int(d.get("amount", 0))
        if not amount or not add_coins(uid, amount, "выдано администратором"):
            db().rollback()
            return err("Не удалось изменить баланс")
    elif action == "reset":
        pw = temp_password()
        db().execute("UPDATE users SET pass_hash=? WHERE id=?", (hash_pw(pw), uid))
        db().execute("DELETE FROM sessions WHERE user_id=?", (uid,))
        db().commit()
        return jsonify(ok=True, password=pw)
    else:
        return err("Неизвестное действие", 404)
    db().commit()
    return jsonify(ok=True)


@app.get("/api/admin/photos")
@auth(admin=True)
def a_photos():
    rows = db().execute("SELECT p.id,p.filename,p.caption,u.username FROM photos p JOIN users u ON u.id=p.user_id "
                        "WHERE p.approved=0 ORDER BY p.id").fetchall()
    return jsonify(photos=[{"id": r["id"], "url": "/media/" + r["filename"], "caption": r["caption"],
                            "user": r["username"]} for r in rows])


@app.post("/api/admin/photos/<int:pid>/<action>")
@auth(admin=True)
def a_photo_action(pid, action):
    p = db().execute("SELECT * FROM photos WHERE id=?", (pid,)).fetchone()
    if not p:
        return err("Фото не найдено", 404)
    if action == "approve":
        db().execute("UPDATE photos SET approved=1 WHERE id=?", (pid,))
    elif action == "delete":
        db().execute("DELETE FROM photos WHERE id=?", (pid,))
        db().execute("DELETE FROM likes WHERE photo_id=?", (pid,))
        try:
            (config.MEDIA / p["filename"]).unlink()
        except OSError:
            pass
    else:
        return err("Неизвестное действие", 404)
    db().commit()
    return jsonify(ok=True)


@app.get("/api/admin/tickets")
@auth(admin=True)
def a_tickets():
    rows = db().execute("SELECT t.id,t.kind,t.subject,t.status,t.updated,u.username FROM tickets t "
                        "JOIN users u ON u.id=t.user_id ORDER BY (t.status='open') DESC, t.updated DESC LIMIT 100").fetchall()
    return jsonify(tickets=[dict(r) for r in rows])


@app.get("/api/admin/tickets/<int:tid>")
@auth(admin=True)
def a_ticket(tid):
    t = db().execute("SELECT * FROM tickets WHERE id=?", (tid,)).fetchone()
    if not t:
        return err("Обращение не найдено", 404)
    return jsonify(ticket_thread(t))


@app.post("/api/admin/tickets/<int:tid>/reply")
@auth(admin=True)
def a_ticket_reply(tid):
    return admin_reply(tid, body().get("body"), g.user)


@app.post("/api/admin/tickets/<int:tid>/close")
@auth(admin=True)
def a_ticket_close(tid):
    db().execute("UPDATE tickets SET status='closed',updated=? WHERE id=?", (now(), tid))
    db().commit()
    return jsonify(ok=True)


@app.post("/api/admin/polls")
@auth(admin=True)
def a_poll_new():
    d = body()
    opts = [clean_text(o, 60) for o in d.get("options", []) if clean_text(o, 60)]
    q = clean_text(d.get("question"), 150)
    if not q or not 2 <= len(opts) <= 8:
        return err("Нужен вопрос и от 2 до 8 вариантов")
    db().execute("INSERT INTO polls(question,options,ts) VALUES(?,?,?)",
                 (q, json.dumps(opts, ensure_ascii=False), now()))
    db().commit()
    return jsonify(ok=True)


@app.post("/api/admin/polls/<int:pid>/close")
@auth(admin=True)
def a_poll_close(pid):
    db().execute("UPDATE polls SET active=0 WHERE id=?", (pid,))
    db().commit()
    return jsonify(ok=True)


@app.post("/api/admin/shop/prefix")
@auth(admin=True)
def a_add_prefix():
    d = body()
    title, color = clean_text(d.get("title"), 24), str(d.get("color", ""))
    price = d.get("price")
    if not title or not COLOR_RE.match(color) or not isinstance(price, int) or price < 0:
        return err("Проверьте название, цвет (#rrggbb) и цену")
    try:
        db().execute("INSERT INTO prefixes(title,price,color) VALUES(?,?,?)", (title, price, color))
        db().commit()
    except sqlite3.IntegrityError:
        return err("Такой префикс уже есть", 409)
    return jsonify(ok=True)


@app.post("/api/admin/shop/gift")
@auth(admin=True)
def a_add_gift():
    d = body()
    title, emoji, price = clean_text(d.get("title"), 24), clean_text(d.get("emoji"), 8), d.get("price")
    if not title or emoji not in GIFT_ICONS or not isinstance(price, int) or price < 0:
        return err("Проверьте название, иконку и цену")
    try:
        db().execute("INSERT INTO gifts(title,emoji,price) VALUES(?,?,?)", (title, emoji, price))
        db().commit()
    except sqlite3.IntegrityError:
        return err("Такой подарок уже есть", 409)
    return jsonify(ok=True)


@app.get("/api/admin/chat")
@auth(admin=True)
def a_chat():
    return jsonify(messages=chat_rows(0, 100))


@app.post("/api/admin/chat/<int:mid>/delete")
@auth(admin=True)
def a_chat_delete(mid):
    db().execute("DELETE FROM messages WHERE id=?", (mid,))
    db().commit()
    return jsonify(ok=True)


# ---------------------------------------------------------------- страницы

# ---------------------------------------------------------------- поиск: robots, sitemap, мета-теги, страницы для поисковиков

import html as _html


def site_base():
    """Постоянный адрес сайта: HIN_SITE_URL или настройка site_url (домен), иначе адрес туннеля, иначе тот, по которому открыли."""
    u = (os.environ.get("HIN_SITE_URL") or get_setting("site_url") or "").strip().rstrip("/")
    if not re.fullmatch(r"https?://[A-Za-z0-9.-]{3,100}(:\d{2,5})?", u):
        try:
            u = (config.DATA / "public_url.txt").read_text(encoding="utf-8").strip()
        except OSError:
            u = ""
        if not re.fullmatch(r"https://[A-Za-z0-9.-]{4,100}", u):
            u = request.url_root.rstrip("/")
    return u


def _verify_metas():
    out = []
    for env, key, name in (("HIN_GOOGLE_VERIFY", "seo_google", "google-site-verification"), ("HIN_YANDEX_VERIFY", "seo_yandex", "yandex-verification")):
        v = (os.environ.get(env) or get_setting(key) or "").strip()
        if re.fullmatch(r"[A-Za-z0-9_-]{6,100}", v):
            out.append('<meta name="%s" content="%s">' % (name, v))
    return "\n".join(out)


SEO_PAGES = {"o-porode": ("info", "Японский хин: порода, история и характер", "Всё о породе японский хин: происхождение, внешний вид, характер и особенности."),
             "uhod": ("care", "Уход за японским хином", "Как ухаживать за японским хином: шерсть, питание, прогулки, здоровье.")}


def _page_body(pages):
    out = []
    for p in pages:
        out.append("<h2>%s</h2>" % _html.escape(p.get("title", "")))
        for para in p.get("text", []):
            out.append("<p>%s</p>" % _html.escape(para))
        if p.get("points"):
            out.append("<ul>%s</ul>" % "".join("<li>%s</li>" % _html.escape(x) for x in p["points"]))
    return "\n".join(out)


def _head_seo(base, path, title, desc):
    url = _html.escape(base + path, quote=True)
    t, d = _html.escape(title, quote=True), _html.escape(desc, quote=True)
    ld = json.dumps({"@context": "https://schema.org", "@type": "WebSite", "name": "Хин-мир", "url": base + "/", "inLanguage": "ru"}, ensure_ascii=False).replace("</", "<\\/")
    return ('<link rel="canonical" href="%s">\n<meta property="og:type" content="website">\n<meta property="og:site_name" content="Хин-мир">\n'
            '<meta property="og:title" content="%s">\n<meta property="og:description" content="%s">\n<meta property="og:url" content="%s">\n'
            '<meta property="og:image" content="%s">\n<meta property="og:locale" content="ru_RU">\n<meta name="twitter:card" content="summary">\n%s\n'
            '<script type="application/ld+json">%s</script>') % (url, t, d, url, _html.escape(base + "/static/icon-512.png", quote=True), _verify_metas(), ld)


@app.get("/")
def index():
    raw = (config.STATIC / "index.html").read_text(encoding="utf-8")
    base = site_base()
    intro = ('<section class="seo"><h1>Хин-мир: всё о японских хинах</h1><p>Порода, уход, фотогалерея, общий чат, викторина и магазин для любителей японских хинов.</p>'
             '<p><a href="/o-porode">О породе</a> · <a href="/uhod">Уход</a></p></section>')
    raw = raw.replace("</head>", _head_seo(base, "/", "Хин-мир - всё о японских хинах", "Японские хины: порода, уход, галерея, общий чат, викторина.") + "\n</head>", 1)
    raw = raw.replace('<main id="view"></main>', '<main id="view">' + intro + "</main>", 1)
    resp = make_response(raw)
    resp.headers["Content-Type"] = "text/html; charset=utf-8"
    return resp


@app.get("/<slug>")
def seo_page(slug):
    if slug not in SEO_PAGES:
        abort(404)
    key, title, desc = SEO_PAGES[slug]
    pages = load_page(key, content.INFO if key == "info" else content.CARE)
    base = site_base()
    other = "uhod" if slug == "o-porode" else "o-porode"
    doc = ('<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
           '<title>%s | Хин-мир</title><meta name="description" content="%s">%s\n<link rel="stylesheet" href="/static/style.css"></head><body>'
           '<header class="top"><div class="top-in"><a class="logo" href="/"><i></i>Хин-мир</a></div></header>'
           '<main class="seo"><h1>%s</h1>%s<p><a href="/%s">%s</a> · <a href="/">На главную</a></p></main></body></html>') % (
        _html.escape(title), _html.escape(desc, quote=True), _head_seo(base, "/" + slug, title, desc), _html.escape(title), _page_body(pages),
        other, _html.escape(SEO_PAGES[other][1]))
    resp = make_response(doc)
    resp.headers["Content-Type"] = "text/html; charset=utf-8"
    return resp


@app.get("/robots.txt")
def robots():
    body = "User-agent: *\nAllow: /\nDisallow: /admin\nDisallow: /api/\n\nSitemap: %s/sitemap.xml\n" % site_base()
    return Response(body, mimetype="text/plain")


@app.get("/sitemap.xml")
def sitemap():
    base = site_base()
    urls = ["/"] + ["/" + s for s in SEO_PAGES]
    body = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n%s\n</urlset>\n' % "\n".join(
        "<url><loc>%s</loc></url>" % _html.escape(base + u) for u in urls)
    return Response(body, mimetype="application/xml")


@app.get("/admin")
def admin_page():
    return send_from_directory(config.STATIC, "admin.html")


@app.get("/api/admin/backup")
@auth(admin=True)
def a_backup():
    """Копия для переноса и хранения: база (чат внутри зашифрован) и фотографии. Ключ шифрования в копию не входит."""
    import io
    import zipfile
    tmp = config.DATA / "backup.tmp.db"
    if tmp.exists():
        tmp.unlink()
    src = sqlite3.connect(config.DB_PATH)
    dst = sqlite3.connect(tmp)
    src.backup(dst)
    dst.close()
    src.close()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(tmp, "hin.db")
        for p in config.MEDIA.glob("*"):
            z.write(p, "media/" + p.name)
    tmp.unlink()
    buf.seek(0)
    return app.response_class(buf.read(), mimetype="application/zip",
                              headers={"Content-Disposition": "attachment; filename=hin-backup.zip"})


@app.get("/api/public-url")
def public_url():
    """Внешний адрес сайта (его записывает хранитель keeper.py). Страницы на старом адресе сами переходят на новый."""
    try:
        u = (config.DATA / "public_url.txt").read_text(encoding="utf-8").strip()
    except OSError:
        u = ""
    if not re.fullmatch(r"https://[A-Za-z0-9.-]{4,100}", u):
        u = (os.environ.get("HIN_SITE_URL") or "").strip().rstrip("/")
    return jsonify(url=u if re.fullmatch(r"https://[A-Za-z0-9.-]{4,100}", u) else "")


@app.get("/healthz")
def healthz():
    return jsonify(ok=True)


@app.get("/manifest.webmanifest")
def manifest():
    return jsonify(name="Хин-мир", short_name="Хин-мир", start_url="/", scope="/", display="standalone",
                   background_color="#16161d", theme_color="#16161d", lang="ru",
                   icons=[{"src": "/static/icon-192.png", "sizes": "192x192", "type": "image/png"},
                          {"src": "/static/icon-512.png", "sizes": "512x512", "type": "image/png"},
                          {"src": "/static/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}])


def build_id():
    h_ = hashlib.sha256()
    for p in sorted(config.STATIC.rglob("*")):
        if p.is_file() and p.suffix in (".js", ".css", ".html", ".svg"):
            h_.update(p.name.encode() + p.read_bytes())
    return h_.hexdigest()[:8]


@app.get("/sw.js")
def sw():
    ver = build_id()
    txt = (config.STATIC / "sw.js").read_text(encoding="utf-8").replace("__VERSION__", ver)
    r = app.response_class(txt, mimetype="text/javascript")
    r.headers["Cache-Control"] = "no-cache"
    return r


@app.get("/static/<path:name>")
def static_files(name):
    return send_from_directory(config.STATIC, name)


@app.after_request
def headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "same-origin"
    resp.headers["Permissions-Policy"] = "camera=(), geolocation=(), payment=(), microphone=(self)"
    resp.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; media-src 'self' blob:; script-src 'self'; style-src 'self'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    if request.is_secure:
        resp.headers["Strict-Transport-Security"] = "max-age=31536000"
    if request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    elif request.path.startswith("/static/") or request.path in ("/", "/admin", "/sw.js"):
        resp.headers["Cache-Control"] = "no-cache"  # браузер каждый раз спрашивает сервер, старый дизайн не залипает
    return resp


@app.errorhandler(413)
def too_big(_):
    return err("Файл слишком большой", 413)


# ---------------------------------------------------------------- факт дня

def facts_list():
    raw = get_setting("facts")
    if raw:
        try:
            lst = [x for x in json.loads(raw) if isinstance(x, str) and x.strip()]
            if lst:
                return lst
        except ValueError:
            pass
    return content.FACTS


@app.get("/api/fact")
def fact_of_day():
    f = facts_list()
    n = int(datetime.now(timezone.utc).strftime("%Y%j"))
    n += request.args.get("i", 0, type=int) % max(1, len(f))
    return jsonify(fact=f[n % len(f)], total=len(f))


@app.get("/api/admin/facts")
@auth(admin=True)
def a_facts_get():
    return jsonify(text="\n".join(facts_list()))


@app.post("/api/admin/facts")
@auth(admin=True)
def a_facts_set():
    lines = [clean_text(x, 200) for x in str(body().get("text", ""))[:20000].split("\n")]
    lines = [x for x in lines if x]
    if not lines:
        return err("Добавьте хотя бы один факт, каждый с новой строки")
    db().execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", ("facts", json.dumps(lines, ensure_ascii=False)))
    db().commit()
    return jsonify(ok=True, count=len(lines))


# ---------------------------------------------------------------- безопасность аккаунта

@app.get("/api/sessions")
@auth()
def sessions_list():
    cur = sha(request.headers.get("Authorization", "")[7:])
    rows = db().execute("SELECT token_hash,created,expires FROM sessions WHERE user_id=? AND expires>? ORDER BY created DESC", (g.user["id"], now())).fetchall()
    return jsonify(items=[{"created": r["created"], "expires": r["expires"], "current": r["token_hash"] == cur} for r in rows])


@app.post("/api/sessions/revoke_others")
@auth()
def sessions_revoke():
    cur = sha(request.headers.get("Authorization", "")[7:])
    db().execute("DELETE FROM sessions WHERE user_id=? AND token_hash<>?", (g.user["id"], cur))
    db().commit()
    return jsonify(ok=True)


@app.get("/api/admin/series")
@auth(admin=True)
def a_series():
    """Числа по дням за две недели для графиков админки."""
    days = 14
    base = now() - now() % 86400
    keys = [base - i * 86400 for i in range(days - 1, -1, -1)]

    def per_day(table, col, extra=""):
        out = []
        for k in keys:
            out.append(db().execute("SELECT COUNT(*) c FROM %s WHERE %s>=? AND %s<? %s" % (table, col, col, extra), (k, k + 86400)).fetchone()["c"])
        return out
    return jsonify(days=[datetime.fromtimestamp(k, timezone.utc).strftime("%d.%m") for k in keys],
                   users=per_day("users", "created"), chat=per_day("messages", "ts"), dm=per_day("dm", "ts"), photos=per_day("photos", "ts"))


# ---------------------------------------------------------------- стикер-паки

STICKER_PACKS = [
    {"id": "flowers", "title": "Цветы Японии", "perk": None, "items": [["sakura", "Сакура"], ["ume", "Умэ"], ["kiku", "Хризантема"], ["tsubaki", "Камелия"], ["ayame", "Ирис"], ["fuji", "Глициния"], ["hasu", "Лотос"], ["tulip", "Тюльпан"], ["hin", "Хин"]]},
    {"id": "emotions", "title": "Настроения хина", "perk": None, "items": [["hin_happy", "Рад"], ["hin_love", "Люблю"], ["hin_sleep", "Сплю"], ["hin_wow", "Ого"], ["hin_sad", "Грущу"], ["hin_cool", "Круто"], ["hin_angry", "Сержусь"], ["hin_bone", "Косточка"]]},
    {"id": "matsuri", "title": "Мацури (праздник)", "perk": "pack_matsuri", "items": [["lantern", "Фонарик"], ["koi", "Карп кои"], ["daruma", "Дарума"], ["onigiri", "Онигири"], ["torii", "Тории"], ["dango", "Данго"], ["sensu", "Веер"], ["mount", "Фудзи"]]},
]
STICKER_NAMES = {n: p["perk"] for p in STICKER_PACKS for n, _ in p["items"]}
STICKER_RE_S = re.compile(r"^\[sk:([a-z_]+)\]$")


def sticker_gate(text, uid):
    """Стикер из платного набора можно отправить только после покупки. Вернёт текст ошибки или None."""
    m = STICKER_RE_S.match(text or "")
    if not m:
        return None
    perk = STICKER_NAMES.get(m.group(1), "unknown")
    if perk == "unknown":
        return "Такого стикера нет"
    if perk and not has_perk(uid, perk):
        return "Этот стикер из платного набора (раздел «Возможности»)"
    return None


@app.get("/api/stickers")
@auth()
def stickers_list():
    return jsonify(packs=[{"id": p["id"], "title": p["title"], "items": [{"id": i, "title": n} for i, n in p["items"]],
                           "locked": bool(p["perk"]) and not has_perk(g.user["id"], p["perk"]),
                           "price": num_setting("price_" + p["perk"]) if p["perk"] else 0, "perk": p["perk"]} for p in STICKER_PACKS])


# ---------------------------------------------------------------- лента видео (как в TikTok) и истории на 24 часа

@app.get("/api/feed")
@auth()
def feed():
    before = request.args.get("before", 0, type=int) or 10 ** 12
    rows = db().execute("SELECT v.id,v.filename,v.caption,v.views,v.user_id,u.username,u.avatar,"
                        "(SELECT COUNT(*) FROM video_likes l WHERE l.video_id=v.id) likes,"
                        "(SELECT 1 FROM video_likes l WHERE l.video_id=v.id AND l.user_id=?) liked "
                        "FROM videos v JOIN users u ON u.id=v.user_id WHERE v.approved=1 AND u.banned=0 AND v.id<? ORDER BY v.id DESC LIMIT 6",
                        (g.user["id"], before)).fetchall()
    return jsonify(items=[{"id": r["id"], "url": "/media/" + r["filename"], "caption": r["caption"], "user": r["username"], "avatar": r["avatar"],
                           "likes": r["likes"], "liked": bool(r["liked"]), "views": r["views"], "mine": r["user_id"] == g.user["id"]} for r in rows])


@app.post("/api/feed/<int:vid>/like")
@auth()
def feed_like(vid):
    if not db().execute("SELECT 1 FROM videos WHERE id=? AND approved=1", (vid,)).fetchone():
        return err("Видео не найдено", 404)
    u = g.user["id"]
    if db().execute("SELECT 1 FROM video_likes WHERE video_id=? AND user_id=?", (vid, u)).fetchone():
        db().execute("DELETE FROM video_likes WHERE video_id=? AND user_id=?", (vid, u))
        liked = False
    else:
        db().execute("INSERT INTO video_likes VALUES(?,?)", (vid, u))
        liked = True
    db().commit()
    return jsonify(liked=liked, likes=db().execute("SELECT COUNT(*) c FROM video_likes WHERE video_id=?", (vid,)).fetchone()["c"])


@app.post("/api/feed/<int:vid>/view")
@auth()
def feed_view(vid):
    if not limited("view:%d:%d" % (g.user["id"], vid), 1, 3600):  # один просмотр от человека в час
        db().execute("UPDATE videos SET views=views+1 WHERE id=? AND approved=1", (vid,))
        db().commit()
    return jsonify(ok=True)


@app.delete("/api/feed/<int:vid>")
@auth()
def feed_delete(vid):
    v = db().execute("SELECT * FROM videos WHERE id=?", (vid,)).fetchone()
    if not v or (v["user_id"] != g.user["id"] and not g.user["is_admin"]):
        return err("Не найдено", 404)
    db().execute("DELETE FROM videos WHERE id=?", (vid,))
    db().execute("DELETE FROM video_likes WHERE video_id=?", (vid,))
    db().commit()
    try:
        (config.MEDIA / v["filename"]).unlink()
    except OSError:
        pass
    return jsonify(ok=True)


STORY_TTL = 24 * 3600
MAX_STORY_IMG = 3 * 1024 * 1024
MAX_STORY_VID = 8 * 1024 * 1024


def story_cleanup():
    old = db().execute("SELECT id,filename FROM stories WHERE ts<?", (now() - STORY_TTL,)).fetchall()
    for r in old:
        try:
            (config.MEDIA / r["filename"]).unlink()
        except OSError:
            pass
        db().execute("DELETE FROM stories WHERE id=?", (r["id"],))
        db().execute("DELETE FROM story_views WHERE story_id=?", (r["id"],))
    if old:
        db().commit()


@app.get("/api/stories")
@auth()
def stories_list():
    story_cleanup()
    me_id = g.user["id"]
    rows = db().execute("SELECT s.id,s.kind,s.filename,s.caption,s.ts,s.user_id,u.username,u.avatar,"
                        "(SELECT 1 FROM story_views v WHERE v.story_id=s.id AND v.user_id=?) seen,"
                        "(SELECT COUNT(*) FROM story_views v WHERE v.story_id=s.id) views "
                        "FROM stories s JOIN users u ON u.id=s.user_id WHERE s.hidden=0 AND u.banned=0 AND s.ts>? ORDER BY s.id",
                        (me_id, now() - STORY_TTL)).fetchall()
    groups = {}
    for r in rows:
        if is_blocked(r["user_id"], me_id) or is_blocked(me_id, r["user_id"]):
            continue
        gr = groups.setdefault(r["user_id"], {"user": r["username"], "avatar": r["avatar"], "mine": r["user_id"] == me_id, "items": []})
        gr["items"].append({"id": r["id"], "url": "/media/" + r["filename"], "kind": r["kind"], "caption": r["caption"], "ts": r["ts"],
                            "seen": bool(r["seen"]), "views": r["views"] if r["user_id"] == me_id else None})
    out = list(groups.values())
    for gr in out:
        gr["all_seen"] = all(i["seen"] for i in gr["items"])
    out.sort(key=lambda x: (not x["mine"], x["all_seen"]))
    return jsonify(groups=out)


@app.post("/api/stories")
@auth()
def story_add():
    u = g.user
    if u["muted_until"] > now():
        return err("Вам временно запрещено публиковать", 403)
    f = request.files.get("file")
    if not f:
        return err("Нет файла")
    data = f.read(MAX_STORY_VID + 1)
    kind = "image" if sniff_image(data) else "video" if sniff_video(data) else None
    if not kind:
        return err("Поддерживаются фото (JPG, PNG, WEBP) и видео (MP4, WEBM)")
    if len(data) > (MAX_STORY_IMG if kind == "image" else MAX_STORY_VID):
        return err("Файл слишком большой: фото до 3 МБ, видео до 8 МБ")
    cap = clean_text(request.form.get("caption"), 80)
    if cap and rule_violation(cap, u):
        return err("В подписи есть запрещённые слова или ссылка")
    cap_day = 100 if is_pro(u) else 20 if is_premium(u) else FREE_STORIES
    if limited("story:%d" % u["id"], cap_day, 86400):
        return err("Лимит историй на сутки исчерпан (%d). С премиумом можно до 20, с «Про» до 100." % cap_day, 429)
    ext = sniff_image(data) or sniff_video(data)
    name = secrets.token_hex(12) + "." + ext
    (config.MEDIA / name).write_bytes(data)
    db().execute("INSERT INTO stories(user_id,kind,filename,caption,ts) VALUES(?,?,?,?,?)", (u["id"], kind, name, cap, now()))
    db().commit()
    return jsonify(ok=True)


@app.post("/api/stories/<int:sid>/seen")
@auth()
def story_seen(sid):
    if db().execute("SELECT 1 FROM stories WHERE id=? AND hidden=0", (sid,)).fetchone():
        db().execute("INSERT OR IGNORE INTO story_views VALUES(?,?)", (sid, g.user["id"]))
        db().commit()
    return jsonify(ok=True)


@app.delete("/api/stories/<int:sid>")
@auth()
def story_delete(sid):
    s = db().execute("SELECT * FROM stories WHERE id=?", (sid,)).fetchone()
    if not s or (s["user_id"] != g.user["id"] and not g.user["is_admin"]):
        return err("Не найдено", 404)
    db().execute("DELETE FROM stories WHERE id=?", (sid,))
    db().commit()
    try:
        (config.MEDIA / s["filename"]).unlink()
    except OSError:
        pass
    return jsonify(ok=True)


# ---------------------------------------------------------------- возможности за монеты

PERKS = {
    "premium": {"title": "Премиум", "desc": "30 дней: свой значок рядом с именем, публикация видео и до 20 историй в сутки, создание каналов и закрытых чатов, премиум-реакции и все наборы стикеров.", "price": "price_premium", "days": 30, "emoji": "crown"},
    "react_pack": {"title": "Премиум-реакции", "desc": "Шесть редких реакций для общего чата. Входят в премиум; отдельно покупаются навсегда.", "price": "price_react_pack", "days": 0, "emoji": "star"},
    "pack_matsuri": {"title": "Стикеры «Мацури»", "desc": "Фонарик, карп кои, дарума, онигири, тории, данго, веер, Фудзи. Входят в премиум; отдельно покупаются навсегда.", "price": "price_pack_matsuri", "days": 0, "emoji": "lantern"},
}
PREMIUM_INCLUDES = ("react_pack", "pack_matsuri")


def has_perk(uid, kind):
    r = db().execute("SELECT until FROM user_perks WHERE user_id=? AND kind=?", (uid, kind)).fetchone()
    if bool(r) and (r["until"] == 0 or r["until"] > now()):
        return True
    if kind in PREMIUM_INCLUDES:
        return has_perk(uid, "premium")
    if kind == "premium":
        return has_perk(uid, "pro")  # «Про» включает всё, что есть в «Премиуме»
    return False


def premium_until(uid):
    r = db().execute("SELECT until FROM user_perks WHERE user_id=? AND kind='premium'", (uid,)).fetchone()
    return r["until"] if r and r["until"] > now() else 0


def is_premium(u):
    return bool(u["is_admin"]) or has_perk(u["id"], "premium")


def is_pro(u):
    return bool(u["is_admin"]) or has_perk(u["id"], "pro")


def dm_quota(uid):
    return {"unlimited": True}


def dm_cost(uid):
    return 0  # личные сообщения бесплатны для всех


@app.get("/api/perks")
@auth()
def perks_list():
    u = g.user
    out = []
    for kind, p in PERKS.items():
        r = db().execute("SELECT until FROM user_perks WHERE user_id=? AND kind=?", (u["id"], kind)).fetchone()
        out.append({"id": kind, "title": p["title"], "desc": p["desc"], "emoji": p["emoji"], "price": num_setting(p["price"]), "days": p["days"],
                    "owned": has_perk(u["id"], kind), "until": r["until"] if r else 0})
    return jsonify(perks=out, coins=db().execute("SELECT coins FROM users WHERE id=?", (u["id"],)).fetchone()["coins"],
                   video_price=num_setting("video_price"), badge_colors=BADGE_COLORS, badge_icons=BADGE_ICONS,
                   badge={"text": u["badge_text"], "color": u["badge_color"], "icon": u["badge_icon"]})


@app.post("/api/perks/<kind>/buy")
@auth()
def perk_buy(kind):
    u = g.user
    p = PERKS.get(kind)
    if not p:
        return err("Такой покупки нет", 404)
    price = num_setting(p["price"])
    cur = db().execute("SELECT until FROM user_perks WHERE user_id=? AND kind=?", (u["id"], kind)).fetchone()
    if not p["days"] and has_perk(u["id"], kind):
        return err("Это уже куплено", 409)
    if not add_coins(u["id"], -price, "покупка: " + p["title"]):
        return err("Не хватает монет: нужно %d ◎" % price, 402)
    if p["days"]:
        start = max(now(), cur["until"]) if cur else now()  # повторная покупка продлевает срок
        until = start + p["days"] * 86400
    else:
        until = 0
    db().execute("INSERT INTO user_perks VALUES(?,?,?) ON CONFLICT(user_id,kind) DO UPDATE SET until=excluded.until", (u["id"], kind, until))
    if kind == "premium":
        if not u["badge_text"]:
            db().execute("UPDATE users SET badge_text='Премиум', badge_color=?, badge_icon='crown' WHERE id=?", (BADGE_COLORS[0], u["id"]))
        db().execute("UPDATE users SET prefix_id=? WHERE id=?", (-u["id"], u["id"]))
    db().commit()
    return jsonify(ok=True, until=until)


@app.post("/api/premium/badge")
@auth()
def premium_badge():
    u = g.user
    if not is_premium(u):
        return err("Свой значок доступен с премиумом", 402)
    d = body()
    text = clean_text(d.get("text"), 12)
    color = d.get("color") if d.get("color") in BADGE_COLORS else BADGE_COLORS[0]
    icon = d.get("icon") if d.get("icon") in BADGE_ICONS else "crown"
    if len(text) < 2:
        return err("Название значка: от 2 до 12 знаков")
    if rule_violation(text, u):
        return err("В названии значка есть запрещённые слова или ссылка")
    db().execute("UPDATE users SET badge_text=?, badge_color=?, badge_icon=?, prefix_id=? WHERE id=?", (text, color, icon, -u["id"], u["id"]))
    db().commit()
    return jsonify(ok=True)


# ---------------------------------------------------------------- подписки, подарки, промокоды, приглашения

PLANS = {
    "premium": {"title": "Премиум", "price": "price_premium", "icon": "crown",
                "features": ["Свой значок рядом с именем", "Видео в галерее и в ленте", "До 20 историй в сутки", "Каналы и закрытые чаты (до 5)",
                             "Премиум-реакции и все наборы стикеров"]},
    "pro": {"title": "Премиум Про", "price": "price_pro", "icon": "gem",
            "features": ["Всё из «Премиума»", "До 100 историй в сутки", "До 20 своих каналов и чатов", "Значок «Про» у имени"]},
}
PLAN_MONTHS = (1, 3, 12)
REF_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def plan_price(plan, months):
    base = num_setting(PLANS[plan]["price"])
    disc = {1: 0, 3: num_setting("disc_3"), 12: num_setting("disc_12")}[months]
    return max(0, base * months * (100 - min(disc, 90)) // 100)


def extend_perk(uid, kind, days):
    cur = db().execute("SELECT until FROM user_perks WHERE user_id=? AND kind=?", (uid, kind)).fetchone()
    start = max(now(), cur["until"]) if cur else now()
    until = start + days * 86400
    db().execute("INSERT INTO user_perks VALUES(?,?,?) ON CONFLICT(user_id,kind) DO UPDATE SET until=excluded.until", (uid, kind, until))
    u = db().execute("SELECT badge_text FROM users WHERE id=?", (uid,)).fetchone()
    if u is not None:
        if not u["badge_text"]:
            db().execute("UPDATE users SET badge_text=?, badge_color=?, badge_icon=? WHERE id=?",
                         ("Про" if kind == "pro" else "Премиум", BADGE_COLORS[0], "gem" if kind == "pro" else "crown", uid))
        db().execute("UPDATE users SET prefix_id=? WHERE id=?", (-uid, uid))
    return until


def buy_plan(uid, plan, months, reason):
    """Списывает монеты и продлевает подписку. Вернёт срок окончания или None, если монет не хватило."""
    price = plan_price(plan, months)
    if not add_coins(uid, -price, "%s: %s на %d мес." % (reason, PLANS[plan]["title"], months)):
        return None
    return extend_perk(uid, plan, 30 * months)


def mk_ref_code(uid):
    r = db().execute("SELECT ref_code FROM users WHERE id=?", (uid,)).fetchone()
    if r and r["ref_code"]:
        return r["ref_code"]
    for _ in range(20):
        code = "".join(secrets.choice(REF_ALPHABET) for _ in range(7))
        try:
            db().execute("UPDATE users SET ref_code=? WHERE id=? AND ref_code IS NULL", (code, uid))
            db().commit()
            return db().execute("SELECT ref_code FROM users WHERE id=?", (uid,)).fetchone()["ref_code"]
        except sqlite3.IntegrityError:
            continue
    return ""


def apply_referral(new_uid, code):
    code = str(code or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{5,10}", code):
        return
    inv = db().execute("SELECT id,banned FROM users WHERE ref_code=?", (code,)).fetchone()
    if not inv or inv["banned"] or inv["id"] == new_uid:
        return
    n = db().execute("SELECT COUNT(*) c FROM users WHERE referred_by=?", (inv["id"],)).fetchone()["c"]
    if n >= num_setting("ref_max"):
        return
    bonus = num_setting("ref_bonus")
    db().execute("UPDATE users SET referred_by=? WHERE id=?", (inv["id"], new_uid))
    if bonus:
        add_coins(new_uid, bonus, "реферал: бонус за приглашение")
        add_coins(inv["id"], bonus, "реферал: друг зарегистрировался")


_renew_state = {"t": 0}


def process_renewals():
    """Раз в минуту продлевает подписки с автопродлением за час до окончания; если монет нет, отключает автопродление."""
    if now() - _renew_state["t"] < 60:
        return
    _renew_state["t"] = now()
    rows = db().execute("SELECT s.user_id,s.plan,s.months,COALESCE(p.until,0) until FROM subs s "
                        "LEFT JOIN user_perks p ON p.user_id=s.user_id AND p.kind=s.plan WHERE s.auto=1").fetchall()
    for r in rows:
        if r["plan"] not in PLANS or r["months"] not in PLAN_MONTHS or r["until"] > now() + 3600:
            continue
        if buy_plan(r["user_id"], r["plan"], r["months"], "подписка (автопродление)") is None:
            db().execute("UPDATE subs SET auto=0, updated=? WHERE user_id=?", (now(), r["user_id"]))
            add_coins(r["user_id"], 0, "подписка: автопродление выключено, не хватило монет")
    db().commit()


@app.before_request
def _renew_hook():
    if request.path.startswith("/api/") and not request.path.startswith("/api/bot"):
        try:
            process_renewals()
        except Exception:
            db().rollback()


HISTORY_LIKE = ("подписка%", "подарок%", "промокод%", "реферал%", "покупка: Премиум%")


@app.get("/api/subs/plans")
@auth()
def subs_plans():
    u = g.user
    kop = max(1, num_setting("coin_kop"))
    plans = []
    for pid, p in PLANS.items():
        periods = []
        for m in PLAN_MONTHS:
            price = plan_price(pid, m)
            full = num_setting(p["price"]) * m
            periods.append({"months": m, "price": price, "rub": round(price * kop / 100, 2), "save": full - price})
        r = db().execute("SELECT until FROM user_perks WHERE user_id=? AND kind=?", (u["id"], pid)).fetchone()
        plans.append({"id": pid, "title": p["title"], "icon": p["icon"], "features": p["features"], "periods": periods,
                      "until": r["until"] if r and r["until"] > now() else 0})
    sub = db().execute("SELECT plan,months,auto FROM subs WHERE user_id=?", (u["id"],)).fetchone()
    hist = db().execute("SELECT delta,reason,ts FROM ledger WHERE user_id=? AND (%s) ORDER BY id DESC LIMIT 20" % " OR ".join(["reason LIKE ?"] * len(HISTORY_LIKE)),
                        (u["id"],) + HISTORY_LIKE).fetchall()
    refs = db().execute("SELECT COUNT(*) c FROM users WHERE referred_by=?", (u["id"],)).fetchone()["c"]
    return jsonify(plans=plans, sub=dict(sub) if sub else None, history=[dict(h) for h in hist],
                   coins=db().execute("SELECT coins FROM users WHERE id=?", (u["id"],)).fetchone()["coins"],
                   ref={"code": mk_ref_code(u["id"]), "count": refs, "bonus": num_setting("ref_bonus"), "max": num_setting("ref_max")},
                   active={"premium": is_premium(u), "pro": is_pro(u)})


def _plan_args(d):
    plan = d.get("plan")
    months = d.get("months")
    if plan not in PLANS or not isinstance(months, int) or isinstance(months, bool) or months not in PLAN_MONTHS:
        return None, None
    return plan, months


@app.post("/api/subs/buy")
@auth()
def subs_buy():
    u = g.user
    plan, months = _plan_args(body())
    if not plan:
        return err("Выберите подписку и срок")
    if limited("subbuy:%d" % u["id"], 20, 3600):
        return err("Слишком часто, попробуйте позже", 429)
    until = buy_plan(u["id"], plan, months, "подписка")
    if until is None:
        db().rollback()
        return err("Не хватает монет: нужно %d ◎" % plan_price(plan, months), 402)
    db().execute("INSERT INTO subs(user_id,plan,months,auto,updated) VALUES(?,?,?,0,?) ON CONFLICT(user_id) DO UPDATE SET plan=excluded.plan, months=excluded.months, updated=excluded.updated",
                 (u["id"], plan, months, now()))
    db().commit()
    return jsonify(ok=True, until=until)


@app.post("/api/subs/auto")
@auth()
def subs_auto():
    u = g.user
    on = 1 if body().get("on") is True else 0
    if not db().execute("SELECT 1 FROM subs WHERE user_id=?", (u["id"],)).fetchone():
        return err("Сначала оформите подписку")
    db().execute("UPDATE subs SET auto=?, updated=? WHERE user_id=?", (on, now(), u["id"]))
    db().commit()
    return jsonify(ok=True, auto=bool(on))


@app.post("/api/subs/gift")
@auth()
def subs_gift():
    u = g.user
    d = body()
    plan, months = _plan_args(d)
    if not plan:
        return err("Выберите подписку и срок")
    if limited("subgift:%d" % u["id"], 10, 3600):
        return err("Слишком много подарков за час", 429)
    to = db().execute("SELECT id,username,banned FROM users WHERE username_lc=?", (str(d.get("username", "")).strip().lower(),)).fetchone()
    if not to or to["banned"]:
        return err("Пользователь не найден", 404)
    if to["id"] == u["id"]:
        return err("Подарок нужен другому человеку: для себя оформите подписку")
    price = plan_price(plan, months)
    if not add_coins(u["id"], -price, "подарок: %s на %d мес. для %s" % (PLANS[plan]["title"], months, to["username"])):
        db().rollback()
        return err("Не хватает монет: нужно %d ◎" % price, 402)
    extend_perk(to["id"], plan, 30 * months)
    add_coins(to["id"], 0, "подарок от %s: %s на %d мес." % (u["username"], PLANS[plan]["title"], months))
    db().commit()
    return jsonify(ok=True)


PROMO_KINDS = {"coins": "монеты", "premium_days": "дни Премиума", "pro_days": "дни Про"}


@app.post("/api/subs/promo")
@auth()
def subs_promo():
    u = g.user
    if limited("promo:%d" % u["id"], 10, 3600) or limited("promoip:" + ip(), 30, 3600):
        return err("Слишком много попыток, попробуйте позже", 429)
    code = str(body().get("code", "")).strip().upper()
    if not re.fullmatch(r"[A-Z0-9_-]{3,24}", code):
        return err("Промокод не найден", 404)
    p = db().execute("SELECT * FROM promos WHERE code=?", (code,)).fetchone()
    if not p or not p["active"] or (p["expires"] and p["expires"] < now()) or (p["max_uses"] and p["used"] >= p["max_uses"]):
        return err("Промокод не найден или закончился", 404)
    try:
        db().execute("INSERT INTO promo_uses VALUES(?,?,?)", (code, u["id"], now()))
    except sqlite3.IntegrityError:
        return err("Вы уже использовали этот промокод", 409)
    cur = db().execute("UPDATE promos SET used=used+1 WHERE code=? AND (max_uses=0 OR used<max_uses)", (code,))
    if cur.rowcount == 0:
        db().rollback()
        return err("Промокод закончился", 404)
    if p["kind"] == "coins":
        add_coins(u["id"], p["amount"], "промокод " + code)
    else:
        extend_perk(u["id"], "pro" if p["kind"] == "pro_days" else "premium", p["amount"])
        add_coins(u["id"], 0, "промокод %s: +%d дн." % (code, p["amount"]))
    db().commit()
    return jsonify(ok=True, kind=p["kind"], amount=p["amount"])


@app.get("/api/admin/subs")
@auth(admin=True)
def a_subs():
    q = lambda s, a=(): db().execute(s, a).fetchone()[0]
    t = now()
    kop = max(1, num_setting("coin_kop"))
    spent30 = q("SELECT COALESCE(-SUM(delta),0) FROM ledger WHERE delta<0 AND ts>? AND (reason LIKE 'подписка%' OR reason LIKE 'подарок%' OR reason LIKE 'покупка: Премиум%')", (t - 30 * 86400,))
    rows = db().execute("SELECT u.username,p.kind,p.until,COALESCE(s.auto,0) auto FROM user_perks p JOIN users u ON u.id=p.user_id "
                        "LEFT JOIN subs s ON s.user_id=p.user_id WHERE p.kind IN ('premium','pro') AND p.until>? ORDER BY p.until DESC LIMIT 100", (t,)).fetchall()
    promos = db().execute("SELECT code,kind,amount,max_uses,used,expires,active FROM promos ORDER BY created DESC LIMIT 100").fetchall()
    return jsonify(premium=q("SELECT COUNT(*) FROM user_perks WHERE kind='premium' AND until>?", (t,)),
                   pro=q("SELECT COUNT(*) FROM user_perks WHERE kind='pro' AND until>?", (t,)),
                   auto=q("SELECT COUNT(*) FROM subs WHERE auto=1"), referrals=q("SELECT COUNT(*) FROM users WHERE referred_by IS NOT NULL"),
                   spent30=spent30, spent30_rub=round(spent30 * kop / 100, 2),
                   subscribers=[dict(r) for r in rows], promos=[dict(r) for r in promos], kinds=PROMO_KINDS)


@app.post("/api/admin/promos")
@auth(admin=True)
def a_promos():
    d = body()
    act = d.get("action")
    code = str(d.get("code", "")).strip().upper()
    if act == "create":
        if not code:
            code = "".join(secrets.choice(REF_ALPHABET) for _ in range(8))
        kind = d.get("kind")
        amount = int_or_none(d.get("amount"))
        uses = int_or_none(d.get("max_uses")) or 0
        days = int_or_none(d.get("days")) or 0
        if not re.fullmatch(r"[A-Z0-9_-]{3,24}", code) or kind not in PROMO_KINDS or amount is None or not 1 <= amount <= 100000 or not 0 <= uses <= 100000 or not 0 <= days <= 3650:
            return err("Проверьте код (3-24 знака A-Z, 0-9), тип, количество и число использований")
        try:
            db().execute("INSERT INTO promos VALUES(?,?,?,?,0,?,1,?)", (code, kind, amount, uses, now() + days * 86400 if days else 0, now()))
        except sqlite3.IntegrityError:
            return err("Такой код уже есть", 409)
    elif act in ("toggle", "delete"):
        if act == "toggle":
            db().execute("UPDATE promos SET active=1-active WHERE code=?", (code,))
        else:
            db().execute("DELETE FROM promos WHERE code=?", (code,))
    else:
        return err("Неизвестное действие")
    db().commit()
    return jsonify(ok=True, code=code)


# ---------------------------------------------------------------- каналы и закрытые чаты (для премиума)

MAX_ROOMS_PER_USER = 5
MAX_ID_OFFSET = 10 ** 13  # у пользователей мессенджера Max номер в базе сдвинут на это число, чтобы не пересекаться с Telegram
FREE_STORIES = 2


def room_info(r, me_id, with_code=False):
    n = db().execute("SELECT COUNT(*) c FROM room_members WHERE room_id=?", (r["id"],)).fetchone()["c"]
    owner = db().execute("SELECT username FROM users WHERE id=?", (r["owner"],)).fetchone()
    d = {"id": r["id"], "kind": r["kind"], "name": r["name"], "about": r["about"] or "", "members": n,
         "owner": owner["username"] if owner else "", "mine_room": r["owner"] == me_id}
    if with_code and r["kind"] == "private" and r["owner"] == me_id:
        d["code"] = r["code"]
    return d


def is_member(rid, uid):
    return bool(db().execute("SELECT 1 FROM room_members WHERE room_id=? AND user_id=?", (rid, uid)).fetchone())


@app.get("/api/rooms")
@auth()
def rooms_list():
    me_id = g.user["id"]
    q = clean_text(request.args.get("q"), 30).lower()
    mine = db().execute("SELECT r.* FROM rooms r JOIN room_members m ON m.room_id=r.id WHERE m.user_id=? ORDER BY r.id DESC", (me_id,)).fetchall()
    pub = db().execute("SELECT * FROM rooms WHERE kind='channel' AND id NOT IN (SELECT room_id FROM room_members WHERE user_id=?) ORDER BY id DESC", (me_id,)).fetchall()
    if q:
        pub = [r for r in pub if q in r["name"].lower()]
    pub = pub[:30]
    return jsonify(mine=[room_info(r, me_id, True) for r in mine], channels=[room_info(r, me_id) for r in pub], can_create=is_premium(g.user))


@app.post("/api/rooms")
@auth()
def room_create():
    u = g.user
    if not is_premium(u):
        return err("Создавать каналы и закрытые чаты можно с премиумом", 402)
    d = body()
    kind = d.get("kind")
    if kind not in ("channel", "private"):
        return err("Выберите тип: канал или закрытый чат")
    name = clean_text(d.get("name"), 30)
    about = clean_text(d.get("about"), 140)
    if len(name) < 3:
        return err("Название: от 3 знаков")
    if rule_violation(name, u) or (about and rule_violation(about, u)):
        return err("В названии или описании есть запрещённые слова или ссылка")
    room_cap = 20 if is_pro(u) else MAX_ROOMS_PER_USER
    if db().execute("SELECT COUNT(*) c FROM rooms WHERE owner=?", (u["id"],)).fetchone()["c"] >= room_cap and not u["is_admin"]:
        return err("Можно создать не больше %d каналов и чатов (с «Про» до 20)" % room_cap)
    if kind == "channel" and any(x["name"].lower() == name.lower() for x in db().execute("SELECT name FROM rooms WHERE kind='channel'")):
        return err("Канал с таким названием уже есть", 409)
    code = secrets.token_hex(3).upper() if kind == "private" else None
    cur = db().execute("INSERT INTO rooms(kind,name,about,owner,code,created) VALUES(?,?,?,?,?,?)", (kind, name, about, u["id"], code, now()))
    db().execute("INSERT INTO room_members VALUES(?,?)", (cur.lastrowid, u["id"]))
    db().commit()
    return jsonify(ok=True, id=cur.lastrowid, code=code)


@app.post("/api/rooms/join")
@auth()
def room_join():
    d = body()
    if limited("rjoin:%d" % g.user["id"], 20, 600):
        return err("Слишком много попыток", 429)
    if d.get("code"):
        r = db().execute("SELECT * FROM rooms WHERE kind='private' AND code=?", (str(d["code"]).strip().upper(),)).fetchone()
    else:
        r = db().execute("SELECT * FROM rooms WHERE kind='channel' AND id=?", (int_or_none(d.get("id")) or 0,)).fetchone()
    if not r:
        return err("Такого канала или кода нет", 404)
    db().execute("INSERT OR IGNORE INTO room_members VALUES(?,?)", (r["id"], g.user["id"]))
    db().commit()
    return jsonify(ok=True, id=r["id"])


@app.post("/api/rooms/<int:rid>/leave")
@auth()
def room_leave(rid):
    r = db().execute("SELECT owner FROM rooms WHERE id=?", (rid,)).fetchone()
    if not r:
        return err("Не найдено", 404)
    if r["owner"] == g.user["id"]:
        return err("Владелец не может выйти, но может удалить чат")
    db().execute("DELETE FROM room_members WHERE room_id=? AND user_id=?", (rid, g.user["id"]))
    db().commit()
    return jsonify(ok=True)


@app.delete("/api/rooms/<int:rid>")
@auth()
def room_delete(rid):
    r = db().execute("SELECT * FROM rooms WHERE id=?", (rid,)).fetchone()
    if not r or (r["owner"] != g.user["id"] and not g.user["is_admin"]):
        return err("Не найдено", 404)
    for tbl in ("room_msgs", "room_members"):
        db().execute("DELETE FROM %s WHERE room_id=?" % tbl, (rid,))
    db().execute("DELETE FROM rooms WHERE id=?", (rid,))
    db().commit()
    return jsonify(ok=True)


@app.get("/api/rooms/<int:rid>/messages")
@auth()
def room_msgs_get(rid):
    me_id = g.user["id"]
    r = db().execute("SELECT * FROM rooms WHERE id=?", (rid,)).fetchone()
    if not r or not (is_member(rid, me_id) or g.user["is_admin"]):
        return err("Нет доступа", 404)
    after = request.args.get("after", 0, type=int)
    rows = db().execute("SELECT m.id,m.body,m.ts,m.user_id,u.username,u.avatar,u.prefix_id FROM room_msgs m JOIN users u ON u.id=m.user_id "
                        "WHERE m.room_id=? AND m.id>? ORDER BY m.id DESC LIMIT 80", (rid, after)).fetchall()
    items = [{"id": x["id"], "user": x["username"], "avatar": x["avatar"] or "", "prefix": prefix_of(x["prefix_id"]), "text": dec(x["body"]), "ts": x["ts"], "mine": x["user_id"] == me_id}
             for x in reversed(rows)]
    can = (r["kind"] == "private" and is_member(rid, me_id)) or (r["kind"] == "channel" and (r["owner"] == me_id or g.user["is_admin"]))
    return jsonify(room=room_info(r, me_id, True), items=items, can_post=bool(can) and g.user["muted_until"] <= now())


@app.post("/api/rooms/<int:rid>/messages")
@auth()
def room_msgs_post(rid):
    u = g.user
    r = db().execute("SELECT * FROM rooms WHERE id=?", (rid,)).fetchone()
    if not r or not is_member(rid, u["id"]):
        return err("Нет доступа", 404)
    if r["kind"] == "channel" and r["owner"] != u["id"] and not u["is_admin"]:
        return err("В канале пишет только владелец", 403)
    if u["muted_until"] > now():
        return err("Вам временно запрещено писать", 403)
    if limited("room:%d" % u["id"], 10, 20):
        return err("Не так быстро", 429)
    text = clean_text(body().get("text"), 800)
    if not text:
        return err("Пустое сообщение")
    bad = check_rules(text, u) or sticker_gate(text, u["id"])
    if bad:
        return err(bad, 400)
    db().execute("INSERT INTO room_msgs(room_id,user_id,body,ts) VALUES(?,?,?,?)", (rid, u["id"], enc(text), now()))
    db().commit()
    return jsonify(ok=True)


@app.get("/api/admin/rooms")
@auth(admin=True)
def a_rooms():
    rows = db().execute("SELECT * FROM rooms ORDER BY id DESC LIMIT 200").fetchall()
    return jsonify(items=[room_info(r, g.user["id"]) for r in rows])


# ---------------------------------------------------------------- видео (публикация за монеты, после проверки)

def sniff_video(data):
    if data[4:8] == b"ftyp":
        return "mp4"
    if data[:4] == b"\x1aE\xdf\xa3":
        return "webm"
    return None


@app.get("/api/videos")
@auth()
def videos_list():
    rows = db().execute("SELECT v.id,v.filename,v.caption,v.ts,u.username FROM videos v JOIN users u ON u.id=v.user_id "
                        "WHERE v.approved=1 AND u.banned=0 ORDER BY v.id DESC LIMIT 30").fetchall()
    mine = db().execute("SELECT COUNT(*) c FROM videos WHERE user_id=? AND approved=0", (g.user["id"],)).fetchone()["c"]
    return jsonify(items=[{"id": r["id"], "url": "/media/" + r["filename"], "caption": r["caption"], "user": r["username"], "ts": r["ts"]} for r in rows],
                   pending_mine=mine, price=num_setting("video_price"), max_mb=config.MAX_VIDEO // (1024 * 1024))


@app.post("/api/videos")
@auth()
def video_upload():
    u = g.user
    if not is_premium(u):
        return err("Публиковать видео можно с премиумом (раздел «Премиум»)", 402)
    if u["muted_until"] > now():
        return err("Вам временно запрещено публиковать", 403)
    f = request.files.get("file")
    if not f:
        return err("Нет файла")
    data = f.read(config.MAX_VIDEO + 1)
    if len(data) > config.MAX_VIDEO:
        return err("Видео больше %d МБ" % (config.MAX_VIDEO // (1024 * 1024)))
    ext = sniff_video(data)
    if not ext:
        return err("Поддерживаются видео MP4 и WEBM")
    cap = clean_text(request.form.get("caption"), 120)
    if cap and rule_violation(cap, u):
        return err("В подписи есть запрещённые слова или ссылка")
    if limited("vid:%d" % u["id"], 3, 86400):
        return err("Можно публиковать не больше 3 видео в сутки", 429)
    price = 0 if u["is_admin"] else num_setting("video_price")
    if price and not add_coins(u["id"], -price, "публикация видео"):
        return err("Не хватает монет: публикация видео стоит %d ◎" % price, 402)
    name = secrets.token_hex(12) + "." + ext
    (config.MEDIA / name).write_bytes(data)
    approved = 1 if u["is_admin"] else 0
    db().execute("INSERT INTO videos(user_id,filename,caption,approved,ts,paid) VALUES(?,?,?,?,?,?)", (u["id"], name, cap, approved, now(), price))
    db().commit()
    return jsonify(ok=True, approved=bool(approved), price=price)


@app.get("/api/admin/videos")
@auth(admin=True)
def a_videos():
    rows = db().execute("SELECT v.id,v.filename,v.caption,v.paid,u.username FROM videos v JOIN users u ON u.id=v.user_id WHERE v.approved=0 ORDER BY v.id").fetchall()
    return jsonify(items=[{"id": r["id"], "url": "/media/" + r["filename"], "caption": r["caption"], "user": r["username"], "paid": r["paid"]} for r in rows])


@app.post("/api/admin/videos/<int:vid>/<action>")
@auth(admin=True)
def a_video_action(vid, action):
    v = db().execute("SELECT * FROM videos WHERE id=?", (vid,)).fetchone()
    if not v:
        return err("Видео не найдено", 404)
    if action == "approve":
        db().execute("UPDATE videos SET approved=1 WHERE id=?", (vid,))
    elif action in ("reject", "delete"):
        if action == "reject" and not v["approved"] and v["paid"]:
            add_coins(v["user_id"], v["paid"], "возврат: видео не прошло проверку")
        db().execute("DELETE FROM videos WHERE id=?", (vid,))
        try:
            (config.MEDIA / v["filename"]).unlink()
        except OSError:
            pass
    else:
        return err("Неизвестное действие", 404)
    db().commit()
    return jsonify(ok=True)


# ---------------------------------------------------------------- голосовые сообщения

VOICE_DIR = config.DATA / "voice"
VOICE_DIR.mkdir(exist_ok=True)
MAX_VOICE = 3 * 1024 * 1024


def sniff_audio(d):
    if d[:4] == b"\x1aE\xdf\xa3":
        return "webm"
    if d[:4] == b"OggS":
        return "ogg"
    if d[4:8] == b"ftyp":
        return "m4a"
    return None


@app.post("/api/dm/<name>/voice")
@auth()
def dm_voice(name):
    u = g.user
    peer = other_user(name)
    if not peer:
        return err("Пользователь не найден", 404)
    if peer["id"] == u["id"]:
        return err("Себе писать нельзя")
    if u["muted_until"] > now():
        return err("Вам временно запрещено писать", 403)
    if is_blocked(peer["id"], u["id"]) or is_blocked(u["id"], peer["id"]):
        return err("Писать этому человеку нельзя", 403)
    if limited("dm:%d" % u["id"], 15, 30):
        return err("Слишком часто", 429)
    f = request.files.get("file")
    if not f:
        return err("Нет записи")
    data = f.read(MAX_VOICE + 1)
    if len(data) > MAX_VOICE:
        return err("Запись слишком длинная")
    ext = sniff_audio(data)
    if not ext:
        return err("Не удалось распознать запись")
    dur = max(1, min(120, int(request.form.get("dur", "1") or 1))) if (request.form.get("dur", "1") or "1").isdigit() else 1
    cost = dm_cost(u["id"])
    if cost and not add_coins(u["id"], -cost, "голосовое сообщение"):
        return err("Бесплатные сообщения закончились. Нужно %d ◎" % cost, 402)
    fn = secrets.token_hex(12) + "." + ext
    (VOICE_DIR / fn).write_bytes(data)
    db().execute("INSERT INTO dm_day VALUES(?,?,1) ON CONFLICT(user_id,day) DO UPDATE SET n=n+1", (u["id"], today_utc()))
    db().execute("INSERT INTO dm(sender,recipient,body,ts,audio,dur) VALUES(?,?,?,?,?,?)", (u["id"], peer["id"], enc("Голосовое сообщение"), now(), fn, dur))
    db().commit()
    return jsonify(ok=True, cost=cost, **dm_quota(u["id"]))


@app.get("/api/voice/<int:mid>")
@auth()
def voice_file(mid):
    r = db().execute("SELECT sender,recipient,audio FROM dm WHERE id=?", (mid,)).fetchone()
    if not r or not r["audio"] or g.user["id"] not in (r["sender"], r["recipient"]):
        return err("Не найдено", 404)
    return send_from_directory(VOICE_DIR, r["audio"], conditional=True)


# ---------------------------------------------------------------- звонки (WebRTC, сигналинг через сервер)

CALL_RING = 45


def call_row(cid):
    r = db().execute("SELECT * FROM calls WHERE id=?", (cid,)).fetchone()
    if r and r["state"] == "ringing" and now() - r["ts"] > CALL_RING:
        db().execute("UPDATE calls SET state='missed', ended=1 WHERE id=?", (cid,))
        db().commit()
        r = db().execute("SELECT * FROM calls WHERE id=?", (cid,)).fetchone()
    return r


def my_call(cid):
    r = call_row(cid)
    return r if r and g.user["id"] in (r["caller"], r["callee"]) else None


@app.post("/api/call/<name>/start")
@auth()
def call_start(name):
    u = g.user
    peer = other_user(name)
    if not peer or peer["id"] == u["id"]:
        return err("Пользователь не найден", 404)
    if u["muted_until"] > now():
        return err("Вам временно запрещено", 403)
    if is_blocked(peer["id"], u["id"]) or is_blocked(u["id"], peer["id"]):
        return err("Позвонить этому человеку нельзя", 403)
    if limited("call:%d" % u["id"], 10, 600):
        return err("Слишком много звонков, подождите", 429)
    offer = body().get("offer")
    if not isinstance(offer, str) or not offer or len(offer) > 20000:
        return err("Нет данных соединения")
    busy = db().execute("SELECT 1 FROM calls WHERE ended=0 AND (callee=? OR caller=?) AND ts>?", (peer["id"], peer["id"], now() - 3600)).fetchone()
    for r in db().execute("SELECT id FROM calls WHERE ended=0 AND (caller=? OR callee=?)", (u["id"], u["id"])).fetchall():
        call_row(r["id"])
    db().execute("UPDATE calls SET ended=1, state='ended' WHERE ended=0 AND (caller=? OR callee=?) AND state!='active'", (u["id"], u["id"]))
    if busy and db().execute("SELECT 1 FROM calls WHERE ended=0 AND (callee=? OR caller=?)", (peer["id"], peer["id"])).fetchone():
        db().commit()
        return err("Собеседник сейчас занят", 409)
    cur = db().execute("INSERT INTO calls(caller,callee,state,offer,ts) VALUES(?,?,?,?,?)", (u["id"], peer["id"], "ringing", offer, now()))
    db().commit()
    return jsonify(id=cur.lastrowid)


@app.get("/api/call/incoming")
@auth()
def call_incoming():
    r = db().execute("SELECT c.*,u.username,u.avatar FROM calls c JOIN users u ON u.id=c.caller WHERE c.callee=? AND c.state='ringing' AND c.ts>? ORDER BY c.id DESC LIMIT 1",
                     (g.user["id"], now() - CALL_RING)).fetchone()
    if not r:
        return jsonify(call=None)
    return jsonify(call={"id": r["id"], "from": r["username"], "avatar": r["avatar"], "offer": r["offer"]})


@app.post("/api/call/<int:cid>/answer")
@auth()
def call_answer(cid):
    r = my_call(cid)
    if not r or r["callee"] != g.user["id"] or r["state"] != "ringing":
        return err("Звонок недоступен", 404)
    ans = body().get("answer")
    if not isinstance(ans, str) or not ans or len(ans) > 20000:
        return err("Нет данных соединения")
    db().execute("UPDATE calls SET state='active', answer=? WHERE id=?", (ans, cid))
    db().commit()
    return jsonify(ok=True)


@app.post("/api/call/<int:cid>/ice")
@auth()
def call_ice(cid):
    r = my_call(cid)
    if not r or r["ended"]:
        return err("Звонок недоступен", 404)
    cand = body().get("cand")
    if not isinstance(cand, str) or len(cand) > 2000:
        return err("Плохие данные")
    if db().execute("SELECT COUNT(*) c FROM call_ice WHERE call_id=? AND from_user=?", (cid, g.user["id"])).fetchone()["c"] >= 60:
        return err("Слишком много", 429)
    db().execute("INSERT INTO call_ice(call_id,from_user,cand) VALUES(?,?,?)", (cid, g.user["id"], cand))
    db().commit()
    return jsonify(ok=True)


@app.get("/api/call/<int:cid>")
@auth()
def call_poll(cid):
    r = my_call(cid)
    if not r:
        return err("Звонок недоступен", 404)
    after = request.args.get("after", 0, type=int)
    ice = db().execute("SELECT id,cand FROM call_ice WHERE call_id=? AND from_user!=? AND id>? ORDER BY id", (cid, g.user["id"], after)).fetchall()
    return jsonify(state=r["state"], answer=r["answer"] if g.user["id"] == r["caller"] else None,
                   ice=[{"id": x["id"], "cand": x["cand"]} for x in ice])


@app.post("/api/call/<int:cid>/end")
@auth()
def call_end(cid):
    r = my_call(cid)
    if not r:
        return err("Звонок недоступен", 404)
    st = "declined" if (r["state"] == "ringing" and r["callee"] == g.user["id"]) else "ended"
    db().execute("UPDATE calls SET state=?, ended=1 WHERE id=? AND ended=0", (st, cid))
    db().execute("DELETE FROM call_ice WHERE call_id=?", (cid,))
    db().commit()
    return jsonify(ok=True)


# ---------------------------------------------------------------- Telegram: номер телефона и звёзды

def phone_digits(v):
    d = "".join(ch for ch in str(v or "") if ch.isdigit())
    return d if 10 <= len(d) <= 15 else None


@app.post("/api/bot/phone")
@bot_only
def bot_phone():
    d = body()
    u = user_by_tg(d.get("tg_id"))
    if not u:
        return err("Сначала привяжите аккаунт: /link КОД", 404)
    dg = phone_digits(d.get("phone"))
    if not dg:
        return err("Не удалось прочитать номер")
    h_ = hmac.new(_load_key(), ("phone:" + dg).encode(), "sha256").hexdigest()
    other = db().execute("SELECT id FROM users WHERE phone_hash=? AND id!=?", (h_, u["id"])).fetchone()
    if other:
        return err("Этот номер уже привязан к другому аккаунту", 409)
    mask = "+%s ••• ••%s" % (dg[0], dg[-2:])
    db().execute("UPDATE users SET phone_hash=?, phone_mask=? WHERE id=?", (h_, mask, u["id"]))
    db().commit()
    return jsonify(ok=True, mask=mask)


@app.post("/api/bot/free_pack")
@bot_only
def bot_free_pack():
    d = body()
    u = user_by_tg(d.get("tg_id"))
    if not u or not u["is_admin"]:
        return err("Только для администратора", 403)
    pack = next((p for p in config.STAR_PACKS if p["id"] == d.get("pack_id")), None)
    if not pack:
        return err("Пакет не найден", 404)
    add_coins(u["id"], pack["coins"], "админ: пакет без оплаты " + pack["title"])
    db().commit()
    return jsonify(coins=pack["coins"])


@app.post("/api/stars/free")
@auth(admin=True)
def stars_free():
    pack = next((p for p in config.STAR_PACKS if p["id"] == body().get("pack_id")), None)
    if not pack:
        return err("Пакет не найден", 404)
    add_coins(g.user["id"], pack["coins"], "админ: пакет без оплаты " + pack["title"])
    db().commit()
    return jsonify(coins=pack["coins"])


# ---------------------------------------------------------------- оформление сайта

SITE_DEFAULTS = {"site_name": "Хин-мир", "site_tagline": "Всё о японских хинах", "site_accent": "#0071e3"}


def site_values():
    d = {k: get_setting(k, v) for k, v in SITE_DEFAULTS.items()}
    d["build"] = build_id()
    return d


@app.get("/api/rates")
def rates():
    """Курс монеты: сколько она стоит в рублях и в звёздах Telegram. Пересчёт: ?coins=N или ?rub=N или ?stars=N."""
    kop = max(1, num_setting("coin_kop"))
    best = min(config.STAR_PACKS, key=lambda p: p["stars"] / p["coins"])
    stars_per_coin = best["stars"] / best["coins"]
    out = {"coin_rub": kop / 100, "coin_stars": round(stars_per_coin, 3),
           "packs": [{"coins": p["coins"], "stars": p["stars"], "rub": round(p["coins"] * kop / 100, 2)} for p in config.STAR_PACKS]}
    try:
        if request.args.get("coins") is not None:
            c_ = max(0, min(10**7, float(request.args["coins"])))
        elif request.args.get("rub") is not None:
            c_ = max(0, min(10**7, float(request.args["rub"]))) * 100 / kop
        elif request.args.get("stars") is not None:
            c_ = max(0, min(10**7, float(request.args["stars"]))) / stars_per_coin
        else:
            c_ = None
    except ValueError:
        return err("Введите число")
    if c_ is not None:
        out["calc"] = {"coins": round(c_, 2), "rub": round(c_ * kop / 100, 2), "stars": round(c_ * stars_per_coin, 1)}
    return jsonify(out)


@app.get("/api/site")
def site_get():
    return jsonify(**site_values())


@app.post("/api/admin/site")
@auth(admin=True)
def site_set():
    d = body()
    name = clean_text(d.get("site_name"), 30) or SITE_DEFAULTS["site_name"]
    tag = clean_text(d.get("site_tagline"), 80)
    acc = str(d.get("site_accent", ""))
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", acc):
        return err("Цвет должен быть вида #aabbcc")
    for k, v in (("site_name", name), ("site_tagline", tag), ("site_accent", acc)):
        db().execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))
    db().commit()
    return jsonify(ok=True, **site_values())


# ---------------------------------------------------------------- редактирование контента (админ)

@app.get("/api/admin/pages")
@auth(admin=True)
def a_pages_get():
    return jsonify(info=pages_to_text(load_page("info", content.INFO)), care=pages_to_text(load_page("care", content.CARE)))


@app.post("/api/admin/pages")
@auth(admin=True)
def a_pages_set():
    d = body()
    for key in ("info", "care"):
        if key not in d:
            continue
        pages = text_to_pages(str(d[key])[:20000])
        if not pages:
            return err("Нужен хотя бы один раздел. Заголовок начинается с «# »")
        db().execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
                     ("page_" + key, json.dumps(pages, ensure_ascii=False)))
    db().commit()
    return jsonify(ok=True)


@app.post("/api/admin/pages/reset")
@auth(admin=True)
def a_pages_reset():
    db().execute("DELETE FROM settings WHERE k IN ('page_info','page_care')")
    db().commit()
    return jsonify(ok=True)


@app.get("/api/admin/quiz")
@auth(admin=True)
def a_quiz_list():
    rows = db().execute("SELECT id,q,opts,a FROM quiz_q ORDER BY id").fetchall()
    return jsonify(items=[{"id": r["id"], "q": r["q"], "o": json.loads(r["opts"]), "a": r["a"]} for r in rows])


@app.post("/api/admin/quiz")
@auth(admin=True)
def a_quiz_save():
    d = body()
    q = clean_text(d.get("q"), 200)
    opts = [clean_text(o, 80) for o in (d.get("o") or []) if clean_text(o, 80)]
    a = int_or_none(d.get("a"))
    if not q or not 2 <= len(opts) <= 6 or a is None or not 0 <= a < len(opts):
        return err("Нужен вопрос, от 2 до 6 вариантов и номер правильного")
    qid = int_or_none(d.get("id"))
    if qid and db().execute("SELECT 1 FROM quiz_q WHERE id=?", (qid,)).fetchone():
        db().execute("UPDATE quiz_q SET q=?,opts=?,a=? WHERE id=?", (q, json.dumps(opts, ensure_ascii=False), a, qid))
    else:
        db().execute("INSERT INTO quiz_q(q,opts,a) VALUES(?,?,?)", (q, json.dumps(opts, ensure_ascii=False), a))
    db().commit()
    return jsonify(ok=True)


@app.post("/api/admin/quiz/<int:qid>/delete")
@auth(admin=True)
def a_quiz_del(qid):
    if db().execute("SELECT COUNT(*) c FROM quiz_q").fetchone()["c"] <= 5:
        return err("В викторине должно остаться не меньше 5 вопросов")
    db().execute("DELETE FROM quiz_q WHERE id=?", (qid,))
    db().commit()
    return jsonify(ok=True)


@app.get("/api/admin/shop")
@auth(admin=True)
def a_shop_list():
    return jsonify(prefixes=[dict(r) for r in db().execute("SELECT id,title,price,color,hidden FROM prefixes ORDER BY price")],
                   gifts=[dict(r) for r in db().execute("SELECT id,title,emoji,price,hidden FROM gifts ORDER BY price")])


@app.post("/api/admin/shop/prefix/<int:pid>")
@auth(admin=True)
def a_prefix_edit(pid):
    d = body()
    r = db().execute("SELECT * FROM prefixes WHERE id=?", (pid,)).fetchone()
    if not r:
        return err("Не найдено", 404)
    title = clean_text(d.get("title", r["title"]), 24) or r["title"]
    price = int_or_none(d.get("price", r["price"]))
    color = str(d.get("color", r["color"]))
    if price is None or not 0 <= price <= 100000 or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        return err("Проверьте цену и цвет вида #rrggbb")
    try:
        db().execute("UPDATE prefixes SET title=?,price=?,color=?,hidden=? WHERE id=?",
                     (title, price, color, 1 if d.get("hidden", r["hidden"]) else 0, pid))
    except sqlite3.IntegrityError:
        return err("Такое название уже есть")
    db().commit()
    return jsonify(ok=True)


@app.post("/api/admin/shop/gift/<int:gid>")
@auth(admin=True)
def a_gift_edit(gid):
    d = body()
    r = db().execute("SELECT * FROM gifts WHERE id=?", (gid,)).fetchone()
    if not r:
        return err("Не найдено", 404)
    title = clean_text(d.get("title", r["title"]), 30) or r["title"]
    emoji = clean_text(d.get("emoji", r["emoji"]), 12) or r["emoji"]
    if emoji not in GIFT_ICONS:
        return err("Такой иконки нет")
    price = int_or_none(d.get("price", r["price"]))
    if price is None or not 0 <= price <= 100000:
        return err("Проверьте цену")
    try:
        db().execute("UPDATE gifts SET title=?,emoji=?,price=?,hidden=? WHERE id=?",
                     (title, emoji, price, 1 if d.get("hidden", r["hidden"]) else 0, gid))
    except sqlite3.IntegrityError:
        return err("Такое название уже есть")
    db().commit()
    return jsonify(ok=True)


@app.get("/api/admin/numbers")
@auth(admin=True)
def a_numbers_get():
    return jsonify({k: num_setting(k) for k in SETTING_DEFAULTS})


@app.post("/api/admin/numbers")
@auth(admin=True)
def a_numbers_set():
    d = body()
    for k in SETTING_DEFAULTS:
        if k in d:
            v = int_or_none(d[k])
            if v is None or not 0 <= v <= (100000 if k == "coin_kop" else 1000):
                return err("Числа от 0 до 1000")
            db().execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))
    db().commit()
    return jsonify(ok=True)


init_db()


def bootstrap_admin():
    """Для хостинга без консоли: первый администратор создаётся из переменных окружения,
    пока в базе нет ни одного."""
    login = os.environ.get("HIN_ADMIN_LOGIN", "").strip()
    pw = os.environ.get("HIN_ADMIN_PASSWORD", "")
    if not NAME_RE.match(login) or len(pw) < 8:
        return
    c = connect()
    if not c.execute("SELECT 1 FROM users WHERE is_admin=1").fetchone():
        c.execute("INSERT INTO users(username,username_lc,pass_hash,created,coins,is_admin) VALUES(?,?,?,?,0,1)",
                  (login, login.lower(), hash_pw(pw), now()))
        c.commit()
    c.close()


bootstrap_admin()


def set_admin(login, password):
    """Задаёт логин и пароль главного администратора (создаёт его, если нет). Нужна для панели запуска и для случая «забыл пароль»."""
    login = (login or "").strip()
    if not NAME_RE.match(login):
        return False, "Логин: от 3 до 20 знаков, буквы, цифры и подчёркивание"
    if len(password or "") < 8:
        return False, "Пароль должен быть не короче 8 знаков"
    c = connect()
    try:
        row = c.execute("SELECT id FROM users WHERE is_admin=1 ORDER BY id LIMIT 1").fetchone()
        busy = c.execute("SELECT id FROM users WHERE username_lc=? AND id!=?", (login.lower(), row["id"] if row else 0)).fetchone()
        if busy:
            return False, "Логин %s уже занят другим пользователем" % login
        if row:
            c.execute("UPDATE users SET username=?, username_lc=?, pass_hash=?, banned=0, totp_on=0, totp_secret=NULL, totp_backup=NULL WHERE id=?",
                      (login, login.lower(), hash_pw(password), row["id"]))
            c.execute("DELETE FROM sessions WHERE user_id=?", (row["id"],))
        else:
            c.execute("INSERT INTO users(username,username_lc,pass_hash,created,coins,is_admin) VALUES(?,?,?,?,0,1)",
                      (login, login.lower(), hash_pw(password), now()))
        c.commit()
    finally:
        c.close()
    return True, "Готово: вход по логину %s и новому паролю. Двухфакторная защита этого аккаунта отключена." % login


if __name__ == "__main__":
    app.run(host=os.environ.get("HIN_HOST", "127.0.0.1"), port=int(os.environ.get("PORT") or os.environ.get("HIN_PORT", "5000")))

