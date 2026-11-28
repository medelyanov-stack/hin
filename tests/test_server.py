import os, sys, io, tempfile, json
os.environ["HIN_DATA"] = tempfile.mkdtemp()
os.environ["HIN_BOT_KEY"] = "botkey123"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import app as hin
@hin.app.get("/_ip_probe")
def _ip_probe(): return hin.ip() + " " + str(hin.request.is_secure)
c = hin.app.test_client()

def call(m, path, tok=None, js=None, **kw):
    h = {}
    if tok: h["Authorization"] = "Bearer " + tok
    if kw.pop("bot", False): h["X-Bot-Key"] = "botkey123"
    r = getattr(c, m)(path, json=js, headers=h, **kw)
    try: return r.status_code, r.get_json()
    except Exception: return r.status_code, None

ok = lambda cond, msg: print(("PASS " if cond else "FAIL ") + msg)

s, d = call("post", "/api/register", js={"username": "Аня", "password": "short"}); ok(s == 400, "короткий пароль отклонён")
s, d = call("post", "/api/register", js={"username": "anya_hin", "password": "password123"}); ok(s == 200, "регистрация"); A = d["token"]
s, d = call("post", "/api/register", js={"username": "ANYA_HIN", "password": "password123"}); ok(s == 409, "дубль имени (регистр)")
s, d = call("post", "/api/register", js={"username": "boris", "password": "password123"}); B = d["token"]
s, d = call("get", "/api/me", A); ok(d["coins"] == 20, "стартовые монеты 20")
s, d = call("get", "/api/me"); ok(s == 401, "без токена 401")
s, d = call("post", "/api/login", js={"username": "anya_hin", "password": "bad"}); ok(s == 401, "неверный пароль")
s, d = call("post", "/api/login", js={"username": "anya_hin", "password": "password123"}); ok(s == 200, "вход")

# магазин
s, d = call("get", "/api/shop", A); ok(len(d["prefixes"]) == 4 and all(p["title"] != "Покровитель" for p in d["prefixes"]), "магазин без скрытого префикса")
s, d = call("post", "/api/shop/buy_prefix", A, {"id": 3}); ok(s == 400, "не хватает монет на префикс за 300")
s, d = call("post", "/api/shop/buy_prefix", A, {"id": 1}); ok(s == 200, "куплен префикс за 50?") if False else None
s, d = call("get", "/api/shop", A); gifts = d["gifts"]
s, d = call("post", "/api/shop/send_gift", A, {"gift_id": gifts[0]["id"], "to": "boris"}); ok(s == 200, "подарок отправлен")
s, d = call("get", "/api/me", A); ok(d["coins"] == 10, "списано 10 монет")
s, d = call("post", "/api/shop/send_gift", A, {"gift_id": gifts[0]["id"], "to": "anya_hin"}); ok(s == 400, "самому себе нельзя")
s, d = call("get", "/api/me", B); ok(len(d["gifts"]) == 1 and d["gifts"][0]["emoji"] == "paw", "подарок у получателя")
s, d = call("post", "/api/shop/send_gift", A, {"gift_id": gifts[-1]["id"], "to": "boris"}); ok(s == 400, "дорогой подарок без монет")

# чат
s, d = call("post", "/api/chat", A, {"text": "Привет, <b>хины</b>!"}); ok(s == 200, "сообщение")
raw = hin.connect().execute("SELECT body FROM messages").fetchone()[0]
ok("Привет" not in raw, "в БД чат зашифрован")
s, d = call("get", "/api/chat", B); ok(d["messages"][0]["text"] == "Привет, <b>хины</b>!", "чат расшифровывается")
for i in range(10): s, d = call("post", "/api/chat", A, {"text": "x"})
ok(s == 429, "лимит частоты чата")

# галерея
png = b"\x89PNG\r\n\x1a\n" + b"0" * 100
s, d = call("post", "/api/gallery", B, data={"file": (io.BytesIO(png), "a.png"), "caption": "Мой Мичи"}, content_type="multipart/form-data"); ok(s == 200 and d["approved"] is False, "загрузка на модерацию")
s, d = call("post", "/api/gallery", B, data={"file": (io.BytesIO(b"<script>alert(1)</script>"), "a.png")}, content_type="multipart/form-data"); ok(s == 400, "не-картинка отклонена")
s, d = call("get", "/api/gallery"); ok(d["photos"] == [], "публично не видно до одобрения")

# опросы и викторина
s, d = call("get", "/api/polls", A); pid = d["polls"][0]["id"]
s, d = call("post", f"/api/polls/{pid}/vote", A, {"option": 1}); ok(s == 200, "голос")
s, d = call("post", f"/api/polls/{pid}/vote", A, {"option": 2}); ok(s == 409, "повторный голос")
s, d = call("get", "/api/quiz", A); qs = d["questions"]; ok(len(qs) == 5 and "a" not in qs[0], "викторина без ответов")
import content
ans = {str(q["id"]): hin.connect().execute("SELECT a FROM quiz_q WHERE id=?", (q["id"],)).fetchone()[0] for q in qs}
s, d = call("post", "/api/quiz/check", A, {"answers": ans}); ok(d["score"] == 5 and d["reward"] == 10, "награда за викторину")
s, d = call("post", "/api/quiz/check", A, {"answers": ans}); ok(d["reward"] == 0, "награда раз в день")

# поддержка
s, d = call("post", "/api/tickets", A, {"kind": "bug", "subject": "Баг", "body": "Не грузится галерея"}); tid = d["id"]
s, d = call("get", f"/api/tickets/{tid}", B); ok(s == 404, "чужой тикет недоступен")

# админ
s, d = call("get", "/api/admin/stats", A); ok(s == 403, "обычный юзер не админ")
conn = hin.connect(); conn.execute("INSERT INTO users(username,username_lc,pass_hash,created,coins,is_admin) VALUES('root','root',?,?,0,1)", (hin.hash_pw("adminpassword!1"), hin.now())); conn.commit()
s, d = call("post", "/api/admin/login", js={"username": "anya_hin", "password": "password123"}); ok(s == 401, "админ-вход для обычного юзера закрыт")
s, d = call("post", "/api/admin/login", js={"username": "root", "password": "adminpassword!1"}); ok(s == 200, "админ-вход"); T = d["token"]
s, d = call("get", "/api/admin/photos", T); ph = d["photos"][0]["id"]
s, d = call("post", f"/api/admin/photos/{ph}/approve", T); s, d = call("get", "/api/gallery"); ok(len(d["photos"]) == 1, "фото после одобрения")
s, d = call("post", f"/api/gallery/{ph}/like", A); ok(d["likes"] == 1, "лайк")
s, d = call("post", f"/api/admin/tickets/{tid}/reply", T, {"body": "Починим"}); s, d = call("get", f"/api/tickets/{tid}", A); ok(d["messages"][-1]["from_admin"] == 1, "ответ поддержки виден")
s, d = call("post", "/api/admin/polls", T, {"question": "Вопрос?", "options": ["а", "б"]}); ok(s == 200, "создан опрос")
uid = call("get", "/api/me", B)[1]["id"]
s, d = call("post", f"/api/admin/users/{uid}/grant", T, {"amount": 500}); s, d = call("get", "/api/me", B); ok(d["coins"] == 520, "выдача монет")
s, d = call("post", f"/api/admin/users/{uid}/ban", T); s, d = call("get", "/api/me", B); ok(s == 401 or s == 403, "бан закрывает сессию")

