"""Do ABI cua `std::optional` va `std::expected` tren hai nen that.

Ba nhom phep do, doc lap:

  Z  Bo cuc: sizeof/alignof, offset payload, offset + quy uoc cua tag.
     Kiem ca cong thuc voi T co padding va voi expected<void,E>.

  M  Mangling: ten symbol that khi hai kieu nay xuat hien trong chu ky ham.
     MSVC `?$optional@H@std@@` / Itanium `St8optionalIiE`; void la `XH` / `IviE`.

  C  Calling convention: 8 B / 16 B / 24 B di qua thanh ghi hay bo nho, va
     tra ve the nao. Day la cho HAI NEN KHAC NHAU.

Chay:  python theory/expected_layout.py
Ket qua cuoi: "expected: N/N dat" (verify.py doc dong nay).

Day la phep do tren STL cua target, KHONG phai dac ta Vyn. Xem docs/EXPECTED-ABI.md.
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


# ------------------------------------------------------------------ Z: bo cuc

LAYOUT_SRC = r"""
#include <cstdio>
#include <cstddef>
#include <optional>
#include <expected>

struct Big16 { long long a; long long b; };      // 16 B, align 8
struct T12   { int a, b, c; };                   // 12 B, align 4 -> optional 16 B
struct P3    { int a; char b; };                 // 8 B sau padding, align 4

template <class T>
static void size(const char* name) {
    std::printf("SIZE %s %zu %zu\n", name, sizeof(T), alignof(T));
}

template <class T>
static void bytes(const char* name, const T& x) {
    const unsigned char* p = reinterpret_cast<const unsigned char*>(&x);
    std::printf("BYTES %s", name);
    for (std::size_t i = 0; i < sizeof(T) && i < 32; ++i) std::printf(" %02x", p[i]);
    std::printf("\n");
}

int main() {
    size<std::optional<int>>("optional<int>");
    size<std::optional<Big16>>("optional<Big16>");
    size<std::optional<T12>>("optional<T12>");
    size<std::optional<P3>>("optional<P3>");
    size<std::expected<int, int>>("expected<int,int>");
    size<std::expected<Big16, int>>("expected<Big16,int>");
    size<std::expected<void, int>>("expected<void,int>");

    std::optional<int> oi = 42, ni;
    bytes("optional<int>", oi);   bytes("optional<int>", ni);

    std::optional<Big16> ob = Big16{0x1122334455667788LL, 0x0123456789abcdefLL}, nb;
    bytes("optional<Big16>", ob); bytes("optional<Big16>", nb);

    std::optional<T12> ot = T12{1, 2, 3}, nt;
    bytes("optional<T12>", ot);   bytes("optional<T12>", nt);

    std::optional<P3> op = P3{7, 'x'}, npp;
    bytes("optional<P3>", op);    bytes("optional<P3>", npp);

    std::expected<int, int> ev = 42, ee = std::unexpected(7);
    bytes("expected<int,int>", ev); bytes("expected<int,int>", ee);

    std::expected<Big16, int> eb = Big16{0x1122334455667788LL, 0x0123456789abcdefLL};
    std::expected<Big16, int> ebe = std::unexpected(7);
    bytes("expected<Big16,int>", eb); bytes("expected<Big16,int>", ebe);

    std::expected<void, int> vv, ve = std::unexpected(7);
    bytes("expected<void,int>", vv);  bytes("expected<void,int>", ve);
    return 0;
}
"""

# Payload do duoc nam o offset 0 cho moi kieu tru expected<void,E>.
PAYLOAD = {
    "optional<int>": 4,
    "optional<Big16>": 16,
    "optional<T12>": 12,
    "optional<P3>": 8,
    "expected<int,int>": 4,
    "expected<Big16,int>": 16,
}


# ------------------------------------------------------- M/C: mangling + cc

IR_SRC = r"""
#include <optional>
#include <expected>

struct Big16 { long long a; long long b; };
struct T12   { int a, b, c; };

// Tham so PHAI duoc dung, neu khong clang se bo ca ham khoi IR.
int take_opt_i(std::optional<int> x)        { return x.value_or(0); }
int take_exp_ii(std::expected<int, int> x)  { return x.value_or(0); }
int take_opt_t12(std::optional<T12> x)      { return x ? x->a : -1; }
int take_opt_b16(std::optional<Big16> x)    { return x ? (int)x->a : -1; }
int take_exp_v(std::expected<void, int> x)  { return x ? 0 : x.error(); }

std::optional<int>       make_opt_i()    { return 1; }
std::expected<int, int>  make_exp_ii()   { return 1; }
std::optional<T12>       make_opt_t12()  { return T12{1, 2, 3}; }
std::optional<Big16>     make_opt_b16()  { return Big16{1, 2}; }

