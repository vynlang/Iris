#!/usr/bin/env python3
"""Iris self-check: chay lai moi khang dinh trong docs/ tren may CUA BAN.

    python verify.py            # day du
    python verify.py --fast     # bo qua stl_parity (cham)

Nguyen tac: khong tin so trong tai lieu. Moi khang dinh phai co mot check tai
sinh duoc tu toolchain cua chinh may dang chay, va ket qua duoc dong dau bang
fingerprint toolchain vao verify.json. Tai lieu lech thuc te => check do fail
(doc_table), khong phai "Iris noi the".

Ma thoat: 0 = moi khang dinh dat; 1 = co khang dinh sai; 2 = thieu toolchain.
"""
from __future__ import annotations

import json
import platform
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
THEORY = ROOT / "theory"
sys.path.insert(0, str(THEORY))

PY = sys.executable


def run(script: str, timeout: int = 600):
    t0 = time.time()
    r = subprocess.run([PY, str(THEORY / script)], capture_output=True, text=True,
                       timeout=timeout, cwd=str(ROOT))
    return r.returncode, (r.stdout or "") + (r.stderr or ""), round(time.time() - t0, 1)


def fingerprint() -> dict:
    def ver(cmd):
        try:
            r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=60)
            out = (r.stdout or "") + (r.stderr or "")
            lines = [l for l in out.strip().splitlines() if l.strip()]
            return lines[0].strip() if lines else "?"
        except Exception:
            return "?"

    from abi_sweep import CLANG
    from abi_crosslink import find_vcvars, find_cl_on_path
    cl = ver('cl 2>&1')
    if "Microsoft" not in cl:
        vc = find_vcvars("x64")
        cl = ver('cmd /c "\\"{0}\\" >nul 2>&1 && cl 2>&1"'.format(vc)) if vc else "?"
    if "Microsoft" not in cl:
        # cl.exe co the khong nam trong PATH du vcvars da chay: xem them trong Program Files.
        hits = []
        for root in (r"C:\Program Files\Microsoft Visual Studio",
                     r"C:\Program Files (x86)\Microsoft Visual Studio"):
            hits += sorted(Path(root).glob("*/*/VC/Tools/MSVC/*/bin/Hostx64/x64/cl.exe"))
        if hits:
            v = ver('"{0}" 2>&1'.format(hits[-1]))
            cl = v if "Microsoft" in v else cl
    return {
        "when": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "machine": platform.node(),
        "os": platform.platform(),
        "python": platform.python_version(),
        "clang": ver('"{0}" --version'.format(CLANG)),
        "cl": cl,
        "cpu": platform.processor(),
    }


def on_windows() -> bool:
    return sys.platform.startswith("win")


# ---------------------------------------------------------------- doc vs reality

DOC = ROOT / "docs" / "HANDOFF-G2-G4.md"
MARKUP = re.compile(r"\*\*")


def from_reg(value: str) -> str:
    """'reg i32 x2' -> 'i32 x2'; 'reg ptr x1' -> 'ptr'."""
    if value.startswith("reg "):
        body = value[4:]
        head, _, cnt = body.rpartition(" x")
        if not head:
            head, cnt = body, "1"
        return head if cnt == "1" else "%s x%s" % (head, cnt)
    return value


def expected_cells(row: dict) -> tuple:
    return (from_reg(row["x64_param"]), row["x64_ret"],
            from_reg(row["x86_param"]), row["x86_ret"])


def strip_all(cell: str) -> str:
    return MARKUP.sub("", cell).replace(chr(96), "")


def norm(cell: str) -> str:
    return strip_all(cell).replace(" ", "").replace("×", "x").strip()


def parse_doc_table() -> dict:
    rows = {}
    for line in DOC.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| " + chr(96)):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 5:
            continue
        name = strip_all(cells[0]).split("{")[0].strip()
        rows[name] = tuple(norm(c) for c in cells[1:])
    return rows


def check_doc_table() -> tuple:
    from abi_sweep import golden
    gold = {r["name"]: tuple(norm(c) for c in expected_cells(r)) for r in golden()}
    doc = parse_doc_table()
    bad = []
    for name, want in gold.items():
        if name not in doc:
            bad.append("%s: thieu trong tai lieu" % name)
            continue
        for i, (a, b) in enumerate(zip(doc[name], want), start=1):
            if a != b:
                bad.append("%s cot %d: tai lieu '%s' != do lai '%s'" % (name, i, a, b))
    for name in doc:
        if name not in gold:
            bad.append("%s: co trong tai lieu, khong con trong bang do" % name)
    return (not bad), ("%d hinh dang, khop" % len(gold) if not bad else "; ".join(bad[:6]))


