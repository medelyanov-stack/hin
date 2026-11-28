#!/data/data/com.termux/files/usr/bin/bash
# Установка сервера Хин-мир на телефон в Termux. Выполните один раз:  bash termux/install.sh
set -e
cd "$(dirname "$0")/.."
echo "Обновляю пакеты Termux..."
pkg update -y
pkg install -y python python-cryptography
pip install --upgrade pip
pip install flask requests waitress
touch .env
echo
echo "Готово. Запуск сервера и бота:  bash termux/start.sh"
echo "Токен бота (необязательно) впишите в файл .env строкой  HIN_BOT_TOKEN=123:ABC"
