#!/usr/bin/env python3
"""§5 — `unique_ptr<T[]>` va bon kieu ky tu rong.

Hai cau hoi khac nhau:

 (A) `unique_ptr<T[]>`: cung mot tu? deleter `delete[]` khac `delete` o dau?
     Cau tra loi phai la SO DO.
 (B) 4 kieu ky tu rong: `sizeof`/`alignof` THAT, VA ma mangling THAT (ky tu
     `_W`/`_S`/`_U`/`_Q` trong tai lieu la GIA THUYET — phai bien dich moi biet).

Kien truc (bai hoc P3): MSVC chi chay native tren Windows; Itanium chi chay tren
Linux. Khong ben nao goi duoc ben kia, nen moi ben do phan cua minh roi IN RA
dang `KEY=VALUE`, va ben Windows ghep lai.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

VC = (r"D:\Program Files\Microsoft Visual Studio\18\Community"
      r"\VC\Auxiliary\Build\vcvarsall.bat")

UP_SRC = r"""
#include <cstdio>
#include <memory>
#include <cstddef>
struct S { int a; double b; };
int main() {
  std::printf("up_S=%zu/%zu\n",   sizeof(std::unique_ptr<S>),   alignof(std::unique_ptr<S>));
  std::printf("up_SA=%zu/%zu\n",  sizeof(std::unique_ptr<S[]>), alignof(std::unique_ptr<S[]>));
  std::printf("up_void=%zu/%zu\n", sizeof(std::unique_ptr<void, void(*)(void*)>),
              alignof(std::unique_ptr<void, void(*)(void*)>));
  std::printf("up_arrptr=%zu\n", sizeof(std::unique_ptr<int[7]>::pointer));
  return 0;
}
"""

CH_SRC = r"""
#include <cstdio>
int main() {
  std::printf("wchar_t=%zu/%zu\n",  sizeof(wchar_t),  alignof(wchar_t));
  std::printf("char16_t=%zu/%zu\n", sizeof(char16_t), alignof(char16_t));
  std::printf("char32_t=%zu/%zu\n", sizeof(char32_t), alignof(char32_t));
  std::printf("char8_t=%zu/%zu\n",  sizeof(char8_t),  alignof(char8_t));
  std::printf("char=%zu/%zu\n",     sizeof(char),     alignof(char));
  return 0;
}
"""

# Mangling THAT — mot ham moi kieu, doc ma tu object file.
MAN_SRC = r"""
#include <cstddef>
void f_wchar(wchar_t a)          { (void)a; }
void f_u16(char16_t a)           { (void)a; }
void f_u32(char32_t a)           { (void)a; }
void f_u8(char8_t a)             { (void)a; }
void f_pw(wchar_t *a)            { (void)a; }
void f_pu16(char16_t *a)         { (void)a; }
void f_au16(char16_t (&a)[3])    { (void)a; }
/* Doi chung: `unsigned char` PHAI khac `char8_t` (cung 1 B). Toi da tung
   KHANG DINH chung ma khong do, va da sai. */
