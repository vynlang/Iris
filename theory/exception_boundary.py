"""Do cai gia THAT cua cau "Vyn khong co exception" o bien gioi C++.

Ba phep do, doc lap nhau:

  E1  Be mat std nao THUC SU `noexcept` — tuc la con goi duoc neu Vyn cam nem.
      Chay tren MSVC STL (Windows) va libstdc++ (Linux); cung mot danh sach.

  E2  Chuyen gi xay ra khi C++ nem xuyen mot khung "kieu Vyn" (Linux/DWARF):
      bon bien the, khac nhau o CHO CO bang unwind va CO landing pad:
        plain      khong CFI, khong exception  -> ?
        cfi        co CFI, khong landing pad   -> ?
        dtor_noeh  co CFI, co local can drop, bien dich -fno-exceptions -> ?
        dtor_eh    nhu tren nhung co exception -> ?
      Cau tra loi cho "bo exception thi mat gi" nam o hai dong cuoi.

  E3  Hinh dang IR: ham nao sinh `invoke`/`landingpad`/`personality`, ham nao
      chi `call`. Day la cho phan biet "khong nem" voi "khong the bi nem xuyen".

Chay:  python theory/exception_boundary.py
Ket qua cuoi: "exception: N/N dat" (verify.py doc dong nay).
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

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "theory"))

IS_WIN = platform.system() == "Windows"

# --------------------------------------------------------------- toolchains

def clang() -> str | None:
    for cand in (os.environ.get("IRIS_CLANG"), shutil.which("clang++"),
                 r"D:\Cpp\Clang\bin\clang++.exe"):
        if cand and Path(cand).exists():
            return str(cand)
    return None


def wsl(cmd: str, timeout: int = 120):
    distro = os.environ.get("IRIS_WSL_DISTRO", "Debian")
    return subprocess.run(["wsl", "-d", distro, "--", "bash", "-lc", cmd],
                          capture_output=True, text=True, timeout=timeout)


def host_cxx() -> str | None:
    for cand in ("g++", "clang++"):
        if shutil.which(cand):
            return cand
    return None


# ------------------------------------------------------------------- E1

NOEXCEPT_ROWS = [
    # vector
    "std::vector<int>{}.size()",
    "std::vector<int>{}.data()",
    "std::vector<int>{}.operator[](0)",
    "std::vector<int>{}.reserve(4)",
    "std::vector<int>{}.push_back(1)",
    "std::vector<int>{}.at(0)",
    # string
    "std::string{}.size()",
    "std::string{}.c_str()",
    "std::string{}.substr(0)",
    "std::string{}.append(\"x\")",
    "std::string{}.at(0)",
    # ownership
    "std::unique_ptr<int>{}.get()",
    "std::unique_ptr<int>{}.reset()",
    "std::make_unique<int>(1)",
    "std::shared_ptr<int>{}.use_count()",
    # function / optional / map
    "static_cast<bool>(std::function<void()>{})",
    "std::optional<int>{}.has_value()",
    "std::optional<int>{}.value()",
    "std::map<int,int>{}.size()",
    "std::map<int,int>{}.insert(std::make_pair(1,2))",
    # destructor: noexcept theo mac dinh
    "std::declval<std::vector<int>&>().~vector()",
]

def _cstr(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


E1_SRC = r"""
#include <cstdio>
#include <functional>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <utility>
#include <vector>

template <class F>
void row(const char* name, F f) {
    std::printf("%-56s %s\n", name, f() ? "noexcept" : "CO THE NEM");
}

