# -*- coding: utf-8 -*-
"""要点の候補（points）: レポートの冒頭の「要点」に載せうる、mext ならではの所見の候補を機械的に集め、影響の順に並べる。

集めるもの（種類）:
- 衝突: 書かれた事実のもとで preferred Extension が分かれる最終的な結論（影響 大）、
  事実を開いたときに解消されない衝突・preferred のない組を生む結論（mext conflicts の (a)(a'')。影響 中）
- 論証の飛躍: 著者の印（+ / !）と食い違う帰結、懐疑的に外れた予測（[claimed]）、
  成り立たない（否定も成り立たない）最終的な結論（影響 大）
- 評価しだい: 単独で外すと最終的な結論が成り立たなくなる評価（sensitivity。影響 大。一部の Extension に残るなら中）
- 補った前提しだい: 同じく、書き起こした者が補った前提（[ai] supplied）や [extra] の前提。
  補った要件のために成り立たない結論も
- 空振りの要件: どんな無矛盾な事実の組でも働かない主張（conflicts の (b)）、立証の手段のない要件・循環した定義（lint）（影響 小）
- 働かない例外: 働く場面のない例外・優先（conflicts の (c)。影響 小）

どれを要点に採るか、どう言うかは、レポートを書く者（AI・人）が決める。ここに出るのは書き起こしの上での話である。
"""
import os

try:
    from . import core, analysis, scenarios
    from .i18n import t as _t, join, q
except ImportError:            # パッケージとしてではなく直接実行された場合
    import core                # noqa: E402
    import analysis            # noqa: E402
    import scenarios           # noqa: E402
    from i18n import t as _t, join, q  # noqa: E402
INCONSISTENT = core.INCONSISTENT

# 種類の並び（同じ影響のなかでの順）と表示
KINDS = ['conflict', 'reading', 'leap', 'eval', 'supplied', 'dead', 'idle']


def kind_name(k):
    return {'conflict': _t('衝突', 'conflict'), 'reading': _t('読みしだい', 'hinges on the reading'), 'leap': _t('論証の飛躍', 'gap in the argument'),
            'eval': _t('評価しだい', 'hinges on an evaluation'), 'supplied': _t('補った前提しだい', 'hinges on a supplied premise'),
            'dead': _t('空振りの要件', 'idle requirement'), 'idle': _t('働かない例外', 'idle exception')}[k]


def impact_name(i):
    return {3: _t('大（結論が変わる）', 'high (a conclusion changes)'),
            2: _t('中（一部の事例・Extension だけ）', 'medium (only some cases / Extensions)'),
            1: _t('小（結論は変わらないが、要件・例外が働かない）', 'low (no conclusion changes; a requirement or exception is idle)')}[i]


class Point:
    def __init__(self, kind, impact, where, what, attack, more, weight=0):
        self.kind, self.impact, self.where, self.what, self.attack, self.more, self.weight = \
            kind, impact, where, what, attack, more, weight


def esc(s):
    return s.replace('|', '\\|').replace('\n', ' ')


def loc(th, line, file=None, with_source=True):
    """.matcha の行と、その直前の // 出典: の注（原文の言葉での場所）"""
    if not isinstance(line, int) or line <= 0:
        return ''
    s = analysis.where(th, line, file)
    if with_source:
        sn = analysis.source_note(th, line, file)
        if sn:
            s += _t('（{n}）', ' ({n})', n=sn if len(sn) <= 60 else sn[:59] + '…')
    return s


def claims_of(th, l):
    """l か ¬l を結論とする主張"""
    return [d for d in th.defaults.values() if d.kind == 'claim' and (l in d.concl[1:] or -l in d.concl[1:])]


def claims_where(th, l, limit=3):
    ds = sorted(claims_of(th, l), key=lambda d: (d.line or 0))
    xs = [d.name + ' ' + loc(th, d.line, getattr(d, 'file', None)) for d in ds[:limit]]
    return join(xs) + (_t(' ほか {n}', ' and {n} more', n=len(ds) - limit) if len(ds) > limit else '')


