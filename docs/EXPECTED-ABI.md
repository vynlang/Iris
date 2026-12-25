# ABI của `optional<T>` và `expected<T,E>` — MSVC và Itanium

> ## ⚠️ Trạng thái 0.7.0 — đọc trước
>
> **Bố cục "Vyn" mà trang này đề xuất (payload@0, tag sau payload) KHÔNG phải bố cục Vyn 0.7.0
> đang chạy.** Đo ngày 2026-12-25 bằng stage 1 (`theory/std8_layout.py`, 123/123, Win64 = Linux)
> và đối chiếu STL thật (`stl.cpp`/`stl2.cpp`):
>
> | Kiểu | Vyn 0.7.0 | C++ (`std::`, MSVC + libstdc++) | Bitcast? |
> |---|---|---|---|
> | `optional<int32>` | **8 / 4** `{i1@0, i32@4}` | 8 / 4 `{payload@0, tag@4}` (bytes `0700000001000000`) | **không** |
> | `optional<int64>` | **16 / 8** `{i1@0, i64@8}` | 16 / 8 `{payload@0, tag@8}` | **không** |
> | `expected<int32,int32>` | **12 / 4** `{i1@0, i32@4, i32@8}` | 8 / 4 `{union@0, tag@4}` (Linux byte 5 padding rác) | **không** |
> | `expected<int64,int32>` | **24 / 8** `{i1@0, i64@8, i32@16}` | 16 / 8 `{payload@0, tag@8}` | **không** |
>
> - Vyn đặt `hasValue` **ở đầu** (offset 0), payload sau; C++ đặt payload ở 0, tag **ở cuối**.
>   Vyn không dùng union nên `expected<int,int>` 12 B vs 8 B (và 24 vs 16).
> - Calling convention (đo asm, `STD8-ABI.md` §4): Vyn trả `optional` bằng `%al`+`%edx`,
>   `expected` bằng `%al`+`%edx`+`%ecx`; C++ Win trả `sret %rcx` (kể cả 8 B), Linux 8 B gói `%rax`,
>   16 B `%rax`+`%rdx`. **Lệch** ở cả hai nền.
> - **Quyết định:** không bitcast; nếu buộc qua biên theo giá trị thì dùng **thunk** (đổi thứ tự
>   trường + tag-last), chờ G4. Tên `optional`/`expected` giữ nguyên, không hứa bitcast.
> - Bug `sizeof` phụ thuộc thứ tự import (S-F1) không đụng các kiểu này (không chứa `Arena`).
>
> Phần còn lại của trang giữ nguyên làm **số đo C++** và **cơ sở lịch sử** của đề xuất — đọc mọi
> bảng "Vyn" bên dưới như *đề xuất cũ*, không phải mã 0.7.0. Nguồn chân lý hiện tại:
> [stdlib/STD8-ABI.md](stdlib/STD8-ABI.md) và [stdlib/FINDINGS-v0.7.0.md](stdlib/FINDINGS-v0.7.0.md).

> **Trạng thái: đặc tả đề nghị, đã đo trên 3 trong 4 nền.** Bố cục khớp **từng byte** giữa MSVC STL
> và libstdc++; calling convention **khác nhau ở ba chỗ** (§4), trong đó chỗ nguy hiểm nhất là
> **trả về của object 8 B** — nó lệch vì hai ABI dùng hai vị từ phân loại khác nhau (§5), và nếu
> bỏ qua thì lời gọi biên sai **im lặng**, không lỗi biên dịch, không lỗi link.
>
> Đo bằng `theory/expected_layout.py` — claim `expected`, **15/15**, chạy trên cả Windows và Linux.
> Kiểu này đứng trước `function<Sig>`/`variant` vì **mô hình lỗi đã ban hành dựa trên nó**
> ([ERROR-MODEL.md](ERROR-MODEL.md), [SEXP-MODEL.md](SEXP-MODEL.md)).

## 0. Chốt trước, giải thích sau

