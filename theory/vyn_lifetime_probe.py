#!/usr/bin/env python3
"""Trang thai THAT cua Vyn ve vong doi phan tu — do bang chinh compiler, khong doc spec.

Nam su kien, in ra de nguoi doc thay ngay cai nao con thieu:

  1. field co dtor            -> Vyn co tu huy field khong?
  2. goi dtor tuong minh      -> `x.~T()` co bien dich khong?
  3. field co dtor, KHONG ~H  -> bien the im lang: co huy field khong?
  4. copy constructor         -> `C b = a` co goi copy ctor khong?
  5. move constructor         -> `C(C&&)` co bien dich khong?

Script nay KHONG bao do khi Vyn con thieu — no la bang trang thai. Nhung khi mot
lo hong duoc va, dong tuong ung doi tu GAP sang CHG, va do la luc phai sua
docs/stdlib/NONTRIVIAL-ELEM-ABI.md (bang §0 va §8) cung nhu
docs/HANDOFF-DROP-GLUE.md §0.

Chay: python theory/vyn_lifetime_probe.py
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_VYN = r"D:\project\Ivy\ivyc\selfhost\bootstrap\vyn-stage0.exe"

HEAD = '#pragma vyn cnumber\nextern "C" { int printf(const char* fmt, ...); }\n'

CASES = {
    "field_dtor": HEAD + """
struct Logger { int32 id; ~Logger() { printf("dtor\\n"); } };
struct H { Logger l; ~H() { printf("dtor H\\n"); } };
int32 main() { H h; return 0; }
""",
    "explicit_dtor_call": HEAD + """
struct Logger { int32 id; ~Logger() { printf("dtor\\n"); } };
struct H { Logger l; ~H() { this.l.~Logger(); } };
int32 main() { return 0; }
""",
    # Bien the te nhat: chu so huu KHONG khai bao ~H. Mot ban va chi biet de y
    # `~H` se lam dong nay van GAP — do la ly do no la mot dong rieng.
    "field_dtor_outer_silent": HEAD + """
struct Logger { int32 id; ~Logger() { printf("dtor\\n"); } };
struct H { Logger l; };
int32 main() { H h; return 0; }
""",
    "copy_ctor_called": HEAD + """
struct C { int32 v; C(const C& o) : v(o.v) { printf("COPY\\n"); } ~C() { printf("DTOR\\n"); } };
int32 main() { C a; a.v = 5; C b = a; return 0; }
""",
    "move_ctor_syntax": HEAD + """
struct C { int32 v; C(C&& o) : v(o.v) { printf("MOVE\\n"); } ~C() { printf("DTOR\\n"); } };
int32 main() { return 0; }
""",
}

# Trang thai da ghi trong NONTRIVIAL-ELEM-ABI.md §2.2. Khi doi -> phai sua doc.
EXPECTED_GAP = {
    "field_dtor": True,                # thieu: khong huy field
    "explicit_dtor_call": True,        # thieu: loi cu phap
    "field_dtor_outer_silent": True,   # thieu: im lang hoan toan (khong ca ~H)
    "copy_ctor_called": True,          # thieu: bit-copy, khong goi copy ctor
    "move_ctor_syntax": True,          # thieu: loi cu phap
}


def run_case(exe: str, name: str, src: str, work: Path) -> tuple:
    """-> (compiled: bool, ir: str, stderr: str)"""
    f = work / (name + ".vyn")
    f.write_text(src, encoding="utf-8")
    out = work / (name + ".ll")
    r = subprocess.run([exe, str(f), "-o", str(out)], capture_output=True, text=True)
    ir = out.read_text(encoding="utf-8", errors="replace") if out.exists() else ""
    return (r.returncode == 0, ir, (r.stdout or "") + (r.stderr or ""))


def verdict(name: str, compiled: bool, ir: str) -> tuple:
    """-> (con_thieu: bool, ghi_chu: str)"""
    if name == "field_dtor":
        dt_ok = "?1Logger@" in ir and ir.count("?1Logger@@AEXAAV@Z") >= 2
        # >=2: mot lan cho dinh nghia, mot lan cho call site
        return (not dt_ok, "~Logger duoc goi" if dt_ok else "~Logger KHONG duoc goi")
    if name == "field_dtor_outer_silent":
        called = any(l.strip().startswith("call") and "?1Logger@@AEXAAV@Z" in l
                     for l in ir.splitlines())
        return (not called,
                "~Logger duoc goi du H khong co ~H" if called
                else "im lang: ~Logger KHONG duoc goi")
    if name == "explicit_dtor_call":
        return (not compiled, "bien dich duoc" if compiled else "loi cu phap")
    if name == "copy_ctor_called":
        # chi tinh CALL SITE (dong bat dau bang `call`), khong tinh dong `define`
        call_site = any(l.strip().startswith("call") and "?0C@@" in l
                        for l in ir.splitlines())
        return (not call_site, "copy ctor duoc goi" if call_site else "bit-copy, khong goi copy ctor")
    if name == "move_ctor_syntax":
        return (not compiled, "bien dich duoc" if compiled else "loi cu phap")
    return (True, "?")


def main() -> int:
    exe = os.environ.get("IRIS_VYN", DEFAULT_VYN)
    if not Path(exe).exists():
        print("khong thay vyn-stage0: %s" % exe)
        print("dat IRIS_VYN=<duong dan vyn-stage0.exe>")
        return 2
    work = Path(tempfile.mkdtemp(prefix="iris-life-"))
    changed = []
    for name, src in CASES.items():
        compiled, ir, err = run_case(exe, name, src, work)
        gap, note = verdict(name, compiled, ir)
        want = EXPECTED_GAP[name]
        if gap == want:
            tag = "GAP " if gap else "OK  "
        else:
            tag = "CHG "
            changed.append(name)
        print("%s %-20s %-40s (tai lieu ghi: %s)" % (
            tag, name, note, "con thieu" if want else "da co"))
    print()
    if changed:
        print("CAN SUA TAI LIEU: %s da doi trang thai -> cap nhat "
              "docs/stdlib/NONTRIVIAL-ELEM-ABI.md §0 va §8" % ", ".join(changed))
    else:
        print("khop tai lieu: ca %d lo hong van con (NONTRIVIAL-ELEM-ABI.md §2.2)"
              % len(EXPECTED_GAP))
    return 0


if __name__ == "__main__":
    sys.exit(main())
