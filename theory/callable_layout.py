#!/usr/bin/env python3
"""Do ABI cua CON TRO HAM, CON TRO THANH VIEN, va ngan sach SBO cua `std::function`.

Day la mat xich bi chan cua `function<Sig>` (xem docs/EXPECTED-ABI.md §12 va
docs/DESIGN-BACKLOG.md §2): khong biet PMF rong bao nhieu thi khong the noi
"cap {fn, env} 2 tu" co du hay khong.

Ba nhom phep do, doc lap:

  Z  Bo cuc: sizeof/alignof cua con tro ham, PMF (lop thuong / co virtual /
     da ke thua / da ke thua + virtual / ke thua ao), con tro du lieu thanh vien,
     std::function. Do bang CA HAI trinh bien dich (cl va clang) vi bang vang cua
     Iris la cua clang — neu clang va cl lech nhau ve sizeof thi moi quy tac suy
     ra tu bang vang deu sai. Cot Itanium do duoc o ca x64 lan x86 tren moi nen
     (khong can sysroot 32-bit vi nguon khong include header nao).

  C  Cross-link THAT: clang <-> cl, hai chieu, hai target. Ham nhan PMF duoc
     dinh nghia boi trinh bien dich nay va goi boi trinh bien dich kia. Lenh
     link bat loi mangling; chuong trinh chay bat loi quy uoc truyen. Day la
     phep do quyet dinh — "clang phat `ptr` cho PMF 8 B" chi la dung neu cl
     cung lam vay.

  S  Ngan sach SBO: sizeof(std::function) va so lan cap phat khi nhet env kich
     thuoc tang dan. Tra loi "env cua Vyn phai nho bao nhieu de khong cap phat",
     thay cho cau "SBO 64 B la cua MSVC" trong DESIGN-BACKLOG §1.

Chay:  python theory/callable_layout.py
Ket qua cuoi: "callable: N/N dat" (verify.py doc dong nay).

Day la phep do tren ABI cua target, KHONG phai dac ta Vyn. Xem
docs/stdlib/FUNCTION-ABI.md.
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from abi_sweep import CLANG  # noqa: E402
from abi_crosslink import cl_env  # noqa: E402

IS_WIN = platform.system() == "Windows"
DISTRO = os.environ.get("IRIS_WSL_DISTRO") or "Debian"
ROOT_DOC = Path(__file__).resolve().parent.parent / "docs"

# ------------------------------------------------------------------ C++ nguon

# Do that: in ra sizeof/alignof. Dung duoc cho cl, clang++ va g++ (chi can C++20).
SIZES_SRC = r"""
#include <cstdio>

struct Plain { int a; int m(int x) { return x; } };
struct Virt  { int a; virtual int v(int x) { return x; } };
struct B1 { int x; }; struct B2 { int y; };
struct Multi : B1, B2 { int m(int x) { return x; } };
struct MultiVirt : B1, Virt { };
struct VB { int x; };
struct VD : virtual VB { int m(int x) { return x; } };

int main() {
    std::printf("dataps %zu\n",     sizeof(void*));
    std::printf("fnptr %zu\n",      sizeof(void (*)()));
    std::printf("fnptr3 %zu\n",     sizeof(int (*)(int, int, int)));
    std::printf("pmf_plain %zu\n",  sizeof(int (Plain::*)(int)));
    std::printf("pmf_virt %zu\n",   sizeof(int (Virt::*)(int)));
    std::printf("pmf_multi %zu\n",  sizeof(int (Multi::*)(int)));
    std::printf("pmf_mv %zu\n",     sizeof(int (MultiVirt::*)(int)));
    std::printf("pmf_vbase %zu\n",  sizeof(int (VD::*)(int)));
    std::printf("memptr %zu\n",     sizeof(int Plain::*));
    return 0;
}
"""

# Cross-link: mot TU, hai che do. CALLEE dinh nghia ham nhan con tro;
# con lai goi va in ket qua. Loi mangling => link fail; loi quy uoc => sai so.
XL_SRC = r"""
#include <cstdio>

