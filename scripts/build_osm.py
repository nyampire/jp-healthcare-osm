#!/usr/bin/env python3
"""各タグの生成結果を施設単位に結合し、OSM へ投入できる形にまとめる。

入力 (output/build/):
  <業態>_geocoded.csv       座標と住所（元の値と付与した値）
  <業態>_names.csv          name 系のタグ
  <業態>_opening_hours.csv  opening_hours
  <業態>_speciality.csv     healthcare:speciality と emergency（3業態のみ）
  NN-*_..._YYYYMMDD.csv     施設票（website、病床数など未加工の列）
  mapping/facility_tags.csv 業態から amenity と healthcare への対応

出力 (output/osm/<業態>/):
  <業態>_osm.csv      施設単位の全タグ。表計算ソフトで確認する用
  <業態>_osm.geojson  同じ内容の点データ。JOSM で開いて地図上で確認する用

処理方針:
  座標が無い施設は出力しない。OSM のノードを作れないため。
  正式名称が【休止】で始まる施設も出力しない。診療していないため。
  ただし件数は集計に出し、どの施設が落ちたかは <業態>_geocoded.csv で追える。

  タグの値が無い場合はその列を空にする。空文字のタグは OSM に入れない。

  ref 系のタグは付けない。医療情報ネットの ID を OSM のどのキーで持つかは
  投入の合意が要るため、決まるまで保留する。
  ID 列は残すので、合意後に付け直せる。
"""

import argparse
import collections
import csv
import glob
import json
import os
import re
import sys

from prefectures import PREF

SECTORS = {
    "hospital": ("病院", "01-1_hospital_facility_info_*.csv", "正式名称"),
    "clinic": ("診療所", "02-1_clinic_facility_info_*.csv", "正式名称"),
    "dental": ("歯科診療所", "03-1_dental_facility_info_*.csv", "正式名称"),
    "maternity": ("助産所", "04_maternity_home_*.csv", "正式名称"),
    "pharmacy": ("薬局", "05_pharmacy_*.csv", "名称"),
}

# 元データの出典。PDL1.0 は加工した旨と加工者の明示を求めている。
SOURCE = "厚生労働省 医療情報ネットのオープンデータ (2026-06-01)"

# 日本の範囲。ここを外れる座標は出力しない。
JP_BOUNDS = (20.0, 46.0, 122.0, 154.0)

# OSM のタグ値の上限
MAX_TAG_LENGTH = 255

RE_URL = re.compile(r"^https?://\S+$")
# 検索エンジンの転送 URL。施設のサイトではないので website には入れない。
RE_REDIRECT = re.compile(r"^https?://(www\.)?(bing\.com/ck/|google\.[a-z.]+/url\?|"
                         r"search\.yahoo\.[a-z.]+/)", re.I)
# スキームを欠いた裸のドメイン。先頭がドメイン名の形をしているものだけを対象にする。
RE_BARE_DOMAIN = re.compile(r"^[\w-]+(\.[\w-]+)+(/\S*)?$")
# コロンが抜けた表記。`http//example.jp` のような打ち間違い。
RE_MISSING_COLON = re.compile(r"^(https?)//(\S+)$")


# 薬局の支店名を branch に分けたが、店名の部分に切れなかった元の値（Issue #12）。
# タグには出さず、CSV の末尾と MapRoulette のタスクで作業者に見せる。
DROPPED_COLUMNS = ["分けられなかった name:ja-Hira", "分けられなかった name:ja-Latn",
                   "分けられなかった name:en"]


def resolve(base, pattern):
    hits = sorted(glob.glob(os.path.join(base, pattern)))
    if not hits:
        sys.exit(f"入力ファイルが見つかりません: {pattern}")
    return hits[-1]


def read_csv(path, key="ID"):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        return {r[key]: r for r in csv.DictReader(f)}


def load_facility_tags(path):
    """業態と条件から amenity, healthcare を引く表を返す。"""
    with open(path, encoding="utf-8-sig", newline="") as f:
        out = collections.defaultdict(dict)
        for r in csv.DictReader(f):
            out[r["業態"].strip()][r["条件"].strip()] = r
        return out


