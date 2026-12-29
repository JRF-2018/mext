# -*- coding: utf-8 -*-
"""フレーム（0.13.0）: 同じ文言の論点（? …）に複数の主張が答えているとき、答えの一つに立って（ほかの答えの主張を採らずに）解き直す。

- mext frames X.mext: 問いごとに、立てるフレームと、フレームごとの最終的な結論の成否を一覧にする。
- mext explain / mext summary の --frame: フレームを一つ（問いが複数なら、問いごとに一つ）選んで調べる。

見方（0.16.0）: Matcha の一番外側に `? 問い: ( $甲 & not $乙 )@評価 as 名前` と書いた、採る主張と採らない主張の一覧。--frame 名前 で選ぶ。

「採らない」は、主張のデフォルトを理論から外すことで、否定することではない（¬主張 は足さない）。論点の中身（理由・あてはめ）は残る。
"""
import os
import re
import shlex

try:
    from . import core, analysis
    from .i18n import t as _t, join, q
except ImportError:            # パッケージとしてではなく直接実行された場合
    import core                # noqa: E402
    import analysis            # noqa: E402
    from i18n import t as _t, join, q  # noqa: E402
INCONSISTENT = core.INCONSISTENT


def questions(th):
    """二つ以上の主張が答えている問い: {問いの文言: [論点の記録（主張ごとに一つ）]}"""
    out = {}
    for x in getattr(th, 'issue_status', []):
        if x['owner'] is not None:
            out.setdefault(x['bare'], {}).setdefault(x['owner'], x)
    return {b: list(xs.values()) for b, xs in out.items() if len(xs) > 1}


def frame_list(th):
    """フレームの一覧 [(番号 'F1', 名前, 主張のリテラル)]。番号は Matcha に答えが現れる順"""
    owners = dict.fromkeys(x['owner'] for xs in questions(th).values() for x in xs)
    return [(f'F{i}', analysis.owner_name(th, o), o) for i, o in enumerate(owners, 1)]


def answer_names(th, o):
    """主張 o の答え（主張の中の論点）に付けた名前（? 問い as 名前。0.16.0）"""
    return list(dict.fromkeys(x['label'] for x in getattr(th, 'issue_status', []) if x['owner'] == o and x.get('label')))


def frame_name(th, o):
    """一覧に出すフレームの名前: 主張のラベル。答えに名前があれば「答えの名前（主張のラベル）」"""
    n, a = analysis.owner_name(th, o), answer_names(th, o)
    return _t('{a}（{n}）', '{a} ({n})', a=', '.join(a), n=n) if a else n


def find_view(th, name):
    return next((v for v in getattr(th, 'views', []) if v['name'] == name), None)


def find(th, name):
    """--frame の指定（ラベル、主張の文言、答えの名前、番号）から主張のリテラルを得る。ラベルを番号より先に見る"""
    fs = frame_list(th)
    for pick in (lambda f: [f[1]], lambda f: [th.lit_text(f[2])], lambda f: answer_names(th, f[2]), lambda f: [f[0]]):
        hit = [f[2] for f in fs if name in pick(f)]
        if len(hit) == 1:
            return hit[0]
        if hit:
            raise SystemExit(_t('フレーム「{n}」にあたる主張が複数あります。番号で指定してください（{a}）',
                                'frame “{n}” matches several claims; use a number ({a})',
                                n=name, a=', '.join(f[0] for f in fs if name in pick(f))))
    views = getattr(th, 'views', [])
    if not fs and not views:
        raise SystemExit(none_text())
    hint = ''
    l = th.labels.get(name)
    if l is not None and th.by_id[abs(l)].kind not in ('claim', 'concl'):
        hint = _t('。「{n}」は、問い（?）ではなく「{t}」に付いた名前です。答えに名前を付けるなら、問いの文言の直後に ? 問い as 名前 と書きます',
                  '. “{n}” is the name of “{t}”, not of a question (?). To name an answer, write ? question as name, right after the wording of the question',
                  n=name, t=th.lit_text(l))
    raise SystemExit(_t('フレーム「{n}」がありません（あるもの: {a}）', 'no frame “{n}” (available: {a})',
                        n=name, a=', '.join([v['name'] for v in views] + [f'{f[0]} {frame_name(th, f[2])}' for f in fs])) + hint)


def none_text():
    return _t('フレームに立てられる問いがありません（同じ文言の論点（?）に二つ以上の主張が答えているときに、答えごとのフレームができる）',
              'no question to frame (a frame is made for each answer when two or more claims answer an issue (?) with the same wording)')