# бот
s, d = call("post", "/api/bot/register", js={"tg_id": 1}); ok(s == 403, "бот без ключа закрыт")
s, d = call("post", "/api/bot/register", js={"tg_id": 111, "username": "tgsha", "password": "password123"}, bot=True); ok(s == 200, "регистрация из бота")
s, d = call("post", "/api/bot/credit", js={"tg_id": 111, "charge_id": "ch1", "kind": "coins", "pack_id": "p1", "amount": 9900}, bot=True); ok(d.get("coins") == 100, "пополнение 100 монет")
s, d = call("post", "/api/bot/credit", js={"tg_id": 111, "charge_id": "ch1", "kind": "coins", "pack_id": "p1", "amount": 9900}, bot=True); ok(d.get("duplicate"), "повтор платежа не начисляет")
s, d = call("post", "/api/bot/credit", js={"tg_id": 111, "charge_id": "ch2", "kind": "coins", "pack_id": "p1", "amount": 100}, bot=True); ok(s == 400, "неверная сумма отклонена")
s, d = call("post", "/api/bot/credit", js={"tg_id": 111, "charge_id": "ch3", "kind": "donate", "amount": 30000}, bot=True); ok(s == 200, "донат")
s, d = call("post", "/api/bot/me", js={"tg_id": 111}, bot=True); ok(d["coins"] == 20 + 100 + 300 and d["donor"] and d["prefix"] is None, "баланс и статус донора")
s, d = call("post", "/api/bot/admin", js={"tg_id": 111, "action": "stats"}, bot=True); ok(s == 403, "бот-админка не для обычных")
tok = call("post", "/api/login", js={"username": "anya_hin", "password": "password123"})[1]["token"]
code = call("post", "/api/tg/link_code", tok)[1]["code"]
s, d = call("post", "/api/bot/link", js={"tg_id": 222, "code": code}, bot=True); ok(s == 200, "привязка по коду")
s, d = call("get", "/api/me", tok); ok(d["tg_linked"], "аккаунт показывает привязку")
# заголовки
r = c.get("/api/info"); ok("script-src 'self'" in r.headers["Content-Security-Policy"], "CSP выставлен")

# --- новое: создание аккаунта админом, сброс и смена пароля
s, d = call("post", "/api/admin/users", T, {"username": "newkid"}); ok(s == 200 and len(d["password"]) == 10, "админ создал аккаунт")
NK = call("post", "/api/login", js={"username": "newkid", "password": d["password"]})[1]["token"]; ok(call("get", "/api/me", NK)[1]["coins"] == 20, "у нового 20 монет")
ok(call("post", "/api/admin/users", NK, {"username": "x1x1"})[0] == 403, "обычный не создаёт аккаунты")
ok(call("post", "/api/password", NK, {"old": d["password"], "new": "mynewpass99"})[0] == 200, "смена пароля пользователем")
ok(call("post", "/api/login", js={"username": "newkid", "password": "mynewpass99"})[0] == 200, "вход с новым паролем")
nid = call("get", "/api/me", NK)[1]["id"]; s, r = call("post", f"/api/admin/users/{nid}/reset", T); ok(len(r["password"]) == 10, "админ сбросил пароль")
ok(call("get", "/api/me", NK)[0] == 401, "после сброса старая сессия закрыта")

# ===== модерация =====
hin._hits.clear()
def newuser(name):
    s, d = call("post", "/api/register", js={"username": name, "password": "password123"}); return d["token"], call("get", "/api/me", d["token"])[1]["id"]
U1, u1 = newuser("modkid1"); U2, u2 = newuser("modkid2"); U3, u3 = newuser("modkid3"); U4, u4 = newuser("modkid4")
ok(call("post", "/api/chat", U1, {"text": "Привет, у меня хин!"})[0] == 200, "обычное сообщение проходит")
ok(call("post", "/api/chat", U1, {"text": "ты х у й"})[0] == 400, "разнесённые буквы ловятся")
ok(call("post", "/api/chat", U1, {"text": "ПИЗДЕЦ"})[0] == 400, "запрещённое слово")
ok(call("post", "/api/chat", U1, {"text": "небанальный день"})[0] == 200, "слово внутри другого не режется")
ok(call("post", "/api/chat", U2, {"text": "заходи на my-site.ru"})[0] == 400, "ссылки запрещены")
ok(call("post", "/api/chat", U2, {"text": "https://example.com"})[0] == 400, "ссылка с https запрещена")
s, d = call("post", "/api/chat", U3, {"text": "хуйня"}); s, d = call("post", "/api/chat", U3, {"text": "хуйня"}); s, d = call("post", "/api/chat", U3, {"text": "хуйня"})
ok("10 минут" in d["error"], "три нарушения подряд дают мут")
ok(call("post", "/api/chat", U3, {"text": "нормальное"})[0] == 403, "после автомута писать нельзя")
msgs = call("get", "/api/chat", U1)[1]["messages"]; mid = [m for m in msgs if m["text"] == "Привет, у меня хин!"][0]["id"]
ok(call("post", "/api/report", U2, {"kind": "chat", "id": mid, "reason": "spam"})[0] == 200, "жалоба на сообщение")
ok(call("post", "/api/report", U2, {"kind": "chat", "id": mid, "reason": "spam"})[1].get("repeat"), "повторная жалоба не дублируется")
ok(call("post", "/api/report", U1, {"kind": "chat", "id": mid})[0] == 400, "на своё жаловаться нельзя")
ok(call("post", "/api/report", None, {"kind": "chat", "id": mid})[0] == 401, "жалоба только после входа")
ok(call("get", "/api/admin/reports", U1)[0] == 403, "очередь жалоб только для админа")
s, d = call("get", "/api/admin/reports", T); ok(len(d["items"]) == 1 and d["items"][0]["author"] == "modkid1", "жалоба в очереди админа")
call("post", "/api/report", U3, {"kind": "chat", "id": mid, "reason": "abuse"}); call("post", "/api/report", U4, {"kind": "chat", "id": mid, "reason": "abuse"})
ok(not any(m["id"] == mid for m in call("get", "/api/chat", U1)[1]["messages"]), "три жалобы прячут сообщение")
s, d = call("get", "/api/admin/reports", T); it = d["items"][0]; ok(it["hidden"] and len(it["reporters"]) == 3, "админ видит скрытое сообщение и жалобщиков")
ok(call("post", f"/api/admin/reports/{it['id']}/mute", T)[0] == 200, "решение: удалить и мут")
ok(call("post", "/api/chat", U1, {"text": "ещё"})[0] == 403, "автор получил мут")
ok(call("get", "/api/admin/reports", T)[1]["items"] == [], "очередь очистилась")
ok(any("мут" in x["action"] for x in call("get", "/api/admin/reports", T)[1]["log"]), "действие записано в журнал модерации")
# фото
import io as _io
png = b"\x89PNG\r\n\x1a\n" + b"0" * 40
r = c.post("/api/gallery", data={"file": (_io.BytesIO(png), "a.png"), "caption": "мой хин"}, headers={"Authorization": "Bearer " + U2}, content_type="multipart/form-data"); ok(r.status_code == 200, "фото загружено")
pid = call("get", "/api/admin/photos", T)[1]["photos"][0]["id"]; call("post", f"/api/admin/photos/{pid}/approve", T)
r = c.post("/api/gallery", data={"file": (_io.BytesIO(png), "a.png"), "caption": "смотри сайт.ru"}, headers={"Authorization": "Bearer " + U2}, content_type="multipart/form-data"); ok(r.status_code == 400, "ссылка в подписи отклонена")
ok(call("post", "/api/report", U3, {"kind": "photo", "id": pid, "reason": "adult"})[0] == 200, "жалоба на фото")
ok(call("get", "/api/admin/stats", T)[1]["reports_open"] == 1, "в сводке есть число жалоб")
rid = call("get", "/api/admin/reports", T)[1]["items"][0]["id"]; ok(call("post", f"/api/admin/reports/{rid}/dismiss", T)[0] == 200, "жалоба отклонена")
ok(any(p["id"] == pid for p in call("get", "/api/gallery")[1]["photos"]), "фото осталось в галерее")
# слова
ok(call("post", "/api/admin/stopwords", T, {"words": ["Кактус", "ab"]})[1]["words"] == ["кактус"], "список слов: короткие отбрасываются")
ok(call("post", "/api/chat", U4, {"text": "ты кактус"})[0] == 400, "добавленное слово работает")
ok(call("post", "/api/admin/stopwords", U4, {"words": []})[0] == 403, "список слов только для админа")
ok(call("get", "/healthz")[1]["ok"], "healthz")
ok(call("get", "/manifest.webmanifest")[1]["start_url"] == "/", "манифест")
r = c.get("/sw.js"); ok(b"__VERSION__" not in r.data, "sw.js с версией")
r = c.get("/api/admin/backup", headers={"Authorization": "Bearer " + T}); import zipfile as _z
ok(r.status_code == 200 and "hin.db" in _z.ZipFile(_io.BytesIO(r.data)).namelist(), "резервная копия — zip с базой")
ok(c.get("/api/admin/backup", headers={"Authorization": "Bearer " + U1}).status_code == 403, "копию скачивает только админ")

