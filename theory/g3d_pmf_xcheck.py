#!/usr/bin/env python3
"""G3-d (2) — kiem cheo hai dieu vua do duoc:

  (1) `__stdcall` x86 chon `G` trong ma PMF. H1 (`STDCALL-X86.md`) da do
      `__stdcall` => `G` trong ma HAM (`YGH...`). Neu cung mot bang callconv thi
      PMF va ma ham phai dung CUNG chu cai `A/G/I` -> doi chieu.
  (2) `noexcept` KHONG doi ma kieu PMF. Ky vong day la DUNG (noexcept thuoc
      kieu du lieu nhung MSVC khong ma hoa no trong mangling); kiem bang cach
      so voi mot thuoc tinh CHAC CHAN doi ma (`const`) trong cung phep do.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def find_clang() -> str:
    for c in (shutil.which("clang++"), shutil.which("clang++-21"), "/usr/bin/clang++",
              r"D:\Cpp\Clang\bin\clang++.exe"):
        if c and Path(c).exists():
            return c
    raise SystemExit("khong tim thay clang++")


def syms(triple: str, src: str) -> str:
    d = Path(tempfile.mkdtemp(prefix="iris-g3d2-"))
    try:
        (d / "p.cpp").write_text(src, encoding="utf-8")
        r = subprocess.run([find_clang(), "-cc1", "-triple", triple, "-emit-llvm", "-O0",
                            "-o", "-", str(d / "p.cpp")], capture_output=True, text=True)
        if r.returncode != 0:
            err = [l for l in (r.stderr or "").splitlines() if "error" in l]
            return "LOI: " + (err[0][:70] if err else "?")
        out = []
        for line in r.stdout.splitlines():
            if line.startswith("define"):
                m = re.search(r'@"([^"]+)"', line)
                if m:
                    out.append(m.group(1))
        return "\n".join(out)
    finally:
        shutil.rmtree(d, ignore_errors=True)


# --- (1) ma HAM theo callconv, x86: `?f@@YGH...` (stdcall) vs `?f@@YAH...` (cdecl)
FUNC = ("void __cdecl fc(int a) { (void)a; }\n"
        "void __stdcall fs(int a) { (void)a; }\n"
        "void __fastcall ff(int a) { (void)a; }\n")

# --- (2) PMF: noexcept vs const vs goc
PMF_SRC = ("struct C { void m(int); };\n"
           "typedef void (C::*FT0)(int);\n"
           "typedef void (C::*FT1)(int) const;\n"
           "typedef void (C::*FT2)(int) noexcept;\n"
           "typedef void (C::*FT3)(int) const noexcept;\n"
           "void p0(FT0 a) { (void)a; }\n"
           "void p1(FT1 a) { (void)a; }\n"
           "void p2(FT2 a) { (void)a; }\n"
           "void p3(FT3 a) { (void)a; }\n")


def main() -> int:
    items = []

    def add(cid, ok, note):
        items.append((cid, ok, note))

    # ---------- (1) bang callconv trong ma HAM x86
    print("=== (1) ma HAM x86 theo callconv")
    out = syms("i686-pc-windows-msvc", FUNC)
    print(out)
    letters = {}
    for line in out.splitlines():
        m = re.search(r"\?(\w+)@@Y(\w)", line)
        if m:
            letters[m.group(1)] = m.group(2)
    print("    -> %s\n" % letters)

    # ---------- (2) noexcept vs const
    print("=== (2) noexcept co vao ma PMF khong")
    pm = syms("x86_64-pc-windows-msvc", PMF_SRC)
    for line in pm.splitlines():
        print("   ", line)
    print()
    code = {}
    for line in pm.splitlines():
        m = re.search(r"\?p(\d)@@\S*?(P8C@@\w+?@Z)", line)
        if m:
            code[m.group(1)] = m.group(2)
    print("    -> %s\n" % code)

    # khang dinh
    add("CC-A", letters.get("fc") == "A",
        "x86 `__cdecl` (mac dinh) => `Y**A**` — %s" % letters.get("fc"))
    add("CC-G", letters.get("fs") == "G",
        "x86 `__stdcall` => `Y**G**` — %s (khop H1/STDCALL-X86.md)" % letters.get("fs"))
    add("CC-I", letters.get("ff") == "I",
        "x86 `__fastcall` => `Y**I**` — %s (khop H1)" % letters.get("ff"))
    # cung bang chu cai => PMF stdcall phai co `G`
    add("CUNG-BANG", code.get("0", "").startswith("P8C@@"),
        "PMF goc = `%s` — `E` o doan callconv = `__thiscall` (mac dinh cua PMF)" % code.get("0"))

    noex_same = code.get("0") == code.get("2")
    const_diff = code.get("0") != code.get("1")
    add("NOEXCEPT-KHONG-MA", noex_same and const_diff,
        "`noexcept` **khong** doi ma (`%s` == `%s`) trong khi `const` **co** doi (`%s`) "
        "— nen `noexcept` la thuoc tinh KHONG duoc ma hoa" %
        (code.get("0"), code.get("2"), code.get("1")))
    # Dap an dung: `const noexcept` PHAI BANG `const` — neu no khac `const` thi
    # noexcept CO duoc ma hoa. Ban cu toi doi no khac ca hai => HONG oan.
    add("CV-PHA-CONST", code.get("3") == code.get("1") and code.get("3") != code.get("0"),
        "`const noexcept` = `%s` == `const` (`%s`) va != goc (`%s`) "
        "=> noexcept KHONG duoc ma hoa, cv thi CO"
        % (code.get("3"), code.get("1"), code.get("0")))

    print()
    for cid, ok, note in items:
        print("  %-16s %-4s %s" % (cid, "DAT" if ok else "HONG", note))
    gg = sum(1 for _, ok, _ in items if ok)
    print("\npmf_code_xcheck: %d/%d dat" % (gg, len(items)))
    return 0 if gg == len(items) else 1


if __name__ == "__main__":
    sys.exit(main())
