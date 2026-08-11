from pathlib import Path
import shutil
import subprocess

import pytest


def _root() -> Path:
    return Path(__file__).parents[2]


def test_document_vault_deployment_has_persistent_private_storage() -> None:
    root = _root()
    compose = (root / "docker-compose.yml").read_text(encoding="utf-8")
    dockerfile = (root / "backend" / "Dockerfile").read_text(encoding="utf-8")

    assert "project_files_data:/data/project-files" in compose
    assert "project_files_data:" in compose
    assert "DOCUMENT_STORAGE_ROOT: /data/project-files" in compose
    assert "DOCUMENT_MAX_FILE_BYTES: ${DOCUMENT_MAX_FILE_BYTES:-2147483648}" in compose
    assert "DOCUMENT_TRASH_RETENTION_DAYS: ${DOCUMENT_TRASH_RETENTION_DAYS:-30}" in compose
    assert "mkdir -p /data/project-files/objects /data/project-files/staging /data/project-files/quarantine" in dockerfile
    assert "chown -R arquiplanet:arquiplanet /data/project-files" in dockerfile
    assert dockerfile.index("chown -R arquiplanet:arquiplanet /data/project-files") < dockerfile.index("USER arquiplanet")


def test_document_vault_proxy_accepts_large_streaming_uploads() -> None:
    nginx = (_root() / "frontend" / "nginx.conf").read_text(encoding="utf-8")

    assert "client_max_body_size 2048m;" in nginx
    assert "proxy_request_buffering off;" in nginx
    assert "proxy_connect_timeout 3600s;" in nginx
    assert "proxy_send_timeout 3600s;" in nginx
    assert "proxy_read_timeout 3600s;" in nginx


def test_local_backup_and_restore_scripts_keep_database_and_volume_together() -> None:
    scripts = _root() / "scripts"
    backup = (scripts / "backup-local.ps1").read_text(encoding="utf-8")
    restore = (scripts / "restore-local.ps1").read_text(encoding="utf-8")

    assert "[System.IO.Path]::IsPathFullyQualified" not in backup
    assert "[System.UriKind]::Absolute" in backup
    assert "pg_dump" in backup
    assert "project_files_data" in backup
    assert "--volumes-from" in backup
    assert "manifest.json" in backup
    assert "Get-FileHash" in backup

    assert "[System.IO.Path]::IsPathFullyQualified" not in restore
    assert "[System.UriKind]::Absolute" in restore
    assert "manifest.json" in restore
    assert "Get-FileHash" in restore
    assert "ShouldProcess" in restore
    assert "docker compose stop backend frontend" in restore
    assert "pg_restore" in restore
    assert "project_files_data" in restore
    assert "alembic upgrade head" in restore
    assert "docker compose up -d backend frontend" in restore


def test_demo_scripts_start_health_migration_and_stop_without_erasing_data() -> None:
    root = _root()
    start = (root / "INICIAR-DEMO.bat").read_text(encoding="utf-8")
    stop = (root / "DETENER-DEMO.bat").read_text(encoding="utf-8")

    assert "compose up -d --build" in start
    assert ":wait_for_health" in start
    assert "MAX_HEALTH_ATTEMPTS=60" in start
    assert "compose ps -q %%S" in start
    assert "inspect --format={{.State.Health.Status}}" in start
    assert 'inspect -f "{{.State.Health.Status}}"' not in start
    assert "{{if .State.Health}}" not in start
    assert '"healthy"' in start
    assert "compose logs --tail=80" in start
    assert "alembic current" in start
    assert "0011 (head)" in start
    assert "alembic upgrade head" in start
    assert "python -m app.core.seed" in start
    assert 'start "" "http://localhost:5173"' in start

    assert "compose stop" in stop
    assert "down" not in stop.lower()
    assert "-v" not in stop.lower()


@pytest.mark.parametrize("script_name, parameter_name", [
    ("backup-local.ps1", "OutputDirectory"),
    ("restore-local.ps1", "BackupDirectory"),
])
def test_local_storage_scripts_reject_relative_paths_on_windows_powershell(
    script_name: str,
    parameter_name: str,
) -> None:
    powershell = shutil.which("powershell")
    if powershell is None:
        pytest.skip("Windows PowerShell no está disponible en este entorno.")

    script = _root() / "scripts" / script_name
    completed = subprocess.run(
        [
            powershell,
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            f"-{parameter_name}",
            "ruta-relativa",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )

    output = completed.stdout + completed.stderr
    assert completed.returncode != 0
    assert "debe ser una ruta absoluta" in output
    assert "IsPathFullyQualified" not in output