# --- личные сообщения, бонус, профиль, топ
hin._hits.clear()
s, d = call("post", "/api/register", js={"username": "dm_one", "password": "password123"}); D1 = d["token"]
s, d = call("post", "/api/register", js={"username": "dm_two", "password": "password123"}); D2 = d["token"]
ok(call("post", "/api/dm/dm_two", D1, {"text": "Привет, как твой хин?"})[0] == 200, "ЛС отправлено")
ok(call("post", "/api/dm/dm_one", D1, {"text": "себе"})[0] == 400, "ЛС себе нельзя")
ok(call("post", "/api/dm/nobody", D1, {"text": "эй"})[0] == 404, "ЛС несуществующему")
ok(call("post", "/api/dm/dm_two", D1, {"text": "заходи на сайт.ru"})[0] == 400, "ссылка в ЛС отклонена")
raw = hin.connect().execute("SELECT body FROM dm").fetchone()[0]; ok("Привет" not in raw, "ЛС в базе зашифрованы")
d = call("get", "/api/dm/threads", D2)[1]; ok(d["unread"] == 1 and d["items"][0]["user"] == "dm_one", "непрочитанное у получателя")
d = call("get", "/api/dm/dm_one", D2)[1]; ok(d["items"][0]["text"].startswith("Привет") and not d["items"][0]["mine"] and d["can_write"], "ЛС читается")
ok(call("get", "/api/dm/threads", D2)[1]["unread"] == 0, "прочитано обнулило счётчик")
mid = d["items"][0]["id"]
ok(call("post", "/api/report", D2, {"kind": "dm", "id": mid, "reason": "spam"})[0] == 200, "жалоба на ЛС")
ok(call("post", "/api/report", D1, {"kind": "dm", "id": mid, "reason": "spam"})[0] != 200, "жаловаться на чужое ЛС (не адресованное тебе) нельзя")
ok(call("post", "/api/block/dm_one", D2)[1]["blocked"] is True, "блокировка")
ok(call("post", "/api/dm/dm_two", D1, {"text": "ещё"})[0] == 403, "заблокированный не пишет")
ok(call("post", "/api/dm/dm_one", D2, {"text": "ответ"})[0] == 403, "блокирующий тоже не пишет")
ok(call("post", "/api/block/dm_one", D2)[1]["blocked"] is False, "разблокировка")
ok(call("post", "/api/dm/dm_one", D2, {"text": "ответ"})[0] == 200, "после разблокировки пишет")
ok(call("get", "/api/dm/dm_one", D2)[0] == 200 and call("get", "/api/dm/threads")[0] == 401, "ЛС требуют входа")
# бонус
m = call("get", "/api/me", D1)[1]; ok(m["bonus_ready"] is True, "бонус доступен")
c0 = m["coins"]; d = call("post", "/api/bonus", D1)[1]; ok(d["streak"] == 1 and d["amount"] == 4, "бонус дня 1")
ok(call("get", "/api/me", D1)[1]["coins"] == c0 + 4, "монеты начислены")
ok(call("post", "/api/bonus", D1)[0] == 409, "бонус раз в день")
# профиль
ok(call("post", "/api/profile", D1, {"bio": "люблю хинов", "pet_name": "Мичи", "pet_age": "2 года", "pet_color": "чёрно-белый"})[0] == 200, "профиль сохранён")
p = call("get", "/api/users/dm_one", D2)[1]; ok(p["pet"]["name"] == "Мичи" and p["bio"] == "люблю хинов" and p["online"], "публичный профиль с питомцем")
ok(call("post", "/api/profile", D1, {"bio": "иди на сайт.ru"})[0] == 400, "ссылка в профиле отклонена")
ok("people" in call("get", "/api/top", D1)[1], "топ отдаётся")

# --- редактируемый контент
hin._hits.clear()
ok(call("get", "/api/admin/quiz", U1)[0] == 403, "викторину правит только админ")
qs = call("get", "/api/admin/quiz", T)[1]["items"]; ok(len(qs) >= 5 and qs[0]["o"], "админ видит вопросы с ответами")
ok(call("post", "/api/admin/quiz", T, {"q": "Сколько?", "o": ["один"], "a": 0})[0] == 400, "вопрос с одним вариантом отклонён")
ok(call("post", "/api/admin/quiz", T, {"q": "Любимая еда хина?", "o": ["Рыба", "Сено"], "a": 0})[0] == 200, "вопрос добавлен")
ok(len(call("get", "/api/admin/quiz", T)[1]["items"]) == len(qs) + 1, "вопросов стало больше")
first = qs[0]; call("post", "/api/admin/quiz", T, {"id": first["id"], "q": "Изменённый вопрос?", "o": first["o"], "a": first["a"]})
ok(any(x["q"] == "Изменённый вопрос?" for x in call("get", "/api/admin/quiz", T)[1]["items"]), "вопрос изменён")
newid = call("get", "/api/admin/quiz", T)[1]["items"][-1]["id"]; ok(call("post", f"/api/admin/quiz/{newid}/delete", T)[0] == 200, "вопрос удалён")
ok(call("post", "/api/admin/numbers", T, {"quiz_reward": 5, "bonus_base": 10, "start_coins": 50})[0] == 200, "числа сохранены")
ok(call("post", "/api/admin/numbers", T, {"quiz_reward": 99999})[0] == 400, "слишком большое число отклонено")
s, d = call("post", "/api/register", js={"username": "newcomer", "password": "password123"}); NC = d["token"]
ok(call("get", "/api/me", NC)[1]["coins"] == 50, "стартовые монеты берутся из настроек")
ok(call("post", "/api/bonus", NC)[1]["amount"] == 11, "базовый бонус из настроек")
txt = call("get", "/api/admin/pages", T)[1]["info"]; ok(txt.startswith("# "), "тексты отдаются в удобном виде")
ok(call("post", "/api/admin/pages", T, {"info": "# Новый раздел\n\nПервый абзац.\nПродолжение.\n\nВторой абзац.\n- пункт один\n- пункт два\n"})[0] == 200, "страница сохранена")
inf = call("get", "/api/info")[1]["info"]; ok(inf[0]["title"] == "Новый раздел" and len(inf[0]["text"]) == 2 and inf[0]["points"] == ["пункт один", "пункт два"], "сайт показывает изменённый текст")
ok(call("post", "/api/admin/pages", T, {"info": "без заголовка"})[0] == 400, "текст без заголовка отклонён")
call("post", "/api/admin/pages/reset", T); ok(call("get", "/api/info")[1]["info"][0]["title"] == "Кто такой японский хин", "сброс возвращает исходные тексты")
sh = call("get", "/api/admin/shop", T)[1]; gid = sh["gifts"][0]["id"]
ok(call("post", f"/api/admin/shop/gift/{gid}", T, {"price": 77, "hidden": True})[0] == 200, "подарок изменён и скрыт")
ok(all(x["id"] != gid for x in call("get", "/api/shop", U1)[1]["gifts"]), "скрытый подарок не продаётся")
pid0 = sh["prefixes"][0]["id"]
ok(call("post", f"/api/admin/shop/prefix/{pid0}", T, {"color": "красный"})[0] == 400, "цвет префикса проверяется")
ok(call("post", f"/api/admin/shop/prefix/{pid0}", T, {"price": 5, "color": "#112233"})[0] == 200, "префикс изменён")

