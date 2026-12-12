"""明細の自動取得（JP Bank Feed）：取得元からの明細の登録、重複の除外、取得の失敗、入金の消込への受け渡し。"""

import json
import random
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from japan_banking.jp_bank import feed
from japan_banking.tests.test_bank_transfer import setup_banks
from japan_banking.tests.test_deposits import new_customer, si
from japan_compliance.tests import fixtures as fx

A = fx.COMPANY_A
DEMO = "テスト用（架空の明細）"


class TestBankFeed(IntegrationTestCase):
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
		frappe.db.delete("JP Bank Feed", {"bank_account": self.own})
		frappe.db.delete("Bank Transaction", {"transaction_id": ("like", f"%:{self.own}:%")})

	def make_feed(self, rows, **values):
		return frappe.get_doc({"doctype": "JP Bank Feed", "bank_account": self.own, "provider": DEMO, "sync_from": "2027-12-01",
			"demo_data": json.dumps(rows, ensure_ascii=False), **values}).insert()

	def test_register_reconcile_and_dedupe(self):
		# 振込依頼人名は得意先ごとに一意にする（同じカナの得意先が複数あると得意先が決まらない）
		suffix = "".join(random.choice("アイウエオカキクケコサシスセソ") for _ in range(6))
		customer = new_customer("自動取得商事", f"ジドウシユトク{suffix}")
		payer = frappe.get_attr("japan_banking.jp_bank.kana.to_zengin")(f"ジドウシユトク{suffix}")
		invoice = si(customer, 22000, "2027-11-30")
		rows = [
			{"id": "a1", "date": "2027-12-10", "deposit": invoice.grand_total, "payer_name": payer, "description": "振込"},
			{"id": "a2", "date": "2027-12-11", "withdrawal": 5500, "description": "口座振替 電気料金"},
			{"id": "a3", "date": "2027-12-20", "deposit": 1000, "payer_name": "ﾀﾞﾚﾀﾞｶﾜｶﾗﾅｲ"},
			{"id": "old", "date": "2027-11-30", "deposit": 999, "payer_name": "ｶｲｼﾋﾞﾖﾘﾏｴ"},
		]
		f = self.make_feed(rows)
		self.assertEqual(f.provider_key, "DemoProvider")
		result = feed.sync(f.name, until="2027-12-15")
		self.assertEqual(result["status"], "成功")
		self.assertEqual(len(result["created"]), 2)  # 開始日前の明細と、終了日後の明細は取り込まない
		bt = frappe.get_doc("Bank Transaction", result["created"][0])
		self.assertEqual((bt.deposit, bt.bank_party_name, bt.party, bt.docstatus), (invoice.grand_total, payer, customer, 1))
		self.assertEqual(bt.transaction_id, f"DemoProvider:{self.own}:a1")
		# 取得した入金は消し込まれる
		self.assertEqual(result["reconciled"], [bt.name])
		self.assertEqual(frappe.db.get_value("Sales Invoice", invoice.name, "outstanding_amount"), 0)
		f.reload()
		self.assertEqual((f.last_status, f.last_count, str(f.last_synced_until)), ("成功", 2, "2027-12-15"))

		# 次の取得：前回の終了日から重ねて取得しても、登録済みの明細は二度登録しない
		again = feed.sync(f.name, until="2027-12-31")
		self.assertEqual(len(again["created"]), 1)
		self.assertEqual(again["skipped"], 0)  # 重ねる日数（3 日）の範囲に登録済みの明細はない
		frappe.db.set_value("JP Bank Feed", f.name, "last_synced_until", "2027-12-09")
		third = feed.sync(f.name, until="2027-12-31")
		self.assertEqual((third["created"], third["skipped"]), ([], 3))

	def test_failure_is_recorded(self):
		f = self.make_feed([{"id": "x", "date": "2027-12-02", "deposit": 100}])
		with patch("japan_banking.jp_bank.feed.demo.DemoProvider.fetch", side_effect=feed.FeedError("再認証が必要です")):
			result = feed.sync(f.name, until="2027-12-31")
		self.assertEqual((result["status"], result["error"]), ("失敗", "再認証が必要です"))
		f.reload()
		self.assertEqual((f.last_status, f.last_error), ("失敗", "再認証が必要です"))
		self.assertFalse(frappe.db.exists("Bank Transaction", {"transaction_id": f"DemoProvider:{self.own}:x"}))
		# 途中で失敗したら、その回に登録した明細も残さない
		bad = [{"id": "ok", "date": "2027-12-02", "deposit": 100}, {"id": "bad", "date": "2027-12-03", "deposit": 1, "withdrawal": 1}]
		frappe.db.set_value("JP Bank Feed", f.name, "demo_data", json.dumps(bad))
		result = feed.sync(f.name, until="2027-12-31")
		self.assertEqual(result["status"], "失敗")
		self.assertFalse(frappe.db.exists("Bank Transaction", {"transaction_id": f"DemoProvider:{self.own}:ok"}))

	def test_validation_and_schedule(self):
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({"doctype": "JP Bank Feed", "bank_account": self.own, "provider": "契約していない取得元",
				"sync_from": "2027-12-01"}).insert()
		f = self.make_feed([], interval_hours=24)
		with patch("japan_banking.jp_bank.feed.sync") as sync:
			feed.sync_all()
			sync.assert_called_once_with(f.name)
			frappe.db.set_value("JP Bank Feed", f.name, "last_run", frappe.utils.now_datetime())
			sync.reset_mock()
			feed.sync_all()  # 間隔（24 時間）がたっていない
			sync.assert_not_called()
		# アクセストークンは暗号化して保存する
		f.reload()
		f.access_token = "secret-token"
		f.save()
		self.assertNotEqual(frappe.db.get_value("JP Bank Feed", f.name, "access_token"), "secret-token")
		self.assertEqual(feed.provider_for(frappe.get_doc("JP Bank Feed", f.name)).secret(), "secret-token")
