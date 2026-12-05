
@echo off
setlocal

cd /d "%~dp0"

set "BLENDER=blender.exe"
set "SCRIPT=%~dp0blender\create_scene_and_export.py"
set "PROJECT=%~dp0blender\printer_scene.blend"

echo ==========================================
echo Generating printer scene
echo ==========================================

if not exist "%~dp0output" mkdir "%~dp0output"

"%BLENDER%" --background --python "%SCRIPT%"

if errorlevel 1 (
    echo.
    echo ERROR: Scene generation failed.
    pause
    exit /b 1
)

if not exist "%PROJECT%" (
    echo.
    echo ERROR: Blender project was not generated.
    pause
    exit /b 1
)

echo.
echo ==========================================
echo Generation completed successfully
echo ==========================================
echo.
echo Blender project: %PROJECT%
echo Output directory: %~dp0output

echo.
echo Opening Blender...

"%BLENDER%" "%PROJECT%"

