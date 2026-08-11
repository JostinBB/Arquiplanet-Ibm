[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$OutputDirectory
)

$ErrorActionPreference = "Stop"

function Test-FullyQualifiedFilePath([string]$PathValue) {
    try {
        $absoluteUri = [System.Uri]::new($PathValue, [System.UriKind]::Absolute)
        return $absoluteUri.IsFile -and [System.IO.Path]::IsPathRooted($PathValue)
    }
    catch {
        return $false
    }
}

function Get-AbsoluteDirectory([string]$PathValue, [string]$ParameterName) {
    if (-not (Test-FullyQualifiedFilePath $PathValue)) {
        throw "$ParameterName debe ser una ruta absoluta."
    }

    New-Item -ItemType Directory -Force -Path $PathValue | Out-Null
    return (Resolve-Path -LiteralPath $PathValue).Path
}

function Get-ComposeVolumeName {
    $config = docker compose config --format json | ConvertFrom-Json
    $volumeName = $config.volumes.project_files_data.name
    if ([string]::IsNullOrWhiteSpace($volumeName)) {
        throw "No se encontro el volumen project_files_data en Docker Compose."
    }
    return $volumeName
}

$backupParent = Get-AbsoluteDirectory $OutputDirectory "OutputDirectory"
$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$backupDirectory = Join-Path $backupParent "arquiplanet-backup-$timestamp"
New-Item -ItemType Directory -Path $backupDirectory | Out-Null

$databaseArchive = "postgres.dump"
$filesArchive = "project-files.tar.gz"
$manifestName = "manifest.json"
$dbContainer = (docker compose ps -q db).Trim()
$backendContainer = (docker compose ps -q backend).Trim()
if ([string]::IsNullOrWhiteSpace($dbContainer) -or [string]::IsNullOrWhiteSpace($backendContainer)) {
    throw "Inicia los servicios db y backend antes de crear un respaldo."
}

$volumeName = Get-ComposeVolumeName
$containerDumpPath = "/tmp/$databaseArchive"
$alembicVersion = (docker compose exec -T backend alembic current).Trim()
if ($LASTEXITCODE -ne 0) { throw "No se pudo consultar la version Alembic." }
$backendStopped = $false

try {
    docker compose stop backend
    if ($LASTEXITCODE -ne 0) { throw "No se pudo pausar backend para el respaldo." }
    $backendStopped = $true

    docker compose exec -T db sh -c "pg_dump -U `"`$POSTGRES_USER`" -d `"`$POSTGRES_DB`" -Fc -f $containerDumpPath"
    if ($LASTEXITCODE -ne 0) { throw "pg_dump fallo." }

    docker cp "${dbContainer}:$containerDumpPath" (Join-Path $backupDirectory $databaseArchive)
    if ($LASTEXITCODE -ne 0) { throw "No se pudo copiar el respaldo PostgreSQL." }

    docker run --rm -v "${volumeName}:/data/project-files:ro" -v "${backupDirectory}:/backup" alpine:3.20 `
        tar -czf "/backup/$filesArchive" -C /data/project-files .
    if ($LASTEXITCODE -ne 0) { throw "No se pudo respaldar el volumen project_files_data." }
}
finally {
    docker compose exec -T db rm -f $containerDumpPath | Out-Null
    if ($backendStopped) {
        docker compose up -d backend
        if ($LASTEXITCODE -ne 0) { throw "No se pudo reiniciar backend despues del respaldo." }
    }
}

$manifest = [ordered]@{
    created_at = (Get-Date).ToUniversalTime().ToString("o")
    alembic_version = $alembicVersion
    database_archive = $databaseArchive
    files_archive = $filesArchive
    project_files_volume = $volumeName
    sha256 = [ordered]@{
        $databaseArchive = (Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $backupDirectory $databaseArchive)).Hash
        $filesArchive = (Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $backupDirectory $filesArchive)).Hash
    }
}
$manifest | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $backupDirectory $manifestName) -Encoding utf8

Write-Host "Respaldo creado en: $backupDirectory"
