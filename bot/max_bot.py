"""Бот Хин-мира для мессенджера Max: регистрация, привязка аккаунта, баланс, поддержка.

Работает отдельно от Telegram-бота, но с теми же аккаунтами. Пополнение монет звёздами и картой остаётся в Telegram и на сайте.
Нужны: HIN_MAX_TOKEN (токен бота из кабинета платформы Max для ботов), HIN_BOT_KEY, HIN_SERVER.
Необязательно: MAX_API (адрес API, по умолчанию https://platform-api.max.ru), MAX_PROXY.
Номера пользователей Max в базе сдвинуты на 10**13, поэтому они не пересекаются с Telegram.
"""
import os
import sys
import threading
import time

import requests

TOKEN = os.environ.get("HIN_MAX_TOKEN", "")
KEY = os.environ.get("HIN_BOT_KEY", "")
SERVER = os.environ.get("HIN_SERVER", "http://127.0.0.1:5000").rstrip("/")
API = os.environ.get("MAX_API", "https://platform-api.max.ru").rstrip("/")
PROXY = os.environ.get("MAX_PROXY", "").strip()
OFFSET = 10 ** 13

STOP = threading.Event()
SESSION = requests.Session()
state = {}
_auth = {"mode": "header"}   # как передавать токен: заголовком или параметром (определяется при первом запросе)
_last = {"msg": ""}


def configure(token, key, server, api=""):
    global TOKEN, KEY, SERVER, API
    TOKEN, KEY, SERVER = token.strip(), key.strip(), server.rstrip("/")
    if api.strip():
        API = api.strip().rstrip("/")
    SESSION.proxies = {"http": PROXY, "https": PROXY} if PROXY else {}


def log(*a):
    print(*a, flush=True)


HELP = (
    "Команды:\n"
    "/register - создать аккаунт\n"
    "/link КОД - привязать существующий аккаунт (код в профиле на сайте)\n"
    "/balance - баланс и профиль\n"
    "/support - написать разработчику\n"
    "/cancel - отменить текущее действие\n\n"
    "Пополнить монеты и оформить премиум можно на сайте, в разделе «Премиум» и «Донат»."
)


# ---------------------------------------------------------------- связь с Max

def call(method, path, params=None, body=None, timeout=40):
    """Вернёт (данные, ошибка). Токен передаётся в заголовке Authorization; если сервис отвечает 401, пробуем параметр access_token."""
    params = dict(params or {})
    headers = {}
    if _auth["mode"] == "header":
        headers["Authorization"] = TOKEN
    else:
        params["access_token"] = TOKEN
    try:
        r = SESSION.request(method, API + path, params=params, json=body, headers=headers, timeout=timeout)
    except requests.RequestException as e:
        return None, "нет связи с Max (%s)" % type(e).__name__
    if r.status_code == 401 and _auth["mode"] == "header":
        _auth["mode"] = "query"
        return call(method, path, params, body, timeout)
    try:
        data = r.json()
    except ValueError:
        data = {}
    if not r.ok:
        return None, (data.get("message") or data.get("error") or data.get("code") or "ошибка %d" % r.status_code) if isinstance(data, dict) else "ошибка %d" % r.status_code
    return data, None


def diagnose():
    """(работает, пояснение, имя бота)"""
    if not TOKEN:
        return False, "не задан токен бота Max", ""
    d, e = call("GET", "/me", timeout=15)
    if not d:
        return False, e, ""
    return True, "Связь с Max есть", d.get("username") or d.get("name") or ""


def say(user_id, text, buttons=None):
    body = {"text": text[:3900]}
    if buttons:
        body["attachments"] = [{"type": "inline_keyboard", "payload": {"buttons": buttons}}]
    d, e = call("POST", "/messages", {"user_id": user_id}, body)
    if e and e != _last["msg"]:
        _last["msg"] = e
        log("Не удалось отправить сообщение:", e)
    return d


# ---------------------------------------------------------------- сервер Хин-мира

def srv(path, payload=None):
    try:
        r = requests.post(SERVER + path, json=payload or {}, headers={"X-Bot-Key": KEY}, timeout=15)
        data = r.json()
    except (requests.RequestException, ValueError):
        return None, "Сервер недоступен, попробуйте позже"
    if not r.ok:
        return None, data.get("error", "Ошибка %d" % r.status_code)
    return data, None


def me_of(uid):
    d, _ = srv("/api/bot/me", {"tg_id": OFFSET + uid})
    return d


# ---------------------------------------------------------------- команды

def cmd_start(uid, args):
    me = me_of(uid)
    if me:
        say(uid, "С возвращением, %s! Баланс: %d монет.\n\n%s" % (me["username"], me["coins"], HELP))
    else:
        say(uid, "Привет! Это бот Хин-мира. Создайте аккаунт командой /register или привяжите существующий: /link КОД.\n\n" + HELP)


def cmd_register(uid, args):
    if me_of(uid):
        return say(uid, "Этот аккаунт Max уже привязан к Хин-миру.")
    state[uid] = {"step": "name"}
    say(uid, "Придумайте имя: 3-20 символов, буквы, цифры и _.")


