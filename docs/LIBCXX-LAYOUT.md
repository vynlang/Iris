# H3 — libc++ vs libstdc++: đo xong, và kết luận **đảo ngược**

> **Nguồn:** [`UNWRITTEN.md`](UNWRITTEN.md) §1 dòng **H3** — "lỗ hổng lớn nhất về độ phủ".
>
> **Kết luận một dòng:** trong bộ 9 kiểu đo, **chỉ `std::string` khác xa** (24 B vs 32 B);
> **`vector`/`optional`/`variant`/`unique_ptr`/`string_view` khop tung byte**. Nhưng cùng
> `sizeof` **không** đủ để bitcast: cờ của `optional` nằm ở **byte khác nhau**.
>
> Đo bằng `theory/h3_libcxx.py` (khẳng định `libcxx_layout`, **7/7**) — chạy **chương trình
> thật**, không parse tài liệu.
>
> **Lưu ý 0.7.0 (2026-12-25):**
> - Kết luận "khop tung byte" ở trên là **giữa libc++ và libstdc++**, không áp cho Vyn. Riêng
>   `std::string_view` chỉ khớp **`sizeof` 16**: libstdc++ là `{len@0, ptr@8}` còn MSVC là
>   `{ptr@0, len@8}` (đo `stl.cpp`, `STD8-ABI.md` §3); thứ tự trường của libc++ chưa đo lại trong
>   đợt này nên không khẳng định "khớp từng byte" cho nó.
> - **Vyn 0.7.0:** `string` 32 B `{ptr,len,cap,Arena}` (không SSO), `vector<T>` 32 B 4 trường,
>   `slice<T>` 16 B `{ptr,len}` khớp `std::span<T>`; `unique_ptr<T>` 8 B chỉ khớp layout, **không**
>   by-value; `optional`/`expected` bố cục Vyn `{bool@0, T, …}` **khác** `{payload@0, tag}` của cả
>   ba STL. Xem [STD8-ABI.md](stdlib/STD8-ABI.md) §3–§5.

## 0. Cách gỡ bế tắc "không có libc++"

`docs/VERIFY.md` §3 ghi *"libc++ ngoài phạm vi"* — chỉ vì máy không cài. Hoá ra:

```text
wsl -d Debian -- sudo apt-get install -y libc++-dev libc++abi-dev
# libc++-14 1:14.0.6-12 amd64
```

**Có sẵn trong apt của Debian 12.** Không phải "ngoài phạm vi", mà là **chưa cài**.

## 1. Số đo — 9 kiểu, cùng một chương trình, hai `-stdlib`

| Kiểu | libc++ | libstdc++ | Khớp? |
|---|---|---|---|
| **`std::string`** | **24 B** | **32 B** | ❌ **khác 8 B** |
| `std::vector<int>` | 24 B | 24 B | ✅ |
| `std::vector<char>` | 24 B | 24 B | ✅ |
| `std::optional<int>` | 8 B, align 4 | 8 B, align 4 | ✅ |
| `std::optional<double>` | 16 B, align 8 | 16 B, align 8 | ✅ |
| `std::variant<int,double>` | 16 B | 16 B | ✅ |
| `std::variant<char,int>` | 8 B, align 4 | 8 B, align 4 | ✅ |
| `std::unique_ptr<int>` | 8 B | 8 B | ✅ |
| `std::string_view` | 16 B | 16 B | ✅ |

⇒ **Kết luận cũ "libc++ khác libstdc++ nên ngoài phạm vi" là sai ở tầng độ phủ.** Với 8/9 kiểu
bitcast giữa hai thư viện chuẩn là **đúng**.

## 2. `std::string` — vì sao 24 vs 32

Đo bằng `clang -Xclang -fdump-record-layouts` (Kết quả này đọc **tay**, không qua script — lý do
ở §6):

```text
libc++  std::basic_string<char>::__long      libstdc++  std::basic_string<char>
  0 | size_type  __cap_                        0 | pointer  _M_p        (con trỏ dữ liệu)
  8 | size_type  __size_                       8 | size_type _M_string_length
 16 | pointer    __data_                      16 | char[16] _M_local_buf (SBO)
                  [sizeof=24]                  32 | [sizeof=32]

libc++  __short                            SBO = 23 ký tự
  0 | unsigned char __size_
  1 | value_type[23] __data_
```

Ba điều rút ra:

1. **Cùng ba trường, thứ tự NGƯỢC.** libc++ đặt `cap` trước, con trỏ **cuối** (offset 16).
   libstdc++ đặt con trỏ **trước** (offset 0), `cap` phân bổ bên trong phía heap.
2. **SBO: libc++ 23 ký tự, libstdc++ 15 ký tự.** Cả hai **không làm** `sizeof` thay đổi theo nội dung,
   nhưng số ký tự **không phân bổ heap** khác nhau ⇒ đổi thư viện chuẩn **đổi hiệu năng**, không
   đổi bit.
3. **`std::string` không bitcast được** giữa libc++ và libstdc++, kể cả khi `sizeof` tình cờ như nhau.

## 3. Cờ của `optional` — **cùng `sizeof`, khác VỊ TRÍ**

Đây là phần quan trọng nhất, và nó **không** lộ ra qua bảng `sizeof`:

```text
                     libc++                          libstdc++
optional<long long> = 42 : 2a 00 00 00 00 00 00 00 | 01 ..
optional<long long> = none: 00 00 00 00 00 00 00 00 | 98 ff ff ff ff ff ff ff | 00
optional<int> = 7        : 07 00 00 00 | 01 ..     | 07 00 00 00 | 01 .. 00 00 00
optional<int> = none     : 00 7F .. (padding rác)  | 00 00 00 00 | 00 02 00 00
```