def short_fset(th, u, n=3, w=40):
    xs = sorted(u, key=lambda l: (abs(l), l))
    out = [('¬' if l < 0 else '') + q((lambda t: t if len(t) <= w else t[:w - 1] + '…')(th.by_id[abs(l)].text)) for l in xs[:n]]
    return join(out) + (_t(' ほか {k} 個', ' and {k} more', k=len(xs) - n) if len(xs) > n else '')


def cand_where(th, c):
    return loc(th, c.line, analysis.cand_file(th, c)) if c.line else ''


def collect(th, mf, path, do_conflicts=True, size='auto', limit=200, case_facts=()):
    """case_facts: シナリオで足した事実（事例の事実なので、補った前提として扱わない）"""
    case_facts = set(case_facts)
    in_scenario = bool(getattr(th, 'scenario_sc', None))
    exts, pref, _ = core.solve(th)
    sc = core.scope(th, exts, pref)
    sk, cr = core.summarize(th, exts, pref)
    sk, cr = sk or set(), cr or set()
    base = os.path.basename(path)
    finals = sc['finals']
    shown = list(dict.fromkeys((-l if -l in sk else l) for l in finals))
    targets = [l for l in shown if l in sk or l in cr]
    pts = []
    info = {'n_ext': len(exts), 'n_pref': sum(1 for p in pref if p), 'finals': len(shown), 'w_conflict': core.w_conflict_text(th)}
    live = [(i, E) for i, (E, p) in enumerate(zip(exts, pref), 1) if p and E != INCONSISTENT]

    # --- 感度分析（評価しだい・補った前提しだい、衝突の攻めどころ）
    res = analysis.sensitivity(th, targets or None) if targets else None
    info['sens'] = res['grid_desc'] if res else None
    cands = {c.id: c for c in res['cands']} if res else {}

    def decisive(l, n=3):
        p = (res or {}).get('per', {}).get(l) if res else None
        if not p:
            return []
        return [cands[x] for x in p['singles'] if cands[x].kind != 'claim'][:n]

    def cand_label(c):
        return analysis.short(c, 40)

    # --- 衝突（書かれた事実のもとで）
    split = []
    for l in shown:
        if l not in sk and l in cr and -l not in split:
            split.append(l)

    def excl(l):
        ks = {d.concl[0] for d in th.defaults.values() if d.kind == 'claim' and l in d.concl[1:]}
        return [th.lit_text(e['atom']) for e in th.exclusives if ks & set(e['members'])]
    for l in split:
        ins = [f'E{i}' for i, E in live if l in E]
        outs = [f'E{i}' for i, E in live if l not in E]
        neg = [f'E{i}' for i, E in live if -l in E]
        gen = sorted({n for i, E in live for n in core.generating(th, E) if th.defaults[n].kind == 'claim' and set(th.defaults[n].concl[1:]) & {l, -l}})
        dec = decisive(l)
        if set(neg) == set(outs):
            attack = _t('どちらの主張を優先するか（{g}）を原文が決めているか。決めていなければ、それが原文の論証の状態',
                        'whether the source decides which claim prevails ({g}); if it does not, that is the state of its argument',
                        g=join(gen) or '-')
        elif excl(l):
            attack = _t('答えを択一とする宣言（{o}）を原文が支えるか、どれが勝つかを原文が決めているか',
                        'whether the source supports the declared exclusiveness ({o}), and whether it decides which one prevails', o=join(q(x) for x in excl(l)))
        else:
            attack = _t('Extension を分ける対立は前提の側にある（{b} で何が働かないかを mext explain でたどる）',
                        'the conflict that splits the Extensions lies in the premises (trace with mext explain what fails in {b})',
                        b=', '.join(outs))
        if dec:
            attack += _t('。決め手: ', '. Decisive: ') + join(cand_label(c) for c in dec)
        pts.append(Point('conflict', 3, claims_where(th, l),
                         _t('{c}は書かれた規範（条文など）だけでは決まらない: preferred Extension が分かれる（{a} では成り立ち、{b} では{n}）',
                            '{c} is not settled by the written norms alone: the preferred Extensions split (it holds in {a}; in {b} {n})',
                            c=q(th.lit_text(l)), a=', '.join(ins), b=', '.join(outs),
                            n=_t('否定が成り立つ', 'its negation holds') if set(neg) == set(outs) else _t('成り立たない', 'it does not hold')),
                         attack, f'mext summary {base} / mext explain {base} {ins[0] if ins else "E1"} …', weight=10))
    if exts and not any(pref):
        cyc = scenarios.priority_cycles(th)
        pts.append(Point('conflict', 3, '[priority]',
                         _t('書かれた事実のもとで preferred Extension が一つもない（優先の循環{c}）',
                            'there is no preferred Extension under the written facts (cyclic priority{c})',
                            c=(': ' + ', '.join(f'{a} > {b}' for a, b in cyc)) if cyc else ''),
                         _t('どちらの !> / :: 優先 を原文が言っているか', 'which !> / :: priority the source actually states'),
                         f'mext lint {base} / mext conflicts {base}', weight=20))

    # --- 論証の飛躍: 著者の印との食い違い
    for l, m, line, desc in th.marks:
        if not live:
            break
        bad = [f'E{i}' for i, E in live if ((l not in E) if m == '+' else (l in E))]
        if bad:
            pts.append(Point('leap', 3, str(line),
                             _t('著者は{d}が{w}とするが、書き起こしの上では {e} でそうならない',
                                'the author marks {d} as {w}, but in the transcription it is not so in {e}',
                                d=q(desc), w=_t('成り立つ', 'holding') if m == '+' else _t('成り立たない', 'failing'), e=', '.join(bad)),
                             _t('欠けた要件か、それを打ち負かす主張（mext explain でたどる）。書き起こしの誤りでないかも確かめる',
                                'the missing requirement or the defeating claim (trace with mext explain); also check for a transcription error'),
                             f'mext report {base}', weight=len(bad)))
    # 予測（[claimed]）の外れ
    if mf.ext_claims and not in_scenario:      # 予測は本体の理論についてのもの
        # mext verify の既定（信憑的: いずれかの Extension で成り立つ）で外れた予測だけを候補にする
        # （Extension ごとに予測を書く使い方では、懐疑的に外れるのは当然なので）
        for (name, ok, why), (_, _, items) in zip(analysis.verify_claims(th, mf), mf.ext_claims):
            if not ok:
                pts.append(Point('leap', 3, f'[claimed] {name}',
                                 _t('事前の予測 {n}（{x}）がどの Extension でも成り立たない{w}', 'the prior prediction {n} ({x}) holds in no Extension{w}',
                                    n=name, x=join(items[:3]) + ('…' if len(items) > 3 else ''), w=(': ' + why) if why else ''),
                                 _t('外れた理由が、原文の飛躍か、書き起こしの誤りか、予測（直観）の誤りかを分ける',
                                    'decide whether the miss is a gap in the source, a transcription error, or a wrong intuition'),
                                 f'mext verify {base}', weight=1))
    # 成り立たない最終的な結論（否定も成り立たず、Extension が分かれてもいない）
    failed = {k for k, m, _, _ in th.marks if m == '!'}
    supplied_block = {x for cid, x in (res or {}).get('appear', []) if cands.get(cid) and cands[cid].kind == 'supplied-req'} if res else set()
    # 規範だけの書き起こしでは、事例（シナリオ）ごとに働かない結論があるのは当然なので、シナリオをかけても候補にしない
    norms_only = 'norms-only' in mf.options
    done = set()
    for l in shown:
        if l in sk or -l in sk or l in cr or -l in cr or abs(l) in done:
            continue
        done.add(abs(l))
        ds = claims_of(th, l)
        if any(d.concl[0] in failed for d in ds):
            continue           # 著者が ! で不成立とした主張
        if l in supplied_block:
            sr = [cid for cid, x in res['appear'] if x == l and cands[cid].kind == 'supplied-req']
            pts.append(Point('supplied', 3, claims_where(th, l),
                             _t('{c}は、書き起こした者が補った要件（{i}）のためだけに成り立たない', '{c} fails only because of a requirement supplied by the transcriber ({i})',
                                c=q(th.lit_text(l)), i=join(analysis.short(cands[x], 40) for x in sr)),
                             _t('その要件を補ったことが正しいか（原文に照らす）', 'whether supplying that requirement is right (check the source)'),
                             f'mext sensitivity {base}', weight=1))
            continue
        if norms_only:
            continue           # 規範だけの書き起こし: 事実はシナリオで与えるので、書かれた事実のもとで導けないのは当然
        pts.append(Point('leap', 3, claims_where(th, l),
                         _t('最終的な結論{c}が、書き起こしの上で導けない（否定も導けない）', 'the final conclusion {c} cannot be derived in the transcription (nor its negation)',
                            c=q(th.lit_text(l))),
                         _t('欠けた要件・事実（mext explain でたどる）。原文が立証を省いているのか、書き起こしの漏れか',
                            'the missing requirement or fact (trace with mext explain): does the source skip the proof, or did the transcription miss it?'),
                         f'mext explain {base} E1 …', weight=1))

    # --- 評価しだい・補った前提しだい（単独で外すと最終的な結論が成り立たなくなる前提。前提ごとにまとめる）
    if res:
        by = {}
        for l in targets:
            p = res['per'].get(l)
            if not p:
                continue
            for x in p['singles']:
                c = cands[x]
                if c.key[0] == 'f' and c.key[1] in case_facts and not getattr(c, 'supplied', False):
                    continue       # シナリオの事実（事例の事実）
                sup = getattr(c, 'supplied', False) or c.kind in ('extra', 'extra-fact', 'supplied-req')
                if c.kind == 'claim' and not sup:
                    continue
                if not (c.kind.startswith('eval') or sup):
                    continue
                d = by.setdefault(x, {'all': [], 'partial': []})
                d['partial' if x in p.get('partial', ()) or l not in sk else 'all'].append(l)
        for x, d in by.items():
            c = cands[x]
            sup = getattr(c, 'supplied', False) or c.kind in ('extra', 'extra-fact', 'supplied-req')
            ls = d['all'] or d['partial']
            names = q(th.lit_text(ls[0])) + (_t(' ほか {n} 個', ' and {n} more', n=len(ls) - 1) if len(ls) > 1 else '')
            impact = 3 if d['all'] else 2
            rv = c.review
            if sup:
                what = _t('{c}を外すと{x}が成り立たなくなる。原文にない前提（{k}）', 'removing {c} defeats {x}; it is not in the source ({k})',
                          c=cand_label(c), x=names, k=_t('[extra]', '[extra]') if c.kind.startswith('extra') else _t('補った前提', 'supplied'))
                attack = _t('この前提を補ってよいか。原文の別の箇所が支えるか', 'whether this premise may be supplied; whether another part of the source supports it')
            else:
                what = _t('{c}を外す（review reject）と{x}が成り立たなくなる', 'rejecting {c} defeats {x}', c=cand_label(c), x=names)
                attack = _t('この評価を争う', 'contest this evaluation')
                if rv == 'doubtful':
                    attack += _t('（AI も doubtful とした）', ' (the AI also marked it doubtful)')
                elif not rv:
                    attack += _t('（未審査）', ' (unreviewed)')
                why = analysis.review_note(th, c)
                if why:
                    attack += _t('。AI の理由: ', '. AI’s reason: ') + (why if len(why) <= 60 else why[:59] + '…')
            if impact == 2 and d['partial'] and not d['all']:
                what += _t('（一部の Extension には残る、または一部の Extension でだけ成り立つ結論）', ' (it remains in some Extensions, or the conclusion holds only in some)')
            w = len(d['all']) * 3 + len(d['partial']) + (5 if rv == 'doubtful' else (2 if not rv and not sup else 0)) + (4 if sup else 0)
            pts.append(Point('supplied' if sup else 'eval', impact, cand_where(th, c), what, attack,
                             f'mext sensitivity {base}', weight=w))

    # --- 事実を開いたときの衝突・働きえない主張・働かない例外（conflicts）
    if do_conflicts:
        cres = scenarios.conflicts(th, maxsize=size, limit=limit)
        info['conflicts'] = _t('事実の組の大きさ {m} まで、{c} 組を計算{t}', 'sets of facts up to size {m}; {c} sets computed{t}',
                               m=cres['maxsize'], c=cres['checked'],
                               t=_t('（上限で打ち切り）', ' (stopped at the limit)') if cres['truncated'] else '')
        seen = set(abs(l) for l in split)
        per = {}
        for a, u, exts2, pref2, t, deciders in cres['unresolved']:
            per.setdefault(a, []).append((u, deciders))
        for a, lst in per.items():
            if a in seen:
                continue
            u, deciders = min(lst, key=lambda x: len(x[0]))
            dec = join(('¬' if sl < 0 else '') + q(th.by_id[abs(sl)].text) for sl, k in (deciders or [])[:3])
            pts.append(Point('conflict', 2, claims_where(th, a),
                             _t('{c}は、事実の組によっては書かれた規範だけでは決まらない（例: {u}。衝突する極小の組 {n} 通り）',
                                '{c} is not settled by the norms under some sets of facts (e.g. {u}; {n} minimal sets)',
                                c=q(th.by_id[a].text), u=short_fset(th, u), n=len(lst)),
                             _t('どちらを優先するかを原文が決めているか', 'whether the source decides which side prevails')
                             + (_t('。決め手になる事実: ', '. Deciding facts: ') + dec if dec else ''),
                             f'mext conflicts {base}', weight=len(lst)))
        nop = {}
        for a, u, exts2, t in cres['nopref']:
            nop.setdefault(a, []).append(u)
        for a, lst in nop.items():
            if a in seen or a in per:
                continue
            pts.append(Point('conflict', 2, claims_where(th, a),
                             _t('{c}について、事実の組によっては preferred Extension がなくなる（優先の循環。例: {u}）',
                                'for {c}, some sets of facts leave no preferred Extension (cyclic priority; e.g. {u})',
                                c=q(th.by_id[a].text), u=short_fset(th, min(lst, key=len))),
                             _t('互いの !> のどちらを原文が言っているか', 'which of the mutual !> the source actually states'),
                             f'mext conflicts {base}', weight=len(lst)))
        for d, unsure in cres['dead']:
            pts.append(Point('dead', 1, loc(th, d.line, getattr(d, 'file', None)),
                             _t('主張 {n}（{c}）は、どんな無矛盾な事実のもとでも働かない（要件がある事実とその否定を同時に求める）',
                                'claim {n} ({c}) applies under no consistent set of facts (its requirements need a fact and its negation)',
                                n=d.name, c=q(th.lit_text(d.concl[1] if len(d.concl) > 1 else d.concl[0]))),
                             _t('要件の書き方（AND / OR、neg）が原文どおりか', 'whether the requirements (AND / OR, neg) follow the source'),
                             f'mext conflicts {base}', weight=0))
        for hi, lo, exc in cres['idle_prio']:
            dh = th.defaults[hi]
            pts.append(Point('idle', 1, loc(th, dh.line, getattr(dh, 'file', None)),
                             _t('{k} {h} > {l} は働く場面がない（例外が働く事実のもとでは、原則がもともと働かない）',
                                'the {k} {h} > {l} never comes into play (wherever the exception applies, the rule does not apply anyway)',
                                k=_t('例外', 'exception') if exc else _t('優先', 'priority'), h=hi, l=lo),
                             _t('例外の要件と原則の要件の書き方が原文どおりか', 'whether the requirements of the exception and the rule follow the source'),
                             f'mext conflicts {base}', weight=0))
    else:
        info['conflicts'] = None

    # --- lint の「立証の手段のない要件」「循環した定義」
    lw = analysis.lint(th, mf, exts, pref)
    unp = [x for x in lw if x[2] == '立証の手段のない要件' and x[0] == '警告']
    if unp:
        pts.append(Point('dead', 1, join(x[1] for x in unp[:4]) + ('…' if len(unp) > 4 else ''),
                         _t('立証の手段のない要件が {n} 個ある（事実も下位の要件もない）。それを含む主張は働かない',
                            '{n} requirements have no means of proof (no facts, no sub-requirements); claims containing them cannot apply', n=len(unp)),
                         _t('原文の論証の穴か、書き起こしの漏れか', 'a gap in the source, or an omission in the transcription?'),
                         f'mext lint {base}', weight=len(unp)))
    for x in lw:
        if x[2] == '循環した定義':
            pts.append(Point('dead', 1, x[1], _t('循環した定義: ', 'circular definition: ') + x[3].split('。')[0].split('. ')[0],
                             _t('循環を断つ（どれかを事実か別の要件に結ぶ）', 'break the cycle (connect one of them to a fact or another requirement)'),
                             f'mext lint {base}', weight=0))

    order = {k: i for i, k in enumerate(KINDS)}
    # 影響の順。同じ影響なら種類の順（衝突・飛躍・評価しだい・補った前提しだい…）、次に重み
    pts.sort(key=lambda p: (-p.impact, order[p.kind], -p.weight))
    return pts, info


