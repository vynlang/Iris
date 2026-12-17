# Bản đồ ABI Vyn ↔ C++ (Iris v0)

> **Kho:** tài liệu này sống ở kho `vyn-iris` (chỉ tài liệu). Mọi đường dẫn
> `selfhost/…`, `spec/…`, `docs/…` trỏ vào **kho vynlang/vyn** tại commit `dec8e07`
> (nhánh `i1-review-findings`, `vyn 0.6.0`).
>
> **Trạng thái:** bản nháp để chốt. Đo trên cây `i1-review-findings` (`vyn 0.6.0`)
> bằng `selfhost/bootstrap/vyn-stage0.exe` (seed `0.5.0 (1707dd08d832)`) và
> `clang++ 21.1.6` cho hai target `x86_64-pc-windows-msvc` /
> `x86_64-unknown-linux-gnu`. Lệnh tái lập ở §7. Không có khẳng định nào dưới đây
> lấy từ tài liệu C++ mà không có output máy đối chiếu.

Tài liệu này là bản đồ, không phải đặc tả. Ba tài liệu con đi sâu từng mặt cắt:
[ABI-SYMBOLS.md](ABI-SYMBOLS.md), [ABI-VTABLE.md](ABI-VTABLE.md),
[ABI-CALL-COST.md](ABI-CALL-COST.md).

## 0. Iris để làm gì

`spec/deferred.md` §2.3 chốt: 0.7 **cố tình** không theo ABI C++ nào, và *"truyền
class có hàm ảo, hoặc gọi ảo xuyên biên giới Vyn ↔ C++ hôm nay không hoạt động"*.
Câu đó đúng nhưng chưa đủ để ai đó viết được một binding. Iris bổ sung phần thiếu:
**mô tả chính xác cái đang có, cái C++ đòi, và fixture nào chứng minh đã khớp.**

Bốn mức tương thích — mỗi mức là một tập fixture, không phải một lời hứa:

| Mức | Nghĩa | Fixture nghiệm thu |
|---|---|---|
| **L0** | Gọi hàm tự do **không** mang kiểu class, cả hai chiều, đúng ABI C++ | `abi_symbol_free_fn` |
| **L1** | Truyền/trả struct thuần by-value, tham chiếu, con trỏ | `abi_aggregate_*` |
| **L2** | Gọi hàm ảo xuyên biên (vtable hai chiều), không RTTI | `abi_vtable_*` |
| **L3** | RTTI, `dynamic_cast`, bắt exception qua biên | `abi_rtti_*` |

Trên Windows, L2 **không** cần RTTI (`-fno-rtti` cho vftable trần). Trên Linux, L2 **cần**
`_ZTI`/`_ZTS` vì `_ZTV` có typeinfo ở slot 1 và C++ đọc nó (ABI-VTABLE §4.1) — nên với
Linux, L2 và L3 dính nhau.

**🧊 Iris tạm đóng băng, bàn giao `ivyc`** → [HANDOFF-FREEZE.md](HANDOFF-FREEZE.md).
**Đặc tả đã đủ chưa?** → [READINESS.md](READINESS.md) — đối chiếu 7 mặt cắt × 4 mức với trạng
thái mã. **Còn gì chưa viết?** → [UNWRITTEN.md](UNWRITTEN.md) — bản đồ lỗ hổng, chia theo "viết được ngay"
và "chờ cái gì", để không nhầm *Iris thiếu sót* với *chưa ai làm*.

Hôm nay: **L0 chưa đạt** — symbol hàm C++ không trùng với clang/MSVC (G1), nên
ngay cả `int32 add(int32, int32)` cũng không link được với C++. Thứ duy nhất link được
là `extern "C"`, tức là **ABI C**, không phải L0. L1/L2/L3 cũng chưa — xem §3.

## 1. Sáu mặt cắt của ABI

