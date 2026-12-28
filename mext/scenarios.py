# -*- coding: utf-8 -*-
"""一つの理論に複数の事実の組をかける（scenarios）と、衝突しうる事実の組の探索（conflicts）。

- scenarios: .mext の `[scenario 名前]` の節ごとに、W の事実を差し替えて Extension を計算し、
  期待（expect）の成否と最終的な結論の成否を表にする。`--against OLD.mext` で、同じシナリオを
  旧い書き起こしにもかけ、帰結が変わるシナリオを示す（改正の回帰検査）。
- conflicts: 事実を「開いた」まま（Matcha の事実と、立証の手段のない要件を候補にして）、
  (a) 解消されない衝突（結論とその否定が別々の preferred Extension に入る）を生む極小の事実の組、
  (b) どんな無矛盾な事実の組でも働かない主張（空の条件）、
  (c) 働く場面のない例外・優先、
  を探す。探索は正当化を無視した「支え」（その結論を導きうる候補の事実の極小の組）で絞り、
  候補の組は実際に Extension を計算して確かめる。探索の範囲（組の大きさの上限、打ち切り）を必ず示す。
"""
import copy
import sys
import os
import re

try:
    from . import core
    from .i18n import t as _t, join, q
except ImportError:            # パッケージとしてではなく直接実行された場合
    import core                # noqa: E402
    from i18n import t as _t, join, q  # noqa: E402
INCONSISTENT = core.INCONSISTENT


# ---------------------------------------------------------------------------
# シナリオ
# ---------------------------------------------------------------------------
EXPECT_MARKS = {'': 'holds', '-': 'neg', '!': 'not', '?': 'split'}


def matcha_facts(th):
    """Matcha の事実（W のうち、主張の対象と [extra] の事実を除くもの）"""
    targets = core.claim_targets(th)
    return [l for l in th.W if th.by_id[abs(l)].kind == 'fact' and th.by_id[abs(l)].text not in targets]


def scenario_facts(th, t):
    """シナリオの理論 t の事実: 残った Matcha の事実と、シナリオで足した事実（要件の文言で与えたものを含む）"""
    base = set(matcha_facts(th))
    return [l for l in t.W if l in base or l not in th.W]


def variant_W(th, W):
    t = copy.copy(th)
    t.W = list(W)
    t.notes = []
    return t


def apply(th, sc, errs, lenient=False, notes=None):
    """シナリオをかけた理論と、期待の一覧 [(印, リテラル, 行)] を返す。誤りは errs に足す。
    lenient なら（旧い理論にかける回帰検査）、理論にない文言の drop と expect は誤りにせず notes に足す"""
    W = list(th.W)
    expects = []
    where = _t('[scenario {n}]', '[scenario {n}]', n=sc['name'])
    for i, ln in sc['lines']:
        body, _ = core.split_note(ln)
        body = body.strip()
        if not body:
            continue
        m = re.match(r'^(clear|fact|drop|expect)\b\s*(.*)$', body)
        if not m:
            errs.append(_t('{w} {i} 行目を解釈できません（clear / fact / drop / expect のどれかで始める）: {l}',
                           '{w} cannot parse line {i} (start with clear / fact / drop / expect): {l}', w=where, i=i, l=body))
            continue
        cmd, rest = m.group(1), m.group(2).strip()
        if cmd == 'clear':
            drop = set(matcha_facts(th))
            W = [l for l in W if l not in drop]
            continue
        mark, written = '', rest
        pe = core.parse_scenario_eval(body) if cmd == 'fact' else None
        if pe:      # fact "記述@評価" -> "要件": 記述の事実を足す（評価と規則は build で理論に入っている）
            rest = core.qs(pe[0])
        if cmd == 'expect' and rest[:1] in ('!', '?'):
            mark, rest = rest[0], rest[1:].strip()
        e = []
        l = core.lit_from_text(th, rest, e)
        if l is None:
            if lenient and notes is not None:     # 旧い理論にない文言の fact は、どこにも効かない事実として飛ばす
                notes += [f'{where} L{i}: {x}' for x in e]
            else:
                errs += [f'{where} L{i}: {x}' for x in e]
            continue
        if cmd == 'fact':
            if -l in W:
                W.remove(-l)          # 事実の否定を置き換える（Matcha の事実をシナリオで反対にする）
            if l not in W:
                W.append(l)
        elif cmd == 'drop':
            if l not in W:
                errs.append(_t('{w} L{i}: 「{x}」は W にありません（drop できません）', '{w} L{i}: “{x}” is not in W (cannot drop)',
                               w=where, i=i, x=th.lit_text(l)))
            else:
                W.remove(l)
        else:
            if mark == '' and l < 0:
                mark, l = '-', -l
            expects.append((mark, l, i, written))
    return variant_W(th, W), expects


def solve_status(th):
    exts, pref, _ = core.solve(th)
    sk, cr = core.summarize(th, exts, pref)
    return exts, pref, (sk or set()), (cr or set())


def lit_status(l, sk, cr):
    if l in sk:
        return 'holds'
    if -l in sk:
        return 'neg'
    if l in cr or -l in cr:
        return 'split'
    return 'none'


STATUS_JA = {'holds': '成り立つ', 'neg': '否定が成り立つ', 'split': '分かれる', 'none': '成り立たない', 'absent': '（理論にない）',
             'inconsistent': '矛盾', 'nopref': '評価できない（preferred Extension なし）'}
STATUS_EN = {'holds': 'holds', 'neg': 'negation holds', 'split': 'split', 'none': 'does not hold', 'absent': '(not in the theory)',
             'inconsistent': 'inconsistent', 'nopref': 'not evaluated (no preferred Extension)'}


def st_text(s):
    return (STATUS_EN if _t('ja', 'en') == 'en' else STATUS_JA)[s]


def expect_ok(mark, st):
    want = EXPECT_MARKS[mark]
    if want == 'not':
        return st != 'holds'
    return st == want


def expect_str(mark, text):
    return f'{mark}"{text}"' if mark != '-' else f'-"{text}"'


