# H1 — `__stdcall` / `__fastcall` trên x86: đo xong

> **Nguồn:** [`UNWRITTEN.md`](UNWRITTEN.md) §1 dòng **H1** — "thứ duy nhất còn lại của con trỏ hàm".
>
> **Kết luận một dòng:** MSVC x86 có **ba** callconv, khác nhau ở **cả tên lẫn ngữ nghĩa**;
> Itanium có **một**, và `__stdcall` trên Itanium là **attribute bị bỏ qua**, không phải ABI.
>
> Đo bằng `theory/h1_stdcall_x86.py` (khẳng định `stdcall_x86`, **7/7**) và
> `theory/h1_stdcall_itanium.py` (khẳng định `stdcall_itanium`, **3/3**).

## 0. Số đo — `cl.exe 19.51` x86, asm thật

| Hàm | Mangled | `ret N` | Thanh ghi |
|---|---|---|---|
| `int __cdecl c_f(int×6)` | `?c_f@@YA`**`H`**`HHHHHH@Z` | **0** | — |
| `int __stdcall s_f(int×6)` | `?s_f@@YG`**`H`**`HHHHHH@Z` | **24** | — |
| `int __fastcall t_f(int×6)` | `?t_f@@YI`**`H`**`HHHHHH@Z` | **16** | `ecx`, `edx` |
| `int __cdecl c_h()` | `?c_h@@YAHXZ` | 0 | — |
| `int __stdcall s_h()` | `?s_h@@YGHXZ` | 0 | — |
| `int __fastcall t_h()` | `?t_h@@YIHXZ` | 0 | — |
| `int __cdecl c_i(int,int)` | `?c_i@@YAHHH@Z` | 0 | — |
| `int __stdcall s_i(int,int)` | `?s_i@@YGHHH@Z` | **8** | — |
| `int __fastcall t_i(int,int)` | `?t_i@@YIHHH@Z` | **0** | `ecx`, `edx` |

## 1. Mangling — **một ký tự** sau `Y`

| Callconv | Ký tự | Ví dụ |
|---|---|---|
| `__cdecl` (mặc định x86) | **`A`** | `?f@@YA`… |
| `__stdcall` | **`G`** | `?f@@YG`… |
| `__fastcall` | **`I`** | `?f@@YI`… |

⇒ Một sơ đồ mangle coi `Y` + ký tự là **hằng số `A`** sẽ làm **mọi** hàm `__stdcall`/`__fastcall`
không link được với C++. Đây là chỗ **A1** nhắc tới (`Y_JH` thiếu `A`) — cùng một đoạn `Y<cc>`,
nên **H1 vá cùng lúc với A1**, không phải việc riêng.

**Không có `@N` hậu tố.** `__stdcall` trong C++ mangling là `?s_f@@YGHHHHHHH@Z` — **không** có
`@24` như mangling **C** (`_s_f@24`). Hai mangling là hai thứ khác nhau, đừng trộn.

## 2. Ai dọn stack — đây là chỗ **A2** phải theo

| Callconv | `ret N` | Ai dọn | N bằng gì |
|---|---|---|---|
| `__cdecl` | `ret 0` | **caller** | — (caller `add esp, N`) |
| `__stdcall` | `ret N` | **callee** | **tổng** số byte tham số trên stack |
| `__fastcall` | `ret N` | **callee** | **chỉ phần còn trên stack** (2 tham số đầu ở `ecx`/`edx`) |

Hai dòng cuối **cùng cơ chế, khác số**. Và đây là điều dễ sai nhất trong cả bảng:

> `t_i(int a, int b)` → **`ret 0`**, trong khi `s_i(int a, int b)` → **`ret 8`**.
> Cùng 2 tham số `int`. `__fastcall` đưa **cả hai** vào `ecx`/`edx` ⇒ không còn byte nào trên
> stack ⇒ `ret 0`. Nếu ai viết `ret N` với `N = tổng byte tham số` thì **`__fastcall` sai ngay ở
> hàm 2 tham số**, và sai theo kiểu **hỏng stack** — không có lỗi biên dịch.

## 3. Itanium — **không có** callconv thứ hai

| Máy | Kết quả đo |
|---|---|
| `i686-pc-linux-gnu` | symbol `_Z3c_fii`, `_Z3s_fii`, `_Z3t_fii` — **không chen callconv** |
| `x86_64-pc-linux-gnu` | `warning: 'stdcall' calling convention is not supported` — **attribute bị bỏ qua** |

Dạng mangled name Itanium luôn là `_Z<độ dài><tên><mã kiểu>` — **không có chỗ** cho callconv. Nên:

- Trên Linux, `__stdcall` là **trang trí**, không phải ngữ nghĩa.
- Một bảng mangle **dùng chung** hai ABI sẽ **sai Itanium hoặc sai MSVC**. Đây là lý do thứ tư cho
  quyết định D1/D2 (hai ABI song song), cụ thể hoá ở tầng **kiểu hàm**.

