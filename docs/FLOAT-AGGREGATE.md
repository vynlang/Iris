# P4 — struct chứa `float`/`double`: đo xong, và một giả định phổ biến là **sai**

> **Nguồn:** [`UNWRITTEN.md`](UNWRITTEN.md) §2 dòng **P4** — *"struct chứa `float` đi qua `xmm`"*.
>
> **Kết luận một dòng:** câu *"số thực đi qua `xmm`/thanh ghi SSE"* **sai cho cả hai ABI** ở tầng
> IR. MSVC x64 **nén** struct có số thực vào thanh ghi **nguyên** (`i32`/`i64`) hoặc `sret`; Itanium
> x64 **tách `coerce`** (có thể là `double` thật). Trước C++20, MSVC truyền **không đúng SysV
> x64** — nếu Vyn viết một quy tắc "số thực đi xmm", nó sai **cả hai** nền.
>
> Đo bằng `theory/p4_float_aggregate.py` (khẳng định `float_aggregate`, **6/6**).

## 0. Vì sao dòng này quan trọng

`EXPECTED-ABI.md` và `stdlib/EXPECTED-ABI.md` được đo bằng **kiểu nguyên** (`int`, `long long`). Bảng
vàng 17 hình dạng của `HANDOFF-G2-G4.md` cũng vậy. Nên suốt dự án, **chưa có chỗ nào** nói struct
chứa `float` đi đâu — mà đó lại là chỗ hay vỡ nhất khi đi qua biên.

## 1. Số đo — 9 hình dạng × 4 nền

Nguồn: mỗi hình dạng **một file, một hàm** (xem §4 — đó là cách duy nhất để không gán nhầm).

| Hình dạng | MSVC x64 | MSVC x86 | Itanium x64 | Itanium x86 |
|---|---|---|---|---|
| `{float}` | `i32` coerce | `float` | **`float`** | `sret` |
| `{double}` | `i64` coerce | `double` | **`double`** | `sret` |
| `{float,float}` | `i64` coerce | `float, float` | **`<2 x float>`** | `sret` |
| `{double,double}` | **`sret`** | **`sret`** | `double, double` | `sret` |
| `{float,int}` | `i64` coerce | `float, i32` | `i64` coerce | `sret` |
| `{int,float}` | `i64` coerce | `i32, float` | `i64` coerce | `sret` |
| `{float,int,int}` | **`sret`** | **`sret`** | `i64, i32` (2 coerce) | `sret` |
| `{double,int}` | **`sret`** | **`sret`** | `double, i32` (2 coerce) | `sret` |
| `{int,int,int,float}` | **`sret`** | **`sret`** | `i64, i64` (2 coerce) | `sret` |

Chiều trả về: MSVC x64 trả `i32`/`i64` cho ba hình 8 B, `void`+`sret` cho phần còn lại; Itanium x64
trả **struct thật** `{ i64, i32 }`, `{ double, i32 }`, `<2 x float>`.

## 2. Ba điều **không suy được**

### 2.1 "Số thực đi `xmm`" — sai cho MSVC x64

`{float}` → `i32 %v.coerce`. **Không có `float`, không có `xmm`.** MSVC x64 (trước C++20, và clang
mô phỏng đúng hành vi đó) đóng gói struct theo **độ rộng**, không theo **lớp thanh ghi**: 4 B và
8 B thành một thanh ghi nguyên.

⇒ Nếu Vyn phân loại tham số theo "kiểu trường → lớp thanh ghi", thì với MSVC x64
(mô phỏng SysV x64) nó tạo ra `float`/`xmm` trong khi C++ nhận `i32` — **lệch, và sai im lặng**.

### 2.2 Itanium x64 thì **có** `double`, nhưng không phải `xmm`

`{double,int}` → `double %v.coerce0, i32 %v.coerce1`. Đây là **tách `coerce`**: struct bị cắt thành
**hai tham số độc lập**, phần thực đi trong thanh ghi **SSE**, phần nguyên trong **thanh ghi
nguyên**. Không phải "struct đi trong `xmm`", mà là **struct biến mất, thành hai giá trị rời**.

⇒ Hai nền khác nhau **về cơ chế**, không chỉ về tên thanh ghi: MSVC nén/`sret`, Itanium
tách/thành-phần-tử. Một mô hình chung sẽ sai một bên.