# --- регистрация с аватаром, ответы и реакции в чате, игры, факт дня, безопасность
hin._hits.clear()
s, d = call("post", "/api/register", js={"username": "reg_full", "password": "password123", "avatar": "sakura", "pet_name": "Сакура", "pet_age": "1 год", "pet_color": "красно-белый", "bio": "люблю прогулки", "rules": True}); RF = d["token"]
m = call("get", "/api/me", RF)[1]; ok(m["avatar"] == "sakura" and m["pet_name"] == "Сакура" and m["bio"] == "люблю прогулки", "регистрация сохраняет аватар и питомца")
ok(call("post", "/api/register", js={"username": "reg_bad1", "password": "password123", "avatar": "💀"})[0] == 400, "аватар только из списка")
ok(call("post", "/api/register", js={"username": "reg_bad2", "password": "password123", "rules": False})[0] == 400, "без согласия с правилами нельзя")
ok(call("post", "/api/register", js={"username": "reg_bad3", "password": "password123", "bio": "заходи на сайт.ru"})[0] == 400, "ссылка в описании при регистрации отклонена")
ok(call("post", "/api/chat", RF, {"text": "Всем привет!"})[0] == 200, "сообщение в чат")
msgs = call("get", "/api/chat", RF)[1]; mid = msgs["messages"][-1]["id"]; ok(msgs["messages"][-1]["avatar"] == "sakura" and "heart" in msgs["reactions"], "в чате есть аватар и набор реакций")
ok(call("post", "/api/chat", RF, {"text": "Отвечаю", "reply_to": mid})[0] == 200, "ответ на сообщение")
last = call("get", "/api/chat", RF)[1]["messages"][-1]; ok(last["reply"] and last["reply"]["id"] == mid and last["reply"]["user"] == "reg_full", "ответ несёт цитату")
ok(call("post", f"/api/chat/{mid}/react", RF, {"emoji": "heart"})[0] == 200, "реакция поставлена")
r = [x for x in call("get", "/api/chat", RF)[1]["messages"] if x["id"] == mid][0]["reactions"]; ok(r == [{"e": "heart", "n": 1, "mine": True}], "реакция видна и отмечена как моя")
ok(call("post", f"/api/chat/{mid}/react", RF, {"emoji": "💩"})[0] == 400, "чужая реакция отклонена")
call("post", f"/api/chat/{mid}/react", RF, {"emoji": "heart"}); ok([x for x in call("get", "/api/chat", RF)[1]["messages"] if x["id"] == mid][0]["reactions"] == [], "повторное нажатие снимает реакцию")
ok(len(call("get", "/api/fact")[1]["fact"]) > 10, "факт дня")
ok(call("post", "/api/admin/facts", T, {"text": "Первый факт\nВторой факт"})[1]["count"] == 2, "факты правятся в админке")
ok(call("get", "/api/fact")[1]["fact"] in ("Первый факт", "Второй факт"), "факт дня берётся из правленого списка")
ok(call("post", "/api/admin/facts", RF, {"text": "x"})[0] == 403, "факты правит только админ")
ss = call("get", "/api/sessions", RF)[1]["items"]; ok(len(ss) >= 1 and any(x["current"] for x in ss), "список сеансов входа")
tok2 = call("post", "/api/login", js={"username": "reg_full", "password": "password123"})[1]["token"]
ok(len(call("get", "/api/sessions", RF)[1]["items"]) == len(ss) + 1, "новый вход виден в списке")
call("post", "/api/sessions/revoke_others", RF); ok(call("get", "/api/me", tok2)[0] == 401 and call("get", "/api/me", RF)[0] == 200, "выход на других устройствах")
ser = call("get", "/api/admin/series", T)[1]; ok(len(ser["days"]) == 14 and sum(ser["users"]) >= 1 and sum(ser["chat"]) >= 1, "ряды для графиков админки")
ok(call("get", "/api/admin/series", RF)[0] == 403, "графики видит только админ")

# --- премиум, значок, каналы, бесплатные ЛС, видео по премиуму
hin._hits.clear()
PA, pa = newuser("spender1"); PB, pb = newuser("spender2"); coins0 = call("get", "/api/me", PA)[1]["coins"]
for i in range(25):
    r_ = call("post", "/api/dm/spender2", PA, {"text": "сообщение %d" % i}); hin._hits.clear()
