@echo off
where py >nul 2>nul && (py -3 "%~dp0capture.py") || (python "%~dp0capture.py")
pause
