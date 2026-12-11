#!/usr/bin/env python3
"""Kiem thu ly thuyet ABI MSVC x64 bang LLVM IR phat tay.

Muc dich: chung minh rang hinh dang IR ma cac tai lieu ABI-*.md mo ta la du de
chuong trinh C++ that (clang++) goi dung vao module do. Khong co Vyn o day:
IR duoc viet tay, dung nguyen van cac quy uoc cua MSVC x64 ABI.

Moi probe:
  1. ghi <ten>.ll (module "Vyn" gia lap) va <ten>.cpp (phia C++ that),
  2. clang++ -target x86_64-pc-windows-msvc -c ca hai,
  3. link, chay, kiem ma tra ve.

Probe cuoi la doi chung am: symbol kieu Vyn hien tai (?add@@YHHH@Z, thieu 'A')
phai lam link that bai -- do la bang chung G1 trong ABI-MAP.md.

Dung: python abi_msvc_theory.py [--keep DIR]
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TARGET = "x86_64-pc-windows-msvc"


def find_clang() -> str:
    for cand in (
        os.environ.get("IRIS_CLANG"),
        shutil.which("clang++"),
        r"D:\Cpp\Clang\bin\clang++.exe",
    ):
        if cand and Path(cand).is_file():
            return cand
    sys.exit("clang++ khong tim thay; dat bien IRIS_CLANG")


IR_FREE = """target triple = "x86_64-pc-windows-msvc"

; int add(int, int): '?' name '@@' 'Y' 'A' <ret> <params> '@Z'
define i32 @"?add@@YAHHH@Z"(i32 %a, i32 %b) {
  %r = add i32 %a, %b
  ret i32 %r
}
"""

CPP_FREE = """#include <cstdio>
int add(int a, int b);
int main() {
    int r = add(3, 4);
    std::printf("add(3,4) = %d | ", r);
    return r == 7 ? 0 : 1;
}
"""

IR_BYVAL = """target triple = "x86_64-pc-windows-msvc"
%struct.P16 = type { i64, i64 }

; int sum16(P16): struct 16 byte truyen bang con tro, ma 'U' <ten struct> '@@'
define i32 @"?sum16@@YAHUP16@@@Z"(ptr %p) {
  %f0 = getelementptr %struct.P16, ptr %p, i32 0, i32 0
  %a = load i64, ptr %f0
  %f1 = getelementptr %struct.P16, ptr %p, i32 0, i32 1
  %b = load i64, ptr %f1
  %s = add i64 %a, %b
  %t = trunc i64 %s to i32
  ret i32 %t
}
"""

CPP_BYVAL = """#include <cstdio>
struct P16 { long long a; long long b; };
int sum16(P16 p);
int main() {
    P16 p{20, 22};
    int r = sum16(p);
    std::printf("sum16 = %d | ", r);
    return r == 42 ? 0 : 1;
}
"""

IR_SRET = """target triple = "x86_64-pc-windows-msvc"
%struct.P12 = type { i32, i32, i32 }

; P12 make12(int): struct 12 byte tra qua sret, ma tra '?A' + ten struct
define void @"?make12@@YA?AUP12@@H@Z"(ptr sret(%struct.P12) align 4 %out, i32 %v) {
  %f0 = getelementptr %struct.P12, ptr %out, i32 0, i32 0
  %f1 = getelementptr %struct.P12, ptr %out, i32 0, i32 1
  %f2 = getelementptr %struct.P12, ptr %out, i32 0, i32 2
  store i32 %v, ptr %f0, align 4
  store i32 %v, ptr %f1, align 4
  store i32 %v, ptr %f2, align 4
  ret void
}
"""

CPP_SRET = """#include <cstdio>
struct P12 { int a; int b; int c; };
P12 make12(int v);
int main() {
    P12 p = make12(14);
    int r = p.a + p.b + p.c;
    std::printf("make12 = %d | ", r);
    return r == 42 ? 0 : 1;
}
"""

IR_VTABLE = """target triple = "x86_64-pc-windows-msvc"
%struct.Shape = type { ptr }

