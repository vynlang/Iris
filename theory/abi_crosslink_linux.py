#!/usr/bin/env python3
"""Cross-link THAT Vyn <-> C++ tren Linux (x86_64, Itanium ABI).

Vyn 0.7.0 sinh duoc ELF object tu Windows bang `vyn --platform linux-x64 -o x.o`.
Script nay:
  1. sinh Vyn source cho 15 hinh dang struct (bo mang) + C++ main goi vao,
  2. compile Vyn -> .o (ELF x86_64) va g++ -> .o trong WSL,
  3. link, chay, kiem ket qua THAT (khong phai chi doc IR).

Moi hinh dang co hai chieu:
  take_<name>(NAME v): C++ dat v.a = 5, Vyn tra `(int64)(v.a)` -> phai bang 5.
  make_<name>(long x): Vyn dat r.a = 7, C++ kiem u.a -> phai bang 7.

Khong sua gi trong kho vyn. Chay: python theory/abi_crosslink_linux.py
Dat IRIS_VYN tro toi stage 1 0.7.0.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from abi_sweep import SHAPES  # noqa: E402
from abi_linux import _sh, have_linux_env  # noqa: E402
from abi_fixtures import VYN, vyn_body  # noqa: E402

BT = chr(96)


def win_to_wsl_path(p: Path) -> str:
    s = str(p.resolve())
    if len(s) >= 2 and s[1] == ":":
        return "/mnt/" + s[0].lower() + s[2:].replace("\\", "/")
    return s.replace("\\", "/")


def first_field_vyn(body: str) -> str:
    """'int a; char b;' -> 'int32' (kieu Vyn cua field a); rong -> ''."""
    b = vyn_body(body).strip()
    if not b:
        return ""
    return b.split()[0]


def vyn_source(rows: list) -> str:
    lines = []
    for name, body in rows:
        vb = vyn_body(body)
        lines.append("struct %s { %s};" % (name, vb + " " if vb else ""))
    for name, body in rows:
        ty = first_field_vyn(body)
        if ty:
            lines.append("int64 take_%s(%s v) { unsafe { return (int64)(v.a); } }" % (name, name))
            lines.append("%s make_%s(int64 x) { %s r; unsafe { r.a = 7; } return r; }" % (name, name, name))
        else:
            lines.append("int64 take_%s(%s v) { return 123; }" % (name, name))
            lines.append("%s make_%s(int64 x) { %s r; return r; }" % (name, name, name))
    return "\n".join(lines) + "\n"


def cpp_source(rows: list) -> str:
    out = ["#include <cstdio>", "#include <cstdint>"]
    for name, body in rows:
        out.append("struct %s { %s };" % (name, body))
    for name, _ in rows:
        out.append("long take_%s(%s v);" % (name, name))
        out.append("%s make_%s(long x);" % (name, name))
    out.append("static int fails = 0;")
    out.append("static void chk(const char* what, long got, long want) {")
    out.append('  if (got != want) { printf("  SAI %s: got %ld want %ld\\n", what, got, want); fails++; }')
    out.append("}")
    out.append("int main() {")
    for name, body in rows:
        ty = first_field_vyn(body)
        if ty:
            out.append("  { %s u{}; u.a = 5; long t = take_%s(u); chk(\"take_%s\", t, 5);" % (name, name, name))
            out.append("    %s m = make_%s(7); chk(\"make_%s.a\", (long)m.a, 7); }" % (name, name, name))
        else:
            out.append("  { %s u{}; long t = take_%s(u); chk(\"take_%s\", t, 123);" % (name, name, name))
            out.append("    long sz = (long)sizeof(make_%s(7)); (void)sz; }" % name)
    out.append('  printf("fails=%d\\n", fails);')
    out.append("  return fails ? 1 : 0;")
    out.append("}")
    return "\n".join(out) + "\n"


def main() -> int:
    if not Path(VYN).exists():
        print("khong thay compiler Vyn: %s" % VYN)
        return 2
    if not have_linux_env():
        print("bo qua: khong co WSL/Linux de link va chay")
        return 0
    rows = [r for r in SHAPES if "[" not in r[1]]
    work = Path(tempfile.mkdtemp(prefix="iris-xl-"))
    vsrc, csrc = work / "vyn.vyn", work / "main.cpp"
    vobj, cobj, exe = work / "vyn.o", work / "main.o", work / "xl"

    vsrc.write_text(vyn_source(rows), encoding="utf-8")
    csrc.write_text(cpp_source(rows), encoding="utf-8")

    r = subprocess.run([VYN, "--platform", "linux-x64", "-o", str(vobj), str(vsrc)],
                       capture_output=True, text=True)
    if r.returncode != 0 or not vobj.exists():
        print("vyn khong sinh duoc object Linux:\n%s" % (r.stderr or r.stdout)[:800])
        return 2

    w = win_to_wsl_path(work)
    cmd = ("cd '%s' && g++ -std=c++17 -O0 -c main.cpp -o main.o && "
           "g++ main.o vyn.o -o xl && ./xl" % w)
    res = _sh(cmd)
    out = (res.stdout or "") + (res.stderr or "")
    print(out.strip())

    # doc ket qua: dong "SAI ..." la hinh dang hong
    fails = [l for l in out.splitlines() if "SAI " in l or "undefined reference" in l
             or "error:" in l]
    bad_shapes = set()
    for l in fails:
        for name, _ in rows:
            if ("take_" + name) in l or ("make_" + name) in l:
                bad_shapes.add(name)

    print()
    ran = "fails=" in out
    print("| Hinh dang | take (C++ -> Vyn) | make (Vyn -> C++) |")
    print("|---|---|---|")
    for name, _ in rows:
        if not ran:
            st = "khong ro"
        elif name in bad_shapes:
            st = "SAI"
        else:
            st = "OK"
        print("| %s | %s | %s |" % (BT + name + BT, st, st))
    print()
    total = len(rows) * 2
    bad = len(bad_shapes) * 2 if ran else total
    print("%d/%d dong dat, %d dong do." % (total - bad, total, bad))
    shutil.rmtree(work, ignore_errors=True)
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
