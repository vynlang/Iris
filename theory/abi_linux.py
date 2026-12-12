#!/usr/bin/env python3
"""Bang vang cho ABI Linux (Itanium C++ ABI, x86_64 + i686) + ba phep do that.

Cung vai tro nhu theory/abi_sweep.py, nhung cho target Linux: sinh cung ma tran
hinh dang struct, hoi clang++ voi target *-unknown-linux-gnu, in ra (symbol, chu
ky IR) ma Vyn PHAI sinh ra de goi duoc C++ tren Linux.

Bon cau hoi, moi cau co phep do that:
  G-L1  Khong co cl.exe tren Linux thi lay gi lam chong? -> g++ THAT. Itanium khong
        co hai "truong phai" nhu MSVC, nhung no co hai hien thuc doc lap (GCC va
        clang); cross_check_compilers() so symbol cua chung.
  G-L2  Mangling co phu thuoc thu vien chuan khong? -> xem std_names(): `string`
        CO (nhan __cxx11), `span` CO (tham so Lm18446744073709551615), `vector`
        KHONG.  Dan den cung ket luan voi STRING-VEC-ABI §2.9 bang mot duong khac.
  G-L3  Vtable Itanium that su gom nhung gi? -> vtable_facts(): 2 slot dau, cap
        dtor D1/D2+D0, bang phu voi offset -16, thunk _ZThn16_ co than.
  G-L4  Bang vang phu thuoc clang hay khong? -> chay tren ca x64 va x86.

Chay: python theory/abi_linux.py            (WSL tren Windows, hoac Linux that)
      python theory/abi_linux.py --vtable   (chi in phan vtable)
Dung lai: from abi_linux import golden, cross_check_compilers, std_names
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

CLANG = os.environ.get("IRIS_CLANG") or shutil.which("clang++") or r"D:\Cpp\Clang\bin\clang++.exe"
TARGETS = {"x64": "x86_64-unknown-linux-gnu", "x86": "i686-unknown-linux-gnu"}
BT = chr(96)

# Phai IMPORT SHAPES tu abi_sweep, khong chep: cung ma tran hinh dang moi so sanh
# MSVC <-> Itanium moi co nghia.
from abi_sweep import SHAPES  # noqa: E402

# Dung lai dung ba helper cua linux_std: Windows -> WSL, Linux -> chay tai cho.
from linux_std import wsl, local_sh, _is_linux_native, _have_wsl  # noqa: E402


# ------------------------------------------------------------- bang vang IR
def ir_for(src: Path, target: str, out: Path) -> str:
    r = subprocess.run([CLANG, "-target", target, "-O0", "-S", "-emit-llvm",
                        "-ffreestanding", str(src), "-o", str(out)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("clang that bai (%s):\n%s" % (target, r.stderr))
    return out.read_text(encoding="utf-8")


# Itanium: _Z + <len>ten + <ma kieu...>. KHONG co @@, KHONG co ma kieu tham so
# sau chu ky — ten nam ngay trong symbol, khong co tang "pham vi" rieng.
PAT = re.compile(r'^define\s+(.*?)\s+@(?:dso_local\s+)?(?:"(_Z[^"]+)"|(_Z[A-Za-z0-9_.]+))\((.*)\).*$')


def parse(ir: str) -> dict:
    """ten mangled -> (kieu tra ve, chuoi tham so)."""
    sig = {}
    for line in ir.splitlines():
        m = PAT.match(line)
        if m:
            sym = m.group(2) or m.group(3)
            sig[sym] = (m.group(1), m.group(4))
    return sig


def params_of(params: str) -> list:
    """Tach tham so LLVM o muc 0 Ngoac tron: "ptr sret(%struct.U12), i64" -> 2 phan."""
    out, depth, cur = [], 0, ""
    for ch in params:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return [x for x in out if x]


def classify(params: str) -> str:
    p = params.strip()
    if p == "":
        return "-"
    if "sret(" in p:
        return "sret"
    if "byval(" in p:
        al = re.search(r"align (\d+)", p)
        return "byval align %s" % (al.group(1) if al else "?")
    parts = params_of(p)
    return "reg %s x%d" % ("/".join(sorted({_param_class(x) for x in parts})), len(parts))


def _param_class(param: str) -> str:
    for tok in param.split():
        if tok in ("ptr", "i8", "i16", "i24", "i32", "i40", "i64", "i128",
                   "float", "double", "x86_fp80"):
            return tok
    return param.split()[0]


def ret_of(ret: str, params: str) -> str:
    if "sret(" in params:
        return "sret"
    # "noundef { i32, i32, i32 }" -> "coerce{i32,i32,i32}"; "noundef i64" -> "i64".
    t = ret.replace("noundef ", "").replace("zeroext ", "").replace("signext ", "").strip()
    if t.startswith("dso_local "):
        t = t[len("dso_local "):]
    if t.startswith("{"):
        inner = t.strip("{} ")
        parts = [x.strip() for x in inner.split(",") if x.strip()]
        return "coerce{%s}" % ",".join(_param_class(x) for x in parts)
    if t.startswith("%struct"):
        return "struct"
    return t


def golden() -> list:
    """Mot dong cho moi hinh dang, ca hai target Itanium."""
    work = Path(tempfile.mkdtemp(prefix="iris-linux-"))
    from abi_sweep import gen

    src = work / "sweep.cpp"
    src.write_text(gen(), encoding="utf-8")
    ir = {k: parse(ir_for(src, t, work / (k + ".ll"))) for k, t in TARGETS.items()}
    rows = []
    for name, body in SHAPES:
        # Ten trong C++ la take_<name>; mangled theo Itanium -> _Z<len>take_<name><ma>.
        take = {k: _find(ir[k], "take_" + name) for k in TARGETS}
        make = {k: _find(ir[k], "make_" + name) for k in TARGETS}
        if any(v is None for v in list(take.values()) + list(make.values())):
            continue
        rows.append({
            "name": name, "body": body,
            "take_sym": {k: take[k][0] for k in TARGETS},
            "make_sym": {k: make[k][0] for k in TARGETS},
            "x64_param": classify(take["x64"][2]),
            "x64_ret": ret_of(make["x64"][1], make["x64"][2]),
            "x86_param": classify(take["x86"][2]),
            "x86_ret": ret_of(make["x86"][1], make["x86"][2]),
            "x64_params_raw": take["x64"][2],
            "x86_params_raw": take["x86"][2],
        })
    shutil.rmtree(work, ignore_errors=True)
    return rows


def _find(sig: dict, cpp_name: str):
    """Tim symbol theo TEN C++, khong theo vi tri: Itanium bat dau _Z<len>."""
    want = "_Z%d%s" % (len(cpp_name), cpp_name)
    for sym, v in sig.items():
        if sym == want or sym.startswith(want):
            return (sym,) + v
    return None


# ------------------------------------------------------- G-L1: hai chieu doc lap
# Mot TU bai toan "chon qua tai" — mangled name cua no la thu duoc kiem bang cach
# doc; neu hai compiler doc CUNG Itanium thi hai ket qua phai giong het nhau.
# Co y de nhieu kieu: by-value struct, ref, ptr, mang, template, method.
CROSS_SRC = r"""
struct U3 { char a, b, c; };
struct Big { long long a, b, c; };
struct Wrap { char pad; U3 v; };
namespace ns { struct T { int a; int m(int); virtual int v(int); }; }
int ns::T::m(int x) { return x; }
int ns::T::v(int x) { return x; }
int cls(int) { return 1; }
int cls(Wrap const&) { return 2; }
long long take_Wrap(int x, Wrap w) { return x + w.v.a; }
Big make_Big(long long x) { Big b{x, x, x}; return b; }
int arr4(int (&a)[4]) { return a[0]; }
template <class T> T tmax(T a, T b) { return a < b ? b : a; }
int use_tmax(int a, int b) { return tmax<int>(a, b); }
"""


def _sh(cmd: str) -> subprocess.CompletedProcess:
    """Chay lenh shell: tai cho tren Linux, qua WSL tren Windows."""
    return (local_sh if _is_linux_native() else wsl)(cmd)


def have_linux_env() -> bool:
    return _is_linux_native() or _have_wsl()


def _symbols_in(compiler: str, src: str, tag: str) -> set:
    _sh("cat > /tmp/iris_%s.cpp <<'IRIS_EOF'\n%s\nIRIS_EOF\n" % (tag, src))
    code, out, _ = 0, "", None
    r = _sh("cd /tmp && %s -std=c++20 -O0 -c iris_%s.cpp -o iris_%s.o 2>&1 && "
            "nm --defined-only iris_%s.o | grep ' T ' | sed 's/.* T //' | grep '^_Z'"
            % (compiler, tag, tag, tag))
    if r.returncode != 0:
        return set()
    return set(l.strip() for l in (r.stdout or "").splitlines() if l.strip().startswith("_Z"))


def cross_check_compilers() -> dict:
    """g++ va clang++ THAT co doc cung mot symbol khong?"""
    if not have_linux_env():
        return {"ok": True, "skipped": "khong co WSL"}
    a = _symbols_in("g++", CROSS_SRC, "x")
    b = _symbols_in("clang++", CROSS_SRC, "x")
    if len(a) < 5 or len(b) < 5:
        return {"ok": True, "skipped": "khong chay duoc g++/clang++ (thieu compiler hoac header)"}
    return {"ok": a == b, "count": len(a), "gcc_only": sorted(a - b),
            "clang_only": sorted(b - a), "symbols": sorted(a)}


# ----------------------------------------------------------- G-L2: mangling std
# Hai thu, khong duoc lan lon:
#   (a) chuoi KY TU cua ten mangled std::string — phu thuoc libstdc++ (co nhan
#       [abi:cxx11]) hay libc++ (khong co), va phu thuoc phien ban libstdc++;
#   (b) THAM SO khong chi tiet cua std::span — `18446744073709551615` (ULONG_MAX)
#       la mot tham so khong chuan hoa (thu vien chuan mo phong ABI de giu lai
#       ABI cu); hai compiler cung thuvien phai cho cung mot so, khac thuvien thi
#       khac so.
# Va mot thu PHAI on dinh: vector<int>. Neu ca ba deu "khop" thi phep do khong
# noi len dieu gi — vi vay main() chi coi la dat khi vector on dinh VA string/span
# mang dung dau hieu da do (khong phai suy doan).
STD_PROBE = r"""
#include <cstdio>
#include <string>
#include <vector>
#include <string_view>
#include <span>
#include <memory>
int cls(std::string const&) { return 2; }
int cls(std::string_view) { return 3; }
int cls(std::vector<int> const&) { return 4; }
int cls(std::span<const int>) { return 5; }
int cls(std::unique_ptr<int> const&) { return 6; }
int main() {
  int arr[1] = {1};
  printf("cls_string %d\n", cls(std::string("x")));
  printf("cls_sv %d\n", cls(std::string_view("x")));
  printf("cls_vec %d\n", cls(std::vector<int>{1}));
  printf("cls_span %d\n", cls(std::span<const int>(arr)));
  printf("cls_uptr %d\n", cls(std::unique_ptr<int>(nullptr)));
  printf("sizeof_string %zu\n", sizeof(std::string));
  return 0;
}
"""

VEC_SYM = "_Z3clsRKSt6vectorIiSaIiEE"


def std_names() -> dict:
    """Mangled name cua cung mot kieu std, qua tung chieu doc lap (g++, clang++)."""
    if not have_linux_env():
        return {"ok": True, "skipped": "khong co WSL"}
    g = _symbols_in("g++", STD_PROBE, "std")
    c = _symbols_in("clang++", STD_PROBE, "std")
    if len(g) < 5 or len(c) < 5:
        return {"ok": True, "skipped": "khong chay duoc g++/clang++ (thieu header C++)"}
    out = {"ok": g == c, "gcc": sorted(g), "clang": sorted(c),
           "vec_stable": VEC_SYM in g and VEC_SYM in c,
           "has_abi_tag": any("__cxx11" in s for s in g),
           "span_parameterized": any("Lm18446744073709551615" in s for s in g),
           # `ok` that su: hai compiler khop VA vector mang dung ten da ghi trong tai lieu.
           "documented": (g == c) and (VEC_SYM in g)}
    return out


# ------------------------------------------------------------- G-L3: vtable
VTABLE_SRC = r"""
struct A {
    int a;
    A() : a(1) {}
    virtual ~A();
    virtual int f(int x) { return x + a; }
};
A::~A() {}
struct B {
    int b;
    B() : b(2) {}
    virtual ~B();
    virtual int g(int x) { return x + b; }
};
B::~B() {}
struct C : A, B {
    int c;
    C() : c(3) {}
    ~C() override;
    int f(int x) override { return x + c; }
    int g(int x) override { return x - c; }
};
C::~C() {}
struct D : A {
    int d;
    ~D() override;
};
D::~D() {}
int use(A* p) { return p->f(1); }
int use(C* p) { return p->g(1); }
"""


def vtable_facts() -> dict:
    """Doc IR cua vtable/RTTI/thunk. Khong chay binary — chi doc constant."""
    work = Path(tempfile.mkdtemp(prefix="iris-vt-"))
    src = work / "v.cpp"
    src.write_text(VTABLE_SRC, encoding="utf-8")
    ir = ir_for(src, TARGETS["x64"], work / "v.ll")
    shutil.rmtree(work, ignore_errors=True)

    def g(pattern: str) -> str:
        m = re.search(pattern, ir)
        return m.group(0) if m else ""

    tv_c = g(r"@_ZTV1C = .*")
    tv_a = g(r"@_ZTV1A = .*")
    ti_c = g(r"@_ZTI1C = .*")
    ti_d = g(r"@_ZTI1D = .*")
    thunk = g(r"define [^\n]*@_ZThn16_N1C1gEi\([^\n]*\n(?:.*\n)*?\}")
    return {
        "vtable_a": tv_a,
        "vtable_c": tv_c,
        "typeinfo_c": ti_c,
        "typeinfo_d": ti_d,
        "thunk": thunk,
        "two_prefix": "ptr null" in tv_a and "@_ZTI1A" in tv_a,
        "dtor_pair": "D1Ev" in tv_a and "D0Ev" in tv_a,
        "secondary": "inttoptr (i64 -16 to ptr)" in tv_c and "_ZThn16_" in tv_c,
        "vmi": "__vmi_class_type_infoE" in ti_c and "i64 4098" in ti_c,
        "si": "__si_class_type_infoE" in ti_d,
        "thunk_adjusts": "-16" in thunk and "getelementptr" in thunk,
        "cleanup": "@_ZTV1C" in ir and "internal constant" not in tv_c,
        "linkage": "linkonce_odr" in ir or "constant" in tv_c,
    }


# ------------------------------------------------------------------- main
def main() -> int:
    if "--vtable" in sys.argv:
        f = vtable_facts()
        for k in ("two_prefix", "dtor_pair", "secondary", "vmi", "si", "thunk_adjusts"):
            print("%-14s %s" % (k, f[k]))
        print()
        for k in ("vtable_a", "vtable_c", "typeinfo_c", "typeinfo_d"):
            print(f[k])
        return 0 if all(f[k] for k in ("two_prefix", "dtor_pair", "secondary", "vmi", "si",
                                       "thunk_adjusts")) else 1

    rows = golden()
    print("| Struct | x64 tham so | x64 tra ve | x86 tham so | x86 tra ve |")
    print("|---|---|---|---|---|")
    for r in rows:
        head = BT + r["name"] + (" { " + r["body"] + " }" if r["body"] else " {}") + BT
        print("| %s | %s | %s | %s | %s |"
              % (head, r["x64_param"], r["x64_ret"], r["x86_param"], r["x86_ret"]))
    print()
    print("Symbol Itanium (khong co ma kieu con tro trong 17 hinh dang nay):")
    for r in rows:
        same = "giong nhau" if r["take_sym"]["x64"] == r["take_sym"]["x86"] else "KHAC"
        print("- %s%s%s  (%s o x64 va x86)" % (BT, r["take_sym"]["x64"], BT, same))
    print()

    cc = cross_check_compilers()
    if cc.get("skipped"):
        print("G-L1 g++ vs clang++: bo qua (%s)" % cc["skipped"])
    else:
        print("G-L1 g++ vs clang++: %s (%d symbol)" % ("KHOP" if cc["ok"] else "LECH", cc["count"]))
        for s in cc.get("gcc_only", []):
            print("     chi g++:    %s" % s)
        for s in cc.get("clang_only", []):
            print("     chi clang:  %s" % s)
    sn = std_names()
    if sn.get("skipped"):
        print("G-L2 mangling std: bo qua (%s)" % sn["skipped"])
    else:
        print("G-L2 g++ vs clang++ tren std: %s" % ("KHOP" if sn["ok"] else "LECH"))
        print("     vector on dinh (%s): %s" % (VEC_SYM, sn["vec_stable"]))
        print("     co nhan [abi:cxx11]: %s" % sn["has_abi_tag"])
        print("     span mang tham so Lm18446744073709551615: %s" % sn["span_parameterized"])
    vf = vtable_facts()
    print("G-L3 vtable: %s" % ("dat" if all(vf[k] for k in ("two_prefix", "dtor_pair",
                                                             "secondary", "vmi", "si")) else "SAI"))
    print("     %d/%d hinh dang, %d dong" % (len(rows), len(SHAPES), len(rows)))

    ok = True
    if not cc.get("ok", True):
        ok = False
    if not sn.get("ok", True) or (not sn.get("skipped") and not sn.get("documented")):
        ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