def working_claims(row, k, keys):
    """鍵 k の結論かその否定を結論とする主張のうち、この事例の preferred Extension のどれかで働くもの"""
    t = row['th']
    gen = {n for E, p in zip(row['exts'], row['pref']) if p for n in core.generating(t, E)}
    return [d for d in t.defaults.values() if d.kind == 'claim' and d.name in gen and any(keys[abs(c)] == k for c in d.concl[1:])]


def divided_where(th0, oth0, r, o, ks, limit=3):
    """読みで結論が分かれた所: この事例で、一方の読みでだけその結論（か否定）に働く主張。対応はラベルでとる（0.15.3）。
    位置は本体の行。本体にない主張は、別の読みの行にその旨を添える"""
    out = {}
    for k in ks:
        a, b = ({(d.name if d.name in th.labels else (side, d.name)): d for d in working_claims(row, k, scenarios.atom_keys(th))}
                for side, th, row in ((0, th0, r), (1, oth0, o)))
        only = [x for x in b if x not in a] + [x for x in a if x not in b]
        for x in only or list(a):
            if x in out:
                continue
            here = th0.defaults.get(x) if isinstance(x, str) else a.get(x)
            d, th = (here, th0) if here is not None else (b[x], oth0)
            out[x] = d.name + ' ' + loc(th, d.line, getattr(d, 'file', None)) + ('' if th is th0 else _t('（別の読み）', ' (other reading)'))
    xs = list(out.values())
    if not xs:       # どちらでも働く主張がない（矛盾・preferred なしなど）: 結論を持つ主張を挙げる
        keys = scenarios.atom_keys(th0)
        return join(dict.fromkeys(w for l in core.final_conclusions(th0) if keys[abs(l)] in ks for w in [claims_where(th0, l, 1)] if w))
    return join(xs[:limit]) + (_t(' ほか {n}', ' and {n} more', n=len(xs) - limit) if len(xs) > limit else '')


