# -*- coding: utf-8 -*-
"""読みの比較（mext compare）: 同じ文書を別々に書き起こした二つの MEXT を突き合わせる（決定論的）。

原子の文言は読みごとに違うので、どの結論・前提が対応するかは AI（または人）が比較のファイル（X.compare）の
[match] に書く。文言が同じ（〔対象〕を除いて同じ）最終的な結論と、文言が同じ前提は、道具が自動で対応づける。
対応ごとに、成否、決め手（単独で外すと成り立たなくなる前提）、補った前提への依存、独立した経路、結び方の読みを比べる。

    @mext-compare 1
    a: tmp7/killing.mext
    b: tmp8/article.mext

    criteria: criteria.md                    ; 任意。判定の基準の文書

    [match]
    match "A の結論の文言" "B の結論の文言"   ; 対応の理由
    match "A の評価の文言" "B の評価の文言"   ; 前提どうしも対応づけられる

    [verdict]
    verdict A > B                            ; 理由（基準のどの項目にあたるか）

どちらの読みが正しいかは示さない。違いは、書き起こしの選択か、原文の読みの違いである。
判定（[verdict]）は AI（または人）が基準の文書に照らして書くもので、道具は記号・基準が許す判定・理由の有無だけを検査する。
"""
import difflib
import itertools
import os
import re

try:
    from . import core, analysis, scenarios
    from .i18n import t as _t, join, q, en as _en
except ImportError:            # パッケージとしてではなく直接実行された場合
    import core                # noqa: E402
    import analysis            # noqa: E402
    import scenarios           # noqa: E402
    from i18n import t as _t, join, q, en as _en  # noqa: E402
INCONSISTENT = core.INCONSISTENT
CJK = re.compile(r'[\u3040-\u30ff\u4e00-\u9fff]')     # 表示を縮める長さを、日本語と英語で変える


# 対応の関係（[match] の行の 4 つ目の語。任意）
RELATIONS = {'同じ': 'same', 'same': 'same', '強さ': 'strength', 'strength': 'strength',
             '報告と主張': 'report-claim', 'report-claim': 'report-claim', '対象': 'target', 'target': 'target'}
REL_LABEL = {'same': ('同じ', 'same'), 'strength': ('強さが違う', 'strength differs'),
             'report-claim': ('報告と主張', 'report vs claim'), 'target': ('対象が違う', 'target differs')}


# 判定の記号（[verdict] の行と、基準の文書の「許す判定:」の行）
VERDICTS = ('A>B', 'B>A', 'A=B', 'A<>B')
VERDICT_LABEL = {'A>B': ('A の読みのほうが優れている', 'reading A is better'),
                 'B>A': ('B の読みのほうが優れている', 'reading B is better'),
                 'A=B': ('二つの読みは実質同じ', 'the two readings are substantially the same'),
                 'A<>B': ('優劣は判定できない', 'neither can be judged better')}
VERDICT_SHOW = {'A>B': 'A > B', 'B>A': 'B > A', 'A=B': 'A = B', 'A<>B': 'A <> B'}
CRITERIA_LINE = re.compile(r'^\s*(?:[-*]\s*)?(?:許す判定|verdicts)\s*[:：]\s*(.+?)\s*$', re.I)


def norm_verdict(words):
    v = ''.join(words).replace('＞', '>').replace('＜', '<').replace('＝', '=').replace('≠', '<>')
    return v.upper() if v.upper() in VERDICTS else None


def criteria_allowed(path):
    """基準の文書の「許す判定: A>B B>A A=B」の行（なければ None = 制限なし）"""
    for ln in open(path, encoding='utf-8').read().splitlines():
        m = CRITERIA_LINE.match(ln.replace('`', ''))
        if m:
            vs = [norm_verdict(w.split()) for w in re.split(r'[,、，\s]+', m.group(1)) if w]
            return [v for v in vs if v] or None
    return None


def rel_label(r):
    return REL_LABEL[r][1] if _en() else REL_LABEL[r][0]


def base_text(t):
    """結論の文言から〔対象〕を除いたもの（自動の対応づけに使う）"""
    return re.sub(r'〔[^〔〕]*〕$', '', t.lstrip('¬')).strip()


class CompareFile:
    def __init__(self, path):
        self.path = path
        self.a = self.b = None
        self.raw = {}         # a: b: criteria: に書いたとおりのパス（出力に絶対パスを出さないため）
        self.matches = []     # (A の文言, B の文言, 注, 行番号)
        self.one_sided = []   # 一方の読みにしかない事実: ('a' か 'b', 文言, 注, 行番号)
        self.criteria = None  # 判定の基準の文書
        self.verdicts = []    # (判定の記号, 理由, 行番号)
        self.allowed = None   # 基準の文書が許す判定（None = 制限なし）
        self.verdict_errs = []
        self.errs = []

    def load(self):
        sec = None
        base = os.path.dirname(os.path.abspath(self.path))
        for i, ln in enumerate(open(self.path, encoding='utf-8').read().splitlines(), 1):
            body, note = core.split_note(ln)
            s = body.strip()
            if not s:
                continue
            m = re.match(r'^\[(\w+)\]$', s)
            if m:
                sec = m.group(1)
                continue
            m = re.match(r'^(a|b|criteria):\s*(.+)$', s)
            if sec is None and m:
                self.raw[m.group(1)] = m.group(2).strip()
                setattr(self, m.group(1), os.path.normpath(os.path.join(base, m.group(2).strip())))
                continue
            if sec is None and s.startswith('@mext-compare'):
                continue
            words, quoted = core.split_words(s)
            if sec == 'match' and len(words) in (3, 4) and words[0] == 'match' and quoted[1] and quoted[2] \
                    and (len(words) == 3 or (not quoted[3] and words[3] in RELATIONS)):
                self.matches.append((words[1], words[2], note, i, RELATIONS[words[3]] if len(words) == 4 else None))
            elif sec == 'match' and len(words) == 3 and words[0] == 'match' and quoted[1] != quoted[2] \
                    and words[2 if quoted[1] else 1] in ('なし', 'none'):
                self.one_sided.append(('a', words[1], note, i) if quoted[1] else ('b', words[2], note, i))
            elif sec == 'verdict' and len(words) >= 2 and words[0] == 'verdict' and norm_verdict(words[1:]):
                self.verdicts.append((norm_verdict(words[1:]), note, i))
            else:
                self.errs.append(_t('{i} 行目を解釈できません: {l}', 'cannot parse line {i}: {l}', i=i, l=ln.strip()))
        if not (self.a and self.b):
            raise SystemExit(_t('{p}: a: と b: の行が要ります', '{p}: needs the lines a: and b:', p=self.path))
        if self.criteria:
            if os.path.exists(self.criteria):
                self.allowed = criteria_allowed(self.criteria)
            else:
                self.verdict_errs.append(_t('基準の文書が見つかりません: {p}', 'criteria document not found: {p}', p=self.raw['criteria']))
        if len(self.verdicts) > 1:
            self.verdict_errs.append(_t('[verdict] の行が {n} 行あります（判定は一つ）', '[verdict] has {n} lines (give one verdict)', n=len(self.verdicts)))
        for v, note, i in self.verdicts:
            if not note:
                self.verdict_errs.append(_t('{i} 行目: 判定に理由がありません（; の後に、基準のどの項目にあたるかを書く）',
                                            'line {i}: the verdict has no reason (after ;, say which items of the criteria apply)', i=i))
            if self.allowed and v not in self.allowed:
                self.verdict_errs.append(_t('{i} 行目: 判定 {v} は基準の文書が許していません（許す判定: {a}）',
                                            'line {i}: the criteria do not allow the verdict {v} (allowed: {a})', i=i, v=v, a=' '.join(self.allowed)))
        return self


