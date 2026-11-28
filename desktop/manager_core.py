"""Ядро менеджера сервера: запуск сервера внутри программы и вызовы админ-API.
Здесь нет tkinter, поэтому модуль можно проверять без окна."""
import json
import logging
import os
import queue
import sys
import threading
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path


def app_data_dir(name):
    base = os.environ.get("APPDATA") or os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    p = Path(base) / name
    p.mkdir(parents=True, exist_ok=True)
    return p


def add_server_path(server_dir_name="server"):
    """Рядом с исходниками сервер лежит в соседней папке; в собранном exe он уже внутри."""
    if getattr(sys, "frozen", False):
        return
    here = Path(__file__).resolve().parent
    for cand in (here.parent / server_dir_name, here / server_dir_name):
        if (cand / "app.py").exists():
            sys.path.insert(0, str(cand))
            return


def lan_ips():
    """Адреса этого компьютера в локальных сетях (Wi-Fi, кабель)."""
    import socket
    found = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith(("127.", "169.254.")) and ip not in found:
                found.append(ip)
    except OSError:
        pass
    try:  # адрес, с которого компьютер выходит в сеть
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        if ip not in found and not ip.startswith("127."):
            found.insert(0, ip)
    except OSError:
        pass
    return found


def public_ip(timeout=4):
    """Внешний адрес в интернете или None, если узнать не удалось."""
    for url in ("https://api.ipify.org", "https://ifconfig.me/ip"):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as r:
                ip = r.read().decode().strip()
            if ip.replace(".", "").isdigit():
                return ip
        except Exception:  # noqa: BLE001
            continue
    return None


class QueueHandler(logging.Handler):
    def __init__(self, q):
        super().__init__()
        self.q = q

    def emit(self, record):
        self.q.put(self.format(record))


class EmbeddedServer:
    def __init__(self, data_env, data_dir, port=5000, host="127.0.0.1", module="app"):
        self.data_env, self.data_dir, self.port, self.host, self.module_name = data_env, str(data_dir), port, host, module
        self.httpd = None
        self.thread = None
        self.module = None
        self.log = queue.Queue()

    def load(self):
        """Подгружает сервер (создаёт базу, если её нет). Папка данных задаётся до импорта."""
        if self.module is None:
            os.environ[self.data_env] = self.data_dir
            import importlib
            self.module = importlib.import_module(self.module_name)
        return self.module

    @property
    def running(self):
        return self.httpd is not None

    @property
    def url(self):
        host = "127.0.0.1" if self.host in ("0.0.0.0", "") else self.host
        return "http://%s:%d" % (host, self.port)

    def start(self):
        if self.running:
            return
        mod = self.load()
        from werkzeug.serving import make_server
        handler = QueueHandler(self.log)
        handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))
        wl = logging.getLogger("werkzeug")
        wl.setLevel(logging.INFO)
        wl.addHandler(handler)
        self._handler = handler
        self.httpd = make_server(self.host, self.port, mod.app, threaded=True)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.log.put("Сервер запущен: " + self.url)

    def stop(self):
        if not self.running:
            return
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)
        self.httpd = None
        logging.getLogger("werkzeug").removeHandler(self._handler)
        self.log.put("Сервер остановлен")

    def open_panel(self, path="/admin"):
        webbrowser.open(self.url + path)


class BotRunner:
    """Запускает Telegram-бота внутри программы (в отдельном потоке). Домен и белый IP не нужны:
    бот сам опрашивает Telegram, а к серверу ходит по локальному адресу."""

    def __init__(self, module_name="bot"):
        self.module_name = module_name
        self.module = None
        self.thread = None
        self.username = ""
        self.log = queue.Queue()

    @property
    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def load(self):
        if self.module is None:
            if not getattr(sys, "frozen", False):
                here = Path(__file__).resolve().parent
                for cand in (here.parent / "bot", here / "bot"):
                    if (cand / (self.module_name + ".py")).exists():
                        sys.path.insert(0, str(cand))
                        break
            import importlib
            self.module = importlib.import_module(self.module_name)
            self.module.log = lambda *a: self.log.put(" ".join(str(x) for x in a))
        return self.module

    def start(self, token, key, server_url, server_module=None, pay="", proxy="", api=""):
        if self.running:
            return
        if not token.strip():
            raise ApiError("Вставьте токен бота от @BotFather")
        mod = self.load()
        if pay:
            mod.configure(token, key, server_url, pay)
        else:
            mod.configure(token, key, server_url)
        mod.set_network(proxy, api)
        good, why, name = mod.diagnose()
        if not good:
            raise ApiError(why)
        self.username = name
        if server_module is not None:  # сервер узнаёт ключ и имя бота на лету, перезапуск не нужен
            server_module.config.BOT_KEY = key
            server_module.config.BOT_USERNAME = self.username
        self.thread = threading.Thread(target=mod.run, daemon=True)
        self.thread.start()
        self.log.put("Бот @%s запущен" % self.username)

    def check(self, token, proxy="", api=""):
        """Проверка связи без запуска: (успех, сообщение)."""
        mod = self.load()
        mod.TOKEN = token.strip()
        mod.set_network(proxy, api)
        good, why, name = mod.diagnose()
        return good, ("Связь есть, бот @%s" % name) if good else why

    def stop(self):
        if not self.running:
            return
        self.module.STOP.set()
        self.thread.join(timeout=20)
        self.thread = None


class ApiError(Exception):
    def __init__(self, message, status=0):
        super().__init__(message)
        self.status = status


class AdminApi:
    def __init__(self, base):
        self.base = base.rstrip("/")
        self.token = None

    def call(self, method, path, payload=None):
        data = json.dumps(payload if payload is not None else {}).encode() if method == "POST" else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if self.token:
            req.add_header("Authorization", "Bearer " + self.token)
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.loads(r.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read().decode()).get("error")
            except Exception:
                msg = None
            raise ApiError(msg or "Ошибка %d" % e.code, e.code)
        except (urllib.error.URLError, OSError):
            raise ApiError("Нет связи с сервером " + self.base)

    def get(self, path):
        return self.call("GET", path)

    def post(self, path, payload=None):
        return self.call("POST", path, payload)
