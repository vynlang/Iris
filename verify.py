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
import os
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


def _stdfn_corpus():
    """Kho ban sao 15 du an, de ba phep do dung chung. Tra ve duong dan hoac None."""
    home = Path(os.path.expanduser("~"))
    want = home / ".cache" / "vyn-iris" / "stdfn-corpus"
    have = sum(1 for d in want.iterdir() if (d / ".git").exists()) if want.is_dir() else 0
    if have < 15:
        # Chua co (hoac chi mot phan): clone mot lan, cham nhung chi mot lan.
        code, out, secs = run("_stdfn_corpus.py", timeout=2400)
        if code != 0:
            return None, out.strip().splitlines()[-1] if out.strip() else "clone that bai"
    return want, ""


def check_corpus(how: str) -> tuple:
    script = {"sfu": "std_function_usage.py", "sfp": "std_function_public.py",
              "sfb": "std_function_boundary.py"}[how]
    prefix = {"sfu": "std_function_usage: ", "sfp": "std_function_public: ",
              "sfb": "std_function_boundary: "}[how]
    corp, err = _stdfn_corpus()
    if corp is None:
        return None, "khong co ban sao 15 du an (%s) — khong kiem duoc o day" % err
    t0 = time.time()
    r = subprocess.run([PY, str(THEORY / script), "--corpus", str(corp)],
                       capture_output=True, text=True, timeout=1800, cwd=str(ROOT))
    out = (r.stdout or "") + (r.stderr or "")
    secs = round(time.time() - t0, 1)
    tail = [l for l in out.strip().splitlines() if l.strip()][-1:]
    ok = r.returncode == 0 and prefix in out
    return ok, "%s (%.1fs, exit %d)" % (tail[0].strip() if tail else "?", secs, r.returncode)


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


def _dong_dat(out: str):
    """Doc dong ket thuc '<dat>/<tong> dong dat, <do> dong do.' cua hai cong Linux."""
    m = re.search(r"(\d+)/(\d+) dong dat(?:, (\d+) dong do)?", out)
    if not m:
        return None
    return m.group(1), m.group(2), m.group(3) or "0"


def _skip_line(out: str, default: str) -> str:
    for line in out.splitlines():
        s = line.strip()
        if s and not s.startswith("|"):
            return s[:120]
    return default


def check_linux_vyn_status() -> tuple:
    """Cong Linux: Vyn sinh symbol Itanium + IR x64 so voi bang vang clang.
    INFO, khong chan: thieu Vyn/clang hay script chua chay duoc => bo qua."""
    try:
        code, out, secs = run("abi_fixtures_linux.py", timeout=300)
    except subprocess.TimeoutExpired:
        return True, "qua thoi gian — bo qua (trang thai, khong phai khang dinh)"
    r = _dong_dat(out)
    if r is None:
        why = _skip_line(out, "exit %d" % code)
        return True, "khong chay duoc (%s) — bo qua (trang thai, khong phai khang dinh)" % why
    return True, "Vyn Linux dat %s/%s (%s dong do; symbol Itanium + IR x64)" % r


def check_linux_xlink_status() -> tuple:
    """Cross-link that Vyn <-> g++ trong WSL. INFO, khong chan:
    thieu Vyn/WSL hay script chua chay duoc => bo qua."""
    try:
        code, out, secs = run("abi_crosslink_linux.py", timeout=300)
    except subprocess.TimeoutExpired:
        return True, "qua thoi gian — bo qua (trang thai, khong phai khang dinh)"
    r = _dong_dat(out)
    if r is None:
        why = _skip_line(out, "exit %d" % code)
        return True, "khong chay duoc (%s) — bo qua (trang thai, khong phai khang dinh)" % why
    return True, "cross-link Vyn<->g++ trong WSL dat %s/%s (%s dong do)" % r