class Reading:
    """一つの読み（MEXT）について、比較に使う数をまとめて計算する"""
    def __init__(self, path):
        self.path = path
        self.mf, self.th, self.diags = analysis.load(path)
        th = self.th
        self.exts, self.pref, _ = core.solve(th)
        self.sc = core.scope(th, self.exts, self.pref)
        sk, cr = core.summarize(th, self.exts, self.pref)
        self.sk, self.cr = sk or set(), cr or set()
        self.finals = list(dict.fromkeys((-l if -l in self.sk else l) for l in self.sc['finals']))
        self.cands = analysis.candidates(th)
        self.res = None

    def lit(self, text):
        """結論・主張の文言（または別名）からリテラルを得る。前提（候補）なら None"""
        l = core.lit_from_text(self.th, text)
        if l is None or self.th.by_id[abs(l)].kind not in ('concl', 'claim'):
            return None
        if self.th.by_id[abs(l)].kind == 'claim':       # ラベルや #主張名で指したら、その主張の結論と比べる
            for d in self.th.defaults.values():
                if d.kind == 'claim' and len(d.concl) > 1 and d.concl[0] == abs(l):
                    return d.concl[1] if l > 0 else -d.concl[1]
        return l

    def cand(self, text):
        return analysis.resolve(self.th, self.cands, text)

    def status(self, l):
        return analysis.status(l, self.sk, self.cr)

    def analyze(self, extra_targets):
        held = self.sk | self.cr          # 一部の Extension でだけ成り立つ結論も、その読みの中での依存を見る
        targets = list(dict.fromkeys([l for l in self.finals if l in held] +
                                     [l if l in held else -l for l in extra_targets if l in held or -l in held]))
        self.res = analysis.sensitivity(self.th, targets or None)
        self.by_id = {c.id: c for c in self.res['cands']}
        self.crow = analysis.connective_sensitivity(self.th, self.mf)
        self.lint = analysis.lint(self.th, self.mf, self.exts, self.pref)

    def per(self, l):
        """結論 l（成り立つ側）の依存"""
        held = self.sk | self.cr
        side = l if l in self.sk else (-l if -l in self.sk else (l if l in held else (-l if -l in held else l)))
        p = self.res['per'].get(side) if self.res else None
        conn = [r for r in self.crow if self.th.lit_text(side) in r['final_hit'] or self.th.lit_text(side) in r['lost'] + r['gained']]
        return side, p, conn

    def overview(self):
        th, sc = self.th, self.sc
        n_claims = sum(1 for d in th.defaults.values() if d.kind == 'claim')
        return {
            'atoms': len(th.atoms), 'rules': len(th.rules), 'defaults': len(th.defaults), 'claims': n_claims,
            'exts': len(self.exts), 'pref': sum(1 for p in self.pref if p),
            'evals': sc['evals'], 'ok': sc['ok'], 'doubtful': sc['doubtful'], 'unreviewed': sc['unreviewed'], 'reject': sc['reject'],
            'supplied': sc['supplied'], 'finals': len(sc['finals']), 'finals_hold': len(sc['finals_hold']),
            'unopposed': len(sc['unopposed']),
            'lint_w': sum(1 for x in self.lint if x[0] == '警告'), 'lint_i': sum(1 for x in self.lint if x[0] != '警告'),
        }


def covered(f, matched, finals):
    """最終的な結論 f が対応づけ済みか。同じ命題の反対の側で対応づけた場合も、反対の側が別の最終的な結論でなければ済みとする"""
    return f in matched or (-f in matched and -f not in finals)


