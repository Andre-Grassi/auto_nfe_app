@echo off
rem Roda a CLI direto do projeto. No app instalado, use cli\autonfe.exe
setlocal
set PYTHONDONTWRITEBYTECODE=1
"%~dp0.venv\Scripts\python.exe" "%~dp0src\autonfe.py" %*
