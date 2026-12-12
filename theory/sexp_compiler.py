"""Mot trinh bien dich MAU bang Python de thu nghiem ly thuyet loi.

No KHONG phai backend cua Vyn, va khong sinh ma may that: no doc mot ngon ngu
nho (cu phap kieu Vyn), roi ha xuong C++ theo bon chien luoc khac nhau, de do
cung mot chuong trinh voi bon mo hinh loi:

  direct    khong co kenh loi — san cua "khong lam gi"
  eh        `try` = exception that (C++ throw/catch) — mo hinh "Vyn co EH"
  expected  `try` = kiem tra tag + return som (thuan expected)
  shim      nhu expected, nhung ham la C++ tra `std::expected<T,E>`, va mot
            shim `extern "C"` CHUYEN sang `Sex` cua Vyn — mo hinh bien gioi

Sau do no sinh luon harness do chu ky (rdtsc, min 21 lan, tru vong rong) va in
bang: chu ky/luoi tren duong THANH CONG va duong LOI, tu do tinh diem hoa von
theo ti le loi p.

Chay:  python theory/sexp_compiler.py [--keep]
Ket qua cuoi: "sexp: N/N dat" (verify.py doc dong nay).
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IS_WIN = sys.platform.startswith("win")

# ============================================================ 1. LEXER

KEYWORDS = {"fn", "int", "auto", "try", "if", "fail", "return", "void"}
SYMBOLS = set("(){},;<>+-=")


@dataclass
class Tok:
    kind: str          # 'id' | 'int' | 'kw' | 'sym' | 'eof'
    text: str
    line: int


def lex(src: str) -> list[Tok]:
    toks: list[Tok] = []
    i, line = 0, 1
    while i < len(src):
        c = src[i]
        if c in " \t\r":
            i += 1
        elif c == "\n":
            line += 1
            i += 1
        elif src.startswith("//", i):
            while i < len(src) and src[i] != "\n":
                i += 1
        elif c.isdigit():
            j = i
            while j < len(src) and src[j].isdigit():
                j += 1
            toks.append(Tok("int", src[i:j], line))
            i = j
        elif c.isalpha() or c == "_":
            j = i
            while j < len(src) and (src[j].isalnum() or src[j] == "_"):
                j += 1
            word = src[i:j]
            toks.append(Tok("kw" if word in KEYWORDS else "id", word, line))
            i = j
        elif src.startswith("->", i):
            toks.append(Tok("sym", "->", line))
            i += 2
        elif c in SYMBOLS:
            toks.append(Tok("sym", c, line))
            i += 1
        else:
            raise SyntaxError("line %d: ky tu la %r" % (line, c))
    toks.append(Tok("eof", "", line))
    return toks


# ============================================================ 2. AST + PARSER

@dataclass
class Int:
    value: int


@dataclass
class Var:
    name: str


@dataclass
class Call:
    name: str
    arg: "Expr"


@dataclass
class Add:
    left: "Expr"
    right: "Expr"


@dataclass
class Neg:
    operand: "Expr"


Expr = Int | Var | Call | Add | Neg


@dataclass
class IfFail:
    var: str
    limit: int
    code: int


@dataclass
class Let:
    name: str
    call: Expr
    is_try: bool


@dataclass
class Return:
    expr: Expr


@dataclass
class Fn:
    name: str
    param: str
    body: list


class Parser:
    def __init__(self, toks: list[Tok]):
        self.t = toks
        self.i = 0
        self.fns: dict[str, Fn] = {}

    def peek(self, k: int = 0) -> Tok:
        return self.t[min(self.i + k, len(self.t) - 1)]

    def take(self, text: str | None = None) -> Tok:
        tok = self.t[self.i]
        if text is not None and tok.text != text:
            raise SyntaxError("line %d: doi %r, thay %r" % (tok.line, text, tok.text))
        self.i += 1
        return tok

    def program(self) -> dict[str, Fn]:
        while self.peek().kind != "eof":
            fn = self.fn()
            if fn.name in self.fns:
                raise SyntaxError("trung ham %s" % fn.name)
            self.fns[fn.name] = fn
        return self.fns

    def fn(self) -> Fn:
        self.take("fn")
        name = self.take().text
        self.take("(")
        self.take("int")
        param = self.take().text
        self.take(")")
        self.take("->")
        self.take("int")
        self.take("{")
        body = []
        while self.peek().text != "}":
            body.append(self.stmt())
        self.take("}")
        return Fn(name, param, body)

    def stmt(self):
        tok = self.peek()
        if tok.text == "if":
            self.take("if")
            self.take("(")
            var = self.take().text
            self.take("<")
            limit = int(self.take().text)
            self.take(")")
            self.take("{")
            self.take("fail")
            code = int(self.take().text)
            self.take(";")
            self.take("}")
            return IfFail(var, limit, code)
        if tok.text == "auto":
            self.take("auto")
            name = self.take().text
            self.take("=")
            is_try = self.peek().text == "try"
            if is_try:
                self.take("try")
            call = self.expr()
            self.take(";")
            return Let(name, call, is_try)
        if tok.text == "return":
            self.take("return")
            e = self.expr()
            self.take(";")
            return Return(e)
        raise SyntaxError("line %d: khong hieu %r" % (tok.line, tok.text))

    def expr(self) -> Expr:
        node = self.term()
        while self.peek().text == "+":
            self.take("+")
            node = Add(node, self.term())
        return node

    def term(self) -> Expr:
        tok = self.peek()
        if tok.text == "-":
            self.take("-")
            return Neg(self.term())
        if tok.kind == "int":
            self.take()
            return Int(int(tok.text))
        if tok.kind == "id":
            self.take()
            if self.peek().text == "(":
                self.take("(")
                arg = self.expr()
                self.take(")")
                return Call(tok.text, arg)
            return Var(tok.text)
        raise SyntaxError("line %d: term la %r" % (tok.line, tok.text))


# ============================================================ 3. CODEGEN

@dataclass
class Backend:
    name: str
    ret: str                 # kieu tra ve cua ham "Vyn"
    root_returns_int: bool
    root_catch: bool = True  # dat try/catch trong `run` (moi loi goi) hay ngoai vong

    # -- cau truc
    def ret_ok(self, expr: str) -> str:
        if self.ret == "int":
            return "return %s;" % expr
        return "return Sex{%s, 0};" % expr

    def ret_err(self, code: str) -> str:
        if self.name == "direct":
            return "return -1;"
        if self.name == "eh":
            return "throw Err{%s};" % code
        return "return Sex{0, %s};" % code

    def call_expr(self, name: str, arg: str) -> str:
        if self.name == "shim" and name == "leaf":
            return "shim_leaf(%s)" % arg       # qua bien gioi
        return "%s(%s)" % (name, arg)


BACKENDS = {
    "direct":   Backend("direct", "int", True),
    "eh":       Backend("eh", "int", True, root_catch=True),
    "eh_outer": Backend("eh_outer", "int", True, root_catch=False),
    "expected": Backend("expected", "Sex", False),
    "shim":     Backend("shim", "Sex", False),
}


def emit_expr(e: Expr) -> str:
    if isinstance(e, Int):
        return str(e.value)
    if isinstance(e, Var):
        return e.name
    if isinstance(e, Neg):
        return "(-%s)" % emit_expr(e.operand)
    if isinstance(e, Add):
        return "(%s + %s)" % (emit_expr(e.left), emit_expr(e.right))
    if isinstance(e, Call):
        return "%s(%s)" % (e.name, emit_expr(e.arg))
    raise TypeError(e)


def emit_fn(fn: Fn, be: Backend) -> str:
    """Ha mot ham. `run` la root: no tra int, va o backend `eh` no bat exception
    — do la cho duy nhat co landing pad, giong mot diem `catch` that."""
    is_root = fn.name == "run"
    sex_ret = be.ret == "Sex" and not is_root
    rt = "int" if (be.ret == "int" or is_root) else "Sex"
    lines = ["NOINLINE %s %s(int %s) {" % (rt, fn.name, fn.param)]
    body = []
    tmp = 0
    for st in fn.body:
        if isinstance(st, IfFail):
            if be.name == "direct":
                body.append("  if (%s < %d) return -1;" % (st.var, st.limit))
            elif be.name.startswith("eh"):
                body.append("  if (%s < %d) { throw Err{%d}; }" % (st.var, st.limit, st.code))
            elif sex_ret:
                body.append("  if (%s < %d) { return Sex{0, %d}; }" % (st.var, st.limit, st.code))
            else:
                body.append("  if (%s < %d) return %d;" % (st.var, st.limit, st.code))
        elif isinstance(st, Let):
            call = be.call_expr(st.call.name, emit_expr(st.call.arg))
            if be.ret == "int":
                body.append("  int %s = %s;" % (st.name, call))
            else:
                t = "r%d" % tmp
                tmp += 1
                body.append("  Sex %s = %s;" % (t, call))
                if sex_ret:
                    body.append("  if (%s.err) return Sex{0, %s.err};" % (t, t))
                else:
                    body.append("  if (%s.err) return %s.err;" % (t, t))
                body.append("  int %s = %s.value;" % (st.name, t))
        elif isinstance(st, Return):
            if sex_ret:
                body.append("  return Sex{%s, 0};" % emit_expr(st.expr))
            else:
                body.append("  return %s;" % emit_expr(st.expr))
    if is_root and be.name.startswith("eh") and be.root_catch:
        lines.append("  try {")
        lines.extend("  " + l for l in body)
        lines.append("  } catch (const Err& e) { return e.code; }")
    else:
        lines.extend(body)
    lines.append("}")
    return "\n".join(lines)


def emit_backend(fns: dict[str, Fn], be: Backend) -> str:
    out = ["namespace %s {" % be.name]
    if be.name.startswith("eh"):
        out.append("struct Err { int code; };")
    if be.ret == "Sex":
        out.append("struct Sex { int value; int err; };")
    if be.name == "shim":
        out.append("""
