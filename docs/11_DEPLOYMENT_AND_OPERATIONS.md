# Deployment & operations
Everything runs in Docker (database, Redis, API, background workers, AND the web UI):
```
cd deploy
cp .env.example .env        # then edit DJANGO_SECRET_KEY and POSTGRES_PASSWORD
docker compose up -d --build
```
- Web UI: http://localhost:8080 (or http://<server-ip>:8080 from any PC on the LAN). nginx serves the UI and proxies /api and /ws to the API, so there are no CORS or URL settings to configure.
- API health: http://localhost:8000/api/health/
- First visit shows the first-run setup page; create the owner there.
- Migrations: the repo ships none (they need Django to generate). On first start the web container generates them into ./server/apps/*/migrations (the folder is bind-mounted), then applies them. Commit those files afterwards.
  Manual generation: deploy/make-migrations.sh. After changing a model, run it again, then `docker compose restart web`.
- Logs: `docker compose logs -f web`. Reset everything (DELETES DATA): `docker compose down -v`.
Backups: Celery beat runs apps.common.tasks.run_backup daily (pg_dump -Fc, verified with pg_restore --list, pruned by BACKUP_RETENTION_DAYS); manual: deploy/backup.sh; restore: deploy/restore.sh. Not yet executed.
Desktop: `cd desktop && npm ci && npm run dist` produces the NSIS installer in desktop/release (not produced here). After install set the server URL, terminal id and printer in Settings > Terminal.
Hardware: network ESC/POS printers (port 9100) supported; USB printers need a Windows spooler queue and the spooler path (PowerShell winspool) is untested; cash drawer opens via the printer's RJ11 kick pulse.
Multi-branch: connect branches to the central server over a VPN; each terminal syncs to that server.
