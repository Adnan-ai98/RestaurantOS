# Database design (initial ERD, not yet migrated)
```mermaid
erDiagram
  ORGANIZATION ||--o{ BRANCH : has
  ORGANIZATION ||--o{ MEMBERSHIP : has
  USER ||--o{ MEMBERSHIP : holds
  MEMBERSHIP }o--|| ROLE : assigned
  BRANCH ||--o{ TERMINAL : registers
  BRANCH ||--o{ DINING_AREA : has
  DINING_AREA ||--o{ TABLE : contains
  BRANCH ||--o{ ORDER : takes
  ORDER ||--|{ ORDER_ITEM : contains
  ORDER ||--o{ PAYMENT : paid_by
  ORDER ||--o{ ORDER_EVENT : logs
  ORDER ||--o{ KITCHEN_TICKET : routes
  MENU_ITEM ||--o{ ORDER_ITEM : sold_as
  MENU_ITEM ||--o| RECIPE : made_from
  RECIPE ||--|{ RECIPE_INGREDIENT : uses
  INGREDIENT ||--o{ RECIPE_INGREDIENT : in
  INGREDIENT ||--o{ STOCK_MOVEMENT : tracked_by
  SUPPLIER ||--o{ PURCHASE_ORDER : receives
  PURCHASE_ORDER ||--o{ GOODS_RECEIPT : fulfilled_by
  JOURNAL_ENTRY ||--|{ JOURNAL_LINE : has
  ACCOUNT ||--o{ JOURNAL_LINE : posts_to
  TERMINAL ||--o{ OUTBOX_EVENT : emits
```
Every tenant-owned table carries organization_id (and branch_id where branch-scoped); UUID primary keys for
records created offline; unique constraints on idempotency keys and (device_id, seq).
