# G3-d — mã kiểu PMF của MSVC: giải mã **xong**

> **Nguồn:** [`FN-TYPE-MANGLING.md`](FN-TYPE-MANGLING.md) §3, ô mở **G3-d** — *"giải mã `EAA` (x64) vs
> `AEX` (x86), **không đoán**"*.
>
> **Kết luận:** đoạn đó **không phải một mã** mà là **bốn trường độc lập** nối liền:
> `<callconv><cv><ref> A`. Hai cái `A` là trường riêng; `E` ở giữa vị trí callconv là `__thiscall`.
> **`noexcept` không được mã hoá** — và đó là kết quả đo, không phải chỗ tôi bỏ sót.
>
> Đo bằng `theory/g3d_pmf_code.py` (**8/8**) và `theory/g3d_pmf_xcheck.py` (**6/6**).

## 1. Cấu trúc — ghép từ 12 biến thể, mỗi biến thể đổi **một** thứ

```
P8 <tên lớp> @@ <CC> <CV> <REF> A <kiểu trả về> <tham số> @Z
                │    │    │     │
                │    │    │     └── A = __cdecl trong "mã ngôn ngữ hàm"
                │    │    └── G = &     H = &&
                │    └── A = không, B = const, C = volatile, D = const volatile
                └── A = __cdecl, E = __thiscall, G = __stdcall, I = __fastcall
```

**Cả bốn trường dùng chung một bảng chữ cái thuộc tính** — đúng như Microsoft mô tả:

| bit | 0 | 1 | 2 | 4 |
|---|---|---|---|---|
| giá trị | `A` | `B` | `C` | `D`… |
| nghĩa | không | const | volatile | const volatile |

nên `cv = const volatile` cho **`D`**, không phải `BC` hay `BD`.

## 2. Bảng đo — x64 và x86

| Biến thể | x64 | x86 |
|---|---|---|
| `void(C::*)(int)` | `P8C@@**EAA**XH@Z` | `P8C@@**AEA**XH@Z` |
| `__cdecl` | `…EAAXH@Z` *(không đổi)* | `P8C@@**AAA**XH@Z` |
| `__stdcall` | `…EAAXH@Z` *(không đổi)* | `P8C@@**G**A**AXH@Z` |
| `__fastcall` | `…EAAXH@Z` *(không đổi)* | `P8C@@**I**AAXH@Z` |
| `__thiscall` | `…EAAXH@Z` | `…**E**AAXH@Z` = gốc |
| `const` | `P8C@@E**B**AXH@Z` | `P8C@@**B**EAXH@Z` |
| `volatile` | `P8C@@E**C**AXH@Z` | `P8C@@**C**EAXH@Z` |
| `const volatile` | `P8C@@E**D**AXH@Z` | `P8C@@**D**EAXH@Z` |
| `&` | `P8C@@E**G**AAXH@Z` | `P8C@@**G**AEXH@Z` |
| `&&` | `P8C@@E**H**AAXH@Z` | `P8C@@**H**AEXH@Z` |
| `noexcept` | `P8C@@**EAA**XH@Z` *(không đổi)* | `P8C@@**AEA**XH@Z` *(không đổi)* |
| lớp `D` | `P8**D**@@EAAXH@Z` | `P8**D**@@AEXH@Z` |

## 3. Bốn điều rút ra

### 3.1 `E` ở x64 là `__thiscall`, không phải "mã x64"

`P8C@@EAAXH@Z` bắt đầu bằng `E` — và `__thiscall` **cũng** cho `E` trên x86. Nên `E` **không** phải
ký tự "đánh dấu 64-bit"; nó là callconv mặc định của hàm thành viên. Đây đúng là chỗ tôi **từ chối
đoán** ở `FN-TYPE-MANGLING.md` §3, và bây giờ giải mã được bằng một lần đổi sang `__cdecl`.

### 3.2 x64 **bỏ qua** callconv — đo được, không suy ra

Trên x64, `__cdecl` / `__stdcall` / `__fastcall` / `__thiscall` cho **cùng một chuỗi**. MSVC không có
khái niệm callconv trên x64, nên mã không đổi. Ngược lại x86 cho **bốn** chuỗi khác nhau.

