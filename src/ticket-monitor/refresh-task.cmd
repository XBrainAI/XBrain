@echo off
rem SPEC-068 ticket monitor scheduled-task wrapper (ASCII only).
set "BASE=D:\data\wy25311753\workspace\git\github\XBrain\home\src\ticket-monitor"
set "PYEXE=C:\Users\km\AppData\Local\Programs\Python\Python313\python.exe"
if not exist "%PYEXE%" set "PYEXE=python"
if "%~1"=="" (set "ARGS=--daily --notify") else (set "ARGS=%*")
cd /d "%BASE%"
"%PYEXE%" -X utf8 refresh.py %ARGS% >> "%BASE%\refresh.log" 2>&1
exit /b %ERRORLEVEL%
