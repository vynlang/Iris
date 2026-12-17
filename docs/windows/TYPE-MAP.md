# Ánh xạ kiểu Vyn ↔ C++ trên Windows (ILP32 / LLP64)

> **Kho:** tài liệu sống ở `vyn-iris`. Mọi `selfhost/…`, `spec/…` trỏ vào kho vynlang/vyn
> tại `dec8e07` (`vyn 0.6.0`).
>
> **Nguồn số liệu, theo thứ tự ưu tiên:** (1) MSVC thật — `cl.exe 19.51.36248`
> (`14.51.36231`) cho cả `Hostx64\x86` và `Hostx64\x64`; (2) clang `21.1.6`
> (`--target=i686-pc-windows-msvc` / `x86_64-pc-windows-msvc`) để đối chiếu độc lập;
> (3) `vyn-stage0.exe` (`0.5.0`) cho mã Vyn phát ra. Lệnh tái lập ở §6.
>
> **Bản đối xứng cho Linux (LP64 + Itanium):** [../linux/TYPE-MAP.md](../linux/TYPE-MAP.md).
> Từ 2026-12-12 hai nền là **hai ABI song song** (D2 mới, [../ABI-MAP.md](../ABI-MAP.md) §4).
> Bảng dưới chỉ đúng cho Windows: `long` 8 B trên Linux, `wchar_t` 4 B, `int64` có **hai** mã
> (`l` hoặc `x`) — đừng chép bảng này sang Linux.
>
> **Cùng loại tài liệu, khác chủ đề:** [CLASS-LAYOUT.md](CLASS-LAYOUT.md) — class, kế thừa,
> **Cùng loại tài liệu, khác chủ đề:** [TYPE-CLASS.md](TYPE-CLASS.md) — class, kế thừa,
> kế thừa ảo, method ảo và con trỏ thành viên trên **cùng nền này** (MSVC ABI). Trang này nói
> về *kiểu* (số nguyên, con trỏ, mangling); trang kia nói về *lớp*. Hai trang không thay nhau.
>
> **Quy ước chốt (2026-12-07):** `uint8/int8 … uint64/int64` là kiểu **nguyên thuỷ của Vyn**
> (bit chính xác); mọi kiểu còn lại (`int`, `long`, `long long`, `size`, `iptr`…) là kiểu
> **thuần C**, độ rộng lấy theo `--target` — giống clang, **không khoá cứng**.
>
> **Chốt 2026-12-08:** V1 đồng ý (sửa `unsigned char` → `E`); V2 yêu cầu bên phát triển chính
> sửa cho giống MSVC; V5 xác nhận — khác biệt giữa hai target là **đặc tính kế thừa bắt buộc**.
> `float16`/`bfloat16`/`float128`/`int128`/`uint128` theo C++23 nằm trong thư viện chuẩn nên mỗi
> bên được triển khai riêng: **trên Windows Vyn sẽ triển khai giống clang** (§2.3).

## 0. Hai sửa chữa so với bảng mẫu ban đầu

1. **`WORD` không phải 32-bit.** `WORD` = `unsigned short` = 16-bit (mã `G`); 32-bit là
   `DWORD` (= `unsigned long`, mã `K`) hoặc `LONG` (= `long`, mã `J`). Nên `int32` ↔ `int` (`H`).
2. **Mã mangling theo *kiểu C++ được viết ra*, không theo độ rộng.** `int`→`H`,
   `long`→`J`, `unsigned long`→`K` — cả ba đều 32-bit trên Windows. Đó là lý do
   `typedef` của Win32 phải được giữ nguyên *kiểu như đã viết* khi đi qua FFI.

## 1. Nguyên tắc: hai họ kiểu, hai luật khác nhau

