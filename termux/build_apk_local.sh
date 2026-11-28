#!/data/data/com.termux/files/usr/bin/bash
# Сборка APK целиком на телефоне в Termux, с настоящим Android SDK (без компьютера и без GitHub).
# ВНИМАНИЕ: это экспериментальный путь. Он тяжёлый (нужно около 3 ГБ свободного места, 3 ГБ ОЗУ и 15-40 минут)
# и зависит от версий пакетов Termux. Если не получится, используйте termux/build_apk.sh (сборка на GitHub).
#
#   bash termux/build_apk_local.sh https://мой-адрес            - Хин-мир
#   bash termux/build_apk_local.sh https://мой-адрес student    - РКШ: student, teacher или admin (запускать из папки rksh)
set -e
URL="${1:-}"
FLAVOR="${2:-}"
cd "$(dirname "$0")/.."
[ -d android ] || { echo "Не найдена папка android. Запускайте скрипт из папки проекта."; exit 1; }

echo "1/6 Устанавливаю Java, aapt2 и утилиты..."
pkg update -y
pkg install -y openjdk-17 aapt2 wget unzip

SDK="$HOME/android-sdk"
GRADLE_DIR="$HOME/gradle-8.7"
export ANDROID_HOME="$SDK" ANDROID_SDK_ROOT="$SDK"
export JAVA_HOME="$PREFIX/lib/jvm/java-17-openjdk"

if [ ! -d "$SDK/cmdline-tools/latest" ]; then
  echo "2/6 Скачиваю инструменты Android SDK..."
  mkdir -p "$SDK/cmdline-tools" && cd "$SDK/cmdline-tools"
  wget -q --show-progress -O ct.zip https://dl.google.com/android/repository/commandlinetools-linux-11076708_latest.zip
  unzip -q ct.zip && mv cmdline-tools latest && rm ct.zip
  cd - >/dev/null
fi
if [ ! -d "$SDK/platforms/android-34" ]; then
  echo "3/6 Принимаю лицензии и скачиваю платформу Android 34..."
  yes | "$SDK/cmdline-tools/latest/bin/sdkmanager" --licenses >/dev/null || true
  "$SDK/cmdline-tools/latest/bin/sdkmanager" "platforms;android-34" "build-tools;34.0.0"
fi
if [ ! -d "$GRADLE_DIR" ]; then
  echo "4/6 Скачиваю Gradle 8.7..."
  wget -q --show-progress -O /tmp/gradle.zip https://services.gradle.org/distributions/gradle-8.7-bin.zip
  unzip -q /tmp/gradle.zip -d "$HOME" && rm /tmp/gradle.zip
fi

echo "sdk.dir=$SDK" > android/local.properties

echo "5/6 Собираю приложение (долго, не закрывайте Termux; можно включить «Не выключать экран»)..."
TASK="assembleDebug"; OUTDIR="android/app/build/outputs/apk/debug"
if [ -n "$FLAVOR" ]; then
  CAP="$(echo "$FLAVOR" | sed 's/./\U&/')"
  TASK="assemble${CAP}Debug"; OUTDIR="android/app/build/outputs/apk/$FLAVOR/debug"
fi
ARGS=(-p android "$TASK" --no-daemon -Dorg.gradle.jvmargs=-Xmx1200m
  -Pandroid.aapt2FromMavenOverride="$PREFIX/bin/aapt2")
[ -n "$URL" ] && ARGS+=(-PserverUrl="$URL")
"$GRADLE_DIR/bin/gradle" "${ARGS[@]}"

echo "6/6 Готово."
APK="$(ls "$OUTDIR"/*.apk | head -n1)"
mkdir -p out && cp "$APK" out/
echo "APK: $(pwd)/out/$(basename "$APK")"
cp "$APK" ~/storage/downloads/ 2>/dev/null && echo "Копия в «Загрузки»." || echo "Чтобы копия попадала в «Загрузки», один раз выполните: termux-setup-storage"
command -v termux-open >/dev/null && termux-open "$APK" || true
