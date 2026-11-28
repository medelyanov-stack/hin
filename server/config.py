import os
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("HIN_DATA", BASE / "data"))
DATA.mkdir(parents=True, exist_ok=True)
MEDIA = DATA / "media"
MEDIA.mkdir(exist_ok=True)
STATIC = BASE / "static"
DB_PATH = DATA / "hin.db"

# общий ключ между сервером и ботом; пустой - бот-эндпоинты выключены
BOT_KEY = os.environ.get("HIN_BOT_KEY", "")
BOT_USERNAME = os.environ.get("HIN_BOT_USERNAME", "your_bot")

START_COINS = 20
MAX_UPLOAD = 5 * 1024 * 1024
MAX_VIDEO = 20 * 1024 * 1024

# цена в копейках, монеты начисляет сервер (боту на слово не верим)
COIN_PACKS = [
    {"id": "p1", "coins": 100, "price": 9900, "title": "100 монет"},
    {"id": "p2", "coins": 300, "price": 24900, "title": "300 монет"},
    {"id": "p3", "coins": 800, "price": 59000, "title": "800 монет"},
]
# оплата Telegram Stars: цена в звёздах, монеты начисляет сервер
STAR_PACKS = [
    {"id": "s1", "coins": 100, "stars": 50, "title": "100 монет"},
    {"id": "s2", "coins": 300, "stars": 140, "title": "300 монет"},
    {"id": "s3", "coins": 800, "stars": 350, "title": "800 монет"},
]
DONATE_AMOUNTS = [10000, 30000, 50000]  # копейки
