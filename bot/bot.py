"""Telegram-бот Хин-мира: регистрация, привязка, оплата, донат, поддержка, админ-команды.

Бот ничего не хранит сам, все данные и деньги учитывает сервер.
Нужны переменные окружения: HIN_BOT_TOKEN, HIN_BOT_KEY, HIN_SERVER,
а для приёма платежей ещё HIN_PAY_TOKEN (токен платёжного провайдера из @BotFather).
"""
import json
import os
import sys
import threading
import time

import requests

TOKEN = os.environ.get("HIN_BOT_TOKEN", "")
KEY = os.environ.get("HIN_BOT_KEY", "")
SERVER = os.environ.get("HIN_SERVER", "http://127.0.0.1:5000").rstrip("/")
PAY_TOKEN = os.environ.get("HIN_PAY_TOKEN", "")

STOP = threading.Event()
state = {}


def configure(token, key, server, pay=""):
    """Для запуска из программы-менеджера: те же настройки, что и через переменные окружения."""
    global TOKEN, KEY, SERVER, PAY_TOKEN
    TOKEN, KEY, SERVER, PAY_TOKEN = token.strip(), key.strip(), server.rstrip("/"), pay.strip()


def log(*a):
    print(*a, flush=True)  # tg_id -> {"step": ..., ...}

HELP = (
    "Команды:\n"
    "/register - создать аккаунт\n"
    "/link КОД - привязать существующий аккаунт (код из профиля на сайте)\n"
    "/balance - баланс и профиль\n"
    "/buy - пополнить монеты картой\n"
    "/stars - пополнить монеты звёздами Telegram\n"
    "/phone - подтвердить номер телефона\n"
    "/donate - поддержать проект\n"
    "/support - написать разработчику\n"
    "/cancel - отменить текущее действие"
)
ADMIN_HELP = (
    "\n\nАдминистратору:\n"
    "/stats\n/tickets\n/reply НОМЕР текст\n/grant ИМЯ КОЛИЧЕСТВО\n"
    "/ban ИМЯ\n/unban ИМЯ\n/broadcast текст"
)


# ---------------------------------------------------------------- вызовы

# ---------------------------------------------------------------- связь с Telegram

API_BASE = os.environ.get("TG_API", "https://api.telegram.org").rstrip("/")
PROXY = os.environ.get("TG_PROXY", "").strip()
SESSION = requests.Session()
_last = {"msg": "", "at": 0.0}


def set_network(proxy="", api=""):
    """Прокси (http://адрес:порт или socks5://адрес:порт) и зеркало API нужны там, где Telegram заблокирован."""
    global API_BASE, PROXY
    PROXY = (proxy or "").strip()
    API_BASE = (api or "https://api.telegram.org").strip().rstrip("/")
    SESSION.proxies = {"http": PROXY, "https": PROXY} if PROXY else {}


set_network(PROXY, API_BASE)


def api_url(method):
    return "%s/bot%s/%s" % (API_BASE, TOKEN, method)


def explain(e):
    """Понятное объяснение сетевой ошибки."""
    if isinstance(e, requests.exceptions.InvalidSchema):
        return "Для адреса socks5 нужен пакет PySocks: pip install pysocks. Либо используйте http-прокси."
    if isinstance(e, requests.exceptions.ProxyError):
        return "Прокси не отвечает или отказал. Проверьте адрес и порт прокси."
    if isinstance(e, requests.exceptions.SSLError):
        return "Ошибка защищённого соединения. Проверьте адрес зеркала или время на компьютере."
    if isinstance(e, requests.exceptions.Timeout):
        return ("Telegram не отвечает (таймаут). Если вы в России, он часто заблокирован: "
                "укажите прокси или зеркало API в настройках бота либо включите VPN.")
    if isinstance(e, requests.exceptions.ConnectionError):
        return ("Нет связи с Telegram. Проверьте интернет. Если интернет есть, Telegram, вероятно, заблокирован у провайдера: "
                "укажите прокси или зеркало API в настройках бота либо включите VPN.")
    return "Ошибка связи: %s" % e


