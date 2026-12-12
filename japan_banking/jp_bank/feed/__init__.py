"""明細の自動取得（JP Bank Feed）。

口座（Bank Account）ごとに「取得元」（明細の連携サービスなど）を選び、前回以降の明細を取得して
ERPNext の銀行取引（Bank Transaction）として登録する。登録した入金は、既存の入金の消込
（振込依頼人名と金額での照合）にそのまま流れる。

取得元はアプリの hooks の ``jp_bank_feed_providers``（{名前: クラスのパス}）で追加できる。
クラスは ``Provider`` を継承し、``fetch`` で明細を返す。連携サービスとの契約ができたら、
そのサービスの取得元をここに加える。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, getdate, now_datetime, nowdate

DOCTYPE = "JP Bank Feed"


@dataclass
class FeedTransaction:
	"""取得した明細 1 件。external_id は取得元の中で一意で、変わらない値。"""

	external_id: str
	date: date
	deposit: float = 0
	withdrawal: float = 0
	description: str = ""
	payer_name: str = ""  # 振込依頼人名（カナ）。入金の消込に使う
	reference: str = ""
	currency: str = "JPY"


@dataclass
class FetchResult:
	transactions: list[FeedTransaction] = field(default_factory=list)
	cursor: str | None = None  # 次回の取得に渡す値（取得元が使う場合）


class FeedError(Exception):
	"""取得元の失敗（再認証が必要、接続できないなど）。"""


class Provider:
	label = ""

	def __init__(self, feed):
		self.feed = feed

	def fetch(self, since: date, until: date, cursor: str | None) -> FetchResult:
		raise NotImplementedError

	def secret(self) -> str | None:
		"""接続情報（アクセストークンなど）。暗号化して保存したものを取り出す。"""
		return self.feed.get_password("access_token", raise_exception=False)


def providers() -> dict[str, str]:
	# dict の hook は {名前: [パス, ...]} にまとめられる（後から入れたアプリが優先）
	out = {}
	for name, paths in (frappe.get_hooks("jp_bank_feed_providers") or {}).items():
		out[name] = paths[-1] if isinstance(paths, list) else paths
	return out


def provider_for(feed) -> Provider:
	path = providers().get(feed.provider)
	if not path:
		frappe.throw(_("取得元「{0}」がありません。").format(feed.provider))
	return frappe.get_attr(path)(feed)


def transaction_id(feed, external_id) -> str:
	return f"{feed.provider_key or feed.provider}:{feed.bank_account}:{external_id}"


def register(feed, tx: FeedTransaction) -> str | None:
	"""明細を銀行取引として登録する。既に登録済みなら None。"""
	tid = transaction_id(feed, tx.external_id)
	if frappe.db.exists("Bank Transaction", {"transaction_id": tid}):
		return None
	if flt(tx.deposit) and flt(tx.withdrawal):
		raise FeedError(_("入金と出金の両方がある明細です（{0}）").format(tx.external_id))
	doc = frappe.get_doc({"doctype": "Bank Transaction", "date": tx.date, "bank_account": feed.bank_account,
		"company": feed.company, "currency": tx.currency or "JPY", "deposit": flt(tx.deposit), "withdrawal": flt(tx.withdrawal),
		"description": tx.description or tx.payer_name, "bank_party_name": tx.payer_name or None,
		"reference_number": tx.reference or None, "transaction_id": tid})
	doc.insert(ignore_permissions=True)
	doc.submit()
	return doc.name


def sync(feed_name: str, until=None) -> dict:
	"""1 つの口座の明細を取得して登録する。結果を取得の記録に残す。"""
	feed = frappe.get_doc(DOCTYPE, feed_name)
	until = getdate(until or nowdate())
	if feed.last_synced_until:
		# 遅れて届く明細に備えて、前回の終了日から重ねて取得する（重複は除く）
		since = add_days(getdate(feed.last_synced_until), -cint(feed.overlap_days or 0))
	else:
		since = getdate(feed.sync_from or until)
	since = max(getdate(since), getdate(feed.sync_from)) if feed.sync_from else getdate(since)
	created, skipped = [], 0
	frappe.db.savepoint("jp_bank_feed")
	try:
		result = provider_for(feed).fetch(since, until, feed.cursor or None)
		for tx in sorted(result.transactions, key=lambda t: (t.date, t.external_id)):
			name = register(feed, tx)
			if name:
				created.append(name)
			else:
				skipped += 1
	except Exception as e:
		frappe.db.rollback(save_point="jp_bank_feed")
		message = str(e) if isinstance(e, (FeedError, frappe.ValidationError)) else _("取得に失敗しました：{0}").format(e)
		frappe.db.set_value(DOCTYPE, feed.name, {"last_run": now_datetime(), "last_status": "失敗", "last_error": message},
			update_modified=False)
		frappe.log_error(title=f"JP Bank Feed {feed.name}", message=frappe.get_traceback())
		return {"status": "失敗", "error": message, "created": []}
	values = {"last_run": now_datetime(), "last_status": "成功", "last_error": "", "last_synced_until": until,
		"last_count": len(created)}
	if result.cursor is not None:
		values["cursor"] = result.cursor
	frappe.db.set_value(DOCTYPE, feed.name, values, update_modified=False)
	reconciled = []
	if created and cint(feed.auto_reconcile):
		from japan_banking.jp_bank.deposits import reconcile_deposits

		results = reconcile_deposits(feed.bank_account, str(since), str(until))
		reconciled = [r for r in results if r.get("payment_entry")]
	return {"status": "成功", "created": created, "skipped": skipped, "reconciled": [r["bank_transaction"] for r in reconciled]}


def sync_all():
	"""定期実行：有効な口座の明細を取得する（1 時間ごと。取得の間隔は口座ごとの設定）。"""
	now = now_datetime()
	for row in frappe.get_all(DOCTYPE, filters={"enabled": 1}, fields=["name", "last_run", "interval_hours"]):
		hours = cint(row.interval_hours) or 24
		if row.last_run and (now - row.last_run).total_seconds() < hours * 3600 - 60:
			continue
		sync(row.name)
		frappe.db.commit()


@frappe.whitelist()
def sync_now(feed_name):
	frappe.has_permission(DOCTYPE, "write", doc=feed_name, throw=True)
	frappe.has_permission("Bank Transaction", "create", throw=True)
	return sync(feed_name)
