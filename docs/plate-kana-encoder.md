# かな画像エンコーダーの学習と評価

r4のOCRモデルを初期値に、かな42文字を分類する画像エンコーダーを学習します。ナンバー領域を低解像度化し、検出枠に揺らぎを加えてかな領域を切り出します。評価は車両ごとの平均で集計します。

## データ

ローカルのNPZキャッシュには `crops`（JPEGのバイト配列）、`quads`（四隅）、`targets`（9列、欠損は-100）、`splits`、`groups` を入れます。かなは `targets[:, 4]` の `[空欄] + KANA` のインデックスです。学習には `train` を使い、実写の許可行リストをJSON配列で指定できます。同じ名前の `--cache` を繰り返すと一つのデータ源として扱います。画像とラベルはリポジトリに保存しません。

以下の `DATA` と `OUT` は各自のローカルディレクトリに置き換えてください。実写（real-cache）、NP1 実写、生成画像（generated）、描画合成（rendered）を既定の割合で混ぜます。必要なpipパッケージは `numpy`、`opencv-python-headless`、`pillow`、`torch`、`onnx`、`onnx2torch`、`onnxruntime` です。描画合成は `plates.py` と同じく `$WINDIR/Fonts` のフォントを使います。Windows以外では、同名のフォントを置いた `Fonts` ディレクトリの親を `WINDIR` に指定してください。

## 学習

エンコーダーを固定するベースラインと、全体を微調整する実験をそれぞれ3シードで実行します。

```sh
for seed in 0 1 2; do
  python tools/plate/train/finetune_kana_encoder.py \
    --cache real=DATA/real-cache.npz:DATA/allow.json \
    --cache np1=DATA/np1.npz --cache generated=DATA/generated.npz \
    --freeze-encoder --seed "$seed" --out "OUT/baseline-$seed"
  python tools/plate/train/finetune_kana_encoder.py \
    --cache real=DATA/real-cache.npz:DATA/allow.json \
    --cache np1=DATA/np1.npz --cache generated=DATA/generated.npz \
    --seed "$seed" --out "OUT/finetune-$seed"
done
```

各出力には重み、設定、確率を返すONNXモデルを保存します。`--share NAME=FLOAT` でデータ源の重みを変更できます。

## 評価

```sh
python tools/plate/train/evaluate_kana_encoder.py \
  --model 'baseline=OUT/baseline-*' --model 'finetune=OUT/finetune-*' \
  --eval val=DATA/val.npz --eval test=DATA/test.npz \
  --val val --ref baseline --px 10000,70,45 --json OUT/evaluation.json
```

検証セットの全幅を合わせ、フレーム単位の誤出力率が2%以下となる最小の信頼度しきい値を各シードで選びます。評価セットでは車両平均の正答率、クラス平均再現率、しきい値適用後の正答率・誤出力率、AURCを示します。差の信頼区間は車両単位の対応ありブートストラップで求めます。

## 結果

r4を初期値に3シードずつ学習し、シード平均で比較しました（単位は%、車両平均）。差は微調整からベースラインを引いた値で、括弧内は95%信頼区間です。幅はかな切り出し前のナンバー幅（px）、10000は原寸です。評価セットは実写テスト（125台）、EvalKit（68台）、Web収集画像（1338枚）です。

| 評価セット | 幅 | 正答率 ベースライン→微調整 | 差 | しきい値後の正答率 差 | 誤出力率 微調整 |
|---|---|---|---|---|---|
| 実写テスト | 原寸 | 89.6→94.0 | +4.4 [+1.4, +7.9] | +1.1 [-2.5, +4.5] | 0.8 |
| 実写テスト | 70 | 89.6→94.2 | +4.6 [+1.5, +8.1] | +1.4 [-1.6, +4.4] | 0.8 |
| 実写テスト | 45 | 80.7→88.0 | +7.4 [+2.9, +12.1] | +8.5 [+4.0, +13.4] | 0.8 |
| EvalKit | 原寸 | 44.8→53.2 | +8.4 [+2.9, +14.5] | +5.8 [-0.1, +12.5] | 0.9 |
| EvalKit | 70 | 37.5→49.1 | +11.6 [+6.8, +17.2] | +5.3 [-1.2, +12.4] | 0.9 |
| EvalKit | 45 | 18.9→33.6 | +14.7 [+9.3, +20.6] | +4.1 [-0.8, +9.1] | 1.8 |
| Web | 原寸 | 85.3→88.7 | +3.4 [+2.3, +4.6] | -2.7 [-4.4, -1.1] | 1.1 |
| Web | 70 | 80.2→86.5 | +6.3 [+4.9, +7.7] | +0.3 [-1.4, +1.9] | 1.0 |
| Web | 45 | 68.4→77.3 | +8.9 [+7.3, +10.5] | +5.3 [+3.3, +7.2] | 0.8 |

