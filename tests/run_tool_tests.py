#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""分析コマンド（sensitivity / lint / diff / snapshot）の回帰テスト"""
import os, sys, shutil, tempfile, io, contextlib, copy as _copy
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from mext import core, analysis

EX = os.path.join(HERE, '..', 'examples')
TC = os.path.join(HERE, 'tool_cases')
fail = 0


def check(name, cond, detail=''):
    global fail
    print(('OK  ' if cond else 'NG  ') + name + ('' if cond else ': ' + detail))
    fail += 0 if cond else 1


def theory(path):
    return analysis.load(path)[1]


# --- sensitivity
th = theory(os.path.join(EX, 'sublease.mext'))
res = analysis.sensitivity(th)
l = core.lit_from_text(th, '¬甲は本件賃貸借を解除できる')
p = res['per'][l]
check('sensitivity: 独立な二つの抗弁は単独では結論を消さない', not p['singles'], str(p['singles']))
check('sensitivity: 二つの抗弁を組で外すと結論が消える', len(p['groups']) >= 1, str(p['groups']))

th = theory(os.path.join(EX, 'tweety.mext'))
res = analysis.sensitivity(th)
l = core.lit_from_text(th, '¬トゥイーティーは飛ぶ')
p = res['per'][l]
check('sensitivity: 例外の主張を外すと原則の結論（否定の否定）が出る', len(p['flips']) == 1, str(p['flips']))

th = theory(os.path.join(EX, 'chain.mext'))
res = analysis.sensitivity(th)
l = core.lit_from_text(th, 'YはXに解雇後の賃金を支払わなければならない')
l0 = core.lit_from_text(th, '本件解雇は無効である')
check('sensitivity: 連鎖の後の結論は前の主張の前提にも依存する',
      set(res['per'][l0]['singles']) < set(res['per'][l]['singles']))

th = theory(os.path.join(TC, 'three_paths.mext'))
res = analysis.sensitivity(th)
l = core.lit_from_text(th, '結論が成り立つ')
p = res['per'][l]
check('sensitivity: 三つの独立した経路は大きさ 3 の組で初めて結論を消す（auto で見つかる）',
      not p['singles'] and p['groups'] and all(len(g) == 3 for g in p['groups']) and len(p['groups']) == 8, str(p['groups']))
check('sensitivity: 独立した経路を積の形でまとめる', analysis.fmt_groups(p).startswith('独立した 3 つの経路'), analysis.fmt_groups(p))
res2 = analysis.sensitivity(th, size=2)
check('sensitivity: --size 2 では見つからない（調べた範囲の明記が必要な場合）', not res2['per'][l]['groups'])

th = theory(os.path.join(TC, 'or_paths.mext'))
res = analysis.sensitivity(th)
l = core.lit_from_text(th, '人を殺してはいけない')
p = res['per'][l]
check('sensitivity: 結論を直接導く主張があっても、経路の組を探す', len(p['groups']) == 8 and len(p['singles']) == 1, str(p))
md = analysis.sensitivity_md(th, res, 'or_paths.mext')
check('sensitivity: 経路の独立性が未判断であることを示す', 'AI が判断していない' in md)

# concern / distinct（[ai] の行を足した写しで試す）
d = tempfile.mkdtemp()
try:
    shutil.copy(os.path.join(TC, 'or_paths.matcha'), d)
    ev = ['"殺し合えば分業が止まる@協働が損なわれる理由になる"', '"殺せば危険視される@信用を失う理由になる"',
          '"他者は将来助けてくれるかもしれない@他者を生かす理由になる"']
    for name, line in (('c', 'concern 便益から義務へ ' + ' '.join(ev) + '  ; 同じ型の橋渡し'),
                       ('d', 'distinct ' + ' '.join(ev) + '  ; 別の型の理由')):
        txt = open(os.path.join(TC, 'or_paths.mext'), encoding='utf-8').read().replace('[ai]\n', '[ai]\n' + line + '\n', 1)
        f = os.path.join(d, f'or_paths_{name}.mext')
        open(f, 'w', encoding='utf-8').write(txt)
        th = theory(f)
        res = analysis.sensitivity(th)
        md = analysis.sensitivity_md(th, res, f)
        if name == 'c':
            c = res['concerns'][0]
            check('concern: 争点をまとめて崩すと結論が成り立たなくなる', c['status'][l] != 'holds', str(c))
            check('concern: 経路が争点を共有することを示す', '争点「便益から義務へ」' in md and '内容の上の弱点は一つ' in md)
        else:
            check('distinct: 経路が互いに独立であることを示す', '互いに補い合う独立した根拠' in md)
        check(f'concern / distinct: 文言がすべて候補に当たる（{name}）', not res['unresolved'], str(res['unresolved']))
finally:
    shutil.rmtree(d)

# doubtful 一覧: 単独で必要なものと組の一員を分ける
th = theory(os.path.join(EX, 'sublease.mext'))
md = analysis.sensitivity_md(th, analysis.sensitivity(th), 'sublease.mext')
check('sensitivity: 組の一員を「単独で外すと」と書かない', '組の一員' in md or '単独で外すと成り立たなくなる**' not in md)

th = theory(os.path.join(TC, 'bare_neg.mext'))
exts, pref, _ = core.solve(th)
check('neg: 結論の素の文言で書いた neg も効く（対立して Extension が二つになる）', len(exts) == 2, str(len(exts)))

th = theory(os.path.join(TC, 'shared_eval.mext'))
res = analysis.sensitivity(th)
l = core.lit_from_text(th, '義務がある')
p = res['per'][l]
cands = {c.id: c for c in res['cands']}
kinds1 = {cands[x].kind for x in p['singles']}
check('sensitivity: 同じ評価を判断ごと外すと結論が消える（評価の原子を単位とする候補）', 'eval-all' in kinds1, str(kinds1))
check('sensitivity: あてはめ一か所ずつ外しても結論は残る', 'eval-one' not in kinds1, str(kinds1))
md = analysis.sensitivity_md(th, res, 'shared_eval.mext')
check('sensitivity: 判断ごとと一か所ずつの違いを言葉で示す', '一か所ずつ外しても' in md and '複数の経路に共通する弱点' in md)

# supplied（補った前提。写しで試す）
d = tempfile.mkdtemp()
try:
    shutil.copy(os.path.join(TC, 'shared_eval.matcha'), d)
    txt = open(os.path.join(TC, 'shared_eval.mext'), encoding='utf-8').read().replace(
        '[ai]\n', '[ai]\nsupplied "便益がある@便益は義務の理由になる" "存在しない前提"  ; 試験\n', 1)
    f = os.path.join(d, 'shared_eval.mext')
    open(f, 'w', encoding='utf-8').write(txt)
    mf, th, _ = analysis.load(f)
    md = analysis.summary_md(th, mf, f)
    check('supplied: 結論の決め手が補った前提なら summary で知らせる', '原文にない前提（書き起こした者が補ったもの）に依存する' in md, md[:300])
    check('supplied: 複数の経路に共通する判断が補った前提なら、そう書く', '書き起こした者が補った前提である' in md)
    check('supplied: 当たらなかった文言を知らせる', '「存在しない前提」' in md)
    exts, pref, _ = core.solve(th)
    check('supplied: 検証の範囲に補った前提の数を出す', '補った前提 2 個' in core.scope_text(th, core.scope(th, exts, pref)))
finally:
    shutil.rmtree(d)

# review / supplied を評価の部分だけ（"@評価"）や要件の素の文言で指す（写しで試す）
d = tempfile.mkdtemp()
try:
    shutil.copy(os.path.join(TC, 'shared_eval.matcha'), d)
    txt = open(os.path.join(TC, 'shared_eval.mext'), encoding='utf-8').read().replace(
        '[ai]\n', '[ai]\nreview "@便益は義務の理由になる" doubtful  ; 試験\nsupplied "@便益は義務の理由になる"  ; 試験\nreview "Aの要件" ok  ; 試験\n', 1)
    f = os.path.join(d, 'shared_eval.mext')
    open(f, 'w', encoding='utf-8').write(txt)
    mf, th, _ = analysis.load(f)
    check('review: 評価の部分だけ（"@評価"）で指せる', set(th.eval_status.values()) == {'doubtful'}, str(th.eval_status))
    check('review / supplied: 素の文言で指しても「見当たらない」と言われない', not mf.errs, str(mf.errs))
    cands = analysis.candidates(th)
    check('supplied: 評価の部分だけで指せる', any(c.supplied for c in cands if c.kind.startswith('eval')))
    check('review: 評価の部分だけで指した審査が、感度分析の候補にも表示される',
          all(c.review == 'doubtful' for c in cands if c.kind.startswith('eval')), str([(c.kind, c.review) for c in cands]))
finally:
    shutil.rmtree(d)

# 要件の素の文言の別名が、$参照とラベルの解決を曖昧にしない（英語の例の [claimed] は "safety" などのラベルで書かれている）
cf = os.path.join(EX, 'analysis', 'car_free_op', 'car_free_op.mext')
mf, th, _ = analysis.load(cf)
check('別名: ラベルで書いた [claimed] が解決できる', all(ok for _, ok, _ in analysis.verify_claims(th, mf)), str(analysis.verify_claims(th, mf)))

# --- 検証の範囲
th = theory(os.path.join(TC, 'three_paths.mext'))
exts, pref, _ = core.solve(th)
sc = core.scope(th, exts, pref)
check('scope: 対立する命題のない最終的な結論を数える', len(sc['finals']) == 1 and len(sc['unopposed']) == 1, str(sc))
th = theory(os.path.join(EX, 'tweety.mext'))
exts, pref, _ = core.solve(th)
sc = core.scope(th, exts, pref)
check('scope: 例外のある結論は対立する命題を持つ', not sc['unopposed'], str(sc))

# --- connectives（結び方の感度）
rw = os.path.join(EX, 'analysis', 'remote_work_op', 'remote_work_op.mext')
mf, th, _ = analysis.load(rw)
rows = analysis.connective_sensitivity(th, mf)
r28 = [r for r in rows if r['where'] == 'L28'][0]
check('connectives: 三つの理由の AND を OR にすると、主な結論の依存が減る', r28['dep_change'] and r28['dep_change'][0][1:] == (7, 1), str(r28))
check('connectives: [ai] の記録がなければ未記録とする', r28['record'] is None)

# --- changed と fact-kind（写しで試す）
d = tempfile.mkdtemp()
try:
    for f in ('tweety.matcha',):
        shutil.copy(os.path.join(EX, f), d)
    with contextlib.redirect_stdout(io.StringIO()):
        core.main(['init', os.path.join(d, 'tweety.matcha')])
    mx = os.path.join(d, 'tweety.mext')
    check('changed: 作った直後は変わっていない', all(st == 'unchanged' for _, st in analysis.changed(core.MextFile(mx).load())))
    with open(os.path.join(d, 'tweety.matcha'), 'a', encoding='utf-8') as fh:
        fh.write('\n// 人が書き足した\n')
    open(os.path.join(d, 'tweety.matcha.md'), 'w', encoding='utf-8').write('# メモ\n')
    st = dict(analysis.changed(core.MextFile(mx).load()))
    check('changed: .matcha の変更と、後からできたメモを見分ける', st.get('tweety.matcha') == 'changed' and st.get('tweety.matcha.md') == 'new', str(st))
    txt = open(mx, encoding='utf-8').read().replace('[ai]\n', '[ai]\nfact-kind "トゥイーティーはペンギンである" 仮定  ; 試験\n', 1)
    open(mx, 'w', encoding='utf-8').write(txt)
    mf, th, _ = analysis.load(mx)
    cands = analysis.candidates(th)
    check('fact-kind: 仮定とした事実は感度分析の候補になる', any(c.kind == 'fact-仮定' for c in cands), str([c.kind for c in cands]))
    exts, pref, _ = core.solve(th)
    check('fact-kind: 検証の範囲に事実の種別を出す', '仮定 1' in core.scope_text(th, core.scope(th, exts, pref)))
finally:
    shutil.rmtree(d)

# --- English output（MEXT_LANG=en / --lang en）: 道具の出力に日本語が残らない
import re
from mext import i18n, matcha_check
JP = re.compile(r'[\u3040-\u30ff\u4e00-\u9fff]')
i18n.set_lang('en')
try:
    ef = os.path.join(TC, 'english.mext')
    mf, th, diags = analysis.load(ef)
    exts, pref, conflicting = core.solve(th)
    res = analysis.sensitivity(th)
    texts = {
        'summary': analysis.summary_md(th, mf, ef),
        'sensitivity': analysis.sensitivity_md(th, res, ef),
        'report': core.report_md(th, exts, pref, conflicting),
        'generated': core.render_generated(th, exts, pref, conflicting, diags),
        'connectives': analysis.connectives_md(th, analysis.connective_sensitivity(th, mf), ef),
        'diff': analysis.diff_md(ef, ef, th, th, mf, mf, ('concl', 'claim')),
        'lint': ' '.join(m for _, _, _, m in analysis.lint(th, mf, exts, pref)),
        'audit': ' '.join(f'{i} {m}' for _, i, m in analysis.audit(ef)),
        'points': (lambda pi: __import__('mext.points', fromlist=['x']).points_md(th, mf, ef, *pi))(__import__('mext.points', fromlist=['x']).collect(th, mf, ef)),
        'lean': core.lean_source(th, exts, 'English', 'english.mext') + core.lean_source(th, exts, 'English', 'english.mext', import_spec='MextSpec'),
        'checker': ' '.join(d.msg for d in matcha_check.check_text(open(os.path.join(HERE, 'corpus_neg', 'english_as.matcha'), encoding='utf-8').read())[1]),
    }
    for k, v in texts.items():
        bad = [m.group(0) for m in JP.finditer(v)]
        check(f'English output: {k} に日本語が残らない', not bad, ''.join(bad)[:40])
finally:
    i18n.set_lang('ja')

# --- lint
mf, th, _ = analysis.load(os.path.join(TC, 'coarse.mext'))
exts, pref, _ = core.solve(th)
items = analysis.lint(th, mf, exts, pref)
kinds = [x[2] for x in items]
for k in ('同語反復の評価', '結論の文言の書き写し', '立証の手段のない要件', '行き止まりの主張'):
    check(f'lint: {k}', k in kinds, str(kinds))
mf, th, _ = analysis.load(os.path.join(TC, 'report_views.mext'))
exts, pref, _ = core.solve(th)
check('lint: 報告型の結論（対立が一つもない）', '報告型の結論' in [x[2] for x in analysis.lint(th, mf, exts, pref)])
mf, th, _ = analysis.load(os.path.join(EX, 'analysis', 'kindness_essay', 'kindness_essay.mext'))
exts, pref, _ = core.solve(th)
check('lint: $ラベルで受けて評価する報告は数えない', '報告型の結論' not in [x[2] for x in analysis.lint(th, mf, exts, pref)])
mf, th, _ = analysis.load(os.path.join(TC, 'report_eval.mext'))
exts, pref, _ = core.solve(th)
it = [x for x in analysis.lint(th, mf, exts, pref) if x[2] == '評価に依存する報告']
check('lint: 評価に依存する報告（分けた書き方は数えない）', len(it) == 1 and '1 個' in it[0][3] and '出生 (' in it[0][3], str(it))
mf, th, _ = analysis.load(os.path.join(EX, 'theft.mext'))
exts, pref, _ = core.solve(th)
check('lint: 原典の窃盗罪の例には警告がない', not [x for x in analysis.lint(th, mf, exts, pref) if x[0] == '警告'])

# --- diff
ta, tb = theory(os.path.join(TC, 'rule_v1.mext')), theory(os.path.join(TC, 'rule_v2.mext'))
mfa, mfb = core.MextFile(os.path.join(TC, 'rule_v1.mext')).load(), core.MextFile(os.path.join(TC, 'rule_v2.mext')).load()
md = analysis.diff_md('rule_v1.mext', 'rule_v2.mext', ta, tb, mfa, mfb, ('concl', 'claim'))
check('diff: 結論の否定への転化を示す', '否定に転じた**: 「#例外^規則B [例外]」、「¬効果が生じる〔本件〕」' in md, md[:400])
check('diff: 新たに成り立つ主張を示す', '新たに成り立つ**: 「#原則^規則A [原則]」' in md)

# --- snapshot
d = tempfile.mkdtemp()
try:
    for f in ('rule_v1.matcha', 'rule_v1.mext'):
        shutil.copy(os.path.join(TC, f), d)
    with contextlib.redirect_stdout(io.StringIO()):
        analysis.cmd_snapshot(type('A', (), {'file': os.path.join(d, 'rule_v1.mext'), 'tag': None})())
    snap = os.path.join(d, 'rule_v1.v1.mext')
    ok = os.path.exists(snap) and os.path.exists(os.path.join(d, 'rule_v1.v1.matcha')) \
        and 'theory: rule_v1.v1.matcha' in open(snap, encoding='utf-8').read()
    check('snapshot: 版のファイルを作り theory: を書き換える', ok)
    shutil.copy(os.path.join(d, 'rule_v1.mext'), os.path.join(d, 'rule_v1.check.mext'))
    with contextlib.redirect_stdout(io.StringIO()):
        analysis.cmd_snapshot(type('A', (), {'file': os.path.join(d, 'rule_v1.check.mext'), 'tag': None})())
    snap2 = os.path.join(d, 'rule_v1.check.v1.mext')
    check('snapshot: 同じ .matcha を使う二つの .mext は、同じ中身の版の .matcha を共有する',
          os.path.exists(snap2) and 'theory: rule_v1.v1.matcha' in open(snap2, encoding='utf-8').read())
    with open(os.path.join(d, 'rule_v1.matcha'), 'a', encoding='utf-8') as fh:
        fh.write('\n// 書き換え\n')
    with contextlib.redirect_stdout(io.StringIO()):
        analysis.cmd_snapshot(type('A', (), {'file': os.path.join(d, 'rule_v1.mext'), 'tag': None})())
    check('snapshot: 中身の違う .matcha は次の版にする', os.path.exists(os.path.join(d, 'rule_v1.v2.matcha'))
          and 'theory: rule_v1.v2.matcha' in open(os.path.join(d, 'rule_v1.v2.mext'), encoding='utf-8').read())
finally:
    shutil.rmtree(d)

# --- "要件"（英文のための「要件」の別表記）と、.mext の文字列（'…' と \"）
mf, th, _ = analysis.load(os.path.join(TC, 'ascii_quote.mext'))
exts, pref, conflicting = core.solve(th)
check('"要件": 要件の原子の文言に "" が残る', 'taking／"public use"' in th.atoms, str(list(th.atoms)[:6]))
check("[ai]: '…' で書いた review が効く", th.reviews.get('the stadium is open to everyone@a public use', ('',))[0] == 'ok')
check('[ai]: 注の中のアポストロフィで行が壊れない', th.reviews.get('a single developer profits@mainly private', ('',))[0] == 'doubtful')
gen = core.render_generated(th, exts, pref, conflicting, [])
check("[atoms]: \" を含む文言は '…' で書く", """'taking／"public use"'""" in gen)
check('文字列: \\" のエスケープと \'…\' が同じ文言になる',
      core.lit_from_text(th, '"taking／\\"public use\\""') == core.lit_from_text(th, """'taking／"public use"'""") is not None)
check('文字列: qs と QRE が往復する', all(core.unq(core.QRE.fullmatch(core.qs(x))) == x
                                          for x in ('a"b', "a'b", 'a"b\'c', 'a\\b', 'plain')))
with contextlib.redirect_stdout(io.StringIO()) as buf:
    core.cmd_verify(type('A', (), {'file': os.path.join(TC, 'ascii_quote.mext'), 'skeptical': False})())
