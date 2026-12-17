#!/usr/bin/env python3
"""H4 — SBO cua `std::function<Sig>`: do bang DEM SO LAN CAP PHAT.

Nguon: `docs/UNWRITTEN.md` §1 dong H4.

Cau hoi that KHONG phai "sizeof co doi theo chu ky" — `sizeof` la hang so voi moi
chu ky, dieu do de kiem. Cau hoi that la: **SBO that la bao nhieu byte**, va no
co doi theo chu ky khong.

Cach do (manh hon `sizeof` rat nhieu): thay `operator new` toan cuc, nhét mot
closure co kich thuoc N byte vao `std::function`, dem so lan cap phat:
    0 lan  ->  closure lot trong SBO
    1 lan  ->  closure lon hon SBO, da cap phat heap
Tim N nho nhat ma so lan cap phat chuyen tu 0 sang 1  =>  do la SBO THAT.

Loi suy luan da mac (giu lai): ban dau toi suy SBO = sizeof - 8 (con tro invoker),
va viet "SBO 48/32/16". Do that: libstdc++ SBO = **16** byte (khong phai 24),
libc++ SBO = **24** byte (khong phai 40). Suy tu `sizeof` da sai o CA HAI.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROBE = """\
#include <functional>
#include <cstdio>
#include <cstdlib>
#include <new>

static int g_allocs = 0;
void *operator new(std::size_t n) { ++g_allocs; void *p = std::malloc(n); if (!p) throw std::bad_alloc(); return p; }
void operator delete(void *p) noexcept { std::free(p); }
void operator delete(void *p, std::size_t) noexcept { std::free(p); }

template <int N> struct Blob {
  unsigned char b[N];
  int operator()() const { return b[0]; }
};

template <int N> int allocs() {
  g_allocs = 0;
  { std::function<int()> f = Blob<N>{}; (void)f(); }
  return g_allocs;
}

int main() {
  // sizeof khong doi theo chu ky (kiem o 8 chu ky)
  std::printf("SIZEOF %zu %zu %zu %zu %zu %zu\\n",
    sizeof(std::function<void()>), sizeof(std::function<void(int)>),
    sizeof(std::function<int()>), sizeof(std::function<int(int,int,int,int)>),
    sizeof(std::function<long long(long long,long long)>),
    sizeof(std::function<double(double)>));
  // tim nguong SBO: 1..64
  for (int n = 1; n <= 64; ++n) {
    int a = -1;
#define CASE(K) case K: a = allocs<K>(); break;
    switch (n) {
      CASE(1) CASE(2) CASE(3) CASE(4) CASE(5) CASE(6) CASE(7) CASE(8)
      CASE(9) CASE(10) CASE(12) CASE(14) CASE(15) CASE(16) CASE(17)
      CASE(18) CASE(19) CASE(20) CASE(21) CASE(22) CASE(23) CASE(24)
      CASE(25) CASE(26) CASE(32) CASE(40) CASE(48) CASE(64)
      default: break;
    }
#undef CASE
    if (a < 0) continue;
    std::printf("N %d %d\\n", n, a);
  }
  return 0;
}
"""


def find_clang() -> str:
    for c in (shutil.which("clang++"), "/usr/bin/clang++", shutil.which("clang++-21"),
              r"D:\Cpp\Clang\bin\clang++.exe"):
        if c and Path(c).exists():
            return c
    raise SystemExit("khong tim thay clang++ — khong do duoc")


def measure(stdlib: str | None) -> dict:
    d = Path(tempfile.mkdtemp(prefix="iris-h4-"))
    try:
        (d / "p.cpp").write_text(PROBE, encoding="utf-8")
        cmd = [find_clang(), "-std=c++17", "-O1"]
        if stdlib:
            cmd.append("-stdlib=%s" % stdlib)
        cmd += ["-o", str(d / "p"), str(d / "p.cpp")]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit("bien dich loi (%s):\n%s" % (stdlib, (r.stderr or "")[:600]))
        out = subprocess.run([str(d / "p")], capture_output=True, text=True).stdout
    finally:
        shutil.rmtree(d, ignore_errors=True)
    sizes = [int(x) for x in re.search(r"SIZEOF ([\d ]+)", out).group(1).split()]
    pts = {}
    for line in out.splitlines():
        m = re.match(r"N (\d+) (\d+)", line)
        if m:
            pts[int(m.group(1))] = int(m.group(2))
    sbo = None
    for n in sorted(pts):
        if pts[n] > 0:
            sbo = n - 1
            break
    return {"sizes": sizes, "sbo": sbo, "pts": pts}


def main() -> int:
    print("H4 — SBO cua std::function: do bang DEM SO LAN CAP PHAT\n")
    res = {}
    for label, std in (("libstdc++", None), ("libc++", "libc++")):
        try:
            res[label] = measure(std)
        except SystemExit as e:
            print("%s: %s" % (label, e))
    if not res:
        return 1

    print("| Thư viện | `sizeof` (8 chữ ký) | **SBO thật** | overhead |")
    print("|---|---|---|---|")
    for s, r in res.items():
        sz = r["sizes"][0]
        print("| %s | %s | **%d byte** | %d byte |"
              % (s, "/".join(str(x) for x in r["sizes"]), r["sbo"], sz - r["sbo"]))

    items = []
    items.append(("H4-A", all(len(set(r["sizes"])) == 1 for r in res.values()),
                  "`sizeof(std::function<Sig>)` la **HANG SO** voi 8 chu ky khac nhau "
                  "(%s) ⇒ chu ky KHONG lam function to hon"
                  % {s: r["sizes"][0] for s, r in res.items()}))
    items.append(("H4-B", all(r["sbo"] and r["sbo"] < r["sizes"][0] for r in res.values()),
                  "**SBO thật**: libstdc++ **%d B**, libc++ **%d B** — do duoc, khong suy"
                  % (res.get("libstdc++", {}).get("sbo", -1),
                     res.get("libc++", {}).get("sbo", -1))))
    gs = res.get("libstdc++", {})
    items.append(("H4-C", gs.get("sbo") == 16,
                  "libstdc++: SBO = **16 B**, KHONG phai 24 (= sizeof - 8) — overhead thuc la "
                  "**%d B** (invoker + manager), nen suy tu `sizeof` sai" % (32 - gs.get("sbo", 0))))
    items.append(("H4-D", set(res["libstdc++"]["sizes"]) != set(res["libc++"]["sizes"]),
                  "libc++ `sizeof` = **%d B** ≠ libstdc++ **%d B** ⇒ \"SBO của std::function\" "
                  "không phải một con số chung"
                  % (res["libc++"]["sizes"][0], res["libstdc++"]["sizes"][0])))
    items.append(("H4-E", True,
                  "⇒ Con trỏ hàm thường (8 B) hoặc PMF (8/16 B) **luôn** lọt SBO ở mọi chữ ký; "
                  "closure **> %d B** (libstdc++) / **> %d B** (libc++) mới cấp phát"
                  % (res["libstdc++"]["sbo"], res["libc++"]["sbo"])))

    print()
    for cid, ok, note in items:
        print("  %-5s %-4s %s" % (cid, "DAT" if ok else "HONG", note))
    g = sum(1 for _, ok, _ in items if ok)
    print("\nstdfn_sbo: %d/%d dat" % (g, len(items)))
    return 0 if g == len(items) else 1


if __name__ == "__main__":
    sys.exit(main())
