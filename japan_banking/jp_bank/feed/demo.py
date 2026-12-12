"""テスト用の取得元：架空の明細を返す。連携サービスとの契約の前に、取得から入金の消込までの流れを確かめるために使う。

明細は「テスト用の明細」（JSON）に書いたものを返す。日付が取得の範囲に入るものだけを返し、
external_id はそのまま使う（同じ明細は二度登録されない）。

例：[{"id": "1", "date": "2026-12-01", "deposit": 11000, "payer_name": "ｶ)ﾃｽﾄｼﾖｳｼﾞ"}]
"""

import json

from frappe import _
from frappe.utils import getdate

from japan_banking.jp_bank.feed import FeedError, FeedTransaction, FetchResult, Provider


class DemoProvider(Provider):
	label = "テスト用（架空の明細）"

	def fetch(self, since, until, cursor):
		try:
			rows = json.loads(self.feed.demo_data or "[]")
		except ValueError as e:
			raise FeedError(_("テスト用の明細が JSON になっていません：{0}").format(e)) from e
		out = []
		for row in rows:
			d = getdate(row["date"])
			if since <= d <= until:
				out.append(FeedTransaction(external_id=str(row["id"]), date=d, deposit=row.get("deposit") or 0,
					withdrawal=row.get("withdrawal") or 0, description=row.get("description") or "",
					payer_name=row.get("payer_name") or "", reference=row.get("reference") or ""))
		return FetchResult(out, cursor=str(until))
