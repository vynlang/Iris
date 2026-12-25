#!/usr/bin/env python3
"""Fixture L2 Linux: vtable/RTTI/thunk cua Vyn 0.7.0 qua bien THAT voi C++.

Do A7 (Itanium): `_ZTV`/`_ZTI`/`_ZTS`, hai slot dau, hai slot dtor, bang phu
`_ZThn16_`, va chieu goi:
  - C++ goi ham ao cua class Vyn qua vptr Vyn (base, override, da ke thua),
  - Vyn goi ham ao cua class C++ qua vptr C++ (CppBase -> CppDerived),
  - C++ goi dtor ao cua Vyn (slot D2/D1 va D0; D0 goi `__vyn_free`, C++ dat stub).

Khong sua gi trong kho vyn: chi doc output cua compiler, link va chay that
bang g++ trong WSL (`.o` Vyn la ELF x86_64; can `-no-pie` vi Vyn dung
relocation R_X86_64_32S voi `_ZTV`).

Chay: python theory/abi_l2_linux.py
Dat IRIS_VYN tro toi stage 1 build tu nguon 0.7.0.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from abi_linux import _sh, have_linux_env  # noqa: E402
from abi_fixtures import VYN  # noqa: E402

BT = chr(96)

VYN_SRC = r"""#pragma vyn cnumber

struct VA {
    int32 x;
    VA() { this.x = 0; }
    virtual int32 f(int32 a) { return a + this.x; }
    virtual int32 g(int32 a) { return a + this.x + 10; }
};

struct VB {
    int32 y;
    VB() { this.y = 0; }
    virtual int32 h(int32 a) { return a + this.y; }
};

struct VC : public VA, public VB {
    int32 z;
    VC() { this.z = 0; }
    int32 h(int32 a) override { return a + this.y + this.z; }
};

struct VD : public VA {
    int32 w;
    VD() { this.w = 0; }
    int32 f(int32 a) override { return a + this.x + this.w; }
};

struct CppMirror {
    int32 dummy;
    CppMirror() { this.dummy = 0; }
    virtual int32 cf(int32 a) { return a; }
    virtual int32 cg(int32 a) { return a; }
};

struct DA {
    int32 x;
    DA() { this.x = 0; }
    virtual ~DA() { this.x = 9; }
    virtual int32 f(int32 a) { return a + this.x; }
};

struct DB : public DA {
    int32 y;
    DB() { this.y = 0; }
    ~DB() { this.y = 8; }
    int32 f(int32 a) override { return a + this.x + this.y; }
};

extern "C" int32 cpp_observe_va(uint64 addr);
extern "C" int32 cpp_observe_vd(uint64 addr);
extern "C" int32 cpp_observe_vc(uint64 addr);
extern "C" int32 cpp_observe_dtor_slot(uint64 addr);
extern "C" int32 cpp_observe_dtor_d0(uint64 addr);

extern "C" int32 vyn_offer_va(int32 x) {
    VA v;
    v.x = x;
    unsafe { return cpp_observe_va((uint64) &v); }
}

extern "C" int32 vyn_offer_vd(int32 x) {
    VD v;
    v.x = x;
    v.w = 7;
    unsafe { return cpp_observe_vd((uint64) &v); }
}

extern "C" int32 vyn_offer_vc(int32 a, int32 b, int32 c) {
    VC v;
    v.x = a; v.y = b; v.z = c;
    unsafe { return cpp_observe_vc((uint64) &v); }
}

extern "C" int32 vyn_call_cpp_f(uint64 addr, int32 a) {
    unsafe {
        CppMirror* p = (CppMirror*) addr;
        return p->cf(a);
    }
}

extern "C" int32 vyn_call_cpp_g(uint64 addr, int32 a) {
    unsafe {
        CppMirror* p = (CppMirror*) addr;
        return p->cg(a);
    }
}

extern "C" int32 vyn_offer_dtor_slot() {
    DB v;
    v.x = 1; v.y = 2;
    unsafe { return cpp_observe_dtor_slot((uint64) &v); }
}

extern "C" int32 vyn_offer_dtor_d0() {
    DB v;
    v.x = 1; v.y = 2;
    unsafe { return cpp_observe_dtor_d0((uint64) &v); }
}
"""

CPP_SRC = r"""#include <cstdint>
#include <cstdio>
#include <cstring>

extern "C" {
int32_t vyn_offer_va(int32_t x);
int32_t vyn_offer_vd(int32_t x);
int32_t vyn_offer_vc(int32_t a, int32_t b, int32_t c);
int32_t vyn_call_cpp_f(uint64_t addr, int32_t a);
int32_t vyn_call_cpp_g(uint64_t addr, int32_t a);
int32_t vyn_offer_dtor_slot();
int32_t vyn_offer_dtor_d0();
}