| # | Quyết định (đề xuất cũ) | Căn cứ / trạng thái 0.7.0 |
|---|---|---|
| 1 | ~~Vyn có **một** bố cục cho `optional<T>` và `expected<T,E>`, dùng chung cả bốn nền — payload@0, tag byte ngay sau payload~~ | ❌ **0.7.0 làm ngược:** `{hasValue@0, value, error}`, tag **ở đầu**, không union. C++ mới là payload@0, tag cuối. Đo được **giống nhau** giữa MSVC và libstdc++ là bố cục **C++**, không phải Vyn |
| 2 | ~~**Được bitcast** sang `std::optional`/`std::expected` khi `T`/`E` trivial và §7 xanh~~ | ❌ **không bitcast** cho Vyn 0.7.0 (lệch layout + calling convention); nếu bắt buộc qua biên: thunk |
| 3 | Ngoài điều kiện đó: **chuyển bằng hàm** ở biên, không bitcast | giữ — §8 |
| 4 | Vyn phải phát `optional`/`expected` là kiểu **trivially copyable NHƯNG có default ctor do người dùng** | cơ sở lịch sử của §5; Vyn 0.7.0 có `hasValue` tường minh, không bitcast nên điều kiện này không còn là cổng ABI |
| 5 | Tên kiểu của Vyn là **`optional<T>` / `expected<T,E>`** (bỏ tiền tố `std::`) | giữ tên; **không** đi kèm lời hứa bitcast |

Điều **không** được suy ra từ tài liệu này: "giống `sizeof` thì bitcast được". Giống `sizeof` là
điều kiện **cần**, không phải điều kiện **đủ** — §5 và §7 nói phần còn lại. Với Vyn 0.7.0 thì
ngay cả điều kiện cần cũng **không** đạt: `optional<int>` cùng `sizeof` 8 nhưng tag và payload
ngược chỗ (`{i1@0, i32@4}` vs `{payload@0, tag@4}`), `expected<int,int>` lệch 12 vs 8.

## 1. Phạm vi và cách đo

Đo trên bốn tổ hợp; **ba tổ hợp đo được, một tổ hợp không**:

| Nền | STL | Công cụ | Đo được |
|---|---|---|---|
| MSVC x64 | MSVC STL 14.51 | `cl.exe` 19.51 **và** `clang++ 21` (đối chiếu chéo) | ✅ |
| MSVC x86 | MSVC STL 14.51 | `cl.exe` 19.51 (`vcvars32`) **và** `clang++ --target=i686-pc-windows-msvc` | ✅ |
| Itanium x64 | libstdc++ 12 | `g++ 12.2.0` **và** `clang++ 21.1.8` | ✅ |
| Itanium x86 | libstdc++ 12 | — | ❌ **chưa đo**: máy này không có header 32-bit (`g++-multilib` chưa cài). Không suy diễn từ x64 |

Phép đo gồm ba nhóm độc lập: **Z** bố cục (đọc byte của object ở hai trạng thái, không đọc header),
**M** mangling (đọc symbol thật trong IR), **C** calling convention (đọc thuộc tính tham số trong IR,
rồi xác nhận lại bằng assembly của `cl.exe`/`g++` — không chỉ tin clang).

## 2. Bố cục

### 2.1 Quy tắc (normative)

```
optional<T>      :  [ union U ][ tag: 1 byte ]  + padding tới alignof(U)
expected<T,E>    :  [ union U ][ tag: 1 byte ]  + padding tới alignof(U)
expected<void,E> :  [ union U ][ tag: 1 byte ]  + padding tới alignof(U)     (U chỉ còn E)

U = kiểu union của { T } (optional) hoặc { T, E } (expected)
    với expected<void,E>, U = { E }

alignof(kết quả) = alignof(U)
sizeof(kết quả)  = round_up(sizeof(U) + 1, alignof(U))
offset(tag)      = sizeof(U)          ← ngay sau payload, không căn chỉnh
```

Tag là **một byte**, nằm ở offset `sizeof(U)` — **không** căn chỉnh theo `alignof(U)`. Đó là lý do
`optional<int>` có `sizeof = 8` (4 payload + 1 tag + 3 padding) chứ không phải 5.

