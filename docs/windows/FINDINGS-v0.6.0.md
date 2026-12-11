# Phát hiện — ảnh chụp `vyn 0.6.0` (`dec8e07`) trên target Windows/MSVC

> **Dành cho:** đội triển khai (compiler). **Nguồn:** Iris, đo 2026-12-07/08.
> Mỗi phát hiện có: kỳ vọng (theo MSVC thật / tài liệu `spec/`), thực tế đo được, lệnh đo,
> `file:dòng`, mức độ, và đề xuất. Không có mục nào ở đây là quan điểm thiết kế — chỉ là
> **chênh lệch giữa tài liệu/hợp đồng và hành vi thực tế**.

**Môi trường đo**

| Thành phần | Giá trị |
|---|---|
| Compiler Vyn | `selfhost/bootstrap/vyn-stage0.exe` — seed `vyn 0.5.0 (1707dd08d832)` |
| Kho | `vynlang/vyn` @ `dec8e07` (`vyn 0.6.0`, dòng 0.7.0 chưa phát hành) |
| MSVC | `cl.exe 19.51.36248` (`VC\Tools\MSVC\14.51.36231`), `Hostx64\x86` **và** `Hostx64\x64` |
| Windows SDK | `10.0.26100.0` (cần cho `INCLUDE`/`LIB`) |
| clang | `21.1.6`, `--target=i686-pc-windows-msvc` / `x86_64-pc-windows-msvc` |

Đo bằng MSVC thật chứ không bằng clang: clang **chỉ trùng** MSVC cho các kiểu trong bảng này,
nhưng MSVC mới là ABI đích của target `*-pc-windows-msvc` (D1/D2).

**Mức độ:** `P0` = sai ABI / trùng symbol, phải sửa trước khi tuyên bố L0 · `P1` = sai
symbol hoặc sai độ rộng, lộ ra ngay khi link với C++ thật · `P2` = lỗ hổng biểu đạt, chưa
chặn L0 nhưng chặn việc mô tả API Win32 · `P3` = chất lượng chẩn đoán.

## Bảng tổng hợp

| # | Phát hiện | Mức | `file:dòng` | Đề xuất |
|---|---|---|---|---|
| **F1** | `unsigned char` mangle `D` thay vì `E` → trùng symbol với `char` | **P0** | `emitter.vyn:2034` | phân nhánh theo `is_unsigned` |
| **F2** | `signed char` mangle `D` thay vì `C` | **P0** | `emitter.vyn:2034` | như F1 |
| **F3** | `long` / `unsigned long` là 8 byte trên Windows; phải là 4 | **P0** | `spec/types.md:63`, bảng độ rộng | sửa cả spec lẫn code |
| **F4** | `iptr` mangle `J` (C++ `long`) nhưng giá trị 8 byte | **P0** | `emitter.vyn:2051-2053` | `H` (x86) / `_J` (x64) |
| **F5** | `size`/`uptr` cố định x64 ở mọi target | **P0** | `emitter.vyn:2051-2053` | `I` (x86) / `_K` (x64) |
| **F6** | `long double` mangle `N` thay vì `O` | P1 | `emitter.vyn:2043` | thêm nhánh `long double` |
| **F7** | `int128`/`uint128` mangle `_J` (64-bit `long long`) | P1 | `emitter.vyn:2051` | `_L`/`_M` + `ptr` (x64) |
| **F8** | `float16`/`bfloat16`/`float128` bị mangle như `float`/`double` | P1 | `emitter.vyn:2058-2061` | theo clang (§2.3 TYPE-MAP) |
| **F9** | `void` làm tham số vẫn compile, phát `?A` + tham số `void` | P1 | `parser.vyn` (parse_type) | báo lỗi |
| **F10** | `#pragma vyn cnumber off` không tắt được, không cảnh báo | P2 | `preprocessor.vyn:1757-1766` | nhận `on`/`off` |
| **F11** | thiếu `wchar_t` `char16_t` `char32_t` `char8_t` | P2 | `parser.vyn:1488-1549` | thêm 4 kiểu, mã `_W` `_S` `_U` `_Q` |
| **F12** | `#pragma` chỉ một chiều, phạm vi TU, không có cờ CLI | P3 | `preprocessor.vyn:1764` | tài liệu hoá / `-Xclang` tương đương |

## F1 + F2 — `signed char` / `unsigned char` mangle sai, và trùng symbol

**Kỳ vọng (MSVC, đo):**

    void a(unsigned char) {}   ->  ?a@@YAXE@Z
    void b(char) {}            ->  ?b@@YAXD@Z
    void e(signed char) {}     ->  ?e@@YAXC@Z

