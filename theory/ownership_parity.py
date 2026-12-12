#!/usr/bin/env python3
"""Kiem chung hop dong so huu: unique_ptr/shared_ptr cua Vyn co bit-tuong thich voi
std::unique_ptr/std::shared_ptr cua MSVC khong, va cai gi phai dung khi khong the.

Vyn muon TEN cua STL CHI KHI bitcast duoc: unique_ptr<T> (do o day).
Kieu so huu dem tham chieu co ten rieng (rc_ptr/arc_ptr), khong bitcast
std::shared_ptr (O5) — nen ten khong hua bo cuc.

Moi dong in ra la mot con so do duoc tu cl.exe (/MD, x86 + x64), roi duoc doi
chieu voi ky vong trong KY_VONG. Khong co khang dinh nao trong
docs/stdlib/OWNERSHIP-ABI.md ma khong co dong tuong ung o day.

Chay: python theory/ownership_parity.py
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from abi_crosslink import find_vcvars  # noqa: E402
from abi_sweep import CLANG  # noqa: E402

PROBE = r"""
#include <cstdio>
#include <cstddef>
#include <cstdlib>
#include <memory>
#include <string>
#include <vector>

static long g_new = 0, g_del = 0, g_dtor = 0;

void* operator new(size_t n) { ++g_new; return std::malloc(n ? n : 1); }
void operator delete(void* p) noexcept { ++g_del; std::free(p); }
void operator delete(void* p, size_t) noexcept { ++g_del; std::free(p); }

struct C { int v; ~C() { ++g_dtor; } };
struct B { virtual ~B() { ++g_dtor; } };
struct Ptr1 { C* p; };                       // unique_ptr<T> cua Vyn: mot tu
struct PtrDeleter { C* p; void (*del)(C*); };// unique_ptr<T, D>: hai tu

static void my_delete(C* p) { p->~C(); std::free(p); }

