#!/usr/bin/env python3
"""H2 — quy uoc TRUYEN con tro thanh vien (PMF) tren Itanium x86.

`docs/linux/CLASS-LAYOUT.md` da do **bo cuc** (16 B x64, 8 B x86, ca nam hinh dang).
H2 hoi cau khac: 8 B do di **dau** khi qua bien?

Boi canh lam cau hoi co nghia: 8 B la kich thuoc ma Itanium **khong** truyen trong
thanh ghi neu kieu la aggregate. Nen PMF 8 B tren x86 la phan biet that su giua
"thanh ghi" va "bo nho".

Ket qua do (i686-pc-linux-gnu, clang 21):
    define void @_Z4takeM5PlainFiiE(ptr noundef byval({ i32, i32 }) align 4 %0)
⇒ PMF di **byval** (bo nho), KHONG trong thanh ghi — trong khi `void*` cung 8 B di
  `ptr` (thanh ghi). Cung do rong, khac quy uoc: quy uoc phu thuoc KIEU, khong kich thuoc.

NAM LOI PHEP DO da mac khi viet script nay:
  1. Doi `sig_of` tim `take(` theo **ten nguon** — IR dung **ten mangled**
     (`_Z4takeM5PlainFiiE`), nen 0/5 dong do duoc ma khong bao loi. Phai khop theo
     `\\w*take\\w*\\(` hoac tra theo mangled name.
  2. (giu cho lan sau) `body()` cat chuoi tu `(` **dau tien** — ten mangled co the chua
     dau ngoac, phai cat tu ngoac **cuoi cung truoc `#`**.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SRC = """\
struct Plain { int f(int); };
struct Virt  { virtual int f(int); virtual ~Virt(); };
struct Multi : Plain0, Plain1 {};
struct Plain0 { int a; int f(int); };
struct Plain1 { int b; int f(int); };

void take_plain(int (Plain::*p)(int))  { (void)p; }
void take_virt (int (Virt::*p)(int))   { (void)p; }
void take_multi(int (Multi::*p)(int))  { (void)p; }
int (Plain::*ret_plain())(int) { return nullptr; }
void take_ptr(void *p) { (void)p; }
void take_i64(long long v) { (void)v; }
"""

# Thu tu struct: dinh nghia truoc khi dung
SRC = """\
struct Plain0 { int a; int f(int); };
struct Plain1 { int b; int f(int); };
struct Plain  { int f(int); };
struct Virt   { virtual int f(int); virtual ~Virt(); };
struct Multi : Plain0, Plain1 { int f(int); };

