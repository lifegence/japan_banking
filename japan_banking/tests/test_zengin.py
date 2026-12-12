"""全銀フォーマットのレコードとカナの変換。"""

import datetime

from frappe.tests import UnitTestCase

from japan_banking.jp_bank import zengin
from japan_banking.jp_bank.kana import normalize_for_match, to_zengin

HEAD = dict(kind="総合振込", requester_code="1234567890", requester_name="ﾃｽﾄｼﾖｳｼﾞ(ｶ", transfer_date=datetime.date(2027, 12, 25),
	bank_code="0001", bank_name="ﾃｽﾄｷﾞﾝｺｳ", branch_code="001", branch_name="ﾎﾝﾃﾝ", account_type="普通", account_number="1234567")
ROW = dict(bank_code="0005", bank_name="ﾃｽﾄｼﾝｷﾝ", branch_code="123", branch_name="ｼﾌﾞﾔ", account_type="当座",
	account_number="7654321", payee_name="ｶ)ﾃｽﾄｼｲﾚ", amount=110000)


class TestKana(UnitTestCase):
	def test_to_zengin(self):
		self.assertEqual(to_zengin("テストショウジ（カ"), "ﾃｽﾄｼﾖｳｼﾞ(ｶ")
		self.assertEqual(to_zengin("ぱーてぃー"), "ﾊﾟ-ﾃｲ-")
		self.assertEqual(to_zengin("abc ｶﾞｯｺｳ　1"), "ABC ｶﾞﾂｺｳ 1")
		self.assertRaises(ValueError, to_zengin, "株式会社テスト")

	def test_match_ignores_legal_form_and_spaces(self):
		self.assertEqual(normalize_for_match("カ）テスト　ショウジ"), normalize_for_match("ﾃｽﾄｼﾖｳｼﾞ(ｶ"))


class TestRecords(UnitTestCase):
	def test_header_layout(self):
		h = zengin.header(**HEAD)
		self.assertEqual(len(h.encode("cp932")), 120)
		self.assertEqual(h[:4], "1210")
		self.assertEqual(h[4:14], "1234567890")
		self.assertEqual(h[14:54].rstrip(), "ﾃｽﾄｼﾖｳｼﾞ(ｶ")
		self.assertEqual(h[54:58], "1225")
		self.assertEqual(h[58:62], "0001")
		self.assertEqual(h[77:80], "001")
		self.assertEqual(h[95:103], "11234567")

	def test_data_layout(self):
		d = zengin.data(**ROW)
		self.assertEqual(len(d.encode("cp932")), 120)
		self.assertEqual(d[0:5], "20005")
		self.assertEqual(d[20:23], "123")
		self.assertEqual(d[38:42], "    ")
		self.assertEqual(d[42:50], "27654321")
		self.assertEqual(d[50:80].rstrip(), "ｶ)ﾃｽﾄｼｲﾚ")
		self.assertEqual(d[80:90], "0000110000")

	def test_file(self):
		content = zengin.build(HEAD, [ROW, dict(ROW, amount=5500)])
		lines = content.decode("cp932").split("\r\n")
		self.assertEqual([line[0] for line in lines[:-1]], ["1", "2", "2", "8", "9"])
		self.assertEqual(lines[3][:19], "8000002000000115500")
		self.assertTrue(all(len(line.encode("cp932")) == 120 for line in lines[:-1]))

	def test_errors(self):
		self.assertRaises(zengin.ZenginError, zengin.data, **dict(ROW, amount=0))
		self.assertRaises(zengin.ZenginError, zengin.data, **dict(ROW, branch_code="12A"))
		self.assertRaises(zengin.ZenginError, zengin.data, **dict(ROW, amount=12345678901))