NOINLINE std::expected<int, int> cxx_leaf(int x) {
    if (x < 0) return std::unexpected(7);
    return x;
}
extern "C" NOINLINE Sex shim_leaf(int x) {
    auto r = cxx_leaf(x);
    if (r) return Sex{*r, 0};
    return Sex{0, r.error()};
}""")
    # thu tu: leaf, mid, top, run — dung thu tu khai bao
    for fn in fns.values():
        out.append(emit_fn(fn, be))
    out.append("}")
    return "\n".join(out)


HARNESS = r"""
#include <cstdio>
#include <algorithm>
#include <chrono>
#include <expected>

#define NOINLINE __attribute__((noinline))

volatile long long sink = 0;

@@BODIES@@

using Clock = std::chrono::steady_clock;

template <class F>
static double measure(F f, int x) {
    const int N = 500000;
    volatile int vx = x;
    for (int i = 0; i < 20000; ++i) sink += f(vx);
    double best = 1e30;
    for (int r = 0; r < 7; ++r) {
        auto t0 = Clock::now();
        for (int i = 0; i < N; ++i) sink += f(vx);
        auto t1 = Clock::now();
        best = std::min(best, std::chrono::duration<double, std::nano>(t1 - t0).count() / N);
    }
    return best;
}

static double empty_loop(int x) {
    const int N = 500000;
    volatile int vx = x;
    double best = 1e30;
    for (int r = 0; r < 7; ++r) {
        auto t0 = Clock::now();
        for (int i = 0; i < N; ++i) sink += vx;
        auto t1 = Clock::now();
        best = std::min(best, std::chrono::duration<double, std::nano>(t1 - t0).count() / N);
    }
    return best;
}