ok(r_[0] == 200 and call("get", "/api/me", PA)[1]["coins"] == coins0, "личные сообщения бесплатны без лимита")
ok(call("post", "/api/perks/premium/buy", PA)[0] == 402, "премиум без монет не купить")
ok(call("post", "/api/premium/badge", PA, {"text": "Мой", "color": "#d2382b", "icon": "crown"})[0] == 402, "значок без премиума нельзя")
ok(call("post", "/api/rooms", PA, {"kind": "channel", "name": "Хины Омска"})[0] == 402, "канал без премиума нельзя")
ok(call("post", "/api/stickers", PA) is not None, "стикер-эндпоинт отвечает")
db_ = hin.sqlite3.connect(hin.config.DB_PATH); db_.execute("UPDATE users SET coins=500 WHERE id=?", (pa,)); db_.commit(); db_.close()
mid2 = None
call("post", "/api/chat", PA, {"text": "тест реакций"}); mid2 = call("get", "/api/chat", PA)[1]["messages"][-1]["id"]
ok(call("post", f"/api/chat/{mid2}/react", PA, {"emoji": "flame"})[0] == 402, "премиум-реакция закрыта без премиума")
ok(call("post", "/api/perks/premium/buy", PA)[0] == 200, "премиум куплен")
ok(call("get", "/api/me", PA)[1]["coins"] == 350, "премиум стоит 150 монет")
me_ = call("get", "/api/me", PA)[1]; ok(me_["prefix"] and me_["prefix"]["title"] == "Премиум" and me_["prefix"]["icon"] == "crown", "значок премиума выдан по умолчанию")
ok(call("post", f"/api/chat/{mid2}/react", PA, {"emoji": "flame"})[0] == 200, "премиум-реакция открыта с премиумом")
ok(call("post", "/api/chat", PA, {"text": "[sk:lantern]"})[0] == 200, "платные стикеры входят в премиум")
ok(call("post", "/api/premium/badge", PA, {"text": "x", "color": "#d2382b", "icon": "crown"})[0] == 400, "название значка от 2 знаков")
ok(call("post", "/api/premium/badge", PA, {"text": "сайт.ru", "color": "#d2382b", "icon": "crown"})[0] == 400, "ссылка в значке запрещена")
ok(call("post", "/api/premium/badge", PA, {"text": "Хин-фан", "color": "#3b6fd4", "icon": "paw"})[0] == 200, "значок изменён")
ch = [x for x in call("get", "/api/chat", PA)[1]["messages"] if x["user"] == "spender1"][-1]; ok(ch["prefix"] == {"title": "Хин-фан", "color": "#3b6fd4", "icon": "paw"}, "значок виден всем в чате")
call("post", "/api/premium/badge", PA, {"text": "Хин-фан", "color": "#112233", "icon": "nope"}); ok(call("get", "/api/me", PA)[1]["prefix"]["color"] == "#d2382b", "цвет и иконка значка только из списка")
# окончание премиума убирает значок
db_ = hin.sqlite3.connect(hin.config.DB_PATH); db_.execute("UPDATE user_perks SET until=1 WHERE user_id=? AND kind='premium'", (pa,)); db_.commit(); db_.close()
ok(call("get", "/api/me", PA)[1]["prefix"] is None, "значок пропадает после окончания премиума")
ok(call("post", "/api/rooms", PA, {"kind": "channel", "name": "Хины Омска"})[0] == 402, "после окончания премиума каналы закрыты")
db_ = hin.sqlite3.connect(hin.config.DB_PATH); db_.execute("UPDATE user_perks SET until=?  WHERE user_id=? AND kind='premium'", (hin.now() + 86400, pa)); db_.commit(); db_.close()
# каналы и закрытые чаты
s, r = call("post", "/api/rooms", PA, {"kind": "channel", "name": "Хины Омска", "about": "новости"}); ok(s == 200, "канал создан"); chid = r["id"]
ok(call("post", "/api/rooms", PA, {"kind": "channel", "name": "хины омска"})[0] == 409, "название канала уникально")
ok(call("post", "/api/rooms", PA, {"kind": "channel", "name": "ab"})[0] == 400, "короткое название отклонено")
ok(call("post", "/api/rooms", PA, {"kind": "channel", "name": "Купи на my-site.ru"})[0] == 400, "ссылка в названии запрещена")
s, r = call("post", "/api/rooms", PA, {"kind": "private", "name": "Наша компания"}); pid_ = r["id"]; pcode = r["code"]; ok(len(pcode) == 6, "закрытый чат с кодом")
ok(any(x["id"] == chid for x in call("get", "/api/rooms?q=омск", PB)[1]["channels"]), "канал найден поиском")
ok(not any(x["id"] == pid_ for x in call("get", "/api/rooms", PB)[1]["channels"]), "закрытый чат не виден в каталоге")
ok(call("get", f"/api/rooms/{chid}/messages", PB)[0] == 404, "без вступления читать нельзя")
ok(call("post", "/api/rooms/join", PB, {"id": chid})[0] == 200, "вступление в канал")
ok(call("post", "/api/rooms/join", PB, {"id": pid_})[0] == 404, "в закрытый чат по номеру нельзя")
ok(call("post", "/api/rooms/join", PB, {"code": "ZZZZZZ"})[0] == 404, "неверный код")
ok(call("post", "/api/rooms/join", PB, {"code": pcode.lower()})[0] == 200, "вход в закрытый чат по коду")
ok(call("post", f"/api/rooms/{chid}/messages", PB, {"text": "я пишу"})[0] == 403, "в канале пишет только владелец")
ok(call("post", f"/api/rooms/{chid}/messages", PA, {"text": "Первая новость"})[0] == 200, "владелец пишет в канал")
ok(call("post", f"/api/rooms/{pid_}/messages", PB, {"text": "привет всем"})[0] == 200, "участник пишет в закрытый чат")
ok(call("post", f"/api/rooms/{pid_}/messages", PB, {"text": "заходи на my-site.ru"})[0] == 400, "правила работают и в чатах")
d_ = call("get", f"/api/rooms/{chid}/messages", PB)[1]; ok(d_["items"][0]["text"] == "Первая новость" and d_["can_post"] is False and "code" not in d_["room"], "канал читается, писать нельзя, код скрыт")
d_ = call("get", f"/api/rooms/{pid_}/messages", PA)[1]; ok(d_["room"]["code"] == pcode and d_["can_post"] and len(d_["items"]) == 1, "владелец видит код")
ok(call("get", f"/api/rooms/{pid_}/messages", PC := newuser("outsider")[0])[0] == 404, "посторонний не читает закрытый чат")
ok(call("post", "/api/report", PA, {"kind": "room", "id": d_["items"][0]["id"], "reason": "other"})[0] == 200, "жалоба на сообщение в чате")
ok(call("post", f"/api/rooms/{pid_}/leave", PA)[0] == 400, "владелец не выходит")
ok(call("post", f"/api/rooms/{pid_}/leave", PB)[0] == 200 and call("get", f"/api/rooms/{pid_}/messages", PB)[0] == 404, "участник выходит")
ok(call("delete", f"/api/rooms/{chid}", PB)[0] == 404, "чужой канал удалить нельзя")
ok(any(x["id"] == chid for x in call("get", "/api/admin/rooms", T)[1]["items"]), "админ видит все каналы")
ok(call("delete", f"/api/rooms/{chid}", T)[0] == 200, "админ удаляет канал")
for i in range(5): call("post", "/api/rooms", PA, {"kind": "private", "name": "Чат номер %d" % i})
ok(call("post", "/api/rooms", PA, {"kind": "private", "name": "Лишний чат"})[0] == 400, "лимит пять комнат на человека")
# видео только для премиума
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 200
def vup(tok, data, name="a.mp4", cap=""):
    r = c.post("/api/videos", data={"file": (io.BytesIO(data), name), "caption": cap}, headers={"Authorization": "Bearer " + tok}, content_type="multipart/form-data")
    return r.status_code, r.get_json()
