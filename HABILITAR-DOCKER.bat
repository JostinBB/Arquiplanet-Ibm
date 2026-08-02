@echo off
setlocal
title Habilitar requisitos de Docker Desktop

fltmc >nul 2>&1
if errorlevel 1 (
  echo Solicitando permisos de administrador...
  powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)

echo.
echo Habilitando Windows Subsystem for Linux...
dism.exe /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart
set "dism_code=%errorlevel%"
if "%dism_code%"=="0" goto :wsl_ok
if "%dism_code%"=="3010" goto :wsl_ok
goto :error

:wsl_ok

echo.
echo Habilitando Virtual Machine Platform...
dism.exe /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart
set "dism_code=%errorlevel%"
if "%dism_code%"=="0" goto :vmp_ok
if "%dism_code%"=="3010" goto :vmp_ok
goto :error

:vmp_ok

echo.
echo ============================================================
echo LISTO: los requisitos de Docker quedaron habilitados.
echo Reinicia Windows y luego abre Docker Desktop.
echo ============================================================
pause
exit /b 0

:error
echo.
echo No se pudo completar la configuracion. Codigo: %dism_code%
echo Comparte una foto de esta ventana para revisar el error.
pause
exit /b %dism_code%