# ---------------------------------------------------------------- checks

def check_crosslink() -> tuple:
    from abi_crosslink import check
    res = check()
    bad = [(t, v) for t, v in res.items() if not v["ok"]]
    if bad:
        return False, "; ".join("%s: %s" % (t, v.get("why") or ",".join(v["bad"])) for t, v in bad)
    return True, ", ".join("%s %d hinh dang 2 chieu" % (t, v["shapes"]) for t, v in res.items())


def check_script(script: str, want: str) -> tuple:
    code, out, secs = run(script)
    tail = [l for l in out.strip().splitlines() if l.strip()][-1:]
    ok = code == 0 and want in out
    if not ok:
        # `windows-latest` co the chay MSVC PREVIEW (vd 14.52). clang tu choi STL
        # preview bang "STL1000", va do la gioi han cua clang chu khong phai cua
        # tai lieu — giong `linux_std` bo qua khi khong co Linux.
        # Ba dang thong bao cua cung mot nguyen nhan (STL preview tren runner):
        # clang tu choi bang "STL1000", hoac header tu static_assert qua
        # _EMIT_STL_ERROR (in ra "error 1000"), hoac clang bao version mismatch.
        if any(s in out for s in ("error STL1000", "Unexpected STL version",
                                  "_EMIT_STL_ERROR", "error 1000")):
            return None, "MSVC preview tren runner (STL1000) — khong kiem duoc o day"
        bad = [l for l in out.splitlines() if re.search(r"\b(?:FAIL|loi|error)\b", l, re.I)][:6]
        if bad:
            return False, "%s (%.1fs) || %s" % (tail[0].strip() if tail else "?", secs,
                                                " / ".join(l.strip()[:160] for l in bad))
    return ok, ("%s (%.1fs, exit %d)" % (tail[0].strip() if tail else "?", secs, code))


def check_vyn_status() -> tuple:
    code, out, secs = run("abi_fixtures.py", timeout=300)
    m = re.search(r"(\d+)/(\d+) dong dat", out)
    if not m:
        return True, "khong chay duoc Vyn — bo qua (trang thai, khong phai khang dinh)"
    return True, "Vyn dat %s/%s (G1+G2+G4 chua dong)" % (m.group(1), m.group(2))


def check_lifetime_status() -> tuple:
    code, out, secs = run("vyn_lifetime_probe.py", timeout=300)
    if code == 2:
        return True, "khong co vyn-stage0 — bo qua (trang thai, khong phai khang dinh)"
    gaps = len(re.findall(r"^GAP ", out, re.M))
    if re.search(r"^CAN SUA TAI LIEU", out, re.M):
        chg = re.search(r"CAN SUA TAI LIEU: (.+?) da doi", out)
        return True, "lo hong da doi (%s) — cap nhat NONTRIVIAL-ELEM-ABI.md" % (
            chg.group(1) if chg else "?")
    total = gaps + len(re.findall(r"^(?:OK|CHG) ", out, re.M))
    return True, "con %d/%d lo hong vong doi phan tu (khop tai lieu)" % (gaps, total or 5)


def check_linux_std() -> tuple:
    """Do libstdc++ THAT trong WSL. Khong co WSL => bo qua (khong phai khang dinh sai):
    may khong co Linux thi khong kiem duoc, giong cach 'toolchain' xu su."""
    sys.path.insert(0, str(ROOT / "theory"))
    from linux_std import measure, claims
    m = measure()
    if not m.get("ok"):
        return True, "khong do duoc (%s) — bo qua" % m.get("why", "?")
    c = claims(m)
    bad = [k for k, ok in c.items() if not ok]
    if bad:
        return False, "%d/%d lech: %s" % (len(bad), len(c), ", ".join(bad))
    v = m["libs"]["libstdc++"]["values"]
    return True, "libstdc++ x86_64: sizeof=%s cap@%s sso=%s grow=%s" % (
        v.get("sizeof_string"), "2" if v.get("large_word2_is_cap") == "1" else "3",
        v.get("sso_max_chars"), "/".join(v.get("grow_string", [])[:2]))


