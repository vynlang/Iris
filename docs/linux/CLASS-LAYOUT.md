# Class, kế thừa và con trỏ thành viên trên Linux (LP64 / Itanium C++ ABI)

> **Kho:** tài liệu sống ở `vyn-iris`. Mọi `selfhost/…`, `spec/…` trỏ vào kho vynlang/vyn
> tại `dec8e07` (`vyn 0.6.0`).
>
> **Bản đối xứng của [../windows/CLASS-LAYOUT.md](../windows/CLASS-LAYOUT.md).** Bên Windows
> là MSVC mangling + adjustor riêng; đây là Itanium mangling. Cả hai cùng tồn tại **song
> song** (D2, ABI-MAP §4).
>
> **Đây là tài liệu về TÍNH NĂNG NGÔN NGỮ, không phải về STL.** Class, kế thừa, kế thừa ảo,
> method ảo và con trỏ thành viên là cú pháp lõi — chúng giống nhau ở mọi chương trình C++,
> không phụ thuộc `<vector>` hay `<functional>`. Nên nó được viết **theo từng nền tảng**,
> cùng loại với [TYPE-MAP.md](TYPE-MAP.md).
>
> **Nguồn số liệu:** `sizeof` đo bằng `clang++ -target {x86_64,i686}-unknown-linux-gnu` đọc
> từ IR (nguồn đo không include header nào nên **không cần sysroot 32-bit**); quy ước truyền
> cùng nguồn; cross-link thật `g++`↔`clang++` hai chiều. `g++ 12.2.0`, `clang++ 21.1.8`.

## 0. Ba khác biệt so với Windows phải nhớ

1. **PMF luôn rộng như nhau, không phụ thuộc lớp.** 16 B ở x64, 8 B ở x86 — cho **cả năm**
   hình dạng (thường / `virtual` / đa kế thừa / đa kế thừa + `virtual` / kế thừa ảo). Trên
   MSVC cùng bộ hình dạng cho 4/8/12/16 B.
2. **PMF là một cặp `{ptr, ptrdiff_t}`**, không phải "this + offset + adjustor" như MSVC. Nó
   *không* mã hoá adjustor, nên Vyn **không** cần normalize gì: bit pattern lấy được từ C++
   dùng lại được y nguyên.
3. **Con trỏ dữ liệu thành viên là 8 B ở x64** (4 B trên MSVC) vì nó mang cả offset lẫn
   `vtable` offset (khác nhau ở lớp có kế thừa ảo), chứ không chỉ một `int`.

## 1. Bố cục — `sizeof` theo target, đọc từ IR

| Kiểu | khoá đo | x64 | x86 |
|---|---|---|---|
| `void *` | `dataps` | 8 | 4 |
| `void (*)()` | `fnptr` | 8 | 4 |
| `int (*)(int,int,int)` | `fnptr3` | 8 | 4 |
| `int (Plain::*)(int)` — lớp thường | `pmf_plain` | 16 | 8 |
| `int (Virt::*)(int)` — lớp có `virtual` | `pmf_virt` | 16 | 8 |
| `int (Multi::*)(int)` — **đa kế thừa** | `pmf_multi` | 16 | 8 |
| `int (MultiVirt::*)(int)` — **đa kế thừa + `virtual`** | `pmf_mv` | 16 | 8 |
| `int (VD::*)(int)` — **kế thừa ảo** | `pmf_vbase` | 16 | 8 |
| `int Plain::*` — con trỏ **dữ liệu** | `memptr` | **8** | 4 |

Đọc theo chiều dọc: **Itanium không có kích thước theo lớp**. Điều đó có hai mặt:

- **Không có phản chứng ">2 từ"** như MSVC x86 (12 B): "PMF = 2 từ" là câu **đúng** ở x64
  trên nền này, không cần điều kiện.
- **Nhưng luôn đắt gấp đôi MSVC ở trường hợp phổ biến**: lớp thường, không `virtual` — 16 B
  so với 8 B. Trả giá cố định để có quy tắc đơn giản.

> **Phản chứng cho câu "ABI lớn thì phức tạp hơn":** trên nền này, *thêm* tính năng (đa kế
> thừa, `virtual`, kế thừa ảo) **không** làm PMF rộng thêm một byte nào — 16/16/16/16/16. Mọi
> độ phức tạp nằm trong **thunk** do compiler sinh, không nằm trong **giá trị**. Đó chính là
> lý do Vyn chỉ cần "lưu đúng bit pattern".

Ghi chú: `alignof(pmf)` = 8 (x64) / 4 (x86).

## 2. Quy ước truyền — đọc từ IR của clang

| Hình dạng | x64 | x86 |
|---|---|---|
| tham số `void (*)()` | `ptr` | `ptr` |
| tham số PMF (16/8 B) | **`i64, i64`** — hai thanh ghi | hai `i32` |
| trả về PMF | **`{ i64, i64 }`** — hai thanh ghi, **không `sret`** | hai `i32` |
| tham số `struct U8ll` (8 B, một `long long`) | `i64` | `i64` |
| tham số `struct U8ii` (8 B, hai `int`) | `i64` | **`i32`, `i32`** |
| trả về struct 8 B | `i64` (RAX) | **`sret`** |

Bốn chỗ dễ đọc sai:

- **PMF trên Itanium không đi qua bộ nhớ ở x64** — nó là hai `i64` trong thanh ghi, dù 16 B
  bằng đúng `optional<int>` (cũng 16 B, cũng `sret`?). Câu "16 B thì `sret`" **sai** cho PMF.