| Họ | Ví dụ | Độ rộng | Mã mangling |
|---|---|---|---|
| **Nguyên thuỷ Vyn** | `int8` `uint8` `int16` `uint16` `int32` `uint32` `int64` `uint64` | cố định, không phụ thuộc target | theo `typedef` của MSVC (§2) — **không phụ thuộc target** |
| **Thuần C** (`#pragma vyn cnumber`) | `char` `short` `int` `long` `long long` và bản `unsigned`; `float` `double` `long double` `bool` `wchar_t`; `size` `iptr` `uptr` | **theo `--target`** | theo §1 và §2 — **phụ thuộc target** |

Hệ quả trực tiếp: họ nguyên thuỷ mã hoá cả **độ rộng**; họ thuần C mã hoá **kiểu C++** rồi
để target quyết định độ rộng. Vì vậy `size` (thuần C) đổi mã và đổi bit giữa hai target,
còn `uint64` (nguyên thuỷ) thì không.

Điều này **đúng bằng MSVC**, không phải quy ước riêng của Vyn — xem §2: MSVC định nghĩa
`typedef long long int64_t`, và `int64_t` trong hàm không xuất hiện trong symbol.

## 2. Bảng check: kiểu Vyn ⇄ kiểu C++ ⇄ bit ⇄ mã mangling

Cột **MSVC** là mã `cl.exe` thật in ra; cột **clang** là mã clang in ra (đối chứng độc lập,
khớp 100% với MSVC); cột **Vyn phát** là mã `vyn-stage0.exe` in ra hôm nay.

### 2.1. Kiểu nguyên thuỷ Vyn (bit chính xác)

| Vyn | Kiểu C++ MSVC dùng để định nghĩa | Bit | Mã | MSVC x86 | MSVC x64 | clang | Vyn phát | Khớp |
|---|---|---|---|---|---|---|---|---|
| `int8` | `__int8` / `signed char` | 8 | `C` | `C` | `C` | `C` | `C` | ✅ |
| `uint8` | `unsigned char` | 8 | `E` | `E` | `E` | `E` | **`D`** | ❌ **V1** |
| `int16` | `__int16` / `short` | 16 | `F` | `F` | `F` | `F` | `F` | ✅ |
| `uint16` | `unsigned short` | 16 | `G` | `G` | `G` | `G` | `G` | ✅ |
| `int32` | `__int32` / `int` | 32 | `H` | `H` | `H` | `H` | `H` | ✅ |
| `uint32` | `unsigned int` | 32 | `I` | `I` | `I` | `I` | `I` | ✅ |
| `int64` | `__int64` / `long long` | 64 | `_J` | `_J` | `_J` | `_J` | `_J` | ✅ |
| `uint64` | `unsigned __int64` / `unsigned long long` | 64 | `_K` | `_K` | `_K` | `_K` | `_K` | ✅ |

Mọi dòng ở đây **giống nhau trên hai target** — đúng như định nghĩa "nguyên thuỷ".

### 2.2. Kiểu thuần C — độ rộng và mã do `--target` quyết định