| # | Mặt cắt | Hiện trạng | Chi tiết |
|---|---|---|---|
| 1 | Layout kiểu & struct | ⚠️ khớp cho struct thuần; đa kế thừa đa hình **sai** | §2.1 |
| 2 | Symbol / name mangling | ❌ lai Itanium–MSVC, tự trùng symbol | [ABI-SYMBOLS.md](ABI-SYMBOLS.md), [windows/TYPE-MAP.md](windows/TYPE-MAP.md), [windows/FINDINGS-v0.6.0.md](windows/FINDINGS-v0.6.0.md) |
| 3 | Vtable / RTTI | ❌ chỉ giống *tên*, không RTTI, không thunk | [ABI-VTABLE.md](ABI-VTABLE.md) |
| 4 | Calling convention | ❌ aggregate by-value/return không qua `byval`/`sret` | §2.3, **Linux §2.5** |
| 5 | Exception / unwind | ❌ không `noexcept`, không bảng unwind | `spec/deferred.md` §2.3 |
| 6 | Chi phí gọi | 🚧 chưa đo được vì 2–4 chưa xong | [ABI-CALL-COST.md](ABI-CALL-COST.md) |
| 7 | Bố cục kiểu thư viện chuẩn (`string`, `vector<T>`) | 🟢 đặc tả + kiểm tự động (`theory/stl_parity.py` 54/54) | [stdlib/STRING-VEC-ABI.md](stdlib/STRING-VEC-ABI.md) |

## 2. Cái đo được hôm nay

### 2.1 Layout — phần khớp

| Kiểu | IR do `vyn` sinh | `sizeof` | Ghi chú |
|---|---|---|---|
| `struct Pair { int32 a; int32 b; }` | `%struct.Pair = { i32, i32 }` | 8 | khớp `struct Pair` của C++ |
| `struct Big { int64 a, b, c; }` | `%struct.Big = { i64, i64, i64 }` | 24 | khớp |
| `struct M1 { int32 f() {…} }` | `%struct.M1 = { }` | 0 | method không thêm byte nào |
| `struct Poly { int32 v; virtual ~Poly(); }` | `%struct.Poly = { ptr, i32 }` | 16 | `vptr` là **field 0** của kiểu |
| `struct Sub : Poly { int32 extra; }` | `%struct.Sub = { ptr, i32, i32 }` | 16 | field của base nằm phẳng trước |

`vptr` là slot 0 của kiểu in ra, **không** nằm trong `MStruct.fields`
(`spec/vyn07.md` §3). `sizeof`/`alignof` của các kiểu trên trùng nhau giữa hai ABI
(probe `sizeof(ns::S)*100000 + alignof(ns::S)*10000 + …` → `1689841` ở cả hai target).

### 2.2 Đa kế thừa đa hình — sai

`struct C : public A, public B` với `A`, `B` đều có hàm ảo sinh ra
`%struct.C = { ptr }` — **mất** subobject `B`, và `@_ZTVC` gộp slot của cả hai base:

```llvm
%struct.A = type { ptr }
%struct.B = type { ptr }
%struct.C = type { ptr }                  ; 8 B, không có B thứ hai
@_ZTVC = internal constant [ 5 x ptr ] [  ; A::f, A::~A, B::g, B::~B, C::h
```

Hệ quả: `B& b = c` truyền **cùng một địa chỉ** (xem `use_b` trong fixture §7), không
có this-adjustment. Itanium ABI cần vtable phụ + con trỏ `this` lệch offset; MSVC ABI
cần adjustor thunk. Cả hai chưa có.

### 2.3 Aggregate by-value và return

Vyn đưa thẳng kiểu struct vào chữ ký hàm:

```llvm
define i64         @"?use_big@@Y_JH@Z"(%struct.Big %arg0)  ; 24 B, không byval
define %struct.Big @"?make_big@@YH_J@Z"(i64 %arg0)         ; không sret
```

`clang` cho cùng khai báo C++ sinh:

