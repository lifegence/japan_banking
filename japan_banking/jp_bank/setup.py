"""標準 DocType に追加する項目（金融機関コード・支店コード・口座・カナ名義）。"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

ACCOUNT_TYPES = "普通\n当座\n貯蓄\nその他"

CUSTOM_FIELDS = {
	"Bank": [
		dict(fieldname="jp_bank_code", fieldtype="Data", label="金融機関コード", insert_after="bank_name", length=4, in_list_view=1,
			description="4 桁（全銀協の統一金融機関コード）"),
		dict(fieldname="jp_bank_kana", fieldtype="Data", label="金融機関名（カナ）", insert_after="jp_bank_code",
			description="振込データに入る名前。半角カナ 15 文字まで"),
	],
	"Bank Account": [
		dict(fieldname="jp_zengin_section", fieldtype="Section Break", label="振込（全銀）", insert_after="branch_code", collapsible=1),
		dict(fieldname="jp_branch_code", fieldtype="Data", label="支店コード", insert_after="jp_zengin_section", length=3, description="3 桁"),
		dict(fieldname="jp_branch_kana", fieldtype="Data", label="支店名（カナ）", insert_after="jp_branch_code"),
		dict(fieldname="jp_account_type", fieldtype="Select", label="預金種目", options=ACCOUNT_TYPES, default="普通", insert_after="jp_branch_kana"),
		dict(fieldname="jp_account_number", fieldtype="Data", label="口座番号", insert_after="jp_account_type", length=7, description="7 桁"),
		dict(fieldname="jp_zengin_cb", fieldtype="Column Break", insert_after="jp_account_number"),
		dict(fieldname="jp_holder_kana", fieldtype="Data", label="口座名義（カナ）", insert_after="jp_zengin_cb",
			description="振込データの受取人名・依頼人名。全角でも入力でき、保存時に半角カナに直す"),
		dict(fieldname="jp_requester_code", fieldtype="Data", label="依頼人コード（委託者コード）", insert_after="jp_holder_kana", length=10,
			depends_on="is_company_account", description="自社の口座だけ。銀行との契約で決まる 10 桁"),
	],
	"Customer": [
		dict(fieldname="jp_payer_kana", fieldtype="Small Text", label="振込名義（カナ）", insert_after="customer_name",
			description="入金明細の振込依頼人名と照合する。複数あれば 1 行に 1 つ"),
	],
}


def create_fields():
	create_custom_fields(CUSTOM_FIELDS, update=True)
