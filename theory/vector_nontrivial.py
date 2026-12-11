#!/usr/bin/env python3
"""vector<T> voi T khong trivial: cai gi phai xay ra khi di chuyen va khi huy.

Do tren cl.exe (/MD, x64 + x86). Moi dong la mot so do duoc, doi chieu KY_VONG.

Bon nhom so:
  (A) huy      : vector<T> huy tung phan tu -- dem ~T()
  (B) growth   : vector<T> MOVE-CONSTRUCT tung phan tu, khong memcpy
  (C) trivial  : vector<Plain> realloc bang memcpy, 0 ctor/dtor
  (D) memcpy   : neu Vyn tu memcpy phan tu thi hong o dau -- va o dau thi KHONG hong

(D) la phan quan trong nhat, va ket qua trai voi truc giac: memcpy mot
std::string SSO la DUNG (ky tu nam trong object), nhung memcpy mot std::string
DAI thi hai object cung tro mot khoi heap -> double free.

Chay: python theory/vector_nontrivial.py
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
#include <cstring>
#include <string>
#include <vector>

static long g_dtor = 0, g_move = 0, g_copy = 0;

// Hook operator delete de dem lan giai phong va phat hien double free
// ma khong that su free lan hai (tranh crash khi dang do).
static void* g_freed[64];
static long g_nfreed = 0, g_double = 0;

void* operator new(size_t n) { return std::malloc(n ? n : 1); }
void operator delete(void* p) noexcept {
    if (p) {
        for (long i = 0; i < g_nfreed; ++i) {
            if (g_freed[i] == p) { ++g_double; return; }   // double free: khong free lai
        }
        if (g_nfreed < 64) g_freed[g_nfreed++] = p;
        std::free(p);
    }
}
void operator delete(void* p, size_t) noexcept { operator delete(p); }

struct Counted {
    int v;
    Counted() : v(0) {}                    // resize(n) can default-construct
    explicit Counted(int x) : v(x) {}
    Counted(const Counted& o) : v(o.v) { ++g_copy; }
    Counted(Counted&& o) noexcept : v(o.v) { o.v = -1; ++g_move; }
    Counted& operator=(const Counted& o) { v = o.v; ++g_copy; return *this; }
    Counted& operator=(Counted&& o) noexcept { v = o.v; o.v = -1; ++g_move; return *this; }
    ~Counted() { ++g_dtor; }
};

struct Plain { int a; long b; };

int main() {
    // (A) huy: n phan tu => n lan ~T(). Do bang delta quanh scope huy.
    {
        std::vector<Counted> v;
        v.reserve(3);
        v.emplace_back(1); v.emplace_back(2); v.emplace_back(3);
        long before = g_dtor;
        { std::vector<Counted> t = std::move(v); }
        std::printf("destroy_dtors_3|%ld\n", g_dtor - before);
    }
    {
        long before = g_dtor;
        { std::vector<Counted> v; v.resize(7); }
        std::printf("destroy_dtors_7|%ld\n", g_dtor - before);
    }

    // (B) growth: reserve(3), emplace 3 (khong temp), roi emplace thu 4
    {
        std::vector<Counted> v;
        v.reserve(3);
        v.emplace_back(1); v.emplace_back(2); v.emplace_back(3);
        long d0 = g_dtor, m0 = g_move, c0 = g_copy;
        v.emplace_back(4);
        std::printf("grow_moves|%ld\n", g_move - m0);
        std::printf("grow_copies|%ld\n", g_copy - c0);
        std::printf("grow_dtors|%ld\n", g_dtor - d0);
        std::printf("grow_no_copy|%d\n", (g_copy - c0) == 0 ? 1 : 0);
    }

    // (C) trivial T: realloc bang memcpy, khong ctor/dtor
    {
        std::vector<Plain> v;
        v.reserve(2);
        Plain p{1, 2};
        v.push_back(p); v.push_back(p);
        unsigned char* before = (unsigned char*)v.data();
        v.push_back(p);
        std::printf("trivial_moved_ptr_changed|%d\n", (unsigned char*)v.data() != before ? 1 : 0);
        std::printf("trivial_values_ok|%d\n",
                    (v[0].a == 1 && v[0].b == 2 && v[2].a == 1) ? 1 : 0);
    }

    // (D1) memcpy mot std::string SSO: DUNG, vi ky tu nam trong chinh object
    {
        std::string s = "ssotiny";                       // 7 ky tu -> SSO
        std::printf("sso_is_short|%d\n", s.capacity() <= 15 ? 1 : 0);
        alignas(std::string) unsigned char buf[sizeof(std::string)];
        std::memcpy(buf, &s, sizeof s);
        std::string* cp = reinterpret_cast<std::string*>(buf);
        const char* d = cp->data();
        const bool inside_src = (d >= (const char*)&s && d < (const char*)&s + sizeof(std::string));
        std::printf("sso_memcpy_ptr_not_into_src|%d\n", inside_src ? 0 : 1);
        std::printf("sso_memcpy_value_ok|%d\n", std::strcmp(cp->c_str(), "ssotiny") == 0 ? 1 : 0);
    }

    // (D2) memcpy mot std::string DAI roi HUY CA HAI: hai chu so huu mot khoi
    {
        g_nfreed = 0; g_double = 0;
        {
            std::string s(40, 'x');                      // 40 ky tu -> heap
            std::printf("long_is_heap|%d\n", s.capacity() > 15 ? 1 : 0);
            alignas(std::string) unsigned char buf[sizeof(std::string)];
            std::memcpy(buf, &s, sizeof s);
            std::string* cp = reinterpret_cast<std::string*>(buf);
            std::printf("long_memcpy_two_owners|%d\n", cp->data() == s.data() ? 1 : 0);
            cp->~basic_string();                         // huy ban sao
            s.~basic_string();                           // huy ban goc -> free lan hai
            std::memset(&s, 0, sizeof s);                // khong de dtor chay lai
        }
        std::printf("long_memcpy_double_free|%ld\n", g_double);
    }

    // (D2b) memcpy roi CHI huy ban sao (kieu "relocate", bo qua dtor cua nguon):
    //       voi MSVC string thi DUNG, vi du lieu SSO nam trong object va con tro
    //       heap khong mang offset. Day la ly do KHONG duoc phep ket luan vot:
    //       memcpy la sai voi T tong quat, nhung dung voi std::string.
    {
        g_nfreed = 0; g_double = 0;
        long d0 = g_dtor;
        {
            std::string s(40, 'z');
            alignas(std::string) unsigned char buf[sizeof(std::string)];
            std::memcpy(buf, &s, sizeof s);
            std::string* cp = reinterpret_cast<std::string*>(buf);
            std::printf("relocate_value_ok|%d\n",
                        (cp->size() == 40 && (*cp)[0] == 'z') ? 1 : 0);
            cp->~basic_string();
            std::memset(&s, 0, sizeof s);                // nguon coi nhu da move
        }
        std::printf("relocate_double_free|%ld\n", g_double);
        (void)d0;
    }

    // (E) T tu tro vao chinh no: memcpy PHA vo, move-ctor thi khong
    {
        struct SelfRef {
            int v;
            int* p;
            SelfRef() : v(7), p(&v) {}
            SelfRef(SelfRef&& o) noexcept : v(o.v), p(&v) {}
            ~SelfRef() {}
        };
        SelfRef a;
        std::printf("selfref_before|%d\n", *a.p == 7 ? 1 : 0);
        alignas(SelfRef) unsigned char buf[sizeof(SelfRef)];
        std::memcpy(buf, &a, sizeof a);
        SelfRef* m = reinterpret_cast<SelfRef*>(buf);
        std::printf("memcpy_selfref_broken|%d\n",
                    (m->p == &a.v && m->p != &m->v) ? 1 : 0);
        SelfRef n = std::move(a);
        std::printf("move_selfref_ok|%d\n", n.p == &n.v ? 1 : 0);
    }

    // (D3) doi chung: move-ctor thi dung — nguon bi rong, chi mot chu so huu
    {
        std::string s(40, 'y');
        std::string t = std::move(s);
        std::printf("move_one_owner|%d\n", t.data() != s.data() ? 1 : 0);
        std::printf("move_src_emptied|%d\n", s.empty() ? 1 : 0);
        std::printf("move_value_ok|%d\n", t.size() == 40 && t[0] == 'y' ? 1 : 0);
    }

    std::printf("vec_int_sz|%zu\n", sizeof(std::vector<int>));
    std::printf("vec_str_sz|%zu\n", sizeof(std::vector<std::string>));
    std::printf("same_size|%d\n",
                sizeof(std::vector<int>) == sizeof(std::vector<std::string>) ? 1 : 0);
    return 0;
}
"""

