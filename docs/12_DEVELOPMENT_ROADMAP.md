# Remaining work (priority order)
1. Install deps, run `makemigrations`, run pytest and fix failures (expect some: Django code was never executed).
2. npm install, `tsc --noEmit`, vitest; fix type errors; run the app against the stack.
3. Run e2e/workflows.spec.ts and deploy/chaos.sh; implement the two skipped Electron/backup scenarios.
4. Remaining gaps listed in 01_PRODUCT_REQUIREMENTS.md.
5. Replace docs/openapi.yaml with drf-spectacular output, HTTPS reverse proxy, installer code signing.