check('[claimed]: \'…\' で書いた予測を検証できる', 'OK' in buf.getvalue(), buf.getvalue())

# --- 一部の Extension でだけ成り立つ結論の依存（その読みの中で）
th = theory(os.path.join(TC, 'claim_views.mext'))
res = analysis.sensitivity(th)
l = core.lit_from_text(th, '神は一人一人に最良の結果をもたらそうと努める')
p = res['per'].get(l)
check('sensitivity: 一部の Extension でだけ成り立つ結論も対象にし、成り立つ Extension がなくなる前提を示す',
      p is not None and res['base'][l] == 'credulous' and any(res['cands'][int(x[1:]) - 1].kind == 'claim' for x in p['singles']), str(p))

# --- 懐疑的な結論で、単独で外すと一部の Extension には残る前提（浮動する結論）
d = tempfile.mkdtemp()
try:
    with open(os.path.join(d, 'float.matcha'), 'w', encoding='utf-8') as fh:
        fh.write("""#甲説 <= 本件: (
    %甲の根拠 <= 甲の事実@甲の評価
) >> 甲である as 甲

#乙説 <= 本件: (
    %乙の根拠 <= 乙の事実@乙の評価
) >> not 甲である as 乙

#甲からの結論 <= 本件: (
    $甲
) >> 共通の結論 as 共通甲

#乙からの結論 <= 本件: (
    %乙が成り立つ <= 乙の事実@乙の評価
    %甲が成り立たない <= 乙の事実@乙から共通へ
) >> 共通の結論 as 共通乙
""")
    with contextlib.redirect_stdout(io.StringIO()):
        core.main(['init', '--solve', os.path.join(d, 'float.matcha')])
    th = theory(os.path.join(d, 'float.mext'))
    res = analysis.sensitivity(th)
    l = core.lit_from_text(th, '共通の結論')
    p = res['per'].get(l)
    check('sensitivity: 浮動する結論の片方の橋渡しは「一部の Extension には残る」', p is not None and res['base'][l] == 'holds'
          and p['partial'] and set(p['partial']) <= set(p['singles']), str(p))
finally:
    shutil.rmtree(d)

# --- 評価のないあてはめの審査（確定規則として読まれる）
d = tempfile.mkdtemp()
try:
    for f in ('minor_contract.matcha', 'minor_contract.mext'):
        shutil.copy(os.path.join(EX, f), d)
    mp = os.path.join(d, 'minor_contract.mext')
    txt = open(mp, encoding='utf-8').read().replace('[ai]\n', '[ai]\nreview "特則／%取消しの意思表示" doubtful ; 原文の読み: 到達まで含むか不明\n', 1)
    open(mp, 'w', encoding='utf-8').write(txt)
    mf, th, _ = analysis.load(mp)
    exts, pref, _ = core.solve(th)
    st = core.scope_text(th, core.scope(th, exts, pref))
    md = analysis.summary_md(th, mf, mp)
    check('scope: 評価のないあてはめの数と審査を示す', '評価のないあてはめ' in st and 'doubtful 1' in st, st)
    check('summary: doubtful とした評価のないあてはめを示す', '## 評価のないあてはめの審査' in md and '到達まで含むか不明' in md, md[-800:])
finally:
    shutil.rmtree(d)

# --- preferred の判定（貪欲な閉包）が、適用の順序をすべて試す定義どおりの判定と一致する
import random as _random


def preferred_bruteforce(th, E, hi):
    if E == core.INCONSISTENT:
        return True
    GD = list(core.generating(th, E))
    rivals = [d for d in th.defaults.values() if d.name not in GD and all(p in E for p in d.pre)]

    def close(S):
        S = set(S)
        while True:
            new = {r.head for r in th.rules if r.head not in S and all(b in S for b in r.body)}
            if not new:
                return S
            S |= new
    for order in itertools.permutations(GD):
        S, ok = close(th.W), True
        for g in order:
            d = th.defaults[g]
            if not all(p in S for p in d.pre) or any(r.name in hi[g] and not any(-j in S for j in r.just) for r in rivals):
                ok = False
                break
            S = close(S | set(d.concl))
        if ok and S == E:
            return True
    return False


import itertools
rng = _random.Random(7)
bad, n_checked, n_false = 0, 0, 0
for _ in range(300):
    th = core.Theory()
    atoms = [th.atom('extra', str(i)) for i in range(5)]
    lits = atoms + [-a for a in atoms]
    th.W = rng.sample(atoms, rng.randrange(3))
    for j in range(6):
        c = rng.choice(lits)
        th.add_default(core.Default(str(j), rng.sample(lits, rng.randrange(3)), [c] + rng.sample(lits, rng.randrange(2)), [c], 'extra'))
    for j in range(3):
        th.add_rule(rng.sample(lits, rng.randrange(3)), rng.choice(lits))
    th.priority = {tuple(rng.sample(list(th.defaults), 2)) for _ in range(rng.randrange(1, 5))}
    exts, _ = core.extensions(th)
    hi = core.priority_closure(th.priority, list(th.defaults))
    for E in exts:
        a, b = core.preferred(th, E, hi), preferred_bruteforce(th, E, hi)
        n_checked += 1
        n_false += not b
        bad += a != b
check(f'preferred: 貪欲な判定が、順序をすべて試す判定と一致する（{n_checked} 個の Extension、うち preferred でないもの {n_false} 個）',
      bad == 0 and n_false > 0, str(bad))

# --- 補った要件（あてはめのない関門）を外す候補
d = tempfile.mkdtemp()
try:
    with open(os.path.join(d, 'hurdle.matcha'), 'w', encoding='utf-8') as fh:
        fh.write("""#類推 <= 本件: (
    %似ている <= 二つは似ている@類推の基礎になる
    %対応の具体的な根拠
) >> 類推が成り立つ as 類推
""")
    with contextlib.redirect_stdout(io.StringIO()):
        core.main(['init', os.path.join(d, 'hurdle.matcha')])
    mp = os.path.join(d, 'hurdle.mext')
    txt = open(mp, encoding='utf-8').read().replace('[ai]\n', '[ai]\nsupplied "対応の具体的な根拠" ; 類推に要ると判断した要件\n', 1)
    open(mp, 'w', encoding='utf-8').write(txt)
    mf, th, _ = analysis.load(mp)
    res = analysis.sensitivity(th)
    sr = [c for c in res['cands'] if c.kind == 'supplied-req']
    md = analysis.summary_md(th, mf, mp)
    check('sensitivity: あてはめのない補った要件を、満たすとみなす候補にする', len(sr) == 1 and sr[0].supplied
          and any(cid == sr[0].id for cid, _ in res['appear']) and not getattr(th, 'supplied_unresolved', []), str([(c.id, c.kind) for c in res['cands']]))
    check('summary: 補った要件のために成り立たない結論を示す', '書き起こした者が補った要件' in md, md[:1500])
finally:
    shutil.rmtree(d)

# --- 出典の引用が原文にあるか
d = tempfile.mkdtemp()
try:
    open(os.path.join(d, 'src.md'), 'w', encoding='utf-8').write('第一段落。人目のない山道で、道に迷った人を助ける人もいる。\n\n第二段落。以上から結論を述べる。\n')
    open(os.path.join(d, 'q.matcha'), 'w', encoding='utf-8').write(
        '// 原文: src.md\n\n// 出典: 第1段落「人目のない山道で…助ける人もいる」\n#A <= 本件: (\n    %X <= 山道の例\n) >> 結論A as a\n\n'
        '// 出典: 第2段落「以上から反対の結論を述べる」\n#B <= 本件: (\n    %Y <= 別の例\n) >> 結論B as b\n\n'
        '// 出典: 第1段落「道に迷った人を助ける」。「例外にとどまる」は原文の評価を言い換えたもの。「」を『』に替えた\n#C <= 本件: (\n    %Z <= 例\n) >> 結論C as c\n')
    miss = analysis.quote_misses(os.path.join(d, 'q.matcha'))
    check('lint: 原文に見当たらない出典の引用（… で区切った引用は断片ごとに探す）', [m[0] for m in miss] == [8], str(miss))
    txt = open(os.path.join(d, 'q.matcha'), encoding='utf-8').read().replace('// 原文: src.md', '// Original: src.md')
    open(os.path.join(d, 'q2.matcha'), 'w', encoding='utf-8').write(txt)
    check('lint: 原文の宣言は // Original: でもよい', [m[0] for m in analysis.quote_misses(os.path.join(d, 'q2.matcha'))] == [8])
finally:
    shutil.rmtree(d)

# --- Lean: 証明書（mext lean の既定）
import glob as _glob


def check_cert_py(th, E, steps):
    """Lean の checkCert を Python で写したもの"""
    ds = list(th.defaults.values())
    ok = [d for d in ds if all(-j not in E for j in d.just)]
    if any(-x in E for x in E):
        return False
    if not set(th.W) <= E or any(set(r.body) <= E and r.head not in E for r in th.rules) \
            or any(set(d.pre) <= E and not set(d.concl) <= E for d in ok):
        return False
    S = set(th.W)
    for k, n in steps:
        if k == 'rule':
            r = th.rules[n]
            if not set(r.body) <= S:
                return False
            S.add(r.head)
        else:
            d = ds[n]
            if not set(d.pre) <= S or any(-j in E for j in d.just):
                return False
            S |= set(d.concl)
    return E <= S


n_ok = n_all = 0
for f in sorted(_glob.glob(os.path.join(EX, '**', '*.mext'), recursive=True)):
    th = theory(f)
    exts, _, _ = core.solve(th)
    for E in exts:
        if E == core.INCONSISTENT:
            continue
        n_all += 1
        n_ok += check_cert_py(th, set(E), core.lean_certificate(th, set(E)))
check(f'lean: 例のすべての Extension の証明書が、checkCert の条件を満たす（{n_ok}/{n_all}）', n_ok == n_all and n_all > 0)


def check_pref_py(th, E, prio, hip, steps):
    """Lean の checkPref のうち、優先の条件の部分を Python で写したもの"""
    ds = list(th.defaults.values())
    gen = lambda d: all(p in E for p in d.pre) and all(-j not in E for j in d.just)
    rival = lambda d: all(p in E for p in d.pre) and not all(-j not in E for j in d.just)
    if not set(prio) <= set(hip) or any(p[1] == q[0] and (p[0], q[1]) not in hip for p in hip for q in hip):
        return False
    if any(gen(d) and ('dflt', k) not in steps for k, d in enumerate(ds)):
        return False
    S = set(th.W)
    for k, n in steps:
        if k == 'rule':
            S.add(th.rules[n].head)
        else:
            for a, b in hip:
                if b == n and rival(ds[a]) and not any(-j in S for j in ds[a].just):
                    return False
            S |= set(ds[n].concl)
    return True


n_ok = n_all = n_np = 0
for f in sorted(_glob.glob(os.path.join(EX, '**', '*.mext'), recursive=True)):
    th = theory(f)
    if not th.priority:
        continue
    exts, pref, _ = core.solve(th)
    pos = {d.name: k for k, d in enumerate(th.defaults.values())}
    hi = core.priority_closure(th.priority, list(th.defaults))
    prio = [(pos[a], pos[b]) for a, b in th.priority]
    hip = [(pos[a], pos[b]) for b, s_ in hi.items() for a in s_]
    for E, pf in zip(exts, pref):
        if E == core.INCONSISTENT:
            continue
        pc = core.lean_pref_certificate(th, E, hi)
        n_all += 1
        n_np += not pf
        n_ok += (pc is not None) == pf and (pc is None or (check_cert_py(th, set(E), pc) and check_pref_py(th, set(E), prio, hip, pc)))
check(f'lean: preferred の証明書が、preferred の Extension にだけあり、checkPref の条件を満たす（{n_ok}/{n_all}、preferred でないもの {n_np}）',
      n_ok == n_all and n_np > 0)


def lean_defs(text):
    """def / inductive / structure の定義の本体（コメントと空行を除く）"""
    text = re.sub(r'/-.*?-/', '', text, flags=re.S)
    text = re.sub(r'--[^\n]*', '', text)
    out, cur = {}, None
    for ln in text.splitlines():
        m = re.match(r'^(def|inductive|structure) (\w+)', ln)
        if m:
            cur = m.group(2)
            out[cur] = [ln.rstrip()]
        elif cur and ln.strip() and (ln.startswith(' ') or ln.startswith('deriving') or ln.startswith('  |')):
            out[cur].append(ln.rstrip())
        else:
            cur = None
    return {k: '\n'.join(v) for k, v in out.items()}


spec = lean_defs(open(os.path.join(HERE, '..', 'lean', 'MextSpec.lean'), encoding='utf-8').read())
prel = lean_defs(core.lean_prelude())
check('lean: 出力の検査器の定義が lean/MextSpec.lean と同じ', set(prel) <= set(spec) and all(prel[k] == spec[k] for k in prel),
      str([k for k in prel if prel.get(k) != spec.get(k)]))
check('lean: 出力の既定は証明書による検査', 'Mext.checkCert T E1 E1_cert = true' in core.lean_source(theory(os.path.join(EX, 'tweety.mext')),
      core.solve(theory(os.path.join(EX, 'tweety.mext')))[0], 'Tweety', 'tweety.mext'))

# --- 検証の範囲: 否定の側が成り立つ最終的な結論も数える
th = theory(os.path.join(EX, 'tweety.mext'))
exts, pref, _ = core.solve(th)
st = core.scope_text(th, core.scope(th, exts, pref))
check('scope: 否定が成り立つ最終的な結論を数える', '成り立つもの 1 個、否定の側が成り立つもの 1 個' in st, st)

# --- 不成立の主張（!#）と論点
d = tempfile.mkdtemp()
try:
    def solve_text(name, text):
        open(os.path.join(d, name + '.matcha'), 'w', encoding='utf-8').write(text)
        with contextlib.redirect_stdout(io.StringIO()):
            core.main(['init', '--solve', os.path.join(d, name + '.matcha')])
        th = theory(os.path.join(d, name + '.mext'))
        exts, pref, _ = core.solve(th)
        sk, _ = core.summarize(th, exts, pref)
        return th, sk or set()
    body = ("!#失効^憲法36条 <= 死刑規定: (\n"
            "    {o}「残虐な刑罰」: ? 残虐な刑罰の意味 ~> 刑罰は時代に応じて変遷する => {i}%人道上残虐と認められる刑罰 <= 死刑は冷厳な刑罰である@死刑は直ちに残虐とは認められない\n"
            ") >> 死刑規定は効力を失ったとはいえない as 失効論\n\n"
            "#有効 <= 死刑規定: (\n    $失効論\n) >> 死刑規定は有効である as 有効\n")
    res = []
    for o, i in (('!', ''), ('', '!')):
        th, sk = solve_text('bang' + str(len(res)), body.format(o=o, i=i))
        res.append((core.lit_from_text(th, '死刑規定は効力を失ったとはいえない') in sk, core.lit_from_text(th, '死刑規定は有効である') in sk))
    check('論点: 要件の前の ! が論点の規範に及ぶ（!「要件」: ? … と 「要件」: ? … => !%規範 が同じになる）', res[0] == res[1], str(res))
    check('$ラベル: 不成立の主張を指すと、その結論（不成立からの帰結）と結ぶ', res[0] == (True, True), str(res))
finally:
    shutil.rmtree(d)

# --- 要件・論点の : の後の括弧に付けた @評価（0.10.1。handoff 2026-12-13 group-eval-dropped）
d = tempfile.mkdtemp()
try:
    def solve_ai(name, text, ai=''):
        f = os.path.join(d, name + '.matcha')
        open(f, 'w', encoding='utf-8').write(text)
        with contextlib.redirect_stdout(io.StringIO()):
            core.main(['init', f])
        m = os.path.join(d, name + '.mext')
        if ai:
            t = open(m, encoding='utf-8').read().replace('[ai]\n', '[ai]\n' + ai + '\n', 1)
            open(m, 'w', encoding='utf-8').write(t)
        th = theory(m)
        exts, pref, _ = core.solve(th)
        sk, _ = core.summarize(th, exts, pref)
        return th, sk or set(), exts, pref
    issue = ("#説明の義務 <= 乙さんの場合: (\n"
             "    「義務のある場合」: ? 乙さんにも義務があるか: (\n"
             "        %平常時 <= 意識のない状態で救急車で運ばれてきた@緊急でない\n"
             "    )@この理由で足りる\n"
             ") >> 義務がある\n")
    th, sk, exts, pref = solve_ai('iss0', issue)
    s_text = '説明の義務／? 乙さんにも義務があるか@この理由で足りる'
    check('論点の後の @評価: 答えの評価の原子ができ、未審査に数えられる',
          s_text in th.atoms and th.eval_status.get(s_text, 'x') is None, str(list(th.atoms)))
    th, sk, exts, pref = solve_ai('iss1', issue, 'review "? 乙さんにも義務があるか" reject ; 足りない')
    s = core.lit_from_text(th, s_text)
    check('論点の後の @評価: reject は答えの原子だけを止め、結論は残る',
          core.lit_from_text(th, '義務がある') in sk and all(s not in E for E in exts), str(sk))
    md = analysis.summary_md(th, analysis.load(os.path.join(d, 'iss1.mext'))[0], os.path.join(d, 'iss1.mext'))
    check('論点の後の @評価: summary の「論点の答え」に reject と書かれていない要素が出る',
          '## 論点の答え' in md and '〔reject〕' in md and '理由（~>）' in md, md[-800:])
    th, sk, exts, pref = solve_ai('iss2', issue.replace(')@この理由で足りる', ')'))
    auto = '説明の義務／? 乙さんにも義務があるか@答えとして足りる'
    check('@ のない論点: 「答えとして足りる」の原子を自動で作り、未審査に数える',
          auto in th.atoms and th.eval_status.get(auto, 'x') is None and core.scope(th, exts, pref)['answers'] == 1, str(list(th.atoms)))
    th, sk, exts, pref = solve_ai('iss3', issue.replace(')@この理由で足りる', ')'), 'review "@答えとして足りる" ok ; 一括')
    check('@ のない論点: 自動の評価は「@答えとして足りる」の一括の review では指せない', th.eval_status.get(auto, 'x') is None, str(th.eval_status))
    check('@ のない論点: 答えの評価は感度分析の候補にならない',
          all(c.key != ('d', 's1') for c in analysis.candidates(th)), str([c.key for c in analysis.candidates(th)]))
    req = ("#主張 <= 甲の場合: (\n"
           "    「要件」: ( %定義 <= 事実1@評価1 )@並びで足りる\n"
           ") >> 結論\n")
    th, sk, exts, pref = solve_ai('req0', req)
    check('要件の後の @評価: 並びの評価の原子ができ、結論が成り立つ',
          '主張／（%定義）@並びで足りる' in th.atoms and core.lit_from_text(th, '結論') in sk, str(list(th.atoms)))
    th, sk, exts, pref = solve_ai('req1', req, 'review "（%定義）@並びで足りる" reject ; 飛躍')
    check('要件の後の @評価: reject なら上位の要件と結論が導かれない', core.lit_from_text(th, '結論') not in sk, str(sk))
    th2, sk2, _, _ = solve_ai('req2', req + '\n' + req.replace('#主張', '#別の主張').replace('甲の場合', '乙の場合'), '')
    check('要件の後の @評価: 主張ごとに別の原子になる（同じ文言の並びでも混ざらない）',
          sum(1 for a in th2.atoms.values() if a.kind == 'eval' and a.text.endswith('@並びで足りる')) == 2, str(list(th2.atoms)))
finally:
    shutil.rmtree(d)

