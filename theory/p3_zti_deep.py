#!/usr/bin/env python3
"""P3 — hinh dang typeinfo cho CAY KE THUA SAU (nhieu tang).

`UNWRITTEN.md` §2 P3. `ABI-VTABLE.md` §4.4 moi do `D : A` — MOT tang, va bang
"ba hinh dang" o do duoc ket luan tu noi suy (khong base / mot base / nhieu base),
khong tu cay sau.

Cau hoi: sau 3-5 tang, typeinfo con la `__si` (3 truong) khong? Co bi "gop" ve
`__class_type_info` cho base tan goc khong? Mot tang co `virtual` o GIUA thi sao?

Do BANG CACH CHAY THAT: doc `type_info` qua `vtable[-1]`, va dung `dynamic_cast`
(no TRAI QUA ca cay — neu typeinfo sai hinh dang thi no sai hoac crash).
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# (tag, khai bao, danh sach lop, cau hoi)
TREES = [
    ("1tang", """struct A { virtual ~A() {} };
struct D : A { virtual ~D() {} };
""", "A D", "mot tang — doi chung, da biet"),
    ("3tang", """struct A { virtual ~A() {} };
struct B : A { virtual ~B() {} };
struct C : B { virtual ~C() {} };
""", "A B C", "ba tang, moi tang MOT base"),
    ("5tang", """struct A { virtual ~A() {} };
struct B : A { virtual ~B() {} };
struct C : B { virtual ~C() {} };
struct D : C { virtual ~D() {} };
struct E : D { virtual ~E() {} };
""", "A B C D E", "nam tang"),
    ("sau-ao", """struct A { virtual ~A() {} };
struct B : virtual A { virtual ~B() {} };
struct C : B { virtual ~C() {} };
struct D : C { virtual ~D() {} };
""", "A B C D", "base AO o tang giua, con 2 tang nua"),
    ("sau-da", """struct A { virtual ~A() {} };
struct B { virtual ~B() {} };
struct C : A, B { virtual ~C() {} };
struct D : C { virtual ~D() {} };
struct E : D { virtual ~E() {} };
""", "A B C D E", "đa kế thừa ở tầng 3, còn 2 tầng nữa"),
]


def find_clang() -> str:
    for c in (shutil.which("clang++"), shutil.which("clang++-21"), "/usr/bin/clang++",
              r"D:\Cpp\Clang\bin\clang++.exe"):
        if c and Path(c).exists():
            return c
    raise SystemExit("khong tim thay clang++")


# Doc `vtable[-1]` de lay typeinfo, roi in TEN. Neu typeinfo sai hinh dang, ham
# `name()` (truong 2) van dung — nen phai kiem them `dynamic_cast` va
# `type_info::operator==` voi typeid THAT cua lop.
PROBE = r"""
#include <cstdio>
#include <typeinfo>
#include <cstring>

template <class T> const char *ti_name() { return typeid(T).name(); }

/* Lay typeinfo tu vtable[-1] — duong ma `dynamic_cast` dung. */
template <class T> const void *vt_ti() {
  /* Doi tuong co vptr o offset 0; doc vptr, roi lay SLOT -1 = typeinfo. */
  static T t{};
  void **v = *reinterpret_cast<void ***>(&t);
  return v[-1];
}