Ba sự thật **chỉ đo mới biết**:

| | libc++ | libstdc++ |
|---|---|---|
| Cờ "có giá trị" của `optional<long long>` | **byte 8 = `01`** | **byte 8 = `01`** (tình cờ trùng) |
| Biểu diễn `none` của `optional<long long>` | **`00` khắp** | **có `98 ff…`** ở byte 0 ❗ |
| Biểu diễn `none` của `optional<int>` | `00 7F…` — **padding RÁC** | `00 00…` |
| Byte cờ của `optional<int>` | byte 4 | byte 4 hoặc 5–7 (phụ thuộc trạng thái) |

⇒ **Bitcast `optional<T>` là nguy hiểm**, dù `sizeof` và `alignof` khớp 100%:

- Một `optional` **empty** của libc++, memcpy sang libstdc++ rồi đọc `has_value()`: vùng padding
  (`7F`) có thể bị libstdc++ đọc như "có giá trị". **Đã đọc thấy `00 7F` ở byte 1.**
- chiều ngược lại: `none` của libstdc++ có `98 ff` ở byte 0 — libc++ đọc giá trị **42** nếu cờ
  ở byte 8 là `01`; nay là `00` nên tình cờ an toàn **cho `long long`**, **không** cho `int`.

**Kết luận cho bitcast `optional`: CHỈ khi** vùng padding được zero-hoá và **cả hai bên cùng
dùng một thư viện chuẩn**. Qua biên (Vyn ↔ C++), `optional` phải đi qua **hàm chuyển**, không
memcpy. Điều này **thu hẹp** đề nghị "bitcast có điều kiện" của `EXPECTED-ABI.md`.

## 4. Hệ quả cho ABI

| # | Quy tắc ABI | Thuộc về |
|---|---|---|
| **H3-a** | Sửa `VERIFY.md` §3: "libc++ ngoài phạm vi" → **đo được** trên Debian (`libc++-dev`) | Iris ✅ (trang này) |
| **H3-b** | `string` qua biên: **luôn** qua thunk đọc `cap`/`size`/`data` đúng thứ tự thư viện đích | ABI (quy ước gọi `string`) |
| **H3-c** | `optional`/`variant` qua biên: **hàm chuyển**, không memcpy (cờ không đảm bảo) | ABI |
| **H3-d** | `vector<T>`/`unique_ptr`/`string_view`: bitcast **an toàn** — đã đo khớp **giữa libc++ và libstdc++** (chỉ `sizeof` cho `string_view`; thứ tự trường cần đo lại). **Không áp cho Vyn 0.7.0**: `vector<T>` 32 B 4 trường, `unique_ptr<T>` chỉ layout không by-value, `string_view` Vyn không còn; `slice<T>` ↔ `std::span<T>` mới khớp `{ptr,len}` | ABI — không phải thiết kế mới |

## 5. Phản chứng — nếu bảng sai thì đo ra sao

| Kết luận | Nếu **sai** thì đo ra |
|---|---|
| `string` 24 vs 32 | cả hai sẽ in `24 8`; đo được `24 8` vs `32 8` |
| 8/9 kiểu khớp | một kiểu sẽ lệch `sizeof`; đo được chỉ `string` lệch |
| `optional` cùng `sizeof` | `optional<long long>` sẽ khác `sizeof`; đo được **16 B cả hai** |
| Cờ `optional` khác vị trí | `none` của hai bên sẽ **cùng byte**; đo được `00 00…` vs `98 ff… 00` |
| `vector` bitcast được | `__end_cap_` ở offset khác; `-fdump-record-layouts` cho cả hai `__begin_@0`, `__end_@8` |

## 6. Bốn lỗi phép đo của tôi

1. **Parse `-fdump-record-layouts` bằng "khối bắt đầu ở offset 0"** — field cũng có dạng
   `offset | class X`, nên bộ đọc nhầm **field** thành **khối** (`__libcpp_refstring` xuất hiện
   20 lần). Hai lần sửa regex đều không cứu được.
2. **Tên khối giả định sai** — tôi tìm `basic_string<char,` (có dấu phẩy), libstdc++ in
   `std::basic_string<char>` (**không** dấu phẩy) ⇒ "không thấy" chứ không phải "sai".
3. **Sửa regex thay vì đổi kỹ thuật.** Lần thứ ba tôi mới chuyển sang **chạy chương trình in
   `sizeof`** — không có cấu trúc nào để đọc nhầm. Lẽ ra phải làm từ đầu.
4. **Suýt kết luận quá mức.** `optional<long long>` trùng cả `sizeof` **và** byte cờ (`01` ở
   byte 8) — nếu dừng ở đó tôi đã viết "`optional` bitcast được". Chỉ vì in thêm **biểu diễn
   `none`** mới thấy `98 ff` bên libstdc++.

> Bài học gộp: **ba lần sửa bộ đọc mà không đổi kỹ thuật đo là ba lần phí.** Khi bộ đọc sai cấu
> trúc, đổi **cái được đo** (từ text dump sang `sizeof` thật, sang byte pattern thật) rẻ hơn
> nhiều.

## 7. Tái lập

```bash
# một lần, trên Debian/WSL:
sudo apt-get install -y libc++-dev libc++abi-dev

cd /mnt/d/project/vyn-iris
python3 theory/h3_libcxx.py     # `libcxx_layout` (7/7)
```

Script **chỉ chạy trên Linux** (cần `libc++`; không có trên Windows). `verify.py` xếp nó vào
`LINUX_CLAIMS`; trên Windows nó được báo `khong kiem duoc o day` (đọc `SystemExit`), **không**
báo SAI.
