@echo off
title Backer
cd /d "%~dp0"
set "PY="
set "PYARGS="

rem 1) Python launcher (comes with python.org installs)
where py >nul 2>nul
if not errorlevel 1 (
  py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>nul
  if not errorlevel 1 (
    set "PY=py"
    set "PYARGS=-3"
  )
)

rem 2) python on PATH (skips the Microsoft Store placeholder, which fails this check)
if not defined PY (
  python -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>nul
  if not errorlevel 1 set "PY=python"
)

rem 3) Anaconda / Miniconda / common install folders
if not defined PY for %%P in (
  "%USERPROFILE%\anaconda3\python.exe"
  "%USERPROFILE%\miniconda3\python.exe"
  "%LOCALAPPDATA%\anaconda3\python.exe"
  "%LOCALAPPDATA%\miniconda3\python.exe"
  "%ProgramData%\anaconda3\python.exe"
  "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
  "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
  "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
  "%LOCALAPPDATA%\Programs\Python\Python310\python.exe"
) do (
  if not defined PY if exist %%P set "PY=%%~P"
)

if not defined PY (
  echo.
  echo   Backer needs Python, and it isn't installed yet.
  echo.
  echo   1. A download page is opening now. Click the big yellow "Download Python" button.
  echo   2. Run the installer. On the first screen, TICK "Add python.exe to PATH".
  echo   3. Click "Install Now", wait for it to finish.
  echo   4. Double-click "Start Backer" again.
  echo.
  start "" "https://www.python.org/downloads/windows/"
  pause
  exit /b 1
)

rem Quiet mode (desktop shortcut / start with Windows): run without a console window
if /i "%~1"=="--quiet" goto quiet

"%PY%" %PYARGS% -m app.server
if errorlevel 1 (
  echo.
  echo   Backer stopped with an error. The message above says why.
  pause
)
exit /b 0

:quiet
set "PYW=%PY%"
if /i "%PY%"=="py" set "PYW=pyw"
if /i "%PY%"=="python" set "PYW=pythonw"
set "PYW=%PYW:python.exe=pythonw.exe%"
start "" "%PYW%" %PYARGS% -m app.server %2
exit /b 0
