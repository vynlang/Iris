# H4 — SBO của `std::function`: đo xong cả **ba** thư viện, **hai** kiến trúc

> **Nguồn:** [`UNWRITTEN.md`](UNWRITTEN.md) §1 dòng **H4**.
>
> **Kết luận một dòng:** chữ ký **không** làm `std::function` to hơn. SBO **thật**, đo bằng đếm
> cấp phát: MSVC **48/32 B** (x64/x86), libstdc++ **16 B**, libc++ **24 B**. Quy tắc:
> `SBO = sizeof − (số con trỏ overhead) × sizeof(void*)` — con số trong tài liệu cũ **đúng**,
> nhưng chúng là **SBO**, không phải `sizeof − 16` áp cho mọi nền.
>
> **Đo đủ ba thư viện, hai kiến trúc.** `theory/h4a_stdfn_sbo_msvc.py` (khẳng định
> `stdfn_sbo_msvc`, **2/2**, cần MSVC) và `theory/h4_stdfn_sbo.py` (khẳng định
> `stdfn_sbo`, **5/5**, cần Linux).

## 1. Chữ ký không làm `std::function` to hơn — đo 6 chữ ký

| Chữ ký | MSVC x64 | MSVC x86 | libstdc++ | libc++ |
|---|---|---|---|---|
| `void()` / `void(int)` / `int()` / `int(int)` | 64 | 40 | 32 | 48 |
| `void(int,int,int,int)` | 64 | 40 | 32 | 48 |
| `long long(long long,long long)` | 64 | 40 | 32 | 48 |
| `double(double,double)` | 64 | 40 | 32 | 48 |

`sizeof` là **hằng số** với mọi chữ ký ở **cả ba** thư viện, **hai** kiến trúc. Điều này **đúng nhưng yếu** — nó không
nói SBO là bao nhiêu, và *không* loại trừ khả năng mọi closure đều ra heap.

## 2. SBO **thật** — đo bằng đếm cấp phát, không suy từ `sizeof`

Thay `operator new` toàn cục, nhét closure `N` byte, đếm số lần cấp phát:

```
libstdc++:  closure 1..16 B -> 0 lần     closure 20 B -> 1 lần     => SBO = 16 B
libc++   :  closure 1..24 B -> 0 lần     closure 25 B -> 1 lần     => SBO = 24 B
```

| | `sizeof` | **SBO thật** | overhead |
|---|---|---|---|
| libstdc++ | 32 B | **16 B** | 16 B |
| libc++ | 48 B | **24 B** | 24 B |

Hai điều **quan trọng**:

1. **Suy từ `sizeof` đã sai ở cả hai.** Tôi từng nghĩ SBO = `sizeof − 8` (một con trỏ invoker)
   ⇒ 24 / 40 B. Số thật: **16 / 24 B**. Overhead thực là **16 / 24 B** (invoker **và** manager).
2. **libc++ `sizeof` = 48 B, không phải 40 B** như một số tài liệu. Nên bất kỳ câu "SBO của
   `std::function` là 48/32/16" **chỉ đúng cho một thư viện cụ thể**, không phổ quát.

## 3. Phía **MSVC** — đã đóng: SBO = 48 / 32 B

Tôi từng dừng ở đây và ghi "chưa kết luận" sau **bốn** kỹ thuật mâu thuẫn nhau. Lời giải là
kỹ thuật duy nhất còn lại, và nó chạy:

**Thay `operator new` toàn cục trong cùng TU** — MSVC cho phép, **không** cần `/NODEFAULTLIB`,
không cần build debug, không cần hook CRT:

```cpp
static int g_allocs = 0; static bool g_count = false;
void *operator new(std::size_t n) {
  if (g_count) ++g_allocs;
  void *p = std::malloc(n); if (!p) throw std::bad_alloc(); return p;
}
```

| Nền | `sizeof` | **SBO thật** | overhead | Quy tắc |
|---|---|---|---|---|
| MSVC x64 | 64 B | **48 B** | 16 B | `2 × 8 B` (invoker + manager) |
| MSVC x86 | 40 B | **32 B** | 8 B | `2 × 4 B` |
| libstdc++ x64 | 32 B | **16 B** | 16 B | `2 × 8 B` |
| libc++ x64 | 48 B | **24 B** | 24 B | `3 × 8 B` |

Ngưỡng đo **từng byte** (không phải nội suy), và **đơn điệu** (`0 … 0, 1 … 1`, không có
`0→1→0`):

```
x64: 48 B -> 0 lần   |  49 B -> 1 lần
x86: 32 B -> 0 lần   |  33 B -> 1 lần
```

**Quy tắc thật:** `SBO = sizeof − 2 × sizeof(void*)` cho MSVC và libstdc++; libc++ dùng **3** con
trỏ overhead. Con số **48/32 B** trong tài liệu cũ **đúng** — nhưng chúng là `SBO`, không phải
`sizeof − 16` áp cho mọi nền.

