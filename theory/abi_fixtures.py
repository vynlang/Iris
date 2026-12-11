#!/usr/bin/env python3
"""Baseline do cho G2/G4: sinh fixture Vyn, chay vyn --llvm, so symbol + chu ky
IR voi bang vang cua clang (theory/abi_sweep.py).

Khong can sua gi trong kho vyn: chi doc output cua stage0.
HOM NAY DU KIEN DO (G1+G2+G4 chua dong). Script thoat 1 khi con dong do,
nen no dung duoc lam cong nghiem thu.

Chay: python theory/abi_fixtures.py
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from abi_sweep import golden  # noqa: E402

VYN = os.environ.get("IRIS_VYN") or r"D:\project\Ivy\ivyc\selfhost\bootstrap\vyn-stage0.exe"
BT = chr(96)

# C++ -> Vyn, theo TYPE-MAP.md. Bo cac hinh dang mang (Vyn chua co field mang).
CTYPE = {
    "char": "int8",
    "short": "int16",
    "int": "int32",
    "long long": "int64",
    "float": "float32",
    "double": "float64",
}

DEF = re.compile(r'^define\s+(.*?)\s+@"\?([A-Za-z0-9_]+)@@YA?([^"]*)@Z"\((.*)\).*$')


def vyn_type(c: str) -> str:
    return CTYPE[c]


def vyn_body(body: str) -> str:
    """'int a; char b, c;' -> 'int32 a; int8 b; int8 c;'"""
    out = []
    for decl in [d.strip() for d in body.split(";") if d.strip()]:
        for cty in ("long long", "char", "short", "int", "float", "double"):
            if decl.startswith(cty + " "):
                rest = decl[len(cty) + 1:]
                ty = vyn_type(cty)
                break
        else:
            raise SystemExit("kieu chua ho tro: " + decl)
        for nm in rest.split(","):
            out.append("%s %s;" % (ty, nm.strip()))
    return " ".join(out)

def vyn_source(rows: list) -> str:
    lines = []
    for r in rows:
        body = vyn_body(r["body"])
        lines.append("struct %s { %s};" % (r["name"], body + " " if body else ""))
    for r in rows:
        n = r["name"]
        lines.append("int64 take_%s(%s v) { return 0; }" % (n, n))
        lines.append("%s make_%s(int64 x) { %s r; return r; }" % (n, n, n))
    return "\n".join(lines) + "\n"


def vyn_ir(source: str, work: Path) -> str:
    if not Path(VYN).exists():
        print("khong thay compiler Vyn: %s" % VYN)
        print("dat bien IRIS_VYN tro toi compiler Vyn de chay check nay.")
        return ""
    path = work / "fixture.vyn"
    path.write_text(source, encoding="utf-8")
    r = subprocess.run([VYN, "--llvm", str(path)], capture_output=True, text=True)
    if r.returncode != 0:
        return ""
    return r.stdout


def parse_ir(ir: str) -> dict:
    sig = {}
    for line in ir.splitlines():
        m = DEF.match(line)
        if m:
            ret = m.group(1).split()[-1]
            sig[m.group(2)] = (ret, m.group(4), ("?" + m.group(2) + "@@YA" + m.group(3) + "@Z"))
    return sig


def norm_params(params: str) -> list:
    p = params.strip()
    if p == "":
        return []
    out = []
    for x in p.split(","):
        x = x.strip()
        if "sret(" in x:
            out.append("sret")
            continue
        if "byval(" in x:
            out.append("byval")
            continue
        out.append(x.split()[0])
    return out


def expect_params(p: str) -> list:
    """'reg i64 x1' -> ['i64'];  'reg ptr x1' -> ['ptr']"""
    p = p.strip()
    if p.startswith("reg "):
        p = p[4:]
    if "ptr" in p:
        return ["ptr"]
    return [p.split()[0]]


def expect_ret(r: str) -> str:
    return "sret" if r.startswith("sret") else r


def main() -> int:
    rows = [r for r in golden() if "[" not in r["body"]]   # bo hinh dang mang
    src = vyn_source(rows)
    work = Path(tempfile.mkdtemp(prefix="iris-fix-"))
    ir = vyn_ir(src, work)
    if not ir:
        print("vyn khong sinh duoc IR; nguon:")
        print(src)
        return 2
    got = parse_ir(ir)

    bad = 0
    total = 0
    print("| Ham | symbol | tham so x64 | tra ve | ghi chu |")
    print("|---|---|---|---|---|")
    for r in rows:
        cases = [
            ("take", r["take_sym"], "i64", expect_params(r["x64_param"])),
            ("make", r["make_sym"], expect_ret(r["x64_ret"]), ["i64"]),
        ]
        for kind, want_sym, want_ret, want_par in cases:
            total += 1
            name = "%s_%s" % (kind, r["name"])
            g = got.get(name)
            head = BT + name + BT
            if not g:
                bad += 1
                print("| %s | THIEU | - | - | vyn khong sinh ham |" % head)
                continue
            par = norm_params(g[1])
            sym_ok = g[2] == want_sym
            par_ok = par == want_par
            ret_ok = g[0] == want_ret
            note = []
            if not sym_ok:
                note.append("sym want " + want_sym)
            if not par_ok:
                note.append("tham so want %s got %s" % (want_par, par))
            if not ret_ok:
                note.append("tra ve want %s got %s" % (want_ret, g[0]))
            if sym_ok and par_ok and ret_ok:
                print("| %s | OK | OK | OK | |" % head)
            else:
                bad += 1
                print("| %s | %s | %s | %s | %s |"
                      % (head, "OK" if sym_ok else "SAI", "OK" if par_ok else "SAI",
                         "OK" if ret_ok else "SAI", "; ".join(note)))

    print()
    print("%d/%d dong dat, %d dong do." % (total - bad, total, bad))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