def pair_matches(cf, A, B):
    """[match] の行と、文言が同じものの自動の対応づけ。(結論の対応, 前提の対応, 解決できなかった行)"""
    concl, prem, bad = [], [], []
    seen_a, seen_b = set(), set()
    for ta, tb, note, i, rel in cf.matches if cf else []:
        if rel:
            note = f'〔{rel_label(rel)}〕' + (note or '') if not _en() else f'[{rel_label(rel)}] ' + (note or '')
        la, lb = A.lit(ta), B.lit(tb)
        if la is not None and lb is not None:
            concl.append((la, lb, note or _t('（理由なし）', '(no reason given)'), 'match'))
            seen_a.add(la)
            seen_b.add(lb)
            continue
        ca, cb = (A.cand(ta) if la is None else None), (B.cand(tb) if lb is None else None)
        if ca is not None and cb is not None:
            prem.append((ca, cb, note or _t('（理由なし）', '(no reason given)'), 'match'))
            continue
        if la is None and lb is None and fact_lit(A, ta) is not None and fact_lit(B, tb) is not None:
            continue            # 事実の対応は fact_groups が読む（--facts で使う）
        why = []
        if la is None and ca is None:
            why.append(_t('A に見当たらない', 'not found in A'))
        if lb is None and cb is None:
            why.append(_t('B に見当たらない', 'not found in B'))
        if not why:
            why.append(_t('一方は結論、他方は前提', 'one is a conclusion and the other a premise'))
        bad.append((i, ta, tb, join(why)))
    for side, text, _, i in cf.one_sided if cf else []:
        if fact_lit(A if side == 'a' else B, text) is None:
            bad.append((i, text if side == 'a' else _t('なし', 'none'), text if side == 'b' else _t('なし', 'none'),
                        _t('「なし」と書けるのは、{s} の Matcha の事実だけ', 'only a Matcha fact of {s} can be matched with none', s=side.upper())))
    if cf:
        cf.rel_count = {}
        for *_, rel in cf.matches:
            if rel:
                cf.rel_count[rel] = cf.rel_count.get(rel, 0) + 1
    # 自動: 〔対象〕を除いた文言が同じ最終的な結論
    # 肯定と否定は別の結論として扱う（「X」と「¬X」がどちらも最終的な結論のことがある）
    bmap = {}
    for l in B.finals:
        bmap.setdefault((l > 0, base_text(B.th.lit_text(abs(l)))), l)
    for l in A.finals:
        if covered(l, seen_a, A.finals):
            continue
        lb = bmap.get((l > 0, base_text(A.th.lit_text(abs(l)))))
        if lb is not None and not covered(lb, seen_b, B.finals):
            concl.append((l, lb, _t('文言が同じ（自動）', 'same text (automatic)'), 'auto'))
            seen_a.add(l)
            seen_b.add(lb)
    # 自動: 〔対象〕を除いた文言が同じ中間の結論（ほかの主張の前提に使われている結論。どちらの読みでも成り立つか否定が成り立つもの）
    def concl_lits(R):
        return [a.id for a in R.th.atoms.values() if a.kind == 'concl']
    bmap2 = {}
    for a in concl_lits(B):
        bmap2.setdefault(base_text(B.th.lit_text(a)), a)
    for a in concl_lits(A):
        if a in seen_a or -a in seen_a:
            continue
        lb = bmap2.get(base_text(A.th.lit_text(a)))
        if lb is None or lb in seen_b or -lb in seen_b:
            continue
        side_a = a if a in A.sk or a not in A.sk and -a not in A.sk else -a
        side_b = lb if (side_a > 0) else -lb
        concl.append((side_a, side_b, _t('文言が同じ（自動。中間の結論）', 'same text (automatic; intermediate conclusion)'), 'auto'))
        seen_a.add(side_a)
        seen_b.add(side_b)
    # 自動: 文言が同じ前提
    have = {(ca.text, cb.text) for ca, cb, _, _ in prem}
    btext = {}
    for c in B.cands:
        btext.setdefault(c.text, c)
    for c in A.cands:
        cb = btext.get(c.text)
        if cb is not None and cb.kind == c.kind and (c.text, cb.text) not in have:
            prem.append((c, cb, _t('文言が同じ（自動）', 'same text (automatic)'), 'auto'))
            have.add((c.text, cb.text))
    return concl, prem, bad


def fact_lit(R, text):
    """Matcha の事実の文言（または別名）からリテラルを得る。W にある事実でなければ None"""
    l = core.lit_from_text(R.th, text)
    return l if l in set(scenarios.matcha_facts(R.th)) else None


def fact_groups(cf, A, B):
    """二つの読みに共通の事実: [match] で対応づけた事実と、文言が同じ事実。一つの事実が複数に対応していれば、まとめて一組にする。
    match "事実" なし と書いた、一方にしかない事実は、もう一方を空にした組にする。
    [(A のリテラルの集合, B のリテラルの集合)]"""
    pairs = []
    for ta, tb, *_ in cf.matches if cf else []:
        fa, fb = fact_lit(A, ta), fact_lit(B, tb)
        if fa is not None and fb is not None:
            pairs.append((fa, fb))
    ma, mb = {a for a, _ in pairs}, {b for _, b in pairs}
    btext = {B.th.lit_text(l): l for l in scenarios.matcha_facts(B.th)}
    for l in scenarios.matcha_facts(A.th):
        m = btext.get(A.th.lit_text(l))
        if m is not None and l not in ma and m not in mb:
            pairs.append((l, m))
    groups = []
    for a, b in pairs:
        ga, gb = {a}, {b}
        rest = []
        for xa, xb in groups:
            if xa & ga or xb & gb:
                ga, gb = ga | xa, gb | xb
            else:
                rest.append((xa, xb))
        groups = rest + [(ga, gb)]
    order = {l: i for i, l in enumerate(scenarios.matcha_facts(A.th))}
    groups.sort(key=lambda g: min(order[x] for x in g[0]))
    for side, text, *_ in cf.one_sided if cf else []:
        l = fact_lit(A if side == 'a' else B, text)
        if l is not None and not any(l in g[side == 'b'] for g in groups):
            groups.append(({l}, set()) if side == 'a' else (set(), {l}))
    return groups


FACT_SETS = 2000      # --size を書かないときに調べる、事実の組の数の上限


def respond(A, B, concl, groups, size=None):
    """共通の事実の組を小さい順に抜いて、対応づけた結論への答え（preferred Extension の割れ方を含む）を比べる。
    {'n': 事実の組の種の数, 'size': 調べた大きさ, 'tried': 調べた組の数（何も抜かない場合を含む）, 'all': すべて調べたか,
     'found': [(抜いた事実の番号の組, [(結論の番号, A の答え, B の答え)], 組み合わせだけが違うか, 特別な状態)]}
    found には、結論ごとに極小の組（その一部だけを抜いたのでは食い違わない組）だけを挙げる"""
    n = len(groups)
    if size is None:
        size, total = 0, 1
        while size < n:
            c = 1
            for i in range(size + 1):
                c = c * (n - i) // (i + 1)
            if total + c > FACT_SETS and size >= 1:
                break
            size, total = size + 1, total + c
    size = min(size, n)
    las, lbs = [c[0] for c in concl], [c[1] for c in concl]
    done = {}                       # 結論の番号（組み合わせは 'joint'、特別な状態は 'state'） -> 極小の組
    found, tried = [], 0

    def new(key, S):
        if any(set(T) <= set(S) for T in done.get(key, ())):
            return False
        done.setdefault(key, []).append(S)
        return True
    for k in range(size + 1):
        for S in itertools.combinations(range(n), k):
            tried += 1
            xa = analysis.answers(analysis.variant(A.th, drop_facts={l for i in S for l in groups[i][0]}), las)
            xb = analysis.answers(analysis.variant(B.th, drop_facts={l for i in S for l in groups[i][1]}), lbs)
            if xa == xb:
                continue
            if isinstance(xa, str) or isinstance(xb, str):
                if new('state', S):
                    found.append((S, [], False, (xa if isinstance(xa, str) else None, xb if isinstance(xb, str) else None)))
                continue
            singles = [(j, {t[j] for t in xa}, {t[j] for t in xb}) for j in range(len(concl))]
            # 同じ命題の肯定と否定が別々に対応づけられていれば、先のほうだけを挙げる
            singles = [x for x in singles if x[1] != x[2] and not any((las[i], lbs[i]) == (-las[x[0]], -lbs[x[0]]) for i in range(x[0]))]
            fresh = [x for x in singles if new(x[0], S)]
            joint = not singles and new('joint', S)
            if fresh or joint:
                found.append((S, fresh, joint, None))
    return {'n': n, 'size': size, 'tried': tried, 'all': size == n, 'found': found}