def expect_cell(th, mark, l, written):
    """期待の表示: 書いたとおりの文言。原子の文言と違えば（別名・neg でまとめた文言など）、読んだ原子を添える"""
    shown = f'`{written}`'           # written は印（! ? -）を含めて書いたとおり
    canon = expect_str(mark, th.lit_text(l))
    if canon.replace('¬', '-') != written.replace('¬', '-'):
        shown += _t('（{c} と読んだ）', ' (read as {c})', c=f'`{canon}`')
    return shown


def priority_cycles(th):
    """優先の循環に入るデフォルトの組 [(a, b)]（a > b がともに循環の上にある、[priority] の対）"""
    names = list(th.defaults)
    hi = core.priority_closure(th.priority, names)
    cyc = {n for n in names if n in hi[n]}
    return sorted((a, b) for a, b in th.priority if a in cyc and b in cyc and a in hi[b] and b in hi[a])


def cycle_text(th):
    cy = priority_cycles(th)
    if not cy:
        return ''
    return _t('優先が循環している（{p}。互いに !> を書いたときなど）。', 'The priority is cyclic ({p}; e.g. two claims written as exceptions to each other with !>). ',
              p=', '.join(f'{a} > {b}' for a, b in cy))


def no_preferred(th, exts, pref):
    """Extension はあるのに preferred Extension が一つもない（優先の循環などで）"""
    return bool(th.priority) and bool(exts) and not any(p for E, p in zip(exts, pref) if E != INCONSISTENT)


def special_state(bad, nopref):
    return 'inconsistent' if bad else ('nopref' if nopref else None)


def row_status(l, r):
    sp = special_state(r['inconsistent'], r.get('nopref'))
    return sp or lit_status(l, r['sk'], r['cr'])


def run(th, mf, lenient=False):
    """シナリオごとに {sc, errs, notes, th, exts, pref, sk, cr, expects, inconsistent}"""
    out = []
    for sc in mf.scenarios:
        errs, notes = [], []
        t, expects = apply(th, sc, errs, lenient, notes)
        exts, pref, sk, cr = solve_status(t)
        bad = bool(core.w_conflicts(t))
        nopref = (not bad) and no_preferred(t, exts, pref)
        sp = special_state(bad, nopref)
        res = []
        for mark, l, i, written in expects:
            st = sp or lit_status(l, sk, cr)
            res.append((mark, l, i, st, (not sp) and expect_ok(mark, st), written))
        out.append({'sc': sc, 'errs': errs, 'notes': notes, 'th': t, 'exts': exts, 'pref': pref, 'sk': sk, 'cr': cr,
                    'expects': res, 'inconsistent': bad, 'nopref': nopref})
    return out


def esc(s):
    return str(s).replace('|', '\\|').replace('\n', ' ')


def scenarios_md(th, mf, rows, path):
    finals = list(dict.fromkeys(abs(l) for l in core.final_conclusions(th)))
    L = [_t('# シナリオ: {f}\n', '# Scenarios: {f}\n', f=os.path.basename(path))]
    L.append(_t('（mext scenarios の出力。シナリオごとに W の事実を差し替えて Extension を計算し直した結果。'
                '期待（expect）は、`"X"` すべての preferred Extension で成り立つ、`-"X"` 否定が成り立つ、'
                '`!"X"` 成り立たない（懐疑的帰結に入らない）、`?"X"` 分かれる（一部の Extension にだけ入る）。'
                'シナリオは有限個の事例の検査であり、すべての事実の組についての証明ではない）\n',
                '(output of mext scenarios: for each scenario the facts in W are replaced and the Extensions recomputed. '
                'Expectations: `"X"` holds in every preferred Extension, `-"X"` its negation holds, `!"X"` does not hold '
                '(not a skeptical consequence), `?"X"` split (only in some Extensions). Scenarios test finitely many cases; '
                'they are not a proof about every set of facts.)\n'))
    L.append(_t('（「事実」は、残した Matcha の事実と、シナリオで足した事実（要件の文言で与えたものを含む）の数）\n',
                '("facts" counts the Matcha facts kept and the facts added by the scenario, including requirements given as facts)\n'))
    L.append(_t('| シナリオ | 事実 | Extension | 期待 | 結果 |', '| scenario | facts | Extensions | expectations | result |'))
    L.append('|---|---|---|---|---|')
    for r in rows:
        ok = sum(1 for x in r['expects'] if x[4])
        n = len(r['expects'])
        res = '✓' if ok == n and not r['errs'] else '✗'
        np_ = sum(1 for p in r['pref'] if p)
        ext = f'{len(r["exts"])}' + (_t('（preferred {k}）', ' ({k} preferred)', k=np_) if r['th'].priority else '')
        if r['inconsistent']:
            ext += _t('・W が矛盾', ', W inconsistent')
        elif r['nopref']:
            ext += _t('・**preferred なし**', ', **no preferred**')
        L.append(f'| {esc(r["sc"]["name"])} | {len(scenario_facts(th, r["th"]))} | {ext} | {ok}/{n} | {res} |')
    L.append('')
    for r in rows:
        L.append(f'## {r["sc"]["name"]}\n')
        for e in r['errs']:
            L.append(_t('- **誤り**: {e}', '- **error**: {e}', e=e))
        if r['inconsistent']:
            L.append('- ' + core.w_conflict_text(r['th']))
        if r['nopref']:
            L.append(_t('- **preferred Extension がない**（Extension {n} 個のどれも優先を尊重して生成できない）。{c}'
                        '空の集合の上では何でも「成り立つ」ことになるので、期待は評価せずに ✗ とした',
                        '- **no preferred Extension** (none of the {n} Extensions can be generated respecting the priority). {c}'
                        'Over an empty set anything would “hold”, so the expectations were not evaluated and are marked ✗',
                        n=len(r['exts']), c=cycle_text(r['th'])))
        added = [l for l in r['th'].W if l not in th.W]
        dropped = [l for l in th.W if l not in r['th'].W]
        if added:
            L.append(_t('- 足した事実: ', '- added facts: ') + join(q(r['th'].lit_text(l)) for l in added))
        if dropped:
            L.append(_t('- 外した事実: ', '- removed facts: ') + join(q(th.lit_text(l)) for l in dropped))
        if r['expects']:
            L.append('')
            L.append(_t('| 期待 | 結果 | 成否 |', '| expectation | result | |'))
            L.append('|---|---|---|')
            for mark, l, i, st, ok, written in r['expects']:
                L.append(f'| {esc(expect_cell(th, mark, l, written))} (L{i}) | {st_text(st)} | {"✓" if ok else "✗"} |')
        if finals:
            L.append('')
            L.append(_t('最終的な結論: ', 'Final conclusions: ') + join(
                f'{q(th.lit_text(l))} {st_text(row_status(l, r))}' for l in finals))
        L.append('')
    return '\n'.join(L)