int main() {
    const double base = empty_loop(3);
    struct Row { const char* name; double happy; double err; };
    Row rows[] = {
        {"direct",   measure([](int x){ return (long long)direct::run(x); }, 3), -1.0},
        {"eh_outer", measure([](int x){ return (long long)eh_outer::run(x); }, 3), -1.0},
        {"eh",       measure([](int x){ return (long long)eh::run(x); }, 3),
                     measure([](int x){ return (long long)eh::run(x); }, -3)},
        {"expected", measure([](int x){ return (long long)expected::run(x); }, 3),
                     measure([](int x){ return (long long)expected::run(x); }, -3)},
        {"shim",     measure([](int x){ return (long long)shim::run(x); }, 3),
                     measure([](int x){ return (long long)shim::run(x); }, -3)},
    };
    for (auto& r : rows) {
        double h = r.happy - base;
        double e = r.err < 0 ? -1.0 : r.err - base;
        std::printf("RESULT %s %.4f %.4f\n", r.name, h, e);
    }
    return 0;
}
"""


# ============================================================ 4. DRIVER

def compiler() -> str:
    for cand in (os.environ.get("IRIS_CLANG"), shutil.which("clang++"),
                 r"D:\Cpp\Clang\bin\clang++.exe"):
        if cand and Path(cand).exists():
            return str(cand)
    raise SystemExit("khong tim thay clang++")


def build(src: str, fns: dict[str, Fn], workdir: Path) -> Path:
    bodies = "\n\n".join(emit_backend(fns, be) for be in BACKENDS.values())
    cpp = HARNESS.replace("@@BODIES@@", bodies)
    path = workdir / "sexp.cpp"
    path.write_text(cpp, encoding="utf-8")
    exe = workdir / ("sexp" + (".exe" if IS_WIN else ""))
    cmd = [compiler(), "-std=c++23", "-O2", str(path), "-o", str(exe)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise SystemExit("bien dich that bai:\n%s" % r.stderr[-3000:])
    return exe


def run(exe: Path) -> dict[str, tuple[float, float]]:
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise SystemExit("chay that bai (%d):\n%s" % (r.returncode, r.stderr[-1000:]))
    out = {}
    for line in r.stdout.splitlines():
        m = re.match(r"RESULT (\w+) (-?[\d.]+) (-?[\d.]+)", line)
        if m:
            e = float(m.group(3))
            out[m.group(1)] = (float(m.group(2)), float("nan") if e < 0 else e)
    return out


def make_source(depth: int) -> str:
    """Chuoi `run -> ... -> leaf` co dung `depth` canh. Cung mot than ham,
    chi doi do sau — de xem thuê lan truyen co tuyen tinh theo tang khong."""
    out = ["fn leaf(int x) -> int {",
           "    if (x < 0) { fail 7; }",
           "    return x;",
           "}"]
    prev = "leaf"
    for i in range(1, depth):
        out += ["fn m%d(int x) -> int {" % i,
                "    auto v = try %s(x);" % prev,
                "    return v + 1;",
                "}"]
        prev = "m%d" % i
    out += ["fn run(int x) -> int {",
            "    auto v = try %s(x);" % prev,
            "    return v;",
            "}"]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--depth", type=int, default=3)
    args = ap.parse_args()

    print("Sexp compiler — mo hinh loi (khong phai backend Vyn)")
    print("  clang++: %s" % compiler())
    source = make_source(args.depth)
    fns = Parser(lex(source)).program()
    print("  parse: %d ham, do sau %d — %s" % (len(fns), args.depth, ", ".join(fns)))

    workdir = Path(tempfile.mkdtemp(prefix="sexp_"))
    exe = build(source, fns, workdir)
    print("  sinh C++: %s" % (workdir / "sexp.cpp"))
    rows = run(exe)

    print()
    print("  %-9s %13s %13s %8s" % ("mo hinh", "thanh cong", "loi", "ti le"))
    for name in ("direct", "eh_outer", "eh", "expected", "shim"):
        h, e = rows[name]
        es = "n/a" if e != e else "%.3f ns" % e
        print("  %-9s %9.3f ns %13s %7.2fx" % (name, h, es, h / rows["direct"][0]))

    a, _ = rows["eh"]
    b = rows["eh"][1]
    c, d = rows["shim"]
    checks = []

    def check(name: str, ok: bool, note: str) -> None:
        checks.append((name, ok))
        print("  %-6s %s  %s" % (name, "DAT" if ok else "HONG", note))

    direct = rows["direct"][0]
    a_out = rows["eh_outer"][0]
    check("S1", 1.0 < direct < 2.0 + 3.0 * args.depth, "direct = %.2f ns/luoi (san hop ly)" % direct)
    check("S2", c > direct, "shim thanh cong (%.2f ns) > direct (%.2f ns)" % (c, direct))
    check("S3", a_out <= direct * 1.30,
          "eh_outer (%.2f ns) <= direct x1.30: catch NGOAI vong thi gan nhu khong ton" % a_out)
    check("S3b", a - a_out >= 0.0,
          "eh (%.2f ns) - eh_outer (%.2f ns) = %.2f ns: try/catch trong moi loi goi thi ton"
          % (a, a_out, a - a_out))
    check("S4", b > d * 20, "eh loi (%.0f ns) >> shim loi (%.2f ns)" % (b, d))

    # diem hoa von: chi phi try(p) = (1-p)a + p b ; shim(p) = (1-p)c + p d
    # => p* = (c-a) / ((c-a) + (b-d))
    denom = (c - a_out) + (b - d)
    p_star = (c - a_out) / denom if denom > 0 else float("nan")
    check("S5", 0.0 < p_star < 0.5,
          "hoa von o ti le loi p* = %.3f%% (duoi do shim re hon)" % (p_star * 100))

    print()
    print("sexp: %d/%d dat" % (sum(1 for _, ok in checks if ok), len(checks)))
    if not args.keep:
        shutil.rmtree(workdir, ignore_errors=True)
    else:
        print("giu lai: %s" % workdir)
    return 0 if all(ok for _, ok in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