### 2.2 Đo được (giống hệt nhau trên MSVC STL và libstdc++)

| Kiểu | `U` | tag | `sizeof` | `alignof` |
|---|---|---|---|---|
| `optional<int>` | 4 | @4 | **8** | 4 |
| `optional<P3>` (`{int; char;}`, 8 B) | 8 | @8 | **12** | 4 |
| `optional<T12>` (`{int;int;int;}`, 12 B) | 12 | @12 | **16** | 4 |
| `optional<Big16>` (16 B) | 16 | @16 | **24** | 8 |
| `expected<int,int>` | 4 | @4 | **8** | 4 |
| `expected<Big16,int>` | 16 | @16 | **24** | 8 |
| `expected<int,Big16>` (E **lớn hơn** T) | 16 | @16 | **24** | 8 |
| `expected<void,int>` | 4 | @4 | **8** | 4 |

Ba dòng đáng chú ý:

- `optional<P3>` = **12 B** — công thức đúng cả khi `T` đã có padding nội bộ;
- `expected<int,Big16>` = **24 B**, `E` ở offset 0 — kích thước union là `max(sizeof T, sizeof E)`,
  **không** phải `sizeof T`;
- `expected<void,int>` = **8 B**, chỉ có `E`; trạng thái "có value" là tag = 1 với 4 byte payload
  **không xác định** (đo được: MSVC để `f6 7f 00 00`, libstdc++ để `00 00 00 00` — **không** được
  đọc, và **không** được so sánh bằng `memcmp` khi có value).

Hai hiện thực STL độc lập chọn **cùng một bố cục** cho cả 8 trường hợp. Đó là lý do bố cục Vyn
không phải "chép của MSVC" mà là **bố cục rẻ nhất** tình cờ trùng cả hai.

### 2.3 Vì sao không tự nghĩ ra bố cục khác

Bố cục trên là kết quả tất yếu của bốn ràng buộc: payload phải ở offset 0 (để bitcast/không copy),
tag phải ngoài payload (để `T` không bị "mượn" một giá trị làm cờ), tag 1 byte (để không tốn word),
và tag ngay sau payload (để không có lỗ hổng). Muốn khác thì phải thêm word hoặc phá `T` — cả hai
đều tệ hơn.

## 3. Tag: ngữ nghĩa và bất biến

| Giá trị tag | `optional<T>` | `expected<T,E>` / `expected<void,E>` |
|---|---|---|
| `1` | có giá trị; `T` hợp lệ ở offset 0 | có value; `T` hợp lệ ở offset 0 |
| `0` | rỗng; payload **không xác định** | có error; `E` hợp lệ ở offset 0 |

Đo được trên cả hai nền: `1` = value, `0` = rỗng/error — **cùng chiều** ở `optional` và `expected`,
nên một hàm kiểm tag dùng chung được cho cả hai.

Bất biến bắt buộc:

1. Mọi byte khác tag và payload là **padding không xác định** — không được copy bằng `memcmp`
   để so sánh, không được ghi ra đĩa rồi đọc lại như thể ổn định.
2. Khi tag = 1 và `T` là `void` (`expected<void,E>`), vùng 4 byte đầu **không xác định** — không đọc.
3. Tag của một object hợp lệ **không bao giờ** mang giá trị khác 0/1. Byte nào khác 0 và khác 1 là
   object hỏng, không phải "phiên bản mới".

## 4. Calling convention — chỗ hai nền **khác nhau**

Đây là phần quan trọng nhất của tài liệu, và là phần một bảng `sizeof` không nói được.

### 4.1 Bảng đo được

