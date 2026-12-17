"""Ba phep do tren du an C++ lon deu CLONE cung 15 repo. Chay rieng le thi moi phep
do phai clone lai tu dau -> ~8-10 phut x 3, va ben trong verify.py (timeout 600 s)
thi hai cai het gio. Day la loi that cua CACH CHAY, khong phai cua phep do.

Giai phap dung: clone MOT lan, luu ra dia, roi ca ba buoc doc tren ban clone do.
Luu theo commit SHA de ket qua tai lap duoc, va de `git fetch` chi tai phan moi.

Dung:
    python theory/_stdfn_corpus.py            # clone + in bao cao
    python theory/_stdfn_corpus.py --clean    # xoa ban clone

Sau khi co ban clone, ba script kia nhan `--corpus DIR`:
    std_function_usage.py    --corpus DIR
    std_function_public.py   --corpus DIR
    std_function_boundary.py --corpus DIR
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import std_function_usage as base  # type: ignore

CORPUS = Path.home() / ".cache" / "vyn-iris" / "stdfn-corpus"


def ensure(name: str, repo: str) -> Path | None:
    """Clone neu chua co; neu co roi thi giu nguyen (khong cap nhat — de ket qua
    tai lap duoc). Tra ve None neu clone that bai."""
    dest = CORPUS / name
    if (dest / ".git").exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["git", "clone", "--depth", "1", "--quiet", repo, str(dest)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        base.CLONE_FAIL[repo] = (r.stderr or "").strip()[:200]
        shutil.rmtree(dest, ignore_errors=True)
        return None
    return dest


def rev(dest: Path) -> str:
    r = subprocess.run(["git", "-C", str(dest), "rev-parse", "HEAD"],
                       capture_output=True, text=True)
    return (r.stdout or "").strip()[:12] or "?"


def main() -> int:
    if "--clean" in sys.argv:
        shutil.rmtree(CORPUS, ignore_errors=True)
        print("da xoa %s" % CORPUS)
        return 0
    print("Kho ban sao: %s" % CORPUS)
    ok = 0
    for name, repo, branch, sub in base.PROJECTS:
        d = ensure(name, repo)
        if d is None:
            print("  %-16s KHONG CLONE DUOC  %s" % (name, base.CLONE_FAIL.get(repo, "")[:100]))
            continue
        ok += 1
        print("  %-16s OK  @%s" % (name, rev(d)))
    print("\n%d/%d du an co ban sao" % (ok, len(base.PROJECTS)))
    return 0 if ok == len(base.PROJECTS) else 1


if __name__ == "__main__":
    sys.exit(main())
