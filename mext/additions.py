# -*- coding: utf-8 -*-
"""足すと覆る事実（0.15.0）: 感度分析の裏返し。まだ言われていない事実を足すと、いま成り立っている結論が覆るかを調べる。

デフォルト論理の結論は「反対の事実が示されていないので、そう見る」ものを含む。外すと崩れる前提（sensitivity）が同じでも、
足すと覆る事実があるかどうかで、結論の性質は違う。候補は書かれたものに限る（docs/mext.md §5）。
"""
import itertools

try:
    from . import core, analysis, scenarios
    from .i18n import t as _t, join, q
except ImportError:            # パッケージとしてではなく直接実行された場合
    import core                # noqa: E402
    import analysis            # noqa: E402
    import scenarios           # noqa: E402
    from i18n import t as _t, join, q  # noqa: E402

MAX_SIZE = 4       # 一度に足す事実の数の上限
MAX_SETS = 200     # Extension を計算して確かめる組の上限


def candidates(th):
    """足す事実の候補: 理論に書かれているが、いまの W には肯定も否定もない事実（シナリオで外したものなど）と、立証の手段のない要件"""
    known = {abs(l) for l in th.W}
    facts = [abs(l) for l in getattr(th, 'full_facts', scenarios.matcha_facts(th)) if abs(l) not in known]
    return list(dict.fromkeys(facts + [a for a in scenarios.open_leaves(th) if a not in known]))


def relevant(th, l):
    """l の成否にかかわりうる原子（規則とデフォルトを、正当化も含めて逆向きにたどる）"""
    back = {}
    for r in th.rules:
        back.setdefault(abs(r.head), set()).update(abs(b) for b in r.body)
    for d in th.defaults.values():
        near = {abs(x) for x in [*d.pre, *d.just, *d.concl]}
        for c in d.concl:
            back.setdefault(abs(c), set()).update(near)
    seen, todo = set(), [abs(l)]
    while todo:
        a = todo.pop()
        if a not in seen:
            seen.add(a)
            todo += back.get(a, ())
    return seen


def way(vals):
    """覆り方。vals は preferred Extension ごとの値（1 成り立つ・-1 否定・0 どちらでもない）の集合"""
    return None if vals == {1} else 'split' if 1 in vals else 'neg' if vals == {-1} else 'lost'


WAY = {'neg': ('否定に転じる', 'turns into its negation'), 'lost': ('成り立たなくなる', 'no longer holds'),
       'split': ('分かれる', 'splits'), 'nopref': ('preferred Extension がなくなる', 'no preferred Extension is left')}


def additions(th, targets=None, max_size=MAX_SIZE, limit=MAX_SETS):
    """targets（既定は、懐疑的に成り立つ結論すべて）を覆す、候補の事実の極小の組。
    覆るには、どこかのデフォルトの正当化を破るリテラルが新たに導かれなければならない。そこで、そうしたリテラルを導く極小の支えと、
    支え二つの和だけを、小さい順に解き直して確かめる"""
    exts, pref, _ = core.solve(th)
    sk = core.summarize(th, exts, pref)[0] or set()
    if targets is None:
        targets = [l for l in sorted(sk, key=abs) if th.by_id[abs(l)].kind == 'concl']
    targets = [l for l in dict.fromkeys(targets) if l in sk]
    cands = candidates(th)
    out = {'cands': cands, 'targets': targets, 'per': {l: [] for l in targets}, 'tried': 0, 'cut': False, 'inconsistent': 0}
    PE = [E for _, E in analysis.preferred_indexed(exts, pref)]
    if not cands or not targets or not PE:
        return out
    # もとから打ち負かされているデフォルトは、足した事実による別の導出を隠すので、支えの計算から除く
    beaten = [d.name for d in th.defaults.values()
              if all(all(p in E for p in d.pre) and any(-j in E for j in d.just) for E in PE)]
    sup, capped = scenarios.supports(analysis.variant(th, drop_defaults=beaten), th.W, cands, max_size)
    rel = {l: relevant(th, l) for l in targets}
    allrel = set().union(*rel.values())
    breakers = {-j for d in th.defaults.values() for j in d.just if abs(j) in allrel}
    out['cut'] = bool(breakers & capped)
    base = sorted({s for b in breakers for s in sup.get(b, []) if s}, key=lambda s: (len(s), sorted(s, key=lambda x: (abs(x), x))))
    sets = dict.fromkeys(base)
    for a, b in itertools.combinations(base, 2):
        u = a | b
        if scenarios.consistent(u) and len(u) <= max_size:
            sets.setdefault(u)
    hits = {l: [] for l in targets}
    for s in sorted(sets, key=len):
        todo = [l for l in targets if any(abs(x) in rel[l] for x in s) and not any(h <= s for h, _ in hits[l])]
        if not todo:
            continue
        if out['tried'] >= limit:
            out['cut'] = True
            break
        out['tried'] += 1
        a = analysis.answers(analysis.variant(th, add_facts=sorted(s)), todo)
        if a == 'inconsistent':
            out['inconsistent'] += 1
            continue
        for i, l in enumerate(todo):
            w = 'nopref' if a == 'nopref' else way({v[i] for v in a})
            if w:
                hits[l].append((s, w))
    order = {a: i for i, a in enumerate(cands)}
    for l in targets:
        out['per'][l] = [(sorted(s, key=lambda x: order[abs(x)]), w) for s, w in hits[l]]
    return out


