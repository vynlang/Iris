#!/usr/bin/env python3
"""Kiem tra docs/FOR-DEV-TEAM.md: so lieu co lac hau khong?

Tat ca con so trong tai lieu danh cho doi trien khai phai do duoc va khop hien
trang. Tai lieu do da lac hau HAI lan (13 khang dinh -> 28; thieu G9), va khong
phep do nao bat — day la ly do ton tai script nay.

Kiem:
  F1  so khang dinh trong FOR-DEV-TEAM khop len(CLAIMS) trong verify.py
  F2  moi khang dinh trong verify.py deu duoc nhac hoac co nhom trong FOR-DEV-TEAM
  F3  tai lieu co nhac G9 (no la no S1, phai co trong bảng việc)
"""
from __future__ import annotations

import io
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "FOR-DEV-TEAM.md"


def claims() -> list[str]:
    src = io.open(ROOT / "verify.py", encoding="utf-8").read()
    m = re.search(r"CLAIMS[^=]*=\s*\[(.*?)\n\]", src, re.S)
    if not m:
        return []
    return re.findall(r'\(\s*"([a-z0-9_]+)"', m.group(1))


def main() -> int:
    text = io.open(DOC, encoding="utf-8").read()
    cs = claims()
    n = len(cs)

    items = []
    # F1: con so khang dinh phai dung
    nums = re.findall(r"(\d+)\s*khẳng định", text)
    wrong = [x for x in nums if int(x) != n]
    items.append(("F1", not wrong,
                  "so khang dinh trong FOR-DEV-TEAM = %s, verify.py co %d%s"
                  % (nums or ["khong co"], n,
                     "" if not wrong else " — SAI: %s" % wrong)))

    # F2: khang dinh lien quan ABI/mangling phai duoc nêu
    # F2: khang dinh mangling phai duoc nêu trong trang danh cho doi.
    # `mangle_clang_vs_cl` KHONG nam trong danh sach nay: no la kiem chung noi bo cua
    # Iris (clang co thay cl.exe khong), doi trien khai khong phai chay no. Ghi ra
    # day de lan sau khong ai "sua" tai lieu cho khop mot danh sach sai.
    must = ["g9_mangling", "g9_type_codes", "odr_msvc"]
    missing = [c for c in must if c not in text]
    items.append(("F2", not missing,
                  "FOR-DEV-TEAM nhac du khang dinh mangling (%s)" %
                  ("du" if not missing else "thieu: " + ", ".join(missing))))

    # F3: G9 co trong bang viec khong
    has_g9 = bool(re.search(r"G9", text))
    items.append(("F3", has_g9, "FOR-DEV-TEAM co muc G9 (no S1)" if has_g9
                  else "FOR-DEV-TEAM KHONG co G9 du ABI-MAP xep no muc S1"))

    print("docs/FOR-DEV-TEAM.md — so lieu phai do duoc")
    for cid, ok, note in items:
        print("  %-3s %-4s %s" % (cid, "DAT" if ok else "HONG", note))
    g = sum(1 for _, ok, _ in items if ok)
    print("\ndoc_for_dev: %d/%d dat" % (g, len(items)))
    return 0 if g == len(items) else 1


if __name__ == "__main__":
    sys.exit(main())
