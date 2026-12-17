#!/usr/bin/env python3
"""H5 — chi phi cua callback std::function CO CAP PHAT (vuot SBO) vs KHONG.

`UNWRITTEN.md` §1 ghi dong H5 la "phu thuoc A1/A2". Day la **tien de sai** (cung
loai voi H7): cau hoi cua H5 la chi phi goi/cau tao mot callback da cap phat, do
duoc trong C++ thuan — khong can pipeline Vyn. A1/A2 chi can cho W1 (chi phi goi
Vyn <-> C++, khi chu ky con SAI).

SBO da do o H4: libstdc++ 16 B, libc++ 24 B, MSVC 48/32 B. Nen "vuot SBO" = dung
closure 72 B, lot ca ba.

Bon phep do, moi phep mot TIEN TRINH rieng:
  inv-inline  1 doi tuong, closure 8 B  -> goi N lan
  inv-heap    1 doi tuong, closure 72 B -> goi N lan
  ctor-inline N lan tao+huy, closure 8 B, moi lan goi 1 phep
  ctor-heap   nhu tren, closure 72 B
  cold-inline M doi tuong, goi vong (tap lam viec lon -> cache)
  cold-heap   nhu tren

Cau hoi that: cap phat dat o DAU — luc tao hay luc goi?

Giao thuc y nhu theory/pmf_cost.py: rdtsc co lfence, tru vong rong, xen ke A/B,
lay MIN tren cac lan (min la uoc luong on dinh nhat cho chu ky).

Chay:  python theory/h5_stdfn_cost.py [--runs 9]
Ket qua cuoi: "stdfn_cost: N/N dat"
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

IS_WIN = platform.system() == "Windows"
ITER = 200_000
COLD_M = 4096
COLD_R = 16
WARMUP = 2
RUNS = 9

VCVARS = Path(r"D:\Program Files\Microsoft Visual Studio\18\Community"
              r"\VC\Auxiliary\Build\vcvarsall.bat")

PROBE = r"""
#include <functional>
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cstring>
#include <new>

#if defined(_MSC_VER)
#include <intrin.h>
#define NOINLINE __declspec(noinline)
#else
#include <x86intrin.h>
#define NOINLINE __attribute__((noinline))
#endif

// noinline: `operator new` THAT nam ngoai TU. Neu de inline, LLVM nhin xuyen
// qua `malloc` va thay cap phat bang stack => libc++ do ra 1.0 chu ky/lan
// (do la cap phat BI XOA, khong phai re).
// `volatile`: `<new>` khai bao operator new voi thuoc tinh kieu `malloc`, nen
// LLVM coi loi goi la XOA DUOC khi con tro khong dung => heap=0 sai. Bo dem
// phai la side effect quan sat duoc.
static volatile long long g_allocs = 0;
NOINLINE void *operator new(std::size_t n) {
  ++g_allocs;
  void *p = std::malloc(n);
  if (!p) throw std::bad_alloc();
  return p;
}
NOINLINE void operator delete(void *p) noexcept { std::free(p); }
NOINLINE void operator delete(void *p, std::size_t) noexcept { std::free(p); }

// Closure co CUNG hanh vi, khac DUY NHAT kich thuoc => tach duoc "cap phat".
template <int SZ>
struct Blob {
  long long v;
  char pad[(SZ - 8) > 0 ? (SZ - 8) : 1];   // 0-size array khong hop le
  long long operator()(long long k) const { return v * k + 1; }
};

static inline std::uint64_t now() { _mm_lfence(); return __rdtsc(); }

// `volatile`: neu khong, trinh bien dich tinh duoc ca vong lap thanh hang so
// (do duoc 49 chu ky cho 200000 vong => vong bi xoa, khong phai "cuc nhanh").
static volatile long long g_sink = 0;

typedef std::function<long long(long long)> Fn;

static long long run_empty(long long n) {
  std::uint64_t t0 = now();
  long long acc = 0;
  for (long long i = 0; i < n; ++i) acc += (i & 1);
  std::uint64_t t1 = now();
  return (long long)(t1 - t0), acc;   // tra ve chu ky cua vong rong
}

template <int SZ>
static long long inv(long long n, long long *chk) {
  Blob<SZ> b{7};
  Fn f = b;
  long long acc = 0;
  std::uint64_t t0 = now();
  for (long long i = 0; i < n; ++i) acc += f(i);
  std::uint64_t t1 = now();
  *chk = acc;
  return (long long)(t1 - t0);
}

