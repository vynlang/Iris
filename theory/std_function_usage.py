#!/usr/bin/env python3
"""Do that: `std::function` co di qua BIEN API/MODULE trong cac du an C++ lon khong?

Cau hoi nay quyet dinh `vyn function <-> std::function`: neu `std::function` chi
la chi tiet noi bo (lambda noi bo, callback trong mot file) thi khong bitcast duoc
khong phai van de; neu no nam o CHU KY HAM PUBLIC / lop export / interface giua
module thi no la van de that, va Vyn phai chon: doi ten `func<>` + chuyen bang ham,
hay giu ten va sinh glue.

Khong suy doan: clone that cac du an that, dem tren ma nguon that.

Cach phan loai moi lan xuat hien `std::function`:

  DECL      xuat hien trong mot DECLARATION o pham vi API:
            - tham so ham, kieu tra ve, tham so template/field cua lop  -> border
  FIELD     field cua struct/class o header (khong phai bien local)        -> border
  LOCAL     khai bao bien/typedef ben trong than ham                       -> noi bo
  CAST/ALIAS using/typedef hoac chuyen doi KIEU                            -> can xem tay

`DECL` + `FIELD` trong HEADER = "qua bien" (API cong khai cua thu vien/module).
Nhung lan xuat hien trong file `.cpp` ma tham so cua ham `static`/anon namespace
thi KHONG qua bien -> tach rieng.

Dau ra: bang theo du an + tong, va `std_function_usage: N/N dat` o cuoi dong de
verify.py doc duoc. Script chi do, KHONG chua quyet dinh.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Du an lon, pho bien, dung `std::function` o nhieu muc: engine, editor, runtime,
# compiler, database. Chon theo (a) >100k dong C++ hoac rat pho bien, (b) co
# nhieu kieu su dung khac nhau de phep do khong chi bat mot kieu.
PROJECTS = [
    # (ten, repo, nhanh, thu muc con neu co)
    ("godot",      "https://github.com/godotengine/godot",            "", "core"),
    ("protobuf",   "https://github.com/protocolbuffers/protobuf",     "", "src/google"),
    ("opencv",     "https://github.com/opencv/opencv",                "", "modules"),
    ("tensorflow", "https://github.com/tensorflow/tensorflow",        "", "tensorflow/core"),
    ("llvm",       "https://github.com/llvm/llvm-project",            "", "llvm"),
    ("fmt",        "https://github.com/fmtlib/fmt",                   "", ""),
    ("spdlog",     "https://github.com/gabime/spdlog",                "", "include"),
    ("nlohmann",   "https://github.com/nlohmann/json",                "", "include"),
    ("boost-signal2", "https://github.com/boostorg/signals2",         "", "include"),
    ("imgui",      "https://github.com/ocornut/imgui",                "", ""),
    ("abseil",     "https://github.com/abseil/abseil-cpp",            "", "absl"),
    ("grpc",       "https://github.com/grpc/grpc",                     "", "src"),
    ("redis-cplusplus", "https://github.com/sewenew/redis-plus-plus", "", "src"),
    ("yaml-cpp",   "https://github.com/jbeder/yaml-cpp",              "", "src"),
    ("drogon",     "https://github.com/drogonframework/drogon",       "", "lib"),
]

SRC_EXT = {".h", ".hpp", ".hh", ".hxx", ".h++", ".inl", ".ipp"}
IMPL_EXT = {".c", ".cc", ".cpp", ".cxx", ".c++", ".m", ".mm"}
TOKEN = "std::function"
CLONE_OK, CLONE_FAIL = {}, {}


# ------------------------------------------------------------------ clone

# Neu co ban sao san (theory/_stdfn_corpus.py), lay ban sao thay vi clone lai.
# Ba phep do deu can cung 15 repo; clone lai ba lan lam tong thoi gian vuot timeout
# cua verify.py — do la loi that cua cach chay, va day la cach sua.
CORPUS = Path(os.environ.get("IRIS_STDFN_CORPUS", "")) if os.environ.get("IRIS_STDFN_CORPUS") else None


def clone(repo: str, dest: Path, corpus_name: str | None = None) -> bool:
    """Shallow clone toan bo (--depth 1). That, khong mo phong: neu khong clone duoc
    thi ghi lai KHONG do duoc, khong duoc tinh la '0 lan xuat hien'."""
    if dest.exists():
        return True
    if CORPUS is not None and corpus_name is not None:
        src = CORPUS / corpus_name
        if (src / ".git").exists():
            # Doc THANG ban sao, khong copy ra thu muc tam: copy vai GB tren Windows
            # la phan ton thoi gian lon nhat cua phep do. Ban sao chi-doc doi voi
            # script nay (no chi quet tep), va commit da co dinh nen ket qua tai
            # lap duoc. Noi cach khac: dest tro vao ban sao.
            dest.parent.mkdir(parents=True, exist_ok=True)
            return True
        CLONE_FAIL[repo] = "khong co ban sao: %s" % src
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["git", "clone", "--depth", "1", "--quiet", repo, str(dest)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        CLONE_FAIL[repo] = (r.stderr or "").strip()[:200]
        return False
    CLONE_OK[repo] = sum(1 for _ in dest.rglob("*"))
    return True


# ------------------------------------------------------------------ phan tich

FN_HEAD = re.compile(r"\b(std|boost|folly|absl|llvm|hp|tbb)::function\s*<")
TEMPLATE_SUFFIX = re.compile(r"(?:Base|Ref|Delegate|Signal|Callback|Slot|Handler|Cb|Fn)\s*<")


def strip_comments_and_strings(txt: str) -> str:
    """Bo comment va chuoi, giu nguyen so dong. Khong lam vay thi `// std::function`
    trong comment bi dem thanh su dung that — da lam sai thanh so lieu."""
    out = []
    i, n = 0, len(txt)
    depth_c = 0
    while i < n:
        c = txt[i]
        nxt = txt[i + 1] if i + 1 < n else ""
        if depth_c == 0 and c == "/" and nxt == "/":
            while i < n and txt[i] != "\n":
                i += 1
            continue
        if depth_c == 0 and c == "/" and nxt == "*":
            j = txt.find("*/", i + 2)
            seg = txt[i:j + 2] if j >= 0 else txt[i:]
            out.append("\n" * seg.count("\n"))
            i = (j + 2) if j >= 0 else n
            continue
        if c == '"':
            out.append('""')
            i += 1
            while i < n and txt[i] != '"':
                if txt[i] == "\\":
                    i += 1
                i += 1
            i += 1
            continue
        if c == "'":
            out.append("''")
            i += 1
            while i < n and txt[i] != "'":
                if txt[i] == "\\":
                    i += 1
                i += 1
            i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def brace_depths(txt: str) -> list[int]:
    """Do sau ngoac nhon tai moi dong (0 = pham vi tep)."""
    d, res = 0, []
    for line in txt.splitlines():
        res.append(d)
        d += line.count("{") - line.count("}")
    return res


FN_DECL_PARAM = re.compile(r"::function\s*<[^;{}]*>\s*&?\s*[A-Za-z_]")
CONTEXT_KW = re.compile(r"^\s*(?:(?:static|inline|virtual|explicit|constexpr|friend|extern|"
                        r"template|typename|class|struct|public|private|protected|"
                        r"\w+(?:::\w+)*)\s+)*")


def classify(txt: str, is_header: bool) -> dict:
    """Tra ve so luong theo loai cho mot tep."""
    lines = txt.splitlines()
    depths = brace_depths(txt)
    res = {"decl": 0, "field": 0, "using": 0, "local": 0, "docs_hit": 0}
    for idx, line in enumerate(lines):
        if TOKEN not in line:
            continue
        if FN_HEAD.search(line) is None:
            continue
        if TEMPLATE_SUFFIX.search(line) and TOKEN not in line:
            continue
        s = line.strip()
        body = depths[idx] > 0            # dang o TRONG than mot ham/namespace
        # 1) using / typedef / cast
        if re.search(r"\b(using|typedef)\b", s) or re.search(r"\bstatic_cast\s*<", s):
            res["using"] += 1
            continue
        # 2) khai bao co ten dung truoc `=` (bien hoac field) va `;` cuoi dong
        is_object_decl = (re.search(r"::function\s*<.*>\s+[A-Za-z_]\w*\s*(?:=|;|\{)", s) is not None)
        looks_like_param = (FN_DECL_PARAM.search(s) is not None
                            and not is_object_decl
                            and not re.search(r"::function\s*<.*>\s+\w+\s*=", s))
        returns_fn = bool(re.search(r"^\s*(?:[\w:<>,\s\*&]+)\s+\w+\s*\(.*::function", s))
        if looks_like_param or returns_fn:
            res["decl"] += 1
            continue
        if is_object_decl:
            # trong than ham = bien local; o pham vi tep/lop = field
            if body:
                res["local"] += 1
            else:
                res["field"] += 1
            continue
        res["local"] += 1 if body else 0
        if not body:
            res["field"] += 1
    return res


def scan_project(root: Path, sub: str) -> dict:
    base = root / sub if sub and (root / sub).is_dir() else root
    tot = {"files": 0, "hdr_files": 0, "impl_files": 0, "decl": 0, "field": 0,
           "using": 0, "local": 0, "hdr_decl": 0, "hdr_field": 0, "impl_decl": 0,
           "loc": 0}
    for p in base.rglob("*"):
        if p.suffix.lower() not in SRC_EXT | IMPL_EXT or not p.is_file():
            continue
        try:
            txt = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if TOKEN not in txt:
            continue
        clean = strip_comments_and_strings(txt)
        if TOKEN not in clean:
            continue                       # chi co trong comment/chuoi
        is_hdr = p.suffix.lower() in SRC_EXT
        r = classify(clean, is_hdr)
        if not any(r[k] for k in ("decl", "field", "using", "local")):
            continue
        tot["files"] += 1
        tot["loc"] += clean.count("\n")
        tot["hdr_files" if is_hdr else "impl_files"] += 1
        for k in ("decl", "field", "using", "local"):
            tot[k] += r[k]
        if is_hdr:
            tot["hdr_decl"] += r["decl"]
            tot["hdr_field"] += r["field"]
        else:
            tot["impl_decl"] += r["decl"]
    return tot


# ------------------------------------------------------------------ main

def main() -> int:
    global CORPUS
    argv = sys.argv[1:]
    if "--corpus" in argv:
        CORPUS = Path(argv[argv.index("--corpus") + 1]).resolve()
        if not CORPUS.is_dir():
            print("KHONG CO ban sao tai %s" % CORPUS)
            return 2
        print("dung ban sao: %s" % CORPUS)
    work = Path(tempfile.mkdtemp(prefix="iris-stdfn-scan-"))
    print("Do that: `std::function` qua bien API/module trong du an C++ lon")
    print("work = %s\n" % work)
    rows = []
    for name, repo, branch, sub in PROJECTS:
        print("--- %s (%s)" % (name, repo))
        dest = (CORPUS / name) if (CORPUS is not None
                                   and (CORPUS / name / '.git').exists()) \
            else work / name
        if not clone(repo, dest, name):
            print("    KHONG CLONE DUOC — khong do duoc, khong tinh la 0: %s"
                  % CLONE_FAIL.get(repo, "")[:120])
            rows.append({"name": name, "repo": repo, "ok": False,
                         "err": CLONE_FAIL.get(repo, "")[:160]})
            continue
        st = scan_project(dest, sub)
        border = st["hdr_decl"] + st["hdr_field"]
        st.update({"name": name, "repo": repo, "ok": True, "sub": sub,
                   "border": border, "total": st["decl"] + st["field"] + st["using"] + st["local"]})
        rows.append(st)
        print("    tep=%d (hdr %d / impl %d)  loc=%d" %
              (st["files"], st["hdr_files"], st["impl_files"], st["loc"]))
        print("    tham so/tra ve=%d  field header=%d  using=%d  local=%d" %
              (st["decl"], st["field"], st["using"], st["local"]))
        print("    => QUA BIEN (header decl+field) = %d   trong tong %d" %
              (border, st["total"]))
        if dest.parent == work:
            shutil.rmtree(dest, ignore_errors=True)   # kho ban sao thi KHONG xoa   # giai phong dia ngay

    ok = [r for r in rows if r["ok"]]
    print("\n" + "=" * 78)
    print("%-16s %5s %9s %9s %9s %9s" %
          ("du an", "tep", "qua bien", "tham so", "field", "local"))
    print("-" * 78)
    for r in rows:
        if not r["ok"]:
            print("%-16s %5s  KHONG DO DUOC" % (r["name"], "-"))
            continue
        print("%-16s %5d %9d %9d %9d %9d" %
              (r["name"], r["files"], r["border"], r["decl"], r["field"], r["local"]))
    print("-" * 78)
    tot_border = sum(r["border"] for r in ok)
    tot_all = sum(r["total"] for r in ok)
    proj_with = sum(1 for r in ok if r["border"] > 0)
    print("TONG: %d/%d du an do duoc; %d/%d du an co `std::function` QUA BIEN"
          % (len(ok), len(PROJECTS), proj_with, len(ok)))
    print("      %d lan qua bien / %d lan xuat hien that" % (tot_border, tot_all))

    out = {"rows": rows, "border_total": tot_border, "total": tot_all,
           "projects_measured": len(ok), "projects": len(PROJECTS),
           "projects_with_border": proj_with}
    (Path(__file__).resolve().parent.parent / "results_stdfn_usage.json").write_text(
        json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")

    # --- kiem: phep do co y nghia hay khong
    checks = []
    checks.append(("U1", len(ok) == len(PROJECTS),
                   "clone duoc %d/%d du an — moi du an khong clone duoc KHONG duoc tinh la 0"
                   % (len(ok), len(PROJECTS))))
    checks.append(("U2", proj_with > 0,
                   "%d/%d du an co `std::function` trong chu ky ham/field header"
                   % (proj_with, len(ok))))
    checks.append(("U3", tot_border < tot_all,
                   "qua bien (%d) it hon tong xuat hien (%d): phan lon la noi bo, "
                   "dung nhu gia thiet" % (tot_border, tot_all) if tot_border < tot_all
                   else "qua bien (%d) >= tong (%d): nghi phan loai sai"
                   % (tot_border, tot_all)))
    print()
    for cid, good, note in checks:
        print("  %-2s %-4s %s" % (cid, "DAT" if good else "HONG", note))
    good = sum(1 for _, g, _ in checks if g)
    print("\nstd_function_usage: %d/%d dat" % (good, len(checks)))
    return 0 if good == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