| Kiểu | `sizeof` | MSVC x64 (tham số) | Itanium x64 (tham số) | MSVC x64 (trả về) | Itanium x64 (trả về) |
|---|---|---|---|---|---|
| `optional<int>` | 8 | **thanh ghi** (`i64`, RCX) | **thanh ghi** (`i64`, RDI) | **bộ nhớ** (hidden ptr) | **RAX** |
| `expected<int,int>` | 8 | **thanh ghi** | **thanh ghi** | **bộ nhớ** | **RAX** |
| `optional<T12>` | 16 | **bộ nhớ** (ptr) | **2 thanh ghi** (RDI:RSI) | **bộ nhớ** | **RAX:RDX** |
| `optional<Big16>` | 24 | **bộ nhớ** (ptr) | **bộ nhớ** (`byval`) | **bộ nhớ** | **bộ nhớ** |
| `expected<void,int>` | 8 | **thanh ghi** | **thanh ghi** | **bộ nhớ** | **RAX** |

Ba điểm lệch:

1. **Trả về 8 B**: MSVC dùng **hidden pointer**, Itanium dùng **RAX**. Cùng bố cục, cùng `sizeof`,
   **khác convention**.
2. **16 B**: MSVC chuyển qua **bộ nhớ**, Itanium qua **2 thanh ghi**.
3. **24 B**: cả hai qua bộ nhớ, nhưng MSVC dùng con trỏ thường, Itanium dùng `byval` (callee được
   sửa bản sao của mình).

Với object 8 B, vị trí tag **trong thanh ghi** là byte 4 (bit 32..39): `cl.exe` sinh
`mov rdx, rcx / shr rdx, 32 / test dl, dl`, `g++` sinh `mov rdi, rax / shr $32, rax / testb %al, %al`.
Tức upstream **không** che payload — nhưng cũng **không** hứa thứ tự này; nó là hệ quả của bố cục §2.

### 4.2 MSVC x86 (đo được)

| | Kết quả |
|---|---|
| Tham số | **luôn** trên stack, by value (`byval` trong IR) |
| Trả về | **luôn** hidden pointer (`sret`), kể cả 8 B |
| Tag | byte ở offset 4, xác nhận bằng asm: `cmp BYTE PTR _x$[esp], al` |

### 4.3 Itanium x86

**Chưa đo.** Không có header libstdc++ 32-bit trên máy này. Đừng suy ra từ x64: Itanium x86 dùng
**luôn** `sret` cho kiểu lớp (khác x64), nhưng đó là điều *phải đo*, không phải điều *được suy ra*.

## 5. Phân loại kiểu — chỗ dễ sai nhất

Bố cục giống nhau **không** làm hai ABI truyền tham số giống nhau. Chúng dùng **hai vị từ khác
nhau**, và `optional`/`expected` nằm đúng khe giữa hai vị từ đó.

### 5.1 Đo được: bốn kiểu, ba hành vi

| Kiểu (8 B) | trivially copyable | default ctor người dùng | MSVC tham số | MSVC trả về | Itanium tham số | Itanium trả về |
|---|---|---|---|---|---|---|
| `struct S8 {int;int;}` | ✅ | ❌ | thanh ghi | **RAX** | thanh ghi | **RAX** |
| `struct NC8 {NC8(); NC8(const NC8&); int;int;}` | ❌ | ✅ | bộ nhớ | **sret** | bộ nhớ | **sret** |
| `struct UD {UD() {} int;int;}` | ✅ | ✅ | thanh ghi | **sret** | thanh ghi | **RAX** |
| `std::optional<int>` / `expected<int,int>` | ✅ | ✅ | thanh ghi | **sret** | thanh ghi | **RAX** |

Hai dòng cuối **giống hệt nhau**, và đó là cả câu chuyện.

### 5.2 Hai vị từ

- **Itanium** phân loại theo **trivial-copyable** (và kích thước): `UD` và `optional<int>` đều
  trivial-copyable ⇒ cả hai đi RAX. `NC8` không ⇒ bộ nhớ.
- **MSVC** phân loại **trả về** theo **POD** (trivially copyable **và** không có ctor/dtor nào do
  người dùng định nghĩa): `UD` có default ctor ⇒ **sret**; `S8` không ⇒ RAX.
  Phân loại **tham số** thì vẫn theo trivial-copyable ⇒ `UD` vào thanh ghi.

⇒ **Lệch ở đúng một ô: trả về của kiểu "trivially copyable + có default ctor người dùng".**
Đó chính xác là hình dạng của `std::optional` và `std::expected`. Cùng 8 B, cùng bố cục, cùng
tham số thanh ghi — **khác chỗ trả về**.

