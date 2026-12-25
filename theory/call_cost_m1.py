#!/usr/bin/env python3
"""Protocol v1 (M1): do chi phi goi Vyn <-> C++/C (docs/ABI-CALL-COST.md muc 1-4).

Do tren Vyn 0.7.0 (stage 1 build tu nguon — dat IRIS_VYN tro toi no).

Treatment:
  T0  C++ -> C++             nen (denominator)
  T2  Vyn -> C++             treatment chinh (Linux; Windows bi chan boi A1/A2)
  T3  C++ -> Vyn (symbol C++) treatment chinh chieu nguoc (Linux)
  T4  Vyn -> C (extern "C")  doi chung (Linux + Windows)
  T3c C++ -> Vyn (extern "C") phu tro
  T5c C++ -> shim -> C++     phu tro, proxy cho T5 khi khong co Rust (Linux)
  T5  Rust -> shim -> C++    doi thu (Windows, neu co rustc)

Moi treatment la mot chuong trinh rieng; C/C++ bien dich bang clang 21.1.6,
-O2 -fno-lto (khong LTO/PGO), ham dich noinline. Vyn 0.7.0 khong co co -O va
khong co thuoc tinh noinline — ghi ro trong JSON (caveat). Runner: rdtsc + lfence,
tru vong rong, xor sau loi goi chong tail-call, warmup 3e5, chay xen ke A/B/B/A,
bo 5 lan dau, bao min / trung vi / MAD + CI 95% (bootstrap trung vi).

Dung:
  $env:IRIS_VYN = <stage1 0.7.0>
  python theory/call_cost_m1.py --platform both --runs 31 --out results_m1.json
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

N1 = 100_000
NK = 1024
NKREP = 64
WARMUP = 300_000
RUNS = 31
DROP = 5
CK_K = 1515870810  # 0x5A5A5A5A


def try_find(env, *cands):
    v = os.environ.get(env)
    if v and Path(v).is_file():
        return Path(v)
    for c in cands:
        if Path(c).is_file():
            return Path(c)
        w = shutil.which(Path(c).name)
        if w:
            return Path(w)
    return None


def find(env, what, *cands):
    p = try_find(env, *cands)
    if p is None:
        sys.exit("%s khong tim thay; dat %s=<duong dan>" % (what, env))
    return p


CLANG = find("IRIS_CLANG", "clang++", r"D:\Cpp\Clang\bin\clang++.exe")
OBJDUMP = CLANG.with_name("llvm-objdump.exe")
RUSTC = try_find("IRIS_RUSTC", "rustc",
                 r"D:\Programming Language\Rust\.cargo\bin\rustc.exe")
VYN = os.environ.get("IRIS_VYN") or shutil.which("vyn")
if not VYN:
    sys.exit("khong tim thay compiler Vyn; dat IRIS_VYN=<stage1 0.7.0>")
VYN = str(VYN)

# ---------------------------------------------------------------- sources

RUNNER_C = r"""
#ifdef _WIN32
#define _WIN32_WINNT 0x0601
#include <windows.h>
#include <stdint.h>
#include <stdio.h>
#else
typedef long int64_t;
typedef unsigned long long uint64_t;
extern int printf(const char*, ...);
struct iris_ts { long tv_sec; long tv_nsec; };
extern int clock_gettime(int, struct iris_ts*);
#endif

extern int64_t step_fn(int64_t);

static volatile int64_t g_sink;

static inline uint64_t t0(void) {
    unsigned lo, hi;
    __asm__ __volatile__("" ::: "memory");
    __asm__ __volatile__("lfence");
    __asm__ __volatile__("rdtsc" : "=a"(lo), "=d"(hi));
    return ((uint64_t)hi << 32) | lo;
}

