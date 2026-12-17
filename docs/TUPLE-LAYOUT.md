# H7 — `tuple<A,B,C>`: **đảo ngược thứ tự**, và 4 nền giống nhau **từng byte**

> **Nguồn:** [`UNWRITTEN.md`](UNWRITTEN.md) §1 dòng **H7** — *"`tuple` bố cục theo thứ tự khai báo
> hay tối ưu kích thước?"*.
>
> **Kết luận:** câu hỏi đặt ra **sai tiền đề** — không phải "khai báo hay tối ưu", mà là **đảo
> ngược**: `tuple<A,B,C>` xếp `A` ở **cuối** object, `C` ở **đầu**. Kích thước thì **không** được
> tối ưu. Và MSVC x64, MSVC x86, Itanium x64, Itanium x86 cho **cùng một bố cục từng byte** trên
> **8/8** hình dạng — điều tôi không kỳ vọng.
>
> Đo bằng `theory/h7_tuple_layout.py` (khẳng định `tuple_layout`, **5/5**).

## 1. Số đo — 8 hình dạng × 4 nền

`<...>` là tham số kiểu; số là **offset byte tính từ `&t`**.

| `tuple<...>` | `sizeof` | align | Offset (T0 T1 T2) | Bố cục |
|---|---|---|---|---|
| `<char,double>` | 16 | 8 | **8** 0 | `[T1 double][T0 char +7 pad]` |
| `<double,char>` | 16 | 8 | **8** 0 | `[T1 char][pad][T0 double]` |
| `<char,double,char>` | **24** | 8 | **16 8 0** | `[T2][T1 double][T0 +7 pad]` |
| `<double,char,double>` | **24** | 8 | **16 8 0** | `[T2 double][T1 char][T0 double]` |
| `<char,int,char>` | 12 | 4 | 8 4 0 | `[T2][T1 int][T0]` |
| `<int,int,int>` | 12 | 4 | 8 4 0 | `[T2][T1][T0]` |
| `<char,short,char>` | 6 | 2 | 4 2 0 | `[T2][T1 short][T0]` |
| `<char,double,double>` | 24 | 8 | 16 8 0 | `[T2 double][T1 double][T0 +7 pad]` |

**Cả bốn nền cho đúng bảng này**, không lệch một byte — kể cả `alignof` (8 vs 4, theo `double`).

## 2. Ba điều rút ra

### 2.1 Không phải "khai báo" — mà là **đảo ngược**

Nếu theo thứ tự khai báo, `tuple<char,double>` sẽ là `T0@0, T1@8` (`sizeof` 16). Đo được
**`T0@8, T1@0`** — `double` ở đầu, `char` ở cuối. Đây là hệ quả của cách libstdc++/MSVC cài `tuple`
bằng **kế thừa lồng** (`_Tuple_impl<0, T...> : _Tuple_impl<1, T...>`) — base class nằm **trước**
trong object, nên phần tử **cuối cùng** land ở offset 0. `std::get<I>` trả về đúng, nhưng **vị trí
byte thì ngược với tên**.

⇒ Nếu Vyn viết struct `T0, T1, T2` theo thứ tự khai báo và bitcast sang `std::tuple`, thì
`vyn.f0` sẽ đọc `std::get<2>`. **Sai im lặng, không crash** — bug chỉ lộ khi đọc giá trị.

### 2.2 Kích thước **không** được tối ưu

`<char,double,char>` = **24 B**, không phải 16. Nếu tối ưu (hay nếu `tuple` dùng `[[no_unique_address]]`)
thì `double` + 2 `char` vừa 16 B. Đo được **24** ⇒ có **7 byte pad** ở sau `T0`. Vậy `tuple` **không**
dùng layout tối ưu — như `struct` thường.

### 2.3 Bốn nền **giống nhau từng byte** — khác với `pair`/`string`

Đây là bất ngờ lớn nhất. Với `std::string`, libc++ vs libstdc++ đã lệch ([`LIBCXX-LAYOUT.md`](LIBCXX-LAYOUT.md)).
Với `tuple`, **MSVC và Itanium cho cùng bố cục** — thuật toán sắp xếp base lồng của Standard
Library implementors trùng nhau. Nên `tuple` là một trong số ít kiểu **bitcast được giữa hai ABI**.

## 3. Hệ quả cho ABI

| # | Quy tắc ABI | Thuộc về |
|---|---|---|
| **H7-a** | Layout `tuple` phải **đảo ngược** thứ tự khai báo, không phải khai báo | ABI |
| **H7-b** | Đừng dùng `[[no_unique_address]]`/sắp xếp lại cho `tuple` — C++ **không** làm, sẽ lệch `sizeof` | ABI |
| **H7-c** | Kiểm tra `pair<A,B>` cũng đảo ngược hay không — `pair` đã chốt trivial nhưng **chưa ai đo offset của nó** | Iris, cùng trang này |

## 4. Phản chứng

| Kết luận | Nếu **sai** thì đo ra |
|---|---|
| `tuple` đảo thứ tự | `<char,double>` sẽ là `T0@0 T1@8`; đo được **`T0@8 T1@0`** |
| Không tối ưu kích thước | `<char,double,char>` sẽ ≤ 16; đo được **24** |
| Bốn nền giống nhau | ít nhất một nền lệch offset hoặc `sizeof`; đo được **8/8 giống** |

> **Ba lỗi phép đo, và một lần sai là *câu hỏi*, không phải bộ đọc:**
>
> 1. `-cc1 -triple` **không có sysroot** ⇒ `'tuple' file not found`. Phải biên dịch thật.
> 2. `-target x86_64-pc-windows-msvc` với `clang++` **không thấy MSVC STL** ⇒ phải dùng `cl.exe`.
> 3. `PROBE` là raw string nhưng tôi viết `"\n"` — C++ nhận **newline thật** ⇒ `error C2001:
>    newline in string literal` (lặp lại y hệt lỗi ở H4, vì tôi không rút kinh nghiệm).
>
> Còn **câu hỏi `UNWRITTEN` ghi** — "khai báo hay tối ưu" — là tiền đề **sai**: hai đáp án đều
> không đúng. Đó là loại sai nguy hiểm nhất, vì nó không lộ ra qua lỗi biên dịch mà qua **câu trả
> lời không khớp câu hỏi**.

## 5. Tái lập

```powershell
python theory/h7_tuple_layout.py      # `tuple_layout` (5/5)
```

Script cần **cả** `clang++` (cho Itanium) **và** `cl.exe` (cho MSVC) ⇒ Windows chạy đủ; Linux chỉ
đo được hai nền Itanium — nếu nền thiếu, script **báo `KHONG DO DUOC`** chứ không im lặng bỏ qua.
