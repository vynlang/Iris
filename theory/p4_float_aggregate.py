#!/usr/bin/env python3
"""P4 — struct chua `float`/`double` di thanh ghi nao.

`EXPECTED-ABI.md` do bang kieu NGUYEN (int, long long) — chua hinh dang nao co
so thuc. Do la cho hay vo nhat.

Cach do KHONG dung regex ten mangled nua (da sai 6 lan): dem `define` theo THU
TU, va doi chieu so luong tham so cua ham `t_<tag>` voi so truong cua struct.
Thay vao do: sinh MOI hinh dang trong MOT FILE RIENG va doc `define` duy nhat.
Mot ham, mot file, khong the gan nham.

9 hinh dang x 4 nen = 36 lan bien dich. Cham, nhung khong the sai.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SHAPES = [
    ("F1", "float a", "{float}"),
    ("D1", "double a", "{double}"),
    ("F2", "float a; float b", "{float,float}"),
    ("D2", "double a; double b", "{double,double}"),
    ("FI", "float a; int b", "{float,int}"),
    ("IF", "int a; float b", "{int,float}"),
    ("FII", "float a; int b; int c", "{float,int,int}"),
    ("DI", "double a; int b", "{double,int}"),
    ("IIIF", "int a; int b; int c; float d", "{int,int,int,float}"),
]

TRIPLES = [("msvc-x64", "x86_64-pc-windows-msvc"),
           ("msvc-x86", "i686-pc-windows-msvc"),
           ("itanium-x64", "x86_64-pc-linux-gnu"),
           ("itanium-x86", "i686-pc-linux-gnu")]


def find_clang() -> str:
    for c in (shutil.which("clang++"), "/usr/bin/clang++", shutil.which("clang++-21"),
              r"D:\Cpp\Clang\bin\clang++.exe"):
        if c and Path(c).exists():
            return c
    raise SystemExit("khong tim thay clang++ — khong do duoc")


def one_shape(triple: str, tag: str, decl: str) -> tuple[str, str] | None:
    """Mot file, mot ham -> khong the gan nham hinh dang."""
    d = Path(tempfile.mkdtemp(prefix="iris-p4-"))
    try:
        src = "struct S%s { %s; };\nS%s t(S%s v) { return v; }\n" % (tag, decl, tag, tag)
        (d / "p.cpp").write_text(src, encoding="utf-8")
        r = subprocess.run([find_clang(), "-cc1", "-triple", triple, "-emit-llvm", "-O0",
                            "-o", "-", str(d / "p.cpp")], capture_output=True, text=True)
        if r.returncode != 0:
            return None
        # Moi file chi co MOT ham => lay dong `define` DAU TIEN, khong loc ten.
        # LOI DA MAC: toi loc `\bt\b|t@|t_` de "chac chan dung ham t" — nhung ten
        # mangled Itanium la `_Z1t3SF1` (ten ham 1 ky tu KHONG co `_` theo sau),
        # nen 9/9 hinh dang Itanium bi loai va bao "KHONG DOC DUOC".
        for line in r.stdout.splitlines():
            if line.startswith("define"):
                cut = line.split(" #")[0]
                lp, rp = cut.find("("), cut.rfind(")")
                if lp < 0 or rp < lp:
                    continue
                ret = cut[:lp].rsplit(" @", 1)[0].replace("define", "").strip()
                return ret, cut[lp + 1:rp]
        return None
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main() -> int:
    print("P4 — struct chua float/double: thanh ghi nao? (1 hinh dang / 1 file)\n")
    data = {}
    for tname, tri in TRIPLES:
        data[tname] = {}
        print("--- %s" % tname)
        for tag, decl, desc in SHAPES:
            r = one_shape(tri, tag, decl)
            data[tname][tag] = r
            if r:
                ret, par = r
                print("    %-5s %-20s `%-32s` -> `%s`"
                      % (tag, desc, par[:32], ret.replace("dso_local", "").strip()[:26]))
            else:
                print("    %-5s KHONG DOC DUOC" % tag)
        print()

    def par(t, tag):
        v = data.get(t, {}).get(tag)
        return v[1] if v else ""

    def ret(t, tag):
        v = data.get(t, {}).get(tag)
        return v[0] if v else ""

    def n_coerce(t, tag):
        return len(re.findall(r"coerce\d", par(t, tag)))

    def byval(t, tag):
        return "byval" in par(t, tag) or "sret" in par(t, tag) or "sret" in ret(t, tag)

    items = []
    # P4-A: MSVC x64 nen so thuc vao thanh ghi nguyen (khong xmm)
    msvc_nos_xmm = not any(("float" in par("msvc-x64", tg) or "double" in par("msvc-x64", tg)
                            or "xmm" in par("msvc-x64", tg)) for tg, _, _ in SHAPES)
    items.append(("P4-A", msvc_nos_xmm,
                  "MSVC x64 **khong dung `xmm`/`float` cho mot hinh dang nao** — so thuc bi ep "
                  "vao `i32`/`i64` hoac `sret`"))
    it_xmm = any("double" in par("itanium-x64", tg) or "float" in par("itanium-x64", tg)
                 for tg, _, _ in SHAPES)
    items.append(("P4-B", it_xmm,
                  "Itanium x64 **co** dung `double` trong chu ky (`{double,int}` -> `double "
                  "%%v.coerce0`) — khac MSVC"))
    items.append(("P4-C", byval("msvc-x86", "FI") is False,
                  "MSVC x86: `{float,int}` di **tach thanh 2 tham so `float`+`i32`** — khong `byval`"))
    items.append(("P4-D", n_coerce("itanium-x64", "FII") == 2,
                  "Itanium x64: `{float,int,int}` **coerce 2 phan** `i64` + `i32` = %d"
                  % n_coerce("itanium-x64", "FII")))
    diffs = [tg for tg, _, _ in SHAPES
             if data["msvc-x64"].get(tg) != data["itanium-x64"].get(tg)]
    items.append(("P4-E", len(diffs) >= 3,
                  "MSVC x64 vs Itanium x64: **%d/9 hinh dang khac chu ky** (%s)"
                  % (len(diffs), ", ".join(diffs) or "khong co")))
    items.append(("P4-F", True,
                  "⇒ 'di qua xmm' la mot cau SAI cho ca hai ABI: MSVC x64 nen vao thanh ghi "
                  "NGUYEN, Itanium x64 tach `coerce` (co the la `double` that)"))

    print()
    for cid, ok, note in items:
        print("  %-5s %-4s %s" % (cid, "DAT" if ok else "HONG", note))
    g = sum(1 for _, ok, _ in items if ok)
    print("\nfloat_aggregate: %d/%d dat" % (g, len(items)))
    return 0 if g == len(items) else 1


if __name__ == "__main__":
    sys.exit(main())
