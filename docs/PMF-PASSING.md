# H2 — quy ước **truyền** PMF trên Itanium: đo xong

> **Nguồn:** [`UNWRITTEN.md`](UNWRITTEN.md) §1 dòng **H2** — "bố cục 8 B đã đo, cách truyền chưa".
>
> **Kết luận một dòng:** cùng một PMF (cùng B8 ở x86, 16 B ở x64), Itanium dùng **ba cơ chế
> truyền khác nhau** — `byval` trên **x86**, hai thanh ghi `i64` trên **x64**, và **`sret`** cho
> chiều trả về. Không thể suy cái này từ cái kia.
>
> Đo bằng `theory/h2_pmf_passing.py` (khẳng định `pmf_passing`, **7/7**).

## 0. Số đo — `i686-pc-linux-gnu` và `x86_64-pc-linux-gnu`

| Hàm | `itanium-x86` | `itanium-x64` |
|---|---|---|
| `take(const PMF&)` — lớp thường | `ptr noundef byval({ i32, i32 }) align 4` | `i64 %p.coerce0, i64 %p.coerce1` |
| cùng vậy — lớp `virtual` | `byval({ i32, i32 })` | `i64 coerce0, coerce1` |
| cùng vậy — **đa kế thừa** | `byval({ i32, i32 })` | `i64 coerce0, coerce1` |
| `take(void*)` — **cùng 8 B** | **`ptr noundef %p`** | `ptr noundef %p` |
| `take(long long)` — **cùng 8 B** | **`i64 noundef %v`** | `i64 noundef %v` |
| `ret()` → PMF | **`sret({ i32, i32 })`** | **`{ i64, i64 }` (hai thanh ghi)** |

## 1. Ba điều phải nhớ — và cả ba đều **không suy ra được**

### 1.1 Cùng 8 byte, ba quy ước khác nhau

| Kiểu | Kích thước | Đi trong |
|---|---|---|
| `void*` | 8 B | `ptr` (thanh ghi) |
| `long long` | 8 B | `i64` (thanh ghi) |
| `PMF` | **8 B** | **`byval` (bộ nhớ)** |

⇒ **Quy ước truyền phụ thuộc *loại* kiểu, không phụ thuộc *kích thước***. Một hàm phân loại viết
theo `sizeof` sẽ đúng với `void*` và `long long`, rồi **sai im lặng** với PMF — cùng 8 byte, khác
đường đi. Đây là cái bẫy đã được cảnh báo ở `ABI-MAP.md` §2.7 ("cùng 8 B nhưng khác số phân loại"),
nay có số đo cụ thể cho **Itanium** (trước đó mới có số cho MSVC).

### 1.2 x86 và x64 **ngược nhau** cho cùng một kiểu

| | x86 (8 B) | x64 (16 B) |
|---|---|---|
| Tham số vào | **`byval`** — chép vào bộ nhớ | **hai thanh ghi** `i64` |
| Tham số ra | **`sret`** — qua con trỏ ẩn | **`{i64,i64}`** — hai thanh ghi |

Chiều "vào" và "ra" còn **ngược nhau ngay trên cùng x86**: vào là `byval`, ra là `sret`. Nếu ai viết
một nhánh duy nhất "PMF đi bộ nhớ" thì đúng chiều vào x86, **sai** chiều ra x86 và **sai cả hai chiều** x64.

### 1.3 Hình dạng lớp `virtual`/đa kế thừa **không** đổi quy ước truyền

Cả ba hình dạng (`Plain`, `Virt`, `Multi`) đều 8 B ở x86 và đều `byval`. Điều này **dễ hiểu nhưng
quan trọng**: quy ước truyền là hàm của *(ABI, kích thước, loại kiểu)*, **không** của *(có thunk
hay không)*. Thunk là việc của **bên trong** giá trị, không đổi cách giá trị được chuyển đi.

## 2. Hệ quả cho ABI

