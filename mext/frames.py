# -*- coding: utf-8 -*-
"""フレーム（0.13.0）: 同じ文言の論点（? …）に複数の主張が答えているとき、答えの一つに立って（ほかの答えの主張を採らずに）解き直す。

- mext frames X.mext: 問いごとに、立てるフレームと、フレームごとの最終的な結論の成否を一覧にする。
- mext explain / mext summary の --frame: フレームを一つ（問いが複数なら、問いごとに一つ）選んで調べる。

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


def find(th, name):
    """--frame の指定（ラベル、主張の文言、番号）から主張のリテラルを得る。ラベルを番号より先に見る"""
    fs = frame_list(th)
    for pick in (lambda f: f[1], lambda f: th.lit_text(f[2]), lambda f: f[0]):
        hit = [f[2] for f in fs if pick(f) == name]
        if len(hit) == 1:
            return hit[0]
        if hit:
            raise SystemExit(_t('フレーム「{n}」にあたる主張が複数あります。番号で指定してください（{a}）',
                                'frame “{n}” matches several claims; use a number ({a})',
                                n=name, a=', '.join(f[0] for f in fs if pick(f) == name)))
    if not fs:
        raise SystemExit(none_text())
    raise SystemExit(_t('フレーム「{n}」がありません（あるもの: {a}）', 'no frame “{n}” (available: {a})',
                        n=name, a=', '.join(f'{f[0]} {f[1]}' for f in fs)))


def none_text():
    return _t('フレームに立てられる問いがありません（同じ文言の論点（?）に二つ以上の主張が答えているときに、答えごとのフレームができる）',
              'no question to frame (a frame is made for each answer when two or more claims answer an issue (?) with the same wording)')


def frame_theory(th, names):
    """names の答えに立った理論。それぞれが答えている問いについて、ほかの答えの主張を外す"""
    chosen = list(dict.fromkeys(find(th, n) for n in names))
    qs = questions(th)
    out = {}                    # 採らない主張 -> 問いの文言
    fixed = {}
    for bare, xs in qs.items():
        owners = [x['owner'] for x in xs]
        mine = [o for o in owners if o in chosen]
        if len(mine) > 1:
            raise SystemExit(_t('フレーム {a} は、同じ問い「{b}」への別の答えなので、一緒には選べません',
                                'frames {a} are different answers to the same question “{b}” and cannot be chosen together',
                                a=join(q(analysis.owner_name(th, o)) for o in mine), b=bare))
        if mine:
            fixed[bare] = mine[0]
            for o in owners:
                if o != mine[0]:
                    out.setdefault(o, bare)
    # 主張のデフォルトと、不成立からの結論のデフォルト（⊤ : ¬主張, 結論 / 結論）。後者を残すと、外したことが不成立と読まれて働く
    gone = {n: d for n, d in th.defaults.items()
            if (d.kind == 'claim' and d.concl[0] in out) or (d.kind == 'failure' and any(-j in out for j in d.just))}
    t = analysis.variant(th, drop_defaults=gone)
    # th がすでにフレームをかけた理論なら、重ねる
    t.frame_names = getattr(th, 'frame_names', []) + [analysis.owner_name(th, o) for o in chosen]
    t.frame_ids = getattr(th, 'frame_ids', []) + [th.lit_text(o) for o in chosen]     # 理論を作り直すコマンドがかけ直すため（主張の文言）
    t.frame_fixed = {**getattr(th, 'frame_fixed', {}), **fixed}
    t.frame_out = {**getattr(th, 'frame_out', {}), **out}
    t.frame_dropped = {**getattr(th, 'frame_dropped', {}), **gone}
    return t


def frame_note(th):
    """出力の見出しの次に置く一行"""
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
                + join(f'{q(analysis.owner_name(th, o))} ({b})' for b, o in fixed.items())]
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
            out.append(f'| {num[o]} {esc(analysis.owner_name(th, o))} | {esc(x["norm"] or "—")} | {r[3]} ({r[4]}) |')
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
    if not questions(th):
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