微調整は全条件で正答率を有意に上げ、低解像度ほど差が大きくなります。EvalKitのクラス平均再現率は原寸で25.7→39.2%です。しきい値適用後の正答率は45px相当の実写テストとWebで有意に改善しますが、Web原寸では低下します。これは検証セットで選んだしきい値が微調整モデルでは高め（約0.92、ベースラインは約0.81）になるためです。

教師ありコントラスト学習と高解像度からの知識蒸留も試しましたが、微調整単独を上回る改善はなかったため含めていません。

### 制約

- 上表はかな切り出し単体の分類精度です。エンジン全体での結果は次節に示します。
- EvalKitは68台と小さく、信頼区間が広くなっています。
- 評価セットは過去の実験でも参照しているため、完全な未見データではありません。

## エンジンへの組み込み

`--crop runtime` を学習コマンドに追加すると、エンジンと同じ切り出しで学習し、エンジン用の `kana-reader.onnx` と描画合成画像のみの `calibration.npy` も出力します。モデルはTFLite GPUデリゲートで全演算が動く形で書き出します。

```sh
python tools/plate/train/finetune_kana_encoder.py --crop runtime --out OUT/runtime
python tools/plate/train/convert_field_reader.py --candidate OUT/runtime --stem kana-reader --heads 1 --classes 43 --simplify --out OUT/ocr-kana.tflite
python tools/plate/train/evaluate_kana_field_reader.py \
  --reader old=models/plate/ocr-kana.tflite --reader new=OUT/ocr-kana.tflite \
  --rect new=0,0.45,0.23,0.90 --eval test=DATA/test.npz \
  --engine cpp --ref old --px 10000,70,45 --json OUT/field-evaluation.json
```

`plate-model.json` の `ocr.fieldReaders.kana` には `file`、`sha256`、`rect`、`headSizes`（`[43]`）と `soloThreshold` を指定します。かな読取り器の確信度が `soloThreshold` 以上で、本体OCRがかなを裏付けていないとき、エンジンはかなをこの読取り器の結果で埋めるか置き換えます。Androidでは同じ値を時系列投票の採用しきい値に使います。既定値（C++は無効、Androidは0.985）は従来の動作です。新しい読取り器はラベル平滑化により確信度が約0.95で頭打ちになるため、検証セットで0.80を選びました。

C++エンジンに静止画を入力した比較（シード0、%、車両平均、差の括弧内は95%信頼区間）です。現行はmainのエンジンとモデル、新はこのエンジンと読取り器です。

| 評価セット | 幅 | かな正答率 現行→新 | 差 | 誤読率 現行→新 | 差 |
|---|---|---|---|---|---|
| 実写テスト | 110 | 81.9→91.9 | +10.0 [+5.2, +15.2] | 2.25→1.95 | -0.30 [-1.20, +0.21] |
| 実写テスト | 70 | 81.5→91.6 | +10.1 [+5.4, +15.3] | 2.65→1.99 | -0.66 [-1.94, +0.22] |
| 実写テスト | 45 | 65.8→68.3 | +2.5 [+0.5, +5.3] | 5.61→4.63 | -0.99 [-2.80, +0.03] |
| EvalKit | 110 | 20.5→43.4 | +22.9 [+15.6, +30.9] | 10.69→14.17 | +3.48 [-2.84, +9.52] |
| EvalKit | 70 | 20.0→42.9 | +22.9 [+16.0, +30.6] | 10.61→14.47 | +3.86 [-1.20, +9.35] |
| EvalKit | 45 | 9.5→10.6 | +1.2 [+0.0, +2.6] | 13.73→15.68 | +1.95 [+0.82, +3.27] |
| Web | 110 | 60.9→79.3 | +18.4 [+16.4, +20.4] | 6.58→5.23 | -1.35 [-2.39, -0.30] |
| Web | 70 | 60.2→77.7 | +17.5 [+15.4, +19.7] | 6.58→4.63 | -1.94 [-3.21, -0.75] |
| Web | 45 | 37.1→39.7 | +2.5 [+1.7, +3.4] | 7.55→8.30 | +0.75 [+0.30, +1.27] |

45px相当では本体OCRが番号のみを読むパスが多く、読取り器が動かないため差は小さくなります。EvalKitと45pxでは誤読率がやや増えます。NP1実機（16フレーム×3回）では、読取り器はGPUで動き、1フレームの処理時間の中央値は現行218msに対し210ms、読取り可能フレームは13/16で同じでした。Androidアプリは実機で確認していません。
