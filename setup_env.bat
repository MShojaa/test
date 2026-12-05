
@echo off
setlocal EnableExtensions

cd /d "%~dp0"

set "VENV_DIR=%~dp0.venv"
set "PYTHON_VERSION=3.15"

echo ==========================================
echo   Printer Lottie - Python Environment
echo ==========================================
echo.

REM Check Python 3.15
py -%PYTHON_VERSION% --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python %PYTHON_VERSION% is not installed.
    echo Install Python 3.15 and enable the Python Launcher.
    pause
    exit /b 1
)

REM Create virtual environment if necessary
if not exist "%VENV_DIR%\Scripts\python.exe" (
    echo Creating virtual environment...
    py -%PYTHON_VERSION% -m venv "%VENV_DIR%"
    if errorlevel 1 goto :error
) else (
    echo Existing virtual environment found.
)

set "PYTHON=%VENV_DIR%\Scripts\python.exe"

REM Upgrade pip tooling
echo.
echo Updating pip...
"%PYTHON%" -m pip install --upgrade pip setuptools wheel
if errorlevel 1 goto :error

REM Install project dependencies
if not exist "requirements.txt" (
    echo ERROR: requirements.txt was not found.
    goto :error
)

echo.
echo Installing project requirements...
"%PYTHON%" -m pip install --prefer-binary -r requirements.txt
if errorlevel 1 goto :error

REM Verify installations
echo.
echo Verifying dependencies...

"%PYTHON%" -c "import lottie; import PIL; import rlottie_python"
if errorlevel 1 goto :error

echo.
echo ==========================================
echo Environment created successfully!
echo ==========================================
echo.
echo Python: %PYTHON%
echo.
echo To activate manually:
echo   .venv\Scripts\activate.bat
echo.

.venv\Scripts\activate.bat

pause
exit /b 0

:error
echo.
echo ==========================================
echo ERROR: Environment setup failed.
echo ==========================================
pause
exit /b 1
