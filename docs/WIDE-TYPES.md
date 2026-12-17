# §5 — `unique_ptr<T[]>` và bốn kiểu ký tự rộng: `wchar_t` là **2 B** trên MSVC, **4 B** trên Itanium

> **Nguồn:** [`UNWRITTEN.md`](UNWRITTEN.md) §5 — hai dòng Iris tự nhận là **nợ**.
>
> **Kết luận:** `unique_ptr<T[]>` **không** thêm byte nào (deleter là **tham số kiểu**, không phải dữ
> liệu) — nhưng `unique_ptr<void, void(*)(void*)>` **gấp đôi** vì con trỏ hàm **có** dữ liệu. Và
> `wchar_t` **không** có kích thước chung: **2 B** trên MSVC, **4 B** trên Itanium, ở **cả** x86 lẫn
> x64 trong mỗi họ. `char16_t`/`char32_t`/`char8_t` thì ổn định.
>
> Đo bằng `theory/s5_wide_types.py` (khẳng định `wide_types`, **9/9**).

## 1. `unique_ptr<T[]>` — `sizeof`/`alignof`

| Môi trường | `unique_ptr<S>` | `unique_ptr<S[]>` | `unique_ptr<void, void(*)(void*)>` |
|---|---|---|---|
| MSVC x64 | **8 / 8** | **8 / 8** | **16 / 8** |
| MSVC x86 | **4 / 4** | **4 / 4** | **8 / 4** |
| libstdc++ x64 | **8 / 8** | **8 / 8** | **16 / 8** |
| libc++ x64 | **8 / 8** | **8 / 8** | **16 / 8** |

**Bốn trên bốn môi trường**: `T` và `T[]` giống hệt nhau. `delete` vs `delete[]` **không** nằm trong
bố cục — nó là **tham số kiểu** của template.

Nhưng `void(*)(void*)` **làm** `sizeof` gấp đôi, vì con trỏ hàm **có dữ liệu** (8 B / 4 B). Đây là
phản chứng cho câu "deleter không tốn byte": đúng cho deleter **rỗng**, **sai** cho deleter có trạng
thái.

| # | Quy tắc ABI | Thuộc về |
|---|---|---|
| **S5-a** | `unique_ptr<T[]>` **cùng bố cục** với `unique_ptr<T>` ở cả bốn môi trường — một từ | ABI (bố cục) |
| **S5-b** | Deleter **rỗng** (như `default_delete`) tốn **0 B**; deleter **có trạng thái** (con trỏ hàm, lambda có capture) tốn **1 từ** | ABI (bố cục) |

## 2. Ký tự rộng — `sizeof`/`alignof`

| Kiểu | MSVC x64 | MSVC x86 | Itanium x64 | Itanium x86 |
|---|---|---|---|---|
| `wchar_t` | **2 / 2** | **2 / 2** | **4 / 4** | **4 / 4** |
| `char16_t` | 2 / 2 | 2 / 2 | 2 / 2 | 2 / 2 |
| `char32_t` | 4 / 4 | 4 / 4 | 4 / 4 | 4 / 4 |
| `char8_t` | 1 / 1 | 1 / 1 | 1 / 1 | 1 / 1 |

Hai cột Itanium x86 đo bằng `clang++ -cc1 -triple i686-pc-linux-gnu` (không cần sysroot 32-bit), nên
**đủ cả bốn nền** lần này.

**`wchar_t` là kiểu duy nhất phụ thuộc *họ* ABI, không phụ thuộc *bit-ness***. Itanium x86 = Itanium
x64 = **4 B**; MSVC x86 = MSVC x64 = **2 B**. Nếu Vyn chọn một kích thước cho cả bốn nền thì **sai ở
hai nền**, và sai **theo họ** chứ không theo kiến trúc — loại sai khó phát hiện nhất, vì kiểm trên
một nền không hé lộ gì về nền kia.

## 3. Mã mangling — **đo bằng mã thật**, không chép tài liệu

`TYPE-MAP.md` ghi `_W`/`_S`/`_U`/`_Q` — đó là **giả thuyết**. Biên dịch thật rồi đọc `nm`:

| Hàm | Mã thật | Mã kiểu |
|---|---|---|
| `f_wchar(wchar_t)` | `_Z7f_wcharw` | **`w`** |
| `f_u16(char16_t)` | `_Z5f_u16Ds` | **`Ds`** |
| `f_u32(char32_t)` | `_Z5f_u32Di` | **`Di`** |
| `f_u8(char8_t)` | `_Z4f_u8Du` | **`Du`** |
| `f_pw(wchar_t*)` | `_Z4f_pwPw` | `Pw` |
| `f_pu16(char16_t*)` | `_Z6f_pu16PDs` | `PDs` |
| `f_au16(char16_t(&)[3])` | `_Z6f_au16RA3_Ds` | `RA3_Ds` |