**Thực tế (Vyn):**

    #pragma vyn cnumber
    int32 a(unsigned char x) { return 0; }   ->  ?a@@YHD@Z     (đúng phải là E)
    int32 b(char x)          { return 0; }   ->  ?b@@YHD@Z     (đúng)
    int32 e(signed char x)   { return 0; }   ->  ?e@@YHD@Z     (đúng phải là C)

**Nguyên nhân:** `selfhost/codegen/emitter.vyn:2034` — nhánh `char` so sánh `streq` trên
`t.base` và **bỏ qua `t.is_unsigned`**, nên `char`, `signed char`, `unsigned char` cùng
rơi vào `D`.

**Bằng chứng "dữ liệu đã có, emitter làm mất":** HIR vẫn giữ đúng dấu:

    function t_uchar
      return int32_t(unsigned uint8_t x)      <- chú ý: có "unsigned"
    function t_schar
      return int32_t(char x)                  <- "signed" bị mất sớm hơn, ở parse_type

**Hệ quả nặng nhất — hai hàm trùng symbol:** trong *cùng một* TU, `char a(char)` và
`b(unsigned char)` cho ra hai `define` cùng tên `@"?x@@YHD@Z"` → IR không hợp lệ; nếu lọt
qua được thì C++ sẽ gọi **nhầm hàm**. Đây là lỗi cứng, không phải khác biệt về kiểu.

**Đề xuất:** thêm nhánh trước `char`:

- `unsigned char` → `E`; `signed char` → `C`; `char` → `D`. Xử lý `is_unsigned` **và** một
  cờ "explicitly signed" (giữ thông tin này qua `parse_type` → HIR → emitter; hiện
  `parse_type:1464` đặt `t.is_unsigned = 0` cho `signed` nên không phân biệt được
  `char` với `signed char`).
- Fixture đề xuất: `?e@@YAXC@Z`, `?a@@YAXE@Z`, `?b@@YAXD@Z` ba symbol **khác nhau**.
## F3 — `long` / `unsigned long` là 8 byte trên Windows

**Kỳ vọng (MSVC + clang, cả x86 lẫn x64):** `long` = **4 byte**, `unsigned long` = **4 byte**.
Mã mangling `J`/`K` trên **cả hai** target (`long` khác Linux LP64 — Windows dùng LLP64 *và*
ILP32 đều 4 byte).

    4-byte check (cl 19.51, x64, /Od):
    ?a@@YAHJ@Z  mov DWORD PTR [rsp+8], ecx   <- tham số long đi vào bằng 32 bit
    ?b@@YAH_J@Z mov QWORD PTR [rsp+8], rcx   <- long long đi vào bằng 64 bit

**Thực tế (Vyn):** mã đúng, **độ rộng sai**:

    define i32 @"?t_long@@YHJ@Z"(i64 %arg0)    ; 64 bit!
    define i32 @"?t_ulong@@YHK@Z"(i64 %arg0)   ; 64 bit!

`--hir` giữ `long x`, nhưng bảng độ rộng của emitter phân giải `long` → `i64`. Đây là
**lỗi ABI thật**: phía C++ đọc 4 byte thấp của một giá trị 8 byte. Ví dụ `LONG -1` đi qua
thành `0x00000000FFFFFFFF` khi đọc bằng 8 byte, hoặc bị cắt còn `-1` khi đọc bằng 4 byte
nhưng stack slot lệch 4 byte so với caller `push`.

**Tài liệu trong kho cũng sai:** `spec/types.md:63` ghi "long: 8 byte (x64)" — phải là
**4 byte cả x86 lẫn x64**, kèm ghi chú "khác Linux LP64".

> Đây là quyết định đã chốt (V2 trong TYPE-MAP): `long` là **kiểu thuần C**, độ rộng lấy
> theo `--target` như clang, không khoá cứng. Sửa ở bảng độ rộng, không sửa ở emitter.

**Đề xuất:** một bảng `type_width(target, name) -> bits` dùng chung cho emitter và `spec`;
test: trên `--target msvc`, `long` phải ra `i32`, `alloca i32`, và `long long` ra `i64`.

## F4 + F5 — `size`/`iptr`/`uptr` không phụ thuộc target

**Kỳ vọng (đo bằng `cl` thật, hai target):**

| Kiểu | x86 | x64 |
|---|---|---|
| `size_t` | `?c@@YA_KI@Z` (4 B) | `?c@@YA_K_K@Z` (8 B) |
| `ptrdiff_t`/`intptr_t` | `?t_ptrdiff@@YAXH@Z` (4 B) | `?t_ptrdiff@@YAX_J@Z` (8 B) |

**Thực tế (Vyn):** `emitter.vyn:2051-2053` luôn phát theo x64:

    define i32 @"?t_size@@YH_K@Z"(i64 %arg0)   ; phải là I trên x86
    define i32 @"?t_iptr@@YHJ@Z"(i64 %arg0)    ; phải là H trên x86
    define i32 @"?t_uptr@@YH_K@Z"(i64 %arg0)   ; phải là I trên x86