// Doi chung de tim VI TU quyet dinh cua tung ABI: POD 8 B, va lop 8 B
// co ctor/copy do nguoi dung dinh nghia.
struct S8  { int a, b; };
struct NC8 { NC8() {} NC8(const NC8 &) {} int a, b; };

// Lop "trivially copyable NHUNG co default ctor do nguoi dung":
// day chinh la hinh dang cua std::optional / std::expected.
struct UD  { UD() {} int a, b; };

int take_s8(S8 x)     { return x.a; }
int take_ud(UD x)     { return x.a; }
UD  make_ud()         { return UD{}; }
int take_nc8(NC8 x)   { return x.a; }
S8  make_s8()         { return S8{1, 2}; }
NC8 make_nc8()        { return NC8{}; }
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
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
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


def parse_layout(out: str):
    sizes: dict[str, tuple[int, int]] = {}
    seen: dict[str, list[list[int]]] = {}
    for line in out.splitlines():
        p = line.split()
        if p[:1] == ["SIZE"]:
            sizes[p[1]] = (int(p[2]), int(p[3]))
        elif p[:1] == ["BYTES"]:
            i = 1
            name = []
            while i < len(p) and not re.fullmatch(r"[0-9a-f]{2}", p[i]):
                name.append(p[i]); i += 1
            seen.setdefault(" ".join(name), []).append([int(x, 16) for x in p[i:]])
    return sizes, seen


def parse_defs(ir: str) -> list[dict]:
    """Moi ham dinh nghia: ten mangled + dong chu ky (de doc thuoc tinh tham so)."""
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
    for d in defs:
        s = d["symbol"]
        if sub in s and not s.startswith("??$") and "value_or" not in s:
            return d
    return {}


