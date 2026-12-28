#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Extension の列挙を、全部の組を試す素朴な列挙と突き合わせる（0.15.3）。乱数の種は固定。Extension の集合だけでなく、番号の順も同じこと"""
import itertools
import os
import random
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from mext import core


class T:
    """core.extensions が使う属性だけを持つ理論"""


def brute(th):
    """0.15.2 までの列挙（衝突しうるデフォルトが 12 個以下のとき）"""
    defs = list(th.defaults.values())
    P = core.fast_closure(th, defs)
    conf = [d for d in defs if any(-j in P for j in d.just)]
    safe = [d for d in defs if d not in conf]
    if not core.consistent(core.fast_closure(th, [])):
        return [core.INCONSISTENT]
    found = []
    for k in range(len(conf) + 1):
        for G in itertools.combinations(conf, k):
            S = core.fast_closure(th, safe + list(G))
            if core.consistent(S) and S not in found and core.is_extension(th, S):
                found.append(S)
    return found


def rand_theory(rnd):
    n = rnd.randint(3, 9)

    def lit():
        return rnd.choice((1, -1)) * rnd.randint(1, n)
    t = T()
    t.W = list({abs(x): x for x in (lit() for _ in range(rnd.randint(0, 3)))}.values())
    t.rules = [core.Rule([lit() for _ in range(rnd.randint(1, 2))], lit(), 0, '') for _ in range(rnd.randint(0, 5))]
    t.defaults = {}
    for i in range(rnd.randint(1, 9)):
        concl = [lit() for _ in range(rnd.randint(1, 2))]
        just = [lit() for _ in range(rnd.randint(0, 2))] + (concl if rnd.random() < .6 else [])     # 正規でないデフォルトも混ぜる
        t.defaults[f'd{i}'] = core.Default(f'd{i}', [lit() for _ in range(rnd.randint(0, 2))], just, concl, 'claim', 0, '')
    return t


rnd, bad, many, none = random.Random(20261229), 0, 0, 0
N = 20000
for k in range(N):
    t = rand_theory(rnd)
    a, b = core.extensions(t)[0], brute(t)
    many += len(b) > 1
    none += not b
    if a != b:
        bad += 1
        if bad <= 3:
            print('NG  ', k, a, b)
print(f'{"NG" if bad else "OK"}  列挙の突き合わせ: {N} 個の理論（Extension が複数 {many}、なし {none}）、食い違い {bad}')
sys.exit(1 if bad else 0)
