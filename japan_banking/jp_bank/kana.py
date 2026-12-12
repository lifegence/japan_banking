"""全銀フォーマットで使える半角文字への変換。"""

import re
import unicodedata

# 半角カナ（U+FF66〜FF9D）を NFKC で全角にした対応表を逆引きして作る
_HALF = {}
for _cp in range(0xFF66, 0xFF9E):
	_HALF.setdefault(unicodedata.normalize("NFKC", chr(_cp)), chr(_cp))
_HALF["゙"] = "ﾞ"  # 結合濁点
_HALF["゚"] = "ﾟ"  # 結合半濁点
_HALF["ー"] = "-"  # 全銀では長音は使えないためハイフンにする
_HALF["ヲ"] = "ｦ"
# 全銀では小書きのカナは使えないため大きいカナにする
_SMALL_TO_LARGE = str.maketrans("ｧｨｩｪｫｬｭｮｯ", "ｱｲｳｴｵﾔﾕﾖﾂ")
ALLOWED = re.compile(r"^[0-9A-Zｦｱ-ﾝﾞﾟ ()\-./｢｣,\\]*$")


def hiragana_to_katakana(value):
	return "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in value)


def to_zengin(value, label="カナ"):
	"""全角・半角のカナ、ひらがな、英数字を、半角カナ・半角英大文字・数字と全銀の記号にする。

	小書きのカナは大きいカナに、長音はハイフンにする。使えない文字（漢字など）が残れば ValueError。
	"""
	if not value:
		return value or ""
	s = hiragana_to_katakana(unicodedata.normalize("NFKC", value))
	s = unicodedata.normalize("NFD", s)  # 濁点を分ける（ガ → カ＋゛）
	s = "".join(_HALF.get(c, c) for c in s)
	s = s.upper().translate(_SMALL_TO_LARGE)
	s = s.replace("「", "｢").replace("」", "｣").replace("　", " ").replace("¥", "\\")
	s = re.sub(r" +", " ", s.strip())
	if not ALLOWED.match(s):
		raise ValueError(f"{label}に全銀フォーマットで使えない文字があります（{value}）")
	return s


def normalize_for_match(value):
	"""照合用：全銀の文字にしたうえで、空白・記号と法人格の略語（ｶ) など）を除く。"""
	try:
		s = to_zengin(value)
	except ValueError:
		s = unicodedata.normalize("NFKC", value or "").upper()
	s = re.sub(r"\((ｶ|ﾕ|ﾄﾞ|ｼﾔ|ｻﾞｲ|ｲ|ｶﾞｸ|ｼﾕｳ|ｲﾘﾖｳ|ﾄﾞｸ|ﾌﾞ|ｴｲ|ｶﾞ|ｺﾞ)\)?|\(?(ｶ|ﾕ)\)", "", s)
	return re.sub(r"[ ()\-./｢｣,\\]", "", s)