def cmd_link(uid, args):
    if not args:
        return say(uid, "Получите код в профиле на сайте и отправьте: /link КОД")
    d, e = srv("/api/bot/link", {"tg_id": OFFSET + uid, "code": args.strip()})
    say(uid, "Готово, аккаунт привязан." if d else e)


def cmd_balance(uid, args):
    me = me_of(uid)
    if not me:
        return say(uid, "Сначала /register или /link КОД")
    p = ("[%s] " % me["prefix"]["title"]) if me.get("prefix") else ""
    say(uid, "%s%s\nМонеты: %d\nПремиум: %s%s" % (p, me["username"], me["coins"], "активен" if me.get("premium") else "нет", "\nСтатус: покровитель" if me["donor"] else ""))


def cmd_support(uid, args):
    if not me_of(uid):
        return say(uid, "Сначала /register или /link КОД")
    state[uid] = {"step": "support"}
    say(uid, "Опишите вопрос или ошибку одним сообщением. Ответ появится на сайте в разделе «Поддержка».")


def cmd_cancel(uid, args):
    state.pop(uid, None)
    say(uid, "Отменено.")


def cmd_stats(uid, args):
    d, e = srv("/api/bot/admin", {"tg_id": OFFSET + uid, "action": "stats"})
    if not d:
        return say(uid, e)
    say(uid, "Пользователей: %(users)d (за сутки +%(new_today)d)\nСообщений: %(messages)d\nФото на проверке: %(photos_pending)d" % d)


def cmd_broadcast(uid, args):
    if not args.strip():
        return say(uid, "Формат: /broadcast текст")
    d, e = srv("/api/bot/admin", {"tg_id": OFFSET + uid, "action": "broadcast_ids", "channel": "max"})
    if not d:
        return say(uid, e)
    sent = 0
    for i in d["ids"]:
        if say(i, args):
            sent += 1
        time.sleep(0.1)
    say(uid, "Доставлено: %d из %d" % (sent, len(d["ids"])))


COMMANDS = {"start": cmd_start, "help": cmd_start, "register": cmd_register, "link": cmd_link, "balance": cmd_balance,
            "support": cmd_support, "cancel": cmd_cancel, "stats": cmd_stats, "broadcast": cmd_broadcast}


def on_text(uid, text, mid):
    st = state.get(uid)
    if not st:
        return say(uid, "Не понял. Список команд: /help")
    if st["step"] == "name":
        st.update(step="pw", name=text)
        say(uid, "Теперь пароль (от 8 знаков). Я удалю ваше сообщение с паролем из чата.")
    elif st["step"] == "pw":
        if mid:
            call("DELETE", "/messages", {"message_id": mid})
        d, e = srv("/api/bot/register", {"tg_id": OFFSET + uid, "username": st["name"], "password": text})
        state.pop(uid, None)
        say(uid, "Аккаунт создан. Вход на сайте: имя и этот пароль. Баланс: /balance" if d else e + "\nПопробуйте снова: /register")
    elif st["step"] == "support":
        d, e = srv("/api/bot/ticket", {"tg_id": OFFSET + uid, "kind": "question", "source": "max", "body": text})
        state.pop(uid, None)
        say(uid, "Спасибо, обращение отправлено." if d else e)


def handle(upd):
    kind = upd.get("update_type")
    if kind == "bot_started":
        uid = (upd.get("user") or {}).get("user_id")
        return cmd_start(uid, "") if uid else None
    if kind != "message_created":
        return
    msg = upd.get("message") or {}
    uid = (msg.get("sender") or {}).get("user_id")
    if not uid or (msg.get("recipient") or {}).get("chat_type", "dialog") != "dialog":
        return
    body = msg.get("body") or {}
    text = (body.get("text") or "").strip()
    if text.startswith("/"):
        head, _, args = text.partition(" ")
        fn = COMMANDS.get(head[1:].split("@")[0].lower())
        if fn:
            if fn is not cmd_cancel:
                state.pop(uid, None)
            return fn(uid, args)
    if text:
        on_text(uid, text, body.get("mid"))


def run():
    STOP.clear()
    log("Бот Max запущен, сервер:", SERVER)
    wait, shown = 3, ""
    while not STOP.is_set():
        ok, msg, _ = diagnose()
        if ok:
            log(msg)
            break
        if msg != shown:
            log("Ожидание связи с Max: " + msg)
            shown = msg
        STOP.wait(wait)
        wait = min(wait * 2, 60)
    marker = None
    while not STOP.is_set():
        params = {"timeout": 25, "limit": 100, "types": "message_created,bot_started"}
        if marker is not None:
            params["marker"] = marker
        d, e = call("GET", "/updates", params, timeout=45)
        if e or not d:
            if e and e != shown:
                log("Max: " + e)
                shown = e
            STOP.wait(5)
            continue
        shown = ""
        marker = d.get("marker", marker)
        for upd in d.get("updates", []):
            try:
                handle(upd)
            except Exception as ex:  # один сбойный апдейт не должен ронять бота
                log("handler error:", repr(ex))
    log("Бот Max остановлен")


def main():
    if not TOKEN or not KEY:
        sys.exit("Задайте HIN_MAX_TOKEN и HIN_BOT_KEY")
    configure(TOKEN, KEY, SERVER)
    run()


if __name__ == "__main__":
    main()
