@echo off
setlocal
cd /d "%~dp0"

if not exist "build" mkdir "build"
if not exist "build\xiangqi.ico" (
    echo [ERROR] missing build\xiangqi.ico
    exit /b 1
)
if not exist "build\xiangqi.manifest" (
    echo [ERROR] missing build\xiangqi.manifest
    exit /b 1
)

python -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onedir ^
    --windowed ^
    --name Xiangqi ^
    --icon "build\xiangqi.ico" ^
    --manifest "build\xiangqi.manifest" ^
    --add-data "assets;assets" ^
    --specpath "build" ^
    --workpath "build\pyi" ^
    --distpath "dist" ^
    main.py

if errorlevel 1 exit /b 1

echo.
echo Built: dist\Xiangqi\Xiangqi.exe
echo Copy the whole dist\Xiangqi folder when distributing.
