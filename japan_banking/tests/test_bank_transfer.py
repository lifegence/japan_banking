"""振込依頼（支払予定の取得、振込データ、支払伝票）。

テストデータは japan_compliance のテスト用マスタ（架空の会社・仕入先・品目）を使う。
"""

import frappe
from frappe.tests import IntegrationTestCase

from japan_compliance.tests import fixtures as fx
from japan_compliance.tests.test_invoice_tax import make_pi

A = fx.COMPANY_A


def setup_banks():
	bank = frappe.get_doc("Bank", "テスト銀行")
	bank.update({"jp_bank_code": "0001", "jp_bank_kana": "テストギンコウ"})
	bank.save()
	own = frappe.get_doc("Bank Account", {"company": A, "is_company_account": 1, "is_default": 1})
	own.update({"jp_branch_code": "001", "jp_branch_kana": "ホンテン", "jp_account_type": "普通", "jp_account_number": "1234567",
		"jp_holder_kana": "テストショウジエー（カ", "jp_requester_code": "1234567890"})
	own.save()
	if not frappe.db.exists("Bank", "テスト信金"):
		frappe.get_doc({"doctype": "Bank", "bank_name": "テスト信金", "jp_bank_code": "1234", "jp_bank_kana": "テストシンキン"}).insert()
	supplier = fx.supplier(0)
	if not frappe.db.exists("Bank Account", {"party_type": "Supplier", "party": supplier}):
		frappe.get_doc({"doctype": "Bank Account", "account_name": "仕入先C", "bank": "テスト信金", "party_type": "Supplier", "party": supplier,
			"is_default": 1, "jp_branch_code": "050", "jp_branch_kana": "シブヤ", "jp_account_type": "当座", "jp_account_number": "7654321",
			"jp_holder_kana": "カ）テストシイレサキシー"}).insert()
	return own.name


class TestBankTransfer(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.cache.delete_keys("document_cache::")
		fx.ensure_all()

	def test_due_invoices_to_file_and_payment_entries(self):
		own = setup_banks()
		self.assertEqual(frappe.db.get_value("Bank Account", own, "jp_holder_kana"), "ﾃｽﾄｼﾖｳｼﾞｴ-(ｶ")
		pi1 = make_pi(supplier=0, items=[("ITEM-X", 1, 10000)], posting_date="2027-11-10", submit=True)
		pi2 = make_pi(supplier=0, items=[("ITEM-X", 1, 5000)], posting_date="2027-11-20", submit=True)
		no_account = make_pi(supplier=1, items=[("ITEM-X", 1, 1000)], posting_date="2027-11-20", submit=True)
		later = make_pi(supplier=0, items=[("ITEM-X", 1, 3000)], posting_date="2027-12-15", submit=True)

		bt = frappe.get_doc({"doctype": "JP Bank Transfer", "company": A, "bank_account": own, "transfer_date": "2027-11-30"})
		result = bt.get_due_invoices()
		rows = [r for r in bt.items if r.party == fx.supplier(0)]
		self.assertEqual(len(rows), 1)
		invoices = bt.invoice_list(rows[0])
		self.assertIn(pi1.name, invoices)
		self.assertIn(pi2.name, invoices)
		self.assertNotIn(later.name, invoices)
		self.assertIn(fx.supplier(1), result["skipped"])
		self.assertNotIn(no_account.name, [i for r in bt.items for i in bt.invoice_list(r)])
		bt.set("items", [r for r in bt.items if r.party == fx.supplier(0)])
		self.assertEqual(rows[0].amount, sum(frappe.db.get_value("Purchase Invoice", i, "outstanding_amount") for i in invoices))
		bt.insert()
		bt.submit()

		with open(frappe.get_doc("File", {"file_url": bt.file_url}).get_full_path(), "rb") as f:
			lines = f.read().decode("cp932").split("\r\n")
		self.assertEqual([line[0] for line in lines[:-1]], ["1", "2", "8", "9"])
		self.assertEqual(lines[1][1:5], "1234")
		self.assertEqual(lines[1][42:50], "27654321")
		self.assertEqual(lines[1][50:80].rstrip(), "ｶ)ﾃｽﾄｼｲﾚｻｷｼ-")
		self.assertEqual(int(lines[1][80:90]), bt.total_amount)

		pe = frappe.get_doc("Payment Entry", bt.items[0].payment_entry)
		self.assertEqual(pe.docstatus, 0)
		self.assertEqual(pe.paid_amount, bt.total_amount)
		self.assertEqual(sorted(r.reference_name for r in pe.references), sorted(invoices))

		# 同じ請求書は次の振込依頼に入らない
		again = frappe.get_doc({"doctype": "JP Bank Transfer", "company": A, "bank_account": own, "transfer_date": "2027-11-30"})
		again.get_due_invoices()
		self.assertFalse({pi1.name, pi2.name} & {i for r in again.items for i in again.invoice_list(r)})

		# 支払伝票を確定したら、振込依頼は取り消せない
		pe.submit()
		self.assertEqual(frappe.db.get_value("Purchase Invoice", pi1.name, "outstanding_amount"), 0)
		self.assertRaises(frappe.ValidationError, frappe.get_doc("JP Bank Transfer", bt.name).cancel)

	def test_cancel_removes_draft_payment_entries(self):
		own = setup_banks()
		pi = make_pi(supplier=0, items=[("ITEM-X", 1, 2000)], posting_date="2027-11-05", submit=True)
		bt = frappe.get_doc({"doctype": "JP Bank Transfer", "company": A, "bank_account": own, "transfer_date": "2027-11-06",
			"items": [{"party_type": "Supplier", "party": fx.supplier(0), "party_bank_account": frappe.db.get_value("Bank Account",
				{"party_type": "Supplier", "party": fx.supplier(0)}), "amount": 2200, "invoices": pi.name}]}).insert()
		bt.submit()
		pe = bt.items[0].payment_entry
		bt.reload()
		bt.cancel()
		self.assertFalse(frappe.db.exists("Payment Entry", pe))

	def test_missing_bank_fields_are_reported(self):
		own = setup_banks()
		frappe.db.set_value("Bank Account", own, "jp_requester_code", None)
		bt = frappe.get_doc({"doctype": "JP Bank Transfer", "company": A, "bank_account": own, "transfer_date": "2027-11-30"})
		self.assertRaises(frappe.ValidationError, bt.insert)
