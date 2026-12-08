# RestaurantOS
Offline-first restaurant/cafe POS for Windows (Electron + React client, Django/PostgreSQL local server).
See `STATUS.md` for exactly what is implemented and verified. Run the verified domain tests:

    cd server && python3 -m unittest discover -s tests -t . -v

## Run everything in Docker
    cd deploy && cp .env.example .env   # edit the two secrets
    docker compose up -d --build        # UI on :8080, API on :8000

## Demo data
    cd deploy && ./seed-demo.sh     # prints demo logins; see docs/13_HOW_TO_USE.md