def diagnose():
    """Проверка связи: (успех, сообщение для человека, имя бота)."""
    try:
        r = SESSION.post(api_url("getMe"), timeout=(8, 15))
    except requests.RequestException as e:
        return False, explain(e), ""
    try:
        data = r.json()
    except ValueError:
        return False, "Ответ не похож на ответ Telegram. Проверьте адрес зеркала API.", ""
    if r.status_code == 401 or data.get("error_code") == 401:
        return False, "Токен не подошёл. Скопируйте его из @BotFather заново.", ""
    if not data.get("ok"):
        return False, "Telegram ответил ошибкой: %s" % data.get("description", r.status_code), ""
    return True, "Связь с Telegram есть", data["result"].get("username", "")


def tg(method, **params):
    try:
        r = SESSION.post(api_url(method), json=params, timeout=(8, 40))
        return r.json()
    except (requests.RequestException, ValueError) as e:
        msg = explain(e) if isinstance(e, requests.RequestException) else "Некорректный ответ Telegram"
        if msg != _last["msg"] or time.time() - _last["at"] > 120:  # не засорять журнал одним и тем же
            _last["msg"], _last["at"] = msg, time.time()
            log("telegram:", msg)
        return {}


def say(chat, text, **kw):
    return tg("sendMessage", chat_id=chat, text=text, **kw)


def srv(path, payload=None):
    """Вернёт (данные, ошибка)."""
    try:
        r = requests.post(SERVER + path, json=payload or {}, headers={"X-Bot-Key": KEY}, timeout=15)
        data = r.json()
    except (requests.RequestException, ValueError):
        return None, "Сервер недоступен, попробуйте позже"
    if not r.ok:
        return None, data.get("error", "Ошибка %d" % r.status_code)
    return data, None


def rub(kop):
    return ("%.2f" % (kop / 100)).rstrip("0").rstrip(".") + " ₽"


def me_of(uid):
    d, _ = srv("/api/bot/me", {"tg_id": uid})
    return d


# ---------------------------------------------------------------- команды

def cmd_start(chat, uid, args):
    me = me_of(uid)
    if me:
        say(chat, "С возвращением, %s! Баланс: %d монет.\n\n%s" % (me["username"], me["coins"], HELP + (ADMIN_HELP if me["is_admin"] else "")))
    else:
        say(chat, "Привет! Это бот Хин-мира. Создайте аккаунт командой /register или привяжите существующий: /link КОД.\n\n" + HELP)


def cmd_register(chat, uid, args):
    if me_of(uid):
        return say(chat, "Этот Telegram уже привязан к аккаунту.")
    state[uid] = {"step": "name"}
    say(chat, "Придумайте имя: 3-20 символов, буквы, цифры и _.")


def ask_phone(chat):
    say(chat, "Чтобы оплачивать звёздами, подтвердите номер телефона. Нажмите кнопку ниже: номер уйдёт только в Хин-мир и хранится в зашифрованном виде.",
        reply_markup={"keyboard": [[{"text": "Отправить мой номер", "request_contact": True}]], "resize_keyboard": True, "one_time_keyboard": True})


def cmd_link(chat, uid, args):
    if not args:
        return say(chat, "Получите код в профиле на сайте и отправьте: /link КОД")
    d, e = srv("/api/bot/link", {"tg_id": uid, "code": args.strip()})
    if not d:
        return say(chat, e)
    say(chat, "Готово, аккаунт привязан.")
    ask_phone(chat)


def cmd_phone(chat, uid, args):
    if not me_of(uid):
        return say(chat, "Сначала /register или /link КОД")
    ask_phone(chat)


def on_contact(chat, uid, contact):
    # принимаем только собственный контакт отправителя, чужой номер не подойдёт
    if contact.get("user_id") != uid:
        return say(chat, "Нужен именно ваш номер: нажмите кнопку «Отправить мой номер».")
    d, e = srv("/api/bot/phone", {"tg_id": uid, "phone": contact.get("phone_number")})
    say(chat, "Номер подтверждён: %s. Теперь доступна оплата звёздами: /stars" % d["mask"] if d else e,
        reply_markup={"remove_keyboard": True})


