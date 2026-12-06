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
if not exist "launcher\Launcher.cs" (
    echo [ERROR] missing launcher\Launcher.cs
    exit /b 1
)

set "CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" set "CSC=%WINDIR%\Microsoft.NET\Framework\v4.0.30319\csc.exe"
if not exist "%CSC%" (
    echo [ERROR] .NET Framework csc.exe not found
    exit /b 1
)

echo [1/4] Building onedir payload...
python -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onedir ^
    --windowed ^
    --name Xiangqi-Windows-x64 ^
    --icon "%CD%\build\xiangqi.ico" ^
    --manifest "%CD%\build\xiangqi.manifest" ^
    --add-data "%CD%\assets;assets" ^
    --specpath "build" ^
    --workpath "build\pyi" ^
    --distpath "dist" ^
    main.py
if errorlevel 1 exit /b 1

rem Never ship local config/records inside the payload.
if exist "dist\Xiangqi-Windows-x64\config" rmdir /s /q "dist\Xiangqi-Windows-x64\config"
if exist "dist\Xiangqi-Windows-x64\records" rmdir /s /q "dist\Xiangqi-Windows-x64\records"

echo [2/4] Packing payload...
if exist "dist\Xiangqi-Windows-x64.zip" del /q "dist\Xiangqi-Windows-x64.zip"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
    "Compress-Archive -Path 'dist\Xiangqi-Windows-x64\*' -DestinationPath 'dist\Xiangqi-Windows-x64.zip' -Force"
if errorlevel 1 exit /b 1

echo [3/4] Building single-file launcher...
"%CSC%" /nologo /target:winexe /platform:anycpu /optimize+ ^
    /out:"dist\Xiangqi.exe" ^
    /win32icon:"build\xiangqi.ico" ^
    /win32manifest:"build\xiangqi.manifest" ^
    /resource:"%CD%\dist\Xiangqi-Windows-x64.zip",payload.zip ^
    /r:System.IO.Compression.dll ^
    /r:System.IO.Compression.FileSystem.dll ^
    /r:System.Windows.Forms.dll ^
    "launcher\Launcher.cs"
if errorlevel 1 exit /b 1

echo [4/4] Done.
echo.
echo Single file: dist\Xiangqi.exe
echo First run extracts to Xiangqi_runtime next to it; config/records live there.
