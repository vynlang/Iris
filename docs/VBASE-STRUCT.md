# P1 — struct by-value của lớp **kế thừa ảo**: `sizeof` **×8**, và một quy ước riêng trên MSVC x86

> **Nguồn:** [`UNWRITTEN.md`](UNWRITTEN.md) §2 dòng **P1** — *"17 hình dạng struct by-value + `byval`/`sret`
> hai nền; còn thiếu **kế thừa ảo**"*.
>
> **Kết luận:** lớp có **một** `int` và **một** base ảo rộng **32 B** trên x64 — gấp **8 lần** struct
> thường cùng dữ liệu. Và nó **không bao giờ** đi inline hay `coerce`: mọi hình dạng kế thừa ảo trên
> cả bốn nền đều `sret` — **trừ** MSVC x86, nơi duy nhất dùng **`inalloca`**.
>
> Đo bằng `theory/p1_vbase_struct.py` (khẳng định `vbase_struct`, **6/6**).

## 0. Vì sao dòng này từng bị hoãn — và vì sao hoãn là sai

`UNWRITTEN.md` ghi P1 *"chờ cùng mô hình mangle với G6"*. **Không phải.** Truyền struct by-value đo
được bằng `clang++ -cc1`, đúng cách P4 đã làm. Không có gì phải chờ.

## 1. Đối chứng âm — làm trước, vì P1 một mình cho kết quả *quá* đồng nhất

Thử nghiệm đầu tiên cho ra: **6 hình dạng × 4 nền, tất cả đều `sret`**. Khi mọi thứ ra cùng một kết
quả, phải nghi **phép đo**, không phải tin kết quả. Nên đo thêm **cùng kích thước với struct thường**:

| Cùng 4 B dữ liệu riêng | MSVC x64 | MSVC x86 | Itanium x64 | Itanium x86 |
|---|---|---|---|---|
| `struct {int}` **thường** | `coerce` | `inline` | `coerce` | `sret` |
| `struct VD : virtual B {int}` | **`sret`** | **`inalloca`** | **`sret`** | `sret` |

Ba nền **phân biệt rõ**: cùng 4 B dữ liệu, "kế thừa ảo" đổi hẳn đường truyền. Vậy phép đo phân biệt
được — sự đồng nhất ở §2 là **thuộc tính thật của lớp kế thừa ảo**, không phải bộ đọc hỏng.

**Itanium x86 thì thật sự mù**: mọi struct — thường hay ảo — đều `sret`. Đó là luật
([`ABI-MAP.md`](ABI-MAP.md) §2.5), và nó có nghĩa: ở nền này **không có gì để phân loại**.

## 2. Số đo — 7 hình dạng × 4 nền

| Hình dạng | MSVC x64 | MSVC x86 | Itanium x64 | Itanium x86 |
|---|---|---|---|---|
| `{int}` thường 4 B | `coerce` | `inline` | `coerce` | `sret` |
| `{int,int,int,int}` thường 16 B | `sret` | `sret` | `coerce` | `sret` |
| `VD : virtual B {int x}` | `sret` | `inalloca` | `sret` | `sret` |
| `W : VD {int y}` | `sret` | `inalloca` | `sret` | `sret` |
| `Two : virtual B, virtual C {int}` | `sret` | `inalloca` | `sret` | `sret` |
| `Big : virtual B {ll,ll,int}` | `sret` | `inalloca` | `sret` | `sret` |
| `L3 : L2 : L1 : virtual B {…}` | `sret` | `inalloca` | `sret` | `sret` |

Kế thừa **3 tầng** và **hai** base ảo **không** làm đổi phép phân loại — trong lớp kế thừa ảo, mọi
thứ đều đã "ra ngoài thanh ghi" từ hình dạng đầu tiên.

## 3. Bố cục — `sizeof` / `alignof` nhảy **×8**

| Lớp | MSVC x64 (MSVC=Itanium) | MSVC x86 |
|---|---|---|
| `{int}` thường | 4 / 4 | 4 / 4 |
| `B` (có `virtual`) | **16 / 8** | 8 / 4 |
| `VD1 : virtual B {int x}` | **32 / 8** | **16 / 4** |
| `W : VD1 {int y}` | 40 / 8 | 20 / 4 |
| `L3` (3 tầng) | 48 / 8 | 24 / 4 |
| `Two` (2 base ảo) | 48 / 8 | 24 / 4 |

Ba điều:

1. **`virtual` không, không có kế thừa ảo, đã tốn 16 B** — chỉ để chứa `vptr` + `int b`. Bố cục
   `{int}` = 4 B, `B` = 16 B.