def answer_text(vals):
    """一つの結論への答え: preferred Extension ごとの値（1・-1・0）の集合"""
    names = {1: _t('成り立つ', 'holds'), -1: _t('否定が成り立つ', 'negation holds'), 0: _t('成り立たない', 'does not hold')}
    if len(vals) == 1:
        return names[next(iter(vals))]
    return _t('分かれる（{x}）', 'splits ({x})', x=' / '.join(names[v] for v in (1, -1, 0) if v in vals))


def respond_md(A, B, concl, cf, size=None):
    groups = fact_groups(cf, A, B)
    out = [_t('## 7. 事実を抜いたときの答え（--facts）', '## 7. Answers when facts are removed (--facts)'), '',
           _t('（二つの読みに共通の事実（と、[match] で「なし」とした事実）を抜いて、対応づけた結論への答えが食い違う極小の組を挙げる。書かれた事実のもとで同じ答えになる読みでも、'
              '結論を支える事実が違えば、ここで分かれる。食い違いは、どちらかの読みの誤りとは限らない。原文がその場面を論じていないこともある）',
              '(removes facts common to both readings (and facts matched with none) and lists the minimal sets for which the answers to the matched conclusions differ. Readings that agree '
              'under the stated facts separate here if different facts support the conclusions. A difference need not be an error in either '
              'reading: the source may not discuss that situation)'), '']
    fa, fb = scenarios.matcha_facts(A.th), scenarios.matcha_facts(B.th)
    ua = [l for l in fa if not any(l in g[0] for g in groups)]
    ub = [l for l in fb if not any(l in g[1] for g in groups)]
    if not groups or not concl:
        out += [_t('対応する{x}がないので、調べていない。[match] に `match "A の文言" "B の文言" ; 理由` と書く（一方にしかない事実は `match "文言" なし`）。',
                   'Not checked: there are no corresponding {x}. Write `match "text in A" "text in B" ; reason` in [match] (`match "text" none` for a fact found in only one reading).',
                   x=_t('事実', 'facts') if not groups else _t('結論', 'conclusions')), '']
    else:
        def name(g):
            ta, tb = [q(A.th.lit_text(l)) for l in sorted(g[0])], [q(B.th.lit_text(l)) for l in sorted(g[1])]
            if not (ta and tb):
                return join(ta or tb) + _t('（{s} だけにある事実）', ' (a fact only in {s})', s='A' if ta else 'B')
            return join(ta) + ('' if ta == tb else ' = ' + join(tb))
        out += [_t('抜いて調べた事実:', 'Facts removed:'), ''] + [f'- F{i}: {name(g)}' for i, g in enumerate(groups, 1)] + ['']
        r = respond(A, B, concl, groups, size)
        what = (_t('{n} 個の事実の有無のすべて（{t} 通り）', 'all {t} combinations of the {n} facts', n=r['n'], t=r['tried']) if r['all'] else
                _t('{n} 個のうち {k} 個までを抜いた {t} 通り（すべてではない。`--size` で広げられる）',
                   '{t} combinations removing up to {k} of the {n} facts (not all; widen with `--size`)', n=r['n'], k=r['size'], t=r['tried']))
        out += [_t('調べた範囲: {w}。', 'Range checked: {w}.', w=what), '']
        if not r['found']:
            out += [_t('この範囲では、対応づけた {n} 個の結論への答えは、どの組でも同じ。', 'Within this range, the answers to the {n} matched conclusions agree for every combination.', n=len(concl)), '']
        else:
            state = {'inconsistent': _t('前提が矛盾する', 'the premises are inconsistent'), 'nopref': _t('preferred Extension がない', 'no preferred Extension'), None: _t('計算できる', 'can be evaluated')}
            out += [_t('| 抜く事実 | 食い違う結論（§2 の番号） | A の答え | B の答え |', '| facts removed | conclusion (number in §2) | answer in A | answer in B |'), '|---|---|---|---|']
            for S, fresh, joint, sp in r['found']:
                s = '+'.join(f'F{i + 1}' for i in S) or _t('（なし。書かれた事実のまま）', '(none; the stated facts)')
                for j, va, vb in fresh:
                    out.append(f'| {s} | {j + 1}. {analysis.esc(A.th.lit_text(concl[j][0]))} | {answer_text(va)} | {answer_text(vb)} |')
                if joint:
                    out.append(f'| {s} | ' + _t('結論ごとの答えは同じだが、preferred Extension での組み合わせが違う | — | — |',
                                                'each answer agrees, but their combinations across preferred Extensions differ | — | — |'))
                if sp:
                    out.append(f'| {s} | — | {state[sp[0]]} | {state[sp[1]]} |')
            out += ['', _t('結論ごとに極小の組だけを挙げた（一部を抜くだけで食い違う組は省く）。', 'Only minimal sets are listed for each conclusion (supersets are omitted).'), '']
    for side, R, us in (('A', A, ua), ('B', B, ub)):
        if us:
            out.append(_t('- 対応のない事実（{s}。抜かずに置いた）{n} 個: ', '- facts with no counterpart ({s}; left in place), {n}: ', s=side, n=len(us))
                       + join(q(R.th.lit_text(l)) for l in us[:8]) + (_t(' ほか {n} 個', ' and {n} more', n=len(us) - 8) if len(us) > 8 else ''))
    if ua or ub:
        out += [_t('- 対応のない事実だけで支えられた結論は、共通の事実を抜いても残る。同じ事実を指すものは [match] に書く。本当に一方にしかない事実なら `match "文言" なし`（B だけなら `match なし "文言"`）と書くと、抜いて調べる。',
                   '- A conclusion supported only by such facts survives the removals. If two of them state the same fact, write them in [match]; if a fact really exists in only one reading, `match "text" none` (or `match none "text"`) has it removed too.'), '']
    return out


def deps(R, p):
    """依存の表示用の値: (決め手の候補, 組の数, 独立した経路の数)"""
    if not p:
        return [], 0, 0
    singles = [R.by_id[x] for x in p['singles']]
    paths = len([S for S in p.get('supports', []) if S]) if analysis.is_product(p) else 0
    return singles, len(p['groups']), paths


