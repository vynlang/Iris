# Ánh xạ kiểu Vyn ↔ C++ trên Linux (LP64 / Itanium C++ ABI)

> **Kho:** tài liệu sống ở `vyn-iris`. Mọi `selfhost/…`, `spec/…` trỏ vào kho vynlang/vyn
> tại `dec8e07` (`vyn 0.6.0`).
>
> **Bản đối xứng của [../windows/TYPE-MAP.md](../windows/TYPE-MAP.md).** Bên Windows là
> ILP32/LLP64 + MSVC mangling; đây là LP64 + Itanium mangling. Cả hai cùng tồn tại **song
> song** (D2 mới, ABI-MAP §4), không phải bản này thay bản kia.
>
> **Nguồn số liệu:** (1) `g++ 12.2.0` (WSL `Debian 12 bookworm`, x86_64) — **không** phải
> suy từ spec; (2) `clang++ 21.1.8` cùng máy, để đối chiếu độc lập; (3) `clang++
> -target {x86_64,i686}-unknown-linux-gnu` cho hình dạng IR. Lệnh tái lập ở §5.
> Hai compiler cho **cùng một tập symbol** (`G-L1 g++ vs clang++: KHOP`).
>
> **Cùng loại tài liệu, khác chủ đề:** [CLASS-LAYOUT.md](CLASS-LAYOUT.md) — class, kế thừa,
> **Cùng loại tài liệu, khác chủ đề:** [TYPE-CLASS.md](TYPE-CLASS.md) — class, kế thừa,
> kế thừa ảo, method ảo và con trỏ thành viên trên cùng nền này. Trang này nói về *kiểu*
> (số nguyên, con trỏ, mangling); trang kia nói về *lớp*. Hai trang không thay nhau.

## 0. Ba khác biệt so với Windows phải nhớ trước khi đọc bảng

1. **`long` là 8 byte, không phải 4.** Đó là chữ **L** trong LP64. Và nó mang mã `l` —
   *khác* `long long` (`x`) dù cùng 8 byte. Trên Windows hai kiểu này là `J` (4 B) và `_J`.
2. **`int64` không map được bằng "độ rộng".** Cùng 64 bit có **hai** mã: `l` (`long`) và
   `x` (`long long`). Mã đúng phụ thuộc *kiểu C++ bên kia khai báo*, đúng như V5 của bên
   Windows nói — nhưng ở đây hai mã **không** trùng nhau, nên linker **bắt** được lỗi.
   Đây là một điểm Linux **an toàn hơn** Windows.
3. **`wchar_t` là 4 byte, `long double` là 16 byte** (x87 80-bit trong 16 B). Trên Windows:
   2 B và 8 B.

## 1. Nguyên tắc: hai họ kiểu, hai luật — vẫn giữ nguyên

| Họ | Ví dụ | Mã trên Linux | Ghi chú |
|---|---|---|---|
| **Nguyên thuỷ Vyn** | `int8`…`uint64`, `float32`, `float64` | theo **kiểu C có độ rộng chính xác**: `int8`→`a`, `int16`→`s`, `int32`→`i`, `int64`→`l` **hoặc** `x` | xem §2.1 |
| **Thuần C** (`#pragma vyn cnumber`) | `char` `short` `int` `long` `long long`; `float` `double` `long double` `bool` `wchar_t`; `size` `iptr` `uptr` | theo **kiểu C++ được viết ra** | §2.2 |

Khác Windows ở **một điểm quan trọng**: trên Windows, `int32` map sang `int` (`H`) vì MSVC
định nghĩa `int32_t` = `int`. Trên Linux (libstdc++/glibc) `int32_t` = `int` **và** `i` là
mã của `int` — nên vẫn tương thích, nhưng `int8` **không** phải `C`: `int8_t` = `signed
char` = **`a`**. Bảng dưới là kết quả đo, không phải suy luận.

## 2. Bảng check: kiểu Vyn ⇄ kiểu C++ ⇄ mã Itanium

### 2.1. Kiểu nguyên thuỷ Vyn (bit chính xác)

Cột "g++" và "clang++" là `nm` trên object thật của cùng một TU; cột "Vyn phát" là mã
`vyn-stage0.exe` in ra hôm nay bằng mangler MSVC (G1) — trên Linux cột đó **không** dùng
được, đó chính là G1/G2.

