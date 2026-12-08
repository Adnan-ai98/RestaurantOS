# System architecture
```mermaid
flowchart LR
  subgraph Terminal[POS terminal - Windows]
    UI[React renderer] -- contextBridge IPC --> Main[Electron main]
    Main --> SQ[(SQLite outbox + menu cache)]
    Main --> PR[Printer / drawer]
  end
  subgraph Server[Restaurant server - Docker Compose]
    API[Django REST + Channels/Daphne] --> PG[(PostgreSQL)]
    API --- RD[(Redis)]
    CW[Celery worker/beat] --> PG
    CW --> BK[(Backups)]
  end
  Main -- HTTPS/HTTP LAN sync --> API
  UI -- REST + WebSocket --> API
```
Layering: `server/domain` = framework-free reference rules (tested); `apps/*/services.py` = transactional DB implementations of the same rules;
views only validate, authorize and delegate. Tenant isolation: every queryset filtered by membership.organization; serializers restrict related
fields to the tenant; branch scope via membership.branches.
```mermaid
flowchart LR
  D[Order draft] --> O[open] --> K[sent_to_kitchen] --> P[preparing] --> R[ready] --> S[served] --> C[completed]
  D & O & K & P --> X[cancelled]
```
```mermaid
flowchart LR
  Recv[Goods receipt +on_hand] --> Res[Order sent: reserve] --> Con[Item ready: release + consume] --> Rev[Reversal if needed]
  Waste[Waste -on_hand] --- Recv
```
```mermaid
flowchart LR
  Sale[Fully paid order] --> PS[PostingService] --> JE[Balanced immutable JournalEntry]
  Refund --> PS; Receipt[Goods receipt] --> PS; Expense[Approved expense] --> PS; Cash[Session close variance] --> PS
```
```mermaid
sequenceDiagram
  participant T as Terminal SQLite
  participant S as Server
  T->>T: BEGIN; insert order + outbox event; COMMIT
  T->>S: POST /sync/events (ordered batch)
  S->>S: dedupe by event_id, check seq cursor, apply in txn
  S-->>T: applied | duplicate_acked | conflict | rejected
  T->>T: ack, or park as failed (retry button) / backoff on transport error
```
