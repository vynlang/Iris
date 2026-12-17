"""G9 phia MSVC: `clang -triple msvc` co THAY THE duoc `cl.exe` khong?

`theory/g9_mangling.py` dung **clang** sinh symbol MSVC (khong can MSVC). Dieu do
chi hop le neu clang va cl.exe cho ra CUNG mot chuoi — nhat la o vung bien
(`unsigned`, `long long` co `_J`/`_K`, kieu la). Day la phep do doi chieu THAT:
cung mot nguon, cl.exe thuc te vs clang `-triple x86_64-pc-windows-msvc`.

Ket qua (do duoc): **12/12 kieu khop chinh xac**. Nho vay `g9_mangling.py` khong
phai chay cl.exe, va bang vang cua no dung duoc tren may khong co MSVC (va tren CI Linux).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

VSROOT = Path(r"D:\Program Files\Microsoft Visual Studio\18\Community")
VCVARS = VSROOT / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
CLANG = Path(r"D:\Cpp\Clang\bin\clang++.exe")

TYPES = ["char", "unsigned char", "short", "unsigned short", "int", "unsigned int",
         "long", "unsigned long", "float", "double", "long long", "unsigned long long"]


def build_src() -> str:
    body = ["template <class T> T tmax(T a, T b) { return a > b ? a : b; }"]
    for i, t in enumerate(TYPES):
        body.append("%s f%d(%s a, %s b) { return tmax<%s>(a, b); }" % (t, i, t, t, t))
    return "\n".join(body) + "\n"


def run(cmd: str, cwd: Path) -> tuple[int, str]:
    bat = tempfile.NamedTemporaryFile("w", suffix=".bat", delete=False, encoding="utf-8")
    bat.write('@call "%s" >nul 2>&1\n@echo OFF\n%s\nexit /b %%ERRORLEVEL%%\n' % (VCVARS, cmd))
    bat.close()
    r = subprocess.run(["cmd", "/c", bat.name], cwd=str(cwd), capture_output=True, text=True)
    os.unlink(bat.name)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def main() -> int:
    if not VCVARS.exists() or not CLANG.exists():
        print("KHONG DO DUOC: thieu vcvars64.bat hoac clang++")
        return 1
    d = Path(tempfile.mkdtemp(prefix="iris-mgle-"))
    try:
        src = build_src()
        (d / "p.cpp").write_text(src, encoding="utf-8")

        # (1) cl.exe -> symbol thuc te
        rc, out = run("cl /nologo /c /O2 p.cpp", d)
        if rc != 0:
            print("cl loi:\n" + out[:600])
            return 1
        _, sym = run("dumpbin /symbols p.obj", d)
        # Regex cu `\?\?\$tmax@\S+?@Y[A-Z@\d]*` cat cut ten chua `_`
        # (`??$tmax@_J@@YA_J_J0@Z` -> `??$tmax@_J@@YA`) vi `[A-Z@\d]` khong co `_`.
        # Nay bat toi cuoi dong symbol: "|<mangled> (" hoac het dong.
        cl_syms = sorted(set(re.findall(r"\|\s+(\?\?\$tmax@\S+)", sym)))

        # (2) clang -> symbol MSVC-ABI
        r = subprocess.run([str(CLANG), "-cc1", "-triple", "x86_64-pc-windows-msvc",
                            "-emit-llvm", "-O0", "-o", "-", str(d / "p.cpp")],
                           capture_output=True, text=True)
        # Ten mangled trong IR nam trong NHUOM: define ... @"??$tmax@J@@YAJJJ@Z"(
        # (regex cu  `@("?\?\?\$tmax\S*?@Y[A-Z@0-9]*)\("`  khong khop vi `\?\?\$`
        #  trong raw string la literal `\?\?\$` => 0 ca. Sua: bat moi chuoi trong
        #  nhuom co chua `tmax@`.)
        clang_syms = sorted(set(re.findall(r'"(\?\?\$tmax@[^"]*)"\(', r.stdout)))

        print("--- cl.exe  (%d symbol template)" % len(cl_syms))
        for s in cl_syms:
            print("    " + s)
        print("\n--- clang   (%d symbol template)" % len(clang_syms))
        for s in clang_syms:
            print("    " + s)

        a, b = set(cl_syms), set(clang_syms)
        only_cl = a - b
        only_clang = b - a
        print("\n--- khop: %d   chi cl.exe: %d   chi clang: %d"
              % (len(a & b), len(only_cl), len(only_clang)))
        for s in sorted(only_cl):
            print("    chi cl.exe: " + s)
        for s in sorted(only_clang):
            print("    chi clang : " + s)

        items = [
            ("T-A", len(cl_syms) >= len(TYPES), "cl.exe sinh %d symbol template cho %d kieu"
             % (len(cl_syms), len(TYPES))),
            ("T-B", a == b, "clang va cl.exe sinh CHINH XAC cung bo symbol (%d kieu khop)"
             % len(a & b)),
        ]
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print()
    for cid, ok, note in items:
        print("  %-4s %-4s %s" % (cid, "DAT" if ok else "HONG", note))
    g = sum(1 for _, ok, _ in items if ok)
    print("\nmangle_clang_vs_cl: %d/%d dat" % (g, len(items)))
    return 0 if g == len(items) else 1


if __name__ == "__main__":
    sys.exit(main())
