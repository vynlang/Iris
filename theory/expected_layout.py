"""Do bo cuc `std::optional` va `std::expected` tren hai ABI that.

Cau hoi: `sexpected<T,E>` cua Vyn co the bitcast sang `std::expected<T,E>` khong,
hay phai chuyen bang ham? Truoc khi tra loi "khong", phai biet:

  Z1  kich thuoc/alignment cua optional<int>, expected<int,int>, va mot T 16 B
  Z2  byte nao la tag (engaged/empty), gia tri 0/1 co giong nhau khong
  Z3  payload nam o offset nao
  Z4  optional va expected co cung quy uoc tag khong

Chay:  python theory/expected_layout.py
Ket qua cuoi: "expected: N/N dat" (verify.py doc dong nay).

Day la phep do tren STL cua target, KHONG phai dac ta Vyn. Ket luan "bitcast
duoc" chi dung cho T/E trivial va chi khi ca Z1-Z4 khop; nguoc lai phai chuyen.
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

SRC = r"""
#include <cstdio>
#include <cstring>
#include <optional>
#include <expected>

struct Big { long long a; long long b; };

template <class T>
static void dump(const char* name, const T& x) {
    const unsigned char* p = reinterpret_cast<const unsigned char*>(&x);
    std::printf("BYTES %s", name);
    for (std::size_t i = 0; i < sizeof(T) && i < 24; ++i) std::printf(" %02x", p[i]);
    std::printf("\n");
}

template <class T>
static void size(const char* name) {
    std::printf("SIZE %s %zu %zu\n", name, sizeof(T), alignof(T));
}