int main() {
    std::printf("sizeof_up|%zu\n", sizeof(std::unique_ptr<C>));
    std::printf("align_up|%zu\n", alignof(std::unique_ptr<C>));
    std::printf("sizeof_up_del|%zu\n", sizeof(std::unique_ptr<C, void(*)(C*)>));
    std::printf("sizeof_shared|%zu\n", sizeof(std::shared_ptr<C>));
    std::printf("sizeof_ptr1|%zu\n", sizeof(Ptr1));
    std::printf("sizeof_ptrdel|%zu\n", sizeof(PtrDeleter));

    {   // nhuong quyen: Ptr1 bitcast -> unique_ptr, reset() phai huy dung 1 lan
        g_dtor = 0; g_del = 0;
        Ptr1 box{ new C{7} };
        std::unique_ptr<C>& up = reinterpret_cast<std::unique_ptr<C>&>(box);
        std::printf("adopt_value|%d\n", up->v);
        up.reset();
        std::printf("adopt_dtor|%ld\n", g_dtor);
        std::printf("adopt_null_after|%d\n", box.p == nullptr ? 1 : 0);
    }

    {   // hai tu: MSVC dat deleter o WORD 0, con tro o word 1
        g_dtor = 0;
        std::unique_ptr<C, void(*)(C*)> up2(new C{1}, my_delete);
        unsigned char* raw = (unsigned char*)&up2;
        std::printf("updel_word0_is_del|%d\n", *(void**)raw == (void*)&my_delete ? 1 : 0);
        std::printf("updel_word1_is_ptr|%d\n",
                    *(void**)(raw + sizeof(void*)) != nullptr ? 1 : 0);
        up2.reset();
        std::printf("updel_dtor|%ld\n", g_dtor);
    }

    {   // da hinh: delete qua base -> phai goi ??_G, khong phai dtor thuong
        g_dtor = 0;
        std::unique_ptr<B> up3(new B);
        up3.reset();
        std::printf("poly_dtor|%ld\n", g_dtor);
    }

    {   // shared_ptr: control block rieng => khong the bitcast arc_ptr cua Vyn
        g_new = 0;
        std::shared_ptr<C> s(new C{2});
        std::printf("shared_alloc_split|%ld\n", g_new);
        g_new = 0;
        std::shared_ptr<C> t = std::make_shared<C>(C{3});
        std::printf("shared_alloc_one|%ld\n", g_new);
    }

    {   // move cua unique_ptr khong huy, khong cap phat
        g_dtor = 0; g_new = 0; g_del = 0;
        std::unique_ptr<C> a(new C{4});
        g_new = 0;
        std::unique_ptr<C> b = std::move(a);
        std::printf("move_dtor|%ld\n", g_dtor);
        std::printf("move_alloc|%ld\n", g_new);
        std::printf("move_src_null|%d\n", a == nullptr ? 1 : 0);
        b.reset();
        std::printf("move_release_dtor|%ld\n", g_dtor);
    }

    {   // bay cua vector<T> khong trivial: cung 24 B, nhung doi hoi huy tung phan tu
        std::printf("vec_int|%zu\n", sizeof(std::vector<int>));
        std::printf("vec_string|%zu\n", sizeof(std::vector<std::string>));
        g_dtor = 0;
        {
            std::vector<C> v;
            v.reserve(3);
            v.push_back(C{1}); v.push_back(C{2}); v.push_back(C{3});
        }
        std::printf("vec_dtor_calls|%d\n", g_dtor > 0 ? 1 : 0);
    }

    {   // Ptr1 phai dung offset 0 cho con tro
        Ptr1 box{ (C*)0x1000 };
        std::printf("ptr1_offset|%d\n", (int)offsetof(Ptr1, p));
        std::printf("ptr1_roundtrip|%d\n", box.p == (C*)0x1000 ? 1 : 0);
    }
    return 0;
}
"""

IR_PROBE = r"""
struct S { virtual ~S() {} virtual int f() { return 1; } };
struct A { alignas(32) char c[32]; };
S g;                                  // ODR-use => vtable duoc phat
void* mk() { return new A; }
int kill(S* p) { int r = p->f(); delete p; return r; }
"""


def build_and_run(arch: str) -> dict:
    vc = find_vcvars(arch)
    if vc is None:
        sys.exit("khong thay vcvars cho " + arch)
    work = Path(tempfile.mkdtemp(prefix="iris-own-"))
    src = work / "own.cpp"
    src.write_text(PROBE, encoding="utf-8")
    exe = work / "own.exe"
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


def ir_facts() -> dict:
    """clang sinh IR: ??_G co mat, va new cua kieu qua-aligned goi ham rieng."""
    work = Path(tempfile.mkdtemp(prefix="iris-own-ir-"))
    src = work / "ir.cpp"
    src.write_text(IR_PROBE, encoding="utf-8")
    ir = work / "ir.ll"
    r = subprocess.run([CLANG, "-target", "x86_64-pc-windows-msvc", "-O0", "-S",
                        "-emit-llvm", str(src), "-o", str(ir)], capture_output=True, text=True)
    text = ir.read_text(encoding="utf-8") if r.returncode == 0 and ir.exists() else ""
    if not text:
        return {"has_deleting_dtor": None, "vtable_slot0_is_deleting_dtor": None,
                "aligned_new_used": None}
    # Bo cuc do duoc: COL (RTTI) nam NGAY TRUOC bang, roi ??_G la slot 0, roi ?f.
    # Tuc vftable[0] = ??_G, vfptr[-1] = COL — dung ABI-VTABLE §1.2.
    order = '[ptr @"??_R4S@@6B@", ptr @"??_GS@@UEAAPEAXI@Z"'
    slot0 = 1 if order in text else 0
    return {
        "has_deleting_dtor": 1 if "??_GS@@UEAAPEAXI@Z" in text else 0,
        "vtable_slot0_is_deleting_dtor": slot0,
        "aligned_new_used": 1 if "??2@YAPEAX_KI@Z" in text else 0,
    }


KY_VONG = {
    "x64": {
        "sizeof_up": 8, "align_up": 8, "sizeof_up_del": 16, "sizeof_shared": 16,
        "sizeof_ptr1": 8, "sizeof_ptrdel": 16,
        "adopt_value": 7, "adopt_dtor": 1, "adopt_null_after": 1,
        "updel_word0_is_del": 1, "updel_word1_is_ptr": 1, "updel_dtor": 1,
        "poly_dtor": 1, "move_dtor": 0, "move_alloc": 0, "move_src_null": 1,
        "move_release_dtor": 1, "vec_string": 24, "vec_int": 24,
        "vec_dtor_calls": 1, "ptr1_offset": 0, "ptr1_roundtrip": 1,
    },
    "x86": {
        "sizeof_up": 4, "align_up": 4, "sizeof_up_del": 8, "sizeof_shared": 8,
        "sizeof_ptr1": 4, "sizeof_ptrdel": 8,
        "adopt_value": 7, "adopt_dtor": 1, "adopt_null_after": 1,
        "updel_word0_is_del": 1, "updel_word1_is_ptr": 1, "updel_dtor": 1,
        "poly_dtor": 1, "move_dtor": 0, "move_alloc": 0, "move_src_null": 1,
        "move_release_dtor": 1, "vec_string": 12, "vec_int": 12,
        "vec_dtor_calls": 1, "ptr1_offset": 0, "ptr1_roundtrip": 1,
    },
}

# Dat duoc do bang may: vtable slot 0 la ??_G; clang 21.1.6 KHONG phat aligned
# operator new cho alignas(32) (goi ??2@YAPEAX_K@Z) — xem OWNERSHIP-ABI §4.3.
IR_KY_VONG = {"has_deleting_dtor": 1, "vtable_slot0_is_deleting_dtor": 1,
              "aligned_new_used": 0}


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
            print("%-4s %-6s %-22s got=%-6s want=%s" % (
                "OK" if ok else "FAIL", arch, key, g, w))
    ir = ir_facts()
    for key, w in IR_KY_VONG.items():
        total += 1
        ok = ir.get(key) == w
        if not ok:
            bad += 1
        print("%-4s %-6s %-22s got=%-6s want=%s" % (
            "OK" if ok else "FAIL", "ir", key, ir.get(key), w))

    print()
    print("%d/%d kiem tra dat" % (total - bad, total))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
