@echo off
rem Double-click to start the CitySignal Streamlit app (app.py).
rem Works on any Windows computer with Python installed. The first run creates this
rem computer's own environment under %LOCALAPPDATA%\CitySignal\app and installs
rem requirements.txt; later runs start straight away.
setlocal
title CitySignal
cd /d "%~dp0"

rem 1) Reuse an environment inside the project folder only if it really works here.
rem    (Environments copied from another computer point at that computer's Python.)
for %%V in (".venv" ".venv_local") do (
    "%~dp0%%~V\Scripts\python.exe" -c "import streamlit" >nul 2>nul && (
        set "PY=%~dp0%%~V\Scripts\python.exe"
        goto run
    )
)

rem 2) Otherwise use this computer's own environment, kept outside the project folder
rem    so copying or zipping the project never carries a broken environment along.
if not defined LOCALAPPDATA set "LOCALAPPDATA=%USERPROFILE%\AppData\Local"
set "VENV=%LOCALAPPDATA%\CitySignal\app\.venv"
set "PY=%VENV%\Scripts\python.exe"
"%PY%" -c "import streamlit" >nul 2>nul
if not errorlevel 1 goto run

rem Rebuild it if it exists but no longer runs (for example Python was reinstalled).
if exist "%VENV%" (
    "%PY%" -m pip --version >nul 2>nul
    if errorlevel 1 rmdir /s /q "%VENV%"
)
if not exist "%PY%" (
    call :create
    if errorlevel 1 goto nopython
)

echo Installing CitySignal requirements (this takes a few minutes)...
"%PY%" -m pip install --disable-pip-version-check --upgrade pip
"%PY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
"%PY%" -c "import streamlit" >nul 2>nul
if errorlevel 1 goto failed

:run
"%PY%" -c "import streamlit_cookies_controller" >nul 2>nul
if errorlevel 1 (
    echo Installing browser sign-in persistence support...
    "%PY%" -m pip install --disable-pip-version-check "streamlit-cookies-controller>=0.0.4,<0.1"
    if errorlevel 1 goto failed
)
echo Starting CitySignal at http://localhost:8501  (close this window to stop it)
"%PY%" -m streamlit run app.py
if errorlevel 1 goto failed
goto :eof

:create
echo Setting up CitySignal on this computer for the first time...
rem Try the Python launcher first (3.13, then any Python 3), then python on PATH.
call :trybase py -3.13 && exit /b 0
call :trybase py -3 && exit /b 0
call :trybase python && exit /b 0
exit /b 1

:trybase
%* -m venv "%VENV%" >nul 2>nul
"%PY%" -m pip --version >nul 2>nul && exit /b 0
if exist "%VENV%" rmdir /s /q "%VENV%"
exit /b 1

:nopython
echo.
echo Could not find a working Python on this computer.
echo Install Python 3.13 from https://www.python.org (tick "Add python.exe to PATH"),
echo then double-click this file again.
pause
goto :eof

:failed
echo.
echo CitySignal stopped with an error. See the messages above.
pause
