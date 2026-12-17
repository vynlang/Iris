#!/usr/bin/env python3
"""H7 — `tuple<A,B,C>`: thu tu khai bao hay toi uu kich thuoc?

Cau hoi that: `pair<A,B>` da chot trivial, nhung tuple 3+ phan tu chua duoc dac ta.

Cach do (KHONG parse text — da that bai 3 lan o H3; KHONG dung -cc1 vi khong co
sysroot nen khong tim duoc `<tuple>`): bien dich THAT va CHAY, in `sizeof`,
`alignof`, va **offset tung phan tu** bang `&std::get<I>(t) - &t`.

Hai nen:
  - Itanium : clang++ giao dien day du (co sysroot that)
  - MSVC    : cl.exe tu vcvarsall (clang khong thay MSVC STL khi -target)
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SHAPES = [
    ("CD", "char,double", ["'A'", "1.5"]),
    ("DC", "double,char", ["1.5", "'D'"]),
    ("CDC", "char,double,char", ["'A'", "2.5", "'B'"]),
    ("DCD", "double,char,double", ["1.5", "'C'", "2.5"]),
    ("CIC", "char,int,char", ["'X'", "7", "'Y'"]),
    ("III", "int,int,int", ["1", "2", "3"]),
    ("CSC", "char,short,char", ["'M'", "5", "'N'"]),
    ("CDDD", "char,double,double", ["'Z'", "3.0", "4.0"]),
]

PROBE = r"""
#include <tuple>
#include <cstdio>
#include <cstddef>
struct Anchor { static thread_local std::tuple<TY> *p; };
thread_local std::tuple<TY> *Anchor::p = nullptr;

int main() {
  std::tuple<TY> t{VAL};
  Anchor::p = &t;
  const char *base = reinterpret_cast<const char *>(Anchor::p);
  std::printf("SIZEOF %zu ALIGN %zu\\n", sizeof(t), alignof(std::tuple<TY>));
OFFS
  return 0;
}
"""

OFF_LINE = ('  std::printf("OFF idxIDX %d\\n", '
            '(int)(reinterpret_cast<const char *>(&std::get<IDX>(t)) - base));')

VCVARS = Path(r"D:\Program Files\Microsoft Visual Studio\18\Community"
              r"\VC\Auxiliary\Build\vcvarsall.bat")


def find_clang() -> str:
    for c in (shutil.which("clang++"), "/usr/bin/clang++", shutil.which("clang++-21"),
              r"D:\Cpp\Clang\bin\clang++.exe"):
        if c and Path(c).exists():
            return c
    raise SystemExit("khong tim thay clang++ — khong do duoc")


def build_run(src: str, deck: str) -> dict:
    """deck = ('clang', triple) | ('cl', arch)"""
    d = Path(tempfile.mkdtemp(prefix="iris-h7-"))
    try:
        (d / "p.cpp").write_text(src, encoding="utf-8")
        exe = d / "p.exe"
        if exe.exists():
            exe.unlink()
        if deck[0] == "clang":
            r = subprocess.run([find_clang(), "-std=c++17", "-O0", str(d / "p.cpp"),
                                "-o", str(exe)], capture_output=True, text=True)
            err = (r.stderr or "")
        else:
            if not VCVARS.exists():
                return {"err": "thieu vcvarsall.bat"}
            bat = d / "b.bat"
            bat.write_text('@call "%s" %s >nul 2>&1\n@cd /d "%s"\ncl /nologo /EHsc /std:c++17 /O2 p.cpp\n'
                           % (VCVARS, deck[1], d), encoding="utf-8")
            r = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True)
            err = (r.stdout or "") + (r.stderr or "")
        if not exe.exists():
            lines = [l for l in err.splitlines() if "error" in l.lower()]
            return {"err": (lines[0] if lines else err.strip().splitlines()[-1] if err.strip() else "?")[:90]}
        out = subprocess.run([str(exe)], capture_output=True, text=True).stdout
        m = re.search(r"SIZEOF (\d+) ALIGN (\d+)", out)
        if not m:
            return {"err": "khong in duoc"}
        offs = {int(a): int(b) for a, b in re.findall(r"OFF idx(\d+) (\d+)", out)}
        return {"sizeof": int(m.group(1)), "align": int(m.group(2)), "offs": offs}
    finally:
        shutil.rmtree(d, ignore_errors=True)


DECKS = [("msvc-x64", ("cl", "x64")), ("msvc-x86", ("cl", "x86")),
         ("itanium-x64", ("clang", None)), ("itanium-x86", ("clang", None))]


def main() -> int:
    print("H7 — tuple<A,B,C>: thu tu khai bao hay toi uu kich thuoc?\n")
    data = {}
    for name, deck in DECKS:
        data[name] = {}
        print("--- %s" % name)
        for tag, ty, vals in SHAPES:
            offs_src = "\n".join(OFF_LINE.replace("IDX", str(i)) for i in range(len(vals)))
            src = PROBE.replace("TY", ty).replace("VAL", ", ".join(vals)).replace("OFFS", offs_src)
            r = build_run(src, deck)
            data[name][tag] = r
            if "err" in r:
                print("    %-5s <%-18s>  KHONG DO DUOC: %s" % (tag, ty, r["err"]))
                continue
            seq = [r["offs"].get(i, -1) for i in range(len(vals))]
            order = " ".join("T%d@%d" % (i, o) for i, o in enumerate(seq))
            print("    %-5s <%-18s> sizeof=%-3d align=%-2d  %-20s [%s]"
                  % (tag, ty, r["sizeof"], r["align"], order,
                     "THEO KHAI BAO" if seq == sorted(seq) and -1 not in seq else "DA SAP XEP"))
        print()

    items = []
    for name, _ in DECKS:
        r = data[name].get("CDC", {})
        ok = "sizeof" in r
        seq = [r["offs"].get(i, -1) for i in range(3)] if ok else []
        items.append(("H7-%s" % name, ok,
                      "%-13s `<char,double,char>` = **%s B** %s %s"
                      % (name, r.get("sizeof", "?"),
                         " ".join("T%d@%d" % (i, o) for i, o in enumerate(seq)),
                         "[khai bao]" if ok and seq == sorted(seq) else "[sap xep]" if ok else "")))

    same = [tag for tag, _, _ in SHAPES
            if "sizeof" in data["msvc-x64"].get(tag, {}) and
            data["msvc-x64"][tag] == data["itanium-x64"].get(tag)]
    items.append(("H7-E", len(same) == len(SHAPES),
                  "MSVC x64 vs Itanium x64: **%d/%d CUNG bo cuc**%s"
                  % (len(same), len(SHAPES),
                     "" if len(same) == len(SHAPES) else
                     " — khac: " + ", ".join(tg for tg, _, _ in SHAPES if tg not in same))))

    print()
    for cid, ok, note in items:
        print("  %-12s %-4s %s" % (cid, "DAT" if ok else "HONG", note))
    gg = sum(1 for _, ok, _ in items if ok)
    print("\ntuple_layout: %d/%d dat" % (gg, len(items)))
    return 0 if gg == len(items) else 1


if __name__ == "__main__":
    sys.exit(main())