### 5.3 Hệ quả bắt buộc cho `ivyc`

Vyn phải phát một kiểu có **đồng thời** hai tính chất:

| Nếu Vyn phát | Itanium | MSVC |
|---|---|---|
| aggregate trivial (như `S8`) | ✅ đúng (RAX) | ❌ **sai**: Vyn trả RAX, C++ mong `sret` |
| lớp không trivial-copy (như `NC8`) | ❌ **sai**: Vyn chuyển bằng tham chiếu | ✅ đúng (sret) — nhưng vô tình |
| **trivially copyable + default ctor người dùng** (như `UD`) | ✅ đúng | ✅ đúng |

Chỉ dòng thứ ba đúng trên **cả hai** nền. Nghĩa là bảng phân loại của [HANDOFF-G2-G4.md](HANDOFF-G2-G4.md)
cần **hai cờ riêng** cho `optional`/`expected`, không phải một:

- `trivially_copyable = true` → Itanium dùng thanh ghi, và copy được bằng `memcpy`;
- `has_user_ctor = true` → MSVC dùng `sret` khi trả về.

Kiểu nào chỉ có một trong hai cờ sẽ hỏng ở một nền, **không có lỗi biên dịch và không có lỗi link**.

## 6. Mangling

### 6.1 Đo được (symbol thật)

| Khai báo | MSVC | Itanium |
|---|---|---|
| `int take_opt_i(std::optional<int>)` | `?take_opt_i@@YAHV?$optional@H@std@@@Z` | `_Z10take_opt_iSt8optionalIiE` |
| `int take_exp_ii(std::expected<int,int>)` | `?take_exp_ii@@YAHV?$expected@HH@std@@@Z` | `_Z11take_exp_iiSt8expectedIiiE` |
| `int take_exp_v(std::expected<void,int>)` | `?take_exp_v@@YAHV?$expected@XH@std@@@Z` | `_Z10take_exp_vSt8expectedIviE` |
| `std::optional<int> make_opt_i()` | `?make_opt_i@@YA?AV?$optional@H@std@@XZ` | `_Z10make_opt_iv` |

Điểm phải nhớ:

1. `void` trong template: **`X`** (MSVC) / **`v`** (Itanium) — `?$expected@XH@std@@` ↔ `St8expectedIviE`.
2. `expected<void,int>` **không** dùng chung symbol với `expected<int,int>` — hai đối tượng khác nhau.
3. **MSVC mã hoá kiểu trả về trong symbol, Itanium thì không.** `std::optional<int> f()` và
   `int f()` cho **cùng** `_Z1fv` trên Linux ⇒ đổi kiểu trả về là **link thành công** và hỏng lúc
   chạy trên Linux, nhưng là lỗi link trên Windows. Đây là lý do phải có fixture đối chiếu symbol,
   không chỉ kiểm giá trị.
4. Tên của Vyn là `vyn::optional<T>`/`vyn::expected<T,E>` — **khác namespace**, nên không đụng
   `std::` khi cùng tồn tại trong một binary.

### 6.2 Chưa đo

- `expected<T&>` (nếu Vyn cho phép) — chưa có trong STL, không có gì để đối chiếu.
- `optional<T>` với `T` là con trỏ thành viên, hoặc `T` là chính `expected<...>` lồng nhau.
- Mangling khi `T` là kiểu Vyn không có tương đương C++ — theo định nghĩa không qua biên được.

## 7. Điều kiện được bitcast (normative)

Bitcast `vyn::optional<T>` ↔ `std::optional<T>` chỉ được phép khi **cả sáu** điều kiện xanh:

