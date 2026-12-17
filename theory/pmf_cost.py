#!/usr/bin/env python3
"""Chi phi goi qua bien khi con tro thanh vien (PMF) duoc DANH GIA vs bi TU CHOI.

Cau hoi cua chu duong: "tu choi PMF lam tang chi phi FFI rat nhieu". Do truoc khi
ghi no thanh ly do cua mot quyet dinh — neu khong do thi do la cam giac.

Bon cach de C++ goi cung mot method cua cung mot object, khac nhau DUNG o duong
goi qua bien:

  A0 `direct`    caller -> ham trong TU dich -> `o->m(k)` (method inline duoc)
  A1 `pmf_wrap`  caller -> ham trong TU dich, nhan THEM PMF -> `(o->*p)(k)`
  A2 `pmf_bare`  caller TU doc PMF tu mot bien toan cuc KHONG const (clang khong
                 hang so hoa duoc) roi tu goi `(o->*p)(k)` — mo hinh dung cua
                 "Vyn ho tro PMF": FFI stub nhan {obj, pmf} va goi thang
  A3 `pmf_multi` nhu A2 nhung PMF cua lop DA KE THUA, method nam o lop co so thu
                 hai => phai di qua adjustor thunk (this lech)
  A4 `shim`      caller -> mot thunk `extern "C"` RIENG CHO METHOD NAY trong TU
                 khac -> `o->m(k)`. Day la thu Vyn PHAI sinh neu TU CHOI PMF:
                 moi method mot trampoline, khong truyen duoc ham nhu du lieu

So quyet dinh:  A4 - A2  (tu choi PMF dat/thua bao nhieu chu ky moi loi goi)
                A4 - A1  (neu con phai qua wrapper thi sao)
                A2 - A0  (ban than PMF dat bao nhieu so voi goi truc tiep)

Giao thuc y nhu theory/call_cost.py: moi treatment la mot TIEN TRINH rieng, dem
chu ky bang rdtsc co lfence hai dau, tru vong rong, xen ke A/B de khu troi nhiet,
lay MIN tren cac lan (min la uoc luong on dinh nhat cho chu ky).

Chay:  python theory/pmf_cost.py [--runs 15] [--out results_pmf.json]
Ket qua cuoi: "pmf_cost: N/N dat" (verify.py doc dong nay).
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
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
RUNS = 15

IS_WIN = platform.system() == "Windows"


def find_clang() -> str:
    for env in ("IRIS_CLANG",):
        v = os.environ.get(env)
        if v and Path(v).is_file():
            return str(v)
    for cand in (r"D:\Cpp\Clang\bin\clang++.exe", "clang++", "clang"):
        if Path(cand).is_file():
            return cand
        w = shutil.which(cand)
        if w:
            return w
    sys.exit("khong tim thay clang++; dat IRIS_CLANG=<duong dan>")


CLANG = find_clang()

# ---------------------------------------------------------------- ma nguon C++

# Lop dung chung cho moi treatment. `m` dinh nghia inline trong struct de TU dich
# co the inline no vao `call_member` — nho vay A0 do dung "goi qua bien" chu
# khong do them mot loi goi noi bo.
CLASSES = r"""
struct Plain {
    long long s;
    explicit Plain(long long v) : s(v) {}
    long long m(long long k) { return s * k + 1; }
};
struct B1 { long long pad1 = 1; };
struct B2 {
    long long s = 7;
    long long m(long long k) { return s * k + 1; }
};
struct Multi : B1, B2 {};

