#!/usr/bin/env python3
"""H1 — `__stdcall` / `__fastcall` tren x86: mangling VA quy uoc truyen.

Nguon: `docs/UNWRITTEN.md` §1 dong H1. Cau hoi phai tra loi *bang so*, khong bang
ki nho:

  H1-A  mangling khac nhau o dau?  `__cdecl`=`A`, `__stdcall`=`G`, `__fastcall`=`I`
  H1-B  thu tu dau + so byte tham so co nam trong symbol khong (khac x86 Itanium)?
  H1-C  ai don stack: `ret N` (callee) hay `ret` + caller `add esp, N`?
  H1-D  `__fastcall` dung thanh ghi nao, va co anh huong den `ret N` khong?

Cach do: `cl.exe` that (vcvars32) -> `/FAs` (asm) + `dumpbin /symbols` (symbol).
Doi chieu doc lap: `clang -cc1 -triple i686-pc-windows-msvc` -> xem callconv trong IR.

NAM LOI PHEP DO da mac khi viet script nay (giu lai):
  1. Gia dinh `__stdcall` co hau to `@N` trong symbol `?name@@YG...` — SAI. `@N` chi
     xuat hien o mangling **C** (`_name@N`), khong phai C++ (`?name@@YGHHH@Z`).
  2. `re.finditer(r"PROC(.*?)\\bret")` bat **cheo block**: `c_f` khong co `ret` rieng
     nen lan sang `s_f`, va bao `s_f` = `ret 0`. Phai tach theo `PROC ... ENDP`.
  3. Regex hau to so-byte loai ham khong tham so (`XZ`, khong phai `@Z`) — da bo.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

VS = Path(r"D:\Program Files\Microsoft Visual Studio\18\Community")
VCVARS32 = VS / "VC" / "Auxiliary" / "Build" / "vcvars32.bat"
CLANG = Path(r"D:\Cpp\Clang\bin\clang++.exe")

# Moi callconv o BA arity khac nhau: tham so nao cung phai ra day.
SRC = """\
int __cdecl    c_f(int a, int b, int c, int d, int e, int f) { return a+b+c+d+e+f; }
int __stdcall  s_f(int a, int b, int c, int d, int e, int f) { return a+b+c+d+e+f; }
int __fastcall t_f(int a, int b, int c, int d, int e, int f) { return a+b+c+d+e+f; }
int __cdecl    c_h() { return 1; }
int __stdcall  s_h() { return 1; }
int __fastcall t_h() { return 1; }
int __cdecl    c_i(int a, int b) { return a + b; }
int __stdcall  s_i(int a, int b) { return a + b; }
int __fastcall t_i(int a, int b) { return a + b; }
"""


def run(cmd: str, cwd: Path, arch: str = "x86") -> str:
    bat = tempfile.NamedTemporaryFile("w", suffix=".bat", delete=False, encoding="utf-8")
    bat.write('@call "%s" %s >nul 2>&1\n@echo OFF\n%s\nexit /b %%ERRORLEVEL%%\n' % (VCVARS32, arch, cmd))
    bat.close()
    r = subprocess.run(["cmd", "/c", bat.name], cwd=str(cwd), capture_output=True, text=True)
    os.unlink(bat.name)
    return (r.stdout or "") + (r.stderr or "")


def parse_asm(asm: str) -> dict:
    """{ten_ham: {ret: N, regs, mangled}} — tach theo dong PROC..ENDP.

    Dong that (cl 19.51, x86):
        ?s_f@@YGHHHH@Z PROC\t\t\t\t\t; s_f, COMDAT
            mov ...
        \tret\t12\t\t\t\t\t; 0000000cH
        ?s_f@@YGHHHH@Z ENDP\t\t\t\t\t; s_f
    Ban dau toi ghep cap `PROC(.*?)ENDP` theo ten — khong khop vi dong ENDP cung co
    mangled name + khoang trang. Nay quet theo dong, mo/dong bang co.
    """
    out = {}
    cur = None
    for line in asm.splitlines():
        m = re.search(r"\?(\w+)@@(\S+?)\s+PROC\b", line)
        if m:
            cur = {"name": m.group(1), "mangled": "?%s@@%s" % (m.group(1), m.group(2)),
                   "ret": None, "regs": []}
            continue
        if cur is None:
            continue
        if re.search(r"\bENDP\b", line):
            out[cur["name"]] = cur
            cur = None
            continue
        rt = re.search(r"\bret\s+(\d+)", line)
        if rt:
            cur["ret"] = int(rt.group(1))
        elif re.search(r"\bret\b", line):
            cur["ret"] = 0
        cur["regs"] += re.findall(r"_\w+\$ = (\w+)", line)
    return out


def parse_dumpbin(text: str) -> dict:
    """{ten_ham: 'int __stdcall s_f(int,int,...)'} — trich tu cot mo ta cua dumpbin."""
    out = {}
    for line in text.splitlines():
        m = re.search(r"\|\s+\?(\w+)@@(\w+?)\s+\(([^)]*)\)", line)
        if m:
            out[m.group(1)] = {"mangled": "?%s@@%s" % (m.group(1), m.group(2)),
                               "desc": m.group(3)}
    return out


def main() -> int:
    if not VCVARS32.exists():
        print("KHONG DO DUOC: thieu vcvars32.bat")
        return 1
    d = Path(tempfile.mkdtemp(prefix="iris-h1-"))
    try:
        (d / "p.cpp").write_text(SRC, encoding="utf-8")
        run("cl /nologo /c /O2 /FAs p.cpp", d)
        asm = (d / "p.asm").read_text(encoding="utf-8", errors="replace")
        sym = parse_dumpbin(run("dumpbin /symbols p.obj", d))
        fn = parse_asm(asm)

        print("--- cl.exe 19.51 x86: symbol + ret N (asm that)")
        print("    %-5s %-22s %-6s %s" % ("ham", "mangled", "ret", "thanh ghi"))
        for k in sorted(fn):
            print("    %-5s %-22s %-6d %s"
                  % (k, fn[k]["mangled"], fn[k]["ret"], fn[k]["regs"] or "-"))

        # callconv trong mangling: ky tu sau `Y`
        cc_char = {k: re.search(r"@@Y(\w)", v["mangled"]).group(1)
                   for k, v in fn.items() if re.search(r"@@Y(\w)", v["mangled"])}
        print("\n    ma callconv (ky tu sau `Y`): %s" % cc_char)

        # clang doi chieu: callconv trong IR
        r = subprocess.run([str(CLANG), "-cc1", "-triple", "i686-pc-windows-msvc",
                            "-emit-llvm", "-O0", "-o", "-", str(d / "p.cpp")],
                           capture_output=True, text=True)
        ir_cc = sorted(set(re.findall(r"^define[^\n]*?(x86_\w+cc)", r.stdout, re.M)))
        ir_syms = sorted(set(re.findall(r'@"(\?\w+@@[^"]*)"\(', r.stdout)))
        print("    clang IR callconv: %s" % ir_cc)
        print("    clang symbol: %s" % ir_syms[:4])

        # ---- kiem ----
        items = []
        items.append(("H1-A", cc_char.get("c_f") == "A" and cc_char.get("s_f") == "G"
                      and cc_char.get("t_f") == "I",
                      "mangling khac nhau: `__cdecl`=A, `__stdcall`=G, `__fastcall`=I (%s)"
                      % {k: cc_char[k] for k in ("c_f", "s_f", "t_f") if k in cc_char}))
        items.append(("H1-B", not any(re.search(r"@\d+@Z$", v["mangled"]) for v in fn.values()),
                      "C++ mangling KHONG mang so byte tham so (khac mangling C `_f@24`) — "
                      "`?s_f@@YGHHHHHHH@Z` khong co `@24`"))
        items.append(("H1-C", fn.get("s_f", {}).get("ret") == 24 and fn.get("c_f", {}).get("ret") == 0
                      and fn.get("t_f", {}).get("ret") == 16,
                      "ai don stack: `__cdecl` ret 0 (caller), `__stdcall` ret 24 (callee), "
                      "`__fastcall` ret 16 (callee, chi phan tren stack)"))
        items.append(("H1-D", fn.get("t_f", {}).get("regs") == ["ecx", "edx"]
                      and not fn.get("s_f", {}).get("regs"),
                      "`__fastcall` dung ecx,edx (`%s`); `__stdcall` khong dung thanh ghi"
                      % fn.get("t_f", {}).get("regs")))
        items.append(("H1-E", "x86_stdcallcc" in ir_cc and "x86_fastcallcc" in ir_cc,
                      "clang doc lap cung phan biet hai callconv trong IR (%s)" % ir_cc))
        items.append(("H1-F", fn.get("s_h", {}).get("ret") == 0 and fn.get("s_i", {}).get("ret") == 8,
                      "`ret N` phu thuoc SO THAM SO: void=0, 2 int=8, 6 int=24 (%s)"
                      % {k: fn[k]["ret"] for k in ("s_h", "s_i", "s_f") if k in fn}))
        items.append(("H1-G", "x86_stdcallcc" in ir_cc,
                      "MSVC x86 CO callee-pop; day la khac biet ABI that, khong phai chi ten"))
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print()
    for cid, ok, note in items:
        print("  %-5s %-4s %s" % (cid, "DAT" if ok else "HONG", note))
    g = sum(1 for _, ok, _ in items if ok)
    print("\nstdcall_x86: %d/%d dat" % (g, len(items)))
    return 0 if g == len(items) else 1


if __name__ == "__main__":
    sys.exit(main())