```llvm
; Itanium
define i64  @_Z8take_big3Big(ptr noundef readonly byval(%struct.Big) align 8 %0)
define void @_Z8make_bigx(ptr dead_on_unwind noalias writable sret(%struct.Big) align 8 %0, i64 %1)
; MSVC x64
define i64  @"?take_big@@YA_JUBig@@@Z"(ptr noundef readonly %0)
define void @"?make_big@@YA?AUBig@@_J@Z"(ptr dead_on_unwind noalias writable sret(%struct.Big) align 8 %0, i64 %1)
```

Không có `byval`/`sret` trong `emitter.vyn` (grep = 0 hit). LLVM sẽ tự hạ ngữ nghĩa
theo target, nhưng **không** theo quy ước mà C++ front-end đã chọn, và thiếu `sret`
thì hàm trả struct lớn không có hidden pointer để C++ ghi vào.

### 2.4 Hàm thành viên

Hàm thành viên nhận `this` là **tham số đầu kiểu `ptr`` (`ptr %arg0`), đúng hình
dạng của cả hai ABI. Nhưng symbol vẫn mang kiểu MSVC trong khi tên bảng là Itanium
(G1), và không encode `const`. Trên x64 cả hai ABI đều truyền `this` ở
`RCX`/`RDI` nên đây không phải nguồn lệch — lệch nằm ở symbol và vtable.

### 2.5 Linux (Itanium): bảng truyền/trả **đo thật**

Nguồn: `python theory/abi_linux.py` — cùng 17 hình dạng struct ở
[HANDOFF-G2-G4.md](HANDOFF-G2-G4.md) §2, nhưng target `x86_64-unknown-linux-gnu` và
`i686-unknown-linux-gnu`. Đây là **yêu cầu**, không phải tham chiếu (D2 mới).

| Struct | x64 tham số | x64 trả về | x86 tham số | x86 trả về |
|---|---|---|---|---|
| `U1 { char a; }` | `i8` | `i8` | byval align 4 | **`sret`** |
| `U2c { char a, b; }` | `i16` | `i16` | byval align 4 | **`sret`** |
| `U2s { short a; }` | `i16` | `i16` | byval align 4 | **`sret`** |
| `U3 { char a, b, c; }` | `i24` | `i24` | byval align 4 | **`sret`** |
| `U4i { int a; }` | `i32` | `i32` | `i32` | **`sret`** |
| `U4f { float a; }` | `float` | `float` | `float` | **`sret`** |
| `U5 { int a; char b; }` | `i64` | `i64` | byval align 4 | **`sret`** |
| `U8ii { int a, b; }` | `i64` | `i64` | `i32` ×2 | **`sret`** |
| `U8ll { long long a; }` | `i64` | `i64` | `i64` | **`sret`** |
| `U8d { double a; }` | `double` | `double` | `double` | **`sret`** |
| `U8mix { int a; char b, c; }` | `i64` | `i64` | byval align 4 | **`sret`** |
| `U12 { int a, b, c; }` | `i32/i64` ×2 | `coerce{i64,i32}` | `i32` ×3 | **`sret`** |
| `U16 { long long a, b; }` | `i64` ×2 | `coerce{i64,i64}` | `i64` ×2 | **`sret`** |
| `U24 { long long a, b, c; }` | byval align 8 | `sret` | byval align 4 | **`sret`** |
| `E {}` | — | `void` | — | **`sret`** |
| `C5 { char c[5]; }` | `i40` | `i40` | byval align 4 | **`sret`** |
| `A3 { int v[3]; }` | `i32/i64` ×2 | `coerce{i64,i32}` | byval align 4 | **`sret`** |

Bốn khác biệt so với MSVC mà Vyn **không thể** suy ra từ một bảng duy nhất:

1. **`U3` = `i24` trong thanh ghi**, không phải `ptr`. MSVC x64 đẩy `U3` ra `ptr`
   (3 byte không vừa "≤ 8 B chia hết cho 4"). Nếu Vyn dùng chung một hàm phân loại thì
   **một trong hai target sai** — và sai theo kiểu im lặng (đọc thanh ghi thay vì bộ nhớ).
2. **x86 Linux: `sret` cho MỌI struct trả về**, kể cả 1 byte. MSVC x86 trả `U1` trong
   `AL`. Đây là khác biệt **lớn nhất** giữa hai ABI ở tầng IR.
3. **x86 Linux: struct 1/2/3 byte truyền `byval`**, không phải trong thanh ghi — nhưng
   `U4i`/`U8ll`/`U8d` (vừa một scalar) lại **được** truyền trong thanh ghi. Quy tắc không
   phải "nhỏ thì trong thanh ghi".
4. **`U12`/`U16` trả `coerce{i64,i32}`**: hai giá trị trả về, không phải một `i96`/`i128`.
   LLVM biểu diễn bằng struct literal `{ i64, i32 }`, và Vyn phải phát đúng dạng đó.

### 2.6 Linux: symbol **giống hệt** nhau ở x64 và x86

Chạy cùng bảng trên cả hai target: **17/17 symbol y hệt** (`_Z8take_U123U12` v.v.). Khác
MSVC, nơi mã con trỏ khác nhau giữa x64 (`PEA`) và x86. Nghĩa là trên Linux, một symbol
sai **không** lộ ra khi đổi target — nó chỉ lộ khi link với C++ thật. Đó là lý do
`abi_fixtures.py` phải so **cả** chữ ký IR, không chỉ tên.

### 2.7 Con trỏ hàm và con trỏ thành viên — đo riêng

Bảng trên chỉ phủ **aggregate**. Một họ kiểu nữa đi qua biên và có quy tắc khác hẳn: **con
trỏ hàm** và **con trỏ thành viên (PMF)**. Đo đầy đủ ở **[windows/CLASS-LAYOUT.md](windows/CLASS-LAYOUT.md)** và
**[linux/CLASS-LAYOUT.md](linux/CLASS-LAYOUT.md)** (claim `callable`) — đây là **tính năng
ngôn ngữ**, nên tài liệu viết theo từng nền tảng chứ không gộp một bản chung. Ba số quan
trọng nhất:

| Kiểu | MSVC x64 | MSVC x86 | Itanium x64 |
|---|---|---|---|
| `void (*)()` — con trỏ hàm | 8 B, `ptr` | 4 B, `ptr` | 8 B, `ptr` |
| `int (Multi::*)(int)` — PMF, **đa kế thừa** | **16 B**, `ptr` | 8 B, `byval` | 16 B, **hai `i64`** |
| `int (VD::*)(int)` — PMF, **kế thừa ảo** | **16 B** | **12 B** | 16 B |
| `int Plain::*` — con trỏ **dữ liệu** | 4 B | 4 B | 8 B |

Điểm phải nhớ: **PMF rộng theo *lớp*, không theo chữ ký** (8 B → 12 B → 16 B trên MSVC; luôn
16 B ở x64 / 8 B ở x86 trên Itanium), và **cùng 8 B nhưng khác số phân loại** — MSVC x64 truyền PMF
8 B bằng `ptr` còn `struct` 8 B đi trong `i64`, và PMF trả về trong `RAX` **không `sret`**
(ngược với `optional<int>` 8 B, xem [EXPECTED-ABI.md](EXPECTED-ABI.md) §5). Nghĩa là mọi
hàm phân loại viết theo `sizeof` sẽ sai ở đúng họ kiểu này, và sai **im lặng** — không có lỗi
biên dịch, chỉ có `this` lệch hoặc gọi vào hàm sai. **PMF đã được quyết là đi vào hợp đồng
7.x** (lý do: chi phí, `theory/pmf_cost.py`), nên đây là bảng phải thuộc, không phải bảng
đọc cho biết.

## 3. Bảng nợ

Mức: **S0** = FFI không thể chạy; **S1** = link được nhưng gọi sai/hỏng lúc chạy;
**S2** = chỉ chặn trường hợp biên.

| Mã | Hiện trạng (đo được) | ABI đòi gì | Mức |
|---|---|---|---|
| **G1** | Hàm in ra `?f@S@@YHH@Z`: thiếu đoạn access/callconv (`YA` → chỉ `Y`), nhưng lại nằm dưới tên bảng Itanium `_ZTV…` | MSVC: `?f@S@@YAHH@Z`; Itanium: `_ZN1S1fEi` | S1 |
| **G2** | Struct by-value mangle thành `H` (int): `use(int32)` và `use(Big)` cùng `?use@@Y_JH@Z`, object **không sinh được** | MSVC: `UBig@@`; Itanium: `3Big` | S0 |
| **G3** | Ref/pointer/array đều thành `AAV`/`PAV` (placeholder) | mã riêng cho `T&`, `T*`, `T[4]`, `const T*` | S1 |
| **G4** | Không `byval`/`sret`/coercion cho aggregate (§2.3) | theo ABI target | S0 |
| **G5** | `_ZTV<name>` không có offset-to-top/RTTI; entry mang symbol MSVC | Itanium: `[offset-to-top, typeinfo, slot…]`; MSVC: COL + slot | S1 |
| **G6** | Đa kế thừa đa hình mất subobject (§2.2) | secondary vtable / adjustor thunk | S0 |
| **G7** | `--target itanium|msvc` không đổi một symbol nào (`cli.vyn:373-386` chỉ ghi cờ) | mangle đúng target | S1 |
| **G8** | Không `noexcept`, không `.gcc_except_table`, không landing pad | cờ `nounwind` + bảng unwind đúng ABI | S1 |
| **G9** | Template specialization vào symbol bằng **chữ** (`mangle_args`, `hir_builder.vyn:9211`), không qua mã kiểu của ABI | Itanium `I..E`; MSVC `??$…@` | S1 — 🟢 **đã đo bảng vàng** ([TEMPLATE-MANGLING.md](TEMPLATE-MANGLING.md), 4/4). Lồng nhau dùng `S0_`/`T0_` (quy chiếu ngược), MSVC nhân `@` theo độ sâu ⇒ **không thể** vá `mangle_args` bằng chữ |
| **G10** | Không `#pragma pack`, không `alignas`, không bitfield | layout chỉ có một biến thể; phải từ chối rõ nếu C++ pack khác | S2 — 🧊 **ĐÓNG BĂNG, trạng thái bất định**: có thể triển khai hoặc không ([PACK-BITFIELD.md](PACK-BITFIELD.md)). Điều kiện bỏ đóng băng: đo độ phổ biến ở biên + mô hình pack hai ABI + phản chứng |

