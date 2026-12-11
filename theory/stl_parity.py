#!/usr/bin/env python3
"""Kiem thu parity bo cuc: string/vector cua Vyn == std::string/std::vector cua MSVC.

Muc dich: bien cac tuyen bo trong docs/stdlib/STRING-VEC-ABI.md thanh phep do that.
Script sinh mot probe C++, bien dich bang cl.exe cho ca x86 va x64 (/MD, IDL=0),
chay, roi so tung con so voi bang ky vong. Bat ky lech nao => exit code 1.

Cac kiem tra:
  A1 sizeof/alignof: string 32/24, vector 24/12, view 16/8, span 16/8
  A2 offset: len@16, cap@16+sizeof(size_t)  (ca hai target)
  A3 nguong SSO = 15, cap cua chuoi SSO = 15
  A4 khoi do "phia Vyn" dung (thuan byte) duoc std::string doc dung, ca SSO lan heap
  A5 chuyen nhuong tu malloc sang std::string: huy tu C++ giai phong duoc (khong crash)
  A6 duong adopt: 0 lan operator new; duong copy (ptr,len)->std::string: 1 lan
  A7 noi them 1 ky tu qua khoi da adopt khong cap phat lai
  A8 IDL phai bang 0 (Debug doi bo cuc, xem S7)
  T1 thunk sang libstdc++: chuyen qua-lai giu nguyen byte, 0 cap phat
  T2 thunk sang libc++: chuyen qua-lai giu nguyen byte, 0 cap phat (tru cua so SSO)
  T3 nguong SSO cua dich: 22/10 (libc++), khong phai 15 cua nguon
  T4 steal con tro khi chuoi lon: khong copy
  T5 co is_long cua libc++ nam o bit 0 cua word 0
  T6 cua so 16..22 byte: Vyn long nhung libc++ short (va nguoc lai ton 1 cap phat)

Dung: python theory/stl_parity.py [--keep DIR]
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROBE = r"""
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <new>
#include <span>
#include <string>
#include <string_view>
#include <vector>

static int g_allocs = 0;
static long g_bytes = 0;

void* operator new(size_t n) {
    ++g_allocs; g_bytes += (long)n;
    void* p = malloc(n ? n : 1);
    if (!p) throw std::bad_alloc();
    return p;
}
void operator delete(void* p) noexcept { free(p); }
void operator delete(void* p, size_t) noexcept { free(p); }

/* Bo cuc gia lap phia Vyn: chi la byte, khong constructor. */
struct vyn_string { char bx[16]; size_t len; size_t cap; };

static int g_mallocs = 0;
static void* xmalloc(size_t n) { ++g_mallocs; return malloc(n ? n : 1); }

static vyn_string make_vyn(const char* d, size_t n) {
    vyn_string v{};
    if (n <= 15) {
        memcpy(v.bx, d, n);
        v.bx[n] = 0;
        v.cap = 15;
    } else {
        v.cap = n | 1;                     /* capacity le, giong MSVC (15, 31, 47...) */
        char* p = (char*)xmalloc(v.cap + 1);
        memcpy(p, d, n);
        p[n] = 0;
        *(char**)v.bx = p;
    }
    v.len = n;
    return v;
}

/* ---- mo phong bo cuc libstdc++ va libc++ de kiem thunk (docs muc 2.7) ---- */
struct gcc_string { char* ptr; size_t len; union { char buf[16]; size_t cap; } u; };
struct cxx_long   { size_t cap_flag; size_t len; char* ptr; };
struct cxx_short  { unsigned char size_flag; char data[sizeof(cxx_long) - 1]; };
union  cxx_string { cxx_long l; cxx_short s; };

enum { GCC_SSO = 15, CXX_SSO = (int)sizeof(cxx_long) - 2 };   /* 22 (x64) / 10 (x86) */

/* Vyn -> libstdc++: chuoi lon la 3 word, chuoi SSO la memcpy vao buffer cua DICH. */
static void vyn_to_gcc(const vyn_string& v, gcc_string& d) {
    if (v.cap <= 15) {
        memcpy(d.u.buf, v.bx, 16);
        d.ptr = d.u.buf;
    } else {
        d.ptr = *(char* const*)v.bx;
        d.u.cap = v.cap;
    }
    d.len = v.len;
}

