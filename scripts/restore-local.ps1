[CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = "High")]
param(
    [Parameter(Mandatory = $true)]
    [string]$BackupDirectory,
    [switch]$Force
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

function Get-ExistingAbsoluteDirectory([string]$PathValue, [string]$ParameterName) {
    if (-not (Test-FullyQualifiedFilePath $PathValue)) {
        throw "$ParameterName debe ser una ruta absoluta."
    }
    if (-not (Test-Path -LiteralPath $PathValue -PathType Container)) {
        throw "$ParameterName no existe o no es una carpeta."
    }
    return (Resolve-Path -LiteralPath $PathValue).Path
}

function Get-ComposeVolumeName {
    $config = docker compose config --format json | ConvertFrom-Json
    $volumeName = $config.volumes.project_files_data.name
    if ([string]::IsNullOrWhiteSpace($volumeName) -or
        $volumeName -notmatch '^[a-zA-Z0-9_.-]+$') {
        throw "No se encontro un volumen project_files_data valido en Docker Compose."
    }
    return $volumeName
}

function Get-SafeArchivePath(
    [string]$Directory,
    [string]$ArchiveName,
    [string]$ExpectedName
) {
    if ([string]::IsNullOrWhiteSpace($ArchiveName) -or
        $ArchiveName -cne $ExpectedName -or
        $ArchiveName -notmatch '^[a-zA-Z0-9._-]+$' -or
        [System.IO.Path]::GetFileName($ArchiveName) -ne $ArchiveName) {
        throw "El manifiesto contiene un nombre de archivo invalido."
    }
    $path = Join-Path $Directory $ArchiveName
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Falta el archivo requerido: $ArchiveName"
    }
    return $path
}

function Assert-Sha256([string]$PathValue, [string]$ExpectedHash) {
    if ([string]::IsNullOrWhiteSpace($ExpectedHash) -or
        $ExpectedHash -notmatch '^[a-fA-F0-9]{64}$') {
        throw "El manifiesto contiene un checksum invalido."
    }
    $actualHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $PathValue).Hash
    if ($actualHash -ne $ExpectedHash) {
        throw "Checksum invalido para $(Split-Path -Leaf $PathValue)."
    }
}

$backupRoot = Get-ExistingAbsoluteDirectory $BackupDirectory "BackupDirectory"
$manifestPath = Join-Path $backupRoot "manifest.json"
if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) {
    throw "No se encontro manifest.json en el respaldo."
}
$manifest = Get-Content -Raw -LiteralPath $manifestPath | ConvertFrom-Json
$databaseArchive = "postgres.dump"
$filesArchive = "project-files.tar.gz"
$databasePath = Get-SafeArchivePath $backupRoot $manifest.database_archive $databaseArchive
$filesPath = Get-SafeArchivePath $backupRoot $manifest.files_archive $filesArchive
Assert-Sha256 $databasePath $manifest.sha256.($databaseArchive)
Assert-Sha256 $filesPath $manifest.sha256.($filesArchive)
$sourceVolumeName = [string]$manifest.project_files_volume
if ([string]::IsNullOrWhiteSpace($sourceVolumeName) -or
    $sourceVolumeName -notmatch '^[a-zA-Z0-9_.-]+$') {
    throw "El manifiesto contiene un volumen invalido."
}
$volumeName = Get-ComposeVolumeName

if (-not $Force -and -not $WhatIfPreference) {
    $confirmation = Read-Host "Esto reemplazara la base de datos y los archivos locales. Escribe RESTORE para continuar"
    if ($confirmation -cne "RESTORE") {
        throw "Restauracion cancelada."
    }
}
if (-not $PSCmdlet.ShouldProcess($backupRoot, "Restaurar PostgreSQL y project_files_data")) {
    return
}

$dbContainer = (docker compose ps -q db).Trim()
if ([string]::IsNullOrWhiteSpace($dbContainer)) {
    throw "Inicia el servicio db antes de restaurar."
}
$containerDumpPath = "/tmp/postgres.dump"
$servicesStopped = $false
try {
    docker compose stop backend frontend
    if ($LASTEXITCODE -ne 0) { throw "No se pudieron detener backend y frontend." }
    $servicesStopped = $true

    docker cp $databasePath "${dbContainer}:$containerDumpPath"
    if ($LASTEXITCODE -ne 0) { throw "No se pudo copiar el respaldo PostgreSQL." }

    docker compose exec -T db sh -c "pg_restore -U `"`$POSTGRES_USER`" -d `"`$POSTGRES_DB`" --clean --if-exists --no-owner $containerDumpPath"
    if ($LASTEXITCODE -ne 0) { throw "pg_restore fallo." }

    docker run --rm -v "${volumeName}:/data/project-files" alpine:3.20 `
        rm -rf /data/project-files/objects /data/project-files/staging /data/project-files/quarantine
    if ($LASTEXITCODE -ne 0) { throw "No se pudo limpiar el volumen project_files_data." }

    docker run --rm -v "${volumeName}:/data/project-files" alpine:3.20 `
        mkdir -p /data/project-files/objects /data/project-files/staging /data/project-files/quarantine
    if ($LASTEXITCODE -ne 0) { throw "No se pudo preparar el volumen project_files_data." }

    docker run --rm -v "${volumeName}:/data/project-files" -v "${backupRoot}:/backup:ro" alpine:3.20 `
        tar -xzf /backup/project-files.tar.gz -C /data/project-files
    if ($LASTEXITCODE -ne 0) { throw "No se pudo restaurar el volumen project_files_data." }
}
finally {
    docker compose exec -T db rm -f $containerDumpPath | Out-Null
    if ($servicesStopped) {
        docker compose up -d backend frontend
        if ($LASTEXITCODE -ne 0) { throw "No se pudieron reiniciar backend y frontend." }
    }
}

docker compose exec -T backend alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw "No se pudo actualizar Alembic tras restaurar." }

Write-Host "Restauracion completada desde: $backupRoot"