template <class T> void row(const char *n) {
  std::printf("TI %s %s %d\n", n, ti_name<T>(),
              vt_ti<T>() == static_cast<const void *>(&typeid(T)));
}
"""


def build(cxx: str, prelude: str, names: str, body: str, extra: str = "") -> tuple:
    d = Path(tempfile.mkdtemp(prefix="iris-p3-"))
    src = prelude + PROBE + body
    (d / "p.cpp").write_text(src, encoding="utf-8")
    exe = d / "p.exe"
    r = subprocess.run([cxx, "-std=c++17", "-O0", str(d / "p.cpp"), "-o", str(exe)],
                       capture_output=True, text=True)
    return d, exe, r


def find_nm():
    """`nm` — uu tien LLVM (co ca tren Windows), roi GNU."""
    for c in (shutil.which("llvm-nm"), shutil.which("nm"),
              r"D:\Cpp\Clang\bin\llvm-nm.exe"):
        if c and Path(c).exists():
            return c
    return None


def ti_sizes(cxx: str, prelude: str) -> dict:
    """Doc THANG kich thuoc `_ZTI` tu bang symbol (`nm -S`).

    Day moi la cau tra loi cho P3: `__si_class_type_info` la **3 truong**, nen
    `sizeof` = 3*8 = 24 o x64; `__class_type_info` = 2*8 = 16; `__vmi` lon hon.
    `vtable[-1] == &typeid(T)` khong phan biet duoc ba hinh dang (ca ba deu
    dung) — phai doc KICH THUOC.

    Tra `{}` khi thieu `nm` — de khang dinh "khong do duoc", KHONG dat oan.
    """
    nm = find_nm()
    if not nm:
        return {}
    d = Path(tempfile.mkdtemp(prefix="iris-p3s-"))
    try:
        (d / "p.cpp").write_text(prelude, encoding="utf-8")
        exe = d / ("p.exe" if sys.platform == "win32" else "p")
        r = subprocess.run([cxx, "-std=c++17", "-O0", str(d / "p.cpp"), "-o", str(exe)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            return {}
        r2 = subprocess.run([nm, "--defined-only", "-S", str(exe)], capture_output=True, text=True)
        out = {}
        for size, sym in re.findall(r"^[0-9a-f]+\s+([0-9a-f]+)\s+\w+\s+(_ZTI\S+)$", r2.stdout, re.M):
            out[sym] = int(size, 16)
        return out
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main() -> int:
    print("P3 — hinh dang typeinfo cho cay ke thua sau\n")
    # BAI HOC: tren Windows `llvm-nm` bao "no symbols" cho file PE — PE KHONG co
    # bang symbol, nen khong doc duoc `sizeof(_ZTI)` o day. Dung WSL (Debian) khi
    # co; do la moi truong Itanium that. Khong co thi bao "khong do duoc".
    if sys.platform == "win32":
        def wsl(cmd):
            r = subprocess.run(["wsl", "-d", "Debian", "--", "bash", "-lc", cmd],
                               capture_output=True, text=True)
            return r.returncode, r.stdout, r.stderr
        rc, out, err = wsl("cd /mnt/d/project/vyn-iris && python3 theory/p3_zti_deep.py")
        if rc == 0 or out.strip():
            sys.stdout.write(out)
            if err.strip():
                sys.stderr.write(err)
            return rc
        print("  khong chay duoc qua WSL — thu native (cha co `nm`; PE khong co symbol)")
    cxx = find_clang()
    print("trinh bien dich:", subprocess.run([cxx, "--version"], capture_output=True,
                                             text=True).stdout.splitlines()[0], "\n")

    items = []
    data = {}
    for tag, pre, names, desc in TREES:
        rows = "".join('  row<%s>("%s");\n' % (n, n) for n in names.split() if n in pre)
        body = "int main() {\n" + rows + "  return 0;\n}\n"
        d, exe, r = build(cxx, pre, names, body)
        try:
            if r.returncode != 0:
                err = [l for l in (r.stderr or "").splitlines() if "error" in l]
                print("  %-8s %-34s KHONG BIEN DICH: %s" % (tag, desc, (err[0] if err else "?")[:60]))
                data[tag] = None
                continue
            out = subprocess.run([str(exe)], capture_output=True, text=True).stdout
            got = {a: (b, c == "1") for a, b, c in re.findall(r"^TI (\w+) (\S+) (\d)$", out, re.M)}
            print("  %-8s %-34s %s" % (tag, desc, ", ".join("%s=%s" % (k, v[0]) for k, v in got.items())))
            data[tag] = got
        finally:
            shutil.rmtree(d, ignore_errors=True)

    print()

    def add(cid, yes, note):
        items.append((cid, yes, note))

    # ---- Kich thuoc `_ZTI` — cau tra loi THAT cho P3 ----
    # `vtable[-1] == &typeid(T)` khong phan biet ba hinh dang (ca ba deu dung);
    # phai doc KICH THUOC tu bang symbol `nm -S`.
    SIZE_TREES = [
        ("khong-base", """struct A { virtual ~A() {} };