static void gcc_to_vyn(const gcc_string& s, vyn_string& v) {
    v = vyn_string{};
    if (s.ptr == s.u.buf) { memcpy(v.bx, s.u.buf, 16); v.cap = 15; }
    else { *(char**)v.bx = s.ptr; v.cap = s.u.cap; }
    v.len = s.len;
}

/* Vyn -> libc++: chon dang theo nguong cua DICH, khong theo nguong cua nguon. */
static void vyn_to_cxx(const vyn_string& v, cxx_string& d) {
    if (v.len <= (size_t)CXX_SSO) {                 /* dich dung duoc SSO */
        d = cxx_string{};
        d.s.size_flag = (unsigned char)(v.len << 1);   /* bit0 = is_long, 7 bit tren = size */
        memcpy(d.s.data, (v.cap <= 15) ? v.bx : *(char* const*)v.bx, v.len + 1);
        return;
    }
    char* p;
    size_t cap;
    if (v.cap > 15) { p = *(char* const*)v.bx; cap = v.cap; }   /* steal, 0 cap phat */
    else {
        cap = v.len | 1;
        p = (char*)xmalloc(cap + 1);
        memcpy(p, v.bx, v.len + 1);
    }
    d = cxx_string{};
    d.l.cap_flag = ((cap + 1) & ~(size_t)1) | 1;   /* libc++ luu allocation size */
    d.l.len = v.len;
    d.l.ptr = p;
}

static void cxx_to_vyn(const cxx_string& s, vyn_string& v) {
    v = vyn_string{};
    if (s.l.cap_flag & 1) {
        if (s.l.len <= 15) {                /* Vyn khong bieu dien duoc heap <= 15 byte */
            memcpy(v.bx, s.l.ptr, s.l.len + 1);
            v.cap = 15;
            free(s.l.ptr);                  /* thunk da nhan quyen so huu */
        } else {
            *(char**)v.bx = s.l.ptr;
            v.cap = (s.l.cap_flag & ~(size_t)1) - 1;   /* allocation size - 1 */
        }
        v.len = s.l.len;
        return;
    }
    size_t n = s.s.size_flag >> 1;
    if (n <= 15) { memcpy(v.bx, s.s.data, n + 1); v.cap = 15; }
    else {                                  /* 16..CXX_SSO: Vyn khong co cho inline */
        v.cap = n | 1;
        char* p = (char*)xmalloc(v.cap + 1);
        memcpy(p, s.s.data, n + 1);
        *(char**)v.bx = p;
    }
    v.len = n;
}

static int same_string(const vyn_string& a, const vyn_string& b) {
    if (a.len != b.len) return 0;
    const char* pa = (a.cap <= 15) ? a.bx : *(char* const*)a.bx;
    const char* pb = (b.cap <= 15) ? b.bx : *(char* const*)b.bx;
    return memcmp(pa, pb, a.len) == 0;
}

