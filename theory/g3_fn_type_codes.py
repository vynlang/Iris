#!/usr/bin/env python3
"""G3/G9 — ma kieu HAM trong mangling (`void(*)(int)`), ca bon nen.

`TEMPLATE-MANGLING.md` §2A phu 12 kieu scalar; `ABI-SYMBOLS.md` G3 phu `T*`/`T&`.
**Kieu ham chua co ma** — do la lo hong that cua G9, khong phai "khong ai can".

Vi sao quan trong: `std::function<Sig>` mang `Sig` = **kieu ham** trong ten. Muon
`import cpp <functional>` voi `cpp::std::function<void(int)>`, Vyn phai phat ra
`_ZNSt8functionIFviEE...` — tuc phai co ma kieu ham.

Hai dang mangled KHAC NHAU:
  (a) THAM SO      — kieu ham "decay" thanh con tro
  (b) DOI SO TMPL  — kieu ham giu nguyen (`FviE` / `$$A6A`)

Cach do: MOT kieu / MOT file (bai hoc P4). Dang tham so dung `typedef` vi
`void(*)(int) a` la ABSTRACT DECLARATOR roi moi den ten — cu phap sai (loi that
gap: "variable has incomplete type 'void'", thong bao gay hieu nham).
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# (nhan, dang, kieu C++)
CASES = [
    ("P0",  "ptr",  "void(*)(void)"),
    ("P1",  "ptr",  "void(*)(int)"),
    ("P2",  "ptr",  "int(*)(char, double)"),
    ("PV",  "ptr",  "void(*)(int, ...)"),
    ("PP",  "ptr",  "void(**)(int)"),
    ("PR",  "ptr",  "void(&)(int)"),
    ("PMF", "ptr",  "void (C::*)(int)"),
    ("T0",  "tmpl", "void(void)"),
    ("T1",  "tmpl", "void(int)"),
    ("T2",  "tmpl", "int(char, double)"),
    ("TV",  "tmpl", "void(int, ...)"),
    ("TP",  "tmpl", "void(*)(int)"),
    ("TR",  "tmpl", "void(&)(int)"),
]

TRIPLES = [("itanium-x64", "x86_64-pc-linux-gnu"),
           ("itanium-x86", "i686-pc-linux-gnu"),
           ("msvc-x64", "x86_64-pc-windows-msvc"),
           ("msvc-x86", "i686-pc-windows-msvc")]

CLS = "struct C { void m(int); };\n"


def find_clang() -> str:
    for c in (shutil.which("clang++"), shutil.which("clang++-21"), "/usr/bin/clang++",
              r"D:\Cpp\Clang\bin\clang++.exe"):
        if c and Path(c).exists():
            return c
    raise SystemExit("khong tim thay clang++ — khong do duoc")


def one(triple: str, kind: str, ty: str) -> str:
    """Mot file, mot ham. Tra ve ten mangled DAU TIEN — khong loc ten nen khong gan nham."""
    if kind == "ptr":
        # `typedef void(*)(void) FT;` SAI: abstract declarator roi moi den ten.
        # Ten phai nam TRONG ngoac: `void(*FT)(void)`. Chen truoc `)(` dau tien.
        named = ty.replace(")(", "FT)(", 1)
        src = CLS + ("typedef %s;\nvoid probe(FT a) { (void)a; }\n" % named)
    else:
        src = CLS + ("template <class T> void probe() {}\ntemplate void probe<%s>();\n" % ty)
    d = Path(tempfile.mkdtemp(prefix="iris-g3-"))
    try:
        (d / "p.cpp").write_text(src, encoding="utf-8")
        r = subprocess.run([find_clang(), "-cc1", "-triple", triple, "-emit-llvm", "-O0",
                            "-o", "-", str(d / "p.cpp")], capture_output=True, text=True)
        if r.returncode != 0:
            err = [l for l in (r.stderr or "").splitlines() if "error" in l]
            return "LOI: " + (err[0].split("error:")[-1].strip()[:60] if err else "?")
        for line in r.stdout.splitlines():
            if line.startswith("define"):
                m = re.search(r'@"([^"]+)"|@(\S+?)\(', line)
                if m:
                    return (m.group(1) or m.group(2)).strip('"')
        return "(khong co define)"
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main() -> int:
    print("G3/G9 — ma kieu HAM trong mangling\n")
    data = {}
    for tname, tri in TRIPLES:
        data[tname] = {}
        print("--- %s" % tname)
        for tag, kind, ty in CASES:
            s = one(tri, kind, ty)
            data[tname][tag] = s
            print("    %-4s [%-4s] %-20s -> %s" % (tag, kind, ty, s))
        print()

    def g(t, tag):
        return data.get(t, {}).get(tag) or ""

    # Tach phan MA KIEU HAM ra khoi ten mangled, de bang vang doc duoc.
    def it_code(sym: str) -> str:
        # Bat ca tien to P (con tro), R (tham chieu), A (mang) truoc `F`.
        m = re.search(r"([PRA]{0,2}[KVrO]?F[a-z]+E)", sym)
        return m.group(1) if m else "?"

    def ms_code(sym: str) -> str:
        # Dang: `$$A6AXXZ` (khong co `@Z`), `$$A6AXH@Z`, `P6AXH@Z`, `A6AXH@Z`.
        m = re.search(r"(\$\$A6A[^@]+(?:@Z)?|P6A[^@]+(?:@Z)?|P8A[^@]+(?:@Z)?"
                      r"|A6A[^@]+(?:@Z)?)", sym)
        return m.group(1) if m else "?"

    print("| Dang | C++ | Itanium | ma It | MSVC | ma MSVC |")
    print("|---|---|---|---|---|---|")
    for tag, kind, ty in CASES:
        print("| %s | `%s` | `%s` | `%s` | `%s` | `%s` |"
              % (kind, ty, g("itanium-x64", tag), it_code(g("itanium-x64", tag)),
                 g("msvc-x64", tag), ms_code(g("msvc-x64", tag))))
    print()

    items = []

    def add(cid, ok, note):
        items.append((cid, ok, note))

    # ---- Itanium: kieu ham = F <ret> <params> E
    add("IT-FN", g("itanium-x64", "T1").endswith("IFviEEvv"),
        "Itanium kieu ham `void(int)` = **`FviE`** (`F` + `v` + `i` + `E`)")
    add("IT-RET", "FicdE" in g("itanium-x64", "T2"),
        "Itanium `int(char,double)` = **`FicdE`** — tra ve TRUOC tham so")
    add("IT-PTR", "PFviE" in g("itanium-x64", "P1"),
        "Itanium con tro ham `void(*)(int)` = `%s` (co `PFviE`)" % g("itanium-x64", "P1"))
    add("IT-VAR", "FvizE" in g("itanium-x64", "TV"),
        "Itanium variadic = **`FvizE`** (`z` = `...`) — `%s`" % g("itanium-x64", "TV"))
    add("IT-REF", "RFviE" in g("itanium-x64", "TR"),
        "Itanium tham chieu kieu ham = **`RFviE`** — `%s`" % g("itanium-x64", "TR"))

    # ---- MSVC: con tro ham = P6A + callconv + ret + params + @Z
    add("MS-PTR", "P6A" in g("msvc-x64", "P1"),
        "MSVC con tro ham = **`P6A`** + callconv + ret + params + `@Z`: hien `%s`"
        % ms_code(g("msvc-x64", "P1")))
    add("MS-FN", "$$A6A" in g("msvc-x64", "T1"),
        "MSVC kieu ham o doi so tmpl = **`$$A6A...`**: `%s`" % ms_code(g("msvc-x64", "T1")))
    add("MS-VOID", "$$A6AXXZ" in g("msvc-x64", "T0"),
        "MSVC `void(void)` = **`$$A6AXXZ`** (`X` = tra ve void, `X` = khong tham so)")

    # ---- hai dang KHAC nhau: kieu ham o tham so vs o doi so tmpl
    diffs = [t for t in ("T1", "TP", "TR")
             if g("itanium-x64", t) and g("msvc-x64", t)
             and "LOI" not in g("msvc-x64", t)]
    add("DANG-KHAC", all("$" in g("msvc-x64", t) for t in ("T1", "TP")) and
        g("msvc-x64", "T1") != g("msvc-x64", "TP"),
        "MSVC: kieu ham `void(int)` -> `$$A6AXH@Z`, con tro `void(*)(int)` -> `P6AXH@Z` "
        "— **khac tien to**, khong dung chung ma")

    # ---- bon nen: ma kieu ham giong nhau (khac phan callconv neu co)
    it86 = it_code(g("itanium-x86", "T1")) == it_code(g("itanium-x64", "T1"))
    ms86 = ms_code(g("msvc-x86", "T1")) == ms_code(g("msvc-x64", "T1"))
    add("X86-X64", it86 and ms86,  # chi cho con tro TRAN — xem MS-PP
        "ma kieu ham giong nhau giua x86/x64: Itanium `%s` vs `%s`; MSVC `%s` vs `%s`"
        % (it_code(g("itanium-x86", "T1")), it_code(g("itanium-x64", "T1")),
           ms_code(g("msvc-x86", "T1")), ms_code(g("msvc-x64", "T1"))))

    # ---- con tro TOI con tro ham: MSVC x64 chen `E` (__ptr64), x86 khong
    add("MS-PP", "PEA" in g("msvc-x64", "PP") and "PAP6A" in g("msvc-x86", "PP"),
        "MSVC con tro-toi-con-tro x64 = `PEA...`, x86 = `PA...` (x64 chen `E` = __ptr64) "
        "— `%s` vs `%s`" % (g("msvc-x64", "PP"), g("msvc-x86", "PP")))

    # ---- PMF: doan callconv KHAC nhau giua x86 va x64 (chua giai ma o day)
    add("MS-PMF", g("msvc-x64", "PMF") != g("msvc-x86", "PMF"),
        "MSVC PMF `void(C::*)(int)` x64 = `%s`, x86 = `%s` — doan callconv khac; "
        "H2 chi do TRUYEN PMF, chua giai ma ma kieu nay"
        % (g("msvc-x64", "PMF"), g("msvc-x86", "PMF")))

    # ---- khong con dong nao loi
    bad = [(t, tag) for t in data for tag, _, _ in CASES
           if not data[t][tag] or "LOI" in data[t][tag] or data[t][tag].startswith("(")]
    add("KHONG-LOI", not bad, "ca 13 kieu × 4 nen deu bien dich va co symbol (%d loi)"
        % len(bad))

    print()
    for cid, ok, note in items:
        print("  %-11s %-4s %s" % (cid, "DAT" if ok else "HONG", note))
    gg = sum(1 for _, ok, _ in items if ok)
    print("\nfn_type_codes: %d/%d dat" % (gg, len(items)))
    return 0 if gg == len(items) else 1


if __name__ == "__main__":
    sys.exit(main())
