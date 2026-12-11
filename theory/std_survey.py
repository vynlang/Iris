#!/usr/bin/env python3
"""Khao sat cac kieu std con lai: kich thuoc, align, va tinh chat lifetime.

Muc dich: tra loi "kieu nao co the bitcast sang C++, kieu nao khong" bang so do
chu khong bang cam nhan. Ba cot quyet dinh:
  - size/align  : co cung hinh dang bit khong
  - trivial_copy: memcpy duoc khong (di chuyen qua bien khong can ham)
  - trivial_dtor: Vyn co phai goi ham huy cua C++ khong

Chay: python theory/std_survey.py
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from abi_crosslink import find_vcvars  # noqa: E402

TYPES = [
    ("unique_ptr<int>", "std::unique_ptr<int>"),
    ("unique_ptr<int, fn>", "std::unique_ptr<int, void(*)(int*)>"),
    ("shared_ptr<int>", "std::shared_ptr<int>"),
    ("function<int(int)>", "std::function<int(int)>"),
    ("optional<int>", "std::optional<int>"),
    ("variant<int,double>", "std::variant<int, double>"),
    ("map<int,int>", "std::map<int, int>"),
    ("unordered_map<int,int>", "std::unordered_map<int, int>"),
    ("deque<int>", "std::deque<int>"),
    ("list<int>", "std::list<int>"),
    ("array<int,4>", "std::array<int, 4>"),
    ("wstring", "std::wstring"),
    ("u16string", "std::u16string"),
    ("pair<int,long long>", "std::pair<int, long long>"),
    ("tuple<int,int,int>", "std::tuple<int, int, int>"),
]

PROBE = r"""
#include <cstdio>
#include <cstddef>
#include <memory>
#include <functional>
#include <optional>
#include <variant>
#include <map>
#include <unordered_map>
#include <deque>
#include <list>
#include <array>
#include <string>
#include <tuple>
#include <type_traits>
#include <utility>

template <class T>
void row(const char* name) {
    std::printf("%s|%zu|%zu|%d|%d\n", name, sizeof(T), alignof(T),
                (int)std::is_trivially_copyable<T>::value,
                (int)std::is_trivially_destructible<T>::value);
}

int main() {
%ROWS%
    return 0;
}
"""


def source() -> str:
    rows = "\n".join('    row<%s>("%s");' % (ty, name) for name, ty in TYPES)
    return PROBE.replace("%ROWS%", rows)


def build_and_run(arch: str):
    vc = find_vcvars(arch)
    if vc is None:
        sys.exit("khong thay vcvars cho " + arch)
    work = Path(tempfile.mkdtemp(prefix="iris-survey-"))
    src = work / "survey.cpp"
    src.write_text(source(), encoding="utf-8")
    exe = work / "survey.exe"
    cmd = '"{0}" >nul 2>&1 && cl /nologo /std:c++20 /MD /O1 /EHsc /nologo "{1}" /Fe"{2}"'.format(
        vc, src, exe)
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, cwd=str(work))
    if r.returncode != 0 or not exe.exists():
        sys.exit("bien dich that bai (%s):\n%s\n%s" % (arch, r.stdout, r.stderr))
    out = subprocess.run([str(exe)], capture_output=True, text=True)
    rows = []
    for line in out.stdout.splitlines():
        parts = line.strip().split("|")
        if len(parts) == 5:
            rows.append((parts[0], int(parts[1]), int(parts[2]), int(parts[3]), int(parts[4])))
    return rows


def verdict(size: int, align: int, tc: int, td: int) -> str:
    if tc and td:
        return "bitcast duoc"
    if size <= 2 * align:
        return "mot con tro + ngu nghia rieng"
    return "phai chuyen nhuong tuong minh"


def main() -> int:
    data = {arch: build_and_run(arch) for arch in ("x64", "x86")}
    print("| Kieu | x64 | x86 | trivial copy/dtor | Ket luan so bo |")
    print("|---|---|---|---|---|")
    for i, (name, _) in enumerate(TYPES):
        a = data["x64"][i]
        b = data["x86"][i]
        print("| `%s` | %d B / align %d | %d B / align %d | %s / %s | %s |"
              % (name, a[1], a[2], b[1], b[2],
                 "co" if a[3] else "khong", "co" if a[4] else "khong",
                 verdict(a[1], a[2], a[3], a[4])))
    print()
    print("Luu y: 'bitcast duoc' o day chi la dieu kien *can* (kieu khong co ham huy, khong co")
    print("allocator an). Dieu kien *du* la Vyn phai tu hien thuc dung ngu nghia cua kieu do")
    print("(cap phat, giai phong, tang truong) — xem STRING-VEC-ABI.md S10.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