def cmd_stars(chat, uid, args):
    me = me_of(uid)
    if not me:
        return say(chat, "Сначала /register или /link КОД")
    if not me["is_admin"] and not me.get("phone"):
        return ask_phone(chat)
    d, e = srv("/api/bot/packs")
    if not d:
        return say(chat, e)
    free = me["is_admin"]
    kb = [[{"text": "%s - %s" % (p["title"], "бесплатно (админ)" if free else "%d звёзд" % p["stars"]), "callback_data": "stars:" + p["id"]}] for p in d["stars"]]
    say(chat, "Выберите пакет монет:", reply_markup={"inline_keyboard": kb})


def cmd_balance(chat, uid, args):
    me = me_of(uid)
    if not me:
        return say(chat, "Сначала /register или /link КОД")
    p = ("[%s] " % me["prefix"]["title"]) if me["prefix"] else ""
    say(chat, "%s%s\nМонеты: %d%s" % (p, me["username"], me["coins"], "\nСтатус: покровитель" if me["donor"] else ""))


def cmd_buy(chat, uid, args):
    if not me_of(uid):
        return say(chat, "Сначала /register или /link КОД")
    d, e = srv("/api/bot/packs")
    if not d:
        return say(chat, e)
    kb = [[{"text": "%s - %s" % (p["title"], rub(p["price"])), "callback_data": "buy:" + p["id"]}] for p in d["packs"]]
    say(chat, "Выберите пакет монет:", reply_markup={"inline_keyboard": kb})


def cmd_donate(chat, uid, args):
    if not me_of(uid):
        return say(chat, "Сначала /register или /link КОД")
    d, e = srv("/api/bot/packs")
    if not d:
        return say(chat, e)
    kb = [[{"text": rub(a), "callback_data": "donate:%d" % a}] for a in d["donate"]]
    say(chat, "Спасибо, что поддерживаете проект! За донат вы получите монеты, значок «Покровитель».",
        reply_markup={"inline_keyboard": kb})


def cmd_support(chat, uid, args):
    if not me_of(uid):
        return say(chat, "Сначала /register или /link КОД")
    state[uid] = {"step": "support"}
    say(chat, "Опишите вопрос или ошибку одним сообщением. Ответ разработчика появится на сайте и в приложении в разделе «Поддержка».")


def cmd_cancel(chat, uid, args):
    state.pop(uid, None)
    say(chat, "Отменено.")


def admin(chat, uid, action, **kw):
    d, e = srv("/api/bot/admin", dict(kw, tg_id=uid, action=action))
    if not d:
        say(chat, e)
    return d


def cmd_stats(chat, uid, args):
    d = admin(chat, uid, "stats")
    if d:
        say(chat, "Пользователей: %(users)d (за сутки +%(new_today)d)\nСообщений: %(messages)d\nФото на проверке: %(photos_pending)d\n"
                  "Открытых обращений: %(tickets_open)d\nОплаты: %(revenue_rub)d ₽" % d)


def cmd_tickets(chat, uid, args):
    d = admin(chat, uid, "tickets")
    if d:
        say(chat, "\n".join("#%d %s (%s): %s" % (t["id"], t["username"], t["kind"], t["subject"]) for t in d["tickets"]) or "Открытых обращений нет.")


def cmd_reply(chat, uid, args):
    parts = args.split(None, 1)
    if len(parts) < 2 or not parts[0].isdigit():
        return say(chat, "Формат: /reply НОМЕР текст")
    if admin(chat, uid, "reply", id=int(parts[0]), text=parts[1]):
        say(chat, "Ответ отправлен.")


def cmd_grant(chat, uid, args):
    parts = args.split()
    try:
        name, amount = parts[0], int(parts[1])
    except (IndexError, ValueError):
        return say(chat, "Формат: /grant ИМЯ КОЛИЧЕСТВО")
    if admin(chat, uid, "grant", username=name, amount=amount):
        say(chat, "Баланс изменён.")