; vftable MSVC: khong offset-to-top/typeinfo trong bang, slot 0 = area,
; slot 1 = scalar deleting destructor ('??_G'), vptr la field 0 cua object.
@"??_7Shape@@6B@" = global [2 x ptr] [
  ptr @"?area@Shape@@UEAAHXZ",
  ptr @"??_GShape@@UEAAPEAXI@Z"
]

@vyn_shape = internal global %struct.Shape zeroinitializer, align 8

define i32 @"?area@Shape@@UEAAHXZ"(ptr %this) {
  ret i32 42
}

define ptr @"??_GShape@@UEAAPEAXI@Z"(ptr %this, i32 %flags) {
  ret ptr %this
}

define ptr @vyn_make_shape() {
  store ptr @"??_7Shape@@6B@", ptr @vyn_shape, align 8
  ret ptr @vyn_shape
}
"""

CPP_VTABLE = """#include <cstdio>
struct Shape { virtual int area(); virtual ~Shape(); };
extern "C" Shape *vyn_make_shape();
int main() {
    Shape *s = vyn_make_shape();
    int r = s->area();
    std::printf("Shape::area = %d | ", r);
    return r == 42 ? 0 : 1;
}
"""

IR_VYN_SYMBOL = """target triple = "x86_64-pc-windows-msvc"

; Doi chung am: symbol kieu Vyn 0.6 (?add@@YHHH@Z) -- thieu 'A' sau 'Y'.
define i32 @"?add@@YHHH@Z"(i32 %a, i32 %b) {
  %r = add i32 %a, %b
  ret i32 %r
}
"""

PROBES = [
    ("free_fn", IR_FREE, CPP_FREE, "run"),
    ("byval_16", IR_BYVAL, CPP_BYVAL, "run"),
    ("sret_12", IR_SRET, CPP_SRET, "run"),
    ("vtable", IR_VTABLE, CPP_VTABLE, "run"),
    ("vyn_symbol_control", IR_VYN_SYMBOL, CPP_FREE, "link-fail"),
]


def call(cmd, cwd):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def run_probe(cc: str, name: str, ir: str, cpp: str, expect: str, work: Path):
    (work / (name + ".ll")).write_text(ir, encoding="utf-8")
    (work / (name + ".cpp")).write_text(cpp, encoding="utf-8")

    steps = [
        ("ir", [cc, "-target", TARGET, "-c", name + ".ll", "-o", name + ".ir.obj"]),
        ("cpp", [cc, "-target", TARGET, "-c", name + ".cpp", "-o", name + ".cc.obj"]),
        ("link", [cc, "-target", TARGET, name + ".ir.obj", name + ".cc.obj", "-o", name + ".exe"]),
    ]
    log = []
    for tag, cmd in steps:
        proc = call(cmd, work)
        log.append((tag, proc.returncode, (proc.stderr or "").strip()))
        if proc.returncode != 0 and not (tag == "link" and expect == "link-fail"):
            return False, log, "bien dich that bai"

    if expect == "link-fail":
        ok = log[-1][1] != 0
        return ok, log, "link that bai dung nhu du kien" if ok else "link thanh cong (sai!)"

    proc = call([str(work / (name + ".exe"))], work)
    log.append(("run", proc.returncode, (proc.stdout or "").strip()))
    return proc.returncode == 0, log, "chay dung" if proc.returncode == 0 else "sai ket qua"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--keep", metavar="DIR", help="giu artifact trong DIR thay vi temp")
    args = ap.parse_args()

    cc = find_clang()
    work = Path(args.keep).resolve() if args.keep else Path(tempfile.mkdtemp(prefix="iris-abi-"))
    work.mkdir(parents=True, exist_ok=True)
    print("clang : " + cc)
    print("target: " + TARGET)
    print("work  : " + str(work))
    print()

    failed = 0
    for name, ir, cpp, expect in PROBES:
        ok, log, msg = run_probe(cc, name, ir, cpp, expect, work)
        print(("[PASS] " if ok else "[FAIL] ") + name.ljust(20) + msg)
        if not ok:
            failed += 1
            for tag, code, err in log:
                if code != 0:
                    print("       " + tag + " exit=" + str(code))
                    print("       " + err.replace(chr(10), chr(10) + "       "))
    print()
    print(str(len(PROBES) - failed) + "/" + str(len(PROBES)) + " probe dat")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
