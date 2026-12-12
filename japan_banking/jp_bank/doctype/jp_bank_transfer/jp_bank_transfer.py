"""振込依頼：支払予定の請求書から振込先をまとめ、全銀フォーマットの振込データを作る。

確定すると、振込データ（Shift_JIS のテキスト）を非公開ファイルとして添付し、仕入先ごとに支払伝票（Payment Entry）の下書きを作る。
銀行で振込が済んだら、支払伝票を確定する。
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate

from japan_banking.jp_bank import zengin


def bank_details(bank_account, label):
	"""口座の振込に使う項目。足りなければ止める。"""
	ba = frappe.get_cached_doc("Bank Account", bank_account)
	bank_code, bank_kana = frappe.get_cached_value("Bank", ba.bank, ["jp_bank_code", "jp_bank_kana"]) if ba.bank else (None, None)
	missing = [name for name, value in (("金融機関コード（金融機関）", bank_code), ("支店コード", ba.jp_branch_code),
		("口座番号", ba.jp_account_number), ("口座名義（カナ）", ba.jp_holder_kana)) if not value]
	if missing:
		frappe.throw(_("{0} の口座 {1} に、振込に必要な項目がありません：{2}").format(label, bank_account, "、".join(missing)))
	return frappe._dict(bank_code=bank_code, bank_name=bank_kana or "", branch_code=ba.jp_branch_code, branch_name=ba.jp_branch_kana or "",
		account_type=ba.jp_account_type or "普通", account_number=ba.jp_account_number, holder=ba.jp_holder_kana,
		requester_code=ba.jp_requester_code, gl_account=ba.account, party_type=ba.party_type, party=ba.party, company=ba.company,
		is_company_account=ba.is_company_account)


def default_bank_account(party_type, party):
	accounts = frappe.get_all("Bank Account", filters={"party_type": party_type, "party": party, "disabled": 0},
		fields=["name"], order_by="is_default desc, creation asc", limit=1)
	return accounts[0].name if accounts else None


class JPBankTransfer(Document):
	def validate(self):
		own = bank_details(self.bank_account, _("振込元"))
		if not own.is_company_account or own.company != self.company:
			frappe.throw(_("振込元の口座 {0} は、{1} の自社の口座ではありません。").format(self.bank_account, self.company))
		if not own.requester_code:
			frappe.throw(_("振込元の口座 {0} に依頼人コードがありません。").format(self.bank_account))
		seen = set()
		for row in self.items:
			details = bank_details(row.party_bank_account, row.party)
			if details.party and (details.party_type, details.party) != (row.party_type, row.party):
				frappe.throw(_("{0} 行目：口座 {1} は {2} の口座です。").format(row.idx, row.party_bank_account, details.party))
			if flt(row.amount) <= 0:
				frappe.throw(_("{0} 行目：振込金額が 0 以下です。").format(row.idx))
			if flt(row.amount) != int(flt(row.amount)):
				frappe.throw(_("{0} 行目：振込金額に円未満があります。").format(row.idx))
			for inv in self.invoice_list(row):
				if inv in seen:
					frappe.throw(_("請求書 {0} が 2 回入っています。").format(inv))
				seen.add(inv)
		taken = self.invoices_in_other_transfers()
		dup = sorted(seen & taken)
		if dup:
			frappe.throw(_("ほかの振込依頼に入っている請求書があります：{0}").format("、".join(dup)))
		self.total_count = len(self.items)
		self.total_amount = sum(flt(r.amount) for r in self.items)

	@staticmethod
	def invoice_list(row):
		return [x.strip() for x in (row.invoices or "").splitlines() if x.strip()]

	def invoices_in_other_transfers(self):
		rows = frappe.db.sql("""select i.invoices from `tabJP Bank Transfer Item` i join `tabJP Bank Transfer` t on t.name = i.parent
			where t.docstatus < 2 and t.company=%s and t.name != %s and ifnull(i.invoices, '') != ''""", (self.company, self.name or ""))
		return {x.strip() for (text,) in rows for x in text.splitlines() if x.strip()}

	@frappe.whitelist()
	def get_due_invoices(self):
		"""支払期日が期限までの未払いの購入請求書を、仕入先ごとにまとめて振込先に入れる。"""
		self.check_permission("write")
		upto = getdate(self.due_upto or self.transfer_date)
		taken = self.invoices_in_other_transfers()
		invoices = frappe.get_all("Purchase Invoice",
			filters={"company": self.company, "docstatus": 1, "outstanding_amount": (">", 0), "due_date": ("<=", upto), "on_hold": 0},
			fields=["name", "supplier", "outstanding_amount", "currency", "due_date"], order_by="supplier, due_date, name")
		by_supplier, skipped = {}, []
		company_currency = frappe.get_cached_value("Company", self.company, "default_currency")
		for inv in invoices:
			if inv.name in taken or inv.currency != company_currency:
				continue
			by_supplier.setdefault(inv.supplier, []).append(inv)
		self.set("items", [])
		for supplier, rows in by_supplier.items():
			account = default_bank_account("Supplier", supplier)
			if not account:
				skipped.append(supplier)
				continue
			self.append("items", {"party_type": "Supplier", "party": supplier, "party_bank_account": account,
				"amount": sum(flt(r.outstanding_amount) for r in rows), "invoices": "\n".join(r.name for r in rows)})
		if skipped:
			frappe.msgprint(_("振込先の口座が登録されていない仕入先は入れていません：{0}").format("、".join(skipped)), indicator="orange")
		return {"added": len(self.items), "skipped": skipped}

	def build_file(self):
		own = bank_details(self.bank_account, _("振込元"))
		head = dict(kind=self.transfer_type, requester_code=own.requester_code, requester_name=own.holder,
			transfer_date=getdate(self.transfer_date), bank_code=own.bank_code, bank_name=own.bank_name, branch_code=own.branch_code,
			branch_name=own.branch_name, account_type=own.account_type, account_number=own.account_number)
		rows = []
		for row in self.items:
			d = bank_details(row.party_bank_account, row.party)
			rows.append(dict(bank_code=d.bank_code, bank_name=d.bank_name, branch_code=d.branch_code, branch_name=d.branch_name,
				account_type=d.account_type, account_number=d.account_number, payee_name=d.holder, amount=int(flt(row.amount))))
		try:
			return zengin.build(head, rows)
		except zengin.ZenginError as e:
			frappe.throw(str(e))

	def on_submit(self):
		content = self.build_file()
		f = frappe.get_doc({"doctype": "File", "file_name": f"ZENGIN_{self.name}.txt", "attached_to_doctype": self.doctype,
			"attached_to_name": self.name, "is_private": 1, "content": content}).insert(ignore_permissions=True)
		self.db_set("file_url", f.file_url)
		for row in self.items:
			if row.party_type == "Supplier":
				row.db_set("payment_entry", self.make_payment_entry(row))

	def make_payment_entry(self, row):
		"""仕入先への支払伝票（下書き）。銀行で振込が済んだら確定する。"""
		own = bank_details(self.bank_account, _("振込元"))
		pe = frappe.get_doc({
			"doctype": "Payment Entry", "payment_type": "Pay", "company": self.company, "posting_date": self.transfer_date,
			"party_type": row.party_type, "party": row.party, "paid_from": own.gl_account, "bank_account": self.bank_account,
			"party_bank_account": row.party_bank_account, "paid_amount": row.amount, "received_amount": row.amount,
			"reference_no": self.name, "reference_date": self.transfer_date, "source_exchange_rate": 1, "target_exchange_rate": 1,
		})
		pe.setup_party_account_field()
		pe.set_missing_values()
		for inv in self.invoice_list(row):
			outstanding = frappe.db.get_value("Purchase Invoice", inv, "outstanding_amount")
			pe.append("references", {"reference_doctype": "Purchase Invoice", "reference_name": inv, "allocated_amount": outstanding})
		pe.set_amounts()
		pe.insert()
		return pe.name

	def before_cancel(self):
		done = [r.payment_entry for r in self.items if r.payment_entry and frappe.db.get_value("Payment Entry", r.payment_entry, "docstatus") == 1]
		if done:
			frappe.throw(_("確定した支払伝票があるため取り消せません：{0}").format("、".join(done)))

	def on_cancel(self):
		for row in self.items:
			if row.payment_entry and frappe.db.get_value("Payment Entry", row.payment_entry, "docstatus") == 0:
				name = row.payment_entry
				row.db_set("payment_entry", None)
				frappe.delete_doc("Payment Entry", name, ignore_permissions=True)
