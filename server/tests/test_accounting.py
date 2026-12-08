import unittest
from decimal import Decimal as D
from domain.accounting import Ledger, PostingService, JournalLine, AccountingError


class AccountingTests(unittest.TestCase):
    def setUp(self):
        self.l = Ledger(); self.p = PostingService(self.l)

    def assertBalanced(self):
        _, td, tc = self.l.trial_balance(); self.assertEqual(td, tc)

    def test_cash_sale_with_tax_and_discount(self):
        self.p.post_sale("o1", "2026-12-01", net="90.00", tax="9.00", discount="10.00", payments=[("cash", "99.00")])
        b = self.l.balances()
        self.assertEqual(b["1000"], D("99.00")); self.assertEqual(b["4000"], D("-100.00"))
        self.assertEqual(b["4100"], D("10.00")); self.assertEqual(b["2100"], D("-9.00"))
        self.assertBalanced()

    def test_split_cash_card_payment(self):
        self.p.post_sale("o2", "2026-12-01", "50.00", "5.00", "0", [("cash", "20.00"), ("card", "35.00")])
        self.assertEqual(self.l.balances()["1010"], D("35.00")); self.assertBalanced()

    def test_payment_mismatch_rejected(self):
        with self.assertRaises(AccountingError):
            self.p.post_sale("o3", "2026-12-01", "50.00", "5.00", "0", [("cash", "50.00")])

    def test_idempotent_posting(self):
        a = self.p.post_sale("o4", "2026-12-01", "10", "1", "0", [("cash", "11")])
        b = self.p.post_sale("o4", "2026-12-01", "10", "1", "0", [("cash", "11")])
        self.assertEqual(a.id, b.id); self.assertEqual(len(self.l.entries), 1)

    def test_unbalanced_and_bad_lines_rejected(self):
        with self.assertRaises(AccountingError):
            self.l.post("k", "t", "1", "2026-12-01", [JournalLine("1000", debit=D("5")), JournalLine("4000", credit=D("4"))])
        with self.assertRaises(AccountingError):
            self.l.post("k2", "t", "1", "2026-12-01", [JournalLine("1000", debit=D("5"), credit=D("5")), JournalLine("4000", credit=D("0"))])
        with self.assertRaises(AccountingError):
            self.l.post("k3", "t", "1", "2026-12-01", [JournalLine("9999", debit=D("5")), JournalLine("4000", credit=D("5"))])

    def test_refund_purchase_payment_consumption_expense(self):
        self.p.post_sale("o5", "2026-12-01", "100", "10", "0", [("card", "110")])
        self.p.post_refund("r1", "2026-12-02", "100", "10", "card")
        self.p.post_purchase_receipt("g1", "2026-12-02", "500")
        self.p.post_supplier_payment("sp1", "2026-12-03", "200")
        self.p.post_consumption("c1", "2026-12-03", "40")
        self.p.post_consumption("w1", "2026-12-03", "5", waste=True)
        self.p.post_expense("e1", "2026-12-03", "25")
        b = self.l.balances()
        self.assertEqual(b["1010"], D("0.00")); self.assertEqual(b["2000"], D("-300.00"))
        self.assertEqual(b["1200"], D("455.00")); self.assertBalanced()
        self.assertTrue(self.l.balance_sheet()["balanced"])

    def test_cash_variance(self):
        self.p.post_cash_variance("s1", "2026-12-01", "100.00", "95.00")
        self.assertEqual(self.l.balances()["5300"], D("5.00"))
        self.assertIsNone(self.p.post_cash_variance("s2", "2026-12-01", "50", "50"))

    def test_reversal_once_and_no_delete(self):
        e = self.p.post_sale("o6", "2026-12-01", "10", "0", "0", [("cash", "10")])
        r1 = self.l.reverse(e.id, "2026-12-02", "mistake"); r2 = self.l.reverse(e.id, "2026-12-02")
        self.assertEqual(r1.id, r2.id)
        self.assertEqual(self.l.balances()["1000"], D("0.00"))
        with self.assertRaises(AccountingError): self.l.reverse(r1.id, "2026-12-03")
        with self.assertRaises(AccountingError): self.l.delete(e.id)

    def test_closed_period_blocks_posting(self):
        self.l.close_period("2026-11-30")
        with self.assertRaises(AccountingError):
            self.p.post_expense("e9", "2026-11-15", "5")
        self.p.post_expense("e10", "2026-12-01", "5")
        with self.assertRaises(AccountingError): self.l.close_period("2026-10-31")

    def test_profit_and_loss(self):
        self.p.post_sale("o7", "2026-12-01", "100", "0", "0", [("cash", "100")])
        self.p.post_consumption("c2", "2026-12-01", "30")
        self.p.post_expense("e2", "2026-12-01", "20")
        pl = self.l.profit_and_loss()
        self.assertEqual(pl["gross_profit"], D("70.00")); self.assertEqual(pl["net_income"], D("50.00"))