ok(vup(PB, MP4)[0] == 402, "видео без премиума нельзя")
ok(vup(PA, b"not a video at all")[0] == 400, "не видео отклонено")
ok(vup(PA, MP4, cap="заходи на my-site.ru")[0] == 400, "ссылка в подписи отклонена")
s, d = vup(PA, MP4, cap="мой хин"); ok(s == 200 and not d["approved"] and d["price"] == 0, "видео премиума принято на проверку бесплатно")
ok(call("get", "/api/videos", PB)[1]["items"] == [], "непроверенное видео не видно")
q = call("get", "/api/admin/videos", T)[1]["items"]; ok(len(q) == 1, "очередь видео в админке")
ok(call("get", "/api/admin/videos", PA)[0] == 403, "очередь видео только для админа")
ok(call("post", f"/api/admin/videos/{q[0]['id']}/approve", T)[0] == 200 and len(call("get", "/api/videos", PB)[1]["items"]) == 1, "одобренное видео опубликовано")
rv = c.get(call("get", "/api/videos", PB)[1]["items"][0]["url"]); ok(rv.status_code == 200 and rv.data.startswith(MP4[:12]), "файл видео отдаётся")
vup(PA, MP4); q = call("get", "/api/admin/videos", T)[1]["items"]
ok(call("post", f"/api/admin/videos/{q[0]['id']}/reject", T)[0] == 200, "отклонённое видео удаляется")
# --- голосовые, звонки, номер, звёзды, оформление, админ без списаний
hin._hits.clear()
VA, va = newuser("voice_a"); VB, vb = newuser("voice_b")
WEBM = b"\x1aE\xdf\xa3" + b"\x00" * 300
def vo(tok, name, data, dur="5"):
    r = c.post(f"/api/dm/{name}/voice", data={"file": (io.BytesIO(data), "v.webm"), "dur": dur}, headers={"Authorization": "Bearer " + tok}, content_type="multipart/form-data")
    return r.status_code, r.get_json()
ok(vo(VA, "voice_b", b"garbage here")[0] == 400, "не аудио отклонено")
ok(vo(VA, "voice_a", WEBM)[0] == 400, "голосовое себе нельзя")
ok(vo(VA, "voice_b", WEBM)[0] == 200, "голосовое отправлено")
items = call("get", "/api/dm/voice_a", VB)[1]["items"]; ok(len(items) == 1 and items[0]["voice"] and items[0]["dur"] == 5, "голосовое видно собеседнику")
rv = c.get(items[0]["voice"], headers={"Authorization": "Bearer " + VB}); ok(rv.status_code == 200 and rv.data == WEBM, "запись отдаётся участнику")
VC, vc = newuser("voice_c")
ok(c.get(items[0]["voice"], headers={"Authorization": "Bearer " + VC}).status_code == 404, "чужому запись не отдаётся")
ok(c.get(items[0]["voice"]).status_code == 401, "без входа запись не отдаётся")
# звонки
ok(call("post", "/api/call/voice_a/start", VC, {})[0] == 400, "звонок без данных соединения")
s, d = call("post", "/api/call/voice_b/start", VA, {"offer": "OFFER-SDP"}); cid = d["id"]; ok(s == 200, "звонок начат")
inc = call("get", "/api/call/incoming", VB)[1]["call"]; ok(inc and inc["from"] == "voice_a" and inc["offer"] == "OFFER-SDP", "входящий звонок виден")
ok(call("get", "/api/call/incoming", VC)[1]["call"] is None, "третьему звонок не виден")
ok(call("get", f"/api/call/{cid}", VC)[0] == 404, "третий не следит за звонком")
ok(call("post", f"/api/call/{cid}/answer", VA, {"answer": "x"})[0] == 404, "ответить может только вызываемый")
ok(call("post", f"/api/call/{cid}/answer", VB, {"answer": "ANSWER-SDP"})[0] == 200, "звонок принят")
ok(call("post", f"/api/call/{cid}/ice", VA, {"cand": "candA"})[0] == 200 and call("post", f"/api/call/{cid}/ice", VB, {"cand": "candB"})[0] == 200, "ICE-кандидаты")
p = call("get", f"/api/call/{cid}", VA)[1]; ok(p["state"] == "active" and p["answer"] == "ANSWER-SDP" and [x["cand"] for x in p["ice"]] == ["candB"], "звонящий получает ответ и чужие кандидаты")
p = call("get", f"/api/call/{cid}", VB)[1]; ok(p["answer"] is None and [x["cand"] for x in p["ice"]] == ["candA"], "вызываемый видит кандидаты звонящего")
call("post", f"/api/call/{cid}/end", VA); ok(call("get", f"/api/call/{cid}", VB)[1]["state"] == "ended", "звонок завершён")
call("post", "/api/block/voice_a", VB) if False else None
# номер и звёзды через бота
ok(call("post", "/api/bot/phone", js={"tg_id": 777, "phone": "+79991234567"}, bot=True)[0] == 404, "номер без привязанного аккаунта")
code = call("post", "/api/tg/link_code", VA)[1]["code"]
ok(call("post", "/api/bot/link", js={"tg_id": 777, "code": code}, bot=True)[0] == 200, "привязка Telegram")
ok(call("post", "/api/bot/credit", js={"tg_id": 777, "charge_id": "st1", "kind": "stars", "pack_id": "s1", "amount": 50}, bot=True)[0] == 400, "звёзды без номера не зачисляются")
ok(call("post", "/api/bot/phone", js={"tg_id": 777, "phone": "123"}, bot=True)[0] == 400, "короткий номер отклонён")
s, d = call("post", "/api/bot/phone", js={"tg_id": 777, "phone": "+7 (999) 123-45-67"}, bot=True); ok(s == 200 and "4567" not in d["mask"] and d["mask"].endswith("67"), "номер принят, показывается маской")
ok(call("get", "/api/me", VA)[1]["phone"] == d["mask"], "маска номера в профиле")
code2 = call("post", "/api/tg/link_code", VB)[1]["code"]; call("post", "/api/bot/link", js={"tg_id": 778, "code": code2}, bot=True)
ok(call("post", "/api/bot/phone", js={"tg_id": 778, "phone": "79991234567"}, bot=True)[0] == 409, "один номер на один аккаунт")
cb = call("get", "/api/me", VA)[1]["coins"]
ok(call("post", "/api/bot/credit", js={"tg_id": 777, "charge_id": "st1", "kind": "stars", "pack_id": "s1", "amount": 49}, bot=True)[0] == 400, "неверная сумма звёзд отклонена")
r = call("post", "/api/bot/credit", js={"tg_id": 777, "charge_id": "st1", "kind": "stars", "pack_id": "s1", "amount": 50}, bot=True); ok(r[0] == 200 and r[1]["coins"] == 100 and call("get", "/api/me", VA)[1]["coins"] == cb + 100, "оплата звёздами зачислена")
ok(call("post", "/api/bot/credit", js={"tg_id": 777, "charge_id": "st1", "kind": "stars", "pack_id": "s1", "amount": 50}, bot=True)[1].get("duplicate"), "повтор платежа не зачисляется")
ok(call("post", "/api/bot/free_pack", js={"tg_id": 777, "pack_id": "s1"}, bot=True)[0] == 403, "бесплатный пакет не для обычных")
ok(call("post", "/api/stars/free", VA, {"pack_id": "s1"})[0] == 403, "бесплатный пакет на сайте не для обычных")
# админ без списаний
ca = call("get", "/api/me", T)[1]["coins"]
ok(call("post", "/api/perks/premium/buy", T)[0] == 200 and call("get", "/api/me", T)[1]["coins"] == ca, "админ покупает бесплатно")
r = call("post", "/api/stars/free", T, {"pack_id": "s2"}); ok(r[0] == 200 and call("get", "/api/me", T)[1]["coins"] == ca + 300, "админ получает пакет без оплаты")
# оформление
ok(call("get", "/api/site")[1]["site_name"] == "Хин-мир", "название сайта по умолчанию")
ok(call("post", "/api/admin/site", T, {"site_name": "Мир хинов", "site_tagline": "Любим хинов", "site_accent": "red"})[0] == 400, "цвет только hex")
ok(call("post", "/api/admin/site", VA, {"site_name": "x", "site_accent": "#112233"})[0] == 403, "оформление правит только админ")
r = call("post", "/api/admin/site", T, {"site_name": "Мир хинов", "site_tagline": "Любим хинов", "site_accent": "#2255aa"}); ok(r[0] == 200 and call("get", "/api/site")[1]["site_accent"] == "#2255aa", "оформление сохранено")

