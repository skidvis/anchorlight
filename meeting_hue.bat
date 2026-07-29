@echo off
REM meeting_hue.bat
REM
REM Launcher for Task Scheduler. Point the task's "Program" at the full path of
REM this file and leave BOTH "Arguments" and "Start in" EMPTY -- the cd below
REM sets the working directory itself, which avoids the two most common Task
REM Scheduler errors ("directory name is invalid" and the Microsoft Store
REM pythonw.exe alias being unreadable).
REM
REM Output is appended to meeting_hue.log in this folder.

cd /d "%~dp0"

REM If "python" is not on PATH, replace it below with a full path, e.g.
REM   set PY="C:\Users\you\AppData\Local\Programs\Python\Python312\python.exe"
set PY=python

echo. >> meeting_hue.log
echo === launcher started %DATE% %TIME% === >> meeting_hue.log

%PY% meeting_hue.py >> meeting_hue.log 2>&1

echo === exited with code %ERRORLEVEL% === >> meeting_hue.log
