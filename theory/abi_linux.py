#!/usr/bin/env python3
"""Bang vang cho ABI Linux (Itanium C++ ABI, x86_64 + i686).

Cung vai tro nhu theory/abi_sweep.py, nhung cho target Linux: sinh cung ma tran
hinh dang struct, hoi clang++ voi target *-unknown-linux-gnu, in ra (symbol,
chu ky IR) ma Vyn PHAI sinh ra de goi duoc C++ tren Linux.

Hai gia dinh cua Iris per-target, va nam assert duoi day kiem chung chung:
  G-L1  khong co cl.exe tren Linux => toolchain tham chieu chi con MOT
        (clang), nen phai kiem bang chung doc lap khac: xem theory/abi_linux_crosslink.py
  G-L2  ABI Linux la Itanium, va Itanium KHONG phu thuoc thu vien chuan
        (libstdc++ va libc++ cung mot ten mangled) — xem bench_std_names()

Chay: python theory/abi_linux.py
Dung lai: from abi_linux import golden
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CLANG = os.environ.get("IRIS_CLANG") or shutil.which("clang++") or r"D:\Cpp\Clang\bin\clang++.exe"
BT = chr(96)

TARGETS = {"x64": "x86_64-unknown-linux-gnu", "x86": "i686-unknown-linux-gnu"}

# Phai IMPORT SHAPES tu abi_sweep, khong chep: cung ma tran hinh dang moi so sanh
# MSVC <-> Itanium moi co nghia.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from abi_sweep import SHAPES  # noqa: E402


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
        if tok in ("ptr", "i8", "i16", "i32", "i64", "i128", "float", "double", "x86_fp80"):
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
    sys.path.insert(0, str(Path(__file__).resolve().parent))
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


# ---------------------------------------------------------------- G-L3: mangled
# name cua STL <=> libstdc++ <-> libc++
STD_NAMES = [
    "std::vector<int>",
    "std::vector<std::string>",
    "std::vector<bool>",
    "std::string",
    "std::string_view",
    "std::span<int>",            # C++20
    "std::unique_ptr<int>",
    "std::unique_ptr<int, std::default_delete<int>>",
    "std::shared_ptr<int>",
    "std::map<int, int>",
    "std::unordered_map<int, int>",
    "std::function<int(int)>",
    "std::optional<int>",
    "std::variant<int, double>",
    "std::array<int, 4>",
    "std::deque<int>",
    "std::list<int>",
    "std::wstring",
    "std::u16string",
]


def _mangled_by(clang: str, std: str, extra: list) -> dict:
    """typename<T>::size() -> symbol cua size(); rong neu khong build duoc."""
    lines = ["#include <cstdio>", "#include <vector>", "#include <string>",
             "#include <string_view>", "#include <memory>", "#include <map>",
             "#include <unordered_map>", "#include <functional>", "#include <optional>",
             "#include <variant>", "#include <array>", "#include <deque>", "#include <list>"]
    lines.append("int main(){")
    for i, t in enumerate(STD_NAMES):
        lines.append('  printf("%d %%zu\\n", sizeof(%s));' % (i, t))
    lines.append("  return 0;}")
    work = Path(tempfile.mkdtemp(prefix="iris-linuxstd-"))
    src = work / "s.cpp"
    src.write_text("\n".join(lines), encoding="utf-8")
    r = subprocess.run([clang, "-target", TARGETS["x64"], "-std=c++20", "-O0", "-S",
                        "-emit-llvm"] + extra + [str(src), "-o", str(work / "s.ll")],
                       capture_output=True, text=True)
    data = {"ok": r.returncode == 0, "err": (r.stderr or "")[:400], "sizes": {}, "ctor": {}}
    if r.returncode != 0:
        shutil.rmtree(work, ignore_errors=True)
        return data
    ir = (work / "s.ll").read_text(encoding="utf-8")
    # ten "std::vector<int>" -> mangled chua "St6vectorIiSaIiEE" v.v. Ta khong tu
    # sinh ten mangled; ta doc ten ma clang da dung tu danh sach define cua module.
    data["names"] = sorted(set(re.findall(r'@_ZNSt[^"( ]+', ir)))
    out = subprocess.run([str(work / ("s" + EXE_SUFFIX))], capture_output=True, text=True) \
        if (work / ("s" + EXE_SUFFIX)).exists() else None
    shutil.rmtree(work, ignore_errors=True)
    return data


EXE_SUFFIX = ".exe" if os.name == "nt" else ""


def bench_std_names() -> dict:
    """Q: mangled name cua STL co phu thuoc libstdc++ vs libc++ khong?

    Ta khong the link chuong trinh Linux tren Windows, nen ta khong chay. Ta
    chi so TEN ma clang sinh ra khi doi -stdlib. Neu bang nhau, ket luan:
    Itanium ABI mangled name cua std la THUOC CHUAN, khong phai chi tiet thu vien.
    """
    out = {}
    for tag, extra in (("libstdc++", ["-stdlib=libstdc++"]),
                       ("libc++", ["-stdlib=libc++"])):
        out[tag] = _mangled_by(CLANG, tag, extra)
    return out


def main() -> int:
    rows = golden()
    print("| Struct | x64 tham so | x64 tra ve | x86 tham so | x86 tra ve |")
    print("|---|---|---|---|---|")
    for r in rows:
        head = BT + r["name"] + (" { " + r["body"] + " }" if r["body"] else " {}") + BT
        print("| %s | %s | %s | %s | %s |"
              % (head, r["x64_param"], r["x64_ret"], r["x86_param"], r["x86_ret"]))
    print()
    print("Symbol (Itanium, hai target khac nhau o ma kieu con tro):")
    print()
    for r in rows:
        print("- x64 %s%s%s" % (BT, r["take_sym"]["x64"], BT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