def frame_theory(th, names):
    """names の答え・見方に立った理論。採る主張が答えている問いについて、挙げていないほかの答えの主張を外し、
    見方が採らないと挙げた主張も外す。名前を重ねたときは、同じ問いに違う答えを採るものを断る"""
    picks = []                  # (表示の名前, かけ直すための名前, 採る主張, 採らない主張)
    for n in dict.fromkeys(names):
        v = find_view(th, n)
        if v:
            picks.append((n, n, v['take'], v['drop']))
        else:
            o = find(th, n)
            picks.append((analysis.owner_name(th, o), th.lit_text(o), [o], []))
    picks = list({p[1]: p for p in picks}.values())
    out = {o: '' for p in picks for o in p[3]}       # 採らない主張 -> 問いの文言（見方が直接挙げたものは空）
    for n, _i, take, _d in picks:
        for o in take:
            if o in out:
                raise SystemExit(_t('見方・フレーム {a} は、主張「{c}」を採るかどうかで食い違うので、一緒には選べません。両方を参照する見方を書いて、どちらにするかを決めてください',
                                    'the views or frames {a} disagree on the claim “{c}” and cannot be chosen together. Write a view that refers to both and decide there',
                                    a=join(q(p[0]) for p in picks if o in p[2] or o in p[3]), c=analysis.owner_name(th, o)))
    fixed = {}                  # 問いの文言 -> 採る答え
    for bare, xs in questions(th).items():
        owners = [x['owner'] for x in xs]
        mine = [(p[0], [o for o in owners if o in p[2]]) for p in picks]
        mine = [m for m in mine if m[1]]
        if len({tuple(m[1]) for m in mine}) > 1:
            raise SystemExit(_t('フレーム {a} は、同じ問い「{b}」への別の答えなので、一緒には選べません',
                                'frames {a} are different answers to the same question “{b}” and cannot be chosen together',
                                a=join(q(m[0]) for m in mine), b=bare))
        if mine:
            fixed[bare] = mine[0][1]
    takes = {o for p in picks for o in p[2]}
    for bare, mine in fixed.items():
        for x in questions(th)[bare]:
            if x['owner'] not in takes:
                out.setdefault(x['owner'], bare)
    # 主張のデフォルトと、不成立からの結論のデフォルト（⊤ : ¬主張, 結論 / 結論）。後者を残すと、外したことが不成立と読まれて働く
    gone = {n: d for n, d in th.defaults.items()
            if (d.kind == 'claim' and d.concl[0] in out) or (d.kind == 'failure' and any(-j in out for j in d.just))}
    t = analysis.variant(th, drop_defaults=gone)
    # th がすでにフレームをかけた理論なら、重ねる
    t.frame_names = getattr(th, 'frame_names', []) + [p[0] for p in picks]
    t.frame_ids = getattr(th, 'frame_ids', []) + [p[1] for p in picks]     # 理論を作り直すコマンドがかけ直すため（見方の名前か、主張の文言）
    t.frame_fixed = {**getattr(th, 'frame_fixed', {}), **fixed}
    t.frame_out = {**getattr(th, 'frame_out', {}), **out}
    t.frame_dropped = {**getattr(th, 'frame_dropped', {}), **gone}
    return t


def names_of(th, os_):
    return join(q(analysis.owner_name(th, o)) for o in os_) if os_ else _t('（なし）', '(none)')


def view_text(th, v):
    """見方の中身の一行（参照を展開した後）"""
    return _t('採る {t}、採らない {d}', 'adopts {t}; does not adopt {d}', t=names_of(th, v['take']), d=names_of(th, v['drop']))


def frame_note(th):
    """出力の見出しの次に置く一行"""
    vs = [v for v in (find_view(th, n) for n in th.frame_names) if v]
    if vs:
        return _t('（フレーム: {f}。見方 {v}。主張{o}を採らずに解いた結果。E の番号はこのフレームの中の番号で、「この見方に立てば」の結論である）',
                  '(frame: {f}. View {v}. Solved without adopting the claims {o}. Extension numbers are those within this frame, and conclusions are conditional on this view)',
                  f=join(q(n) for n in th.frame_names), v='; '.join(f'{q(v["name"])}: {view_text(th, v)}' + (f' {review_cell(v)}' if v['review'] in ('doubtful', 'reject') else '') for v in vs), o=names_of(th, th.frame_out))
    return _t('（フレーム: {f}。同じ問いへのほかの答え{o}を採らずに解いた結果。E の番号はこのフレームの中の番号で、「この見方に立てば」の結論である）',
              '(frame: {f}. Solved without adopting the other answers to the same question, {o}. Extension numbers are those within this frame, and conclusions are conditional on this view)',
              f=join(q(n) for n in th.frame_names), o=join(q(analysis.owner_name(th, o)) for o in th.frame_out))


