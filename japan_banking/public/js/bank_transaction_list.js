// 入金の消込：振込依頼人名（カナ）と金額で、得意先と売上請求書に照合する
(() => {
	const settings = (frappe.listview_settings["Bank Transaction"] = frappe.listview_settings["Bank Transaction"] || {});
	const onload = settings.onload;
	settings.onload = function (listview) {
		onload && onload(listview);
		listview.page.add_inner_button(__("入金を消込"), () => {
			const d = new frappe.ui.Dialog({
				title: __("入金を消込"),
				fields: [
					{ fieldname: "bank_account", fieldtype: "Link", label: __("口座"), options: "Bank Account", reqd: 1,
						get_query: () => ({ filters: { is_company_account: 1 } }) },
					{ fieldname: "from_date", fieldtype: "Date", label: __("開始日") },
					{ fieldname: "to_date", fieldtype: "Date", label: __("終了日") },
				],
				primary_action_label: __("消込"),
				primary_action(values) {
					frappe.call({ method: "japan_banking.jp_bank.deposits.reconcile_deposits", args: values, freeze: true }).then((r) => {
						d.hide();
						const rows = (r.message || []).map((x) =>
							`<tr><td>${x.bank_transaction}</td><td>${frappe.utils.escape_html(x.party || "")}</td><td>${x.result}</td><td>${x.payment_entry || ""}</td></tr>`
						).join("");
						frappe.msgprint({ title: __("入金の消込"), message: `<table class="table table-bordered"><tr><th>${__("入金明細")}</th><th>${__("得意先")}</th><th>${__("結果")}</th><th>${__("支払伝票")}</th></tr>${rows}</table>` });
						listview.refresh();
					});
				},
			});
			d.show();
		});
	};
})();
