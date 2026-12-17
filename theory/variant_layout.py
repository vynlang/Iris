"""Do ABI cua `std::variant` tren hai nen that.

Bon nhom phep do, doc lap:

  Z  Bo cuc + INDEX: sizeof/alignof; index rong may byte, nam o offset nao,
     ma hoa alternative thu i bang gia tri nao.

     Cach do index KHONG doc header: dung hai alternative CUNG kich thuoc va
     CUNG byte payload (`F` duoi day tu toan bo byte thanh 0xAA). Khi do hai
     object chi khac nhau o index, nen hieu hai mang byte chinh la index.
     Khong can biet truoc index nam o dau, cung khong can tin tai lieu.

  V  Valueless: trang thai "khong giu alternative nao" ma hoa bang gi. Day la
     cho nguy hiem nhat — neu Vyn bitcast ma doan sai thi mot object valueless
     duoc doc nhu alternative hop le (type confusion, khong trieu chung).

  M  Mangling: ten symbol that khi variant xuat hien trong chu ky ham.

  C  Calling convention: variant 8 B / 16 B di thanh ghi hay bo nho, tra ve
     the nao. Kiem CHEO voi ket luan cua docs/EXPECTED-ABI.md §5: variant cung
     la "trivially copyable NHUNG co default ctor nguoi dung", nen phai hanh xu
     Y HET optional/expected. Neu khac, quy tac do sai.

Chay:  python theory/variant_layout.py
Ket qua cuoi: "variant: N/N dat" (verify.py doc dong nay).

Day la phep do tren STL cua target, KHONG phai dac ta Vyn. Xem docs/VARIANT-ABI.md.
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

ROOT = Path(__file__).resolve().parent.parent
IS_WIN = platform.system() == "Windows"


# --------------------------------------------------------------- Z/V: bo cuc

LAYOUT_SRC = r"""
#include <cstdio>
#include <cstddef>
#include <cstring>
#include <type_traits>
#include <variant>

struct Big16 { long long a; long long b; };

// Alternative cung kich thuoc, cung byte payload: chi khac index.
#define FILL(name, n)                                     \
    struct name {                                         \
        unsigned char b[n];                               \
        name() { for (int i = 0; i < n; ++i) b[i] = 0xAA; } \
    }
FILL(F8a, 8);  FILL(F8b, 8);  FILL(F8c, 8);
FILL(F16a, 16); FILL(F16b, 16);
FILL(F4a, 4);  FILL(F4b, 4);

// MOVE ctor nem: emplace<1>(Boom{}) nem DUNG LUC dang construct alternative
// TRONG storage cua variant => valueless.
//
// Da thu ban dung ctor TU INT nem truoc: tren libstdc++ no KHONG lam variant
// valueless (variant giu nguyen alternative cu, index van 0), vi ban sao duoc
// dung thanh tam truoc khi cham vao variant. Cach kich hoat khac nhau giua hai
// STL, nhung MA HOA trang thai thi phai giong nhau — do o duoi.
struct Boom {
    Boom() = default;
    Boom(const Boom&) { throw 1; }
    Boom(Boom&&) { throw 1; }
};
struct Plain { int a = 1; };

template <class T>
static void size(const char* str) {
    std::printf("SIZE %s %zu %zu %d\n", str, sizeof(T), alignof(T),
                (int)std::is_trivially_copyable_v<T>);
}

template <class T>
static void bytes(const char* str, const T& x) {
    const unsigned char* p = reinterpret_cast<const unsigned char*>(&x);
    std::printf("BYTES %s", str);
    for (std::size_t i = 0; i < sizeof(T) && i < 32; ++i) std::printf(" %02x", p[i]);
    std::printf("\n");
}

