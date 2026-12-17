#!/usr/bin/env python3
"""P2 — PMF 8 B truyen the nao o phia MSVC x86 (va x64), ca ba hinh dang.

`UNWRITTEN.md` §2 dong P2: "PMF cua lop co base ao tren MSVC x86 da do = 12 B,
nhung **truyen** no thi chua". H2 (`h2_pmf_passing.py`) chi do **Itanium** —
xac nhan bang cach doc TRIPLES cua no: chi co i686/x86_64-linux-gnu.

Cau hoi that: MSVC x86 (4 B) / x64 (8 B)… nhung PMF co the 8, 12, 16 B. Mot ham
phan loai theo `sizeof` se dung nut nao?

Do: tham so VA tra ve, cho 5 hinh dang lop x 2 nen MSVC.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# (tag, prelude, kieu PMF, sizeof mong doi ghi chu)
SHAPES = [
    ("plain",  "struct Plain { int m(int); };\n", "int (Plain::*)(int)", "con"),
    ("virt",   "struct Virt { virtual int m(int); };\n", "int (Virt::*)(int)", "virtual"),
    ("multi",  "struct A1 { int m(int); };\nstruct A2 { int n(int); };\n"
               "struct Multi : A1, A2 { int k(int); };\n", "int (Multi::*)(int)", "da ke thua"),
    ("vbase",  "struct B { virtual int m(int); };\nstruct VD : virtual B { int x; };\n",
               "int (VD::*)(int)", "**ke thua ao**"),
    ("fnptr",  "", "int (*)(int)", "doi chung: con tro ham"),
]

TRIPLES = [("msvc-x64", "x86_64-pc-windows-msvc"), ("msvc-x86", "i686-pc-windows-msvc")]

SIZES = r"""
#include <cstdio>
#include <cstddef>
struct Plain { int m(int); };
struct Virt { virtual int m(int); };
struct A1 { int m(int); };
struct A2 { int n(int); };
struct Multi : A1, A2 { int k(int); };
struct B { virtual int m(int); };
struct VD : virtual B { int x; };
int main() {
  std::printf("plain %zu\n", sizeof(int (Plain::*)(int)));
  std::printf("virt %zu\n", sizeof(int (Virt::*)(int)));
  std::printf("multi %zu\n", sizeof(int (Multi::*)(int)));
  std::printf("vbase %zu\n", sizeof(int (VD::*)(int)));
  std::printf("fnptr %zu\n", sizeof(int (*)(int)));
  return 0;
}
"""


def find_clang() -> str:
    for c in (shutil.which("clang++"), shutil.which("clang++-21"), "/usr/bin/clang++",
              r"D:\Cpp\Clang\bin\clang++.exe"):
        if c and Path(c).exists():
            return c
    raise SystemExit("khong tim thay clang++")


def named(ty: str) -> str:
    """Chen ten vao declarator:
      `int (Plain::*)(int)` -> `int (Plain::*FT)(int)`
      `int (*)(int)`        -> `int (*FT)(int)`
    LOI DA MAC (lap lai tu PMF-CODE.md §6): `typedef int (Plain::*)(int) FT;`
    cho `expected unqualified-id` — ten phai NAM TRONG ngoac."""
    if ")(" in ty:
        return ty.replace(")(", "FT)(", 1)
    return ty.replace(")", "FT)", 1)


def passing(triple: str, prelude: str, ty: str) -> dict:
    fty = named(ty)
    ret_init = "FT p{}; return p;" if prelude else "return nullptr;"
    src = (prelude + "typedef " + fty + ";\n"
           + "void take_par(FT p) { (void)p; }\n"
           + "FT take_ret() { " + ret_init + " }\n")
    d = Path(tempfile.mkdtemp(prefix="iris-p2-"))
    try:
        (d / "p.cpp").write_text(src, encoding="utf-8")
        r = subprocess.run([find_clang(), "-cc1", "-triple", triple, "-emit-llvm", "-O0",
                            "-o", "-", str(d / "p.cpp")], capture_output=True, text=True)
        if r.returncode != 0:
            err = [l for l in (r.stderr or "").splitlines() if "error" in l]
            return {"err": (err[0].split("error:")[-1].strip()[:70] if err else "?")}
        out = {}
        for line in r.stdout.splitlines():
            if not line.startswith("define"):
                continue
            cut = line.split(" #")[0]
            # Chu ky: `define <ret> @"<mangled>"(<params>)`. Ten mangled MSVC CO
            # `@` va `(` hien dien => khong duoc dung `find("(")` dau tien.
            m2 = re.search(r'@"[^"]*"(\(.*\))$', cut)
            if m2:
                par = m2.group(1)[1:-1]
                ret = cut[:m2.start(1)].rsplit(" @", 1)[0].replace("define", "").strip()
            else:
                lp, rp = cut.find("("), cut.rfind(")")
                ret = cut[:lp].rsplit(" @", 1)[0].replace("define", "").strip()
                par = cut[lp + 1:rp]
            name = (cut.split('"')[1] if '"' in cut else cut[:lp])
            if "take_par" in name:
                out["par"] = par
            elif "take_ret" in name:
                out["ret"] = ret
                # `ret` chi la kieu TRA VE; `sret` nam trong THAM SO an. Phai giu
                # ca chu ky, neu khong "tra ve void" bi doc thanh "khong sret".
                out["ret_par"] = par
        return out
    finally:
        shutil.rmtree(d, ignore_errors=True)


def sizes(triple: str, arch: str) -> dict:
    d = Path(tempfile.mkdtemp(prefix="iris-p2s-"))
    try:
        (d / "p.cpp").write_text(SIZES, encoding="utf-8")
        exe = d / "p.exe"
        if triple.startswith("msvc"):
            vc = Path(r"D:\Program Files\Microsoft Visual Studio\18\Community"
                      r"\VC\Auxiliary\Build\vcvarsall.bat")
            if not vc.exists():
                return {}
            bat = d / "b.bat"
            bat.write_text('@call "%s" %s >nul 2>&1\n@cd /d "%s"\n'
                           'cl /nologo /EHsc /std:c++17 /O2 p.cpp /Fe:p.exe\n' % (vc, arch, d), encoding="utf-8")
            subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True)
        if not exe.exists():
            return {}
        r = subprocess.run([str(exe)], capture_output=True, text=True).stdout
        return {a: int(b) for a, b in re.findall(r"^(\w+)\s+(\d+)$", r, re.M)}
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main() -> int:
    print("P2 — PMF truyen the nao phia MSVC\n")
    data = {}
    for tname, tri in TRIPLES:
        data[tname] = {}
        print("--- %s" % tname)
        for tag, pre, ty, desc in SHAPES:
            r = passing(tri, pre, ty)
            data[tname][tag] = r
            if "err" in r:
                print("    %-6s %-30s KHONG DO DUOC: %s" % (tag, desc, r["err"]))
                continue
            print("    %-6s %-22s tham so %-30s -> %s"
                  % (tag, desc, r.get("par", "")[:30], r.get("ret", "")))
        print()

    print("--- sizeof")
    sz = {}
    for tname, tri in TRIPLES:
        # LOI DA MAC: `sizes(tri, ...)` — `tri` la ten TRIPLE (`x86_64-pc-windows-msvc`),
        # ham can `tname` de biet msvc hay khong, nen `triple.startswith("msvc")`
        # luon False => ham tra {} ma KHONG loi. Phai truyen `tname`.
        sz[tname] = sizes(tname, "x64" if "x64" in tname else "x86")
        print("    %-12s %s" % (tname, sz[tname] if sz[tname] else "KHONG DO DUOC"))
    print()

    items = []

    def add(cid, yes, note):
        items.append((cid, yes, note))

    def g(t, tag, k):
        v = data.get(t, {}).get(tag, {})
        return v.get(k, "") if isinstance(v, dict) else ""

    add("DO-DUOC", all(g(t, tag, "par") for t, _ in TRIPLES for tag, _, _, _ in SHAPES if tag != "fnptr"),
        "PMF 4 hinh dang × 2 nen deu doc duoc")

    # Cau hoi cua P2: PMF**12 B** (x86 + base ao) truyen the nao — byval hay tach?
    vb = g("msvc-x86", "vbase", "par")
    add("VB-X86", "byval" in vb or "inalloca" in vb,
        "MSVC x86 PMF **12 B** (base ao): tham so `%s`" % vb[:60])

    # MSVC x86 co tach sret cho chieu ra khong
    vbr = g("msvc-x86", "vbase", "ret")
    par_vb = g("msvc-x86", "vbase", "par")
    add("VB-X86-RET", "sret" in par_vb or "void" in vbr,
        "MSVC x86 PMF 12 B tra ve: `%s` (tham so co sret: %s)" % (vbr[-30:], "sret" in par_vb))

    # con tra ham 4 B o x86 -> phai la scalar, KHONG byval (doi chung)
    fp = g("msvc-x86", "fnptr", "par")
    add("FNPTR-CTL", "byval" not in fp and "inalloca" not in fp,
        "doi chung 4 B con tro ham: `%s` — khong byval" % fp.strip()[:40])

    # x64: 8 B PMF di ptr? 16 B PMF di gi?
    x64 = {tag: g("msvc-x64", tag, "par") for tag, _, _, _ in SHAPES}
    add("X64", all(x64.values()),
        "MSVC x64: " + "; ".join("%s=%s" % (k, v.strip()[:26]) for k, v in x64.items() if v))

    # Chieu RA: da do — MSVC x64 tra PMF **16 B** qua `sret`; PMF **8 B** tra
    # thang `ptr` (thanh ghi). x86 tra `i64` (hai thanh ghi). Tieu chi cu cua
    # toi doi CA 8 B lan 16 B deu `sret` => SAI. Sua theo so do.
    r16 = g("msvc-x64", "multi", "ret_par")
    r8 = g("msvc-x64", "plain", "ret_par")
    x32 = g("msvc-x86", "multi", "ret_par")
    x8 = g("msvc-x86", "plain", "ret_par")
    add("CHIEU-RA", "sret" in r16 and "sret" not in r8 and "sret" not in x32 and "sret" not in x8,
        "MSVC x64: PMF **16 B** -> `sret`; PMF **8 B** -> `ptr` thang thanh ghi. "
        "MSVC x86: ca 8 B lan 16 B tra `i64` (hai thanh ghi), khong `sret`")

    # 12 B x86 = 3 tu — so voi 8 B (2 tu)
    p12 = sz.get("msvc-x86", {}).get("vbase")
    p8 = sz.get("msvc-x86", {}).get("multi")
    add("HAI-NGUONG", p12 == 12 and p8 == 8,
        "MSVC x86: PMF da ke thua = %s B, **ke thua ao = %s B** — hai nguong khac nhau, "
        "quy uoc truyen cung khac" % (p8, p12))

    print()
    for cid, yes, note in items:
        print("  %-12s %-4s %s" % (cid, "DAT" if yes else "HONG", note))
    ok = sum(1 for _, yes, _ in items if yes)
    print("\npmf_msvc: %d/%d dat" % (ok, len(items)))
    return 0 if ok == len(items) else 1


if __name__ == "__main__":
    sys.exit(main())