static inline uint64_t wall_ns(void) {
#ifdef _WIN32
    static LARGE_INTEGER f;
    static int init = 0;
    LARGE_INTEGER c;
    if (!init) { QueryPerformanceFrequency(&f); init = 1; }
    QueryPerformanceCounter(&c);
    return (uint64_t)((double)c.QuadPart * 1e9 / (double)f.QuadPart);
#else
    struct iris_ts ts;
    clock_gettime(1, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
#endif
}

/* Mot lan do = mot tien trinh. Warmup truoc, roi do, roi in 4 so + tan so TSC. */
int main(void) {
#ifdef _WIN32
    SetProcessAffinityMask(GetCurrentProcess(), (DWORD_PTR)1);
#endif
    /* do tan so TSC tai cho (~30 ms) de quy doi chu ky -> ns */
    uint64_t w0 = wall_ns(), c0 = t0();
    volatile uint64_t spin = 0;
    while (wall_ns() - w0 < 30000000ull) spin++;
    uint64_t w1 = wall_ns(), c1 = t0();
    double tsc_ghz = (double)(c1 - c0) / (double)(w1 - w0);
    (void)spin;

    int64_t x = 1;
    for (int i = 0; i < @WARMUP@; ++i) x = step_fn(x);
    g_sink = x;

    uint64_t s, e, te, tn, tk;
    x = 1;

    s = t0();
    for (int i = 0; i < @N1@; i += 1024) __asm__ __volatile__("" : "+r"(x));
    e = t0(); te = e - s;

    s = t0(); x = 1;
    for (int i = 0; i < @N1@; ++i) x = step_fn(x);
    e = t0(); tn = e - s;

    s = t0(); x = 1;
    for (int k = 0; k < @NKREP@; ++k)
        for (int i = 0; i < @NK@; ++i) x = step_fn(x);
    e = t0(); tk = e - s;

    g_sink = x;
    printf("%llu %llu %llu %lld %.9f\n",
           (unsigned long long)te, (unsigned long long)tn,
           (unsigned long long)tk, (long long)x, tsc_ghz);
    return 0;
}
"""

RUST_CALLER = r"""
use std::ffi::c_longlong;
extern "C" { fn shim_add(x: c_longlong, y: c_longlong) -> c_longlong; }
#[no_mangle]
pub extern "C" fn step_fn(x: c_longlong) -> c_longlong { (unsafe { shim_add(x, 1) }) ^ 0x5A5A5A5A }
"""

VYN_CALLER_T2 = """
int64 cppadd(int64 a, int64 b);
extern "C" int64 step_fn(int64 x) { return cppadd(x, 1) ^ 1515870810; }
"""

VYN_CALLER_T4 = """
extern "C" int64 cadd(int64 a, int64 b);
extern "C" int64 step_fn(int64 x) { return cadd(x, 1) ^ 1515870810; }
"""

VYN_TARGET = """
int64 cppadd(int64 a, int64 b) { return a + b; }
extern "C" int64 cadd(int64 a, int64 b) { return a + b; }
"""


def i64(plat):
    return "long" if plat == "linux" else "long long"


def cpp_target(plat):
    return """typedef %s i64;
__attribute__((noinline)) i64 cppadd(i64 a, i64 b) { return a + b; }
extern "C" __attribute__((noinline)) i64 cadd(i64 a, i64 b) { return a + b; }
""" % i64(plat)


def cpp_caller_cpp(plat):
    return """typedef %s i64;
i64 cppadd(i64, i64);
extern "C" __attribute__((noinline)) i64 step_fn(i64 x) { return cppadd(x, 1) ^ 0x5A5A5A5A; }
""" % i64(plat)


def cpp_caller_c(plat):
    return """typedef %s i64;
extern "C" i64 cadd(i64, i64);
extern "C" __attribute__((noinline)) i64 step_fn(i64 x) { return cadd(x, 1) ^ 0x5A5A5A5A; }
""" % i64(plat)


def cpp_shim(plat):
    return """typedef %s i64;
i64 cppadd(i64, i64);
extern "C" __attribute__((noinline)) i64 shim_add(i64 a, i64 b) { return cppadd(a, b); }
""" % i64(plat)


def cpp_caller_shim(plat):
    return """typedef %s i64;
extern "C" i64 shim_add(i64, i64);
extern "C" __attribute__((noinline)) i64 step_fn(i64 x) { return shim_add(x, 1) ^ 0x5A5A5A5A; }
""" % i64(plat)


# ---------------------------------------------------------------- shell helpers

class BuildFailed(Exception):
    pass


def sh(cmd, cwd: Path):
    r = subprocess.run([str(c) for c in cmd], cwd=str(cwd), capture_output=True,
                       text=True)
    if r.returncode != 0:
        raise BuildFailed("THAT BAI: %s\n%s" % (" ".join(map(str, cmd)),
                                               (r.stderr or r.stdout)[:1200]))
    return r


def win_to_wsl_path(p: Path) -> str:
    s = str(p.resolve())
    if len(s) >= 2 and s[1] == ":":
        return "/mnt/" + s[0].lower() + s[2:].replace("\\", "/")
    return s.replace("\\", "/")


def wsl_sh(cmd: str, timeout=180):
    r = subprocess.run(["wsl", "-e", "bash", "-lc", cmd], capture_output=True,
                       text=True, timeout=timeout)
    if r.returncode != 0:
        raise BuildFailed("WSL that bai: %s\n%s" % (cmd[:300],
                                                    (r.stderr or r.stdout)[:1200]))
    return r


def have_wsl() -> bool:
    try:
        return subprocess.run(["wsl", "-e", "bash", "-lc", "true"],
                              capture_output=True, timeout=30).returncode == 0
    except Exception:
        return False


# ---------------------------------------------------------------- build

def compile_cpp(plat, src: Path, obj: Path):
    cmd = [CLANG]
    if plat == "linux":
        cmd.append("--target=x86_64-unknown-linux-gnu")
    cmd += ["-O2", "-fno-lto", "-std=c++17", "-c", src, "-o", obj]
    sh(cmd, src.parent)


def compile_c(plat, src: Path, obj: Path):
    cmd = [CLANG]
    if plat == "linux":
        cmd.append("--target=x86_64-unknown-linux-gnu")
    cmd += ["-x", "c", "-O2", "-fno-lto", "-c", src, "-o", obj]
    sh(cmd, src.parent)


def compile_vyn(plat, src: Path, obj: Path):
    cmd = [VYN]
    if plat == "linux":
        cmd += ["--platform", "linux-x64"]
    cmd += ["-o", str(obj), str(src)]
    sh(cmd, src.parent)


def link(plat, objs, exe: Path):
    if plat == "linux":
        w = win_to_wsl_path(exe.parent)
        names = " ".join(o.name for o in objs)
        wsl_sh("cd '%s' && clang++ -O2 -fno-lto -o '%s' %s"
               % (w, exe.name, names))
    else:
        sh([CLANG, "-O2", "-fno-lto", "-o", str(exe)] + [str(o) for o in objs],
           exe.parent)


SPECS_LINUX = {
    "T0": ("cpp->cpp", "tgt", "cpp"),
    "T2": ("Vyn->C++", "tgt", "vyn_t2"),
    "T3": ("C++->Vyn", "vyn_tgt", "cpp"),
    "T4": ("Vyn->C (extern C)", "tgt", "vyn_t4"),
    "T3c": ("C++->Vyn (extern C)", "vyn_tgt", "cpp_c"),
    "T5c": ("C++->shim->C++ (proxy)", "tgt_shim", "cpp_shim"),
}

SPECS_WIN = {
    "T0": ("cpp->cpp", "tgt", "cpp"),
    "T4": ("Vyn->C (extern C)", "tgt", "vyn_t4"),
    "T3c": ("C++->Vyn (extern C)", "vyn_tgt", "cpp_c"),
    "T5": ("Rust->shim->C++", "tgt_shim", "rust"),
    "T2": ("Vyn->C++ (bi chan A1/A2)", "tgt", "vyn_t2"),
    "T3": ("C++->Vyn (bi chan A1/A2)", "vyn_tgt", "cpp"),
}


def build_one(work: Path, plat: str, code: str, kind: str, caller: str) -> dict:
    d = work / plat
    d.mkdir(parents=True, exist_ok=True)
    objs = []
    caller_obj = None
    target_obj = None
    shim_obj = None

    if kind == "tgt":
        t = d / ("%s_tgt.cpp" % code)
        t.write_text(cpp_target(plat), encoding="utf-8")
        to = d / ("%s_tgt.o" % code)
        compile_cpp(plat, t, to)
        objs.append(to)
        target_obj = to
    elif kind == "vyn_tgt":
        t = d / ("%s_vyn_tgt.vyn" % code)
        t.write_text(VYN_TARGET, encoding="utf-8")
        to = d / ("%s_vyn_tgt.o" % code)
        compile_vyn(plat, t, to)
        objs.append(to)
        target_obj = to
    elif kind == "tgt_shim":
        t = d / ("%s_tgt.cpp" % code)
        t.write_text(cpp_target(plat), encoding="utf-8")
        to = d / ("%s_tgt.o" % code)
        compile_cpp(plat, t, to)
        target_obj = to
        s = d / ("%s_shim.cpp" % code)
        s.write_text(cpp_shim(plat), encoding="utf-8")
        so = d / ("%s_shim.o" % code)
        compile_cpp(plat, s, so)
        shim_obj = so
        objs.extend([so, to])
    else:
        raise ValueError(kind)

    if caller in ("cpp", "cpp_c", "cpp_shim"):
        body = {"cpp": cpp_caller_cpp, "cpp_c": cpp_caller_c,
                "cpp_shim": cpp_caller_shim}[caller](plat)
        c = d / ("%s_caller.cpp" % code)
        c.write_text(body, encoding="utf-8")
        co = d / ("%s_caller.o" % code)
        compile_cpp(plat, c, co)
        caller_obj = co
        objs.append(co)
    elif caller in ("vyn_t2", "vyn_t4"):
        body = VYN_CALLER_T2 if caller == "vyn_t2" else VYN_CALLER_T4
        c = d / ("%s_caller.vyn" % code)
        c.write_text(body, encoding="utf-8")
        co = d / ("%s_caller.o" % code)
        compile_vyn(plat, c, co)
        caller_obj = co
        objs.append(co)
    elif caller == "rust":
        if RUSTC is None:
            raise BuildFailed("khong co rustc (bo qua T5)")
        r = d / ("%s_caller.rs" % code)
        r.write_text(RUST_CALLER, encoding="utf-8")
        co = d / ("%s_caller.lib" % code)
        sh([RUSTC, "--crate-type", "staticlib", "-C", "opt-level=2",
            "-C", "panic=abort", "-C", "lto=no", "-o", str(co), str(r)], d)
        caller_obj = co
        objs.append(co)
    else:
        raise ValueError(caller)

    runner = d / ("%s_runner.c" % code)
    runner.write_text(RUNNER_C.replace("@WARMUP@", str(WARMUP))
                      .replace("@N1@", str(N1)).replace("@NKREP@", str(NKREP))
                      .replace("@NK@", str(NK)), encoding="utf-8")
    ro = d / ("%s_runner.o" % code)
    compile_c(plat, runner, ro)
    objs.append(ro)

    exe = d / (code + (".exe" if plat == "win" else ""))
    link(plat, objs, exe)
    if not exe.exists():
        raise BuildFailed("khong thay exe %s" % exe)
    return {"exe": exe, "caller_obj": caller_obj, "target_obj": target_obj,
            "shim_obj": shim_obj, "caller": caller}


# ---------------------------------------------------------------- run

def parse_sample(line: str) -> dict:
    v = line.split()
    if len(v) != 5:
        raise ValueError("dong do khong hop le: %r" % line)
    te, tn, tk, ck = (int(x) for x in v[:4])
    ghz = float(v[4])
    return {"te": te, "tn": tn, "tk": tk, "checksum": ck, "tsc_ghz": ghz}


def run_win(exes: dict, runs: int, drop: int) -> dict:
    codes = list(exes.keys())
    samples = {c: [] for c in codes}
    for rep in range(runs + drop):
        seq = codes if rep % 2 == 0 else list(reversed(codes))
        for code in seq:
            exe = exes[code]["exe"]
            r = subprocess.run([str(exe)], cwd=str(exe.parent),
                               capture_output=True, text=True, timeout=60)
            if r.returncode != 0:
                raise RuntimeError("%s that bai: %s" % (code, r.stderr[:400]))
            line = [l for l in r.stdout.splitlines() if l.strip()][-1]
            s = parse_sample(line)
            s["rep"] = rep
            samples[code].append(s)
    return samples


def run_linux(work: Path, exes: dict, runs: int, drop: int) -> dict:
    codes = list(exes.keys())
    d = work / "linux"
    lines = ["set -e",
             "cd '%s'" % win_to_wsl_path(d),
             'if taskset -c 0 true 2>/dev/null; then PIN="taskset -c 0"; else PIN=""; fi']
    for rep in range(runs + drop):
        seq = codes if rep % 2 == 0 else list(reversed(codes))
        for code in seq:
            lines.append("echo 'R %d %s'" % (rep, code))
            lines.append('$PIN ./%s' % exes[code]["exe"].name)
    script = d / "run_all.sh"
    script.write_bytes(("\n".join(lines) + "\n").encode("ascii"))
    r = wsl_sh("bash '%s'" % win_to_wsl_path(script), timeout=600)
    samples = {c: [] for c in codes}
    cur = None
    for line in r.stdout.splitlines():
        line = line.strip()
        if line.startswith("R "):
            parts = line.split()
            cur = (int(parts[1]), parts[2])
        elif line and cur is not None:
            s = parse_sample(line)
            s["rep"] = cur[0]
            samples[cur[1]].append(s)
            cur = None
    for c in codes:
        if len(samples[c]) != runs + drop:
            raise RuntimeError("Linux: %s chi co %d mau (can %d)"
                               % (c, len(samples[c]), runs + drop))
    return samples


# ---------------------------------------------------------------- stats

def expected_checksum() -> int:
    x = 1
    for _ in range(NK * NKREP):
        x = ((x + 1) ^ 0x5A5A5A5A) & 0xFFFFFFFFFFFFFFFF
    return x


def med_mad(vals):
    m = statistics.median(vals)
    return m, statistics.median([abs(v - m) for v in vals])


def ci95_median(vals, n=4000, seed=20261224):
    rnd = random.Random(seed)
    meds = sorted(statistics.median(rnd.choices(vals, k=len(vals)))
                  for _ in range(n))
    return [meds[int(0.025 * n)], meds[min(n - 1, int(0.975 * n))]]


def stat_block(cyc, calls, ghz):
    vals = [c / calls for c in cyc]
    med, mad = med_mad(vals)
    return {
        "min_cycles": min(vals),
        "median_cycles": med,
        "mad_cycles": mad,
        "ci95_cycles": ci95_median(vals),
        "min_ns": min(vals) / ghz,
        "median_ns": med / ghz,
        "mad_ns": mad / ghz,
    }


def dump_symbol(path: Path, sym: str) -> str:
    r = subprocess.run([str(OBJDUMP), "-d", "--no-show-raw-insn",
                        "--disassemble-symbols=" + sym, str(path)],
                       capture_output=True, text=True)
    return r.stdout


def disasm_info(text: str) -> dict:
    calls = [l.strip() for l in text.splitlines() if "\tcall" in l or " call" in l]
    memcpy = any("memcpy" in l for l in text.splitlines())
    return {"call_count": len(calls), "calls": calls, "has_memcpy": memcpy}


# ---------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--platform", choices=["win", "linux", "both"], default="both")
    ap.add_argument("--runs", type=int, default=RUNS,
                    help="so mau hop le moi treatment (mac dinh 31); cong them %d lan bo" % DROP)
    ap.add_argument("--keep", help="giu thu muc lam viec")
    ap.add_argument("--out", help="ghi JSON tong hop")
    ap.add_argument("--jsonl", help="ghi JSONL tung lan do")
    args = ap.parse_args()

    plats = ["win", "linux"] if args.platform == "both" else [args.platform]
    if "linux" in plats and not have_wsl():
        sys.exit("khong co WSL/Linux de link + chay treatment Linux")

    work = Path(args.keep) if args.keep else Path(tempfile.mkdtemp(prefix="iris-m1-"))
    work.mkdir(parents=True, exist_ok=True)
    print("vyn     =", VYN)
    print("clang   =", CLANG, "(%s)"
          % sh([CLANG, "--version"], work).stdout.splitlines()[0])
    print("rustc   =", RUSTC)
    print("dir     =", work)

    exp_ck = expected_checksum()
    print("checksum ky vong =", exp_ck)
    print()

    jsonl_records = []
    summary = {
        "protocol": "ABI-CALL-COST v1 (M1)",
        "vyn": str(VYN),
        "vyn_version": sh([VYN, "--version"], work).stdout.strip(),
        "clang": sh([CLANG, "--version"], work).stdout.splitlines()[0],
        "clang_compile_target": "x86_64-pc-windows-msvc (Windows) / "
                                "x86_64-unknown-linux-gnu (--target, Linux)",
        "wsl_link_driver": None,
        "rustc": (sh([RUSTC, "--version"], work).stdout.strip()
                  if RUSTC else None),
        "host": platform.node(),
        "cpu_win": platform.processor(),
        "os_win": platform.platform(),
        "windows_build": platform.version(),
        "loop": {"N1": N1, "NK": NK, "NKREP": NKREP, "warmup": WARMUP,
                 "runs_valid": args.runs, "drop_first": DROP},
        "flags": {"cpp": "-O2 -fno-lto", "lto": False, "pgo": False,
                  "march_native": False,
                  "vyn": "0.7.0 khong co co -O; LLVMTargetMachine codegen level 2 "
                         "(Default), khong co IR optimizer passes "
                         "(selfhost/codegen/codegen.vyn:614); khong co thuoc tinh "
                         "noinline — hàm đích nằm ở TU khác, không LTO"},
        "expected_checksum": exp_ck,
        "platforms": {},
        "notes": [
            "N1 = (tn - te)/N1; Nk = tk/(NK*NKREP) — cung cong thuc voi theory/call_cost.py (M0).",
            "Vong rong dung i += 1024 (chi ~98 vong) nhu M0; chi phi vong <0.01 chu ky/loi goi.",
            "T2/T3 tren Windows bi chan boi mangling Win64 (A1/A2) — ghi trong blocked.",
            "T5 tren Linux khong do duoc (WSL khong co rustc); T5c chi la proxy C++->shim->C++.",
            "Link Linux: clang++ 21.1.8 trong WSL (chi la trinh lien ket; moi object C/C++ do clang 21.1.6 sinh).",
        ],
        "treatments": {},
    }
    if "linux" in plats:
        r = wsl_sh("clang++ --version | head -1; g++ --version | head -1; "
                   "ldd --version | head -1", timeout=60)
        summary["wsl_link_driver"] = r.stdout.strip().splitlines()
    if RUSTC:
        summary["rustc"] = sh([RUSTC, "--version"], work).stdout.strip()

    for plat in plats:
        print("=== %s ===" % plat.upper())
        specs = SPECS_LINUX if plat == "linux" else SPECS_WIN
        exes = {}
        blocked = {}
        for code, (path, kind, caller) in specs.items():
            try:
                exes[code] = build_one(work, plat, code, kind, caller)
                print("  build %-3s OK  (%s)" % (code, path))
            except BuildFailed as e:
                if plat == "win" and code in ("T2", "T3"):
                    blocked[code] = str(e)[:600]
                    print("  build %-3s BLOCKED (A1/A2)" % code)
                elif plat == "win" and code == "T5":
                    blocked[code] = str(e)[:600]
                    print("  build %-3s SKIP (%s)" % (code, str(e)[:80]))
                else:
                    raise

        samples = (run_linux(work, exes, args.runs, DROP) if plat == "linux"
                   else run_win(exes, args.runs, DROP))

        results = {}
        for code in exes:
            ss = samples[code]
            invalid = [s for s in ss if s["checksum"] != exp_ck]
            valid = [s for s in ss if s["checksum"] == exp_ck][DROP:]
            ghz = statistics.median(s["tsc_ghz"] for s in valid)
            cyc1 = [s["tn"] - s["te"] for s in valid]
            cyck = [s["tk"] for s in valid]
            st1 = stat_block(cyc1, N1, ghz)
            stk = stat_block(cyck, NK * NKREP, ghz)
            info = exes[code]
            dis = dump_symbol(info["caller_obj"], "step_fn")
            dinfo = disasm_info(dis)
            sym = "cppadd" if info.get("caller") in ("cpp", "vyn_t2", "rust") else "cadd"
            tdis = dump_symbol(info["target_obj"], sym)
            if ("<%s>" % sym) not in tdis:
                alts = (["_Z6cppaddll"] if plat == "linux"
                        else ["?cppadd@@YA_J_J0@Z", "?cppadd@@Y_J_J_J@Z"])
                for alt in alts:
                    td = dump_symbol(info["target_obj"], alt)
                    if ("<%s>" % alt) in td:
                        tdis, sym = td, alt
                        break
            sdis = dump_symbol(info["shim_obj"], "shim_add") if info.get("shim_obj") else ""
            if sdis and "<shim_add>" not in sdis:
                sdis = dump_symbol(info["shim_obj"], "_shim_add")
            paired = None
            if code != "T0" and "T0" in samples:
                t0v = {s["rep"]: s for s in samples["T0"]
                       if s["checksum"] == exp_ck and s["rep"] >= DROP}
                ratios = sorted((s["tk"] / t0v[s["rep"]]["tk"])
                                for s in valid if s["rep"] in t0v)
                if ratios:
                    pm, pd = med_mad(ratios)
                    paired = {"n": len(ratios), "min": ratios[0],
                              "median": pm, "mad": pd,
                              "ci95": ci95_median(ratios)}
            results[code] = {
                "treatment": code, "path": specs[code][0],
                "n1": st1, "nk": stk, "tsc_ghz": ghz,
                "samples_valid": len(valid),
                "samples_invalid_checksum": len(invalid),
                "checksums": sorted({s["checksum"] for s in ss}),
                "paired_chain_ratio": paired,
                "step_calls": dinfo["call_count"],
                "step_has_memcpy": dinfo["has_memcpy"],
                "step_disasm": dis,
                "target_symbol": sym, "target_disasm": tdis,
                "shim_disasm": sdis,
            }
            # JSONL: mot dong moi lan do, moi mode
            cpu_name = summary["cpu_win"]
            for s in valid:
                for mode, calls, cyc in (("N1", N1, s["tn"] - s["te"]),
                                         ("Nk", NK * NKREP, s["tk"])):
                    jsonl_records.append({
                        "treatment": code, "mode": mode, "calls": calls,
                        "cycles": cyc, "ns": cyc / s["tsc_ghz"],
                        "cycles_per_call": cyc / calls,
                        "ns_per_call": (cyc / calls) / s["tsc_ghz"],
                        "checksum": s["checksum"], "cpu": cpu_name,
                        "host_id": platform.node(), "toolchain": summary["clang"],
                        "flags": "-O2 -fno-lto (Vyn: codegen level 2, no IR opt)",
                        "commit": "vyn 0.7.0 stage1",
                        "platform": plat, "rep": s["rep"],
                    })

        t0 = results.get("T0")
        if t0:
            for code, r in results.items():
                r["n1_minus_t0_min"] = r["n1"]["min_cycles"] - t0["n1"]["min_cycles"]
                r["n1_minus_t0_median"] = (r["n1"]["median_cycles"]
                                           - t0["n1"]["median_cycles"])
                r["chain_ratio_min"] = r["nk"]["min_cycles"] / t0["nk"]["min_cycles"]
                r["chain_ratio_median"] = (r["nk"]["median_cycles"]
                                           / t0["nk"]["median_cycles"])

        summary["platforms"][plat] = {"blocked": blocked, "results": results}
        summary["treatments"][plat] = {c: {
            "path": r["path"],
            "n1_min": r["n1"]["min_cycles"], "n1_median": r["n1"]["median_cycles"],
            "n1_mad": r["n1"]["mad_cycles"], "n1_ci95": r["n1"]["ci95_cycles"],
            "nk_min": r["nk"]["min_cycles"], "nk_median": r["nk"]["median_cycles"],
            "nk_mad": r["nk"]["mad_cycles"], "nk_ci95": r["nk"]["ci95_cycles"],
            "n1_ns_median": r["n1"]["median_ns"], "nk_ns_median": r["nk"]["median_ns"],
            "n1_minus_t0_min": r.get("n1_minus_t0_min"),
            "chain_ratio_min": r.get("chain_ratio_min"),
            "chain_ratio_median": r.get("chain_ratio_median"),
            "paired_chain_ratio": r.get("paired_chain_ratio"),
            "step_calls": r["step_calls"], "step_has_memcpy": r["step_has_memcpy"],
            "checksums": r["checksums"],
            "samples_invalid_checksum": r["samples_invalid_checksum"],
        } for c, r in results.items()}

        t0n1 = t0["n1"]["min_cycles"] if t0 else 0
        t0nk = t0["nk"]["min_cycles"] if t0 else 1
        print()
        print("  %-3s %-28s %9s %9s %9s %8s %7s %5s"
              % ("ma", "duong", "N1 min", "Nk min", "N1-T0", "chain", "medN1", "call"))
        for code in exes:
            r = results[code]
            print("  %-3s %-28s %9.3f %9.3f %+9.3f %8.3f %7.3f %5d"
                  % (code, r["path"], r["n1"]["min_cycles"],
                     r["nk"]["min_cycles"],
                     r["n1"]["min_cycles"] - t0n1,
                     r["nk"]["min_cycles"] / t0nk,
                     r["n1"]["median_cycles"], r["step_calls"]))
        if blocked:
            print("  blocked:", ", ".join(sorted(blocked)))
        print()

    if args.out:
        out = Path(args.out)
        out.write_text(json.dumps(summary, indent=1, ensure_ascii=False),
                       encoding="utf-8")
        print("JSON ->", out)
    if args.jsonl or args.out:
        jl = Path(args.jsonl) if args.jsonl else Path(args.out).with_suffix(".jsonl")
        jl.write_text("\n".join(json.dumps(r, ensure_ascii=False)
                                for r in jsonl_records) + "\n", encoding="utf-8")
        print("JSONL ->", jl)
    if not args.keep:
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
