@echo off
rem Double-click to run the Homenet home network check-up (if you have Python but not the .exe).
cd /d "%~dp0"
set TOOL=homenet.pyz
if not exist "%TOOL%" set TOOL=homenet.py
where py >nul 2>nul && (py "%TOOL%" & goto :eof)
where python >nul 2>nul && (python "%TOOL%" & goto :eof)
echo Python isnt installed. Use Homenet.exe instead, or install Python from python.org.
pause