# --- 前向き推論の閉包（fast_closure）が、導出の記録を残す closure と同じ集合になる
rng = _random.Random(23)
bad = 0
for _ in range(400):
    th = core.Theory()
    atoms = [th.atom('extra', str(i)) for i in range(6)]
    lits = atoms + [-a for a in atoms]
    th.W = rng.sample(atoms, rng.randrange(3))
    for j in range(7):
        c = rng.choice(lits)
        th.add_default(core.Default(str(j), rng.sample(lits, rng.randrange(3)), [c], [c] + rng.sample(lits, rng.randrange(2)), 'extra'))
    for j in range(5):
        th.add_rule(rng.sample(lits, rng.randrange(3)), rng.choice(lits))
    ds = list(th.defaults.values())
    sub = [d for d in ds if rng.random() < 0.6]
    bad += core.fast_closure(th, sub) != core.closure(th, sub)[0]
check('closure: 前向き推論の閉包が、もとの閉包と同じ集合になる（乱数の理論 400 個）', bad == 0, str(bad))

# --- 複数ファイルの理論: 位置の表示と、書き起こしの記録
d = tempfile.mkdtemp()
try:
    open(os.path.join(d, 'a.md'), 'w', encoding='utf-8').write('甲は乙である。\n')
    open(os.path.join(d, 'a.matcha'), 'w', encoding='utf-8').write(
        '// 原文: a.md\n\n// 出典: 第1段落「甲は乙である」\n#前提 <= 本件: (\n    %乙である <= 甲の事実@甲は乙と評価できる\n) >> 甲は乙である as 前提\n')
    open(os.path.join(d, 'b.matcha'), 'w', encoding='utf-8').write(
        '#結論 <= 本件: (\n    $前提\n    %丙である <= 丙の事実@丙は丙と評価できる\n) >> 甲は丙でもある as 結論\n')
    with contextlib.redirect_stdout(io.StringIO()):
        core.main(['init', '--solve', os.path.join(d, 'a.matcha'), os.path.join(d, 'b.matcha'), '-o', os.path.join(d, 'ab.mext')])
        core.main(['init', '--solve', os.path.join(d, 'a.matcha'), os.path.join(d, 'b.matcha'), '-o', os.path.join(d, 'ab.check.mext')])
    mf, th, _ = analysis.load(os.path.join(d, 'ab.mext'))
    md = analysis.summary_md(th, mf, os.path.join(d, 'ab.mext'))
    check('複数ファイル: 争点の位置にファイル名を付け、出典の注を引く', 'a:L5 / 出典: 第1段落' in md and 'b:L3' in md, md[-900:])
    rows = analysis.audit(os.path.join(d, 'ab.mext'))
    check('複数ファイル: audit が X.check.mext（理論の名前）を見つける', any('書き起こしの後の変更' in r[1] for r in rows), str(rows[:3]))
finally:
    shutil.rmtree(d)

# --- [ai] connective の宛先が当たらなければ lint が知らせる
d = tempfile.mkdtemp()
try:
    for f in ('sublease.matcha', 'sublease.mext'):
        shutil.copy(os.path.join(EX, f), d)
    mp = os.path.join(d, 'sublease.mext')
    txt = open(mp, encoding='utf-8').read().replace('[ai]\n', '[ai]\nconnective "存在しない宛先" 読み ; 試験\n', 1)
    open(mp, 'w', encoding='utf-8').write(txt)
    mf, th, _ = analysis.load(mp)
    exts, pref, _ = core.solve(th)
    it = [x for x in analysis.lint(th, mf, exts, pref) if '存在しない宛先' in x[3]]
    check('lint: [ai] connective の宛先が当たらなければ「効いていない判断」', len(it) == 1 and it[0][0] == '警告', str(it))
finally:
    shutil.rmtree(d)

# --- lint: [extra] が与える要件は「立証の手段のない要件」に数えない
d = tempfile.mkdtemp()
try:
    open(os.path.join(d, 'c.matcha'), 'w', encoding='utf-8').write('#場合 <= 本件: (\n    %EFは素数である\n) >> 結論 as 場合\n')
    with contextlib.redirect_stdout(io.StringIO()):
        core.main(['init', os.path.join(d, 'c.matcha')])
    mp = os.path.join(d, 'c.mext')
    def kinds_of():
        mf, th, _ = analysis.load(mp)
        exts, pref, _ = core.solve(th)
        return [x[2] for x in analysis.lint(th, mf, exts, pref)]
    before = kinds_of()
    txt = open(mp, encoding='utf-8').read().replace('[extra]\n', '[extra]\ndefault 場合素: : "場合／%EFは素数である" / "場合／%EFは素数である" ; 場合分け\n', 1)
    open(mp, 'w', encoding='utf-8').write(txt)
    after = kinds_of()
    check('lint: [extra] が与える要件は「立証の手段のない要件」に数えない', '立証の手段のない要件' in before and '立証の手段のない要件' not in after, str((before, after)))
finally:
    shutil.rmtree(d)

# --- lint: 対象の違う同じ結論（肯定と否定が対立しない）
d = tempfile.mkdtemp()
try:
    open(os.path.join(d, 't.matcha'), 'w', encoding='utf-8').write(
        '#甲説 <= 甲の議論: (\n    %理由一 <= 事実一\n) >> 労働価値説は正しい as 甲\n\n#乙説 <= 乙の議論: (\n    %理由二 <= 事実二\n) >> not 労働価値説は正しい as 乙\n')
    with contextlib.redirect_stdout(io.StringIO()):
        core.main(['init', '--solve', os.path.join(d, 't.matcha')])
    mf, th, _ = analysis.load(os.path.join(d, 't.mext'))
    exts, pref, _ = core.solve(th)
    check('lint: 対象の違う同じ結論の肯定と否定を知らせる', '対象の違う同じ結論' in [x[2] for x in analysis.lint(th, mf, exts, pref)])
finally:
    shutil.rmtree(d)

# --- W の事実と確定規則の矛盾を知らせる
d = tempfile.mkdtemp()
try:
    open(os.path.join(d, 'w.matcha'), 'w', encoding='utf-8').write(
        '#年 <= 時期: (\n    %開封 <= ルシアは1960年に公開するよう求めた\n    %移送 <= 文書は1957年にローマへ送られた\n) >> 文書はローマにあった as 年\n')
    with contextlib.redirect_stdout(io.StringIO()):
        core.main(['init', os.path.join(d, 'w.matcha')])
    mp = os.path.join(d, 'w.mext')
    txt = open(mp, encoding='utf-8').read().replace('[ai]\n', '[ai]\nneg "ルシアは1960年に公開するよう求めた" "文書は1957年にローマへ送られた" ; 試験\n', 1)
    open(mp, 'w', encoding='utf-8').write(txt)
    mf, th, _ = analysis.load(mp)
    exts, pref, _ = core.solve(th)
    st = core.scope_text(th, core.scope(th, exts, pref))
    check('W の矛盾: 検証の範囲の先頭で、原因の事実の組を挙げて知らせる', st.startswith('**W の事実と確定規則が矛盾している**（「ルシアは1960年'), st[:120])
    check('W の矛盾: lint が「事実の矛盾」として警告する', '事実の矛盾' in [x[2] for x in analysis.lint(th, mf, exts, pref)])
finally:
    shutil.rmtree(d)

# --- Extension の列挙: 枝刈りのある探索が、組をすべて試す列挙と同じ集合を返す
rng = _random.Random(31)
bad = 0
old_small = core.SMALL_CONFLICTING
try:
    for _ in range(300):
        th = core.Theory()
        atoms = [th.atom('extra', str(i)) for i in range(7)]
        lits = atoms + [-a for a in atoms]
        th.W = rng.sample(atoms, rng.randrange(3))
        for j in range(rng.randrange(4, 11)):
            c = rng.choice(lits)
            th.add_default(core.Default(str(j), rng.sample(lits, rng.randrange(3)), [c] + rng.sample(lits, rng.randrange(3)),
                                        [c] + rng.sample(lits, rng.randrange(2)), 'extra'))
        for j in range(rng.randrange(0, 6)):
            th.add_rule(rng.sample(lits, rng.randrange(3)), rng.choice(lits))
        key = lambda xs: {frozenset(x) if x != core.INCONSISTENT else 'X' for x in xs}
        core.SMALL_CONFLICTING = 0
        a, _ = core.extensions(th)
        core.SMALL_CONFLICTING = 99
        b, _ = core.extensions(th)
        bad += key(a) != key(b)
finally:
    core.SMALL_CONFLICTING = old_small
check('extensions: 枝刈りのある探索が、組をすべて試す列挙と同じ Extension を返す（乱数の理論 300 個）', bad == 0, str(bad))

# --- compare（読みの比較）
from mext import compare
# --- compare --init: 評価の対応づけの候補と、中間の結論の自動の対応
d = tempfile.mkdtemp()
try:
    out = os.path.join(d, 'k.compare')
    KA = os.path.join(EX, 'analysis', 'compare_kindness', 'A', 'kindness_essay.mext')
    KB = os.path.join(EX, 'analysis', 'compare_kindness', 'B', 'kindness_essay.mext')
    compare.template(compare.Reading(KA), compare.Reading(KB), out)
    txt = open(out, encoding='utf-8').read()
    check('compare --init: 事実か評価の文言の近い評価の組を候補に出す', '近い評価の組' in txt and txt.count(';   match') >= 2, txt[-1200:])
    check('compare --init: 候補の行は、注を外せばそのまま [match] として読める',
          not compare.CompareFile(out).load().errs)
finally:
    shutil.rmtree(d)


cf = compare.CompareFile(os.path.join(TC, 'views.compare')).load()
A, B = compare.Reading(cf.a), compare.Reading(cf.b)
md = compare.compare_md(A, B, cf, 'views.compare')
check('compare: ラベルで指した主張は、その結論どうしを比べる', '| 1 | 至善の神観では出生の差を自由選択の結果として説明する〔神〕 | 神は一人一人に最良の結果をもたらそうと努める〔神〕 |' in md, md[:600])
check('compare: 成否の違いを示す', '対応 2 組のうち、成否が違うもの 2 組' in md and 'B では preferred Extension が分かれる' in md)
check('compare: 対応のない最終的な結論を示す', 'A だけ（1 個）: 「二つの神観のどちらかでなければ矛盾するという著者の判断がある〔著者〕」' in md)
check('compare: [match] の関係の語を示す', '〔報告と主張〕同じ立場' in md and '[match] に書いた関係: 報告と主張 1 組' in md, md[:1500])
cfk = compare.CompareFile(os.path.join(EX, 'analysis', 'compare_kindness', 'kindness_essay.A.vs.B.compare')).load()
mdk = compare.compare_md(compare.Reading(cfk.a), compare.Reading(cfk.b), cfk)
check('compare: 一方で中間の結論のものを示す', 'A では中間の結論' in mdk)
check('compare: 解決できない [match] の行を示す', '「@x」 / 「@y」: A に見当たらない、B に見当たらない' in md)
cf2 = compare.CompareFile(os.path.join(TC, 'views.compare')).load()
cf2.matches = []
A2 = compare.Reading(os.path.join(TC, 'shared_eval.mext'))
B2 = compare.Reading(os.path.join(TC, 'shared_eval.mext'))
md = compare.compare_md(A2, B2, None)
check('compare: 同じ読みどうしは、文言で自動に対応し、違いがない', '成否が違うもの 0 組' in md and '**成否が違う**' not in md
      and 'A だけ（0 個）' in md, md[-800:])
d = tempfile.mkdtemp()
try:
    out = os.path.join(d, 'x.compare')
    with contextlib.redirect_stdout(io.StringIO()):
        compare.template(compare.Reading(os.path.join(TC, 'report_views.mext')), compare.Reading(os.path.join(TC, 'claim_views.mext')), out)
    txt = open(out, encoding='utf-8').read()
    check('compare --init: ひな形に a: b: と対応のない結論を書く', 'a: ' in txt and '[match]' in txt and '"二つの神観のどちらかでなければ矛盾するという著者の判断がある〔著者〕"' in txt)
    os.remove(out)
    compare.template(compare.Reading(os.path.join(TC, 'claim_views.mext')), compare.Reading(os.path.join(TC, 'report_views.mext')), out)
    txt2 = open(out, encoding='utf-8').read()
    check('compare --init: 結論とその否定を区別して書く', '"神は一人一人に最良の結果をもたらそうと努める〔神〕"' in txt2
          and '"¬神は一人一人に最良の結果をもたらそうと努める〔神〕"' in txt2, txt2)
    A3, B3 = compare.Reading(os.path.join(TC, 'claim_views.mext')), compare.Reading(os.path.join(TC, 'claim_views.mext'))
    md3 = compare.compare_md(A3, B3, None)
    check('compare: 結論とその否定は別々に自動で対応づける', '対応 2 組のうち' in md3 and 'A だけ（0 個）' in md3, md3[-600:])
    cf3 = compare.CompareFile(out).load()
    check('compare --init: ひな形はそのまま読める', not cf3.errs and os.path.exists(cf3.a), str(cf3.errs))
finally:
    shutil.rmtree(d)
# --- preferred の定義と先行研究の定義が分かれる例（docs/mext.md §1）が、書いてあるとおりに計算される（0.12.1）
def _pref(defs, W=()):
    th = core.Theory()

    def lit(s):
        a = th.atom('concl', s.lstrip('-'))
        return -a if s.startswith('-') else a
    for w in W:
        th.add_W(lit(w))
    for n, p, j, c in defs:
        th.add_default(core.Default(n, [lit(x) for x in p], [lit(x) for x in j], [lit(x) for x in c], 'extra'))
    th.priority = {('高', '低')}
    th.name_atoms()
    es, pf, _ = core.solve(th)
    return [(sorted(th.lit_text(x) for x in E), p) for E, p in zip(es, pf)]


check('preferred: 優先されるデフォルトの前提を、優先されないものが与えてよい',
      _pref([('高', ['a'], ['b'], ['b']), ('低', [], ['a'], ['a'])]) == [(['a', 'b'], True)])
check('preferred: 結論が別に得られていても、優先されるデフォルトを下位のものが止めれば preferred でない',
      _pref([('高', [], ['x'], ['h']), ('低', [], ['-x'], ['-x'])], ['h']) == [(['h', '¬x'], False)])
# --- 基準の文書のひな形の「許す判定:」の行を mext compare が読める（縮小の判定のひな形は 0.12.2）
for _f, _v in (('criteria_template.md', ['A>B', 'B>A', 'A=B']), ('criteria_reduction_template.md', ['A>B', 'B>A', 'A=B', 'A<>B'])):
    _got = compare.criteria_allowed(os.path.join(os.path.dirname(TC), '..', 'skills', 'mext-compare', 'references', _f))
    check(f'compare: ひな形 {_f} の許す判定', _got == _v, str(_got))
# --- compare --facts: 事実を抜いたときの答え（0.12.0）
with tempfile.TemporaryDirectory() as d:
    def rd(name, src):
        with open(os.path.join(d, name + '.matcha'), 'w', encoding='utf-8') as f:
            f.write(src)
        with open(os.path.join(d, name + '.mext'), 'w', encoding='utf-8') as f:
            f.write(f'@mext 1\ntheory: {name}.matcha\n')
        return compare.Reading(os.path.join(d, name + '.mext'))

    def cmpf(a, b, match='', size=None):
        p = os.path.join(d, 'm.compare')
        with open(p, 'w', encoding='utf-8') as f:
            f.write('@mext-compare 1\na: a.mext\nb: b.mext\n[match]\n' + match)
        c = compare.CompareFile(p).load()
        assert not c.errs, c.errs
        m = compare.compare_md(a, b, c, p, True, size)
        return m[:m.index('## 7.')], m[m.index('## 7.'):]
    both = '#甲 <= 本件: ( %要件一 <= 事実一\n %要件二 <= 事実二 ) >> 結論 as 甲\n'
    either = '#甲 <= 本件: ( %要件一 <= 事実一 ) >> 結論 as 甲\n#乙 <= 本件: ( %要件二 <= 事実二 ) >> 結論 as 乙\n'
    RA, RB = rd('and', both), rd('or', either)
    w0 = (list(RA.th.W), set(RA.th.priority))
    head, sec = cmpf(RA, RB)
    check('compare --facts: 書かれた事実では同じ結論でも、一つ抜くと分かれる組を挙げる', '成否が違うもの 0 組' in head
          and '| F1 | 1. 結論〔本件〕 | 成り立たない | 成り立つ |' in sec and '| F2 | 1. 結論〔本件〕 | 成り立たない | 成り立つ |' in sec, sec)
    check('compare --facts: 極小の組だけを挙げ、全部を調べたことを示す', '| F1+F2 |' not in sec and 'のすべて（4 通り）' in sec, sec)
    check('compare --facts: もとの理論を変えない', (list(RA.th.W), set(RA.th.priority)) == w0)
    check('compare --facts: 同じ読みどうしは、どの組でも同じ', 'どの組でも同じ' in cmpf(RA, RA)[1])
    sec = cmpf(RA, RB, size=1)[1]
    check('compare --facts --size: すべてでないことを示す', 'すべてではない' in sec and '3 通り' in sec, sec)
    RC = rd('assert', '#甲 <= 本件: ( %そう言われている <= 言い伝えがある ) >> 結論 as 甲\n')
    check('compare --facts: 共通の事実がなければ、調べていないと示す', '調べていない' in cmpf(RA, RC)[1])
    head, sec = cmpf(RA, RC, 'match "事実一" なし\nmatch "事実二" none ; 理由\n')
    check('compare --facts: 断言するだけの読みは、「なし」とした事実を抜くと分かれる',
          '| F1 | 1. 結論〔本件〕 | 成り立たない | 成り立つ |' in sec and '（A だけにある事実）' in sec and '## 5.' not in head, sec)
    RD = rd('split', '#甲 <= 本件: ( %要件一 <= 事実いち\n %要件一の二 <= 事実いちの二\n %要件二 <= 事実二 ) >> 結論 as 甲\n')
    head, sec = cmpf(RA, RD, 'match "事実一" "事実いち"\nmatch "事実一" "事実いちの二"\n')
    check('compare --facts: 一つの事実が複数に対応すれば、まとめて抜く', '「事実一」 = 「事実いち」、「事実いちの二」' in sec and 'どの組でも同じ' in sec
          and '## 5.' not in head, sec)
    opp = '#甲 <= 本件: ( %要件一 <= 事実一 ) >> 結論 as 甲\n#乙 <= 本件: ( %要件二 <= 事実二 ) >> not 結論 as 乙\n'
    RE, RF = rd('opp', opp), rd('opp2', opp + ':: 優先 $甲 > $乙\n')
    sec = cmpf(RE, RF)[1]
    check('compare --facts: 割れ方の違いを示し、肯定と否定を重ねて挙げない',
          sec.count('| （なし。書かれた事実のまま） |') == 1 and '分かれる（成り立つ / 否定が成り立つ） | 成り立つ |' in sec, sec)
    c_ = core.lit_from_text(RE.th, '結論')
    check('analysis.answers と variant(add_priority): 優先を足すと割れ方が変わる',
          analysis.answers(RE.th, [c_]) == {(1,), (-1,)} and analysis.answers(analysis.variant(RE.th, add_priority=[('乙', '甲')]), [c_]) == {(-1,)}
          and analysis.answers(analysis.variant(RE.th, add_facts=[c_, -c_]), [c_]) == 'inconsistent')
    try:
        analysis.variant(RE.th, add_priority=[('丙', '甲')])
        ok_ = False
    except ValueError:
        ok_ = True
    check('variant: 知らない名前の優先は誤りにする', ok_)
    out = os.path.join(d, 'i.compare')
    compare.template(RA, RD, out, facts=True)
    txt = open(out, encoding='utf-8').read()
    check('compare --init --facts: 文言の近い事実の組を注に書く', 'match "事実一" "事実い' in txt and not compare.CompareFile(out).load().errs, txt)