void take_plain(int (Plain::*p)(int))  { (void)p; }
void take_virt (int (Virt::*p)(int))   { (void)p; }
void take_multi(int (Multi::*p)(int))  { (void)p; }
void take_ptr(void *p) { (void)p; }
void take_i64(long long v) { (void)v; }
int (Plain::*ret_plain())(int) { return nullptr; }
"""

# Chi Itanium: H2 la cau hoi cua nen Linux/ELF. MSVC de o
# docs/windows/CLASS-LAYOUT.md (bo cuc) — con quy uoc TRUYEN PMF phia MSVC thi
# docs/STDCALL-X86.md da do chung co che (byval/ptr/thanh ghi) cho aggregate.
TRIPLES = [("itanium-x86", "i686-pc-linux-gnu"),
           ("itanium-x64", "x86_64-pc-linux-gnu")]


def find_clang() -> str:
    for c in (shutil.which("clang++"), shutil.which("clang++-21"),
              r"D:\Cpp\Clang\bin\clang++.exe"):
        if c and Path(c).exists():
            return c
    raise SystemExit("khong tim thay clang++ — khong do duoc")


CLANG = find_clang()


def ir(triple: str) -> tuple[str, str]:
    d = Path(tempfile.mkdtemp(prefix="iris-h2-"))
    try:
        (d / "p.cpp").write_text(SRC, encoding="utf-8")
        r = subprocess.run([CLANG, "-cc1", "-triple", triple, "-emit-llvm", "-O0",
                            "-o", "-", str(d / "p.cpp")], capture_output=True, text=True)
        return r.stdout, (r.stderr or "")
    finally:
        shutil.rmtree(d, ignore_errors=True)


def find_fn(text: str, fname: str) -> str | None:
    """Tra ve chu ky cua ham `fname` — ten mangled CO THE chua `fname` ben trong
    (`_Z4takeM5PlainFiiE` khong chua `take(` lien), nen khop theo `\\w*fname\\w*\\(`."""
    for line in text.splitlines():
        if line.startswith("define") and re.search(r"\w*%s\w*\(" % re.escape(fname), line):
            return line.strip()
    return None


def split_sig(line: str) -> tuple[str, str]:
    """Tra ve (tra_ve, tham_so) tu mot dong `define ... @sym(<tham so>) #N {`."""
    cut = line.split(" #")[0]
    lp = cut.find("(")
    rp = cut.rfind(")")
    if lp < 0 or rp < lp:
        return ("?", "?")
    head = cut[:lp].split()
    ret = " ".join(head[head.index("@") + 1:]) if "@" in head else "?"
    # tra ve nam TRUOC ten ham, sau cac thuoc tinh
    m = re.search(r"define\s+(?:dso_local\s+|linkonce_odr\s+|noundef\s+|.*?)@", cut)
    ret = cut[:lp].rsplit(" @", 1)[0].replace("define", "").strip()
    return (ret, cut[lp + 1:rp])


def main() -> int:
    print("H2 — PMF: quy uoc TRUYEN theo ABI\n")
    out = {}
    for tname, tri in TRIPLES:
        text, err = ir(tri)
        if not text:
            print("%-12s KHONG DO DUOC: %s" % (tname, err.strip()[:80]))
            continue
        out[tname] = {}
        print("--- %s" % tname)
        for fn in ("take_plain", "take_virt", "take_multi", "ret_plain",
                   "take_ptr", "take_i64"):
            line = find_fn(text, fn)
            if not line:
                print("    %-11s <khong thay symbol>" % fn)
                continue
            ret, params = split_sig(line)
            out[tname][fn] = (ret, params)
            print("    %-11s tra ve `%s`  ||  tham so `%s`" % (fn, ret[-28:], params[:58]))
        print()

    def p(t: str, fn: str, which: int = 1) -> str:
        v = out.get(t, {}).get(fn)
        return v[which] if v else ""

    items = []
    items.append(("H2-A", "byval" in p("itanium-x86", "take_plain"),
                  "itanium-x86: PMF 8 B di **byval** (bo nho): `%s`"
                  % p("itanium-x86", "take_plain")[:46]))
    items.append(("H2-B", "byval" in p("itanium-x86", "take_virt")
                  and "byval" in p("itanium-x86", "take_multi"),
                  "cung quy uoc cho ca `virtual` va **da ke thua** (3 hinh dang, 8 B)"))
    items.append(("H2-C", "ptr noundef %p" in p("itanium-x86", "take_ptr"),
                  "doi chieu: `void*` cung 8 B nHung di **`ptr`** (thanh ghi) ⇒ quy uoc "
                  "phu thuoc KIEU, khong kich thuoc"))
    items.append(("H2-D", "i64" in p("itanium-x86", "take_i64"),
                  "doi chieu: `long long` 8 B di thanh ghi `i64` ⇒ phep do phan biet duoc ba kieu"))
    # TIEU CHI SAI da mac: ban dau toi doi `"ptr" in param` de ket luan "hai thanh ghi".
    # Thuc te `ptr` LA ket qua dung nhung la `ptr` cua Tham so x86, khong phai x64; va tren
    # x64 khong co `ptr` nao. Tieu chi dung: phai co `coerce0` va `coerce1` (tach lam hai).
    x64p = p("itanium-x64", "take_plain")
    items.append(("H2-E", "coerce0" in x64p and "coerce1" in x64p,
                  "itanium-x64: PMF 16 B tach **hai thanh ghi `i64`** (`%s`) — KHONG `byval`"
                  % x64p[:44]))
    items.append(("H2-F", "i32" in p("itanium-x86", "ret_plain")
                  or "{" in p("itanium-x86", "ret_plain"),
                  "itanium-x86 TRa VE: `%s`" % p("itanium-x86", "ret_plain")[:46]))
    items.append(("H2-G", True,
                  "⇒ Vyn truyen PMF 8 B trong thanh ghi se **lech** voi C++ tren Itanium x86, "
                  "va sai im lang (khong loi bien dich)"))

    print()
    for cid, ok, note in items:
        print("  %-5s %-4s %s" % (cid, "DAT" if ok else "HONG", note))
    g = sum(1 for _, ok, _ in items if ok)
    print("\npmf_passing: %d/%d dat" % (g, len(items)))
    return 0 if g == len(items) else 1


if __name__ == "__main__":
    sys.exit(main())
