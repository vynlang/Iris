#!/usr/bin/env python3
"""Bang vang cho G2/G4: sinh struct theo ma tran hinh dang, hoi clang++ target
MSVC x64 va x86, in ra (symbol, chu ky IR) ma Vyn PHAI sinh ra.

Muc dich: doi trien khai khong phai tu suy ra quy tac phan loai aggregate.
Chay: python theory/abi_sweep.py
Dung lai: from abi_sweep import golden
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CLANG = os.environ.get("IRIS_CLANG") or shutil.which("clang++") or r"D:\Cpp\Clang\bin\clang++.exe"
BT = chr(96)

# (ten, than struct C++) — phu 1..24 B, align 1/2/4/8, struct rong, chi co mang.
SHAPES = [
    ("U1", "char a;"),
    ("U2c", "char a, b;"),
    ("U2s", "short a;"),
    ("U3", "char a, b, c;"),
    ("U4i", "int a;"),
    ("U4f", "float a;"),
    ("U5", "int a; char b;"),
    ("U8ii", "int a, b;"),
    ("U8ll", "long long a;"),
    ("U8d", "double a;"),
    ("U8mix", "int a; char b, c;"),
    ("U12", "int a, b, c;"),
    ("U16", "long long a, b;"),
    ("U24", "long long a, b, c;"),
    ("E", ""),
    ("C5", "char c[5];"),
    ("A3", "int v[3];"),
]


def gen() -> str:
    out = ["#include <stddef.h>"]
    for name, body in SHAPES:
        out.append("struct %s { %s };" % (name, body))
        out.append("long long take_%s(%s v) { return (long long)sizeof(v); }" % (name, name))
        out.append("%s make_%s(long long x) { %s r; __builtin_memset(&r, 0, sizeof r); return r; }"
                   % (name, name, name))
    return "\n".join(out) + "\n"


def ir_for(src: Path, target: str, out: Path) -> str:
    r = subprocess.run([CLANG, "-target", target, "-O0", "-S", "-emit-llvm",
                        str(src), "-o", str(out)], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("clang that bai (%s):\n%s" % (target, r.stderr))
    return out.read_text(encoding="utf-8")


PAT = re.compile(r'^define\s+(.*?)\s+@"\?([A-Za-z0-9_]+)@@YA([^"]*)@Z"\((.*)\).*$')


def parse(ir: str) -> dict:
    """ten ham -> (kieu tra ve, ma kieu trong symbol, chuoi tham so)."""
    sig = {}
    for line in ir.splitlines():
        m = PAT.match(line)
        if m:
            sig[m.group(2)] = (m.group(1).split()[-1], m.group(3), m.group(4))
    return sig


def classify(params: str) -> str:
    p = params.strip()
    if p == "":
        return "-"
    if "sret(" in p:
        return "sret"
    if "byval(" in p:
        al = re.search(r"align (\d+)", p)
        return "byval align %s" % (al.group(1) if al else "?")
    parts = [x.strip() for x in p.split(",") if x.strip()]
    kinds = sorted({x.split()[0] for x in parts})
    return "reg %s x%d" % ("/".join(kinds), len(parts))


def ret_of(ret: str, params: str) -> str:
    if "sret(" in params:
        al = re.search(r"sret\([^)]*\) align (\d+)", params)
        return "sret align %s" % (al.group(1) if al else "?")
    return ret


def golden() -> list:
    """Mot dong cho moi hinh dang, ca hai target. Khoa: name."""
    work = Path(tempfile.mkdtemp(prefix="iris-sweep-"))
    src = work / "sweep.cpp"
    src.write_text(gen(), encoding="utf-8")
    x64 = parse(ir_for(src, "x86_64-pc-windows-msvc", work / "x64.ll"))
    x86 = parse(ir_for(src, "i686-pc-windows-msvc", work / "x86.ll"))
    rows = []
    for name, body in SHAPES:
        t64, m64 = x64.get("take_" + name), x64.get("make_" + name)
        t86, m86 = x86.get("take_" + name), x86.get("make_" + name)
        rows.append({
            "name": name, "body": body,
            "take_sym": "?take_%s@@YA%s@Z" % (name, t64[1]),
            "make_sym": "?make_%s@@YA%s@Z" % (name, m64[1]),
            "x64_param": classify(t64[2]), "x64_ret": ret_of(m64[0], m64[2]),
            "x86_param": classify(t86[2]), "x86_ret": ret_of(m86[0], m86[2]),
            "x64_params_raw": t64[2],
        })
    shutil.rmtree(work, ignore_errors=True)
    return rows


def main() -> int:
    rows = golden()
    print("| Struct | x64 tham so | x64 tra ve | x86 tham so | x86 tra ve |")
    print("|---|---|---|---|---|")
    for r in rows:
        head = BT + r["name"] + (" { " + r["body"] + " }" if r["body"] else " {}") + BT
        print("| %s | %s | %s | %s | %s |"
              % (head, r["x64_param"], r["x64_ret"], r["x86_param"], r["x86_ret"]))
    print()
    print("Symbol (mot dang cho ca hai target):")
    print()
    for r in rows:
        print("- %s%s%s" % (BT, r["take_sym"], BT))
        print("- %s%s%s" % (BT, r["make_sym"], BT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