Hai mục G1/G2 không thể sửa cục bộ: chúng cùng gốc — emitter **không có mô hình
mangle của ABI target**, chỉ có một hàm thủ công (`emit_mangled_name`,
`emitter.vyn:2226-2291`) và một bảng mã kiểu con (`:2019-2085`).

**G2 và G4 đã có đặc tả chuyển giao riêng:** [HANDOFF-G2-G4.md](HANDOFF-G2-G4.md) —
gốc `file:dòng`, bảng vàng 17 hình dạng đo bằng cả `clang++` và `cl.exe`, quy tắc
x64/x86, cạm bẫy, thứ tự commit và tiêu chí nghiệm thu. Hai mục này làm **cùng một
đợt** vì chúng chia sẻ đúng một hàm phân loại aggregate.

## 4. Quyết định

| Mã | Quyết định | Trạng thái |
|---|---|---|
| **D1** | ABI **danh nghĩa** của Vyn là ABI của nền tảng đích: Itanium trên POSIX, MSVC trên Windows. Không có ABI "Vyn" riêng. | ✅ chốt |
| **D2** | **MSVC trước** về *thứ tự triển khai*; **Linux là ABI thứ hai song song**, không phải giai đoạn sau. Fixture phải chạy trên **cả hai** từ đầu, và bảng Itanium là **yêu cầu** (§2.5, §9), không phải tham chiếu. Cập nhật 2026-12-12: bỏ câu "Itanium để sau". | ✅ chốt lại |
| **D3** | RTTI/L3 có mở trong 7.x hay không do **dự án chính** quyết định. Iris không tự quyết; tới khi có quyết định, L3 nằm ngoài phạm vi và vtable chỉ cần đủ cho **gọi ảo** (L2). **Trên Linux, D3 chặn sớm hơn**: `_ZTI` là slot 1 của `_ZTV` và **bắt buộc** ngay cả khi không dùng `typeid` (ABI-VTABLE §4.1). | ⏳ chờ chủ dự án |
| **D4** | `extern "C"` là ABI **C**, không phải C++; nó không chịu ảnh hưởng của D1 và không được đổi tên. | ✅ chốt |