int main() {
    size<std::variant<int>>("variant<int>");
    size<std::variant<char>>("variant<char>");
    size<std::variant<int, double>>("variant<int,double>");
    size<std::variant<Big16, int>>("variant<Big16,int>");
    size<std::variant<int, Big16>>("variant<int,Big16>");
    size<std::variant<std::monostate, int>>("variant<monostate,int>");
    size<std::variant<F4a, F4b>>("variant<F4a,F4b>");
    size<std::variant<F8a, F8b>>("variant<F8a,F8b>");
    size<std::variant<F16a, F16b>>("variant<F16a,F16b>");

    // --- index: payload giong het nhau, chi doi alternative ---
    {
        std::variant<F4a, F4b> v;
        v.emplace<0>(); bytes("idx4 alt0", v);
        v.emplace<1>(); bytes("idx4 alt1", v);
    }
    {
        std::variant<F8a, F8b, F8c> v;
        v.emplace<0>(); bytes("idx8 alt0", v);
        v.emplace<1>(); bytes("idx8 alt1", v);
        v.emplace<2>(); bytes("idx8 alt2", v);
    }
    {
        std::variant<F16a, F16b> v;
        v.emplace<0>(); bytes("idx16 alt0", v);
        v.emplace<1>(); bytes("idx16 alt1", v);
    }
    {
        std::variant<int> v;
        bytes("one_default", v);
        v.emplace<0>(0x12345678);
        bytes("one_value", v);
    }

    // --- valueless: ep bang ctor nem trong luc construct alternative ---
    {
        std::variant<int, Boom> v;
        v.emplace<0>(0x12345678);
        bytes("vless_ok", v);
        try { v.emplace<1>(Boom{}); } catch (...) {}
        std::printf("VALUELESS %d\n", (int)v.valueless_by_exception());
        bytes("vless_bad", v);
        std::printf("VINDEX %zu\n", v.index());
        size<std::variant<int, Boom>>("variant<int,Boom>");
    }

    // --- trait cua variant rong / mot phan tu ---
    std::printf("MONOSTATE %zu\n", sizeof(std::monostate));
    return 0;
}
"""

# Alternative thu i cua vari<F..> — dung de quy doi "byte nao doi" thanh index.
FILL_PAYLOAD = 0xAA


# ------------------------------------------------------- M/C: mangling + cc

IR_SRC = r"""
#include <variant>

struct Big16 { long long a; long long b; };
struct A8 { int a, b; };

// Tham so PHAI duoc dung, neu khong clang se bo ca ham khoi IR.
int take_var_ii(std::variant<int, int> x)          { return (int)x.index(); }
int take_var_id(std::variant<int, double> x)       { return (int)x.index(); }
int take_var_b16(std::variant<Big16, int> x)       { return (int)x.index(); }
int take_var_sz(std::variant<A8, int> x)           { return (int)x.index(); }
int take_var_mono(std::variant<std::monostate, int> x) { return (int)x.index(); }

std::variant<int, int>            make_var_ii()   { return std::variant<int, int>(std::in_place_index<0>, 1); }
std::variant<int, double>         make_var_id()   { return 1; }
std::variant<Big16, int>          make_var_b16()  { return Big16{1, 2}; }
std::variant<std::monostate, int> make_var_mono() { return std::monostate{}; }