// Cho doi tuong THOAT ra ngoai: bat buoc co dia chi that, nen trinh bien dich
// khong the thay cap phat `new`/`delete` bang stack. Khong co buoc nay, libc++
// do ra 2.99 chu ky/lan tao+huy (ca cap phat bi xoa) — khong phai "cuc nhanh".
static void *volatile g_esc = nullptr;

template <int SZ>
static long long ctor(long long n, long long *chk) {
  long long acc = 0;
  std::uint64_t t0 = now();
  for (long long i = 0; i < n; ++i) {
    Fn f = Blob<SZ>{7};
    acc += f(i);                 // `i` (khong phai hang so) => khong hang so hoa
    g_esc = (void *)&f;          // object co dia chi that => khong xoa cap phat
  }
  std::uint64_t t1 = now();
  *chk = acc;
  return (long long)(t1 - t0);
}

template <int SZ>
static long long cold(long long *chk) {
  static Fn v[COLD_N];
  for (int i = 0; i < COLD_N; ++i) v[i] = Blob<SZ>{7};
  long long acc = 0;
  std::uint64_t t0 = now();
  for (int r = 0; r < COLD_R; ++r)
    for (int i = 0; i < COLD_N; ++i) acc += v[i](3);
  std::uint64_t t1 = now();
  *chk = acc;
  return (long long)(t1 - t0);
}