D1/D4 là hệ quả trực tiếp của `spec/deferred.md` §2.3, không phải lựa chọn mới.

D2 đảo thứ tự so với bản đề xuất trước: MSVC x64 có quy tắc truyền/trả aggregate đơn giản
nhất (≤ 8 B trong thanh ghi, > 8 B qua con trỏ, trả > 8 B qua `sret`) và không có
offset-to-top/RTTI trong vtable — tức là **ít bề mặt phải sửa trước khi có kết quả chạy
được**. Nhưng (đo lại 2026-12-12) "đơn giản hơn" **không** có nghĩa "Linux làm sau":
Linux có vài quy tắc **dễ hơn** MSVC (U3 3 byte đi trong `i24`, không phải `ptr`; không có
x86 `byval` + `sret` chồng nhau), và có vài quy tắc **khó hơn** (typeinfo bắt buộc, `_ZTI`
ba hình dạng, thunk `_ZThn16_`). Hai ABI là hai bộ quy tắc **song song**, không phải
"một cái rồi cái kia".

## 5. Điều kiện đóng nợ

Một mục G chỉ được coi là đóng khi có **cả ba**:

1. fixture trong `selfhost/corpus/` (pin hành vi, chạy trong `check_golden.ps1`);
2. một dòng trong `CHANGELOG.md` mục 0.7.0 ghi *cũ → mới*;
3. đối chiếu với C++: cùng khai báo, biên dịch bằng `clang++`, so **tên symbol**
   (`llvm-nm`) và **chữ ký LLVM IR** (bảng ở §8); bảng vàng đầy đủ cho G2/G4 do
   `theory/abi_sweep.py` sinh và nằm ở [HANDOFF-G2-G4.md](HANDOFF-G2-G4.md) §2.

