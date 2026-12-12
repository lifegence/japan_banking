"""入金の消込：銀行の入金明細（Bank Transaction）を、振込依頼人名（カナ）で得意先に結び付け、金額で売上請求書と照合する。

入金明細の取込は ERPNext の Bank Statement Import（CSV・Excel、列の対応付け）を使う。振込依頼人名は「Bank Party Name」に入れる。

照合の順：
1. 未入金の請求書 1 件と金額が一致
2. 古い順に足した未入金の請求書の合計と一致
3. 1・2 で、差額が会社の「振込手数料の差額の上限」以内（先方が手数料を差し引いて振り込んだ）。差額は振込手数料として計上する
"""

import frappe
from frappe import _
from frappe.utils import flt

from japan_banking.jp_bank.kana import normalize_for_match


def _customer_keys():
	keys = {}
	for c in frappe.get_all("Customer", filters={"disabled": 0}, fields=["name", "customer_name", "jp_payer_kana"]):
		names = [x for x in (c.jp_payer_kana or "").splitlines() if x.strip()] + [c.customer_name]
		for n in names:
			key = normalize_for_match(n)
			if key:
				keys.setdefault(key, set()).add(c.name)
	return keys


def match_customer(payer_name, keys=None):
	"""振込依頼人名から得意先を 1 つに決める。決まらなければ None。"""
	key = normalize_for_match(payer_name or "")
	if not key:
		return None
	found = (keys if keys is not None else _customer_keys()).get(key) or set()
	return next(iter(found)) if len(found) == 1 else None


def bank_transaction_validate(doc, method=None):
	"""入金で相手が決まっていなければ、振込依頼人名（カナ）で得意先を探す。"""
	if doc.party or not flt(doc.deposit):
		return
	customer = match_customer(doc.bank_party_name or doc.description)
	if customer:
		doc.party_type, doc.party = "Customer", customer


def find_invoices(company, customer, amount, tolerance=0):
	"""入金額に合う未入金の売上請求書と、差額（振込手数料）。合わなければ (None, 0)。"""
	currency = frappe.get_cached_value("Company", company, "default_currency")
	invoices = frappe.get_all("Sales Invoice",
		filters={"company": company, "customer": customer, "docstatus": 1, "outstanding_amount": (">", 0), "currency": currency},
		fields=["name", "outstanding_amount"], order_by="due_date asc, posting_date asc, name asc")
	amount = flt(amount)
	for allowed in (0, flt(tolerance)):
		for inv in invoices:
			fee = flt(inv.outstanding_amount) - amount
			if 0 <= fee <= allowed:
				return [inv], fee
		total, chosen = 0, []
		for inv in invoices:
			total += flt(inv.outstanding_amount)
			chosen.append(inv)
			fee = total - amount
			if 0 <= fee <= allowed:
				return chosen, fee
			if fee > allowed:
				break
	return None, 0


def make_receipt(bt, invoices, fee):
	"""入金の支払伝票（確定）を作り、入金明細と照合済みにする。"""
	from erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool import _reconcile_vouchers

	gl_account = frappe.db.get_value("Bank Account", bt.bank_account, "account")
	pe = frappe.get_doc({
		"doctype": "Payment Entry", "payment_type": "Receive", "company": bt.company, "posting_date": bt.date,
		"party_type": "Customer", "party": bt.party, "paid_to": gl_account, "bank_account": bt.bank_account,
		"paid_amount": bt.deposit, "received_amount": bt.deposit, "source_exchange_rate": 1, "target_exchange_rate": 1,
		"reference_no": bt.reference_number or bt.name, "reference_date": bt.date,
	})
	pe.setup_party_account_field()
	pe.set_missing_values()
	for inv in invoices:
		pe.append("references", {"reference_doctype": "Sales Invoice", "reference_name": inv.name, "allocated_amount": inv.outstanding_amount})
	if fee:
		account = frappe.get_cached_value("Company", bt.company, "jp_transfer_fee_account")
		pe.append("deductions", {"account": account, "amount": fee,
			"cost_center": frappe.get_cached_value("Company", bt.company, "cost_center")})
	pe.set_amounts()
	pe.insert()
	pe.submit()
	_reconcile_vouchers(bt.name, [{"payment_doctype": "Payment Entry", "payment_name": pe.name, "amount": bt.deposit}])
	return pe.name


@frappe.whitelist()
def reconcile_deposits(bank_account, from_date=None, to_date=None):
	"""未照合の入金明細を、得意先と未入金の売上請求書に照合して消し込む。結果の一覧を返す。"""
	frappe.has_permission("Payment Entry", "create", throw=True)
	frappe.has_permission("Bank Transaction", "write", throw=True)
	filters = {"bank_account": bank_account, "docstatus": 1, "deposit": (">", 0), "unallocated_amount": (">", 0)}
	if from_date and to_date:
		filters["date"] = ("between", [from_date, to_date])
	keys = _customer_keys()
	results = []
	for name in frappe.get_all("Bank Transaction", filters=filters, pluck="name", order_by="date asc, name asc"):
		bt = frappe.get_doc("Bank Transaction", name)
		if bt.unallocated_amount != bt.deposit:
			results.append({"bank_transaction": name, "result": _("一部照合済み（手で照合してください）")})
			continue
		if not bt.party:
			customer = match_customer(bt.bank_party_name or bt.description, keys)
			if customer:
				bt.db_set({"party_type": "Customer", "party": customer})
		if bt.party_type != "Customer" or not bt.party:
			results.append({"bank_transaction": name, "result": _("得意先が分からない")})
			continue
		tolerance = flt(frappe.get_cached_value("Company", bt.company, "jp_transfer_fee_tolerance"))
		if tolerance and not frappe.get_cached_value("Company", bt.company, "jp_transfer_fee_account"):
			tolerance = 0
		invoices, fee = find_invoices(bt.company, bt.party, bt.deposit, tolerance)
		if not invoices:
			results.append({"bank_transaction": name, "party": bt.party, "result": _("金額の合う請求書がない")})
			continue
		pe = make_receipt(bt, invoices, fee)
		results.append({"bank_transaction": name, "party": bt.party, "payment_entry": pe, "fee": fee,
			"invoices": [i.name for i in invoices], "result": _("消込済み")})
	return results
