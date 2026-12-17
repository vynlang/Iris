# P2 — PMF phía **MSVC**: ba ngưỡng kích thước, ba quy ước khác nhau

> **Nguồn:** [`UNWRITTEN.md`](UNWRITTEN.md) §2 dòng **P2** — *"PMF 8 B phía **MSVC x86** truyền thế
> nào"*.
>
> **Kết luận:** phía MSVC có **ba** ngưỡng, không phải một: **4 B** (x86 thường/`virtual`), **8 B**
> (x86 đa kế thừa; x64 thường/`virtual`), **12 B** (x86 kế thừa ảo), **16 B** (x64 đa kế thừa/kế thừa
> ảo). Và chiều **vào** khác chiều **ra** ở cùng một nền.
>
> Đo bằng `theory/p2_pmf_msvc.py` (khẳng định `pmf_msvc`, **7/7**).

## 0. Vì sao dòng này còn mở

[`PMF-PASSING.md`](PMF-PASSING.md) (**H2**) đã đo quy ước truyền — nhưng chỉ **Itanium**: kiểm
`TRIPLES` của `h2_pmf_passing.py`, cả hai đều `*-linux-gnu`. Phía MSVC chỉ có **bố cục**
(`CLASS-LAYOUT.md` §1), **không** có quy ước truyền. P2 đóng chỗ đó.

## 1. Số đo — 5 hình dạng × 2 nền

| Hình dạng | `sizeof` x86 | `sizeof` x64 | Tham số vào (x86) | Tham số vào (x64) | Trả về (x86) | Trả về (x64) |
|---|---|---|---|---|---|---|
| `Plain` (thường) | 4 | 8 | `byval(ptr)` | `ptr` | `i32` | `ptr` |
| `Virt` (`virtual`) | 4 | 8 | `byval(ptr)` | `ptr` | `i32` | `ptr` |
| `Multi` (đa kế thừa) | **8** | **16** | `byval({ptr,i32})` | `ptr` | **`i64`** | **`sret`** |
| `VD` (**kế thừa ảo**) | **12** | **16** | **`byval({ptr,i32,i32})`** | `ptr` | **`sret`** | **`sret`** |
| `int(*)(int)` — đối chứng | 4 | 8 | **`ptr`** | `ptr` | `ptr` | `ptr` |

## 2. Bốn điều không suy ra được

### 2.1 x86 có **ba** kích thước cho cùng "một con trỏ thành viên" — 4, 8, 12 B

| Lớp | `sizeof` |
|---|---|
| thường, `virtual` | **4 B** |
| đa kế thừa | **8 B** |
| **kế thừa ảo** | **12 B** |

Đây là dòng P2 hỏi riêng: PMF 12 B truyền thế nào. Trả lời: **`byval({ptr, i32, i32}) align 4`** —
ba từ, chép vào bộ nhớ, `align 4`.

### 2.2 Vào và ra **ngược nhau** ngay trên cùng x86

| | PMF 4 B | PMF 8 B | PMF 12 B |
|---|---|---|---|
| **Vào** | `byval(ptr)` | `byval({ptr,i32})` | `byval({ptr,i32,i32})` |
| **Ra** | `i32` (thanh ghi) | `i64` (thanh ghi) | **`sret`** (bộ nhớ) |

Cùng 12 B: **vào** đi bộ nhớ (đúng ra phải vậy), **ra** cũng đi bộ nhớ. Nhưng PMF 8 B **vào** bộ nhớ,
**ra** thanh ghi. Một quy tắc "PMF nhỏ đi thanh ghi" sai ở chiều vào; "PMF đi bộ nhớ" sai ở chiều ra
của 4 B và 8 B.

### 2.3 x64: ngưỡng `sret` là **16 B**, không phải 8

| PMF x64 | Trả về |
|---|---|
| 8 B (`Plain`, `Virt`) | `ptr` — **thanh ghi** |
| 16 B (`Multi`, `VD`) | **`sret`** |

Còn **tham số vào** x64 thì **luôn** `ptr` cho cả 8 B và 16 B — tức con trỏ tới bản sao, không phải
chép vào stack như `byval` của x86.

### 2.4 Đối chứng: con trỏ hàm 4 B **không** đi `byval`

`int(*)(int)` trên x86: **`ptr`** — thanh ghi. Nên "4 B ⇒ `byval`" là câu **sai**: cùng 4 B, con trỏ
hàm đi thanh ghi, PMF đi bộ nhớ. Quy ước phụ thuộc **loại kiểu**, không kích thước — đúng như
[PMF-PASSING.md](PMF-PASSING.md) §1.1 nói cho Itanium, nay xác nhận cho MSVC.

