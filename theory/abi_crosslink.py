#!/usr/bin/env python3
"""Kiem chung cheo clang <-> cl tren cung mot TU, hai chieu, hai target.

Muc dich KHONG phai kiem tra Vyn: no kiem tra "bang vang cua clang co dung la
ABI cua MSVC khong". Neu check nay dat tren may cua ban, thi moi quy tac trong
docs/HANDOFF-G2-G4.md suy ra tu bang vang deu dung voi toolchain cua ban, khong
phai voi toolchain cua Iris.

Cach lam: cung mot file .cpp, che do CALLEE dinh nghia take_*/make_*, che do con
lai goi va in hash cua struct nhan duoc. Ref = cl/cl. Hai lan tron = clang/cl va
cl/clang. Hash khac nhau => hinh dang IR cua clang khong con bang ABI MSVC.

Chay: python theory/abi_crosslink.py
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from abi_sweep import CLANG, SHAPES  # noqa: E402

VS_ROOTS = [r"C:\Program Files", r"C:\Program Files (x86)", r"D:\Program Files", r"D:\Program Files (x86)"]
VCVARS_NAME = {"x64": "vcvars64.bat", "x86": "vcvars32.bat"}


def find_vcvars(target: str):
    """Thu tu: bien moi truong -> moi ban Visual Studio trong Program Files -> None."""
    env = os.environ.get("IRIS_VCVARS_" + target.upper())
    if env and Path(env).exists():
        return env
    for root in VS_ROOTS:
        for hit in sorted(Path(root).glob("Microsoft Visual Studio/*/*/VC/Auxiliary/Build/" + VCVARS_NAME[target])):
            if hit.exists():
                return str(hit)
    return None


def find_cl_on_path() -> bool:
    r = subprocess.run("cl 2>&1", shell=True, capture_output=True, text=True)
    out = (r.stdout or "") + (r.stderr or "")
    return "Microsoft" in out and "C/C++" in out
TARGET = {"x64": "x86_64-pc-windows-msvc", "x86": "i686-pc-windows-msvc"}
PAT = re.compile(r"^(U\w+|E|C5|A3): (-?\d+)$")


# Struct rong: khong byte nao duoc dinh nghia, nen "hash tham so nhan duoc" la cau
# hoi vo nghia — MSVC khong truyen byte nao, clang doc mot byte rac. Ca hai deu dung;
# day la ngoai le da ghi o HANDOFF §3, khong phai loi ABI.
KNOWN_EXCEPTION = {"E"}


def fixture() -> str:
    out = ["#include <stddef.h>", "#include <string.h>"]
    for name, body in SHAPES:
        out.append("struct %s { %s };" % (name, body))
    out.append("#ifdef CALLEE")
    for name, _ in SHAPES:
        out.append(
            "long long take_%s(%s v) { unsigned char* p = (unsigned char*)&v;"
            " unsigned long long h = 1469598103934665603ULL;"
            " for (size_t i = 0; i < sizeof v; ++i) { h ^= p[i]; h *= 1099511628211ULL; }"
            " return (long long)h; }" % (name, name))
        out.append(
            "%s make_%s(long long x) { %s r; memset(&r, (int)(x & 0xFF), sizeof r); return r; }"
            % (name, name, name))
    out.append("#else")
    for name, _ in SHAPES:
        out.append("long long take_%s(%s);" % (name, name))
        out.append("%s make_%s(long long);" % (name, name))
    out.append("#include <stdio.h>")
    out.append("int main(void) {")
    for name, _ in SHAPES:
        out.append('  printf("%s: %%lld\\n", take_%s(make_%s(%d)));'
                   % (name, name, name, len(name) + 17))
    out.append("  return 0;")
    out.append("}")
    out.append("#endif")
    return "\n".join(out) + "\n"


def sh(cmd: str):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)


def cl_env(target: str):
    """Tien to lenh chay cl. None neu khong co MSVC nao dung duoc."""
    vc = find_vcvars(target)
    if vc:
        return '"{0}" >nul 2>&1 && '.format(vc)
    if target == "x64" and find_cl_on_path():
        return ""
    return None


def build_and_run(work: Path, target: str):
    """-> dict ten -> (ref, mix1, mix2) hoac None neu thieu obj."""
    src = work / "cross.cpp"
    src.write_text(fixture(), encoding="utf-8")
    pre = cl_env(target)
    if pre is None:
        print("[cl] khong thay MSVC cho %s (dat IRIS_VCVARS_%s)" % (target, target.upper()))
        return None
    tgt = TARGET[target]
    res = {}

    def clang_obj(mode: str, out: str) -> bool:
        cmd = '"{0}" -target {1} -O1 -c {2} "{3}" -o "{4}"'.format(CLANG, tgt, mode, src, out)
        r = sh(cmd)
        if r.returncode != 0:
            print("[clang] %s\n%s" % (cmd, r.stderr[:600]))
        return r.returncode == 0

    ok = True
    ok &= clang_obj("-DCALLEE", str(work / "callee_clang.obj"))
    ok &= clang_obj("", str(work / "caller_clang.obj"))
    for tag, mode in (("callee_cl", "/DCALLEE"), ("caller_cl", "")):
        cmd = pre + 'cl /nologo /O1 /c {0} "{1}" /Fo"{2}"'.format(mode, src, work / (tag + ".obj"))
        r = sh(cmd)
        if r.returncode != 0:
            print("[cl] %s\n%s" % (cmd, (r.stdout + r.stderr)[:600]))
        ok &= r.returncode == 0
    if not ok:
        return None

    pairs = {
        "ref": ("caller_cl.obj", "callee_cl.obj"),
        "mix1": ("caller_cl.obj", "callee_clang.obj"),
        "mix2": ("caller_clang.obj", "callee_cl.obj"),
    }
    for tag, (caller, callee) in pairs.items():
        exe = work / ("%s_%s.exe" % (target, tag))
        r = sh(pre + 'cl /nologo /O1 "{0}" "{1}" /Fe"{2}" /link /nologo'.format(
            str(work / caller), str(work / callee), str(exe)))
        if r.returncode != 0 or not exe.exists():
            print("[link] %s\n%s" % (tag, (r.stdout + r.stderr)[:800]))
            return None
        run = subprocess.run([str(exe)], capture_output=True, text=True)
        vals = {}
        for line in run.stdout.splitlines():
            m = PAT.match(line.strip())
            if m:
                vals[m.group(1)] = int(m.group(2))
        res[tag] = vals
    return res


def check() -> dict:
    work = Path(tempfile.mkdtemp(prefix="iris-cross-"))
    out = {}
    for target in ("x64", "x86"):
        r = build_and_run(work, target)
        if r is None:
            out[target] = {"ok": False, "why": "khong bien dich/link duoc (thieu cl.exe?)"}
            continue
        bad = [n for n in r["ref"] if n not in KNOWN_EXCEPTION
               and (r["mix1"].get(n) != r["ref"][n] or r["mix2"].get(n) != r["ref"][n])]
        out[target] = {"ok": not bad, "shapes": len(r["ref"]) - len(KNOWN_EXCEPTION),
                       "bad": bad, "skipped": sorted(KNOWN_EXCEPTION),
                       "sample": sorted(r["ref"].items())[:2]}
    return out


def main() -> int:
    r = check()
    bad = 0
    for target, v in r.items():
        if v["ok"]:
            print("%-4s OK   %d hinh dang, 2 chieu, khop ref cl/cl (bo qua %s: ngoai le struct rong)"
                  % (target, v["shapes"], ", ".join(v["skipped"])))
        else:
            bad += 1
            print("%-4s SAI  %s" % (target, v.get("why") or ("lech: " + ", ".join(v["bad"]))))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())