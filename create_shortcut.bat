@echo off
setlocal EnableDelayedExpansion
set "SCRIPT_DIR=%~dp0"
if "%SCRIPT_DIR:~-1%"=="\" set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"

set "SHORTCUT_NAME=MC Triangulation.lnk"
set "SCRIPT_ARGS=%SCRIPT_DIR%\main.py"
set "ICON_PATH=%SCRIPT_DIR%\thumbnail.ico"
set "TARGET_PATH="

where /q py.exe
if %errorlevel%==0 (
    set "TARGET_PATH=py.exe"
) else (
    where /q python.exe
    if %errorlevel%==0 (
        set "TARGET_PATH=python.exe"
    )
)

if not defined TARGET_PATH (
    if exist "%LocalAppData%\Programs\Python\Launcher\py.exe" set "TARGET_PATH=%LocalAppData%\Programs\Python\Launcher\py.exe"
)
if not defined TARGET_PATH (
    if exist "C:\Python313\python.exe" set "TARGET_PATH=C:\Python313\python.exe"
)
if not defined TARGET_PATH (
    if exist "C:\Python312\python.exe" set "TARGET_PATH=C:\Python312\python.exe"
)
if not defined TARGET_PATH (
    echo Could not find py.exe or python.exe. Make sure Python is installed.
    pause
    exit /b 1
)

set "VBS_FILE=%TEMP%\make_shortcut.vbs"
(
  echo Set ws = CreateObject^("WScript.Shell"^)
  echo Set sc = ws.CreateShortcut^(WScript.Arguments^(0^)^)
  echo sc.TargetPath = WScript.Arguments^(1^)
  echo sc.Arguments = Chr^(34^) ^& WScript.Arguments^(2^) ^& Chr^(34^)
  echo sc.WorkingDirectory = WScript.Arguments^(3^)
  echo sc.IconLocation = WScript.Arguments^(4^)
  echo sc.Save
) > "%VBS_FILE%"

set "LOCAL_DESKTOP=%USERPROFILE%\Desktop"
call :MakeShortcut "%LOCAL_DESKTOP%"

for %%D in (
    "%OneDrive%\Desktop"
    "%OneDriveConsumer%\Desktop"
    "%OneDriveCommercial%\Desktop"
    "%USERPROFILE%\OneDrive\Desktop"
) do (
    if not "%%~D"=="\Desktop" (
        if exist "%%~D" (
            if /I not "%%~fD"=="%LOCAL_DESKTOP%" (
                call :MakeShortcut "%%~fD"
            )
        )
    )
)

del "%VBS_FILE%" >nul 2>&1
echo Done! Launcher target: %TARGET_PATH%
pause
exit /b 0

:MakeShortcut
set "DEST_DIR=%~1"
set "LNK_PATH=%DEST_DIR%\%SHORTCUT_NAME%"
cscript //nologo "%VBS_FILE%" "%LNK_PATH%" "%TARGET_PATH%" "%SCRIPT_ARGS%" "%SCRIPT_DIR%" "%ICON_PATH%"
echo Created: "%LNK_PATH%"
exit /b 0