// Mo hinh Vyn: chi khai bao ham ao, KHONG dinh nghia -> C++ khong phat
// _ZTV/_ZTI trung ten; vtable/typeinfo den tu object Vyn.
struct VA {
    int32_t x;
    virtual int32_t f(int32_t);
    virtual int32_t g(int32_t);
};
struct VB {
    int32_t y;
    virtual int32_t h(int32_t);
};
struct VC : VA, VB {
    int32_t z;
    int32_t h(int32_t) override;
};
struct VD : VA {
    int32_t w;
    int32_t f(int32_t) override;
};
// Thu tu slot dtor truoc f giong het Vyn: [D2/D1, D0, f].
struct DA {
    int32_t x;
    virtual ~DA();
    virtual int32_t f(int32_t);
};
struct DB : DA {
    int32_t y;
    ~DB() override;
    int32_t f(int32_t) override;
};

static int32_t got_va_f = 0, got_va_g = 0;
static int32_t got_vd_f = 0, got_vd_g = 0;
static int32_t got_vc_f = 0, got_vc_h = 0, got_vc_h_direct = 0;
static uint64_t freed_ptr = 0;
static int freed_count = 0;

extern "C" void __vyn_free(void* p) {
    freed_count++;
    freed_ptr = reinterpret_cast<uint64_t>(p);
}

extern "C" int32_t cpp_observe_va(uint64_t addr) {
    VA* p = reinterpret_cast<VA*>(addr);
    got_va_f = p->f(100);
    got_va_g = p->g(200);
    return 0;
}
extern "C" int32_t cpp_observe_vd(uint64_t addr) {
    VD* p = reinterpret_cast<VD*>(addr);
    got_vd_f = p->f(100);
    got_vd_g = p->g(200);
    return 0;
}
extern "C" int32_t cpp_observe_vc(uint64_t addr) {
    VC* v = reinterpret_cast<VC*>(addr);
    VA* a = v;
    VB* b = v;
    got_vc_f = a->f(100);
    got_vc_h = b->h(1000);
    got_vc_h_direct = v->h(1000);
    return 0;
}

// Goi slot dtor dau tien (D2/D1) qua vtable; ca dtor DB lan DA phai chay.
extern "C" int32_t cpp_observe_dtor_slot(uint64_t addr) {
    DA* p = reinterpret_cast<DA*>(addr);
    DB* d = reinterpret_cast<DB*>(addr);
    int32_t before_x = p->x, before_y = d->y;
    p->~DA();
    int32_t after_x = 0, after_y = 0;
    std::memcpy(&after_x, reinterpret_cast<const char*>(addr) + 8, 4);
    std::memcpy(&after_y, reinterpret_cast<const char*>(addr) + 12, 4);
    std::printf("RESULT dtor_slot %d 1\n",
                (before_x == 1 && before_y == 2 && after_y == 8) ? 1 : 0);
    std::printf("RESULT dtor_base %d 1\n", (after_x == 9) ? 1 : 0);
    return 0;
}

// Goi slot D0 qua vtable; D0 cua Vyn goi __vyn_free (stub o tren).
extern "C" int32_t cpp_observe_dtor_d0(uint64_t addr) {
    freed_ptr = 0;
    freed_count = 0;
    delete reinterpret_cast<DA*>(addr);
    uint64_t got = (freed_count == 1) ? freed_ptr : 0;
    std::printf("RESULT dtor_d0 %llu %llu\n",
                static_cast<unsigned long long>(got),
                static_cast<unsigned long long>(addr));
    return 0;
}

struct CppBase {
    int32_t base_val;
    CppBase() : base_val(5) {}
    virtual int32_t cf(int32_t a) { return a + base_val; }
    virtual int32_t cg(int32_t a) { return a + base_val + 1; }
    virtual ~CppBase() {}
};
struct CppDerived : CppBase {
    int32_t d;
    CppDerived() : d(3) {}
    int32_t cf(int32_t a) override { return a + base_val + d; }
    int32_t cg(int32_t a) override { return a + base_val + d + 1; }
};

