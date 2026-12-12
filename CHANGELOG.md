# 変更履歴

このファイルの形式は [Keep a Changelog](https://keepachangelog.com/ja/1.1.0/) に、
版の付け方は [Semantic Versioning](https://semver.org/lang/ja/) に従います。

## [0.1.0] - Unreleased

最初の版です。Frappe Framework v16・ERPNext v16 で動作します。

- 全銀協規定フォーマットの振込データ（総合振込・給与振込・賞与振込。120 バイト、Shift_JIS）
- 振込依頼（JP Bank Transfer）：支払期日までの未払いの購入請求書を仕入先ごとにまとめ、振込データを添付し、支払伝票の下書きを作る
- 金融機関・口座・得意先にカナ名義とコードの項目を追加。カナは保存時に全銀フォーマットの半角に直す
- 入金の消込：入金明細を振込依頼人名（カナ）で得意先に、金額で未入金の売上請求書に照合（1 件一致、古い順の合計、振込手数料の差額）
