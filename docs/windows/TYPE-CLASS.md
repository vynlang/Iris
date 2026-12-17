# Phân loại kiểu "lạ" ở biên — MSVC

> **Vì sao tài liệu riêng cho từng nền tảng:** `long double` là **tính năng ngôn ngữ**, không phải
> kiểu STL. Nó không có một bố cục chuẩn để "khớp" — mỗi nền tự chọn. Cùng lý do với
> `class`/kế thừa/[`CLASS-LAYOUT.md`](CLASS-LAYOUT.md) và `TYPE-MAP.md`. Bản Linux/Itanium:
> [`../linux/TYPE-CLASS.md`](../linux/TYPE-CLASS.md).
>
> Đo bằng `theory/type_class.py` (khẳng định `type_class`, 5/5 hai nền). Script dùng
> `clang++ -cc1 -triple <nền> -emit-llvm` — **chỉ frontend**, không cần header STL, nên đo được cả
> kiểu không có trong bất kỳ thư viện nào.

## 0. Bảng chốt — MSVC (x64 và x86 giống nhau ở cả ba kiểu)

| Kiểu | Truyền tham số | Trả về | MSVC x64 | MSVC x86 | Nguồn ở Vyn |
|---|---|---|---|---|---|
| `long double` | **`double`** (8 B) | **`double`** | ✅ | ✅ | `#pragma vyn cnumber` |
| `__int128` | **con trỏ** (`ptr`) | `<2 x i64>` (2 thanh ghi) | ✅ | ❌ **lỗi biên dịch** | `int128` (builtin) |
| `_Float16` | `half` | `half` | ✅ | ❌ **lỗi biên dịch** | `float16` (builtin) |
| `_BitInt(65)` | con trỏ tới **lớp giả** | — | đo được | đo được | — **tạm bỏ qua** |

## 1. `long double` — trên MSVC nó **chính là** `double`

Đây là kết quả quan trọng nhất, và nó **ngược với trực giác**:

```llvm
; MSVC x64
define dso_local void @"?takeTld@@YAXO@Z"(double noundef %x)
define dso_local noundef double @"?retTld@@YAOXZ"()
```

So với Itanium cùng máy:

```llvm
; Itanium x64 (Linux)
define dso_local void @_Z7takeTlde(x86_fp80 noundef %x)
define dso_local noundef x86_fp80 @_Z6ret_ldv()
```

⇒ **`long double` KHÔNG phải "80-bit mở rộng" ở đâu cũng vậy.** Trên MSVC nó là `double` (8 B),
trên Itanium nó là `x86_fp80` (16 B bộ nhớ, 80 bit thực). Một tài liệu chung cho cả hai sẽ **sai
một trong hai**.

Hệ quả cho Vyn: `long double` qua `#pragma vyn cnumber` **không** cần đường truyền riêng trên
Windows — nó là `float64` với tên khác. Trên Linux thì cần `x87`/`F80`.

> **Đo `sizeof` và `alignof` cũng khác nhau** (đo trên máy này): MSVC x64 `sizeof = 8`, Itanium
> x64 `sizeof = 16`, `align = 16`; Itanium x86 `align = 4`. **Bốn nền, ba bố cục.** Vì vậy kiểu
> này không thể có "bảng phân loại một dòng".

## 2. `__int128` — trên **32-bit là lỗi biên dịch**, không phải "hỗ trợ một phần"

```text
x86_64-pc-windows-msvc  ->  tham so=ptr,  tra ve=<2 x i64>
i686-pc-windows-msvc    ->  error: __int128 is not supported on this target
x86_64-pc-linux-gnu     ->  tham so=i64 noundef %x.coerce0, i64 noundef %x.coerce1,
                            tra ve={ i64, i64 }
i686-pc-linux-gnu       ->  error: __int128 is not supported on this target
```

Ba điểm cần nhớ:

1. **Cùng một compiler (`clang`), cùng `__int128`, hai triple 32-bit đều `error`.** Đây là lý do
   `int128`/`uint128` của Vyn (builtin, luôn có) **không thể** là kiểu "luôn dùng được": trên
   `i686` nó phải **báo lỗi rõ ràng** thay vì sinh code sai.
2. **Truyền và trả về KHÁC nhau.** MSVC: tham số qua **con trỏ**, trả về trong **2 thanh ghi**
   (`<2 x i64>`). Itanium: tham số bị **coerce** thành 2 tham số `i64`, trả về như một
   **struct** `{ i64, i64 }`. Bốn đường khác nhau cho một kiểu.
3. **`ptr` ở đây là con trỏ tới một bản sao tạm**, không phải "truyền bằng con trỏ theo ý người
   viết". Đây là **cách MSVC chọn**, không phải lựa chọn của Vyn — nếu Vyn chọn kiểu truyền khác
   thì hai bên **không khớp** dù đọc đúng bit.

> **Một lỗi phép đo đã mắc (giữ lại):** bản đầu tôi tìm `i128` trong chữ ký IR và **không thấy**
> gì, nên đọc ra `i64`/`void`. Sự thật: IR ghi i128 thành `<2 x i64>`, `{ i64, i64 }`, hoặc
> `%x.coerce0/1` — **không bao giờ** là `i128` trên `x86_64` (chỉ `i128` xuất hiện trong
> `sret(i128)` của `_BitInt`). Nếu không soi tay dòng IR thật thì bảng này **sai hoàn toàn**.