def check_linux_l2_status() -> tuple:
    """Fixture L2 Linux: vtable/RTTI/thunk Vyn xuyen bien THAT voi C++ trong WSL.
    INFO, khong chan: thieu Vyn/WSL hay script chua chay duoc => bo qua."""
    try:
        code, out, secs = run("abi_l2_linux.py", timeout=300)
    except subprocess.TimeoutExpired:
        return True, "qua thoi gian — bo qua (trang thai, khong phai khang dinh)"
    r = _dong_dat(out)
    if r is None:
        why = _skip_line(out, "exit %d" % code)
        return True, "khong chay duoc (%s) — bo qua (trang thai, khong phai khang dinh)" % why
    bad = re.findall(r"^\|\s*`([^`]+)`\s*\|\s*SAI", out, re.M)
    tail = ("; SAI: " + ", ".join(bad)) if bad else ""
    return True, "fixture L2 Linux dat %s/%s (%s dong do%s)" % (r[0], r[1], r[2], tail)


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
    ("callable", "ABI con tro ham / thanh vien (tinh nang ngon ngu, theo nen tang)", "fn"),
    ("pmf_cost", "chi phi goi qua bien: PMF vs thunk extern \"C\" (5 kiem tra)", "pc"),
    ("std_function", "ABI std::function<Sig>: bo cuc + ngan sach SBO", "sfn"),
    ("stdfn_usage", "do THAT tren 15 du an C++ lon: std::function qua bien API", "sfu"),
    ("stdfn_public", "do THAT: std::function o API CONG KHAI (export/include)", "sfp"),
    ("stdfn_boundary", "do THAT: std::function qua BIEN MODULE THAT (DLL/plugin)", "sfb"),
    ("stdfn_defer", "quyet dinh TAM HOAN kieu func<>: import cpp la duong chinh thuc", "sfd"),
    ("type_class", "phan loai kieu 'la' (long double, __int128, _Float16) qua bien ABI", "tc"),
    ("g9_mangling", "G9: symbol THAT cua template tren 4 nen (bang vang de sua mangle)", "g9"),
    ("odr_msvc", "G9/ODR: cl.exe + link.exe THAT — template la COMDAT (pick any), link 2 TU OK", "om"),
    ("mangle_clang_vs_cl", "G9: clang -triple msvc thay duoc cl.exe (12/12 kieu khop)", "mc"),
    ("g9_type_codes", "G9: bang vang ma kieu 12 kieu builtin cho ca hai ABI", "gtc"),
    ("doc_for_dev", "trang danh cho doi trien khai khong lac hau so voi verify.py", "dfd"),
    ("stdcall_x86", "H1: __stdcall/__fastcall x86 — mangling + callee-pop + thanh ghi", "scx"),
    ("stdcall_itanium", "H1: Itanium KHONG co callconv thu hai (attribute bi bo qua)", "si"),
    ("pmf_passing", "H2: PMF di byval/sret/coerce theo ABI — quy uoc phu thuoc KIEU", "pp"),
    ("libcxx_layout", "H3: libc++ vs libstdc++ — chi `string` khac, con lai bitcast duoc", "lcx"),
    ("stdfn_sbo", "H4: SBO cua std::function theo chu ky — do bang dem cap phat", "sbo"),
    ("stdfn_sbo_msvc", "H4/MSVC: SBO = sizeof - 2*con tro, do bang operator new", "sbom"),
    ("float_aggregate", "P4: struct chua float/double — MSVC x64 nen kieu NGUYEN, khong xmm", "fa"),
    ("tuple_layout", "H7: tuple<A,B,C> DAO NGUOC thu tu khai bao, 4 nen giong nhau", "tl"),
    ("stdfn_cost", "H5: cap phat cua std::function tra luc TAO, khong phai luc GOI", "fcost"),
    ("fn_type_codes", "G3: ma kieu HAM trong mangling — Itanium F..E, MSVC P6A/$$A6A", "ftc"),
    ("pmf_code", "G3-d: ma kieu PMF — <callconv><cv><ref>A; noexcept KHONG ma hoa", "pmf"),
    ("pmf_code_xcheck", "G3-d: __stdcall=G o ca ma HAM va PMF; noexcept khong vao ma", "pmx"),
    ("vbase_struct", "P1: struct by-value lop ke thua ao — luon sret/inalloca, sizeof x8", "vbs"),
    ("pmf_msvc", "P2: PMF phia MSVC — ba nguong 4/8/12 B x86, chieu vao va ra nguoc nhau", "pm2"),
    ("zti_deep", "P3: typeinfo cay ke thua sau — __si giu 24 B moi do sau; virtual => __vmi", "zti"),
    ("wide_types", "§5: unique_ptr<T[]> khong them byte; wchar_t 2 B MSVC / 4 B Itanium", "wdt"),
]

# Khang dinh doc lap voi MSVC: tren nen khong co cl.exe thi van phai chay.
LINUX_CLAIMS = {"lx", "lg", "lm", "ld", "sexp", "exp", "fn", "pc", "sfn",
                "sfu", "sfp", "sfb", "sfd", "tc", "g9", "gtc", "dfd", "si", "pp", "lcx", "sbo", "fa", "ftc", "pmf", "pmx", "vbs", "pm2", "zti", "wdt"}

# Khang dinh chi chay duoc tren LINUX (can libc++). Tren Windows chung phai bao
# "khong kiem duoc o day", KHONG duoc bao SAI.
LINUX_ONLY_CLAIMS = {"lcx", "sbo"}