# --- ラベルが原子の番号・候補 ID と同じ綴り（0.10.6）。compare の出力のパス、--init の中間の結論の候補
d = tempfile.mkdtemp()
try:
    def put(name, text):
        with open(os.path.join(d, name), 'w', encoding='utf-8') as f:
            f.write(text)
    put('a.matcha', """#甲 <= 本件: (
    %要件一 <= 事実一@評価一
) >> 甲の結論が成り立つ as c2

#乙 <= 本件: (
    %要件二 <= 事実二@評価二
) >> 乙の結論が成り立つ as c1

#丙 <= 本件: (
    %要件三 <= 事実三@評価三
) >> 丙の結論が成り立つ as p1
""")
    put('b.matcha', """#甲 <= 本件: (
    %要件一 <= 事実一@評価一
) >> 甲の結論はたしかに成り立つ as x1

#丁 <= 本件: (
    $x1
) >> まったく別の帰結である as x2
""")
    with contextlib.redirect_stdout(io.StringIO()):
        for n in 'ab':
            core.main(['init', os.path.join(d, n + '.matcha'), '-o', os.path.join(d, n + '.mext'), '--solve'])
    RA, RB = compare.Reading(os.path.join(d, 'a.mext')), compare.Reading(os.path.join(d, 'b.mext'))
    tx = lambda t: RA.th.lit_text(RA.lit(t))    # noqa: E731
    check('ラベルと原子の番号: 前提の確かめ（番号 c1 は甲、ラベル c1 は乙）', RA.th.lit_text(RA.th.by_name['c1']).startswith('甲')
          and RA.th.lit_text(RA.th.by_name['c2']).startswith('乙'))
    check('ラベルと原子の番号: 同じ綴りならラベルを指す', tx('c1').startswith('乙') and tx('c2').startswith('甲'), tx('c1') + tx('c2'))
    check('原子の番号: 同じ綴りのラベルがなければ番号で指せる', tx('c3').startswith('丙') and tx('-c3').startswith('¬丙'), tx('c3'))
    RA.th.aliases['c3'] = {RA.th.by_name['c1'], RA.th.by_name['c2']}
    es = []
    check('原子の番号: 別名が複数の原子にあたれば、番号に逃げずに知らせる', core.lit_from_text(RA.th, 'c3', es) is None and len(es) == 1, str(es))
    del RA.th.aliases['c3']
    c0 = next(c for c in RA.cands if c.id == 'p1')
    got = analysis.resolve(RA.th, RA.cands, 'p1')
    check('ラベルと候補 ID: 同じ綴りならラベルを指す', c0.label != 'p1' and got.label == 'p1', str(got.label))
    check('候補 ID: 同じ綴りのラベルがなければ ID で指せる', analysis.resolve(RA.th, RA.cands, 'p2').id == 'p2')
    RA.th.supplied = {'p1': ''}
    analysis.mark_supplied(RA.th, RA.cands)
    check('supplied: 候補 ID と同じ綴りのラベルは、ラベルの主張だけに印を付ける', [c.label for c in RA.cands if c.supplied] == ['p1'],
          str([c.label for c in RA.cands if c.supplied]))
    put('x.compare', '@mext-compare 1\na: a.mext\nb: ./b.mext\ncriteria: none.md\n\n[match]\nmatch "c2" "x1" ; 同じ\n')
    cfx = compare.CompareFile(os.path.join(d, 'x.compare')).load()
    mdx = compare.compare_md(compare.Reading(cfx.a), compare.Reading(cfx.b), cfx, cfx.path)
    check('compare: [match] のラベルは、同じ綴りの番号ではなくラベルの主張の結論を指す', '| 1 | 甲の結論が成り立つ〔本件〕 | 甲の結論はたしかに成り立つ〔本件〕 |' in mdx, mdx)
    check('compare: パスは比較のファイルに書いたとおりに出し、絶対パスを出さない',
          '- A: a.mext\n- B: ./b.mext\n' in mdx and '見つかりません: none.md' in mdx and d not in mdx, mdx)
    for x, y, s_ in (('a', 'b', 'B'), ('b', 'a', 'A')):       # どちらの側が中間の結論でも
        out = os.path.join(d, x + y + '.compare')
        compare.template(compare.Reading(os.path.join(d, x + '.mext')), compare.Reading(os.path.join(d, y + '.mext')), out)
        txt = open(out, encoding='utf-8').read()
        ln = [z for z in txt.splitlines() if z.startswith(';   match') and f'（{s_} では中間の結論）' in z]
        check(f'compare --init: 最終的な結論と、近い中間の結論の組を候補に出す（{s_} が中間）',
              len(ln) >= 1 and '甲の結論が成り立つ' in ln[0] and 'たしかに' in ln[0], txt)
        put('un.compare', txt.replace(ln[0], ln[0][4:]) if ln else txt)
        cfu = compare.CompareFile(os.path.join(d, 'un.compare')).load()
        check(f'compare --init: その候補は注を外せば [match] として読める（{s_} が中間）', not cfu.errs and len(cfu.matches) == 1, str(cfu.errs))
finally:
    shutil.rmtree(d)
# --- compare の判定（[verdict]）と基準の文書（criteria:）
cfv = compare.CompareFile(os.path.join(TC, 'views_verdict.compare')).load()
mdv = compare.compare_md(compare.Reading(cfv.a), compare.Reading(cfv.b), cfv)
check('compare: 基準の文書の「許す判定:」の行を読む', cfv.allowed == ['A>B', 'B>A', 'A<>B'], str(cfv.allowed))
check('compare: 判定と理由を §6 に示す', '## 6. 判定' in mdv and '**B > A**（B の読みのほうが優れている' in mdv and '- 理由: 基準 1:' in mdv
      and '判定の問題' not in mdv, mdv[-800:])
cfb = compare.CompareFile(os.path.join(TC, 'views_verdict_bad.compare')).load()
check('compare: 判定が二つ、理由のない判定、基準が許さない判定を知らせる',
      len(cfb.verdict_errs) == 3 and not cfb.errs and any('許していません' in e for e in cfb.verdict_errs), str(cfb.verdict_errs))
check('compare: 判定も基準もなければ §6 を出さない', '## 6.' not in md3)
d = tempfile.mkdtemp()
try:
    for f in ('views_criteria.md', 'report_views.mext', 'report_views.matcha', 'claim_views.mext', 'claim_views.matcha'):
        shutil.copy(os.path.join(TC, f), d)
    out = os.path.join(d, 'v.compare')
    with contextlib.redirect_stdout(io.StringIO()):
        compare.template(compare.Reading(os.path.join(d, 'report_views.mext')), compare.Reading(os.path.join(d, 'claim_views.mext')),
                         out, os.path.join(d, 'views_criteria.md'))
    txt = open(out, encoding='utf-8').read()
    check('compare --init --criteria: criteria: の行と [verdict] と許す判定を書く',
          'criteria: views_criteria.md' in txt and '[verdict]' in txt and 'この基準が許す判定: A>B B>A A<>B' in txt, txt)
    with open(out, 'a', encoding='utf-8') as f:
        f.write('verdict A<>B ; 基準 1 では決まらない\n')
    cfi = compare.CompareFile(out).load()
    check('compare --init --criteria: ひな形に判定を足せばそのまま読める', not cfi.errs and not cfi.verdict_errs
          and cfi.verdicts[0][0] == 'A<>B', str(cfi.errs + cfi.verdict_errs))
finally:
    shutil.rmtree(d)
i18n.set_lang('en')
try:
    d = tempfile.mkdtemp()
    out = os.path.join(d, 'en.compare')
    compare.template(compare.Reading(os.path.join(TC, 'english.mext')), compare.Reading(os.path.join(TC, 'english.mext')), out)
    md = compare.compare_md(compare.Reading(os.path.join(TC, 'english.mext')), compare.Reading(os.path.join(TC, 'english.mext')),
                            compare.CompareFile(out).load(), out) + open(out, encoding='utf-8').read()
    shutil.rmtree(d)
    bad = [m.group(0) for m in JP.finditer(md)]
    check('English output: compare に日本語が残らない', not bad, ''.join(bad)[:40])
finally:
    i18n.set_lang('ja')

# --- 同じ文言の理由は一つのデフォルトにする（感度分析で同じ前提が二つの候補に分かれない）
d = tempfile.mkdtemp()
try:
    shutil.copy(os.path.join(TC, 'shared_reason.matcha'), d)
    f = os.path.join(d, 'shared_reason.mext')
    import subprocess
    subprocess.run([sys.executable, '-m', 'mext', 'init', os.path.join(d, 'shared_reason.matcha'), '-o', f],
                   cwd=os.path.join(HERE, '..'), check=True, capture_output=True)
    th = theory(f)
    rs = [x for x in th.defaults.values() if x.kind == 'reason']
    check('理由: 同じ文言の理由のデフォルトは一つ', len(rs) == 1, str([x.name for x in rs]))
    res = analysis.sensitivity(th)
    l = core.lit_from_text(th, '乙は要件を満たす〔乙〕')
    kinds1 = {c.kind for c in res['cands'] if c.id in res['per'][l]['singles']}
    check('理由: 共有した理由は単独の決め手になる', 'reason' in kinds1, str(kinds1))
finally:
    shutil.rmtree(d)

# --- 文書の写し: docs/ と skills/*/references/ の写しが同じであること
ROOT = os.path.join(HERE, '..')
for doc, copy in (('docs/mext.md', 'skills/matcha-default-extensions/references/mext.md'),
                  ('docs/matcha_grammar.md', 'skills/matcha-default-extensions/references/matcha_grammar.md'),
                  ('docs/workflow.md', 'skills/mext-analysis/references/workflow.md')):
    same = open(os.path.join(ROOT, doc), encoding='utf-8').read() == open(os.path.join(ROOT, copy), encoding='utf-8').read()
    check(f'文書の写し: {copy} が {doc} と同じ', same)

# --- [ai] の解釈できない行の診断に、書式と理由を添える
from mext import core as _core
e = []
_core.parse_ai_line('concern "x" "a" "b" ; r', None, 3, e)
check('[ai] の診断: concern の名前を " で囲んだことを知らせる', len(e) == 1 and '書式: concern 名前' in e[0] and '囲まない一語' in e[0], str(e))
e = []
_core.parse_ai_line('concern x "abc', None, 3, e)
check('[ai] の診断: 閉じていない " を知らせる', len(e) == 1 and '閉じていない' in e[0], str(e))
e = []
_core.parse_ai_line('reviw "a@b" ok', None, 3, e)
check('[ai] の診断: 知らない語なら、行の頭に置ける語を挙げる', len(e) == 1 and 'fact-kind のどれか' in e[0], str(e))

# --- シナリオ（[scenario]）: 一つの理論に複数の事実の組をかける
from mext import scenarios as _scn
_mf = core.MextFile(os.path.join(EX, 'sublease_scenarios.mext')).load()
check('scenarios: [scenario 名前] の節を読む', [x['name'] for x in _mf.scenarios][:2] == ['原文の事例', '承諾も特段の事情もない'], str(_mf.scenarios[:2]))
_th, _ = core.build(_mf)
_rows = _scn.run(_th, _mf)
check('scenarios: すべての期待が当たり、誤りがない', all(x[4] for r in _rows for x in r['expects']) and not any(r['errs'] for r in _rows),
      str([(r['sc']['name'], r['errs'], [(x[0], x[3]) for x in r['expects']]) for r in _rows]))
_c = core.lit_from_text(_th, '甲は本件賃貸借を解除できる')
_st = {r['sc']['name']: _scn.lit_status(_c, r['sk'], r['cr']) for r in _rows}
check('scenarios: 抗弁の事実を外すと解除できる、通知がなければ成り立たない',
      _st['承諾も特段の事情もない'] == 'holds' and _st['原文の事例'] == 'neg' and _st['解除の通知がない'] == 'none', str(_st))
_e = []
_scn.apply(_th, {'name': 'x', 'lines': [(1, 'drop "存在しない事実"'), (2, 'fact "乙は丙に本件建物を転貸した"'), (3, 'expct "a"')]}, _e)
check('scenarios: 理論にない文言・W にない事実の drop・解釈できない行を知らせる', len(_e) == 2, str(_e))
_md = _scn.scenarios_md(_th, _mf, _rows, 'x.mext')
check('scenarios: 出力に表と、シナリオが証明ではないことの注がある', '| 原文の事例 |' in _md and 'すべての事実の組についての証明ではない' in _md)
# 期待が外れると終了コード 1
with tempfile.TemporaryDirectory() as _d:
    shutil.copy(os.path.join(EX, 'sublease.matcha'), _d)
    _p = os.path.join(_d, 'sublease_scenarios.mext')
    _txt = open(os.path.join(EX, 'sublease_scenarios.mext'), encoding='utf-8').read()
    open(_p, 'w', encoding='utf-8').write(_txt.replace('expect "甲は本件賃貸借を解除できる"', 'expect -"甲は本件賃貸借を解除できる"'))
    with contextlib.redirect_stdout(io.StringIO()):
        _rc = core.main(['scenarios', _p])
    check('scenarios: 外れた期待があれば終了コード 1', _rc == 1)
    with contextlib.redirect_stdout(io.StringIO()):
        core.main(['solve', _p])
    check('scenarios: solve で書き直しても [scenario] の節が残る', '[scenario 特段の事情だけある]' in open(_p, encoding='utf-8').read())
    _mf2 = core.MextFile(_p).load()
    _th2, _ = core.build(_mf2)
    _t2 = core.scenario_theory(_mf2, _th2, '解除の通知がない')
    check('scenarios: --scenario の理論は W だけが変わる', len(_t2.W) == len(_th2.W) - 3 and _t2.rules is _th2.rules)
    with contextlib.redirect_stdout(io.StringIO()):
        core.main(['lean', _p, '--scenario', '解除の通知がない'])
    _lean = open(os.path.join(_d, 'sublease_scenarios.scenario-解除の通知がない.lean'), encoding='utf-8').read()
    check('scenarios: lean --scenario は ASCII の名前空間でシナリオごとのファイルを書く', 'namespace Mext.Sublease_scenarios_scenario5' in _lean)
# 回帰検査（--against）
_omf = core.MextFile(os.path.join(TC, 'sublease_old.mext')).load()
_oth, _ = core.build(_omf)
_omf.scenarios = _mf.scenarios
_orows = {r['sc']['name']: r for r in _scn.run(_oth, _omf, lenient=True)}
_amd = _scn.against_md(_th, _mf, _rows, _oth, _omf, _orows, 'new.mext', 'old.mext')
check('scenarios --against: 帰結が変わるシナリオ（判例の抗弁だけの事例）を示す',
      '最終的な結論が変わったシナリオ: 1 / 5' in _amd and '帰結（中間の主張と期待を含む）が変わったシナリオ: 1 / 5' in _amd and '`-"甲は本件賃貸借を解除できる〔本件賃貸借〕"` と読んだ）: 成り立つ → 否定が成り立つ **←**' in _amd, _amd[:1500])
check('scenarios --against: 旧い理論にない文言の drop は注にとどめ、新しい主張は一度だけ示す',
      '旧い理論にない文言は飛ばした' in _amd and _amd.count('新だけ: 「$非背信性') == 1)
check('scenarios --against: 条番号（^根拠）が変わっても、ラベルで主張を対応づける',
      '旧だけ' not in _amd and '`!"無断転貸解除"`' in _amd and '旧い理論に対応する原子がない' not in _amd, _amd[-1500:])
_sc = {'name': '新設の事実', 'line': 0, 'head': '', 'lines': [(1, 'drop "甲は転貸を口頭で承諾した"'), (2, 'fact "丙は乙の同居の親族で使用状況は従前と変わらない"'),
                                                       (3, 'expect -"甲は本件賃貸借を解除できる"'), (4, 'expect "非背信性"')]}
_mf3 = _copy.copy(_mf); _mf3.scenarios = [_sc]
_rows3 = _scn.run(_th, _mf3)
_omf3 = _copy.copy(_omf); _omf3.scenarios = [_sc]
_orows3 = {r['sc']['name']: r for r in _scn.run(_oth, _omf3, lenient=True)}
_amd3 = _scn.against_md(_th, _mf3, _rows3, _oth, _omf3, _orows3, 'new.mext', 'old.mext')
check('scenarios --against: 旧い理論にない文言の fact は、旧い理論では効かない事実として飛ばして比べる',
      '旧い理論にはかけられない' not in _amd3 and '成り立つ → 否定が成り立つ **←**' in _amd3, _amd3)
check('scenarios --against: 旧い理論にない原子の期待は、変化に数えない',
      '旧い理論に対応する原子がない（変化に数えない）' in _amd3 and '帰結（中間の主張と期待を含む）が変わったシナリオ: 1 / 1' in _amd3, _amd3)

# --- 衝突の探索（conflicts）
_th = theory(os.path.join(TC, 'open_norms.mext'))
_res = _scn.conflicts(_th)
_un = [(_th.by_id[a].text, sorted(_th.by_id[abs(x)].text for x in u)) for a, u, *_ in _res['unresolved']]
check('conflicts: 優先のない原則と別の主張の衝突を、極小の事実の組で示す',
      _un == [('提供できる〔本件提供〕', ['公益／「人の生命の保護に必要」', '原則／「個人データの第三者提供」'])], str(_un))
_dec = [(_th.by_id[abs(sl)].text, sl > 0, k) for sl, k in _res['unresolved'][0][5]]
check('conflicts: 定めていない候補のうち、一つ定めると衝突が解けるもの（決め手）を示す', _dec == [('同意／「本人の同意」', True, 'pos')], str(_dec))
check('conflicts: 出力に決め手の欄と、三つの分類（原文が開いたままにしているもの）の注がある',
      '決め手になる候補' in _scn.conflicts_md(_th, _res, 'x.mext') and '意図して開いたまま' in _scn.conflicts_md(_th, _res, 'x.mext'))
check('conflicts: 例外で解消される衝突は (a) に出さない', any(k == 'pos' for _, _, k in _res['resolved']), str(_res['resolved']))
check('conflicts: 両立しない要件を持つ主張を、働きえない主張として示す', [d.name for d, _ in _res['dead']] == ['特則'], str(_res['dead']))
check('conflicts: 前提が両立しない例外を、働く場面のない例外として示す', _res['idle_prio'] == [('未成年', '成年', True)], str(_res['idle_prio']))
_th = theory(os.path.join(EX, 'sublease.mext'))
_res = _scn.conflicts(_th)
check('conflicts: 例外の整った例（612 条）では衝突・空の条件・働かない例外がない',
      not _res['unresolved'] and not _res['dead'] and not _res['idle_prio'] and not _res['strict'], str(_res['unresolved']))
_th = theory(os.path.join(EX, 'nixon.mext'))
_res = _scn.conflicts(_th)
check('conflicts: ニクソンの菱形は解消されない衝突として出る', len(_res['unresolved']) >= 1, str(_res['unresolved']))

# --- lint: 循環した定義（$ラベルの輪）
_th = theory(os.path.join(TC, 'cycle_labels.mext'))
_w = [x for x in analysis.lint(_th, core.MextFile(os.path.join(TC, 'cycle_labels.mext')).load()) if x[2] == '循環した定義']
check('lint: 主張どうしが互いを要件にする輪を、循環した定義として示す', len(_w) == 1 and '#甲 [甲]' in _w[0][3] and '丙' not in _w[0][3], str(_w))
_bad = []
for _f in sorted(os.listdir(EX)):
    if _f.endswith('.mext'):
        _p = os.path.join(EX, _f)
        _t = theory(_p)
        if analysis.unfounded_cycles(_t):
            _bad.append(_f)