## 3. `_Float16` (qua `cnumber`) — trên **x86 là lỗi biên dịch**

```text
x86_64-pc-windows-msvc  ->  tham so=half, tra ve=half      ✅
i686-pc-windows-msvc    ->  error: _Float16 is not supported on this target
x86_64-pc-linux-gnu     ->  tham so=half, tra ve=half      ✅
i686-pc-linux-gnu       ->  error: _Float16 is not supported on this target
```

Trên x64 nó là `half` (2 B, IEEE 754 half) — **cùng biểu diễn** ở cả hai nền, chỉ khác tên kiểu
C++. Vyn có `float16` là builtin (`half`), nên qua `import cpp` nó khớp trực tiếp.

**Trên x86 thì không có** — cả MSVC và Itanium. Vì vậy `float16` của Vyn trên x86 phải **báo
lỗi ở biên C++**, không được im lặng truyền như `float`.

## 4. `_BitInt(65)` — **tạm bỏ qua**, nhưng ghi lại vì nó là bẫy tương lai

Theo quyết định: tính năng này **chưa cầm** trong ngôn ngữ hiện tại. Nhưng đo để biết nó sẽ đắt
cỡ nào:

```llvm
; MSVC x64 — kiểu bit rộng bị MANGLE VÀO TÊN LỚP
define dso_local void @"?takeB@@YAXU?$_UBitInt@$0EB@@__clang@@@Z"(ptr noundef %0)
define dso_local void @"?retB@@YAU?$_UBitInt@$0EB@@__clang@@XZ"(
    ptr dead_on_unwind noalias writable sret(i128) align 8 %agg.result)
```

Nghĩa là: `_BitInt` không phải kiểu số nguyên thông thường ở tầng ABI mà là **một lớp do clang
sinh ra**, mang chiều rộng bit trong tên. Một Vyn hỗ trợ `_BitInt` sẽ phải sinh đúng tên lớp đó —
việc này **phải** làm cùng lúc với G9 (mangling template — bảng vàng đã có ở
[../TEMPLATE-MANGLING.md](../TEMPLATE-MANGLING.md)). Ghi ở đây để sau này không phải đo lại
từ đầu.

## 5. Phản chứng — nếu bảng trên sai thì đo ra sao

| Kết luận | Nếu **sai** thì đo ra |
|---|---|
| `long double` = `double` trên MSVC | dòng `define` sẽ có `x86_fp80` (hoặc `fp128`) thay vì `double` — đo được `double` |
| `__int128` lỗi trên 32-bit | lệnh `clang -cc1 -triple i686-…` sẽ **thành công** và in ra chữ ký; đo được `error: __int128 is not supported on this target` |
| `_Float16` lỗi trên x86 | như trên; đo được `error` ở cả hai triple 32-bit |
| Phép đo không trống | nếu **mọi** kiểu đều ra `double` thì lỗi nằm ở script, không ở kiểu. Nay `double`/`float` đối chứng ra đúng, và `__int128` ra **ba** dạng khác nhau ⇒ phép đo phân biệt được kiểu (khẳng định T4) |

## 6. Tái lập

```powershell
python theory/type_class.py     # khang dinh `type_class` trong verify.py (5/5)
```

Cần `clang++` (máy này: `D:\Cpp\Clang\bin\clang++.exe`, 21.1.6; trên WSL: `/usr/bin/clang++`).
Không cần MSVC, không cần linker — chỉ frontend + IR.

### Lỗi phép đo đã mắc (giữ lại vì tái diễn được)

1. **Hardcode đường dẫn Clang của Windows.** `CLANG = Path(r"D:\Cpp\Clang\…")` làm script chết
   `FileNotFoundError` trên WSL ⇒ khẳng định **xanh ở nhà, đỏ ở CI**. Nay `find_clang()` tra `PATH`
   trước. Đây là lỗi thứ hai thuộc loại "phép đo đúng nhưng cách chạy sai" (lỗi đầu là ba script
   `stdfn_*` clone lại 15 repo).
2. **Tìm `i128` trong IR.** IR ghi i128 thành `<2 x i64>`, `{ i64, i64 }`, hoặc `%x.coerce0/1` —
   không bao giờ là `i128` trên `x86_64`. Bản đầu đọc ra `i64`/`void` và **bảng sẽ sai hoàn toàn**
   nếu không soi tay dòng IR thật.
3. **Cắt chuỗi trước khi kiểm `.coerce`.** `sig.split("%")[0]` làm mất phần `.coerce1` ⇒ đọc ra
   `i64 noundef` thay vì `i128(coerce2)`. Nay kiểm `.coerce` **trước** khi cắt.
4. **`attrs.split()[-1]` cho kiểu trả về.** `<2 x i64>` và `{ i64, i64 }` chứa **khoảng trắng** ⇒
   chỉ lấy được `i64>`. Nay bỏ thuộc tính đã biết (`dso_local`, `noundef`, …) rồi lấy phần còn lại.
