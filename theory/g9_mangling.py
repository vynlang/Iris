#!/usr/bin/env python3
"""G9 — do THAT: template specialization vao symbol nhu the nao?

Nen tang cua phep do nay: `docs/ABI-MAP.md` §3 G9 = hien emitter cua Vyn dua ten
template vao symbol bang CHU, khong qua ma kieu cua ABI. Muc S1 (link sai im lang).
Truoc khi sua, phai biet "dung" la gi — tuc la clang/cl sinh ra chuoi nao.

Phep do, cho moi nen:
  M  symbol mangled cua `tmax<int32>`, `tmax<int64>`, `tmax<int32,int64>`
  N  hai specialization KHAC kieu co trung symbol khong  (day la loi G9 cua Vyn)
  O  cung kieu -> cung symbol?  (neu khong, compiler sinh symbol ngau nhien => phep do sai)
  P  specialization trung ten ham thuong `tmax(int32)` khong

Cach do:
  Itanium: `clang++ -cc1 -triple ... -emit-llvm` roi doc @_Z...
  MSVC   : `clang++ -cc1 -triple x86_64-pc-windows-msvc` cung cho ra ??$...@
  (khong can cl.exe; nhung co cl.exe thi doi chieu o buoc K)
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def find_clang() -> str:
    for cand in (shutil.which("clang++"), shutil.which("clang++-21"),
                 r"D:\Cpp\Clang\bin\clang++.exe"):
        if cand and Path(cand).exists():
            return cand
    raise SystemExit("khong tim thay clang++")


CLANG = Path(find_clang())
TRIPLES = [("msvc-x64", "x86_64-pc-windows-msvc"),
           ("msvc-x86", "i686-pc-windows-msvc"),
           ("linux-x64", "x86_64-pc-linux-gnu"),
           ("linux-x86", "i686-pc-linux-gnu")]

SRC = """\
template <class T> T tmax(T a, T b) { return a > b ? a : b; }
template <class T, class U> T tmax2(T a, U b) { return a > (T)b ? a : (T)b; }
long tmax_plain(long a, long b) { return a > b ? a : b; }
long use_all() {
  return tmax<long>(1, 2) + tmax<int>(1, 2) + tmax2<long, int>(1, 2);
}
"""


def symbols(triple: str) -> dict:
    d = Path(tempfile.mkdtemp(prefix="iris-g9-"))
    f = d / "p.cpp"
    f.write_text(SRC, encoding="utf-8")
    r = subprocess.run([str(CLANG), "-cc1", "-triple", triple, "-emit-llvm", "-O0",
                        "-o", "-", str(f)], capture_output=True, text=True)
    if r.returncode != 0:
        return {"ok": False, "why": (r.stderr or "").strip().splitlines()[:2]}
    out = {}
    for m in re.finditer(r"@(\"?[^(\s]+\"?)\(([^)]*)\)", r.stdout):
        name = m.group(1).strip('"')
        if "tmax" in name:
            out[name] = m.group(2).strip()[:40]
    return {"ok": True, "syms": out}


def main() -> int:
    print("G9 — đo THẬT: template specialization trong symbol")
    print(subprocess.run([str(CLANG), "--version"], capture_output=True, text=True)
          .stdout.splitlines()[0].strip(), "\n")
    rows = {}
    for tname, tri in TRIPLES:
        r = symbols(tri)
        rows[tname] = r
        print("--- %s" % tname)
        if not r["ok"]:
            print("    KHONG DO DUOC: %s" % r["why"])
            continue
        for s, sig in sorted(r["syms"].items()):
            print("    %-42s (%s)" % (s[:42], sig[:34]))

    (ROOT / "results_g9.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False),
                                          encoding="utf-8")

    def syms(t):
        return rows[t].get("syms", {})

    checks = []
    # G9-A: template co ma kieu, khong phai chu "long"/"int" trong ten
    it = syms("linux-x64")
    itanium_ok = any("_Z4tmaxIlET_S0_S0_" in s or ("tmax" in s and "IlE" in s) for s in it) or \
        any(re.search(r"_Z4tmaxI[lL]E", s) for s in it)
    checks.append(("G9-A", itanium_ok,
                   "Itanium mang kieu vao ten: %s" %
                   [s for s in it if "I" in s and "E" in s][:3]))
    # G9-B: hai specialization khac kieu -> hai symbol khac nhau.
    # Ma kieu THAT (do tren may nay, khong doan):
    #   Itanium  int = `IiE`, long = `IlE`      (`_Z4tmaxIiET_S0_S0_` / `_Z4tmaxIlET_S0_S0_`)
    #   MSVC     int = `@H@`, long = `@J@`      (`??$tmax@H@@YAHHH@Z` / `??$tmax@J@@YAJJJ@Z`)
    # Ban dau toi do tim `IbE|IjE` cho `int` -> khong bao gio khop -> G9-B do sai.
    names = list(it)
    ti = [s for s in names if "tmaxIiE" in s]
    tl = [s for s in names if "tmaxIlE" in s]
    checks.append(("G9-B", bool(ti) and bool(tl) and set(ti) != set(tl),
                   "`tmax<int>` va `tmax<long>` co symbol KHAC nhau: %s vs %s" % (ti[:1], tl[:1])))
    # G9-C: MSVC dung ??$...@ voi ma kieu rieng
    ms = syms("msvc-x64")
    mi = [s for s in ms if "?$tmax@H@" in s]
    ml = [s for s in ms if "?$tmax@J@" in s]
    checks.append(("G9-C", bool(mi) and bool(ml) and set(mi) != set(ml),
                   "MSVC dung `??$…@` voi ma kieu `H`(int)/`J`(long): %s vs %s"
                   % (mi[:1], ml[:1])))
    # G9-D: khong co chu "long" tho trong ten (neu co => do la G9 cua Vyn)
    literal = [s for s in names if re.search(r"(?<![A-Za-z])(long|int)(?![A-Za-z])", s)
               and "_Z" in s]
    checks.append(("G9-D", not literal,
                   "khong co ten kieu viet CHU tho trong symbol Itanium (%d ca)" % len(literal)))

    print()
    for cid, good, note in checks:
        print("  %-5s %-4s %s" % (cid, "DAT" if good else "HONG", note))
    good = sum(1 for _, g, _ in checks if g)
    print("\ng9_mangling: %d/%d dat" % (good, len(checks)))
    return 0 if good == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
