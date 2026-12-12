app_name = "japan_banking"
app_title = "Japan Banking"
app_publisher = "Lifegence Corporation"
app_description = "Japanese bank transfer (Zengin format) and bank deposit reconciliation for ERPNext"
app_email = "contact@lifegence.com"
app_license = "GPL-3.0-or-later"
required_apps = ["frappe/erpnext"]

after_install = "japan_banking.install.after_install"
after_migrate = "japan_banking.install.after_migrate"

doc_events = {
	"Bank": {"validate": "japan_banking.jp_bank.events.bank_validate"},
	"Bank Account": {"validate": "japan_banking.jp_bank.events.bank_account_validate"},
	"Customer": {"validate": "japan_banking.jp_bank.events.customer_validate"},
	"Bank Transaction": {"validate": "japan_banking.jp_bank.deposits.bank_transaction_validate"},
}

doctype_list_js = {"Bank Transaction": "public/js/bank_transaction_list.js"}

# 明細の自動取得：取得元（{名前: クラスのパス}）。連携サービスの取得元は、ほかのアプリからも同じ名前の hook で加えられる
jp_bank_feed_providers = {"テスト用（架空の明細）": "japan_banking.jp_bank.feed.demo.DemoProvider"}

scheduler_events = {"hourly": ["japan_banking.jp_bank.feed.sync_all"]}