struct Plain { int a; int m(int x) { return x + 1; } };
struct B1 { int x; }; struct B2 { int y; };
struct Multi : B1, B2 { int m(int x) { return x + 2; } };

#ifdef CALLEE
int call_pmf_plain(Plain *o, int (Plain::*p)(int)) { return (o->*p)(40); }
int call_pmf_multi(Multi *o, int (Multi::*p)(int)) { return (o->*p)(40); }
int call_fp(int (*p)(int, int)) { return p(20, 21); }
int call_memptr(Plain *o, int Plain::*p) { return o->*p; }
#else
int call_pmf_plain(Plain *, int (Plain::*)(int));
int call_pmf_multi(Multi *, int (Multi::*)(int));
int call_fp(int (*)(int, int));
int call_memptr(Plain *, int Plain::*);

static int add(int a, int b) { return a + b; }

int main() {
    Plain po{};  po.a = 77;
    Multi mo{};
    std::printf("pmf_plain %d\n", call_pmf_plain(&po, &Plain::m));
    std::printf("pmf_multi %d\n", call_pmf_multi(&mo, &Multi::m));
    std::printf("fp %d\n",        call_fp(&add));
    std::printf("memptr %d\n",    call_memptr(&po, &Plain::a));
    return 0;
}
#endif
"""

XL_EXPECT = {"pmf_plain": 41, "pmf_multi": 42, "fp": 41, "memptr": 77}

# ------------------------------------------------------------------- phu tro


def sh(cmd: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, shell=True, capture_output=True, text=True,
                          cwd=str(cwd) if cwd else None)


def find_cxx(name: str) -> str | None:
    for cand in (os.environ.get("IRIS_" + name.upper()), shutil.which(name)):
        if cand and Path(cand).exists():
            return str(cand)
    return None


def wsl_cmd(cmd: str) -> subprocess.CompletedProcess:
    return subprocess.run(["wsl", "-d", DISTRO, "-e", "sh", "-c", cmd],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def have_wsl() -> bool:
    if sys.platform.startswith("linux"):
        return False
    try:
        r = subprocess.run(["wsl", "-l", "-q"], capture_output=True, timeout=60)
        return r.returncode == 0 and b"D\x00e\x00b\x00i\x00a\x00n" in (r.stdout or b"")
    except Exception:                                       # noqa: BLE001
        return False


def run_cxx(cxx: list[str], src: str, work: Path, tag: str, std: str = "c++20",
            cwd: Path | None = None) -> dict | None:
    """Bien dich + chay; tra ve dict key -> so nguyen (hoac list)."""
    path = work / ("%s.cpp" % tag)
    path.write_text(src, encoding="utf-8")
    exe = work / (tag + (".exe" if IS_WIN else ""))
    r = subprocess.run([*cxx, "-std=" + std, "-O0", str(path), "-o", str(exe)],
                       capture_output=True, text=True, cwd=str(cwd) if cwd else None)
    if r.returncode != 0:
        return {"_err": ("bien dich: " + (r.stderr or r.stdout))[-400:]}
    r = subprocess.run([str(exe)], capture_output=True, text=True, cwd=str(cwd) if cwd else None)
    if r.returncode != 0:
        return {"_err": "chay that bai: " + (r.stderr or r.stdout)[-300:]}
    vals = {}
    for line in r.stdout.splitlines():
        p = line.split()
        if len(p) >= 2:
            try:
                vals[p[0]] = int(p[1])
            except ValueError:
                pass
    return vals


# ------------------------------------------------------------------ Z: bo cuc


def sizes_cl(tag: str, work: Path) -> dict:
    pre = cl_env(tag)
    if pre is None:
        return {"_err": "khong co MSVC %s" % tag}
    d = work / ("cl_" + tag)
    d.mkdir(exist_ok=True)
    (d / "sizes.cpp").write_text(SIZES_SRC, encoding="utf-8")
    r = sh(pre + 'cl /nologo /std:c++20 /EHsc /MD sizes.cpp /Fe:sizes.exe', cwd=d)
    if r.returncode != 0:
        return {"_err": ("cl %s: %s" % (tag, (r.stdout or "") + (r.stderr or "")))[-400:]}
    run = subprocess.run([str(d / "sizes.exe")], capture_output=True, text=True)
    vals = {}
    for line in run.stdout.splitlines():
        p = line.split()
        if len(p) == 2:
            vals[p[0]] = int(p[1])
    return vals


SZ_IR_SRC = r"""
struct Plain { int a; int m(int x) { return x; } };
struct Virt  { int a; virtual int v(int x) { return x; } };
struct B1 { int x; }; struct B2 { int y; };
struct Multi : B1, B2 { int m(int x) { return x; } };
struct MultiVirt : B1, Virt { };              // da ke thua + co virtual => adjustor thunk
struct VB { int x; };
struct VD : virtual VB { int m(int x) { return x; } };   // ke thua AO => them vbase offset