int main() {
@@ROWS@@
    return 0;
}
""".replace("@@ROWS@@", "\n".join(
    '    row("%s", [] { return noexcept(%s); });' % (_cstr(r), r) for r in NOEXCEPT_ROWS))


def e1(compiler: str, extra: list[str], workdir: Path) -> tuple[int, int]:
    src = workdir / "noexcept_surface.cpp"
    exe = workdir / ("ns" + (".exe" if IS_WIN else ""))
    src.write_text(E1_SRC, encoding="utf-8")
    r = subprocess.run([compiler, *extra, "-std=c++20", str(src), "-o", str(exe)],
                       capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        print("  E1: khong bien dich duoc: %s" % (r.stderr or "")[-400:])
        return -1, -1
    out = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60).stdout
    rows = [l for l in out.splitlines() if l.strip()]
    ok = sum(1 for l in rows if l.rstrip().endswith("noexcept"))
    for l in rows:
        print("    " + l)
    return ok, len(rows)


# ------------------------------------------------------------------- E2

E2_MAIN = r"""
#include <cstdio>
extern "C" void frame_plain(int);
extern "C" void frame_cfi(int);
extern "C" void frame_dtor_noeh(int);
extern "C" void frame_dtor_eh(int);
int main(int argc, char** argv) {
    if (argc < 2) return 2;
    int which = argv[1][0] - '0';
    try {
        if (which == 0) frame_plain(10);
        if (which == 1) frame_cfi(11);
        if (which == 2) frame_dtor_noeh(12);
        if (which == 3) frame_dtor_eh(13);
        std::printf("returned normally\n");
    } catch (int v) {
        std::printf("caught %d\n", v);
        return 0;
    }
    return 0;
}
"""

E2_LIB = r"""
extern "C" void cxx_throw(int v) { throw v; }
"""

E2_FRAME_C = r"""
extern "C" void cxx_throw(int v);
extern "C" void @@NAME@@(int v) { cxx_throw(v); }
"""

E2_FRAME_GUARD = r"""
#include <cstdio>
struct Guard { int id; ~Guard() { std::printf("dtor %d\n", id); } };
extern "C" void cxx_throw(int v);
extern "C" void @@NAME@@(int v) { Guard g{v}; cxx_throw(v); }
"""


def e2_linux(workdir: Path) -> list[dict]:
    cxx = host_cxx()
    if not cxx:
        return []
    (workdir / "main.cpp").write_text(E2_MAIN, encoding="utf-8")
    (workdir / "lib.cpp").write_text(E2_LIB, encoding="utf-8")
    for name in ("frame_plain", "frame_cfi"):
        (workdir / (name + ".cpp")).write_text(
            E2_FRAME_C.replace("@@NAME@@", name), encoding="utf-8")
    for name in ("frame_dtor_noeh", "frame_dtor_eh"):
        (workdir / (name + ".cpp")).write_text(
            E2_FRAME_GUARD.replace("@@NAME@@", name), encoding="utf-8")

    def sh(*args):
        r = subprocess.run(list(args), capture_output=True, text=True, timeout=300,
                           cwd=str(workdir))
        if r.returncode != 0:
            raise RuntimeError("%s\n%s" % (" ".join(args), r.stderr[-500:]))
        return r

    # frame.c: hai ban, khac nhau o bang unwind
    sh(cxx, "-c", "-O1", "-fno-exceptions", "-fno-asynchronous-unwind-tables",
       "-fno-unwind-tables", "frame_plain.cpp", "-o", "frame_plain.o")
    sh(cxx, "-c", "-O1", "-fno-exceptions", "-fasynchronous-unwind-tables",
       "frame_cfi.cpp", "-o", "frame_cfi.o")
    # Guard: mot ban khong exception, mot ban co
    sh(cxx, "-c", "-O1", "-fno-exceptions", "-fasynchronous-unwind-tables",
       "frame_dtor_noeh.cpp", "-o", "guard_noeh.o")
    sh(cxx, "-c", "-O1", "frame_dtor_eh.cpp", "-o", "guard_eh.o")
    sh(cxx, "-c", "-O1", "main.cpp", "-o", "main.o")
    sh(cxx, "-c", "-O1", "lib.cpp", "-o", "lib.o")

    cases = [
        ("plain", ["main.o", "lib.o", "frame_plain.o"],
         "khong CFI, khong exception"),
        ("cfi", ["main.o", "lib.o", "frame_cfi.o"],
         "co CFI, khong landing pad"),
        ("dtor_noeh", ["main.o", "lib.o", "guard_noeh.o"],
         "co CFI, co local can drop, -fno-exceptions"),
        ("dtor_eh", ["main.o", "lib.o", "guard_eh.o"],
         "co CFI, co local can drop, co exception"),
    ]
    # Mot exe, bon duong: moi object dinh nghia dung mot frame, va chung duoc
    # link canh nhau — khac nhau chi o co/khong bang unwind va landing pad.
    exe = workdir / "e2"
    try:
        sh(cxx, "main.o", "lib.o", "frame_plain.o", "frame_cfi.o",
           "guard_noeh.o", "guard_eh.o", "-o", str(exe))
    except RuntimeError as exc:
        return [{"case": name, "desc": desc, "exit": None, "stdout": "",
                 "stderr": str(exc)[-300:], "dtor": None} for name, _, desc in cases]

    out = []
    for i, (name, objs, desc) in enumerate(cases):
        try:
            r = subprocess.run([str(exe), str(i)], capture_output=True, text=True,
                               timeout=30, cwd=str(workdir))
            code, so, se = r.returncode, r.stdout, r.stderr
        except subprocess.TimeoutExpired:
            code, so, se = "timeout", "", ""
        out.append({"case": name, "desc": desc, "exit": code, "stdout": so.strip(),
                    "stderr": se.strip()[-200:],
                    "dtor": ("dtor 1" in so) if name.startswith("dtor") else None})
    return out


def e2_windows(workdir: Path, cxx: str) -> list[dict]:
    """Cung bon bien the, nhung tren MSVC target.

    Diem do rieng cua Win64: bang unwind KHONG tat duoc. `-fno-asynchronous-
    unwind-tables -fno-unwind-tables` van de lai `.pdata` vi x64 COFF bat buoc
    co, nen `plain` van bi bat. Do la khac biet so voi Itanium, va no co nghia:
    tren Windows khong co "tuong khong co bang unwind" de dung.
    """
    (workdir / "main.cpp").write_text(E2_MAIN, encoding="utf-8")
    (workdir / "lib.cpp").write_text(E2_LIB, encoding="utf-8")
    for name in ("frame_plain", "frame_cfi"):
        (workdir / (name + ".cpp")).write_text(
            E2_FRAME_C.replace("@@NAME@@", name), encoding="utf-8")
    for name in ("frame_dtor_noeh", "frame_dtor_eh"):
        (workdir / (name + ".cpp")).write_text(
            E2_FRAME_GUARD.replace("@@NAME@@", name), encoding="utf-8")

    def sh(*args):
        r = subprocess.run(list(args), capture_output=True, text=True, timeout=300,
                           cwd=str(workdir))
        if r.returncode != 0:
            raise RuntimeError("%s\n%s" % (" ".join(args), r.stderr[-400:]))
        return r

    sh(cxx, "-c", "-O1", "main.cpp", "-o", "main.o")
    sh(cxx, "-c", "-O1", "lib.cpp", "-o", "lib.o")
    sh(cxx, "-c", "-O1", "-fno-exceptions", "-fno-asynchronous-unwind-tables",
       "-fno-unwind-tables", "frame_plain.cpp", "-o", "frame_plain.o")
    sh(cxx, "-c", "-O1", "-fno-exceptions", "frame_cfi.cpp", "-o", "frame_cfi.o")
    sh(cxx, "-c", "-O1", "-fno-exceptions", "frame_dtor_noeh.cpp", "-o", "guard_noeh.o")
    sh(cxx, "-c", "-O1", "frame_dtor_eh.cpp", "-o", "guard_eh.o")
    exe = workdir / "e2.exe"
    sh(cxx, "main.o", "lib.o", "frame_plain.o", "frame_cfi.o",
       "guard_noeh.o", "guard_eh.o", "-o", str(exe))
    names = ["plain", "cfi", "dtor_noeh", "dtor_eh"]
    out = []
    for i, name in enumerate(names):
        r = subprocess.run([str(exe), str(i)], capture_output=True, text=True,
                           timeout=30, cwd=str(workdir))
        out.append({"case": name, "desc": "", "exit": r.returncode,
                    "stdout": r.stdout.strip(), "stderr": r.stderr.strip()[-150:],
                    "dtor": ("dtor 1" in r.stdout) if name.startswith("dtor") else None})
    return out


# ------------------------------------------------------------------- E3

E3_SRC = r"""
extern void may_throw();
void plain_call() { may_throw(); }
void guarded() { try { may_throw(); } catch (...) {} }
void cleanup_only() { try { may_throw(); } catch (...) { throw; } }
"""


def e3(compiler: str, extra: list[str], workdir: Path) -> dict:
    src = workdir / "eh_shape.cpp"
    ir = workdir / "eh_shape.ll"
    src.write_text(E3_SRC, encoding="utf-8")
    r = subprocess.run([compiler, *extra, "-std=c++17", "-S", "-emit-llvm", "-O1",
                        str(src), "-o", str(ir)], capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        print("  E3: khong sinh duoc IR: %s" % (r.stderr or "")[-300:])
        return {}
    text = ir.read_text(encoding="utf-8", errors="replace")
    facts = {
        "invoke": len(re.findall(r"\binvoke\b", text)),
        "landingpad": len(re.findall(r"\blandingpad\b", text)),
        "catchswitch": len(re.findall(r"\bcatchswitch\b", text)),
        "personality": len(re.findall(r"\bpersonality\b", text)),
        "uwtable_funcs": 0,
        "gcc_except_table": "gcc_except_table" in text,
    }
    facts["uwtable_funcs"] = len(re.findall(r"; Function Attrs:.*\buwtable\b", text))
    facts["funcs"] = len(re.findall(r"^define ", text, re.M))
    return facts


# ------------------------------------------------------------------ driver

def main() -> int:
    checks = []

    def check(name, ok, note):
        checks.append((name, ok, note))
        print("  %-14s %s  %s" % (name, "DAT" if ok else "HONG", note))

    with tempfile.TemporaryDirectory(prefix="iris_eh_") as td:
        tmp = Path(td)

        print("E1 — be mat std thuc su noexcept")
        if IS_WIN:
            c = clang()
            if c:
                ok, n = e1(c, ["-fno-exceptions"], tmp)
                check("E1", ok >= 0, "%d/%d noexcept (MSVC STL)" % (ok, n))
            else:
                check("E1", False, "khong co clang++")
        else:
            c = host_cxx()
            ok, n = e1(c, ["-fno-exceptions"], tmp) if c else (-1, -1)
            check("E1", ok >= 0, "%d/%d noexcept (libstdc++)" % (ok, n))

        print("E3 — hinh dang IR")
        if IS_WIN:
            c = clang()
            facts = e3(c, ["--target=x86_64-pc-windows-msvc"] if c else [], tmp) if c else {}
        else:
            c = clang() or shutil.which("clang++")
            facts = e3(c, [], tmp) if c else {}
        if facts:
            print("    %s" % facts)
            if IS_WIN:
                ok = facts["invoke"] >= 2 and facts["catchswitch"] >= 1
                note = "invoke=%d catchswitch=%d personality=%d (MSVC funclet)" % (
                    facts["invoke"], facts["catchswitch"], facts["personality"])
            else:
                ok = facts["invoke"] >= 2 and facts["landingpad"] >= 2 and facts["personality"] >= 1
                note = "invoke=%d landingpad=%d personality=%d uwtable=%d/%d" % (
                    facts["invoke"], facts["landingpad"], facts["personality"],
                    facts["uwtable_funcs"], facts["funcs"])
            check("E3", ok, note)
        else:
            check("E3", False, "khong do duoc")

        print("E2 — nem xuyen khung kieu Vyn")
        e2_cases = []
        if IS_WIN:
            c = clang()
            if c:
                e2_cases = e2_windows(tmp, c)
        else:
            e2_cases = e2_linux(tmp)
        for c in e2_cases:
            print("    %-10s exit=%-5s stdout=%-18r stderr=%r"
                  % (c["case"], c["exit"], c["stdout"][:60], c["stderr"][:80]))

    if e2_cases:
        by = {c["case"]: c for c in e2_cases}
        plain = by.get("plain", {})
        cfi = by.get("cfi", {})
        noeh = by.get("dtor_noeh", {})
        eh = by.get("dtor_eh", {})
        if IS_WIN:
            # Win64: khong tat duoc .pdata, nen "plain" van bi bat — do la su that
            # cua nen, khong phai loi.
            check("E2a", "caught 10" in (plain.get("stdout") or ""),
                  "Win64: khong tat duoc unwind info -> van bat duoc")
            check("E2b", "caught 11" in (cfi.get("stdout") or ""),
                  "co unwind info -> bat duoc")
        else:
            check("E2a", plain.get("exit") not in (0, None)
                  and "caught" not in (plain.get("stdout") or ""),
                  "khong CFI -> terminate (exit %s)" % plain.get("exit"))
            check("E2b", "caught 11" in (cfi.get("stdout") or ""),
                  "co CFI -> C++ bat duoc")
        check("E2c", noeh.get("dtor") is False and "caught 12" in (noeh.get("stdout") or ""),
              "-fno-exceptions -> dtor KHONG chay (drop glue bi bo qua)")
        check("E2d", eh.get("dtor") is True and "caught 13" in (eh.get("stdout") or ""),
              "co exception -> dtor chay")

    ok = all(c[1] for c in checks) and len(checks) >= 5
    print()
    print("exception: %d/%d dat" % (sum(1 for c in checks if c[1]), len(checks)))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
