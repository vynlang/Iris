# Phát hiện — ảnh chụp `vyn 0.7.0` (`3cb3c78`) trên target Linux x86_64 (Itanium)

> **Dành cho:** đội triển khai (`ivyc`). **Nguồn:** Iris, đo 2026-12-24.
> Mỗi phát hiện có: kỳ vọng (clang++/g++ thật, target `x86_64-unknown-linux-gnu`), thực tế
> đo được, lệnh đo, `file:dòng`, mức độ, và đề xuất. Không có mục nào là quan điểm thiết kế —
> chỉ là **chênh lệch giữa tài liệu/hợp đồng và hành vi thực tế**.
>
> **Không sửa mã Vyn.** Iris chỉ đọc IR, sinh object ELF rồi link + chạy thật với g++ trong WSL.

**Môi trường đo**

| Thành phần | Giá trị |
|---|---|
| Compiler Vyn | stage 1 build từ nguồn 0.7.0: `vyn 0.7.0 (106d8d24d9d1)`, SHA `AA9A7F75C435CCFE…`, 27 451 392 B, `BOOTSTRAP PASS`, stage1 == stage2 (`selfhost/build.ps1`) |
| Kho | `vynlang/vyn` — tag `0.7.0` = `3cb3c78`; `main` `106d8d2` chỉ khác `selfhost/I_NOTES.md` |
| Seed | `selfhost/bootstrap/vyn-stage0.exe` (O4, `DBF69163…`) **không** chứa O6a/O6b — mọi số dưới đây đo bằng stage 1 |
| clang | `21.1.6`, `-target x86_64-unknown-linux-gnu` (bảng vàng IR) |
| g++ | `12.2` trong WSL Debian 12, `x86_64` (cross-link thật) |
| Cổng đo | `theory/abi_fixtures_linux.py` (IR), `theory/abi_crosslink_linux.py` (link + chạy), `theory/abi_l2_linux.py` (L2 vtable/RTTI/thunk) |

**Mức độ:** `P0` = sai ABI thật (link được nhưng chạy sai / trả rác), phải sửa trước khi tuyên bố
L1 trên Linux · `P1` = IR lệch chuẩn nhưng chưa lộ ra với kích thước nhỏ · `P2` = quyết định
cần chốt bằng văn bản.

## Bảng tổng hợp

| # | Phát hiện | Mức | `file:dòng` | Đề xuất |
|---|---|---|---|---|
| **L-F1** | Struct by-value không có `byval`/`sret`/`coerce` trong chữ ký IR (A6) — param/return vẫn `%struct.U*` | **P0** | `selfhost/codegen/emitter.vyn:7648-7671` (phát `define` + tham số), `:1488` (`llvm_type`) | phân loại SysV x86_64: ≤16 B → `coerce{i..}` / `float` / `double`, >16 B → `byval align` + `sret`, struct rỗng → bỏ tham số |
| **L-F2** | Hậu quả thật của L-F1: `U24` (24 B) chạy sai khi link + gọi với g++ | **P0** | same | cùng bản vá L-F1 |
| **L-F3** | `int64`/`uint64` mangle `l`/`m` (`long`/`unsigned long`), không phải `x`/`y` (`long long`) | P2 | `selfhost/codegen/emitter.vyn:3307-3317` (`it_put_builtin`) | **Đã chốt 2026-12-25: giữ `l`/`m`** (LP64 `int64_t` = `long`), đúng code hôm nay và [TYPE-MAP.md](TYPE-MAP.md) §2.1; **không** đổi sang `x`/`y`. C++ khai `long long` sẽ ra `x` và **link fail** — đó là hành vi mong muốn |
| **L-F4** | Dtor ảo của lớp dẫn xuất **không gọi dtor base** — `p->~DA()` qua `DA*` trỏ tới `DB` chỉ chạy `~DB`, `x` của `DA` giữ nguyên | **P0** | `selfhost/codegen/emitter.vyn:10419-10457` (`vt_it_emit_d0` chỉ gọi D2 rồi `__vyn_free`); thân `~DB` (`_ZN2DBD2Ev`) không có call `_ZN2DAD2Ev` | chèn lời gọi dtor base (và field) vào cuối thân dtor, đúng thứ tự C++; nghiệm thu `theory/abi_l2_linux.py` `21/21` (dòng `dtor_base`) |

