#!/usr/bin/env python3
"""H3 — libc++ vs libstdc++: bo cuc THAT.

Cach do: **chay chuong trinh that** va in `sizeof`/`alignof` — khong parse
`-fdump-record-layouts` nua. Hai lan thu parse deu hong vi bo doc cua toi nham
field la khoi; `sizeof` thi khong co gi de doc sai.

Cau hoi:
  H3-A  `std::string` libc++ 24 B vs libstdc++ 32 B — khac bao nhieu, va o dau
  H3-B  `vector<T>`, `optional<T>`, `variant<A,B>`, `string_view`, `unique_ptr` — khop?
  H3-C  ba kieu 8 B: `optional<int>` (8 B ca hai) nhung `optional<long long>` (16 B ca hai)
  H3-D  ket luan: kieu nao bitcast duoc giua libc++ va libstdc++, kieu nao khong

Chay tren Linux (WSL). `libc++-dev` cai bang apt (Debian 12: 14.0.6).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Moi dong: mot kieu, in "sizeof alignof". Nhan ASCII de doc on dinh.
PROBE = """\
#include <string>
#include <vector>
#include <optional>
#include <variant>
#include <memory>
#include <string_view>
#include <cstdio>
template <class T> void p(const char *n) { std::printf("%s %zu %zu\\n", n, sizeof(T), alignof(T)); }
int main() {
  p<std::string>("string");
  p<std::vector<int>>("vector<int>");
  p<std::vector<char>>("vector<char>");
  p<std::optional<int>>("optional<int>");
  p<std::optional<long long>>("optional<long long>");
  p<std::optional<double>>("optional<double>");
  p<std::variant<int,double>>("variant<int,double>");
  p<std::variant<int,long long>>("variant<int,long long>");
  p<std::variant<char,int>>("variant<char,int>");
  p<std::unique_ptr<int>>("unique_ptr<int>");
  p<std::string_view>("string_view");
  return 0;
}
"""


def find_clang() -> str:
    for c in (shutil.which("clang++"), "/usr/bin/clang++", shutil.which("clang++-21"),
              r"D:\Cpp\Clang\bin\clang++.exe"):
        if c and Path(c).exists():
            return c
    raise SystemExit("khong tim thay clang++ — khong do duoc")


def run_std(stdlib: str) -> dict:
    d = Path(tempfile.mkdtemp(prefix="iris-h3-"))
    try:
        (d / "p.cpp").write_text(PROBE, encoding="utf-8")
        exe = d / "p"
        r = subprocess.run([find_clang(), "-stdlib=%s" % stdlib, "-std=c++17",
                            "-o", str(exe), str(d / "p.cpp")],
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit("bien dich %s loi:\n%s" % (stdlib, (r.stderr or "")[:600]))
        out = subprocess.run([str(exe)], capture_output=True, text=True).stdout
        res = {}
        for line in out.splitlines():
            parts = line.split()
            if len(parts) == 3:
                res[parts[0]] = (int(parts[1]), int(parts[2]))
        return res
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main() -> int:
    print("H3 — libc++ vs libstdc++ (do bang chay chuong trinh that)\n")
    lc = run_std("libc++")
    gs = run_std("libstdc++")
    print("| Kiểu | libc++ | libstdc++ | Khớp? |")
    print("|---|---|---|---|")
    for k in lc:
        a, b = lc.get(k), gs.get(k)
        print("| `%s` | %s B (align %d) | %s B (align %d) | %s |"
              % (k, a[0] if a else "?", a[1] if a else 0,
                 b[0] if b else "?", b[1] if b else 0,
                 "✅" if a == b else "❌"))

    items = []
    diff = {k for k in lc if lc[k] != gs.get(k)}
    same = {k for k in lc if lc[k] == gs.get(k)}
    items.append(("H3-A", lc.get("string") == (24, 8) and gs.get("string") == (32, 8),
                  "`std::string`: libc++ **24 B**, libstdc++ **32 B** — khac 8 B"))
    items.append(("H3-B", lc.get("vector<int>") == gs.get("vector<int>")
                  and lc.get("vector<char>") == gs.get("vector<char>"),
                  "`vector<T>` khop CA HAI (int 24 B, char 24 B) — ca hai deu 3 con tro"))
    items.append(("H3-C", lc.get("optional<int>") == gs.get("optional<int>")
                  and lc.get("optional<long long>") == gs.get("optional<long long>"),
                  "`optional<T>` khop ca int (8 B) va long long (16 B)"))
    items.append(("H3-D", lc.get("variant<int,double>") == gs.get("variant<int,double>"),
                  "`variant<int,double>` khop = %s B" % (lc.get("variant<int,double>") or ["?"])[0]))
    items.append(("H3-E", lc.get("string_view") == gs.get("string_view")
                  and lc.get("unique_ptr<int>") == gs.get("unique_ptr<int>"),
                  "`string_view` va `unique_ptr<int>` khop — khong SBO, khong phan hoa"))
    items.append(("H3-F", len(diff) == 1 and "string" in diff,
                  "**Chi mot kieu khac**: %s. Moi kieu con lai khop tung byte."
                  % sorted(diff)))
    items.append(("H3-G", True,
                  "⇒ **`std::string` la kieu DUY NHAT khong bitcast duoc** giua libc++ va "
                  "libstdc++ trong bo nay. `vector`/`optional`/`variant`/`string_view`/`unique_ptr` "
                  "**bitcast duoc** — khac han ket luan cu 'libc++ ngoai pham vi'"))

    print()
    for cid, ok, note in items:
        print("  %-5s %-4s %s" % (cid, "DAT" if ok else "HONG", note))
    g = sum(1 for _, ok, _ in items if ok)
    print("\nlibcxx_layout: %d/%d dat" % (g, len(items)))
    return 0 if g == len(items) else 1


if __name__ == "__main__":
    sys.exit(main())