def atom_keys(th):
    """原子 -> 突き合わせの鍵。ラベルのある主張は「$ラベル」（条番号が変わる改正でも、同じラベルなら同じ規定とみなす）、
    ほかは文言"""
    lab = {abs(l): name for name, l in th.labels.items() if th.by_id[abs(l)].kind == 'claim'}
    return {a.id: ('$' + lab[a.id] if a.id in lab else a.text) for a in th.atoms.values()}


def by_key(th, sk, cr, sp):
    """鍵 -> 状態（二つの書き起こしを突き合わせるため。主張と結論だけ）。sp は行全体の状態（矛盾・preferred なし）か None"""
    keys = atom_keys(th)
    return {keys[a.id]: (sp or lit_status(a.id, sk, cr))
            for a in th.atoms.values() if a.kind in ('concl', 'claim')}


def counterpart(th, oth, l):
    """新しい理論のリテラル l に当たる、旧い理論のリテラル（なければ None）"""
    k = atom_keys(th)[abs(l)]
    if k.startswith('$') and k[1:] in oth.labels:
        ol = oth.labels[k[1:]]
    else:
        ol = core.lit_from_text(oth, core.qs(th.by_id[abs(l)].text))
    if ol is None:
        return None
    return -ol if l < 0 else ol


def key_text(th, oth, k):
    """表に出す鍵: ラベルなら、新旧の主張の文言を添える"""
    if not k.startswith('$'):
        return k
    texts = [x.by_id[abs(x.labels[k[1:]])].text for x in (oth, th) if k[1:] in x.labels]
    texts = list(dict.fromkeys(texts))
    return k + ((' (' + ' / '.join(texts) + ')') if texts else '')


def against_md(th, mf, rows, oth, omf, orows_map, path, opath):
    L = [_t('# シナリオの回帰検査: {a} → {b}\n', '# Scenario regression: {a} → {b}\n', a=os.path.basename(opath), b=os.path.basename(path))]
    L.append(_t('（mext scenarios --against の出力。同じシナリオを旧い理論（{a}）と新しい理論（{b}）にかけ、'
                '期待と、主張・結論の成否が変わったものを示す。ラベル（as）のある主張はラベルで、ほかは文言で対応づける'
                '（条番号の変わる改正でも、同じ規定に同じラベルを付ければ対応する）。対応のない原子は「理論にない」と出る。'
                '旧い理論にない文言の fact は、旧い理論ではどこにも効かない事実として飛ばす）\n',
                '(output of mext scenarios --against: the same scenarios are run on the old theory ({a}) and the new one ({b}); '
                'expectations and claims or conclusions whose status changed are listed. Claims with a label (as) are matched by label, '
                'other atoms by text (give the same provision the same label even if its article number changes). Unmatched atoms appear '
                'as “not in the theory”. A fact whose text is missing from the old theory is skipped there, as a fact that affects nothing.)\n',
                a=os.path.basename(opath), b=os.path.basename(path)))
    changed_any = changed_final = 0
    only_new, only_old = set(), set()
    fk_new, fk_old = atom_keys(th), atom_keys(oth)
    final_keys = {fk_new[abs(l)] for l in core.final_conclusions(th)} | {fk_old[abs(l)] for l in core.final_conclusions(oth)}
    for r in rows:
        name = r['sc']['name']
        o = orows_map.get(name)
        L.append(f'## {name}\n')
        if o is None or o['errs']:
            L.append(_t('- 旧い理論にはかけられない: {e}', '- cannot be run on the old theory: {e}',
                        e='; '.join(o['errs']) if o else _t('シナリオがない', 'no such scenario')))
            L.append('')
            continue
        for x in o['notes']:
            L.append(_t('- 注（旧い理論にない文言は飛ばした）: {x}', '- note (text missing from the old theory was skipped): {x}', x=x))
        exp_changed = False
        for mark, l, i, st, ok, written in r['expects']:
            ol = counterpart(th, oth, l)
            if ol is None:
                L.append(f'- {expect_cell(th, mark, l, written)}: ' + _t('旧い理論に対応する原子がない（変化に数えない）→ {s}',
                                                                        'no matching atom in the old theory (not counted as a change) → {s}', s=st_text(st)))
                continue
            ost = row_status(ol, o)
            if ost != st:
                exp_changed = True
            mk = '' if ost == st else ' **←**'
            L.append(f'- {expect_cell(th, mark, l, written)}: {st_text(ost)} → {st_text(st)}{mk}')
        a = by_key(oth, o['sk'], o['cr'], special_state(o['inconsistent'], o['nopref']))
        b = by_key(th, r['sk'], r['cr'], special_state(r['inconsistent'], r['nopref']))
        diffs = [(t, a[t], b[t]) for t in sorted(set(a) & set(b)) if a[t] != b[t]]
        only_new.update(t for t in b if t not in a and b[t] != 'none')
        only_old.update(t for t in a if t not in b and a[t] != 'none')
        if diffs or exp_changed:
            changed_any += 1
        if any(t in final_keys for t, _, _ in diffs):
            changed_final += 1
        if diffs:
            L.append('')
            L.append(_t('| 主張・結論 | 最終 | 旧 | 新 |', '| claim / conclusion | final | old | new |'))
            L.append('|---|---|---|---|')
            for t, x, y in sorted(diffs, key=lambda d: d[0] not in final_keys):
                L.append(f'| {esc(key_text(th, oth, t))} | {"◎" if t in final_keys else ""} | {st_text(x)} | {st_text(y)} |')
        else:
            L.append(_t('- 両方の理論にある主張・結論の成否に変化はない', '- no change in the status of claims and conclusions present in both theories'))
        L.append('')
    if only_new or only_old:
        L.append(_t('## 一方の理論にだけある主張・結論\n', '## Claims and conclusions present in only one theory\n'))
        L.append(_t('（どれかのシナリオで成り立つか、否定が成り立つか、分かれるもの。文言を変えただけのものも、ここに出る）\n',
                    '(those that hold, are negated or split in some scenario; atoms whose text merely changed also appear here)\n'))
        for t in sorted(only_old):
            L.append(_t('- 旧だけ: {x}', '- old only: {x}', x=q(key_text(th, oth, t))))
        for t in sorted(only_new):
            L.append(_t('- 新だけ: {x}', '- new only: {x}', x=q(key_text(th, oth, t))))
        L.append('')
    L.insert(2, _t('最終的な結論が変わったシナリオ: {f} / {m}\n\n帰結（中間の主張と期待を含む）が変わったシナリオ: {n} / {m}\n',
                   'Scenarios whose final conclusions changed: {f} / {m}\n\nScenarios whose consequences (including intermediate claims and expectations) changed: {n} / {m}\n',
                   f=changed_final, n=changed_any, m=len(rows)))
    L.insert(3, _t('（「最終」の ◎ は、どちらかの理論で最終的な結論（ほかの主張の要件に使われない結論）であるもの）\n',
                   '(◎ in “final” marks a final conclusion — one not used as a requirement of another claim — in either theory)\n'))
    return '\n'.join(L)