def fit_opening_hours(value):
    """opening_hours を 255 文字に収める。収まらない分は末尾の規則から落とす。

    休診日を個別に並べた施設では 396 文字になる例がある。
    先頭の曜日と時刻の規則が最も価値が高く、末尾の日付指定は個別の休診日なので、
    後ろから落として基本の営業時間を残す。
    """
    v = value.strip()
    if len(v) <= MAX_TAG_LENGTH:
        return v, ""
    rules = v.split("; ")
    dropped = []
    while rules and len("; ".join(rules)) > MAX_TAG_LENGTH:
        dropped.append(rules.pop())
    if not rules:
        return "", f"{MAX_TAG_LENGTH}文字を超え、残せる規則が無いため出力しない"
    return "; ".join(rules), (f"{MAX_TAG_LENGTH}文字を超えたため末尾の規則"
                              f"{len(dropped)}件を落とした: {'; '.join(reversed(dropped))[:80]}")


def clean_url(value):
    """website に入れられる形へ直す。直した内容は呼び出し側で備考に残す。

    元データにはスキームを欠いた裸のドメインと、コロンが抜けた表記が混じる。
    病院票では前者が473件、後者が34件あった。

    コロンの脱字は、書かれているスキームをそのまま活かして補う。
    裸のドメインはスキームが分からないので https を補う。現在のウェブでは https が
    既定で、http のみのサイトも https へ転送されるのが通例のため。
    どちらも元データに無い文字を足しているので、補った事実を記録する。
    """
    v = value.strip()
    if not v:
        return "", ""
    # 形式の照合より先に落とす。正しい形の URL でも長すぎればタグに入れられない。
    if RE_REDIRECT.match(v):
        return "", f"検索エンジンの転送 URL のため出力しない: {v[:60]}"
    if len(v) > MAX_TAG_LENGTH:
        return "", f"{MAX_TAG_LENGTH}文字を超えるため出力しない: {len(v)}文字"
    if RE_URL.match(v):
        return v, ""
    m = RE_MISSING_COLON.match(v)
    if m:
        return f"{m.group(1)}://{m.group(2)}", f"コロンの脱字を補った: {v[:60]}"
    if RE_BARE_DOMAIN.match(v):
        return f"https://{v}", f"website に https を補った: {v[:60]}"
    return "", f"website に使えない形式のため出力しない: {v[:60]}"


def join_notes(specific, common):
    """備考の1文を並べて1つの文字列にする。

    行ごとに違う文を先に、全行に同じ文字列で付く定型文を最後に置く。
    build_maproulette.py が _要確認 を200文字で切るため、並び順がそのまま
    「切られたときに何が残るか」を決める。全行に同じ文字列で付く文は、
    切られても失われるものが無い。行ごとに違う文は、その行からしか
    得られないため、先に置いて200文字の内側に残す。

    common に入る文は現在ない。施設種別の推定を告げる定型文がここに入って
    いたが、行を選り分けないため備考に書くのをやめた。並び順の規則は、
    業態共通の文を足すときのために残している。

    OSM の CSV の 備考 には両方とも出る。落ちるのは MapRoulette 側だけ。
    """
    return " / ".join([*specific, *common])


def coord_note(g):
    """ジオコーディングで座標を付けた行の 備考 に積む1文を返す。

    元データの座標を捨てた行は、捨てた値と理由が geocoded.csv の
    座標の理由 列に入っている。作業者はその値を見て、住所から推定した
    座標をそのまま使うか、元の値を調べ直すかを決められる。

    定型文に足すのではなく置き換える。build_maproulette.py が _要確認 を
    200文字で切るため、足す形だと備考の長い行で理由が消える。

    座標の理由 の列が無い古い geocoded.csv でも、定型文を返して動く。
    """
    why = (g.get("座標の理由") or "").strip()
    return why or f"座標は住所から付与（位置レベル{g['位置レベル']}）"