| Vyn | Kiểu C++ có đúng độ rộng | Bit | Mã Itanium | g++ | clang++ | Vyn phát (MSVC-style) |
|---|---|---|---|---|---|---|
| `int8` | `signed char` / `int8_t` | 8 | `a` | `a` | `a` | `C` ❌ |
| `uint8` | `unsigned char` / `uint8_t` | 8 | `h` | `h` | `h` | `D` ❌ |
| `int16` | `short` / `int16_t` | 16 | `s` | `s` | `s` | `F` ❌ |
| `uint16` | `unsigned short` | 16 | `t` | `t` | `t` | `G` ❌ |
| `int32` | `int` / `int32_t` | 32 | `i` | `i` | `i` | `H` ❌ |
| `uint32` | `unsigned int` | 32 | `j` | `j` | `j` | `I` ❌ |
| `int64` | **`long`** | 64 | `l` | `l` | `l` | `_J` ❌ |
| `uint64` | `unsigned long` | 64 | `m` | `m` | `m` | `_K` ❌ |
| `int64` | **`long long`** | 64 | `x` | `x` | `x` | `_J` ❌ |
| `uint64` | `unsigned long long` | 64 | `y` | `y` | `y` | `_K` ❌ |
| `float32` | `float` | 32 | `f` | `f` | `f` | `M` ❌ |
| `float64` | `double` | 64 | `d` | `d` | `d` | `N` ❌ |

**Đã chốt (2026-12-25, Iris ↔ đội Vyn):** Vyn map `int64`→`l` (`long`), `uint64`→`m`
(`unsigned long`) — LP64, `int64_t`/`uint64_t` của glibc; **không** đổi sang `x`/`y`. C++ nào khai
báo `long long`/`unsigned long long` sẽ ra `x`/`y` và **link fail** với Vyn (`l`/`m`) — đó là
hành vi mong muốn (linker bắt được); muốn dùng `long long` phải **nói ra** (một attribute hoặc
một hàm `abi_` rõ ràng). Ghi vào CHANGELOG, không để ngầm.

### 2.2. Kiểu thuần C và kiểu phụ

| Vyn / C | C++ | Mã Itanium | Khác Windows |
|---|---|---|---|
| `char` | `char` | `c` | Windows `D` |
| (`signed` prefix) | `signed char` | `a` | Windows `C` |
| (`unsigned` prefix) | `unsigned char` | `h` | Windows `E` |
| `short` | `short` | `s` | cùng mã, khác ở `unsigned` |
| `int` | `int` | `i` | Windows `H` |
| `long` | `long` | `l` (8 B) | Windows `J` (4 B) — **cùng mã khác nghĩa nếu ai đó port bảng** |
| `long long` | `long long` | `x` | Windows `_J` |
| `float` | `float` | `f` | Windows `M` |
| `double` | `double` | `d` | Windows `N` |
| `long double` | `long double` | `e` (16 B, x87) | Windows `O` (8 B) |
| `bool` | `bool` | `b` | Windows `_N` |
| `wchar_t` | `wchar_t` | `w` (4 B) | Windows `_W` (2 B) |
| `size` | `unsigned long` / `size_t` | `m` | Windows `_K`/`I` theo target |
| `iptr` / `uptr` | `long` / `unsigned long` | `l` / `m` | Windows `_J`/`_K` |
| `float16`/`bfloat16` | `_Float16` | **chưa đo** | — |
| `float128` | `__float128` | **chưa đo** (spec Itanium nói `g`) | MSVC không có kiểu này |
| `int128` | `__int128` | `n` (đo: `_Z4f128n`), **x86 Linux: lỗi** | Windows `_L` |

### 2.3. Con trỏ, tham chiếu, mảng — **thứ tự ký tự có nghĩa**

| C++ | Mã | Ghi chú |
|---|---|---|
| `int*` | `Pi` | |
| `int const*` | `PKi` | `K` **sau** `P` |
| `int**` | `PPi` | |
| `int&` | `Ri` | |
| `int const&` | `RKi` | `RK` ≠ `R` |
| `int&&` | `Oi` | tham chiếu rvalue |
| `void*` | `Pv` | |
| `int (&)[4]` | `RA4_i` | mảng = `A` + số phần tử + `_` + kiểu |
| `void (*)(int)` | `PFviE` | con trỏ hàm |
| `ns::U` | `N2ns1UE` | lồng nhau = `N…E` |
| `Big` | `3Big` | **tên**, không phải bố cục |

