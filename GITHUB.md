# Как открыть сайт всем через GitHub

> Самый быстрый путь уже готов: двойной щелчок по **`ОПУБЛИКОВАТЬ.bat`** — он сам
> отправит код в ваш репозиторий на GitHub (нужно один раз создать аккаунт на github.com).

GitHub Pages умеет только статические файлы (HTML/CSS/JS) и **не запускает Python/Flask/базу**.
Поэтому «живой» сайт с аккаунтами и чатом живёт на сервере, а GitHub помогает его запустить и раздать.

Три пути, от простого к постоянному:

---

## 1. GitHub Codespaces — быстрая публичная ссылка (демо)

В репозитории уже лежит `.devcontainer/devcontainer.json`: он сам ставит Python и зависимости
и пробрасывает порт 5000. Осталось два клика:

1. Репозиторий → **Code → Codespaces → Create codespace** (ждём 1–2 минуты).
2. В терминале Codespaces выполните: `python run.py`
3. Вкладка **Ports** → у порта 5000 нажмите правой кнопкой → **Port Visibility → Public**.
   Появится адрес вида `https://имя-5000.app.github.dev` — его можно раздать всем.

Ограничения: бесплатно ~120 ядро-часов в месяц (двухъядерный = ~60 ч), репозиторий для
публичного порта должен быть **публичным**, после остановки Codespaces адрес пропадает.

---

## 2. GitHub Pages — только страница-визитка

Workflow `.github/workflows/pages.yml` выкладывает папку `site/` на Pages.

1. Залейте проект на GitHub.
2. Репозиторий → **Settings → Pages → Source: GitHub Actions**.
3. Сайт-визитка: `https://ВАШ_ЛОГИН.github.io/hin-world/`.

В файле `site/config.js` укажите `app` (адрес настоящего сервера), чтобы кнопки вели на него.

---

## 3. Бесплатный хостинг + деплой из GitHub — работает всегда

Сервер крутится на Render/Fly, GitHub Actions обновляет его при каждом `git push`.

- **Render:** render.com → **New → Blueprint** → выберите репозиторий (файл `render.yaml` уже готов).
  Все заходят на `https://hin-world.onrender.com`. Бесплатно, но сайт засыпает без посетителей,
  а диск для базы платный (~$0.25/мес).
- **Fly.io:** `fly launch --copy-config`, `fly volumes create hin_data --size 1`,
  `fly secrets set HIN_SECRET=... HIN_ADMIN_LOGIN=... HIN_ADMIN_PASSWORD=...` (см. `fly.toml`).

Автодеплой включается переменной репозитория `DEPLOY_TARGET` = `fly` (или `vps`) — см. `.github/workflows/deploy.yml`.

---

## 4. Раздать APK и EXE через GitHub Releases

Workflows `android.yml` и `windows.yml` собирают APK и EXE. Сборка по тегу кладёт файлы в Releases:

```
git tag v1.0 && git push --tags
```

После этого во вкладке **Releases** появятся `HinWorld.apk` и `HinWorld.exe` — скачать сможет любой.

---

**Рекомендация:** для постоянной публичной работы — вариант 3 (Render/Fly), для быстрой демонстрации — вариант 1 (Codespaces).