### 2.3 x86 thì đơn giản hơn — nhưng theo hai hướng ngược nhau

| | MSVC x86 | Itanium x86 |
|---|---|---|
| `{float,int}` | `float, i32` (**tách thành 2 tham số**) | **`sret`** |
| `{double,double}` | **`sret`** | **`sret`** |

MSVC x86 tách trường theo trường; Itanium x86 **luôn `sret` cho mọi struct** (`ABI-MAP.md` §2.5 đã
ghi điều này cho kiểu nguyên — nay xác nhận nó **cũng đúng cho float**).

## 3. Hệ quả cho ABI

| # | Quy tắc ABI | Thuộc về |
|---|---|---|
| **P4-a** | Phân loại tham số **không** dựa trên "trường có phải số thực không" — chỉ **độ rộng** và **lớp thanh ghi** | ABI (`byval`/`sret`) |
| **P4-b** | MSVC x64: đóng gói theo **độ rộng** (≤4 B → `i32`, ≤8 B → `i64`), còn lại `sret` | ABI (MSVC x64) |
| **P4-c** | Itanium x64: tách `coerce` — mỗi **phần tử** một tham số, không phải mỗi trường | ABI (Itanium x64) |
| **P4-d** | Itanium x86: **luôn `sret`** cho mọi struct trả về | ABI (Itanium x86) |
| **P4-e** | Bộ đối chiếu phải có **5 hình dạng có số thực** — nay chỉ có kiểu nguyên, nên phép đo cũ **không** phủ chỗ này | Iris |

## 4. Cách đo — vì sao "1 hình dạng / 1 file"

Đây là phép đo đòi hỏi nhiều lần sửa **kỹ thuật** nhất trong dự án. Ghi lại:

| Lần | Kỹ thuật | Vì sao sai |
|---|---|---|
| 1 | 9 hình dạng trong một file, regex `t_(\w+)\(` | Tên mangled là `?t_F1@@…` — **không có `(` ngay sau tên** ⇒ 0/9 |
| 2 | regex `t_(\w+)@@` | Chỉ đúng MSVC; Itanium `_Z4t_F13SF1` ⇒ chỉ 5/9 |
| 3 | regex `t_(\w+?)(?:@\|\d)` | **Bắt tham lam**: `t_F1` là tiền tố của `t_F13` ⇒ 7/9, `F1`/`D1`/`F2`/`D2` mất |
| 4 | lọc `\bt\b\|t@\|t_` | Itanium dùng tên **1 ký tự** `_Z1t3SF1` ⇒ 9/9 Itanium "không đọc được" |
| **5** | **1 hình dạng / 1 file, lấy `define` đầu tiên** | ✅ **9/9 × 4 nền, không thể gán nhầm** |

Đây là lần thứ **bảy** trong dự án một kết luận sai vì **bộ đọc tôi viết**, không vì thế giới.
Chuyển từ *sửa regex* sang *đổi cấu trúc đầu vào* (một file, một hàm) giải quyết dứt điểm — và
đó là bài học lặp lại từ H2, H3, H4: **khi bộ đọc sai cấu trúc, đổi cái được đo, đừng sửa bộ đọc.**

## 5. Phản chứng

| Kết luận | Nếu **sai** thì đo ra |
|---|---|
| MSVC x64 không dùng `float`/`xmm` | `{float}` sẽ là `float %v` hoặc `xmm`; đo được **`i32 %v.coerce`** |
| Itanium x64 tách `coerce` | `{double,int}` sẽ là một tham số `byval`; đo được **`double coerce0, i32 coerce1`** |
| Itanium x86 luôn `sret` | `{float}` sẽ là `float %v`; đo được **`ptr … sret`** |
| MSVC x86 tách trường theo trường | `{float,int}` sẽ `sret`; đo được **`float %v.0, i32 %v.1`** |
| Hai ABI khác nhau | 9/9 giống nhau; đo được **7/9 khác** |

## 6. Tái lập

```powershell
python theory/p4_float_aggregate.py     # `float_aggregate` (6/6, chi can clang)
```

Chỉ cần `clang++` (tra `PATH` trước) ⇒ chạy được **cả Windows và Linux**, cả bốn nền bằng một trình
biên dịch.