## 6. Việc phải làm ngay (không thuộc code)

1. Chốt D3 với dự án chính (RTTI/L3). D2 đã chốt: MSVC trước.
2. Viết bộ fixture L0/L1 (§7) để có **baseline đỏ**: hôm nay chúng fail, sau khi sửa
   chúng xanh. Fixture ABI khác fixture ngôn ngữ: chúng so **byte/symbol**, không so
   output chương trình. Danh sách 17 hình dạng tối thiểu và tiêu chí nghiệm thu nằm ở
   [HANDOFF-G2-G4.md](HANDOFF-G2-G4.md) §2 và §8.
3. Dựng protocol đo chi phí ([ABI-CALL-COST.md](ABI-CALL-COST.md)) để câu *"rẻ hơn
   Rust/Zig"* có nghĩa kiểm chứng được, kể cả khi nhánh Vyn chưa chạy được.

## 7. Lệnh tái lập

```powershell
$env:Path = "D:\Cpp\Clang\bin;" + $env:Path
$vyn = "D:\project\Ivy\ivyc\selfhost\bootstrap\vyn-stage0.exe"
$d = Join-Path $env:TEMP "iris-ivyc"

# IR của Vyn (mặc định target host)
& $vyn --llvm $d\mi.vyn

# C++ đối chứng, cùng khai báo
clang++ -target x86_64-unknown-linux-gnu -O0 -S -emit-llvm $d\m.cpp -o $d\i.ll
clang++ -target x86_64-pc-windows-msvc  -O0 -S -emit-llvm $d\m.cpp -o $d\w.ll
```

Các đoạn `llvm` trong tài liệu này trích từ output của đúng ba lệnh trên; fixture
dùng để sinh chúng nằm trong log đo, xem `ABI-SYMBOLS.md` §5.