int main() {
    size<std::optional<int>>("optional<int>");
    size<std::optional<Big>>("optional<Big>");
    size<std::expected<int, int>>("expected<int,int>");
    size<std::expected<Big, int>>("expected<Big,int>");

    std::optional<int> oi = 42;
    std::optional<int> ni;
    dump("optional<int>", oi);
    dump("optional<int>", ni);

    std::optional<Big> ob = Big{0x1122334455667788LL, 0x0123456789abcdefLL};
    std::optional<Big> nb;
    dump("optional<Big>", ob);
    dump("optional<Big>", nb);

    std::expected<int, int> ev = 42;
    std::expected<int, int> ee = std::unexpected(7);
    dump("expected<int,int>", ev);
    dump("expected<int,int>", ee);

    std::expected<Big, int> eb = Big{0x1122334455667788LL, 0x0123456789abcdefLL};
    std::expected<Big, int> eb_err = std::unexpected(7);
    dump("expected<Big,int>", eb);
    dump("expected<Big,int>", eb_err);
    return 0;
}
"""


def clang() -> str | None:
    for cand in (os.environ.get("IRIS_CLANG"), shutil.which("clang++"),
                 r"D:\Cpp\Clang\bin\clang++.exe"):
        if cand and Path(cand).exists():
            return str(cand)
    return None


def run_probe(cxx: str, extra: list[str], workdir: Path) -> str:
    src = workdir / "layout.cpp"
    src.write_text(SRC, encoding="utf-8")
    exe = workdir / ("layout" + (".exe" if IS_WIN else ""))
    cmd = [cxx, "-std=c++23", "-O0", *extra, str(src), "-o", str(exe)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError("bien dich that bai:\n%s" % r.stderr[-2000:])
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError("chay that bai:\n%s" % r.stderr[-800:])
    return r.stdout


def parse(out: str):
    sizes, bytes_ = {}, {}
    for line in out.splitlines():
        p = line.split()
        if p[:1] == ["SIZE"]:
            sizes[p[1]] = (int(p[2]), int(p[3]))
        elif p[:1] == ["BYTES"]:
            # BYTES <ten co the co dau cach> <hex...>
            i = 1
            name = []
            while i < len(p) and not re.fullmatch(r"[0-9a-f]{2}", p[i]):
                name.append(p[i]); i += 1
            bytes_[" ".join(name)] = [int(x, 16) for x in p[i:]]
    return sizes, bytes_


def diff_positions(a: list[int], b: list[int]) -> list[int]:
    return [i for i, (x, y) in enumerate(zip(a, b)) if x != y]


def main() -> int:
    print("Do bo cuc std::optional / std::expected")
    cxx = clang()
    if not cxx:
        print("  khong co clang++")
        return 1
    with tempfile.TemporaryDirectory(prefix="iris_exp_") as td:
        out = run_probe(cxx, [], Path(td))
    sizes, b = parse(out)
    for k, (s, a) in sizes.items():
        print("  %-22s sizeof=%-3d align=%d" % (k, s, a))

    pairs = [
        ("optional<int>", "optional<int>"),
        ("optional<Big>", "optional<Big>"),
        ("expected<int,int>", "expected<int,int>"),
    ]
    # dump() ghi cung ten cho ca engaged va empty: lay theo thu tu xuat hien
    order = []
    for line in out.splitlines():
        p = line.split()
        if p[:1] == ["BYTES"]:
            i = 1
            name = []
            while i < len(p) and not re.fullmatch(r"[0-9a-f]{2}", p[i]):
                name.append(p[i]); i += 1
            order.append((" ".join(name), [int(x, 16) for x in p[i:]]))
    seen: dict[str, list[list[int]]] = {}
    for name, data in order:
        seen.setdefault(name, []).append(data)

    checks = []

    def check(cid: str, ok: bool, note: str) -> None:
        checks.append((cid, ok))
        print("  %-6s %s  %s" % (cid, "DAT" if ok else "HONG", note))

    # Bo cuc do duoc: payload truoc, tag ngay sau payload (khong phai heuristic).
    PAYLOAD = {"optional<int>": 4, "optional<Big>": 16,
               "expected<int,int>": 4, "expected<Big,int>": 16}

    def tag_report(name: str) -> tuple[int, int, int]:
        off = PAYLOAD[name]
        engaged, empty = seen[name][0], seen[name][1]
        return off, engaged[off], empty[off]

    off_oi, e_oi, n_oi = tag_report("optional<int>")
    off_ob, e_ob, n_ob = tag_report("optional<Big>")
    off_ei, e_ei, n_ei = tag_report("expected<int,int>")
    off_eb, e_eb, n_eb = tag_report("expected<Big,int>")

    print()
    print("  optional<int>       tag@%-2d engaged=0x%02x empty=0x%02x" % (off_oi, e_oi, n_oi))
    print("  optional<Big>       tag@%-2d engaged=0x%02x empty=0x%02x" % (off_ob, e_ob, n_ob))
    print("  expected<int,int>   tag@%-2d value=0x%02x error=0x%02x" % (off_ei, e_ei, n_ei))
    print("  expected<Big,int>   tag@%-2d value=0x%02x error=0x%02x" % (off_eb, e_eb, n_eb))
    for name in ("optional<int>", "expected<int,int>"):
        print("  bytes %-18s A=%s" % (name, " ".join("%02x" % x for x in seen[name][0])))
        print("  bytes %-18s B=%s" % (name, " ".join("%02x" % x for x in seen[name][1])))

    check("Z1", sizes["optional<int>"][0] == 8 and sizes["optional<Big>"][0] == 24,
          "optional<int>=%d, optional<Big>=%d (8/24)"
          % (sizes["optional<int>"][0], sizes["optional<Big>"][0]))
    check("Z2", off_oi == 4 and e_oi == 1 and n_oi == 0,
          "optional<int>: tag@4, 1=co gia tri, 0=rong")
    check("Z3", sizes["expected<int,int>"][0] == 8 and off_ei == 4 and e_ei == 1 and n_ei == 0,
          "expected<int,int>: %d B, tag@4, 1=value, 0=error"
          % sizes["expected<int,int>"][0])
    check("Z4", off_ob == 16 and off_eb == 16 and e_ob == 1 and e_eb == 1
          and sizes["expected<Big,int>"][0] == 24,
          "T 16 B: tag@16 cho ca optional<Big> va expected<Big,int> (%d B)"
          % sizes["expected<Big,int>"][0])
    check("Z5", off_oi == off_ei and e_oi == e_ei,
          "optional va expected cung quy uoc tag tren ABI nay (offset %d, 1=ok)" % off_oi)

    print()
    print("expected: %d/%d dat" % (sum(1 for _, ok in checks if ok), len(checks)))
    return 0 if all(ok for _, ok in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
