@echo off
setlocal
title Arquiplanet Costos - Iniciar demo
cd /d "%~dp0"

set "DOCKER_EXE=docker"
where docker >nul 2>&1
if errorlevel 1 (
  set "DOCKER_EXE=%LOCALAPPDATA%\Programs\DockerDesktop\resources\bin\docker.exe"
  if not exist "%DOCKER_EXE%" (
    echo No se encontro Docker. Instala Docker Desktop o ejecuta HABILITAR-DOCKER.bat.
    pause
    exit /b 1
  )
)

"%DOCKER_EXE%" info >nul 2>&1
if errorlevel 1 call :start_docker

if not exist ".env" if exist ".env.example" copy /y ".env.example" ".env" >nul

echo Iniciando Arquiplanet Costos...
"%DOCKER_EXE%" compose up -d --build
if errorlevel 1 goto :error

"%DOCKER_EXE%" compose ps
echo.
echo Demo lista en http://localhost:5173
start "" "http://localhost:5173"
exit /b 0

:start_docker
set "DOCKER_DESKTOP=%LOCALAPPDATA%\Programs\DockerDesktop\Docker Desktop.exe"
if not exist "%DOCKER_DESKTOP%" set "DOCKER_DESKTOP=%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
if not exist "%DOCKER_DESKTOP%" (
  echo Docker Desktop esta instalado, pero no se encontro su ejecutable.
  pause
  exit /b 1
)

echo Iniciando Docker Desktop...
start "" /min "%DOCKER_DESKTOP%"
for /l %%I in (1,1,30) do (
  "%DOCKER_EXE%" info >nul 2>&1
  if not errorlevel 1 goto :docker_ready
  ping 127.0.0.1 -n 3 >nul
)
echo Docker Desktop no respondio en aproximadamente 60 segundos.
pause
exit /b 1

:docker_ready
exit /b 0

:error
echo.
echo No se pudo iniciar la demo. Revisa el mensaje anterior.
pause
exit /b 1