extern "C" {
unsigned long long sz_dataps     = sizeof(void *);
unsigned long long sz_fnptr      = sizeof(void (*)());
unsigned long long sz_fnptr3     = sizeof(int (*)(int, int, int));
unsigned long long sz_pmf_plain  = sizeof(int (Plain::*)(int));
unsigned long long sz_pmf_virt   = sizeof(int (Virt::*)(int));
unsigned long long sz_pmf_multi  = sizeof(int (Multi::*)(int));
unsigned long long sz_pmf_mv     = sizeof(int (MultiVirt::*)(int));
unsigned long long sz_pmf_vbase  = sizeof(int (VD::*)(int));
unsigned long long sz_memptr     = sizeof(int Plain::*);
}
"""

# std::function chi do duoc khi co header STL cua target — khong co cho Itanium
# tu may Windows, nen tach rieng de phan con lai do duoc o CA BON triple.
SZ_STL_SRC = r"""
#include <functional>
extern "C" {
unsigned long long sz_stdfn       = sizeof(std::function<void ()>);
unsigned long long sz_stdfn_align = alignof(std::function<void ()>);
}
"""


def sizes_clang_ir(triple: str, work: Path, tag: str, src: str = SZ_IR_SRC) -> dict:
    """clang: doc hang so tu global trong IR.

    Khong CHAY duoc binary cua target khac (x86 tren may x64 thi chay duoc, nhung
    phai co duong link 32-bit), nen cach doc IR la cach duy nhat giong nhau o ca
    bon triple — va no chinh la con so ma bang vang abi_sweep dung.
    """
    path = work / ("szir_%s.cpp" % tag)
    path.write_text(src, encoding="utf-8")
    r = subprocess.run([CLANG, "-target", triple, "-std=c++20", "-O0", "-S",
                        "-emit-llvm", "-o", "-", str(path)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return {"_err": ("clang %s: %s" % (tag, (r.stderr or "")[-300:])).replace("\n", " ")}
    vals = {}
    for m in re.finditer(r"@sz_(\w+) = .*?global i(?:32|64) (\d+)", r.stdout):
        vals[m.group(1)] = int(m.group(2))
    return vals


def sizes_native(cxx: str, work: Path, tag: str) -> dict:
    return run_cxx([cxx], SIZES_SRC, work, "sz_" + tag) or {}



# --------------------------------------------------------------- C: cross-link


def crosslink(work: Path, target: str) -> dict | None:
    pre = cl_env(target)
    if pre is None:
        return None
    d = work / ("xl_" + target)
    d.mkdir(exist_ok=True)
    src = d / "xl.cpp"
    src.write_text(XL_SRC, encoding="utf-8")
    triple = {"x64": "x86_64-pc-windows-msvc", "x86": "i686-pc-windows-msvc"}[target]

    def clang_obj(mode: str, out: str) -> bool:
        cmd = '"{0}" -target {1} -O1 -c {2} "{3}" -o "{4}"'.format(CLANG, triple, mode, src, out)
        r = sh(cmd)
        if r.returncode != 0:
            print("      [clang] %s" % (r.stderr or "")[:300].replace("\n", " | "))
        return r.returncode == 0

    ok = clang_obj("-DCALLEE", str(d / "callee_clang.obj"))
    ok &= clang_obj("", str(d / "caller_clang.obj"))
    for tag, mode in (("callee_cl", "/DCALLEE"), ("caller_cl", "")):
        r = sh(pre + 'cl /nologo /O1 /c %s xl.cpp /Fo%s.obj' % (mode, tag), cwd=d)
        if r.returncode != 0:
            print("      [cl] %s" % ((r.stdout or "") + (r.stderr or ""))[:300].replace("\n", " | "))
        ok &= r.returncode == 0
    if not ok:
        return None

    pairs = {
        "ref":  ("caller_cl.obj", "callee_cl.obj"),
        "mix1": ("caller_cl.obj", "callee_clang.obj"),   # callee clang, caller cl
        "mix2": ("caller_clang.obj", "callee_cl.obj"),   # callee cl,  caller clang
    }
    res = {}
    for tag, (caller, callee) in pairs.items():
        exe = d / ("%s_%s.exe" % (target, tag))
        r = sh(pre + 'cl /nologo /O1 %s %s /Fe%s /link /nologo' % (caller, callee, exe.name), cwd=d)
        if r.returncode != 0 or not exe.exists():
            print("      [link %s] %s" % (tag, ((r.stdout or "") + (r.stderr or ""))[:400]
                                         .replace("\n", " | ")))
            return None
        run = subprocess.run([str(exe)], capture_output=True, text=True)
        vals = {}
        for line in run.stdout.splitlines():
            p = line.split()
            if len(p) == 2:
                vals[p[0]] = int(p[1])
        res[tag] = vals
    return res


def crosslink_linux(work: Path) -> dict | None:
    """Itanium: g++ <-> clang++. Cung y tuong voi crosslink() cua MSVC, nhung
    hai trinh bien dich deu phat Itanium nen day la phep kiem doc lap that su."""
    gxx = shutil.which("g++")
    cxx = shutil.which("clang++")
    if not gxx or not cxx:
        return None
    d = work / "xl_ita"
    d.mkdir(exist_ok=True)
    src = d / "xl.cpp"
    src.write_text(XL_SRC, encoding="utf-8")

    def obj(compiler: str, mode: str, out: str) -> bool:
        cmd = [compiler, "-O1", "-c", str(src), "-o", str(d / out)]
        if mode:
            cmd.insert(1, mode)
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print("      [%s] %s" % (Path(compiler).name, (r.stderr or "")[:300].replace("\n", " | ")))
        return r.returncode == 0

    ok = obj(cxx, "-DCALLEE", "callee_clang.o") and obj(cxx, "", "caller_clang.o")
    ok &= obj(gxx, "-DCALLEE", "callee_g.o") and obj(gxx, "", "caller_g.o")
    if not ok:
        return None

    pairs = {"ref": ("caller_g.o", "callee_g.o"),
             "mix1": ("caller_g.o", "callee_clang.o"),
             "mix2": ("caller_clang.o", "callee_g.o")}
    res = {}
    for tag, (caller, callee) in pairs.items():
        exe = d / ("ita_" + tag)
        r = subprocess.run([gxx, str(d / caller), str(d / callee), "-o", str(exe)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print("      [link %s] %s" % (tag, (r.stderr or "")[:400].replace("\n", " | ")))
            return None
        run = subprocess.run([str(exe)], capture_output=True, text=True)
        vals = {}
        for line in run.stdout.splitlines():
            p = line.split()
            if len(p) == 2:
                vals[p[0]] = int(p[1])
        res[tag] = vals
    return res


# ---------------------------------------------------------------------- main


# Quy uoc truyen: doc tu IR cua clang. Cung mot kich thuoc 8 B nhung hai so phan
# loai khac nhau — day la cho "cap {fn, env} 2 tu" sai.
IR_SRC = r"""
struct Plain { int a; int m(int x) { return x; } };
struct Virt  { int a; virtual int v(int x) { return x; } };
struct B1 { int x; }; struct B2 { int y; };
struct Multi : B1, B2 { int m(int x) { return x; } };
struct U8ll { long long a; };

