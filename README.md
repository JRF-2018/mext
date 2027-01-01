# mext

**AI が文書の論証を読んだ結果を、人が監査できる形にする道具。** AI は、文書（論説・判決・契約・評論・ブログなど）の論証を、法的推論の形式言語 Matcha に書き起こす。mext はそれをデフォルト論理として決定論的に計算する。AI の解釈はすべて理由つきでファイルに残り、機械「的」に変換された部分は人がたどれる。

内容は、Matcha の構文チェッカ、Reiter／優先度付き Extension の計算・検証（Lean 証明つき）、感度分析・読みの比較などの分析コマンド、そして Claude Code スキル（任意の文書の論証を分析する「mext分析」「matcha分析」、読みを比べる「mext-compare」など）。

*mext makes an AI's reading of an argument auditable: the AI transcribes the argument of any document into the legal-reasoning language Matcha, and mext computes it deterministically as default logic, so that every interpretive judgment is recorded with its reason and every mechanical step can be traced.* **English: [README.en.md](README.en.md)**

> **注意**
> - [Matcha](https://www.elecode.jp/matcha) は花房孟胤氏による法的推論の形式言語である。本リポジトリはその文法を、公開されている用例から読み取って実装したものである。
> - 本リポジトリの例外記法 **Matcha-D（`!>` / `>> not`・`>> !` / `:: 優先`（`:: priority`）/ `:: 択一`（`:: exclusive`）/ 見方の宣言、主張への `as` 名前付け、英文のための `"要件"`）は非公式の拡張で、Elecode／花房氏とは無関係である**。
> - 名前付けの `as`・参照の `$`・見出しの `::`・コメントの `//` は、花房氏の連載の用例にあるものを使っている（詳しくは [docs/matcha_grammar.md](docs/matcha_grammar.md) §1・§5）。

## なぜ mext か

AI に「この文書の論証は正しいか」と聞けば、もっともらしい答えが返ってくる。けれども、その答えがどの読みと、どの判断に依存しているかは、文章からは見えない。mext は AI の分析を、人が疑える単位に分ける。

- **AI の判断を表に出す**: 書き起こしの各行に、原文の出典（引用）を付ける。補った前提、落としたもの、結び方（AND / OR）が原文に明示されているか読みかを記録する。「事実@評価」の評価の審査（ok / doubtful / reject）、命題の同一・否定などの判断は、すべて `.mext` の `[ai]` に理由つきで書く。
- **機械「的」な部分を人が追える**: Matcha からデフォルト理論への変換、Extension の計算と検証は決定論的で、同じ入力からは同じ結果が出る。どの結論がどの規則と評価から導かれたかを `explain` でたどれ、計算そのものは Lean で検査できる。形式化の意義は、この部分を人が追いやすいことにある。
- **何に依存しているかを計算で示す**: 感度分析は、どの評価や補った前提を外すと結論が崩れるかを示す。あわせて、対立する命題のない結論の数、未審査や doubtful の評価の数、結論を左右する結び方など、「結果を強く読みすぎない」ための検証の範囲を必ず出す。
- **読みどうしを比べる**: 同じ文書を別々の AI や人が書き起こした読みを突き合わせ、両方に共通する弱点（原文の論証の争点の候補）と、一方の読みでしか現れない結果（書き起こしの選択の結果）を分ける。
- **手順を点検する**: `mext audit` が、出典・メモ・事前の予測・審査などの記録の抜けを一覧にし、`mext lint` が書き起こしの粗さ（同語反復の評価、原文に見当たらない引用など）を知らせる。

mext は論証の「正しさ」を判定しない。示すのは、書き起こした理論の中で何が導け、それが何に依存しているかであり、そのうえで原文に戻るべき箇所を指す。Claude（Opus・Sonnet・Haiku）と Codex（GPT-6.1-Sol）で試してきた。試験の記録の一部は [examples/analysis/](examples/analysis/) にある。

形式化にも、余白を消す形式化と、余白がどこにあるかを示す形式化がある。mext が目指すのは後者である。評価の要件（「正当な理由」「故意」など）は論理の中で決めず、`@評価` として印を付けて残し、条文や論証だけで結論が一つに決まらないときは、無理に決めずに複数の Extension として示す。

## なぜ mext とともに論証すると便利なのか

mext は、ほかの人の文書を分析するだけでなく、自分の論証を書き、直していくときにも使える。実際の議論は「ふつうはこう言える。ただし…」と進み、新しい事実や反論が出れば、正しく導いた結論も引っ込める。文章だけで論証していると、一か所を直したときに、どの結論がまだ言えるのかを自分で追い直さなければならない。mext はそこを計算する。

- **留保を留保のまま書ける**: 例外や、まだ答えていない反論を、消さずに論証の中に置ける。決着のつかない主張どうしは複数の Extension に分かれ、どちらに立っても言えることを取り出せる。
- **次に何を固めるべきかが分かる**: 立証の手段のない要件（`mext lint`）、外すと結論が崩れる前提（`mext sensitivity`）、足すと結論が覆る事実（`--additions`）が並ぶ。調べものや実験を、結論に効く所から始められる。
- **反論に、種類を分けて答えられる**: 「結論が違う」（`>> not`）と「その理由はここでは効かない」（`!>`）を書き分ける。どちらの反論かで、答え方も、残る結論も変わる。
- **自分の答えがどこまで届くかを確かめられる**: 事例を変え（`mext scenarios`）、同じ問いへの別の答えに立って（`mext frames`）、何が言えて何が残るかを見る。
- **考えを変えた跡が残る**: 直す前と後を比べ（`mext diff`）、何が加わって結論が覆ったかを示せる。前の判断を、ただの誤りとせずに「あの時点の根拠では正しかった」と言える。

**Lean のような証明の道具が「前提を認めるなら、結論は動かない」ことを確かめるのに対し、mext は「結論が、何によって、どう動くか」を扱う。** 同じことを Lean で書けないわけではなく、mext の計算結果も Lean で検査できる。違いは、誰の主張で、何が例外かを、文章に近い形のまま書き、直し、比べられることにある。動かないことを示したい所は Lean で証明し、数はシミュレーションで出し、それで何が言えるかを mext で争う、という分担ができる。

割り引いてほしい点もある。mext は、書かれていない反論を思いつかない。結論は書き方に左右され、解釈の正しさは保証されない。確定した事実どうしが矛盾していれば、先へは進めない。また、部品の考え方は新しくない（デフォルト論理は Reiter 1980、論証どうしの攻撃関係は Dung 1995 以来の蓄積がある）。

始め方は「[論証を組み立てる](#論証を組み立てるシミュレーションなどとの往復)」にある。

## なぜ述語論理でなくてよいのか

mext の論理は、**命題レベルのデフォルト論理**（変数のない、リテラル型の命題デフォルト理論）である。変数も量化（「すべての…」「ある…」）もない。論理そのものは古典的な命題論理ではなく、例外で結論が覆る非単調な論理である。それでも実際の文書の論証を扱えるのは、仕事を次のように分けているからである。

- 一般的な規範を個別の対象にあてはめること（全称の特殊化）、二つの言い方が同じ事実を指すかの判定、言い換えをまとめること。これらは「検索」にあたる仕事で、自然言語の論証を一つの体系にまとめようとするときの行き詰まりの元でもある。ここは書き起こす AI が受け持つ。結果は、書き起こしの行と、`[ai]` の `same` / `neg` などの判断と、メモの「特殊化」の表として残り、人が監査できる。
- 残るのは、デフォルトの組み合わせ方と、例外と優先が結論にどう効くかという、有限で決定可能な問題である。mext はここを全部数え上げ（Extension の全列挙）、Lean で検査する。

これは Answer Set Programming の「grounding（変数の具体化）→ 命題レベルの求解」と同じ形で、違いは grounder が機械ではなく LLM であることにある。**mext は特殊化を自動では行わない**（AI が「mext は一階の規則を自動で個別の対象に具体化する」と説明することがあるが、誤りである）。AI の判断の確からしさは数値で伝えず、判断の**場所**（`@評価`、`? 論点: (…)@評価`、review の ok / doubtful / reject / 未審査）に置き、判断を一つ変えたら結論がどう変わるかを計算し直す（感度分析）。

その代わり、次のことは mext では検査できない。

- **あてはめの漏れ**。漏れはどの検査（構文チェック・lint・verify・Lean・audit）にも現れず、非単調なので、一つ欠けると結論が反転しうる。メモの「特殊化」の表、論点の答えの十分さの審査、別の読みとの比較（compare）と、それがもたらす「インセンティブ」（書き落としのある読みは、比べられると負ける）を通して補う。
- **具体化・同一視の正しさ**。確かめることはできず、追えるだけである（`[ai]`、review、lint）。
- **原子どうしの隠れた関係**（数量の大小、時間の前後など）。`a>b`、`b>c`、`c>a` を三つの原子にすると、無矛盾に見える。数量は評価済みの原子としてしか入らない。
- **量化の規則の正しさ**（「すべての…について」の結論を導く一般化など）。量化子そのものはないが、固有変数（「任意に取った c」）について書けば、量化を含む推論も書ける。全称の具体化・一般化・仮定を落とすことの段は、主張と `@評価`（「c は任意に取った」など）として表に出し、review と感度分析にかけられる。ただし固有変数の条件が満たされているかは人が確かめる。量化の正しさそのものを確かめたいときは、Lean などで別に証明し、mext ではそのあてはめを `@評価` として扱う。

選言的な知識（場合分け）、程度や情報源の信用度、規則についての規則などは、別の仕組み（`[scenario]`、優先と review、`? 論点`）で部分的に扱う。一覧と、いまの対処は [docs/mext.md](docs/mext.md) §7。

## 何をするか

```
文書 ──(AI: matcha分析)──▶ .matcha
.matcha ──(構文チェック)──▶ 構文木 ──(決定論的な変換)──▶ デフォルト理論 (W, R, D, <)
                                                        │
              AI の判断（[ai]: 同一・否定・評価の審査）─┤
                                                        ▼
                          Extension の全列挙・preferred の選択・検証 ──▶ Lean 証明（証明書の検査: Γ(E) = E、preferred）
```

- **決定論的な部分**（このパッケージ）が受け持つもの:
  - 構文チェック
  - Matcha からデフォルト理論への変換。要件は必要十分条件として読み、例外 `!>` は優先順位と正当化の阻却として読む。
  - Reiter の Extension の全列挙（Gelfond & Lifschitz 1991 の拡張論理プログラムとの対応による）
  - 優先順位を尊重する preferred Extension の選択（Delgrande・Schaub・Tompits の順序保存の条件に近い、mext の定義。[docs/mext.md](docs/mext.md) §1）
  - 主張された Extension の検証と、導出の根拠・不成立の理由の説明
  - Lean 証明の出力
- **AI の部分**（スキル `mext-analysis`、`matcha-analysis`、`matcha-default-extensions`、`mext-compare`）が受け持つもの:
  - 文書の論証を Matcha に書き起こすこと（原文との対応表、補った前提、落としたものを記録する）
  - 一般的な規範を個別の対象にあてはめること（特殊化。mext は自動では行わない）
  - 命題の同一・否定の判断
  - 結論の型（成立の効果か、不成立からの帰結か）の判断
  - 「事実@評価」のあてはめの実質審査
  - Extension の予測と、「論証は正しいか」のレポート
  - 同じ文書の二つの読みの対応づけと、違いの解釈（読みの比較）

  AI の判断は、すべて MEXT ファイルの `[ai]` 節に理由とともに書かれ、人が監査できる。

## インストール

### Python パッケージ（依存なし、Python 3.8 以降）

```bash
pip install git+https://github.com/JRF-2018/mext
```

`matcha-check` と `mext` のコマンドが入る（`python3 -m mext.matcha_check`、`python3 -m mext` でも呼べる）。pip が「externally-managed-environment」で入らない環境では、`python3 -m venv` で venv を作って入れるか、clone したディレクトリを `PYTHONPATH` に加えて `python3 -m mext` で動かす（依存ライブラリはない）。

### Claude Code のプラグイン（スキル 4 つ）

```bash
claude plugin marketplace add JRF-2018/mext
claude plugin install mext@jrf-mext
```

あるいは、`skills/` の中の四つのディレクトリを、プロジェクトの `.claude/skills/` か `~/.claude/skills/` にコピーしてもよい（スキルどうしが手順を参照するので、すべてコピーする）。スキルは `python3 -m mext` を呼ぶので、上の Python パッケージも入れておく。

## スキル

| スキル | 頼み方の例 | 入力 → 出力 |
|---|---|---|
| `mext-analysis`（mext分析） | 「この文書を mext分析して」 | 任意の文書 → `X.matcha`、`X.mext`、レポート `X.mext-analysis.md`（冒頭に要点）、明確な誤りがあれば `X.errata.md` |
| `matcha-analysis`（matcha分析） | 「この文書を matcha分析して」 | 任意の文書 → `X.matcha`、メモ `X.matcha.md`（原文との対応表・補った前提・落としたもの） |
| `matcha-default-extensions` | 「X.matcha の Extension を調べて」 | `.matcha` → `X.mext`、レポート `X.report.md` |
| `mext-compare`（読みの比較） | 「この二つの読みを比べて」 | 同じ文書の `A.mext` と `B.mext` → 比較のファイル `A.vs.B.compare`、レポート `A.vs.B.compare.md` |

- **mext分析**は、文書の論証を Matcha に書き起こし（matcha分析）、デフォルト論理として Extension を計算・検証し、「この文書の論証は形式的に妥当か、実質的に説得的か、何に依存しているか」を述べるレポートを返す。法律の文書に限らず、論説、評論、企画書などにも使える。文書が大きいときは、レポートの長さ（要点／標準／詳細）を先に聞く。
- 決定論的なのは mext の部分（構文チェック、変換、Extension、Lean）だけで、書き起こしと審査は AI の判断である。そのため、書き起こしのどの行が原文のどこから来たか、AI が何を補い、何を落とし、どう評価したかを、すべてファイルに残す。
- 書き起こしは AI の解釈なので、スキルは `lint` の警告を受けて書き起こしを磨き上げる手順を踏む。書き直す前の版は `snapshot` で残し、`diff` で前後を比べ、何を受けて何を直したかを記録する。書き直してよいのは原文への忠実さと粒度を上げるためだけで、結論を出す（消す）ための書き直しは禁じている。
- **読みの比較**は、同じ文書を別々に（別の AI や人が）書き起こした二つの読みを突き合わせ、どこで読みが分かれ、それが結論の成否や依存をどう変えるかを、原文に照らして述べる。両方の読みで同じ前提が決め手なら、それは原文の論証の弱点である見込みが高く、一方の読みでしか現れない結果は、書き起こしの選択による見込みが高い。**基準の文書**を渡せば、どちらの読みが優れているかの判定（`A > B`・`B > A`・`A = B`・`A <> B`。どれを許すかは基準の文書が決める）まで行い、判定を比較のファイルに残す（AI の学習用のデータなどに。ひな形は [criteria_template.md](skills/mext-compare/references/criteria_template.md)）。
- 試した例は [examples/analysis/](examples/analysis/) にある。

### 英語での利用

英語の文書を英語で頼めば、書き起こし・メモ・レポート・会話への返答は英語になる（例: [examples/analysis/car_free_op/](examples/analysis/car_free_op/)）。mext の出力（構文チェッカの診断、report、summary、sensitivity など）も、`--lang en` を付けるか環境変数 `MEXT_LANG=en` にすれば英語になる（既定は日本語）。ロケール（`LANG` など）は見ない。AI のサンドボックスや Colab などでは、ロケールが利用者の言語を表さないことが多いためである。`[ai]` の語彙（`explicit`/`reading`、`description`/`assumption`/`verified`/`author-claim`）と優先順位の記法（`:: priority $a > $b`）も英語で書ける。英語の説明は [README.en.md](README.en.md)。

### AI に頼むとき

スキルを入れていない環境や、ほかの AI に頼むときは、次のように言えばよい。

> https://github.com/JRF-2018/mext を使って、この文書を mext分析してください。

**AI の方へ**: そう頼まれたら、このリポジトリの [skills/mext-analysis/SKILL.md](skills/mext-analysis/SKILL.md) を読み、その手順に従ってください（書き起こしだけを頼まれたら [skills/matcha-analysis/SKILL.md](skills/matcha-analysis/SKILL.md)）。道具は `pip install git+https://github.com/JRF-2018/mext` で入ります。Python を実行できない環境では、決定論的な部分（Extension の計算）を実行できなかったことをレポートに明記し、予測だけを `[claimed]` として示してください。論証を組み立てる（シミュレーションなどと往復する）よう頼まれたら [docs/workflow.md](docs/workflow.md) に、読みの比較や判定を頼まれたら [skills/mext-compare/SKILL.md](skills/mext-compare/SKILL.md) に従ってください。入口の一覧は [llms.txt](llms.txt) にあります。

### 論証を組み立てる（シミュレーションなどとの往復）

mext は、すでにある文書を分析するだけでなく、**論証をこれから組み立てる**ときにも使える。示したい主張を Matcha-D の骨組みにし、mext が示す穴（立証の手段のない要件）と決め手（外すと結論が崩れる前提）を手がかりに、シミュレーションやデータ分析を設計する。その結果を決定論的に事実へ変換して解き直し、次の一手を決める。この往復の手順、人の頼み方、AI が守ること（予測と閾値を先に書く、結論が出るように後から動かさない、など）は [docs/workflow.md](docs/workflow.md) にある。実例は、mext が生まれた [wallerstein_theory](https://github.com/JRF-2018/wallerstein_theory) の IPYNB の第 3 部である。

> https://github.com/JRF-2018/mext の docs/workflow.md に従って、「〔主張〕」を論証してください。シミュレーションと mext を往復させ、一往復ごとに止まって報告してください。

同じ手引きに、基準の文書に照らした判定（別々の文書の優劣を含む）と、判断を記録して後で結果と照らす使い方も書いた。AI が指示書に従ったかを、作業の記録と照らして点検する形にもできる（§10）。

## 使い方

```bash
matcha-check --tree examples/tweety.matcha        # 構文チェックと構文木
mext init examples/tweety.matcha                  # ひな形 tweety.mext（Extension はまだ計算しない）
mext solve examples/tweety.mext                   # Extension を計算して書き込む
mext report examples/tweety.mext                  # Markdown の表
mext explain examples/tweety.mext E2 "¬トゥイーティーは飛ぶ"
mext verify examples/tweety.mext [--skeptical]    # [claimed] に書いた Extension を検証
mext lean examples/tweety.mext                    # Lean 証明（lean で検査できる。Mathlib 不要）
mext summary examples/sublease.mext               # 一画面の要約: 最終的な結論・対立する命題・決め手・争点・検証の範囲
mext sensitivity examples/sublease.mext           # 感度分析: 結論ごとに、どの前提を外すと成り立たなくなるか
mext sensitivity X.mext --additions               # その裏返し: まだ言われていないどの事実を足すと、結論が覆るか
mext lint examples/sublease.mext                  # 書き起こしの粗さの検査
mext connectives examples/sublease.mext           # 結び方の感度: AND / OR を入れ替えると何が変わるか
mext scenarios examples/sublease_scenarios.mext   # 一つの規範に複数の事例（[scenario]）をかけ、期待の成否を表にする
mext scenarios NEW.mext --against OLD.mext        # 同じ事例を旧い書き起こしにもかけ、帰結の変化を示す（改正の回帰検査）
mext frames examples/rival_answers.mext           # 同じ問い（?）への答えを一つずつ立てて解き直す（個別には explain・summary の --frame 名前）
mext frames examples/declared_views.mext          # 答えの組み合わせに名前を付けた見方（? 問い: ( $甲 & not $乙 ) as 名前）ごとの結論
mext conflicts X.mext                             # 事実を開いたまま、解消されない衝突・働きえない主張・働かない例外を探す
mext points X.mext                                # 要点の候補（衝突・飛躍・評価しだい・補った前提しだい・空振り・働かない例外）を影響の順に
mext audit X.mext                                 # 分析の手順の抜けの点検（✓ / ✗ / －）
mext changed X.check.mext                         # 書き起こしの後に .matcha やメモが変わったか
mext snapshot X.mext && （X.matcha を直す） && mext solve X.mext && mext diff X.v1.mext X.mext
                                                  # 書き起こしを直す前後の、帰結・依存・審査の差
mext compare --init A.mext B.mext -o A.vs.B.compare && （[match] を書く） && mext compare A.vs.B.compare   # --facts で、共通の事実を抜いたときの食い違いも探す
                                                  # 同じ文書の二つの読みの、結論ごとの成否・決め手・依存の違い
```

- **感度分析**（`sensitivity`）は、争いうる前提（評価、主張、`[extra]` で足した前提など）を一つずつ、または組で外して Extension を計算し直す。そして結論ごとに、外すと成り立たなくなる前提、外すと否定が成り立つ前提、AI が doubtful とした評価のうち結論が依存しているものを示す。「Extension が一つで結論が出た」ことが、何に支えられているかを見るためのものである。
- **検証の範囲**: `solve`・`report`・`summary` は、評価の審査の内訳と、理論の中に対立する命題（否定）を持たない最終的な結論の数を表示する。「Extension が一つで、すべての結論が成り立つ」という見栄えは、反対の根拠が書かれていないだけのことがあるからである。
- **connectives**: AND / OR を一つずつ入れ替えて、帰結と依存の変化を示す。日本語の文章では結び方が明示されないことが多いので、根拠を書かせる代わりに、「明示か読みか」を `[ai]` に記録させ、結論を左右する読みの結び方を指す。
- **concern / distinct**: 同じ結論を支える経路が複数あっても、それが独立した根拠か、同じ弱点の言い換えかは計算では分からない。この判断を AI が `[ai]` に書くと、感度分析と summary がそれを使って「経路は三本でも弱点は一つ」などと示す。
- **audit** は、分析の手順の抜け（書き起こしの記録、未審査の評価、未記録の結び方、予測の検証、出力のファイルなど）を一覧にする。スキルは最後にこれを回し、✗ をなくすか、なくせない理由をレポートに書く。手順を守ったかの点検を、スキルの指示の文章ではなく道具に任せるためのものである。
- **summary** は、最終的な結論ごとの成否・対立する命題の有無・決め手になる前提と、争点（結論が依存している doubtful の評価）を一画面にまとめる。全表と全導出への入口である。
- **lint** は、同語反復の評価（`%A <= 事実@A`）、結論の文言の書き写し、立証の手段のない要件など、書き起こしの粗さを知らせる。
- **compare** は、同じ文書の二つの読みを比べる。原子の文言は読みごとに違う（言語が違うこともある）ので、どの結論・前提が対応するかは AI か人が比較のファイルの `[match]` に理由つきで書き、道具は対応ごとに成否・決め手・共通の決め手・補った前提への依存・結び方・独立した経路を比べる。文言が同じものは自動で対応づける。基準の文書（`criteria:`）を与えると、AI か人が `[verdict]` に書いた判定（`A > B` など）の形式を検査する（判定そのものはしない）。
- **scenarios / conflicts** は、法令の条文のように「規範は一つで、事実は事例ごとに変わる」ものの検査に使う。`.mext` の `[scenario 名前]` に事例ごとの事実と期待（`expect`）を書くと、`scenarios` が事例ごとの帰結と期待の成否を表にする（条文のテストケース）。`--against` で同じ事例を旧い書き起こしにもかけると、改正が意図しない帰結の変化を持ち込んでいないかを見られる。`conflicts` は、事実を開いたまま、結論とその否定が優先で決まらずに分かれる極小の事実の組、どんな事実でも働かない主張（空の条件）、働く場面のない例外を、探した範囲とともに示す。lint は、互いを根拠にしあうだけの主張の輪（循環した定義）も知らせる。
- **diff** は、原子を番号ではなく文言で対応づけて比べる。書き起こしを直すと原子の番号や行番号がずれるので、普通の diff では、論証の何が変わったか（どの結論が否定に転じたか、何に依存するようになったか、どの審査が外れたか）が読めないためである。

Claude Code では次のように使う。プラグインとして入れた場合は、プラグイン名の名前空間が付く。

```
/mext:mext-analysis tests/docs/yatoidome_memo.md
/mext:matcha-analysis tests/docs/remote_work_op.md
/mext:matcha-default-extensions examples/self_defense.matcha
```

スキルを `.claude/skills/` などにコピーした場合は、`/mext-analysis …` のように名前空間なしになる。「この文書を mext分析して」と普通に頼んでもよい。

複数の `.matcha` を一つの理論にまとめる場合は `mext init A.matcha B.matcha -o X.mext` とする。構文チェックは `matcha-check --shared-labels A.matcha B.matcha` で行う。

## Matcha-D の例

```
#飛行^鳥の通念 <= トゥイーティー: (
    %鳥である <= トゥイーティーは鳥である
) >> トゥイーティーは飛ぶ as 鳥は飛ぶ

#非飛行^ペンギンの通念 <= トゥイーティー: (
    %ペンギンである <= トゥイーティーはペンギンである
) >> !トゥイーティーは飛ぶ as ペンギン例外 !> $鳥は飛ぶ
```

`mext solve` の結果は、Reiter の Extension が 2 個、preferred Extension が 1 個（ペンギン例外が勝つ）になる。

英文では、法文上の文言の要件「…」を `"public use"` のように ASCII の二重引用符でも書ける（Matcha-D）。要素の先頭に置いたときだけ要件の記法になる。`.mext` の中では、`"` を含む文言を `'…'` で囲むか `\"` と書く。

## 文書

- [docs/matcha_grammar.md](docs/matcha_grammar.md): Matcha / Matcha-D の文法（EBNF とレイアウトの規則）
- [docs/mext.md](docs/mext.md): MEXT（Matcha EXTension notation）の書式、変換規則、Extension と preferred の定義
- [docs/workflow.md](docs/workflow.md): mext で論証を組み立てる手引き（シミュレーションとの往復、基準の文書に照らした判定、判断の記録と事後の検証）
- [大きな文書の書き起こし](skills/matcha-analysis/references/large_documents.md): 本一冊などを、要約の骨組みから始めて、答えを左右する章を展開する手順と、一冊まるごと書き起こすときの進め方（例: [examples/large_document/](examples/large_document/)）
- [llms.txt](llms.txt): AI 向けの入口（何を頼まれたら、どの文書を読むか）

## Lean

- `mext lean` は、各 Extension E について、E の導出の列（証明書）と、`checkCert T E cert = true` を `decide +kernel` で示すファイルを出力する。Lean が確かめるのは、E が無矛盾であること、E が W を含み規則と正当化が E と無矛盾なデフォルトとで閉じていること、証明書の各段を W から順に使うと E が得られることである。
- `lean/MextSpec.lean`（Mathlib 不要。Lean 4 だけで検査できる）には、この判定が Reiter の Extension の定義（E は無矛盾で、W を含み、規則と正当化が E と無矛盾なデフォルトとで閉じた最小の集合）を導く、という健全性定理 `Mext.checkCert_sound` がある。依存する公理は Lean の標準のもの（propext、Classical.choice、Quot.sound）だけである。
- `mext lean --import-spec MODULE` とすると、その健全性定理を使って `Mext.ReiterExtension T E` まで示すファイルを出力する。
- 優先順位のある理論では、preferred の Extension について、すべての生成デフォルトを優先の条件を満たす順に並べた証明書も出し、`checkPref` で確かめる。健全性定理 `Mext.checkPref_sound` で、E が Reiter の Extension であり、かつ優先順位を尊重して生成される（`Mext.PreferredGen`。docs/mext.md の preferred の定義をそのまま Prop にしたもの）ことが従う。優先順位の推移的な閉包は mext が渡すが、Lean はそれが元の優先順位を含み、推移的に閉じていることも確かめる。
- 示せるのは、列挙された各集合が Extension であること、preferred とされたものが preferred であること（健全性）である。列挙に漏れがないこと（完全性）と、preferred でないとされたものが本当に preferred でないことは、mext のアルゴリズムに依存する。
- `mext lean --scenario 名前` は、そのシナリオの事実の組をかけた理論について証明を出す。
- **「法令を Lean で書く」こととの違い**: mext は推論の結果（挙げた集合が Extension であること）を Lean で証明するのであって、法令そのものを Lean で書くのではない。条文の構造・参照の存在の検査や、計算の同値のすべての入力についての証明は扱わない。逆に、例外・優先を含む推論の結果を決定的に出し、それが何に依存するかを示す。対照表は [docs/mext.md](docs/mext.md) §6。

## テスト

```bash
python3 tests/run_tests.py       # 構文チェッカの回帰テスト
python3 tests/run_mext_tests.py  # Extension の回帰テスト
python3 tests/run_enum_tests.py # Extension の列挙を、素朴な総当たりと突き合わせる
python3 tests/run_tool_tests.py  # 分析コマンド（sensitivity / lint / diff / audit など）と英語の出力の回帰テスト
```

`tests/docs/` には、スキル mext-analysis / matcha-analysis を試すための文書（自作の架空の事案・論説・小論）がある。その実行結果は `examples/analysis/` にある。

`tests/corpus/` には、Elecode「Matchaとは」と花房孟胤氏のブログの Matcha コードを、試験のために引用している（各ファイルの先頭に引用元を記す。著作権は原著者に帰属する）。

## 展望

AI が人間に技術や資金を提供するような社会的な意思決定が行われるようになれば、その判断と成果を、後世の AI や人間が検証できる必要がある。AI が企業を評価するなら、その評価をした AI の正当性もまた評価されなければならない。mext はそのための道具の芽になりうる、と私たちは考えている（ChatGPT との対話から出た構想を、JRF が採ったもの）。

ただし、今の mext ができるのは、判断の時点の根拠の構造と予測を残し、後で結果と照らして、どの前提が外れたかをたどることまでである（[docs/workflow.md](docs/workflow.md) §6）。評価の中身（その事業が人々を幸せにしたか、など）は `@評価` として表に出るだけで、mext は判定しない。

## 背景

本パッケージは、IPYNB のレポート「Matcha を使った neuro-symbolic な法的推論とウォーラーステイン理論 ―― デフォルト論理で読む周辺の非正規労働」のために作られた。

- https://github.com/JRF-2018/wallerstein_theory

## 変更履歴

[CHANGELOG.md](CHANGELOG.md) を参照。

## Author (文責)

JRF ( http://jrf.cocolog-nifty.com/statuses , Twitter (X): @jion_rockford )


## AI

Claude Opus 5.5 がほとんどを書いた。Grok 4.7 および Gemini 3.6 Flash との会話も参考にしている。

## ライセンス

MIT License（[LICENSE](LICENSE)）.