## 3. Đặt cạnh Itanium — bốn nền, bốn câu chuyện

| Nền | PMF nhỏ nhất | Vào | Ra |
|---|---|---|---|
| MSVC x86 | 4 B | `byval` | `i32` |
| MSVC x64 | 8 B | `ptr` | `ptr`; 16 B → `sret` |
| Itanium x86 | 8 B | `byval` | `sret` |
| Itanium x64 | 16 B | 2×`i64` | `{i64,i64}` |

**Không có quy tắc chung nào.** Ngay "PMF là kiểu kết hợp nên đi bộ nhớ" cũng sai ở Itanium x64 (hai
thanh ghi) và MSVC x64 PMF 8 B (một thanh ghi).

## 4. Hệ quả cho ABI

| # | Quy tắc ABI | Thuộc về |
|---|---|---|
| **P2-a** | MSVC x86: PMF vào **`byval`** ở **cả** 4/8/12 B; ra `i32`/`i64`/**`sret`** theo ngưỡng 4/8/12 | ABI (MSVC x86) |
| **P2-b** | MSVC x64: PMF vào `ptr` ở cả 8/16 B; ra `ptr` nếu ≤ 8 B, **`sret`** nếu > 8 B | ABI (MSVC x64) |
| **P2-c** | `byval` phải mang **kích thước thật** (`{ptr,i32,i32}`), không phải `ptr` — chép đúng 12 B | ABI (MSVC x86) |
| **P2-d** | Phân loại **không** được dựa trên `sizeof`: con trỏ hàm 4 B và PMF 4 B **khác** đường | ABI (cả bốn nền) |

## 5. Phản chứng

| Kết luận | Nếu **sai** thì đo ra |
|---|---|
| x86 PMF 12 B `byval` | sẽ tách thanh ghi; đo được `byval({ptr,i32,i32})` |
| x86 PMF 12 B ra `sret` | sẽ trả `i64`; đo được **`sret`** |
| x64 PMF 8 B không `sret` | sẽ `sret`; đo được **`ptr`** |
| cùng 4 B khác nhau | con trỏ hàm sẽ `byval`; đo được **`ptr`** |
| ba ngưỡng x86 | 8 B và 12 B sẽ cùng quy ước; đo được **khác** (ra `i64` vs `sret`) |

## 6. Lỗi phép đo — **năm** lỗi, và hai lần lặp lại bài học đã ghi

| # | Lỗi | Triệu chứng |
|---|---|---|
| 1 | `typedef int (Plain::*)(int) FT;` — tên **sau** abstract declarator | `expected unqualified-id` — **lặp lại đúng lỗi đã ghi ở [PMF-CODE.md](PMF-CODE.md) §6** |
| 2 | Gọi `sizes(tri, …)` với `tri` = **tên triple**, hàm cần **tên nền** | `{}` trả về, **không lỗi** — bảng in ra trống |
| 3 | `cl` đặt tên exe theo **tên nguồn** (`p.exe` từ `p.cpp`) | tôi sửa `/Fe:` trước khi biết nguyên nhân thật (#2) — sửa cái không hỏng |
| 4 | Cắt chu kỳ bằng `find("(")` **đầu tiên** | PMF có `(` trong tham số kết hợp ⇒ `par` rỗng ⇒ `CHIEU-RA` đỏ oan |
| 5 | Tiêu chí `CHIEU-RA` đòi **8 B và 16 B x64 đều `sret`** | 8 B trả `ptr` — **tiền đề của tôi**, không phải lỗi đo |

Lỗi #2 nguy hiểm nhất: hàm trả `{}` **không lỗi, không cảnh báo**, và bảng chỉ trống. Lỗi #3 cho
thấy phản xạ xấu của tôi — **sửa trước khi biết nguyên nhân**, đúng điều đã bị phạt ở H4 (bốn lần
sửa bộ đọc). Lần này tôi in `stderr` ra rồi mới sửa, và nguyên nhân hoá ra ở chỗ khác hẳn.

## 7. Tái lập

```powershell
python theory/p2_pmf_msvc.py     # `pmf_msvc` (7/7)
```

Chỉ chạy **Windows** (phần `sizeof` cần `cl.exe`); trên Linux báo `khong kiem duoc o day`.