| # | Quy tắc ABI | Thuộc về |
|---|---|---|
| **H2-a** | Phân loại tham số: PMF **luôn** là aggregate, **không bao giờ** là scalar dù `sizeof == 8` | **A2**  |
| **H2-b** | Itanium x86: PMF vào `byval`, **ra `sret`** — hai chiều khác nhau | ABI (cùng chỗ) |
| **H2-c** | Itanium x64: PMF vào hai `i64`, ra `{i64,i64}` — **không** `byval` | ABI (cùng chỗ) |
| **H2-d** | Test bắt buộc: `sizeof(void*) == sizeof(PMF)` trên x86 **và** chúng phải đi **khác đường** | `abi_fixtures.py` |

H2-a là **một dòng `if`**: "kiểu là `member pointer` ⇒ aggregate" — nhưng thiếu nó thì
`sizeof`-based classifier sẽ gộp PMF với `void*` trên x86 và **không có lỗi nào lộ ra**.

## 3. Phản chứng — nếu bảng sai thì đo ra sao

| Kết luận | Nếu **sai** thì đo ra |
|---|---|
| x86: PMF đi `byval` | IR sẽ là `i64 noundef %p` như `long long`; đo được `byval({ i32, i32 })` |
| x86: PMF **trả về** `sret` | IR sẽ là `{ i32, i32 }` trong hai thanh ghi; đo được `sret({ i32, i32 })` |
| x64: PMF đi **hai thanh ghi** | IR sẽ có `byval`; đo được `%p.coerce0, %p.coerce1` |
| `sizeof` không quyết định quy ước | ba kiểu 8 B sẽ cùng một dạng IR; đo được **ba dạng khác nhau** (`ptr`, `i64`, `byval`) |

> **Ba lỗi phép đo của tôi (giữ lại):**
>
> 1. **Tìm theo tên nguồn** — IR dùng **tên mangled** (`_Z4takeM5PlainFiiE` không chứa `take(`),
>    nên **0/5 dòng** nhưng script **không báo lỗi**; chỉ in bảng trống. Suýt nữa tôi kết luận
>    "không đo được". Nay khop `\w*fname\w*\(`.
> 2. **Tiêu chí H2-E** đòi `"ptr" in param` để chứng minh x64 dùng hai thanh ghi — `ptr` chỉ có
>    **x86**. Tiêu chí đúng là có `coerce0` **và** `coerce1`.
> 3. **Đưa MSVC vào bảng** — nó trả 12 dòng `<khong thay symbol>` vì đó **không phải** câu hỏi của
>    H2 (H2 là câu hỏi Itanium). Nhiễu không phải dữ liệu.
>
> Lỗi 1 là loại **tệ nhất trong cả phiên**: phép đo "chạy đúng", exit 0 ở nhánh in, và bảng **trống
> hợp lệ**. Chỉ vì tôi mở IR thật ra xem mới thấy.

## 4. Liên hệ với H1

Hai phép đo bổ sung nhau, và **cùng một chỗ code**:

| | H1 (`STDCALL-X86.md`) | H2 (đây) |
|---|---|---|
| Đo | **cách gọi** (`ret N`, `ecx`/`edx`) | **cách truyền giá trị** (`byval`/`coerce`/`sret`) |
| Đúng ABI | MSVC x86 có 3 callconv | Itanium có 3 cơ chế truyền cho **một** kiểu |
| Cả hai sửa ở | phân loại tham số | cùng chỗ |

⇒ Với PMF, **A2 phải đúng 5 nhánh**, không phải 1:

```text
              thanh ghi          bộ nhớ
MSVC  x86     8 B trong ecx*     —           (H1)
MSVC  x64     ptr                sret        (CLASS-LAYOUT.md)
Itan  x86     —                  byval / sret (H2)
Itan  x64     2×i64              {i64,i64}   (H2)
```

\* MSVC x86 truyền PMF 8 B như thế nào **chưa đo trực tiếp ở đây** — ghi ra để không ai đọc bảng
này thành "đã đủ".

## 5. Tái lập

```powershell
python theory/h2_pmf_passing.py     # `pmf_passing` (7/7, chi can clang)
```

Script chỉ cần `clang++` (tra `PATH` trước) — **chạy được cả trên Windows và Linux**, không cần
MSVC. Đó là lý do nó nằm trong `LINUX_CLAIMS`.
