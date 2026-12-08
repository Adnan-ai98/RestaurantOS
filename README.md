# RestaurantOS — Restaurant & Cafe Point of Sale System

**RestaurantOS** is an offline-first Point of Sale (POS) and restaurant management system designed for restaurants and cafes. It is built around a Windows desktop terminal, a React-based interface, an Electron main process, and a Django backend with PostgreSQL.

The project aims to bring restaurant operations into one platform, covering order management, kitchen workflows, tables, inventory, purchasing, payments, accounting, and staff operations.

> **Development status:** Core domain logic and selected automated tests have been executed successfully. The Django integration, complete frontend build, Docker workflows, and Windows installer still require verification. See [STATUS.md](STATUS.md) for the detailed implementation and testing status.

---

## Overview

RestaurantOS is designed to support day-to-day restaurant workflows across multiple operational areas:

- Point of Sale (POS) and order processing
- Table and reservation management
- Kitchen Display System (KDS)
- Inventory and ingredient management
- Purchasing and supplier operations
- Cash register and payment handling
- Delivery management
- Accounting and financial reporting
- Employee and role-based access management
- Offline order storage and synchronization

The system is designed for local-server deployment with multiple terminals operating over a restaurant's local network.

## Key Features

### 1. Point of Sale & Order Management
- Dine-in, takeaway, counter, and delivery order types
- Menu items, variants, modifiers, and order notes
- Order lifecycle and payment status tracking
- Cash, card, and split payment support
- Refund and split-bill workflows

### 2. Table & Reservation Management
- Restaurant table management
- Table status tracking
- Reservation workflow
- Reservation overlap validation

### 3. Kitchen Display System
- Kitchen order tickets
- Preparation status tracking
- Kitchen station-oriented workflow
- Order preparation timers

### 4. Inventory & Purchasing
- Ingredient and stock management
- Stock reservations and consumption
- Stock transfers and adjustments
- Waste tracking
- Weighted-average inventory valuation
- Purchase orders and goods receipts
- Supplier payment workflows

### 5. Finance & Accounting
- Double-entry accounting domain
- Journal entries and ledger operations
- Trial balance
- Profit and loss reporting
- Balance sheet calculations
- Expense and cash variance workflows
- Refund and reversal handling

### 6. Restaurant Operations
- Employee and role management
- Cash register sessions
- Delivery assignment and tracking
- Customer records and purchase history
- Loyalty point accrual
- Customer-facing display window
- Dashboard and operational reports

### 7. Offline-First Architecture
- Local SQLite outbox for terminal events
- Atomic business-data and outbox-event writes
- Event-based synchronization
- Idempotent server-side event processing
- Retry and backoff handling
- Per-device sequence tracking
- Conflict reporting instead of silently overwriting data

### 8. Security & Access Control
- Role-based permissions
- Organization and branch-aware data access
- Audit-related application structure
- Secure Electron IPC architecture
- Terminal device registration and authentication design

---

## System Architecture

RestaurantOS follows a client-server architecture.

```text
Windows POS Terminal
│
├── React + TypeScript UI
│
├── Electron Main Process
│   ├── SQLite Outbox
│   ├── Local Menu Cache
│   ├── Secure IPC
│   └── Receipt Printer Integration
│
└── Restaurant Local Server
    │
    ├── Django REST Framework
    ├── Django Channels / Daphne
    ├── PostgreSQL
    ├── Redis
    └── Celery Worker / Beat
```

### Architecture Highlights

- **Desktop Client:** Electron, React, TypeScript, and Vite
- **Backend API:** Python, Django, and Django REST Framework
- **Database:** PostgreSQL
- **Local Storage:** SQLite
- **Background Processing:** Celery and Redis
- **Real-time Communication:** Django Channels
- **Deployment Configuration:** Docker and Docker Compose

For detailed architecture decisions, see [System Architecture](docs/02_SYSTEM_ARCHITECTURE.md).

---

## Technology Stack

| Layer | Technologies |
|---|---|
| Desktop Framework | Electron |
| Frontend | React, TypeScript |
| Build Tool | Vite |
| Styling | Tailwind CSS |
| Backend | Python, Django |
| API | Django REST Framework |
| Real-time | Django Channels, Daphne |
| Primary Database | PostgreSQL |
| Local Database | SQLite |
| Background Tasks | Celery |
| Message Broker | Redis |
| Charts | Recharts |
| Validation | Zod |
| State Management | Zustand |
| Testing | Python unittest, Pytest, Vitest, Node.js Test Runner, Playwright |
| Deployment | Docker, Docker Compose |
| Printing | ESC/POS integration |

---

## Project Structure