def reading_points(th0, mf, path, alt_path, scenario=None):
    """別の読み（X.alt-*.mext）にかけて、最終的な結論の成否が変わる事例: 「読みしだい」の候補（0.10.2）。
    事例は、書かれた事実（規範だけの書き起こしでなければ）と、本体の [scenario]（--scenario ならその一つ）"""
    analysis.warn_mismatch(core.MextFile(alt_path).load())
    omf, oth0 = scenarios.load_against(alt_path, mf)
    keys, okeys = scenarios.atom_keys(th0), scenarios.atom_keys(oth0)
    finals = {keys[abs(l)]: abs(l) for l in core.final_conclusions(th0)}
    finals.update({okeys[abs(l)]: None for l in core.final_conclusions(oth0) if okeys[abs(l)] not in finals})
    cases = []        # (事例の名前, 本体の行, 別の読みの行)
    if scenario is None and 'norms-only' not in mf.options:
        def row(t):
            exts, pref, sk, cr = scenarios.solve_status(t)
            return {'th': t, 'exts': exts, 'pref': pref, 'sk': sk, 'cr': cr, 'inconsistent': bool(core.w_conflicts(t)), 'nopref': scenarios.no_preferred(t, exts, pref)}
        cases.append((_t('書かれた事実', 'the written facts'), row(th0), row(oth0)))
    scs = [x for x in mf.scenarios if scenario is None or x['name'] == scenario]
    if scs:
        m1 = core.MextFile(mf.path).load()
        m1.scenarios = scs
        rows = scenarios.run(th0, m1)
        omf.scenarios = scs
        orows = {r['sc']['name']: r for r in scenarios.run(oth0, omf, lenient=True)}
        for r in rows:
            o = orows.get(r['sc']['name'])
            if o is not None and not o['errs'] and not r['errs']:
                cases.append((r['sc']['name'], r, o))
    base, abase = os.path.basename(path), os.path.basename(alt_path)
    pts = []
    for name, r, o in cases:
        a = scenarios.by_key(th0, r['sk'], r['cr'], scenarios.special_state(r['inconsistent'], r.get('nopref')))
        b = scenarios.by_key(oth0, o['sk'], o['cr'], scenarios.special_state(o['inconsistent'], o.get('nopref')))
        diffs = [(k, a.get(k, 'none'), b.get(k, 'none')) for k in finals if (k in a or k in b) and a.get(k, 'none') != b.get(k, 'none')]
        if not diffs:
            continue
        where = divided_where(th0, oth0, r, o, [k for k, _, _ in diffs])
        what = join(_t('{k}（この読みでは{x}、別の読みでは{y}）', '{k} ({x} on this reading, {y} on the other)',
                       k=q(scenarios.key_text(th0, oth0, k)), x=scenarios.st_text(x), y=scenarios.st_text(y)) for k, x, y in diffs)
        pts.append(Point('reading', 3, where,
                         _t('事例「{c}」で、最終的な結論が別の読み（{b}）と変わる: {w}',
                            'in the case “{c}”, final conclusions differ from the other reading ({b}): {w}', c=name, b=abase, w=what),
                         _t('どちらの読みが原文に合うか（文字どおりと意図どおり、参照のずれなど）。読みが分かれること自体が要点になりうる',
                            'which reading fits the source (literal vs. intended, a shifted reference, …); that the readings diverge may itself be a key point'),
                         f'mext scenarios {base} --against {abase}' if name in [x['name'] for x in scs] else f'mext compare {base} {abase}',
                         weight=len(diffs)))
    return pts, len(cases)


