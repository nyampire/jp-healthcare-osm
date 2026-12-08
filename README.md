# jp-healthcare-osm

厚生労働省「医療情報ネット」のオープンデータを、OpenStreetMap で使えるタグへ変換する作業リポジトリです。

## 元データ

2026年6月1日時点 医療情報ネットのオープンデータ（厚生労働省）を使います。

配布元は https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/kenkou_iryou/iryou/newpage_43373.html です。
定義書は [医療情報ネット_オープンデータ定義書（利用者向け）](https://www.mhlw.go.jp/content/11121000/001306376.xlsx) にあります。

対象は5業態 206,043施設です。

| 業態 | ファイル | 施設数 |
|---|---|---:|
| 病院 | `01-1_hospital_facility_info_20260601.csv` / `01-2_hospital_speciality_hours_20260601.csv` | 7,715 |
| 診療所 | `02-1_clinic_facility_info_20260601.csv` / `02-2_clinic_speciality_hours_20260601.csv` | 80,155 |
| 歯科診療所 | `03-1_dental_facility_info_20260601.csv` / `03-2_dental_speciality_hours_20260601.csv` | 54,637 |
| 助産所 | `04_maternity_home_20260601.csv` | 2,138 |
| 薬局 | `05_pharmacy_20260601.csv` | 61,398 |

元データと生成物はこのリポジトリに含めていません。
合計375.9MBあり、うち1ファイルは GitHub の100MB制限を超えるためです。
配布元から取得してリポジトリ直下に置き、`npm run all` を実行すれば `output/` に再現できます。



## 使い方

```bash
git submodule update --init
npm install
npm run all
```

住所の構造化は `vendor/nja-osm-tags` が行うので、submodule の取得が要ります。
`nja-osm-tags` は型ストリッピングで TypeScript を直接実行するため、Node.js v26 以上が必要です。

住所データの取得先は環境変数 `NJA_API_BASE` で指定します。
設定は必須で、未設定なら `build_addr.js` が終了コード2で落ちます。
公開 API を指した場合も落とします。
公開 API が配信しているデータは手元に構築したものより古く、
20万件の問い合わせは相手にも負荷をかけるためです。
`japanese-addresses-v2` を手元に構築して指してください。
構築の手順は `vendor/nja-osm-tags/docs/local-mirror.md` にあります。

```bash
export NJA_API_BASE=/path/to/japanese-addresses-v2/out/api/ja
```

`npm run all` は生成、逆テスト、検証を通しで実行します。
業態を絞るときは `npm run build:pharmacy` や `npm run validate:dental` のように指定します。

出力した座標が実際にその施設を指しているかは
`npm run verify:coords:addr` と `npm run verify:coords:osm` で検算します。
前者は外部への通信がなく、後者は日本全体の `.osm.pbf` と `osmium` が要ります。

## 生成するタグ

| タグ | 対象業態 | 生成数 |
|---|---|---:|
| `amenity` | 助産所以外 | 194,872 |
| `healthcare` | 全業態 | 196,680 |
| `name` / `official_name` | 全業態 | 196,680 |
| `name:ja-Hira` | 全業態 | 150,774 |
| `name:ja-Latn` | 全業態 | 76,199 |
| `name:en` | 全業態 | 81,589 |
| `branch` | 薬局 | 24,806 |
| `opening_hours` | 全業態 | 193,652 |
| `healthcare:speciality` | 病院、診療所、歯科診療所 | 137,361 |
| `website` | 全業態 | 122,081 |
| `addr:full` | `addr:*` で住所を表しきれない行 | 141,463 |
| `addr:country` | 全業態 | 196,680 |
| `addr:province` | 全業態 | 196,680 |
| `addr:county` | 郡がある住所 | 11,633 |
| `addr:city` | 全業態 | 196,668 |
| `addr:suburb` | 政令指定都市の区など | 47,622 |
| `addr:quarter` | 町字の下に区分がある住所 | 8,599 |
| `addr:neighbourhood` | 誤った町字が出た行を除く全業態 | 192,672 |
| `addr:block_number` | 住居表示の明細と照合できた行 | 88,113 |
| `addr:housenumber` | 住居表示の明細と照合できた行 | 88,113 |
| `beds` | 病院、診療所 | 11,677 |
| `source` | 全業態 | 196,680 |

入力とは別の大字が町字として出た384行には `addr:neighbourhood` を付けていません。

NJA は `○○町` の `町` を落とした別名を町字パターンとして登録しています。
入力が指す町字を照合できたときはそちらが勝ちますが、照合できなかったときだけ
別名が最後に拾い、「町字を特定できず」ではなく「誤った町字」になります。
`神奈川県横浜市鶴見区鶴見中央` が `鶴見町` になり、`中央` が残余に落ちる形です。
元データ206,043行のうち401行で起きており、うち384行が出力に残ります。

誤った町字は OSM 上で別の場所を指すため、出さないほうがましと判断しました。
どの行がそれかは町字マスタに照会して決めています（`scripts/town_overmatch.js`）。
正しい町字の候補は備考と MapRoulette のタスクに回し、作業者に見せます。
町字を出さなかった行では `addr:full` を出力するので、元の住所文字列は失われません。

`addr:*` で号まで表せて、解釈できなかった文字列も残らない55,217行には、`addr:full` を付けていません。
OSM wiki の Key:addr:* が、`addr:full` を住所の構造が見当たらない場合のタグとしているためです。
詳細は [processing.md](docs/processing.md) の「addr:* で住所を表せた行では addr:full を出さない」にあります。

薬局の24,806行では、`name` から支店名を外して `branch` に出しています。
`レインボー薬局　上磯店` は、`name` が `レインボー薬局`、`branch` が `上磯店` になります。
`name:ja-Hira` と `name:ja-Latn` と `name:en` も店名の部分だけにし、店名と支店名に切れなかった値はタグに出しません。
その値は `<業態>_osm.csv` の末尾の非タグ列と MapRoulette のタスクに載せ、作業者に見せます。
詳細は [processing.md](docs/processing.md) の「薬局の支店名を branch に分ける」にあります。

`ref` 系のタグは付けていません。
医療情報ネットの ID を OSM のどのキーで持つかは合意が要るため、`ID` 列を残すに留めています。

`note` と `fixme` もタグにしていません。
住所のうち解釈できなかった残余（66,251件）と、番地の要素が3つ以上あった申し送り
（3,640件）は、`<業態>_osm.csv` の末尾の非タグ列と MapRoulette のタスクに載せ、
作業者に見せます。

タグにしない理由は、中身が入力住所から導けるためです。
病院データで測ると、`note` が付いた1,482件のうち1,384件（93.4%）は正規化すれば
元の住所文字列の部分文字列で、全件がパースの止まった位置で一致しました。
価値があるのは中身ではなく「入力のどこを解釈できなかったか」という指し示しのほうで、
それは作業者が見られる場所に残っていれば足ります。元の住所は `addr:full` に載るので
あとから参照もできます。

## 処理の流れ

業態ごとに4段階で下ごしらえし、全業態が揃ってから座標を直し、最後に結合します。

```
1. build_opening_hours.py  曜日フラグと時刻から opening_hours を組み立てる
2. build_speciality.py     診療科目コードを healthcare:speciality へ対応付ける
3. build_names.py          名称を正規化し name 系のタグを作る
4. build_addr.js           住所を addr:* に構造化し、座標が無い施設を補完する
                           番地が推定になった行は番地だけの住所で照合し直す
--- ここまで業態ごと。以降は全業態が揃ってから ---
5. fix_placeholder_coords.js  元データが穴埋めに入れた座標を捨てる
6. build_osm.py            以上を ID で結合し、CSV と GeoJSON を出す
```

5 は都道府県庁の代表点のように、複数の市区町村の施設が共有している座標を探します。
業態をまたいで数えないと見つからないので、1 から 4 とは別の段にしてあります。

4 は住所データを参照します。
取得先は環境変数 `NJA_API_BASE` で指定し、手元に構築したデータを指していなければ落ちます。

## 構成

```
scripts/
  build_opening_hours.py     曜日フラグと時刻から opening_hours を組み立てる
  build_speciality.py        診療科目コードを healthcare:speciality へ対応付ける
  build_names.py             名称を正規化し name 系のタグを作る
  branch_split.py            薬局の正式名称を店名と支店名に分ける
  build_addr.js              住所を addr:* に構造化し、座標が無い施設を補完する
  addr_columns.js            住所と座標を出力列に畳む純関数
  fix_placeholder_coords.js  元データが穴埋めに入れた座標を捨てる
  build_osm.py               各タグを結合し CSV と GeoJSON を出す
  build_maproulette.py       MapRoulette のタスクファイルを出す
  build_pref_bbox.js         都道府県の外接矩形の表を nja から生成する
  build_speciality_doc.py    対応表から docs/speciality-mapping.md を生成する
  validate_opening_hours.js  OSM の参照実装 opening_hours.js で全件検証する
  validate_speciality.py     語彙、書式、タグ値長を検証する
  validate_names.py          法人格の残留やかな変換漏れを検証する
  validate_osm.py            座標の範囲と順序、タグの形式を検証する
  selftest.js                opening_hours 検証器の逆テスト
  selftest_addr.js           住所の列を畳む純関数の逆テスト
  selftest_placeholder.js    穴埋めの座標を見分ける処理の逆テスト
  selftest_osm.py            OSM 出力検証器の逆テスト
  selftest_branch.py         店名と支店名の分け方の逆テスト
mapping/
  speciality_mapping.csv     診療科目コード127種から OSM 値への対応表
  speciality_rollup.csv      タグ値255文字を超えたときの畳み先
  facility_tags.csv          業態から amenity と healthcare への対応
  name_entity_prefixes.csv   法人格と運営主体の先頭パターン
  name_entity_suffixes.csv   法人名トークンの接尾辞
  name_facility_words.csv    施設種別語
  name_bracket_notes.csv     name から除く括弧書きの注記
  name_chain_words.csv       薬局の name に残すチェーン名
  name_overrides.csv         name を個別に指定する施設
  pref_bbox.csv              都道府県の外接矩形。県外を指す座標の判定に使う
tests/
  known_bad.csv              opening_hours 検証器の逆テスト用フィクスチャ
  known_bad_osm.csv          OSM 出力検証器の逆テスト用フィクスチャ
  known_bad_osm.geojson      同上
  known_bad_addr.csv         住所の列を畳む純関数の逆テスト用フィクスチャ
  known_bad_placeholder.csv  穴埋めの座標の逆テスト用フィクスチャ
  known_bad_placeholder_2.csv  同上。業態をまたぐ共有を作るための2つ目
vendor/
  nja-osm-tags/              住所を addr:* に変換する submodule
```

判断を含む対応付けはスクリプトに埋め込まず、`mapping/` の CSV に外出ししています。
書き換えて再実行すれば出力が変わります。
各表の「備考」列に、対応値が無いものや判断に迷った点を記録しています。

## 出力

`output/` に業態ごとのファイルを生成します。
元データの列は書き換えず、変換後の値は別列として持ちます。
除外や保留をした行は理由とともに全件が一覧に残るので、第三者が対比して検証できます。

スクリプトを実行せずに中身を確かめたい場合は、[`samples/`](samples/) に高知県の分を置いています。
GitHub 上でそのまま地図と表として読めます。

`output/` は役割ごとに分かれています。

| ディレクトリ | 中身 |
| --- | --- |
| `osm/<業態>/` | OSM 向けの成果物。全国1ファイルと、都道府県別のファイル |
| `build/` | 途中経過。`build_osm.py` の入力 |
| `reports/` | 検証結果と、除外・重複などの調査用ファイル |
| `maproulette/` | MapRoulette 向けのタスク（`npm run maproulette` で作る） |

都道府県別のファイルは `{コード}_{県名}_{業態}` の名前です。
`osm/hospital/13_東京都_hospital.csv` のようになります。

投入に使うのは次の2つです。

| ファイル | 内容 |
|---|---|
| `osm/<業態>/<業態>_osm.geojson` | 結合済みの点データ（全国）。JOSM で開ける |
| `osm/<業態>/<業態>_osm.csv` | 同じ内容の一覧（全国）。表計算ソフトで確認する用 |

MapRoulette を使う場合は `output/maproulette/` に別形式で出します。

```bash
npm run maproulette
```

都道府県ごとに分割した line-by-line GeoJSON を、233チャレンジ196,680タスク分出力します。
`index.csv` にチャレンジの一覧と件数が入ります。

途中の生成物と検証材料は次のとおりです。

| ファイル | 内容 |
|---|---|
| `build/<業態>_geocoded.csv` | 座標と住所。元の値、付与した値、住所から得た点、出典、精度レベル |
| `build/<業態>_names.csv` | 元の名称列と name 系タグ |
| `build/<業態>_opening_hours.csv` | opening_hours と要確認フラグ、備考 |
| `build/<業態>_speciality.csv` | healthcare:speciality と丸めた診療科の内訳 |
| `reports/<業態>_excluded.csv` | opening_hours から除外した区間の全件 |
| `reports/<業態>_conflicts.csv` | 曜日フラグと時刻が矛盾する行と、採用した判断 |
| `reports/<業態>_emergency.csv` | 救急科の診療時間（外来とは別枠） |
| `reports/*_validation.csv` | 検証で検出した項目 |

## 解説

変換処理の設計と、各判断の根拠となる実測値は [docs/processing.md](docs/processing.md) にあります。
元データの性質、フラグの論理が列名と逆になる点、誤入力の傾向もここで扱います。

診療科目コードと `healthcare:speciality` の対応は
[docs/speciality-mapping.md](docs/speciality-mapping.md) に一覧があります。
127コードすべてと、どの診療科がどの値に集まるかの逆引きを載せています。

このリポジトリは変換までを扱います。
OpenStreetMap へ投入する前に何を決める必要があるかは
[docs/status.md](docs/status.md) にあります。
また、実際にデータを利用する際には、必要に応じて[Import Guideline](https://wiki.openstreetmap.org/wiki/JA:Import/Guidelines)への準拠を行ってください。


## ライセンスと出典

スクリプトと対応表など、このリポジトリで作成した部分は MIT ライセンスです。
全文は [LICENSE](LICENSE) にあります。

変換対象となる厚生労働省の元データには公共データ利用規約（第1.0版）(PDL1.0) が適用されています。

スクリプト実行後、`output/` に出力されるデータは、上記データを編集、加工したものです。

### 出典明示

公共データ利用規約で必要とされる出典明示を以下に記載します。

スクリプトの利用者がデータを再配布する際には、以下の文言を含めてください。

```
「医療情報ネットのオープンデータ」（厚生労働省）（https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/kenkou_iryou/iryou/newpage_43373.html）を加工して作成
```

