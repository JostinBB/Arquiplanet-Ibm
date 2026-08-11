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

function Get-SafeArchivePath([string]$Directory, [string]$ArchiveName) {
    if ([string]::IsNullOrWhiteSpace($ArchiveName) -or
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
$databasePath = Get-SafeArchivePath $backupRoot $manifest.database_archive
$filesPath = Get-SafeArchivePath $backupRoot $manifest.files_archive
Assert-Sha256 $databasePath $manifest.sha256.($manifest.database_archive)
Assert-Sha256 $filesPath $manifest.sha256.($manifest.files_archive)

if (-not $Force) {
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
$volumeName = $manifest.project_files_volume
if ([string]::IsNullOrWhiteSpace($volumeName) -or $volumeName -notmatch '^[a-zA-Z0-9_.-]+$') {
    throw "El manifiesto contiene un volumen invalido."
}

docker compose stop backend frontend
if ($LASTEXITCODE -ne 0) { throw "No se pudieron detener backend y frontend." }

$containerDumpPath = "/tmp/$($manifest.database_archive)"
try {
    docker cp $databasePath "${dbContainer}:$containerDumpPath"
    if ($LASTEXITCODE -ne 0) { throw "No se pudo copiar el respaldo PostgreSQL." }

    docker compose exec -T db sh -c "pg_restore -U `"`$POSTGRES_USER`" -d `"`$POSTGRES_DB`" --clean --if-exists --no-owner $containerDumpPath"
    if ($LASTEXITCODE -ne 0) { throw "pg_restore fallo." }

    docker run --rm -v "${volumeName}:/data/project-files" -v "${backupRoot}:/backup:ro" alpine:3.20 sh -c `
        "rm -rf /data/project-files/objects /data/project-files/staging /data/project-files/quarantine && mkdir -p /data/project-files/objects /data/project-files/staging /data/project-files/quarantine && tar -xzf /backup/$($manifest.files_archive) -C /data/project-files"
    if ($LASTEXITCODE -ne 0) { throw "No se pudo restaurar el volumen project_files_data." }
}
finally {
    docker compose exec -T db rm -f $containerDumpPath | Out-Null
}

docker compose up -d backend frontend
if ($LASTEXITCODE -ne 0) { throw "No se pudieron iniciar backend y frontend." }
docker compose exec -T backend alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw "No se pudo actualizar Alembic tras restaurar." }

Write-Host "Restauracion completada desde: $backupRoot"