**Bốn chỗ tài liệu sai hoặc thiếu:**

1. `wchar_t` = **`w`**, không phải `_W`. Và nó là mã **một ký tự đặt ở cuối**, không có tiền tố.
2. `char32_t` = **`Di`**, không phải `_U`.
3. `char8_t` = **`Du`** — **không** trùng `unsigned char` (mã `h`). Đo riêng để chắc: `f_u8(char8_t)`
   = `_Z4f_u8Du`, `f_uc(unsigned char)` = `_Z4f_uch` — **khác** mã, không va chạm.
4. **Không** có `_S`/`_U`/`_Q` nào xuất hiện. Ký hiệu `_` chỉ xuất hiện trong `A3_Ds` (mã độ dài
   mảng).

| # | Quy tắc ABI | Thuộc về |
|---|---|---|
| **S5-c** | `wchar_t` mangling = **`w`** | ABI (Itanium mangling) |
| **S5-d** | `char16_t` = **`Ds`**, `char32_t` = **`Di`**, `char8_t` = **`Du`** | ABI (Itanium mangling) |
| **S5-e** | `char8_t` = `Du`, **khác** `unsigned char` = `h` — mangling **phân biệt** được | ABI (Itanium mangling) |

## 4. Phản chứng

| Kết luận | Nếu **sai** thì đo ra |
|---|---|
| `T[]` = `T` | `unique_ptr<S[]>` sẽ 12 B (thêm deleter); đo được **8** |
| deleter có trạng thái thì tốn | `unique_ptr<void, void(*)(void*)>` sẽ = 8 B; đo được **16** |
| `wchar_t` phụ thuộc **họ** | Itanium x86 sẽ = 2 B (theo bit-ness); đo được **4** |
| `char8_t` ≠ `unsigned char` | hai kiểu sẽ cùng mã; đo được **`Du`** vs **`h`** |
| mã thật ≠ tài liệu | sẽ thấy `_W`/`_S`/`_U`; đo được `w`/`Ds`/`Di`/`Du` |

## 5. Lỗi phép đo — **ba** lỗi ghép khóa, cùng một dạng

| # | Lỗi | Triệu chứng |
|---|---|---|
| 1 | Gọi `wsl` → `python3 …` không có `--linux`, nên WSL lại gọi `cmd` (không tồn tại) | `FileNotFoundError: 'cmd'` |
| 2 | Coi dict `ch` là **lồng** (`ch["msvc-x64"]["wchar_t"]`) trong khi nó **phẳng** (`ch["msvc-x64"] → {"wchar_t": …}`) | **bốn** khẳng định HỎNG **oan** trong khi bảng số đo ngay trên đã đầy đủ |
| 3 | Đòi mã `_Zw` cho `wchar_t` | mã thật là `…w` **ở cuối** — `_Z` chỉ là tiền tố tên hàm |

| 4 | Tôi **khẳng định** `char8_t` dùng chung mã `Du` với `unsigned char` **mà không đo** — chỉ suy từ chỗ thấy `Du` | đo lại: `U` = `Du`, `unsigned char` = **`h`** ⇒ **khẳng định sai**, phải sửa trang này |

Lỗi #4 là loại **tệ nhất**: tôi viết "va chạm **thật**" và in đậm, trong khi **chưa hề đo** — suy ra từ
một mã duy nhất. Nếu không tự đo lại trước khi kết thúc, trang này sẽ đẩy một **điều sai** vào đặc tả ABI.

Lỗi #2 **lặp lại họ lỗi P3** (`all()` trên rỗng) theo cách khác: **phép đo đúng, bộ đọc sai**. Điểm
mới: lần này **bảng in ra vẫn đầy đủ** và chỉ các dòng `HONG` mâu thuẫn với bảng — nên đọc **bảng**
trước, đọc `DAT/HONG` sau.

## 6. Tái lập

```powershell
python theory/s5_wide_types.py     # `wide_types` (9/9)
```

Windows dùng `cl.exe` cho phần MSVC và tự gọi WSL cho phần Itanium. Trên Linux, script chạy thẳng.

## 7. Còn lại sau trang này

§5 của [`UNWRITTEN.md`](UNWRITTEN.md) còn **một** dòng: *"`char8_t` như kiểu hạng nhất"* — dòng đó ghi
**`⛔ chưa hỗ trợ`**, và `UNWRITTEN.md` đã ghi rõ **không phải việc Iris** mà là việc Vyn (F11).