Khác Windows ở **tầng khái niệm**, không chỉ ở ký tự: trên Windows, `T&`/`T*` mangle thành
`AEA<T>`/`PEA<T>` — mã kiểu được *suy ra từ* độ rộng con trỏ. Trên Itanium, `R`/`P` là
toán tử **tiền tố** và kiểu nằm sau; thứ tự `PK`/`RK` có nghĩa. Một hàm "dịch mã kiểu
từng cái một" sẽ sai ở ngay đây — phải mangle **đệ quy**.

## 3. Bố cục (LP64): cái gì giống Windows, cái gì không

| Hạng mục | x86 Linux | x64 Linux | Windows tương ứng |
|---|---|---|---|
| con trỏ | 4 | 8 | 4 / 8 ✅ |
| `long` | 8 (`l`) | 8 (`l`) | 4 (`J`) ❌ |
| `size` / `size_t` | 4 (`m`) | 8 (`m`) | 4 (`I`) / 8 (`_K`) ❌ |
| `wchar_t` | 4 | 4 | 2 ❌ |
| `long double` | 16 (`e`) | 16 (`e`) | 8 (`O`) ❌ |
| struct > 16 B | `byval align 4` | `byval align 8` | `byval` / `ptr` ❌ |
| struct ≤ 16 B | `byval` (hầu hết) | thanh ghi (`i24`, `i40`, `<2 x float>`, `coerce`) | ❌ |
| trả struct | **luôn `sret`** | `i*` / `coerce` / `sret` | ❌ |
| `T*` | `Pi` | `Pi` | `PA<T>` / `PEA<T>` ❌ |
| symbol | **giống hệt x64** | | khác nhau (`PEA` ≠ `PA`) |
| `int128` | lỗi (đo) | 16 B, mã `n` | `_L`/`_M` |

Bảng này ngắn, và cũng **không được phép phình** — mỗi dòng mới là một chỗ phải có bảng
vàng riêng, không phải một `if`.

## 4. Vì sao vẫn phải bật `#pragma vyn cnumber`

Lý do của [../windows/TYPE-MAP.md](../windows/TYPE-MAP.md) §5.1 giữ nguyên, nhưng **đổi
chiều** trên một điểm:

- **Trên Windows**, `long` (4 B) → `int64` (8 B) là lỗi **linker không bắt** (cùng thanh
  ghi, khác độ rộng ⇒ đọc sai nửa thanh ghi).
- **Trên Linux**, `int64` phải chọn `l` hoặc `x`; chọn sai thì **linker bắt được** (mã khác
  nhau). Nhưng `uint8` → `unsigned char` vs `signed char` (`h` vs `a`) **vẫn** là lỗi im
  lặng ở tầng ngữ nghĩa: cùng độ rộng, cùng thanh ghi, khác dấu.

Nên cổng cú pháp vẫn đúng, và tài liệu này vẫn là thứ phải tra **trước khi** gõ kiểu C.

## 5. Tái lập

```powershell
# mangling thật (g++ 12.2 + clang++ 21.1.8 trong WSL Debian)
python theory\abi_linux.py

# bảng hình dạng truyền/trả, x64 + x86
python theory\abi_linux.py --vtable

# khẳng định trong verify.py: linux_mangle, linux_golden, linux_doc
python verify.py
```

Trên Linux thật (kể cả runner CI `ubuntu-latest`), ba lệnh trên chạy trực tiếp — `abi_linux.py`
tự chọn đường (`linux_std._is_linux_native`), không có nhánh riêng cho CI.

## 6. Chưa đo (đừng ai trích như sự thật)

1. **`float16`/`bfloat16`/`float128`** — chưa biên dịch thử trên Itanium.
2. **`int128` trên x86 Linux** — đo được là **lỗi** trên x64? Không: đo trên x64 cho `n`;
   x86 chưa đo (GCC từ chối `__int128` trên i686).
3. **struct trả về có cả float và int** (`{ float; int; }` = 8 B): đo được `i64`, nhưng tổ
   hợp 12/16 B trộn float/int chưa có trong bảng vàng → mở.
4. **`std::`**: xem [../ABI-SYMBOLS.md](../ABI-SYMBOLS.md) §4A.1 — `string` và `span` **phụ
   thuộc thư viện chuẩn** (libstdc++ vs libc++), `vector<T>` thì không.