def write_or_print(text, out):
    if out:
        with open(out, 'w', encoding='utf-8') as f:
            f.write(text + '\n')
        print(_t('{o} を書き出しました', 'wrote {o}', o=out))
    else:
        print(text)


def load_against(path, mf):
    """--against の相手の (omf, 理論)。新しい側 mf のシナリオの事例の評価（fact "記述@評価" -> "要件"）も、相手の理論に入れて作る。
    入れないと、要件が相手にあっても事実が飛ばされ、見かけの変化が出る（0.15.3）。評価の審査が相手になければ、新しい側のものを使う
    （同じ事例の同じあてはめなので）。相手に要件がないものは、これまでどおり、どこにも効かない事実として飛ばす"""
    omf = core.MextFile(path).load()
    pes = [pe for sc in mf.scenarios for _, ln in sc['lines'] for pe in [core.parse_scenario_eval(core.split_note(ln)[0].strip())] if pe]
    if pes:

        def reviews(m):
            ai = core.AIDirectives()
            for i, ln in m.ai_lines:
                if ln.strip().startswith('review'):
                    core.parse_ai_line(ln, ai, i, [])
            return ai.review
        old, new = reviews(omf), reviews(mf)
        for d, ev, _ in pes:
            full = f'{d}@{ev}'
            if full in old or '@' + ev in old:
                continue
            rv = new.get(full) or new.get('@' + ev)
            if rv:
                omf.ai_lines.append((0, f'review {core.qs(full)} {rv[0]}'))
                old[full] = rv
        own = omf.scenarios
        omf.scenarios = own + mf.scenarios
    n = len(omf.errs)
    oth, _ = core.build(omf)
    if pes:
        omf.scenarios, omf.errs = own, omf.errs[:n]
    return omf, oth


def cmd_scenarios(args):
    mf = core.MextFile(args.file).load()
    for n in mf.notes:
        print(_t('注意: ', 'notice: ') + n, file=sys.stderr)
    th, _ = core.build(mf)
    if not mf.scenarios:
        print(_t('{f} に [scenario 名前] の節がありません', '{f} has no [scenario name] section', f=args.file))
        return 1
    rows = run(th, mf)
    if args.against:
        omf, oth = load_against(args.against, mf)
        omf.scenarios = mf.scenarios           # 新しい側のシナリオを旧い理論にかける
        orows = {r['sc']['name']: r for r in run(oth, omf, lenient=True)}
        write_or_print(against_md(th, mf, rows, oth, omf, orows, args.file, args.against), args.output)
        return 0
    write_or_print(scenarios_md(th, mf, rows, args.file), args.output)
    return 0 if all(x[4] for r in rows for x in r['expects']) and not any(r['errs'] for r in rows) else 1


# ---------------------------------------------------------------------------
# 衝突しうる事実の組の探索
# ---------------------------------------------------------------------------
def open_leaves(th):
    """立証の手段のない要件など、規則・デフォルトで（肯定では）導かれず、W にもない原子（事実を開いたときの候補）。
    [extra] の規則・デフォルトが否定だけを導く原子（「A なら B でない」のような、事実どうしの制約）は、肯定を導くものがなければ候補に残す"""
    heads = {(r.head if r.line == 0 else abs(r.head)) for r in th.rules}
    heads |= {(c if d.kind == 'extra' else abs(c)) for d in th.defaults.values() for c in d.concl}
    heads = {h for h in heads if h > 0}
    used = {abs(b) for r in th.rules for b in r.body} | {abs(p) for d in th.defaults.values() for p in d.pre}
    W = {abs(l) for l in th.W}
    return [a.id for a in sorted(th.atoms.values(), key=lambda a: a.id)
            if a.kind in ('req', 'fact', 'extra') and a.id not in heads and a.id not in W and a.id in used]


def consistent(s):
    return not any(-x in s for x in s)


def minimal_add(lst, s, cap):
    """極小の組だけを残して s を足す。足したら True"""
    for x in lst:
        if x <= s:
            return False
    lst[:] = [x for x in lst if not s <= x]
    if len(lst) >= cap:
        return None
    lst.append(s)
    return True


def product(lists, maxsize, cap):
    """組の積（無矛盾で maxsize 以下の極小の組）。(組の一覧, 大きさか数の上限で捨てた組があったか)"""
    acc, cut = [frozenset()], False
    for lst in lists:
        nxt = []
        for a in acc:
            for b in lst:
                u = a | b
                if not consistent(u):
                    continue
                if len(u) > maxsize:
                    cut = True
                    continue
                nxt.append(u)
        nxt.sort(key=len)
        out = []
        for u in nxt:
            if any(v <= u for v in out):
                continue
            if len(out) >= cap:
                cut = True
                break
            out.append(u)
        acc = out
        if not acc:
            break
    return acc, cut