def frame_opt(th):
    """このフレームを指すコマンドの引数"""
    return ''.join(' --frame ' + (n if re.fullmatch(r'[\w.-]+', n) else shlex.quote(n)) for n in getattr(th, 'frame_names', []))


def solve_state(th):
    """(特別な状態, 懐疑的帰結, 信憑的帰結, Extension の数, preferred の数)"""
    exts, pref, _ = core.solve(th)
    n, p = len(exts), sum(1 for x in pref if x)
    if INCONSISTENT in exts:
        return 'inconsistent', set(), set(), n, p
    if not p:
        return 'nopref', set(), set(), n, p
    sk, cr = core.summarize(th, exts, pref)
    return None, sk or set(), cr or set(), n, p


def cell(r, l):
    if r[0]:
        return r[0]
    return analysis.status(l, r[1], r[2])


CELL = {'holds': ('成り立つ', 'holds'), 'neg': ('否定が成り立つ', 'negation holds'), 'credulous': ('分かれる', 'split'),
        'none': ('成り立たない', 'does not hold'), 'inconsistent': ('（矛盾）', '(inconsistent)'), 'nopref': ('（preferred なし）', '(no preferred)')}


def reading(free, cells):
    """結論一つの読み。free は問いを固定しないときの状態、cells は [(フレームの名前, 状態)]"""
    by = {}
    for n, s in cells:
        by.setdefault(s, []).append(n)
    if len(by) == 1:
        s = next(iter(by))
        if s == 'none' and free in ('holds', 'credulous'):
            return _t('**一つの答えだけでは成り立たない**（複数の答えがそろって初めて成り立つ）', '**holds under no single answer** (it needs several answers together)')
        t = _t('どのフレームでも{s}', '{s} in every frame', s=_t(*CELL[s]))
    else:
        t = _t('、', '; ').join(_t('{n} でだけ{s}', '{s} only in {n}', n=', '.join(by[s]), s=_t(*CELL[s]))
                               for s in ('holds', 'credulous', 'neg', 'inconsistent', 'nopref') if s in by)
    if free != 'holds' and 'holds' in by:
        t += _t('。固定しなければ{s}', '. Without fixing the question: {s}', s=_t(*CELL[free]))
    return t


def view_notes(th, v, ft, r):
    """見方について知らせること: 挙げた主張が成り立たない、外れる答えがない、答えが残らない問いがある"""
    out = []
    n = q(v['name'])
    for o in v['take']:
        failure = any(d.kind == 'failure' and -o in d.just for d in ft.defaults.values())    # 不成立と書かれた主張は、成り立たないのが当然
        s = cell(r, o)
        if s != 'holds' and not failure and s not in ('inconsistent', 'nopref'):
            out.append(_t('- {n}: 採ると挙げた主張{o}が、この見方では{s}（理由は mext explain … --frame でたどれる）', '- {n}: the claim {o}, listed as adopted, {s} in this view (trace the reason with mext explain … --frame)',
                          n=n, o=q(analysis.owner_name(th, o)), s=_t(*CELL[s])))
    qs = questions(th)
    for o in v['take']:
        if not any(o in [x['owner'] for x in xs] for xs in qs.values()):
            out.append(_t('- {n}: 主張{o}の問いに、ほかの答えがないので、挙げても外れるものがない', '- {n}: no other claim answers the question of {o}, so listing it excludes nothing',
                          n=n, o=q(analysis.owner_name(th, o))))
    for b, xs in qs.items():
        if all(x['owner'] in ft.frame_out for x in xs):
            out.append(_t('- {n}: 問い「{b}」には、採る答えが一つも残らない', '- {n}: no adopted answer is left for the question “{b}”', n=n, b=b))
    return out


def review_cell(v):
    return f'@{v["eval"]}' + (_t('（自動）', ' (automatic)') if v['auto'] else '') + f' 〔{v["review"] or _t("未審査", "unreviewed")}〕'


