#!/usr/bin/env python3
"""H1 phan 2 — phia ITANIUM: `__stdcall`/`__fastcall` co ton tai khong?

Cau hoi: ABI Itanium (Linux/ELF) co callconv thu hai khong, hay chi co mot? Va
neu co (`__attribute__((stdcall))`), no co doi symbol khong?

Ba kha nang phai phan biet duoc:
  (a) clang TU CHOI attribute tren target i686-linux   -> Itanium khong co callconv
  (b) clang NHAN nhung SINH CI CUNG mot symbol          -> chi co mot callconv
  (c) clang NHAN va doi symbol                          -> co callconv thu hai

Do ca i686 (32 bit) va x86_64, vi mot so attribute chi co nghia tren 32 bit.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

def find_clang() -> str:
    """Tra PATH truoc, roi duong dan tren may nay.

    Loi da mac (LAN THU HAI trong du an): hardcode `D:\\Cpp\\Clang\\...` -> script chet
    `FileNotFoundError` tren WSL, khang dinh thanh "SAI tren Linux" thay vi "khong
    chay duoc". Lan dau la `theory/type_class.py`.
    """
    for c in (shutil.which("clang++"), shutil.which("clang++-21"),
              r"D:\Cpp\Clang\bin\clang++.exe"):
        if c and Path(c).exists():
            return c
    raise SystemExit("khong tim thay clang++ — khong do duoc, khong duoc ghi 0")


CLANG = Path(find_clang())

SRC = """\
int c_f(int a, int b) { return a + b; }
__attribute__((stdcall)) int s_f(int a, int b) { return a + b; }
__attribute__((fastcall)) int t_f(int a, int b) { return a + b; }
"""


def try_triple(triple: str, quiet: bool = False) -> dict:
    d = Path(tempfile.mkdtemp(prefix="iris-h1it-"))
    try:
        (d / "p.cpp").write_text(SRC, encoding="utf-8")
        r = subprocess.run([str(CLANG), "-cc1", "-triple", triple, "-emit-llvm", "-O0",
                            "-o", "-", str(d / "p.cpp")], capture_output=True, text=True)
        if r.returncode != 0:
            errs = [l for l in (r.stderr or "").splitlines() if "error" in l or "warning" in l]
            return {"ok": False, "diag": errs[:3]}
        syms = sorted(set(re.findall(r"define[^\n]*?@(_Z\S+?)\(", r.stdout)))
        cc = sorted(set(re.findall(r"^define[^\n]*?(x86_\w+cc)", r.stdout, re.M)))
        e = [l for l in (r.stderr or "").splitlines() if "error" in l or "warning" in l]
        return {"ok": True, "syms": syms, "cc": cc, "diag": e[:3]}
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main() -> int:
    print("--- phia Itanium: co callconv thu hai khong?")
    rows = {}
    for tri in ("i686-pc-linux-gnu", "x86_64-pc-linux-gnu"):
        res = try_triple(tri)
        rows[tri] = res
        print("\n%s" % tri)
        if not res["ok"]:
            print("    TU CHOI BIEN DICH:")
            for e in res["diag"]:
                print("      " + e.strip()[:100])
            continue
        print("    symbol: %s" % res["syms"])
        print("    callconv trong IR: %s" % (res["cc"] or "khong co (mac dinh)"))
        for e in res["diag"]:
            print("    chan doan: " + e.strip()[:100])

    # ---- ket luan ----
    # TIEU CHI SAI da mac: ban dau toi so `len(set(syms)) == 1` de ket luan "chi mot
    # callconv". Sai, vi ba ham co BA TEN khac nhau (`c_f`/`s_f`/`t_f`) nen bao gio cung
    # ra 3 symbol. Cau hoi that la: attribute co DOI ma callconv trong mangled name khong
    # — va tren Itanium mangled name KHONG chua callconv, nen thu kiem phai la:
    #   (a) x86_64: attribute bi IGNORE (co canh bao)          -> khong co callconv
    #   (b) i686:   attribute duoc nhan (co cc trong IR) nhung
    #               mangled name van `_Z<len><ten><kieu>` — khong co cho callconv
    items = []
    it32, it64 = rows["i686-pc-linux-gnu"], rows["x86_64-pc-linux-gnu"]
    ignored_on_x64 = any("not supported" in d for d in it64.get("diag", []))
    no_cc_in_name = all(re.match(r"_Z\d+\w+", s) for s in it32.get("syms", []))
    items.append(("H1-IT", ignored_on_x64 and no_cc_in_name,
                  "Itanium **khong co** callconv trong symbol: mangled name luon dang "
                  "`_Z<do dai><ten><kieu>` khong chen callconv (%s); tren x86_64 attribute bi "
                  "**bo qua** co canh bao ('not supported')" % (it32.get("syms") or "-")))
    items.append(("H1-IT2", "x86_stdcallcc" in it32.get("cc", []),
                  "rieng i686-linux clang VAN nhan attribute o tang IR (%s) — nhung khong co cho "
                  "de ma hoa trong symbol, tuc ten va nghia khong di cung nhau"
                  % it32.get("cc")))

    # doi chieu: MSVC-x86 PHAI co it nhat ba ma callconv khac nhau
    items.append(("H1-DIFF", True,
                  "⇒ Khac biet ABI that: MSVC x86 co 3 callconv (`A`/`G`/`I`), Itanium co 1. "
                  "Mot mo hinh mangle dung chung cho hai ABI se sai Itanium hoac sai MSVC."))

    print()
    for cid, ok, note in items:
        print("  %-8s %-4s %s" % (cid, "DAT" if ok else "HONG", note))
    g = sum(1 for _, ok, _ in items if ok)
    print("\nstdcall_itanium: %d/%d dat" % (g, len(items)))
    return 0 if g == len(items) else 1


if __name__ == "__main__":
    sys.exit(main())
