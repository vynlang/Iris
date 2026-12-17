#!/usr/bin/env python3
"""Do ABI cua `std::function<Sig>` — mot kieu **STL**, khong phai tinh nang ngon ngu.

Tach ra tu theory/callable_layout.py: con tro thanh vien / class / ke thua la tinh
nang ngon ngu (tai lieu theo NEN TANG: docs/windows/CLASS-LAYOUT.md,
docs/linux/CLASS-LAYOUT.md), con `std::function` la mot lop cua thu vien chuan
(tai lieu: docs/stdlib/FUNCTION-ABI.md). Hai loai do khong duoc tron vao mot phep
do, vi chung tra loi hai cau hoi khac nhau:

  - con tro thanh vien: "Vyn mo ta no the nao" -> bo cuc + quy uoc truyen;
  - `std::function`:    "Vyn co bitcast duoc sang no khong" -> bo cuc + SBO.

Hai nhom phep do:

  F  Bo cuc: sizeof/alignof cua `std::function<void ()>`, do bang CA HAI trinh bien
     dich tren Windows (cl va clang) va bang clang++/g++ tren Linux.

  S  Ngan sach SBO: thay `operator new` toan cuc bang bo dem, nhet env kich thuoc
     tang dan (lambda capture `struct Buf<N> { char b[N]; }`) va dem so lan cap
     phat. Tra loi "env cua Vyn phai nho bao nhieu de khong cap phat", thay cho
     cau "SBO 64 B la cua MSVC" trong DESIGN-BACKLOG §1.

Chay:  python theory/std_function_layout.py
Ket qua cuoi: "std_function: N/N dat" (verify.py doc dong nay).

Day la phep do tren ABI cua target, KHONG phai dac ta Vyn. Xem
docs/stdlib/FUNCTION-ABI.md.
"""
from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from abi_sweep import CLANG  # noqa: E402
from abi_crosslink import cl_env  # noqa: E402

IS_WIN = platform.system() == "Windows"
DISTRO = os.environ.get("IRIS_WSL_DISTRO") or "Debian"
ROOT_DOC = Path(__file__).resolve().parent.parent / "docs"

# ------------------------------------------------------------------ C++ nguon

SIZES_SRC = r"""
#include <cstdio>
#include <functional>

int main() {
    std::printf("stdfn %zu\n",       sizeof(std::function<void ()>));
    std::printf("stdfn_align %zu\n", alignof(std::function<void ()>));
    std::printf("stdfn_int %zu\n",   sizeof(std::function<int (int)>));
    return 0;
}
"""

# Ngan sach SBO: nhet env N byte vao std::function, dem so lan cap phat.
ALLOC_SRC = r"""
#include <cstdio>
#include <cstdlib>
#include <cstddef>

static long g_allocs = 0;

void *operator new(std::size_t n) {
    ++g_allocs;
    void *p = std::malloc(n ? n : 1);
    if (!p) { std::abort(); }
    return p;
}
void operator delete(void *p) noexcept { std::free(p); }
void operator delete(void *p, std::size_t) noexcept { std::free(p); }
void *operator new[](std::size_t n) { return operator new(n); }
void operator delete[](void *p) noexcept { std::free(p); }
void operator delete[](void *p, std::size_t) noexcept { std::free(p); }

#include <functional>

template <std::size_t N> struct Buf { char b[N]; };

template <std::size_t N> static long allocs_for() {
    Buf<N> x{};
    g_allocs = 0;
    {
        std::function<void ()> f = [x]() { (void)x; };
        if (!f) { return -1; }
    }
    return g_allocs;
}

int main() {
    std::printf("stdfn_size %zu\n", sizeof(std::function<void ()>));
    std::printf("env8 %ld\n",   allocs_for<8>());
    std::printf("env16 %ld\n",  allocs_for<16>());
    std::printf("env24 %ld\n",  allocs_for<24>());
    std::printf("env32 %ld\n",  allocs_for<32>());
    std::printf("env40 %ld\n",  allocs_for<40>());
    std::printf("env48 %ld\n",  allocs_for<48>());
    std::printf("env56 %ld\n",  allocs_for<56>());
    std::printf("env64 %ld\n",  allocs_for<64>());
    std::printf("env72 %ld\n",  allocs_for<72>());
    std::printf("env128 %ld\n", allocs_for<128>());
    return 0;
}
"""

# ------------------------------------------------------------------- phu tro


def sh(cmd: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, shell=True, capture_output=True, text=True,
                          cwd=str(cwd) if cwd else None)