def supports(th, fixed, cands, maxsize=8, cap=48):
    """リテラル -> 導きうる候補の事実の極小の組（正当化は無視）。
    incomplete は、組の大きさ・数の上限で支えを捨てた（または、そうしたリテラルから導かれる）リテラル"""
    sup = {}
    for l in fixed:
        sup[l] = [frozenset()]
    for a in cands:
        for l in (a, -a):
            sup.setdefault(l, []).append(frozenset([l]))
    derivs = [(r.body, [r.head]) for r in th.rules] + [(d.pre, d.concl) for d in th.defaults.values()]
    incomplete = set()
    changed = True
    rounds = 0
    while changed and rounds < 200:
        changed, rounds = False, rounds + 1
        for body, heads in derivs:
            if any(b not in sup or not sup[b] for b in body):
                if any(b in incomplete for b in body):
                    for h in heads:
                        if h not in incomplete:
                            incomplete.add(h)
                            changed = True
                continue
            sets, cut = product([sup[b] for b in body], maxsize, cap)
            if cut or any(b in incomplete for b in body):
                for h in heads:
                    if h not in incomplete:
                        incomplete.add(h)
                        changed = True
            for s_ in sets:
                for h in heads:
                    lst = sup.setdefault(h, [])
                    r = minimal_add(lst, s_, cap)
                    if r is None:
                        if h not in incomplete:
                            incomplete.add(h)
                            changed = True
                    elif r:
                        changed = True
    if changed:                       # 回数の上限で止めた
        incomplete |= set(sup)
    return sup, incomplete


def reach(th, start):
    """正当化を無視した閉包（無矛盾性は見ない）"""
    S = set(start)
    changed = True
    derivs = [(r.body, [r.head]) for r in th.rules] + [(d.pre, d.concl) for d in th.defaults.values()]
    while changed:
        changed = False
        for body, heads in derivs:
            if all(b in S for b in body):
                for h in heads:
                    if h not in S:
                        S.add(h)
                        changed = True
    return S


def classify(t, a):
    exts, pref, sk, cr = solve_status(t)
    if core.w_conflicts(t):
        return 'strict', exts, pref
    use = [E for E, p in zip(exts, pref) if p and E != INCONSISTENT]
    pos = any(a in E for E in use)
    neg = any(-a in E for E in use)
    if not use and no_preferred(t, exts, pref) and any(a in E for E in exts) and any(-a in E for E in exts):
        return 'nopref', exts, pref
    if pos and neg:
        return 'unresolved', exts, pref
    if a in sk:
        return 'pos', exts, pref
    if -a in sk:
        return 'neg', exts, pref
    return 'other', exts, pref


AUTO_MIN, AUTO_MAX = 4, 12


def conflicts(th, maxsize='auto', limit=200, keep_facts=False, kinds=('concl',)):
    mf_facts = matcha_facts(th)
    fixed = [l for l in th.W if keep_facts or l not in mf_facts]
    cands = sorted({abs(l) for l in ([] if keep_facts else mf_facts)} | set(open_leaves(th)))
    auto = maxsize in (None, 'auto')
    smax = AUTO_MAX if auto else max(int(maxsize), 8)
    sup, capped = supports(th, fixed, cands, smax)
    up = reach(th, list(fixed) + [x for a in cands for x in (a, -a)])
    # 結論ごとに、結論とその否定の支えを合わせた無矛盾な組の、最小の大きさ
    pairs = {}
    excl = {m for x in th.exclusives for m in x['members']}      # 択一に並んだ主張どうしの衝突は、結論の否定としては現れない
    for a in sorted(th.atoms.values(), key=lambda a: a.id):
        if (a.kind not in kinds and a.id not in excl) or not sup.get(a.id) or not sup.get(-a.id):
            continue
        sets = []
        for s1 in sup[a.id]:
            for s2 in sup[-a.id]:
                u = s1 | s2
                if consistent(u):
                    minimal_add(sets, u, 64)
        if sets:
            pairs[a.id] = sets
    if auto:
        # 既定: 結論とその否定の支えを合わせた極小の組が、すべて入る大きさ（4〜12）
        need = max((len(u) for v in pairs.values() for u in v), default=AUTO_MIN)
        maxsize = min(max(need, AUTO_MIN), AUTO_MAX)
    maxsize = int(maxsize)
    res = {'cands': cands, 'maxsize': maxsize, 'auto': auto, 'capped': capped, 'sup': sup, 'fixed': fixed, 'keep_facts': keep_facts,
           'unresolved': [], 'nopref': [], 'impossible': 0, 'cycles': priority_cycles(th), 'checked_deciders': 0, 'strict': [], 'resolved': [], 'dead': [], 'idle_prio': [], 'checked': 0, 'truncated': False,
           'per': {}}
    # (a) 結論とその否定をともに導きうる、無矛盾な事実の組。小さい組から、結論をまたいで順に調べる（上限で打ち切っても、結論ごとに偏らない）
    jobs = []
    for a, sets in pairs.items():
        ok = [u for u in sets if len(u) <= maxsize]
        res['per'][a] = {'min': min(len(u) for u in sets), 'planned': len(ok), 'checked': 0,
                         'over': any(len(u) > maxsize for u in sets), 'kinds': set()}
        jobs += [(a, u) for u in ok]
    jobs.sort(key=lambda x: (len(x[1]), x[0], sorted(x[1])))
    candset = set(cands) | {abs(l) for l in fixed}
    found = {}
    for a, u in jobs:
        if res['checked'] >= limit:
            res['truncated'] = True
            break
        if any(v <= u for v in found.get(a, [])):
            continue
        t = variant_W(th, fixed + sorted(u, key=abs))
        kind, exts, pref = classify(t, a)
        res['checked'] += 1
        res['per'][a]['checked'] += 1
        res['per'][a]['kinds'].add(kind)
        if kind == 'unresolved':
            found.setdefault(a, []).append(u)
            # 定めていない候補のうち、一つ定めると衝突が解けるもの（決め手になる候補）
            deciders = []
            if len(res['unresolved']) < 20:
                used = {abs(x) for x in u}
                for c in cands:
                    if c in used:
                        continue
                    for sl in (c, -c):
                        k2, _, _ = classify(variant_W(th, fixed + sorted(u, key=abs) + [sl]), a)
                        res['checked_deciders'] += 1
                        if k2 in ('pos', 'neg'):
                            deciders.append((sl, k2))
            else:
                deciders = None
            res['unresolved'].append((a, u, exts, pref, t, deciders))
        elif kind == 'nopref':
            found.setdefault(a, []).append(u)
            res['nopref'].append((a, u, exts, t))
        elif kind == 'strict':
            found.setdefault(a, []).append(u)
            wc = core.w_conflicts(t)
            if any(abs(l) in candset for l, _ in wc):
                # 候補の事実どうしが（[extra] の規則・neg などで）両立しない組。ありえない事実の組なので、所見にしない
                res['impossible'] += 1
                if not any(x[0] == a for x in res['strict']):
                    res['per'][a]['kinds'].discard('strict')
                res['per'][a]['kinds'].add('impossible')
            else:
                res['strict'].append((a, u, wc))
        elif kind in ('pos', 'neg'):
            res['resolved'].append((a, u, kind))
    # (b) 働きえない主張（空の条件）: 正当化を無視すれば導けるが、無矛盾な事実の組では導けない
    for d in th.defaults.values():
        if d.kind != 'claim':
            continue
        k = d.concl[0]
        if k in up and not sup.get(k) and k not in capped:
            res['dead'].append((d, False))
    # (c) 働く場面のない例外・優先: 両方の前提を同時に満たす無矛盾な事実の組がない
    ab_of = {}
    for d in th.defaults.values():
        for j in d.just:
            if j < 0 and th.by_id[-j].kind == 'ab':
                ab_of[-j] = d.name
    for hi, lo in sorted(th.priority):
        if hi not in th.defaults or lo not in th.defaults:
            continue
        dh, dl = th.defaults[hi], th.defaults[lo]
        if dh.kind == 'failure' or dl.kind == 'failure':
            continue
        if any(p in capped for p in dh.pre + dl.pre):
            continue          # 支えを打ち切ったので、確かめられない
        sh, c1 = product([sup.get(p, []) for p in dh.pre], 10 ** 6, 10 ** 6)
        sl, c2 = product([sup.get(p, []) for p in dl.pre], 10 ** 6, 10 ** 6)
        if not sh or not sl:
            continue          # どちらかが単独で働かない（(b) で示す）
        if not any(consistent(x | y) for x in sh for y in sl):
            exc = any(ab_of.get(abs(c)) == lo for c in dh.concl)
            res['idle_prio'].append((hi, lo, exc))
    return res