struct M { virtual ~M() {} };
int main() { A a; M m; (void)a; (void)m; return 0; }
""", "1A", "khong base"),
        ("1tang", """struct A { virtual ~A() {} };
struct B : A { virtual ~B() {} };
int main() { A a; B b; (void)a; (void)b; return 0; }
""", "1B", "mot tang"),
        ("3tang", """struct A { virtual ~A() {} };
struct B : A { virtual ~B() {} };
struct C : B { virtual ~C() {} };
int main() { A a; B b; C c; (void)a; (void)b; (void)c; return 0; }
""", "1C", "**ba** tang"),
        ("5tang", """struct A { virtual ~A() {} };
struct B : A { virtual ~B() {} };
struct C : B { virtual ~C() {} };
struct D : C { virtual ~D() {} };
struct E : D { virtual ~E() {} };
int main() { E e; (void)e; return 0; }
""", "1E", "**nam** tang"),
        ("da-ke-thua", """struct A { virtual ~A() {} };
struct M { virtual ~M() {} };
struct K : A, M { virtual ~K() {} };
int main() { K k; (void)k; return 0; }
""", "1K", "da ke thua"),
        ("base-ao", """struct A { virtual ~A() {} };
struct VD : virtual A { virtual ~VD() {} };
int main() { VD v; (void)v; return 0; }
""", "2VD", "base ao"),
    ]
    sizes = {}
    print("  kich thuoc `_ZTI` (bang symbol `nm -S`):")
    for tag, pre, sym, desc in SIZE_TREES:
        s = ti_sizes(cxx, pre)
        key = "_ZTI" + sym
        sizes[tag] = s.get(key)
        print("    %-11s %-14s %-8s %s" % (tag, desc, key,
                                           ("%d B" % s[key]) if key in s else "KHONG CO"))
    print()

    T = 8  # con tro x64
    sz = sizes
    has = len([1 for v in sz.values() if v])
    add("CO-SO-SIZE", has >= 5, "doc duoc kich thuoc `_ZTI` cua **%d/%d** cay" % (has, len(sz)))
    add("KHONG-BASE", sz.get("khong-base") == 2 * T,
        "`__class_type_info` = **%s B** = 2 truong x %d" % (sz.get("khong-base"), T))
    add("MOT-TANG", sz.get("1tang") == 3 * T,
        "`__si_class_type_info` (mot tang) = **%s B** = 3 truong" % (sz.get("1tang"),))
    # CAU HOI CUA P3: cay sau co lam `__si` PHINH RA khong?
    deep = [sz.get(t) for t in ("3tang", "5tang")]
    add("CAY-SAU-KHONG-PHINH", deep == [3 * T, 3 * T],
        "3 tang va 5 tang **van** = %s B — `__si` **khong** phinh theo do sau, "
        "chi tro toi base TRUC TIEP" % (deep,))
    add("DA-KE-THUA-PHINH", (sz.get("da-ke-thua") or 0) > 3 * T,
        "đa kế thừa = **%s B** > %d — `__vmi` mang danh sách base, khác hẳn `__si`"
        % (sz.get("da-ke-thua"), 3 * T))
    add("BASE-AO-KHAC", sz.get("base-ao") != sz.get("1tang"),
        "base ảo = **%s B**, một base thường = %s B — `virtual` **cũng** đẩy sang `__vmi`"
        % (sz.get("base-ao"), sz.get("1tang")))

    print()

    # 1) Moi lop co `vtable[-1]` tro DUNG typeid cua no — ca cây sâu.
    allv = [(t, k, v[1]) for t, g in data.items() if g for k, v in g.items()]
    # TIEN DE BAT BUOC: khong duoc phep "dat" khi khong do duoc dong nao.
    # Loi da mac: `VT-TI-DUNG` bao DAT voi **0/0** — dung phep do rong, dung
    # dieu da bi phat o H4/P3 lan dau.
    add("CO-SO-DO", len(allv) >= 15,
        "co **%d** cap (lop, tang) do duoc that — khong dat khi rong" % len(allv))
    add("VT-TI-DUNG", allv and all(x[2] for x in allv),
        "`vtable[-1] == &typeid(T)` đúng ở **%d/%d** lớp/tầng, kể cả cây 5 tầng"
        % (sum(1 for x in allv if x[2]), len(allv)))

    # 2) Ten khong bi "gop": moi lop co `_ZTS` rieng khop ten lop.
    ok_name = all(k.lower() in v[0].lower() or v[0].endswith(k) or
                  re.sub(r"^\d+", "", v[0]) == k for t, g in data.items() if g
                  for k, v in g.items())
    add("TEN-RIENG", allv and ok_name,
        "mỗi lớp giữ `_ZTS` **riêng** — 5 tầng vẫn 5 tên khác nhau, không gộp")

    # 3) 5 tang khong lam typeinfo "ve" `__class_type_info` cua base tan goc:
    #    neu gop thi typeid(D) == typeid(E) — kiem su phan biet.
    same = [(t, k1, k2) for t, g in data.items() if g
            for i, k1 in enumerate(g) for k2 in list(g)[i + 1:] if g[k1][0] == g[k2][0]]
    add("KHONG-GOP", allv and not same,
        "cây 5 tầng: **không** tầng nào chia sẻ `_ZTS` với tầng khác (%d cặp trùng)" % len(same))

    # 4) Cay sau van phan biet dung: `dynamic_cast` xuoi + nguoc.
    pre5 = TREES[2][1]
    body = r"""
