#!/data/data/com.termux/files/usr/bin/bash
# Запуск сервера и бота одной командой:  bash termux/start.sh
cd "$(dirname "$0")/.."
# телефон не должен засыпать вместе с сервером (нужен пакет Termux:API не обязателен)
command -v termux-wake-lock >/dev/null && termux-wake-lock
exec python run.py
