"""G9 — bang vang ma kieu scalar cho 12 kieu builtin cua Vyn, do tu compiler.

Khi sua `mangle_args`, nguoi viet code can TRA CUU "kieu X -> ma nao" thay vi phai
do lai hoac chep tay. Bang sinh tu clang, khong chep tu tai lieu.

Viec do tung kieu MOT MINH (mot file, mot `id<T>`): bien dich ca 12 kieu trong mot
file thi `define`s cua `id<...>` va `fN` xuat hien xen ke, va buoc ghep dau tien
cua toi da gan nham ma kieu cho ten kieu (lech mot bac trong ca 10 dong).
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TYPES = [("int8", "signed char"), ("uint8", "unsigned char"),
         ("int16", "short"), ("uint16", "unsigned short"),
         ("int32", "int"), ("uint32", "unsigned int"),
         ("int64", "long long"), ("uint64", "unsigned long long"),
         ("float32", "float"), ("float64", "double"),
         ("char", "char"), ("bool", "bool")]

TMPL = ("template <class T> T id(T a) { return a; }\n"
        "%s f(%s a) { return id<%s>(a); }\n")


def find_clang() -> str:
    for c in (shutil.which("clang++"), shutil.which("clang++-21"),
              r"D:\Cpp\Clang\bin\clang++.exe"):
        if c and Path(c).exists():
            return c
    raise SystemExit("khong tim thay clang++")


CLANG = find_clang()


def symbols(triple: str, cpp: str) -> tuple[list | None, str | None]:
    d = Path(tempfile.mkdtemp(prefix="iris-g9code-"))
    try:
        (d / "p.cpp").write_text(TMPL % (cpp, cpp, cpp), encoding="utf-8")
        r = subprocess.run([CLANG, "-cc1", "-triple", triple, "-emit-llvm", "-O0",
                            "-o", "-", str(d / "p.cpp")], capture_output=True, text=True)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    if r.returncode != 0:
        return None, (r.stderr or "").strip().splitlines()[0][:60]
    return [s.strip('"') for s in re.findall(r'@("[^"]+"|_Z\S+?)\(', r.stdout)], None


def main() -> int:
    print("G9 — bảng vàng mã kiểu scalar (đo từ compiler)\n")
    print("| Vyn | C++ | Itanium: symbol | MSVC: symbol | mã It | mã MSVC |")
    print("|---|---|---|---|---|---|")
    bad = 0
    for vyn, cpp in TYPES:
        ni, _ = symbols("x86_64-pc-linux-gnu", cpp)
        nm, _ = symbols("x86_64-pc-windows-msvc", cpp)
        idi = next((s for s in (ni or []) if "idT" in s or "idI" in s), None)
        idm = next((s for s in (nm or []) if "$id@" in s), None)
        ia = re.search(r"idI([^E]*)E", idi or "")
        mc = re.search(r"\?\$id@([^@]*)@", idm or "")
        if not (ia and mc):
            bad += 1
        print("| `%s` | `%s` | `%s` | `%s` | `%s` | `%s` |" % (
            vyn, cpp, idi or "-", idm or "-",
            ia.group(1) if ia else "-", mc.group(1) if mc else "-"))
    print("\ng9_type_codes: %d/%d dat" % (len(TYPES) - bad, len(TYPES)))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