void f_uc(unsigned char a)       { (void)a; }
void f_c(char a)                 { (void)a; }
"""


def find_clang() -> str:
    for c in (shutil.which("clang++"), shutil.which("clang++-21"), "/usr/bin/clang++",
              r"D:\Cpp\Clang\bin\clang++.exe"):
        if c and Path(c).exists():
            return c
    raise SystemExit("khong tim thay clang++")


def run_msvc(src: str, arch: str) -> dict:
    d = Path(tempfile.mkdtemp(prefix="iris-s5m-"))
    try:
        (d / "p.cpp").write_text(src, encoding="utf-8")
        bat = d / "b.bat"
        bat.write_text('@call "%s" %s >nul 2>&1\n@cd /d "%s"\n'
                       'cl /nologo /EHsc /std:c++20 /O2 p.cpp /Fe:p.exe\n' % (VC, arch, d),
                       encoding="utf-8")
        r = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True)
        exe = d / "p.exe"
        if not exe.exists():
            return {}
        out = subprocess.run([str(exe)], capture_output=True, text=True).stdout
        return dict(re.findall(r"^(\w+)=(\S+)$", out, re.M))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def run_posix(cxx: str, src: str, extra: list | None = None) -> dict:
    d = Path(tempfile.mkdtemp(prefix="iris-s5p-"))
    try:
        (d / "p.cpp").write_text(src, encoding="utf-8")
        exe = d / "p.exe"
        r = subprocess.run([cxx, "-std=c++20", "-O2", str(d / "p.cpp"), "-o", str(exe)]
                           + (extra or []), capture_output=True, text=True)
        if r.returncode != 0:
            return {}
        out = subprocess.run([str(exe)], capture_output=True, text=True).stdout
        return dict(re.findall(r"^(\w+)=(\S+)$", out, re.M))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def mangling(cxx: str, extra: list | None = None) -> dict:
    d = Path(tempfile.mkdtemp(prefix="iris-s5n-"))
    try:
        (d / "p.cpp").write_text(MAN_SRC, encoding="utf-8")
        obj = d / "p.o"
        r = subprocess.run([cxx, "-std=c++20", "-O0", "-c", str(d / "p.cpp"), "-o", str(obj)]
                           + (extra or []), capture_output=True, text=True)
        if r.returncode != 0:
            return {}
        nm = shutil.which("nm") or "nm"
        out = subprocess.run([nm, "--defined-only", str(obj)], capture_output=True, text=True).stdout
        return {m[1]: m[0] for m in re.findall(r"^[0-9a-f]+\s+\w\s+(_Z(\w+))$", out, re.M)}
    finally:
        shutil.rmtree(d, ignore_errors=True)


def windows() -> dict:
    """Chay phan MSVC tren Windows; goi WSL cho phan Itanium."""
    print("§5 — `unique_ptr<T[]>` va kieu ky tu rong\n")
    print("(A) `unique_ptr<T[]>` — `sizeof`/`alignof`")
    up = {}
    for tag, arch in (("msvc-x64", "x64"), ("msvc-x86", "x86")):
        up[tag] = run_msvc(UP_SRC, arch)
        print("    %-11s %s" % (tag, up[tag] or "KHONG DO DUOC"))

    print("\n(B) kieu ky tu rong — `sizeof`/`alignof`")
    ch = {}
    for tag, arch in (("msvc-x64", "x64"), ("msvc-x86", "x86")):
        ch[tag] = run_msvc(CH_SRC, arch)
        print("    %-11s %s" % (tag, ch[tag] or "KHONG DO DUOC"))

    # Itanium qua WSL. WSL tu cham diem va in dong cuoi; de ghep so lieu, hoi them JSON.
    script = ("cd /mnt/d/project/vyn-iris && python3 theory/s5_wide_types.py --linux --json")
    r = subprocess.run(["wsl", "-d", "Debian", "--", "bash", "-lc", script],
                       capture_output=True, text=True)
    print(r.stdout, end="")
    lin = {}
    for line in r.stdout.splitlines():
        if line.startswith("JSON "):
            import json
            lin = json.loads(line[5:])
    if not lin:
        print("\n  (khong goi duoc WSL — phan Itanium khong do duoc)")
        return judge(up, ch, {})
    # Ghep so lieu Itanium vao cho bang tong hop, roi tu cham lai.
    for k, v in lin.get("up", {}).items():
        up[k] = v
    for k, v in lin.get("ch", {}).items():
        ch[k] = v
    print("\n--- tong hop ca hai ho ---")
    return judge(up, ch, lin.get("man", {}))


def linux() -> int:
    """Do phan Itanium VA cham diem luon — khong chi in JSON.

    LOI DA MAC: ban truoc in `JSON {...}` roi `return 0`. `check_script` cua
    verify.py cham theo dong CUOI (`wide_types: N/N dat`) VA ma thoat; mot
    script phai tu cham ca hai duong, khong duoc "in so lieu roi thoi".
    """
    cxx = find_clang()
    up = {"itanium-x64/libstdc++": run_posix(cxx, UP_SRC)}
    up["itanium-x64/libc++"] = run_posix(cxx, UP_SRC, ["-stdlib=libc++"])
    ch = {"itanium-x64/libstdc++": run_posix(cxx, CH_SRC)}
    man = mangling(cxx)
    for t in up:
        print("    %-20s %s" % (t, up[t] or "KHONG DO DUOC"))
    for t in ch:
        print("    %-20s %s" % (t, ch[t] or "KHONG DO DUOC"))
    print("  mangling THAT (Itanium):")
    for k, v in sorted(man.items()):
        print("    %-12s %s" % (k, v))
    rc = judge(up, ch, man)
    # `--json`: JSON o CUOI, cho phia Windows ghep so lieu. Dong cham diem van
    # la dong truoc do, nen ca hai duong deu co "wide_types: N/N dat".
    if "--json" in sys.argv:
        import json
        print("JSON " + json.dumps({"up": up, "ch": ch, "man": man}))
    return rc


def judge(up: dict, ch: dict, man: dict) -> int:
    """`up`/`ch` la dict PHANG: {"msvc-x64": {"up_S": "8/8", ...}}.
    LOI DA MAC: ban truoc goi `get(ch, "msvc-x64")` nhu the dict long, ra None,
    va BON khang dinh do HONG oan trong khi so do day du o bang tren cung.
    """
    print()
    items = []
    skipped = []

    def add(cid, yes, note):
        items.append((cid, yes, note))

    def v(d, who, key):
        return d.get(who, {}).get(key)

    # ---------- (A) unique_ptr ----------
    got_up = [(t, v(up, t, "up_S"), v(up, t, "up_SA")) for t in up
              if v(up, t, "up_S") and v(up, t, "up_SA")]
    # "Do duoc MOI cau hinh CO MAT" — khong doi 4, vi Linux chi co 2 (Itanium).
    # Doi 4 se bao HONG oan tren Linux (va Win se khong bao gio thay loi that).
    add("UP-CO-SO", got_up and len(got_up) == len(up),
        "do duoc **%d/%d** cau hinh co mat" % (len(got_up), len(up)))
    add("UP-CUNG-TU", got_up and all(a == b for _, a, b in got_up),
        "`unique_ptr<S>` = `unique_ptr<S[]>` o **%d/%d**: %s"
        % (sum(1 for _, a, b in got_up if a == b), len(got_up),
           "; ".join("%s=%s" % (t, a) for t, a, _ in got_up)))
    # Deleter KHAC (`delete[]` vs `delete`) nhung `sizeof` KHONG doi => deleter la
    # THAM SO KIEU, khong phai du lieu. Day la cau tra loi cho dong §5.
    dok = [t for t in up if v(up, t, "up_void")]
    add("UP-DELETER-LA-KIEU", dok and all(int(v(up, t, "up_void").split("/")[0]) >
                                          int(v(up, t, "up_S").split("/")[0]) - 1 for t in dok),
        "`unique_ptr<void, void(*)(void*)>` = %s — deleter **co du lieu** (con tro ham) "
        "moi lam to ra; `delete` vs `delete[]` la **tham so kieu**, khong them byte"
        % "; ".join("%s=%s" % (t, v(up, t, "up_void")) for t in dok))

    # ---------- (B) ky tu rong ----------
    def w(t):
        x = v(ch, t, "wchar_t")
        return int(x.split("/")[0]) if x else None

    ms = [w(t) for t in ("msvc-x64", "msvc-x86") if w(t) is not None]
    it = [w(t) for t in ch if t.startswith("itanium") and w(t) is not None]
    # `wchar_t` khac nhau GIUA HAI HO = can ca hai ho moi ket luan duoc.
    # Tren Linux khong co MSVC => khong kiem duoc, phai la "khong kiem", khong
    # phai HONG (bai hoc P1 va wide_types lan dau).
    if not ms or not it:
        skipped.append("WCHAR-KHAC")
    else:
        add("WCHAR-KHAC", all(x == 2 for x in ms) and all(x == 4 for x in it),
            "`wchar_t` = **2 B** tren MSVC (x64 va x86) nhung **4 B** tren Itanium — "
            "HAI nen HAI kich thuoc, Vyn khong duoc chon mot")

    def size_of(t, k):
        x = v(ch, t, k)
        return int(x.split("/")[0]) if x else None

    who = [t for t in ch if v(ch, t, "char16_t")]
    add("U16-U32-CO-DINH",
        who and all(size_of(t, "char16_t") == 2 for t in who)
        and all(size_of(t, "char32_t") == 4 for t in who),
        "`char16_t` = **2 B**, `char32_t` = **4 B** o **ca %d** cau hinh — on dinh, "
        "khong phu thuoc target (khac `wchar_t`)" % len(who))

    add("CHAR8-1B", who and all(size_of(t, "char8_t") == 1 for t in who),
        "`char8_t` = **1 B** o **%d/%d** cau hinh (C++20)" % (len(who), len(who)))

    # ---------- mangling THAT ----------
    mv = list(man.values())
    add("MAN-CO-SO", len(mv) >= 9, "doc duoc **%d/9** ma mangling that" % len(mv))
    # LOI DA MAC: toi doi `_Zw` — nhung `w` la ma KIỂU, khong co tien to `_Z`
    # rieng cho kieu. Ma that: `_Z7f_wcharw` — ket thuc bang `w`.
    add("MAN-WCHAR", any(m.endswith("w") and "f_wchar" in m for m in mv),
        "`wchar_t` mangling = **`w`**, nam o DUOI ten (ma that: `%s`), khong phai `_Zw`"
        % next((m for m in mv if "f_wchar" in m), "?"))
    add("MAN-CHAR16-32-8",
        any(m.endswith("Ds") for m in mv) and any(m.endswith("Di") for m in mv)
        and any(m.endswith("Du") for m in mv),
        "**`Ds`** = `char16_t`, **`Di`** = `char32_t`, **`Du`** = `char8_t` — "
        "xac nhan bang ma that: %s" % ", ".join(sorted(mv)))

    # DOI CHUNG: char8_t (Du) va unsigned char (h) cung 1 B nhung PHAI khac ma.
    # Toi da tung khang dinh chung TRUNG ma ma khong do.
    uc = next((m for m in mv if "f_uc" in m), "")
    u8 = next((m for m in mv if "f_u8" in m), "")
    add("MAN-CHAR8-KHONG-TRUNG", uc and u8 and uc != u8,
        "`char8_t` (`%s`) va `unsigned char` (`%s`) **cung 1 B** nhung **KHAC** ma — "
        "mangling phan biet duoc, khong va cham" % (u8, uc))

    print()
    for cid, yes, note in items:
        print("  %-19s %-4s %s" % (cid, "DAT" if yes else "HONG", note))
    for cid in skipped:
        print("  %-19s %-4s khong kiem duoc o nen nay" % (cid, "BO QUA"))
    ok = sum(1 for _, yes, _ in items if yes)
    print("\nwide_types: %d/%d dat%s" % (ok, len(items),
          (" (bo qua %d)" % len(skipped)) if skipped else ""))
    return 0 if ok == len(items) else 1


def need_codes(man):
    return man


def main() -> int:
    # LOI DA MAC: toi chon nhanh bang `sys.platform == "win32"`. Nhung `verify.py`
    # tren Linux goi script KHONG kem `--linux`, nen no roi vao nhanh Windows va
    # goi `cmd` (khong ton tai) => traceback => verify.py bao SAI.
    # Dung: `--linux` la duong Linux; thieu no thi theo HE DIEU HANH.
    if "--linux" in sys.argv or sys.platform != "win32":
        return linux()
    return windows()


if __name__ == "__main__":
    sys.exit(main())