```text
RestaurantOS/
│
├── deploy/
│   ├── docker-compose.yml
│   ├── .env.example
│   ├── backup.sh
│   ├── restore.sh
│   ├── seed-demo.sh
│   └── deployment scripts
│
├── desktop/
│   ├── electron/
│   ├── src/
│   │   ├── features/
│   │   ├── lib/
│   │   ├── store/
│   │   └── ui/
│   ├── test/
│   └── package.json
│
├── server/
│   ├── apps/
│   │   ├── common/
│   │   ├── finance/
│   │   ├── identity/
│   │   ├── inventory/
│   │   ├── menu/
│   │   ├── sales/
│   │   ├── syncapp/
│   │   └── tenancy/
│   ├── config/
│   ├── domain/
│   ├── django_tests/
│   ├── tests/
│   └── requirements.txt
│
├── docs/
│   ├── 00_MASTER_PROJECT_SPECIFICATION.md
│   ├── 01_PRODUCT_REQUIREMENTS.md
│   ├── 02_SYSTEM_ARCHITECTURE.md
│   ├── 03_DATABASE_DESIGN.md
│   ├── 04_BUSINESS_RULES.md
│   ├── 05_API_SPECIFICATION.md
│   ├── 06_SECURITY_AND_PERMISSIONS.md
│   ├── 07_OFFLINE_SYNC_SPECIFICATION.md
│   ├── 08_ACCOUNTING_SPECIFICATION.md
│   ├── 09_UI_UX_SPECIFICATION.md
│   ├── 10_TESTING_STRATEGY.md
│   ├── 11_DEPLOYMENT_AND_OPERATIONS.md
│   ├── 12_DEVELOPMENT_ROADMAP.md
│   ├── 13_HOW_TO_USE.md
│   └── INSTALL_AND_USER_GUIDE.md
│
├── README.md
└── STATUS.md
```

---

## Getting Started

### Prerequisites

- Git
- Docker Desktop with Docker Compose
- Node.js and npm (for desktop development)
- Python 3.13 (project specification target)

### 1. Clone the Repository

```bash
git clone https://github.com/Adnan-ai98/RestaurantOS.git
cd RestaurantOS
```

### 2. Configure Environment Variables

```bash
cd deploy
```

Copy the example environment file:

**Windows PowerShell:**
```powershell
Copy-Item .env.example .env
```

**Linux / macOS:**
```bash
cp .env.example .env
```

Edit `.env` and replace the example secrets with secure values. Never commit the real `.env` file.

### 3. Start the Docker Services

```bash
docker compose up -d --build
```

The Compose configuration defines the web UI, Django backend, PostgreSQL database, Redis, Celery worker, and Celery Beat services.

Configured local endpoints:

| Service | URL |
|---|---|
| Web UI | http://localhost:8080 |
| Backend API | http://localhost:8000 |
| API Health Check | http://localhost:8000/api/health/ |

> **Important:** The Docker and Django integration has not yet been fully executed and verified. The setup above documents the configured workflow, not a guaranteed working production installation. Check [STATUS.md](STATUS.md) before attempting deployment.

### 4. Demo Data

The project includes a demo-data seeding workflow:

```bash
./seed-demo.sh
```

This script is intended to create sample restaurant data, including menu items, inventory, staff, tables, customers, and sales.

Demo seeding is written but has not yet been verified through a complete Django execution.

For Windows users, use the appropriate shell or Docker environment for the deployment scripts.

---

## Business Rules & Engineering Decisions

RestaurantOS includes domain-level business rules designed to protect financial and operational consistency.

- Monetary values and quantities use Python `Decimal` rather than floating-point arithmetic.
- Double-entry journal postings must balance.
- Posted journal entries are immutable; corrections use reversal entries.
- Idempotency keys help prevent duplicate financial and stock operations.
- Closed fiscal periods reject new postings.
- Inventory movements maintain source references.
- Stock availability distinguishes on-hand, reserved, and available quantities.
- Order status and payment status are tracked separately.
- Offline events are stored atomically with local business data.
- Server synchronization uses event identifiers and device sequence tracking.

These rules are documented and covered by the executed domain tests where indicated in `STATUS.md`.

---

## Testing & Verification

The project currently has the following recorded test results:

| Area | Recorded Status |
|---|---|
| Python domain unit tests | 29 passed |
| Node.js tests | 8 passed |
| Frontend syntax checks | 24 TS/TSX files checked |
| PDF rendering | One render verified |
| Django integration tests | Not executed |
| Vitest suite | Not executed |
| Full frontend production build | Not verified |
| Playwright end-to-end tests | Not executed |
| Docker deployment workflow | Not verified |
| Windows installer | Not built |
| Physical printer / cash drawer | Not hardware-tested |

For the full verification ledger and known limitations, see [STATUS.md](STATUS.md).

---

## Documentation

The `docs/` directory contains the project's detailed technical documentation:

- Product requirements and master specification
- System architecture
- Database design
- Business rules
- API specification
- Security and permissions
- Offline synchronization
- Accounting specification
- UI/UX specification
- Testing strategy
- Deployment and operations
- Development roadmap
- User and installation guides

---

## Current Limitations

The following capabilities are not yet implemented or verified:

- Django migrations have not been generated.
- Full Django integration and API workflows remain unverified.
- Complete frontend production build remains unverified.
- Windows installer has not been built.
- FIFO batch depletion is not implemented.
- Loyalty redemption is not implemented.
- Customer balances and credit are not implemented.
- Drag-and-drop floor-plan editor is not implemented.
- Product image upload is not implemented.
- Tax-inclusive pricing is not implemented.
- Automated conflict-resolution UI is not implemented.
- Printer and cash-drawer hardware integration has not been tested.

See [STATUS.md](STATUS.md) and [Product Requirements](docs/01_PRODUCT_REQUIREMENTS.md) for additional details.

---

## Project Goal

The goal of RestaurantOS is to provide a unified restaurant operations platform that combines POS workflows, inventory control, kitchen operations, financial management, and offline-capable synchronization in a single system.

**Built with Python, Django, React, TypeScript, Electron, PostgreSQL, SQLite, Redis, and Docker.**

---

## Author

**Muhammad Adnan**

GitHub: [Adnan-ai98](https://github.com/Adnan-ai98)

Project Repository: [RestaurantOS](https://github.com/Adnan-ai98/RestaurantOS)
