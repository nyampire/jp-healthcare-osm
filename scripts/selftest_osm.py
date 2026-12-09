#!/usr/bin/env python3
"""validate_osm.py 自身の逆テスト。

既知の不正なデータを検証器にかけ、狙った分類で検出されることを確かめる。
何も検出しない検証器は無意味なので、本番データが全件パスすることと同じくらい、
壊れた値をきちんと落とせることを確認する必要がある。

固定しているのは次の2件。
  T01 正常な地物。検出されないのが正しい
  T02 GeoJSON の座標が [緯度, 経度] の順で、name も空

  addr_province_mismatch を都道府県コードで突き合わせる検査に変えたことで、
  T04 の都道府県コードが実際の所在地（福島県）と食い違っていたことが判明した。
  T04 は addr_note_chiban 専用の題材で province の食い違いを狙ったものでは
  ないため、コードを福島県のものに直した。

  T10, T11 は addr_province_mismatch を都道府県コードで突き合わせる検査
  （PREF[都道府県コード] と addr:province の比較）専用の組。
  T10 は都道府県コードと addr:province が一致するが addr:full の先頭は
  県名で始まらない。addr:full の先頭と比較していた旧ロジックなら誤検出する
  組み合わせで、検出されないのが正しい（EXPECTED に入れない）。
  T11 は都道府県コードが addr:province と食い違うが、addr:full は
  addr:province と同じ文字列で始まる。旧ロジックでは見逃していた食い違いで、
  検出されるのが正しい。

  T12 から T21 は、薬局の name から分けた branch の検査（Issue #12）の組。
  T12 は正しく分けた行で、切れなかったローマ字を非タグ列に残している。
  T13 は official_name の末尾に括弧書きがある正しい行。どちらも検出しない。
  T14 は本店を、T15 は official_name に無い支店名を branch に出している。
  T16 は読みに支店名が残り、T17 は切れなかった英語名をタグにも出している。
  T18 は薬局でない行に branch がある。
  T19 と T20 は、official_name の末尾の括弧の中に支店名がある正しい行。
  T21 は、括弧の中の支店名と branch が違う。
"""

import collections
import csv
import os
import json
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPECTED = {("T02", "coord_order"), ("T02", "name_missing"),
            ("T03", "addr_hierarchy"), ("T04", "addr_note_chiban"),
            ("T05", "addr_province_mismatch"),
            ("T06", "coord_cross_city"), ("T07", "coord_cross_city"),
            ("T11", "addr_province_mismatch"),
            ("T14", "branch_shape"), ("T15", "branch_shape"),
            ("T16", "branch_uncut_name"), ("T17", "branch_dropped_mismatch"),
            ("T18", "branch_shape"), ("T21", "branch_shape")}