def views_md(th, path, scenario=None):
    """書かれた見方（? 問い: ( … ) as 名前）の表"""
    esc = analysis.esc
    vs = getattr(th, 'views', [])
    if not vs:
        return []
    out = ['', _t('## 書かれた見方', '## Declared views'), '']
    if getattr(th, 'frame_names', None):
        return out + [_t('（先に固定したフレームがあるので省いた。--frame なしの mext frames が一覧にする: {v}）', '(omitted because a frame is already fixed; mext frames without --frame lists them: {v})',
                         v=join(q(v['name']) for v in vs))]
    out += [_t('Matcha に書かれた、採る主張と採らない主張の一覧（ほかの見方への参照は展開した）。理論には入らず、--frame で選んだときだけ使う。',
               'Lists, written in the Matcha file, of the claims adopted and not adopted (references to other views are expanded). They are not part of the theory and are used only when chosen with --frame.'), '',
            _t('| 見方 | 問い | 採る | 採らない（not） | 採らない（同じ問いのほかの答え） | 評価（review "見方の名前"） | Extension（preferred） |',
               '| view | question | adopted | not adopted (not) | not adopted (other answers to the same question) | evaluation (review "name of the view") | Extensions (preferred) |'), '|' + '---|' * 7]
    free = solve_state(th)
    rows, notes = [], []
    for v in vs:
        ft = frame_theory(th, [v['name']])
        r = solve_state(ft)
        rows.append((v, r))
        notes += view_notes(th, v, ft, r)
        rest = [o for o in ft.frame_out if o not in v['drop']]
        out.append('| ' + ' | '.join(map(esc, [v['name'], v['head'], names_of(th, v['take']), names_of(th, v['drop']), names_of(th, rest), review_cell(v), f'{r[3]} ({r[4]})'])) + ' |')
    finals = list(dict.fromkeys(-l if -l in free[1] else l for l in core.final_conclusions(th)))
    out += ['', '| ' + ' | '.join([_t('最終的な結論', 'final conclusion'), _t('固定しない', 'not fixed')] + [esc(v['name']) for v, _r in rows]) + ' |', '|' + '---|' * (2 + len(rows))]
    out += ['| ' + ' | '.join([esc(th.lit_text(l)), _t(*CELL[cell(free, l)])] + [_t(*CELL[cell(r, l)]) for _v, r in rows]) + ' |' for l in finals]
    if notes:
        out += [''] + notes
    f = os.path.basename(path)
    return out + ['', '```', f'python3 -m mext summary {f}{analysis.scenario_opt(scenario)}{frame_opt(frame_theory(th, [vs[0]["name"]]))}', '```']


def view_lines(th, path):
    """summary に置く、書かれた見方の一覧"""
    vs = getattr(th, 'views', [])
    if not vs:
        return []
    out = ['', _t('## 書かれた見方（--frame で選んだときだけ使う。固定しない結論には効かない）',
                  '## Declared views (used only when chosen with --frame; no effect on the unfixed conclusions)'), '']
    for v in vs:
        out.append(f'- {q(v["name"])} {v["head"]}: {view_text(th, v)}' + _t('。', '. ') + review_cell(v) + (_t('。AI の理由: {w}', '. AI’s reason: {w}', w=v['note']) if v['note'] else '')
                   + _t('（{l}）', ' ({l})', l=analysis.where(th, v['line'], v['file'])))
    out.append(_t('（見方ごとの結論は mext frames {f}。審査は review "見方の名前" ok|doubtful|reject で、結論は変えない）',
                  '(conclusions under each view: mext frames {f}. Review with review "name of the view" ok|doubtful|reject; it does not change conclusions)', f=os.path.basename(path)))
    return out


