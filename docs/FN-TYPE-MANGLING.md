# G3 nối tiếp — mã **kiểu hàm** trong mangling (`void(*)(int)`)

> **Nguồn:** [`UNWRITTEN.md`](UNWRITTEN.md) §5 — *"hình dạng **function type** trong mangling
> (`void(*)(int)`): G3 phủ `T*`/`T&`, **kiểu hàm chưa có mã**"*.
>
> **Kết luận:** mã kiểu hàm là **hoàn toàn khác nhau** giữa hai ABI và **không suy được** từ mã kiểu
> scalar đã có trong [`TEMPLATE-MANGLING.md`](TEMPLATE-MANGLING.md) §2A. Mười ba hình dạng × bốn
> nền, đo trực tiếp.
>
> Đo bằng `theory/g3_fn_type_codes.py` (khẳng định `fn_type_codes`, **13/13**).

## 0. Vì sao dòng này quan trọng hơn nó có vẻ

`std::function<Sig>` **mang `Sig` = kiểu hàm trong tên**. Đã đo `sizeof`/SBO ở [H4](STDFN-SBO.md) và
chi phí cấp phát ở [H5](STDFN-COST.md) — nhưng cả hai đo trên **một chữ ký cụ thể**. Muốn
`import cpp <functional>` sinh ra `_ZNSt8functionIFviEE…` thì Vyn phải **phát ra được** `IFviE`
(Itanium) hoặc `$$A6AXH@Z` (MSVC). Không có mã kiểu hàm thì `std::function` là kiểu **không gọi tên
được** — tức tài liệu H4/H5 chưa dùng được.

## 1. Bảng vàng — 13 hình dạng × 4 nền

Cột "mã" là **phần kiểu hàm** tách từ symbol thật, không chép từ tài liệu.

### 1.1 Khi kiểu hàm là **tham số** (decay thành con trỏ)

| C++ | Itanium (x64 = x86) | MSVC x64 | MSVC x86 |
|---|---|---|---|
| `void(*)(void)` | `_Z5probePFvvE` | `?probe@@YAXP6AXXZ@Z` | *(giống x64)* |
| `void(*)(int)` | `_Z5probePFviE` | `?probe@@YAXP6AXH@Z@Z` | *(giống x64)* |
| `int(*)(char,double)` | `_Z5probePFicdE` | `?probe@@YAXP6AHDN@Z@Z` | *(giống x64)* |
| `void(*)(int,...)` | `_Z5probePFvizE` | `?probe@@YAXP6AXHZZ@Z` | *(giống x64)* |
| `void(**)(int)` | `_Z5probePPFviE` | `?probe@@YAX**PEA**P6AXH@Z@Z` | `?probe@@YAX**PA**P6AXH@Z@Z` |
| `void(&)(int)` | `_Z5probeRFviE` | `?probe@@YAXA6AXH@Z@Z` | *(giống x64)* |
| `void(C::*)(int)` | `_Z5probeM1CFviE` | `?probe@@YAXP8C@@EAAXH@Z@Z` | `?probe@@YAXP8C@@AEXH@Z@Z` |

### 1.2 Khi kiểu hàm là **đối số template** (giữ nguyên dạng hàm)

| C++ | Itanium | MSVC (x64 = x86) |
|---|---|---|
| `void(void)` | `_Z5probeIFvvEEvv` | `??$probe@$$A6AXXZ@@YAXXZ` |
| `void(int)` | `_Z5probeIFviEEvv` | `??$probe@$$A6AXH@Z@@YAXXZ` |
| `int(char,double)` | `_Z5probeIFicdEEvv` | `??$probe@$$A6AHDN@Z@@YAXXZ` |
| `void(int,...)` | `_Z5probeIFvizEEvv` | `??$probe@$$A6AXHZZ@@YAXXZ` |
| `void(*)(int)` | `_Z5probeIPFviEEvv` | `??$probe@P6AXH@Z@@YAXXZ` |
| `void(&)(int)` | `_Z5probeIRFviEEvv` | `??$probe@A6AXH@Z@@YAXXZ` |

## 2. Bảng sinh mã — quy tắc ABI phải đúng

### 2.1 Itanium: `F <kiểu trả về> <kiểu tham số…> E`

```
void(int)         -> F v i E        = FviE
int(char,double)  -> F i c d E      = FicdE     (trả về TRƯỚC tham số)
void(int,...)     -> F v i z E      = FvizE     (z = "...")
void(*)()         -> P FvvE         = PFvvE
void(**)()        -> P P FviE       = PPFviE
void(&)()         -> R FviE         = RFviE
void(C::*)()      -> M 1C FviE      = M1CFviE
```

Mã kiểu hàm **giống nhau giữa x86 và x64** ở cả 13 hình dạng — con trỏ `P` trong mangling Itanium
**không** mang độ rộng (khác MSVC, xem §2.2).

### 2.2 MSVC: `P6A` / `$$A6A` + callconv + trả về + tham số + `@Z`

```
con trỏ hàm ptr       -> P6A X H @Z        = P6AXH@Z
kiểu hàm (đối số tmpl) -> $$A6A X H @Z     = $$A6AXH@Z
tham chiếu hàm         -> A6A X H @Z       = A6AXH@Z
void(void)             -> $$A6A X X Z      = $$A6AXXZ   (KHÔNG có @Z!)
```

Ba điều **phải nhớ**, mỗi điều đã từng làm tôi sai khi viết bộ đọc:

1. **Con trỏ vs kiểu hàm trần dùng tiền tố KHÁC nhau**: `P6A` vs `$$A6A`. Không dùng chung mã.
2. **Tham chiếu hàm** bỏ `P` nhưng **không** có `$$`: `A6A`.
3. **`void(void)` không kết thúc bằng `@Z`** mà bằng `XZ` — `X` = trả về `void`, `X` = không tham số,
   `Z` = hết. Đây là hình dạng duy nhất trong 13 mà `@Z` không xuất hiện.

## 3. Hai chỗ x86 ≠ x64 — chỉ MSVC, không phải Itanium

| Hình dạng | x64 | x86 | Nghĩa |
|---|---|---|---|
| `void(**)(int)` | `PEA` + `P6A…` | `PA` + `P6A…` | `E` = `__ptr64` |
| `void(C::*)(int)` | `P8C@@**EAA**XH@Z` | `P8C@@**AEX**H@Z` | đoạn callconv khác nhau |

Với `void(**)(int)`: đây **không** phải chuyện của riêng kiểu hàm — mọi con trỏ-toi-con-trỏ trên
MSVC x64 đều thêm `E`. Nên mã "con trỏ" trong `TYPE-MAP.md` phải có **hai** dạng, không một.

Với PMF: ~~chưa giải mã~~ → **ĐÃ GIẢI MÃ** ✅ [PMF-CODE.md](PMF-CODE.md). Đoạn đó là **bốn** trường:
`<callconv><cv><ref>A` — `E` = `__thiscall`, `const/volatile/const volatile` = `B/C/D`, `&/&&` = `G/H`,
và **`noexcept` không được mã hoá**. [H2](PMF-PASSING.md) đo **truyền** PMF qua biên; hai trang bù nhau.

## 4. Phản chứng

| Kết luận | Nếu **sai** thì đo ra |
|---|---|
| Itanium dùng `F…E` | `void(int)` sẽ không chứa `FviE`; đo được `_Z5probeIFviEEvv` |
| Itanium không phân biệt x86/x64 | một nền sẽ thêm mã độ rộng; đo được **giống nhau 13/13** |
| MSVC con trỏ ≠ kiểu hàm trần | hai dạng sẽ cùng tiền tố; đo được `P6A` vs `$$A6A` |
| MSVC `void(void)` thiếu `@Z` | sẽ có `@Z`; đo được `$$A6AXXZ` |
| `__ptr64` chỉ ở x64 | x86 cũng có `PEA`; đo được `PA` |

## 5. Việc phải làm

| # | Việc | Thuộc về |
|---|---|---|
| **G3-a** | Thêm §2A-bis (mã kiểu hàm) vào [`TEMPLATE-MANGLING.md`](TEMPLATE-MANGLING.md) — bảng sinh từ script này | Iris — đưa vào bảng chính |
| **G3-b** | Mã hoá tên phải rẽ theo ABI — Itanium `F…E`, MSVC `P6A`/`$$A6A`/`A6A`; ba tiền tố MSVC **không** thay nhau được | ABI (mã hoá tên) |
| **G3-c** | Con trỏ **hai cấp**: `PEA` (x64) / `PA` (x86) — **hai** mã, không một | ABI (mã hoá tên) |
| **G3-d** | ⚠️ **Ô mở**: giải mã `EAA` (x64) vs `AEX` (x86) trong mã PMF — đo bằng cách thêm `__stdcall`/`__cdecl`/`__fastcall` để xác định vị trí ký tự callconv | Iris — đo tiếp |

## 6. Lỗi phép đo — lần này là **cú pháp**, không phải bộ đọc

Hai lỗi, cùng **một** nguyên nhân, và cùng một thông báo gây hiểu nhầm:

| Viết sai | Thông báo của clang | Vì sao |
|---|---|---|
| `void probe(void(*)(int) a)` | `variable has incomplete type 'void'` | **abstract declarator** rồi mới đến tên — tên phải nằm **trong** ngoặc |
| `typedef void(*)(void) FT;` | `expected unqualified-id` | y hệt: `FT` nằm **sau** abstract declarator |

Cả hai lần, thông báo trỏ vào chỗ **không phải** chỗ sai (nó nói về `void`, không nói "tên đặt sai
vị trí"). Sửa đúng: chèn tên vào **trước `)(`** đầu tiên — `void(*FT)(void)`.

> Bài học: khi 7/13 hình dạng "lỗi biên dịch", đừng sửa **bộ đọc** (lần này không có bộ đọc để sửa)
> và cũng đừng tin thông báo lỗi. Hỏi: *"cú pháp tôi sinh ra có đúng C++ không?"* — câu trả lời
> đúng là **không**, và nó sai ngay ở dạng viết của chính chương trình đo.

Ngoài ra tôi tự bắt được **hai khẳng định rỗng**: bản đầu có `add("X86-X64", True, …)` và
`add("DANG-KHAC", True, …)` — chúng in `DAT` dù phép đo phía sau hỏng hoàn toàn. Đây đúng là lỗi
mà chính dự án đã ghi ở [`VERIFY.md`](VERIFY.md) ("khẳng định phải chứng minh được nó **có thể**
sai"). Nay mọi khẳng định đều so một chuỗi cụ thể.

## 7. Tái lập

```powershell
python theory/g3_fn_type_codes.py     # `fn_type_codes` (13/13)
```

Chỉ cần `clang++` (e `-cc1` cho cả bốn triple, không cần sysroot vì mã C++ không `#include`) ⇒ chạy
được **cả Windows và Linux**.