def emergency_tag(amenity, sp):
    """救急科の有無を emergency=yes として返す。出さないときは空文字。

    OSM wiki で emergency=* が文書化されているのは Tag:amenity=hospital の項
    なので、診療所（amenity=clinic と amenity=doctors）と歯科診療所には出さない。
    診療所で救急科を持つ施設は healthcare:speciality に emergency が残っており、
    タグを足しても情報が増えないという事情もある。

    値は <業態>_speciality.csv の emergency 列から取る。この列は
    healthcare:speciality を255文字へ短縮するより前に決まっているため、
    値が general の1語に潰れた病院でも救急科の有無が残る。
    """
    if amenity != "hospital":
        return ""
    return sp.get("emergency", "")


def resolve_neighbourhood(g):
    """addr:neighbourhood に出す値と、備考に積む1文を返す。

    NJA は `○○町` の `町` を落とした別名を町字パターンとして登録する。
    入力が指す町字を照合できなかった行では、その別名が最後に拾い、
    入力とは別の大字が町字として出る。実データで401行あった。
    誤った町字は OSM 上で別の場所を指すため、出さないほうがましと判断した。

    どの行がそれかは build_addr.js が町字マスタに照会して決め、
    正しい町字の候補を 町字の修正候補 列に入れている。判定の中身は
    scripts/town_overmatch.js にある。

    町字を出さなかった行では addr:full に元の住所文字列が残るので、
    情報は失われない。
    修正候補は備考に回し、MapRoulette で作業者に見せる。
    行ごとに違う文なので、200文字で切られても先頭に残る。

    町字の修正候補 の列が無い古い geocoded.csv でも、町字をそのまま返して動く。
    """
    fix = (g.get("町字の修正候補") or "").strip()
    if not fix:
        return g.get("addr:neighbourhood", ""), ""
    return "", ("町字が入力と別のものになったため addr:neighbourhood を"
                "タグ出力していない。"
                f"修正候補: {fix}")


def name_note(nm):
    """名称で 要確認 が立った行の 備考 に積む1文を返す。

    build_names.py は 備考 に処理の記録も書くが、そのうち作業者に頼むことが
    ある文だけを 要確認の理由 列に分けて入れている。法人格を除いた記録は
    診療所の全行に同じ形で当てはまるので写さない。写すのは、先頭トークンを
    運営主体と推定して落とした行だけである。

    要確認の理由 の列が無い古い names.csv でも、何も返さずに動く。
    """
    if not (nm.get("要確認") or "").strip():
        return ""
    return (nm.get("要確認の理由") or "").strip()


def hours_note(hr):
    """診療時間で 要確認 が立った行の 備考 に積む1文を返す。

    build_opening_hours.py は 備考 に処理の記録も書くが、そのうち作業者に
    頼むことがある文だけを 要確認の理由 列に分けて入れている。休診日を
    タグに入れ終えた記録は値が opening_hours の中にあるので写さない。

    選り分けを備考の文面からやると、文言を書き換えたときに黙って外れる。
    列で受け取るのはそのためである。

    要確認の理由 の列が無い古い opening_hours.csv でも、何も返さずに動く。
    """
    if not (hr.get("要確認") or "").strip():
        return ""
    return (hr.get("要確認の理由") or "").strip()


def number_note(g):
    """推定の番地を出さなかった行の 備考 に積む1文を返す。

    どの判定でも番地は出さない。vendor/nja-osm-tags/src/numbers.ts の
    ライセンス要件により、地番方式の番地は出さないと決まっているため、
    地番と確定することは出してはいけない値だと確定することである。
    変わるのは作業者が現地で何を調べるかで、地番と分かった行は住居表示を
    調べる作業になり、どちらの明細にも無い行は元データの住所そのものを疑う。

    判定は build_addr.js が町字の明細に照らして決め、番地の判定 列に
    入れている。判定の中身は scripts/number_source.js にある。

    判定を保留した行には、今までどおり推定であることだけを書く。
    番地の判定 の列が無い古い geocoded.csv でも、同じ文を返して動く。
    """
    judge = (g.get("番地の判定") or "").strip()
    if judge == "地番":
        return ("地番のため addr:block_number と addr:housenumber を"
                "タグ出力していない")
    if judge == "不一致":
        return ("番地が住居表示にも地番にも見つからないため "
                "addr:block_number と addr:housenumber をタグ出力していない")
    if judge == "判定不能":
        return "対応する住居表示レコードが無いため番地をタグ出力していない"
    return ("番地が推定のため addr:block_number と addr:housenumber を"
            "タグ出力していない")


