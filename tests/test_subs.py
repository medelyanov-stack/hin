import os, sys, tempfile, time
os.environ["HIN_DATA"] = tempfile.mkdtemp()
os.environ["HIN_BOT_KEY"] = "botkey123"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import app as hin
c = hin.app.test_client()

def call(m, path, tok=None, js=None, **kw):
    h = {"Authorization": "Bearer " + tok} if tok else {}
    r = getattr(c, m)(path, json=js, headers=h, **kw)
    return r.status_code, r.get_json(silent=True)

ok = lambda cond, msg: print(("PASS " if cond else "FAIL ") + msg)
def reg(n, **kw):
    hin._hits.clear()
    s, d = call("post", "/api/register", js=dict({"username": n, "password": "password123"}, **kw)); return d["token"]
def coins(t): return call("get", "/api/me", t)[1]["coins"]
def give(name, n):
    hin.connect().execute("UPDATE users SET coins=coins+? WHERE username_lc=?", (n, name)).connection.commit()

A = reg("anna_s"); B = reg("boris_s")
s, d = call("get", "/api/subs/plans", A)
pr = {p["id"]: {x["months"]: x for x in p["periods"]} for p in d["plans"]}
ok(s == 200 and pr["premium"][1]["price"] == 150 and pr["pro"][1]["price"] == 350, "цены 150 и 350 за месяц")
ok(pr["premium"][12]["price"] == 1350 and pr["premium"][3]["price"] == 405, "скидки: 3 мес. -10%, 12 мес. -25%")
ok(pr["premium"][12]["save"] == 450 and pr["premium"][1]["rub"] == 150.0, "экономия и цена в рублях")
code = d["ref"]["code"]; ok(len(code) == 7, "у пользователя есть код приглашения")
s, d = call("post", "/api/subs/buy", A, {"plan": "premium", "months": 1}); ok(s == 402, "без монет подписку не купить")
s, d = call("post", "/api/subs/buy", A, {"plan": "gold", "months": 1}); ok(s == 400, "неизвестный план")
s, d = call("post", "/api/subs/buy", A, {"plan": "premium", "months": 2}); ok(s == 400, "неизвестный срок")
s, d = call("post", "/api/subs/buy", A, {"plan": "premium", "months": True}); ok(s == 400, "булево вместо срока")
give("anna_s", 1000)
s, d = call("post", "/api/subs/buy", A, {"plan": "premium", "months": 3}); ok(s == 200, "куплен премиум на 3 мес.")
ok(coins(A) == 20 + 1000 - 405, "списано 405 монет")
me = call("get", "/api/me", A)[1]; ok(me["premium"] and not me["pro"], "премиум есть, Про нет")
ok(abs(me["premium_until"] - (int(time.time()) + 90 * 86400)) < 5, "срок 90 дней")
s, d = call("post", "/api/subs/buy", A, {"plan": "premium", "months": 1}); u2 = call("get", "/api/me", A)[1]["premium_until"]
ok(abs(u2 - (int(time.time()) + 120 * 86400)) < 5, "повторная покупка продлевает срок")
s, d = call("post", "/api/subs/buy", A, {"plan": "pro", "months": 1}); ok(s == 200, "куплен Про")
me = call("get", "/api/me", A)[1]; ok(me["pro"], "Про активен")

# Про включает премиум и расширяет лимиты
hin.connect().execute("DELETE FROM user_perks WHERE user_id=(SELECT id FROM users WHERE username_lc='anna_s') AND kind='premium'").connection.commit()
me = call("get", "/api/me", A)[1]; ok(me["premium"], "Про даёт возможности Премиума")

# автопродление
s, d = call("post", "/api/subs/auto", B, {"on": True}); ok(s == 400, "автопродление без подписки нельзя")
C = reg("clara_s"); give("clara_s", 500)
call("post", "/api/subs/buy", C, {"plan": "premium", "months": 1})
s, d = call("post", "/api/subs/auto", C, {"on": True}); ok(s == 200 and d["auto"], "автопродление включено")
cid = hin.connect().execute("SELECT id FROM users WHERE username_lc='clara_s'").fetchone()[0]
hin.connect().execute("UPDATE user_perks SET until=? WHERE user_id=? AND kind='premium'", (int(time.time()) + 600, cid)).connection.commit()
before = coins(C); hin._renew_state["t"] = 0
call("get", "/api/subs/plans", C)
ok(coins(C) == before - 150, "подписка продлена автоматически")
ok(call("get", "/api/me", C)[1]["premium_until"] > time.time() + 29 * 86400, "срок продлён на месяц")
hin.connect().execute("UPDATE users SET coins=0 WHERE id=?", (cid,)).connection.commit()
hin.connect().execute("UPDATE user_perks SET until=? WHERE user_id=? AND kind='premium'", (int(time.time()) + 600, cid)).connection.commit()
hin._renew_state["t"] = 0; call("get", "/api/subs/plans", C)
s, d = call("get", "/api/subs/plans", C); ok(d["sub"]["auto"] == 0, "без монет автопродление выключается")

