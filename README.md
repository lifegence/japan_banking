# Japan Banking

ERPNext 向けの、日本の銀行取引のアプリ。全銀協規定フォーマットの振込データの作成と、入金明細の取込・売掛金の消込を扱う。

[`japan_compliance`](https://github.com/lifegence/japan_compliance)（会計・消費税・インボイス）とは別のアプリで、単独でも導入できる。

## 対象範囲

| 機能 | 内容 | 状態 |
| :--- | :--- | :--- |
| 振込データ | 総合振込・給与振込・賞与振込（全銀協規定フォーマット、120 バイト、Shift_JIS） | 対応 |
| 支払予定 | 支払期日までの未払いの購入請求書を仕入先ごとにまとめ、振込データと支払伝票（下書き）を作る | 対応 |
| 入金の消込 | 入金明細（ERPNext の Bank Statement Import で取込）を、振込依頼人名（カナ）で得意先に、金額で未入金の売上請求書に照合し、入金伝票を作って照合済みにする。先方負担の振込手数料の差額にも対応 | 対応 |
| 手形・でんさい | — | 未定 |

## 設定

- 金融機関（Bank）：金融機関コード（4 桁）、金融機関名（カナ）
- 口座（Bank Account）：支店コード（3 桁）、支店名（カナ）、預金種目、口座番号（7 桁）、口座名義（カナ）。自社の口座には依頼人コード（10 桁）
- 得意先（Customer）：振込名義（カナ）。複数あれば 1 行に 1 つ。空欄なら得意先名で照合する
- 会社（Company）：振込手数料の科目と、振込手数料とみなす差額の上限
- カナは全角・ひらがなでも入力でき、保存時に全銀フォーマットの半角カナに直す（小書きは大きく、長音はハイフン）

## 必要環境

- Frappe Framework v16
- ERPNext v16

## インストール

```bash
bench get-app https://github.com/lifegence/japan_banking
bench --site <site> install-app japan_banking
```

## テスト

テストは [`japan_compliance`](https://github.com/lifegence/japan_compliance) のテスト用マスタ（架空の会社・取引先・品目）を使うため、テストを流すサイトには japan_compliance も入れる。

```bash
bench --site <site> set-config allow_tests true
bench --site <site> run-tests --app japan_banking
```

## 照合の順

1. 未入金の売上請求書 1 件と金額が一致
2. 支払期日の古い順に足した未入金の売上請求書の合計と一致
3. 1・2 で、差額が「振込手数料とみなす差額の上限」以内。差額は振込手数料として計上する

得意先が分からない入金、金額の合わない入金は、そのまま残す（ERPNext の Bank Reconciliation Tool で手で照合する）。

## 免責

- 振込データは、銀行に送る前に内容（件数・合計金額・振込先）を必ず確かめてください。銀行によって、振込指定区分や改行の有無などの扱いが異なることがあります。
- 本アプリは、法的・税務上・会計上の助言ではありません。

## ライセンス

GPL-3.0-or-later
