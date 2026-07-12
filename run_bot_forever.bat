@echo off
title PostGenie Bot
cd /d C:\Users\Lenovo\postcraft-bot

:loop
echo [%DATE% %TIME%] Starting bot...
call venv\Scripts\activate.bat
python main.py
echo [%DATE% %TIME%] Bot exited. Restarting in 5 seconds...
timeout /t 5 /nobreak
goto loop