def cmd_ban(chat, uid, args):
    if args.strip() and admin(chat, uid, "ban", username=args.strip()):
        say(chat, "Заблокирован.")


def cmd_unban(chat, uid, args):
    if args.strip() and admin(chat, uid, "unban", username=args.strip()):
        say(chat, "Разблокирован.")


def cmd_broadcast(chat, uid, args):
    if not args.strip():
        return say(chat, "Формат: /broadcast текст")
    d = admin(chat, uid, "broadcast_ids")
    if not d:
        return
    sent = 0
    for i in d["ids"]:
        if tg("sendMessage", chat_id=i, text=args).get("ok"):
            sent += 1
        time.sleep(0.05)  # лимиты Telegram
    say(chat, "Доставлено: %d из %d" % (sent, len(d["ids"])))


COMMANDS = {
    "start": cmd_start, "help": cmd_start, "register": cmd_register, "link": cmd_link, "balance": cmd_balance,
    "buy": cmd_buy, "stars": cmd_stars, "phone": cmd_phone, "donate": cmd_donate, "support": cmd_support, "cancel": cmd_cancel,
    "stats": cmd_stats, "tickets": cmd_tickets, "reply": cmd_reply, "grant": cmd_grant,
    "ban": cmd_ban, "unban": cmd_unban, "broadcast": cmd_broadcast,
}


# ---------------------------------------------------------------- диалоги

def on_text(chat, uid, msg):
    st = state.get(uid)
    text = msg.get("text", "").strip()
    if not st:
        return say(chat, "Не понял. Список команд: /help")
    if st["step"] == "name":
        st.update(step="pw", name=text)
        say(chat, "Теперь пароль (от 8 символов). Я удалю ваше сообщение с паролем из чата.")
    elif st["step"] == "pw":
        tg("deleteMessage", chat_id=chat, message_id=msg["message_id"])
        d, e = srv("/api/bot/register", {"tg_id": uid, "username": st["name"], "password": text})
        state.pop(uid, None)
        say(chat, "Аккаунт создан! Войдите с этим именем и паролем на сайте или в приложении. Начислено 20 монет." if d
            else "%s\nПопробуйте снова: /register" % e)
    elif st["step"] == "support":
        state.pop(uid, None)
        d, e = srv("/api/bot/ticket", {"tg_id": uid, "kind": "question", "body": text})
        say(chat, "Обращение #%d создано. Ответ будет в разделе «Поддержка» на сайте и в приложении." % d["id"] if d else e)


def send_stars(chat, uid, pack_id):
    me = me_of(uid)
    d, e = srv("/api/bot/packs")
    pack = next((p for p in (d or {}).get("stars", []) if p["id"] == pack_id), None)
    if not me or not pack:
        return say(chat, "Пакет не найден.")
    if me["is_admin"]:  # у администратора оплаты звёздами нет
        r, e = srv("/api/bot/free_pack", {"tg_id": uid, "pack_id": pack_id})
        return say(chat, "Начислено монет: %d (для администратора бесплатно)." % r["coins"] if r else e)
    if not me.get("phone"):
        return ask_phone(chat)
    tg("sendInvoice", chat_id=chat, title=pack["title"], description="Игровая валюта Хин-мира", payload="stars:" + pack["id"],
       provider_token="", currency="XTR", prices=[{"label": pack["title"], "amount": pack["stars"]}])


def send_invoice(chat, uid, kind, value):
    if not PAY_TOKEN:
        return say(chat, "Приём платежей ещё не настроен администратором.")
    d, e = srv("/api/bot/packs")
    if not d:
        return say(chat, e)
    if kind == "buy":
        pack = next((p for p in d["packs"] if p["id"] == value), None)
        if not pack:
            return say(chat, "Пакет не найден.")
        title, desc, amount, payload = pack["title"], "Игровая валюта Хин-мира", pack["price"], "coins:" + pack["id"]
    else:
        amount = int(value)
        if amount not in d["donate"]:
            return say(chat, "Такой суммы нет.")
        title, desc, payload = "Донат", "Поддержка проекта Хин-мир", "donate:%d" % amount
    tg("sendInvoice", chat_id=chat, title=title, description=desc, payload=payload, provider_token=PAY_TOKEN,
       currency="RUB", prices=[{"label": title, "amount": amount}])