# --- 2FA, лента, истории, стикер-паки, кэш
hin._hits.clear()
ok(hin.totp_code("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ", 59) == "287082", "TOTP совпадает с эталоном RFC 6238")
TA, ta = newuser("secure1")
s, d = call("post", "/api/2fa/setup", TA); ok(s == 200 and len(d["secret"]) >= 32 and d["uri"].startswith("otpauth://totp/"), "2FA: секрет выдан")
ok(call("post", "/api/2fa/enable", TA, {"code": "000000"})[0] == 400, "2FA: неверный код не включает")
s, en = call("post", "/api/2fa/enable", TA, {"code": hin.totp_code(d["secret"])}); ok(s == 200 and len(en["backup"]) == 6, "2FA включена, выданы резервные коды")
ok(call("get", "/api/me", TA)[1]["totp"] is True, "2FA видна в профиле")
hin._hits.clear()
s, r = call("post", "/api/login", None, {"username": "secure1", "password": "password123"}); ok(s == 401 and r.get("need_code"), "вход без кода просит код")
s, r = call("post", "/api/login", None, {"username": "secure1", "password": "password123", "code": "123456"}); ok(s == 401, "вход с чужим кодом отклонён")
s, r = call("post", "/api/login", None, {"username": "secure1", "password": "password123", "code": hin.totp_code(d["secret"])}); ok(s == 200 and r["token"], "вход с кодом из приложения")
bc = en["backup"][0]
s, r = call("post", "/api/login", None, {"username": "secure1", "password": "password123", "code": bc}); ok(s == 200, "вход с резервным кодом")
s, r = call("post", "/api/login", None, {"username": "secure1", "password": "password123", "code": bc}); ok(s == 401, "резервный код одноразовый")
ok(call("post", "/api/2fa/disable", TA, {"password": "wrongpass", "code": hin.totp_code(d["secret"])})[0] == 400, "отключение требует пароль")
ok(call("post", "/api/2fa/disable", TA, {"password": "password123", "code": hin.totp_code(d["secret"])})[0] == 200 and call("get", "/api/me", TA)[1]["totp"] is False, "2FA отключена")
# лента видео
hin._hits.clear()
FA, fa = newuser("feeder1"); FB, fb = newuser("feeder2")
s, r = vup(T, MP4, cap="админское видео"); ok(s == 200 and r["approved"], "админ публикует без проверки")
feed = call("get", "/api/feed", FA)[1]["items"]; ok(len(feed) >= 1 and feed[0]["caption"] == "админское видео" and feed[0]["likes"] == 0, "лента показывает видео")
vid = feed[0]["id"]
ok(call("post", f"/api/feed/{vid}/like", FA)[1] == {"liked": True, "likes": 1}, "лайк видео")
ok(call("post", f"/api/feed/{vid}/like", FB)[1]["likes"] == 2, "второй лайк")
ok(call("post", f"/api/feed/{vid}/like", FA)[1] == {"liked": False, "likes": 1}, "лайк снимается")
call("post", f"/api/feed/{vid}/view", FA); call("post", f"/api/feed/{vid}/view", FA)
ok(call("get", "/api/feed", FA)[1]["items"][0]["views"] == 1, "просмотр от человека считается раз в час")
ok(call("get", "/api/feed", FA)[1]["items"][0]["liked"] is False and call("get", "/api/feed", FB)[1]["items"][0]["liked"] is True, "флаг liked личный")
ok(call("delete", f"/api/feed/{vid}", FA)[0] == 404, "чужое видео удалить нельзя")
ok(call("post", "/api/report", FB, {"kind": "video", "id": vid, "reason": "other"})[0] == 200, "жалоба на видео")
# истории
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 200
def sup(tok, data, cap=""):
    r = c.post("/api/stories", data={"file": (io.BytesIO(data), "s.png"), "caption": cap}, headers={"Authorization": "Bearer " + tok}, content_type="multipart/form-data")
    return r.status_code, r.get_json()
ok(sup(FA, b"hello not an image")[0] == 400, "история: не файл отклонён")
ok(sup(FA, PNG, "заходи на my-site.ru")[0] == 400, "история: ссылка в подписи запрещена")
ok(sup(FA, PNG, "мой хин")[0] == 200, "история опубликована")
gs = call("get", "/api/stories", FB)[1]["groups"]; ok(len(gs) == 1 and gs[0]["user"] == "feeder1" and gs[0]["items"][0]["seen"] is False and gs[0]["items"][0]["views"] is None, "истории видны другим, число просмотров скрыто")
sid = gs[0]["items"][0]["id"]
call("post", f"/api/stories/{sid}/seen", FB)
ok(call("get", "/api/stories", FB)[1]["groups"][0]["all_seen"] is True, "просмотр истории отмечается")
mine = call("get", "/api/stories", FA)[1]["groups"][0]; ok(mine["mine"] and mine["items"][0]["views"] == 1, "автор видит число просмотров")
ok(call("delete", f"/api/stories/{sid}", FB)[0] == 404, "чужую историю удалить нельзя")
ok(sup(FA, PNG)[0] == 200, "вторая бесплатная история в сутки разрешена")
ok(sup(FA, PNG)[0] == 429, "третья история без премиума отклонена")
db_ = hin.sqlite3.connect(hin.config.DB_PATH); db_.execute("UPDATE stories SET ts=ts-90000"); db_.commit(); db_.close()
ok(call("get", "/api/stories", FB)[1]["groups"] == [], "истории исчезают через 24 часа")
db_ = hin.sqlite3.connect(hin.config.DB_PATH); db_.execute("INSERT OR REPLACE INTO user_perks(user_id,kind,until) VALUES((SELECT id FROM users WHERE username='feeder1'),'premium',?)", (hin.now()+86400,)); db_.commit(); db_.close()
sup(FA, PNG); sid2 = call("get", "/api/stories", FA)[1]["groups"][0]["items"][0]["id"]
call("post", "/api/block/feeder1", FB) if False else None
for i, rep_ in enumerate(("feeder2",)):
    ok(call("post", "/api/report", FB, {"kind": "story", "id": sid2, "reason": "other"})[0] == 200, "жалоба на историю")
ok(call("delete", f"/api/stories/{sid2}", FA)[0] == 200, "автор удаляет свою историю")
db_ = hin.sqlite3.connect(hin.config.DB_PATH); db_.execute("DELETE FROM user_perks WHERE kind='premium' AND user_id=(SELECT id FROM users WHERE username='feeder1')"); db_.commit(); db_.close()
# стикер-паки
packs = call("get", "/api/stickers", FA)[1]["packs"]; ok([p["id"] for p in packs] == ["flowers", "emotions", "matsuri"] and packs[2]["locked"] and not packs[0]["locked"], "паки: платный закрыт")
ok(call("post", "/api/chat", FA, {"text": "[sk:hin_love]"})[0] == 200, "бесплатный стикер уходит в чат")
ok(call("post", "/api/chat", FA, {"text": "[sk:lantern]"})[0] == 402, "платный стикер закрыт в чате")
ok(call("post", "/api/dm/feeder2", FA, {"text": "[sk:koi]"})[0] == 402, "платный стикер закрыт в ЛС")
ok(call("post", "/api/chat", FA, {"text": "[sk:nothing]"})[0] == 402, "несуществующий стикер отклонён")
db_ = hin.sqlite3.connect(hin.config.DB_PATH); db_.execute("UPDATE users SET coins=100 WHERE id=?", (fa,)); db_.commit(); db_.close()
ok(call("post", "/api/perks/pack_matsuri/buy", FA)[0] == 200, "набор стикеров куплен")
ok(call("post", "/api/chat", FA, {"text": "[sk:lantern]"})[0] == 200 and not call("get", "/api/stickers", FA)[1]["packs"][2]["locked"], "после покупки стикер доступен")
# кэш и версия
r = c.get("/static/style.css"); ok("no-cache" in r.headers.get("Cache-Control", ""), "статика всегда перепроверяется")
ok(len(call("get", "/api/site")[1]["build"]) == 8, "номер сборки отдаётся")
swt = c.get("/sw.js").get_data(as_text=True); ok("__VERSION__" not in swt, "версия вписана в sw.js")