### 3.3 `__stdcall` = `G` trong PMF **và** trong mã hàm — cùng một bảng

Kiểm chéo: `?fs@@YGXH@Z` (`__stdcall`) / `?ff@@YIXH@Z` (`__fastcall`) / `?fc@@YAXH@Z` (`__cdecl`).
Cùng bảng chữ cái với đoạn callconv trong PMF. Nên [H1](STDCALL-X86.md) và G3-d **không** có hai
bảng riêng — đó là một bảng.

### 3.4 `noexcept` **không** vào mã — và đây là kết quả, không phải lỗi

`P8C@@EAAXH@Z` (`noexcept`) **bằng** `P8C@@EAAXH@Z` (gốc). Kiểm chứng chéo: `const noexcept` cho
`P8C@@EBAXH@Z` = **đúng** `const`. Vậy `noexcept` không được mã hoá, còn `cv` thì có.

⇒ Hệ quả cho Vyn: hai hàm `f(int)` và `f(int) noexcept` **có cùng symbol**. Nếu Vyn phân biệt chúng
ở tầng ngôn ngữ thì **phải** tự mang khác biệt sang chỗ khác — mangling không làm hộ.

## 4. Phản chứng

| Kết luận | Nếu **sai** thì đo ra |
|---|---|
| `E` = `__thiscall` | `__cdecl` cũng cho `E`; đo được `A` |
| x64 bỏ qua callconv | `__stdcall` x64 sẽ đổi chuỗi; đo được **không đổi** |
| `cv` dùng bảng bit | `const volatile` sẽ là `BC`; đo được **`D`** |
| `noexcept` không mã hoá | `const noexcept` sẽ khác `const`; đo được **bằng** |
| Cùng bảng callconv với mã hàm | `__stdcall` hàm sẽ khác PMF; đo được `G` ở **cả hai** |

## 5. Việc phải làm

| # | Việc | Thuộc về |
|---|---|---|
| ~~**G3-d**~~ | ~~Giải mã `EAA`/`AEX`~~ → **XONG**: bốn trường, bảng bit, `noexcept` không mã hoá | Iris — đã ghi |
| **G3-e** | Mã PMF mang **bốn** trường: `<callconv><cv><ref>A` — thiếu trường nào thì hai hàm khác nhau trùng tên | ABI (mã hoá tên) |
| **G3-f** | `noexcept` **không** được mã hoá ⇒ hai hàm khác nhau ở `noexcept` **cùng** symbol; đây là sự thật ABI, không phải khuyết điểm | ABI (giới hạn) |

## 6. Lỗi phép đo — ba lỗi, cả ba là **tiền đề** tôi tự đặt

| # | Lỗi | Triệu chứng |
|---|---|---|
| 1 | Khai báo hàm (`void fs(int);`) mà không **định nghĩa** | `define` rỗng ⇒ 0 symbol ⇒ 3 khẳng định HỎNG oan |
| 2 | Tiêu chí `CV-PHA-CONST`: đòi `const noexcept` **khác cả hai** | đáp án đúng là **bằng `const`** ⇒ HỎNG oan |
| 3 | Khẳng định `NOEXCEPT` đòi "noexcept **đổi** mã" | nó **không** đổi — đó chính là kết quả đo |

Ba lỗi, **không cái nào** ở bộ đọc. Hai cái là **giả thuyết sai của tôi viết thành tiêu chí**; cái còn
lại là **thiếu `define`**. Khác hẳn bảy lỗi trước (bộ đọc / trình biên dịch xoá phép đo).

> Bài học: khi một khẳng định đỏ mà **dữ liệu in ra vẫn đúng**, lỗi nằm ở **tiêu chí**, không ở phép
> đo. Xem hai cột số trước khi xem dòng `DAT/HONG`.

## 7. Tái lập

```powershell
python theory/g3d_pmf_code.py --runs   # `pmf_code`         (8/8)
python theory/g3d_pmf_xcheck.py        # `pmf_code_xcheck`  (6/6)
```

Cả hai chỉ cần `clang++` (triple MSVC) ⇒ chạy được **cả Windows và Linux**.
