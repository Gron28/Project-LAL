@echo off
rem Starts LAL Air from any folder, with the first Python that is new enough. Nothing has to be installed for it.
setlocal DisableDelayedExpansion
set "fits=import sys; sys.exit(sys.version_info < (3, 11))"
set "python="
rem Full paths from the search path: by its name alone, Windows would first start a python.exe that lies in the current folder.
for %%p in (python.exe py.exe python3.exe python.bat) do (
    if not defined python if not "%%~$PATH:p"=="" call "%%~$PATH:p" -ISc "%fits%" >nul 2>nul && set python="%%~$PATH:p"
)
rem A Python that was installed a moment ago is not yet in the search path of windows that were open before.
for /d %%d in ("%LOCALAPPDATA%\Programs\Python\Python3*" "%ProgramFiles%\Python3*") do (
    if not defined python "%%~d\python.exe" -ISc "%fits%" >nul 2>nul && set python="%%~d\python.exe"
)
set given=%1
if not defined python (
    echo LAL Air needs Python 3.11 or newer, and none was found. Get it from https://www.python.org/downloads/ >&2
    if not defined given pause
    exit /b 3
)
rem The jump to nowhere ends this file but not this line. So Ctrl+C reaches only LAL Air, and Windows does not ask about a "batch job".
endlocal & goto nowhere 2>nul || %python% "%~dp0src\start.py" %*