def main():
    tmp = tempfile.mkdtemp(prefix="osm-iryo-selftest-")
    try:
        for ext in (".csv", ".geojson"):
            shutil.copy(os.path.join(ROOT, "tests", "known_bad_osm" + ext),
                        os.path.join(tmp, "bad_osm" + ext))
        r = subprocess.run(
            [sys.executable, os.path.join(ROOT, "scripts", "validate_osm.py"),
             os.path.join(tmp, "bad_osm")],
            capture_output=True, text=True)
        report = os.path.join(tmp, "bad_osm_validation.csv")
        if not os.path.exists(report):
            print("検証結果が出力されませんでした。検証器が動作していません。")
            return 1
        with open(report, encoding="utf-8-sig", newline="") as f:
            got = {(x["ID"], x["種別"]) for x in csv.DictReader(f)}

        failed = 0
        print("=== validate_osm.py 逆テスト ===\n")
        for ident, kind in sorted(EXPECTED):
            ok = (ident, kind) in got
            if not ok:
                failed += 1
            print(f"  {'PASS' if ok else 'FAIL'}  {ident} を {kind} として検出")
        extra = got - EXPECTED
        ok = not extra
        if not ok:
            failed += 1
        print(f"  {'PASS' if ok else 'FAIL'}  期待しない検出が無い")
        if not ok:
            for x in sorted(extra):
                print(f"        余分な検出: {x[0]} {x[1]}")
        ok = r.returncode == 1
        if not ok:
            failed += 1
        print(f"  {'PASS' if ok else 'FAIL'}  不正データで終了コード 1 を返す")

        # addr_note_chiban だけを含むファイルは通さなければならない。
        # 住居表示未実施の町字では NJA が解決できなかった残余が note に残り、
        # その数字は実質的に地番になる。値は落とさず残す方針なので、
        # 分割するかどうかは利用者が件数を見て判断する。
        # ここで落とすと、方針として残している事象でパイプライン全体が止まる。
        only = os.path.join(tmp, "only_note_chiban")
        with open(os.path.join(tmp, "bad_osm.csv"), encoding="utf-8-sig",
                  newline="") as f:
            reader = csv.DictReader(f)
            header = reader.fieldnames
            rows = [x for x in reader if x["ID"] == "T04"]
        with open(only + ".csv", "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=header)
            w.writeheader()
            w.writerows(rows)
        with open(os.path.join(tmp, "bad_osm.geojson"), encoding="utf-8") as f:
            gj = json.load(f)
        gj["features"] = [x for x in gj["features"]
                          if x["properties"].get("_id") == "T04"]
        with open(only + ".geojson", "w", encoding="utf-8") as f:
            json.dump(gj, f, ensure_ascii=False)
        r2 = subprocess.run(
            [sys.executable, os.path.join(ROOT, "scripts", "validate_osm.py"), only],
            capture_output=True, text=True)
        ok = r2.returncode == 0
        if not ok:
            failed += 1
        print(f"  {'PASS' if ok else 'FAIL'}  addr_note_chiban だけなら終了コード 0 を返す")
        if not ok:
            print(f"        期待: 0 / 実際: {r2.returncode}")

        # 残余の列が消えたら検査が黙って無効になる経路を塞ぐ。
        # 残余は 2026-09-01 に OSM タグ（note）から非タグ列へ移した。
        # build_osm.py が列名を変えたり落としたりすると、addr_note_chiban は
        # 何も検出しないまま通り続ける。検出0件と区別がつかないので、
        # 列そのものの欠落を欠陥として拾えることを確かめる。
        # 直前の only は終了コード0なので、列を1つ落とすだけで 0 → 1 に
        # 変わることを見れば、検査が生きていることの証明になる。
        noresidue = os.path.join(tmp, "no_residue")
        with open(only + ".csv", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            cols = [c for c in reader.fieldnames if c != "未解釈の文字列"]
            rows = [{k: x[k] for k in cols} for x in reader]
        with open(noresidue + ".csv", "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)
        shutil.copy(only + ".geojson", noresidue + ".geojson")
        r3 = subprocess.run(
            [sys.executable, os.path.join(ROOT, "scripts", "validate_osm.py"),
             noresidue],
            capture_output=True, text=True)
        kinds = set()
        rep3 = noresidue + "_validation.csv"
        if os.path.exists(rep3):
            with open(rep3, encoding="utf-8-sig", newline="") as f:
                kinds = {x["種別"] for x in csv.DictReader(f)}
        ok = r3.returncode == 1 and "missing_column" in kinds
        if not ok:
            failed += 1
        print(f"  {'PASS' if ok else 'FAIL'}  残余の列が消えたら検査できないと分かる")
        if not ok:
            print(f"        終了コード {r3.returncode} / 検出 {sorted(kinds)}")

        # 都道府県別ファイルとの検算（I-2）。県別ファイルが無いときに何も
        # 検出しないことは上のブロックまでの実行（bad_osm と同じ tmp に
        # 県別ファイルを一切置いていない）で既に確かめている。ここでは
        # 県別ファイルを実際に置いた4つの分岐（一致 / 件数ずれ / 県が丸ごと
        # 無い / 全国に無いコードが紛れる）を確かめる。件数は bad_osm.csv の
        # 都道府県コードから動かないよう都度数え直し、ハードコードしない。
        with open(os.path.join(tmp, "bad_osm.csv"), encoding="utf-8-sig",
                  newline="") as f:
            code_counts = collections.Counter(
                x["都道府県コード"] for x in csv.DictReader(f))

        def write_pref_csv(code, n):
            path = os.path.join(tmp, f"{code}_pref{code}_bad.csv")
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["ID", "都道府県コード"])
                w.writerows([[f"{code}-{i}", code] for i in range(n)])

        def pref_split_kinds():
            subprocess.run(
                [sys.executable, os.path.join(ROOT, "scripts", "validate_osm.py"),
                 os.path.join(tmp, "bad_osm")],
                capture_output=True, text=True)
            with open(report, encoding="utf-8-sig", newline="") as f:
                return {x["種別"] for x in csv.DictReader(f)}

        PREF_SPLIT_KINDS = {"pref_split_row_mismatch", "pref_split_missing",
                            "pref_split_extra"}
        first_code = next(iter(code_counts))

        for code, n in code_counts.items():
            write_pref_csv(code, n)
        ok = not (pref_split_kinds() & PREF_SPLIT_KINDS)
        if not ok:
            failed += 1
        print(f"  {'PASS' if ok else 'FAIL'}  都道府県別ファイルが一致していれば検出しない")

        write_pref_csv(first_code, code_counts[first_code] - 1)  # 1件減らし、合計をずらす
        ok = "pref_split_row_mismatch" in pref_split_kinds()
        if not ok:
            failed += 1
        print(f"  {'PASS' if ok else 'FAIL'}  都道府県別ファイルの合計が全国とずれると検出する")

        write_pref_csv(first_code, code_counts[first_code])  # 件数を戻し、他の1県分を丸ごと消す
        missing_code = next(c for c in code_counts if c != first_code)
        os.remove(os.path.join(tmp, f"{missing_code}_pref{missing_code}_bad.csv"))
        ok = "pref_split_missing" in pref_split_kinds()
        if not ok:
            failed += 1
        print(f"  {'PASS' if ok else 'FAIL'}  都道府県が丸ごと無いと検出する")

        write_pref_csv(missing_code, code_counts[missing_code])  # 元に戻し、無いコードを1つ足す
        extra_code = next(c for c in ("01", "02", "03") if c not in code_counts)
        write_pref_csv(extra_code, 1)
        ok = "pref_split_extra" in pref_split_kinds()
        if not ok:
            failed += 1
        print(f"  {'PASS' if ok else 'FAIL'}  全国データに無い都道府県コードのファイルを検出する")
        os.remove(os.path.join(tmp, f"{extra_code}_pref{extra_code}_bad.csv"))


        # 座標の理由 と 備考 の先頭の一致（geocoded.csv との突き合わせ）。
        # build_addr.js は差し替えの理由を 座標の理由 と 備考 の両方へ書く。
        # build_osm.py は 備考 を作り直すときに 座標の理由 だけを運ぶので、
        # 2つが食い違うと OSM 側の備考だけが別のことを言う。
        # 本番の実行では output/build/<業態>_geocoded.csv がその隣にあるので、
        # 検証器がそれを読んで一致を見る。無ければ何もしない。
        def run_geocoded(rows):
            """OSM の出力と geocoded.csv を本番と同じ配置で作って検証器を走らせる。

            rows が None なら geocoded.csv を置かない。
            """
            root = os.path.join(tmp, "gc")
            shutil.rmtree(root, ignore_errors=True)
            osm_dir = os.path.join(root, "osm", "g")
            os.makedirs(osm_dir)
            with open(os.path.join(ROOT, "tests", "known_bad_osm.csv"),
                      encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                cols = reader.fieldnames
                good = [x for x in reader if x["ID"] == "T01"]
            base = os.path.join(osm_dir, "g_osm")
            with open(base + ".csv", "w", encoding="utf-8-sig", newline="") as f:
                w = csv.DictWriter(f, fieldnames=cols)
                w.writeheader()
                w.writerows(good)
            with open(base + ".geojson", "w", encoding="utf-8") as f:
                json.dump({"type": "FeatureCollection", "features": [
                    {"type": "Feature", "properties": {"_id": "T01"},
                     "geometry": {"type": "Point",
                                  "coordinates": [139.771, 35.681]}}]},
                          f, ensure_ascii=False)
            if rows is not None:
                os.makedirs(os.path.join(root, "build"))
                gpath = os.path.join(root, "build", "g_geocoded.csv")
                with open(gpath, "w", encoding="utf-8-sig", newline="") as f:
                    w = csv.writer(f)
                    w.writerow(["ID", "座標の理由", "備考"])
                    w.writerows(rows)
            res = subprocess.run(
                [sys.executable, os.path.join(ROOT, "scripts", "validate_osm.py"),
                 base], capture_output=True, text=True)
            kinds = set()
            rep = base + "_validation.csv"
            if os.path.exists(rep):
                with open(rep, encoding="utf-8-sig", newline="") as f:
                    kinds = {x["種別"] for x in csv.DictReader(f)}
            return res.returncode, kinds

        WHY = "元データの座標 35.0, 135.0 が兵庫県ではなく京都府の範囲にあるため、ジオコーダ座標を採用"
        agree = ["G1", WHY, WHY + " / 住所の未解釈部分: 3階"]
        disagree = ["G2", WHY, "住所の未解釈部分: 3階 / " + WHY]

        rc, kinds = run_geocoded(None)
        ok = rc == 0 and "coord_reason_mismatch" not in kinds
        if not ok:
            failed += 1
        print(f"  {'PASS' if ok else 'FAIL'}  geocoded.csv が無ければ検出しない")
        if not ok:
            print(f"        終了コード {rc} / 検出 {sorted(kinds)}")

        rc, kinds = run_geocoded([agree])
        ok = rc == 0 and "coord_reason_mismatch" not in kinds
        if not ok:
            failed += 1
        print(f"  {'PASS' if ok else 'FAIL'}  座標の理由が備考の先頭と一致すれば検出しない")
        if not ok:
            print(f"        終了コード {rc} / 検出 {sorted(kinds)}")

        rc, kinds = run_geocoded([agree, disagree])
        ok = rc == 1 and "coord_reason_mismatch" in kinds
        if not ok:
            failed += 1
        print(f"  {'PASS' if ok else 'FAIL'}  座標の理由が備考の先頭と食い違えば検出する")
        if not ok:
            print(f"        終了コード {rc} / 検出 {sorted(kinds)}")

        # EXPECTED の各件 + 単独の検査4件（余分な検出が無い / 不正データで1 /
        # addr_note_chiban だけなら0 / 残余の列が消えたら分かる）+ 県別分割4件
        # + 座標の理由と備考の突き合わせ3件。
        # ここを足し忘れると PASS の行数と集計がずれる。
        total = len(EXPECTED) + 4 + 4 + 3
        print(f"\n  {total - failed}/{total} 件")
        return 1 if failed else 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
