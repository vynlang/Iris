# ABI của `optional<T>` / `expected<T,E>` — kiểu tiếp theo

> **Trạng thái: đo xong bố cục, đề nghị chốt có điều kiện.** Đây là kiểu tiếp theo sau
> `string`/`vector`/`span`/`unique_ptr` vì **mô hình lỗi đang đứng trên nó**: `shim` ở biên trả
> `sexpected`, `try` lan truyền trên nó, và `SEXP-MODEL.md` đo được thuế theo tầng của nó. Không
> có bố cục thì mọi kết luận về lỗi chỉ là một nửa.
>
> Đo bằng `theory/expected_layout.py` — claim `expected` (5/5), cả Windows và Linux.

## 1. Vì sao kiểu này, không phải kiểu khác

Ba dòng trong [DESIGN-BACKLOG.md](DESIGN-BACKLOG.md) §1 đang mở; `optional`/`expected` là dòng
duy nhất **chặn một quyết định đã ban hành** (chính sách lỗi), và đang có **hai câu mâu thuẫn**:

- O6 (Olympia) đòi bố cục khớp C++ để bitcast;
- `OWNERSHIP-ABI.md` §7 lại ghi "không bitcast".

Đó không phải bất đồng quan điểm — đó là **thiếu số đo**. Tài liệu này đo trước, rồi mới chọn.

`function<Sig>` và `variant` cũng mở, nhưng không chặn quyết định nào đã có; `unique_ptr<T[]>`
chỉ là biến thể của một kiểu đã chốt. `optional`/`expected` đứng trước vì **mọi API có thể lỗi**
đều đi qua nó.

## 2. Đo được gì

Cùng một chương trình, biên dịch bằng clang++ 21 trên hai target; đọc byte của object ở hai trạng
thái (có giá trị / rỗng-lỗi), không dựa vào header.

### 2.1 Windows x64 (MSVC STL, `cl.exe` 19.51)

| Kiểu | `sizeof` | `alignof` | payload | tag | quy ước |
|---|---|---|---|---|---|
| `optional<int>` | 8 | 4 | @0 (4 B) | @4 | 1 = có, 0 = rỗng |
| `optional<Big>` (16 B) | 24 | 8 | @0 (16 B) | @16 | 1 = có, 0 = rỗng |
| `expected<int,int>` | 8 | 4 | @0 (4 B) | @4 | 1 = value, 0 = error |
| `expected<Big,int>` | 24 | 8 | @0 (16 B) | @16 | 1 = value, 0 = error |

### 2.2 Linux x86_64 (libstdc++ 12, Itanium)

**Giống hệt bảng trên**, từng byte một. Đây là kết quả đáng chú ý: hai hiện thực STL độc lập
(MSVC STL và libstdc++) chọn **cùng một bố cục** cho hai kiểu này khi `T`/`E` trivial.

### 2.3 Hình dạng tổng quát (đo được, không suy diễn)

```
optional<T>:   [ payload T ][ bool has_value ]   + padding
expected<T,E>: [ union { T value; E error; } ][ bool has_value ] + padding

tag  = 1  →  optional có giá trị / expected có value
tag  = 0  →  optional rỗng      / expected có error
```

`sizeof` = `round_up(max(sizeof T, sizeof E) + 1, alignof)`, tag nằm **ngay sau payload**.
Đúng với `int` (8 B) và `Big` 16 B (24 B) trên cả hai nền; **chưa** đo `T` có padding, `E` lớn
hơn `T`, hay `expected<void,E>`.

## 3. Đề nghị: một bố cục, hai đường

### 3.1 Bố cục của Vyn

`optional<T>` và `expected<T,E>` của Vyn dùng **đúng** hình dạng §2.3 — không phải vì "C++ làm
thế", mà vì nó là bố cục rẻ nhất (payload ở offset 0, tag 1 byte, không thêm word) và đã khớp
trên hai nền.