int  take_pmf_plain(Plain *o, int (Plain::*p)(int)) { return (o->*p)(1); }
int  take_pmf_multi(Multi *o, int (Multi::*p)(int)) { return (o->*p)(1); }
void take_fp(void (*p)()) { if (p) { p(); } }
long long take_u8ll(U8ll v) { return v.a; }

int (Plain::*make_pmf())(int) { return 0; }
void (*make_fp())() { return 0; }
U8ll make_u8ll() { U8ll r{}; return r; }
"""


def defs_ir(triple: str, work: Path, tag: str) -> list[str]:
    path = work / ("ir_%s.cpp" % tag)
    path.write_text(IR_SRC, encoding="utf-8")
    r = subprocess.run([CLANG, "-target", triple, "-std=c++20", "-O0", "-S",
                        "-emit-llvm", "-o", "-", str(path)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return []
    return [l for l in r.stdout.splitlines() if l.startswith("define")]


def sig_of(lines: list[str], name: str) -> str:
    """Tim dong `define` cua ham. Ten trong IR da bi mangle
    (`?take_pmf_plain@@YAHP...` hoac `_Z14take_pmf_plain...`), nen khop theo
    chuoi con chu khong theo `name(`."""
    for line in lines:
        if name in line:
            return line
    return ""


def main() -> int:
    print("ABI con tro ham / con tro thanh vien — %s" % ("Windows" if IS_WIN else "Linux"))
    work = Path(tempfile.mkdtemp(prefix="iris_call_"))
    checks: list[tuple[str, bool]] = []

    def check(cid: str, ok: bool, note: str) -> None:
        checks.append((cid, ok))
        print("  %-4s %-4s %s" % (cid, "DAT" if ok else "HONG", note))

    # ------------------------------------------------------------------ Z
    print("  -- Z: bo cuc --")
    cl = {t: sizes_cl(t, work) for t in ("x64", "x86")} if IS_WIN else {}
    ng = {}
    if IS_WIN:
        for tag, triple in (("x64", "x86_64-pc-windows-msvc"), ("x86", "i686-pc-windows-msvc")):
            d = sizes_clang_ir(triple, work, tag)
            d.update(sizes_clang_ir(triple, work, tag + "_stl", SZ_STL_SRC))
            ng[tag] = d
    else:
        ng["native"] = sizes_native(CLANG, work, "ita")

    # Itanium do duoc o CA HAI nen: SZ_IR_SRC khong include header nao, nen clang
    # chi can triple, khong can sysroot 32-bit. Truoc day cot Itanium chi kiem
    # duoc tren Linux — do la mot khoang trong, khong phai mot tinh chat.
    ita_ir = {"x64": sizes_clang_ir("x86_64-unknown-linux-gnu", work, "ita64"),
              "x86": sizes_clang_ir("i686-unknown-linux-gnu", work, "ita86")}
    for tag in ("x64", "x86"):
        v = ita_ir.get(tag, {})
        if "_err" in v:
            print("     [ita-%s] bo qua: %s" % (tag, v["_err"][:120]))
        else:
            print("     ita-%-3s ng %s" % (tag, " ".join("%s=%d" % kv for kv in sorted(v.items()))))

    for tag in ("x64", "x86"):
        a, b = cl.get(tag, {}), ng.get(tag, {})
        if "_err" in a or "_err" in b:
            print("     [%s] bo qua: %s" % (tag, a.get("_err") or b.get("_err")))
            continue
        print("     %-4s cl %s" % (tag, " ".join("%s=%d" % kv for kv in sorted(a.items()))))
        print("     %-4s ng %s" % (tag, " ".join("%s=%d" % kv for kv in sorted(b.items()))))

    x64, x86 = cl.get("x64", {}), cl.get("x86", {})
    n64, n86 = ng.get("x64", {}), ng.get("x86", {})
    i64s, i86s = ita_ir.get("x64", {}), ita_ir.get("x86", {})

    PMF_KEYS = ("pmf_plain", "pmf_virt", "pmf_multi", "pmf_mv", "pmf_vbase")

    if IS_WIN:
        # Z1: con tro ham = 1 word, va word do la 8 hay 4 theo target.
        z1 = (x64.get("fnptr") == x64.get("dataps") == 8
              and x86.get("fnptr") == x86.get("dataps") == 4)
        check("Z1", z1, "con tro ham = 1 word: %s B o x64, %s B o x86 (ca cl lan clang)"
              % (x64.get("fnptr"), x86.get("fnptr")))

        # Z2: PMF KHONG phai mot con tro, va kich thuoc phu thuoc LOP chu khong chi chu ky.
        z2 = (x64.get("pmf_plain") == 8 and x64.get("pmf_multi") == 16
              and x86.get("pmf_plain") == 4 and x86.get("pmf_multi") == 8)
        check("Z2", z2, "PMF phu thuoc LOP: x64 thuong=%s B / da ke thua=%s B; "
                        "x86 thuong=%s B / da ke thua=%s B"
              % (x64.get("pmf_plain"), x64.get("pmf_multi"),
                 x86.get("pmf_plain"), x86.get("pmf_multi")))

        # Z3: clang va cl phai dong y tung so — bang vang cua Iris la cua clang.
        keys = ("dataps", "fnptr", "fnptr3") + PMF_KEYS + ("memptr",)
        diff = [k for k in keys
                if k in x64 and k in n64 and x64[k] != n64[k]]
        diff += ["x86:" + k for k in keys if k in x86 and k in n86 and x86[k] != n86[k]]
        check("Z3", not diff and bool(x64) and bool(x86),
              "clang va cl dong y ca %d so o ca hai target" % len(keys) if not diff
              else "clang != cl: " + ", ".join(diff))

        # Z4: con tro du lieu thanh vien chi la OFFSET — khong mang kieu, khong mang this.
        z4 = x64.get("memptr") == 4 and x86.get("memptr") == 4
        check("Z4", z4, "con tro du lieu thanh vien = %s B (x64) / %s B (x86): chi la offset"
              % (x64.get("memptr"), x86.get("memptr")))

        # Z5: cau hoi thiết kế của Vyn — "2 từ có đủ cho MỌI hình dạng PMF không?".
        # Do het 5 hinh dang chu khong suy ra tu mot hinh dang. Ket qua that:
        # x64 luon <= 2 tu, nhung MSVC **x86 + ke thua ao = 12 B = 3 tu**.
        # Kiem nay KHONG doi "2 tu la du" — no ghi lai su that do duoc, gom ca
        # phan chung. Neu MSVC sua 12 -> 8 thi dong nay phai sua kem tai lieu.
        w64, w86 = x64.get("dataps", 8), x86.get("dataps", 4)
        big64 = {k: x64[k] for k in PMF_KEYS if x64.get(k, 0) > 2 * w64}
        ok86 = {k: v for k, v in x86.items() if k in PMF_KEYS and v > 2 * w86}
        check("Z5", bool(x64) and bool(x86) and not big64 and ok86 == {"pmf_vbase": 3 * w86},
              "x64: MOI hinh dang PMF <= 2 tu (max %d B); x86: dung MOT hinh dang vuot 2 tu "
              "la ke thua ao = %s B = 3 tu — nen '2 tu la du' chi dung o x64"
              % (max((x64.get(k, 0) for k in PMF_KEYS), default=0), x86.get("pmf_vbase"))
              if (not big64 and ok86 == {"pmf_vbase": 3 * w86})
              else "x64 vuot 2 tu: %s; x86 vuot 2 tu: %s" % (big64, ok86))

        # Z6: them virtual VAO da ke thua khong lam PMF rong them (MSVC dung
        # adjustor thunk, khong nhoi them du lieu vao con tro).
        check("Z6", x64.get("pmf_mv") == x64.get("pmf_multi")
              and x86.get("pmf_mv") == x86.get("pmf_multi"),
              "da ke thua + virtual = %s/%s B, bang dung da ke thua thuan %s/%s B"
              % (x64.get("pmf_mv"), x86.get("pmf_mv"),
                 x64.get("pmf_multi"), x86.get("pmf_multi")))
    else:
        # Itanium: PMF la {ptr, ptrdiff_t} — KHONG phu thuoc lop.
        i = ita_ir.get("x64", {})
        check("Z1", i.get("fnptr") == i.get("dataps") == 8,
              "Itanium x64: con tro ham = 1 word = %s B" % i.get("fnptr"))
        check("Z2", i.get("pmf_plain") == i.get("pmf_multi") == i.get("pmf_virt") == 16,
              "Itanium x64: PMF = %s B cho MOI lop (khong phu thuoc lop)"
              % i.get("pmf_plain"))
        check("Z4", i.get("memptr") == 8,
              "Itanium x64: con tro du lieu thanh vien = %s B, khac MSVC 4 B"
              % i.get("memptr"))

    # Z7: Itanium — PMF luon DUNG 2 tu o ca x64 lan x86, moi hinh dang. Day la
    # cot ma truoc day chi kiem duoc tren Linux va chua tung kiem o x86.
    pmfs_i64 = {i64s.get(k) for k in PMF_KEYS}
    pmfs_i86 = {i86s.get(k) for k in PMF_KEYS}
    check("Z7", pmfs_i64 == {16} and pmfs_i86 == {8}
          and i86s.get("fnptr") == 4 and i86s.get("memptr") == 4,
          "Itanium: ca 5 hinh dang PMF = 16 B o x64 va = 8 B o x86; con tro ham %s/%s B, "
          "con tro du lieu %s/%s B"
          % (i64s.get("fnptr"), i86s.get("fnptr"), i64s.get("memptr"), i86s.get("memptr")))

    # ------------------------------------------------------------------ C
    print("  -- C: cross-link clang <-> cl, 2 chieu --")
    if IS_WIN:
        for target in ("x64", "x86"):
            r = crosslink(work, target)
            if r is None:
                check("C-" + target, False, "khong bien dich/link duoc")
                continue
            ref = r["ref"]
            bad = [n for n, want in XL_EXPECT.items()
                   if ref.get(n) != want
                   or r["mix1"].get(n) != want or r["mix2"].get(n) != want]
            check("C-" + target, not bad,
                  "4 hinh dang (PMF thuong, PMF da ke thua, con tro ham, con tro du lieu), "
                  "3 to hop link, gia tri dung" if not bad
                  else "lech: %s (ref=%s mix1=%s mix2=%s)"
                  % (", ".join(bad), ref, r["mix1"], r["mix2"]))
    else:
        r = crosslink_linux(work)
        if r is None:
            check("C-ita", False, "khong bien dich/link duoc (can g++ va clang++)")
        else:
            bad = [n for n, want in XL_EXPECT.items()
                   if r["ref"].get(n) != want
                   or r["mix1"].get(n) != want or r["mix2"].get(n) != want]
            check("C-ita", not bad,
                  "Itanium: 4 hinh dang, g++ <-> clang++, 3 to hop link, gia tri dung"
                  if not bad else "lech: %s (ref=%s mix1=%s mix2=%s)"
                  % (", ".join(bad), r["ref"], r["mix1"], r["mix2"]))

    # ------------------------------------------------------------------ R
    print("  -- R: quy uoc truyen (IR cua clang) --")
    if IS_WIN:
        ir64 = defs_ir("x86_64-pc-windows-msvc", work, "m64")
        ir86 = defs_ir("i686-pc-windows-msvc", work, "m86")
        for l in ir64:
            if "take_pmf_plain" in l or "take_u8ll" in l or "make_pmf" in l or "make_u8ll" in l:
                print("     %s" % l[:118])
        s_pmf64 = sig_of(ir64, "take_pmf_plain")
        s_u864 = sig_of(ir64, "take_u8ll")
        r_pmf64 = sig_of(ir64, "make_pmf")
        s_pmf86 = sig_of(ir86, "take_pmf_plain")

        # R1: cung 8 B, khac so phan loai: PMF -> ptr, struct -> i64.
        check("R1", "ptr" in s_pmf64 and "i64 %" in s_u864 and "ptr" not in s_u864,
              "x64: tham so 8 B di CON TRO khi la PMF, di THANH GHI khi la struct — "
              "cung kich thuoc, khac so phan loai")

        # R2: tra ve PMF khong dung sret tren MSVC (8 B, va ca 16 B cung vay).
        check("R2", "sret" not in r_pmf64 and re.search(r"define dso_local ptr ", r_pmf64) is not None,
              "x64: tra ve PMF di trong RAX (khong `sret`), khac optional 8 B (co sret)")

        # R3: x86 thi PMF di bang `byval` tren stack, khong phai thanh ghi.
        check("R3", "byval" in s_pmf86, "x86: PMF di `byval` tren stack (khong thanh ghi)")
    else:
        ir = defs_ir("x86_64-unknown-linux-gnu", work, "ita")
        s = sig_of(ir, "take_pmf_plain")
        r = sig_of(ir, "make_pmf")
        check("R1", s.count("i64") >= 2, "Itanium x64: PMF 16 B = HAI thanh ghi i64")
        check("R2", "{ i64, i64 }" in r, "Itanium x64: tra ve PMF = `{ i64, i64 }` (2 thanh ghi)")
        print("     R3   --   Itanium x86: chua do (khong co header 32-bit) — khong tinh la dat")

    # ------------------------------------------------------------------ D
    # Tai lieu khong duoc lech so do. Con tro thanh vien la TINH NANG NGON NGU,
    # nen bang §1 nam o HAI tai lieu theo nen tang (giong TYPE-MAP.md):
    #   docs/windows/CLASS-LAYOUT.md  -> | kieu | khoa | x64 | x86 |  (MSVC)
    #   docs/linux/CLASS-LAYOUT.md    -> | kieu | khoa | x64 | x86 |  (Itanium)
    # Chi kiem duoc cot cua nen dang chay — cot khong do duoc thi in ly do.
    # `std::function` KHONG con o day: no la kieu STL, do bang
    # theory/std_function_layout.py va kiem boi khang dinh `std_function`.
    print("  -- D: tai lieu khop so do lai --")
    docs = [
        (ROOT_DOC / "windows" / "CLASS-LAYOUT.md", [("MSVC x64", x64), ("MSVC x86", x86)]),
        (ROOT_DOC / "linux" / "CLASS-LAYOUT.md", [("Itanium x64", i64s), ("Itanium x86", i86s)]),
    ]
    bad, seen = [], 0
    for doc, cols in docs:
        if not doc.exists():
            bad.append("thieu " + str(doc))
            continue
        # Chi doi tai lieu GOP O khi cot cua no DO DUOC tren nen nay: job Linux
        # khong co `cl` nen bang MSVC khong the doi chieu — do la "khong kiem
        # duoc", khong phai "sai". Nhung neu cot do duoc ma tai lieu khong khop
        # dong nao thi do la tai lieu doi dang bang, phai HONG. Neu khong tach
        # hai truong hop nay, `seen` tong > 0 se che mat mot tai lieu chet.
        measurable = [1 for _, vals in cols if vals]
        doc_seen = 0
        for line in doc.read_text(encoding="utf-8").splitlines():
            if not line.startswith("|"):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) != 4:
                continue
            key = cells[1].strip(chr(96) + " ")
            if not re.fullmatch(r"[a-z0-9_]+", key):
                continue
            for i, (label, vals) in enumerate(cols):
                cell = cells[2 + i].replace("*", "").strip()
                if not re.fullmatch(r"\d+", cell) or not vals or key not in vals:
                    continue
                doc_seen += 1
                if int(cell) != vals[key]:
                    bad.append("%s/%s: tai lieu %s != do lai %d"
                               % (key, label, cell, vals[key]))
        if measurable and doc_seen == 0:
            bad.append("%s: khong khop duoc dong nao (tai lieu doi dang bang?)"
                       % doc.name)
        seen += doc_seen
    check("D1", not bad and seen > 0,
          "bang §1 cua HAI CLASS-LAYOUT khop so do lai (%d o)" % seen if not bad
          else "; ".join(bad[:4]) if bad else "khong doc duoc bang nao")

    print()
    good = sum(1 for _, ok in checks if ok)
    print("callable: %d/%d dat" % (good, len(checks)))
    return 0 if good == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