check('lint: 例には循環した定義がない（言い換え・不成立の規則を誤って輪と数えない）', not _bad, str(_bad))

# --- シナリオの期待の表示: 書いたとおりの文言と、読んだリテラル
_th = theory(os.path.join(EX, 'sublease_scenarios.mext'))
_l = core.lit_from_text(_th, '甲は本件賃貸借を解除できる')
check('scenarios: 期待は書いたとおりに示し、読んだリテラルが違えば添える',
      _scn.expect_cell(_th, '!', _l, '!"甲は本件賃貸借を解除できる"').startswith('`!"甲は本件賃貸借を解除できる"`（`!"甲は本件賃貸借を解除できる〔本件賃貸借〕"` と読んだ')
      and _scn.expect_cell(_th, '-', _l, '-"甲は本件賃貸借を解除できる〔本件賃貸借〕"') == '`-"甲は本件賃貸借を解除できる〔本件賃貸借〕"`',
      _scn.expect_cell(_th, '!', _l, '!"甲は本件賃貸借を解除できる"'))

# --- 構文チェッカ: $ラベル@評価 のエラーは ($ラベル)@評価 を勧める
from mext import matcha_check as _mc
_, _dg, _ = _mc.check_text('#前 <= 本件: (\n    「要件」 <= 事実A\n) >> 前の結論 as 前\n#後 <= 本件: (\n    「受ける」 <= $前@重い評価\n) >> 後の結論 as 後\n')
check('matcha_check: $ラベル@評価 のエラーに ($ラベル)@評価 の書き方を添える', any('($ラベル)@評価' in str(d) for d in _dg), str([str(d) for d in _dg]))
_, _dg, _ = _mc.check_text('#主 <= 本件: (\n    「要件」: ? 問い@足りる: (\n        %定義 <= 事実A\n    )\n) >> 結論\n')
check('matcha_check: ? 論点@評価 のエラーに、後ろの括弧に付ける書き方を添える', any('? 論点: ( … )@評価' in str(d) for d in _dg), str([str(d) for d in _dg]))
_, _dg, _ = _mc.check_text('#前 <= 本件: (\n    「要件」 <= 事実A\n) >> 前の結論 as 前\n#後 <= 本件: (\n    「受ける」 <= ($前)@重い評価\n) >> 後の結論 as 後\n')
check('matcha_check: ($ラベル)@評価 は通る', not [d for d in _dg if d.level == 'error'], str([str(d) for d in _dg]))
# --- 0.9.2: 条文の記事（個人情報保護法 27 条）からの直し
# 規範だけの書き起こし（options: norms-only）では、立証の手段のない要件を警告にしない
with tempfile.TemporaryDirectory() as _d:
    for _f in ('open_norms.matcha', 'open_norms.mext'):
        shutil.copy(os.path.join(TC, _f), _d)
    _p = os.path.join(_d, 'open_norms.mext')
    _mfn = core.MextFile(_p).load()
    _thn, _ = core.build(_mfn)
    _w0 = [x for x in analysis.lint(_thn, _mfn) if x[2] == '立証の手段のない要件']
    _txt = open(_p, encoding='utf-8').read().replace('@mext 1\n', '@mext 1\noptions: norms-only\n', 1)
    open(_p, 'w', encoding='utf-8').write(_txt)
    _mfn = core.MextFile(_p).load()
    _thn, _ = core.build(_mfn)
    _w1 = [x for x in analysis.lint(_thn, _mfn) if x[2] == '立証の手段のない要件']
    check('lint: options: norms-only では、立証の手段のない要件を一行の情報にまとめる',
          len(_w0) >= 4 and all(x[0] == '警告' for x in _w0) and len(_w1) == 1 and _w1[0][0] == '情報', str((_w0, _w1)))
    with contextlib.redirect_stdout(io.StringIO()):
        core.main(['solve', _p, '--no-review'])
    check('solve --no-review は、ほかのオプション（norms-only）を残す', 'norms-only' in core.MextFile(_p).load().options)
# --scenario: summary・sensitivity・connectives
_E = os.path.join(EX, 'sublease_scenarios.mext')
_buf = io.StringIO()
with contextlib.redirect_stdout(_buf):
    core.main(['summary', _E, '--scenario', '承諾も特段の事情もない'])
check('summary --scenario: シナリオの理論で要約する', 'シナリオ「承諾も特段の事情もない」' in _buf.getvalue() and '| 成り立つ' in _buf.getvalue(), _buf.getvalue()[:800])
_mfs, _ths, _ = analysis.load(_E, '承諾も特段の事情もない')
_rows_c = analysis.connective_sensitivity(_ths, _mfs)
check('connectives --scenario: 作り直した理論にも同じシナリオをかける', all('承諾' not in ' '.join(r.get('gained', [])) for r in _rows_c) and len(_rows_c) >= 1)
# [extra] の事実は、原子の種類にかかわらず感度分析の候補（シナリオで足した事実も）
_mfe, _the, _ = analysis.load(os.path.join(TC, 'open_norms.mext'), None)
with tempfile.TemporaryDirectory() as _d:
    for _f in ('open_norms.matcha', 'open_norms.mext'):
        shutil.copy(os.path.join(TC, _f), _d)
    _p = os.path.join(_d, 'open_norms.mext')
    _txt = open(_p, encoding='utf-8').read().replace('[extra]\n', '[extra]\nfact "公益／「人の生命の保護に必要」"\n', 1)
    open(_p, 'w', encoding='utf-8').write(_txt)
    _mfe, _the, _ = analysis.load(_p)
    _c = [c for c in analysis.candidates(_the) if c.kind == 'extra-fact']
    check('sensitivity: [extra] の事実は、要件の文言でも（--facts なしで）候補になる', len(_c) == 1 and '公益' in _c[0].text, str([(c.kind, c.text) for c in analysis.candidates(_the)]))
# シナリオの表の「事実」は、要件の文言で与えた事実も数える
_mfo = core.MextFile(os.path.join(TC, 'open_norms.mext')).load()
_tho, _ = core.build(_mfo)
_mfo.scenarios = [{'name': 's', 'line': 0, 'head': '', 'lines': [(1, 'fact "原則／「個人データの第三者提供」"'), (2, 'fact "同意／「本人の同意」"')]}]
_ro = _scn.run(_tho, _mfo)
check('scenarios: 事実の数に、要件の文言で与えた事実を含める', len(_scn.scenario_facts(_tho, _ro[0]['th'])) == 2)
# conflicts の既定（auto）は、結論とその否定の極小の組がすべて入る大きさ。結論ごとに調べた組を示す
_res = _scn.conflicts(_tho)
check('conflicts: --size auto と、結論ごとの探索の表', _res['auto'] and _res['maxsize'] >= 4 and all(p['checked'] > 0 for p in _res['per'].values())
      and '結論ごとの探索' in _scn.conflicts_md(_tho, _res, 'x.mext'), str(_res['per']))
_res2 = _scn.conflicts(_tho, maxsize=1)
check('conflicts: 上限を超えて一組も調べていない結論を「調べていない」と示す', '**調べていない**' in _scn.conflicts_md(_tho, _res2, 'x.mext'))
# 0.9.3: 互いの !> による優先の循環（preferred Extension がない）
_MX = os.path.join(TC, 'mutual_exc.mext')
_mfx = core.MextFile(_MX).load()
_thx, _ = core.build(_mfx)
_rx = _scn.run(_thx, _mfx)
check('scenarios: preferred がないシナリオは期待を評価せず ✗、「preferred なし」と示す',
      _rx[0]['nopref'] and _rx[0]['expects'][0][3] == 'nopref' and not _rx[0]['expects'][0][4] and not _rx[1]['nopref']
      and 'preferred なし' in _scn.scenarios_md(_thx, _mfx, _rx, _MX))
_resx = _scn.conflicts(_thx)
_mdx = _scn.conflicts_md(_thx, _resx, _MX)
check('conflicts: preferred がない事実の組を (a\'\') に出し、優先の循環を示す',
      len(_resx['nopref']) == 1 and _resx['cycles'] == [('乙', '甲'), ('甲', '乙')] and "(a'')" in _mdx and '甲 > 乙' in _mdx, _mdx[-1500:])
check('lint: 優先の循環を警告する', any(x[2] == '優先の循環' for x in analysis.lint(_thx, _mfx)))
_dx = matcha_check.check_text(open(os.path.join(TC, 'mutual_exc.matcha'), encoding='utf-8').read())[1]
check('構文チェッカ: 互いの !> を、優先の循環として警告する', any(d.level == 'warning' and '優先が循環' in d.msg for d in _dx), str([d.msg for d in _dx]))
check('init --norms-only: ヘッダに options: norms-only を書く', 'norms-only' in _mfx.options)
# 0.9.3: [extra] の規則が否定だけを導く要件は、conflicts の候補に残す。両立しない候補の組は飛ばす
with tempfile.TemporaryDirectory() as _d:
    for _f in ('mutual_exc.matcha', 'mutual_exc.mext'):
        shutil.copy(os.path.join(TC, _f), _d)
    _p = os.path.join(_d, 'mutual_exc.mext')
    _txt = open(_p, encoding='utf-8').read()
    _txt = _txt.replace('[extra]\n', '[extra]\nrule "本人が保証している" -> -"乙／「適格融資である」"\n', 1)
    open(_p, 'w', encoding='utf-8').write(_txt)
    _mfr = core.MextFile(_p).load()
    _thr, _ = core.build(_mfr)
    _lr = _thr.labels  # noqa
    _r_req = core.lit_from_text(_thr, '乙／「適格融資である」')
    check('conflicts: [extra] の規則が否定だけを導く要件も候補に残す', _r_req in _scn.open_leaves(_thr), str(_scn.open_leaves(_thr)))
    _resr = _scn.conflicts(_thr)
    check('conflicts: 候補の事実どうしが規則のもとで両立しない組は飛ばし、(a\') に出さない', not _resr['strict'], str(_resr['strict']))
# 0.9.3: summary --scenario の explain の案内に --scenario を付ける。範囲の行に「分かれるもの」を数える
with tempfile.TemporaryDirectory() as _d:
    for _f in ('mutual_exc.matcha', 'mutual_exc.mext'):
        shutil.copy(os.path.join(TC, _f), _d)
    _p = os.path.join(_d, 'mutual_exc.mext')
    _txt = open(_p, encoding='utf-8').read().replace(' !> $乙', '').replace(' !> $甲', '')
    open(os.path.join(_d, 'mutual_exc.matcha'), 'w', encoding='utf-8').write(
        open(os.path.join(TC, 'mutual_exc.matcha'), encoding='utf-8').read().replace(' !> $乙', '').replace(' !> $甲', ''))
    _mfs2, _ths2, _ = analysis.load(_p, '両方')
    _sm = analysis.summary_md(_ths2, _mfs2, _p)
    check('summary --scenario: explain の案内に --scenario を付ける', "explain mutual_exc.mext --scenario 両方 E" in _sm, _sm[-600:])
    check('summary: 範囲の行に preferred Extension によって分かれるものを数える', '分かれるもの 2 個' in _sm, _sm[:900])
# 0.9.3: [extra] のデフォルトは、感度分析で名前と [extra] で示す
with tempfile.TemporaryDirectory() as _d:
    for _f in ('mutual_exc.matcha', 'mutual_exc.mext'):
        shutil.copy(os.path.join(TC, _f), _d)
    _p = os.path.join(_d, 'mutual_exc.mext')
    _txt = open(_p, encoding='utf-8').read().replace('[extra]\n', '[extra]\ndefault 補い: "本件金額" : "甲／「損失から保護されている」" / "甲／「損失から保護されている」"\n', 1)
    open(_p, 'w', encoding='utf-8').write(_txt)
    _mfd, _thd, _ = analysis.load(_p)
    _cd = [c for c in analysis.candidates(_thd) if c.kind == 'extra']
    check('sensitivity: [extra] のデフォルトを名前と [extra] で示す', len(_cd) == 1 and '[extra]' in analysis.short(_cd[0]) and '補い' in analysis.short(_cd[0]),
          str([analysis.short(c) for c in _cd]))
# 0.10.0: mext points（要点の候補）
from mext import points as _pts
_mfp, _thp, _ = analysis.load(os.path.join(EX, 'nixon.mext'))
_pp, _ip = _pts.collect(_thp, _mfp, 'nixon.mext')
check('points: ニクソンの衝突を一つの候補（影響 大）にまとめる', [(p.kind, p.impact) for p in _pp] == [('conflict', 3)], str([(p.kind, p.impact, p.what) for p in _pp]))
_mfp, _thp, _ = analysis.load(os.path.join(EX, 'sublease.mext'))
_pp, _ = _pts.collect(_thp, _mfp, 'sublease.mext')
check('points: 独立な二つの抗弁で支えた結論には候補がない', not _pp, str([(p.kind, p.what) for p in _pp]))
check('points: 候補がなければ「候補なし」と書く', '候補なし' in _pts.points_md(_thp, _mfp, 'sublease.mext', _pp, _ip))
_mfp, _thp, _ = analysis.load(os.path.join(EX, 'tweety.mext'))
_pp, _ = _pts.collect(_thp, _mfp, 'tweety.mext')
check('points: 信憑的にも外れた予測（[claimed]）だけを論証の飛躍の候補にする', [p.where for p in _pp if p.kind == 'leap'] == ['[claimed] B'], str([(p.kind, p.where) for p in _pp]))
with tempfile.TemporaryDirectory() as _d:
    for _f in ('mutual_exc.matcha', 'mutual_exc.mext'):
        shutil.copy(os.path.join(TC, _f), _d)
    _p = os.path.join(_d, 'mutual_exc.mext')
    _mfp, _thp, _ = analysis.load(_p)
    _pp, _ = _pts.collect(_thp, _mfp, _p)
    check('points: 規範だけの書き起こしでは、書かれた事実のもとで導けない結論を飛躍としない', not [p for p in _pp if p.kind == 'leap'], str([(p.kind, p.what) for p in _pp]))
    check('points: 事実を開くと preferred のなくなる組（優先の循環）を衝突の候補にする', any(p.kind == 'conflict' for p in _pp), str([(p.kind, p.what) for p in _pp]))
    _o = io.StringIO()
    with contextlib.redirect_stdout(_o):
        core.main(['points', _p, '--scenario', '両方'])
    check('points --scenario: シナリオの事実を補った前提として扱わない', '補った前提しだい' not in _o.getvalue() and 'シナリオ「両方」' in _o.getvalue(), _o.getvalue()[:1500])
# 0.10.2: handoff（compare-theory-path, week-1215）への対応
with tempfile.TemporaryDirectory() as _d:
    _cwd = os.getcwd()
    os.makedirs(os.path.join(_d, 'claude'))
    shutil.copy(os.path.join(EX, 'theft.matcha'), os.path.join(_d, 'x.matcha'))
    shutil.copy(os.path.join(EX, 'tweety.matcha'), os.path.join(_d, 'claude', 'x.matcha'))
    try:
        os.chdir(_d)
        with contextlib.redirect_stdout(io.StringIO()):
            core.main(['init', 'x.matcha', '--solve'])
            core.main(['init', os.path.join('claude', 'x.matcha'), '--solve'])
        _mfa = core.MextFile(os.path.join('claude', 'x.mext')).load()
        check('theory: は .mext のあるディレクトリから解決する（今いるディレクトリの同名のファイルを読まない）',
              _mfa.theory_files() == [os.path.normpath(os.path.join(_d, 'claude', 'x.matcha'))], str(_mfa.theory_files()))
        check('source: の sha256 が合えば不一致なし', not _mfa.source_mismatches(), str(_mfa.source_mismatches()))
        shutil.copy(os.path.join(EX, 'nixon.matcha'), os.path.join(_d, 'x.matcha'))
        check('source: の sha256 が合わない theory を見つける', [r for r, _ in core.MextFile('x.mext').load().source_mismatches()] == ['x.matcha'])
        from mext import compare as _cmp
        _md = _cmp.compare_md(_cmp.Reading(os.path.join('claude', 'x.mext')), _cmp.Reading('x.mext'))
        check('compare: 同じ名前の二つの読みを相対パスで見分ける', 'A = claude/x.mext、B = x.mext' in _md, _md[:200])
        # init は既存の .mext の [ai] などを引き継ぐ
        shutil.copy(os.path.join(EX, 'sublease.matcha'), _d)
        shutil.copy(os.path.join(EX, 'sublease_scenarios.mext'), _d)
        _before = open('sublease_scenarios.mext', encoding='utf-8').read()
        with contextlib.redirect_stdout(io.StringIO()):
            core.main(['init', 'sublease.matcha', '-o', 'sublease_scenarios.mext', '--solve'])
        check('init: 既存の .mext の [ai]・[extra]・[claimed]・[scenario] を引き継ぐ',
              open('sublease_scenarios.mext', encoding='utf-8').read() == _before)
        # シナリオの名前
        _mfs = core.MextFile('sublease_scenarios.mext').load()
        check('空白のないシナリオの名前には注意を出さない', not _mfs.notes, str(_mfs.notes))
        open('sp.mext', 'w', encoding='utf-8').write(open('sublease_scenarios.mext', encoding='utf-8').read()
                                                     .replace('[scenario 承諾だけある]', '[scenario c 承諾+だけ]').replace('[scenario 原文の事例]', '[scenario c_承諾_だけ]'))
        _mfs = core.MextFile('sp.mext').load()
        check('シナリオの名前の空白と、ファイル名の重なりに注意を出す（audit の ✗ にしない）',
              len(_mfs.notes) == 2 and not _mfs.errs and '同じ c_承諾_だけ' in _mfs.notes[0], str(_mfs.notes + _mfs.errs))
        check('シナリオの名前のファイル名', core.scenario_slug('c 引受+手段なし') == 'c_引受_手段なし', core.scenario_slug('c 引受+手段なし'))
        # same に複数の別名
        _ai = core.AIDirectives(); _e = []
        core.parse_ai_line('same "A" "B" "C" ; 理由', _ai, 1, _e)
        check('same: 一行に複数の別名', not _e and _ai.same == {'B': 'A', 'C': 'A'}, str(_e) + str(_ai.same))
        # シナリオの事実の評価
        _t = open('sublease_scenarios.mext', encoding='utf-8').read().replace('[scenario 承諾だけある]', """[scenario 甥]
drop "丙は乙の同居の親族で使用状況は従前と変わらない"
drop "甲は転貸を口頭で承諾した"
fact "丙は乙の同居の甥で店を手伝うだけ@特段の事情にあたる" -> "非背信性／%賃貸人に対する背信的行為と認めるに足りない特段の事情"
expect -"甲は本件賃貸借を解除できる"

[scenario 承諾だけある]""").replace('[ai]\n', '[ai]\nreview "丙は乙の同居の甥で店を手伝うだけ@特段の事情にあたる" reject ; 甥は同居の親族とはいえない\nsupplied "甲は本件賃貸借を解除できる" ; 試験\n', 1)
        open('sc_eval.mext', 'w', encoding='utf-8').write(_t)
        _mfe, _the, _ = analysis.load('sc_eval.mext')
        check('シナリオの事実の評価に review が効く（[ai] の文言が見当たらない、にならない）', not _mfe.errs and _the.eval_status.get('丙は乙の同居の甥で店を手伝うだけ@特段の事情にあたる') == 'reject', str(_mfe.errs))
        from mext import scenarios as _scn2
        _r = {r['sc']['name']: r for r in _scn2.run(_the, _mfe)}
        check('シナリオの事実の評価を reject すると、その事例の結論が変わる', not _r['甥']['expects'][0][4], str(_r['甥']['expects']))
        _t2 = _t.replace(' reject ; 甥は', ' ok ; 甥は')
        open('sc_eval.mext', 'w', encoding='utf-8').write(_t2)
        _mfe, _the, _ = analysis.load('sc_eval.mext')
        _r = {r['sc']['name']: r for r in _scn2.run(_the, _mfe)}
        check('シナリオの事実の評価が ok なら、要件を満たす', _r['甥']['expects'][0][4] and not _r['甥']['errs'], str(_r['甥']))
        _sc_th = core.scenario_theory(_mfe, _the, '甥')
        check('シナリオの事実の評価は感度分析の候補になる', any(c.kind == 'eval' and '甥' in c.text for c in analysis.candidates(_sc_th)))
        analysis.mark_supplied(_the, analysis.candidates(_the))
        check('supplied に結論の文言を書くと、その旨を示す', '結論の文言' in analysis.supplied_unresolved_text(_the), analysis.supplied_unresolved_text(_the))
        # points --against（読みしだい）
        open('sc_alt.mext', 'w', encoding='utf-8').write(_t)      # 別の読み: 甥の評価を reject
        _o = io.StringIO()
        with contextlib.redirect_stdout(_o), contextlib.redirect_stderr(io.StringIO()):
            core.main(['points', 'sc_eval.mext', '--against', 'sc_alt.mext', '--no-conflicts'])
        check('points --against: 別の読みで最終的な結論が変わる事例を「読みしだい」の候補にする',
              '| 読みしだい |' in _o.getvalue() and '事例「甥」' in _o.getvalue() and '最終的な結論が変わる事例 1 個' in _o.getvalue(), _o.getvalue()[:2500])
        # 成り立たない最終的な結論の explain（handoff 2026-12-20 explain-unsatisfied）
        open('unsat.matcha', 'w', encoding='utf-8').write("""#甲 <= 本件: (
    %要件甲 <= (事実一)@評価一 | (事実二)@評価二
) >> 甲が成り立つ as 甲

#乙 <= 本件: (
    $甲
) >> 乙が成り立つ as 乙

#丙 <= 本件: (
    $乙
) >> 丙が成り立つ as 丙
""")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            core.main(['init', 'unsat.matcha', '--solve'])
        _u = open('unsat.mext', encoding='utf-8').read().replace('[ai]\n', '[ai]\nreview "@評価一" reject\nreview "@評価二" reject\ndistinct "（事実一）@評価一" "丙が成り立つ〔本件〕"\n', 1)
        open('unsat.mext', 'w', encoding='utf-8').write(_u)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            core.main(['solve', 'unsat.mext'])
        _o = io.StringIO()
        with contextlib.redirect_stdout(_o), contextlib.redirect_stderr(io.StringIO()):
            core.main(['summary', 'unsat.mext'])
        check('summary: 成り立たない最終的な結論の explain を「成り立たない理由をたどる」に並べる',
              '## 成り立たない理由をたどる' in _o.getvalue() and 'explain unsat.mext E1 "丙が成り立つ' in _o.getvalue(), _o.getvalue()[-1500:])
        check('summary: concern / distinct の当たらない文言が reject した評価なら、そう添える',
              '「（事実一）@評価一」（reject した評価' in _o.getvalue() and '「丙が成り立つ〔本件〕」（結論の文言' in _o.getvalue(), _o.getvalue()[-1500:])
        _o = io.StringIO()
        with contextlib.redirect_stdout(_o), contextlib.redirect_stderr(io.StringIO()):
            core.main(['explain', 'unsat.mext', 'E1', '丙が成り立つ〔本件〕'])
        check('explain: 成り立たない理由は既定で reject の行まで届く',
              _o.getvalue().count('棄却された（reject）') == 2 and '深さの上限' not in _o.getvalue(), _o.getvalue())
        _o = io.StringIO()
        with contextlib.redirect_stdout(_o), contextlib.redirect_stderr(io.StringIO()):
            core.main(['explain', 'unsat.mext', 'E1', '丙が成り立つ〔本件〕', '--depth', '4'])
        check('explain: --depth を指定すると従来どおり打ち切り、--depth の案内を添える', '--depth を大きくすると' in _o.getvalue(), _o.getvalue())
    finally:
        os.chdir(_cwd)

