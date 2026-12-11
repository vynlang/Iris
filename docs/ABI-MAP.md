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

Hôm nay: **L0 chưa đạt** — symbol hàm C++ không trùng với clang/MSVC (G1), nên
ngay cả `int32 add(int32, int32)` cũng không link được với C++. Thứ duy nhất link được
là `extern "C"`, tức là **ABI C**, không phải L0. L1/L2/L3 cũng chưa — xem §3.

## 1. Sáu mặt cắt của ABI

| # | Mặt cắt | Hiện trạng | Chi tiết |
|---|---|---|---|
| 1 | Layout kiểu & struct | ⚠️ khớp cho struct thuần; đa kế thừa đa hình **sai** | §2.1 |
| 2 | Symbol / name mangling | ❌ lai Itanium–MSVC, tự trùng symbol | [ABI-SYMBOLS.md](ABI-SYMBOLS.md), [windows/TYPE-MAP.md](windows/TYPE-MAP.md), [windows/FINDINGS-v0.6.0.md](windows/FINDINGS-v0.6.0.md) |
| 3 | Vtable / RTTI | ❌ chỉ giống *tên*, không RTTI, không thunk | [ABI-VTABLE.md](ABI-VTABLE.md) |
| 4 | Calling convention | ❌ aggregate by-value/return không qua `byval`/`sret` | §2.3 |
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
| **G9** | Template specialization vào symbol bằng **chữ** (`mangle_args`, `hir_builder.vyn:9211`), không qua mã kiểu của ABI | Itanium `I..E`; MSVC `??$…@` | S1 |
| **G10** | Không `#pragma pack`, không `alignas`, không bitfield | layout chỉ có một biến thể; phải từ chối rõ nếu C++ pack khác | S2 |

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
| **D2** | **MSVC trước.** Đối chiếu chính là `clang -target x86_64-pc-windows-msvc`; Itanium làm sau nhưng fixture phải chạy trên cả hai từ đầu. | ✅ chốt (2026-12-07) |
| **D3** | RTTI/L3 có mở trong 7.x hay không do **dự án chính** quyết định. Iris không tự quyết; tới khi có quyết định, L3 nằm ngoài phạm vi và vtable chỉ cần đủ cho **gọi ảo** (L2). | ⏳ chờ chủ dự án |
| **D4** | `extern "C"` là ABI **C**, không phải C++; nó không chịu ảnh hưởng của D1 và không được đổi tên. | ✅ chốt |

D1/D4 là hệ quả trực tiếp của `spec/deferred.md` §2.3, không phải lựa chọn mới.

D2 đảo thứ tự so với bản đề xuất trước: MSVC x64 có quy tắc truyền/trả aggregate đơn giản
nhất (≤ 8 B trong thanh ghi, > 8 B qua con trỏ, trả > 8 B qua `sret`) và không có
offset-to-top/RTTI trong vtable — tức là **ít bề mặt phải sửa trước khi có kết quả chạy
được**. Itanium còn phải giải quyết RTTI/vtable chuẩn ngay từ L2, nên để sau.

Hệ quả cần ghi vào mọi mục G1–G10: cột "đối chiếu" mặc định là target MSVC; các dòng
Itanium chỉ còn là tham chiếu cho giai đoạn sau.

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

Tái lập **tất cả** bằng một lệnh: `python verify.py` — nó đo lại bảng vàng, so bảng trong
[HANDOFF-G2-G4.md](HANDOFF-G2-G4.md) §2 với số đo mới, chạy cross-link, 5 probe và parity
STL, rồi ghi `verify.json` kèm phiên bản toolchain. Quy trình và giới hạn:
[VERIFY.md](VERIFY.md).