### 3.2 Khi nào được bitcast

Bitcast sang `std::optional<T>` / `std::expected<T,E>` **chỉ khi cả bốn**:

1. `T` và `E` **trivially copyable + trivially destructible**;
2. `sizeof`, `alignof`, offset payload và offset tag khớp — kiểm bằng `static_assert` trong fixture,
   không bằng niềm tin;
3. chỉ dùng để **truyền/nhận by value** qua biên, không gọi method của `std` trên object đó;
4. tag đúng quy ước 1 = value/có, 0 = error/rỗng (đo được; nếu STL đổi, fixture đỏ ngay).

Nếu một điều kiện trượt — `T`/`E` không trivial, hoặc bố cục lệch — **chuyển bằng hàm**:
copy/move payload + tag, như mô hình `shim` trong `SEXP-MODEL.md`.

### 3.3 Hệ quả cho mô hình lỗi

- Trong `SEXP-MODEL.md`, `shim` phải chuyển `std::expected` → `Sex` **mỗi lời gọi biên**. Với
  `T`/`E` trivial, bitcast **xoá** phép chuyển đó: bớt ~2 ns trên chuỗi 3 tầng (phần "cửa khẩu").
- **Thuế theo tầng vẫn còn**: mỗi khung vẫn kiểm tag + rẽ nhánh. Bitcast không làm `try` rẻ hơn
  trong thân hàm Vyn; nó chỉ bỏ conversion ở biên.
- Vì vậy kết luận "bỏ unwinding, giữ `try` lan truyền" **không đổi**, nhưng giá của shim trong
  `ERROR-MODEL.md` §5.1 phải đọc lại: phần conversion có thể về 0, phần thuế theo tầng thì không.

## 4. Điều chưa đo — và không được giả vờ đã đo

| Việc | Vì sao quan trọng |
|---|---|
| `T`/`E` **không trivial** (dtor, copy/move ctor) | bitcast sai; phải gọi ctor/dtor của C++, tức cần V2 + move ctor |
| `expected<void, E>` | không có payload; tag ở đâu, `sizeof` 1 hay 8? |
| `T` có padding / `E` lớn hơn `T` | công thức §2.3 có thể sai; tag có thể dời |
| `std::expected` của libc++ (macOS) | chưa có nền thứ ba; đừng hứa "mọi STL" |
| calling convention của aggregate 8/24 B | đã có quy tắc chung (MSVC x64: >8 B qua hidden pointer; Itanium x64: >16 B `sret`) nhưng **chưa** thêm fixture cho đúng hai kiểu này |
| ABI ổn định giữa phiên bản STL | MSVC STL có thể đổi layout giữa toolset; fixture phải chạy lại, không chỉ tin bảng |

## 5. Việc phải làm để "chốt"

1. Thêm 2 hình dạng vào `abi_fixtures.py`: `optional<int>`, `expected<int,int>` — **cả hai nền**,
   đạt 30/30 trước khi đổi trạng thái dòng backlog.
2. `static_assert` bốn điều kiện §3.2 vào fixture (không chỉ vào tài liệu).
3. Đo tiếp `expected<void,E>` và `T` 3–7 B (có padding) — quyết định công thức tổng quát.
4. Sau đó mới sửa O6: "khớp C++ khi trivial và khớp số đo; ngoài ra chuyển bằng hàm".

## 6. Kiểu tiếp theo sau kiểu này

`function<Sig>` / callback — vì nó là **cơ chế**, không chỉ là kiểu: SBO 64 B (MSVC) / 40 B
(x86) không chuẩn hoá, và `std::function` gọi qua con trỏ thành viên. Nó phụ thuộc chính sách
"con trỏ hàm & con trỏ thành viên" ([DESIGN-BACKLOG.md](DESIGN-BACKLOG.md) §2), nên phải làm
**sau** khi bố cục lỗi đã đứng.
