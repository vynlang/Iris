"""G9 phia MSVC: ODR/COMDAT that bang cl.exe + link.exe.

Cau hoi: hai TU cung instantiate `tmax<long>` thi linker MSVC gop lam mot (COMDAT)
hay bao trung symbol?

Bang chung phai la HANG SO THAT, khong phai regex de dai:
  - symbol nao nam o section nao
  - section do co `selection 2 (pick any)`  <=>  COMDAT  (Itanium: `linkonce_odr`+`comdat`)
  - ham thuong (khong template) co `selection 1 (pick no duplicates)`  <=> doi chieu

BA LOI PHEP DO da mac, giu lai:
  1. Regex `\\?` khop MOI symbol MSVC => `weak=True` vo nghia (moi symbol deu co `?`).
  2. `_odr2.py` chi ghep symbol voi section khi section header DUOC IN RA truoc symbol;
     dumpbin in nguoc (section header o tren, symbol o duoi) nen buoc doc dau tien
     chi thay symbol => tuong la "thuong". Nay doc theo THU TU dong that.
  3. `t.exe` khong chay duoc voi `cmd /c` (khong tim trong CWD) => phai dung
     duong dan tuyet doi hoac `.\\t.exe`.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

VSROOT = Path(r"D:\Program Files\Microsoft Visual Studio\18\Community")
VCVARS = VSROOT / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"

HDR = "template <class T> T tmax(T a, T b) { return a > b ? a : b; }\n"
A = HDR + "long plainf(long a) { return a; }\nlong fa(long a, long b) { return tmax<long>(a, b) + plainf(1); }\n"
B = HDR + "long fb(long a, long b) { return tmax<long>(a, b); }\n"
MAIN = ("#include <cstdio>\nlong fa(long, long); long fb(long, long);\n"
        "int main() { std::printf(\"%ld\\n\", fa(1, 2) + fb(3, 4)); return 0; }\n")


def run(cmd: str, cwd: Path) -> tuple[int, str]:
    bat = tempfile.NamedTemporaryFile("w", suffix=".bat", delete=False, encoding="utf-8")
    bat.write('@call "%s" >nul 2>&1\n@echo OFF\n%s\nexit /b %%ERRORLEVEL%%\n' % (VCVARS, cmd))
    bat.close()
    r = subprocess.run(["cmd", "/c", bat.name], cwd=str(cwd), capture_output=True, text=True)
    os.unlink(bat.name)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def parse_symbols(text: str) -> dict:
    """Tra ve {symbol: 'selection 2 (pick any)' | ...} theo thu tu dong that."""
    out = {}
    order = []          # thu tu section xuat hien
    sel = {}
    for line in text.splitlines():
        s = line.strip()
        m = re.match(r"Section length.*?selection\s+(\d)\s*\(([^)]*)\)", s)
        if m:
            sel[order[-1]] = (m.group(1), m.group(2))
            continue
        m = re.match(r"^([0-9A-F]{3})\s+[0-9A-F]{8}\s+(SECT\d+)\s+notype(\s+\(\))?\s+\w+\s+\|\s+(\S+)", s)
        if m:
            sect, name = m.group(2), m.group(4)
            if sect not in order:
                order.append(sect)
            out[name] = (sect, sel.get(sect))
    return out


def main() -> int:
    if not VCVARS.exists():
        print("KHONG DO DUOC: khong co vcvars64.bat")
        return 1
    d = Path(tempfile.mkdtemp(prefix="iris-odr-msvc-"))
    try:
        (d / "a.cpp").write_text(A, encoding="utf-8")
        (d / "b.cpp").write_text(B, encoding="utf-8")
        (d / "m.cpp").write_text(MAIN, encoding="utf-8")

        rc, out = run("cl /nologo /c /EHsc /O2 a.cpp b.cpp m.cpp", d)
        print("--- bien dich: rc=%d" % rc)
        if rc != 0:
            print(out.strip()[:500])
            return 1
        rc, ver = run("cl /nologo /Bv 2>&1 | findstr /C:\"Version\"", d)
        m = re.search(r"Version\s+([\d.]+)", ver)
        print("    cl %s" % (m.group(1) if m else "?"))

        rc, sym = run("dumpbin /symbols a.obj", d)
        table = parse_symbols(sym)
        rows = {k: v for k, v in table.items() if "tmax" in k.lower() or "plainf" in k.lower()}
        print("\n--- symbol trong a.obj")
        for name, (sect, s) in rows.items():
            kind = "COMDAT (pick any)" if s and s[0] == "2" else "thuong (pick no dup)" if s else "?"
            print("    %-30s %-6s %s" % (name[:30], sect, kind))

        # link THAT hai TU cung instantiate
        rc, out = run("link /nologo a.obj b.obj m.obj /out:t.exe /subsystem:console", d)
        dup = "LNK2005" in out
        exe = d / "t.exe"
        print("\n--- link: rc=%d  LNK2005(trung)=%s  exe=%s" % (rc, dup, exe.exists()))

        # chay THAT (duong dan tuyet doi — `cmd /c t.exe` khong tim trong CWD)
        # KIEM CHUNG SO MONG DOI theo dung nguon da viet:
        #   fa = tmax<long>(1,2) + plainf(1) = 2 + 1 = 3
        #   fb = tmax<long>(3,4)             = 4
        #   main in fa + fb = 7
        # (Hai lan tinh sai truoc do: lan 1 viet cung '6' quen plainf(1);
        #  lan 2 viet max(1,2)+max(3,4) — van quen plainf(1). Exe in '7' dung.)
        EXPECT = str((max(1, 2) + 1) + max(3, 4))
        runok, stdout = False, ""
        if exe.exists():
            rc2, o2 = run('"%s"' % exe, d)
            runok = rc2 == 0 and o2.strip() == EXPECT
            stdout = o2.strip()[:20]
            print("--- chay: rc=%d out=%r (mong doi %r)" % (rc2, stdout, EXPECT))

        t_sym = [k for k in rows if "?" in k and "tmax" in k.lower()]
        tsel = rows[t_sym[0]][1] if t_sym else None
        p_sym = [k for k in rows if "plainf" in k.lower()]
        psel = rows[p_sym[0]][1] if p_sym else None

        items = [
            ("MSVC-A", bool(t_sym), "dumpbin thay symbol template `%s`" % (t_sym[0][:28] if t_sym else "-")),
            ("MSVC-B", tsel is not None and tsel[0] == "2",
             "template o section COMDAT: `selection %s (%s)` — giong `comdat` cua Itanium"
             % (tsel if tsel else ("?", "?"))),
            ("MSVC-C", psel is not None and psel[0] == "1",
             "ham thuong `plainf` KHONG COMDAT: `selection %s (%s)` — doi chung, chung minh "
             "khong phai moi section deu 'pick any'" % (psel if psel else ("?", "?"))),
            ("MSVC-D", exe.exists() and not dup,
             "link HAI TU cung instantiate `tmax<long>`: OK, khong LNK2005"),
            ("MSVC-E", runok, "exe chay dung, in ra %r (khong chi link xong)" % EXPECT),
        ]
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print()
    for cid, ok, note in items:
        print("  %-7s %-4s %s" % (cid, "DAT" if ok else "HONG", note))
    g = sum(1 for _, ok, _ in items if ok)
    print("\nodr_msvc: %d/%d dat" % (g, len(items)))
    return 0 if g == len(items) else 1


if __name__ == "__main__":
    sys.exit(main())