- **Itanium x86 trả `sret` cho mọi struct**, kể cả 1 B và 8 B — xem
  [ABI-MAP.md](../ABI-MAP.md) §2.5. Nên "trả 8 B trong `RAX`" chỉ đúng ở **x64**.
- **`U8ii` ≠ `U8ll`** ở x86 dù cùng 8 B: hai `int` ↔ một `long long`.
- **PMF 16 B ở x64 nhưng trả về trong 2 thanh ghi**, dù ABI nói "trả 2 thanh ghi" chỉ cho
  struct ≤ 16 B — PMF không phải struct, và số phân loại của nó không suy từ `sizeof`.

Nguyên văn IR đo được (`clang -target x86_64-unknown-linux-gnu -O0`):

```llvm
define i32 @_Z14take_pmf_plainP5PlainMS_FiiE(ptr noundef %0, i64 %1, i64 %2)  ; PMF: HAI thanh ghi
define { i64, i64 } @_Z8make_pmfv()                                          ; tra ve: HAI thanh ghi
```

## 3. Cross-link thật — phép đo quyết định

Cùng nội dung với bản Windows: bốn "hình dạng" thật ra là **loại kiểu** (PMF thường `41`,
PMF đa kế thừa `42`, con trỏ hàm `41`, con trỏ dữ liệu `77`), ba tổ hợp link của `g++` và
`clang++`.

| Cặp | Kết quả |
|---|---|
| `g++` ↔ `clang++`, hai chiều | ✅ 4/4 hình dạng, 3/3 tổ hợp, giá trị đúng |

Nền này có **một** lợi thế so với Windows: hai trình biên dịch đều phát **Itanium**, nên
đây là phép kiểm ABI đúng nghĩa (bên Windows, `clang -target …-windows-msvc` vẫn là *một*
cách hiểu MSVC ABI do một dự án duy nhất viết). Nếu `g++` và `clang++` lệch nhau về PMF thì
**cả hai** đều sai so với Itanium chuẩn — và phép đo này sẽ bắt được.

## 4. Chi phí gọi qua biên

`python theory/pmf_cost.py`. Cùng năm đường gọi như bản Windows; số là **chu kỳ mỗi lần
gọi**, lấy lần chạy có MAD thấp nhất trong ba lần:

| Mã | Đường | x64 |
|---|---|---|
| A0 | gọi trực tiếp, method inline được (mốc) | 2.63 |
| A1 | qua wrapper nhận `{obj, pmf}` | 5.90 |
| A2 | **gọi thẳng PMF** | 4.85 |
| A3 | PMF của lớp **đa kế thừa** (adjustor thunk) | 4.92 |
| A4 | **thunk `extern "C"` riêng cho method** | 2.63 |

**A4 − A2 = −2.22**; A4 − A1 = −3.27; A2 − A0 = **+2.22**.

> **Ghi chú về độ bất định của nền này:** WSL trên máy Iris đổi xung nhịp giữa các lần chạy
> — `A0` đo được 2.27 / 2.63 / 3.13 / 6.97 / 13.90 ns ở năm lần khác nhau cho **cùng một
> chương trình**. Số trong bảng là lần chạy có MAD thấp nhất, nhưng **chỉ hiệu số trong
> cùng một lần chạy mới dùng được**; đừng so số tuyệt đối giữa hai bảng. Đó là lý do
> `pmf_cost` đo cả năm đường rồi so trong một tiến trình, chứ không đo năm chương trình.
> Hiệu số `A4 − A2` thì ổn định về **dấu** qua mọi lần chạy (−2.47, −2.95, −2.22), còn
> `A1 − A2` thì **không**: tám lần chạy liên tiếp cho −3.20 / −0.13 / +0.30 / +0.63 / +0.81 /
> +0.83 / +2.35 / +2.71 / +3.07 / +5.73 chu kỳ. Đó chính là lý do khẳng định `K4` **không**
> được chấm bằng chu kỳ: nó đòi đếm **cấu trúc** — `step_fn` của A1 có đúng 1 `call` tới
> wrapper **và** thân `call_pmf_wrap` có ≥1 `call` tới method, tức hai tầng thật; A2 chỉ một
> tầng. Hiệu số chu kỳ chỉ **in ra để tham khảo**. Một khẳng định có biên nhỏ hơn nhiễu của
> chính nó là khẳng định sai, không phải khẳng định chặt.

## 5. Cái gì suy ra được cho Vyn

Giống bản Windows, chỉ khác một điểm quyết định: **nền này không có phản chứng ">2 từ"**. Nếu
Vyn chọn `fn` = 2 từ thì trên Itanium nó đúng **mọi** hình dạng PMF; chỉ MSVC x86 + kế thừa
ảo mới buộc lên 3 từ. Vậy:

- **`fn` = 2 từ** đủ nếu Vyn chấp nhận viết *một* điều kiện ở biên cho x86/MSVC.
- **`fn` = 3 từ** nếu Vyn không muốn câu "tuỳ nền tảng" nào trong đặc tả `fn`.

Bắt buộc như bản Windows: không phân loại theo `sizeof`; PMF trả về không `sret`; Vyn chỉ lưu
bit pattern, không normalize.

## 6. Tái lập

```bash
python3 theory/callable_layout.py   # §1, §2, §3 (khẳng định `callable`)
python3 theory/pmf_cost.py          # §4 (khẳng định `pmf_cost`)
```

Trên Linux hai script chạy tại chỗ; trên Windows chúng chạy qua WSL. Phần MSVC của
`callable_layout.py` **không** thuộc tài liệu này — nó thuộc
[../windows/CLASS-LAYOUT.md](../windows/CLASS-LAYOUT.md).