# --- 同じ問いへの答えの一覧、択一（:: 択一 / :: exclusive）（0.11.0）
with tempfile.TemporaryDirectory() as _d:
    for _x in ('rival_answers.matcha', 'rival_answers.mext'):
        shutil.copy(os.path.join(EX, _x), _d)
    for _x in ('rival_en.matcha', 'rival_en.mext'):
        shutil.copy(os.path.join(TC, _x), _d)
    _mx = os.path.join(_d, 'rival_answers.mext')

    def _run(*a):
        o = io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(io.StringIO()):
            core.main(list(a))
        return o.getvalue()
    _s = _run('summary', _mx)
    check('summary: 同じ文言の論点を一つの問いにまとめ、Extension ごとに採られた・退けられたを示す',
          _s.count('### ? もとの船と同じ船であるとは、どういうことか') == 1
          and '| 連続型 | %途切れなく船として在りつづけていること | もとの船は、修理を続けた船である〔もとの船〕 | 採られた | 退けられた |' in _s
          and '〔もとの船〕 | 退けられた | 採られた |' in _s and '〔もとの船〕 | 採られた | 採られた |' in _s, _s)
    check('summary: 退けられた答えの論点に、その答えを使う主張が退けられる Extension を添える',
          'この答えを使う主張「材料型」は E1 で退けられる' in _s and '主張「登録型」は' not in _s, _s)
    check('summary: 結論が分かれるのが択一の宣言のためなら、そう注記する', '**分かれるのは択一の宣言（p10）のため**' in _s, _s)
    _th = theory(_mx)
    check('択一: 並べた主張の結論も最終的な結論のまま', len(core.final_conclusions(_th)) == 3)
    check('択一: 並んだ主張の結論には対立があると数え、並ばない主張は数えない',
          [core.opposed(_th, core.lit_from_text(_th, t)) for t in ('もとの船は、修理を続けた船である', '港の登録の上では、修理を続けた船をもとの船として扱う')] == [True, False])
    check('conflicts: 択一の主張どうしの衝突を見つける', '#連続型 [連続型] | 「修理' in _run('conflicts', _mx))
    check('points: 択一で分かれる結論の攻めどころは宣言を指す', '答えを択一とする宣言（「択一 $連続型 | $材料型」）' in _run('points', _mx).replace('\\|', '|'))
    check('lint: 択一に並べた主張は行き止まりに数えない', '連続型' not in ''.join(l for l in _run('lint', _mx).splitlines() if '行き止まり' in l))
    _src = open(os.path.join(_d, 'rival_answers.matcha'), encoding='utf-8').read()

    def _variant(name, matcha, ai='', extra=''):
        open(os.path.join(_d, name + '.matcha'), 'w', encoding='utf-8').write(matcha)
        f = os.path.join(_d, name + '.mext')
        _run('init', os.path.join(_d, name + '.matcha'), '-o', f)
        s = open(f, encoding='utf-8').read().replace('[ai]\n', '[ai]\n' + ai, 1).replace('[extra]\n', '[extra]\n' + extra, 1)
        open(f, 'w', encoding='utf-8').write(s)
        _run('solve', f)
        return f
    _none = _src.replace(':: 択一 $連続型 | $材料型\n', '')
    _f0 = _variant('none', _none)
    _s = _run('summary', _f0)
    check('択一がなければ、両立する答えは一緒に採られる', 'Extension 1 個' in _s and '択一の宣言はない' in _s and '退けられた |' not in _s, _s)

    def _exts(f):
        t = theory(f)
        lits = [k for k, x in t.atoms.items() if x.kind in ('claim', 'concl')]
        return {frozenset(t.lit_text(l) for l in E if t.lit_text(l).lstrip('¬') in lits) for E in core.solve(t)[0]}
    _f1 = _variant('extra', _none, extra='択一 "連続型" | "材料型"  ; 原文にない\n')
    _f2 = _variant('rules', _none, extra='rule "連続型" -> -"材料型"\nrule "材料型" -> -"連続型"\n')
    check('択一: Matcha の宣言・[extra] の宣言・対ごとの規則は、同じ Extension になる', _exts(_mx) == _exts(_f1) == _exts(_f2) and len(_exts(_mx)) == 2)
    check('[extra] の択一は、補った前提と示す', '（[extra]。補った前提）' in _run('summary', _f1))
    _f3 = _variant('en', _none, extra='exclusive "連続型" | "材料型"\n')
    check('[extra] exclusive は択一と同じ', _exts(_f3) == _exts(_mx))
    for _w in ('択一 $連続型 | $材料型', 'exclusive $連続型 | $材料型'):
        _f4 = _variant('sup', _src, ai=f'supplied "{_w}"  ; 原文は一隻だけとは言っていない\n')
        _t4 = theory(_f4)
        _c4 = [c for c in analysis.candidates(_t4) if c.kind == 'exclusive']
        check(f'択一の宣言は supplied と記録できる（{_w.split()[0]}）', len(_c4) == 1 and _c4[0].supplied and not _t4.supplied_unresolved
              and '。補った前提）' in _run('summary', _f4))
    _f5 = _variant('bad', _none, extra='択一 "連続型" | "もとの船は、古い板を組み直した船である"\n')
    _m5 = core.MextFile(_f5).load()
    core.build(_m5)
    check('[extra] の択一に主張でないものを並べるとエラー', any('主張' in e for e in _m5.errs), str(_m5.errs))
    _s = _run('diff', _f0, _mx)
    check('diff: 択一の宣言の増減を示す', '## 択一の宣言' in _s and '＋ 択一 $連続型 | $材料型' in _s, _s)
    try:
        _s = _run('summary', os.path.join(_d, 'rival_en.mext'), '--lang', 'en')
        check('英語: :: exclusive と :: priority が効き、優先される答えだけが採られる',
              '2 Extension(s) (1 preferred)' in _s and '| material | %being made of the original planks' in _s and '| defeated |' in _s
              and 'Declared exclusive: “exclusive $material | $continuity”' in _s, _s)
    finally:
        core.set_lang('ja')

# --- フレーム: mext frames と explain・summary の --frame（0.13.0）
with tempfile.TemporaryDirectory() as _d:
    def _run(*a):
        o = io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(io.StringIO()):
            try:
                rc = core.main(list(a))
            except SystemExit as e:
                rc = e.code
        return rc, o.getvalue()

    def _mk(name, src, ai='', tail=''):
        open(os.path.join(_d, name + '.matcha'), 'w', encoding='utf-8').write(src)
        f = os.path.join(_d, name + '.mext')
        open(f, 'w', encoding='utf-8').write(f'@mext 1\ntheory: {name}.matcha\n\n[ai]\n{ai}\n{tail}')
        return f

    def _ans(label, q_, norm, concl, tail=''):
        return f'#{label}の答え <= 甲: (\n    ? {q_}\n      ~> {label}の理由\n      => %{norm}\n        <= {label}の事実@{label}の評価\n) >> {concl} as {label}{tail}\n\n'
    # 二つの問い。問い一は A | B（B が A に優先）、問い二は C | D。まとめ は A と C、または B と D で成り立つ。総合は A と B の両方が要る
    _src = (_ans('A', '問い一', '規範A', '結論A') + _ans('B', '問い一', '規範B', '結論B')
            + _ans('C', '問い二', '規範C', '結論C') + _ans('D', '問い二', '規範D', '結論D')
            + '#まとめ <= 甲: (\n    %組 <= (($A & $C) | ($B & $D))@組の評価\n) >> まとめの結論 as まとめ\n\n'
            + '#総合 <= 甲: (\n    $A\n    $B\n) >> 総合の結論 as 総合\n\n')
    _f = _mk('two', _src)
    check('frames の試験の理論に構文の指摘がない', not core.mc.check_text(_src)[1], str(core.mc.check_text(_src)[1]))
    _rc, _s = _run('frames', _f)
    check('frames: 問いごとに一つずつ固定した結論を並べる', _rc == 0 and '## ? 問い一' in _s and '## ? 問い二' in _s
          and '| まとめの結論〔甲〕 | 成り立つ | 成り立つ | 成り立つ | どのフレームでも成り立つ |' in _s, _s)
    check('frames: 一つの答えだけでは成り立たない結論を示す', '| 総合の結論〔甲〕 | 成り立つ | 成り立たない | 成り立たない | **一つの答えだけでは成り立たない**' in _s, _s)
    _rc, _s = _run('frames', _f, '--frame', 'A')
    check('frames --frame: 先に固定した問いを除いて、残りの問いのフレームを並べる', '## ? 問い一' not in _s and '先に固定したフレーム: 「A」' in _s
          and '| まとめの結論〔甲〕 | 成り立つ | 成り立つ | 成り立たない | F3 でだけ成り立つ |' in _s and '--frame A --frame C' in _s, _s)
    _rc, _s = _run('explain', _f, 'E1', 'まとめの結論', '--frame', 'A', '--frame', 'F4')
    check('explain --frame: 番号とラベルを重ねられ、採らない答えを理由として示す（否定とは言わない）',
          _rc == 0 and 'フレーム: 「A」、「D」' in _s and '「? 問い一」への答えとして、このフレーム（A, D）では採らない' in _s and '理由: 否定' not in _s, _s)
    _s = _run('explain', _f, 'E1', '結論B', '--frame', 'A')[1]
    check('explain --frame: 採らない主張の結論も、規則がないのではなくフレームのためと示す', 'このフレーム（A）では採らない主張のもの' in _s and '規則・デフォルトがない' not in _s, _s)
    check('explain: --frame がなければ、フレームの行は出ない', 'フレーム' not in _run('explain', _f, 'E1', '結論B')[1])
    check('--frame: 同じ問いへの二つの答えは一緒に選べない', '一緒には選べません' in str(_run('explain', _f, 'E1', '結論B', '--frame', 'A', '--frame', 'B')[0]))
    check('--frame: ないフレームは、あるものを挙げて止まる', 'F1 A, F2 B, F3 C, F4 D' in str(_run('summary', _f, '--frame', 'E')[0]))
    _s = _run('summary', _f, '--frame', 'B')[1]
    check('summary --frame: 見出しの次にフレームを書き、採らない答えを退けられたと分け、導出のコマンドに --frame を付ける',
          _s.split('\n')[2].startswith('（フレーム: 「B」') and '採らない（フレームの外）' in _s and '退けられた |' not in _s and 'two.mext --frame B E1' in _s, _s)
    _th0 = theory(_f)
    _n0 = (len(_th0.defaults), core.solve(_th0)[0])
    _run('frames', _f)
    core.frames_module().frame_theory(_th0, ['A'])
    check('frame_theory: もとの理論を変えない', (len(_th0.defaults), core.solve(_th0)[0]) == _n0 and not hasattr(_th0, 'frame_out'))

    # 不成立の主張からの結論は、フレームで採らないときに働き出さない
    _f = _mk('fail', _ans('A', '問い一', '規範A', '結論A')
             + '!#Bの答え <= 甲: (\n    ? 問い一\n      ~> Bの理由\n      => !%規範B\n        <= Bの事実@Bの評価\n) >> Bが不成立なので出る結論 as B\n')
    _t = theory(_f)
    _l = core.lit_from_text(_t, 'Bが不成立なので出る結論')
    _ft = core.frames_module().frame_theory(_t, ['A'])
    check('フレームで採らない主張は、不成立とは読まない', _l in analysis.consequences(_t)[0] and _l not in analysis.consequences(_ft)[1])

    # 番号と同じ綴りのラベルは、ラベルを先に見る
    _f = _mk('lab', _ans('F2', '問い一', '規範A', '結論A') + _ans('F1', '問い一', '規範B', '結論B'))
    check('--frame: ラベルを番号より先に見る', core.frames_module().frame_theory(theory(_f), ['F1']).frame_names == ['F1'])

    # 優先で負けた答えに立つ。シナリオとも一緒に使える。補った前提の記録は、フレームの外でも「当たらない」と言わない
    _src = _ans('A', '問い一', '規範A', '結論') + _ans('B', '問い一', '規範B', 'not 結論', ' !> $A')
    _f = _mk('win', _src, 'supplied "結論B"\n' if False else 'supplied "Bの理由"\nsupplied "B"\n', '[scenario no-a]\ndrop "Aの事実"\n')
    _rc, _s = _run('frames', _f)
    check('frames: 優先で負けた答えも、そのフレームでは成り立つ', '| ¬結論〔甲〕 | 成り立つ | 否定が成り立つ | 成り立つ |' in _s or '| ¬結論〔甲〕 | 成り立つ | 成り立たない | 成り立つ |' in _s, _s)
    check('--frame と --scenario を一緒に使える', '含まれない' not in _run('explain', _f, 'E1', '結論', '--frame', 'A')[1]
          and '含まれない' in _run('explain', _f, 'E1', '結論', '--frame', 'A', '--scenario', 'no-a')[1]
          and '--scenario no-a --frame A' in _run('summary', _f, '--frame', 'A', '--scenario', 'no-a')[1])
    _s = _run('summary', _f, '--frame', 'A')[1]
    check('summary --frame: 採らない答えに付けた supplied は、フレームの外にあると添える', 'このフレームでは採らない答えの主張' in _s and '当たらなかった文言' not in _run('summary', _f)[1], _s)
    _rc, _s = _run('frames', os.path.join(EX, 'nixon.mext'))
    check('frames: 同じ文言の論点がなければ、その旨を出して終了コード 1', _rc == 1 and 'フレームに立てられる問いがありません' in _s)
    _s = _run('summary', os.path.join(EX, 'rival_answers.mext'), '--frame', '連続型')[1]
    check('summary --frame: 相手のいなくなった択一は、対立に数えない', '| もとの船は、修理を続けた船である〔もとの船〕 | 成り立つ（懐疑的） | **なし** |' in _s, _s)
    try:
        _s = _run('frames', os.path.join(TC, 'rival_en.mext'), '--lang', 'en')[1]
        check('英語: frames の出力に日本語が混ざらない', '# Frames:' in _s and not re.search(r'[ぁ-んァ-ヶ一-龥]', _s), _s)
        _s = _run('explain', os.path.join(TC, 'rival_en.mext'), 'E1', 'material', '--frame', 'continuity', '--lang', 'en')[1]
        check('英語: explain --frame', 'not adopted in this frame (continuity)' in _s and not re.search(r'[ぁ-んァ-ヶ一-龥]', _s), _s)
    finally:
        core.set_lang('ja')

