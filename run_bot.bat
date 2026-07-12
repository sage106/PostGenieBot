@echo off
title PostGenie Telegram Bot

:start
echo [%date% %time%] Starting Telegram bot...
cd /d C:\Users\Lenovo\postcraft-bot
call venv\Scripts\activate
python main.py
echo [%date% %time%] Bot crashed or stopped. Restarting in 5 seconds...
timeout /t 5
goto start