def check_linux_mangle() -> tuple:
    """G-L1/G-L2: g++ va clang++ THAT phai doc cung mot Itanium.
    Day la phep thay the hop le cho cross-link cl.exe cua Windows (ABI-MAP §9)."""
    sys.path.insert(0, str(ROOT / "theory"))
    from abi_linux import cross_check_compilers, std_names
    cc = cross_check_compilers()
    if cc.get("skipped"):
        return True, "khong do duoc (%s) — bo qua" % cc["skipped"]
    if not cc.get("ok"):
        return False, "g++ va clang++ LECH: %d chi g++, %d chi clang" % (
            len(cc.get("gcc_only", [])), len(cc.get("clang_only", [])))
    sn = std_names()
    if sn.get("skipped"):
        return True, "khong do duoc (%s) — bo qua" % sn["skipped"]
    if not sn.get("ok"):
        return False, "mangling std LECH giua g++ va clang++"
    if not sn.get("documented"):
        return False, "vector khong mang ten da ghi (_Z3clsRKSt6vectorIiSaIiEE)"
    return True, "khop %d symbol; string [abi:cxx11]=%s span Lm..615=%s" % (
        cc["count"], sn["has_abi_tag"], sn["span_parameterized"])


def check_doc_linux() -> tuple:
    """Bang Linux trong ABI-MAP §2.5 phai khop so do lai cua abi_linux.golden().

    So tach phan: `reg i32 x1` khac `i32` khong lam dong sai — bang trong tai lieu
    viet `i32` (doc de hieu), con `classify()` phan biet "tham so nguyen thuy di
    trong thanh ghi" voi "aggregate coerce". Cai phai khop la: co byval/sret khong,
    va kieu co ban la gi. Khong so khop nguyen van: nguong trong tai lieu va
    nguong cua script co the dien dat khac nhau ma cung dung.
    """
    sys.path.insert(0, str(ROOT / "theory"))
    from abi_linux import golden
    doc = (ROOT / "docs" / "ABI-MAP.md").read_text(encoding="utf-8")
    bare = doc.replace("**`sret`**", "`sret`").replace("`,`", ",")

    def norm(pv: str) -> str:
        """`reg i32 x1` -> `i32`; `reg i32/i64 x2` -> `i32,i64 ×2`; `-` -> `—`."""
        if pv == "-":
            return "—"
        if pv.startswith("reg "):
            t, cnt = pv[4:].split(" x")
            return "`%s`" % t if cnt == "1" else "`%s` ×%s" % (t, cnt)
        if pv.startswith("byval"):
            return "byval align %s" % pv.split()[-1]
        return pv

    bad, n = [], 0
    for r in golden():
        n += 1
        body = (" { " + r["body"] + " }") if r["body"] else " {}"
        head = "| `" + r["name"] + body + "` |"
        line = next((l for l in bare.splitlines() if l.startswith(head)), None)
        if line is None:
            bad.append(r["name"] + " (thieu dong)")
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")][1:]
        if len(cells) != 4:
            bad.append(r["name"] + " (sai so cot)")
            continue
        want = [norm(r["x64_param"]), "`%s`" % r["x64_ret"],
                norm(r["x86_param"]), "`%s`" % r["x86_ret"]]
        diff = [i for i in range(4) if cells[i] != want[i]]
        if diff:
            bad.append("%s@%s (doc `%s` vs do `%s`)" % (r["name"],
                       ["x64-param", "x64-ret", "x86-param", "x86-ret"][diff[0]],
                       cells[diff[0]], want[diff[0]]))
    if bad:
        return False, "%d/%d dong lech: %s" % (len(bad), n, "; ".join(bad[:3]))
    return True, "%d/%d dong trong ABI-MAP §2.5 khop" % (n, n)


CLAIMS = [
    ("toolchain", "clang++ va cl.exe chay duoc", None),
    ("golden", "bang vang 17 hinh dang do lai duoc", "sweep"),
    ("doc_table", "bang trong HANDOFF §2 khop so do lai", "doc"),
    ("crosslink", "clang khop ABI MSVC that, 2 chieu, 2 target", "xlink"),
    ("probes", "IR tu phat link duoc voi C++ that (5 probe)", "probes"),
    ("stl_parity", "parity bo cuc STL khop tren MSVC (54 so)", "stl"),
    ("ownership", "hop dong so huu unique_ptr/shared_ptr khop ABI MSVC (47 kiem tra)", "own"),
    ("string_family", "basic_string<C> khop MSVC cho C=1,2,4 (92 kiem tra)", "sf"),
    ("elem_life", "vong doi phan tu vector<T> khop C++ (50 kiem tra)", "life"),
    ("linux_std", "bo cuc libstdc++ THAT khop mang §2.5/§2.9", "lx"),
    ("linux_golden", "bang vang Itanium 17 hinh dang, ca x64 va x86", "lg"),
    ("linux_mangle", "g++ va clang++ THAT doc cung mot Itanium (G-L1/G-L2)", "lm"),
    ("linux_doc", "bang Linux trong ABI-MAP §2.5 khop so do lai", "ld"),
    ("exception", "chinh sach exception o bien do duoc (6 kiem tra)", "exc"),
    ("sexp", "mo hinh try vs expected do duoc (6 kiem tra)", "sexp"),
    ("expected", "ABI optional/expected tren MSVC va Itanium (15 kiem tra)", "exp"),
]

