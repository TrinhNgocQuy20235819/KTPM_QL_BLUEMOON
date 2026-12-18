@echo off
chcp 65001 > nul
cd /d "%~dp0"
title Blue Moon - Cong cu dan
echo Mo trinh duyet tai http://127.0.0.1:8001
where py > nul 2>&1
if errorlevel 1 (
    python server.py --demo
) else (
    py server.py --demo
)
pause