| # | Điều kiện | Vì sao |
|---|---|---|
| B1 | `T` (và `E`) **trivially copyable** *và* **trivially destructible** | không trivial ⇒ Itanium chuyển sang tham chiếu ẩn, và không được bỏ qua ctor/dtor |
| B2 | `sizeof`, `alignof` khớp | lệch ⇒ sai bố cục khi mảng hoặc khi truyền |
| B3 | offset payload = 0 và offset tag = `sizeof(T)` khớp | lệch ⇒ đọc nhầm byte |
| B4 | quy ước tag khớp (`1` = value, `0` = rỗng/error) | lệch ⇒ đảo nghĩa "thành công/thất bại" **im lặng** |
| B5 | object chỉ được **truyền/nhận by value**, không gọi method của `std` trên nó, không lưu vào `std` container | method của `std` giả định bất biến nội bộ của nó |
| B6 | cùng **một** phiên bản STL của cùng target; fixture xanh | MSVC STL đổi bố cục giữa các toolset là chuyện có thật |

B1–B4 kiểm được **ngay trong mã**, không cần tin tài liệu (**lưu ý 0.7.0:** `vyn_optional` dưới
đây là bố cục **đề xuất cũ**; Vyn 0.7.0 là `{bool hasValue; T value;}` — đo `optional<int>` 8/4
`{i1@0, i32@4}`, nên `static_assert` với mẫu này sẽ **đỏ** trên 0.7.0; giữ lại làm đối chứng):

```cpp
// fixture cho một cặp (T, E) cụ thể — phải biên dịch được trên CẢ HAI nền
#include <optional>
#include <expected>
#include <type_traits>

template <class T>
struct vyn_optional {          // ĐỀ XUẤT CŨ: payload @0, tag 1 byte @sizeof(T)
    T          value;
    unsigned char has_value;
};

template <class T>
constexpr bool bitcast_ok() {
    static_assert(std::is_trivially_copyable_v<T>);
    static_assert(std::is_trivially_destructible_v<T>);
    static_assert(sizeof(vyn_optional<T>) == sizeof(std::optional<T>));
    static_assert(alignof(vyn_optional<T>) == alignof(std::optional<T>));
    static_assert(offsetof(vyn_optional<T>, value) == 0);
    static_assert(offsetof(vyn_optional<T>, has_value) == sizeof(T));
    return true;
}
static_assert(bitcast_ok<int>());
```

B5 **không** kiểm được bằng `static_assert` — nó là luật viết mã, phải ghi trong review checklist.
B6 là việc của `verify.py`, không phải của trình biên dịch.

## 8. Khi không bitcast được: đường chuyển

Bốn trường hợp, và cách xử lý **khác nhau** — đừng gộp:

| Tình huống | Cách làm | Chi phí |
|---|---|---|
| **Vyn 0.7.0 (mọi `T`,`E`)** | layout `{hasValue, value, error}` lệch C++ + calling convention lệch ⇒ **thunk** `hasValue`/payload ↔ `tag`/payload + sret nếu cần; **không bitcast** | 1 lời gọi mỗi chiều |
| `T`/`E` trivial, B1–B6 xanh (chỉ khi Vyn đổi về bố cục đề xuất) | **bitcast**, không sinh mã | 0 |
| `T`/`E` không trivial, **cùng ngữ nghĩa** | hàm chuyển: construct `std` từ `vyn` (gọi ctor), destruct đúng thứ tự | 1 lời gọi + ctor/dtor mỗi chiều |
| Bố cục lệch (STL đổi, hoặc `T` lạ) | hàm chuyển theo từng field, **không** `memcpy` | 1 lời gọi + copy |
| `expected<void,E>` | chuyển tag + `E`; **không** chuyển 4 byte không xác định | 1 lời gọi |

Với mô hình lỗi: shim ở biên ([EXCEPTION-POLICY.md](EXCEPTION-POLICY.md)) trả `expected`, nên nếu
B1–B6 xanh thì phần chuyển **biến mất**; nếu không, shim cộng thêm một lời gọi cho mỗi chiều.
Đó là lý do [SEXP-MODEL.md](SEXP-MODEL.md) §4 là **cận trên** của chi phí biên.

## 9. Điều cấm