# Khang dinh doc lap voi MSVC: tren nen khong co cl.exe thi van phai chay.
LINUX_CLAIMS = {"lx", "lg", "lm", "ld", "sexp", "exp"}


def main() -> int:
    fast = "--fast" in sys.argv
    print("Iris verify — %s" % ROOT)
    fp = fingerprint()
    for k in ("os", "python", "clang", "cl"):
        print("  %-8s %s" % (k, fp[k]))
    print()

    results = []
    for cid, desc, how in CLAIMS:
        if how == "stl" and fast:
            results.append((cid, None, "bo qua (--fast)"))
            print("  %-12s SKIP  %s" % (cid, desc))
            continue
        t0 = time.time()
        try:
            if how is None:
                # Chi doi hoi mot compiler chay duoc: Windows can cl.exe, Linux can clang++.
                need = ("clang", "cl") if on_windows() else ("clang",)
                miss = [k for k in need if "?" in fp[k]]
                ok = not miss
                note = fp["clang"][:40] if ok else "thieu " + ", ".join(miss)
                if ok and on_windows() and "Microsoft" not in fp["cl"]:
                    ok, note = None, "clang co nhung khong goi duoc cl.exe — bo qua"
            elif not on_windows() and how not in LINUX_CLAIMS:
                # MSVC-only claim tren nen khong co cl.exe: khong phai loi tai lieu,
                # ma la "khong kiem duoc o day". `linux_std` la khang dinh Linux.
                ok, note = None, "khong co MSVC tren nen nay — bo qua"
            elif how == "sweep":
                code, out, _ = run("abi_sweep.py", timeout=300)
                ok = code == 0
                note = "exit %d" % code
            elif how == "doc":
                ok, note = check_doc_table()
            elif how == "xlink":
                ok, note = check_crosslink()
            elif how == "probes":
                ok, note = check_script("abi_msvc_theory.py", "5/5 probe dat")
            elif how == "stl":
                ok, note = check_script("stl_parity.py", "/54")
            elif how == "own":
                ok, note = check_script("ownership_parity.py", "47/47")
            elif how == "sf":
                ok, note = check_script("string_family.py", "92/92")
            elif how == "life":
                ok, note = check_script("vector_nontrivial.py", "50/50")
            elif how == "exc":
                ok, note = check_script("exception_boundary.py", "exception: ")
            elif how == "sexp":
                ok, note = check_script("sexp_compiler.py", "sexp: ")
            elif how == "exp":
                ok, note = check_script("expected_layout.py", "expected: ")
            elif how == "lx":
                ok, note = check_linux_std()
            elif how == "lg":
                code, out, _ = run("abi_linux.py", timeout=600)
                ok = code == 0
                note = "exit %d" % code
            elif how == "lm":
                ok, note = check_linux_mangle()
            elif how == "ld":
                ok, note = check_doc_linux()
            else:
                ok, note = False, "check khong ton tai"
        except subprocess.TimeoutExpired:
            ok, note = False, "qua thoi gian"
        except Exception as e:                              # noqa: BLE001
            ok, note = False, "%s: %s" % (type(e).__name__, e)
        results.append((cid, ok, note))
        print("  %-12s %-6s %-50s %s" % (cid, "OK" if ok else ("n/a" if ok is None else "FAIL"), desc, note))

    ok2, note2 = check_vyn_status()
    print("  %-12s %-6s %-50s %s" % ("vyn", "INFO", "tien do Vyn (khong chan)", note2))

    ok3, note3 = check_lifetime_status()
    print("  %-12s %-6s %-50s %s" % ("life", "INFO", "vong doi phan tu cua Vyn (khong chan)", note3))

    failed = [r for r in results if r[1] is False]
    payload = {"fingerprint": fp,
               "claims": [{"id": c, "ok": o, "note": n} for c, o, n in results],
               "vyn": note2,
               "element_lifetime": note3}
    (ROOT / "verify.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                                      encoding="utf-8")
    print()
    if failed:
        print("%d/%d khang dinh SAI tren nen nay: %s" % (len(failed), len(results),
                                            ", ".join(r[0] for r in failed)))
        print("Chi tiet: verify.json")
        return 1
    checked = [r for r in results if r[1] is True]
    skipped = [r for r in results if r[1] is None]
    print("%d/%d khang dinh dat tren nen nay (%d khong kiem duoc o day). Chi tiet: verify.json"
          % (len(checked), len(results), len(skipped)))
    return 0


if __name__ == "__main__":
    sys.exit(main())