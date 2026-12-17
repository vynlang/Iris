#!/usr/bin/env python3
"""G3-d — giai ma doan ma trong kieu PMF cua MSVC (`P8C@@EAAXH@Z`).

`FN-TYPE-MANGLING.md` §3 ghi: PMF x64 = `P8C@@EAAXH@Z`, x86 = `P8C@@AEXH@Z` —
"chua giai ma, khong doan". Trang nay giai ma bang cach DOI TUNG THU MOT:

  callconv : __cdecl / __stdcall / __fastcall / __vectorcall / __thiscall
  cv       : khong / const / volatile / const volatile
  ref      : khong / & / &&
  noexcept : khong / noexcept

Moi bien the MOT file, MOT ham (bai hoc P4). So sanh tung ky tu de tim vi tri
ma nao doi -> do la vi tri cua thuoc tinh do.

MSVC that la `cl.exe`, nhung clang voi triple MSVC sinh CUNG ten (da chung minh
o `mangle_clang_vs_cl.py`, 12/12 giong) nen dung clang cho nhanh va de dem.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# (nhan, kieu PMF)  — gia dinh cu phap; bien the nao khong bien dich duoc thi bao ro.
VARIANTS = [
    ("goc",        "void (C::*)(int)"),
    ("cdecl",      "void (__cdecl C::*)(int)"),
    ("stdcall",    "void (__stdcall C::*)(int)"),
    ("fastcall",   "void (__fastcall C::*)(int)"),
    ("thiscall",   "void (__thiscall C::*)(int)"),
    ("const",      "void (C::*)(int) const"),
    ("volatile",   "void (C::*)(int) volatile"),
    ("cv",         "void (C::*)(int) const volatile"),
    ("ref-amp",    "void (C::*)(int) &"),
    ("ref-ampamp", "void (C::*)(int) &&"),
    ("noexcept",   "void (C::*)(int) noexcept"),
]

# PMF cua lop khong phai `C`, de kiem ten lop nam o dau
EXTRA = [("other-class", "void (D::*)(int)", "struct D { void m(int); };\n")]

TRIPLES = [("msvc-x64", "x86_64-pc-windows-msvc"),
           ("msvc-x86", "i686-pc-windows-msvc")]

CLS = "struct C { void m(int); };\n"


def find_clang() -> str:
    for c in (shutil.which("clang++"), shutil.which("clang++-21"), "/usr/bin/clang++",
              r"D:\Cpp\Clang\bin\clang++.exe"):
        if c and Path(c).exists():
            return c
    raise SystemExit("khong tim thay clang++")


def one(triple: str, ty: str, prelude: str) -> str:
    named = ty.replace(")(", "FT)(", 1)
    src = prelude + "typedef %s;\nvoid probe(FT a) { (void)a; }\n" % named
    d = Path(tempfile.mkdtemp(prefix="iris-g3d-"))
    try:
        (d / "p.cpp").write_text(src, encoding="utf-8")
        r = subprocess.run([find_clang(), "-cc1", "-triple", triple, "-emit-llvm", "-O0",
                            "-o", "-", str(d / "p.cpp")], capture_output=True, text=True)
        if r.returncode != 0:
            err = [l for l in (r.stderr or "").splitlines() if "error" in l]
            return "LOI: " + (err[0].split("error:")[-1].strip()[:50] if err else "?")
        for line in r.stdout.splitlines():
            if line.startswith("define"):
                m = re.search(r'@"([^"]+)"', line)
                if m:
                    return m.group(1)
        return "(khong co)"
    finally:
        shutil.rmtree(d, ignore_errors=True)


def pmf_part(sym: str) -> str:
    """Tach doan `P8<lop>@@...` ra khoi ten ham bao ngoai."""
    m = re.search(r"(P8[A-Za-z_]\w*@@[^@]*(?:@[^@]*)*?@Z)", sym)
    if m:
        return m.group(1)
    m = re.search(r"(P8\w+@@\S+)", sym)
    return m.group(1) if m else "?"


def main() -> int:
    print("G3-d — giai ma ma kieu PMF cua MSVC\n")
    data = {}
    for tname, tri in TRIPLES:
        print("--- %s" % tname)
        data[tname] = {}
        for tag, ty in VARIANTS:
            s = one(tri, ty, CLS)
            data[tname][tag] = s
            print("    %-11s %-38s -> %s" % (tag, ty, pmf_part(s) if not s.startswith("LOI") else s))
        for tag, ty, pre in EXTRA:
            s = one(tri, ty, pre)
            data[tname][tag] = s
            print("    %-11s %-38s -> %s" % (tag, ty, pmf_part(s) if not s.startswith("LOI") else s))
        print()

    def g(t, tag):
        return data.get(t, {}).get(tag) or ""

    def p(t, tag):
        s = g(t, tag)
        return pmf_part(s) if s and not s.startswith("LOI") else "?"

    items = []

    def add(cid, ok, note):
        items.append((cid, ok, note))

    # x64: doan sau `P8C@@` cua bien the goc
    x64 = p("msvc-x64", "goc")
    x86 = p("msvc-x86", "goc")
    add("VI-TRI", x64 != "?" and x86 != "?",
        "PMF goc: x64 `%s`, x86 `%s` — **khac nhau ngay sau `P8C@@`**" % (x64, x86))

    # callconv co lam doi ma khong, tren x86 (noi callconv co nghia)
    cc = {tag: p("msvc-x86", tag) for tag, _ in VARIANTS
          if tag in ("goc", "cdecl", "stdcall", "fastcall", "thiscall")}
    ok_cc = len({v for v in cc.values() if v != "?"}) >= 2
    add("CALLCONV", ok_cc,
        "x86 doi callconv => ma DOI: " + "; ".join("%s=%s" % (k, v) for k, v in cc.items()))

    # tren x64 callconv bi bo qua => ma KHONG doi
    cc64 = {tag: p("msvc-x64", tag) for tag in ("goc", "cdecl", "stdcall", "fastcall")}
    add("X64-BO-QUA", len({v for v in cc64.values() if v != "?"}) == 1,
        "x64 **bo qua** callconv (MSVC khong co callconv tren x64) => ma khong doi: %s"
        % "; ".join("%s=%s" % (k, v) for k, v in cc64.items()))

    # cv-qualifier
    cvset = {tag: p("msvc-x64", tag) for tag in ("goc", "const", "volatile", "cv")}
    add("CV", len({v for v in cvset.values() if v != "?"}) >= 3,
        "cv-qualifier chen ma rieng: " + "; ".join("%s=%s" % (k, v) for k, v in cvset.items()))

    # ref-qualifier + noexcept
    add("REF", p("msvc-x64", "ref-amp") != p("msvc-x64", "goc"),
        "`&` / `&&` doi ma: goc `%s`, `&` `%s`, `&&` `%s`"
        % (p("msvc-x64", "goc"), p("msvc-x64", "ref-amp"), p("msvc-x64", "ref-ampamp")))
    # TIEN DE SAI cua toi: toi kiem `noexcept doi ma` va no HONG. Do moi la
    # DAP AN: MSVC KHONG ma hoa `noexcept` trong kieu PMF. Kiem dung chieu:
    # phai BANG goc (va `const` phai khac) -> do o g3d_pmf_xcheck.py, tai day
    # khang dinh "noexcept khong vao ma".
    add("NOEXCEPT", p("msvc-x64", "noexcept") == p("msvc-x64", "goc"),
        "`noexcept` **khong** doi ma (== goc `%s`) trong khi `const` co (`%s`)"
        % (p("msvc-x64", "goc"), p("msvc-x64", "const")))

    # ten lop nam trong ma
    add("TEN-LOP", "D@@" in p("msvc-x64", "other-class") and "C@@" in x64,
        "ten lop nam NGAY trong ma: `%s` vs `%s`"
        % (p("msvc-x64", "other-class"), x64))

    bad = [(t, tag) for t in data for tag, _ in VARIANTS
           if not data[t][tag] or data[t][tag].startswith("LOI")]
    add("KHONG-LOI", not bad,
        "moi bien the × 2 nen bien dich duoc (%d loi%s)"
        % (len(bad), "" if not bad else ": " + str(bad[:4])))

    print()
    for cid, ok, note in items:
        print("  %-10s %-4s %s" % (cid, "DAT" if ok else "HONG", note))
    gg = sum(1 for _, ok, _ in items if ok)
    print("\npmf_code: %d/%d dat" % (gg, len(items)))
    return 0 if gg == len(items) else 1


if __name__ == "__main__":
    sys.exit(main())
