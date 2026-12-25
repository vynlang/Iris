#!/usr/bin/env python3
"""Cong Linux cho chuoi A: sinh fixture Vyn, chay `vyn --platform linux-x64 --llvm`,
so symbol Itanium + chu ky IR x64 voi bang vang clang (target x86_64-unknown-linux-gnu).

Khong sua gi trong kho vyn: chi doc output cua compiler.
Bang vang dung `long` cho int64 (LP64: int64_t = long, ma `l`) theo de xuat o
docs/linux/TYPE-MAP.md §2.1 — khac abi_sweep/abi_linux (dung `long long`, ma `x`).

Chay: python theory/abi_fixtures_linux.py
Dat IRIS_VYN tro toi stage 1 build tu nguon 0.7.0 (seed O4 khong co O6a/O6b).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from abi_sweep import SHAPES  # noqa: E402
from abi_linux import TARGETS, classify, ir_for, ret_of  # noqa: E402
from abi_fixtures import VYN, vyn_body  # noqa: E402

BT = chr(96)

DEF = re.compile(r'^define\s+(.*?)\s+@(?:"([^"]+)"|([A-Za-z0-9_.$]+))\((.*)\).*$')


def cpp_source(rows: list) -> str:
    """Bang vang: 'long' cho int64 (LP64), struct giong abi_sweep."""
    out = ["#include <stddef.h>"]
    for name, body in rows:
        out.append("struct %s { %s };" % (name, body))
        out.append("long take_%s(%s v) { return (long)sizeof(v); }" % (name, name))
        out.append("%s make_%s(long x) { %s r = {}; return r; }" % (name, name, name))
    return "\n".join(out) + "\n"


def vyn_source(rows: list) -> str:
    lines = []
    for name, body in rows:
        vb = vyn_body(body)
        lines.append("struct %s { %s};" % (name, vb + " " if vb else ""))
    for name, _ in rows:
        lines.append("int64 take_%s(%s v) { return 0; }" % (name, name))
        lines.append("%s make_%s(int64 x) { %s r; return r; }" % (name, name, name))
    return "\n".join(lines) + "\n"


def parse_defs(ir: str) -> dict:
    """symbol -> (kieu tra ve, chuoi tham so)."""
    sig = {}
    for line in ir.splitlines():
        m = DEF.match(line)
        if m:
            sig[m.group(2) or m.group(3)] = (m.group(1).strip(), m.group(4))
    return sig


def find_sym(sig: dict, fn: str):
    """Tim symbol Itanium theo TEN (symbol = _Z<len><ten><ma tham so>)."""
    prefix = "_Z%d%s" % (len(fn), fn)
    for sym, v in sig.items():
        if sym == prefix or sym.startswith(prefix):
            return sym, v
    return None, None


def vyn_ir(source: str, work: Path) -> str:
    if not Path(VYN).exists():
        print("khong thay compiler Vyn: %s" % VYN)
        print("dat IRIS_VYN tro toi stage 1 0.7.0 de chay check nay.")
        return ""
    path = work / "fixture.vyn"
    path.write_text(source, encoding="utf-8")
    r = subprocess.run([VYN, "--platform", "linux-x64", "--llvm", str(path)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print("vyn --platform linux-x64 --llvm that bai:\n%s" % (r.stderr or r.stdout)[:800])
        return ""
    return r.stdout


def main() -> int:
    rows = [r for r in SHAPES if "[" not in r[1]]       # bo hinh dang mang
    work = Path(tempfile.mkdtemp(prefix="iris-fix-linux-"))
    cpp = work / "golden.cpp"
    cpp.write_text(cpp_source(rows), encoding="utf-8")
    ref = parse_defs(ir_for(cpp, TARGETS["x64"], work / "golden.ll"))
    ir = vyn_ir(vyn_source(rows), work)
    if not ir:
        print("nguon Vyn:")
        print(vyn_source(rows))
        shutil.rmtree(work, ignore_errors=True)
        return 2
    got = parse_defs(ir)

    bad = 0
    total = 0
    print("| Ham | symbol | tham so x64 | tra ve | ghi chu |")
    print("|---|---|---|---|---|")
    for name, _body in rows:
        for kind in ("take", "make"):
            total += 1
            fn = "%s_%s" % (kind, name)
            wsym, w = find_sym(ref, fn)
            head = BT + fn + BT
            if w is None:
                bad += 1
                print("| %s | - | - | - | clang khong sinh symbol |" % head)
                continue
            want_par = classify(w[1])
            want_ret = ret_of(w[0], w[1])
            gsym, g = find_sym(got, fn)
            if g is None:
                bad += 1
                print("| %s | THIEU | - | - | vyn khong sinh ham |" % head)
                continue
            par = classify(g[1])
            ret = ret_of(g[0], g[1])
            sym_ok = gsym == wsym
            par_ok = par == want_par
            ret_ok = ret == want_ret
            if sym_ok and par_ok and ret_ok:
                print("| %s | OK | OK | OK | |" % head)
            else:
                bad += 1
                note = []
                if not sym_ok:
                    note.append("sym want %s got %s" % (wsym, gsym))
                if not par_ok:
                    note.append("tham so want %s got %s" % (want_par, par))
                if not ret_ok:
                    note.append("tra ve want %s got %s" % (want_ret, ret))
                print("| %s | %s | %s | %s | %s |"
                      % (head, "OK" if sym_ok else "SAI", "OK" if par_ok else "SAI",
                         "OK" if ret_ok else "SAI", "; ".join(note)))

    shutil.rmtree(work, ignore_errors=True)
    print()
    print("%d/%d dong dat, %d dong do." % (total - bad, total, bad))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