| Vyn | C++ | ILP32 (x86) | LLP64 (x64) | Mã x86 | Mã x64 | MSVC đo được | Vyn phát | Khớp |
|---|---|---|---|---|---|---|---|---|
| `char` | `char` (MSVC mặc định signed) | 8 | 8 | `D` | `D` | `?b@@YAXD@Z` | `D` | ✅ |
| `signed char` | `signed char` | 8 | 8 | `D` | `D` | — | `D` | ⚠️ V1 |
| `unsigned char` | `unsigned char` | 8 | 8 | `E` | `E` | `?a@@YAXE@Z` | `D` | ❌ V1 |
| `short` | `short` | 16 | 16 | `F` | `F` | `F` | `F` | ✅ |
| `unsigned short` | `unsigned short` (`WORD`) | 16 | 16 | `G` | `G` | `G` | `G` | ✅ |
| `int` | `int` | 32 | 32 | `H` | `H` | `H` | `H` | ✅ |
| `unsigned` | `unsigned int` | 32 | 32 | `I` | `I` | `I` | `I` | ✅ |
| **`long`** | `long` (`LONG`) | **32** | **32** | `J` | `J` | `?t_long@@YAXJ@Z` | `J` ✅ / **`i64`** ❌ | ❌ **V2** |
| `unsigned long` | `unsigned long` (`DWORD`) | 32 | 32 | `K` | `K` | `?t_ulong@@YAXK@Z` | `K` ✅ / **`i64`** ❌ | ❌ **V2** |
| `long long` | `long long` | 64 | 64 | `_J` | `_J` | `_J` | `_J` | ✅ |
| `unsigned long long` | `unsigned long long` | 64 | 64 | `_K` | `_K` | `_K` | `_K` | ✅ |
| `bool` | `bool` | 8 | 8 | `_N` | `_N` | `_N` | `_N` | ✅ |
| `wchar_t` | `wchar_t` (unsigned) | 16 | 16 | `_W` | `_W` | `?a@@YAX_W@Z` | — | ⛔ chưa hỗ trợ (§5.3) |
| `char16_t` | `char16_t` | 16 | 16 | `_S` | `_S` | `?b@@YAX_S@Z` | — | ⛔ chưa hỗ trợ |
| `char32_t` | `char32_t` | 32 | 32 | `_U` | `_U` | `?c@@YAX_U@Z` | — | ⛔ chưa hỗ trợ |
| `char8_t` | `char8_t` (C++20) | 8 | 8 | `_Q` | `_Q` | `?d@@YAX_Q@Z` | — | ⛔ chưa hỗ trợ |
| `float` | `float` | 32 | 32 | `M` | `M` | `M` | `M` | ✅ |
| `double` | `double` | 64 | 64 | `N` | `N` | `N` | `N` | ✅ |
| **`long double`** | `long double` | **64** | **64** | `O` | `O` | `?t_ldouble@@YAXO@Z` | `N` | ❌ **V3** |
| **`size`** | `size_t` = `unsigned __int64` (x64) / `unsigned int` (x86) | **32** | **64** | **`I`** | **`_K`** | `?c@@YA_K_K@Z` / `?c@@YA_KI@Z` | `_K` luôn | ❌ **V4** |
| **`iptr`** | `intptr_t` = `__int64` (x64) / `int` (x86) | **32** | **64** | **`H`** | **`_J`** | `?t_ptrdiff@@YAXH@Z` / `?t_ptrdiff@@YAX_J@Z` | `J` luôn | ❌ **V4** |
| **`uptr`** | `uintptr_t` = `unsigned __int64` / `unsigned int` | **32** | **64** | **`I`** | **`_K`** | — | `_K` luôn | ❌ **V4** |

Ghi chú `long double`: MSVC in **`sizeof(long double) = 8`** và `alignof = 8` trên **cả hai**
target (`sz6_x86.exe`, `sz6_x64.exe`) — MSVC không có `long double` 80-bit (trái với System V
trên Linux). MSVC truyền nó bằng `xmm` (`movsd QWORD PTR [rsp+8], xmm0`), cùng độ rộng 8 B,
nên Vyn gửi `double` không sai dữ liệu — chỉ sai tên.

### 2.3. Kiểu C++23 — làm giống clang (đã chốt)

Năm kiểu dưới đây nằm trong **thư viện chuẩn C++23**, không phải kiểu builtin của ngôn ngữ:
mỗi bên được tự triển khai. Chốt: **trên Windows Vyn triển khai giống clang**, không phải
giống MSVC (MSVC không có kiểu nào trong số này). Giới hạn còn lại: kiểu clang-phát không có
định nghĩa trong C++ chuẩn, nên việc "giống clang" chỉ đúng khi phía C++ cũng biên dịch bằng
clang (hoặc định nghĩa tường minh cùng độ rộng).