def is_suspended(official_name):
    """休止中の施設かどうかを、正式名称の先頭の【休止】で判定する。

    休止中の施設を、診療中の施設として OSM に登録しないために使う。元データから
    【休止】が消えれば、次の出力から載る。
    """
    return official_name.strip().startswith("【休止】")


def needs_review(nm, hr, g, town_why, housenumber_dropped):
    """作業者の確認が要る行かどうかを決める。

    build_maproulette.py は 要確認 が立った行にしか備考をタスクへ載せない。
    町字を出さなかった行をここで立てないと、修正候補が作業者に届かない。
    実際、立てる前は384行のうち213行にしか候補が載らなかった。

    住所の町字が入力と別のものになった行は、住所そのものが確認の対象なので
    立てる意味も揃っている。番地を出さなかった行も同じで、元データに番地が
    あったが推定なので出さなかったのか、元データに番地が無かったのかは、
    出力を見ただけでは区別できない。前者なら作業者は現地を見れば済む。

    施設種別の推定（mapping/facility_tags.csv の 確度=broader）はここで
    立てない。診療所の72,962行すべてに同じ形で当てはまり、行を選り分けない
    ためで、立てていた頃は診療所77,188行のうち75,309行で立っていた。
    そのうち57,011行は、備考に業態共通の定型文しか無かった。
    """
    if nm.get("要確認") or hr.get("要確認") or g.get("要確認"):
        return "yes"
    if town_why or housenumber_dropped:
        return "yes"
    return ""


def check_pref_codes(rows):
    """都道府県コードが表にあることを、どのファイルも書き出す前に確かめる。

    書き出しの後で検査すると、検査に落ちても全国ファイルは既にディスクに
    残ってしまい、終了コードを見ずにファイルの有無だけで成否を判断する
    使い方をされると壊れた出力を正常と誤認しかねない。そのため書き出しより
    前にここで検査する。
    """
    for row in rows:
        fid, code = row[0], (row[1] or "").strip()
        if not code:
            sys.exit(f"都道府県コードが空の行があります: ID={fid}")
        if code not in PREF:
            sys.exit(f"都道府県コードが表にありません: {code} (ID={fid})")


def write_osm_files(base, rows, features, keys):
    """ある基準パスに対して .csv と .geojson の対を書き出す。

    全国ファイルと都道府県別ファイルとで書き出す形は同じなので、ここへ
    一本化する。別々に書いていると、片方だけ列を足したときに全国と県別で
    列がずれても気づけない。
    """
    with open(base + ".csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        # 末尾の列はタグではない。keys がタグ列の全体で、その後ろは
        # 作業者に渡す申し送りが並ぶ。GeoJSON 側には出さない。
        w.writerow(["ID", "都道府県コード", "lat", "lon", "座標の出典"] + keys
                   + ["要確認", "備考", "未解釈の文字列", "fixme の内容"]
                   + DROPPED_COLUMNS)
        for fid, pref, la, lo, origin, tags, review, note, residue, fixme, dropped in rows:
            w.writerow([fid, pref, la, lo, origin]
                       + [tags.get(k, "") for k in keys]
                       + [review, note, residue, fixme] + dropped)
    with open(base + ".geojson", "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": features},
                  f, ensure_ascii=False)


def clean_old_pref_files(out_dir, sector):
    """前回実行で残った都道府県別ファイルを掃除する。

    os.makedirs は既存ファイルを消さないため、今回0件になった県の
    <前回のコード>_<県名>_<業態>.csv/.geojson が残り続け、「osm/ は配るものが
    そのまま入っている場所」という前提が崩れる。書き出す前にここで消す。
    パターンを都道府県コード2桁 + 業態名に絞るのは、同じディレクトリにある
    全国ファイル（<業態>_osm.csv 等）や無関係なファイルを誤って消さないため。
    """
    for ext in (".csv", ".geojson"):
        for path in glob.glob(os.path.join(out_dir, f"[0-9][0-9]_*_{sector}{ext}")):
            os.remove(path)


