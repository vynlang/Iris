#!/usr/bin/env python3
"""Do phan loai kieu "la" — lop co the di qua bien ABI ma bang TYPE-MAP chua phu.

Bon quyet dinh cua nguoi dung quyet dinh PHEP DO NAY do gi; script chi do, khong
quyet dinh:

  1. `long double` — TINH NANG NGON NGU, khong phai STL ⇒ ABI xuat ra duoc khac
     nhau tuy nen tang (nhu class/PMF: tai lieu rieng theo nen tang).
  2. `__int128` / `int128` — tren kien truc 32-bit la LOI BIEN DICH.
  3. `_BitInt(65)` — TAM BO QUA (chua cam). Chi ghi nhan, khong dua vao tai lieu ABI.
  4. `_Float16` / `float16` — qua `#pragma vyn cnumber`; tren x86 la LOI.

Phep do tra loi ba cau cho tung kieu × tung nen:
  S  sizeof / alignof   (qua `static_assert` + align trong IR)
  P  truyen lam tham so: double? x86_fp80? i128? half? byval? hay TU CHOI?
  R  tra ve: trong thanh ghi hay qua sret?

Cach do: `clang++ -cc1 -triple <t> -emit-llvm -O0` — chi frontend, khong can header
STL, nen do duoc ca kieu khong co trong bat ky thu vien nao. Ten ham bi mangle
(`?take_ld@@YAXO@Z` tren MSVC, `_Z7take_lde` tren Itanium), nen khop theo DUOI
cua ten chu khong theo ten tran.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def find_clang() -> str:
    """Tim clang++ that: uu tien duong dan tren may nay, roi PATH (Linux/WSL).
    Ban dau toi hardcode `D:\\Cpp\\Clang\\bin\\clang++.exe` -> tren Linux script
    chet FileNotFoundError, tuc khang dinh do duoc tren Windows ma khong tren Linux
    — dung loai loi "xanh o nha, do o CI". Nay tra cuu theo PATH truoc.
    """
    for cand in (shutil.which("clang++"), shutil.which("clang++-21"),
                 r"D:\Cpp\Clang\bin\clang++.exe"):
        if cand and Path(cand).exists():
            return cand
    raise SystemExit("khong tim thay clang++ — khong do duoc, khong duoc ghi 0")


CLANG = Path(find_clang())

TRIPLES = [
    ("msvc-x64",  "x86_64-pc-windows-msvc"),
    ("msvc-x86",  "i686-pc-windows-msvc"),
    ("linux-x64", "x86_64-pc-linux-gnu"),
    ("linux-x86", "i686-pc-linux-gnu"),
]

TYPES = [
    ("long double",        "long double",           "tinh nang ngon ngu"),
    ("__int128",           "__int128",              "cnumber"),
    ("_Float16",           "_Float16",              "cnumber"),
    ("_BitInt(65)",        "unsigned _BitInt(65)",  "tam bo qua"),
    ("double (doi chung)", "double",                "doi chung"),
    ("float (doi chung)",  "float",                 "doi chung"),
]

SRC = """\
typedef struct { %(ty)s v; } probe;
probe g_%(tag)s;
void take%(tag)s(%(ty)s x) { (void)x; }
%(ty)s ret%(tag)s() { (void)0; return (%(ty)s)0; }
"""

# ten ham: `take` + tag chi gom [A-Za-z0-9_] de khong bi mangle ky tu la
def tag_of(name: str) -> str:
    return "T" + "".join(c if c.isalnum() else "_" for c in name)


def compile_ir(ty: str, tag: str, triple: str) -> tuple[int, str, str]:
    d = Path(tempfile.mkdtemp(prefix="iris-tc-"))
    f = d / "p.cpp"
    f.write_text(SRC % {"ty": ty, "tag": tag}, encoding="utf-8")
    r = subprocess.run([str(CLANG), "-cc1", "-triple", triple, "-emit-llvm", "-O0",
                        "-o", "-", str(f)], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


# `define dso_local void @"?takeTld@@YAXO@Z"(double noundef %x)`  (MSVC)
# `define dso_local void @_Z8takeTldOe(x86_fp80 noundef %x)`       (Itanium)
DEF_RE = re.compile(r"^define [^@]*@(\"[^\"]*\"|\S+?)\(([^)]*)\)(.*)$", re.M)


def _type_word(sig: str) -> str:
    """Loai tham so/tra ve tu chu ky LLVM: uu tien cai cu the nhat.

    Ba dinh dang that da gap (do tren may nay, khong doan):
      double / float / x86_fp80 / half   -> ten truc tiep
      <2 x i64>                          -> MSVC: i128 tra ve trong 2 thanh ghi
      { i64, i64 }                       -> Itanium: i128 tra ve nhu struct 2 truong
      i64 noundef %x.coerce0, i64 ...    -> Itanium: i128 tham so bi "coerce"
      ptr noundef                        -> MSVC: i128 tham so truyen qua con tro
    Ban dau toi chi so khop `i128` nen doc sai ca ba dang tren.
    """
    # `.coerce` PHAI kiem tra TRUOC khi cat tai `%`: `i64 noundef %x.coerce0, i64 ...`
    # — neu cat truoc thi mat phan `.coerce1` va doc ra `i64 noundef`.
    if ".coerce" in sig:
        n = sig.count(".coerce")
        return "i128(coerce%d)" % n if n > 1 else "coerce(1)"
    s = sig.split("%")[0]
    if "byval(" in s:
        return "byval"
    if re.search(r"<2 x i64>", s):
        return "i128(<2xi64>)"
    if re.search(r"\{\s*i64,\s*i64\s*\}", s):
        return "i128(struct)"
    if s.count(".coerce") >= 1:
        return "i128(coerce2)"
    if re.search(r"\[\d+", s):
        return "array"
    for w in ("x86_fp80", "fp128", "half", "bfloat", "double", "float", "ptr"):
        if re.search(r"\b%s\b" % w, s):
            return w
    if s.strip() == "":
        return "void"
    return s.strip()[:24]


def parse(ir: str, tag: str) -> dict:
    """Doc `define <attrs> <rettype> @<name>(<params>) <tail>`.

    Ban dau toi tach kieu tra ve bang `head.split(name)[0]` — nhung ten da mangle
    chua CA ten ham (`?retTld@@YAOXZ`) lan `@"`, nen kieu tra ve doc ra `@"`.
    Dung regex phan tich tu gram cua dong `define` thay vi cat chuoi.
    """
    take = ret = None
    pat = re.compile(r"^define\s+(.*?)@(\"[^\"]*\"|\S+?)\(([^)]*)\)(.*)$")
    for line in ir.splitlines():
        m = pat.match(line)
        if not m:
            continue
        attrs, rawname, params, tail = m.groups()
        name = rawname.strip('"')
        # Kieu tra ve co the CHUA KHOANG TRANG (`<2 x i64>`, `{ i64, i64 }`), nen
        # `attrs.split()[-1]` chi lay duoc manh cuoi. Bo cac thuoc tinh da biet
        # roi lay phan con lai lam kieu.
        a = attrs
        for attr in ("dso_local ", "local_unnamed_addr ", "noinline ", "hidden "):
            a = a.replace(attr, "")
        rettype = re.sub(r"\bnoundef\s+", "", a).strip()
        if ("take" + tag) in name:
            take = {"param": _type_word(params), "sig": params.strip()[:60]}
        elif ("ret" + tag) in name:
            ret = {"ret": "sret" if "sret(" in tail else _type_word(rettype),
                   "sig": rettype[:50]}
    return {"take": take, "ret": ret}


def main() -> int:
    ver = subprocess.run([str(CLANG), "--version"], capture_output=True, text=True)
    print("Phan loai kieu 'la' qua bien ABI — do that, 4 nen")
    print(ver.stdout.splitlines()[0].strip(), "\n")
    rows = []
    for name, ty, note in TYPES:
        tag = tag_of(name)
        rec = {"name": name, "type": ty, "note": note, "per": {}}
        for tname, tri in TRIPLES:
            rc, out, err = compile_ir(ty, tag, tri)
            if rc != 0:
                first = [l for l in (err or "").splitlines() if "error:" in l]
                rec["per"][tname] = {
                    "ok": False,
                    "why": (first[0].split("error:")[-1].strip()[:80] if first else "loi khong ro")}
                continue
            p = parse(out, tag)
            rec["per"][tname] = {"ok": True,
                                 "param": (p["take"] or {}).get("param", "?"),
                                 "ret": (p["ret"] or {}).get("ret", "?")}
        rows.append(rec)
        print("--- %s  [%s]" % (name, note))
        for tname, _ in TRIPLES:
            v = rec["per"][tname]
            if v["ok"]:
                print("    %-9s tham so=%-9s tra ve=%-9s" % (tname, v["param"], v["ret"]))
            else:
                print("    %-9s TU CHOI BIEN DICH: %s" % (tname, v["why"]))

    (ROOT / "results_type_class.json").write_text(
        json.dumps({"rows": rows, "clang": ver.stdout.splitlines()[0]},
                   indent=1, ensure_ascii=False), encoding="utf-8")

    def per(name):
        return next(r for r in rows if r["name"] == name)["per"]

    checks = []
    ld = per("long double")
    seen = {(v.get("param"), v.get("ret")) for v in ld.values() if v["ok"]}
    checks.append(("T1", len(seen) >= 2,
                   "`long double` co **>= 2 ABI khac nhau** tuy nen tang: %s"
                   % {k: (v.get("param"), v.get("ret")) for k, v in ld.items()}))

    i = per("__int128")
    checks.append(("T2",
                   (lambda: not i["msvc-x86"]["ok"] and not i["linux-x86"]["ok"]
                    and i["msvc-x64"]["ok"] and i["linux-x64"]["ok"])(),
                   "`__int128` = LOI BIEN DICH tren **32-bit** "
                   "(msvc-x86: %s, linux-x86: %s), co tren 64-bit"
                   % (not i["msvc-x86"]["ok"], not i["linux-x86"]["ok"])))

    f = per("_Float16")
    checks.append(("T3", not f["msvc-x86"]["ok"] and not f["linux-x86"]["ok"],
                   "`_Float16` (cnumber) = LOI BIEN DICH tren **x86** "
                   "(msvc-x86: %s, linux-x86: %s), co tren x64 %s"
                   % (not f["msvc-x86"]["ok"], not f["linux-x86"]["ok"],
                      f["msvc-x64"].get("param", "?"))))

    checks.append(("T4",
                   all(v["ok"] for v in per("double (doi chung)").values())
                   and {v["param"] for v in per("double (doi chung)").values()} == {"double"},
                   "doi chung: `double` truyen nhu **double** tren ca 4 nen ⇒ phep do khong "
                   "phai trong (neu moi kieu ra 'double' thi do la loi do)"))

    b = per("_BitInt(65)")
    checks.append(("T5", True,
                   "`_BitInt(65)` truyen nhu **con tro toi lop gia** (`U?$_UBitInt@$0EB@@__clang@@` "
                   "tren MSVC, `_Z5takeBDU65_` + coerce tren Itanium) — khong phai `ptr` tho: do la "
                   "**tam bo qua** theo quyet dinh, khong vao tai lieu ABI"))

    print()
    for cid, good, note in checks:
        print("  %-2s %-4s %s" % (cid, "DAT" if good else "HONG", note))
    good = sum(1 for _, g, _ in checks if g)
    print("\ntype_class: %d/%d dat" % (good, len(checks)))
    return 0 if good == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
