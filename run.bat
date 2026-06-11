@echo off
title BharatJobBot Controller
:menu
cls
echo ===================================================
echo               BHARATJOBBOT CONTROLLER
echo ===================================================
echo 1. Start Bot and Scheduler Service (Live Loop)
echo 2. Run All Scrapers Manually (Scrape Live Exams)
echo 3. View Scraper Health ^& Job Stats
echo 4. View Active Telegram Subscribers
echo 5. Search Jobs Database
echo 6. Exit
echo ===================================================
set /p opt="Enter your choice (1-6): "

if "%opt%"=="1" goto start_bot
if "%opt%"=="2" goto run_scrapers
if "%opt%"=="3" goto view_stats
if "%opt%"=="4" goto view_users
if "%opt%"=="5" goto search_jobs
if "%opt%"=="6" goto exit_app
goto menu

:start_bot
echo Starting bot and scheduler service...
.\venv\Scripts\python.exe main.py
pause
goto menu

:run_scrapers
echo Starting all scrapers to fetch live exam details...
.\venv\Scripts\python.exe main.py run-scraper all
pause
goto menu

:view_stats
.\venv\Scripts\python.exe main.py stats
pause
goto menu

:view_users
.\venv\Scripts\python.exe main.py users
pause
goto menu

:search_jobs
set /p kw="Enter search keyword: "
.\venv\Scripts\python.exe main.py search --keyword "%kw%"
pause
goto menu

:exit_app
echo Goodbye!
exit
