# Install, first use, backup, troubleshooting
1 Server: see 11_DEPLOYMENT_AND_OPERATIONS.md. 2 Open the desktop app -> create the owner (first run) -> sign in. 3 Settings > Users to add staff; Menu, Inventory to set up catalog.
4 Register a terminal (Settings > Terminals via API/admin list) and enter its id under Settings > Terminal. 5 POS: pick items, order type, table, Place order; Kitchen screen advances tickets; Orders screen takes payment.
Backup/restore: deploy/backup.sh and deploy/restore.sh. Troubleshooting: GET /api/health/ ; Sync badge shows pending/failed events (Retry failed); offline orders stay queued until the server is reachable;
if the local DB is corrupt a *.corrupt copy is kept in the app data folder.
