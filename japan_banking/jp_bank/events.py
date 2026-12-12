"""標準 DocType の保存時の処理：カナを全銀フォーマットの半角に、コードの桁を確かめる。"""

import frappe
from frappe import _

from japan_banking.jp_bank.kana import to_zengin


def _kana(doc, fieldname, label):
	if doc.get(fieldname):
		try:
			doc.set(fieldname, to_zengin(doc.get(fieldname), label))
		except ValueError as e:
			frappe.throw(str(e))


def _digits(doc, fieldname, width, label):
	value = (doc.get(fieldname) or "").strip()
	if value and (not value.isdigit() or len(value) != width):
		frappe.throw(_("{0}は {1} 桁の数字にしてください（{2}）").format(label, width, value))


def bank_validate(doc, method=None):
	_digits(doc, "jp_bank_code", 4, "金融機関コード")
	_kana(doc, "jp_bank_kana", "金融機関名（カナ）")


def bank_account_validate(doc, method=None):
	_digits(doc, "jp_branch_code", 3, "支店コード")
	value = (doc.get("jp_account_number") or "").strip()
	if value:
		if not value.isdigit() or len(value) > 7:
			frappe.throw(_("口座番号は 7 桁以内の数字にしてください（{0}）").format(value))
		doc.jp_account_number = value.zfill(7)
	_digits(doc, "jp_requester_code", 10, "依頼人コード")
	_kana(doc, "jp_branch_kana", "支店名（カナ）")
	_kana(doc, "jp_holder_kana", "口座名義（カナ）")


def customer_validate(doc, method=None):
	lines = [x.strip() for x in (doc.get("jp_payer_kana") or "").splitlines() if x.strip()]
	try:
		doc.jp_payer_kana = "\n".join(to_zengin(x, "振込名義（カナ）") for x in lines)
	except ValueError as e:
		frappe.throw(str(e))