## 8. Kiểm thử lý thuyết (MSVC, không cần Vyn)

Câu hỏi: *nếu phát ra IR đúng hình dạng MSVC x64 thì C++ thật có gọi được không?*
Nếu có, mọi mục G1–G6 chỉ còn là "sửa emitter cho khớp hình dạng đó", không phải
"đoán xem ABI có dùng được không".

`theory/abi_msvc_theory.py` (kho Iris) phát tay `.ll`, biên dịch cùng một TU C++ bằng
`clang++ -target x86_64-pc-windows-msvc`, link, chạy:

| Probe | IR / khẳng định | Kết quả |
|---|---|---|
| `free_fn` | `define i32 @"?add@@YAHHH@Z"(i32, i32)` ↔ C++ `int add(int,int)` | ✅ chạy, trả 7 |
| `byval_16` | `define i32 @"?sum16@@YAHUP16@@@Z"(ptr)` ↔ C++ `int sum16(P16)` | ✅ chạy, `ptr` là đúng |
| `sret_12` | `define void @"?make12@@YA?AUP12@@H@Z"(ptr sret(%struct.P12) align 4, i32)` | ✅ chạy, `sret` + mã `?A` đúng |
| `vtable` | `@"??_7Shape@@6B@" = [area, ??_G]`, vptr = field 0 | ✅ C++ gọi ảo vào code của ta, trả 42 |
| `vyn_symbol_control` | `?add@@YHHH@Z` (dạng Vyn 0.6) | ✅ fail link — chứng minh G1 |
| `abi_sweep` (17 hình dạng) | bảng vàng symbol + chữ ký IR cho x64/x86, sinh bằng clang | ✅ khớp `cl` ở cả x64 và x86 |
| cross-link cl ↔ clang | 7 hình dạng aggregate + struct rỗng + struct 5 byte, **hai chiều** (callee clang + caller `cl`, và ngược lại) | ✅ cùng kết quả, x64 **và** x86 |

Kết luận rút ra được từ đây:

- **G1** đúng là chặn thật: chỉ thiếu `A` sau `Y` là C++ không thấy symbol.
- **G2** phải sửa thành `U<struct>@@`, không phải `H`.
- **G4** phải thêm `sret` cho struct > 8 B và truyền struct > 8 B bằng `ptr`; kiểm chứng
  bằng `byval_16`/`sret_12` rằng đó là toàn bộ thay đổi cần ở tầng IR.
- **G5** với MSVC nhẹ hơn tưởng tượng: vftable **không** có offset-to-top/typeinfo, nên
  chỉ cần đúng danh sách slot + `??_G`; tên `_ZTV…` hiện tại vẫn là sai ABI nhưng khối
  lượng sửa nhỏ.
- **L2 không cần RTTI** để chạy: probe `vtable` là gọi ảo thuần, không typeinfo.

Điểm `cross-link` quan trọng hơn cả 5 probe IR: nó chứng minh chữ ký IR của clang là
ABI của MSVC thật, chứ không phải một biến thể chỉ clang hiểu — đã chạy **hai chiều,
cả x64 và x86** (16 hình dạng, tự động bằng `theory/abi_crosslink.py`).

Tái lập **tất cả** bằng một lệnh: `python verify.py` — nó đo lại bảng vàng MSVC, so bảng
trong [HANDOFF-G2-G4.md](HANDOFF-G2-G4.md) §2 với số đo mới, chạy cross-link, 5 probe MSVC,
parity STL, **và cả bốn khẳng định Linux** (`linux_std`, `linux_golden`, `linux_mangle`,
`linux_doc`), rồi ghi `verify.json` kèm phiên bản toolchain. Quy trình và giới hạn:
[VERIFY.md](VERIFY.md).

## 10. Linux: cái gì **không** còn là "của Linux", cái gì **là**

Vì D2 mới nói "song song", cần một dòng kẻ: hai ABI chia sẻ gì, và khác gì. Nếu không có
dòng kẻ này, đội phát triển sẽ viết một hàm phân loại aggregate "chung" và nó sẽ sai ở
đúng nơi khó thấy nhất.

