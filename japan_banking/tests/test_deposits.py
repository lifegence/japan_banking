"""入金の消込（振込依頼人名での得意先の特定、金額での請求書の照合、振込手数料の差額）。"""

import frappe
from frappe.tests import IntegrationTestCase

from japan_banking.jp_bank import deposits
from japan_banking.tests.test_bank_transfer import setup_banks
from japan_compliance.tests import fixtures as fx

A = fx.COMPANY_A


def new_customer(name, payer_kana=None):
	return frappe.get_doc({"doctype": "Customer", "customer_name": f"{name}{frappe.generate_hash(length=4)}", "customer_group": fx.leaf("Customer Group"),
		"territory": fx.leaf("Territory"), "jp_tax_class": "国内課税", "default_currency": "JPY", "jp_payer_kana": payer_kana}).insert().name


def si(customer, rate, posting_date):
	doc = frappe.get_doc({"doctype": "Sales Invoice", "company": A, "customer": customer, "currency": "JPY", "conversion_rate": 1,
		"posting_date": posting_date, "set_posting_time": 1, "due_date": posting_date,
		"items": [{"item_code": "ITEM-X", "qty": 1, "rate": rate}]}).insert()
	doc.submit()
	return doc


def deposit(bank_account, amount, payer, date="2027-12-27"):
	doc = frappe.get_doc({"doctype": "Bank Transaction", "date": date, "bank_account": bank_account, "company": A, "currency": "JPY",
		"deposit": amount, "bank_party_name": payer, "description": f"振込 {payer}"}).insert()
	doc.submit()
	return doc


class TestDeposits(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.cache.delete_keys("document_cache::")
		fx.ensure_all()

	def setUp(self):
		self.own = setup_banks()
		company = frappe.get_doc("Company", A)
		company.jp_transfer_fee_account = fx.account_by_number(A, "726")
		company.jp_transfer_fee_tolerance = 880
		company.save()

	def test_match_customer_by_payer_kana(self):
		c = new_customer("テスト締め商事", "テストシメシヨウジ（カ")
		self.assertEqual(deposits.match_customer("ｶ)ﾃｽﾄｼﾒｼﾖｳｼﾞ"), c)
		self.assertIsNone(deposits.match_customer("ﾍﾞﾂﾉｶｲｼﾔ"))
		bt = deposit(self.own, 1000, "ﾃｽﾄｼﾒｼﾖｳｼﾞ(ｶ")
		self.assertEqual((bt.party_type, bt.party), ("Customer", c))

	def test_single_sum_and_fee(self):
		exact = new_customer("一致", "イツチ")
		total = new_customer("合計", "ゴウケイ")
		fee = new_customer("手数料", "テスウリヨウ")
		e1 = si(exact, 10000, "2027-11-10")
		si(exact, 20000, "2027-11-20")
		t1, t2 = si(total, 3000, "2027-11-01"), si(total, 7000, "2027-11-15")
		f1 = si(fee, 50000, "2027-11-30")
		nomatch = new_customer("不一致", "フイツチ")
		si(nomatch, 9000, "2027-11-30")

		bts = [deposit(self.own, 11000, "ｲﾂﾁ"), deposit(self.own, 11000, "ｺﾞｳｹｲ"), deposit(self.own, 54340, "ﾃｽｳﾘﾖｳ"),
			deposit(self.own, 5000, "ﾌｲﾂﾁ"), deposit(self.own, 3000, "ﾀﾞﾚﾀﾞｶﾜｶﾗﾅｲ")]
		results = {r["bank_transaction"]: r for r in deposits.reconcile_deposits(self.own, "2027-12-27", "2027-12-27")}

		self.assertEqual(results[bts[0].name]["invoices"], [e1.name])
		self.assertEqual(sorted(results[bts[1].name]["invoices"]), sorted([t1.name, t2.name]))
		self.assertEqual((results[bts[2].name]["invoices"], results[bts[2].name]["fee"]), ([f1.name], 660))
		self.assertNotIn("payment_entry", results[bts[3].name])
		self.assertNotIn("payment_entry", results[bts[4].name])

		self.assertEqual(frappe.db.get_value("Sales Invoice", f1.name, "outstanding_amount"), 0)
		pe = frappe.get_doc("Payment Entry", results[bts[2].name]["payment_entry"])
		self.assertEqual([(d.account, d.amount) for d in pe.deductions], [(fx.account_by_number(A, "726"), 660)])
		self.assertEqual(frappe.db.get_value("Bank Transaction", bts[2].name, "status"), "Reconciled")

		# もう一度流しても、照合済みの入金は対象にならない
		again = deposits.reconcile_deposits(self.own, "2027-12-27", "2027-12-27")
		self.assertNotIn(bts[0].name, [r["bank_transaction"] for r in again])
