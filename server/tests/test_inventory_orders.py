import unittest
from decimal import Decimal as D
from domain.inventory import StockLedger, InventoryError, convert
from domain.orders import Order, OrderError
from domain.money import to_decimal


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.s = StockLedger(); self.s.receive("b1", "flour", "10", "grn1", "2.00")

    def test_conversion(self):
        self.assertEqual(convert("1.5", "kg", "g"), D("1500.0000"))
        with self.assertRaises(InventoryError): convert(1, "kg", "l")

    def test_reserve_consume_lifecycle(self):
        self.s.reserve("b1", "flour", "4", "o1")
        self.assertEqual((self.s.on_hand("b1","flour"), self.s.reserved("b1","flour"), self.s.available("b1","flour")),
                         (D("10"), D("4"), D("6")))
        self.s.consume("b1", "flour", "4", "o1")
        self.assertEqual((self.s.on_hand("b1","flour"), self.s.reserved("b1","flour")), (D("6"), D("0")))

    def test_idempotent_and_no_overreserve(self):
        self.s.reserve("b1", "flour", "4", "o1"); self.s.reserve("b1", "flour", "4", "o1")
        self.assertEqual(self.s.reserved("b1","flour"), D("4"))
        with self.assertRaises(InventoryError): self.s.reserve("b1", "flour", "7", "o2")

    def test_consume_replay_and_reversal(self):
        self.s.consume("b1", "flour", "3", "o3"); self.s.consume("b1", "flour", "3", "o3")
        self.assertEqual(self.s.on_hand("b1","flour"), D("7"))
        self.s.reverse_consumption("b1", "flour", "o3"); self.s.reverse_consumption("b1", "flour", "o3")
        self.assertEqual(self.s.on_hand("b1","flour"), D("10"))

    def test_waste_transfer_source_required(self):
        with self.assertRaises(InventoryError): self.s.record_waste("b1","flour","1","w1","")
        self.s.record_waste("b1","flour","1","w1","spilled")
        self.s.transfer("b1","b2","flour","4","t1"); self.s.transfer("b1","b2","flour","4","t1")
        self.assertEqual((self.s.on_hand("b1","flour"), self.s.on_hand("b2","flour")), (D("5"), D("4")))
        with self.assertRaises(InventoryError): self.s._add("b1","flour","adjustment",1,"","","k")

    def test_valuation_and_branch_isolation(self):
        self.assertEqual(self.s.valuation("b1","flour"), D("20.00")); self.assertEqual(self.s.on_hand("b9","flour"), D("0"))

    def test_float_rejected(self):
        with self.assertRaises(TypeError): to_decimal(1.1)


class OrderTests(unittest.TestCase):
    def mk(self):
        return Order("o1", "dine_in", [("Burger", "10.00", 2), ("Fries", "4.00", 1)], tax_rate="0.10")

    def test_totals(self):
        o = self.mk(); self.assertEqual((o.subtotal, o.tax, o.total), (D("24.00"), D("2.40"), D("26.40")))

    def test_illegal_transitions(self):
        o = self.mk()
        with self.assertRaises(OrderError): o.transition("served")
        o.transition("open"); o.transition("sent_to_kitchen")
        with self.assertRaises(OrderError): o.transition("completed")

    def test_split_idempotent_payments_completion(self):
        o = self.mk(); o.transition("open")
        self.assertTrue(o.pay("p1", "10.00")); self.assertFalse(o.pay("p1", "10.00"))
        self.assertEqual(o.payment_status, "partially_paid")
        with self.assertRaises(OrderError): o.pay("p2", "20.00")
        o.pay("p2", "16.40"); self.assertEqual(o.payment_status, "paid")
        for s in ["sent_to_kitchen","preparing","ready","served","completed"]: o.transition(s)

    def test_cancel_requires_refund_and_refund_status(self):
        o = self.mk(); o.transition("open"); o.pay("p1", "26.40")
        with self.assertRaises(OrderError): o.transition("cancelled")
        o.refund("r1", "26.40"); self.assertEqual(o.payment_status, "refunded"); o.transition("cancelled")

    def test_split_by_items_sums_to_total(self):
        o = self.mk(); t = o.split_by_items([[0], [1]]); self.assertEqual(sum(t), o.total)
        with self.assertRaises(OrderError): o.split_by_items([[0]])
