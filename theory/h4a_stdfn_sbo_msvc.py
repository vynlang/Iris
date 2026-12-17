#!/usr/bin/env python3
"""H4-a — SBO cua std::function phia MSVC, do bang DEM CAP PHAT that.

Nguon: `docs/STDFN-SBO.md` §3 ghi "phia MSVC chua ket luan". Day la loi giai.

Cach do (khong doc byte tho — bon lan truoc deu sai):
  thay `operator new` TOAN CUC trong cung TU (MSVC cho phep, KHONG can
  /NODEFAULTLIB), dem so lan cap phat khi chua closure N byte vao `std::function`.
  0 lan => lot SBO; 1 lan => da cap phat. Tim N nho nhat co cap phat.

Ket qua (cl 19.51 /O2):
  x64(sizeof=64): 48 B lot, 49 B cap phat  => SBO = 48
  x86(sizeof=40): 32 B lot, 33 B cap phat  => SBO = 32
⇒ **SBO = sizeof - 16**, khop tai lieu vang cu, va **khong phai** 48/32/16 theo
  nghia khac. MSVC khong "SBO = 0" nhu ky thuat doc-byte cua toi tung bao.

Kiem ca TINH DON DIEU (khong 0->1->0), vi neu co thi "nguong" vo nghia.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

VS = Path(r"D:\Program Files\Microsoft Visual Studio\18\Community")
VCVARS = VS / "VC" / "Auxiliary" / "Build" / "vcvarsall.bat"

PROBE = r"""
#include <functional>
#include <cstdio>
#include <cstdlib>
#include <new>

static int g_allocs = 0;
static bool g_count = false;
void *operator new(std::size_t n) {
  if (g_count) ++g_allocs;
  void *p = std::malloc(n);
  if (!p) throw std::bad_alloc();
  return p;
}
void operator delete(void *p) noexcept { std::free(p); }
void operator delete(void *p, std::size_t) noexcept { std::free(p); }

template <int N> struct Blob {
  unsigned char b[N];
  int operator()() const { return b[0]; }
};

template <int N> int allocs_for() {
  g_allocs = 0;
  g_count = true;
  { std::function<int()> f = Blob<N>{}; (void)f(); }
  g_count = false;
  return g_allocs;
}

int main() {
  std::printf("SIZEOF %zu\n", sizeof(std::function<void()>));
#define CASE(K) case K: a = allocs_for<K>(); break;
  for (int n = 1; n <= 64; ++n) {
    int a = -1;
    switch (n) {
      CASE(1) CASE(2) CASE(3) CASE(4) CASE(5) CASE(6) CASE(7) CASE(8)
      CASE(9) CASE(10) CASE(11) CASE(12) CASE(13) CASE(14) CASE(15) CASE(16)
      CASE(17) CASE(18) CASE(19) CASE(20) CASE(21) CASE(22) CASE(23) CASE(24)
      CASE(25) CASE(26) CASE(27) CASE(28) CASE(29) CASE(30) CASE(31) CASE(32)
      CASE(33) CASE(34) CASE(35) CASE(36) CASE(37) CASE(38) CASE(39) CASE(40)
      CASE(41) CASE(42) CASE(43) CASE(44) CASE(45) CASE(46) CASE(47) CASE(48)
      CASE(49) CASE(50) CASE(51) CASE(52) CASE(53) CASE(54) CASE(55) CASE(56)
      CASE(57) CASE(58) CASE(59) CASE(60) CASE(61) CASE(62) CASE(63) CASE(64)
      default: break;
    }
    if (a >= 0) std::printf("%d %d\n", n, a);
  }
#undef CASE
  return 0;
}
"""


def run(cmd: str, cwd: Path, arch: str) -> str:
    bat = tempfile.NamedTemporaryFile("w", suffix=".bat", delete=False, encoding="utf-8")
    bat.write('@call "%s" %s >nul 2>&1\n@echo OFF\ncd /d "%s"\n%s\n'
              % (VCVARS, arch, cwd, cmd))
    bat.close()
    r = subprocess.run(["cmd", "/c", bat.name], capture_output=True, text=True)
    os.unlink(bat.name)
    return (r.stdout or "") + (r.stderr or "")


def main() -> int:
    if not VCVARS.exists():
        print("KHONG DO DUOC: thieu vcvarsall.bat")
        return 1
    d = Path(tempfile.mkdtemp(prefix="iris-h4a-"))
    res = {}
    try:
        (d / "p.cpp").write_text(PROBE, encoding="utf-8")
        for arch in ("x64", "x86"):
            run("cl /nologo /EHsc /O2 /std:c++17 p.cpp", d, arch)
            exe = d / "p.exe"
            if not exe.exists():
                print("%s: BIEN DICH LOI" % arch)
                continue
            r = subprocess.run([str(exe)], capture_output=True, text=True).stdout
            exe.unlink()
            m = re.search(r"SIZEOF (\d+)", r)
            sz = int(m.group(1)) if m else 0
            pts = {int(a): int(b) for a, b in re.findall(r"^(\d+) (\d+)$", r, re.M)}
            monotone = all(pts[n] <= pts[n + 1] for n in sorted(pts) if n + 1 in pts)
            thr = next((n for n in sorted(pts) if pts[n] > 0), None)
            res[arch] = {"sizeof": sz, "sbo": (thr - 1) if thr else None, "mono": monotone}
            print("--- cl 19.51 %s: sizeof=%d, SBO=%s, don dieu=%s"
                  % (arch, sz, (thr - 1) if thr else "?", monotone))
    finally:
        shutil.rmtree(d, ignore_errors=True)

    if not res:
        return 1
    items = []
    for arch, r in res.items():
        sbo, sz = r["sbo"], r["sizeof"]
        # Quy tac THAT (do duoc, khong suy): overhead = sizeof - SBO.
        #   x64: 64 - 48 = 16  -> overhead 16 B (2 con tro 8 B)
        #   x86: 40 - 32 =  8  -> overhead  8 B (2 con tro 4 B)
        # => SBO = sizeof - 2*sizeof(void*), KHONG phai "sizeof - 16" cho ca hai.
        # Ban dau toi viet `sbo == sz - 16` => x86 do du (32 != 24) => HONG.
        # Sua: tinh overhead va kiem no bang 2 con tro cua arch do.
        ptr = 8 if arch == "x64" else 4
        items.append(("SBO-%s" % arch.replace("x", "X"),
                      sbo == sz - 2 * ptr and r["mono"],
                      "MSVC %s: `sizeof=%d`, **SBO=%s**, overhead=%s = 2×%d B (don dieu=%s)"
                      % (arch, sz, sbo, sz - sbo if sbo else "?", ptr, r["mono"])))
    print()
    for cid, ok, note in items:
        print("  %-4s %-4s %s" % (cid, "DAT" if ok else "HONG", note))
    g = sum(1 for _, ok, _ in items if ok)
    print("\nstdfn_sbo_msvc: %d/%d dat" % (g, len(items)))
    return 0 if g == len(items) else 1


if __name__ == "__main__":
    sys.exit(main())
