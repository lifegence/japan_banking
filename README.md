# Japan Banking

ERPNext 向けの、日本の銀行取引のアプリ。全銀協規定フォーマットの振込データの作成と、入金明細の取込・売掛金の消込を扱う。

[`japan_compliance`](https://github.com/lifegence/japan_compliance)（会計・消費税・インボイス）とは別のアプリで、単独でも導入できる。

## 対象範囲

| 機能 | 内容 | 状態 |
| :--- | :--- | :--- |
| 振込データ | 総合振込・給与振込・賞与振込（全銀協規定フォーマット、120 バイト、Shift_JIS） | 対応 |
| 支払予定 | 支払期日までの未払いの購入請求書を仕入先ごとにまとめ、振込データと支払伝票（下書き）を作る | 対応 |
| 入金明細の取込・消込 | 振込依頼人名（カナ）と金額で、得意先と売上請求書を照合する | 予定 |
| 手形・でんさい | — | 未定 |

## 設定

- 金融機関（Bank）：金融機関コード（4 桁）、金融機関名（カナ）
- 口座（Bank Account）：支店コード（3 桁）、支店名（カナ）、預金種目、口座番号（7 桁）、口座名義（カナ）。自社の口座には依頼人コード（10 桁）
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

```bash
bench --site <site> set-config allow_tests true
bench --site <site> run-tests --app japan_banking
```

## 免責

- 振込データは、銀行に送る前に内容（件数・合計金額・振込先）を必ず確かめてください。銀行によって、振込指定区分や改行の有無などの扱いが異なることがあります。
- 本アプリは、法的・税務上・会計上の助言ではありません。

## ライセンス

GPL-3.0-or-later
