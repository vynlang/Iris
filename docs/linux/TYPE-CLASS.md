# Phân loại kiểu "lạ" ở biên — Itanium (Linux/ELF)

> **Vì sao tài liệu riêng cho từng nền tảng:** `long double` là **tính năng ngôn ngữ**, không phải
> kiểu STL — mỗi nền tự chọn cách xuất ABI. Cùng lý do với
> [`CLASS-LAYOUT.md`](CLASS-LAYOUT.md) và `TYPE-MAP.md`. Bản MSVC:
> [`../windows/TYPE-CLASS.md`](../windows/TYPE-CLASS.md).
>
> Đo bằng `theory/type_class.py` (khẳng định `type_class`, 5/5 hai nền). Dùng
> `clang++ -cc1 -triple <nền> -emit-llvm`, chỉ frontend + IR.

## 0. Bảng chốt — Itanium

| Kiểu | Truyền tham số | Trả về | x64 | x86 | Nguồn ở Vyn |
|---|---|---|---|---|---|
| `long double` | **`x86_fp80`** (16 B bộ nhớ, 80 bit) | `x86_fp80` | ✅ | ✅ | `#pragma vyn cnumber` |
| `__int128` | **coerce 2 × `i64`** | **struct** `{ i64, i64 }` | ✅ | ❌ **lỗi biên dịch** | `int128` (builtin) |
| `_Float16` | `half` | `half` | ✅ | ❌ **lỗi biên dịch** | `float16` (builtin) |
| `_BitInt(65)` | coerce 2 × `i64` / `byval` | struct | đo được | đo được | — **tạm bỏ qua** |

## 1. `long double` — đây **khác hẳn MSVC**

```llvm
; Itanium x64 (Linux)
define dso_local void @_Z7takeTlde(x86_fp80 noundef %x)
define dso_local noundef x86_fp80 @_Z6retTldv()
```

```llvm
; MSVC x64, cùng kiểu, cùng máy
define dso_local void @"?takeTld@@YAXO@Z"(double noundef %x)
```

⇒ `long double` trên Itanium là **`x86_fp80`** (80 bit, 16 B bộ nhớ, căn chỉnh 16 trên x64 —
căn chỉnh **4** trên x86), trên MSVC là **`double`**. Một tài liệu chung sẽ sai một trong hai.

Quy ước truyền `x86_fp80` trên Itanium: **giống `long double` của SysV x86-64** — tham số đi qua
**stack** (memory), không qua xmm; trả về trong **`st(0)`** của x87. Đó là lý do nó không nằm
trong nhóm "kieu don gian" dù chỉ là số thực.

Hệ quả cho Vyn: qua `#pragma vyn cnumber`, `long double` cần **đường truyền riêng** trên Linux,
và **không** cần gì đặc biệt trên Windows. Nếu Vyn chỉ có một đường truyền cho mọi số thực thì
một trong hai nền sẽ hỏng **im lặng** (C++ nhận `double` nơi nó mong `x86_fp80`).

## 2. `__int128` — 32-bit **báo lỗi**, không phải "một phần"

```text
x86_64-pc-linux-gnu  ->  tham so=i64 noundef %x.coerce0, i64 noundef %x.coerce1
                         tra ve={ i64, i64 }
i686-pc-linux-gnu    ->  error: __int128 is not supported on this target
```

Ba điểm:

1. **Lỗi, không suy giảm.** Cùng `clang`, `_triple i686` → `error`. Nên `int128` của Vyn phải
   **fail** trên 32-bit chứ không sinh code.
2. **Hai cơ chế coerce khác nhau trên cùng một nền.** Tham số: **2 tham số `i64` rời**
   (`%x.coerce0/1`). Trả về: **một struct** `{ i64, i64 }` trong **2 thanh ghi**. Không phải
   "một quy tắc cho i128".
3. **Khác MSVC.** MSVC: tham số qua **con trỏ**, trả về `<2 x i64>`. Itanium: tham số **coerce**,
   trả về **struct**. Bốn đường, hai nền, một kiểu.

> **Lỗi phép đo đã mắc:** bản đầu tìm `i128` trong IR và không thấy → đọc ra `i64`/`void`.
> Sự thật: IR ghi i128 thành `{ i64, i64 }` hoặc `%x.coerce0` — **không bao giờ** là `i128`
> trên `x86_64`. Nếu không soi tay dòng IR thật thì bảng này **sai hoàn toàn**.

## 3. `_Float16` (qua `cnumber`) — x86 **báo lỗi**

```text
x86_64-pc-linux-gnu  ->  tham so=half, tra ve=half   ✅
i686-pc-linux-gnu    ->  error: _Float16 is not supported on this target
```

Trên x64: `half` 2 B — **cùng biểu diễn với MSVC**, chỉ khác tên kiểu C++. Vyn có `float16`
là builtin (`half`) nên qua `import cpp` khớp trực tiếp. Trên x86: **không có**, cả hai nền.

## 4. `_BitInt(65)` — **tạm bỏ qua**, ghi lại để khỏi đo lại

```llvm
; Itanium x64
define dso_local void @_Z5takeBDU65_(i64 noundef %x.coerce0, i64 noundef %x.coerce1)
define dso_local noundef { i64, i64 } @_Z4retBv()
; >= 128 bit thi doi sang byval:
define dso_local void @_Z5takeCDU130_(ptr noundef byval([24 x i8]) align 8 %0)
```

Trên Itanium, `_BitInt` mang chiều rộng trong **tên mangled** (`DU65_`, `DU130_`) và chuyển sang
`byval` khi lớn hơn thanh ghi. Trên MSVC nó là **một lớp giả** trong tên
(`?$_UBitInt@$0EB@@__clang@@`). Cả hai đều đòi **mangling** đúng — tức là phải làm cùng G9
([../TEMPLATE-MANGLING.md](../TEMPLATE-MANGLING.md)).
Ghi lại để lần sau không phải dò lại.

## 5. Phản chứng

| Kết luận | Nếu **sai** thì đo ra |
|---|---|
| `long double` = `x86_fp80` trên Itanium | dòng `define` sẽ ra `double` hoặc `fp128`; đo được `x86_fp80` ở **cả** x64 và x86 |
| `__int128` lỗi trên 32-bit | `clang -cc1 -triple i686-…` sẽ thành công; đo được `error: __int128 is not supported` |
| `_Float16` lỗi trên x86 | như trên; đo được `error` cả hai nền |
| Phép đo phân biệt được kiểu | `double`/`float` đối chứng ra đúng tên, và `__int128` ra **ba** dạng (`ptr`/coerce/struct) ⇒ không phải "mọi thứ đều `double`" (khẳng định T4) |

## 6. Tái lập

```bash
python3 theory/type_class.py     # khang dinh `type_class`, 5/5
```

Cần `clang++`. Script chạy độc lập nền: nó đo **cả bốn triple** bằng một `clang` duy nhất
(`-cc1 -triple`), nên một lần chạy cho ra cả bảng Windows và Linux — không phải chạy hai lần.
