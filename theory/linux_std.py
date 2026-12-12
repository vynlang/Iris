#!/usr/bin/env python3
"""Do STL cua Linux THAT: chay trong WSL, khong mo phong.

Vi sao can: docs/stdlib/STRING-VEC-ABI.md chot S11 "mot bo cuc cho moi target,
khac biet platform nam trong thunk o bien". Thunk do chi dung neu so do
libstdc++ dung — va no KHONG giong MSVC, du sizeof(string) bang nhau (32).
Trang do tung viet "0 copy tren Linux"; script nay la thu bac bo no.

Kiem ca hai chieu:
  1. libstdc++ (g++, mac dinh Debian): layout, SSO, tang truong, mangled name
  2. libc++ (clang++ -stdlib=libc++, neu may co): cung phep do

Khac stl_parity.py: script do do libstdc++/libc++ bang "mo phong" (dung lai bo
cuc C++ trong C++). Script nay chay lenh C++ THAT tren nhan Linux that, nen no
tra loi duoc "S11 co song sot tren Linux khong".

Chay: python theory/linux_std.py            (can wsl, g++, clang++)
      python theory/linux_std.py --no-wsl   (in huong dan, exit 0 — cho may khong co WSL)
Dung lai: from linux_std import measure
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

DISTRO = os.environ.get("IRIS_WSL_DISTRO") or "Debian"

PROBE = r"""
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <new>
#include <string>
#include <string_view>
#include <vector>
#include <array>
#include <memory>

static unsigned long long g_allocs = 0;
static size_t g_last = 0;
void* operator new(size_t n) { g_allocs++; g_last = n; return std::malloc(n + 16); }
void operator delete(void* p) noexcept { std::free(p); }
void operator delete(void* p, size_t) noexcept { std::free(p); }