> **Lưu ý riêng `i686-linux`:** clang **vẫn nhận** attribute ở tầng IR (`x86_stdcallcc` xuất hiện
> trong IR) nhưng **không mã hoá nó vào symbol**. Tên và nghĩa **không đi cùng nhau** — nên đừng
> đọc IR của Itanium rồi kết luận "Itanium có `__stdcall`".

## 4. Hệ quả cho ABI

| # | Quy tắc ABI | Thuộc về |
|---|---|---|
| **H1-a** | Đoạn `Y<cc>` trong mangle phải theo **callconv của hàm**, không hằng `A` | **A1** (mã hoá tên) |
| **H1-b** | Cú pháp Vyn để khai một hàm là `stdcall`/`fastcall`; mặc định `__cdecl` trên x86, **không có callconv** trên x64 | thiết kế ngôn ngữ |
| **H1-c** | `ret N` cho `__fastcall` = **chỉ phần stack**; `__stdcall` = **toàn bộ tham số** | **A2**  |
| **H1-d** | Trên Itanium: **từ chối** `stdcall`/`fastcall` (không im lặng bỏ qua như clang) | nguyên tắc "từ chối rõ" |

H1-a/H1-c là **30 dòng trong emitter**, chung chỗ với A1/A2.

## 5. Phản chứng — nếu bảng sai thì đo ra sao

| Kết luận | Nếu **sai** thì đo ra |
|---|---|
| `__stdcall` = `G` | `dumpbin` sẽ ra `?s_f@@YAH…` như `__cdecl`; đo được `?s_f@@YGH…` |
| `__stdcall` callee-pop | `s_f` sẽ là `ret 0` + caller `add esp,24`; đo được `ret 24` **trong** `s_f` |
| `__fastcall` dùng `ecx`/`edx` | asm sẽ nạp tham số từ `esp`; đo được comment `_a$ = ecx`, `_b$ = edx` |
| `ret N` của `__fastcall` = phần stack | `t_i` sẽ là `ret 8`; đo được **`ret 0`** |
| Itanium không có callconv | symbol sẽ có đoạn callconv; đo được `_Z3s_fii` — không có |

## 6. Năm lỗi bộ đọc của tôi (cả năm đều "thế giới đúng, bộ đọc sai")

1. **Chờ `@N` hậu tố trong `__stdcall`** — nó chỉ có ở mangling **C**, không có ở C++.
2. **`PROC(.*?)ENDP` bắt chéo block** ⇒ `s_f` báo `ret 0` (thật: `ret 24`). Nay tách theo **dòng**
   mở/đóng.
3. **`\?(\w+)@@(\w+?) PROC` không khớp** — `(\w)` dừng trước `@@`. Thử 3 lần mới ra `(\S+?)\s+PROC`.
4. **Tiêu chí sai**: tôi so `len(set(symbol)) == 1` để kết luận "Itanium chỉ có một callconv", nhưng
   ba hàm có **ba tên khác nhau** nên bao giờ cũng ra 3 symbol. Câu hỏi đúng là *"callconv có được
   mã hoá trong **tên** không"*.

5. **Hardcode đường dẫn `clang++` của Windows** ⇒ `h1_stdcall_itanium.py` chết `FileNotFoundError`
   trên WSL và `verify.py` báo **"SAI trên Linux"** thay vì "không chạy được". **Đây là lần thứ hai
   cùng một lỗi** (lần đầu ở `theory/type_class.py`). Nay `find_clang()` tra `PATH` trước.

Lần này **năm** lỗi trong một phép đo — nhiều hơn mọi phép đo trước. Đó là lý do §0 phải là **asm
thật** chứ không phải bảng chép từ tài liệu: mỗi số ở đây đã từng sai ít nhất một lần.

> **Bài học rộng hơn cho các script sau:** lỗi 5 không phải lỗi toán học, nó là lỗi **môi trường** —
> và nó **giả dạng thành lỗi tài liệu** (`SAI`, không phải `KHONG DO DUOC`). Cách tránh: mọi script
> dùng toolchain ngoài phải có `find_*()` tra `PATH` trước và `SystemExit` rõ ràng khi thiếu, để
> `verify.py` phân loại đúng.

## 7. Tái lập

```powershell
python theory/h1_stdcall_x86.py        # `stdcall_x86`     (7/7, can MSVC x86 toolset)
python theory/h1_stdcall_itanium.py    # `stdcall_itanium` (3/3, chi can clang)
```

Script đầu cần `vcvars32.bat`; script hai chỉ cần `clang`. Trên Linux chỉ chạy được script hai —
đủ để đo phía Itanium, không đủ để đo phía MSVC (đúng như `verify.py` phân loại).