| Vyn | Độ rộng | C++/C++23 tương đương | clang phát | Vyn phát (nay) | Vyn phải phát |
|---|---|---|---|---|---|
| `float16` | 2 B (`half`) | `std::float16_t` (C++23); clang bọc `_Float16` thành `__clang::_Float16` | `U_Float16@__clang@@` | `M` (= `float` 4 B) | `U_Float16@__clang@@` |
| `bfloat16` | 2 B (`bfloat`) | `std::bfloat16_t` (C++23) | chưa có encoding | `M` | **chờ** (xem ghi chú 3) |
| `float128` | 16 B (`fp128`) | `std::float128_t` (C++23) | `__float128` bị **từ chối** trên target Windows | `N` (= `double`) | **chờ** (xem ghi chú 3) |
| `int128` | 16 B (`i128`) | `__int128` (clang) / `_BitInt(128)` (C23) | `_L`, truyền bằng **con trỏ** | `_J` (sai hẳn) | `_L` + `ptr` (x64); lỗi (x86) |
| `uint128` | 16 B (`i128`) | `unsigned __int128` / `unsigned _BitInt(128)` | `_M`, truyền bằng **con trỏ** | `_J` (sai hẳn) | `_M` + `ptr` (x64); lỗi (x86) |

Bốn ghi chú đo được, quyết định phạm vi "giống clang":

1. **`int128`/`uint128` là ca duy nhất sửa được ngay.** clang phát `_L`/`_M` và truyền bằng
   con trỏ (`ptr`) trên **x64**; trên x86 clang từ chối — *"__int128 is not supported on this
   target"* — nên x86 phải **báo lỗi compile** thay vì phát symbol sai. MSVC (cả hai target)
   cũng từ chối `__int128` (C4235), nên mã này **chỉ clang dùng được**.
2. **`float16` giống clang nghĩa là phát `U_Float16@__clang@@`** — một *struct* trong namespace
   `__clang`; MSVC không có kiểu này, nên symbol chỉ giải được khi phía C++ cũng là clang.
3. **`bfloat16`/`float128` chưa có mã clang** trên target Windows (clang từ chối `__float128`;
   `__bf16` không có encoding MSVC). Hai mục này tạm giữ nguyên (`M`, `N`) và sẽ chốt khi có
   biểu diễn C++ tương ứng — chưa thể "giống clang" vì clang chưa có gì để giống.
4. Symbol đúng mà layout sai thì tệ hơn symbol sai: linker không bắt được. Bảng này là điều
   kiện tiên quyết trước khi mở `--llvm` cho link chéo.

## 3. Mã mangling của cấu trúc (không phải kiểu nguyên thuỷ)

| Cấu trúc | C++ | x86 | x64 | MSVC | Vyn phát | Khớp |
|---|---|---|---|---|---|---|
| struct by value | `struct S` | `US@@` | `US@@` | `?t_p64@@YAXUP64@@@Z` | `H` | ❌ G2 |
| struct trả về | `struct S` | `?AUS@@` | `?AUS@@` | `?mk4@@YA?AUS4@@H@Z` | `H` | ❌ G2 |
| enum (scoped hay không) | `enum E` | `W4E@@` | `W4E@@` | `?t_enum@@YAXW4Color@@@Z` | scoped `W4E@@` ✅ / unscoped `H` ❌ | ⚠️ G3 |
| `T&` | `T&` | `AA<T>` | `AEA<T>` | — | `AAV` | ❌ G6 |
| `const T&` | `const T&` | `AB<T>` | `AEB<T>` | `?t_cref@@YAXAEBUS@@@Z` | `AAV` | ❌ G6 |
| `T*` | `T*` | `PA<T>` | `PEA<T>` | `?t_ptr@@YAXPEAH@Z` / `?t_ptr@@YAXPAH@Z` | `PAV` | ❌ G6 |
| `void` (kiểu) | `void` | — | — | `?t_voidret@@YAXXZ` | `?A` | ❌ G2 |

Chi tiết đầy đủ của các mục G2/G3/G6: [../ABI-SYMBOLS.md](../ABI-SYMBOLS.md).

