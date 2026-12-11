#!/usr/bin/env python3
"""Protocol v0: do chi phi goi qua bien (docs/ABI-CALL-COST.md muc 1-3).

Chua co nhanh Vyn (G2/G4/G6 con mo, xem muc 5), nen v0 dung phan **nen** va phan
**doi thu**:
  T0  C++ -> C++      goi truc tiep, noinline, cung TU
  T1  C++ -> C++      goi ao qua vtable (nen cho L2)
  T5  Rust -> C++     qua shim extern "C" (TU rieng, khong the inline)
  T6  Zig  -> C++     qua shim extern "C" (TU rieng)
  T7  Rust -> C       extern "C" truc tiep
  T8  Zig  -> C       extern "C" truc tiep

Moi treatment la mot chuong trinh rieng. Runner C dem chu ky bang rdtsc co lfence
hai dau: thoi gian vong co goi tru thoi gian vong rong cung so vong.

Dung:
  python theory/call_cost.py [--runs 31] [--out results_v0.json]
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

N1 = 100_000
NK = 1024
NKREP = 64
WARMUP = 3
RUNS = 31


def find(env, what, *cands):
    v = os.environ.get(env)
    if v and Path(v).is_file():
        return Path(v)
    for c in cands:
        if Path(c).is_file():
            return Path(c)
        w = shutil.which(Path(c).name)
        if w:
            return Path(w)
    sys.exit("%s khong tim thay; dat %s=<duong dan>" % (what, env))


CLANG = find("IRIS_CLANG", "clang++", r"D:\Cpp\Clang\bin\clang++.exe")
OBJDUMP = CLANG.with_name("llvm-objdump.exe")
RUSTC = find("IRIS_RUSTC", "rustc", r"D:\Programming Language\Rust\.cargo\bin\rustc.exe")
ZIG = find("IRIS_ZIG", "zig", r"D:\Programming Language\Zig\zig-windows-x86_64-0.13.0\zig.exe")

TARGET_CPP = r"""
#include <cstdint>
struct Pair { int64_t a, b; };
struct Shape { virtual int64_t area(int64_t k) = 0; virtual ~Shape() {} };

extern "C" __attribute__((noinline)) int64_t add(int64_t a, int64_t b) { return a + b; }
extern "C" __attribute__((noinline)) Pair    add_pair(Pair a, Pair b) {
    return Pair{a.a + b.a, a.b + b.b};
}
extern "C" __attribute__((noinline)) int64_t vcall(Shape* s, int64_t k) { return s->area(k); }
"""

# Shim la MOT don vi bien dich rieng, co noinline: khong the bi inline vao call site.
SHIM_CPP = r"""
#include <cstdint>
struct Pair { int64_t a, b; };
extern "C" int64_t add(int64_t a, int64_t b);
extern "C" Pair    add_pair(Pair a, Pair b);

extern "C" __attribute__((noinline)) int64_t shim_add(int64_t a, int64_t b) { return add(a, b); }
extern "C" __attribute__((noinline)) Pair shim_add_pair(Pair a, Pair b) { return add_pair(a, b); }
"""

# Ben goi: step_fn(x) = <treatment>(x, 1). Moi thu con lai giong nhau tuyet doi.
CALLER_CPP = r"""
#include <cstdint>
extern "C" int64_t add(int64_t, int64_t);
extern "C" __attribute__((noinline)) int64_t step_fn(int64_t x) { return add(x, 1) ^ 0x5A5A5A5A; }
"""

CALLER_CPP_SHIM = r"""
#include <cstdint>
extern "C" int64_t shim_add(int64_t, int64_t);
extern "C" __attribute__((noinline)) int64_t step_fn(int64_t x) { return shim_add(x, 1) ^ 0x5A5A5A5A; }
"""

CALLER_CPP_VCALL = r"""
#include <cstdint>
struct Shape { virtual int64_t area(int64_t k) = 0; virtual ~Shape() {} };
struct Sq final : Shape { int64_t s; explicit Sq(int64_t v) : s(v) {} int64_t area(int64_t k) override { return s * k; } };

extern "C" __attribute__((noinline)) int64_t vcall(Shape*, int64_t);

extern "C" __attribute__((noinline)) int64_t step_fn(int64_t x) {
    static Sq q(7);
    return vcall(&q, x + 1) ^ 0x5A5A5A5A;
}
"""

RUST_CALLER = r"""
use std::ffi::c_longlong;
extern "C" { fn PICK(x: c_longlong, y: c_longlong) -> c_longlong; }
#[no_mangle]
pub extern "C" fn step_fn(x: c_longlong) -> c_longlong { (unsafe { PICK(x, 1) }) ^ 0x5A5A5A5A }
"""

ZIG_CALLER = r"""
extern "c" fn PICK(x: i64, y: i64) i64;
export fn step_fn(x: i64) i64 { return PICK(x, 1) ^ 0x5A5A5A5A; }
"""

RUNNER_C = r"""
#include <stdint.h>
#include <stdio.h>