def fmt_singles(singles, n=3):
    ev = [c for c in singles if c.kind != 'claim']
    if not ev:
        return '—'
    return join(analysis.short(c, 20 if CJK.search(c.text) else 40) for c in ev[:n]) + (_t(' ほか {n}', ' and {n} more', n=len(ev) - n) if len(ev) > n else '')


def compare_md(A, B, cf=None, cpath=None, facts=False, size=None):
    concl, prem, bad = pair_matches(cf, A, B)
    A.analyze([la for la, _, _, _ in concl])
    B.analyze([lb for _, lb, _, _ in concl])
    pa = {ca.id: cb.id for ca, cb, _, _ in prem}           # A の候補 -> B の候補
    na, nb = os.path.basename(A.path), os.path.basename(B.path)
    if na == nb:     # 同じ名前の二つの読み: 共通のディレクトリからの相対パスで見分ける
        common = os.path.commonpath([os.path.abspath(A.path), os.path.abspath(B.path)])
        na, nb = os.path.relpath(os.path.abspath(A.path), common), os.path.relpath(os.path.abspath(B.path), common)
    out = [_t('# 読みの比較: A = {a}、B = {b}', '# Comparison of readings: A = {a}, B = {b}', a=na, b=nb), '',
           _t('（mext compare の出力。対応は、比較のファイルの [match]（AI か人の判断）と、文言が同じもの（自動）。'
              '比べているのは書き起こした二つの理論で、どちらの読みが正しいかは示さない。違いは、書き起こしの選択か、原文の読みの違いである）',
              '(output of mext compare. Correspondences come from [match] in the comparison file (judgments by an AI or a person) and from '
              'identical texts (automatic). It compares two transcribed theories and does not say which reading is right: a difference is '
              'either a choice of transcription or a different reading of the source)'), '']
    if cpath:
        out += [_t('- 比較のファイル: {p}', '- Comparison file: {p}', p=os.path.basename(cpath))]
    # 比較のファイルの a: b: で指した読みは、そこに書いたとおりに出す（手元の絶対パスを出力に残さない）
    show = [cf.raw[k] if cf and R.path == getattr(cf, k) else R.path for k, R in (('a', A), ('b', B))]
    out += [f'- A: {show[0]}', f'- B: {show[1]}', '']
    # 1. 全体
    oa, ob = A.overview(), B.overview()
    rows = [('atoms', _t('原子', 'atoms')), ('rules', _t('規則', 'rules')), ('defaults', _t('デフォルト', 'defaults')),
            ('claims', _t('主張', 'claims')), ('exts', 'Extension'), ('pref', 'preferred'),
            ('evals', _t('評価', 'evaluations')), ('ok', 'ok'), ('doubtful', 'doubtful'), ('unreviewed', _t('未審査', 'unreviewed')),
            ('reject', 'reject'), ('supplied', _t('補った前提', 'supplied premises')),
            ('finals', _t('最終的な結論', 'final conclusions')), ('finals_hold', _t('うち成り立つもの', 'of which hold')),
            ('unopposed', _t('うち対立する命題がないもの', 'of which have no opposing proposition')),
            ('lint_w', _t('lint の警告', 'lint warnings')), ('lint_i', _t('lint の情報', 'lint notes'))]
    out += [_t('## 1. 全体', '## 1. Overview'), '', '| | A | B |', '|---|---|---|']
    out += [f'| {lab} | {oa[k]} | {ob[k]} |' for k, lab in rows]
    out.append('')
    # 2. 対応する結論
    out += [_t('## 2. 対応する結論', '## 2. Corresponding conclusions'), '',
            _t('決め手は、単独で外すと成り立たなくなる争いうる前提（主張そのものを除く）。共通の決め手は、[match] で対応づけた前提のうち、両方で決め手のもの。',
               'Decisive premises are contestable premises whose removal alone defeats the conclusion (claims themselves excluded). '
               'Shared ones are premises matched in [match] that are decisive in both readings.'), '',
            _t('| # | A の結論 | B の結論 | 成否 A / B | 決め手 A | 決め手 B | 共通の決め手 | 違い | 対応の根拠 |',
               '| # | conclusion in A | conclusion in B | status A / B | decisive in A | decisive in B | shared decisive | differences | basis of the match |'),
            '|---|---|---|---|---|---|---|---|---|']
    n_diff_status = 0
    for k, (la, lb, note, how) in enumerate(concl, 1):
        sa, pa_, conn_a = A.per(la)
        sb, pb_, conn_b = B.per(lb)
        sta, stb = A.status(la), B.status(lb)
        da, ga, patha = deps(A, pa_)
        db, gb, pathb = deps(B, pb_)
        shared = [(x.id, pa[x.id]) for x in da if x.kind != 'claim' and pa.get(x.id) in {y.id for y in db}]
        diff = []
        if sta != stb:
            n_diff_status += 1
            diff.append(_t('**成否が違う**', '**status differs**'))
            for side, st_ in (('A', sta), ('B', stb)):
                if st_ == 'credulous':
                    diff.append(_t('{s} では preferred Extension が分かれる（優先の決まらない対立がある）',
                                   'the preferred Extensions of {s} split (a conflict no priority settles)', s=side))
        sup_a = [c.id for c in da if getattr(c, 'supplied', False)]
        sup_b = [c.id for c in db if getattr(c, 'supplied', False)]
        if bool(sup_a) != bool(sup_b):
            diff.append(_t('補った前提に依存するのは {s} だけ', 'only {s} depends on supplied premises', s='A' if sup_a else 'B'))
        ea = [c for c in da if c.kind != 'claim']
        eb = [c for c in db if c.kind != 'claim']
        if bool(ea) != bool(eb):
            diff.append(_t('決め手があるのは {s} だけ', 'only {s} has decisive premises', s='A' if ea else 'B'))
        if patha != pathb and (patha or pathb):
            diff.append(_t('独立した経路 A {a}・B {b}', 'independent paths A {a}, B {b}', a=patha or '—', b=pathb or '—'))
            for side, R, p_, n_ in (('A', A, pa_, patha), ('B', B, pb_, pathb)):
                shared_c = [c['name'] for c in R.res.get('concerns', [])
                            if n_ and all(set(c['ids']) & S for S in p_.get('supports', []) if S)]
                if shared_c:
                    diff.append(_t('{s} の経路は争点「{c}」を共有する（[ai] concern。内容の上の弱点は一つ）',
                                   'the paths in {s} share the point of contention “{c}” ([ai] concern: one weakness in content)', s=side, c=shared_c[0]))
        ra = [r for r in conn_a if r['record'] != '明示']
        rb = [r for r in conn_b if r['record'] != '明示']
        if bool(ra) != bool(rb):
            diff.append(_t('明示のない結び方に左右されるのは {s} だけ', 'only {s} turns on connectives not explicit in the source',
                           s='A' if ra else 'B'))
        doubt_a = [c.id for c in da if c.review == 'doubtful']
        doubt_b = [c.id for c in db if c.review == 'doubtful']
        if bool(doubt_a) != bool(doubt_b):
            diff.append(_t('doubtful の評価に依存するのは {s} だけ', 'only {s} depends on doubtful evaluations', s='A' if doubt_a else 'B'))
        fa, fb = la in A.finals or -la in A.finals, lb in B.finals or -lb in B.finals
        if fa != fb:
            diff.append(_t('{s} では中間の結論（ほかの主張の前提に使われている）', 'an intermediate conclusion in {s} (used as a premise of another claim)',
                           s='B' if fa else 'A'))
        st = f'{analysis.STATUS_JA[sta]} / {analysis.STATUS_JA[stb]}'
        sh = join(f'{x}={y}' for x, y in shared) if shared else '—'
        out.append(f'| {k} | {analysis.esc(A.th.lit_text(la))} | {analysis.esc(B.th.lit_text(lb))} | {st} | '
                   f'{analysis.esc(fmt_singles(da))} | {analysis.esc(fmt_singles(db))} | {sh} | '
                   f'{analysis.esc(_t("。", "; ").join(diff)) or "—"} | {analysis.esc(note)} |')
    if not concl:
        out.append(_t('| | （対応する結論がない。[match] に書く） | | | | | | | |', '| | (no corresponding conclusions; write them in [match]) | | | | | | | |'))
    out.append('')
    out.append(_t('対応 {n} 組のうち、成否が違うもの {d} 組。', '{d} of {n} corresponding pairs differ in status.', n=len(concl), d=n_diff_status))
    rc = getattr(cf, 'rel_count', {}) if cf else {}
    if rc:
        out.append(_t('[match] に書いた関係: ', 'Relations written in [match]: ')
                   + join(_t('{r} {n} 組', '{r} {n}', r=rel_label(r), n=n) for r, n in rc.items()) + _t('。', '.'))
    out += ['', _t('決め手の数や、成り立つ結論の数だけで、読みの優劣を決めない。評価を明示して書いた読みほど依存が多く見え、'
                   '判断を定義や結論の文言に含めた読みほど崩れにくく見える。',
                   'Do not rank readings by the number of decisive premises or of conclusions that hold. A reading that writes its '
                   'evaluations out shows more dependencies; a reading that folds judgments into definitions or conclusion texts looks sturdier.')]
    out.append('')
    # 3. 対応のない最終的な結論
    ma = {la for la, _, _, _ in concl}
    mb = {lb for _, lb, _, _ in concl}
    ua = [l for l in A.finals if not covered(l, ma, A.finals)]
    ub = [l for l in B.finals if not covered(l, mb, B.finals)]
    out += [_t('## 3. 対応のない最終的な結論', '## 3. Final conclusions with no counterpart'), '',
            _t('一方の読みにしかない結論は、もう一方が書き起こさなかったか、別の形（中間の結論、前提、別の命題）で書いたものである。'
               '対応するものがあれば [match] に書く。',
               'A conclusion found in only one reading was either not transcribed by the other or written in another form (an intermediate '
               'conclusion, a premise, a different proposition). If there is a counterpart, write it in [match].'), '']
    for side, R, us in (('A', A, ua), ('B', B, ub)):
        out.append(_t('- {s} だけ（{n} 個）: ', '- only in {s} ({n}): ', s=side, n=len(us))
                   + (join(f'{q(R.th.lit_text(l))}（{analysis.STATUS_JA[R.status(l)]}）' if not _en()
                           else f'{q(R.th.lit_text(l))} ({analysis.STATUS_JA[R.status(l)]})' for l in us[:12])
                      + (_t(' ほか {n} 個', ' and {n} more', n=len(us) - 12) if len(us) > 12 else '') if us else '—'))
    out.append('')
    # 4. 対応する前提
    out += [_t('## 4. 対応する前提', '## 4. Corresponding premises'), '',
            _t('同じ判断を、二つの読みがどう審査し、どの結論の決め手にしているか。',
               'How the two readings review the same judgment, and which conclusions it decides.'), '']
    if prem:
        out += [_t('| A の前提 | B の前提 | 種類 | 審査 A / B | 決め手にしている結論の数 A / B | 対応の根拠 |',
                   '| premise in A | premise in B | kind | review A / B | conclusions it decides A / B | basis of the match |'),
                '|---|---|---|---|---|---|']
        dec_a = decisive_count(A)
        dec_b = decisive_count(B)
        for ca, cb, note, how in prem[:40]:
            ra, rb = review_cell(ca), review_cell(cb)
            out.append(f'| {analysis.esc(analysis.short(ca, 40))} | {analysis.esc(analysis.short(cb, 40))} | '
                       f'{analysis.KIND_JA.get(ca.kind, ca.kind)} | {ra} / {rb} | {dec_a.get(ca.id, 0)} / {dec_b.get(cb.id, 0)} | {analysis.esc(note)} |')
        if len(prem) > 40:
            out.append(_t('\n（ほか {n} 組）', '\n({n} more)', n=len(prem) - 40))
    else:
        out.append(_t('（なし。同じ判断を指す前提は [match] で対応づけられる）', '(none; premises for the same judgment can be matched in [match])'))
    out.append('')
    # 5. 解決できなかった行
    errs = (cf.errs if cf else []) + [_t('{i} 行目 {a} / {b}: {w}', 'line {i} {a} / {b}: {w}', i=i, a=q(ta), b=q(tb), w=w) for i, ta, tb, w in bad]
    if errs:
        out += [_t('## 5. 解決できなかった [match] の行', '## 5. [match] lines that could not be resolved'), '']
        out += [f'- {e}' for e in errs]
        out.append('')
    if cf and (cf.criteria or cf.verdicts or cf.verdict_errs):
        out += verdict_md(cf)
    if facts:
        out += respond_md(A, B, concl, cf, size)
    return '\n'.join(out)