// Doi chung: POD 8 B va lop 8 B "trivially copyable + co default ctor
// nguoi dung" — dang cua variant, optional, expected.
struct S8 { int a, b; };
struct UD { UD() {} int a, b; };
S8  make_s8()   { return S8{1, 2}; }
UD  make_ud()   { return UD{}; }
int take_ud(UD x) { return x.a; }
"""


def clang() -> str | None:
    for cand in (os.environ.get("IRIS_CLANG"), shutil.which("clang++"),
                 r"D:\Cpp\Clang\bin\clang++.exe"):
        if cand and Path(cand).exists():
            return str(cand)
    return None


def build_run(cxx: str, src: str, workdir: Path) -> str:
    path = workdir / "probe.cpp"
    path.write_text(src, encoding="utf-8")
    exe = workdir / ("probe" + (".exe" if IS_WIN else ""))
    r = subprocess.run([cxx, "-std=c++23", "-O0", str(path), "-o", str(exe)],
                       capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError("bien dich that bai:\n%s" % r.stderr[-2000:])
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError("chay that bai:\n%s" % r.stderr[-800:])
    return r.stdout


def emit_ir(cxx: str, src: str, workdir: Path) -> str:
    path = workdir / "ir.cpp"
    path.write_text(src, encoding="utf-8")
    r = subprocess.run([cxx, "-std=c++23", "-O0", "-S", "-emit-llvm", "-o", "-", str(path)],
                       capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError("emit-llvm that bai:\n%s" % r.stderr[-2000:])
    return r.stdout


def parse(out: str):
    sizes: dict[str, tuple[int, int, int]] = {}
    dumps: dict[str, list[int]] = {}
    scalars: dict[str, int] = {}
    for line in out.splitlines():
        p = line.split()
        if not p:
            continue
        if p[0] == "SIZE":
            sizes[p[1]] = (int(p[2]), int(p[3]), int(p[4]))
        elif p[0] == "BYTES":
            i = 1
            name = []
            while i < len(p) and not re.fullmatch(r"[0-9a-f]{2}", p[i]):
                name.append(p[i]); i += 1
            dumps.setdefault(" ".join(name), [int(x, 16) for x in p[i:]])
        elif p[0] in ("VALUELESS", "VINDEX", "MONOSTATE"):
            scalars[p[0]] = int(p[1])
    return sizes, dumps, scalars


def parse_defs(ir: str) -> list[dict]:
    out = []
    for line in ir.splitlines():
        if not (line.startswith("define") or line.startswith("declare")):
            continue
        m = re.search(r'@"?([^"()]+?)"?\(', line)
        if not m:
            continue
        out.append({"symbol": m.group(1), "line": line})
    return out


def find(defs: list[dict], sub: str) -> dict:
    """So khop theo CHUOI CON: MSVC bat dau bang '?', Itanium bang '_Z<len>',
    nen khong the doi chieu tien to mot cach doi xung."""
    for d in defs:
        s = d["symbol"]
        if sub in s and "in_place" not in s and "index" not in s:
            return d
    return {}


def diff(dumps: dict[str, list[int]], a: str, b: str) -> list[int]:
    """Cac offset ma hai object khac nhau. Payload giong het nhau, nen day
    chinh la index (va co the ca padding do ctor ghi)."""
    x, y = dumps[a], dumps[b]
    return [i for i in range(min(len(x), len(y))) if x[i] != y[i]]


def main() -> int:
    print("ABI cua std::variant — %s"
          % ("Windows (MSVC)" if IS_WIN else "Linux (Itanium)"))
    cxx = clang()
    if not cxx:
        print("  khong co clang++")
        return 1

    checks = []

    def check(cid: str, ok: bool, note: str) -> None:
        checks.append((cid, ok))
        print("  %-5s %s  %s" % (cid, "DAT" if ok else "HONG", note))

    with tempfile.TemporaryDirectory(prefix="iris_var_") as td:
        tmp = Path(td)
        sizes, dumps, scalars = parse(build_run(cxx, LAYOUT_SRC, tmp))
        defs = parse_defs(emit_ir(cxx, IR_SRC, tmp))

    # ---------------------------------------------------------------- Z
    print("  -- Z: bo cuc + index --")
    for k, (s, a, t) in sizes.items():
        print("     %-22s sizeof=%-3d align=%d trivial=%d" % (k, s, a, t))

    offs = {}
    for a, b, n in (("idx4 alt0", "idx4 alt1", 0), ("idx8 alt0", "idx8 alt1", 0),
                    ("idx8 alt0", "idx8 alt2", 0), ("idx16 alt0", "idx16 alt1", 0)):
        d = diff(dumps, a, b)
        print("     %-10s vs %-10s byte doi: %s" % (a, b, d))
        if n == 0:
            offs[a] = d

    # Gia tri index thuc te: doc byte tai offset tim duoc.
    def idx_of(name: str, off: int) -> int:
        return dumps[name][off]

    d4 = diff(dumps, "idx4 alt0", "idx4 alt1")
    d8 = diff(dumps, "idx8 alt0", "idx8 alt1")
    d16 = diff(dumps, "idx16 alt0", "idx16 alt1")

    check("Z1", len(d8) == 1,
          "variant 8 B: index la %d byte (offset %s)" % (len(d8), d8))
    check("Z2", d4 == [4] and d8 == [8] and d16 == [16],
          "index LUON nam ngay sau payload: payload 4/8/16 B -> offset 4/8/16")
    check("Z3", sizes["variant<char>"][0] == 2,
          "variant<char> = %d B = 1 B payload + index o offset 1, KHONG can chinh"
          % sizes["variant<char>"][0])
    check("Z4", sizes["variant<int>"][0] == 8
          and sizes["variant<monostate,int>"][0] == 8,
          "variant<int> = %d B, variant<monostate,int> = %d B"
          % (sizes["variant<int>"][0], sizes["variant<monostate,int>"][0]))
    check("Z5", sizes["variant<int,double>"][0] == 16,
          "variant<int,double> (payload 8 B) = %d B"
          % sizes["variant<int,double>"][0])
    check("Z6", sizes["variant<int,Big16>"][0] == sizes["variant<Big16,int>"][0] == 24,
          "variant<int,Big16> = %d B, thu tu tham so khong doi sizeof"
          % sizes["variant<int,Big16>"][0])

    # index ma hoa 0..n-1 theo thu tu khai bao?
    i0, i1 = dumps["idx8 alt0"][d8[0]], dumps["idx8 alt1"][d8[0]]
    i2 = dumps["idx8 alt2"][d8[0]]
    check("Z7", (i0, i1, i2) == (0, 1, 2),
          "index = chi so alternative theo thu tu khai bao: %d,%d,%d" % (i0, i1, i2))

    # ---------------------------------------------------------------- V
    print("  -- V: valueless --")
    print("     alt0: %s" % " ".join("%02x" % b for b in dumps["vless_ok"]))
    print("     vless: %s   (valueless=%d, index()=%d)"
          % (" ".join("%02x" % b for b in dumps["vless_bad"]),
             scalars["VALUELESS"], scalars["VINDEX"]))
    v_diff = diff(dumps, "vless_ok", "vless_bad")
    # payload cua variant<int,Boom> la 4 B o offset 0; byte khac nhau tu offset 4
    # tro di moi la index (payload cung khac vi alternative khac nhau).
    v_off = min([b for b in v_diff if b >= 4] or [4])
    v_byte = dumps["vless_bad"][v_off]
    check("V1", scalars["VALUELESS"] == 1,
          "valueless_by_exception() dat duoc: ctor cua alternative nem giua luc construct")
    check("V2", v_byte not in (0, 1),
          "index cua object valueless (offset %d) = 0x%02x — KHONG phai 0/1, nen "
          "bitcast ngay se doc thanh alternative hop le" % (v_off, v_byte))
    check("V3", scalars["VINDEX"] == (1 << 64) - 1,
          "index() cua object valueless = %d (variant_npos)" % scalars["VINDEX"])

    # ------------------------------------------------------------ M + C
    print("  -- M/C: mangling + calling convention --")
    for d in defs:
        if any(k in d["symbol"] for k in ("take_var", "make_var")):
            print("     %s" % d["symbol"][:82])

    var_ii = find(defs, "take_var_ii").get("symbol", "")
    var_mono = find(defs, "take_var_mono").get("symbol", "")
    line_ii = find(defs, "take_var_ii").get("line", "")
    line_id = find(defs, "take_var_id").get("line", "")
    line_b16 = find(defs, "take_var_b16").get("line", "")
    line_make_ii = find(defs, "make_var_ii").get("line", "")
    line_make_id = find(defs, "make_var_id").get("line", "")
    line_make_ud = find(defs, "make_ud").get("line", "")
    line_make_s8 = find(defs, "make_s8").get("line", "")

    if IS_WIN:
        check("M1", "?$variant@HH@std@@" in var_ii, "MSVC: %s" % var_ii[-40:])
        check("M2", "?$variant@" in var_mono, "MSVC monostate: %s" % var_mono[-46:])
    else:
        check("M1", "St7variantIJiiEE" in var_ii, "Itanium: %s" % var_ii[-40:])
        check("M2", "St7variantIJ" in var_mono, "Itanium monostate: %s" % var_mono[-46:])

    def indirect(line: str) -> bool:
        return ("byval" in line) or ("(ptr " in line)

    # Kiem CHEO voi EXPECTED-ABI §5: variant la "trivially copyable NHUNG co
    # default ctor nguoi dung" => phai giong optional<int>, khong giong POD S8.
    check("C1", not indirect(line_ii),
          "8 B: tham so di trong THANH GHI (ca hai nen)")
    if IS_WIN:
        check("C2", indirect(line_id) and indirect(line_b16),
              "MSVC: 16 B va 24 B -> bo nho")
        check("C3", "sret" in line_make_ii and "sret" in line_make_id,
              "MSVC: tra ve qua hidden pointer ke ca 8 B — Y HET optional<int>")
    else:
        check("C2", indirect(line_b16) and not indirect(line_id),
              "Itanium: 16 B -> thanh ghi; 24 B -> bo nho")
        check("C3", "sret" not in line_make_ii and "i64" in line_make_ii
              and "sret" not in line_make_id
              and bool(re.search(r"\{ i64, i\d+ \}", line_make_id)),
              "Itanium: 8 B -> RAX; 16 B -> { i64, i8 } (RAX:RDX) — Y HET optional<int>")

    check("C4", sizes.get("variant<F4a,F4b>", (0, 0, 1))[2] == 1,
          "variant<F4a,F4b> trivially copyable = %d (dieu kien cua bitcast)"
          % sizes.get("variant<F4a,F4b>", (0, 0, 0))[2])

    if IS_WIN:
        check("C5", "sret" in line_make_ud and "sret" not in line_make_s8,
              "MSVC: cung 8 B, UD -> sret con S8 -> RAX (vi tu trivial vs co ctor)")
    else:
        check("C5", "sret" not in line_make_ud and "sret" not in line_make_s8,
              "Itanium: ca hai -> RAX (vi tu chi la trivially copyable)")

    print()
    print("variant: %d/%d dat" % (sum(1 for _, ok in checks if ok), len(checks)))
    return 0 if all(ok for _, ok in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