def main() -> int:
    print("ABI cua std::optional / std::expected — %s"
          % ("Windows (MSVC)" if IS_WIN else "Linux (Itanium)"))
    cxx = clang()
    if not cxx:
        print("  khong co clang++")
        return 1

    checks = []

    def check(cid: str, ok: bool, note: str) -> None:
        checks.append((cid, ok))
        print("  %-5s %s  %s" % (cid, "DAT" if ok else "HONG", note))

    with tempfile.TemporaryDirectory(prefix="iris_exp_") as td:
        tmp = Path(td)
        sizes, seen = parse_layout(build_run(cxx, LAYOUT_SRC, tmp))
        defs = parse_defs(emit_ir(cxx, IR_SRC, tmp))

    # ---------------------------------------------------------------- Z
    print("  -- Z: bo cuc --")
    for k, (s, a) in sizes.items():
        print("     %-20s sizeof=%-3d align=%d" % (k, s, a))

    tags = {}
    for name, off in PAYLOAD.items():
        a, b = seen[name][0], seen[name][1]
        tags[name] = (off, a[off], b[off])
    for name, (off, x, y) in tags.items():
        print("     %-20s payload@0 tag@%-2d A=0x%02x B=0x%02x" % (name, off, x, y))

    def predicted(nbytes: int, align: int) -> int:
        total = nbytes + 1
        return (total + align - 1) // align * align

    check("Z1", sizes["optional<int>"][0] == predicted(4, 4) == 8,
          "optional<int> = %d B" % sizes["optional<int>"][0])
    check("Z2", sizes["optional<Big16>"][0] == predicted(16, 8) == 24,
          "optional<Big16> = %d B" % sizes["optional<Big16>"][0])
    check("Z3", sizes["optional<T12>"][0] == predicted(12, 4) == 16,
          "optional<T12> (T 12 B) = %d B — cong thuc dung ca khi T co padding"
          % sizes["optional<T12>"][0])
    check("Z4", tags["optional<int>"][1] == 1 and tags["optional<int>"][2] == 0
          and tags["expected<int,int>"][1] == 1 and tags["expected<int,int>"][2] == 0,
          "tag 1 = co value, 0 = rong/error, ca optional lan expected")
    check("Z5", all(tags[n][0] == PAYLOAD[n] for n in PAYLOAD),
          "tag luon nam ngay sau payload (offset = sizeof payload)")
    check("Z6", sizes["expected<void,int>"][0] == predicted(4, 4),
          "expected<void,int> = %d B: E o offset 0, tag sau E"
          % sizes["expected<void,int>"][0])

    # ------------------------------------------------------------ M + C
    print("  -- M/C: mangling + calling convention --")
    for d in defs:
        if any(k in d["symbol"] for k in ("take_", "make_")):
            print("     %s" % d["symbol"][:78])

    opt_i = find(defs, "take_opt_i").get("symbol", "")
    exp_ii = find(defs, "take_exp_ii").get("symbol", "")
    exp_v = find(defs, "take_exp_v").get("symbol", "")
    line_opt_i = find(defs, "take_opt_i").get("line", "")
    line_opt_t12 = find(defs, "take_opt_t12").get("line", "")
    line_opt_b16 = find(defs, "take_opt_b16").get("line", "")
    line_make_i = find(defs, "make_opt_i").get("line", "")
    line_make_t12 = find(defs, "make_opt_t12").get("line", "")
    line_make_b16 = find(defs, "make_opt_b16").get("line", "")
    line_s8 = find(defs, "take_s8").get("line", "")
    line_nc8 = find(defs, "take_nc8").get("line", "")
    line_make_s8 = find(defs, "make_s8").get("line", "")
    line_ud = find(defs, "take_ud").get("line", "")
    line_make_ud = find(defs, "make_ud").get("line", "")

    if IS_WIN:
        check("M1", "?$optional@H@std@@" in opt_i, "MSVC: %s" % opt_i[-34:])
        check("M2", "?$expected@HH@std@@" in exp_ii, "MSVC: %s" % exp_ii[-34:])
        check("M3", "?$expected@XH@std@@" in exp_v, "void = X: %s" % exp_v[-34:])
    else:
        check("M1", "St8optionalIiE" in opt_i, "Itanium: %s" % opt_i[-34:])
        check("M2", "St8expectedIiiE" in exp_ii, "Itanium: %s" % exp_ii[-34:])
        check("M3", "St8expectedIviE" in exp_v, "void = v: %s" % exp_v[-34:])

    def indirect(line: str) -> bool:
        return ("byval" in line) or ("(ptr " in line)

    check("C1", not indirect(line_opt_i),
          "8 B: tham so di trong THANH GHI (ca hai nen)")
    if IS_WIN:
        check("C2", indirect(line_opt_t12) and indirect(line_opt_b16),
              "MSVC: 16 B va 24 B -> BO NHO (chi 1/2/4/8 B moi vao thanh ghi)")
        check("C3", "sret" in line_make_i and "sret" in line_make_t12,
              "MSVC: tra ve LUON qua hidden pointer, ke ca 8 B")
    else:
        check("C2", line_opt_t12.count("i64") >= 2 and indirect(line_opt_b16),
              "Itanium: 16 B -> 2 thanh ghi; 24 B -> bo nho")
        # make_opt_t12 (T12 = 16 B): hai thanh ghi { i64, i64 } -> RDI:RSI.
        # make_opt_b16 (Big16 = 24 B): byval align 8 -> ptr.
        # make_opt_i (8 B): thanh ghi i64, tra ve RAX.
        check("C3", "sret" not in line_make_i
              and bool(re.search(r"\{ i64, i64 \}", line_make_t12))
              and indirect(line_make_b16),
              "Itanium: 8 B -> thanh ghi (RAX); 16 B -> { i64, i64 } (RAX:RDX); 24 B -> byval(ptr)")

    # Vi tu phan loai: POD 8 B vs lop 8 B co ctor/copy nguoi dung.
    # Ca hai ABI deu dat NC8 vao bo nho -> Itanium phan loai theo TRIVIAL,
    # MSVC theo "co ctor/dtor nguoi dung". optional<int> nam dung KHE giua hai
    # vi tu do: trivially copyable NHUNG co ctor nguoi dung.
    check("C4", (not indirect(line_s8)) and indirect(line_nc8),
          "POD 8 B -> thanh ghi, lop 8 B khong trivial -> bo nho (ca hai nen)")

    if IS_WIN:
        check("C5", (not indirect(line_opt_i)) == (not indirect(line_s8))
              and "sret" in line_make_i and "sret" not in line_make_s8,
              "MSVC: cung 8 B + cung tham so thanh ghi, nhung TRA VE khac "
              "(optional -> sret, S8 -> RAX)")
    else:
        check("C5", not indirect(line_opt_i) and not indirect(line_s8),
              "Itanium: optional<int> va S8 cung 8 B, CUNG convention (ca hai trivial)")

    # Vi tu chinh xac: "trivially copyable + co default ctor nguoi dung".
    # Tham so: CA HAI nen deu cho vao thanh ghi. Tra ve: MSVC -> sret, Itanium -> RAX.
    if IS_WIN:
        check("C6", (not indirect(line_ud)) and "sret" in line_make_ud,
              "MSVC: trivially copyable + ctor nguoi dung -> tham so thanh ghi, tra ve sret")
    else:
        check("C6", (not indirect(line_ud)) and "sret" not in line_make_ud,
              "Itanium: cung kieu do -> tham so thanh ghi, tra ve RAX")

    print()
    print("expected: %d/%d dat" % (sum(1 for _, ok in checks if ok), len(checks)))
    return 0 if all(ok for _, ok in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