> **Liên quan (đợt đo 2026-12-25, `theory/std8_layout.py` 123/123, Win64 = Linux):** document này
> chỉ đo ABI **tính năng ngôn ngữ** (struct by-value, vtable, dtor). Hai finding **mới** đo trên
> `std/` 0.7.0 nằm ở **[../stdlib/FINDINGS-v0.7.0.md](../stdlib/FINDINGS-v0.7.0.md)** — **S-F1
> (P0)**: `sizeof` của struct chứa `Arena` sai theo thứ tự `import` (`string` 24/32, `struct B {
> Arena a; }` = 0 Win / 1 Linux; nghi `hir_builder.vyn:505` `ssize_[li]=0`); **S-F2 (P1)**:
> `slice<T>` instantiate hỏng mangling (`type mangling is out of scope for H6.2b`, IR Linux có
> `declare i8 @"_ZN5sliceIiE10Ev"(ptr)` ×2, clang lỗi redefinition) — **không** cùng gốc với L-F1
> (L-F1 là IR struct trần; S-F2 là mangling method template). Layout + calling convention 8 kiểu
> `std/` ở **[../stdlib/STD8-ABI.md](../stdlib/STD8-ABI.md)**; L-F1/A6 vẫn là gốc chung của
> by-value trên cả hai nền (xem §4 của STD8-ABI).

## L-F1 — Struct by-value: chữ ký IR thiếu `byval`/`sret`/`coerce`

**Kỳ vọng (clang++ 21.1.6, `-target x86_64-unknown-linux-gnu`, đo 2026-12-24):**

    define dso_local noundef i64 @_Z7take_U12U1(i8 %0)
    define dso_local i8 @_Z7make_U1l(i64 noundef %0)
    define dso_local noundef i64 @_Z8take_U2c3U2c(i16 %0)
    define dso_local noundef i64 @_Z7take_U32U3(i24 %0)
    define dso_local noundef i64 @_Z8take_U4i3U4i(i32 %0)
    define dso_local noundef i64 @_Z8take_U4f3U4f(float %0)
    define dso_local noundef i64 @_Z7take_U52U5(i64 %0)
    define dso_local noundef i64 @_Z9take_U8ii4U8ii(i64 %0)
    define dso_local { i64, i32 } @_Z8make_U12l(i64 noundef %0)
    define dso_local { i64, i64 } @_Z8make_U16l(i64 noundef %0)
    define dso_local noundef i64 @_Z8take_U243U24(ptr noundef byval(%struct.U24) align 8 %0)
    define dso_local void @_Z8make_U24l(ptr dead_on_unwind noalias writable sret(%struct.U24) align 8 %0, i64 noundef %1)
    define dso_local noundef i64 @_Z6take_E1E()

**Thực tế (Vyn 0.7.0, `--platform linux-x64 --llvm`):**

    define i64 @"_Z7take_U12U1"(%struct.U1 %arg0)
    define %struct.U1 @"_Z7make_U1l"(i64 %arg0)
    define i64 @"_Z8take_U2c3U2c"(%struct.U2c %arg0)
    define i64 @"_Z7take_U32U3"(%struct.U3 %arg0)
    define i64 @"_Z8take_U243U24"(%struct.U24 %arg0)
    define %struct.U24 @"_Z8make_U24l"(i64 %arg0)
    define i64 @"_Z6take_E1E"(%struct.E %arg0)

**Lệnh đo:**

    set IRIS_VYN=<stage1 0.7.0>
    python theory/abi_fixtures_linux.py     # 0/30 dong dat (symbol 30/30 OK, IR 0/30)
    # nguon Vyn: struct U1 { int8 a; }; int64 take_U1(U1 v) { return 0; }
    #            U1 make_U1(int64 x) { U1 r; return r; }
    IRIS_VYN --platform linux-x64 --llvm fixture.vyn

