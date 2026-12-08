# Security
Implemented: custom User/Organization/Membership; permission codes per module (view/manage + special: refund, discount, cancel, approve, reverse, close_period, merge);
server-side check on every viewset (HasModulePermission); tenant filter in every queryset and serializer relation; branch scoping; login throttle + 5-failure 15-min lockout;
token rotation at login; password validators (min 10); audit log append-only; first-run owner setup refuses once an organization exists (no default credentials);
secrets from environment (settings refuse to start without DJANGO_SECRET_KEY outside debug); Electron: contextIsolation, no nodeIntegration, sandbox, explicit IPC allow-list,
printer config validated, navigation locked, permissions denied; CSP in index.html.
Also implemented in pass two: terminal device secrets (stored hashed, required as X-Device-Secret on sync, revocable), manager-issued temporary password reset (forces change at next login).
Not implemented / gaps: token expiry (sessions rely on token rotation + cookie age),
at-rest encryption of the SQLite file, HTTPS termination (use a reverse proxy/VPN), Argon2 hasher (PBKDF2 used), backup file encryption.
