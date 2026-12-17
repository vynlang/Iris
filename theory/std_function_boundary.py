"""Do cau hoi CHOT: `std::function` co nam trong API qua BIEN MODULE THAT (DLL/shared
library/plugin) khong — tuc la cho ma mot module C++ nhan/nhuong `std::function` tu
module C++ khac, dung ranh gioi tien trinh/dll?

Phep do truoc (std_function_public.py) chi biet `std::function` nam trong header —
bao gom header thuong cua CUNG mot library. Noi cach khac no chua phan biet
"hai module trong mot executable" voi "hai DLL lien ket luc chay".

Cach do (khong suy doan):
  - Voi moi du an, tim cac VI TRI CO RANH GIOI MODULE:
      (a) tep co dong `__declspec(dllexport)` / `__attribute__((visibility("default")))`
          (Windows/mac: DLL/so export),
      (b) thu muc `plugin`, `extension`, `module`, `api`, `export` (ke ca long nhau),
      (c) `CMakeLists.txt`/`*.cmake` khai `add_library(... SHARED ...)`.
  - Trong pham vi do, dem `std::function` trong CHU KY ham (decl) hoac FIELD.
  - Dong thoi dem tong cung pham vi de tinh ty le.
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
import std_function_public as pub  # type: ignore

BOUNDARY_SEG = {"plugin", "plugins", "extension", "extensions", "module", "modules",
                "api", "export", "exports", "abi", "sdk"}
SHARED_CMAKE = re.compile(r"add_library\s*\([^)]*\bSHARED\b", re.I)
DLL_EXPORT = re.compile(
    r"__declspec\(\s*dllexport\s*\)"
    r"|__attribute__\s*\(\s*\(?\s*visibility\s*\(\s*\"default\s*\""
    r"|\bQ_DECL_EXPORT\b|\bGDEXTENSION\b|\bPYBIND11_MODULE\b|\bBOOST_DLL_ALIAS\b"
)


def project_boundary_flags(root: Path, sub: str) -> tuple[bool, str]:
    b = root / sub if sub and (root / sub).is_dir() else root
    for p in b.rglob("*"):
        if p.name == "CMakeLists.txt" and p.is_file():
            try:
                if SHARED_CMAKE.search(p.read_text(encoding="utf-8", errors="ignore")):
                    return True, "cmake add_library(SHARED) @ %s" % p.relative_to(root)
            except OSError:
                pass
    return False, ""


def in_boundary(rel: Path) -> bool:
    return bool({p.lower() for p in rel.parts[:-1]} & BOUNDARY_SEG)


def analyze(root: Path, sub: str) -> dict:
    b = root / sub if sub and (root / sub).is_dir() else root
    has_shared, why = project_boundary_flags(root, sub)
    tot = {"boundary": 0, "boundary_files": 0, "total": 0, "shared_lib": has_shared,
           "why": why, "macros": 0}
    for p in b.rglob("*"):
        if p.suffix.lower() not in base.SRC_EXT | base.IMPL_EXT or not p.is_file():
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
        is_hdr = p.suffix.lower() in base.SRC_EXT
        r = base.classify(clean, is_hdr)
        n = r["decl"] + r["field"]
        if n == 0:
            continue
        tot["total"] += n
        rel = p.relative_to(root)
        macro = bool(DLL_EXPORT.search(clean))
        if macro:
            tot["macros"] += 1
        if in_boundary(rel) or macro:
            tot["boundary"] += n
            tot["boundary_files"] += 1
    return tot


def main() -> int:
    argv = sys.argv[1:]
    if "--corpus" in argv and base.CORPUS is None:
        base.CORPUS = Path(argv[argv.index("--corpus") + 1]).resolve()
    work = Path(tempfile.mkdtemp(prefix="iris-stdfn-boundary-"))
    print("Do: `std::function` qua BIEN MODULE THAT (DLL/plugin/shared lib)")
    print("work = %s\n" % work)
    rows = []
    for name, repo, branch, sub in base.PROJECTS:
        dest = (base.CORPUS / name) if (base.CORPUS is not None
                                       and (base.CORPUS / name / '.git').exists()) \
            else work / name
        if not base.clone(repo, dest, name):
            rows.append({"name": name, "ok": False})
            continue
        st = analyze(dest, sub)
        st.update({"name": name, "ok": True})
        rows.append(st)
        print("--- %-16s bien=%d (%.1f%% cua %d)  tep bien=%d  macro export=%d  shared_lib=%s"
              % (name, st["boundary"],
                 100.0 * st["boundary"] / st["total"] if st["total"] else 0.0,
                 st["total"], st["boundary_files"], st["macros"], st["shared_lib"]))
        if dest.parent == work:
            shutil.rmtree(dest, ignore_errors=True)   # kho ban sao thi KHONG xoa

    ok = [r for r in rows if r.get("ok")]
    print("\n%-16s %8s %8s %8s %9s" % ("du an", "bien", "tong", "ty le", "shared"))
    print("-" * 62)
    for r in ok:
        pct = 100.0 * r["boundary"] / r["total"] if r["total"] else 0.0
        print("%-16s %8d %8d %7.1f%% %9s" %
              (r["name"], r["boundary"], r["total"], pct, "yes" if r["shared_lib"] else "-"))
    nb = sum(r["boundary"] for r in ok)
    nt = sum(r["total"] for r in ok)
    withb = sum(1 for r in ok if r["boundary"] > 0)
    print("-" * 62)
    print("TONG: %d/%d du an do duoc; %d/%d co `std::function` trong pham vi bien module"
          % (len(ok), len(base.PROJECTS), withb, len(ok)))
    print("      %d/%d lan = %.1f%% nam trong pham vi DLL/plugin/shared lib"
          % (nb, nt, 100.0 * nb / nt if nt else 0.0))

    out = {"rows": rows, "boundary": nb, "total": nt, "projects_with_boundary": withb,
           "projects_measured": len(ok)}
    (Path(__file__).resolve().parent.parent / "results_stdfn_boundary.json").write_text(
        json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")

    checks = [
        ("B1", len(ok) == len(base.PROJECTS),
         "clone duoc %d/%d du an" % (len(ok), len(base.PROJECTS))),
        ("B2", any(r["shared_lib"] for r in ok) or any(r["macros"] for r in ok),
         "%d du an co bang chung bien module (cmake SHARED hoac macro export)"
         % sum(1 for r in ok if r["shared_lib"] or r["macros"])),
        ("B3", withb > 0,
         "%d/%d du an co `std::function` trong pham vi DLL/plugin/shared" % (withb, len(ok))),
    ]
    print()
    for cid, good, note in checks:
        print("  %-2s %-4s %s" % (cid, "DAT" if good else "HONG", note))
    good = sum(1 for _, g, _ in checks if g)
    print("\nstd_function_boundary: %d/%d dat" % (good, len(checks)))
    return 0 if good == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