# --- 見方の宣言: ? 問い: ( $甲 & not $乙 )@評価 as 名前（0.16.0。mext-examples からの依頼）
with tempfile.TemporaryDirectory() as _d:
    def _run(*a):
        o = io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(io.StringIO()):
            try:
                rc = core.main(list(a))
            except SystemExit as e:
                rc, _ = e.code, o.write(str(e.code))
        return rc, o.getvalue()

    def _mk(name, src, ai='', tail=''):
        open(os.path.join(_d, name + '.matcha'), 'w', encoding='utf-8').write(src)
        f = os.path.join(_d, name + '.mext')
        open(f, 'w', encoding='utf-8').write(f'@mext 1\ntheory: {name}.matcha\n\n[ai]\n{ai}\n{tail}')
        return f

    def _ans(label, q_, concl, name=''):
        return f'#{label}説 <= 事案: (\n    ? {q_}{name}\n      => %規範{label}\n        <= 事実{label}@評価{label}\n) >> {concl} as {label}\n\n'
    _base = (_ans('A', '許されるか', '許される', ' as 甲の答え') + _ans('B', '許されるか', 'not 許される') + _ans('C', '許されるか', '条件つきで許される')
             + _ans('P', '争えるか', '争える') + _ans('Q', '争えるか', 'not 争える') + '#利益説 <= 事案: (\n    %利益 <= 事実R@評価R\n) >> 利益がある as R\n\n')

    def _msgs(src, level='error'):
        return [str(d) for d in core.mc.check_text(_base + src)[1] if d.level == level]

    def _view(src, name):
        t = theory(_mk('v', _base + src))
        v = next(v for v in t.views if v['name'] == name)
        ft = core.frames_module().frame_theory(t, [name])
        nm = lambda ls: {analysis.owner_name(t, o) for o in ls}
        return nm(v['take']), nm(v['drop']), nm(ft.frame_out)
    # 書き方: & でも改行でも、not でも ! でも、答えの名前でも同じ
    for _s in ('? 許されるか: ( not $A & not $B & $C )@丁から見て足りる as E\n', '? 許されるか: (\n    not $甲の答え\n    !$B\n    $C\n)@丁から見て足りる as E\n',
               '? 許されるか: ( not $A & !$B & $C ) as E\n', ':: 見方\n    ? 許されるか: ( not $A & not $B & $C )@x as E\n'):
        check('見方の宣言: 書き方の違いで中身が変わらない', not core.mc.check_text(_base + _s)[1] and _view(_s, 'E') == ({'C'}, {'A', 'B'}, {'A', 'B'}), _s + str(core.mc.check_text(_base + _s)[1]))
    check('見方: 挙げた答えの問いの、ほかの答えも外す', _view('? 許されるか: ( $C )@x as E\n', 'E') == ({'C'}, set(), {'A', 'B'}))
    check('見方: 同じ問いの二つの答えを一緒に採れる', _view('? 許されるか: ( $B & $C )@x as E\n', 'E')[2] == {'A'})
    check('見方: not だけなら、挙げたものだけを外す', _view('? 許されるか: ( not $A & not $R )@x as E\n', 'E') == (set(), {'A', 'R'}, {'A', 'R'}))
    # 積み重ね
    _e = '? 許されるか: ( $C )@x as E\n'
    check('見方の積み重ね: 二つの問いの見方を足し合わせる', _view(_e + '? 争えるか: ( $P )@x as F\n? 両方: ( $E & $F )@x as G\n', 'G') == ({'C', 'P'}, set(), {'A', 'B', 'Q'}))
    check('見方の積み重ね: 足した答えは、参照先の答えと一緒に採る（ほかの答えを外すのは足し合わせた後）', _view(_e + '? 許されるか: ( $E & $B )@x as G\n', 'G')[2] == {'A'})
    check('見方の積み重ね: 直接書いた行が参照先に勝つ', _view(_e + '? 許されるか: ( $E & not $C & $B )@x as G\n', 'G') == ({'B'}, {'C'}, {'A', 'C'}))
    check('見方の積み重ね: 後に書いた見方も、二段の参照も引ける', _view('? 両方: ( $F & $P )@x as G\n? 許されるか: ( $E & not $R )@x as F\n' + _e, 'G') == ({'C', 'P'}, {'R'}, {'A', 'B', 'Q', 'R'}))
    _x = _e + '? 許されるか: ( not $C )@x as F\n'
    check('見方の積み重ね: 参照先どうしが食い違えばエラー', any('食い違っています' in m for m in _msgs(_x + '? 両方: ( $E & $F )@x as G\n')))
    check('見方の積み重ね: 食い違いは、直接書けば決まる', not _msgs(_x + '? 両方: ( $E & $F & $C )@x as G\n') and _view(_x + '? 両方: ( $E & $F & $C )@x as G\n', 'G')[0] == {'C'})
    # 間違った書き方
    for _s, _w in (('? 許されるか: ( $E & $C )@x as E\n', '循環'), ('? 甲: ( $F )@x as E\n? 乙: ( $E )@x as F\n', '循環'), (_e + '? 許されるか: ( not $E )@x as F\n', 'not は付けられません'),
                   ('? 許されるか: ( not $A, not $B, $C )@x as E\n', '& か改行'), ('? 許されるか: ( $A | $B )@x as E\n', '& か改行'), ('? 許されるか: ( $A & not $甲の答え )@x as E\n', '両方に'),
                   ('? 許されるか: ( $R )@x as E\n', 'どの問い'), ('? 許されるか: ( not $Z )@x as E\n', '定義されていません'), ('? 許されるか: ( $C )@x as A\n', '重複'),
                   (_e + '#後 <= 事案: (\n    $E\n) >> 後の結論 as Z\n', '見方の名前なので'), (_e + ':: 優先 $E > $A\n', '見方の名前なので'),
                   (_e + '#後 <= 事案: (\n    %要件 <= 事実@評価\n) >> 後の結論 as Z !> $E\n', '見方の名前なので')):
        check('見方の誤り: ' + _w, any(_w in m for m in _msgs(_s)), _s + str(_msgs(_s)))
    check('見方の中の事実の名前は挙げられない', any('見方に挙げられるのは' in m for m in _msgs('#後 <= 事案: (\n    %要件 <= 事実@評価 as 事\n) >> 後の結論\n? 許されるか: ( $事 )@x as E\n')))
    check('警告: as のない not つきの並びと、要件の文言に混じった $ラベル', any('as 名前' in m for m in _msgs('? 許されるか: ( !$A & $C )@x\n', 'warning'))
          and any('文字として' in m for m in _msgs('#後 <= 事案: (\n    not $A\n    %要件 <= 事実@評価\n) >> 後の結論\n', 'warning')))
    _t = theory(_mk('v', _base + '? 許されるか: ( $C )@x\n'))
    check('as のない外側の論点は、今までどおり理論に入る', not _t.views and any(x['key'] == '? 許されるか' for x in _t.issue_status))
    # 理論は、見方の宣言の有無で変わらない
    _g = _e + '? 争えるか: ( $E & $P & not $R )@丁から見て足りる as G\n'
    _t0, _t1 = theory(_mk('n', _base)), theory(_mk('v', _base + _g))
    check('見方の宣言は、原子も規則もデフォルトも最終的な結論も変えない', list(_t0.atoms) == list(_t1.atoms) and len(_t0.rules) == len(_t1.rules) and list(_t0.defaults) == list(_t1.defaults)
          and core.final_conclusions(_t0) == core.final_conclusions(_t1) and core.solve(_t0)[0] == core.solve(_t1)[0])
    _f = _mk('v', _base + _g, 'review "G" doubtful ; 丁の文章にはない\n')
    _mf, _t, _ = analysis.load(_f)
    check('見方の並びは、結び方の候補にならない', len(analysis.connective_groups(_t)) == len(analysis.connective_groups(_t0)))
    check('見方の審査: 名前で引け、効いていない [ai] とは言わない', [v['review'] for v in _t.views] == [None, 'doubtful'] and not _mf.errs, str(_mf.errs))
    check('見方の審査: 名前@評価 でも引ける', theory(_mk('v2', _base + _g, 'review "G@丁から見て足りる" ok\n')).views[1]['review'] == 'ok')
    check('audit: 未審査の見方を挙げる', any('見方' in i and ok == 'ng' and '「E」' in m and '「G」' not in m for ok, i, m in analysis.audit(_f)))
    _rc, _s = _run('frames', _f)
    check('frames: 書かれた見方の表を、展開した一覧で出す', _rc == 0 and '| G | ? 争えるか | 「C」、「P」 | 「R」 | 「A」、「B」、「Q」 | @丁から見て足りる 〔doubtful〕 |' in _s and 'F1 甲の答え（A）' in _s, _s)
    check('frames: 固定しない結論と見方ごとの結論を並べる', '| 利益がある〔事案〕 | 成り立つ | 成り立つ | 成り立たない |' in _s, _s)
    _s = _run('summary', _f, '--frame', 'G')[1]
    check('summary --frame 見方: 中身と疑わしい審査を見出しに出し、コマンドに見方の名前を付ける', '見方 「G」: 採る' in _s and '〔doubtful〕' in _s.split('\n')[2] and '--frame G E1' in _s, _s)
    check('explain --frame 見方: not で挙げた主張と、同じ問いのほかの答えを分ける', '見方が「採らない」と挙げた' in _run('explain', _f, 'E1', '利益がある', '--frame', 'G')[1]
          and '「? 許されるか」への答えとして' in _run('explain', _f, 'E1', '許される', '--frame', 'G')[1])
    check('--frame: 主張の中の答えの名前で選べる', core.frames_module().frame_theory(_t, ['甲の答え']).frame_names == ['A'])
    check('--frame: 見方とほかの問いのフレームを重ねられる', len(core.frames_module().frame_theory(_t, ['E', 'Q']).frame_out) == 3)
    check('--frame: 食い違う見方とフレームは一緒に選べない', '一緒には選べません' in _run('summary', _f, '--frame', 'E', '--frame', 'A')[1] and '一緒には選べません' in _run('summary', _f, '--frame', 'G', '--frame', 'R')[1] + _run('summary', _mk('w', _base + '? x: ( not $A )@x as N\n'), '--frame', 'N', '--frame', 'A')[1])
    _f = _mk('late', _base.replace('事実B@評価B', '事実B@評価B as 乙の答え'))
    check('--frame: 事実に付いた名前なら、正しい位置を案内する', '? 問い as 名前' in _run('summary', _f, '--frame', '乙の答え')[1])
    # 知らせること
    _f = _mk('fail', _base.replace('%規範C\n        <= 事実C@評価C', '%規範C\n        <= 事実C@評価C\n    $A') + '? 許されるか: ( $C )@x as E\n? 許されるか: ( not $A & not $B & not $C )@x as N\n')
    _s = _run('frames', _f)[1]
    check('frames: 採ると挙げた主張が成り立たない見方と、答えが残らない見方を知らせる', '採ると挙げた主張「C」が、この見方では成り立たない' in _s and '採る答えが一つも残らない' in _s, _s)
    _f = _mk('only', '#単独 <= 事案: (\n    %要件 <= 事実@評価\n) >> 結論 as 単\n? 問い: ( not $単 )@x as E\n')
    _rc, _s = _run('frames', _f)
    check('frames: 二つ以上の答えのある問いがなくても、見方があれば出す', _rc == 0 and '| E |' in _s, _s)
    # シナリオと掛け合わせる・版の差分・複数のファイル
    _f = _mk('sc', _base + _g, '', '[scenario 事例1]\ndrop "事実C"\n')
    check('見方とシナリオを掛け合わせる', 'は、この見方では' in _run('frames', _f, '--scenario', '事例1')[1].replace('が、この', 'は、この') and '--scenario 事例1 --frame G' in _run('summary', _f, '--scenario', '事例1', '--frame', 'G')[1])
    check('diff: 見方の変化を出す', '「G」: （なし） → 採る' in _run('diff', _mk('n', _base), _f)[1])
    open(os.path.join(_d, 'part.matcha'), 'w', encoding='utf-8').write(_g)
    _f2 = os.path.join(_d, 'multi.mext')
    open(_f2, 'w', encoding='utf-8').write('@mext 1\ntheory: n.matcha\ntheory: part.matcha\n')
    _mt = theory(_f2)
    check('見方を別のファイルに書ける', [len(v['take']) for v in _mt.views] == [1, 2] and 'part:L2' in _run('summary', _f2)[1], _run('summary', _f2)[1])
    check('connectives・lean・points は、見方のある理論でも動く', all(_run(c, _f)[0] in (0, None) for c in ('connectives', 'lean', 'points', 'sensitivity', 'lint', 'solve', 'report')))
    # 二つの判決の見方（mext-examples の記事 No.17 の形）
    _j = ('#一審甲 <= 訴え: (\n    ? 違法になるか\n      => %r1 <= f1@e1\n) >> 違法になる as 関係あり\n#二審甲 <= 訴え: (\n    ? 違法になるか\n      => %r2 <= f2@e2\n) >> not 違法になる as 関係なし\n'
          '#一審乙 <= 訴え: (\n    ? 争えるか\n      => %r3 <= f3@e3\n) >> not 争える as 一審の答え\n#二審乙 <= 訴え: (\n    $関係なし\n    ? 争えるか\n      => %r4 <= f4@e4\n) >> 争える as 控訴審の答え\n'
          '#却下 <= 訴え: (\n    $一審の答え\n) >> 不適法である as 不適法\n#適法 <= 訴え: (\n    $控訴審の答え\n) >> 適法である as 適法\n'
          '? 適法か: ( $関係あり & $一審の答え )@大阪地裁から見て足りる as 大阪地裁\n? 適法か: ( $関係なし & $控訴審の答え )@大阪高裁から見て足りる as 大阪高裁\n')
    _s = _run('frames', _mk('j', _j))[1]
    check('二つの判決の見方', bool(re.search(r'\| 不適法である〔訴え〕 \| [^|]+ \| 成り立つ \| 成り立たない \|', _s) and re.search(r'\| 適法である〔訴え〕 \| [^|]+ \| 成り立たない \| 成り立つ \|', _s)), _s)
    try:
        _en = ("#one <= x: (\n    ? may it as first\n      => %n1 <= f1@e1\n) >> it may as A\n#two <= x: (\n    ? may it\n      => %n2 <= f2@e2\n) >> not it may as B\n"
               "? may it: ( $A )@sufficient in D's view as D\n? may it: ( $D & not $A & $B ) as E\n")
        _f = _mk('en', _en)
        for _c in (('frames', _f), ('summary', _f, '--frame', 'E'), ('explain', _f, 'E1', 'it may', '--frame', 'E'), ('audit', _f)):
            _s = _run(*_c, '--lang', 'en')[1]
            check('英語: 見方の出力に日本語が混ざらない ' + _c[0], _s and not re.search(r'[ぁ-んァ-ヶ一-龥]', _s), _s)
        _s = str(core.mc.check_text(_en + '? q: ( $A | $B ) as F\n? q: ( not $D & $A & $x ) as G\n')[1][0])
        check('英語: 見方の誤り', not re.search(r'[ぁ-んァ-ヶ一-龥]', _s), _s)
    finally:
        core.set_lang('ja')

# --- 感度分析: 組で外すと新たに成り立つ結論と、優先を一つ足した結果（0.14.0。religious_studies からの報告）
with tempfile.TemporaryDirectory() as _d:
    def _run(*a):
        o = io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(io.StringIO()):
            core.main(list(a))
        return o.getvalue()

    def _objs(n, tail=''):
        s = '#主張 <= 対象: (\n    %根拠 <= 根拠の事実@根拠になる\n) >> 結論である as 主張\n\n'
        for i in range(1, n + 1):
            s += f'#反論{i} <= 対象: (\n    %欠点{i} <= 欠点{i}の事実@欠点{i}になる\n) >> not 結論である as 反論{i} !> $主張\n\n'
        f = os.path.join(_d, f'o{n}.mext')
        open(f[:-5] + '.matcha', 'w', encoding='utf-8').write(s + tail)
        open(f, 'w', encoding='utf-8').write(f'@mext 1\ntheory: o{n}.matcha\n')
        return f
    for _n in (1, 2, 3):
        _f = _objs(_n)
        _t0 = theory(_f)
        _r = analysis.sensitivity(_t0)
        _c = core.lit_from_text(_t0, '結論である')
        _by = {c.id: c for c in _r['cands']}
        _gs = dict(_r['appear_groups']).get(_c, [])
        _ok = lambda g: _c in analysis.consequences(analysis.drop(_t0, [_by[x] for x in g]))[0]
        if _n == 1:
            check('sensitivity: 反論が一つなら単独で現れ、組は出さない', any(l == _c for _, l in _r['appear']) and not _gs, str(_gs))
        else:
            check(f'sensitivity: 反論が {_n} つなら、{_n} つを組で外すと新たに成り立つ結論を示す',
                  not any(l == _c for _, l in _r['appear']) and len(_gs) == 2 ** _n and all(len(g) == _n for g in _gs), str(_gs))
            check(f'sensitivity: その組は極小（{_n} つ）', all(_ok(g) and not any(_ok([y for y in g if y != x]) for x in g) for g in _gs))
            check(f'sensitivity: 「外すと否定が成り立つ」にも同じ組が出る（{_n} つ）', _r['per'][-_c]['flip_groups'] == _gs and not _r['per'][-_c]['flips'])
    _s = _run('sensitivity', _objs(2))
    check('sensitivity の出力: 組で現れる結論を挙げ、範囲を添える', '- 組で外すと「結論である〔対象〕」が成り立つ' in _s and '（範囲: ' in _s and '左の組のどれでも' in _s, _s)
    check('sensitivity: --priority がなければ優先の節は出ない', '優先を一つ足したとき' not in _s)
    _p = analysis.priority_sensitivity(theory(os.path.join(EX, 'nixon.mext')))
    check('sensitivity --priority: ニクソンは、どちらを優先しても決着し、向きで結論が逆になる',
          len(_p['rows']) == 2 and _p['rows'][0]['holds'] == [-l for l in _p['rows'][1]['holds']] and all(not x['split'] and x['n_pref'] == 1 for x in _p['rows']), str(_p))
    _p = analysis.priority_sensitivity(theory(os.path.join(EX, 'rival_answers.mext')))
    check('sensitivity --priority: 択一で争う対も見つけ、争わない答え（登録型）は対にしない',
          {(x['high'], x['low']) for x in _p['rows']} == {('連続型', '材料型'), ('材料型', '連続型')}, str(_p))
    check('sensitivity --priority: 分かれていなければ、その旨を出す', '（preferred Extension が分かれていない）' in _run('sensitivity', _objs(2), '--priority'))
    _q = ('#甲 <= 人: (\n    %甲の要件 <= 甲の事実@甲の評価\n) >> 良い as 甲\n\n#乙 <= 人: (\n    %乙の要件 <= 乙の事実@乙の評価\n) >> not 良い as 乙\n\n')
    _q += _q.replace('甲', '丙').replace('乙', '丁').replace('良い', '早い')
    _f = os.path.join(_d, 'q.mext')
    open(os.path.join(_d, 'q.matcha'), 'w', encoding='utf-8').write(_q)
    open(_f, 'w', encoding='utf-8').write('@mext 1\ntheory: q.matcha\n')
    _p = analysis.priority_sensitivity(theory(_f))
    check('sensitivity --priority: 二つの独立な対立では、足した側だけが決着し、もう一方は分かれたまま',
          len(_p['rows']) == 4 and all(len(x['holds']) == 1 and len(x['split']) == 1 for x in _p['rows']), str(_p))
    try:
        _s = _run('sensitivity', os.path.join(TC, 'rival_en.mext'), '--priority', '--lang', 'en')
        check('英語: sensitivity --priority の出力に日本語が混ざらない', '## Adding one priority' in _s and not re.search(r'[ぁ-んァ-ヶ一-龥]', _s), _s)
    finally:
        core.set_lang('ja')