1. **Không** `memcmp` hai object để so sánh — padding và payload-khi-rỗng không xác định (§3.1).
2. **Không** đọc payload khi tag = 0, và **không** đọc 4 byte đầu của `expected<void,E>` khi tag = 1.
3. **Không** suy ra "bitcast được" từ `sizeof` — §5 đưa ra phản ví dụ đúng 8 B.
4. **Không** giả định "8 B thì trả về trong thanh ghi" trên MSVC — `std::optional<int>` không.
5. **Không** copy object qua `memcpy` khi `T` không trivial — mất ctor/dtor, hỏng dần.
6. **Không** hứa ABI ổn định qua phiên bản STL mà không chạy lại fixture.
7. **Không** trích số của tài liệu này cho Itanium x86 — chưa đo.

## 10. Fixture phải thêm trước khi đổi trạng thái thành "chốt"

1. `abi_fixtures.py`: `optional<int>`, `expected<int,int>` — **cả hai nền** (Windows + Linux),
   đạt **30/30** trước khi chốt.
2. `static_assert` §7 cho `(int,int)`, `(Big16,int)`, `(int,Big16)`, `(void,int)`.
3. Fixture **phân loại**: một hàm C++ trả `std::optional<int>` được Vyn gọi, và một hàm Vyn trả
   `expected<int,int>` được C++ gọi — trên MSVC, cả hai chiều phải dùng hidden pointer.
4. Fixture **symbol**: đối chiếu `?$optional@H@std@@` / `St8optionalIiE` với symbol Vyn sinh ra.
5. Chạy lần lượt với `_ITERATOR_DEBUG_LEVEL=0` và `=2` — MSVC STL đổi bố cục theo macro này ở
   *một số* kiểu; nếu `optional`/`expected` đổi thì phải ghi thành ràng buộc build.

## 11. Chưa đo — không được giả vờ

| Việc | Vì sao |
|---|---|
| **Itanium x86** (cả bố cục lẫn convention) | không có header 32-bit trên máy này; x86 có thể dùng `sret` luôn |
| **`T`/`E` không trivial** qua biên | bitcast **chắc chắn** sai; cần V2 + move ctor (G-a…G-c) |
| **libc++** (macOS) | nền thứ ba; đừng hứa "mọi STL" |
| `std::optional<T&>`, `expected<T&>` | chưa tồn tại trong STL |
| `_ITERATOR_DEBUG_LEVEL` ảnh hưởng thế nào | chưa kiểm; là điều kiện build, không phải chi tiết |
| Code size của `optional`/`expected` so với encoding thủ công | câu hỏi "có đáng dùng không", khác câu hỏi ABI |
| Thuế theo tầng sau khi bitcast | `SEXP-MODEL.md` §4 đo **trước** bitcast; cần đo lại |

## 12. Việc tiếp theo

Sau kiểu này: **`function<Sig>` / callback** — nhưng nó là **cơ chế** (SBO thật 48 B MSVC x64 / 32 B x86,
con trỏ thành viên, ai sở hữu `env`), không chỉ là kiểu, nên phải làm sau khi chính sách "con trỏ
hàm & con trỏ thành viên" ([DESIGN-BACKLOG.md](DESIGN-BACKLOG.md) §2) xong.

**Đã đo xong phần bit:** con trỏ hàm/PMF (tính năng ngôn ngữ) ở
[windows/CLASS-LAYOUT.md](windows/CLASS-LAYOUT.md) + [linux/CLASS-LAYOUT.md](linux/CLASS-LAYOUT.md)
(claim `callable`), và `std::function` (kiểu STL) ở [stdlib/FUNCTION-ABI.md](stdlib/FUNCTION-ABI.md) (claim `std_function`).
Hai con số của dòng trên cần sửa: SBO **thật** là 48 B (x64) / 32 B (x86) — 64/40 B là *cả object*;
và `std::function` là **64/40/32 B** ở ba nền nên **không** bitcast được. Thêm nữa, con trỏ thành
viên **không phải một con trỏ** (8 B đơn kế thừa → 16 B đa kế thừa trên MSVC; **luôn 16 B** trên
Itanium), nên "cặp `{fn, env}` hai từ" chỉ đúng cho con trỏ hàm trần.
