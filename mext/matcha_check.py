#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
matcha-check（python3 -m mext.matcha_check） -- Matcha / Matcha-D の決定論的な構文チェッカ

Matcha (https://www.elecode.jp/matcha) は花房孟胤氏による法的推論の形式言語である。
公式の BNF は公開されていないため、このチェッカの文法は Elecode のページと
花房氏の連載「法律には形式言語がない」の用例から本レポートが読み取ったものである。

Matcha-D は本レポートによる最小拡張:
    >> 結論 as ラベル         … 主張（＝デフォルト）に名前を付ける（as は Matcha 既存）
    ... !> $ラベル            … この主張はラベルの主張の「例外」である（例外が勝つ）
    "要件"                    … 「要件」の別表記（英文のため。要素の先頭に置いたときだけ）
    >> not 結論 / >> !結論    … 結論の古典否定（>> の直後に置いたときだけ演算子。両者は同じ意味）
    :: 優先 $d2 > $d1         … 例外関係とは別に優先順位だけを宣言する注釈行（任意）。英語は :: priority
    :: 択一 $a | $b | $c      … 並べた主張は高々一つしか成り立たないという宣言（任意）。英語は :: exclusive

使い方:
    matcha-check FILE.matcha            # エラー・警告の一覧（エラーがあれば終了コード 1）
    matcha-check --tree FILE.matcha     # 構文木を人が読める形で表示
    matcha-check --json FILE.matcha     # 構文木を JSON で出力

依存ライブラリなし（Python 3.8 以降）。
"""
import sys
import re
import json
import argparse

try:
    from .i18n import t as _t, set_lang
except ImportError:            # パッケージとしてではなく直接実行された場合
    from i18n import t as _t, set_lang  # noqa: E402

# ---------------------------------------------------------------------------
# 全角記号の正規化（1 文字 → 1 文字なので桁位置は変わらない）
# 全角の括弧（）は法文中で普通に使われる（「建造物」（１０８条）など）ので変換しない。
# ---------------------------------------------------------------------------
FULLWIDTH = {
    '＃': '#', '％': '%', '＾': '^', '＠': '@', '＆': '&', '｜': '|', '＄': '$',
    '？': '?', '！': '!', '＋': '+', '：': ':', '＜': '<', '＞': '>', '＝': '=',
    '～': '~', '〜': '~',
}
FW_TABLE = str.maketrans(FULLWIDTH)

# 2 文字の演算子（長いものから照合）
OPS2 = ['<=', '>>', '~>', '=>', '!>']
# 1 文字の演算子
OPS1 = ['&', '|', '@', '^', ':']
# テキストの読み取りを止める演算子の先頭
STOP2 = set(OPS2)
STOP1 = set(OPS1)

LABEL_CHARS = r'[^\s<>=~!&|@^:()「」"$]+'
AS_RE = re.compile(r'\s+as\s+(' + LABEL_CHARS + r')\s*(?=$|<=|>>|~>|=>|!>|&|\||@|\^|:|\))')
AS_LINE_START_RE = re.compile(r'as\s+(' + LABEL_CHARS + r')\s*(?=$|<=|>>|~>|=>|!>|&|\||@|\^|:|\))')
PRIORITY_RE = re.compile(r'^(?:優先|(?i:priority))\s*\$(' + LABEL_CHARS + r')\s*>\s*\$(' + LABEL_CHARS + r')\s*$')   # :: priority は英語の別表記
EXCLUSIVE_RE = re.compile(r'^(択一|(?i:exclusive))\s*(\$' + LABEL_CHARS + r'(?:\s*\|\s*\$' + LABEL_CHARS + r')+)\s*$')   # :: exclusive は英語の別表記
# 宣言のつもりで書いたのに形が合わない見出し（黙って見出しになると、優先・択一が効いていないことに気づけない）
DECL_LIKE_RE = re.compile(r'^(優先|択一|(?i:priority|exclusive))\s*\$')


class Tok:
    __slots__ = ('type', 'value', 'line', 'col', 'indent', 'first', 'extra', 'qchar')

    def __init__(self, type_, value, line, col, indent=0, first=False, extra=None):
        self.type = type_      # NL, SECTION, PRIORITY, EXCLUSIVE, OP, LPAREN, RPAREN, QUOTE, SIGIL, MARK, REF, AS, NOT, TEXT, EOF
        self.value = value
        self.line = line
        self.col = col
        self.indent = indent   # NL: その行のインデント幅
        self.first = first     # その行の最初のトークンか
        self.extra = extra     # QUOTE: 」の後の接尾テキスト / EXCLUSIVE: 書かれた語（択一 / exclusive）
        self.qchar = '「'      # QUOTE: 「」か ""か

    def __repr__(self):
        return f'Tok({self.type},{self.value!r},L{self.line}:{self.col})'


class Diag:
    def __init__(self, level, line, col, msg, file=None):
        self.level, self.line, self.col, self.msg, self.file = level, line, col, msg, file

    def __str__(self):
        where = f'{self.file}:' if self.file else ''
        return f'{self.level}: {where}L{self.line}:{self.col}: {self.msg}'

    def to_json(self):
        d = {'level': self.level, 'line': self.line, 'col': self.col, 'msg': self.msg}
        if self.file:
            d['file'] = self.file
        return d


def indent_width(s):
    w = 0
    for ch in s:
        if ch == ' ':
            w += 1
        elif ch == '\t':
            w += 4
        elif ch == '　':
            w += 2
        else:
            break
    return w


def strip_line_comment(s):
    """// 以降をコメントとして除く（行頭か空白の直後の // のみ。URL の :// は残す）"""
    m = re.search(r'(^|\s)//', s)
    return s[:m.start()] if m else s


# ---------------------------------------------------------------------------
# 字句解析
# ---------------------------------------------------------------------------
class Lexer:
    def __init__(self, text, diags):
        self.text = text
        self.diags = diags
        self.toks = []

    def err(self, line, col, msg):
        self.diags.append(Diag('error', line, col, msg))

    def run(self):
        paren_depth = 0
        for lineno, raw in enumerate(self.text.splitlines(), 1):
            raw = raw.translate(FW_TABLE)
            body = strip_line_comment(raw).rstrip()
            if not body.strip():
                continue
            ind = indent_width(body)
            stripped = body.lstrip(' \t　')
            col0 = len(body) - len(stripped)
            self.toks.append(Tok('NL', None, lineno, col0 + 1, indent=ind))
            if stripped.startswith('::'):
                content = stripped[2:].strip()
                m = PRIORITY_RE.match(content)
                if m:
                    self.toks.append(Tok('PRIORITY', (m.group(1), m.group(2)), lineno, col0 + 1, first=True))
                    continue
                m = EXCLUSIVE_RE.match(content)
                if m:
                    labels = [x.strip()[1:] for x in m.group(2).split('|')]
                    self.toks.append(Tok('EXCLUSIVE', labels, lineno, col0 + 1, first=True, extra=m.group(1).lower()))
                    continue
                m = DECL_LIKE_RE.match(content)
                if m:
                    pri = m.group(1).lower() in ('優先', 'priority')
                    self.diags.append(Diag('warning', lineno, col0 + 1, _t(
                        '「:: {k}」の宣言の形に合わないので、ただの見出しとして読みました（効いていません）。書式は {f}',
                        'this “:: {k}” line does not have the form of a declaration and was read as a plain heading (it has no effect). The form is {f}',
                        k=m.group(1), f=(_t(':: 優先 $勝つ方 > $負ける方', ':: priority $winner > $loser') if pri
                                         else _t(':: 択一 $甲 | $乙 | $丙', ':: exclusive $a | $b | $c')))))
                self.toks.append(Tok('SECTION', content, lineno, col0 + 1, first=True))
                continue
            paren_depth = self.lex_line(stripped, lineno, col0, paren_depth)
        self.toks.append(Tok('EOF', None, len(self.text.splitlines()) + 1, 1))
        return self.toks

    def lex_line(self, s, lineno, col0, paren_depth):
        i = 0
        n = len(s)
        expect_elem = True     # 要素の先頭（#, %, ?, 「, $, (, +, ! が記号として働く位置）
        after_concl = False    # 直前が >> か（not の判定用）
        first = True

        def emit(t, v, pos, extra=None):
            nonlocal first
            self.toks.append(Tok(t, v, lineno, col0 + pos + 1, first=first, extra=extra))
            first = False

        while i < n:
            ch = s[i]
            if ch in ' \t　':
                i += 1
                continue
            two = s[i:i + 2]
            # --- as ラベル（行頭の継続行と、閉じ括弧の直後。( … ) as 名前）
            if expect_elem or first or (self.toks[-1].type == 'RPAREN' and s[i - 1:i].isspace()):
                m = AS_LINE_START_RE.match(s, i)
                if m and (first or s[i - 1:i].isspace()):
                    emit('AS', m.group(1), i)
                    i = m.end()
                    expect_elem = False
                    continue
            # --- not（>> の直後のみ）
            if after_concl:
                after_concl = False
                m = re.match(r'not(\s+|$)', s[i:])
                if m:
                    emit('NOT', 'not', i)
                    i += m.end()
                    continue
                if ch == '!' and s[i:i + 2] != '!>':    # >> !結論 は >> not 結論 と同じ
                    emit('NOT', '!', i)
                    i += 1
                    continue
            # --- 2 文字演算子
            if two in STOP2:
                emit('OP', two, i)
                i += 2
                expect_elem = two in ('<=', '~>', '=>', '!>')
                after_concl = (two == '>>')
                continue
            # --- 括弧
            if ch == '(' and expect_elem:
                emit('LPAREN', '(', i)
                paren_depth += 1
                i += 1
                continue
            if ch == ')':
                if paren_depth > 0:
                    emit('RPAREN', ')', i)
                    paren_depth -= 1
                else:
                    self.err(lineno, col0 + i + 1, _t('対応する ( のない ) があります', 'unmatched )'))
                i += 1
                expect_elem = False
                continue
            # --- 1 文字演算子
            if ch in STOP1:
                emit('OP', ch, i)
                i += 1
                expect_elem = ch in ('&', '|', ':')
                continue
            # --- 成否の印 + / !
            if expect_elem and ch in '+!' and i + 1 < n and s[i + 1] in '#%?「"$(':
                emit('MARK', ch, i)
                i += 1
                continue
            # --- 「要件」（」の後の接尾テキスト「でない」等も拾う）と "要件"（英文のための別表記。入れ子はない）
            if expect_elem and ch in '「"':
                depth, j = 0, i
                if ch == '"':
                    j = s.find('"', i + 1)
                    j = n if j < 0 else j
                while ch == '「' and j < n:
                    if s[j] == '「':
                        depth += 1
                    elif s[j] == '」':
                        depth -= 1
                        if depth == 0:
                            break
                    j += 1
                if j >= n:
                    self.err(lineno, col0 + i + 1, _t('{c} が閉じられていません', '{c} is not closed', c=ch))
                    emit('QUOTE', s[i + 1:], i, extra='')
                    self.toks[-1].qchar = ch
                    return paren_depth
                inner = s[i + 1:j]
                nxt = s[j + 1:].lstrip()[:1]
                if nxt in ('「', '"'):
                    k, suffix = j + 1, ''      # 「A」「B」のように並んだ場合は接尾テキストとしない
                else:
                    k, suffix = self.read_text(s, j + 1, 0)
                emit('QUOTE', inner, i, extra=suffix)
                self.toks[-1].qchar = ch
                i = k
                expect_elem = s[k:].lstrip()[:1] in ('「', '"')   # 区切りなしで要件が続く場合もトークンを分ける
                continue
            # --- 記号 # % ?
            if expect_elem and ch in '#%?':
                emit('SIGIL', ch, i)
                i += 1
                expect_elem = False
                continue
            # --- $ラベル参照
            if ch == '$':
                m = re.match(LABEL_CHARS, s[i + 1:])
                if not m:
                    self.err(lineno, col0 + i + 1, _t('$ の後にラベル名がありません', 'no label name after $'))
                    i += 1
                    continue
                emit('REF', m.group(0), i)
                i += 1 + m.end()
                expect_elem = False
                continue
            # --- テキスト
            j, text = self.read_text(s, i, 0)
            if text:
                emit('TEXT', text, i)
            # as ラベル（テキストの後）
            m = AS_RE.match(s, j)
            if m:
                emit('AS', m.group(1), j)
                j = m.end()
            if j == i:   # 進まない場合の保険
                j = i + 1
            i = j
            expect_elem = False
        return paren_depth

    def read_text(self, s, i, _):
        """演算子・as の手前までをテキストとして読む。テキスト内の ( ) は対応を取って中身ごと読む。"""
        n = len(s)
        j = i
        depth = 0
        while j < n:
            two = s[j:j + 2]
            ch = s[j]
            if depth == 0:
                if two in STOP2 or ch in STOP1:
                    break
                if ch == ')':
                    break
                if ch.isspace() and AS_RE.match(s, j):
                    break
            if ch == '(':
                depth += 1
            elif ch == ')':
                depth -= 1
            j += 1
        return j, s[i:j].strip()


# ---------------------------------------------------------------------------
# 構文木
# ---------------------------------------------------------------------------
class Node:
    def __init__(self, kind, tok, line_indent, is_root):
        self.kind = kind            # document section claim req issue view（見方の宣言） plain ref fact group priority exclusive
        self.line = tok.line if tok else 0
        self.col = tok.col if tok else 0
        self.line_indent = line_indent
        self.is_root = is_root
        self.mark = None            # '+' / '!' / None
        self.head = None            # 主張名・要件名・問題提起・事実の文言
        self.quote = False          # 「」（または ""）で書かれた要件か
        self.qchar = '「'           # 「 か "
        self.suffix = None          # 」の後の接尾テキスト
        self.basis = None           # ^根拠
        self.facts = None           # <= 事実
        self.body = None            # : 言い換え・下位要件
        self.reason = None          # ~> 理由
        self.norm = None            # => 規範
        self.application = None     # issue の : （あてはめ）
        self.conclusion = None      # >> 結論 {'text','negated','line'}
        self.label = None           # as ラベル
        self.excepts = []           # !> $ラベル
        self.eval = None            # @評価（fact / group）
        self.op = None              # group: AND / OR
        self.items = []             # group / section / document の子
        self.members = None         # view（見方の宣言）に挙げた参照 [(ref のノード, 採るか)]
        self.take, self.drop = [], []   # view を展開した結果: 採る・採らない主張（claim のノード）
        self.seps = []

    SLOTS = ('facts', 'body', 'reason', 'norm', 'application')

    def to_json(self):
        d = {'kind': self.kind, 'line': self.line}
        for k in ('mark', 'head', 'suffix', 'basis', 'label', 'eval', 'op'):
            v = getattr(self, k)
            if v is not None:
                d[k] = v
        if self.quote:
            d['quote'] = True
            if self.qchar == '"':
                d['quote_char'] = '"'
        if self.conclusion:
            d['conclusion'] = self.conclusion
        if self.excepts:
            d['excepts'] = self.excepts
        for k in self.SLOTS:
            v = getattr(self, k)
            if v is not None:
                d[k] = v.to_json()
        if self.items:
            d['items'] = [x.to_json() for x in self.items]
        return d

    def children(self):
        for k in self.SLOTS:
            v = getattr(self, k)
            if v is not None:
                yield v
        for x in self.items:
            yield x

    def walk(self):
        yield self
        for c in self.children():
            yield from c.walk()


# どの種類の要素がどの後置演算子を受け付けるか
ACCEPT = {
    'claim': {'<=', ':', '>>', 'AS', '!>'},
    'req':   {':', '<=', '>>', 'AS', '!>'},
    'plain': {':', '<=', '>>', 'AS', '!>'},
    'ref':   {':', '<=', '>>', 'AS', '!>'},
    'issue': {'<=', '~>', '=>', ':', '>>', 'AS', '!>'},
    'fact':  {'@', 'AS'},
    'group': {'@'},
}
CONT_OPS = {'<=', ':', '~>', '=>', '>>', '@', '!>'}


class Parser:
    def __init__(self, toks, diags):
        self.toks = toks
        self.p = 0
        self.diags = diags
        self.cur_indent = 0

    # --- 補助
    def peek(self, k=0):
        q = self.p + k
        return self.toks[q] if q < len(self.toks) else self.toks[-1]

    def adv(self):
        t = self.toks[self.p]
        self.p += 1
        if t.type == 'NL':
            self.cur_indent = t.indent
        return t

    def is_op(self, t, *vals):
        return t.type == 'OP' and t.value in vals

    def optype(self, t):
        """後置演算子としての種類（OP の値、AS）"""
        if t.type == 'OP':
            return t.value
        if t.type == 'AS':
            return 'AS'
        return None

    def err(self, t, msg):
        self.diags.append(Diag('error', t.line, t.col, msg))

    def warn(self, t, msg):
        self.diags.append(Diag('warning', t.line, t.col, msg))

    # --- 文書全体
    def parse_document(self):
        doc = Node('document', None, 0, True)
        while self.peek().type != 'EOF':
            t = self.peek()
            if t.type == 'NL':
                lst = self.parse_list('elem', 'block', t.indent)
                doc.items.extend(lst.items if lst.kind == 'group' and lst.op == 'AND' and not lst.eval else [lst])
                if self.peek().type == 'NL' and self.peek().indent < t.indent:
                    continue
                if self.peek().type not in ('NL', 'EOF'):
                    bad = self.adv()
                    self.err(bad, _t('ここに {v} は置けません', '{v} is not allowed here', v=repr(bad.value)))
            else:
                bad = self.adv()
                self.err(bad, _t('ここに {v} は置けません', '{v} is not allowed here', v=repr(bad.value)))
        return doc

    # --- 要素の並び
    def parse_list(self, ctx, mode, block_indent=None):
        """mode='block': インデントで区切られた並び / mode='paren': ( ... ) の中"""
        start = self.peek()
        grp = Node('group', start, self.cur_indent, False)
        pending = None
        last_end_line = None
        while True:
            t = self.peek()
            if t.type == 'EOF':
                break
            if t.type == 'RPAREN':
                break
            if t.type == 'NL':
                if mode == 'block' and t.indent < block_indent:
                    break
                self.adv()
                last_end_line = None if last_end_line is None else -1   # 改行を見た印
                continue
            if self.is_op(t, '&', '|'):
                nxt = self.peek(1)
                if mode == 'block' and nxt.type == 'NL' and nxt.indent < block_indent:
                    break   # 行末の & が外側の並びに属する場合（カント例）
                if pending is not None:
                    self.err(t, _t('区切り {a} の後に続けて {b} があります', 'separator {a} is directly followed by {b}', a=pending, b=t.value))
                pending = t.value
                self.adv()
                continue
            if t.type == 'SECTION':
                item = self.parse_section()
            elif t.type == 'PRIORITY':
                self.adv()
                item = Node('priority', t, self.cur_indent, True)
                item.head = list(t.value)
            elif t.type == 'EXCLUSIVE':
                self.adv()
                item = Node('exclusive', t, self.cur_indent, True)
                item.head, item.suffix = list(t.value), t.extra
            elif self.optype(t) in CONT_OPS or t.type in ('AS', 'NOT'):
                hint = ''
                # 同じ行で <= の後に「…」が来ていれば、事実の文が「 で始まって要件と読まれた可能性が高い
                q = self.p - 1
                while q > 0 and self.toks[q].line == t.line and self.toks[q].type != 'NL':
                    if self.toks[q].type == 'QUOTE' and self.toks[q - 1].type == 'OP' and self.toks[q - 1].value == '<=':
                        qq, alt = ('"…"', '“…”') if self.toks[q].qchar == '"' else ('「…」', '『』')
                        hint = _t('（<= の後の {q} が、事実ではなく要件と読まれています。事実の文が発言などの引用で始まるなら、'
                                 '{a}に替えてください）',
                                 ' (the {q} after <= is read as a requirement, not a fact. If the fact begins with a quotation, '
                                 'use {a} instead)', q=qq, a=alt)
                        break
                    q -= 1
                if not hint and t.value == '@' and self.p > 0 and self.toks[self.p - 1].type == 'REF':
                    hint = _t('（$ラベル には直接 @評価 を付けられない。参照した主張を要件として並べるなら $ラベル だけを書く。'
                              '参照した主張から一つの判断で次の要件を導くなら、括弧で囲んで %要件 <= ($ラベル)@評価 と書く）',
                              ' ($label cannot take @evaluation directly. To use the referenced claim as a requirement, write $label alone. '
                              'To derive the next requirement from it by a judgment, wrap it in parentheses: %requirement <= ($label)@evaluation)')
                if not hint and t.value == '@' and self.p > 0 and (
                        self.toks[self.p - 1].type == 'QUOTE' or
                        (self.p > 1 and self.toks[self.p - 1].type == 'TEXT' and self.toks[self.p - 2].type == 'SIGIL'
                         and self.toks[self.p - 2].value in '?%')):
                    hint = _t('（論点・要件の名前には @評価 を付けられない。論点の答えとして足りるかの評価は、後ろの括弧に '
                              '? 論点: ( … )@評価 と書く。要件の並びの評価は 「要件」: ( … )@評価 と書く）',
                              ' (an issue or requirement name cannot take @evaluation. To evaluate whether the answer to an issue suffices, '
                              'put it after the parentheses: ? issue: ( … )@evaluation. To evaluate a list of requirements, write “requirement”: ( … )@evaluation)')
                self.err(t, _t('{v} を受け取れる要素が直前にありません{h}', 'no preceding element can take {v}{h}', v=t.value, h=hint))
                self.adv()
                continue
            else:
                item = self.parse_item(ctx)
                if item is None:
                    self.err(t, _t('要素を期待しましたが {v} がありました', 'expected an element but found {v}', v=repr(t.value)))
                    self.adv()
                    continue
            if grp.items:
                if pending is None:
                    if last_end_line is not None and last_end_line != -1:
                        self.err(t, _t('要素の間に & / | / 改行 のいずれかが必要です', 'elements must be separated by &, | or a newline'))
                    grp.seps.append('NL')
                else:
                    grp.seps.append(pending)
            elif pending is not None:
                self.warn(t, _t('並びの先頭に {p} があります', '{p} at the start of a list', p=pending))
            pending = None
            grp.items.append(item)
            last_end_line = self.toks[self.p - 1].line if self.p > 0 else None
        if pending is not None and mode == 'paren':
            self.warn(start, _t('並びの末尾に {p} があります', '{p} at the end of a list', p=pending))
        ops = set(grp.seps)
        if '&' in ops and '|' in ops:
            self.err(start, _t('同じ並びに & と | が混在しています（括弧でまとめてください）', '& and | are mixed in one list (group them with parentheses)'))
        if '|' in ops and 'NL' in ops:
            self.warn(start, _t('| と改行（AND の省略）が混在しています', '| and newlines (implicit AND) are mixed'))
        grp.op = 'OR' if '|' in ops else 'AND'
        return grp

    def parse_section(self):
        t = self.adv()
        sec = Node('section', t, self.cur_indent, True)
        sec.head = t.value
        base = self.cur_indent
        nxt = self.peek()
        if nxt.type == 'NL' and nxt.indent > base:
            lst = self.parse_list('elem', 'block', nxt.indent)
            sec.items = lst.items
            sec.seps = lst.seps
        return sec

    # --- 要素
    def parse_item(self, ctx):
        t = self.peek()
        is_root = t.first
        line_indent = self.cur_indent
        mark = None
        if t.type == 'MARK':
            mark = t.value
            self.adv()
            t = self.peek()
        node = None
        if t.type == 'SIGIL' and t.value == '#':
            self.adv()
            node = Node('claim', t, line_indent, is_root)
            node.head = self.take_text()
            self.take_basis(node)
        elif t.type == 'SIGIL' and t.value == '%':
            self.adv()
            node = Node('req', t, line_indent, is_root)
            node.head = self.take_text()
            if not node.head:
                self.err(t, _t('% の後に要件・定義の文言がありません', 'no requirement or definition text after %'))
            self.take_basis(node)
        elif t.type == 'QUOTE':
            self.adv()
            node = Node('req', t, line_indent, is_root)
            node.quote = True
            node.qchar = t.qchar
            node.head = t.value
            node.suffix = t.extra or None
            self.take_basis(node)
        elif t.type == 'SIGIL' and t.value == '?':
            self.adv()
            node = Node('issue', t, line_indent, is_root)
            node.head = self.take_text()
        elif t.type == 'REF':
            self.adv()
            node = Node('ref', t, line_indent, is_root)
            node.head = t.value
        elif t.type == 'LPAREN':
            self.adv()
            node = self.parse_list(ctx, 'paren')
            node.line, node.col, node.line_indent, node.is_root = t.line, t.col, line_indent, is_root
            if not node.items:
                self.warn(t, _t('中身のない ( ) です', 'empty ( )'))
            if self.peek().type == 'RPAREN':
                self.adv()
            else:
                self.err(t, _t('( が閉じられていません', '( is not closed'))
        elif t.type == 'TEXT':
            self.adv()
            node = Node('fact' if ctx == 'fact' else 'plain', t, line_indent, is_root)
            node.head = t.value
        else:
            if mark:
                self.err(t, _t('{m} の後に要素がありません', 'no element after {m}', m=mark))
            return None
        node.mark = mark
        if mark and node.kind in ('fact', 'group'):
            self.warn(t, _t('事実・括弧に成否の印 {m} が付いています', 'a success/failure mark {m} is attached to a fact or parenthesis', m=mark))
        self.parse_postfix(node)
        return node

    def take_text(self):
        if self.peek().type == 'TEXT':
            return self.adv().value
        return ''

    # 条文の引用の終わり（「563条3項」「415条1項但書」など）の後にひらがなで続く文言は、根拠ではなく要件の一部
    BASIS_SPLIT = re.compile(r'^(.*?(?:条|項|号|本文|但書|ただし書|前段|後段|柱書))([ぁ-ゖ].*)$')

    def take_basis(self, node):
        if self.is_op(self.peek(), '^'):
            t = self.adv()
            if self.peek().type == 'TEXT':
                node.basis = self.adv().value
                m = self.BASIS_SPLIT.match(node.basis)
                if m and node.kind == 'req':
                    node.basis = m.group(1)
                    node.suffix = (node.suffix or '') + m.group(2)
            else:
                self.err(t, _t('^ の後に根拠がありません', 'no basis after ^'))

    def accepts(self, node, op, nxt=None):
        if op not in ACCEPT.get(node.kind, set()):
            return False
        if op == '<=':
            if node.facts is not None:
                return False
            if node.kind == 'issue' and (node.reason or node.norm or node.application):
                return False
            return True
        if op == ':':
            if node.kind == 'issue':
                return node.application is None
            if node.body is not None:
                return False
            if node.kind in ('req', 'plain', 'ref') and node.facts is not None:
                return False   # 「要件」: %定義 <= 事実 の順。<= の後の : は外側へ
            return True
        if op == '~>':
            return node.reason is None and node.norm is None
        if op == '=>':
            return node.norm is None
        if op == '>>':
            return node.conclusion is None
        if op == '@':
            return node.eval is None
        if op == 'AS':
            return node.label is None
        if op == '!>':
            return True
        return False

    def parse_postfix(self, node):
        while True:
            t = self.peek()
            if t.type == 'NL':
                nt = self.peek(1)
                op = self.optype(nt)
                if op in CONT_OPS or op == 'AS':
                    if self.accepts_cont(node, op, t.indent):
                        self.adv()          # 継続行として NL を読み捨てる
                        node._cont = True
                        continue
                break
            op = self.optype(t)
            if op is None:
                break
            # 行内の >> と ": >>" は行の根の要素（またはその継続行）だけが受け取る
            if op == '>>' and not (node.is_root or getattr(node, '_cont', False)):
                break
            if op == ':' and self.is_op(self.peek(1), '>>'):
                if not (node.is_root or getattr(node, '_cont', False)) or node.conclusion is not None:
                    break
                self.adv()
                continue          # 次の周回で >> を処理
            if not self.accepts(node, op):
                break
            self.adv()
            if op == '<=':
                node.facts = self.parse_operand('fact', t)
            elif op == ':':
                v = self.parse_operand('elem', t)
                if node.kind == 'issue':
                    node.application = v
                else:
                    node.body = v
            elif op == '~>':
                node.reason = self.parse_operand('fact', t)
            elif op == '=>':
                node.norm = self.parse_operand('elem', t)
            elif op == '@':
                if self.peek().type == 'TEXT':
                    node.eval = self.adv().value
                else:
                    self.err(t, _t('@ の後に評価がありません', 'no evaluation after @'))
            elif op == '>>':
                neg = False
                if self.peek().type == 'NOT':
                    self.adv()
                    neg = True
                if self.peek().type == 'TEXT':
                    txt = self.adv().value
                else:
                    txt = ''
                    self.err(t, _t('>> の後に結論がありません', 'no conclusion after >>'))
                node.conclusion = {'text': txt, 'negated': neg, 'line': t.line}
            elif op == 'AS':
                node.label = t.value
            elif op == '!>':
                if self.peek().type == 'REF':
                    node.excepts.append(self.adv().value)
                    while self.is_op(self.peek(), '&') and self.peek(1).type == 'REF':
                        self.adv()
                        node.excepts.append(self.adv().value)
                else:
                    self.err(t, _t('!> の後には $ラベル が必要です', '!> must be followed by $label'))

    def accepts_cont(self, node, op, indent):
        if not self.accepts(node, op):
            return False
        if op == '>>':
            # 根の要素で、継続行のインデントが自分の行以上
            return node.is_root and indent >= node.line_indent
        return indent >= node.line_indent

    def parse_operand(self, ctx, optok):
        t = self.peek()
        if t.type == 'NL':
            if t.indent > self.cur_indent:
                self.adv()
                lst = self.parse_list(ctx, 'block', t.indent)
                return self.unwrap(lst)
            nt = self.peek(1)
            if nt.type in ('EOF', 'RPAREN') or self.optype(nt) in CONT_OPS:
                self.err(optok, _t('{v} の後に何もありません', 'nothing after {v}', v=optok.value))
                return None
            # 同じインデントの次行を 1 要素として受け取る（カント例の「? 天才とは =>」など）
            self.warn(optok, _t('{v} の後の内容が次の行に同じ深さで書かれています（字下げを推奨）', 'the operand of {v} is on the next line at the same depth (indent it)', v=optok.value))
            self.adv()
            return self.parse_item(ctx)
        if t.type in ('EOF', 'RPAREN') or (self.optype(t) in CONT_OPS and t.type == 'OP' and t.value != '('):
            self.err(optok, _t('{v} の後に何もありません', 'nothing after {v}', v=optok.value))
            return None
        if ctx == 'fact':
            return self.parse_fact_expr()
        item = self.parse_item(ctx)
        if item is None:
            self.err(t, _t('{a} の後に要素を期待しましたが {b} がありました', 'expected an element after {a} but found {b}', a=optok.value, b=repr(t.value)))
        return item

    def parse_fact_expr(self):
        first = self.parse_item('fact')
        if first is None:
            return None
        items, seps = [first], []
        while True:
            t = self.peek()
            if not self.is_op(t, '&', '|'):
                break
            nt = self.peek(1)
            # 行末の & や、後ろが要件（「 % + ! ?）の & は外側の並びの区切り
            if nt.type in ('NL', 'RPAREN', 'EOF', 'QUOTE', 'MARK') or (nt.type == 'SIGIL' and nt.value in '%?'):
                break
            self.adv()
            it = self.parse_item('fact')
            if it is None:
                self.err(t, _t('{v} の後に事実がありません', 'no fact after {v}', v=t.value))
                break
            seps.append(t.value)
            items.append(it)
        if len(items) == 1:
            return first
        g = Node('group', first and self.toks[self.p - 1], first.line_indent, False)
        g.line, g.col = first.line, first.col
        g.items, g.seps = items, seps
        if '&' in seps and '|' in seps:
            self.err(t, _t('同じ並びに & と | が混在しています', '& and | are mixed in one list'))
        g.op = 'OR' if '|' in seps else 'AND'
        return g

    @staticmethod
    def unwrap(lst):
        return lst.items[0] if len(lst.items) == 1 else lst


# ---------------------------------------------------------------------------
# 意味的な検査（ラベル、成否の印の整合性など）
# ---------------------------------------------------------------------------
def effective_mark(node):
    if node is None:
        return None
    if node.mark:
        return node.mark
    if node.kind == 'issue' and node.norm is not None:
        return effective_mark(node.norm)
    return None


NOT_REF_RE = re.compile(r'^not\s*\$(' + LABEL_CHARS + r')$')
TEXT_REF_RE = re.compile(r'\$(' + LABEL_CHARS + r')')


def view_members(n):
    """見方の : の中身が主張への参照（$X・not $X・!$X）だけなら [(ノード, 採るか)]。そうでなければ None。
    区切りが & でなくても（, や |）参照だけが並んでいれば、間違った書き方として [(ノード, None)] を含めて返す"""
    if n.kind == 'group':
        if n.eval and not getattr(n, '_top', False):
            return None
        out = []
        for x in n.items:
            m = view_members(x)
            if m is None:
                return None
            out += m
        if n.op == 'OR':
            out.append((n, None))
        return out or None
    if n.facts or n.body or n.conclusion or n.excepts or n.label or n.basis:
        return None
    if n.kind == 'ref':
        return [(n, n.mark != '!')]
    if n.kind == 'plain' and not n.mark:
        if NOT_REF_RE.match(n.head):
            return [(n, False)]
        parts = [p.strip() for p in re.split(r'[,、，]', n.head)]
        if len(parts) > 1 and all(NOT_REF_RE.match(p) or re.match(r'^!?\$' + LABEL_CHARS + '$', p) for p in parts):
            return [(n, None)]
    return None


def find_views(items, diags):
    """一番外側の「? 問い: ( $甲 & not $乙 )@評価 as 名前」を、見方の宣言（kind='view'）と読む（0.16.0）。
    見方は「どの主張を採り、どれを採らないか」の一覧で、理論には入らない。as がないものや、参照のほかのものを含むものは、今までどおりの論点"""
    for n in items:
        if n.kind == 'section':
            find_views(n.items, diags)
            continue
        if n.kind != 'issue' or n.application is None or n.reason or n.norm or n.facts or n.conclusion or n.excepts or n.mark:
            continue
        n.application._top = True
        ms = view_members(n.application)
        if ms is None:
            continue
        if n.label is None:
            if any(not take for _, take in ms):
                diags.append(Diag('warning', n.line, n.col, _t(
                    'この論点（?）には as 名前 がないので、見方の宣言ではなく、ふつうの論点と読みました（!$ラベル は「採らない」ではなく否定と読まれる）。'
                    '見方にするなら ? 問い: ( $甲 & not $乙 )@評価 as 名前 と書いてください',
                    'this issue (?) has no “as name”, so it is read as an ordinary issue, not as the declaration of a view (!$label is read as a negation, not as “not adopted”). '
                    'To declare a view, write ? question: ( $a & not $b )@evaluation as name')))
            continue
        n.kind = 'view'
        n.members = []
        for x, take in ms:
            if take is None:
                diags.append(Diag('error', x.line, x.col, _t(
                    '見方の中の区切りは & か改行です（| は、どちらを採るかが決まらない）' if x.kind == 'group' else '見方の中の区切りは & か改行です（, では一つの文言と読まれる）',
                    'separate the members of a view with & or newlines (| does not say which one is adopted)' if x.kind == 'group'
                    else 'separate the members of a view with & or newlines (a list with commas is read as one text)')))
                continue
            if x.kind == 'plain':        # not $X は、採らない主張への参照
                x.kind, x.head, x.mark = 'ref', NOT_REF_RE.match(x.head).group(1), '!'
            n.members.append((x, take))


def claim_of_labels(doc, labels):
    """ラベル -> そのラベルが指す主張のノード。主張のラベルと、主張の中の論点に付けた答えの名前（? 問い as 名前）"""
    out = {}

    def rec(n, owner):
        if n.kind == 'claim':
            owner = n
        if n.label and labels.get(n.label) is n and (n.kind == 'claim' or (n.kind == 'issue' and owner is not None)):
            out[n.label] = owner
        for c in n.children():
            rec(c, owner)
    rec(doc, None)
    return out


def expand_views(doc, labels, Dn, diags):
    """見方の参照を展開し、採る主張と採らない主張（take・drop）を決める。
    見方から見方への参照は、一覧を足し合わせる。直接書いた行は、参照先から来たものに勝つ。参照先どうしが食い違えばエラー"""
    views = [n for n in doc.walk() if n.kind == 'view']
    if not views:
        return
    claims = claim_of_labels(doc, labels)
    done, active = {}, []

    def name(c):
        return next((f'${k}' for k, v in claims.items() if v is c and labels[k] is c), f'#{c.head}')

    def expand(v):
        if id(v) in done:
            return done[id(v)]
        active.append(v)
        own, inherited = {}, {}
        for x, take in v.members:
            t = labels.get(x.head)
            if t is None:
                continue                 # 未定義は、参照の検査で知らせる
            if t.kind == 'view':
                if not take:
                    diags.append(Dn('error', x, _t('見方 ${h} に not は付けられません（何を採らないのかが決まらない）。採らない主張を一つずつ挙げてください',
                                                   'a view (${h}) cannot be negated (it does not say what is not adopted). List the claims not adopted one by one', h=x.head)))
                elif t in active:
                    diags.append(Dn('error', x, _t('見方の参照が循環しています: {p}', 'views refer to each other in a cycle: {p}',
                                                   p=' → '.join(f'${a.label}' for a in active[active.index(t):] + [t]))))
                else:
                    for c, (s, _via) in expand(t).items():
                        inherited.setdefault(c, []).append((s, x))
                continue
            c = claims.get(x.head)
            if c is None:
                diags.append(Dn('error', x, _t('見方に挙げられるのは、主張（#）、主張の中の論点（?）に付けた名前、ほかの見方だけです: ${h}',
                                               'a view can list only claims (#), names given to issues (?) inside claims, and other views: ${h}', h=x.head)))
                continue
            if take and not any(y.kind == 'issue' for y in c.walk()):
                diags.append(Dn('error', x, _t('${h} は、どの問い（?）にも答えていない主張なので、見方に挙げても外れる答えがなく、効きません。'
                                               '問いに答えている主張を挙げるか、採らない主張を not $ラベル で挙げてください',
                                               '${h} is a claim that answers no question (?), so listing it excludes nothing and has no effect. '
                                               'List a claim that answers a question, or list the claims not adopted with not $label', h=x.head)))
            if own.get(c, take) != take:
                diags.append(Dn('error', x, _t('同じ主張 {c} を、採る方と採らない方（not）の両方に挙げています', 'the claim {c} is listed both as adopted and as not adopted (not)', c=name(c))))
            own.setdefault(c, take)
        out = {}
        for c, ss in inherited.items():
            if c in own:
                continue
            if len({s for s, _x in ss}) > 1:
                diags.append(Dn('error', v, _t('参照した見方が、主張 {c} を採るかどうかで食い違っています（採る: {a}、採らない: {b}）。この見方に {c} か not {c} を直接書いて決めてください',
                                               'the referenced views disagree on the claim {c} (adopted: {a}; not adopted: {b}). Decide by writing {c} or not {c} directly in this view',
                                               c=name(c), a=', '.join(f'${x.head}' for s, x in ss if s), b=', '.join(f'${x.head}' for s, x in ss if not s))))
            out[c] = ss[0]
        out.update({c: (s, None) for c, s in own.items()})
        active.pop()
        done[id(v)] = out
        return out
    for v in views:
        e = expand(v)
        v.take = [c for c, (s, _x) in e.items() if s]
        v.drop = [c for c, (s, _x) in e.items() if not s]


def check_semantics(doc, diags):
    def Dn(level, n, msg):
        return Diag(level, n.line, n.col, msg, getattr(n, 'file', None))

    labels = {}
    for n in doc.walk():
        if n.label:
            if n.label in labels:
                diags.append(Dn('error', n, _t('ラベル {a} が重複しています（L{b}）', 'duplicate label {a} (L{b})', a=n.label, b=labels[n.label].line)))
            else:
                labels[n.label] = n
    expand_views(doc, labels, Dn, diags)
    in_view = {id(x) for v in doc.walk() if v.kind == 'view' for x in v.application.walk()}
    for n in doc.walk():
        if id(n) not in in_view:
            for e in ([n.head] if n.kind == 'ref' else []) + n.excepts + (list(n.head) if n.kind == 'priority' else []):
                if e in labels and labels[e].kind == 'view':
                    diags.append(Dn('error', n, _t('${e} は見方の名前なので、ここでは参照できません（見方は理論の外で「どの主張を採るか」を選ぶもので、成り立つ・成り立たないがない）。'
                                                   '採る主張を直接並べてください。見方は、ほかの見方からだけ参照できます',
                                                   '${e} is the name of a view and cannot be referenced here (a view chooses, from outside the theory, which claims to adopt; it does not itself hold or fail). '
                                                   'List the adopted claims directly. Only another view can refer to a view', e=e)))
            for tx in ([n.head] if n.kind in ('fact', 'plain', 'claim', 'req', 'issue') and n.head else []) + ([n.conclusion['text']] if n.conclusion else []):
                hit = [m for m in (x.rstrip(',、，.。') for x in TEXT_REF_RE.findall(tx)) if m in labels]
                if hit:
                    diags.append(Dn('warning', n, _t('文言「{h}」の中の ${e} は、参照ではなく文字として読まれました。参照は、& か改行で区切って $ラベル だけを書きます'
                                                     '（not $ラベル が「採らない」の意味になるのは、一番外側の見方の宣言 ? 問い: ( … ) as 名前 の中だけ）',
                                                     '${e} inside the text “{h}” is read as characters, not as a reference. Write $label alone, separated by & or a newline '
                                                     '(not $label means “not adopted” only inside the declaration of a view, ? question: ( … ) as name, at the top level)', h=tx, e=hit[0])))
        if n.kind == 'ref' and n.head not in labels:
            diags.append(Dn('error', n, _t('${h} は定義されていません', '${h} is not defined', h=n.head)))
        for e in n.excepts:
            if e not in labels:
                diags.append(Dn('error', n, _t('!> の対象 ${e} は定義されていません', 'the target ${e} of !> is not defined', e=e)))
            elif labels[e] is n:
                diags.append(Dn('error', n, _t('自分自身 ${e} を例外の対象にしています', '${e} is declared an exception to itself', e=e)))
        if n.kind == 'priority':
            for e in n.head:
                if e not in labels:
                    diags.append(Dn('error', n, _t('優先の対象 ${e} は定義されていません', 'the target ${e} of :: priority is not defined', e=e)))
        if n.kind == 'exclusive':
            for e in n.head:
                if e not in labels:
                    diags.append(Dn('error', n, _t('択一の対象 ${e} は定義されていません', 'the member ${e} of :: exclusive is not defined', e=e)))
                elif labels[e].kind != 'claim':
                    diags.append(Dn('error', n, _t('択一に並べられるのは主張（#）のラベルだけです: ${e}', 'only labels of claims (#) can be listed in :: exclusive: ${e}', e=e)))
            for e in sorted({x for x in n.head if n.head.count(x) > 1}):
                diags.append(Dn('error', n, _t('択一に ${e} が二度書かれています', '${e} is listed twice in :: exclusive', e=e)))
        if n.kind == 'issue' and n.norm is None and n.conclusion is None and n.application is None and n.reason is None:
            diags.append(Dn('warning', n, _t('論点（?）に規範（=>）も結論（>>）もありません', 'an issue (?) has neither a norm (=>) nor a conclusion (>>)')))
        if n.kind == 'issue' and n.reason is not None:
            stack = [n.reason]
            while stack:          # 参照（$ラベル）の先や要件の中までは見ない。理由の文と、その括弧に付いた @ だけ
                x = stack.pop()
                if x.kind in ('fact', 'group'):
                    if x.eval:
                        diags.append(Dn('warning', x, _t('~> の理由に付けた「@{e}」は読まれません（理由は評価を通さずに受け入れられる）。'
                                                        '理由が規範を支えるかを争うなら、別の主張にして ~> ($ラベル) でつないでください',
                                                        '“@{e}” on a reason after ~> has no effect (reasons are accepted without evaluation). '
                                                        'To contest whether the reason supports the norm, write a separate claim and refer to it with ~> ($label)', e=x.eval)))
                    stack += x.items
        if n.facts is not None:
            for x in (n.facts.items if n.facts.kind == 'group' else [n.facts]):
                if x.kind == 'req' and x.quote:
                    alt = '“…”' if x.qchar == '"' else '『』'
                    diags.append(Dn('warning', x, _t('<= の後の {q} が、事実ではなく要件と読まれました。'
                                                    '事実の文が発言などの引用で始まるなら{a}に替え、要件なら : でつないでください',
                                                    '{q} after <= is read as a requirement, not a fact. If the fact begins with a '
                                                    'quotation, use {a}; if it is a requirement, attach it with :', q=qtext(x), a=alt)))
        if n.kind == 'fact' and n.label and re.fullmatch(r'[a-z]+', n.label):
            # 英文の行末の「… as drivers」は、ラベル付けとして読まれ、事実の文が切れる
            diags.append(Dn('warning', n, _t('事実「{h}」の後の「as {l}」がラベル付けとして読まれました。'
                                            '英文の中の as なら、文を言い換えて行末に「as 単語」が来ないようにしてください',
                                            '“as {l}” after the fact “{h}” is read as a label. If “as” belongs to the sentence, '
                                            'rephrase so that the line does not end with “as <word>”', h=n.head, l=n.label)))
        if n.kind in ('fact', 'plain', 'claim', 'req', 'issue', 'view') and n.head:
            if re.search(r'\b(AND|OR|NOT)\b', n.head):
                diags.append(Dn('warning', n, _t('AND/OR/NOT が文言中にあります。Matcha の論理演算子は & と | です', 'AND/OR/NOT appears in the text. The logical operators of Matcha are & and |')))
        # 成否の印の伝播
        m = effective_mark(n)
        if m and n.kind in ('claim', 'req', 'plain', 'ref'):
            sub = n.body if n.body is not None else None
            if sub is not None:
                kids = sub.items if sub.kind == 'group' else [sub]
                op = sub.op if sub.kind == 'group' else 'AND'
                km = [effective_mark(k) for k in kids if k.kind not in ('fact',)]
                km = [x for x in km if x]
                if not km:
                    continue
                if op == 'AND':
                    if m == '+' and '!' in km:
                        diags.append(Dn('warning', n, _t('成立（+）とされていますが、AND の下位要件に不成立（!）があります', 'marked as holding (+), but an AND sub-requirement is marked as failing (!)')))
                    if m == '!' and '!' not in km and len(km) == len(kids):
                        diags.append(Dn('warning', n, _t('不成立（!）とされていますが、AND の下位要件はすべて成立（+）です', 'marked as failing (!), but all AND sub-requirements are marked as holding (+)')))
                else:
                    if m == '+' and all(x == '!' for x in km) and len(km) == len(kids):
                        diags.append(Dn('warning', n, _t('成立（+）とされていますが、OR の選択肢がすべて不成立（!）です', 'marked as holding (+), but all OR alternatives are marked as failing (!)')))
                    if m == '!' and '+' in km:
                        diags.append(Dn('warning', n, _t('不成立（!）とされていますが、OR の選択肢に成立（+）があります', 'marked as failing (!), but an OR alternative is marked as holding (+)')))
    excepts = [(n.label, e) for n in doc.walk() for e in n.excepts if n.label]
    # 相互例外の検出（MEXT では優先の循環になり、両方が働く事実のもとで preferred Extension がなくなる）
    pairs = set(excepts)
    for a, b in pairs:
        if (b, a) in pairs and a < b:
            n = labels[a]
            diags.append(Dn('warning', n, _t('${a} と ${b} は互いに例外です。MEXT では優先が循環し（{a} > {b} かつ {b} > {a}）、両方の要件がそろう事実のもとでは preferred Extension が一つもなくなります。'
                                             '原文がどちらが勝つかを言っていないなら、どちらの !> も書かずに衝突として残し（mext conflicts の (a)）、優先は別の書き起こし（alt）で書き分けてください',
                                             '${a} and ${b} are exceptions to each other. In MEXT the priority becomes cyclic ({a} > {b} and {b} > {a}), and under facts that satisfy both, there is no preferred Extension at all. '
                                             'If the source does not say which side wins, write neither !> and leave it as a conflict (mext conflicts, (a)); write the priorities in alternative transcriptions (alt)', a=a, b=b)))
    return labels


# ---------------------------------------------------------------------------
# 表示
# ---------------------------------------------------------------------------
def qtext(n):
    if n.qchar == '"':
        return f'"{n.head}"' + (f' {n.suffix}' if n.suffix else '')   # 英文では接尾の語を空白で区切る
    return f'「{n.head}」{n.suffix or ""}'


def fmt_head(n):
    m = n.mark or ''
    if n.kind == 'claim':
        s = f'{m}#{n.head}'
    elif n.kind == 'req':
        s = m + (qtext(n) if n.quote else f'%{n.head}')
    elif n.kind == 'issue':
        s = f'{m}? {n.head}'
    elif n.kind == 'view':
        s = _t('[見方] ? {h}', '[view] ? {h}', h=n.head)
    elif n.kind == 'ref':
        s = f'{m}${n.head}'
    elif n.kind == 'fact':
        s = _t('[事実] {h}', '[fact] {h}', h=n.head)
    elif n.kind == 'plain':
        s = f'{m}{n.head}'
    elif n.kind == 'section':
        s = f':: {n.head}'
    elif n.kind == 'priority':
        s = _t(':: 優先 ${a} > ${b}', ':: priority ${a} > ${b}', a=n.head[0], b=n.head[1])
    elif n.kind == 'exclusive':
        s = _t(':: 択一 ', ':: exclusive ') + ' | '.join(f'${x}' for x in n.head)
    elif n.kind == 'group':
        s = f'{m}({n.op})'
    else:
        s = n.kind
    if n.basis:
        s += f' ^{n.basis}'
    if n.eval:
        s += f' @{n.eval}'
    if n.label:
        s += f'  as {n.label}'
    return s


def render_tree(n, depth=0, prefix='', out=None):
    if out is None:
        out = []
    pad = '  ' * depth
    if n.kind == 'document':
        for c in n.items:
            render_tree(c, 0, '', out)
        return out
    out.append(f'L{n.line:<4}{pad}{prefix}{fmt_head(n)}')
    slots = [('facts', '<= '), ('body', ': '), ('reason', '~> '), ('norm', '=> '), ('application', ': ')]
    for k, p in slots:
        v = getattr(n, k)
        if v is not None:
            render_tree(v, depth + 1, p, out)
    if n.kind in ('group', 'section'):
        for c in n.items:
            render_tree(c, depth + 1, '', out)
    if n.conclusion:
        c = n.conclusion
        out.append(f'L{c["line"]:<4}{pad}  >> {"not " if c["negated"] else ""}{c["text"]}')
    for e in n.excepts:
        out.append(f'L{n.line:<4}{pad}  !> ${e}')
    return out


def parse_text(text, file=None):
    """字句解析と構文解析だけを行う（意味の検査はしない）。file を指定すると各ノードと診断に記録する"""
    diags = []
    toks = Lexer(text, diags).run()
    doc = Parser(toks, diags).parse_document()
    for d in diags:
        d.file = file
    find_views(doc.items, diags)
    if file:
        for n in doc.walk():
            n.file = file
    return doc, diags


def check_text(text):
    doc, diags = parse_text(text)
    labels = check_semantics(doc, diags)
    diags.sort(key=lambda d: (d.line, d.col))
    return doc, diags, labels


def check_files(named_texts):
    """複数のファイルを、ラベルの名前空間を共有して検査する。named_texts: [(ファイル名, テキスト), ...]
    戻り値: (各ファイルの構文木のリスト, 診断, ラベル)"""
    docs, diags = [], []
    for name, text in named_texts:
        doc, ds = parse_text(text, name)
        docs.append(doc)
        diags += ds
    combined = Node('document', None, 0, True)
    for d in docs:
        combined.items.extend(d.items)
    labels = check_semantics(combined, diags)
    diags.sort(key=lambda d: (d.file or '', d.line, d.col))
    return docs, diags, labels


def main(argv=None):
    ap = argparse.ArgumentParser(description='Matcha / Matcha-D 構文チェッカ (syntax checker)')
    ap.add_argument('files', nargs='+')
    ap.add_argument('--lang', choices=['ja', 'en'], help='出力の言語（既定は環境変数 MEXT_LANG、なければ ja） / output language')
    ap.add_argument('--tree', action='store_true', help='構文木を表示 / print the syntax tree')
    ap.add_argument('--json', action='store_true', help='構文木を JSON で出力 / print the syntax tree as JSON')
    ap.add_argument('--quiet', action='store_true', help='エラーと警告の件数だけを表示 / print only the numbers of errors and warnings')
    ap.add_argument('--shared-labels', action='store_true',
                    help='複数のファイルを一つの理論として、ラベルの名前空間を共有して検査する / check several files as one theory sharing labels')
    args = ap.parse_args(argv)
    if args.lang:
        set_lang(args.lang)
    status = 0
    results = []
    if args.shared_labels:
        named = [(f, open(f, encoding='utf-8').read()) for f in args.files]
        docs, diags, labels = check_files(named)
        nerr = sum(d.level == 'error' for d in diags)
        nwarn = sum(d.level == 'warning' for d in diags)
        if args.json:
            print(json.dumps({'files': args.files, 'ok': nerr == 0, 'diagnostics': [d.to_json() for d in diags],
                              'labels': sorted(labels), 'ast': [d.to_json() for d in docs]}, ensure_ascii=False, indent=1))
            return 1 if nerr else 0
        print(_t('== {n} ファイル（ラベル共有）: エラー {e} 件, 警告 {w} 件', '== {n} files (shared labels): {e} errors, {w} warnings', n=len(args.files), e=nerr, w=nwarn))
        if not args.quiet:
            for d in diags:
                print('  ' + str(d))
        if args.tree:
            for f, doc in zip(args.files, docs):
                print(f'  -- {f}')
                print('\n'.join('  ' + x for x in render_tree(doc)))
        return 1 if nerr else 0
    for path in args.files:
        with open(path, encoding='utf-8') as f:
            text = f.read()
        doc, diags, labels = check_text(text)
        nerr = sum(d.level == 'error' for d in diags)
        nwarn = sum(d.level == 'warning' for d in diags)
        if nerr:
            status = 1
        if args.json:
            results.append({'file': path, 'ok': nerr == 0, 'diagnostics': [d.to_json() for d in diags],
                            'labels': sorted(labels), 'ast': doc.to_json()})
            continue
        print(_t('== {p}: エラー {e} 件, 警告 {w} 件', '== {p}: {e} errors, {w} warnings', p=path, e=nerr, w=nwarn))
        if not args.quiet:
            for d in diags:
                print('  ' + str(d))
        if args.tree:
            print('\n'.join('  ' + x for x in render_tree(doc)))
    if args.json:
        print(json.dumps(results if len(results) > 1 else results[0], ensure_ascii=False, indent=1))
    return status


if __name__ == '__main__':
    sys.exit(main())