def points_md(th, mf, path, pts, info, top=5):
    base = os.path.basename(path)
    L = [_t('# 要点の候補: {f}', '# Candidate key points: {f}', f=base), '',
         _t('（mext points の出力。レポートの冒頭の「要点」に載せうる、mext ならではの所見の候補を機械的に集め、影響の大きい順に並べた。'
            'どれを要点に採るか、どう言うかは、レポートを書く者が決める。「穴」「バグ」と言い切らず、'
            '「条文だけでは決まらない」「この評価しだいで覆る」「この要件はどの事例でも効かない」の形で述べる）',
            '(output of mext points: candidate findings specific to mext for the “Key points” at the top of a report, collected mechanically '
            'and sorted by impact. Which to adopt and how to word them is for the report writer. Do not call them “holes” or “bugs”; '
            'say “not settled by the norms alone”, “overturned if this evaluation goes”, “this requirement applies in no case”.)'), '']
    L.append(_t('- Extension {n} 個（preferred {p} 個）。最終的な結論 {f} 個。', '- {n} Extension(s) ({p} preferred); {f} final conclusion(s).',
                n=info['n_ext'], p=info['n_pref'], f=info['finals']))
    if info.get('sens'):
        L.append(_t('- 感度分析: {g}（mext summary・sensitivity と同じ範囲）', '- sensitivity: {g} (same scope as mext summary / sensitivity)', g=info['sens']))
    L.append(_t('- 衝突の探索: ', '- conflict search: ') + (info['conflicts'] or _t('しなかった（--no-conflicts）', 'skipped (--no-conflicts)')))
    for a, n, k in info.get('against', []):
        L.append(_t('- 別の読み {a}: 事例 {n} 個にかけ、最終的な結論が変わる事例 {k} 個（「読みしだい」。ラベル（as）か文言で対応づける）',
                    '- other reading {a}: run on {n} case(s); final conclusions change in {k} case(s) (“hinges on the reading”; matched by label (as) or text)',
                    a=os.path.basename(a), n=n, k=k))
    if getattr(th, 'scenario_sc', None):
        L.append(_t('- 「詳しく」の欄のコマンドには `--scenario` を付ける（mext conflicts と verify を除く）。シナリオの事実は事例の事実なので、補った前提の候補にしない。',
                    '- Add `--scenario` to the commands in the details column (except mext conflicts and verify). Scenario facts are case facts and are not treated as supplied premises.'))
    if 'norms-only' in mf.options:
        L.append(_t('- 規範だけの書き起こし（options: norms-only）なので、書かれた事実のもとで導けない結論は候補にしない。事例ごとの点は `mext scenarios` と `mext points --scenario 名前` で見る。',
                    '- This is a norms-only transcription (options: norms-only), so conclusions not derivable from the written facts are not candidates. '
                    'For points per case, use `mext scenarios` and `mext points --scenario NAME`.'))
    if info.get('w_conflict'):
        L.append('- ' + info['w_conflict'])
    L.append('')
    if not pts:
        L.append(_t('**候補なし**: mext ならではの指摘はない（論証は書き起こしの範囲で通る）。レポートの要点にはそう書く。',
                    '**No candidates**: mext has no specific finding (the argument goes through within the transcription). Say so in the key points.'))
        return '\n'.join(L)
    L.append(_t('| # | 影響 | 種類 | どこ | 一言 | 攻めどころ | 詳しく |', '| # | impact | kind | where | what | where to attack | details |'))
    L.append('|---|---|---|---|---|---|---|')
    for i, p in enumerate(pts, 1):
        L.append(f'| {i} | {esc(impact_name(p.impact))} | {esc(kind_name(p.kind))} | {esc(p.where or "-")} | {esc(p.what)} | {esc(p.attack)} | `{esc(p.more)}` |')
    L.append('')
    if len(pts) > top:
        L.append(_t('要点に載せるのは最大 {t} 項目。残り {n} 件は「ほかに {n} 件（§… を参照）」と一行で書く。',
                    'Put at most {t} items in the key points; mention the remaining {n} in one line (“{n} more; see §…”).', t=top, n=len(pts) - top))
    L.append(_t('要点の直後に一行で断る: 「以上は書き起こし（X.matcha）の上での話であり、原文の読み方が違えば変わりうる」。',
                'Right after the key points, add one line: “These hold for the transcription (X.matcha); a different reading of the source may change them.”'))
    return '\n'.join(L)