## 4. Trạng thái quyết định

| # | Vấn đề | Trạng thái |
|---|---|---|
| **V1** | `unsigned char` mangle `D` thay vì `E` | ✅ **đồng ý** — sửa; trùng symbol `char`/`unsigned char` là lỗi cứng |
| **V2** | `long`/`unsigned long` độ rộng 8 B thay vì 4 B | 📌 **yêu cầu bên phát triển chính sửa cho giống MSVC** |
| **V3** | `long double` mangle `N` thay vì `O` | ✅ sửa (một dòng) |
| **V4** | `size`/`iptr`/`uptr` không phụ thuộc target | 📌 cùng gói sửa với V2 (cần tham số độ rộng target) |
| **V5** | Khác biệt ILP32 ↔ LLP64 | ✅ **xác nhận: đặc tính kế thừa bắt buộc**, không phải lỗi |
| 2.3 | `float16`/`bfloat16`/`float128`/`int128`/`uint128` | ✅ **làm giống clang trên Windows** (2 mục còn chờ encoding, xem §2.3) |

### 4.1. Chi tiết từng mục

> Bản viết cho đội triển khai (mức ưu tiên P0–P3, output đo, đề xuất):
> [FINDINGS-v0.6.0.md](FINDINGS-v0.6.0.md).

- **V1 — đã duyệt.** MSVC: `void a(unsigned char)` → `?a@@YAXE@Z`; Vyn: `int32 t_uchar(unsigned
  char)` → `?t_uchar@@YHD@Z`. Nguyên nhân: `selfhost/codegen/emitter.vyn:2034` khớp nhánh `char`
  trước và bỏ qua `is_unsigned` (HIR vẫn giữ `int32_t(unsigned char x)` — **dữ liệu đã đúng,
  chỉ emitter bỏ**). Hệ quả: `char` và `unsigned char` cho ra **cùng một symbol** → hai `define`
  trùng tên trong IR. Cùng một nhánh này cũng làm `signed char` ra `D` là đúng, nhưng chỉ **do
  may mắn** — phải phân nhánh tường minh để `signed`/`unsigned`/`plain` mỗi thứ một mã.
  *(Ghi chú: `signed char` vốn phải là `C` theo MSVC; Vyn hiện in `D`. §2.2 xếp dòng này `⚠️ V1`
  vì cùng gốc lỗi.)*
- **V2 — chuyển cho bên phát triển chính**, sửa cho giống MSVC: trên Windows `long` =
  **4 byte, mã `J`**, **cả x86 lẫn x64** (MSVC và clang đều vậy; `spec/types.md:63` đang ghi
  "8 byte (x64)" là **sai**, cần sửa song song). Hiện Vyn phát `J` nhưng `alloca i64` → phía C++
  đọc 4 byte thấp của một giá trị 8 byte, **sai dữ liệu ở bit 32..63**. Trên x64 clang **không**
  mở rộng dấu 32→64 khi truyền `long` (đo được: `mov DWORD PTR [rsp+8], ecx` / `mov eax, DWORD
  PTR v$[rsp]`), khác `long long` dùng trọn `rcx` — nên đây là **lỗi ABI thật**, không chỉ sai
  tên: `LONG -1` đi qua thành `0x00000000FFFFFFFF`.
- **V3 — sửa cùng lượt với V1/V2.** Độ rộng 8 B của `long double` Vyn đang **khớp** MSVC
  (`sizeof(long double) = 8`, `alignof = 8` trên cả hai target); chỉ mã sai (`N` → `O`).
- **V4 — đi kèm V2.** MSVC x86 `I`/`H`/`I`, x64 `_K`/`_J`/`_K`; hiện Vyn phát `_K`/`J`/`_K` cố
  định (`emitter.vyn:2051-2053`), riêng `iptr` mangle `J` (C++ `long`) dù giá trị là `i64` — sai
  trên **cả hai** target. Cần một tham số "độ rộng con trỏ" xuyên suốt `emit_mangle_type` **và**
  bảng độ rộng của mọi kiểu thuần C — cùng gốc với V2.
