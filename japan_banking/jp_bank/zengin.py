"""全銀協規定フォーマット（総合振込・給与振込・賞与振込）のデータを作る。

1 レコード 120 バイト、Shift_JIS（コード区分 0）。ヘッダー（1）・データ（2）・トレーラー（8）・エンド（9）。
"""

from japan_banking.jp_bank.kana import to_zengin

RECORD = 120
KIND_CODES = {"総合振込": "21", "給与振込": "11", "賞与振込": "12"}
ACCOUNT_TYPE_CODES = {"普通": "1", "当座": "2", "貯蓄": "4", "その他": "9"}


class ZenginError(ValueError):
	pass


def _num(value, width, label):
	s = str(value or "").strip()
	if not s.isdigit() or len(s) > width:
		raise ZenginError(f"{label}は {width} 桁以内の数字にしてください（{value}）")
	return s.zfill(width)


def _kana(value, width, label):
	s = to_zengin(value or "", label)
	return s[:width].ljust(width)


def _check(record):
	if len(record.encode("cp932")) != RECORD:
		raise ZenginError(f"レコード長が {RECORD} バイトではありません：{record!r}")
	return record


def header(kind, requester_code, requester_name, transfer_date, bank_code, bank_name, branch_code, branch_name, account_type, account_number):
	return _check("".join([
		"1", KIND_CODES[kind], "0",
		_num(requester_code, 10, "依頼人コード"), _kana(requester_name, 40, "依頼人名"),
		transfer_date.strftime("%m%d"),
		_num(bank_code, 4, "仕向銀行番号"), _kana(bank_name, 15, "仕向銀行名"),
		_num(branch_code, 3, "仕向支店番号"), _kana(branch_name, 15, "仕向支店名"),
		ACCOUNT_TYPE_CODES[account_type or "普通"], _num(account_number, 7, "依頼人の口座番号"),
		" " * 17,
	]))


def data(bank_code, bank_name, branch_code, branch_name, account_type, account_number, payee_name, amount,
		customer_code1="", customer_code2="", new_code="0"):
	amount = int(amount)
	if amount <= 0:
		raise ZenginError(f"振込金額が 0 以下です（{payee_name}）")
	return _check("".join([
		"2",
		_num(bank_code, 4, "被仕向銀行番号"), _kana(bank_name, 15, "被仕向銀行名"),
		_num(branch_code, 3, "被仕向支店番号"), _kana(branch_name, 15, "被仕向支店名"),
		" " * 4,  # 手形交換所番号
		ACCOUNT_TYPE_CODES[account_type or "普通"], _num(account_number, 7, "受取人の口座番号"),
		_kana(payee_name, 30, "受取人名"),
		_num(amount, 10, "振込金額"),
		new_code,
		_kana(customer_code1, 10, "顧客コード1"), _kana(customer_code2, 10, "顧客コード2"),
		" ",  # 振込指定区分（銀行の既定に従う）
		" ",  # 識別表示
		" " * 7,
	]))


def trailer(count, total):
	return _check("8" + _num(count, 6, "合計件数") + _num(int(total), 12, "合計金額") + " " * 101)


def end():
	return "9" + " " * 119


def build(head, rows, newline="\r\n"):
	"""head は header() の引数（dict）、rows は data() の引数（dict）の並び。Shift_JIS のバイト列を返す。"""
	records = [header(**head)] + [data(**r) for r in rows]
	records += [trailer(len(rows), sum(int(r["amount"]) for r in rows)), end()]
	return (newline.join(records) + newline).encode("cp932")