2. **Thêm `virtual` base: 16 → 32 B** cho **một** `int` nữa. Đây là cái giá của `vbase_offset` +
   `vbtable`/`vtt`.
3. **MSVC x86 = đúng một nửa x64** cho mọi lớp kế thừa ảo (`16→8`, `32→16`, `40→20`, `48→24`), vì con
   trỏ là 4 B thay vì 8 B. **Itanium x64 trùng khít MSVC x64** — lần này hai ABI lại giống nhau.

> **Itanium x86: không đo được bố cục.** `clang++ -m32` hỏng trên máy này (thiếu sysroot 32-bit,
> chưa cài `libc6-dev-i386`). Phép đo **truyền** vẫn chạy vì dùng `-cc1` (không cần sysroot). Ghi
> rõ để không ai đọc bảng trên thành "đã đo đủ bốn nền".

## 4. Hệ quả cho ABI

| # | Quy tắc ABI | Thuộc về |
|---|---|---|
| **P1-a** | Lớp **kế thừa ảo**: tham số by-value **luôn** ở bộ nhớ — `sret`, hoặc **`inalloca`** trên MSVC x86 | ABI (MSVC x86) |
| **P1-b** | `inalloca` là cơ chế **riêng của MSVC x86**; không nền nào khác có. Ba nền còn lại: `sret` | ABI (MSVC x86) |
| **P1-c** | Bố cục: `sizeof` ≠ suy từ trường. `{int}` + một base ảo = **32 B** (x64) / **16 B** (x86) | ABI (bố cục) |
| **P1-d** | Vyn phải **tính** `sizeof` theo bảng §3, không đếm trường — sai 8 lần | ABI (bố cục) |
| **P1-e** | Itanium x86: **mọi** struct đều `sret` ⇒ phép phân loại ở nền này **không tồn tại**; một mô hình chung cho cả bốn nền sẽ sai | ABI (Itanium x86) |

## 5. Phản chứng

| Kết luận | Nếu **sai** thì đo ra |
|---|---|
| Kế thừa ảo luôn ở bộ nhớ | `VD1` sẽ `coerce`/`inline`; đo được **`sret`** (và `inalloca` ở x86) |
| `inalloca` chỉ ở MSVC x86 | một nền khác sẽ có `inalloca`; đo được **0** ở ba nền còn lại |
| `sizeof` không đếm trường | `VD1` sẽ là 4 B hoặc 8 B; đo được **32** |
| Itanium x86 mù phân loại | `{int}` thường sẽ không `sret`; đo được **`sret`** |
| Phép đo phân biệt được | cùng 4 B, thường và ảo sẽ ra **cùng** kết quả; đo được **khác** ở 3/4 nền |

## 6. Lỗi phép đo — lần này là **cơ sở hạ tầng**, không phải bộ đọc

| # | Lỗi | Triệu chứng |
|---|---|---|
| 1 | Ba tiêu chí giả định **một luật chung cho bốn nền** (`plain4` không `sret` mọi nền, `plain16` `sret` mọi nền) | đỏ oan vì mỗi nền một luật — **lại là tiền đề của tôi** |
| 2 | `sizes()` dựng **cùng một thư mục** cho bốn nền ⇒ `p.cpp.obj` của nền sau đè nền trước | chỉ đọc được **1/4** nền; in ra bảng mà ba nền trống |
| 3 | Tiêu chí `SIZE-NEN` đòi "bốn nền giống nhau" | MSVC x86 **cố ý** một nửa — đỏ oan |
| 4 | `clang++ -m32` | không có sysroot 32-bit ⇒ bố cục Itanium x86 **không đo được** |

Lỗi #2 là loại **nguy hiểm nhất từ trước tới nay**: script **vẫn in `DAT`** cho các khẳng định khác,
bảng bố cục chỉ **thiếu dòng** — không có lỗi, không có cảnh báo. Nếu tôi không đọc kỹ bảng in ra mà
chỉ xem dòng `DAT/HONG`, tôi đã viết "bố cục bốn nền giống nhau" với **một phần tư** số đo.

> **Bài học (đã thành quy tắc):** mỗi nền phải một **thư mục riêng** khi phép đo sinh file trung gian
> cùng tên (`p.cpp.obj`, `p.o`). `cl` và `clang` đều đặt tên theo tên nguồn.

## 7. Tái lập

```powershell
python theory/p1_vbase_struct.py     # `vbase_struct` (6/6)
```

Chạy được **cả Windows và Linux** (chỉ cần `clang++` cho `-cc1`; phần `sizeof` cần thêm
`cl.exe` — thiếu thì chỉ báo "KHÔNG ĐO ĐƯỢC" cho nền đó).