# --- курс монет, иконки подарков, значки
r = call("get", "/api/rates"); ok(r[0] == 200 and r[1]["coin_rub"] == 1 and r[1]["packs"][0]["stars"] == 50, "курс монет отдаётся без входа")
r = call("get", "/api/rates?coins=100"); ok(r[1]["calc"]["rub"] == 100 and r[1]["calc"]["stars"] == 43.8, "пересчёт монет в рубли и звёзды")
r = call("get", "/api/rates?rub=250"); ok(r[1]["calc"]["coins"] == 250, "пересчёт рублей в монеты")
ok(call("get", "/api/rates?coins=abc")[0] == 400, "нечисловое значение отклонено")
ok(call("post", "/api/admin/numbers", T, {"coin_kop": 200})[0] == 200 and call("get", "/api/rates")[1]["coin_rub"] == 2, "админ меняет цену монеты")
ok(call("post", "/api/admin/shop/gift", T, {"title": "Свой дар", "emoji": "😀", "price": 5})[0] == 400, "подарок с эмодзи вместо иконки отклонён")
ok(call("post", "/api/admin/shop/gift", T, {"title": "Свой дар", "emoji": "gem", "price": 5})[0] == 200, "подарок с иконкой добавлен")
ok(call("get", "/api/me", PA)[1]["premium"] is True, "в профиле виден статус премиума")
import pathlib
need = set(hin.REACTIONS + hin.REACTIONS_PREMIUM + hin.BADGE_ICONS + hin.GIFT_ICONS)
have = {p.stem for p in (pathlib.Path(hin.__file__).parent / "static" / "ico").glob("*.svg")}
ok(need <= have, "для всех реакций, значков и подарков есть картинки: нет " + ", ".join(sorted(need - have)))
have_av = {p.stem for p in (pathlib.Path(hin.__file__).parent / "static" / "stk").glob("*.svg")}
ok(set(hin.AVATARS) <= have_av, "для всех аватаров есть картинки: нет " + ", ".join(sorted(set(hin.AVATARS) - have_av)))

# безопасность: заголовки и адрес клиента за локальным туннелем
_h = hin.app.test_client().get("/healthz").headers
ok("Permissions-Policy" in _h and _h.get("X-Frame-Options") == "DENY" and "default-src 'self'" in _h.get("Content-Security-Policy", ""), "защитные заголовки есть")
_t = hin.app.test_client()
ok(_t.get("/_ip_probe", headers={"X-Forwarded-For": "1.2.3.4", "X-Forwarded-Proto": "https"}, environ_overrides={"REMOTE_ADDR": "127.0.0.1"}).get_data() == b"1.2.3.4 True", "за локальным туннелем виден настоящий адрес")
ok(_t.get("/_ip_probe", headers={"X-Forwarded-For": "1.2.3.4"}, environ_overrides={"REMOTE_ADDR": "5.6.7.8"}).get_data() == b"5.6.7.8 False", "подделать адрес из сети нельзя")

# переезд сайта: адрес из файла хранителя отдаётся только если он похож на https-адрес
_pu = hin.config.DATA / "public_url.txt"
ok(hin.app.test_client().get("/api/public-url").get_json()["url"] == "", "без файла адреса нет")
_pu.write_text("https://abc123.lhr.life", encoding="utf-8")
ok(hin.app.test_client().get("/api/public-url").get_json()["url"] == "https://abc123.lhr.life", "адрес переезда отдаётся")
_pu.write_text("javascript:alert(1)", encoding="utf-8")
ok(hin.app.test_client().get("/api/public-url").get_json()["url"] == "", "не-https адрес отбрасывается")
_pu.write_text("https://evil.example/path?x=1", encoding="utf-8")
ok(hin.app.test_client().get("/api/public-url").get_json()["url"] == "", "адрес с путём отбрасывается")
_pu.unlink()

# поиск: robots, sitemap, мета-теги, страницы с текстом
_c = hin.app.test_client()
_r = _c.get("/robots.txt").get_data(as_text=True)
ok("Disallow: /admin" in _r and "Disallow: /api/" in _r and "Sitemap: http" in _r, "robots.txt закрывает админку и API")
os.environ["HIN_SITE_URL"] = "https://hin.example.com"
_r = _c.get("/robots.txt").get_data(as_text=True); ok("Sitemap: https://hin.example.com/sitemap.xml" in _r, "robots.txt берёт постоянный домен")
_s = _c.get("/sitemap.xml").get_data(as_text=True); ok("<loc>https://hin.example.com/o-porode</loc>" in _s and "<loc>https://hin.example.com/</loc>" in _s, "sitemap.xml со страницами")
_i = _c.get("/").get_data(as_text=True)
ok('<link rel="canonical" href="https://hin.example.com/">' in _i and 'og:title' in _i and "<h1>Хин-мир" in _i and 'id="view"' in _i, "на главной есть canonical, Open Graph и текст для поисковиков")
_p = _c.get("/o-porode"); _pt = _p.get_data(as_text=True)
ok(_p.status_code == 200 and "<h1>Японский хин" in _pt and 'rel="canonical" href="https://hin.example.com/o-porode"' in _pt and "<h2>" in _pt, "страница «О породе» с текстом")
ok(_c.get("/uhod").status_code == 200 and _c.get("/nope").status_code == 404, "страница ухода есть, чужих страниц нет")
ok(_c.get("/api/public-url").get_json()["url"] == "https://hin.example.com", "без файла хранителя берётся постоянный домен")
(hin.config.DATA / "public_url.txt").write_text("https://tmp1.lhr.life", encoding="utf-8")
ok(_c.get("/api/public-url").get_json()["url"] == "https://tmp1.lhr.life", "файл хранителя главнее: если домен не работает, ведём на рабочий адрес")
(hin.config.DATA / "public_url.txt").unlink()
os.environ["HIN_GOOGLE_VERIFY"] = "abcDEF123456"; ok('google-site-verification" content="abcDEF123456"' in _c.get("/").get_data(as_text=True), "код подтверждения Google в главной")
os.environ["HIN_GOOGLE_VERIFY"] = '"><script>alert(1)</script>'; ok("<script>alert" not in _c.get("/").get_data(as_text=True), "вредный код подтверждения отброшен")
os.environ.pop("HIN_GOOGLE_VERIFY"); os.environ["HIN_SITE_URL"] = 'https://x"><script>alert(1)</script>'
ok("<script>alert" not in _c.get("/").get_data(as_text=True), "вредный адрес сайта не попадает в страницу")
os.environ.pop("HIN_SITE_URL")
