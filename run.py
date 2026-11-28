"""Один запуск на всё: сервер и Telegram-бот в одной программе (Termux на телефоне, Linux, Windows, Mac).

    python run.py

Настройки берутся из файла .env рядом с этой программой (строки вида ИМЯ=значение) и из переменных окружения.
Ничего заполнять не обязательно: секретный ключ и первый администратор создаются сами и сохраняются в папке data.
Бот включается, если задан HIN_BOT_TOKEN. Если Telegram заблокирован, добавьте TG_PROXY или TG_API (см. ИНСТРУКЦИЯ.md).
"""
import json
import os
import secrets
import socket
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
P = "HIN"


def load_env():
    f = HERE / ".env"
    if f.exists():
        for line in f.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def lan_ips():
    found = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        found.append(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith(("127.", "169.254.")) and ip not in found:
                found.append(ip)
    except OSError:
        pass
    return found


def prepare():
    load_env()
    data = Path(os.environ.get(P + "_DATA") or HERE / "data")
    data.mkdir(parents=True, exist_ok=True)
    os.environ[P + "_DATA"] = str(data)
    state_file = data / "run-state.json"
    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    changed = False
    for key, make in ((P + "_SECRET", lambda: secrets.token_urlsafe(48)), (P + "_BOT_KEY", lambda: secrets.token_urlsafe(32))):
        if not os.environ.get(key):
            if key not in state:
                state[key] = make()
                changed = True
            os.environ[key] = state[key]
    if state.get("admin_pw") and state["admin_pw"] != "admin12345" and not state.get("admin_reset"):
        state["old_admin_pw"], state["admin_pw"], state["admin_reset"] = state["admin_pw"], "admin12345", True
        changed = True
    if not os.environ.get(P + "_ADMIN_LOGIN"):
        if "admin_pw" not in state:
            state["admin_pw"] = "admin12345"
            state["admin_new"] = True
            changed = True
        os.environ[P + "_ADMIN_LOGIN"] = "admin"
        os.environ[P + "_ADMIN_PASSWORD"] = os.environ.get(P + "_ADMIN_PASSWORD") or state["admin_pw"]
    if changed:
        state_file.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            os.chmod(state_file, 0o600)
        except OSError:
            pass
    return state


def start_bot(port):
    token = os.environ.get(P + "_BOT_TOKEN", "").strip()
    if not token:
        print("Бот выключен: не задан %s_BOT_TOKEN (токен от @BotFather)." % P)
        return
    sys.path.insert(0, str(HERE / "bot"))
    import bot  # noqa: E402
    bot.configure(token, os.environ[P + "_BOT_KEY"], "http://127.0.0.1:%d" % port, *([os.environ.get(P + "_PAY_TOKEN", "")] if P == "HIN" else []))
    bot.set_network(os.environ.get("TG_PROXY", ""), os.environ.get("TG_API", ""))
    ok, msg, name = bot.diagnose()
    print(("Бот @%s: %s" % (name, msg)) if ok else "Бот пока без связи с Telegram: " + msg)
    if ok:
        os.environ[P + "_BOT_USERNAME"] = name
    threading.Thread(target=bot.run, daemon=True).start()  # сам дождётся связи и будет повторять попытки


def start_max_bot(port):
    token = os.environ.get(P + "_MAX_TOKEN", "").strip()
    if not token:
        return
    sys.path.insert(0, str(HERE / "bot"))
    import max_bot  # noqa: E402
    max_bot.configure(token, os.environ[P + "_BOT_KEY"], "http://127.0.0.1:%d" % port, os.environ.get("MAX_API", ""))
    ok, msg, name = max_bot.diagnose()
    print(("Бот Max %s: %s" % (name, msg)) if ok else "Бот Max пока без связи: " + msg)
    threading.Thread(target=max_bot.run, daemon=True).start()


def main():
    state = prepare()
    port = int(os.environ.get("PORT") or os.environ.get(P + "_PORT") or "5000")
    sys.path.insert(0, str(HERE / "server"))
    start_bot(port)
    start_max_bot(port)
    import app as server  # noqa: E402
    server.config.BOT_KEY = os.environ[P + "_BOT_KEY"]
    if os.environ.get(P + "_BOT_USERNAME"):
        server.config.BOT_USERNAME = os.environ[P + "_BOT_USERNAME"]
    if state.get("admin_reset"):
        # старая база: администратор создан со случайным паролем. Если его никто не менял, заменяем на стандартный admin12345
        try:
            c = server.connect()
            row = c.execute("SELECT username, pass_hash FROM users WHERE is_admin=1 ORDER BY id LIMIT 1").fetchone()
            c.close()
            if row and row["username"].lower() == "admin" and server.check_pw(state.get("old_admin_pw", ""), row["pass_hash"]):
                server.set_admin("admin", "admin12345")
                print("Пароль администратора admin заменён на стандартный: admin12345 (смените его в панели запуска).")
            else:
                state.pop("admin_pw", None)
        except Exception as e:  # noqa: BLE001
            print("Не удалось обновить пароль администратора:", repr(e))
        state.pop("admin_reset", None)
        state.pop("old_admin_pw", None)
        state["admin_reset_done"] = True
        (Path(os.environ[P + "_DATA"]) / "run-state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n" + "=" * 60)
    print("Сервер запущен. Откройте в браузере или введите в приложении:")
    print("  на этом устройстве:  http://127.0.0.1:%d" % port)
    for ip in lan_ips():
        print("  в вашей Wi-Fi сети:  http://%s:%d" % (ip, port))
    if state.get("admin_new"):
        print("\nПервый администратор:  admin  /  %s" % state["admin_pw"])
        print("(сохранено в %s)" % (Path(os.environ[P + "_DATA"]) / "run-state.json"))
    print("Остановить: Ctrl+C")
    print("=" * 60 + "\n", flush=True)
    host = os.environ.get(P + "_HOST", "0.0.0.0")
    try:
        from waitress import serve
        serve(server.app, host=host, port=port, threads=8)
    except ImportError:
        server.app.run(host=host, port=port, threaded=True, use_reloader=False)


if __name__ == "__main__":
    main()
