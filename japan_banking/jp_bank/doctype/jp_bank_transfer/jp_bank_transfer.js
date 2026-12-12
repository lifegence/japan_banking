frappe.ui.form.on("JP Bank Transfer", {
	setup(frm) {
		frm.set_query("bank_account", () => ({ filters: { company: frm.doc.company, is_company_account: 1 } }));
		frm.set_query("party_bank_account", "items", (doc, cdt, cdn) => {
			const row = locals[cdt][cdn];
			return { filters: { party_type: row.party_type, party: row.party } };
		});
	},
	refresh(frm) {
		if (frm.doc.docstatus === 0) {
			frm.add_custom_button(__("支払予定を取得"), () =>
				frm.call("get_due_invoices").then(() => frm.dirty() || frm.refresh_fields())
			);
		}
		if (frm.doc.docstatus === 1 && frm.doc.file_url) {
			frm.add_custom_button(__("振込データをダウンロード"), () => window.open(frm.doc.file_url));
		}
	},
});
