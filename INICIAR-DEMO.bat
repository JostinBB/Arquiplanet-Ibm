@echo off
setlocal EnableExtensions EnableDelayedExpansion
title Arquiplanet Costos - Iniciar demo
cd /d "%~dp0"

set "MAX_DOCKER_ATTEMPTS=60"
set "MAX_HEALTH_ATTEMPTS=60"
set "DOCKER_EXE=docker"

where docker >nul 2>&1
if errorlevel 1 (
  set "DOCKER_EXE=%LOCALAPPDATA%\Programs\DockerDesktop\resources\bin\docker.exe"
  if not exist "%DOCKER_EXE%" (
    echo No se encontro Docker. Instala Docker Desktop o ejecuta HABILITAR-DOCKER.bat.
    goto :error
  )
)

"%DOCKER_EXE%" info >nul 2>&1
if errorlevel 1 (
  call :start_docker
  if errorlevel 1 goto :error
)

if not exist ".env" if exist ".env.example" copy /y ".env.example" ".env" >nul

echo.
echo Creando o actualizando servicios de Arquiplanet Costos...
"%DOCKER_EXE%" compose up -d --build
if errorlevel 1 goto :error

call :wait_for_health
if errorlevel 1 goto :error

call :ensure_schema
if errorlevel 1 goto :error

echo.
echo Servicios saludables y base de datos en 0011 (head).
echo Demo lista en http://localhost:5173
start "" "http://localhost:5173"
exit /b 0

:start_docker
set "DOCKER_DESKTOP=%LOCALAPPDATA%\Programs\DockerDesktop\Docker Desktop.exe"
if not exist "%DOCKER_DESKTOP%" set "DOCKER_DESKTOP=%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
if not exist "%DOCKER_DESKTOP%" (
  echo Docker Desktop esta instalado, pero no se encontro su ejecutable.
  exit /b 1
)

echo Iniciando Docker Desktop...
start "" /min "%DOCKER_DESKTOP%"
for /l %%I in (1,1,%MAX_DOCKER_ATTEMPTS%) do (
  "%DOCKER_EXE%" info >nul 2>&1
  if not errorlevel 1 exit /b 0
  ping 127.0.0.1 -n 3 >nul
)
echo Docker Desktop no respondio en aproximadamente 120 segundos.
exit /b 1

:wait_for_health
echo Esperando healthchecks de base de datos, backend y frontend...
for /l %%I in (1,1,%MAX_HEALTH_ATTEMPTS%) do (
  set "ALL_HEALTHY=1"
  for %%S in (db backend frontend) do (
    set "CONTAINER_ID="
    for /f "usebackq delims=" %%C in (`"%DOCKER_EXE%" compose ps -q %%S`) do set "CONTAINER_ID=%%C"
    if not defined CONTAINER_ID (
      set "ALL_HEALTHY=0"
    ) else (
      set "SERVICE_HEALTH="
      for /f "usebackq delims=" %%H in (`"%DOCKER_EXE%" inspect --format={{.State.Health.Status}} !CONTAINER_ID!`) do set "SERVICE_HEALTH=%%H"
      if /I not "!SERVICE_HEALTH!"=="healthy" set "ALL_HEALTHY=0"
    )
  )
  if "!ALL_HEALTHY!"=="1" exit /b 0
  ping 127.0.0.1 -n 3 >nul
)

echo Los servicios no alcanzaron estado saludable a tiempo.
"%DOCKER_EXE%" compose ps
"%DOCKER_EXE%" compose logs --tail=80
exit /b 1

:ensure_schema
set "MIGRATION_STATUS="
for /f "usebackq delims=" %%M in (`"%DOCKER_EXE%" compose exec -T backend alembic current 2^>^&1`) do set "MIGRATION_STATUS=%%M"
echo !MIGRATION_STATUS! | findstr /C:"0011 (head)" >nul
if not errorlevel 1 goto :seed_catalogs

echo Aplicando migraciones pendientes...
"%DOCKER_EXE%" compose exec -T backend alembic upgrade head
if errorlevel 1 exit /b 1

set "MIGRATION_STATUS="
for /f "usebackq delims=" %%M in (`"%DOCKER_EXE%" compose exec -T backend alembic current 2^>^&1`) do set "MIGRATION_STATUS=%%M"
echo !MIGRATION_STATUS! | findstr /C:"0011 (head)" >nul
if errorlevel 1 (
  echo La base de datos no quedo en 0011 (head).
  exit /b 1
)

:seed_catalogs
echo Sembrando catalogos idempotentes...
"%DOCKER_EXE%" compose exec -T backend python -m app.core.seed
if errorlevel 1 exit /b 1
exit /b 0

:error
echo.
echo No se pudo iniciar la demo. Se conservaron los datos existentes.
pause
exit /b 1