# Khang dinh chi chay duoc tren WINDOWS (can cl.exe). Tren Linux phai bao
# "khong kiem duoc o day", KHONG duoc bao SAI.
WINDOWS_ONLY_CLAIMS = {"sbom", "tl", "scx", "pm2"}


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
            elif on_windows() and how in LINUX_ONLY_CLAIMS:
                # Khang dinh can libc++ (Linux). Tren Windows khong co libc++ =>
                # "khong kiem duoc o day", khong phai SAI.
                ok, note = None, "khong co libc++ tren nen nay — bo qua"
            elif not on_windows() and how not in LINUX_CLAIMS:
                # MSVC-only claim tren nen khong co cl.exe: khong phai loi tai lieu,
                # ma la "khong kiem duoc o day". `linux_std` la khang dinh Linux.
                ok, note = None, "khong co MSVC tren nen nay — bo qua"
            elif not on_windows() and how in WINDOWS_ONLY_CLAIMS:
                # Can cl.exe (MSVC STL). Tren Linux khong co => "khong kiem duoc
                # o day", khong phai SAI.
                ok, note = None, "can cl.exe (MSVC) — khong kiem duoc o day"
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
            elif how == "fn":
                ok, note = check_script("callable_layout.py", "callable: ")
            elif how == "pc":
                ok, note = check_script("pmf_cost.py", "pmf_cost: ")
            elif how == "sfn":
                ok, note = check_script("std_function_layout.py", "std_function: ")
            elif how == "om":
                ok, note = check_script("odr_msvc.py", "odr_msvc: ")
            elif how == "scx":
                ok, note = check_script("h1_stdcall_x86.py", "stdcall_x86: ")
            elif how == "wdt":
                ok, note = check_script("s5_wide_types.py", "wide_types: ")
            elif how == "zti":
                ok, note = check_script("p3_zti_deep.py", "zti_deep: ")
            elif how == "pm2":
                ok, note = check_script("p2_pmf_msvc.py", "pmf_msvc: ")
            elif how == "vbs":
                ok, note = check_script("p1_vbase_struct.py", "vbase_struct: ")
            elif how == "pmf":
                ok, note = check_script("g3d_pmf_code.py", "pmf_code: ")
            elif how == "pmx":
                ok, note = check_script("g3d_pmf_xcheck.py", "pmf_code_xcheck: ")
            elif how == "ftc":
                ok, note = check_script("g3_fn_type_codes.py", "fn_type_codes: ")
            elif how == "fcost":
                ok, note = check_script("h5_stdfn_cost.py", "stdfn_cost: ")
            elif how == "tl":
                ok, note = check_script("h7_tuple_layout.py", "tuple_layout: ")
            elif how == "fa":
                ok, note = check_script("p4_float_aggregate.py", "float_aggregate: ")
            elif how == "sbom":
                ok, note = check_script("h4a_stdfn_sbo_msvc.py", "stdfn_sbo_msvc: ")
            elif how == "sbo":
                ok, note = check_script("h4_stdfn_sbo.py", "stdfn_sbo: ")
            elif how == "lcx":
                ok, note = check_script("h3_libcxx.py", "libcxx_layout: ")
            elif how == "pp":
                ok, note = check_script("h2_pmf_passing.py", "pmf_passing: ")
            elif how == "si":
                ok, note = check_script("h1_stdcall_itanium.py", "stdcall_itanium: ")
            elif how == "dfd":
                ok, note = check_script("doc_for_dev.py", "doc_for_dev: ")
            elif how == "gtc":
                ok, note = check_script("g9_type_codes.py", "g9_type_codes: ")
            elif how == "mc":
                ok, note = check_script("mangle_clang_vs_cl.py", "mangle_clang_vs_cl: ")
            elif how == "g9":
                ok, note = check_script("g9_mangling.py", "g9_mangling: ")
            elif how == "tc":
                ok, note = check_script("type_class.py", "type_class: ")
            elif how == "sfd":
                ok, note = check_script("std_function_defer.py", "std_function_defer: ")
            elif how in ("sfu", "sfp", "sfb"):
                # Ba phep do nay clone CUNG 15 repo tu GitHub. Clone lai ba lan lam
                # tong ~25 phut -> vuot timeout 600 s (da xay ra that). Cach dung:
                # dung mot kho ban sao, clone MOT lan roi ca ba doc chung.
                ok, note = check_corpus(how)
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

    ok4, note4 = check_linux_vyn_status()
    print("  %-12s %-6s %-50s %s" % ("linux_vyn", "INFO",
          "cong Linux: symbol Itanium + IR x64 cua Vyn (khong chan)", note4))

    ok5, note5 = check_linux_xlink_status()
    print("  %-12s %-6s %-50s %s" % ("linux_xlink", "INFO",
          "cross-link that Vyn<->g++ trong WSL (khong chan)", note5))

    ok6, note6 = check_linux_l2_status()
    print("  %-12s %-6s %-50s %s" % ("linux_l2", "INFO",
          "fixture L2: vtable/RTTI/thunk Vyn<->C++ trong WSL (khong chan)", note6))

    failed = [r for r in results if r[1] is False]
    payload = {"fingerprint": fp,
               "claims": [{"id": c, "ok": o, "note": n} for c, o, n in results],
               "vyn": note2,
               "element_lifetime": note3,
               "linux_vyn": note4,
               "linux_xlink": note5,
               "linux_l2": note6}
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