#!/usr/bin/env python3
"""branch_split.py の逆テスト。

分ける形と分けない形を固定する。分けない形は、文字列だけでは店名の
終わりを決められない形と、支店名が場所を示さない形である。
読み仮名とローマ字と英語名は、店名の部分を決められたときだけ返す。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from branch_split import (borrow_reading, split_english,  # noqa: E402
                          split_misspelled_reading,
                          split_latn_by_reading, split_name, split_reading)
from validate_names import latn_unverified  # noqa: E402


def main():
    cases = []

    def eq(name, got, want):
        cases.append((name, got == want, got))

    # 1. name を分ける形
    eq("空白の位置で分ける", split_name("アイン薬局 塚ノ原店"), ("アイン薬局", "塚ノ原店"))
    eq("空白が無ければ最後の薬局の直後で分ける",
       split_name("つつじ薬局潮見店"), ("つつじ薬局", "潮見店"))
    eq("調剤薬局で終わる店名も分ける",
       split_name("かもめ調剤薬局東浜店"), ("かもめ調剤薬局", "東浜店"))
    eq("店名が薬局で終わらなくても空白があれば分ける",
       split_name("薬局マツモトキヨシ 松戸新田店"), ("薬局マツモトキヨシ", "松戸新田店"))
    eq("中黒の区切りを除いて分ける",
       split_name("なの花薬局・開成店"), ("なの花薬局", "開成店"))

    eq("薬局の直後の会社の種類を除いて分ける",
       split_name("さんあい薬局株式会社朝上店"), ("さんあい薬局", "朝上店"))
    eq("薬局と支店名の間の会社名も除いて分ける",
       split_name("緑薬局太田有限会社豊岡店"), ("緑薬局", "豊岡店"))
    eq("会社の種類の後ろに空白があっても除いて分ける",
       split_name("あおい調剤薬局株式会社 石原店"), ("あおい調剤薬局", "石原店"))
    eq("括弧の中の支店名を分ける",
       split_name("勝山薬局(石神店)"), ("勝山薬局", "石神店"))
    eq("かぎ括弧の中の支店名も分ける",
       split_name("うちだ調剤薬局「時津店」"), ("うちだ調剤薬局", "時津店"))

    # 2. name を分けない形
    eq("店で終わらなければ分けない", split_name("アイン薬局"), None)
    eq("空白の後ろにも薬局があれば分けない", split_name("辻薬店 辻薬局玄海町店"), None)
    eq("店名の前に会社名があれば分けない",
       split_name("SUS株式会社日之出調剤薬局 行啓店"), None)
    eq("会社名の後ろに店名が続けば分けない",
       split_name("ウエルシア薬局株式会社ウエルシア薬局赤羽台店"), None)
    eq("薬局で終わらない会社名は分けない",
       split_name("ナンバ薬品株式会社 柏林台支店"), None)
    eq("括弧の中が店で終わらなければ分けない", split_name("すみれ薬局(旧つつじ薬局)"), None)
    eq("括弧の中が本店なら分けない", split_name("すみれ薬局(本店)"), None)
    eq("括弧の前が薬局で終わらなければ分けない", split_name("ドラッグすみれ(潮見店)"), None)
    eq("空白が無く調剤薬局で始まれば分けない",
       split_name("調剤薬局ツルハドラッグ花川北店"), None)
    eq("薬局を含まず空白も無ければ分けない",
       split_name("ヘルスファーマシィタカキ大林店"), None)
    eq("本店は分けない", split_name("すみれ薬局本店"), None)
    eq("空白の後ろが本店でも分けない", split_name("川口薬局 本店"), None)
    eq("何号店は分けない", split_name("ビック薬局3号店"), None)
    eq("支店だけなら分けない", split_name("林薬局支店"), None)
    eq("空白の後ろが支店だけでも分けない", split_name("エンゼル薬局 支店"), None)
    eq("第何支店は分けない", split_name("秋山薬局 第3支店"), None)
    eq("地名の付いた支店は分ける", split_name("中村薬局上永谷支店"),
       ("中村薬局", "上永谷支店"))
    eq("支店名が店だけなら分けない", split_name("つがる薬局店"), None)
    eq("空白が2つ以上なら分けない", split_name("保険調剤 いちご薬局 星置店"), None)
    eq("店名が薬局だけになるなら分けない",
       split_name("薬局 マツモトキヨシ塩田店"), None)
    eq("空白が無く保険調剤薬局で始まれば分けない",
       split_name("保険調剤薬局タイキファーマシー高田店"), None)
    eq("ピリオドの区切りを除いて分ける",
       split_name("爽やか薬局.大宮店"), ("爽やか薬局", "大宮店"))

    # 3. 読み仮名とローマ字
    eq("読みをやっきょくの直後で切る",
       split_reading("れいんぼーやっきょくかみいそてん", "レインボー薬局", "やっきょく"),
       "れいんぼーやっきょく")
    eq("読みの空白が余分でもやっきょくで切る",
       split_reading("たんぽぽ やっきょく おおつてん", "たんぽぽ薬局", "やっきょく"),
       "たんぽぽ やっきょく")
    eq("店名が薬局で終わらなければ空白で切る",
       split_reading("やっきょくまつもときよし まつどしんでんてん",
                     "薬局マツモトキヨシ", "やっきょく"),
       "やっきょくまつもときよし")
    eq("やっきょくの誤記で空白も無ければ返さない",
       split_reading("ゆにすまいるやきょくやちよてん", "ユニスマイル薬局", "やっきょく"), "")
    eq("店名が薬局で終わりやっきょくが無ければ空白で切らない",
       split_reading("あいんふぁーましーず はこだてひよしてん", "アイン薬局", "やっきょく"), "")
    eq("ローマ字の大文字小文字を区別しない",
       split_reading("Sugi Yakkyoku Nammoriten", "スギ薬局", "yakkyoku"), "Sugi Yakkyoku")
    eq("ローマ字の末尾のハイフンを除く",
       split_reading("Sankyu-yakkyoku-shimokoujyakuten", "サンキュー薬局", "yakkyoku"),
       "Sankyu-yakkyoku")
    eq("薬局の直後に空白がある読みは、店名が続くので切らない",
       split_reading("ちょうざいやっきょく まつもときよしきたあやせてん",
                     "調剤薬局マツモトキヨシ", "やっきょく"), "")
    eq("yakkyoku の直後に空白があるローマ字も切らない",
       split_reading("Yakkyoku Midorifa-masi-dosidatenn",
                     "薬局ミドリファーマシー", "yakkyoku"), "")
    eq("空の値は空のまま", split_reading("", "アイン薬局", "やっきょく"), "")

    # 4. 同じ店名の行から読みを借りる
    eq("同じ店名の読みで始まれば借りる",
       borrow_reading("やっきょくまつもときよしえすぱるふくしまてん", {"やっきょくまつもときよし"}),
       "やっきょくまつもときよし")
    eq("借りても元の読みの空白は残す",
       borrow_reading("やっきょく たろーふぁーましー よつくらてん", {"やっきょくたろーふぁーましー"}),
       "やっきょく たろーふぁーましー")
    eq("いくつも当てはまれば長いほうを借りる",
       borrow_reading("やっきょくともずにしてん", {"やっきょく", "やっきょくともず"}),
       "やっきょくともず")
    eq("どの読みでも始まらなければ借りない",
       borrow_reading("あいんふぁーましーず はこだてひよしてん", {"あいんやっきょく"}), "")
    eq("読み全体と同じなら借りない",
       borrow_reading("あいんやっきょく", {"あいんやっきょく"}), "")
    eq("手がかりが無ければ借りない", borrow_reading("あいんやっきょく", None), "")

    # 「やっきょく」の誤字を直して切る。戻り値は店名の読みと支店名の読み
    ain = {"あいんやっきょく"}
    eq("誤字を直すと同じ店名の読みと一致すれば切る",
       split_misspelled_reading("あいんやっきょっく せんだいいずみまつもりてん", "アイン薬局", ain),
       ("あいんやっきょく", "せんだいいずみまつもりてん"))
    eq("字が抜けた誤字も直す",
       split_misspelled_reading("あいんやっきょなんようてん", "アイン薬局", ain),
       ("あいんやっきょく", "なんようてん"))
    eq("店名の中の空白は残す",
       split_misspelled_reading("あなたのまちの やっきよく どしょうまちてん",
                                "あなたの街の薬局", {"あなたのまちのやっきょく"}),
       ("あなたのまちの やっきょく", "どしょうまちてん"))
    eq("直しても同じ店名の読みと違えば切らない",
       split_misspelled_reading("さくらちようざいやつきよく すずかわてん", "さくら調剤薬局",
                                {"さくらちょうざいやっきょく"}), ("", ""))
    eq("比べる行が無ければ直さない",
       split_misspelled_reading("よこはまやきょくおおぐちえきまえてん", "横浜薬局", None), ("", ""))
    eq("店名が薬局で終わらなければ直さない",
       split_misspelled_reading("ちょうざいやっきょっくまつもときよしここてん",
                                "調剤薬局マツモトキヨシ", {"ちょうざいやっきょく"}), ("", ""))
    eq("誤字が2つあれば直さない",
       split_misspelled_reading("あいんやきょくあいんやきょくなんようてん", "アイン薬局", ain), ("", ""))

    # 5. 読みを手がかりにローマ字を切る
    eq("yakkyoku の誤記があっても読みで切る",
       split_latn_by_reading("Norden Yakkoku Kitachitoseten", "のるでんやっきょく", "きたちとせてん"),
       "Norden Yakkoku")
    eq("つながった綴りも読みで切る",
       split_latn_by_reading("Soudanyakyokusintokorozawaten", "そうだんやっきょく", "しんところざわてん"),
       "Soudanyakyoku")
    eq("前半が読みと合わなければ切らない",
       split_latn_by_reading("Furawa Yaxtukyoku Tagojunishiyaizuten", "ふらわーやっきょく",
                             "たごじゅうにしやいづてん"), "")
    eq("支店名の読みが無ければ切らない",
       split_latn_by_reading("Ain Yakkoku Nadogayaten", "あいんやっきょく", ""), "")

    # 6. 英語名
    eq("Pharmacy の直後で切る",
       split_english("Ain Pharmacy Kibikamogawaten", "アイン薬局"), "Ain Pharmacy")
    eq("Drugstore の直後で切る",
       split_english("Rainbow Drugstore Kamiiso Branch", "レインボー薬局"), "Rainbow Drugstore")
    eq("Pharmacy が無ければ返さない",
       split_english("Chozaiyakkyoku Tsuruha Drug Wakkanai sakae ten", "調剤薬局ツルハドラッグ"), "")
    eq("切ると括弧が閉じなければ返さない",
       split_english("Sogo Yakkyoku(Sogo Drugstore) Matsumotocho", "そうごう薬局"), "")
    eq("店名が薬局で終わらなければ返さない",
       split_english("Matsumoto Kiyoshi Pharmacy Matsudo", "薬局マツモトキヨシ"), "")

    # 7. validate_names.py が、ふりがなの無いローマ字を指摘する条件
    def row(hira="", latn="Ainyakkyoku", branch="", dropped=""):
        return {"name:ja-Hira": hira, "name:ja-Latn": latn, "branch": branch,
                "分けられなかった name:ja-Hira": dropped}

    eq("ふりがなが無いローマ字は指摘する", latn_unverified(row()), True)
    eq("支店名を分けてもふりがなが元から無ければ指摘する",
       latn_unverified(row(branch="南陽店")), True)
    eq("支店名を分けるときにふりがなを切れなかった行は指摘しない",
       latn_unverified(row(branch="南陽店", dropped="あいんやっきょなんようてん")), False)
    eq("支店名を分けていない行は、切れなかったふりがながあっても指摘する",
       latn_unverified(row(dropped="あいんやっきょなんようてん")), True)
    eq("ふりがながあれば指摘しない", latn_unverified(row(hira="あいんやっきょく")), False)

    failed = 0
    print("=== branch_split.py 逆テスト ===\n")
    for name, ok, got in cases:
        if not ok:
            failed += 1
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
        if not ok:
            print(f"        実際: {got!r}")
    print(f"\n  {len(cases) - failed}/{len(cases)} 件")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