`iptr` còn **sai trên cả hai** target: mangling `J` = C++ `long` (4 byte) nhưng giá trị
`i64` — kể cả trên x64, nơi `intptr_t` phải là `_J`.

**Đề xuất:** `emit_mangle_type` cần tham số "độ rộng con trỏ" (`ptr_bits`), lấy từ
`--target`, và dùng nó cho cả (`size`, `iptr`, `uptr`) ở **hai** chỗ: chuỗi mã và kiểu LLVM.

## F6 — `long double` mangle `N` thay vì `O`

MSVC: `?t_ldouble@@YAXO@Z` — và **`sizeof(long double) = 8`, `alignof = 8` trên cả x86 lẫn
x64** (đã chạy `sz6_x86.exe`, `sz6_x64.exe`; MSVC không có `long double` 80-bit).
Vyn phát `?t_ldouble@@YHN@Z` (`N` = `double`) và `double`.

Độ rộng **đang khớp** MSVC (cùng 8 B, cùng truyền bằng `xmm`), nên ABI thân hàm không sai;
chỉ symbol sai — nhưng symbol sai là **link fail** ngay khi C++ khai báo `void f(long double)`.

**Đề xuất:** một dòng trong `emitter.vyn:2043` (nhánh `double` đang bắt cả `long double`).

## F7 — `int128`/`uint128` mangle chung với `int64`

Vyn: `?t_i128@@YH_J@Z` (=`long long`). clang x64: `?f_i128@@YAX_L@Z` / `?f_u128@@YAX_M@Z`,
**truyền bằng con trỏ** (16 B). MSVC từ chối `__int128` trên cả hai target (C4235), clang
x86 từ chối (`__int128 is not supported on this target`).

→ Đây là ca "làm giống clang" (đã chốt): x64 `_L`/`_M` + `ptr`; x86 **lỗi compile**, không
phát symbol.

## F8 — `float16`/`bfloat16`/`float128` bị mangle như `float`/`double`

    float16    ->  M  (float 4 B)      ; đúng: U_Float16@__clang@@, 2 B
    bfloat16   ->  M  (float 4 B)      ; chưa có encoding
    float128   ->  N  (double 8 B)     ; chưa có encoding trên Windows

Rủi ro: symbol đúng-một-nửa còn tệ hơn symbol sai — linker **không** bắt được khác biệt độ
rộng. `float16` là ca sửa được ngay (clang có mã); hai ca còn lại cần một biểu diễn C++
tương ứng trước khi có mã (§2.3 TYPE-MAP).

## F9 — `void` được nhận làm tham số

    #pragma vyn cnumber
    int32 vp(void x) { return 0; }
    ->  define i32 @"?vp@@YH?A@Z"(void %arg0)    ; tham số toàn cục kiểu void!

C++ không có tham số `void`. Emitter còn sinh `?A` (mã "void" của MSVC) làm mã **tham
số**, sinh ra một `define` chứa tham số `void` — IR vô nghĩa về mặt ABI. Đây là chỗ duy nhất
trong khảo sát Vyn sinh ra IR **không thể** tương ứng với một chữ ký C++ nào.

**Đề xuất:** `parse_type` từ chối `void` khi xuất hiện ở vị trí tham số (chỉ chấp nhận trong
danh sách tham số rỗng `f(void)` nếu muốn tương thích C).
## F10 — `#pragma vyn cnumber off` không tắt được

Chỉ có một regex nhận diện (`preprocessor.vyn:1757-1766`): bất kỳ `#pragma vyn cnumber …`
nào cũng bật cờ. Kiểm chứng:

    #pragma vyn cnumber
    int32 a(long x) { return 0; }
    #pragma vyn cnumber off
    int32 b(int x) { return 0; }     <- vẫn compile (cờ còn bật), KHÔNG cảnh báo

    $ vyn --tokens off.vyn | Select-String pragma      # không in gì
    define i32 @"?a@@YHJ@Z"(i64 %arg0)                 # mã bị ảnh hưởng bởi F3
    define i32 @"?b@@YHH@Z"(i32 %arg0)

Ba hệ quả: (1) pragma đánh vần sai (`#pragma vyn cnumbers`, `#pragma vyn cnumber=0`) bị **im
lặng bỏ qua**; (2) không thể giới hạn phạm vi vào một `namespace`/(tương lai) module; (3) cờ
một khi bật thì **lan khắp TU**, nên `#include` một header C ở giữa sẽ bật cho phần còn lại.