**Nguyên nhân:** `lower_function` (`selfhost/codegen/emitter.vyn:7648-7671`) phát
`this.llvm_type(func.ret, 0)` và `this.llvm_type(p.type, 0)` **thẳng** cho cả trả về lẫn tham số;
`llvm_type` (`:1488`) trả `%struct.<Ten>` cho struct. Trong toàn bộ `selfhost/` không có chuỗi
`byval`, `sret`, `inalloca`, `coerce` nào (grep ngày 2026-12-24, 0 kết quả). Không có nhánh
SysV x86_64 nào cho Itanium.

**Trạng thái mangling (đã đúng, không phải finding):** tên symbol Itanium **30/30 khớp** clang
(`_Z7take_U12U1`, `_Z7make_U1l`, …) — A5 xong cho 15 hình dạng. `emit_mangled_name`
(`:4633-4636`) rẽ nhánh `platform_ == 1` → `it_emit_mangled_name` (`:4260`). Symbol **không**
mã hoá kiểu trả về với hàm không template nên `make_*` chỉ khác ở mã tham số.

## L-F2 — Hậu quả thật: `U24` (24 B) hỏng khi link + gọi với g++

**Đo thật (cross-link trong WSL, g++ 12.2):**

    SAI take_U24: got 139759896969503 want 5
    SAI make_U24.a: got 0 want 7
    fails=2
    ... 28/30 dong dat (13/15 hinh dang OK, chi U24 SAI)

**Lệnh đo:**

    set IRIS_VYN=<stage1 0.7.0>
    python theory/abi_crosslink_linux.py    # 28/30 dong dat, 2 dong do

Cách đo: Vyn sinh object ELF bằng `vyn --platform linux-x64 -o vyn.o vyn.vyn` (chạy được ngay
trên Windows, đã kiểm `Format: elf64-x86-64`); g++ biên dịch `main.cpp`, link, chạy. Mỗi hình
dạng: C++ đặt `v.a = 5` gọi `take_<name>` (Vyn trả `(int64)(v.a)`), rồi gọi `make_<name>(7)`
(Vyn đặt `r.a = 7`) và kiểm.

**Vì sao 13/15 hình dạng còn lại chạy đúng dù IR sai:** LLVM x86_64 backend tự hạ `%struct.*`
≤16 B khớp SysV (kể cả `U12` thành `i64+i32`, `U16` thành hai `i64`, `U4f` trong `xmm`, struct
rỗng `E` bị bỏ) — nên lỗi **bị che** cho tới khi gặp struct >16 B. `U24` phải đi bộ nhớ
(`byval align 8` / `sret`), Vyn truyền/trả theo giá trị → `take_U24` đọc rác, `make_U24`
không ghi vào vùng `sret` của C++.

**Đối chứng:** cùng bộ nguồn chạy Win64 vẫn `0/30` (A1+A2 chưa làm) — Linux và Windows **cùng
một gốc**: thiếu phân loại aggregate ở `emitter.vyn`.

## L-F3 — `int64` mangle `l` (`long`), không phải `x` (`long long`)

**Quyết định (2026-12-25, trả lời đội Vyn):** **giữ nguyên** mangle hiện tại `int64`→`l`,
`uint64`→`m` (LP64: `long`/`unsigned long`, `int64_t` = `long`) — **không** đổi sang `x`/`y`;
chốt trong [TYPE-MAP.md](TYPE-MAP.md) §2.1.

**Đo được:** `int64 add64(int64, int64)` → `_Z5add64ll`; `uint64` → `_Z6addu64mm`; khớp clang/g++
khi C++ khai `long` / `unsigned long` (LP64, `int64_t` = `long`).

**Hệ quả cần biết:** C++ khai `long long` (mã `x`) sẽ **không link** với Vyn (`l`) — khác biệt
có chủ đích, linker bắt được. Không sửa code; chỉ cần chốt câu chữ trong spec.

## L-F4 — Dtor ảo của lớp dẫn xuất không gọi dtor base (A7)

**Kỳ vọng (g++ 12.2, Itanium):** với `struct DA { int32 x; virtual ~DA(); virtual int32 f(...); }` và
`struct DB : DA { int32 y; ~DB() override; ... }`, gọi `p->~DA()` qua `DA* p` trỏ tới object `DB`
(hoặc `delete p` → slot D0) phải chạy **cả** `DB::~DB` (`y` 2 → 8) **lẫn** `DA::~DA` (`x` 1 → 9). Trong
IR C++ tương ứng, `_ZN2DBD2Ev` có `call void @_ZN2DAD2Ev(ptr %this)` trước `ret void`.