- **V5 — đã xác nhận là đặc tính bắt buộc.** Dưới đây là **toàn bộ** những gì khác nhau giữa
  hai target Windows; ngoài danh sách này mọi thứ phải giống hệt nhau:

| Hạng mục | ILP32 (x86) | LLP64 (x64) | Ghi chú |
|---|---|---|---|
| kích thước con trỏ | 4 | 8 | |
| `long` | 4 (`J`) | 4 (`J`) | **giống nhau** — khác với Linux LP64 |
| `size` | 4 (`I`) | 8 (`_K`) | |
| `iptr` / `uptr` | 4 (`H` / `I`) | 8 (`_J` / `_K`) | |
| `ptrdiff_t` | 4 (`H`) | 8 (`_J`) | |
| `long double` | 8 (`O`) | 8 (`O`) | **giống nhau** trên Windows (khác System V 80-bit) |
| `int128` / `uint128` | lỗi | 16, truyền `ptr` (`_L`/`_M`) | |
| struct > 8 B | `ptr` + `byval(...) align 4` | `ptr` (con trỏ thuần) | |
| `T*` | `PA<T>` | `PEA<T>` | |
| `T&` / `const T&` | `AA<T>` / `AB<T>` | `AEA<T>` / `AEB<T>` | |
| mọi kiểu nguyên thuỷ Vyn | như §2.1 | **giống hệt x86** | |

> Chính vì bảng này ngắn và cố định, nó **không được phép phình ra**: mỗi lần thêm một khác
> biệt mới giữa hai target, phải coi đó là bug chứ không phải tính năng.
## 5. `#pragma vyn cnumber`: cổng duy nhất cho kiểu C

Kiểu **không** thuộc thư viện chuẩn C++ (`long`, `long long`, `int`, `short`, `char`, `float`,
`double`, `long double`, …) bị **khoá ở mức cú pháp**: dùng mà không bật thì compiler báo lỗi
ngay, không phải cảnh báo. Đo được (`vyn-stage0.exe`):

    $ vyn --llvm nopragma.vyn
    nopragma.vyn:1:15: error: C-style type 'long' requires #pragma vyn cnumber; use int64
    nopragma.vyn:2:13: error: C-style type 'int' requires #pragma vyn cnumber; use int32/uint32
    nopragma.vyn:3:11: error: C-style type 'float' requires #pragma vyn cnumber; use float32

Vị trí cài đặt: `selfhost/parsing/parser.vyn:1488-1549` (mỗi từ khoá C một thông điệp riêng),
cộng `parser.vyn:1460` cho tiền tố `signed`/`unsigned` và `parser.vyn:1388` cho nhận diện đầu
câu lệnh. Cờ do `selfhost/parsing/preprocessor.vyn:1764` bật khi gặp `#pragma vyn cnumber`
(chấp nhận cả `#pragma ivy cnumber` cho mã cũ). **Phạm vi: một translation unit, luôn một
chiều** — chỉ có thể bật, không có cú pháp tắt (`#pragma vyn cnumber off` bị coi là pragma lạ:
giá trị vẫn bật, và `--tokens` không in ra gì). Hiện không có cờ dòng lệnh tương đương.

### 5.1. Vì sao đây là mặc định đúng

1. **Kiểu Vyn và kiểu `cstdint` đều là `using` của cùng một kiểu C.** MSVC định nghĩa
   `int32_t` = `int`, `int64_t` = `long long`, `uint8_t` = `unsigned char`,
   `size_t` = `unsigned __int64`/`unsigned int`. Nên ở **biên ABI chúng là một**:
   Vyn xuất `void f(int32)` thì C++ gọi được bằng `f(int32_t)`, `f(int)`, `f(std::int32_t)` —
   cùng một symbol `?f@@YAXH@Z`. Tương tự `int8` ↔ `signed char` (`C`), `uint8` ↔
   `unsigned char` (`E`).