def verdict_md(cf):
    out = [_t('## 6. 判定（[verdict]）', '## 6. Verdict ([verdict])'), '',
           _t('（判定は、AI（または人）が基準の文書に照らして書いたもの。mext は記号、基準が許す判定、理由の有無だけを検査する。'
              '§1〜§4 の数は判定の材料であって、判定そのものではない）',
              '(the verdict is written by an AI (or a person) against the criteria document. mext checks only the symbol, whether the '
              'criteria allow it, and whether a reason is given. The figures in §1-§4 are material for the verdict, not the verdict itself)'), '']
    if cf.criteria:
        allowed = ' '.join(cf.allowed) if cf.allowed else _t('（基準の文書に「許す判定:」の行がない。制限なし）', '(no "verdicts:" line in the criteria; unrestricted)')
        out += [_t('- 基準の文書: {p}', '- Criteria document: {p}', p=os.path.basename(cf.criteria)),
                _t('- 許す判定: {a}', '- Allowed verdicts: {a}', a=allowed)]
    else:
        out.append(_t('- 基準の文書: なし（criteria: の行がない。判定の根拠が比較のファイルの外から確かめられない）',
                      '- Criteria document: none (no criteria: line; the basis of the verdict cannot be checked outside this file)'))
    if not cf.verdicts:
        out.append(_t('- 判定: なし（[verdict] に書く）', '- Verdict: none (write it in [verdict])'))
    for v, note, i in cf.verdicts:
        lab = VERDICT_LABEL[v][1] if _en() else VERDICT_LABEL[v][0]
        out += [_t('- 判定: **{v}**（{l}。{i} 行目）', '- Verdict: **{v}** ({l}; line {i})', v=VERDICT_SHOW[v], l=lab, i=i),
                _t('- 理由: {r}', '- Reason: {r}', r=note or _t('（なし）', '(none)'))]
    out += [_t('- **判定の問題**: {e}', '- **Problem with the verdict**: {e}', e=e) for e in cf.verdict_errs]
    out.append('')
    return out