**Đề xuất:** `#pragma vyn cnumber on|off` với ngăn xếp theo scope; `#pragma` không nhận dạng
được trong họ `vyn` phải báo lỗi (hiện chỉ các pragma khác mới được kiểm).

## F11 — thiếu `wchar_t`, `char16_t`, `char32_t`, `char8_t`

Kể cả khi đã bật `#pragma vyn cnumber`:

    error: expected a type (void, bool, int8, int16, int32, int64, uint8, ..., float32, float64, ...)

MSVC (đo, `/std:c++20`, x86 và x64 **giống nhau**):

| Kiểu C++ | Mã | Độ rộng |
|---|---|---|
| `wchar_t` | `_W` (`?a@@YAX_W@Z`) | 16 bit (unsigned) |
| `char16_t` | `_S` (`?b@@YAX_S@Z`) | 16 bit |
| `char32_t` | `_U` (`?c@@YAX_U@Z`) | 32 bit |
| `char8_t` | `_Q` (`?d@@YAX_Q@Z`) | 8 bit (C++20) |

`wchar_t` là chặn đường cho **mọi** chữ ký Win32 API dùng chuỗi (`CreateFileW`,
`MessageBoxW`, `*W` nói chung), nên P2 nhưng là P2 *chặn*: không mô tả được API Windows
nếu không có nó.

**Đề xuất:** thêm 4 từ khoá C++, cùng cổng `cnumber`, cùng bảng độ rộng; `char8_t` là alias
của `uint8` nhưng **phải là mã riêng `_Q`** (khác `E`) — nên không được gộp vào nhánh
`unsigned char`.

## F12 — phạm vi `#pragma vyn cnumber`

- Kích hoạt ở `preprocessor.vyn:1764` (`this.cnumber_ = true`), đọc ra ở
  `parser.vyn:1388`, `:1460`, `:1489`, `:1496`, `:1506`, `:1513`, `:1520`, `:1533`.
- **Chỉ một chiều**: không có chỗ nào đặt lại `false` ngoài khởi tạo (`:180`, `:2664`).
- **Kích hoạt muộn**: cổng đánh giá ở **thời điểm parse**, mà flag của preprocessor chỉ được
  truyền sang parser **sau khi preprocess xong toàn bộ** (`hir/hirdrive.vyn:81`,
  `mir/mirdrive.vyn:104`, `parsing/astdrive.vyn:72`, `parsing/vymdrive.vyn:91`,
  `app/pipeline.vyn:578`, `:1008`). Tức: pragma ở **dòng 500** vẫn có tác dụng với dòng 1
  — thuận tiện, nhưng không phải ngữ nghĩa "pragma có phạm vi".
- **Không có cờ CLI** tương đương; muốn bật cho cả dự án phải sửa từng file.

**Đề xuất:** quyết định rõ và ghi thành hợp đồng — hoặc (a) giữ "cả TU, dòng nào cũng như
dòng nào" (đơn giản, đúng như đang chạy, chỉ cần tài liệu hoá và thêm cảnh báo khi pragma ở
giữa file), hoặc (b) chuyển sang ngữ nghĩa vị trí thật (phiên bản (b) phải đọc flag theo **vị trí
token**, không phải theo `cnumber_enabled()` lúc cuối file).

## Phụ lục — ba điểm "đúng" nhưng dễ bị hiểu nhầm khi đọc code

Ghi lại để đội không "sửa" nhầm:

1. **`bool` → `_N` đúng ở mọi target**, kể cả khi `sizeof(bool)==1`. MSVC cũng vậy.
2. **Mọi mã kiểu C giống hệt nhau ở x86 và x64**, trừ `size`/`iptr`/`uptr`/`ptrdiff_t`
   và độ rộng con trỏ. Trong đó `long` **giống nhau** (4 byte) — khác Linux. Đừng suy từ LP64.
3. **`float128` không phải `_F`** (mã Itanium); MSVC không có kiểu này. Nếu thấy ai thêm
   bằng suy luận từ Itanium, chặn lại.

## Trạng thái

| Mục | Cần | Chặn L0? |
|---|---|---|
| F1, F2 | sửa emitter (+ giữ "explicitly signed" qua HIR) | ✅ có — trùng symbol |
| F3, F4, F5 | bảng độ rộng theo target, dùng chung cho mã + LLVM | ✅ có — sai dữ liệu |
| F6, F7, F8 | nhánh kiểu + bảng mã | ⬜ chưa (symbol sai → link fail rõ ràng) |
| F9 | chặn `void` tham số | ⬜ chưa |
| F10, F11, F12 | ngữ nghĩa pragma + 4 kiểu char | ⬜ chưa (nhưng chặn Win32 API) |

Chi tiết bảng kiểu đầy đủ (mã đúng cho từng kiểu, cả hai target): [TYPE-MAP.md](TYPE-MAP.md).