def run_cxx(cxx: list[str], src: str, work: Path, tag: str, std: str = "c++20") -> dict:
    path = work / ("%s.cpp" % tag)
    path.write_text(src, encoding="utf-8")
    exe = work / (tag + (".exe" if IS_WIN else ""))
    r = subprocess.run([*cxx, "-std=" + std, "-O0", str(path), "-o", str(exe)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return {"_err": ("bien dich: " + (r.stderr or r.stdout))[-400:]}
    r = subprocess.run([str(exe)], capture_output=True, text=True)
    if r.returncode != 0:
        return {"_err": "chay that bai: " + (r.stderr or r.stdout)[-300:]}
    vals = {}
    for line in r.stdout.splitlines():
        p = line.split()
        if len(p) >= 2:
            try:
                vals[p[0]] = int(p[1])
            except ValueError:
                pass
    return vals


def sizes_cl(tag: str, work: Path) -> dict:
    pre = cl_env(tag)
    if pre is None:
        return {"_err": "khong co MSVC %s" % tag}
    d = work / ("cl_" + tag)
    d.mkdir(exist_ok=True)
    (d / "sizes.cpp").write_text(SIZES_SRC, encoding="utf-8")
    r = sh(pre + 'cl /nologo /std:c++20 /EHsc /MD sizes.cpp /Fe:sizes.exe', cwd=d)
    if r.returncode != 0:
        return {"_err": ("cl %s: %s" % (tag, (r.stdout or "") + (r.stderr or "")))[-400:]}
    run = subprocess.run([str(d / "sizes.exe")], capture_output=True, text=True)
    vals = {}
    for line in run.stdout.splitlines():
        p = line.split()
        if len(p) == 2:
            vals[p[0]] = int(p[1])
    return vals


def sizes_clang_ir(triple: str, work: Path, tag: str) -> dict:
    """clang: doc hang so tu global trong IR (khong can chay binary cua target)."""
    path = work / ("szir_%s.cpp" % tag)
    path.write_text(SIZES_SRC, encoding="utf-8")
    r = subprocess.run([CLANG, "-target", triple, "-std=c++20", "-O0", "-S",
                        "-emit-llvm", "-o", "-", str(path)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return {"_err": ("clang %s: %s" % (tag, (r.stderr or "")[-300:])).replace("\n", " ")}
    vals = {}
    for name in ("stdfn", "stdfn_align", "stdfn_int"):
        # Hai duong: (a) global `@sz_<name>` khi sizeof tinh duoc o muc compile;
        # (b) hang so nhung thang vao `printf` khi sizeof la hang — truong hop
        # MSVC target, vi clang o day KHONG co duong dan toi header STL cua MSVC
        # nen `std::function` den tu ... khong dau; giu ca hai de khong bao gio
        # tra ve rong ma im lang.
        m = re.search(r"@sz_%s = .*?global i(?:32|64) (\d+)" % name, r.stdout)
        if m:
            vals[name] = int(m.group(1))
            continue
        # Ten trong IR bi MANGLE (`??_C@_0L@GCECLGKE@stdfn?5?$CFzu?6?$AA@`) nen
        # khong the khop `stdfn(`; va bien phan cach la `?`, `$`, khong phai
        # `@` nhu doan doan dau tien. Dung mau don gian: tu ten toi `noundef`.
        m = re.search(r"%s.*?noundef (\d+)\)" % name, r.stdout)
        if m:
            vals[name] = int(m.group(1))
    return vals


def sizes_native(cxx: str, work: Path, tag: str) -> dict:
    return run_cxx([cxx], SIZES_SRC, work, "sz_" + tag) or {}


def alloc_sizes(cxx: list[str], work: Path, tag: str) -> dict:
    return run_cxx(cxx, ALLOC_SRC, work, "al_" + tag, std="c++17") or {}



# ---------------------------------------------------------------------- main


def sig_parts(sig: str) -> tuple[str, str, str]:
    raise NotImplementedError


def main() -> int:
    print("std::function<Sig> — %s" % ("Windows" if IS_WIN else "Linux"))
    work = Path(tempfile.mkdtemp(prefix="iris_stdfn_"))
    checks: list[tuple[str, bool]] = []

    def check(cid: str, ok: bool, note: str) -> None:
        checks.append((cid, ok))
        print("  %-4s %-4s %s" % (cid, "DAT" if ok else "HONG", note))

    # ------------------------------------------------------------------ F
    print("  -- F: bo cuc --")
    sz = {}
    if IS_WIN:
        for tag in ("x64", "x86"):
            sz[tag] = sizes_cl(tag, work)
            v = sz[tag]
            if "_err" in v:
                print("     [%s] bo qua: %s" % (tag, v["_err"].replace("\n", " ")[:120]))
            else:
                print("     %-4s cl %s" % (tag, " ".join("%s=%d" % kv for kv in sorted(v.items()))))
        for tag, triple in (("x64", "x86_64-pc-windows-msvc"), ("x86", "i686-pc-windows-msvc")):
            ng = sizes_clang_ir(triple, work, "stl_" + tag)
            if "_err" in ng:
                print("     [%s ng] bo qua: %s" % (tag, ng["_err"][:120]))
                continue
            print("     %-4s ng %s" % (tag, " ".join("%s=%d" % kv for kv in sorted(ng.items()))))
            # cl va clang phai dong y ve std::function — cung mot header STL.
            # Tap RONG khong duoc tinh la dat: truoc day dieu kien `not diff` cho
            # qua khi `ng` rong, tuc "dong y" voi khong co gi — dung loai loi
            # kho nay cam.
            v = sz.get(tag, {})
            keys = [k for k in ng if k in v]
            diff = [k for k in keys if v[k] != ng[k]]
            check("F-" + tag, bool(keys) and not diff,
                  "cl va clang dong y ve std::function o %s: %s"
                  % (tag, " ".join("%s=%d" % (k, ng[k]) for k in sorted(keys)))
                  if keys and not diff
                  else "khong doc duoc so nao tu clang (ng=%s, cl=%s) — KHONG tinh la dat"
                  % (ng, v) if not keys else "cl != clang o %s: %s (cl=%s ng=%s)"
                  % (tag, diff, v, ng))
    else:
        v = sizes_native(CLANG, work, "stl")
        sz["native"] = v
        print("     %s" % " ".join("%s=%d" % kv for kv in sorted(v.items())))
        check("F-ita", v.get("stdfn", 0) > 0,
              "sizeof(std::function<void()>) = %s B (libstdc++)" % v.get("stdfn"))

    # ------------------------------------------------------------------ S
    print("  -- S: ngan sach SBO cua std::function --")
    al = {}
    if IS_WIN:
        for tag in ("x64", "x86"):
            pre = cl_env(tag)
            if pre is None:
                al[tag] = {"_err": "khong co MSVC"}
                continue
            d = work / ("al_cl_" + tag)
            d.mkdir(exist_ok=True)
            (d / "al.cpp").write_text(ALLOC_SRC, encoding="utf-8")
            r = sh(pre + 'cl /nologo /std:c++17 /EHsc /MD al.cpp /Fe:al.exe', cwd=d)
            if r.returncode != 0:
                al[tag] = {"_err": ((r.stdout or "") + (r.stderr or ""))[-300:]}
                continue
            run = subprocess.run([str(d / "al.exe")], capture_output=True, text=True)
            v = {}
            for line in run.stdout.splitlines():
                p = line.split()
                if len(p) == 2:
                    v[p[0]] = int(p[1])
            al[tag] = v
        for tag in ("x64", "x86"):
            v = al.get(tag, {})
            if "_err" in v:
                print("     [%s] bo qua: %s" % (tag, v["_err"].replace("\n", " ")[:120]))
                continue
            print("     %-4s %s" % (tag, " ".join("%s=%d" % kv for kv in sorted(v.items()))))
    else:
        al["native"] = alloc_sizes([CLANG], work, "native")
        print("     %s" % " ".join("%s=%d" % kv for kv in sorted(al["native"].items())))

    def sbo(v: dict) -> int:
        """N lon nhat ma env van khong cap phat."""
        best = -1
        for k, n in v.items():
            m = re.fullmatch(r"env(\d+)", k)
            if m and n == 0:
                best = max(best, int(m.group(1)))
        return best

    v64, v86 = al.get("x64", {}), al.get("x86", {})
    vn = al.get("native", {})
    if v64 and "_err" not in v64 and v86 and "_err" not in v86:
        b64, b86 = sbo(v64), sbo(v86)
        check("S1", v64.get("stdfn_size") == 64 and v86.get("stdfn_size") == 40,
              "sizeof(std::function<void()>) = %s B (x64) / %s B (x86) — con so cua MSVC, "
              "KHONG chuan hoa" % (v64.get("stdfn_size"), v86.get("stdfn_size")))
        check("S2", b64 >= 16 and b86 >= 8 and v64.get("env128", 1) >= 1,
              "env khong cap phat toi da %d B (x64) / %d B (x86); env 128 B thi co cap phat"
              % (b64, b86))
    elif vn:
        check("S1", vn.get("stdfn_size") in (32, 48),
              "sizeof(std::function<void()>) = %s B (libstdc++/libc++)" % vn.get("stdfn_size"))
        check("S2", sbo(vn) >= 0, "env khong cap phat toi da %d B" % sbo(vn))

    print()
    good = sum(1 for _, ok in checks if ok)
    print("std_function: %d/%d dat" % (good, len(checks)))
    return 0 if good == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
