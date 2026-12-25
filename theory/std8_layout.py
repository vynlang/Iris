#!/usr/bin/env python3
"""Fixture STD8: bo cuc + calling convention cua 8 kieu std/ + rt.__vyn_file (Vyn 0.7.0).

Do bang stage 1 build tu nguon 0.7.0 (khong sua gi trong kho vyn):
  - compile 10 module std/ (alloc, arena, vector, string, slice, unique_ptr,
    optional, expected, hash_map, hash_set) thanh .vym + .obj trong thu muc tam,
  - sinh probe Vyn, chay --llvm cho ca win-x64 lan linux-x64,
  - doc `%struct.*` + sizeof/alignof + GEP: tinh layout theo luat LLVM
    (ptr=8/8, i64=8/8, i32=4/4, i1=1/1 -> Win64 = Linux) va so voi so ky vong,
  - doc `define` take/make: Vyn KHONG phat byval/sret/coerce/inalloca,
  - asm (clang -S -O2, hai target): thanh ghi cua tham so + thanh ghi tra ve,
  - probe rieng cho `slice<int32>`:
      Win64: --llvm loi `type mangling is out of scope for H6.2b` (van ghi IR mot phan),
      Linux: --llvm exit 0 nhung IR co declare trung -> clang tu choi,
      layout 16/8 lay tu `%struct.slice_int32_t_` trong IR mot phan;
      asm lay tu mirror `slicep<T>` { T* data_; uint64 len_; } (dung layout),
  - probe thu tu import (S-F1): sizeof(string) 24 hay 32 tuy import arena truoc;
    struct co truong Arena bi tinh 0 byte,
  - doc `%struct.__vyn_file` + chu ky __vyn_file_open_read/close tu std/rt.vyn.

Chay: python theory/std8_layout.py [--expect bug|fixed]
Dat IRIS_VYN tro toi stage 1 build tu nguon 0.7.0;
IRIS_VYN_STD tro toi std/ cua kho nguon (mac dinh D:\\project\\Ivy\\ivyc\\std).

--expect bug (mac dinh, hoac IRIS_STD8_EXPECT=bug): ky vong = hanh vi 0.7.0 do duoc
  (S-F1 con bug: sf1:* = 24/32/24/32/8/16), 123/123.
--expect fixed (hoac IRIS_STD8_EXPECT=fixed): ky vong = sau khi Vyn sua S-F1
  (sf1:* = 32/32/32/32/16/16); cac nhom khac giu nguyen. sf2:* chua co che do
  fixed (se bo sung khi S-F2 duoc sua).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from abi_fixtures import VYN  # noqa: E402

BT = chr(96)
STD = os.environ.get("IRIS_VYN_STD") or r"D:\project\Ivy\ivyc\std"
CLANG = (os.environ.get("IRIS_CLANG") or shutil.which("clang++")
         or r"D:\Cpp\Clang\bin\clang++.exe")

PLATS = {
    "win": ([], "x86_64-pc-windows-msvc"),
    "linux": (["--platform", "linux-x64"], "x86_64-unknown-linux-gnu"),
}
MODULES = ["alloc", "arena", "vector", "string", "slice", "unique_ptr",
           "optional", "expected", "hash_map", "hash_set"]

# ---------------------------------------------------------------- probe Vyn

MAIN_SRC = r'''#pragma vyn cnumber

import arena;
import vector;
import string;
import unique_ptr;
import optional;
import expected;
import hash_map;
import hash_set;

struct F { uint64 handle; };

extern "C" int64 sz_arena() { return sizeof(Arena); }
extern "C" int64 al_arena() { return alignof(Arena); }
extern "C" int64 sz_string() { return sizeof(string); }
extern "C" int64 al_string() { return alignof(string); }
extern "C" int64 sz_vector() { return sizeof(vector<int32>); }
extern "C" int64 al_vector() { return alignof(vector<int32>); }
extern "C" int64 sz_uptr() { return sizeof(unique_ptr<int32>); }
extern "C" int64 al_uptr() { return alignof(unique_ptr<int32>); }
extern "C" int64 sz_opt() { return sizeof(optional<int32>); }
extern "C" int64 al_opt() { return alignof(optional<int32>); }
extern "C" int64 sz_opt64() { return sizeof(optional<int64>); }
extern "C" int64 al_opt64() { return alignof(optional<int64>); }
extern "C" int64 sz_exp() { return sizeof(expected<int32, int32>); }
extern "C" int64 al_exp() { return alignof(expected<int32, int32>); }
extern "C" int64 sz_exp64() { return sizeof(expected<int64, int32>); }
extern "C" int64 al_exp64() { return alignof(expected<int64, int32>); }
extern "C" int64 sz_hmap() { return sizeof(hash_map<int32, int32>); }
extern "C" int64 al_hmap() { return alignof(hash_map<int32, int32>); }
extern "C" int64 sz_hset() { return sizeof(hash_set<int32>); }
extern "C" int64 al_hset() { return alignof(hash_set<int32>); }
extern "C" int64 sz_file() { return sizeof(F); }
extern "C" int64 al_file() { return alignof(F); }

extern "C" void touch_vector(uint64 a) { unsafe { vector<int32>* p = (vector<int32>*)a; p->data_ = (int32*)0; p->len_ = 1; p->cap_ = 2; p->arena_.head_ = 3; } }
extern "C" void touch_string(uint64 a) { unsafe { string* p = (string*)a; p->data_ = (char*)0; p->len_ = 1; p->cap_ = 2; p->arena_.head_ = 3; } }
extern "C" void touch_uptr(uint64 a) { unsafe { unique_ptr<int32>* p = (unique_ptr<int32>*)a; p->raw_ = (int32*)0; } }
extern "C" void touch_opt(uint64 a) { unsafe { optional<int32>* p = (optional<int32>*)a; p->hasValue = true; p->value = 1; } }
extern "C" void touch_opt64(uint64 a) { unsafe { optional<int64>* p = (optional<int64>*)a; p->hasValue = true; p->value = 1; } }
extern "C" void touch_exp(uint64 a) { unsafe { expected<int32, int32>* p = (expected<int32, int32>*)a; p->hasValue = true; p->value = 1; p->error = 2; } }
extern "C" void touch_hmap(uint64 a) { unsafe { hash_map<int32, int32>* p = (hash_map<int32, int32>*)a; p->keys_ = (int32*)0; p->vals_ = (int32*)0; p->states_ = (char*)0; p->cap_ = 1; p->count_ = 2; p->arena_.head_ = 3; } }
extern "C" void touch_hset(uint64 a) { unsafe { hash_set<int32>* p = (hash_set<int32>*)a; p->keys_ = (int32*)0; p->states_ = (char*)0; p->cap_ = 1; p->count_ = 2; p->arena_.head_ = 3; } }

extern "C" int32 take_vector(vector<int32> v) { unsafe { return (int32)v.len_; } }
extern "C" int32 take_string(string v) { unsafe { return (int32)v.len_; } }
extern "C" int32 take_uptr(unique_ptr<int32> v) { unsafe { return (int32)(uint64)v.raw_; } }
extern "C" int32 take_opt(optional<int32> v) { return v.value; }
extern "C" int32 take_exp(expected<int32, int32> v) { return v.value + v.error; }
extern "C" int32 take_hmap(hash_map<int32, int32> v) { unsafe { return (int32)v.cap_; } }
extern "C" int32 take_hset(hash_set<int32> v) { unsafe { return (int32)v.cap_; } }

extern "C" vector<int32> make_vector() { vector<int32> x; return x; }
extern "C" string make_string() { string x; return x; }
extern "C" unique_ptr<int32> make_uptr() { unique_ptr<int32> x; return x; }
extern "C" optional<int32> make_opt() { optional<int32> o; o.hasValue = true; o.value = 7; return o; }
extern "C" expected<int32, int32> make_exp() { expected<int32, int32> e; e.hasValue = true; e.value = 7; e.error = 9; return e; }
extern "C" hash_map<int32, int32> make_hmap() { hash_map<int32, int32> x; return x; }
extern "C" hash_set<int32> make_hset() { hash_set<int32> x; return x; }
'''

SLICE_SRC = r'''#pragma vyn cnumber
import slice;
extern "C" int64 sz() { return sizeof(slice<int32>); }
extern "C" int64 al() { return alignof(slice<int32>); }
'''

SLICEP_MODULE = r'''#pragma vyn cnumber
export module slicep;
export template <typename T>
struct slicep {
    T* data_;
    uint64 len_;
    slicep() { unsafe { this.data_ = (T*)0; } this.len_ = 0; }
    slicep(T* p, uint64 n) { this.data_ = p; this.len_ = n; }
    slicep(slicep<T> other) { this.data_ = other.data_; this.len_ = other.len_; }
    uint64 len() { return this.len_; }
};
'''

SLICEP_SRC = r'''#pragma vyn cnumber
import slicep;
extern "C" int32 takesp(slicep<int32> v) { unsafe { return (int32)v.len_; } }
extern "C" slicep<int32> makesp() { slicep<int32> s; return s; }
'''

# S-F1: so sizeof(string) / sizeof(struct co Arena) theo thu tu import
ORDER_SRC = {
    "s_only": '#pragma vyn cnumber\nimport string;\nextern "C" int64 sz() { return sizeof(string); }\n',
    "a_s": '#pragma vyn cnumber\nimport arena;\nimport string;\nextern "C" int64 sz() { return sizeof(string); }\n',
    "s_a": '#pragma vyn cnumber\nimport string;\nimport arena;\nextern "C" int64 sz() { return sizeof(string); }\n',
    "v_s": '#pragma vyn cnumber\nimport vector;\nimport string;\nextern "C" int64 sz() { return sizeof(string); }\n',
    "pre_arena": '#pragma vyn cnumber\nimport arena;\nstruct Pre { Arena a; uint64 b; };\nextern "C" int64 sz() { return sizeof(Pre); }\n',
    "pre_plain": '#pragma vyn cnumber\nstruct A { uint64 x; };\nstruct B { A a; uint64 b; };\nextern "C" int64 sz() { return sizeof(B); }\n',
}

# S-F1: ky vong theo che do. "bug" = hanh vi 0.7.0 do duoc (mac dinh);
# "fixed" = sau khi Vyn sua S-F1 (truong Arena duoc tinh, sizeof khong phu thuoc
# thu tu import).
SF1_FIELDS = [
    ("s_only", "string-only", "import string; sizeof(string)"),
    ("a_s", "arena-then-string", "import arena; import string; sizeof(string)"),
    ("s_a", "string-then-arena", "import string; import arena; sizeof(string)"),
    ("v_s", "vector-then-string", "import vector; import string; sizeof(string)"),
    ("pre_arena", "arena-field", "struct Pre { Arena a; uint64 b; } sizeof"),
    ("pre_plain", "nested-plain", "struct A{u64}; struct B{A a; u64 b;} sizeof"),
]
SF1_WANT = {
    "bug": {"s_only": 24, "a_s": 32, "s_a": 24, "v_s": 32,
            "pre_arena": 8, "pre_plain": 16},
    "fixed": {"s_only": 32, "a_s": 32, "s_a": 32, "v_s": 32,
              "pre_arena": 16, "pre_plain": 16},
}
EXPECT_MODES = ("bug", "fixed")

# ------------------------------------------------------- layout tu %struct.*

PRIM = {"ptr": (8, 8), "i64": (8, 8), "i32": (4, 4), "i16": (2, 2),
        "i8": (1, 1), "i1": (1, 1), "i128": (16, 16),
        "float": (4, 4), "double": (8, 8)}


def parse_structs(ir: str) -> dict:
    out = {}
    for m in re.finditer(r"^(%struct\.[\w.]+)\s*=\s*type\s*\{(.*?)\}\s*$", ir, re.M):
        out[m.group(1)] = [f.strip() for f in m.group(2).split(",") if f.strip()]
    return out


def type_size(ty: str, structs: dict, seen=()) -> tuple:
    if ty in PRIM:
        return PRIM[ty]
    if ty in structs:
        if ty in seen:
            raise ValueError("struct vong: " + ty)
        return struct_layout(structs[ty], structs, seen + (ty,))
    raise ValueError("kieu chua biet: " + ty)


def struct_layout(fields: list, structs: dict, seen=()) -> tuple:
    off, al = 0, 1
    for f in fields:
        sz, fa = type_size(f, structs, seen)
        off = (off + fa - 1) // fa * fa
        off += sz
        al = max(al, fa)
    return (off + al - 1) // al * al, al


def struct_offsets(fields: list, structs: dict) -> list:
    offs = []
    off = 0
    for f in fields:
        sz, fa = type_size(f, structs)
        off = (off + fa - 1) // fa * fa
        offs.append(off)
        off += sz
    return offs


# (ten, struct IR, truong ky vong, (size, align) ky vong)
LAYOUT = [
    ("string", "%struct.string",
     ["ptr", "i64", "i64", "%struct.Arena"], (32, 8)),
    ("vector<int32>", "%struct.vector_int32_t_",
     ["ptr", "i64", "i64", "%struct.Arena"], (32, 8)),
    ("slice<int32>", "%struct.slice_int32_t_",
     ["ptr", "i64"], (16, 8)),
    ("unique_ptr<int32>", "%struct.unique_ptr_int32_t_",
     ["ptr"], (8, 8)),
    ("optional<int32>", "%struct.optional_int32_t_",
     ["i1", "i32"], (8, 4)),
    ("optional<int64>", "%struct.optional_int64_t_",
     ["i1", "i64"], (16, 8)),
    ("expected<int32,int32>", "%struct.expected_int32_t_int32_t_",
     ["i1", "i32", "i32"], (12, 4)),
    ("expected<int64,int32>", "%struct.expected_int64_t_int32_t_",
     ["i1", "i64", "i32"], (24, 8)),
    ("hash_map<int32,int32>", "%struct.hash_map_int32_t_int32_t_",
     ["ptr", "ptr", "ptr", "i64", "i64", "%struct.Arena"], (48, 8)),
    ("hash_set<int32>", "%struct.hash_set_int32_t_",
     ["ptr", "ptr", "i64", "i64", "%struct.Arena"], (40, 8)),
]

SIZEOF_WANT = {
    "sz_arena": 8, "al_arena": 8,
    "sz_string": 32, "al_string": 8,
    "sz_vector": 32, "al_vector": 8,
    "sz_uptr": 8, "al_uptr": 8,
    "sz_opt": 8, "al_opt": 4,
    "sz_opt64": 16, "al_opt64": 8,
    "sz_exp": 12, "al_exp": 4,
    "sz_exp64": 24, "al_exp64": 8,
    "sz_hmap": 48, "al_hmap": 8,
    "sz_hset": 40, "al_hset": 8,
    "sz_file": 8, "al_file": 8,
}

# Thanh ghi cua tham so cho mot field cu the (asm -O2).
TAKE_REG = {
    "win": {"take_vector": ["%rdx"], "take_string": ["%rdx"],
            "take_uptr": ["%rcx"], "take_opt": ["%edx"],
            "take_exp": ["%rdx", "%r8"], "take_hmap": ["%r9"],
            "take_hset": ["%r8"]},
    "linux": {"take_vector": ["%rsi"], "take_string": ["%rsi"],
              "take_uptr": ["%rdi"], "take_opt": ["%esi"],
              "take_exp": ["%rsi", "%rdx"], "take_hmap": ["%rcx"],
              "take_hset": ["%rdx"]},
}

FORBIDDEN = ("byval", "sret", "coerce", "inalloca")


# ------------------------------------------------------------------ helpers

def vyn_run(plat: str, args: list) -> subprocess.CompletedProcess:
    flags = PLATS[plat][0]
    return subprocess.run([VYN, *flags, *args], capture_output=True, text=True)


def asm_of(ll_path: Path, plat: str, opt: str) -> str:
    asm = ll_path.with_suffix(".s")
    r = subprocess.run([CLANG, "-target", PLATS[plat][1], "-x", "ir",
                        "-S", opt, str(ll_path), "-o", str(asm)],
                       capture_output=True, text=True)
    if r.returncode != 0 or not asm.exists():
        return ""
    return asm.read_text(encoding="utf-8", errors="replace")


def asm_body(asm: str, fn: str) -> str:
    lines = asm.splitlines()
    out, on = [], False
    for ln in lines:
        if not on:
            if re.match(r"^%s:\s*(#.*)?$" % re.escape(fn), ln):
                on = True
            continue
        s = ln.strip()
        if (s.startswith(".seh_endproc") or s.startswith(".Lfunc_end")
                or re.match(r"^\.(?:size|globl|def|section|addrsig)\b", s)):
            break
        if not s or s.startswith(".") or s.startswith(";") or s.startswith("#"):
            continue
        out.append(s.split("#")[0].rstrip())
    return "\n".join(x for x in out if x)


def defines(ir: str) -> dict:
    """ten ham -> dong `define ...` (mot dong)."""
    res = {}
    for m in re.finditer(r"^(define\s+.*)$", ir, re.M):
        line = m.group(1).rstrip()
        nm = re.search(r"@\"?([A-Za-z0-9_.$]+)\"?\(", line)
        if nm:
            res[nm.group(1)] = line
    return res


def impl_i64(ir: str, fn: str):
    m = re.search(r"define i64 @%s\(\)\s*\{(.*?)\n\}" % re.escape(fn), ir, re.S)
    if not m:
        return None
    r = re.search(r"ret i64 (\d+)", m.group(1))
    return int(r.group(1)) if r else None


def parse_expect(argv: list) -> tuple:
    """Tra ve (expect, loi). expect = bug|fixed; loi = None hoac thong bao."""
    expect = os.environ.get("IRIS_STD8_EXPECT", "bug").strip().lower()
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--expect" and i + 1 < len(argv):
            expect = argv[i + 1]
            i += 2
        elif a.startswith("--expect="):
            expect = a.split("=", 1)[1]
            i += 1
        elif a in ("-h", "--help"):
            return "help", None
        else:
            return None, "doi so khong nhan: %s (xem --help)" % a
    expect = expect.strip().lower()
    if expect not in EXPECT_MODES:
        return None, "--expect khong hop le: %s (chon: %s)" % (
            expect, ", ".join(EXPECT_MODES))
    return expect, None


def print_usage() -> None:
    print("Chay: python theory/std8_layout.py [--expect bug|fixed]")
    print("  bug   (mac dinh) ky vong = hanh vi 0.7.0 (S-F1 con bug):")
    print("        sf1:* = 24/32/24/32/8/16  -> 123/123")
    print("  fixed ky vong = sau khi Vyn sua S-F1:")
    print("        sf1:* = 32/32/32/32/16/16 -> 123/123 khi S-F1 da sua")
    print("  hoac dat bien moi truong IRIS_STD8_EXPECT=bug|fixed")
    print("  sf2:* chua co che do fixed (se bo sung khi S-F2 duoc sua).")


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    expect, err = parse_expect(argv)
    if err:
        print(err)
        return 2
    if expect == "help":
        print_usage()
        return 0
    if not Path(VYN).exists():
        print("khong thay compiler Vyn: %s" % VYN)
        print("dat IRIS_VYN tro toi stage 1 build tu nguon 0.7.0.")
        return 2
    if not Path(STD).is_dir():
        print("khong thay std/: %s" % STD)
        print("dat IRIS_VYN_STD tro toi std/ cua kho nguon.")
        return 2
    if not (Path(CLANG).exists() or shutil.which(CLANG)):
        print("khong thay clang++ (%s) - can clang de ha IR thanh asm." % CLANG)
        return 2

    work = Path(tempfile.mkdtemp(prefix="iris-std8-"))
    rows = []          # (ten, ok, chi tiet)

    def add(name: str, ok: bool, detail: str):
        rows.append((name, ok, detail))

    mods, irl, asml, ops = {}, {}, {}, {}
    for plat in ("win", "linux"):
        d = work / "mod" / plat
        d.mkdir(parents=True)
        ok = True
        for mod in MODULES:
            obj = d / (mod + ".obj")
            r = vyn_run(plat, ["-I", str(d), "-I", str(STD), "-c",
                               "-o", str(obj), str(Path(STD) / (mod + ".vyn"))])
            if r.returncode != 0 or not obj.exists():
                ok = False
        # module mirror slicep<T>
        mir = work / "mirror"
        mir.mkdir(exist_ok=True)
        (mir / "slicep.vyn").write_text(SLICEP_MODULE, encoding="utf-8")
        r = vyn_run(plat, ["-I", str(mir), "-I", str(d), "-I", str(STD),
                           "-c", "-o", str(d / "slicep.obj"),
                           str(mir / "slicep.vyn")])
        if r.returncode != 0 or not (d / "slicep.obj").exists():
            ok = False
        mods[plat] = ok
        add("mod:" + plat, ok, "10 module std/ + slicep -> .vym/.obj")

    if not all(mods.values()):
        for plat in ("win", "linux"):
            if not mods[plat]:
                print("khong compile duoc module cho", plat)
        print("khong the tiep tuc.")
        shutil.rmtree(work, ignore_errors=True)
        return 2

    src = work / "src"
    src.mkdir()

    # ---- probe chinh (khong import slice) ----
    for plat in ("win", "linux"):
        p = src / "main.vyn"
        p.write_text(MAIN_SRC, encoding="utf-8")
        out = work / ("main_%s.ll" % plat)
        r = vyn_run(plat, ["-I", str(work / "mod" / plat), "-I", str(STD),
                           "--llvm", str(p), "-o", str(out)])
        irl[plat] = out.read_text(encoding="utf-8", errors="replace") if out.exists() else ""
        add("ir:main:" + plat, r.returncode == 0 and bool(irl[plat]),
            "probe chinh --llvm exit %d" % r.returncode)
        asml[plat] = asm_of(out, plat, "-O2") if out.exists() else ""

    # ---- layout tu %struct.* (hai nen, ca slice tu probe rieng) ----
    slice_ir = {}
    for plat in ("win", "linux"):
        p = src / "a_slice.vyn"
        p.write_text(SLICE_SRC, encoding="utf-8")
        out = work / ("a_slice_%s.ll" % plat)
        r = vyn_run(plat, ["-I", str(work / "mod" / plat), "-I", str(STD),
                           "--llvm", str(p), "-o", str(out)])
        slice_ir[plat] = ((r.returncode, r.stderr, out.read_text(encoding="utf-8",
                          errors="replace") if out.exists() else ""))

    for plat in ("win", "linux"):
        ir = irl[plat]
        structs = parse_structs(ir)
        structs.update(parse_structs(slice_ir[plat][2]))
        for name, sname, want_fields, want_sz in LAYOUT:
            got_fields = structs.get(sname)
            ok = got_fields == want_fields
            try:
                sz, al = type_size(sname, structs)
                ok = ok and (sz, al) == want_sz
                detail = "%s = { %s } -> %d/%d" % (
                    sname.replace("%struct.", ""), ", ".join(got_fields or ["?"]), sz, al)
            except Exception as e:  # noqa: BLE001
                ok = False
                detail = "khong tinh duoc: %s" % e
            if got_fields != want_fields:
                detail += " (truong thuc te: %s)" % (got_fields,)
            add("layout:%s:%s" % (plat, name), ok, detail)

        # sizeof / alignof (fold trong IR)
        for fn, want in SIZEOF_WANT.items():
            got = impl_i64(ir, fn)
            add("sizeof:%s:%s" % (plat, fn), got == want,
                "IR ret %s, ky vong %d" % (got, want))

    # ---- IR: define take/make khong co byval/sret/coerce/inalloca ----
    for plat in ("win", "linux"):
        defs = defines(irl[plat])
        bad = []
        seen = 0
        for nm, line in defs.items():
            if nm.startswith("take_") or nm.startswith("make_"):
                seen += 1
                for tok in FORBIDDEN:
                    if re.search(r"\b%s\b" % tok, line):
                        bad.append("%s:%s" % (nm, tok))
        # chu ky ky vong: tra struct nguyen (khong phai ptr)
        sigs_ok = (
            defs.get("take_vector", "").startswith("define i32 @take_vector(%struct.vector_int32_t_ %arg0)")
            and defs.get("take_string", "").startswith("define i32 @take_string(%struct.string %arg0)")
            and defs.get("take_uptr", "").startswith("define i32 @take_uptr(%struct.unique_ptr_int32_t_ %arg0)")
            and defs.get("take_opt", "").startswith("define i32 @take_opt(%struct.optional_int32_t_ %arg0)")
            and defs.get("take_exp", "").startswith("define i32 @take_exp(%struct.expected_int32_t_int32_t_ %arg0)")
            and defs.get("take_hmap", "").startswith("define i32 @take_hmap(%struct.hash_map_int32_t_int32_t_ %arg0)")
            and defs.get("take_hset", "").startswith("define i32 @take_hset(%struct.hash_set_int32_t_ %arg0)")
            and defs.get("make_vector", "").startswith("define %struct.vector_int32_t_ @make_vector()")
            and defs.get("make_string", "").startswith("define %struct.string @make_string()")
            and defs.get("make_uptr", "").startswith("define %struct.unique_ptr_int32_t_ @make_uptr()")
            and defs.get("make_opt", "").startswith("define %struct.optional_int32_t_ @make_opt()")
            and defs.get("make_exp", "").startswith("define %struct.expected_int32_t_int32_t_ @make_exp()")
            and defs.get("make_hmap", "").startswith("define %struct.hash_map_int32_t_int32_t_ @make_hmap()")
            and defs.get("make_hset", "").startswith("define %struct.hash_set_int32_t_ @make_hset()")
        )
        add("ir:def:%s" % plat, seen == 14 and sigs_ok and not bad,
            "%d define take_/make_, chu ky struct nguyen%s"
            % (seen, "" if not bad else "; thuoc tinh la: " + ", ".join(bad)))

    # ---- asm: thanh ghi tham so (take) ----
    for plat in ("win", "linux"):
        for fn, regs in TAKE_REG[plat].items():
            body = asm_body(asml[plat], fn)
            ok = bool(body) and all(r in body for r in regs)
            add("asm:%s:%s" % (plat, fn), ok,
                "thanh ghi %s%s" % (", ".join(regs),
                                    "" if body else " (khong doc duoc asm)"))

    # ---- asm: thanh ghi tra ve (make) ----
    for plat in ("win", "linux"):
        asm = asml[plat]
        sret_reg = "%rcx" if plat == "win" else "%rdi"
        for fn in ("make_vector", "make_string", "make_hmap", "make_hset"):
            body = asm_body(asm, fn)
            ok = bool(body) and sret_reg in body and "retq" in body
            add("ret:%s:%s" % (plat, fn), ok,
                "tra qua con tro an %s (sret)" % sret_reg)
        body = asm_body(asm, "make_uptr")
        ok = bool(re.search(r"movq\s+[^,\n]*\(%rsp\), %rax", body)) and "retq" in body
        add("ret:%s:make_uptr" % plat, ok,
            "tra raw ptr trong %rax (Vyn struct 8 B), khong sret")
        body = asm_body(asm, "make_opt")
        ok = ("%al" in body and "%edx" in body and "retq" in body)
        add("ret:%s:make_opt" % plat, ok,
            "tra bool trong %al, value trong %edx (khong goi thanh 1 thanh ghi)")
        body = asm_body(asm, "make_exp")
        ok = ("%al" in body and "%edx" in body and "%ecx" in body and "retq" in body)
        add("ret:%s:make_exp" % plat, ok,
            "tra bool %al, value %edx, error %ecx")

    # ---- S-F2: slice<int32> ----
    code_w, err_w, ir_w = slice_ir["win"]
    add("sf2:win:h62b",
        code_w != 0 and "type mangling is out of scope for H6.2b" in err_w
        and "%struct.slice_int32_t_ = type { ptr, i64 }" in ir_w
        and "define " not in ir_w,
        "exit %d, loi H6.2b, IR mot phan co struct 16/8, khong define" % code_w)
    code_l, err_l, ir_l = slice_ir["linux"]
    dup = len(re.findall(r'declare i8 @"_ZN5sliceIiE10Ev"\(ptr\)', ir_l))
    dup2 = len(re.findall(r'declare i8 @"_ZN5sliceIiE10E2\[\]"\(ptr, i8\)', ir_l))
    add("sf2:linux:dup",
        code_l == 0 and "%struct.slice_int32_t_ = type { ptr, i64 }" in ir_l
        and dup >= 2 and dup2 >= 2,
        "exit %d, struct 16/8, declare trung _ZN5sliceIiE10Ev x%d, E2[] x%d"
        % (code_l, dup, dup2))
    clang_slice = subprocess.run(
        [CLANG, "-target", PLATS["linux"][1], "-x", "ir", "-S", "-O0",
         str(work / "a_slice_linux.ll"), "-o", str(work / "a_slice_linux.s")],
        capture_output=True, text=True)
    add("sf2:linux:clang-fail",
        clang_slice.returncode != 0
        and "invalid redefinition of function" in clang_slice.stderr,
        "clang tu choi IR: %s"
        % (clang_slice.stderr.strip().splitlines()[:1] or ["?"]))

    # ---- slicep mirror: layout + asm ----
    for plat in ("win", "linux"):
        p = src / "slicep_use.vyn"
        p.write_text(SLICEP_SRC, encoding="utf-8")
        out = work / ("slicep_%s.ll" % plat)
        r = vyn_run(plat, ["-I", str(work / "mod" / plat), "-I", str(STD),
                           "--llvm", str(p), "-o", str(out)])
        ir = out.read_text(encoding="utf-8", errors="replace") if out.exists() else ""
        structs = parse_structs(ir)
        have = structs.get("%struct.slicep_int32_t_") == ["ptr", "i64"]
        sz = type_size("%struct.slicep_int32_t_", structs) if have else (0, 0)
        add("slicep:%s:struct" % plat, r.returncode == 0 and have and sz == (16, 8),
            "%%struct.slicep_int32_t_ = { ptr, i64 } -> %d/%d" % sz)
        defs = defines(ir)
        add("slicep:%s:define" % plat,
            defs.get("takesp", "").startswith("define i32 @takesp(%struct.slicep_int32_t_ %arg0)")
            and defs.get("makesp", "").startswith("define %struct.slicep_int32_t_ @makesp()")
            and not any(re.search(r"\b%s\b" % t, defs.get("takesp", "") + defs.get("makesp", ""))
                        for t in FORBIDDEN),
            "takesp/makesp nhan/tra struct nguyen, khong attr")
        asm = asm_of(out, plat, "-O2") if out.exists() else ""
        tb = asm_body(asm, "takesp")
        if plat == "win":
            tok_ok = "%rdx" in tb
            tok = "%rdx (reg 2)"
        else:
            tok_ok = "%rsi" in tb
            tok = "%rsi (reg 2)"
        add("slicep:%s:take-reg" % plat, tok_ok, "len_ (offset 8) doc tu " + tok)
        mb = asm_body(asm, "makesp")
        ret_ok = bool(re.search(
            r"movq\s+[^,\n]*\(%rsp\), %rax[\s\S]{0,90}?movq\s+[^,\n]*\(%rsp\), %rdx[\s\S]{0,20}?retq",
            mb))
        add("slicep:%s:make-rax-rdx" % plat, ret_ok,
            "tra trong rax + rdx (giong span Linux; khac Win64 C++ sret)")

    # ---- S-F1: thu tu import / struct chua Arena ----
    for name, text in ORDER_SRC.items():
        p = src / ("ord_%s.vyn" % name)
        p.write_text(text, encoding="utf-8")
        for plat in ("win", "linux"):
            out = work / ("ord_%s_%s.ll" % (name, plat))
            r = vyn_run(plat, ["-I", str(work / "mod" / plat), "-I", str(STD),
                               "--llvm", str(p), "-o", str(out)])
            ir = out.read_text(encoding="utf-8", errors="replace") if out.exists() else ""
            got = impl_i64(ir, "sz")
            ops[(name, plat)] = got
    want_sf1 = SF1_WANT[expect]
    for plat in ("win", "linux"):
        for key, row, desc in SF1_FIELDS:
            got = ops[(key, plat)]
            want = want_sf1[key]
            add("sf1:%s:%s" % (plat, row), got == want,
                "%s = %s (ky vong %d, che do %s)" % (desc, got, want, expect))

    # ---- rt.__vyn_file ----
    for plat in ("win", "linux"):
        out = work / ("rt_%s.ll" % plat)
        r = vyn_run(plat, ["-I", str(work / "mod" / plat), "-I", str(STD),
                           "--llvm", str(Path(STD) / "rt.vyn"), "-o", str(out)])
        ir = out.read_text(encoding="utf-8", errors="replace") if out.exists() else ""
        structs = parse_structs(ir)
        fl = structs.get("%struct.__vyn_file")
        sz = type_size("%struct.__vyn_file", structs) if fl else (0, 0)
        defs = defines(ir)
        sig = (defs.get("__vyn_file_open_read", "").startswith(
                   "define i64 @__vyn_file_open_read(i64 %arg0)")
               and defs.get("__vyn_file_close", "").startswith(
                   "define void @__vyn_file_close(i64 %arg0)")
               and defs.get("__vyn_file_read", "").startswith(
                   "define i64 @__vyn_file_read(i64 %arg0, i64 %arg1, i64 %arg2)"))
        add("rtfile:" + plat, r.returncode == 0 and fl == ["i64"] and sz == (8, 8) and sig,
            "%%struct.__vyn_file = { i64 } -> %d/%d; open_read/close/read nhan i64"
            % sz)

    # ---- in bang ----
    print("Che do ky vong S-F1: %s" % expect)
    print()
    print("| Kiem | Ket qua | Chi tiet |")
    print("|---|---|---|")
    for name, ok, detail in rows:
        print("| %s | %s | %s |" % (BT + name + BT, "OK" if ok else "SAI", detail))
    print()
    bad = sum(1 for _, ok, _ in rows if not ok)
    print("%d/%d dong dat, %d dong do." % (len(rows) - bad, len(rows), bad))
    shutil.rmtree(work, ignore_errors=True)
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