#ifdef __cplusplus
extern "C"
#endif
int64_t step_fn(int64_t);

static volatile int64_t g_sink;

static inline uint64_t t0(void) {
    uint32_t lo, hi;
    __asm__ __volatile__("" ::: "memory");
    __asm__ __volatile__("lfence");
    __asm__ __volatile__("rdtsc" : "=a"(lo), "=d"(hi));
    return ((uint64_t)hi << 32) | lo;
}

/* Mot lan do = mot tien trinh. Warmup truoc, roi do, roi in 3 con so tho. */
int main(void) {
    int64_t x = 1;
    for (int i = 0; i < 200000; ++i) x = step_fn(x);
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
    printf("%llu %llu %llu %lld\n", (unsigned long long)te, (unsigned long long)tn,
           (unsigned long long)tk, (long long)x);
    return 0;
}
"""

def render(tpl: str, **kw) -> str:
    for k, v in kw.items():
        tpl = tpl.replace("@%s@" % k, str(v))
    return tpl


def sh(cmd, cwd: Path, env=None):
    r = subprocess.run([str(c) for c in cmd], cwd=str(cwd), capture_output=True,
                       text=True, env=env)
    if r.returncode != 0:
        sys.exit("THAT BAI: %s\n--- stdout\n%s\n--- stderr\n%s"
                 % (" ".join(map(str, cmd)), r.stdout, r.stderr))
    return r


def dump_symbol(exe: Path, sym: str) -> str:
    """Disassembly cua mot symbol, theo muc 3.6 (tep kem)."""
    r = subprocess.run([str(OBJDUMP), "-d", "--no-show-raw-insn", "--disassemble-symbols=" + sym,
                        str(exe)], capture_output=True, text=True)
    return r.stdout


def med_mad(xs):
    m = statistics.median(xs)
    return m, statistics.median([abs(x - m) for x in xs])


# ---------------------------------------------------------------- treatments

TREATMENTS = [
    # ma,  ten,            ngon ngu ben goi, ngon ngu dich, qua shim
    ("T0", "cpp->cpp",       "cpp",  False),
    ("T1", "cpp->cpp vcall", "vcpp", False),
    ("T5", "rust->shim->cpp", "rust", True),
    ("T6", "zig->shim->cpp",  "zig",  True),
    ("T7", "rust->c",        "rust", False),
    ("T8", "zig->c",         "zig",  False),
]


def build_treatment(work: Path, tag: str, lang: str, shim: bool) -> Path:
    t = work / ("tgt_%s.cpp" % tag)
    t.write_text(TARGET_CPP, encoding="utf-8")
    t_o = work / ("tgt_%s.obj" % tag)
    sh([CLANG, "-O2", "-fno-lto", "-c", t, "-o", t_o], work)

    tgt_obj = [t_o]
    if shim:
        s = work / ("shim_%s.cpp" % tag)
        s.write_text(SHIM_CPP, encoding="utf-8")
        s_o = work / ("shim_%s.obj" % tag)
        sh([CLANG, "-O2", "-fno-lto", "-c", s, "-o", s_o], work)
        tgt_obj = [s_o, t_o]

    if lang in ("cpp", "vcpp"):
        body = CALLER_CPP_VCALL if lang == "vcpp" else (CALLER_CPP_SHIM if shim else CALLER_CPP)
        c = work / ("caller_%s.cpp" % tag)
        c.write_text(body, encoding="utf-8")
        c_o = work / ("caller_%s.obj" % tag)
        sh([CLANG, "-O2", "-fno-lto", "-std=c++20", "-c", c, "-o", c_o], work)
    elif lang == "rust":
        pick = "shim_add" if shim else "add"
        src = work / ("caller_%s.rs" % tag)
        src.write_text(RUST_CALLER.replace("PICK", pick), encoding="utf-8")
        c_o = work / ("caller_%s.lib" % tag)
        exe = work / (tag + ".exe")
        sh([RUSTC, "--crate-type", "staticlib", "-C", "opt-level=2",
            "-C", "panic=abort", "-C", "lto=no", "-o", c_o, src], work)
        runner = work / ("runner_%s.c" % tag)
        runner.write_text(render(RUNNER_C, RUNS=RUNS, N1=N1, NK=NK, NKREP=NKREP,
                                 WARMUP=WARMUP), encoding="utf-8")
        sh([CLANG, "-O2", "-fno-lto", "-o", exe, runner, c_o] + tgt_obj, work)
        return exe
    elif lang == "zig":
        pick = "shim_add" if shim else "add"
        src = work / ("caller_%s.zig" % tag)
        src.write_text(ZIG_CALLER.replace("PICK", pick), encoding="utf-8")
        c_o = work / ("caller_%s.lib" % tag)
        sh([ZIG, "build-lib", "-OReleaseFast", "-lc", "-static", str(src),
            "-femit-bin=" + str(c_o)], work)
        runner = work / ("runner_%s.c" % tag)
        runner.write_text(render(RUNNER_C, RUNS=RUNS, N1=N1, NK=NK, NKREP=NKREP,
                                 WARMUP=WARMUP), encoding="utf-8")
        exe = work / (tag + ".exe")
        sh([ZIG, "build-exe", "-OReleaseFast", str(runner), str(c_o)] + [str(x) for x in tgt_obj] + [
            "-lc", "-femit-bin=" + str(exe)], work)
        return exe
    else:
        raise SystemExit("lang la: " + lang)

    runner = work / ("runner_%s.c" % tag)
    runner.write_text(render(RUNNER_C, RUNS=RUNS, N1=N1, NK=NK, NKREP=NKREP,
                                 WARMUP=WARMUP), encoding="utf-8")
    runner_o = work / ("runner_%s.obj" % tag)
    sh([CLANG, "-x", "c", "-O2", "-c", runner, "-o", runner_o], work)
    exe = work / (tag + ".exe")
    sh([CLANG, "-O2", "-fno-lto", "-o", exe, runner_o, c_o] + (tgt_obj if isinstance(tgt_obj, list) else [tgt_obj]), work)
    return exe


def run_once(exe: Path, work: Path) -> dict:
    out = sh([exe], work).stdout.split()
    te, tn, tk, ck = (int(v) for v in out)
    return {"empty": te, "n1_cycles": tn - te, "nk_cycles": tk, "checksum": ck}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=15, help="so tien trinh moi treatment")
    ap.add_argument("--keep", help="giu thu muc lam viec")
    ap.add_argument("--out", help="ghi JSON tong hop")
    args = ap.parse_args()

    work = Path(args.keep) if args.keep else Path(tempfile.mkdtemp(prefix="vyn-cost-"))
    work.mkdir(parents=True, exist_ok=True)
    print("clang =", CLANG)
    print("rustc =", RUSTC)
    print("zig   =", ZIG)
    print("dir   =", work)

    exes = {}
    for code, name, lang, shim in TREATMENTS:
        exes[code] = build_treatment(work, code.lower(), lang, shim)

    samples = {code: [] for code, *_ in TREATMENTS}
    order = [code for code, *_ in TREATMENTS]
    # xen ke A/B/B/A de khu troi nhiet (muc 3.2): moi lan la mot tien trinh moi
    for rep in range(args.runs):
        seq = order if rep % 2 == 0 else list(reversed(order))
        for code in seq:
            samples[code].append(run_once(exes[code], work))

    records = []
    for code, name, lang, shim in TREATMENTS:
        ss = samples[code]
        n1 = [s["n1_cycles"] / N1 for s in ss]
        nk = [s["nk_cycles"] / (NK * NKREP) for s in ss]
        m1, d1 = min(n1), med_mad(n1)[1]
        mk, dk = min(nk), med_mad(nk)[1]
        cks = sorted({s["checksum"] for s in ss})
        dis = dump_symbol(exes[code], "step_fn")
        records.append({
            "treatment": code, "path": name, "shim": shim, "caller_lang": lang,
            "n1_median": m1, "n1_mad": d1, "nk_median": mk, "nk_mad": dk,
            "checksums": cks,
            "samples_n1": n1, "samples_nk": nk, "step_disasm": dis,
        })
        print("  %-3s %-18s n1=%.3f±%.3f  nk=%.3f±%.3f  cyc/call  checksum=%s"
              % (code, name, m1, d1, mk, dk, ",".join(map(str, cks))))

    t0n1 = next(r for r in records if r["treatment"] == "T0")["n1_median"]
    t0nk = next(r for r in records if r["treatment"] == "T0")["nk_median"]
    print()
    print("  %-3s %-18s %9s %9s %9s %8s" % ("ma", "duong", "N1", "Nk", "N1-T0", "chain"))
    for r in records:
        print("  %-3s %-18s %9.3f %9.3f %+9.3f %8.3f"
              % (r["treatment"], r["path"], r["n1_median"], r["nk_median"],
                 r["n1_median"] - t0n1, r["nk_median"] / t0nk))

    summary = {
        "host": platform.node(), "cpu": platform.processor(), "os": platform.platform(),
        "clang": sh([CLANG, "--version"], work).stdout.splitlines()[0],
        "rustc": sh([RUSTC, "--version"], work).stdout.strip(),
        "zig": sh([ZIG, "version"], work).stdout.strip(),
        "n1_iters": N1, "nk_chain": NK, "nk_repeat": NKREP, "runs": args.runs,
        "note": "cycles/call = (vong co goi - vong rong) / so loi goi; trung vi tren cac tien trinh",
        "records": [{k: v for k, v in r.items() if not k.startswith("samples")}
                    for r in records],
        "samples": {c: samples[c] for c in samples},
    }
    if args.out:
        Path(args.out).write_text(json.dumps(summary, indent=1), encoding="utf-8")
        print("\nJSON ->", args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