def fset(th, u):
    return join(('¬' if l < 0 else '') + q(th.by_id[abs(l)].text) for l in sorted(u, key=lambda l: (abs(l), l))) if u else _t('（なし）', '(none)')


def conflicts_md(th, res, path):
    L = [_t('# 衝突の探索: {f}\n', '# Conflict search: {f}\n', f=os.path.basename(path))]
    L.append(_t('（mext conflicts の出力。事実を開いたまま、結論とその否定の衝突を生む事実の組、働きえない主張、働く場面のない例外・優先を探す。'
                '探索は、正当化を無視した支え（結論を導きうる候補の事実の極小の組）で候補を絞り、候補の組ごとに Extension を計算して確かめる。'
                'ここに出ないことは、下の範囲の外に衝突がないことを意味しない。候補は Matcha の事実と、立証の手段のない要件に限る。'
                '数値・日付の比較や、文言の意味の食い違いは、書き起こしで neg・same にしない限り見えない）\n',
                '(output of mext conflicts: with the facts left open, search for sets of facts that produce a conflict between a conclusion and its '
                'negation, claims that can never apply, and exceptions or priorities that never come into play. Candidates are narrowed by supports '
                '(minimal sets of candidate facts that can derive a conclusion, ignoring justifications), and each candidate set is checked by '
                'computing the Extensions. Absence here does not mean there is no conflict outside the range below. Candidates are limited to '
                'the facts in the Matcha file and requirements with no means of proof. Numeric or date comparisons and differences in meaning '
                'are invisible unless the transcription declares them with neg or same.)\n'))
    L.append(_t('## 探索の範囲\n', '## Range of the search\n'))
    L.append(_t('- 候補の事実: {n} 個（各候補は、成り立つ・否定が成り立つ・どちらとも定めない、の三通り）{k}',
                '- candidate facts: {n} (each may hold, be negated, or be left open){k}', n=len(res['cands']),
                k=_t('。Matcha の事実は固定（--keep-facts）', '; the Matcha facts are fixed (--keep-facts)') if res['keep_facts'] else ''))
    L.append(_t('- 事実の組の大きさの上限: {m}{a}', '- maximum size of a set of facts: {m}{a}', m=res['maxsize'],
                a=_t('（自動: 結論とその否定をともに導く極小の組がすべて入る大きさ。{lo}〜{hi}。--size で変えられる）',
                     ' (auto: large enough for every minimal set deriving a conclusion and its negation, {lo} to {hi}; change with --size)',
                     lo=AUTO_MIN, hi=AUTO_MAX) if res.get('auto') else ''))
    L.append(_t('- Extension を計算して確かめた組: {c}{t}', '- sets checked by computing Extensions: {c}{t}', c=res['checked'],
                t=_t('（上限に達して打ち切った。--limit で増やせる）', ' (stopped at the limit; raise it with --limit)') if res['truncated'] else ''))
    if res.get('impossible'):
        L.append(_t('- 候補の事実どうしが規則（[extra] の規則、neg など）のもとで両立しないので飛ばした組: {n}',
                    '- sets skipped because their candidate facts are incompatible under the rules ([extra] rules, neg, etc.): {n}', n=res['impossible']))
    if res.get('checked_deciders'):
        L.append(_t('- 決め手になる候補を調べるために計算した組: {n}', '- sets computed to find deciding candidates: {n}', n=res['checked_deciders']))
    if res['capped']:
        L.append(_t('- 支え（導きうる事実の組）を大きさ・数の上限で打ち切ったリテラル: {n} 個。それらについては衝突が漏れうるほか、'
                    '(b)(c) は判定せずに飛ばした',
                    '- literals whose supports (sets of facts that can derive them) were cut off by size or number: {n}. Conflicts involving them may be '
                    'missing, and (b) and (c) skip them', n=len(res['capped'])))
    L.append('')
    if res.get('per'):
        L.append(_t('### 結論ごとの探索\n', '### Search per conclusion\n'))
        L.append(_t('結論とその否定をともに導きうる結論ごとに、両方を導く無矛盾な事実の組の最小の大きさと、調べた組の数。'
                    '衝突の見つかった組を含む、より大きな組は調べない。「調べていない」は、この結論について一組も Extension を計算していないことを示す（衝突がないとは言えない）。\n',
                    'For each conclusion whose negation can also be derived: the smallest consistent set of facts deriving both, and how many sets '
                    'were checked (larger sets containing one with a conflict are skipped). “Not checked” means no Extension was computed for this conclusion (no claim that it has no conflict).\n'))
        L.append(_t('| 結論 | 最小の組 | 調べた組 | 結果 |', '| conclusion | smallest set | sets checked | result |'))
        L.append('|---|---|---|---|')
        names = {'unresolved': _t('解消されない衝突', 'unresolved'), 'pos': _t('成り立つ側で解消', 'resolved for it'),
                 'neg': _t('否定の側で解消', 'resolved against it'), 'strict': _t('確定規則で矛盾', 'strict contradiction'),
                 'other': _t('どちらも出ない', 'neither'), 'nopref': _t('preferred Extension なし', 'no preferred Extension'),
                 'impossible': _t('両立しない事実の組（飛ばした）', 'incompatible facts (skipped)')}
        for a, p in sorted(res['per'].items(), key=lambda x: (x[1]['checked'] > 0, x[0])):
            if p['checked'] == 0:
                r = _t('**調べていない**', '**not checked**') + (_t('（上限 {m} を超える）', ' (exceeds the limit {m})', m=res['maxsize'])
                                                                if p['planned'] == 0 else _t('（確かめる組の上限で打ち切り）', ' (stopped at --limit)'))
            else:
                r = join(names[k] for k in sorted(p['kinds']))
                if p['checked'] < p['planned']:
                    r += _t('（{n} 組のうち {c} 組）', ' ({c} of {n} sets)', n=p['planned'], c=p['checked'])
                if p['over']:
                    r += _t('。上限を超える組もある', '; some sets exceed the size limit')
            L.append(f'| {esc(th.by_id[a].text)} | {p["min"]} | {p["checked"]} | {esc(r)} |')
        L.append('')
    L.append(_t('## (a) 解消されない衝突\n', '## (a) Unresolved conflicts\n'))
    L.append(_t('結論とその否定が、別々の preferred Extension に入る（優先で決まらない）事実の組。極小のものだけを示す。'
                '「事実の組」に挙げない候補は、成り立つとも否定ともしていない（定めない）。'
                '「決め手になる候補」は、定めていない候補のうち、それ一つを成り立つ（または否定）と定めると衝突が解けるもの'
                '（+ は結論が、¬ は否定が成り立つ）。衝突は、それらが定まらないときに起きている。\n\n'
                '出たものは、原文に照らして三つに分ける: 原文の欠陥（規範が衝突を解いていない）、書き起こしの誤り（優先・same・neg の書き落とし）、'
                '原文が意図して開いたままにしているもの（決着しないことが読みである。文学・論説に多い）。三つ目を、衝突を消すために優先を足して閉じない。'
                '優先を足すなら、原文の根拠を :: 優先 の行の // 注とメモに残す。原文が勝ち負けを言っていないなら、優先は書かない。\n',
                'Sets of facts under which a conclusion and its negation fall into different preferred Extensions (no priority decides). Minimal sets only. '
                'Candidates not listed in the set are left open (neither holding nor negated). “Deciding candidates” are open candidates that resolve the '
                'conflict when fixed alone (+: the conclusion holds, ¬: its negation holds); the conflict arises while they are undecided.\n\n'
                'Sort each finding against the source into one of three: a defect of the source (the norms do not resolve the conflict), a transcription '
                'error (a missing priority, same or neg), or something the source deliberately leaves open (the lack of resolution is the reading; common '
                'in literature and essays). Do not close the third kind by adding a priority just to remove the conflict. If you add a priority, record '
                'its grounds in the source in a // note on the :: priority line and in the memo. If the source does not say which side wins, do not add a priority.\n'))
    if res['unresolved']:
        L.append(_t('| 結論 | 事実の組 | 決め手になる候補 | Extension |', '| conclusion | set of facts | deciding candidates | Extensions |'))
        L.append('|---|---|---|---|')
        for a, u, exts, pref, t, deciders in res['unresolved']:
            gen = []
            for E, p in zip(exts, pref):
                if p and E != INCONSISTENT and (a in E or -a in E):
                    g = [n for n in core.generating(t, E) if t.defaults[n].kind in ('claim', 'extra', 'eval')]
                    gen.append(('+' if a in E else '¬') + ('(' + ', '.join(g) + ')' if g else ''))
            if deciders is None:
                op = _t('（調べていない）', '(not checked)')
            elif not deciders:
                op = _t('（なし: どれを一つ定めても解けない）', '(none: fixing any one does not resolve it)')
            else:
                op = join(('¬' if sl < 0 else '') + q(th.by_id[abs(sl)].text) + ' → ' + ('+' if k == 'pos' else '¬') for sl, k in deciders[:8]) \
                    + (_t(' ほか {n} 個', ' and {n} more', n=len(deciders) - 8) if len(deciders) > 8 else '')
            L.append(f'| {esc(th.by_id[a].text)} | {esc(fset(th, u))} | {esc(op)} | {esc(" / ".join(gen))} |')
    else:
        L.append(_t('範囲内には見つからなかった。', 'None found within the range.')
                 + (_t('（preferred Extension がなくなる組は (a\'\') に示す）', ' (sets that leave no preferred Extension are in (a\'\'))') if res['nopref'] else ''))
    L.append('')
    if res['nopref'] or res['cycles']:
        L.append(_t('## (a\'\') preferred Extension のない事実の組（優先の循環）\n',
                    '## (a\'\') Sets of facts with no preferred Extension (cyclic priority)\n'))
        if res['cycles']:
            L.append(_t('優先が循環している: {p}。互いに !> を書くと、こうなる。結論とその否定が別々の Extension に入るのに、'
                        'どの Extension も優先を尊重して生成できず、preferred Extension が一つもなくなる。'
                        '規範が互いに相手を退けると言っている（矛盾した命令）形であり、(a) と同じく原文に照らして三つに分ける。'
                        '原文がどちらが勝つかを言っていないなら、どちらの !> も書かずに (a) の衝突として残し、優先は別の書き起こし（alt）で書き分ける。\n',
                        'The priority is cyclic: {p}. This happens when two claims are written as exceptions to each other with !>. A conclusion and '
                        'its negation fall into different Extensions, but none of them can be generated respecting the priority, so there is no '
                        'preferred Extension at all. It is the form of norms that each override the other (contradictory orders); sort it against '
                        'the source as in (a). If the source does not say which side wins, write neither !> so that it remains an (a) conflict, and '
                        'write the priorities in alternative transcriptions (alt).\n',
                        p=', '.join(f'{a} > {b}' for a, b in res['cycles'])))
        if res['nopref']:
            L.append(_t('| 結論 | 事実の組 | Extension |', '| conclusion | set of facts | Extensions |'))
            L.append('|---|---|---|')
            for a, u, exts, t in res['nopref']:
                gen = []
                for E in exts:
                    if E != INCONSISTENT and (a in E or -a in E):
                        g = [n for n in core.generating(t, E) if t.defaults[n].kind in ('claim', 'extra', 'eval')]
                        gen.append(('+' if a in E else '¬') + ('(' + ', '.join(g) + ')' if g else ''))
                L.append(f'| {esc(th.by_id[a].text)} | {esc(fset(th, u))} | {esc(" / ".join(gen))} |')
        else:
            L.append(_t('範囲内には、preferred Extension がなくなる事実の組は見つからなかった。',
                        'Within the range, no set of facts leaves no preferred Extension.'))
        L.append('')
    if res['strict']:
        L.append(_t('## (a\') 確定規則だけで矛盾する事実の組\n', '## (a\') Sets of facts contradictory under the strict rules alone\n'))
        L.append(_t('この組では W と確定規則だけで結論とその否定が導け、理論全体が矛盾する（評価のないあてはめや [extra] の規則が衝突している）。\n',
                    'Under these sets the facts and the strict rules alone derive a conclusion and its negation, so the whole theory is inconsistent '
                    '(applications without an evaluation or [extra] rules conflict).\n'))
        for a, u, wc in res['strict']:
            L.append(f'- {q(th.by_id[a].text)}: {fset(th, u)}')
        L.append('')
    L.append(_t('## (b) 働きえない主張（空の条件）\n', '## (b) Claims that can never apply (vacuous conditions)\n'))
    if res['dead']:
        for d, unsure in res['dead']:
            L.append(_t('- {k}（{loc}）: 要件を満たすには、ある事実とその否定が両方要る{u}',
                        '- {k} ({loc}): its requirements need a fact and its negation at once{u}',
                        k=q(th.by_id[d.concl[0]].text), loc=d.note,
                        u=_t('（支えの打ち切りがあったので、確定ではない）', ' (not certain: supports were cut off)') if unsure else ''))
    else:
        L.append(_t('範囲内には見つからなかった。', 'None found within the range.'))
    L.append('')
    L.append(_t('## (c) 働く場面のない例外・優先\n', '## (c) Exceptions or priorities that never come into play\n'))
    if res['idle_prio']:
        for hi, lo, exc in res['idle_prio']:
            L.append(_t('- {k} {h} > {l}: 両方の主張の前提を同時に満たす無矛盾な事実の組がない（{w}）',
                        '- {k} {h} > {l}: no consistent set of facts satisfies the premises of both ({w})',
                        k=_t('例外', 'exception') if exc else _t('優先', 'priority'), h=hi, l=lo,
                        w=_t('例外が働く場面では原則がもともと働かない', 'wherever the exception applies, the rule does not apply anyway')))
    else:
        L.append(_t('範囲内には見つからなかった。', 'None found within the range.'))
    L.append('')
    if res['resolved']:
        L.append(_t('## 優先で解消される衝突（参考）\n', '## Conflicts resolved by priority (for reference)\n'))
        for a, u, kind in res['resolved'][:30]:
            L.append(_t('- {c}: {u} → {w}', '- {c}: {u} → {w}', c=q(th.by_id[a].text), u=fset(th, u),
                        w=_t('成り立つ', 'holds') if kind == 'pos' else _t('否定が成り立つ', 'negation holds')))
        if len(res['resolved']) > 30:
            L.append(_t('- ほか {n} 組', '- and {n} more', n=len(res['resolved']) - 30))
        L.append('')
    return '\n'.join(L)