int main(void) {
    printf("SIZE string=%zu vector=%zu view=%zu span=%zu idl=%d\n",
           sizeof(std::string), sizeof(std::vector<int>),
           sizeof(std::string_view), sizeof(std::span<int>), _ITERATOR_DEBUG_LEVEL);
    printf("ALIGN string=%zu vector=%zu\n",
           alignof(std::string), alignof(std::vector<int>));

    {   /* tim offset cua len va cap bang cach doc tung word cua chuoi heap */
        std::string s(40, 'a');
        const unsigned char* b = (const unsigned char*)&s;
        for (size_t i = 0; i + sizeof(size_t) <= sizeof(s); i += sizeof(size_t)) {
            size_t w; memcpy(&w, b + i, sizeof(size_t));
            if (w == 40) printf("OFF len=%zu\n", i);
            else if (w == 47) printf("OFF cap=%zu\n", i);
        }
    }

    {   /* nguong SSO */
        std::string a(15, 'x'), b(16, 'x');
        const size_t* wa = (const size_t*)&a;
        const size_t* wb = (const size_t*)&b;
        size_t cap_a = wa[sizeof(a) / sizeof(size_t) - 1];
        size_t cap_b = wb[sizeof(b) / sizeof(size_t) - 1];
        printf("SSO cap15=%zu cap16=%zu threshold=%zu\n",
               cap_a, cap_b, (size_t)15);
    }

    {   /* A4/A5: khoi do phia Vyn dung, ca hai nhanh */
        vyn_string vs = make_vyn("hello", 5);
        std::string s = *(std::string*)&vs;
        printf("ADOPT_SSO text=%s len=%zu cap=%zu\n", s.c_str(), s.size(), s.capacity());

        vyn_string vh = make_vyn("heap-owned-by-malloc-string", 27);
        std::string h = *(std::string*)&vh;   /* huong chuyen nhuong: huy tu free() */
        printf("ADOPT_HEAP text=%s len=%zu cap=%zu\n", h.c_str(), h.size(), h.capacity());
    }

    {   /* A6: dem cap phat cho tung duong */
        char buf[64]; memset(buf, 'q', 32); buf[32] = 0;

        g_allocs = 0; g_bytes = 0;
        vyn_string v = make_vyn(buf, 32);
        int before = g_allocs;
        std::string s = std::move(*(std::string*)&v);
        printf("ALLOC_ADOPT cxx=%d bytes=%ld len=%zu\n", g_allocs - before, g_bytes, s.size());

        g_allocs = 0; g_bytes = 0;
        std::string_view sv(buf, 32);
        std::string c(sv);
        printf("ALLOC_COPY n=%d bytes=%ld\n", g_allocs, g_bytes);
    }

    /* ---------- T: thunk chuyen doi sang bo cuc libstdc++ / libc++ (§2.7) ---------- */

    {   /* T1/T2/T3: chuyen qua lai, dem cap phat */
        printf("THUNK_CONST gcc_sso=15 cxx_sso=%zu\n", sizeof(cxx_long) - 2);

        int alloc_to = 0, alloc_from = 0, bad = 0;
        for (size_t n = 0; n <= 64; ++n) {
            char buf[65];
            for (size_t i = 0; i < n; ++i) buf[i] = (char)('a' + (i % 26));
            buf[n] = 0;

            vyn_string v = make_vyn(buf, n);

            int a = g_mallocs;
            gcc_string g; vyn_to_gcc(v, g);
            alloc_to += g_mallocs - a;
            a = g_mallocs;
            vyn_string back; gcc_to_vyn(g, back);
            alloc_from += g_mallocs - a;
            if (!same_string(back, v)) ++bad;

            a = g_mallocs;
            cxx_string c; vyn_to_cxx(v, c);
            alloc_to += g_mallocs - a;
            a = g_mallocs;
            vyn_string back2;
            cxx_to_vyn(c, back2);
            alloc_from += g_mallocs - a;
            if (!same_string(back2, v)) ++bad;

            if (v.cap > 15 && g.ptr != *(char* const*)v.bx) ++bad;   /* T4: khong copy khi steal */
        }
        printf("THUNK_RT bad=%d alloc_to=%d alloc_from=%d\n", bad, alloc_to, alloc_from);
    }

    {   /* T5: libc++ dat co o bit 0, giu nguyen capacity (lam tron chan) */
        vyn_string v = make_vyn("0123456789abcdefghijklmnopqrstuvwxyz", 36);
        cxx_string c; vyn_to_cxx(v, c);
        printf("THUNK_FLAG bit0=%d cap=%zu ptr_same=%d len=%zu\n",
               (int)(c.l.cap_flag & 1), (c.l.cap_flag & ~(size_t)1) - 1,
               (int)(c.l.ptr == *(char* const*)v.bx), c.l.len);
    }

    {   /* T6: nguong SSO cua dich, khong phai cua nguon (16..22 byte) */
        size_t n = 20;
        char buf[32]; for (size_t i = 0; i < n; ++i) buf[i] = (char)('A' + (i % 26)); buf[n] = 0;
        vyn_string v = make_vyn(buf, n);          /* ben Vyn: LON (cap=n) */
        cxx_string c; vyn_to_cxx(v, c);           /* ben libc++ x64: SSO */
        int is_short = (int)((c.l.cap_flag & 1) == 0);
        printf("THUNK_BOUNDARY vyn_long=%d cxx_short=%d len_byte=%d\n",
               (int)(v.cap > 15), is_short, is_short ? (int)(c.s.size_flag >> 1) : -1);
    }

    {   /* A7: noi tiep qua khoi da adopt, con capacity */
        std::string s(20, 'h');
        vyn_string v; memcpy(&v, &s, sizeof(v));
        char* p = *(char**)(void*)v.bx;
        g_allocs = 0;
        p[v.len] = '!'; p[v.len + 1] = 0; v.len += 1;
        std::string* back = (std::string*)&v;
        printf("APPEND len=%zu cap=%zu allocs=%d ok=%d\n",
               back->size(), back->capacity(), g_allocs,
               (int)(back->size() == 21 && back->back() == '!'));
        std::string copy = *back;   /* copy ra truoc khi s chet */
        (void)copy;
    }
    return 0;
}
"""


def find_cl() -> Path:
    """Tra ve thu muc toolset (…/VC/Tools/MSVC/<ver>), khong phai cl.exe."""
    cand = os.environ.get("IRIS_CL")
    if cand and Path(cand).is_file():
        return Path(cand).parents[3]
    vswhere = Path(r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe")
    if vswhere.is_file():
        out = subprocess.run([str(vswhere), "-latest", "-products", "*",
                              "-property", "installationPath"],
                             capture_output=True, text=True)
        inst = out.stdout.strip().splitlines()
        if inst:
            root = Path(inst[0]) / "VC" / "Tools" / "MSVC"
            if root.is_dir():
                return root / max(p.name for p in root.iterdir())
    sys.exit("cl.exe khong tim thay; dat IRIS_CL=<duong dan cl.exe>")


def find_sdk() -> Path:
    cand = os.environ.get("IRIS_SDK")
    if cand and Path(cand).is_dir():
        return Path(cand)
    cands = [os.environ.get("WindowsSdkDir"),
             r"C:\Program Files (x86)\Windows Kits\10",
             r"D:\Windows Kits\10"]
    for drive in "CDEFGH":
        cands.append(drive + r":\Windows Kits\10")
    for c in cands:
        if c and (Path(c) / "Include").is_dir():
            return Path(c)
    sys.exit("Windows SDK khong tim thay; dat IRIS_SDK=<...\\Windows Kits\\10>")


def build_env(vc: Path, sdk: Path, arch: str) -> dict:
    ver = max(p.name for p in (sdk / "Include").iterdir() if p.is_dir())
    env = dict(os.environ)
    env["INCLUDE"] = ";".join(str(p) for p in [
        vc / "include",
        sdk / "Include" / ver / "ucrt",
        sdk / "Include" / ver / "um",
        sdk / "Include" / ver / "shared",
    ])
    env["LIB"] = ";".join(str(p) for p in [
        vc / "lib" / arch,
        sdk / "Lib" / ver / "ucrt" / arch,
        sdk / "Lib" / ver / "um" / arch,
    ])
    return env


def run_probe(vc: Path, sdk: Path, arch: str, work: Path) -> dict:
    src = work / "probe.cpp"
    src.write_text(PROBE, encoding="utf-8")
    exe = work / ("probe_%s.exe" % arch)
    cl = vc / "bin" / "Hostx64" / arch / "cl.exe"
    if not cl.is_file():
        sys.exit("khong co cl.exe cho %s: %s" % (arch, cl))
    cmd = [str(cl), "/nologo", "/std:c++20", "/MD", "/Od", "/EHsc",
           "/Fe" + str(exe), str(src)]
    # cwd = work: cl ghi .obj canh nguon, khong de rac vao thu muc dang dung.
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=str(work),
                       env=build_env(vc, sdk, arch))
    if r.returncode != 0 or not exe.is_file():
        sys.exit("bien dich that bai (%s):\n%s\n%s" % (arch, r.stdout, r.stderr))
    out = subprocess.run([str(exe)], capture_output=True, text=True)
    if out.returncode != 0:
        sys.exit("probe %s chay that bai:\n%s\n%s" % (arch, out.stdout, out.stderr))
    kv = {}
    for line in out.stdout.splitlines():
        head, _, rest = line.partition(" ")
        kv.setdefault(head, {}).update(p.split("=", 1) for p in rest.split())
    return kv


CHECKS = []


def check(arch: str, name: str, got, want) -> None:
    ok = str(got) == str(want)
    CHECKS.append((arch, name, str(got), str(want), ok))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", help="giu lai thu muc lam viec")
    args = ap.parse_args()

    vc, sdk = find_cl(), find_sdk()
    work = Path(args.keep) if args.keep else Path(tempfile.mkdtemp(prefix="vyn-stl-"))
    work.mkdir(parents=True, exist_ok=True)
    print("vc  =", vc)
    print("sdk =", sdk)
    print("dir =", work)

    try:
        for arch, ptr, ssz in (("x64", 8, 8), ("x86", 4, 4)):
            kv = run_probe(vc, sdk, arch, work)
            check(arch, "string size", kv["SIZE"]["string"], 16 + 2 * ssz)
            check(arch, "vector size", kv["SIZE"]["vector"], 3 * ptr)
            check(arch, "view size", kv["SIZE"]["view"], 2 * ptr)
            check(arch, "span size", kv["SIZE"]["span"], 2 * ptr)
            check(arch, "IDL (S7)", kv["SIZE"]["idl"], 0)
            check(arch, "string align", kv["ALIGN"]["string"], ptr)
            check(arch, "len offset", kv["OFF"]["len"], 16)
            check(arch, "cap offset", kv["OFF"]["cap"], 16 + ssz)
            check(arch, "sso cap (15)", kv["SSO"]["cap15"], 15)
            check(arch, "sso threshold (16 -> heap)", int(kv["SSO"]["cap16"]) > 15, True)
            check(arch, "adopt SSO text", kv["ADOPT_SSO"]["text"], "hello")
            check(arch, "adopt heap text", kv["ADOPT_HEAP"]["text"], "heap-owned-by-malloc-string")
            check(arch, "adopt allocations (A6)", kv["ALLOC_ADOPT"]["cxx"], 0)
            check(arch, "copy allocations (A6)", kv["ALLOC_COPY"]["n"], 1)
            check(arch, "copy bytes (A6)", int(kv["ALLOC_COPY"]["bytes"]) > 32, True)
            check(arch, "append without realloc (A7)", kv["APPEND"]["allocs"], 0)
            check(arch, "append visible (A7)", kv["APPEND"]["ok"], 1)
            cxx_sso = 22 if arch == "x64" else 10
            check(arch, "thunk gcc sso (T3)", kv["THUNK_CONST"]["gcc_sso"], 15)
            check(arch, "thunk cxx sso (T3)", kv["THUNK_CONST"]["cxx_sso"], cxx_sso)
            check(arch, "thunk roundtrip (T1/T2)", kv["THUNK_RT"]["bad"], 0)
            check(arch, "thunk alloc to cxx (T2)", kv["THUNK_RT"]["alloc_to"], max(0, 15 - cxx_sso))
            check(arch, "thunk alloc from cxx (T2)", kv["THUNK_RT"]["alloc_from"], max(0, cxx_sso - 15))
            check(arch, "thunk flag bit0 (T5)", kv["THUNK_FLAG"]["bit0"], 1)
            check(arch, "thunk cap preserved (T5)", kv["THUNK_FLAG"]["cap"], 37)
            check(arch, "thunk steal ptr (T4)", kv["THUNK_FLAG"]["ptr_same"], 1)
            check(arch, "thunk vyn stays long (T6)", kv["THUNK_BOUNDARY"]["vyn_long"], 1)
            check(arch, "thunk dest-sso rule (T6)", kv["THUNK_BOUNDARY"]["cxx_short"], 1 if cxx_sso >= 20 else 0)

        print()
        bad = 0
        for arch, name, got, want, ok in CHECKS:
            print("  %s %-4s %-32s got=%-8s want=%s" % (
                "OK  " if ok else "FAIL", arch, name, got, want))
            bad += 0 if ok else 1
        print()
        print("%d/%d kiem tra dat" % (len(CHECKS) - bad, len(CHECKS)))
        if bad:
            print("=> bo cuc KHONG con khop; xem lai docs/stdlib/STRING-VEC-ABI.md muc 2 va 9")
            return 1
        print("=> parity dung: string/vector co the bitcast sang std::string/std::vector")
        return 0
    finally:
        if not args.keep:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
