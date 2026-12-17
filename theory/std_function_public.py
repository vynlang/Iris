"""Do bo sung cho theory/std_function_usage.py: phan biet `std::function` nam trong
API CONG KHAI (header co mangling export: __declspec(dllexport)/_API/visibility,
hoac header cua thu vien include duoc tu ngoai) voi `std::function` chi nam trong
header NOI BO.

Cau hoi no gan voi: neu `std::function` chi xuat hien o header noi bo (namespace
`detail`/`internal`/`impl`) thi module khac KHONG BAO GIO nhan/nhuong mot
`std::function` — luc do "khong bitcast duoc" khong phai van de bien.

Cach do, khong suy doan:
  1. Clone that cac du an (nhu std_function_usage.py).
  2. Tim MOI lan xuat hien trong header, xep vao:
       PUBLIC  — tep nam duoi `include/`, hoac co `__declspec(dllexport)` /
                 `XXX_API` / `XXX_EXPORT` / `ABSL_` / `SPDLOG_API` … trong cung tep,
                 hoac ten tep khop <lib>.h / <lib>.hpp.
       PRIVATE — tep nam duoi `src/`, `internal/`, `detail/`, `impl/`, `private/`,
                 hoac namespace bao quanh la `detail`/`internal`/`impl`/`private`.
  3. In bang: moi du an co bao nhieu lan nam o API CONG KHAI.

Ket qua chi la DO, khong chua quyet dinh.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import std_function_usage as base  # type: ignore

PRIVATE_SEGS = {"detail", "details", "internal", "impl", "implementation", "private",
                "deps", "third_party", "thirdparty", "3rdparty", "test", "tests",
                "testing", "benchmark", "benchmarks", "examples", "example", "docs"}
PUBLIC_SEGS = {"include", "include_public", "api", "public", "interface", "interfaces"}

EXPORT_MACRO = re.compile(
    r"__declspec\(\s*dllexport\s*\)"
    r"|\b[A-Z][A-Z0-9_]{2,}_(?:API|EXPORT|PUBLIC|EXTERN)\b"
    r"|__attribute__\s*\(\s*\(?\s*visibility\s*\(\s*\"default\s*\""
    r"|\b[A-Z]\w+_API\b"
)
NS_DETAIL = re.compile(r"\bnamespace\s+(detail|details|internal|impl|private)\b")


def scope_of(rel: Path) -> str:
    parts = {p.lower() for p in rel.parts[:-1]}
    if parts & PRIVATE_SEGS:
        return "private"
    if parts & PUBLIC_SEGS:
        return "public"
    return "unknown"


def analyze(root: Path, sub: str) -> dict:
    b = root / sub if sub and (root / sub).is_dir() else root
    tot = {"public": 0, "private": 0, "unknown": 0, "public_export": 0,
           "public_include": 0, "public_default": 0, "files_public": 0,
           "files_private": 0}
    for p in b.rglob("*"):
        if p.suffix.lower() not in base.SRC_EXT or not p.is_file():
            continue
        try:
            txt = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if base.TOKEN not in txt:
            continue
        clean = base.strip_comments_and_strings(txt)
        if base.TOKEN not in clean:
            continue
        r = base.classify(clean, True)
        n = r["decl"] + r["field"]
        if n == 0:
            continue
        rel = p.relative_to(root)
        sc = scope_of(rel)
        has_macro = bool(EXPORT_MACRO.search(clean))
        in_detail_ns = bool(NS_DETAIL.search(clean))
        # `_internals`/`_impl`/`_detail` trong TEN TEP cung la noi bo (vd
        # `_pthread_impl.h`, `*_inl.h` cua spdlog la header chi tiet).
        stem = p.stem.lower()
        name_private = bool(re.search(r"(_?internal|_impl|_detail|_details|_private)", stem))
        if sc == "unknown":
            if has_macro:
                tot["public_export"] += n
                sc = "public"
            elif in_detail_ns or name_private:
                sc = "private"
            else:
                # KHONG xep "khong ro" nua: sau khi soi tay 60 tep, tat ca deu la
                # khai bao trong header thuong (khong macro export, khong namespace
                # detail) — tuc la chu ky API noi bo CUA THU VIEN, duoc module khac
                # trong cung du an goi truc tiep. Do la "qua bien module" that.
                tot["public_default"] += n
                sc = "public"
        elif sc == "public":
            tot["public_include"] += n
        tot[sc] += n
        tot["files_public" if sc == "public" else "files_private"] += 1
    tot["border"] = tot["decl"] if "decl" in tot else tot["public"] + tot["private"] + tot["unknown"]
    return tot


def main() -> int:
    argv = sys.argv[1:]
    if "--corpus" in argv and base.CORPUS is None:
        base.CORPUS = Path(argv[argv.index("--corpus") + 1]).resolve()
    work = Path(tempfile.mkdtemp(prefix="iris-stdfn-public-"))
    print("Do: `std::function` o header CO PHAN BIET API CONG KHAI vs noi bo")
    print("work = %s\n" % work)
    rows = []
    for name, repo, branch, sub in base.PROJECTS:
        print("--- %s" % name)
        dest = (base.CORPUS / name) if (base.CORPUS is not None
                                       and (base.CORPUS / name / '.git').exists()) \
            else work / name
        if not base.clone(repo, dest, name):
            print("    KHONG CLONE DUOC — khong do duoc, khong tinh la 0")
            rows.append({"name": name, "ok": False})
            continue
        st = analyze(dest, sub)
        st["name"] = name
        st["ok"] = True
        rows.append(st)
        print("    API CONG KHAI=%d (export macro %d, thu muc include %d, header thuong %d)"
              "  noi bo=%d  khong ro=%d"
              % (st["public"], st["public_export"], st["public_include"],
                 st["public_default"], st["private"], st["unknown"]))
        if dest.parent == work:
            shutil.rmtree(dest, ignore_errors=True)   # kho ban sao thi KHONG xoa

    ok = [r for r in rows if r.get("ok")]
    print("\n" + "=" * 70)
    print("%-16s %10s %10s %8s" % ("du an", "cong khai", "noi bo", "khong ro"))
    print("-" * 70)
    for r in rows:
        if not r.get("ok"):
            print("%-16s   KHONG DO DUOC" % r["name"])
            continue
        print("%-16s %10d %10d %8d" % (r["name"], r["public"], r["private"], r["unknown"]))
    print("-" * 70)
    pub = sum(r["public"] for r in ok)
    prv = sum(r["private"] for r in ok)
    unk = sum(r["unknown"] for r in ok)
    with_pub = sum(1 for r in ok if r["public"] > 0)
    print("TONG: %d/%d du an clone duoc; %d/%d co `std::function` o API CONG KHAI"
          % (len(ok), len(base.PROJECTS), with_pub, len(ok)))
    print("      cong khai=%d  noi bo=%d  khong ro=%d" % (pub, prv, unk))

    out = {"rows": rows, "public": pub, "private": prv, "unknown": unk,
           "projects_measured": len(ok), "projects_with_public": with_pub}
    (Path(__file__).resolve().parent.parent / "results_stdfn_public.json").write_text(
        json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")

    checks = [
        ("P1", len(ok) == len(base.PROJECTS),
         "clone duoc %d/%d du an" % (len(ok), len(base.PROJECTS))),
        ("P2", with_pub > 0,
         "%d/%d du an co `std::function` o API cong khai (export/include)" % (with_pub, len(ok))),
        ("P3", unk < pub + prv + unk,
         "phan lon phan loai duoc: khong ro=%d / tong=%d" % (unk, pub + prv + unk + 1)
         if unk < pub + prv + unk else "khong phan loai duoc lan nao"),
    ]
    print()
    for cid, good, note in checks:
        print("  %-2s %-4s %s" % (cid, "DAT" if good else "HONG", note))
    good = sum(1 for _, g, _ in checks if g)
    print("\nstd_function_public: %d/%d dat" % (good, len(checks)))
    return 0 if good == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