def scope_text(res):
    return _t('候補 {n} 個（まだ言われていない事実と、立証の手段のない要件。否定を足す場合も含む）、一度に足すのは {m} 個まで',
              '{n} candidates (facts not stated so far and requirements with no means of proof, including adding their negations), up to {m} added at a time',
              n=len(res['cands']), m=MAX_SIZE) + (_t('。上限で打ち切ったので、ほかにもありうる', '. The search was cut at a limit, so there may be others') if res['cut'] else '')


def additions_md(th, res, full=False):
    esc = analysis.esc
    out = ['', _t('## 足すと覆る事実（--additions）', '## Facts whose addition overturns a conclusion (--additions)'), '',
           _t('いま懐疑的に成り立つ結論について、まだ言われていない事実を足して解き直し、結論が覆る極小の組を挙げる。'
              '組のある結論は、反対の事実が示されていないことに頼っている。**候補は書かれたものに限る**ので、'
              '「—」は「書かれた候補の中では見つからない」ことで、確実だという意味ではない。',
              'For each conclusion that now holds skeptically, facts not stated so far are added and the theory is solved again; the minimal sets that overturn it are listed. '
              'A conclusion with such sets relies on no contrary fact having been shown. **Candidates are limited to what is written**, so '
              '“—” means that none was found among the written candidates, not that the conclusion is certain.'), '']
    if not res['cands']:
        return out + [_t('（候補がない: 言われていない事実も、立証の手段のない要件も、理論に書かれていない）',
                         '(no candidate: the theory contains no unstated fact and no requirement without a means of proof)')]
    out.append(_t('範囲: {s}。', 'Scope: {s}.', s=scope_text(res))
               + (_t('足すと W が矛盾する組 {n} 個は、ありえない事実として除いた。', ' {n} set(s) that make W inconsistent were excluded as impossible.', n=res['inconsistent']) if res['inconsistent'] else ''))
    if not res['targets']:
        return out + ['', _t('（懐疑的に成り立つ結論がない）', '(no conclusion holds skeptically)')]
    used = {abs(x) for hs in res['per'].values() for s, _ in hs for x in s}
    ids = {a: f'a{i}' for i, a in enumerate(res['cands'], 1)}
    if used:
        out += ['', _t('| ID | 足す事実 | 行 |', '| ID | fact added | line |'), '|---|---|---|']
        out += [f'| {ids[a]} | {esc(th.lit_text(a))} | {th.by_id[a].lines[0] if th.by_id[a].lines else ""} |' for a in res['cands'] if a in used]
    out += ['', _t('| 結論 | 覆り方 | 足すと覆る極小の組 |', '| conclusion | how it is overturned | minimal sets of added facts |'), '|---|---|---|']
    for l in res['targets']:
        hs = res['per'][l]
        if not hs:
            out.append(f'| {esc(th.lit_text(l))} | — | — |')
        for w in WAY:
            gs = [s for s, x in hs if x == w]
            if gs:
                lim = len(gs) if full else 8
                out.append(f'| {esc(th.lit_text(l))} | {_t(*WAY[w])} | '
                           + '; '.join('{' + ', '.join(('¬' if x < 0 else '') + ids[abs(x)] for x in s) + '}' for s in gs[:lim])
                           + (_t('; ほか {n} 組（--full ですべて）', '; {n} more sets (all with --full)', n=len(gs) - lim) if len(gs) > lim else '') + ' |')
    return out