// Tao object khong dung ctor (Multi khong co ctor nhan so), de `g_obj` la bien
// toan cuc co the sua duoc tu ngoai — clang khong duoc phep hang so hoa no.
inline Plain g_make() { Plain p(7); return p; }
inline Multi g_make_m() { Multi m; return m; }
"""

TARGET = CLASSES + r"""
// A0: goi truc tiep, method inline duoc vao day.
extern "C" __attribute__((noinline)) long long call_member(Plain *o, long long k) {
    return o->m(k);
}
// A1: nhan them PMF => mot loi goi gian tiep, khong inline duoc.
// `noinline` + phep toan SAU loi goi: neu viet `return (o->*p)(k)` thuan thi clang
// doi thanh `jmpq *rax` (tail call) va A1 chi con MOT tang goi thay vi hai — do
// duoc 2.27 chu ky/goi, tung nhanh hon ca A2. Phep `+ 0` la vo nghia ve ngu nghia
// nhung duoc compiler phat ra thanh `addq $0, %rax` sau loi goi, nen no KHONG
// tail-call duoc nua.
extern "C" __attribute__((noinline))
long long call_pmf_wrap(Plain *o, long long (Plain::*p)(long long), long long k) {
    long long r = (o->*p)(k);
    __asm__ __volatile__("" : "+r"(r));
    return r;
}
"""


def caller_bare(multi: bool) -> str:
    typ = "Multi" if multi else "Plain"
    # `&Multi::B2::m` — method nam o lop co so thu hai, nen PMF phai mang
    # adjustor (this lech khoi dau object).
    owner = "B2::" if multi else ""
    return (CLASSES + r"""
extern "C" long long call_member(%(t)s *, long long);

// Bien toan cuc KHONG const, khong static. clang khong the chung minh noi dung,
// nen khong duoc phep bien `(o->*g_pmf)(k)` thanh goi truc tiep.
static %(t)s g_obj = %(mk)s();

long long (%(t)s::*g_pmf)(long long) = &%(t)s::%(owner)sm;

extern "C" void set_pmf(int which) { g_pmf = which ? 0 : &%(t)s::%(owner)sm; }

extern "C" __attribute__((noinline)) long long step_fn(long long x) {
    return (g_obj.*g_pmf)(x + 1) ^ 0x5A5A5A5A;
}
""" % {"t": typ, "owner": owner, "mk": "g_make_m" if multi else "g_make"})


# A4: thunk rieng cho method nay, o TU khac — thu Vyn phai sinh neu tu choi PMF.
# `m` duoc dich trong TU SHIM voi `-fno-inline` (xem `build`). Neu `m` bi inline
# vao `shim_m`, A4 chi con MOT tang goi (do duoc 2.27 = y A0) va phep so A4-A2 vo
# nghia. TU dich (A0) van `-O2` binh thuong de "goi truc tiep" co nghia.
SHIM = CLASSES + r"""
extern "C" __attribute__((noinline)) long long shim_m(Plain *o, long long k) {
    long long r = o->m(k);
    __asm__ __volatile__("" : "+r"(r));
    return r;
}
"""

CALLER_SHIM = CLASSES + r"""
extern "C" long long shim_m(void *, long long);

static Plain g_obj(7);

extern "C" __attribute__((noinline)) long long step_fn(long long x) {
    return shim_m(&g_obj, x + 1) ^ 0x5A5A5A5A;
}
"""

CALLER_DIRECT = r"""
struct Plain {
    long long s;
    explicit Plain(long long v) : s(v) {}
    long long m(long long k) { return s * k + 1; }
};
extern "C" long long call_member(Plain *, long long);

static Plain g_obj(7);

extern "C" __attribute__((noinline)) long long step_fn(long long x) {
    return call_member(&g_obj, x + 1) ^ 0x5A5A5A5A;
}
"""

CALLER_PMF_WRAP = r"""
struct Plain {
    long long s;
    explicit Plain(long long v) : s(v) {}
    long long m(long long k) { return s * k + 1; }
};
extern "C" long long call_pmf_wrap(Plain *, long long (Plain::*)(long long), long long);

static Plain g_obj(7);
static long long (Plain::*g_pmf)(long long) = &Plain::m;

extern "C" __attribute__((noinline)) long long step_fn(long long x) {
    return call_pmf_wrap(&g_obj, g_pmf, x + 1) ^ 0x5A5A5A5A;
}
"""

RUNNER = r"""
#include <stdint.h>
#include <stdio.h>