def on_callback(cb):
    uid, chat = cb["from"]["id"], cb["message"]["chat"]["id"]
    tg("answerCallbackQuery", callback_query_id=cb["id"])
    kind, _, value = cb.get("data", "").partition(":")
    if kind in ("buy", "donate"):
        send_invoice(chat, uid, kind, value)
    elif kind == "stars":
        send_stars(chat, uid, value)


def on_precheckout(q):
    # сумму и пакет проверит сервер при зачислении; здесь только отсекаем чужие платежи
    kind, _, value = q.get("invoice_payload", "").partition(":")
    me = me_of(q["from"]["id"])
    ok = kind in ("coins", "donate", "stars") and me is not None and (kind != "stars" or bool(me.get("phone")))
    tg("answerPreCheckoutQuery", pre_checkout_query_id=q["id"], ok=ok,
       **({} if ok else {"error_message": "Сначала зарегистрируйтесь: /register"}))


def on_payment(chat, uid, pay):
    kind, _, value = pay["invoice_payload"].partition(":")
    body = {"tg_id": uid, "charge_id": pay["telegram_payment_charge_id"], "amount": pay["total_amount"],
            "kind": kind, "pack_id": value if kind in ("coins", "stars") else None}
    d, e = srv("/api/bot/credit", body)
    if d:
        say(chat, "Оплата получена, спасибо! Начислено монет: %d." % d.get("coins", 0) if not d.get("duplicate")
            else "Этот платёж уже был зачислен.")
    else:
        # деньги списаны, а зачислить не вышло: сохраняем, чтобы разобраться вручную
        print("CREDIT FAILED", json.dumps(body), e, file=sys.stderr, flush=True)
        say(chat, "Платёж получен, но монеты не зачислились: %s. Напишите в /support и укажите время оплаты." % e)


def handle(upd):
    if "callback_query" in upd:
        return on_callback(upd["callback_query"])
    if "pre_checkout_query" in upd:
        return on_precheckout(upd["pre_checkout_query"])
    msg = upd.get("message")
    if not msg or "from" not in msg:
        return
    chat, uid = msg["chat"]["id"], msg["from"]["id"]
    if msg["chat"]["type"] != "private":
        return
    if "successful_payment" in msg:
        return on_payment(chat, uid, msg["successful_payment"])
    if msg.get("contact"):
        return on_contact(chat, uid, msg["contact"])
    text = msg.get("text", "")
    if text.startswith("/"):
        head, _, args = text.partition(" ")
        fn = COMMANDS.get(head[1:].split("@")[0].lower())
        if fn:
            state.pop(uid, None) if fn is not cmd_cancel else None
            return fn(chat, uid, args)
    on_text(chat, uid, msg)


def run():
    """Основной цикл. Останавливается вызовом STOP.set(). Домен не нужен: бот сам обращается к Telegram."""
    STOP.clear()
    log("Бот запущен, сервер:", SERVER)
    wait, shown = 3, ""
    while not STOP.is_set():
        ok, msg, _ = diagnose()
        if ok:
            log(msg)
            break
        if msg != shown:
            log("Ожидание связи с Telegram: " + msg)
            shown = msg
        STOP.wait(wait)
        wait = min(wait * 2, 60)
    offset = 0
    while not STOP.is_set():
        res = tg("getUpdates", offset=offset, timeout=10,
                 allowed_updates=["message", "callback_query", "pre_checkout_query"])
        for upd in res.get("result", []):
            offset = upd["update_id"] + 1
            try:
                handle(upd)
            except Exception as e:  # один сбойный апдейт не должен ронять бота
                log("handler error:", repr(e))
        if not res:
            STOP.wait(3)
    log("Бот остановлен")


def main():
    if not TOKEN or not KEY:
        sys.exit("Задайте HIN_BOT_TOKEN и HIN_BOT_KEY")
    run()


if __name__ == "__main__":
    main()