# --- 足すと覆る事実: sensitivity --additions と summary の注意（0.15.0。religious_studies からの提案）
with tempfile.TemporaryDirectory() as _d:
    from mext import additions as _ad

    def _run(*a):
        o = io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(io.StringIO()):
            core.main(list(a))
        return o.getvalue()

    def _mk(name, src, tail=''):
        check(f'additions の試験の理論 {name} に構文エラーがない', not [x for x in core.mc.check_text(src)[1] if 'error' in str(x)], str(core.mc.check_text(src)[1]))
        open(os.path.join(_d, name + '.matcha'), 'w', encoding='utf-8').write(src)
        f = os.path.join(_d, name + '.mext')
        open(f, 'w', encoding='utf-8').write(f'@mext 1\ntheory: {name}.matcha\n\n{tail}')
        return f

    def _hits(th, text, r=None):
        l = core.lit_from_text(th, text)
        return {(frozenset(th.lit_text(x) for x in s), w) for s, w in (r or _ad.additions(th))['per'][l]}
    # 固い結論と、二つの事実がそろうと覆る結論（提案の例の形）
    _src = ('#固い <= 甲: (\n    %根拠 <= 固い事実\n) >> 固い結論 as 固い\n\n'
            '#推定 <= 甲: (\n    %外見 <= 外見の事実@外見で足りる\n) >> 推定の結論 as 推定\n\n'
            '#反証 <= 甲: (\n    %反証一 <= 反証の事実一\n    %反証二 <= 反証の事実二\n) >> not 推定の結論 as 反証 !> $推定\n')
    _f = _mk('p', _src, '[scenario in]\ndrop "反証の事実一"\ndrop "反証の事実二"\n\n[scenario no]\ndrop "反証の事実一"\nfact -"反証の事実一"\n')
    _t = analysis.load(_f, 'in')[1]
    check('additions: 外した事実がそろうと否定に転じる組を、極小で一つだけ示す', _hits(_t, '推定の結論') == {(frozenset({'反証の事実一', '反証の事実二'}), 'neg')}, str(_hits(_t, '推定の結論')))
    check('additions: 何を足しても残る結論には組がない', _hits(_t, '固い結論') == set())
    check('additions: 否定がすでに言われている事実は足さない', _hits(analysis.load(_f, 'no')[1], '推定の結論') == set())
    check('additions: もとの理論を変えない', '反証の事実一' not in {_t.lit_text(l) for l in _t.W})
    _s = _run('sensitivity', _f, '--scenario', 'in', '--additions')
    check('sensitivity --additions の出力', '| 推定の結論〔甲〕 | 否定に転じる | {a1, a2} |' in _s and '| 固い結論〔甲〕 | — | — |' in _s and '確実だという意味ではない' in _s, _s)
    check('sensitivity: --additions がなければ節は出ない', '足すと覆る' not in _run('sensitivity', _f, '--scenario', 'in'))
    _s = _run('summary', _f, '--scenario', 'in')
    check('summary: 覆る結論にだけ注意を付け、範囲を添える', _s.count('**足すと覆る事実がある**（1 組') == 1 and '- 足すと覆る事実の範囲: 候補 2 個' in _s
          and '足すと覆る' not in next(l for l in _s.splitlines() if l.startswith('| 固い結論')), _s)
    check('summary: 候補がなければ何も出さない', '足すと覆る' not in _run('summary', _f))

    # 立証されていない例外の要件、覆り方の違い（優先がなければ分かれる、例外が結論を持たなければ成り立たなくなるだけ）
    _src = ('#原則 <= 甲: (\n    %原則の要件 <= 原則の事実@原則にあたる\n) >> 許される as 原則\n\n'
            '#例外 <= 甲: (\n    %例外の要件\n) >> not 許される as 例外 !> $原則\n\n'
            '#異論 <= 甲: (\n    %異論の要件\n) >> not 許される as 異論\n\n'
            '#適用除外 <= 甲: (\n    %除外の要件\n) >> この規則は適用されない as 除外 !> $原則\n')
    _t = theory(_mk('e', _src))
    _h = {next(iter(s)).split('／')[-1]: w for s, w in _hits(_t, '許される') if len(s) == 1}
    check('additions: 立証の手段のない要件も候補にし、覆り方を分ける', _h == {'%例外の要件': 'neg', '%異論の要件': 'split', '%除外の要件': 'lost'}, str(_h))

    # 足した事実が、結論を守っていた別の例外を止めて覆る場合と、打ち負かされていた反論と同じ結論を別の経路で導く場合
    _src = ('#原則 <= 甲: (\n    %原則の要件 <= 原則の事実@原則にあたる\n) >> 許される as 原則\n\n'
            '#反論 <= 甲: (\n    %反論の要件 <= 反論の事実@反論になる\n) >> not 許される as 反論 !> $原則\n\n'
            '#再反論 <= 甲: (\n    %再反論の要件 <= 再反論の事実@再反論になる\n) >> 反論は採れない as 再反論 !> $反論\n\n'
            '#再々反論 <= 甲: (\n    %再々反論の要件\n) >> 再反論は採れない as 再々反論 !> $再反論\n\n'
            '#別の反論 <= 甲: (\n    %別の反論の要件\n) >> not 許される as 別の反論 !> $原則\n')
    _t = theory(_mk('c', _src))
    _h = {next(iter(s)).split('／')[-1]: w for s, w in _hits(_t, '許される') if len(s) == 1}
    check('additions: 守っていた再反論を止める事実と、別の経路の反論を、どちらも見つける', _h == {'%再々反論の要件': 'neg', '%別の反論の要件': 'neg'}, str(_h))

    # 総当たり（二つまで）と一致する。矛盾する組は覆るものに数えない
    def _brute(th, r):
        B = {l: set() for l in r['targets']}
        for k in (1, 2):
            for c in itertools.combinations(r['cands'], k):
                for sg in itertools.product((1, -1), repeat=k):
                    add = frozenset(s * f for s, f in zip(sg, c))
                    a = analysis.answers(analysis.variant(th, add_facts=sorted(add)), r['targets'])
                    if a == 'inconsistent':
                        continue
                    for i, l in enumerate(r['targets']):
                        if (a == 'nopref' or {v[i] for v in a} != {1}) and not any(h <= add for h in B[l]):
                            B[l].add(add)
        return B
    _fx = _mk('x', '#原則 <= 甲: (\n    %要件 <= 事実A@評価A\n) >> 許される as 原則\n\n#例外 <= 甲: (\n    %例外一\n    %例外二\n) >> not 許される as 例外 !> $原則\n',
              '[extra]\nrule "例外／%例外一" -> -"例外／%例外二"\n')
    for _n, _th in (('c', _t), ('e', theory(os.path.join(_d, 'e.mext'))), ('p', analysis.load(_f, 'in')[1]), ('x', theory(_fx))):
        _r = _ad.additions(_th)
        check(f'additions: 二つまでの組は総当たりと一致する（{_n}）', {l: {frozenset(s) for s, _ in h if len(s) <= 2} for l, h in _r['per'].items()} == _brute(_th, _r))
    _r = _ad.additions(theory(_fx))
    check('additions: 両立しない事実の組は、覆るものに数えない', not any(h for h in _r['per'].values()), str(_r))
    check('additions: 対象を決めれば、その結論だけを調べる',
          list(_ad.additions(_t, [core.lit_from_text(_t, '許される')])['per']) == [core.lit_from_text(_t, '許される')])
    try:
        _x = _mk('en', '#rule <= the case: (\n    %the condition <= the fact@it fits\n) >> it is allowed as rule\n\n#exc <= the case: (\n    %the exception\n) >> not it is allowed as exc !> $rule\n')
        _s = _run('sensitivity', _x, '--additions', '--lang', 'en') + _run('summary', _x, '--lang', 'en')
        check('英語: additions の出力に日本語が混ざらない', 'turns into its negation' in _s and '**adding facts not stated so far overturns it** (1 set(s)' in _s and not re.search(r'[ぁ-んァ-ヶ一-龥]', _s), _s)
    finally:
        core.set_lang('ja')

# --- 手引き（writing_matcha.md §2.5・§2.11）の例が、書いてあるとおりに計算される（0.11.0）
_g = open(os.path.join(HERE, '..', 'skills/matcha-analysis/references/writing_matcha.md'), encoding='utf-8').read()


def _guide(start, end, key):
    sec = _g[_g.index(start):_g.index(end)]
    return next(b for b in sec.split('```')[1::2] if key in b).strip('\n') + '\n'


with tempfile.TemporaryDirectory() as _d:
    def _th(src, ai=''):
        _, ds, _l = core.mc.check_text(src)
        check('手引きの例に構文の指摘がない: ' + src.split('\n')[0][:20], not ds, '; '.join(map(str, ds)))
        open(os.path.join(_d, 'g.matcha'), 'w', encoding='utf-8').write(src)
        open(os.path.join(_d, 'g.mext'), 'w', encoding='utf-8').write('@mext 1\ntheory: g.matcha\n\n[ai]\n' + ai)
        return theory(os.path.join(_d, 'g.mext'))

    def _st(t, text):
        sk, cr, _, _ = analysis.consequences(t)
        return analysis.status(core.lit_from_text(t, text), sk, cr)
    _t = _th(_guide('### 2.5', '### 2.6', '休校'))
    check('手引き §2.5: 四つの型の結論がどれも成り立つ', all(_st(_t, x) == 'holds' for x in
          ('甲を期間の途中で解雇できる', '甲は盲導犬と入店できる', '明日は休校にする', 'その色で塗ることは、契約の内容である')))
    _x = _guide('### 2.5', '### 2.6', 'as 読み方')
    check('手引き §2.5: 規範の選び方を reject すると結論が倒れる', _st(_th(_x), '甲は盲導犬と入店できる') == 'holds'
          and _st(_th(_x, 'review "@除いて読むほうが、目的によく合う" reject\n'), '甲は盲導犬と入店できる') == 'none')
    _x = _guide('### 2.5', '### 2.6', 'as 素朴型')
    _t, _c = _th(_x), '神は全知全能とみなせる'
    _p, _a = (core.lit_from_text(_t, x) for x in ('神は未来を知り、別様にもなしうるとされる', '予想が違えたとき記録を書き換えられる'))
    check('手引き §2.5: 「あっても」の四通り（逆説だけなら倒れ、答えを足すと成り立つ）',
          [_st(analysis.variant(_t, (), w), _c) for w in ([_p, _a], [_a], [_p], [])] == ['holds', 'neg', 'holds', 'holds'])
    _x2 = _x.replace('どういうことか\n', 'どういうことか\n      ~> ($逆説)\n').replace('as 皇帝型 !> $逆説', 'as 皇帝型')
    check('手引き §2.5: 結論を否定する逆説を ~> の理由にすると、答えは成り立たない', _x2 != _x and _st(_th(_x2), _c) == 'neg')
    _t = _th(_guide('### 2.11', '### 2.12', 'as 長雨'))
    check('手引き §2.11: 優先した説明だけが採られる', _st(_t, '売上減の原因は値上げである') == 'holds' and _st(_t, '売上減の原因は長雨である') == 'none')
    _t = _th(_guide('### 2.11', '### 2.12', 'as 刑事'), 'review "@ほかの者が犯人だという説明は残らない" reject\n')
    check('手引き §2.11: 刑事の評価を reject すると刑事の結論だけが倒れる',
          _st(_t, '刑事裁判では、被告人を犯人と認める') == 'none' and _st(_t, '民事裁判では、被告人を犯人と認める') == 'holds')
    _c = '被告人を犯人と認める'
    check('手引き §2.11: 「ほかの説明」を要件に置けば結論は止まり、例外に置けば通る',
          [_st(_th(_guide('### 2.11', '### 2.12', k)), _c) for k in ('as 犯人', 'as 推定')] == ['none', 'holds'])
    _x, _c = _guide('### 2.5', '### 2.6', 'as 常識の答え'), '平常時の常識からは、説明の義務があるとはいえない'

    def _row(t):
        return next(l for l in analysis.summary_md(t, core.MextFile(os.path.join(_d, 'g.mext')).load(), 'g.mext').splitlines() if l.startswith('| ' + _c))
    _q = 'review "? 常識では、医師に同じ説明の義務があるか" '
    _t0 = _th(_x)
    check('summary: 結論の表に、未審査の論点を通っていることを出す', '未審査の論点 1 個を通っている' in _row(_t0), _row(_t0))
    _t0 = _th(_x, _q + 'reject\n')
    check('summary: 足りないとした論点を通る結論は、成り立ったまま印が付く',
          _st(_t0, _c) == 'holds' and '**答えとして足りない（reject）とした論点を通っている**: 「常識の答え／? 常識では' in _row(_t0), _row(_t0))
    _t0 = _th(_x, _q + 'ok\n')
    check('summary: 答えが ok なら印は付かない', 'を通っている' not in _row(_t0), _row(_t0))
    _x, _c = _guide('### 2.5', '### 2.6', 'as 雪'), 'このAIを、狼の見張りに使ってよい'
    _t0 = _th(_x)
    _r0 = (_st(_t0, 'このAIは、背景の雪で見分けている'), _st(_t0, _c))
    _t1 = _th(_x, 'review "@背景の雪を覚えたとすれば説明できる" reject\n')
    check('手引き §2.5: 何を学んだと見るかで、使ってよいかが変わる',
          _r0 == ('holds', 'neg') and (_st(_t1, 'このAIは、狼の形で見分けている'), _st(_t1, _c)) == ('holds', 'holds'))
    _x, _c = _guide('### 2.5', '### 2.6', 'as 不考慮'), 'この段階の学習では、神は全知全能とみなせる'
    check('手引き §2.5: 「考慮しなくてよい」を reject すると、反例が戻って結論が倒れる',
          [_st(_th(_x, r), _c) for r in ('', 'review "@この逆説は、いまの目的には要らない" reject\n')] == ['holds', 'neg'])
    _ds = core.mc.check_text('#A <= 甲: ( ? 問い ~> 理由だ@理由の評価 => %規範 <= 事実だ@事実の評価 ) >> 結論 as A\n')[1]
    check('構文チェッカ: ~> の理由に付けた @評価 は読まれないと警告する', len(_ds) == 1 and '~>' in _ds[0].msg, '; '.join(map(str, _ds)))
# --- 大きな文書の手引き（large_documents.md）: 「%未展開: …」は lint の穴に数えず、足すと覆る事実に出る。抜き出しの誤りは diff で分かる（0.15.1）
with tempfile.TemporaryDirectory() as _d:
    import shutil
    _ex = os.path.join(HERE, '..', 'examples', 'large_document')
    for _n in os.listdir(_ex):
        shutil.copy(os.path.join(_ex, _n), _d)

    def _run(*a):
        o = io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(io.StringIO()):
            try:
                core.main(list(a))
            except SystemExit:
                pass
        return o.getvalue()
    _o, _e, _p = (os.path.join(_d, n + '.mext') for n in ('outline', 'expanded', 'part'))
    _s = _run('lint', _o)
    check('大きな文書: 未展開の要件を lint の「立証の手段のない要件」に数えない', '立証の手段のない要件' not in _s and '警告 0 件' in _s, _s)
    check('大きな文書: summary が、足すと覆る事実があると注意する', '**足すと覆る事実がある**（1 組' in _run('summary', _o))
    _s = _run('sensitivity', _o, '--additions')
    check('大きな文書: --additions が未展開の章を挙げる', '第7章の例外がこの問いに及ぶ | ch07:' in _s and '| 譲れる〔扶養を受ける権利〕 | 否定に転じる | {a1} |' in _s, _s)
    _s = _run('diff', _o, _e)
    check('大きな文書: 展開で答えが否定に転じたことを diff が示す', '**否定に転じた**: 「譲れる〔扶養を受ける権利〕」' in _s, _s)
    _run('init', '--solve', os.path.join(_d, 'core.matcha'), os.path.join(_d, 'ch02.matcha'), '-o', _p)
    _s = _run('diff', _e, _p)
    check('大きな文書: 例外を落とした抜き出しは、全体との diff で成否の違いとして出る', '譲れる〔扶養を受ける権利〕' in _s.split('## 原子の増減')[0], _s)
# --- 大きな文書を実際に使って見つかった直し（0.15.3）
with tempfile.TemporaryDirectory() as _d:
    def _w(n, s):
        open(os.path.join(_d, n), 'w', encoding='utf-8').write(s)
        return os.path.join(_d, n)
    _w('b.core.matcha', '#原則 <= 甲: (\n    %成人である\n    %自分だけにかかわる\n) >> not 強制できる as 原則\n')
    _w('b.ch1.matcha', '#未成年 <= 甲: (\n    %判断力がない\n) >> 強制できる as 未成年 !> $原則\n')
    _w('b.alt.matcha', '#橋 <= 甲: (\n    %橋が危ない <= 橋の板が割れている@渡れば落ちる\n) >> 強制できる as 橋 !> $原則\n')
    _w('b.matcha.md', '# メモ\n')
    _sc = ('[scenario 子]\nfact "甲は六歳である@判断力はまだない" -> "未成年／%判断力がない"\n'
           '[scenario 橋]\nfact "原則／%成人である"\nfact "原則／%自分だけにかかわる"\n')
    _hd = '@mext 1\noptions: norms-only\ntheory: b.core.matcha\ntheory: b.ch1.matcha\n'
    _new = _w('b.mext', _hd + '[ai]\nconnective "b.core.matcha:L1" 読み ; 表の形\nreview "@判断力はまだない" ok ; 事例\n' + _sc)
    _old = _w('b.skeleton.mext', _hd)
    _mf, _t, _ = analysis.load(_new)
    _r = analysis.connective_sensitivity(_t, _mf)
    check('connective: 表に出る位置（拡張子つき）をそのまま書ける', [r['record'] for r in _r if r['where'] == 'b.core.matcha:L1'] == ['読み'], str(_r))
    check('connective: 当たっていれば注意は出ない', '**注意**' not in analysis.connectives_md(_t, _r, _new))
    _bad = _w('b.bad.mext', _hd + '[ai]\nconnective "b.core:L9" 読み\n')
    _mf, _t, _ = analysis.load(_bad)
    check('connective: 当たらない宛先を connectives の冒頭で知らせる', '「b.core:L9」 が、並べたどの箇所にも当たらない' in analysis.connectives_md(_t, analysis.connective_sensitivity(_t, _mf), _bad))
    check('メモ: 複数ファイルなら、全体で一つのメモを audit が見つける', ('ok', '書き起こしのメモ', 'b.matcha.md') in analysis.audit(_new), str(analysis.audit(_new)))
    _mf = core.MextFile(_new).load()
    _mf.sources = {'b.core.matcha': 'x'}
    check('メモ: 前の版の記録にない共通のメモは、変更に数えない', ('b.matcha.md', 'unrecorded') in analysis.changed(_mf))
    check('メモ: 共通のメモのハッシュ値を記録する', any(x.startswith('source: b.matcha.md sha256=') for x in core.source_lines(_mf)))
    with contextlib.redirect_stdout(io.StringIO()):
        core.main(['snapshot', _new, '--tag', 'skel'])
    _mf, _t, _ = analysis.load(os.path.join(_d, 'b.skel.mext'))
    check('snapshot: ファイル名つきの connective の宛先が、残した版でも効く', _t.connectives and not analysis.connective_unmatched(_t), str(_t.connectives))
    from mext import scenarios as _scn, points as _pts
    _mf = core.MextFile(_new).load()
    _th1 = core.build(_mf)[0]
    _omf, _oth = _scn.load_against(_old, _mf)
    _c = core.lit_from_text(_oth, '強制できる')
    _omf.scenarios = _mf.scenarios
    _rows = {r['sc']['name']: r for r in _scn.run(_oth, _omf, lenient=True)}
    check('scenarios --against: 事例の評価は、要件が旧い側にもあれば働く', _c in _rows['子']['sk'] and not _rows['子']['notes'], str(_rows['子']['notes']))
    check('scenarios --against: 評価の審査は、新しい側のものを使う', _oth.eval_status.get('甲は六歳である@判断力はまだない') == 'ok', str(_oth.eval_status))
    _alt = _w('b.alt-x.mext', _hd + 'theory: b.alt.matcha\n')
    _p, _n = _pts.reading_points(_th1, _mf, _new, _alt)
    check('points --against: 位置に、一方の読みでだけ働く主張を挙げる',
          len(_p) == 1 and '橋 b.alt:L1' in _p[0].where and '（別の読み）' in _p[0].where and '未成年' not in _p[0].where, str([(x.where, x.what) for x in _p]))
print(f'失敗 {fail} 件')
sys.exit(1 if fail else 0)