> **Lỗi suy luận của chính tôi, ngay trong script này:** tôi viết tiêu chí `sbo == sizeof - 16` và
> nó **đỏ ở x86** (`32 ≠ 24`). Nếu tôi chỉ chạy x64, tôi đã ghi "quy tắc = `sizeof − 16`" — sai.
> Overhead là **2 con trỏ**, không phải 16 byte.

### 3.1 Bốn kỹ thuật đã thất bại — và vì sao

| Kỹ thuật | Kết quả | Vì sao sai |
|---|---|---|
| Đọc 8 B đầu, giả định `{data, invoker, manager}` | "mọi closure ở heap" | 8 B đầu là **invoker**, không phải data |
| Neo: từ cuối object = địa chỉ object? | x64 ≈ 48; **x86 = 0** | x86 báo 0 mâu thuẫn với closure 32 B chạy đúng |
| Closure tự báo `this` | mọi kích thước "heap" | Đối chứng dương (`Big`, 48 B) cũng "heap" ⇒ phép đo hỏng |
| Đọc byte thô `[0]..[56]` | nhiễu, không nhất quán | Thiếu ngữ cảnh để nói cái gì ở đâu |

Bài học: **đọc byte rồi sửa bộ đọc** thất bại **bốn** lần liên tiếp. **Đếm sự kiện thật** (cấp
phát) cho kết luận nhất quán **ngay lần đầu** — ở cả hai ABI.

## 4. Hệ quả cho ABI

| # | Quy tắc ABI | Thuộc về |
|---|---|---|
| ~~**H4-a**~~ | ~~Đo MSVC SBO~~ → **XONG**: thay `operator new` toàn cục (§3) | Iris — đã ghi |
| **H4-b** | Sửa `stdlib/FUNCTION-ABI.md`: SBO theo **thư viện** (MSVC 48/32, libstdc++ 16, libc++ 24) | Iris ✅ (trang này) |
| ~~**H4-c**~~ | ~~Đo `std::function` có cấp phát~~ → **XONG**: xem [STDFN-COST.md](STDFN-COST.md) | Iris — đã ghi |

## 4A. Phản chứng

| Kết luận | Nếu **sai** thì đo ra |
|---|---|
| Chữ ký không đổi `sizeof` | một chữ ký sẽ ra 40 hoặc 56 ở libstdc++; đo được **32 cả 6** |
| libstdc++ SBO = 16 B | closure 20 B sẽ **không** cấp phát; đo được **1 lần** |
| libc++ SBO = 24 B | closure 25 B sẽ không cấp phát; đo được **1 lần** ngay tại 25 |
| SBO ≠ `sizeof − 8` | SBO 24 B cho libstdc++; đo được **16** |

> **Năm lỗi phép đo của tôi (giữ lại, vì chúng định hình trang này):**
>
> 1. **Giả định layout** `{data, invoker, manager}` như libstdc++ rồi đọc 8 B đầu ⇒ đọc nhầm
>    invoker, kết luận "mọi closure ở heap".
> 2. **Suy SBO = `sizeof − 8`** ⇒ sai ở cả hai thư viện (16/24, không phải 24/40).
> 3. **Gộp `std::printf` với `\n` trong raw-string Python** ⇒ C++ nhận `\\n` hai ký tự ⇒
>    `error C2001: newline in string literal`.
> 4. **`cmd /c t.exe`** không tìm trong CWD ⇒ `'t.exe' is not recognized`. Dùng đường dẫn tuyệt đối.
> 5. **Sửa regex/chuỗi ba lần thay vì đổi kỹ thuật** ⇒ tốn hơn nhiều so với viết lại từ đầu.
>
> Bài học đã hình thành từ H3 nay được xác nhận **rất tốn**: ba lần liên tiếp tôi thử *đọc byte*
> rồi *sửa bộ đọc*. Kỹ thuật duy nhất cho kết luận nhất quán ngay lần đầu là **đếm sự kiện thật**
> (cấp phát), mà nó chỉ chạy được trên libstdc++/libc++, không trên MSVC. Phía MSVC **cần kỹ
> thuật khác (hook CRT)**, không phải sửa bộ đọc thêm lần nữa.

## 5. Tái lập

```powershell
# Windows + MSVC
python theory/h4a_stdfn_sbo_msvc.py   # `stdfn_sbo_msvc` (2/2)

# Linux (WSL) + libc++
python3 theory/h4_stdfn_sbo.py        # `stdfn_sbo`      (5/5)
```

`stdfn_sbo` xếp vào `LINUX_ONLY_CLAIMS` (cần libc++); trên Windows nó báo `khong kiem duoc o
day`. `stdfn_sbo_msvc` ngược lại — cần MSVC, Linux báo `khong kiem duoc`.