int main() {
    vyn_offer_va(5);
    std::printf("RESULT va_f %d 105\n", got_va_f);
    std::printf("RESULT va_g %d 215\n", got_va_g);
    vyn_offer_vd(5);
    std::printf("RESULT vd_f %d 112\n", got_vd_f);
    std::printf("RESULT vd_g %d 215\n", got_vd_g);
    vyn_offer_vc(1, 2, 3);
    std::printf("RESULT vc_f %d 101\n", got_vc_f);
    std::printf("RESULT vc_h_thunk %d 1005\n", got_vc_h);
    std::printf("RESULT vc_h_direct %d 1005\n", got_vc_h_direct);

    CppDerived d;
    CppBase* b = &d;
    std::printf("RESULT cpp_f %d 108\n",
                vyn_call_cpp_f(reinterpret_cast<uint64_t>(b), 100));
    std::printf("RESULT cpp_g %d 109\n",
                vyn_call_cpp_g(reinterpret_cast<uint64_t>(b), 100));

    vyn_offer_dtor_slot();
    vyn_offer_dtor_d0();
    return 0;
}
"""

RUNTIME_ROWS = [
    "va_f", "va_g", "vd_f", "vd_g", "vc_f", "vc_h_thunk", "vc_h_direct",
    "cpp_f", "cpp_g", "dtor_slot", "dtor_base", "dtor_d0",
]


def win_to_wsl_path(p: Path) -> str:
    s = str(p.resolve())
    if len(s) >= 2 and s[1] == ":":
        return "/mnt/" + s[0].lower() + s[2:].replace("\\", "/")
    return s.replace("\\", "/")


def ir_facts(ir: str) -> dict:
    """Kiem tinh trong IR Vyn: prefix vtable, bang phu + thunk, _ZTI, dtor slot,
    va loi goi gián tiep qua vptr trong vyn_call_cpp_f/g."""
    lines = {}
    for line in ir.splitlines():
        m = re.match(r"^@(_ZTV2[A-Z]+) = (.*)$", line)
        if m:
            lines[m.group(1)] = m.group(2)

    prefix_ok = all(
        re.search(r"\[ptr null, ptr @_ZTI%s," % sym[4:], lines.get(sym, ""))
        for sym in ("_ZTV2VA", "_ZTV2VB", "_ZTV2VC", "_ZTV2VD")
    )
    sec = lines.get("_ZTV2VC", "")
    secondary_ok = bool(re.search(
        r"\[ptr inttoptr \(i64 -16 to ptr\), ptr @_ZTI2VC, "
        r'ptr @"_ZThn16_N2VC1hEi"\]', sec))

    thunk = re.search(
        r'define linkonce_odr dso_local i32 @"_ZThn16_N2VC1hEi"'
        r"\(ptr %arg0, i32 %arg1\) \{(.*?)\n\}", ir, re.S)
    thunk_ok = bool(thunk
                    and "getelementptr i8, ptr %arg0, i64 -16" in thunk.group(1)
                    and 'call i32 @"_ZN2VC1hEi"' in thunk.group(1))

    zti_vc = ir[ir.find("@_ZTI2VC ="):] if "@_ZTI2VC =" in ir else ""
    zti_db = ir[ir.find("@_ZTI2DB ="):] if "@_ZTI2DB =" in ir else ""
    zti_ok = bool(
        "cxxabiv121__vmi_class_type_infoE" in zti_vc.splitlines()[0]
        and "ptr @_ZTI2VA, i64 2, ptr @_ZTI2VB, i64 4098"
        in zti_vc.splitlines()[0]
        and "cxxabiv120__si_class_type_infoE" in zti_db.splitlines()[0]
        and "ptr @_ZTI2DA" in zti_db.splitlines()[0])

    dtor_line = lines.get("_ZTV2DB", "")
    dtor_ok = ('ptr @"_ZN2DBD2Ev", ptr @"_ZN2DBD0Ev", ptr @"_ZN2DB1fEi"'
               in dtor_line)

    def body_of(fn: str) -> str:
        m = re.search(r"define i32 @%s\(i64 %%arg0, i32 %%arg1\) \{(.*?)\n\}"
                      % fn, ir, re.S)
        return m.group(1) if m else ""

    call_ok = True
    for fn, slot in (("vyn_call_cpp_f", 0), ("vyn_call_cpp_g", 1)):
        b = body_of(fn)
        if not (re.search(r"getelementptr ptr, ptr %%[\w.]+, i32 %d\b" % slot, b)
                and re.search(r"call i32 %[\w.]+\(", b)
                and "load ptr, ptr " in b):
            call_ok = False

    return {
        "ir:vtable_prefix": (prefix_ok, "[null, _ZTI] o ca 4 bang VA/VB/VC/VD"),
        "ir:vtable_secondary": (secondary_ok,
                                "VC bang phu [-16, _ZTI2VC, _ZThn16_N2VC1hEi]"),
        "ir:thunk": (thunk_ok, "thunk: this -= 16 roi goi VC::h"),
        "ir:zti": (zti_ok, "VC __vmi 2 base (0x2, 16<<8|2); DB __si -> DA"),
        "ir:dtor_slots": (dtor_ok, "DB: D2, D0, f dung thu tu slot"),
        "ir:indirect_call": (call_ok,
                             "vyn_call_cpp_f/g doc vptr roi call gian tiep slot 0/1"),
    }


def main() -> int:
    if not Path(VYN).exists():
        print("khong thay compiler Vyn: %s" % VYN)
        return 2
    if not have_linux_env():
        print("bo qua: khong co WSL/Linux de link va chay")
        return 0

    work = Path(tempfile.mkdtemp(prefix="iris-l2-"))
    vsrc, csrc = work / "l2.vyn", work / "main.cpp"
    vobj, exe = work / "vyn.o", work / "l2"
    vsrc.write_text(VYN_SRC, encoding="utf-8")
    csrc.write_text(CPP_SRC, encoding="utf-8")

    r_ir = subprocess.run([VYN, "--platform", "linux-x64", "--llvm", str(vsrc)],
                          capture_output=True, text=True)
    if r_ir.returncode != 0 or not r_ir.stdout:
        print("vyn --platform linux-x64 --llvm that bai:\n%s"
              % (r_ir.stderr or r_ir.stdout)[:800])
        shutil.rmtree(work, ignore_errors=True)
        return 2

    r_obj = subprocess.run([VYN, "--platform", "linux-x64", "-o", str(vobj),
                            str(vsrc)], capture_output=True, text=True)
    if r_obj.returncode != 0 or not vobj.exists():
        print("vyn khong sinh duoc object Linux:\n%s"
              % (r_obj.stderr or r_obj.stdout)[:800])
        shutil.rmtree(work, ignore_errors=True)
        return 2

    ir = ir_facts(r_ir.stdout)

    w = win_to_wsl_path(work)
    cmd = ("cd '%s' && g++ -std=c++17 -O0 -c main.cpp -o main.o && "
           "g++ -no-pie main.o vyn.o -o l2 && ./l2; "
           "echo '===NM==='; nm --defined-only vyn.o 2>/dev/null; "
           "echo '===END===' " % w)
    res = _sh(cmd)
    out = (res.stdout or "") + (res.stderr or "")
    before_nm = out.split("===NM===")[0]
    nm_part = out.split("===NM===")[1].split("===END===")[0] if "===NM===" in out else ""

    got = {}
    for m in re.finditer(r"^RESULT (\S+) (-?\d+) (-?\d+)$", before_nm, re.M):
        got[m.group(1)] = (int(m.group(2)), int(m.group(3)))

    defined = set()
    for line in nm_part.splitlines():
        m = re.match(r"^[0-9a-fA-F]+ [A-Za-z] (\S+)$", line.strip())
        if m:
            defined.add(m.group(1))

    def need(syms):
        return [s for s in syms if s not in defined]

    zvt = ["_ZTV" + c for c in ("2VA", "2VB", "2VC", "2VD")]
    zti = ["_ZTI" + c for c in ("2VA", "2VB", "2VC", "2VD", "2DA", "2DB")]
    zts = ["_ZTS" + c for c in ("2VA", "2VB", "2VC", "2VD", "2DA", "2DB")]
    m_zvt, m_zti, m_thn = need(zvt), need(zti + zts), need(["_ZThn16_N2VC1hEi"])

    rows = []
    for name in RUNTIME_ROWS:
        if name in got:
            g, want = got[name]
            rows.append((name, g == want, "got=%d want=%d" % (g, want)))
        else:
            rows.append((name, False, "khong co ket qua (link/chay that bai?)"))
    rows.append(("obj:_ZTV", not m_zvt,
                 "du 4 _ZTV" if not m_zvt else "thieu " + ", ".join(m_zvt)))
    rows.append(("obj:_ZTI/_ZTS", not m_zti,
                 "du 6 _ZTI + 6 _ZTS" if not m_zti else "thieu " + ", ".join(m_zti)))
    rows.append(("obj:_ZThn16", not m_thn,
                 "co _ZThn16_N2VC1hEi" if not m_thn else "thieu " + ", ".join(m_thn)))
    for key, (ok, detail) in ir.items():
        rows.append((key, ok, detail))

    print("| Kiem | Ket qua | Chi tiet |")
    print("|---|---|---|")
    for name, ok, detail in rows:
        print("| %s | %s | %s |" % (BT + name + BT, "OK" if ok else "SAI", detail))
    if not got:
        err = [l for l in before_nm.splitlines()
               if l.strip() and not l.startswith("RESULT")]
        if err:
            print("\nLoi/ghi chu tu WSL (dau):")
            print("\n".join(err[:6]))
    print()
    bad = sum(1 for _, ok, _ in rows if not ok)
    print("%d/%d dong dat, %d dong do." % (len(rows) - bad, len(rows), bad))
    shutil.rmtree(work, ignore_errors=True)
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