**Thực tế (Vyn 0.7.0, `--platform linux-x64 --llvm`):**

    define void @"_ZN2DBD2Ev"(ptr %arg0) {
    ...
    store i32 8, ptr %tmp.1        ; this->y = 8
    ret void                       ; KHONG co call @"_ZN2DAD2Ev"
    }
    define void @"_ZN2DBD0Ev"(ptr %arg0) {
      call void @"_ZN2DBD2Ev"(ptr %arg0)
      call void @__vyn_free(ptr %arg0)
      ret void
    }

**Kết quả đo thật (`theory/abi_l2_linux.py`, g++ 12.2 trong WSL, link `-no-pie`):**

    | `dtor_slot` | OK | got=1 want=1 |   ; p->~DA() di qua slot D2 cua DB, y: 2 -> 8
    | `dtor_base` | SAI | got=0 want=1 |  ; x giu 1, khong thanh 9 (DA::~DA khong chay)
    | `dtor_d0` | OK | ... |               ; delete p -> D0 -> D2 + __vyn_free(dung pointer)

Các phần còn lại của A7 qua biên **đúng thật**: 9/9 lời gọi ảo hai chiều (C++ gọi Vyn `VA`/
`VD`/`VC` + thunk `VB*`; Vyn gọi C++ `CppDerived` qua `CppBase*`), `_ZTV` tiền tố
`[null, _ZTI]`, `_ZTI` `__class`/`__si`/`__vmi`, `_ZTS`, bảng phụ `[-16, _ZTI, _ZThn16_]`,
và hai slot dtor D2/D0 của DB — chỉ **chuỗi dtor base** là thiếu.

**Lệnh đo:**

    set IRIS_VYN=<stage1 0.7.0>
    python theory/abi_l2_linux.py          # 20/21 dong dat, 1 dong do (dtor_base)
    # xem IR: IRIS_VYN --platform linux-x64 --llvm l2.vyn | grep -A6 '_ZN2DBD2Ev'

**Nguyên nhân:** `~Derived` được hạ như thân hàm thường; không có bước nào chèn lời gọi
`~Base` (và dtor field) vào cuối thân. `vt_it_emit_d0`
(`selfhost/codegen/emitter.vyn:10419-10457`) chỉ gọi bản D2 rồi `__vyn_free`; bản D2 do
`emit_fn` phát không có call base. Grep `destruct` trong `mir_builder.vyn`/`hir_builder.vyn`
chỉ thấy bàn về RAII của biến cục bộ, không có sinh lời gọi dtor base cho thân dtor.

**Đề xuất:** khi phát thân dtor (D2), sau câu lệnh của người dùng chèn lời gọi dtor base theo
thứ tự khai báo (base ảo sau cùng — chờ D3/kế thừa ảo) và dtor field theo chiều ngược khai báo.
Tiêu chí nghiệm thu: `theory/abi_l2_linux.py` **21/21** (`dtor_base` OK) và giữ 9/9 lời gọi ảo.

## Đề xuất thứ tự sửa

1. **L-F1 + L-F2** cùng một đợt (đúng như A1+A2/Win64): thêm bảng phân loại SysV x86_64 vào
   `lower_function` — kích thước/trường của struct quyết định `coerce`/`byval`/`sret`, struct
   rỗng bỏ tham số; tiêu chí nghiệm thu: `theory/abi_fixtures_linux.py` `30/30` **và**
   `theory/abi_crosslink_linux.py` `30/30`.
2. **L-F3** chỉ là chốt văn bản.
3. **L-F4** (chuỗi dtor base) — sửa cùng đợt với A7 hoặc ngay sau; `abi_l2_linux.py` là cổng
   nghiệm thu (`21/21`), và cũng giữ 19 kiểm còn lại để bắt hồi quy vtable/thunk.
4. Trong lúc chờ: `abi_crosslink_linux.py` là cổng chặn hồi quy — chạy lại sau mỗi lần sửa
   emitter để chắc không làm hỏng 13/15 hình dạng đang tình cờ đúng.
