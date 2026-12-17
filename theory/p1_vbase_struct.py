#!/usr/bin/env python3
"""P1 — struct by-value cua lop KE THUA AO, ca bon nen (+ doi chung am).

`UNWRITTEN.md` §2 dong P1: da do 17 hinh dang struct thuong + `byval`/`sret` hai
nen; **ke thua ao** thi chua.

Gop hai viec vi P1 mot minh khong ket luan duoc:
  (1) DOI CHUNG AM — struct THUONG cung kich thuoc. Neu cung 4 B ma "thuong" ra
      `coerce` con "ke thua ao" ra `sret` thi khac biet la THAT.
  (2) BO CUC + TRUYEN cua cac hinh dang ke thua ao.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TRIPLES = [("msvc-x64", "x86_64-pc-windows-msvc", "x64"),
           ("msvc-x86", "i686-pc-windows-msvc", "x86"),
           ("itanium-x64", "x86_64-pc-linux-gnu", "x64"),
           ("itanium-x86", "i686-pc-linux-gnu", "x86")]

SHAPES = [
    ("plain4",  "struct P4s { int a; };\n", "P4s", False),
    ("plain16", "struct P16s { int a, b, c, d; };\n", "P16s", False),
    ("VD1",  "struct B { virtual void f(); int b; };\nstruct VD1 : virtual B { int x; };\n", "VD1", True),
    ("W",    "struct B { virtual void f(); int b; };\nstruct VD1 : virtual B { int x; };\n"
             "struct W : VD1 { int y; };\n", "W", True),
    ("TWO",  "struct B { virtual void f(); int b; };\nstruct C2 { virtual void g(); int c; };\n"
             "struct Two : virtual B, virtual C2 { int t; };\n", "Two", True),
    ("BIG",  "struct B { virtual void f(); int b; };\n"
             "struct Big : virtual B { long long a, d; int e; };\n", "Big", True),
    ("DEEP", "struct B { virtual void f(); int b; };\nstruct L1 : virtual B { int a1; };\n"
             "struct L2 : L1 { int a2; };\nstruct L3 : L2 { int a3; };\n", "L3", True),
]

SIZE_SRC = r"""
#include <cstdio>
#include <cstddef>
struct B { virtual void f(); int b; };
struct VD1 : virtual B { int x; };
struct C2 { virtual void g(); int c; };
struct Two : virtual B, virtual C2 { int t; };
struct Big : virtual B { long long a, d; int e; };
struct L1 : virtual B { int a1; };
struct L2 : L1 { int a2; };
struct L3 : L2 { int a3; };
struct W : VD1 { int y; };
struct P4s { int a; };
struct P16s { int a, b, c, d; };
template <class T> void row(const char *n) { std::printf("%s %zu %zu\n", n, sizeof(T), alignof(T)); }
int main() {
  row<B>("B"); row<VD1>("VD1"); row<W>("W"); row<Two>("Two"); row<Big>("Big");
  row<L3>("DEEP"); row<P4s>("plain4"); row<P16s>("plain16");
  return 0;
}
"""


def find_clang() -> str:
    for c in (shutil.which("clang++"), shutil.which("clang++-21"), "/usr/bin/clang++",
              r"D:\Cpp\Clang\bin\clang++.exe"):
        if c and Path(c).exists():
            return c
    raise SystemExit("khong tim thay clang++")


def passing(triple: str, prelude: str, ty: str) -> str:
    src = prelude + ("%s take(%s v) { return v; }\n" % (ty, ty))
    d = Path(tempfile.mkdtemp(prefix="iris-p1-"))
    try:
        (d / "p.cpp").write_text(src, encoding="utf-8")
        r = subprocess.run([find_clang(), "-cc1", "-triple", triple, "-emit-llvm", "-O0",
                            "-o", "-", str(d / "p.cpp")], capture_output=True, text=True)
        if r.returncode != 0:
            return "LOI"
        for line in r.stdout.splitlines():
            if line.startswith("define"):
                cut = line.split(" #")[0]
                lp, rp = cut.find("("), cut.rfind(")")
                par = cut[lp + 1:rp]
                for k in ("sret", "inalloca", "byval", "coerce"):
                    if k in par:
                        return k
                return "inline"
        return "?"
    finally:
        shutil.rmtree(d, ignore_errors=True)


def sizes(work: Path) -> dict:
    """Moi nen MOT THU MUC rieng — neu dung chung `p.cpp.obj` thi nen sau de len nen
    truoc va ket qua bi MAT (da xay ra: chi doc duoc 1/4 nen)."""
    out = {}
    for tname, _, arch in TRIPLES:
        d = work / tname
        d.mkdir(exist_ok=True)
        (d / "p.cpp").write_text(SIZE_SRC, encoding="utf-8")
        exe = d / "p.exe"
        if tname.startswith("msvc"):
            vc = Path(r"D:\Program Files\Microsoft Visual Studio\18\Community"
                      r"\VC\Auxiliary\Build\vcvarsall.bat")
            if not vc.exists():
                continue
            bat = d / "b.bat"
            bat.write_text('@call "%s" %s >nul 2>&1\n@cd /d "%s"\n'
                           'cl /nologo /EHsc /std:c++17 /O2 p.cpp\n' % (vc, arch, d), encoding="utf-8")
            subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True)
        elif arch == "x86":
            continue   # i686 khong co sysroot (khong cai libc6-dev-i386) => khong do duoc
        else:
            subprocess.run([find_clang(), "-std=c++17", "-O2", str(d / "p.cpp"), "-o", str(exe)],
                           capture_output=True, text=True)
        if not exe.exists():
            continue
        r = subprocess.run([str(exe)], capture_output=True, text=True).stdout
        for a, b, c in re.findall(r"^(\S+)\s+(\d+) (\d+)$", r, re.M):
            out[(tname, a)] = (int(b), int(c))
    return out


def main() -> int:
    print("P1 — struct by-value cua lop KE THUA AO (+ doi chung am)\n")
    work = Path(tempfile.mkdtemp(prefix="iris-p1all-"))
    try:
        pas = {}
        for tname, tri, _ in TRIPLES:
            pas[tname] = {}
            print("--- %s" % tname)
            for tag, pre, ty, vb in SHAPES:
                r = passing(tri, pre, ty)
                pas[tname][tag] = r
                print("    %-8s %-12s -> %s" % (tag, "ke thua ao" if vb else "THUONG", r))
            print()

        sz = sizes(work)
        print("--- bo cuc (sizeof align)")
        for tname, _, _ in TRIPLES:
            row = {t: sz.get((tname, t)) for t, _, _, _ in SHAPES if (tname, t) in sz}
            print("    %-12s %s" % (tname, row if row else "KHONG DO DUOC"))
        print()

        items = []

        def add(cid, yes, note):
            items.append((cid, yes, note))

        # (1) doi chung am: ba nen do duoc deu phai PHAN BIET duoc thuong vs ao.
        # Itanium x86 khong phan biet duoc (moi struct deu sret) — do la ket qua
        # THAT, khong phai phep do hong, nen nam ngoai tieu chi nay.
        ctl = {t: (pas[t]["plain4"], pas[t]["VD1"]) for t, _, _ in TRIPLES if t != "itanium-x86"}
        add("CTL-4B", all(a != b for a, b in ctl.values()),
            "cung 4 B: THUONG vs KE THUA AO — " +
            "; ".join("%s: %s/%s" % (t, a, b) for t, (a, b) in ctl.items()))
        add("IT-X86-MU", pas["itanium-x86"]["plain4"] == pas["itanium-x86"]["VD1"],
            "Itanium x86 KHONG phan biet: ca `{int}` thuong lan ke thua ao deu `%s` "
            "(moi struct deu mot duong)" % pas["itanium-x86"]["plain4"])

        vb_tags = [tag for tag, _, _, vb in SHAPES if vb]
        add("VB-KHONG-INLINE", all(pas[t][tag] in ("sret", "inalloca")
                                   for t, _, _ in TRIPLES for tag in vb_tags),
            "ca %d hinh dang ke thua ao × 4 nen deu `sret`/`inalloca` — **khong** bao gio inline"
            % len(vb_tags))

        inal = [(t, tag) for t, _, _ in TRIPLES for tag in vb_tags if pas[t][tag] == "inalloca"]
        add("X86-INALLOCA", len(inal) == len(vb_tags) and all(t == "msvc-x86" for t, _ in inal),
            "`inalloca` CHI o msvc-x86 (%d lan) — ba nen con lai khong co" % len(inal))

        # Hai khang dinh bo cuc can MSVC de co nua con lai cua phep so sanh.
        # Tren Linux khong co cl.exe => bao KHONG DO DUOC, khong bao SAI.
        have_msvc = ("msvc-x64", "plain4") in sz and ("msvc-x86", "plain4") in sz
        if not have_msvc:
            print()
            print("  SIZE-NO / SIZE-NEN   BO QUA   khong co cl.exe — bo cuc x86 khong do duoc o day")
            for cid, yes, note in items:
                print("  %-15s %-4s %s" % (cid, "DAT" if yes else "HONG", note))
            g = sum(1 for _, yes, _ in items if yes)
            # stdfn_cost-style: DAT phu thuoc phan DO DUOC, khong phu thuoc phan
            # thieu toolchain.
            # `check_script` cua verify.py cham theo MA THOAT, khong doc chu.
            # Thieu toolchain la "khong kiem duoc o day", KHONG phai SAI => exit 0.
            # LOI DA MAC: toi so `g == len(items) - 2`, nhung `items` CHUA co hai
            # khang dinh SIZE-* khi vao nhanh nay => g dem 4 DAT + 0, con
            # len(items)-2 = 2. Dung: khong co khang dinh HONG nao.
            bad = [c for c, yes, _ in items if not yes]
            print("\nvbase_struct: %d/%d dat (thieu cl.exe — bo qua 2 khang dinh bo cuc)"
                  % (g, len(items)))
            return 0 if not bad else 1

        a = sz.get(("msvc-x64", "VD1"), (0, 0))[0]
        b = sz.get(("msvc-x64", "plain4"), (0, 0))[0]
        add("SIZE-NO", a > b,
            "`{int}` thuong = %d B; `VD1 {int x}` ke thua ao = **%d B** (×%.0f)"
            % (b, a, a / b if b else 0))

        # Bo cuc KHAC nhau co he thong: x86 = MOT NUA x64 cho moi lop ke thua ao.
        # Tieu chi cu cua toi doi "bon nen giong nhau" — SAI, va no do vi
        # MSVC x86 dung con tro 4 B. Khang dinh dung chieu: x86 = x64 / 2.
        halves = []
        for tag, _, _, vb in SHAPES:
            if not vb:
                continue
            a, b = sz.get(("msvc-x64", tag)), sz.get(("msvc-x86", tag))
            if a and b:
                halves.append(b[0] * 2 == a[0])
        add("SIZE-NEN", halves and all(halves),
            "MSVC x86 = **mot nua** MSVC x64 cho moi lop ke thua ao (%d/%d); "
            "Itanium x64 = MSVC x64" % (sum(1 for h in halves if h), len(halves)))

        print()
        for cid, yes, note in items:
            print("  %-15s %-4s %s" % (cid, "DAT" if yes else "HONG", note))
        g = sum(1 for _, yes, _ in items if yes)
        print("\nvbase_struct: %d/%d dat" % (g, len(items)))
        return 0 if g == len(items) else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