def split_by_pref(rows, features, keys, out_dir, sector):
    """都道府県ごとにファイルを分ける。

    OSM への投入は地域単位で行うため、全国1ファイルからの切り出しを
    毎回やらずに済むようにする。県名は prefectures.PREF から取る。
    ここでも check_pref_codes を呼ぶのは、split_by_pref を直接呼ぶ側にも
    同じ保証を持たせるため（main() では、この関数の前に全国ファイルを
    書く時点で既に検査済みだが、それに依存しない）。
    """
    check_pref_codes(rows)
    # zip は短いほうに黙って合わせるため、件数がずれていても気づけない。
    # ここで検査して、黙って進ませないようにする。
    if len(rows) != len(features):
        sys.exit(f"rows と features の件数が一致しません: {len(rows)} / {len(features)}")

    groups = {}
    for row, feat in zip(rows, features):
        code = row[1].strip()
        groups.setdefault(code, ([], []))
        groups[code][0].append(row)
        groups[code][1].append(feat)

    os.makedirs(out_dir, exist_ok=True)
    clean_old_pref_files(out_dir, sector)
    for code in sorted(groups):
        grows, gfeats = groups[code]
        base = os.path.join(out_dir, f"{code}_{PREF[code]}_{sector}")
        write_osm_files(base, grows, gfeats, keys)
    return len(groups)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data-dir", default=".")
    p.add_argument("--out-dir", default="output")
    p.add_argument("--sector", default="hospital", choices=sorted(SECTORS))
    p.add_argument("--tags", default=os.path.join("mapping", "facility_tags.csv"))
    args = p.parse_args()

    label, pattern, name_col = SECTORS[args.sector]
    src = resolve(args.data_dir, pattern)
    ftags = load_facility_tags(args.tags)
    print(f"業態     : {label}")
    print(f"施設票   : {os.path.basename(src)}")

    build_dir = os.path.join(args.out_dir, "build")
    geo = read_csv(os.path.join(build_dir, f"{args.sector}_geocoded.csv"))
    names = read_csv(os.path.join(build_dir, f"{args.sector}_names.csv"))
    hours = read_csv(os.path.join(build_dir, f"{args.sector}_opening_hours.csv"))
    spec = read_csv(os.path.join(build_dir, f"{args.sector}_speciality.csv"))
    for label_, d in (("座標", geo), ("名称", names), ("時間", hours)):
        if not d:
            sys.exit(f"{label_}の生成結果がありません。先に build を実行してください。")
    print(f"結合元   : 座標 {len(geo):,} / 名称 {len(names):,} / 時間 {len(hours):,}"
          + (f" / 診療科 {len(spec):,}" if spec else ""))

    # 施設票から未加工のまま使う列を拾う
    with open(src, encoding="utf-8-sig", newline="") as f:
        r = csv.reader(f)
        idx = {h: n for n, h in enumerate(next(r))}
        raw = {}
        for row in r:
            raw[row[0]] = row
    has_web = next((c for c in ("案内用ホームページアドレス", "薬局のホームページアドレス")
                    if c in idx), None)
    has_beds = "合計病床数" in idx

    rows = []
    features = []
    stat = collections.Counter()

    for fid, g in geo.items():
        lat, lon = g["lat"].strip(), g["lon"].strip()
        if not lat or not lon:
            stat["座標が無く出力しない"] += 1
            continue
        la, lo = float(lat), float(lon)
        if not (JP_BOUNDS[0] < la < JP_BOUNDS[1] and JP_BOUNDS[2] < lo < JP_BOUNDS[3]):
            stat["座標が日本の範囲外で出力しない"] += 1
            continue

        nm = names.get(fid, {})
        if is_suspended(nm.get("official_name", "")):
            stat["休止中で出力しない"] += 1
            continue
        hr = hours.get(fid, {})
        sp = spec.get(fid, {})
        row = raw.get(fid, [])
        notes = []
        common = []

        # 施設種別。診療所だけ病床数で分ける
        cond = ""
        if args.sector == "clinic":
            beds = row[idx["合計病床数"]].strip() if row and has_beds else ""
            cond = "病床1以上" if beds.isdigit() and int(beds) > 0 else "病床0または空欄"
        ft = ftags[args.sector].get(cond) or ftags[args.sector].get("")
        if ft is None:
            sys.exit(f"施設種別の対応が見つかりません: {args.sector} / {cond}")
        if ft["確度"] == "broader":
            # 施設種別の推定は 備考 に書かない。amenity=doctors に倒した判断は
            # 診療所の全行に同じ形で当てはまり、その行については何も語らない。
            # 行ごとに書くと、MapRoulette の作業者は同じ85文字を繰り返し読む
            # ことになる。周知はチャレンジの説明に一度だけ置く。
            # 判断の根拠は mapping/facility_tags.csv の 備考 列に残っている。
            stat["施設種別が推定"] += 1

        website = ""
        if has_web and row:
            website, why = clean_url(row[idx[has_web]])
            if why:
                notes.append(why)
                stat["website を補った" if website else "website を落とした"] += 1

        beds_tag = ""
        if has_beds and row:
            b = row[idx["合計病床数"]].strip()
            if b.isdigit() and int(b) > 0:
                beds_tag = b

        if g["座標の出典"] == "ジオコーディング":
            notes.append(coord_note(g))
            stat["座標が付与"] += 1
            if (g.get("座標の理由") or "").strip():
                stat["捨てた座標を載せた"] += 1
        else:
            stat["座標が元データ"] += 1

        oh, why = fit_opening_hours(hr.get("opening_hours", ""))
        if why:
            notes.append(why)
            stat["opening_hours を短縮" if oh else "opening_hours を落とした"] += 1

        nw = name_note(nm)
        if nw:
            notes.append(nw)
            stat["名称の理由を写した"] += 1

        hw = hours_note(hr)
        if hw:
            notes.append(hw)
            stat["診療時間の理由を写した"] += 1

        # 推定の番地は出さない。台帳と突き合わせられた8,219件のうち番地が
        # 実在したのは33.9%で、街区符号が100を超える545件は0%だった。
        # 誤った番地は OSM 上で別の建物を指すため、無いほうがましと判断した。
        # 番地を出さなかった行では addr:full に元の住所文字列が残るので、
        # 情報は失われない。
        # 対象は 番地の根拠 列で数えられる。
        inferred = g.get("番地の根拠", "") == "推定"
        block_number = "" if inferred else g.get("addr:block_number", "")
        housenumber = "" if inferred else g.get("addr:housenumber", "")
        # 備考と 要確認 の両方がこの条件を見る。2箇所に書くと食い違うため
        # 1つの変数にまとめる。推定でも元データに番地が無ければ何も落ちない。
        housenumber_dropped = bool(
            inferred and (g.get("addr:block_number") or g.get("addr:housenumber")))
        if housenumber_dropped:
            notes.append(number_note(g))
            stat[f"番地の判定 {g.get('番地の判定') or '保留'}"] += 1

        neighbourhood, town_why = resolve_neighbourhood(g)
        if town_why:
            notes.append(town_why)
            stat["町字を出さなかった"] += 1

        # addr:* で住所がすべて表せる行では addr:full を出さない（Issue #8）。
        # OSM wiki の Key:addr:* は、addr:full を住所の構造が見当たらない
        # 場合に使うタグとしている。未解釈の文字列が残る行では、建物名や
        # 枝番（1番3-5号の -5 など）が addr:full にしか無いので残す。
        # 番地や町字を落とした行も、空の値で判定するので addr:full が残る。
        structured = bool(neighbourhood and block_number and housenumber
                          and not g.get("未解釈の文字列", ""))
        addr_full = "" if structured else g["元_所在地"]
        if structured:
            stat["addr:full を出さなかった"] += 1

        tags = {
            "amenity": ft["amenity"].strip(),
            "healthcare": ft["healthcare"].strip(),
            "name": nm.get("name", ""),
            "official_name": nm.get("official_name", ""),
            "alt_name": nm.get("alt_name", ""),
            "old_name": nm.get("old_name", ""),
            "branch": nm.get("branch", ""),
            "name:ja-Hira": nm.get("name:ja-Hira", ""),
            "name:ja-Latn": nm.get("name:ja-Latn", ""),
            "name:en": nm.get("name:en", ""),
            "opening_hours": oh,
            "healthcare:speciality": sp.get("healthcare:speciality", ""),
            "emergency": emergency_tag(ft["amenity"].strip(), sp),
            "website": website,
            "addr:full": addr_full,
            "addr:country": g.get("addr:country", ""),
            "addr:province": g.get("addr:province", ""),
            "addr:county": g.get("addr:county", ""),
            "addr:city": g.get("addr:city", ""),
            "addr:suburb": g.get("addr:suburb", ""),
            "addr:quarter": g.get("addr:quarter", ""),
            "addr:neighbourhood": neighbourhood,
            "addr:block_number": block_number,
            "addr:housenumber": housenumber,
            # note と fixme はタグにしない。上流 nja-osm-tags の Issue 5 で、
            # 残余は OSM オブジェクトに載せず MapRoulette で作業者に見せる
            # 方針に決めた。中身は入力住所から導ける（病院1,482件のうち
            # 1,384件が正規化すれば元の住所の部分文字列）ため、タグとして
            # 情報が増えていない。値は CSV の末尾列と MapRoulette に渡す。
            "beds": beds_tag,
            "source": SOURCE,
        }
        tags = {k: v for k, v in tags.items() if v}

        review = needs_review(nm, hr, g, town_why, housenumber_dropped)
        rows.append((fid, g["都道府県コード"], la, lo, g["座標の出典"], tags, review,
                     join_notes(notes, common),
                     g.get("未解釈の文字列", ""), g.get("fixme", ""),
                     [nm.get(c, "") for c in DROPPED_COLUMNS]))
        features.append({
            "type": "Feature",
            # GeoJSON は経度が先。緯度を先に置くと日本の施設が海上へ飛ぶ
            "geometry": {"type": "Point", "coordinates": [lo, la]},
            "properties": {**tags, "_id": fid, "_座標の出典": g["座標の出典"]},
        })
        stat["出力"] += 1

    # short_name は出さない。元データの 略称 は届出の記載で、OSM の
    # short_name が求める「通用している短い名前」と一致するか確かめられない。
    # 判定には使い続けるが、値は 要確認の理由 の文の中だけに出す。
    keys = ["amenity", "healthcare", "name", "official_name",
            "alt_name", "old_name", "branch",
            "name:ja-Hira", "name:ja-Latn", "name:en", "opening_hours",
            "healthcare:speciality", "emergency", "website", "addr:full",
            "addr:country", "addr:province", "addr:county", "addr:city",
            "addr:suburb", "addr:quarter", "addr:neighbourhood",
            "addr:block_number", "addr:housenumber",
            "beds", "source"]
    # 都道府県コードの検査は、全国・県別のどちらのファイルを書き出すよりも
    # 前に済ませる。後回しにすると、検査に落ちても全国ファイルだけは
    # 既にディスクに残ってしまうため。
    check_pref_codes(rows)

    osm_dir = os.path.join(args.out_dir, "osm", args.sector)
    os.makedirs(osm_dir, exist_ok=True)
    # base を1回だけ組み立てて書き出しと表示の両方で使い回す。別々に組み立てると
    # 片方だけ変えたときに「出力:」の表示が実際のファイルと食い違いうる。
    base = os.path.join(osm_dir, f"{args.sector}_osm")
    write_osm_files(base, rows, features, keys)

    n_pref = split_by_pref(rows, features, keys, osm_dir, args.sector)
    print(f"都道府県別 : {n_pref} 件のファイル対を書き出しました")

    print()
    for k in sorted(stat):
        print(f"  {k:<24} {stat[k]:>8,}")
    filled = collections.Counter()
    # 添字で取る。位置で展開すると、行に列を足すたびにここが黙って落ちる。
    for row in rows:
        tags = row[5]
        for k in keys:
            if tags.get(k):
                filled[k] += 1
    print("\n  タグの充足率:")
    for k in keys:
        n = filled[k]
        if n:
            print(f"    {k:<24} {n:>8,} ({n / max(len(rows), 1) * 100:5.1f}%)")
    print(f"\n出力: {base}.csv")
    print(f"      {base}.geojson")


if __name__ == "__main__":
    main()