# подарок
D = reg("dima_s"); give("dima_s", 400)
s, d = call("post", "/api/subs/gift", D, {"plan": "premium", "months": 1, "username": "nobody"}); ok(s == 404, "подарок несуществующему")
s, d = call("post", "/api/subs/gift", D, {"plan": "premium", "months": 1, "username": "dima_s"}); ok(s == 400, "подарок самому себе")
s, d = call("post", "/api/subs/gift", D, {"plan": "premium", "months": 1, "username": "BORIS_S"}); ok(s == 200, "подарок отправлен")
ok(coins(D) == 20 + 400 - 150, "у дарителя списано 150")
ok(call("get", "/api/me", B)[1]["premium"], "получатель получил премиум")
h = call("get", "/api/subs/plans", B)[1]["history"]; ok(any("подарок от dima_s" in x["reason"] for x in h), "подарок виден в истории получателя")
s, d = call("post", "/api/subs/gift", D, {"plan": "pro", "months": 12, "username": "boris_s"}); ok(s == 402, "дорогой подарок без монет")

# промокоды
adm = hin.connect(); adm.execute("UPDATE users SET is_admin=1 WHERE username_lc='anna_s'"); adm.commit()
s, d = call("post", "/api/admin/promos", B, {"action": "create", "code": "TEST1", "kind": "coins", "amount": 5}); ok(s == 403, "промокоды создаёт только админ")
s, d = call("post", "/api/admin/promos", A, {"action": "create", "code": "WELCOME50", "kind": "coins", "amount": 50, "max_uses": 2}); ok(s == 200, "промокод создан")
s, d = call("post", "/api/admin/promos", A, {"action": "create", "code": "WELCOME50", "kind": "coins", "amount": 50}); ok(s == 409, "дубль кода")
s, d = call("post", "/api/admin/promos", A, {"action": "create", "code": "!!", "kind": "coins", "amount": 50}); ok(s == 400, "плохой код")
s, d = call("post", "/api/admin/promos", A, {"action": "create", "code": "FREEPRO", "kind": "pro_days", "amount": 7}); ok(s == 200, "промокод на дни Про")
E = reg("egor_s"); F = reg("fedor_s"); G = reg("gleb_s")
s, d = call("post", "/api/subs/promo", E, {"code": "welcome50"}); ok(s == 200 and coins(E) == 70, "промокод дал 50 монет (регистр не важен)")
s, d = call("post", "/api/subs/promo", E, {"code": "WELCOME50"}); ok(s == 409, "повторно тем же человеком нельзя")
s, d = call("post", "/api/subs/promo", F, {"code": "WELCOME50"}); ok(s == 200, "второй человек использовал")
s, d = call("post", "/api/subs/promo", G, {"code": "WELCOME50"}); ok(s == 404, "лимит использований исчерпан")
s, d = call("post", "/api/subs/promo", G, {"code": "NOPE123"}); ok(s == 404, "несуществующий код")
s, d = call("post", "/api/subs/promo", G, {"code": "FREEPRO"}); ok(s == 200 and call("get", "/api/me", G)[1]["pro"], "промокод открыл Про на 7 дней")
s, d = call("post", "/api/subs/promo", G, {"code": "' OR 1=1 --"}); ok(s == 404, "SQL в коде не проходит")
call("post", "/api/admin/promos", A, {"action": "toggle", "code": "FREEPRO"})
s, d = call("post", "/api/subs/promo", E, {"code": "FREEPRO"}); ok(s == 404, "выключенный промокод не работает")
s, d = call("get", "/api/admin/subs", A); ok(s == 200 and d["pro"] >= 1 and len(d["promos"]) == 2 and d["spent30"] > 0, "сводка подписок для админа")
s, d = call("get", "/api/admin/subs", B); ok(s == 403, "сводка недоступна обычному пользователю")
call("post", "/api/admin/promos", A, {"action": "delete", "code": "FREEPRO"})
ok(len(call("get", "/api/admin/subs", A)[1]["promos"]) == 1, "промокод удалён")

# приглашения
H = reg("hanna_s", ref=code); ok(coins(H) == 20 + 30, "приглашённый получил бонус")
ok(coins(A) == 20 + 1000 - 405 - 150 - 350 + 30, "пригласивший получил бонус")
ref = call("get", "/api/subs/plans", A)[1]["ref"]; ok(ref["count"] == 1, "приглашённых: 1")
I = reg("ivan_s", ref=code.lower()); ok(coins(I) == 50, "код приглашения не зависит от регистра")
J = reg("jan_s", ref="NOSUCH1"); ok(coins(J) == 20, "неверный код приглашения не мешает регистрации")
self_code = call("get", "/api/subs/plans", J)[1]["ref"]["code"]
hin.connect().execute("INSERT INTO settings VALUES('ref_max','1') ON CONFLICT(k) DO UPDATE SET v='1'").connection.commit()
K = reg("kate_s", ref=code); ok(coins(K) == 20, "после лимита приглашений бонуса нет")
