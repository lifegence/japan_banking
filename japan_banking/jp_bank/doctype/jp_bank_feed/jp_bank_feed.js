frappe.ui.form.on("JP Bank Feed", {
	onload(frm) {
		frappe.call("japan_banking.jp_bank.doctype.jp_bank_feed.jp_bank_feed.provider_options").then((r) => {
			frm.set_df_property("provider", "options", [""].concat(r.message || []));
		});
		frm.set_query("bank_account", () => ({ filters: { is_company_account: 1 } }));
	},
	refresh(frm) {
		if (!frm.is_new()) {
			frm.add_custom_button(__("今すぐ取得"), () => {
				frappe.call({
					method: "japan_banking.jp_bank.feed.sync_now",
					args: { feed_name: frm.doc.name },
					freeze: true,
				}).then((r) => {
					const m = r.message || {};
					if (m.status === "成功") {
						frappe.msgprint(__("登録 {0} 件、登録済み {1} 件、消込 {2} 件",
							[(m.created || []).length, m.skipped || 0, (m.reconciled || []).length]));
					} else {
						frappe.msgprint({ title: __("取得に失敗しました"), message: m.error, indicator: "red" });
					}
					frm.reload_doc();
				});
			});
		}
	},
});