def review_cell(c):
    """審査の欄: 評価は review、事実は [ai] fact-kind の種別"""
    if c.kind.startswith('fact') and c.review:
        return core.FACT_KIND_JA2EN.get(c.review, c.review) if _en() else c.review
    return c.review or (_t('未審査', 'unreviewed') if c.kind.startswith('eval') else '—')


def decisive_count(R):
    cnt = {}
    for l, p in R.res['per'].items():
        for x in (p or {}).get('singles', []):
            cnt[x] = cnt.get(x, 0) + 1
    return cnt


def intermediate_suggestions(finals, F, M, matched):
    """対応のない最終的な結論 finals（読み F）ごとに、もう一方の読み M の、対応のない中間の結論のうち文言の最も近いもの。
    [(近さ, F のリテラル, M のリテラル)]。中間の結論は最終的な結論の表に出ないので、これがないと対応を見落としやすい"""
    mids = [a.id for a in M.th.atoms.values() if a.kind == 'concl' and not {a.id, -a.id} & (matched | set(M.finals))]
    out = []
    for lf in finals:
        t = base_text(F.th.lit_text(lf))
        best = max(((difflib.SequenceMatcher(None, t, base_text(M.th.lit_text(m))).ratio(), m) for m in mids), default=None)
        if best and best[0] >= 0.6:
            out.append((best[0], lf, best[1] if lf > 0 else -best[1]))
    return out


def template(A, B, out_path, criteria=None, facts=False):
    """比較のファイルのひな形: 自動の対応と、対応のない最終的な結論を注として並べる"""
    base = os.path.dirname(os.path.abspath(out_path))
    concl, prem, _ = pair_matches(None, A, B)
    ma = {la for la, _, _, _ in concl}
    mb = {lb for _, lb, _, _ in concl}
    lines = ['@mext-compare 1',
             f'a: {os.path.relpath(os.path.abspath(A.path), base)}',
             f'b: {os.path.relpath(os.path.abspath(B.path), base)}',
             _t('; 読みの比較（mext compare）。[match] の行は AI（または人）の判断。; の後に理由を書く。',
                '; comparison of readings (mext compare). Lines in [match] are judgments by an AI (or a person); write the reason after ;.'),
             _t(';   match "A の文言" "B の文言"   … 同じ結論（または同じ前提）を指す。ラベルや #主張名 でもよい',
                ';   match "text in A" "text in B"   … the same conclusion (or premise); labels and #claim names also work'),
             _t('; 文言が同じ（〔対象〕を除いて同じ）最終的な結論と、文言が同じ前提は、自動で対応づける（ここに書かなくてよい）。',
                '; Final conclusions with the same text (ignoring 〔target〕) and premises with the same text are matched automatically.'),
             '']
    if criteria:
        lines.insert(3, f'criteria: {os.path.relpath(os.path.abspath(criteria), base)}')
    lines.append('[match]')
    ua = [l for l in A.finals if not covered(l, ma, A.finals)]
    ub = [l for l in B.finals if not covered(l, mb, B.finals)]
    sugg = []
    for la in ua:
        ta = base_text(A.th.lit_text(la))
        best = max(((difflib.SequenceMatcher(None, ta, base_text(B.th.lit_text(lb))).ratio(), lb) for lb in ub if (lb > 0) == (la > 0)), default=None)
        if best and best[0] >= 0.6:
            sugg.append((best[0], la, best[1]))
    if sugg:
        lines.append(_t('; 文言の近い組（文字の一致の割合による機械的な候補。対応するかは原文と両方の読みに照らして判断する）:',
                        '; pairs with similar texts (mechanical candidates by character overlap; judge against the source and both readings):'))
        lines += [f';   match {core.qs(A.th.lit_text(la))} {core.qs(B.th.lit_text(lb))}   ; {r:.2f}' for r, la, lb in sorted(sugg, reverse=True)]
    msugg = [(r, la, lb, 'B') for r, la, lb in intermediate_suggestions(ua, A, B, mb)] \
        + [(r, la, lb, 'A') for r, lb, la in intermediate_suggestions(ub, B, A, ma)]
    if msugg:
        lines.append(_t('; 一方の最終的な結論と、文言の近い他方の中間の結論の組（機械的な候補。同じ命題かは原文と両方の読みに照らして判断する）:',
                        '; final conclusions of one reading paired with similar intermediate conclusions of the other (mechanical candidates; judge against the source and both readings):'))
        lines += [f';   match {core.qs(A.th.lit_text(la))} {core.qs(B.th.lit_text(lb))}   ; {r:.2f} '
                  + _t('（{s} では中間の結論）', '(intermediate in {s})', s=side) for r, la, lb, side in sorted(msugg, key=lambda x: -x[0])]
    # 評価の候補: 文言の近い評価の組（前提の対応づけの手がかり。評価の部分「@…」で比べる）
    ev_a = [c for c in A.cands if c.kind in ('eval', 'eval-all')]
    ev_b = [c for c in B.cands if c.kind in ('eval', 'eval-all')]
    have = {(ca.text, cb.text) for ca, cb, _, _ in prem}
    esugg = []
    def sim(a, b):
        # 事実の部分（原文の引用に近いことが多い）と評価の部分の、近いほう
        fa, _, va = a.rpartition('@')
        fb, _, vb = b.rpartition('@')
        return max(difflib.SequenceMatcher(None, fa, fb).ratio(), difflib.SequenceMatcher(None, va, vb).ratio())
    for ca in ev_a:
        best = max(((sim(ca.text, cb.text), cb) for cb in ev_b), default=None, key=lambda x: x[0])
        if best and best[0] >= 0.45 and (ca.text, best[1].text) not in have:
            esugg.append((best[0], ca, best[1]))
    if esugg:
        lines.append(_t('; 事実か評価の文言の近い評価の組（前提の対応づけの機械的な候補。同じ判断かは原文に照らして判断する）:',
                        '; evaluations whose fact or evaluation wording is similar (mechanical candidates for matching premises; judge against the source):'))
        lines += [f';   match {core.qs(ca.text)} {core.qs(cb.text)}   ; {r:.2f}'
                  for r, ca, cb in sorted(esugg, key=lambda x: -x[0])[:20]]
    if facts:
        gs = fact_groups(None, A, B)
        fa = [l for l in scenarios.matcha_facts(A.th) if not any(l in g[0] for g in gs)]
        fb = [l for l in scenarios.matcha_facts(B.th) if not any(l in g[1] for g in gs)]
        fs = []
        for l in fa:
            best = max(((difflib.SequenceMatcher(None, A.th.lit_text(l), B.th.lit_text(m)).ratio(), m) for m in fb), default=None)
            if best and best[0] >= 0.45:
                fs.append((best[0], l, best[1]))
        lines.append(_t('; 文言の近い事実の組（機械的な候補。--facts で一緒に抜く。同じ事実かは原文に照らして判断する）:',
                        '; facts with similar texts (mechanical candidates; --facts removes them together; judge against the source):'))
        lines += [f';   match {core.qs(A.th.lit_text(l))} {core.qs(B.th.lit_text(m))}   ; {r:.2f}' for r, l, m in sorted(fs, key=lambda x: -x[0])]
        for side, R, us in (('A', A, fa), ('B', B, fb)):
            lines.append(_t('; 対応のない事実（{s}）:', '; facts with no counterpart ({s}):', s=side))
            lines += [f';   {core.qs(R.th.lit_text(l))}' for l in us]
    lines.append(_t('; 対応のない最終的な結論（A）:', '; final conclusions with no counterpart (A):'))
    lines += [f';   {core.qs(A.th.lit_text(l))}' for l in ua]
    lines.append(_t('; 対応のない最終的な結論（B）:', '; final conclusions with no counterpart (B):'))
    lines += [f';   {core.qs(B.th.lit_text(l))}' for l in ub]
    if criteria:
        allowed = criteria_allowed(criteria) if os.path.exists(criteria) else None
        lines += ['', '[verdict]',
                  _t('; 基準の文書に照らした判定を一行で書く: verdict A>B | B>A | A=B | A<>B   ; 理由（基準のどの項目にあたるか）',
                     '; write one verdict against the criteria: verdict A>B | B>A | A=B | A<>B   ; reason (which items of the criteria apply)')]
        if allowed:
            lines.append(_t('; この基準が許す判定: {a}', '; verdicts these criteria allow: {a}', a=' '.join(allowed)))
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')


