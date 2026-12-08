import os, subprocess, time
from pathlib import Path
from celery import shared_task
from django.conf import settings


@shared_task
def run_backup():
    """pg_dump custom-format backup + verification via pg_restore --list + retention pruning."""
    out = Path(settings.BACKUP_DIR); out.mkdir(parents=True, exist_ok=True)
    name = out / f"restaurantos-{time.strftime('%Y%m%d-%H%M%S')}.dump"
    db = settings.DATABASES["default"]
    env = {**os.environ, "PGPASSWORD": db["PASSWORD"]}
    subprocess.run(["pg_dump", "-Fc", "-h", db["HOST"], "-U", db["USER"], "-f", str(name), db["NAME"]], check=True, env=env)
    subprocess.run(["pg_restore", "--list", str(name)], check=True, stdout=subprocess.DEVNULL)  # verification
    cutoff = time.time() - settings.BACKUP_RETENTION_DAYS * 86400
    for f in out.glob("restaurantos-*.dump"):
        if f.stat().st_mtime < cutoff:
            f.unlink()
    return str(name)
