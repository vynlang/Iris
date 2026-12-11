#!/usr/bin/env python3
"""basic_string<C> cua Vyn co dung la mot std::basic_string<C> cua MSVC khong?

Do tren cl.exe (/MD, x64 + x86) cho C = char, wchar_t/char16_t (2 byte),
char32_t (4 byte). Moi dong in ra la mot so do; doi chieu voi KY_VONG.

Ba thu duoc kiem moi kieu:
  - kich thuoc / align / SSO / chinh sach cap phat
  - khoi SSO do Vyn dung tay -> bitcast -> std::basic_string dung duoc, push_back duoc
  - khoi heap do Vyn cap bang operator new -> bitcast -> std::basic_string nhan so huu,
    push_back lam no tu giai phong khoi cua Vyn (dung 1 lan)

Chay: python theory/string_family.py
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from abi_crosslink import find_vcvars  # noqa: E402

PROBE = r"""
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <string>

static long g_free = 0;
static size_t g_last_alloc = 0;

void* operator new(size_t n) { g_last_alloc = n; return std::malloc(n ? n : 1); }
void operator delete(void* p) noexcept { ++g_free; std::free(p); }
void operator delete(void* p, size_t) noexcept { ++g_free; std::free(p); }

template <class C>
struct Raw {
    union { char buf[16]; C* ptr; } u;
    size_t len;
    size_t cap;
};

template <class C>
static void probe(const char* nm, C a, C b, C c) {
    using S = std::basic_string<C>;
    S s;
    std::printf("%s_sz|%zu\n", nm, sizeof(S));
    std::printf("%s_align|%zu\n", nm, alignof(S));
    std::printf("%s_elem|%zu\n", nm, sizeof(C));
    std::printf("%s_sso|%zu\n", nm, s.capacity());          // = so ky tu SSO toi da

    // (1) khoi SSO: Vyn tu viet buf/len/cap, C++ phai doc va ghi tiep duoc
    Raw<C> r;
    std::memset(&r, 0, sizeof r);
    C* buf = (C*)r.u.buf;
    buf[0] = a; buf[1] = b; buf[2] = c; buf[3] = C(0);
    r.len = 3;
    r.cap = s.capacity();
    S& v = reinterpret_cast<S&>(r);
    std::printf("%s_sso_len|%zu\n", nm, v.size());
    std::printf("%s_sso_eq|%d\n", nm, (v[0] == a && v[1] == b && v[2] == c) ? 1 : 0);
    v.push_back(C('z'));
    std::printf("%s_sso_push_len|%zu\n", nm, v.size());
    std::printf("%s_sso_push_cap|%zu\n", nm, v.capacity());

    // (2) khoi heap: Vyn cap bang operator new, do dai that; C++ nhan va tu free
    const size_t n = 40;
    char* raw = (char*)::operator new((n + 1) * sizeof(C));
    C* p = (C*)raw;
    for (size_t i = 0; i < n; ++i) p[i] = a;
    p[n] = C(0);
    Raw<C> h;
    std::memset(&h, 0, sizeof h);
    h.u.ptr = p;
    h.len = n;
    h.cap = n;              // day: push_back ke tiep buoc phai realloc
    S& hv = reinterpret_cast<S&>(h);
    std::printf("%s_heap_len|%zu\n", nm, hv.size());
    std::printf("%s_heap_cap|%zu\n", nm, hv.capacity());
    std::printf("%s_heap_eq|%d\n", nm, (hv[0] == a && hv[n - 1] == a) ? 1 : 0);
    g_free = 0;
    hv.push_back(C('q'));                                    // vuot cap => realloc
    std::printf("%s_heap_freed|%ld\n", nm, g_free);
    std::printf("%s_heap_new_len|%zu\n", nm, hv.size());
    std::printf("%s_heap_new_bytes_ok|%d\n", nm,
                g_last_alloc == (hv.capacity() + 1) * sizeof(C) ? 1 : 0);
    std::printf("%s_heap_kept|%d\n", nm, (hv[0] == a && hv[n - 1] == a) ? 1 : 0);
}

int main() {
    probe<char>("c1", 'a', 'b', 'c');
    probe<wchar_t>("c2", L'a', L'b', L'c');
    probe<char32_t>("c4", U'a', U'b', U'c');
    std::printf("wchar_bytes|%zu\n", sizeof(wchar_t));
    return 0;
}
"""


def build_and_run(arch: str) -> dict:
    vc = find_vcvars(arch)
    if vc is None:
        sys.exit("khong thay vcvars cho " + arch)
    work = Path(tempfile.mkdtemp(prefix="iris-sf-"))
    src = work / "sf.cpp"
    src.write_text(PROBE, encoding="utf-8")
    exe = work / "sf.exe"
    cmd = '"{0}" >nul 2>&1 && cl /nologo /std:c++20 /MD /O1 /EHsc "{1}" /Fe"{2}"'.format(
        vc, src, exe)
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, cwd=str(work))
    if r.returncode != 0 or not exe.exists():
        sys.exit("bien dich that bai (%s):\n%s\n%s" % (arch, r.stdout, r.stderr))
    out = subprocess.run([str(exe)], capture_output=True, text=True)
    got = {}
    for line in out.stdout.splitlines():
        parts = line.strip().split("|")
        if len(parts) == 2:
            got[parts[0]] = int(parts[1])
    return got


def ky_vong(arch: str) -> dict:
    sz, align = (32, 8) if arch == "x64" else (24, 4)
    w = {
        "c1_sz": sz, "c1_align": align, "c1_elem": 1, "c1_sso": 15,
        "c1_sso_len": 3, "c1_sso_eq": 1, "c1_sso_push_len": 4, "c1_sso_push_cap": 15,
        "c1_heap_len": 40, "c1_heap_cap": 40, "c1_heap_eq": 1, "c1_heap_freed": 1,
        "c1_heap_new_len": 41, "c1_heap_new_bytes_ok": 1, "c1_heap_kept": 1,
        "c2_sz": sz, "c2_align": align, "c2_elem": 2, "c2_sso": 7,
        "c2_sso_len": 3, "c2_sso_eq": 1, "c2_sso_push_len": 4, "c2_sso_push_cap": 7,
        "c2_heap_len": 40, "c2_heap_cap": 40, "c2_heap_eq": 1, "c2_heap_freed": 1,
        "c2_heap_new_len": 41, "c2_heap_new_bytes_ok": 1, "c2_heap_kept": 1,
        "c4_sz": sz, "c4_align": align, "c4_elem": 4, "c4_sso": 3,
        "c4_sso_len": 3, "c4_sso_eq": 1, "c4_sso_push_len": 4, "c4_sso_push_cap": 7,
        "c4_heap_len": 40, "c4_heap_cap": 40, "c4_heap_eq": 1, "c4_heap_freed": 1,
        "c4_heap_new_len": 41, "c4_heap_new_bytes_ok": 1, "c4_heap_kept": 1,
        "wchar_bytes": 2,          # Windows: wchar_t la 2 byte, khong phai 4
    }
    return w


def main() -> int:
    total = 0
    bad = 0
    for arch in ("x64", "x86"):
        got = build_and_run(arch)
        want = ky_vong(arch)
        for key, w in want.items():
            total += 1
            g = got.get(key)
            ok = g == w
            if not ok:
                bad += 1
            print("%-4s %-4s %-24s got=%-6s want=%s" % (
                "OK" if ok else "FAIL", arch, key, g, w))

    print()
    print("%d/%d kiem tra dat" % (total - bad, total))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