def frames_md(th, path, scenario=None):
    esc = analysis.esc
    fixed = getattr(th, 'frame_fixed', {})
    qs = {b: xs for b, xs in questions(th).items() if b not in fixed}
    out = [_t('# フレーム: {f}', '# Frames: {f}', f=os.path.basename(path)), '',
           _t('（mext frames の出力。同じ文言の論点（?）への答えを一つずつフレームとし、ほかの答えの主張を採らずに Extension を計算し直した結果。'
              '結論は「この見方に立てば」という条件付きで、どの見方が正しいかは示さない。採らない答えからの反論や優先も働かなくなる）',
              '(output of mext frames. Each answer to an issue (?) with the same wording is taken as a frame, and the Extensions are recomputed without adopting '
              'the claims of the other answers. Conclusions are conditional on the view and do not show which view is right; objections and priorities coming from the answers not adopted no longer work)')]
    if scenario:
        out += ['', _t('（シナリオ「{n}」の事実の組をかけた理論についての結果）', '(results for the theory under the scenario “{n}”)', n=scenario)]
    if fixed:
        out += ['', _t('先に固定したフレーム: ', 'Frames already fixed: ')
                + join(f'{q(analysis.owner_name(th, o))} ({b})' for b, os_ in fixed.items() for o in os_)]
    out += views_md(th, path, scenario)
    if not qs and not fixed:
        return '\n'.join(out)
    if not qs:
        return '\n'.join(out + ['', _t('（ほかに固定できる問いはない）', '(no other question to fix)')])
    num = {o: i for i, _, o in frame_list(th)}
    free = solve_state(th)
    sk = free[1]
    finals = list(dict.fromkeys(-l if -l in sk else l for l in core.final_conclusions(th)))
    done = {}
    for bare, xs in qs.items():
        # 先に固定した問いの答えとして外した主張には立てない
        owners = [x for x in xs if x['owner'] not in getattr(th, 'frame_out', {})]
        rows = []
        for x in owners:
            o = x['owner']
            if o not in done:
                t = frame_theory(th, [th.lit_text(o)])
                done[o] = (solve_state(t), t)
            rows.append((o, x, *done[o]))
        out += ['', f'## {bare}', '',
                _t('| フレーム | 規範（=>） | Extension（preferred） |', '| frame | norm (=>) | Extensions (preferred) |'), '|---|---|---|',
                f'| {_t("（固定しない）", "(not fixed)")} | — | {free[3]} ({free[4]}) |']
        for o, x, r, _ft in rows:
            out.append(f'| {num[o]} {esc(frame_name(th, o))} | {esc(x["norm"] or "—")} | {r[3]} ({r[4]}) |')
        for o, x, r, ft in rows:
            also = [b for b in ft.frame_fixed if b != bare and b in qs]
            if also:
                out.append(_t('\n（{n} は {b} にも答えているので、その問いも一緒に固定する）', '\n({n} also answers {b}, so that question is fixed too)',
                              n=num[o], b=join(q(b) for b in also)))
        out += ['', '| ' + ' | '.join([_t('最終的な結論', 'final conclusion'), _t('固定しない', 'not fixed')] + [num[o] for o, *_ in rows]
                                     + [_t('読み', 'reading')]) + ' |', '|' + '---|' * (3 + len(rows))]
        for l in finals:
            cs = [(num[o], cell(r, l)) for o, x, r, _ in rows]
            f = cell(free, l)
            out.append('| ' + ' | '.join([esc(th.lit_text(l)), _t(*CELL[f])] + [_t(*CELL[s]) for _, s in cs] + [esc(reading(f, cs))]) + ' |')
        if not finals:
            out.append('| ' + _t('（最終的な結論はない）', '(no final conclusion)') + ' |' + ' |' * (2 + len(rows)))
    opt = analysis.scenario_opt(scenario) + (frame_opt(next(iter(done.values()))[1]) if done else '')
    f = os.path.basename(path)
    out += ['', _t('## 一つのフレームを調べる', '## Examining one frame'), '',
            _t('番号でもラベルでも指定できる。番号は Matcha に答えを足すと変わるので、記録に残すならラベルで書く。問いが複数あれば --frame を重ねる。',
               'Give a label or a number. Numbers change when answers are added to the Matcha file, so use labels in records. Repeat --frame for several questions.'),
            '', '```', f'python3 -m mext summary {f}{opt}']
    if finals:
        tx = th.lit_text(finals[0])
        out.append(f'python3 -m mext explain {f}{opt} E1 ' + (shlex.quote(tx) if re.search(r'["$`\\!]', tx) else f'"{tx}"'))
    return '\n'.join(out + ['```'])


def cmd_frames(args):
    mf, th, _ = analysis.load(args.file, args.scenario)
    if not questions(th) and not getattr(th, 'views', []):
        print(none_text())
        return 1
    if args.frame:
        th = frame_theory(th, args.frame)
    md = frames_md(th, args.file, args.scenario)
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(md + '\n')
        print(_t('{o} を書き出しました', 'wrote {o}', o=args.output))
    else:
        print(md)
    return 0


def add_parsers(sub):
    p = sub.add_parser('frames', help='同じ問いへの答えを一つずつフレームとして解き直した一覧 / conclusions under each answer to the same question')
    p.add_argument('file')
    p.add_argument('--frame', action='append', help='先に固定するフレーム（ラベルか番号。何度でも） / frame to fix first (label or number; repeatable)')
    p.add_argument('--scenario', help='[scenario 名前] の事実の組をかけた理論について調べる / analyze the theory under a scenario')
    p.add_argument('-o', '--output')
    return {'frames': cmd_frames}