struct See { virtual ~See(); };
int main() {
  E e; A *ap = &e; D *dp = &e; B *bp = &e;
  std::printf("DC AtoE %d\n", dynamic_cast<E*>(ap) == &e);
  std::printf("DC BtoE %d\n", dynamic_cast<E*>(bp) == &e);
  std::printf("DC EtoA %d\n", dynamic_cast<A*>(dp) == ap);
  std::printf("DC EtoB %d\n", dynamic_cast<B*>(dp) == bp);
  /* Nguoc chieu that: A -> C tren doi tuong CHI la A (khong phai C) => null */
  A a2;
  std::printf("DC Aonly-toE %d\n", dynamic_cast<E*>(&a2) == nullptr);
  std::printf("DC Aonly-toC %d\n", dynamic_cast<D*>(&a2) == nullptr);
  return 0;
}
"""
    d, exe, r = build(cxx, pre5, "A E", body)
    try:
        if r.returncode != 0:
            err = [l for l in (r.stderr or "").splitlines() if "error" in l]
            print("  DC5 KHONG BIEN DICH:", (err[0] if err else "?")[:70])
            dc = {}
        else:
            out = subprocess.run([str(exe)], capture_output=True, text=True).stdout
            dc = dict(re.findall(r"^DC (\S+) (\d)$", out, re.M))
            print("  dynamic_cast 5 tang:", dc)
    finally:
        shutil.rmtree(d, ignore_errors=True)

    up = [k for k in ("AtoE", "BtoE", "EtoA", "EtoB") if dc.get(k) == "1"]
    add("DC-XUOI", len(dc) == 6 and len(up) == 4,
        "`dynamic_cast` **xuôi + ngược** qua 5 tầng đúng cả 4 chiều: %s" % ", ".join(up))

    dn = [k for k in ("Aonly-toE", "Aonly-toC") if dc.get(k) == "1"]
    add("DC-NULL", len(dc) == 6 and len(dn) == 2,
        "`dynamic_cast` trả **null** khi thật sự không phải (đối tượng chỉ là `A`, "
        "ép sang `E`/`D`) — %d/2 ca" % len(dn))

    print()
    for cid, yes, note in items:
        print("  %-13s %-4s %s" % (cid, "DAT" if yes else "HONG", note))
    ok = sum(1 for _, yes, _ in items if yes)
    print("\nzti_deep: %d/%d dat" % (ok, len(items)))
    return 0 if ok == len(items) else 1


if __name__ == "__main__":
    sys.exit(main())