def cmd_points(args):
    mf, th0, _ = analysis.load(args.file)
    th = core.scenario_theory(mf, th0, args.scenario) if getattr(args, 'scenario', None) else th0
    case = [l for l in th.W if l not in th0.W] if th is not th0 else []
    pts, info = collect(th, mf, args.file, do_conflicts=not args.no_conflicts, size=args.size, limit=args.limit, case_facts=case)
    info['against'] = []
    for alt in args.against or []:
        rp, n = reading_points(th0, mf, args.file, alt, getattr(args, 'scenario', None))
        pts += rp
        info['against'].append((alt, n, len(rp)))
    if args.against:
        order = {k: i for i, k in enumerate(KINDS)}
        pts.sort(key=lambda p: (-p.impact, order[p.kind], -p.weight))
    md = analysis.with_scenario(args, points_md(th, mf, args.file, pts, info))
    if args.output:
        open(args.output, 'w', encoding='utf-8').write(md + '\n')
        print(_t('{o} を書き出しました', 'wrote {o}', o=args.output))
    else:
        print(md)
    return 0


def add_parsers(sub):
    p = sub.add_parser('points', help='要点の候補（衝突・飛躍・評価しだい・補った前提しだい・空振り・働かない例外）を影響の順に / candidate key points sorted by impact')
    p.add_argument('file')
    p.add_argument('--scenario', help='[scenario 名前] の事実の組をかけた理論について調べる / analyze the theory under a scenario')
    p.add_argument('--no-conflicts', action='store_true', help='事実を開いた衝突の探索（mext conflicts）をしない / skip the conflict search')
    p.add_argument('--size', default='auto', help='衝突の探索の事実の組の大きさの上限（mext conflicts の --size） / --size of mext conflicts')
    p.add_argument('--limit', type=int, default=200, help='衝突の探索で確かめる組の上限（mext conflicts の --limit） / --limit of mext conflicts')
    p.add_argument('--against', action='append', metavar='ALT.mext',
                   help='別の読みの MEXT にかけ、最終的な結論が変わる事例を「読みしだい」の候補にする（何度でも） / '
                        'run another reading and list cases whose final conclusions change (repeatable)')
    p.add_argument('-o', '--output')
    return {'points': cmd_points}