| Thứ | Giống nhau ở MSVC và Itanium | Khác nhau |
|---|---|---|
| bố cục struct thuần | ✅ cùng field order, cùng padding cho 17 hình dạng | `long` 4 B vs 8 B; `wchar_t` 2 vs 4 |
| `vptr` ở field 0 | ✅ | — |
| `this` là tham số 0 | ✅ | không khác trên x64/x86 |
| kiểu struct **byte-identical** | `string_view`, `span<T>`, `vector<T>` | `string` (cùng 32 B, khác chỗ `cap`) |
| truyền/trả aggregate | ❌ | x64: `U3` = `ptr` (MSVC) vs `i24` (Linux); x86: MSVC trả `U1` trong `AL`, Linux `sret` |
| symbol | ❌ | mọi thứ; và **Linux: x64 == x86**, MSVC: `PEA` ≠ `PA` |
| vtable | ❌ | Linux có 2 slot đầu + `_ZTI` **bắt buộc**; MSVC COL nằm *trước* bảng |
| dtor slot | ❌ | 1 slot `??_G` (2 tham số) vs **2 slot** D1/D2 + D0 |

Quy tắc thực dụng cho `ivyc`: **kiểu bố cục là "một spec", còn mọi thứ ở biên là "hai
thunk"** (S11, `stdlib/STRING-VEC-ABI.md`). Hàm phân loại aggregate (`byval`/`sret`/
coerce) **thuộc về biên**, không phải spec — nó phải có hai nhánh, không phải một bảng
chung có điều kiện.

## 9. Linux / Itanium: cùng cách kiểm, khác chỗ tựa

Câu hỏi ở §8 đổi target: *nếu phát ra IR đúng hình dạng Itanium thì C++ thật trên Linux có
gọi được không?* Linux **không có** `cl.exe` để làm trọng tài, nên chỗ tựa khác:

| Probe | Cách kiểm | Kết quả |
|---|---|---|
| `abi_linux` (17 hình dạng) | `clang++ -target {x86_64,i686}-unknown-linux-gnu`, bảng ở §2.5 | ✅ sinh được, dùng làm bảng vàng |
| `G-L1` hai bộ mã hoá | `g++ 12.2.0` và `clang++ 21.1.8` (WSL Debian) cùng đọc một TU → so `nm` | ✅ **khớp 9/9 symbol** |
| `G-L2` mangling `std` | cùng hai compiler, TU có `string`/`string_view`/`vector`/`span`/`unique_ptr` | ✅ khớp; `string` có `__cxx11`, `span` có `Lm18446744073709551615` |
| `linux_std` | chạy C++ thật, in `sizeof`/`cap`/SSO/tăng trưởng | ✅ `sizeof=32 cap@2 sso=15 grow=30/60` |
| vtable / RTTI | đọc IR của `_ZTV`/`_ZTI`/thunk (§ABI-VTABLE 4) | ✅ đo được, ghi trong tài liệu con |
| callee **Vyn** trên Linux | chưa có: `abi_fixtures.py` cần `byval`/`sret` (G4) trước | ⛔ chưa |

Điểm khác biệt về **phương pháp**, không phải về kết luận: trên Windows, "clang nói vậy"
được xác nhận bằng `cl.exe` thật (hai hiện thực độc lập của *cùng* ABI MSVC). Trên Linux,
"clang nói vậy" được xác nhận bằng **g++ thật** — hai hiện thực độc lập của *cùng* Itanium.
Đó là lý do dòng `G-L1` ở trên quan trọng: nó là phép thay thế hợp lệ cho cross-link MSVC,
không phải một phép kiểm yếu hơn.

Chạy: `python theory/abi_linux.py` (cần WSL `Debian`, hoặc chạy trực tiếp trên Linux; đặt
`IRIS_WSL_DISTRO` nếu tên distro khác). Trên CI, job `linux` chạy script này trên
`ubuntu-latest` — cùng script, không có nhánh riêng cho CI.