#ifdef __cplusplus
extern "C"
#endif
long long step_fn(long long);

static volatile long long g_sink;

static inline uint64_t t0(void) {
    uint32_t lo, hi;
    __asm__ __volatile__("" ::: "memory");
    __asm__ __volatile__("lfence");
    __asm__ __volatile__("rdtsc" : "=a"(lo), "=d"(hi));
    return ((uint64_t)hi << 32) | lo;
}

int main(void) {
    long long x = 1;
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

TREATMENTS = [
    # ma, ten,            caller,        target-object, extra
    ("A0", "direct",       "direct",      "member",      ""),
    ("A1", "pmf_wrap",     "pmf_wrap",    "pmfwrap",     ""),
    ("A2", "pmf_bare",     "pmf_bare",    "member",      ""),
    ("A3", "pmf_multi",    "pmf_bare_m",  "member",      ""),
    ("A4", "shim",         "shim",        "shim",        ""),
]


def render(tpl: str, **kw) -> str:
    for k, v in kw.items():
        tpl = tpl.replace("@%s@" % k, str(v))
    return tpl


def sh(cmd, cwd: Path):
    r = subprocess.run([str(c) for c in cmd], cwd=str(cwd), capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("THAT BAI: %s\n--- stdout\n%s\n--- stderr\n%s"
                 % (" ".join(map(str, cmd)), r.stdout[-800:], r.stderr[-1500:]))
    return r


def build(work: Path, code: str, caller: str, tgt: str) -> Path:
    tag = code.lower()
    objs = []

    t_src = work / ("t_%s.cpp" % tag)
    t_src.write_text(TARGET, encoding="utf-8")
    t_obj = work / ("t_%s%s" % (tag, ".obj" if IS_WIN else ".o"))
    sh([CLANG, "-O2", "-fno-lto", "-std=c++20", "-c", t_src, "-o", t_obj], work)
    objs.append(t_obj)

    if tgt == "shim":
        s_src = work / ("s_%s.cpp" % tag)
        s_src.write_text(SHIM, encoding="utf-8")
        s_obj = work / ("s_%s%s" % (tag, ".obj" if IS_WIN else ".o"))
        sh([CLANG, "-O2", "-fno-inline", "-fno-lto", "-std=c++20",
            "-c", s_src, "-o", s_obj], work)
        objs.append(s_obj)
        thunk_obj = s_obj          # `shim_m` nam o TU SHIM, khong phai TU dich
    else:
        thunk_obj = t_obj          # `call_pmf_wrap` nam o TU dich

    if caller == "direct":
        body = CALLER_DIRECT
    elif caller == "pmf_wrap":
        body = CALLER_PMF_WRAP
    elif caller == "pmf_bare":
        body = caller_bare(False)
    elif caller == "pmf_bare_m":
        body = caller_bare(True)
    elif caller == "shim":
        body = CALLER_SHIM
    else:
        raise SystemExit("caller la: " + caller)

    c_src = work / ("c_%s.cpp" % tag)
    c_src.write_text(body, encoding="utf-8")
    c_obj = work / ("c_%s%s" % (tag, ".obj" if IS_WIN else ".o"))
    sh([CLANG, "-O2", "-fno-lto", "-std=c++20", "-c", c_src, "-o", c_obj], work)
    objs.insert(0, c_obj)

    r_src = work / ("r_%s.c" % tag)
    r_src.write_text(render(RUNNER, N1=N1, NK=NK, NKREP=NKREP), encoding="utf-8")
    r_obj = work / ("r_%s%s" % (tag, ".obj" if IS_WIN else ".o"))
    sh([CLANG, "-x", "c", "-O2", "-c", r_src, "-o", r_obj], work)
    objs.append(r_obj)

    exe = work / (tag + (".exe" if IS_WIN else ""))
    sh([CLANG, "-O2", "-fno-lto", "-o", exe] + objs, work)
    return exe, c_obj, thunk_obj


def run_once(exe: Path, work: Path) -> dict:
    out = sh([exe], work).stdout.split()
    te, tn, tk, ck = (int(v) for v in out[:4])
    return {"empty": te, "n1": tn - te, "nk": tk, "checksum": ck}


def find_objdump():
    """llvm-objdump canh clang, hoac objdump cua GNU (co san tren WSL/Linux).

    Tren Windows thi llvm-objdump luon di kem clang; tren Debian co the khong co
    -> luc do dung GNU objdump, cung doc duoc `.o` ELF. Neu KHONG co tool nao thi
    tra ve None va cac kiem disassembly phai HONG, khong duoc im lang bo qua.
    """
    for cand in ("llvm-objdump.exe", "llvm-objdump"):
        p = Path(CLANG).with_name(cand) if IS_WIN else None
        if p and p.is_file():
            return str(p)
    for cand in ("llvm-objdump", "objdump"):
        w = shutil.which(cand)
        if w:
            return w
    return None


OBJDUMP = find_objdump()


def _objdump_body(obj, name):
    """Cat than cua ham `name` trong mot file .o/.obj (file nay co bang symbol).

    Khong disassemble .exe: exe tren Windows bi strip het symbol
    (llvm-objdump `-p`/`-t` deu rong) nen moi kiem dua vao exe deu "khong doc
    duoc" va lang le bo qua.
    """
    if not OBJDUMP:
        return ""
    cmd = [OBJDUMP, "-d"]
    if "llvm-" not in Path(OBJDUMP).name:
        cmd.append("--no-show-raw-insn")   # GNU objdump khong co tuy chon nay
    r = subprocess.run(cmd + [str(obj)], capture_output=True, text=True)
    out, started = [], False
    for l in r.stdout.splitlines():
        if re.search(r"<[^>]*%s[^>]*>:" % name, l):
            started = True
            continue
        if not started:
            continue
        if re.match(r"^[0-9a-f]+ <", l):        # sang ham ke tiep
            break
        out.append(l)
        if re.search(r"\bretq?\b", l):
            break
    return "\n".join(out)


def disasm(obj, work):
    """Than `step_fn` trong TU caller (moi treatment co dung mot)."""
    return _objdump_body(obj, "step_fn")


def disasm_target(obj, work, name):
    """Than mot ham trong TU dich (A1/A4): phai co `call` that, KHONG duoc la
    `jmp` (tail call), neu khong so tang goi bi dem sai."""
    return _objdump_body(obj, name)


def med_mad(xs):
    m = statistics.median(xs)
    return m, statistics.median([abs(x - m) for x in xs])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=RUNS)
    ap.add_argument("--keep", help="giu thu muc lam viec")
    ap.add_argument("--out", help="ghi JSON tong hop")
    args = ap.parse_args()

    work = Path(args.keep) if args.keep else Path(tempfile.mkdtemp(prefix="vyn-pmf-"))
    work.mkdir(parents=True, exist_ok=True)
    print("Chi phi PMF vs thunk extern \"C\" — %s" % ("Windows" if IS_WIN else "Linux"))
    print("  clang = %s" % CLANG)
    print("  dir   = %s" % work)

    built = {code: build(work, code, caller, tgt) for code, _, caller, tgt, _ in TREATMENTS}
    exes = {c: v[0] for c, v in built.items()}
    c_objs = {c: v[1] for c, v in built.items()}
    t_objs = {c: v[2] for c, v in built.items()}   # noi dat thunk cua tung treatment

    samples = {code: [] for code, *_ in TREATMENTS}
    order = [code for code, *_ in TREATMENTS]
    for rep in range(args.runs):
        seq = order if rep % 2 == 0 else list(reversed(order))
        for code in seq:
            samples[code].append(run_once(exes[code], work))

    checks: list[tuple[str, bool]] = []

    def check(cid: str, ok: bool, note: str) -> None:
        checks.append((cid, ok))
        print("  %-4s %-4s %s" % (cid, "DAT" if ok else "HONG", note))

    rows = []
    print()
    print("  %-3s %-11s %10s %10s %10s" % ("ma", "duong", "N1 c/goi", "Nk c/goi", "mad"))
    for code, name, caller, tgt, _ in TREATMENTS:
        ss = samples[code]
        n1 = [s["n1"] / N1 for s in ss]
        nk = [s["nk"] / (NK * NKREP) for s in ss]
        m1, d1 = min(n1), med_mad(n1)[1]
        rows.append({"code": code, "path": name, "n1": m1, "n1_mad": d1,
                     "nk": min(nk), "checksums": sorted({s["checksum"] for s in ss}),
                     "step_disasm": disasm(c_objs[code], work)})
        print("  %-3s %-11s %10.3f %10.3f %10.3f"
              % (code, name, m1, min(nk), d1))

    by = {r["code"]: r for r in rows}
    a0, a1, a2, a3, a4 = (by[c]["n1"] for c in ("A0", "A1", "A2", "A3", "A4"))

    print()
    print("  A4 - A2 (tu choi PMF, tinh bang stub goi thang) = %+.3f chu ky/goi" % (a4 - a2))
    print("  A4 - A1 (tu choi PMF, neu van qua wrapper)      = %+.3f chu ky/goi" % (a4 - a1))
    print("  A2 - A0 (ban than PMF, so voi goi truc tiep)    = %+.3f chu ky/goi" % (a2 - a0))
    print("  A3 - A2 (adjustor thunk cua da ke thua)         = %+.3f chu ky/goi" % (a3 - a2))

    # ------------------------------------------------------------ kiem
    print()
    cks = {c: set(by[c]["checksums"]) for c in by}
    all_same = len({ck for s in cks.values() for ck in s}) == 1
    check("K1", all_same,
          "5 duong goi ra CUNG mot ket qua (%s): phep do so dung mot khoi luong "
          "cong viec" % ",".join(str(ck) for ck in sorted({c for s in cks.values() for c in s}))
          if all_same else "checksum khac nhau: %s" % cks)

    # K2: compiler khong duoc lam mat loi goi gian tiep. Neu `step_fn` cua A2/A3
    # khong con lenh goi qua thanh ghi/bien nho thi phep do da bi toi uu mat.
    # Chu y: objdump AT&T in `callq *0x...(%rip)` — phai khop ca `call` lan `callq`.
    a2d = by["A2"]["step_disasm"]
    indirect = bool(re.search(r"\bcallq?\s+\*", a2d))
    check("K2", indirect,
          "A2 con loi goi GIAN TIEP trong `step_fn` (khong bi hang so hoa)"
          if indirect else
          "khong doc duoc disassembly (OBJDUMP=%s): KHONG tinh la dat" % OBJDUMP
          if not a2d else "A2 khong con goi gian tiep: phep do vo nghia")

    # Doc than ham cua TU dich — dung cho K4 (tang thu hai cua A1) va K5
    # (A1/A4 khong duoc tail-call).
    tw = {c: disasm_target(t_objs[c], work, nm) for c, nm in
          (("A1", "call_pmf_wrap"), ("A4", "shim_m"))}

    # K4: A1 phai la HAI lop goi (caller -> call_pmf_wrap -> method), A2 chi MOT
    # (caller -> method). Chiem K4 bang CHU KY la sai: tren WSL chenh lech that
    # cua A1-A2 chi ~1 chu ky, con dong ho WSL dao dong 2-6x giua cac lan chay
    # (do duoc -3.2 .. +5.7 chu ky cho CUNG mot chuong trinh), nen K4 cu do ra
    # "A1 nhanh hon A2" o ~1/4 so lan chay — dung loai khang dinh "bien nho hon
    # nhieu do" ma kho nay cam (xem SEXP-MODEL.md §5.2 ve cung loi).
    # Nay K4 cham tren CAU TRUC, deterministic, va kiem DU HAI TANG:
    #   tang 1 = `step_fn` co dung mot `call` (toi wrapper);
    #   tang 2 = than `call_pmf_wrap` co it nhat mot `call` (toi method).
    # Hieu so chu ky chi DUOC IN, khong cham.
    a1d = by["A1"]["step_disasm"]
    a1_chain = len(re.findall(r"\bcallq?\b", a1d))
    a2_chain = len(re.findall(r"\bcallq?\b", a2d))
    wrap_calls = len(re.findall(r"\bcallq?\b", tw["A1"]))
    print("  (khong cham) chu ky A1-A2 = %+.3f — duoi nhieu cua nen nay, chi tham khao"
          % (a1 - a2))
    struct_ok = a1_chain == 1 and a2_chain >= 1 and wrap_calls >= 1
    check("K4", struct_ok,
          "A1 = 2 tang that (`step_fn` %d call toi wrapper + than wrapper %d call toi "
          "method); A2 = 1 tang (%d call gian tiep). Hieu so chu ky A1-A2 = %+.2f chi "
          "de tham khao" % (a1_chain, wrap_calls, a2_chain, a1 - a2)
          if struct_ok
          else "cau truc sai (A1 step_fn=%d call, than wrapper=%d call, A2 step_fn=%d "
          "call) hoac khong doc duoc disassembly (OBJDUMP=%s): KHONG tinh la dat"
          % (a1_chain, wrap_calls, a2_chain, OBJDUMP))

    # K3: moi duong goi deu phai re hon mot phep goi he thong (truc giac: duoi
    # 200 chu ky). Bao ve khoi gia tri vo ly do do sai don vi.
    sane = all(0 < r["n1"] < 200 for r in rows)
    check("K3", sane, "moi duong goi trong khoang (0, 200) chu ky/goi: %s"
          % " ".join("%s=%.2f" % (r["code"], r["n1"]) for r in rows))

    # K5: A1 va A4 phai THAT SU co hai tang goi — ham cua TU dich phai dung `call`,
    # khong duoc `jmp` (tail call). Neu la `jmp` thi A1/A4 chi mot tang va ca phep
    # so A4-A1 lan A4-A2 sai. Day la kiem da bat duoc loi that trong lan do dau.
    # (`tw` da doc o tren, truoc K4 — K4 can than cua `call_pmf_wrap`.)
    tail = [c for c, d in tw.items() if re.search(r"\bjmpq?\b", d)]
    hadcall = {c: bool(re.search(r"\bcallq?\b", d)) for c, d in tw.items()}
    check("K5", not tail and all(hadcall.values()),
          "A1 (`call_pmf_wrap`) va A4 (`shim_m`) deu dung `call`, khong tail-call — "
          "hai tang goi that" if not tail and all(hadcall.values())
          else "tail call hoac khong doc duoc than ham (OBJDUMP=%s): %s (call=%s)"
          % (OBJDUMP, tail or "-", hadcall))

    summary = {
        "host": platform.node(), "os": platform.platform(),
        "clang": sh([CLANG, "--version"], work).stdout.splitlines()[0],
        "n1_iters": N1, "nk_chain": NK, "nk_repeat": NKREP, "runs": args.runs,
        "note": "cycles/goi = (vong co goi - vong rong)/so loi goi; MIN tren cac tien trinh",
        "delta_shim_minus_bare": a4 - a2,
        "delta_shim_minus_wrap": a4 - a1,
        "delta_pmf_minus_direct": a2 - a0,
        "delta_multi_minus_bare": a3 - a2,
        "records": [{k: v for k, v in r.items() if k != "step_disasm"} for r in rows],
    }
    if args.out:
        Path(args.out).write_text(json.dumps(summary, indent=1), encoding="utf-8")
        print("\nJSON ->", args.out)

    print()
    good = sum(1 for _, ok in checks if ok)
    print("pmf_cost: %d/%d dat" % (good, len(checks)))
    return 0 if good == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