def cmd_compare(args):
    files = args.files
    if args.size is not None and (args.size < 1 or not args.facts):
        raise SystemExit(_t('--size は 1 以上の整数で、--facts と一緒に使う', '--size takes an integer of 1 or more and is used with --facts'))
    if args.init:
        if len(files) != 2:
            raise SystemExit(_t('--init には A.mext と B.mext を指定する', '--init takes A.mext and B.mext'))
        stems = [os.path.splitext(os.path.basename(f))[0] for f in files]
        if stems[0] == stems[1]:   # 同じ名前なら、ディレクトリの名前を前に付けて見分ける
            stems = [(os.path.basename(os.path.dirname(os.path.abspath(f))) + '-' + st) for f, st in zip(files, stems)]
        out = args.output or '{}.vs.{}.compare'.format(*stems)
        if os.path.exists(out):
            raise SystemExit(_t('{o} はすでにあります（上書きしない）', '{o} already exists (not overwritten)', o=out))
        template(Reading(files[0]), Reading(files[1]), out, args.criteria, args.facts)
        print(_t('{o} を書き出しました（[match] に対応を書いてから mext compare {o}）', 'wrote {o} (write correspondences in [match], then run mext compare {o})', o=out))
        return 0
    cf, cpath = None, None
    if len(files) == 1 and files[0].endswith('.compare'):
        cpath = files[0]
        cf = CompareFile(cpath).load()
        a, b = cf.a, cf.b
    elif len(files) == 2:
        a, b = files
        if args.match:
            cpath = args.match
            cf = CompareFile(cpath).load()
    else:
        raise SystemExit(_t('X.compare か、A.mext B.mext を指定する', 'give X.compare, or A.mext B.mext'))
    md = compare_md(Reading(a), Reading(b), cf, cpath, args.facts, args.size)
    if args.output:
        open(args.output, 'w', encoding='utf-8').write(md + '\n')
        print(_t('{o} を書き出しました', 'wrote {o}', o=args.output))
    else:
        print(md)
    return 0


def add_parsers(sub):
    p = sub.add_parser('compare', help='読みの比較 / compare two transcriptions (readings) of the same document')
    p.add_argument('files', nargs='+', help='X.compare、または A.mext B.mext / X.compare, or A.mext B.mext')
    p.add_argument('-m', '--match', help='対応を書いた比較のファイル（A.mext B.mext と使う） / comparison file with [match] (with A.mext B.mext)')
    p.add_argument('--init', action='store_true', help='比較のファイルのひな形を書き出す / write a template comparison file')
    p.add_argument('--facts', action='store_true', help='共通の事実を抜いて、結論への答えが食い違う極小の組を探す（--init では事実の対応の候補も書く） / remove common facts and list minimal sets where the answers differ')
    p.add_argument('--size', type=int, help='--facts で一度に抜く事実の数の上限（既定は、調べる組が 2000 通りほどに収まる大きさ） / maximum number of facts removed at once')
    p.add_argument('--criteria', help='判定の基準の文書（--init と使う。criteria: の行と [verdict] を書く） / criteria document for a verdict (with --init)')
    p.add_argument('-o', '--output')
    return {'compare': cmd_compare}
