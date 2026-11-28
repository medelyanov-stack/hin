#!/data/data/com.termux/files/usr/bin/bash
# Сборка APK прямо с телефона, без компьютера.
# Само приложение собирает бесплатный сервер GitHub (Actions), а Termux запускает сборку и скачивает готовый APK.
# Нужно один раз: аккаунт GitHub и репозиторий с этим проектом (см. ИНСТРУКЦИЯ.md, раздел 2).
#   bash termux/build_apk.sh                      - приложение спросит адрес сервера при первом запуске
#   bash termux/build_apk.sh https://мой-адрес    - адрес будет вшит в приложение
set -e
cd "$(dirname "$0")/.."
URL="${1:-}"
if ! command -v gh >/dev/null; then
  echo "Устанавливаю GitHub CLI..."
  pkg update -y && pkg install -y gh
fi
if ! gh auth status >/dev/null 2>&1; then
  echo "Войдите в GitHub: выберите GitHub.com, HTTPS, вход через браузер (код покажется на экране)."
  gh auth login
fi
WF="android.yml"
echo "Запускаю сборку..."
if [ -n "$URL" ]; then gh workflow run "$WF" -f server_url="$URL"; else gh workflow run "$WF"; fi
sleep 8
RUN=$(gh run list --workflow "$WF" --limit 1 --json databaseId --jq '.[0].databaseId')
echo "Сборка №$RUN идёт, обычно 4-8 минут. Жду..."
gh run watch "$RUN" --exit-status
rm -rf apk-out && mkdir apk-out
gh run download "$RUN" -n HinWorld-apk -D apk-out
echo
echo "Готово: $(pwd)/apk-out/HinWorld.apk"
cp apk-out/HinWorld.apk ~/storage/downloads/HinWorld.apk 2>/dev/null && echo "Копия в папке «Загрузки»." || echo "Чтобы копия попадала в «Загрузки», один раз выполните: termux-setup-storage"
command -v termux-open >/dev/null && termux-open apk-out/HinWorld.apk || true