2. **Lỗi phổ biến nhất khi viết FFI là đổi họ kiểu, không phải đổi mã.** `long` → `int64`
   làm symbol đổi (`J` → `_J`) và độ rộng đổi (4 → 8 byte trên Windows) — hỏng **cả hai**
   đầu, nhưng **linker không bắt được**: hai bên vẫn ra `?f@@YAX...` với tham số cùng thanh
   ghi. Cổng cú pháp buộc người viết phải *quyết định* thay vì *gõ nhầm*.
3. **Mã Vyn giữ được tính không phụ thuộc nền tảng.** Không dùng kiểu C thì không bao giờ
   gặp V5; dùng thì đã có tài liệu này đi kèm.

### 5.2. Cảnh báo: không khuyến khích dùng `#pragma vyn cnumber`

> **Chỉ bật khi thật sự cần bắt tay với C/C++.** Mọi kiểu Vyn đã có bản bit chính xác
> (`int8`…`int64`, `uint8`…`uint64`, `float32`, `float64`) — dùng bản đó trước.

Lý do cụ thể:

- Kiểu thuần C **không có độ rộng cố định** — đúng ra là không *đọc được* từ source, phải tra
  §2.2 theo target. Bản thân việc đó đã là một nguồn lỗi trên mỗi lần port.
- Hai họ kiểu **không phải cùng một thứ**, dù biên ABI gộp chúng: `long` là kiểu C (LLP64,
  4 byte) còn `int64` là nguyên thuỷ Vyn (8 byte). Dùng lẫn trong một module là mầm của loạt
  lỗi V2/V4.
- `size`/`iptr`/`uptr` là kiểu thuần C **thay đổi theo target** — mọi hàm dùng chúng sẽ khác
  nhau giữa x86 và x64 ở mức ABI, trong khi cùng một code Vyn không đổi.
- Trình biên dịch **không có** chế độ cảnh báo "đây là kiểu C" ngoài cổng cú pháp ở §5: nếu
  đã bật pragma thì không còn lớp kiểm tra nào nữa.

### 5.3. Trạng thái hiện tại của lớp kiểm tra (đo được, 2026-12-08)

| Hành vi | Kết quả | Ghi chú |
|---|---|---|
| `long`/`int`/`short`/`float`/`double`/`char`/`long double`/`bool` khi **chưa** bật | ❌ lỗi kèm gợi ý | ✅ đúng thiết kế |
| `signed`/`unsigned` khi **chưa** bật | ❌ lỗi | ✅ |
| `wchar_t`, `char16_t`, `char32_t`, `char8_t` | ❌ không phải kiểu (kể cả khi đã bật) | lỗ hổng: C++ reader có thể dùng, Vyn không tả được |
| `int8`…`uint64`, `float32`, `float64` khi **chưa** bật | ✅ dùng được | ✅ đúng ý đồ |

Ba việc còn lại cho phía phát triển chính, kèm bằng chứng đo được:

1. **`signed char` đang ra `D` (phải là `C`).** `int32 f(signed char)` phát `?b@@YHD@Z`; MSVC
   phát `?b@@YAXC@Z` cho `signed char`. HIR in `char x` — **bit dấu sống sót ở HIR nhưng bị
   mất ở emitter**, cùng gốc với V1 (`emitter.vyn:2034`).
2. **`long`/`unsigned long` rộng 8 byte** (V2) — trên Windows phải là 4 byte.
3. **Thiếu `wchar_t`/`char16_t`/`char32_t`/`char8_t`.** Trên Windows `wchar_t` 16 bit, mã `_W`
   — cần có, ít nhất để mô tả chữ ký C++ của Win32 API. `char16_t` = `_S`, `char32_t` = `_U`,
   `char8_t` = `_Q` — cả ba **đo trực tiếp bằng `cl`** (`?b@@YAX_S@Z`, `?c@@YAX_U@Z`,
   `?d@@YAX_Q@Z`), không suy từ clang.

