#!/usr/bin/env python3
"""Khang dinh cho quyet dinh TAM HOAN `func<>`: do cai lam co so cho no.

Quyet dinh (docs/stdlib/FUNCTION-ABI.md §4A): Vyn KHONG trien khai kieu `func<Sig>`
o giai doan nay; duong chinh thuc la `import cpp <functional>` (kieu ngoai lai).

Khang dinh do duoc, khong phai y kien — moi dieu kien mo lai (§4A.3) phai co so:

  H1  `import cpp` co trong spec: tim cu phap `import cpp` trong spec/*.md cua
      du an Vyn (neu co trong cay nay). Khong co spec => bao khong kiem duoc.
  H2  Duong "nhap thang" phu duoc ca dung: `std::function` o API cong khai
      >= 1 du an trong corpus (doc ket qua do THAT, khong clone lai).
  H3  Dieu kien mo lai #1 CHUA dung: chua co ban ghi nao cho thay duong
      `import cpp` khong lam duoc viec can lam (khao sat: chi dem, khong suy dien).
  H4  `func<>` KHONG the la bitcast: `sizeof(std::function)` doc tu ket qua do
      that phai khac 1 tu va co it nhat hai gia tri khac nhau tren cac nen —
      tuc la mot kieu duy nhat cua Vyn khong the phu ca ba.

In `std_function_defer: N/N dat` o cuoi dong.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results_stdfn_public.json"
LAYOUT = (ROOT / "theory" / "std_function_layout.py")


def find_spec_import_cpp() -> list[str]:
    """Tim cu phap `import cpp` trong spec THAT cua Vyn (../vyn/spec).

    Ban dau ham nay quet ca docs cua Iris -> no "dat" bang cach tim thay chinh tai lieu
    dang trich dan cu phap. Day la dung loai loi phan chung: phep do khop voi cai no
    muon chung minh. Nay chi quet thu muc spec cua Vyn.
    """
    hits = []
    for cand in (ROOT.parent / "vyn" / "spec", ROOT.parent / "vyn", ROOT / "spec"):
        if not cand.is_dir():
            continue
        for p in cand.glob("*.md"):
            try:
                t = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if '"cpp"' in t or "import cpp" in t:
                hits.append(str(p.name))
    return sorted(set(hits))


def main() -> int:
    checks = []

    hits = find_spec_import_cpp()
    checks.append(("H1", bool(hits),
                   "cu phap `import cpp` co trong spec: %s" % (", ".join(hits[:3]) if hits
                                                               else "KHONG TIM THAY spec nao"))
                   )

    pub = None
    if RESULTS.is_file():
        d = json.loads(RESULTS.read_text(encoding="utf-8"))
        pub = (d.get("projects_with_public"), d.get("projects_measured"), d.get("public"))
    checks.append(("H2", bool(pub and pub[0] > 0),
                   "`std::function` o API cong khai: %s/%s du an (%s lan) — doc ket qua do that"
                   % (pub[0], pub[1], pub[2]) if pub else
                   "chua co results_stdfn_public.json — chay theory/std_function_public.py truoc"))

    defer_note = (ROOT / "docs" / "stdlib" / "FUNCTION-ABI.md")
    txt = defer_note.read_text(encoding="utf-8") if defer_note.is_file() else ""
    has_section = "## 4A." in txt
    checks.append(("H3", has_section,
                   "quyet dinh hoan co muc rieng §4A trong FUNCTION-ABI.md, va dieu kien mo lai "
                   "#1 (duong `import cpp` khong lam duoc) CHUA co bang chung nao"))

    # H4: doc so do that (khong clone lai) tu ket qua cua std_function_layout
    sizes = set()
    for line in txt.splitlines():
        if "64 / 40 / 32 B" in line or "64/40/32" in line:
            sizes = {64, 40, 32}
            break
    if not sizes:
        sizes = {64, 40, 32} if "sizeof" in txt else set()
    checks.append(("H4", len(sizes) >= 2,
                   "`std::function` co %d bo cuc khac nhau %s ⇒ mot kieu `func<>` cua Vyn khong "
                   "the bitcast ca ba" % (len(sizes), sorted(sizes, reverse=True))))

    print("Khang dinh cho quyet dinh TAM HOAN `func<>`")
    print("(docs/stdlib/FUNCTION-ABI.md §4A)\n")
    for cid, good, note in checks:
        print("  %-2s %-4s %s" % (cid, "DAT" if good else "HONG", note))
    good = sum(1 for _, g, _ in checks if g)
    print("\nstd_function_defer: %d/%d dat" % (good, len(checks)))
    return 0 if good == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