KY_VONG = {
    "x64": {
        "destroy_dtors_3": 3, "destroy_dtors_7": 7,
        "grow_moves": 3, "grow_copies": 0, "grow_dtors": 3, "grow_no_copy": 1,
        "trivial_moved_ptr_changed": 1, "trivial_values_ok": 1,
        "sso_is_short": 1, "sso_memcpy_ptr_not_into_src": 1, "sso_memcpy_value_ok": 1,
        "long_is_heap": 1, "long_memcpy_two_owners": 1, "long_memcpy_double_free": 1,
        "relocate_value_ok": 1, "relocate_double_free": 0,
        "selfref_before": 1, "memcpy_selfref_broken": 1, "move_selfref_ok": 1,
        "move_one_owner": 1, "move_src_emptied": 1, "move_value_ok": 1,
        "vec_int_sz": 24, "vec_str_sz": 24, "same_size": 1,
    },
    "x86": {
        "destroy_dtors_3": 3, "destroy_dtors_7": 7,
        "grow_moves": 3, "grow_copies": 0, "grow_dtors": 3, "grow_no_copy": 1,
        "trivial_moved_ptr_changed": 1, "trivial_values_ok": 1,
        "sso_is_short": 1, "sso_memcpy_ptr_not_into_src": 1, "sso_memcpy_value_ok": 1,
        "long_is_heap": 1, "long_memcpy_two_owners": 1, "long_memcpy_double_free": 1,
        "relocate_value_ok": 1, "relocate_double_free": 0,
        "selfref_before": 1, "memcpy_selfref_broken": 1, "move_selfref_ok": 1,
        "move_one_owner": 1, "move_src_emptied": 1, "move_value_ok": 1,
        "vec_int_sz": 12, "vec_str_sz": 12, "same_size": 1,
    },
}


def build_and_run(arch: str) -> dict:
    vc = find_vcvars(arch)
    if vc is None:
        sys.exit("khong thay vcvars cho " + arch)
    work = Path(tempfile.mkdtemp(prefix="iris-vnt-"))
    src = work / "vnt.cpp"
    src.write_text(PROBE, encoding="utf-8")
    exe = work / "vnt.exe"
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


def main() -> int:
    total = 0
    bad = 0
    for arch in ("x64", "x86"):
        got = build_and_run(arch)
        want = KY_VONG[arch]
        for key, w in want.items():
            total += 1
            g = got.get(key)
            ok = g == w
            if not ok:
                bad += 1
            print("%-4s %-4s %-30s got=%-6s want=%s" % (
                "OK" if ok else "FAIL", arch, key, g, w))
    print()
    print("%d/%d kiem tra dat" % (total - bad, total))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
