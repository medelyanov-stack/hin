import os, sys, tempfile
os.environ["HIN_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import app as hin
c = hin.app.test_client()

def call(m, path, tok=None, js=None):
    h = {"Authorization": "Bearer " + tok} if tok else {}
    r = getattr(c, m)(path, json=js, headers=h)
    return r.status_code, r.get_json(silent=True)

ok = lambda cond, msg: print(("PASS " if cond else "FAIL ") + msg)
def reg(n):
    hin._hits.clear()
    return call("post", "/api/register", js={"username": n, "password": "password123"})[1]["token"]

A = reg("pet_anna"); B = reg("pet_boris")
ok(call("get", "/api/pets")[0] == 401, "дневник без входа закрыт")
ok(call("post", "/api/pets", A, {"name": "  "})[0] == 400, "пустая кличка отклонена")
ok(call("post", "/api/pets", A, {"name": "Юки", "born": "2026-13-45"})[0] == 400, "неверная дата рождения отклонена")
s, d = call("post", "/api/pets", A, {"name": "Юки", "born": "2026-03-01", "note": "белая с чёрным"}); pid = d["id"]
ok(s == 200 and pid, "питомец добавлен")
ok(call("post", "/api/pets/%d/weights" % pid, A, {"day": "2026-05-01", "grams": 900})[0] == 200, "вес записан")
call("post", "/api/pets/%d/weights" % pid, A, {"day": "2026-04-01", "grams": 600})
for bad in ({"day": "2026-05-01", "grams": 5}, {"day": "2026-05-01", "grams": 99999}, {"day": "2026-05-01", "grams": True},
            {"day": "2026-05-01", "grams": "900"}, {"day": "вчера", "grams": 900}, {"day": "2026-05-01"}):
    ok(call("post", "/api/pets/%d/weights" % pid, A, bad)[0] == 400, "неверный вес отклонён: %r" % (bad,))
s, d = call("get", "/api/pets", A); p = d["pets"][0]
ok([w["grams"] for w in p["weights"]] == [600, 900], "вес отсортирован по дате")
call("post", "/api/pets/%d/events" % pid, A, {"day": "2026-12-01", "title": "Прививка"})
call("post", "/api/pets/%d/events" % pid, A, {"day": "2026-11-01", "title": "Глисты"})
ok(call("post", "/api/pets/%d/events" % pid, A, {"day": "2026-11-01", "title": ""})[0] == 400, "пустое напоминание отклонено")
p = call("get", "/api/pets", A)[1]["pets"][0]; eid = p["events"][0]["id"]
ok([e["title"] for e in p["events"]] == ["Глисты", "Прививка"], "напоминания по дате")
call("post", "/api/pets/%d/events/%d/toggle" % (pid, eid), A)
p = call("get", "/api/pets", A)[1]["pets"][0]
ok(p["events"][-1]["done"] == 1 and p["events"][-1]["title"] == "Глисты", "выполненное уходит вниз")
# чужие данные
ok(call("get", "/api/pets", B)[1]["pets"] == [], "чужие питомцы не видны")
ok(call("post", "/api/pets/%d/weights" % pid, B, {"day": "2026-05-01", "grams": 900})[0] == 404, "чужому питомцу вес не добавить")
ok(call("post", "/api/pets/%d/events" % pid, B, {"day": "2026-05-01", "title": "x"})[0] == 404, "чужому питомцу напоминание не добавить")
ok(call("post", "/api/pets/%d/events/%d/toggle" % (pid, eid), B)[0] == 404, "чужое напоминание не переключить")
ok(call("delete", "/api/pets/%d" % pid, B)[0] == 404, "чужого питомца не удалить")
wid = p["weights"][0]["id"]
ok(call("delete", "/api/pets/%d/weights/%d" % (pid, wid), A)[0] == 200, "запись веса удалена")
ok(len(call("get", "/api/pets", A)[1]["pets"][0]["weights"]) == 1, "осталась одна запись веса")
# лимит
for i in range(9): call("post", "/api/pets", A, {"name": "П%d" % i})
ok(call("post", "/api/pets", A, {"name": "лишний"})[0] == 409, "не больше 10 питомцев")
ok(call("delete", "/api/pets/%d" % pid, A)[0] == 200, "питомец удалён")
n = hin.connect().execute("SELECT (SELECT COUNT(*) FROM pet_weights)+(SELECT COUNT(*) FROM pet_events)").fetchone()[0]
ok(n == 0, "вместе с питомцем удалены его записи")
ok(call("post", "/api/pets", A, {"name": "<b>x</b>" + "я" * 100})[0] == 200, "длинная кличка обрезается, не падает")
