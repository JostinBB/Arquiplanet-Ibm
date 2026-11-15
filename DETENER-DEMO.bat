@echo off
setlocal EnableExtensions
title Arquiplanet Costos - Detener demo
cd /d "%~dp0"

set "DOCKER_EXE=docker"
where docker >nul 2>&1
if errorlevel 1 (
  set "DOCKER_EXE=%LOCALAPPDATA%\Programs\DockerDesktop\resources\bin\docker.exe"
  if not exist "%DOCKER_EXE%" (
    echo No se encontro Docker Desktop. No se realizo ningun cambio.
    pause
    exit /b 1
  )
)

"%DOCKER_EXE%" info >nul 2>&1
if errorlevel 1 (
  echo Docker Desktop no esta disponible. No se realizo ningun cambio.
  pause
  exit /b 1
)

echo Deteniendo servicios de la demo...
"%DOCKER_EXE%" compose stop
if errorlevel 1 (
  echo No se pudieron detener los servicios. Revisa Docker Desktop.
  pause
  exit /b 1
)

echo Demo detenida. La base de datos y los archivos del proyecto se conservaron.
exit /b 0
