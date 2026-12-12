import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from japan_banking.jp_bank import feed


class JPBankFeed(Document):
	def onload(self):
		self.set_onload("providers", list(feed.providers()))

	def validate(self):
		names = feed.providers()
		if self.provider not in names:
			frappe.throw(_("取得元は {0} のどれかにしてください。").format("、".join(names) or _("（なし）")))
		self.provider_key = names[self.provider].rsplit(".", 1)[-1]
		if not frappe.db.get_value("Bank Account", self.bank_account, "is_company_account"):
			frappe.throw(_("自社の口座を選んでください。"))
		if cint(self.interval_hours) < 1:
			self.interval_hours = 1
		if cint(self.overlap_days) < 0:
			self.overlap_days = 0


@frappe.whitelist()
def provider_options():
	return list(feed.providers())