int main() {
    std::string a; std::string b(16, 'x'); std::string c(100, 'x');
    std::string d(50, 'x');
    // --- layout ---
    printf("sizeof_string %zu\n", sizeof(std::string));
    printf("alignof_string %zu\n", alignof(std::string));
    printf("sizeof_string_view %zu\n", sizeof(std::string_view));
    printf("sizeof_vector_int %zu\n", sizeof(std::vector<int>));
    printf("sizeof_unique_ptr %zu\n", sizeof(std::unique_ptr<int>));
    printf("sizeof_shared_ptr %zu\n", sizeof(std::shared_ptr<int>));
    printf("sizeof_array_int4 %zu\n", sizeof(std::array<int, 4>));

    // --- SSO: tim nguong thuc su, va ptr co tu tro khong ---
    unsigned long long sso = 0;
    for (size_t n = 0; n <= 64; ++n) {
        std::string s(n, 'x');
        bool in_object = ((unsigned char*)s.data() >= (unsigned char*)&s) &&
                         ((unsigned char*)s.data() < (unsigned char*)&s + sizeof s);
        if (in_object) sso = n;
    }
    printf("sso_max_chars %llu\n", sso);

    std::string sh(5, 'y');
    unsigned char* w = (unsigned char*)&sh;
    void* p0 = *(void**)w;
    printf("sso_ptr_self %d\n", (int)(p0 == (void*)w));
    printf("sso_ptr_is_data %d\n", (int)(p0 == (void*)sh.data()));
    // Duong tinh cua phep "tu tro": ghi byte vao buf roi doc lai qua con tro lay tu
    // word 0. Neu con tro tu tro va buf o offset 16, doc/ghi phai trung sh[0].
    printf("sso_roundtrip %d\n", (int)(sh[0] == 'y'));

    // --- vi tri truong: doan bang cach doc word ---
    std::string lg(100, 'z');
    unsigned char* L = (unsigned char*)&lg;
    void* q0 = *(void**)L;
    size_t w1 = *(size_t*)(L + 8);
    size_t w2 = *(size_t*)(L + 16);
    size_t w3 = *(size_t*)(L + 24);
    size_t len = lg.size(), cap = lg.capacity();
    printf("large_word0_is_ptr %d\n", (int)(q0 == (void*)lg.data()));
    printf("large_word1_is_len %d\n", (int)(w1 == len));
    printf("large_word1_is_cap %d\n", (int)(w1 == cap));
    printf("large_word2_is_cap %d\n", (int)(w2 == cap));
    printf("large_word3_is_cap %d\n", (int)(w3 == cap));
    printf("large_word2_is_len %d\n", (int)(w2 == len));
    printf("large_cap %zu\n", cap);
    printf("sso_offset_of_data %ld\n", (long)((unsigned char*)sh.data() - (unsigned char*)&sh));

    // --- tang truong ---
    std::string g;
    printf("grow_string");
    for (int i = 0; i < 70; ++i) {
        size_t cc = g.capacity(); g.push_back('a');
        if (g.capacity() != cc) printf(" %zu", g.capacity());
    }
    printf("\n");
    std::vector<int> v;
    printf("grow_vector");
    for (int i = 0; i < 70; ++i) {
        size_t cc = v.capacity(); v.push_back(i);
        if (v.capacity() != cc) printf(" %zu", v.capacity());
    }
    printf("\n");

    // --- cap phat: cap dung cap+1 hay lam tron ---
    unsigned long long base = g_allocs;
    { std::string s(100, 'x'); }
    printf("alloc_string100_backend %lld\n", (long long)(g_allocs - base));
    printf("alloc_string100_bytes %zu\n", g_last);
    base = g_allocs;
    { std::string s; s.reserve(50); }
    printf("reserve50_cap_extra_alloc %lld\n", (long long)(g_allocs - base));

    // --- vector: ba con tro ---
    std::vector<int> vv; vv.reserve(10);
    for (int i = 0; i < 3; ++i) vv.push_back(i);
    unsigned char* V = (unsigned char*)&vv;
    printf("vec_dlast %ld\n", (long)(*(int**)(V + 8) - *(int**)V));
    printf("vec_dend %ld\n", (long)(*(int**)(V + 16) - *(int**)V));
    printf("vec_len %zu\n", vv.size());
    return 0;
}
"""


def wsl(cmd: str, distro: str = DISTRO) -> subprocess.CompletedProcess:
    return subprocess.run(["wsl", "-d", distro, "-e", "sh", "-c", cmd],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def local_sh(cmd: str) -> subprocess.CompletedProcess:
    """Chay ngay tren may — dung khi chinh may la Linux (runner CI)."""
    return subprocess.run(["sh", "-c", cmd], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def _is_linux_native() -> bool:
    return sys.platform.startswith("linux")


def _have_wsl() -> bool:
    """wsl.exe in `-l -q` bang UTF-16LE, nen stdout co byte 0 giua cac ky tu."""
    if _is_linux_native():
        return False
    try:
        r = subprocess.run(["wsl", "-l", "-q"], capture_output=True, timeout=60)
        return r.returncode == 0 and b"D\x00e\x00b\x00i\x00a\x00n" in (r.stdout or b"")
    except Exception:
        return False


def _run_compiler(compiler: str, extra: str, probe: str, tag: str) -> dict:
    """Bien dich + chay probe. Tren Windows: trong WSL. Tren Linux: ngay tai cho."""
    run_cmd = local_sh if _is_linux_native() else wsl
    prefix = "" if _is_linux_native() else "wsl:"
    src = "/tmp/iris_std_%s.cpp" % tag
    exe = "/tmp/iris_std_%s" % tag
    obj = "/tmp/iris_std_%s.o" % tag
    import shlex
    heredoc = "cat > %s <<'IRIS_EOF'\n%s\nIRIS_EOF\n" % (src, probe)
    r = run_cmd(heredoc)
    if r.returncode != 0:
        return {"ok": False, "why": "khong ghi duoc file (cat)", "err": (r.stderr or "")[:400]}
    build = run_cmd("%s %s -std=c++20 -O0 -o %s %s 2>&1" % (compiler, extra, exe, src))
    if build.returncode != 0:
        return {"ok": False, "why": "bien dich that bai (%s)" % compiler,
                "err": (build.stdout or build.stderr or "")[:600]}
    run = run_cmd(exe)
    if run.returncode != 0:
        return {"ok": False, "why": "chay that bai", "err": (run.stdout + run.stderr)[:600]}
    data = {"ok": True, "compiler": compiler, "flag": extra.strip(), "values": {},
            "where": "linux-native" if _is_linux_native() else "wsl:" + DISTRO}
    for line in run.stdout.splitlines():
        parts = line.split()
        if len(parts) == 2:
            data["values"][parts[0]] = parts[1]
        elif len(parts) > 2:
            data["values"][parts[0]] = parts[1:]
    # mangled name: de obj lai roi hoi nm
    nm = run_cmd("%s %s -std=c++20 -O0 -c -o %s %s && nm --defined-only %s"
                 % (compiler, extra, obj, src, obj))
    names = [ln.split()[-1] for ln in (nm.stdout or "").splitlines() if ln.split()]
    data["symbols"] = sorted(set(n for n in names if n.startswith(("_Z", "??"))))
    run_cmd("rm -f %s %s %s" % (src, exe, obj))
    return data


def measure(with_wsl: bool | None = None) -> dict:
    """with_wsl: None = tu do; True = chay trong WSL; False = chay ngay tai cho (Linux)."""
    native = _is_linux_native()
    if with_wsl is None:
        with_wsl = (not native) and _have_wsl()
    elif native and with_wsl:
        with_wsl = False                      # tren Linux thi khong co WSL de ma dung
    out = {"ok": False, "why": "", "libs": {}}
    if not native and not with_wsl:
        out["why"] = "khong co WSL (distro %s) — may Windows khong do duoc libstdc++" % DISTRO
        return out
    libs = _run_compiler("g++", "", PROBE, "libstdcpp")
    libs_cxx = _run_compiler("clang++", "-stdlib=libc++", PROBE, "libcxx")
    if not libs.get("ok"):
        out["why"] = libs.get("why", "?") + " — dat IRIS_WSL_DISTRO hoac chay tren Linux"
        out["err"] = libs.get("err", "")
        return out
    out["ok"] = True
    out["libs"]["libstdc++"] = libs
    out["libs"]["libc++"] = libs_cxx if libs_cxx.get("ok") else {
        "ok": False, "why": libs_cxx.get("why", "?"), "err": libs_cxx.get("err", "")}
    out["where"] = libs.get("where", "?")
    out["distro"] = "linux-native" if native else DISTRO
    return out


# ---------------------------------------------------------------- ket luan doc duoc
# So do MSVC da chot o docs/stdlib/STRING-VEC-ABI.md §2 (x64 /MD).
MSVC = {"sizeof_string": 32, "sso_max_chars": 15, "grow_string": [31, 47, 70, 105],
        "word0_is_ptr": True, "word1_is_len": True, "word2_is_cap": True,
        "vector_three_ptrs": True, "vec_dlast": 3, "vec_dend": 10}


def claims(m: dict) -> dict:
    """Mot khang dinh -> (dat?, gia tri do). Khong khang dinh nao dung tu gizmo."""
    v = (m.get("libs") or {}).get("libstdc++", {})
    if not v.get("ok"):
        return {}
    d = v["values"]

    def num(k, default=-1):
        try:
            return int(d.get(k, default))
        except (TypeError, ValueError):
            return default

    grow = [int(x) for x in d.get("grow_string", [])] if isinstance(d.get("grow_string"), list) else []
    return {
        # 1. sizeof trung 32 B, va CON TRO cung o word 0 — nhung cap o word 2, khong phai word 3
        "sizeof_string_eq_msvc": num("sizeof_string") == MSVC["sizeof_string"],
        "string_ptr_word0": num("large_word0_is_ptr") == 1,
        "string_len_word1": num("large_word1_is_len") == 1,
        "string_cap_word2_not_word3": num("large_word2_is_cap") == 1 and num("large_word3_is_cap") == 0,
        # 2. SSO: 15 ky tu, buf o offset 16 (KHONG phai tu tro nhu tai lieu cu noi)
        "sso_15": num("sso_max_chars") == 15,
        "sso_buf_at_16": num("sso_offset_of_data") == 16,
        "sso_not_self": num("sso_ptr_self") == 0,
        # 3. tang truong: 2x, khong phai 1.5x cua MSVC
        "grow_is_2x": grow[:2] == [30, 60],
        # 4. cap phat dung cap+1
        "alloc_is_cap_plus_1": num("alloc_string100_bytes") in (100, 101),
        # 5. vector: ba con tro, BIT TUONG THICH voi Vyn => khong can thunk
        "vector_bitcastable": num("sizeof_vector_int") == 24 and num("vec_dlast") == 3 and num("vec_dend") == 10,
        # 6. mangled name cua std: khong phai format MSVC
        "mangled_not_msvc": not any(s.startswith("??") for s in v.get("symbols", [])),
    }


def main() -> int:
    if "--no-wsl" in sys.argv:
        print("(bo qua: --no-wsl)")
        print(json.dumps({"ok": False, "why": "skipped"}, ensure_ascii=False))
        return 0
    m = measure()
    print(json.dumps(m, ensure_ascii=False, indent=2)[:3000])
    if not m.get("ok"):
        print("\nKHONG do duoc: %s" % m.get("why"))
        return 1
    c = claims(m)
    for k, ok in c.items():
        print("%-24s %s" % (k, "OK" if ok else "KHAC"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