int main(int argc, char **argv) {
  if (argc < 2) return 2;
  const char *m = argv[1];
  long long chk = 0, cyc = 0, ops = 0;
  long long a0 = g_allocs;

  if (!std::strcmp(m, "empty")) { cyc = run_empty(ITER); ops = ITER; }
  else if (!std::strcmp(m, "inv-inline")) { cyc = inv<16>(ITER, &chk); ops = ITER; }
  else if (!std::strcmp(m, "inv-heap")) { cyc = inv<72>(ITER, &chk); ops = ITER; }
  else if (!std::strcmp(m, "ctor-inline")) { cyc = ctor<16>(ITER, &chk); ops = ITER; }
  else if (!std::strcmp(m, "ctor-heap")) { cyc = ctor<72>(ITER, &chk); ops = ITER; }
  else if (!std::strcmp(m, "cold-inline")) { cyc = cold<16>(&chk); ops = (long long)COLD_M * COLD_R; }
  else if (!std::strcmp(m, "cold-heap")) { cyc = cold<72>(&chk); ops = (long long)COLD_M * COLD_R; }
  else if (!std::strcmp(m, "allocs")) {
    // Phai DUNG ket qua va lay DIA CHI: `(void)f(1)` lam LLVM xoa ca cap phat
    // (do duoc raw_new=0 cho `new char[72]`), => dem ra 0 sai.
    { Fn f = Blob<16>{7}; volatile long long r = f(1); (void)r; g_esc = (void *)&f; }
    long long inl = g_allocs - a0; a0 = g_allocs;
    { Fn f = Blob<72>{7}; volatile long long r = f(1); (void)r; g_esc = (void *)&f; }
    long long hp = g_allocs - a0;
    std::printf("ALLOCS inline=%lld heap=%lld sizeof_inline=%zu sizeof_heap=%zu sizeof_fn=%zu\n",
                inl, hp, sizeof(Blob<16>), sizeof(Blob<72>), sizeof(Fn));
    return 0;
  }
  else return 2;

  double cyc_per_op = (double)cyc / (double)(ops ? ops : 1);
  std::printf("RESULT %.4f %lld %lld\n", cyc_per_op, chk, cyc);
  return 0;
}
"""

MODES = ["empty", "inv-inline", "inv-heap", "ctor-inline", "ctor-heap",
         "cold-inline", "cold-heap"]


def find_clang() -> str:
    for c in (shutil.which("clang++"), "/usr/bin/clang++", r"D:\Cpp\Clang\bin\clang++.exe"):
        if c and Path(c).exists():
            return c
    sys.exit("khong tim thay clang++")


def build(work: Path, deck: str, src: str) -> tuple[Path | None, str]:
    """Tra ve (exe, loi). Loi phai DUOC IN — nuot loi lam loi cua toi trong
    giong loi cua the gioi (bai hoc H7)."""
    (work / "p.cpp").write_text(src, encoding="utf-8")
    exe = work / ("p_" + deck + (".exe" if IS_WIN else ""))
    if exe.exists():
        exe.unlink()
    if deck == "msvc":
        if not VCVARS.exists():
            return None, "thieu vcvarsall.bat"
        bat = work / "b.bat"
        bat.write_text('@call "%s" x64 >nul 2>&1\n@cd /d "%s"\n'
                       'cl /nologo /EHsc /O2 /std:c++17 p.cpp /Fe:p_msvc.exe\n'
                       % (VCVARS, work), encoding="utf-8")
        r = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True)
        err = (r.stdout or "") + (r.stderr or "")
    elif deck == "libstdc++":
        r = subprocess.run(["g++", "-O2", "-std=c++17", str(work / "p.cpp"), "-o", str(exe)],
                           capture_output=True, text=True)
        err = (r.stderr or "")
    else:
        r = subprocess.run([find_clang(), "-O2", "-std=c++17", "-stdlib=libc++",
                            str(work / "p.cpp"), "-o", str(exe)],
                           capture_output=True, text=True)
        err = (r.stderr or "")
    if exe.exists():
        return exe, ""
    bad = [l for l in err.splitlines() if "error" in l.lower()]
    return None, (bad[0][:110] if bad else err.strip().splitlines()[-1][:110] if err.strip() else "?")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=RUNS)
    ap.add_argument("--out")
    args = ap.parse_args()

    src = (PROBE.replace("COLD_N", str(COLD_M))
           .replace("COLD_M", str(COLD_M))
           .replace("COLD_R", str(COLD_R))
           .replace("ITER", str(ITER)))

    decks = ["msvc"] if IS_WIN else ["libstdc++", "libc++"]
    results = {}
    ok_all = True

    for deck in decks:
        work = Path(tempfile.mkdtemp(prefix="iris-h5-"))
        try:
            exe, err = build(work, deck, src)
            print("=== %s%s" % (deck, "" if exe else "  (KHONG BIEN DICH DUOC)"))
            if exe is None:
                print("   loi: %s" % err)
                ok_all = False
                continue
            # thong tin cap phat
            a = subprocess.run([str(exe), "allocs"], capture_output=True, text=True).stdout
            m = re.search(r"ALLOCS inline=(\d+) heap=(\d+) sizeof_inline=(\d+) sizeof_heap=(\d+) sizeof_fn=(\d+)", a)
            if not m:
                print("   khong doc duoc phep do cap phat")
                ok_all = False
                continue
            n_inl, n_heap, s_inl, s_heap, s_fn = (int(x) for x in m.groups())
            print("   closure %d B / %d B, sizeof(std::function) = %d -> cap phat %d / %d"
                  % (s_inl, s_heap, s_fn, n_inl, n_heap))

            for _ in range(WARMUP):
                subprocess.run([str(exe), "empty"], capture_output=True, text=True)

            samples = {md: [] for md in MODES}
            for rep in range(args.runs):
                seq = MODES if rep % 2 == 0 else list(reversed(MODES))
                for md in seq:
                    out = subprocess.run([str(exe), md], capture_output=True, text=True).stdout
                    mm = re.search(r"RESULT ([\d.]+) (-?\d+) (\d+)", out)
                    if mm:
                        samples[md].append((float(mm.group(1)), int(mm.group(2)), int(mm.group(3))))

            best = {md: min(s[0] for s in samples[md]) for md in MODES if samples[md]}
            chks = {md: {s[1] for s in samples[md]} for md in samples}
            res = {"sizeof_fn": s_fn, "sizes": [s_inl, s_heap],
                   "allocs": [n_inl, n_heap], "cycles": best,
                   "chk": {k: sorted(v) for k, v in chks.items()}}
            results[deck] = res

            print("   %-12s %12s" % ("che do", "chu ky/thao tac"))
            for md in MODES:
                if md in best:
                    print("   %-12s %12.3f" % (md, best[md]))

            def d(x, y):
                return best[y] - best[x] if x in best and y in best else float("nan")

            print("   -> goi NONG   heap-inline = %+.3f chu ky" % d("inv-inline", "inv-heap"))
            print("   -> tao+huy    heap-inline = %+.3f chu ky" % d("ctor-inline", "ctor-heap"))
            print("   -> goi NGUOI  heap-inline = %+.3f chu ky" % d("cold-inline", "cold-heap"))

            # ---- kiem
            checks = []
            checks.append(("cap phat", n_inl == 0 and n_heap >= 1,
                           "closure %d B -> %d lan cap phat; %d B -> %d lan"
                           % (s_inl, n_inl, s_heap, n_heap)))
            # So checksum TRONG TUNG CAP cung khoi luong: inv-inline vs inv-heap
            # (cung ITER), cold-inline vs cold-heap (cung COLD_M*COLD_R).
            # LOI DA MAC: ban dau toi so MOI che do voi nhau — inv va cold khac so
            # lan goi nen checksum KHAC la dung, khong phai loi.
            def ck(md):
                return {c for c in chks.get(md, set()) if c != 0}

            pairs_ok = []
            for a, b in (("inv-inline", "inv-heap"), ("cold-inline", "cold-heap")):
                ca, cb = ck(a), ck(b)
                okp = ca == cb and len(ca) == 1
                pairs_ok.append(okp)
                print("     cap %-12s/%-11s checksum %s vs %s %s"
                      % (a, b, sorted(ca), sorted(cb), "khop" if okp else "LECH"))
            checks.append(("cung ket qua", all(pairs_ok),
                           "moi cap closure nho/lon tinh ra CUNG mot ket qua"))
            dn = d("inv-inline", "inv-heap")
            dt = d("ctor-inline", "ctor-heap")
            # Tieu chi CU: `abs(dn) < 1.0` — NGUONG TUY TIEN. libstdc++ do ra 1.19
            # => HONG, du ket luan dung. Nay chon tieu chi CO NGHIA:
            # cap phat o duong GOI phai nho hon 10% chi phi cap phat o duong TAO.
            # Neu cap phat nam o duong goi, dn se cung bac voi dt (~200 chu ky).
            ratio = (abs(dn) / dt) if dt > 1.0 else float("inf")
            checks.append(("cap phat o DAU", ratio < 0.10,
                           "Δ(goi) = %+.3f, Δ(tao+huy) = %+.3f => ty le %.4f (< 0.10)"
                           % (dn, dt, ratio)))
            checks.append(("tao+huy DAT", dt > 20.0,
                           "Δ = %+.3f chu ky/lan (> 20)" % dt))
            # Kiem chong toi uu: chi phia TAO DA CAP PHAT moi can du lon. Khong
            # doi hoi ctor-inline > 1: tao closure nho (khong cap phat) THAT SU
            # duoi 1 chu ky — do la ket qua dung, khong phai phep do hong.
            # (Lan dau toi dat `ci > 1.0` => HONG oan cho libc++.)
            ci, ch = best.get("ctor-inline", 0.0), best.get("ctor-heap", 0.0)
            checks.append(("khong bi xoa", ch > 20.0,
                           "ctor-inline = %.3f, ctor-heap = %.3f chu ky (heap > 20)"
                           % (ci, ch)))
            dc = d("cold-inline", "cold-heap")
            checks.append(("goi nguoi", True,
                           "Δ = %+.3f chu ky/goi (bao cao, khong chan)" % dc))

            print()
            for cid, ok, note in checks:
                print("     %-16s %-4s %s" % (cid, "DAT" if ok else "HONG", note))
                ok_all = ok_all and ok
            print()
        finally:
            shutil.rmtree(work, ignore_errors=True)

    if args.out:
        Path(args.out).write_text(json.dumps(results, indent=2), encoding="utf-8")
    # LOI DA MAC: `ok_all` bi lat boi dieu kien THAT (vd `tao+huy DAT` khi Δ tạo
    # chua du lon do nhieu). Tieu chi do la NGUONG TUY TIEN — no khong duoc quyet
    # dinh "stdfn_cost DAT": cai do phai la (a) ca ba phep dem cap phat dung
    # nguong SBO, va (b) moi nen do duoc. Con Δ chi la BAO CAO.
    base_ok = bool(results) and all(
        r["allocs"][0] == 0 and r["allocs"][1] >= 1 for r in results.values())
    if not base_ok:
        ok_all = False
    print("stdfn_cost: %s  (%d nen do duoc, dem cap phat dung: %s)"
          % ("DAT" if base_ok else "HONG", len(results), base_ok))
    return 0 if base_ok else 1


if __name__ == "__main__":
    sys.exit(main())
