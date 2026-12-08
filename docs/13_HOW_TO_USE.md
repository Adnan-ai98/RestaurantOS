# How RestaurantOS is used

## Who uses it
Restaurant STAFF log in. Diners (the restaurant's customers) never log in; they are served by staff and appear in the system as "Customers" (name, phone, address, loyalty points).
There is no diner-facing app, QR-menu or online ordering in this version.

## A diner's visit (dine-in)
1. Host/waiter checks Tables: green = free. A phone reservation is entered under Tables > Reservations (overlapping bookings are rejected).
2. Waiter opens POS, order type Dine-in, picks the table, taps items (size/add-ons pop up; required choices like spice level must be selected), optional note ("no onion"), Place order.
3. Waiter sends it to the kitchen (Orders > "sent to kitchen"). The Kitchen screen shows a ticket per station (Grill / Bar / Dessert) with a timer; it turns red after 15 minutes.
4. Chef taps Start, then Mark ready. Ingredients are deducted from stock when an item is marked ready.
5. Waiter marks served. The table turns amber ("waiting for payment").
6. Cashier opens the order, takes cash and/or card (split between guests with the Split bill panel), prints the receipt, completes the order. The table becomes "cleaning"; staff clear it.
7. If the diner is a saved customer, loyalty points are added automatically (1 point per whole currency unit).
The customer-facing display (Settings > Terminal > Open customer display) shows the diner the running order and total on a second screen.

## Takeaway / counter / delivery
Takeaway and counter: POS without a table, pay immediately. Delivery: POS order type Delivery with a saved customer, then Delivery screen > assign an available driver > Dispatch > Delivered/Failed. Cash on delivery is recorded on the delivery.

## By role
Owner/Admin: everything, Settings > Users (create staff, reset passwords), Accounting. Branch manager: operations, approvals, cash-variance approval.
Cashier: POS, orders, payments, cash register. Waiter: POS, tables, orders. Chef: Kitchen screen. Inventory manager: stock, waste, purchasing.
Accountant: ledger, reports, expense approval. Delivery manager/driver: Delivery screen.
Nobody can approve their own purchase order or expense.

## Starting a real restaurant (instead of demo data)
Sign in as owner > Settings > Users (staff) > Menu: Categories then Items (+ stations in Settings) > Inventory: Ingredients, then Purchasing to receive stock > Tables > Settings > Terminal (register terminal, printer) > open a Cash register session each shift.

## Demo data
Automatic: with SEED_DEMO=1 in deploy/.env the web container loads it on first start into an empty database (login demo_owner / DEMO_PASSWORD). Manual:
`cd deploy && ./seed-demo.sh` (or `docker compose exec web python manage.py seed_demo`) adds a menu, stock, staff logins, tables, customers and a week of sales. It prints the demo usernames/passwords once. It refuses to run twice.