def cmd_conflicts(args):
    mf = core.MextFile(args.file).load()
    th, _ = core.build(mf)
    res = conflicts(th, maxsize=args.size, limit=args.limit, keep_facts=args.keep_facts,
                    kinds=('concl', 'claim', 'req', 'eval', 'issue', 'extra', 'aux') if args.all else ('concl',))
    write_or_print(conflicts_md(th, res, args.file), args.output)
    return 0


def add_parsers(sub):
    p = sub.add_parser('scenarios', help='シナリオ（事実の組）ごとの帰結と期待の検査 / run [scenario] sections and check expectations')
    p.add_argument('file')
    p.add_argument('--against', metavar='OLD.mext', help='同じシナリオを旧い理論にもかけて、帰結の変化を示す / regression against an old theory')
    p.add_argument('-o', '--output')
    p = sub.add_parser('conflicts', help='衝突を生む事実の組・働きえない主張・働かない例外の探索 / search for conflicts, vacuous claims and idle exceptions')
    p.add_argument('file')
    p.add_argument('--size', default='auto', help='事実の組の大きさの上限（整数か auto。既定 auto: 結論とその否定を導く極小の組がすべて入る大きさ、4〜12） / maximum size of a set of facts (integer or auto)')
    p.add_argument('--limit', type=int, default=200, help='Extension を計算して確かめる組の上限（既定 200） / maximum number of sets checked')
    p.add_argument('--keep-facts', action='store_true', help='Matcha の事実を固定し、立証の手段のない要件だけを開く / keep the Matcha facts fixed')
    p.add_argument('--all', action='store_true', help='結論だけでなく、主張・要件などの衝突も示す / also report conflicts of claims, requirements, etc.')
    p.add_argument('-o', '--output')
    return {'scenarios': cmd_scenarios, 'conflicts': cmd_conflicts}
