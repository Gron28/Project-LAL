@echo off
rem A double click on this file installs LAL, with Air inside. It says what it makes and asks before it does.
call "%~dp0lal.cmd" version >nul 2>nul
if not errorlevel 3 goto install
where winget >nul 2>nul || goto install
choice /c yn /m "LAL needs Python. Install it now with winget, which belongs to Windows (about 30 MB)"
if errorlevel 2 goto install
winget install --exact --id Python.Python.3.14 --source winget --scope user
:install
call "%~dp0lal.cmd" install %*
if "%~1"=="" pause