## 6. Tái lập

MSVC (cần `INCLUDE`/`LIB` của Windows SDK; kit ở máy này là `D:\Windows Kits\10\10.0.26100.0`):

    $vc  = "D:\Program Files\Microsoft Visual Studio\18\Community\VC\Tools\MSVC\14.51.36231"
    $sdk = "D:\Windows Kits\10\Include\10.0.26100.0"
    $env:INCLUDE = "$vc\include;$sdk\ucrt;$sdk\um;$sdk\shared"
    $env:LIB     = "$vc\lib\x64;D:\Windows Kits\10\Lib\10.0.26100.0\ucrt\x64;D:\Windows Kits\10\Lib\10.0.26100.0\um\x64"
    & "$vc\bin\Hostx64\x64\cl.exe" /nologo /c /FA /Fo"out.obj" probe.cpp   # -> probe.asm: "?t_long@@YAXJ@Z PROC"

Đổi `Hostx64\x64`/`x64` thành `Hostx64\x86`/`x86` để lấy cột ILP32.
Không có `INCLUDE` cũng chạy được với `__int64`/`unsigned char` (không cần header).

clang (đối chứng, không cần SDK):

    clang++ -target x86_64-pc-windows-msvc -O0 -S -emit-llvm types.cpp -o x64.ll
    clang++ -target i686-pc-windows-msvc   -O0 -S -emit-llvm types.cpp -o x86.ll

Vyn:

    & D:\project\Ivy\ivyc\selfhost\bootstrap\vyn-stage0.exe --llvm types.vyn

Output dùng cho bảng §2 (trích nguyên văn):

    ; MSVC cl 19.51.36248, x64
    ?a@@YAXE@Z PROC      ; a(unsigned char)     -> E
    ?b@@YAXD@Z PROC      ; b(char)              -> D
    ?e@@YAXC@Z PROC      ; e(signed char)       -> C
    ?a@@YAX_W@Z PROC     ; a(wchar_t)           -> _W
    ?b@@YAX_S@Z PROC     ; b(char16_t)          -> _S
    ?c@@YAX_U@Z PROC     ; c(char32_t)          -> _U
    ?d@@YAX_Q@Z PROC     ; d(char8_t)           -> _Q   (/std:c++20)
    ?c@@YA_K_K@Z PROC    ; c(size_t)  x64       -> _K
    ?t_long@@YAXJ@Z PROC ; long                 -> J
    ?t_ldouble@@YAXO@Z PROC ; long double       -> O
    ?t_enum@@YAXW4Color@@@Z PROC                -> W4Color@@
    ?t_cref@@YAXAEBUS@@@Z PROC                  -> AEBUS@@@
    ?t_p64@@YAXUP64@@@Z PROC                    -> UP64@@

    ; MSVC cl 19.51.36248, x86   (chỉ khác ở size/pointer)
    ?c@@YA_KI@Z PROC                            -> I
    ?t_ptrdiff@@YAXH@Z PROC                     -> H
    ?t_ptr@@YAXPAH@Z PROC                       -> PAH
    ?t_cref@@YAXABUS@@@Z PROC                   -> ABUS@@@

    ; Vyn (host x64)
    define i32 @"?t_uchar@@YHD@Z"(i8 %arg0)      ; unsigned char -> D  (V1)
    define i32 @"?t_long@@YHJ@Z"(i64 %arg0)      ; long          -> J, nhưng 64 bit (V2)
    define i32 @"?t_ldouble@@YHN@Z"(double %arg0); long double   -> N  (V3)
    define i32 @"?t_size@@YH_K@Z"(i64 %arg0)     ; size          -> _K luôn (V4)
    define i32 @"?t_iptr@@YHJ@Z"(i64 %arg0)      ; iptr          -> J  (V4)
