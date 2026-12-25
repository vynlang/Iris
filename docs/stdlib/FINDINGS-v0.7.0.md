# Phát hiện — ảnh chụp `vyn 0.7.0` (`3cb3c78`): 8 kiểu `std/` + `rt.__vyn_file`

> **Dành cho:** đội triển khai (`ivyc`). **Nguồn:** Iris, đo 2026-12-25.
> Mỗi phát hiện có: kỳ vọng (clang++/g++ thật, hai target), thực tế đo được, lệnh đo,
> `file:dòng`, mức độ, và đề xuất. Không có mục nào là quan điểm thiết kế.
>
> **Không sửa mã Vyn.** Iris chỉ đọc IR/asm của stage 1 (không ghi vào repo vyn).
>
> **Tài liệu quyết định kèm theo:** [STD8-ABI.md](STD8-ABI.md) — bố cục, calling convention,
> so STL và chốt bitcast/thunk/tên cho từng kiểu.

**Môi trường đo**

| Thành phần | Giá trị |
|---|---|
| Compiler Vyn | stage 1 build từ nguồn 0.7.0: `vyn 0.7.0 (106d8d24d9d1)`, `selfhost/build.ps1` `BOOTSTRAP PASS` |
| Kho | `vynlang/vyn` tag `0.7.0` = `3cb3c78` |
| Nền đo | Win64 (MSVC target) và Linux x64 (`--platform linux-x64`) |
| Công cụ hạ IR | `clang++ 21.1.6`, `-target x86_64-pc-windows-msvc` / `x86_64-unknown-linux-gnu`, `-S -O2` |
| Cổng đo | `python theory/std8_layout.py` — **123/123 dòng đạt**, 2 nền, exit 0 (chế độ mặc định `--expect bug`; `--expect fixed` cho kỳ vọng đã-sửa S-F1) |

**Mức độ:** `P0` = sai ABI thật (kích thước/layout sai khiến mọi phép `sizeof`/copy lệch, phải
sửa trước khi dựa vào bố cục std) · `P1` = lỗi biên dịch/mangle lộ ngay khi dùng kiểu · `P2` =
quyết định cần chốt bằng văn bản.

## Bảng tổng hợp

| # | Phát hiện | Mức | `file:dòng` | Đề xuất |
|---|---|---|---|---|
| **S-F1** | `sizeof` phụ thuộc **thứ tự import**; struct có trường `Arena` bị tính **0 byte** | **P0** | `selfhost/hir/hir_builder.vyn:505`, `:2247`, `:2287-2300`, `:2312`, `:2774-2788`; vòng gọi `:4688` (trong `build_structs()`, `i = 0..n-1` theo thứ tự đăng ký) | tính layout theo `struct_size` đệ quy (không tin `ssize_` mặc định 0) hoặc khởi tạo `ssize_` = -1 và tính khi cần trước khi đọc; thêm test thứ tự import |
| **S-F2** | `slice<T>`: Win64 mangle lỗi H6.2b; Linux `declare` trùng → clang từ chối IR | P1 | `emitter.vyn:4464` (`type mangling is out of scope for H6.2b`; `vt_emit_spec_value :4455-4462`), `std/slice.vyn:21-23` | mở mangle template cho `slice`; không phát `declare` trùng cho member `E`/`E2[]` |

## S-F1 — `sizeof` phụ thuộc thứ tự import; trường `Arena` = 0 byte

**Kỳ vọng:** `sizeof` là thuộc tính của kiểu, không phụ thuộc module nào được `import` trước.
`string` = 32 B (`{char* data_; uint64 len_; uint64 cap_; Arena arena_;}`, `std/string.vyn:19-24`;
`sizeof(Arena) = 8` đo được). `struct Pre { Arena a; uint64 b; }` = 16 B (8 + 8).

**Thực tế (Win = Linux, đo bằng `theory/std8_layout.py`, 12 dòng `sf1:*`):**

| Ca | Mã Vyn | `sizeof` đo được | Đáng lẽ |
|---|---|---|---|
| `s_only` | `import string; sizeof(string)` | **24** | 32 |
| `a_s` | `import arena; import string; sizeof(string)` | **32** | 32 |
| `s_a` | `import string; import arena; sizeof(string)` | **24** | 32 |
| `v_s` | `import vector; import string; sizeof(string)` | **32** | 32 |
| `pre_arena` | `struct Pre { Arena a; uint64 b; }` | **8** | 16 |
| `pre_plain` | `struct A { u64 x; }; struct B { A a; uint64 b; }` | 16 | 16 |

Cùng kết quả ở **cả hai nền**. Chuỗi `import vector; import string;` cho 32 dù `string` không
import `vector` trực tiếp — vì `vector` import `arena` nên `arena` được xếp layout trước `string`.

Một số phép đo bổ sung (probe cũ, cùng stage 1):

| Biểu thức | Đo được | Ghi chú |
|---|---|---|
| `sizeof(Arena)` | **8** | đúng |
| `alignof(Arena)` | **8** | đúng |
| `sizeof(string)` sau khi `arena` đã layout | 32 | đúng |
| `new string()` / cấp phát thật | 32 B | đúng kích thước |
| `sizeof(vector<string>)` | 32 | đúng |
| `sizeof(optional<string>)` | 40 | đúng (1 + pad + 32 + align) |
| `struct B { Arena a; }` | **0** (Win) / **1** (Linux) | trường `Arena` = 0 B (struct rỗng Linux = 1) |
| `struct Mix { char* a; u64 b; u64 c; Arena d; }` | **24** | đáng lẽ 32 |

**Nguyên nhân (đọc `selfhost/hir/hir_builder.vyn` — chưa vá thử, chưa build bản sửa; khớp với
mọi phép đo ở trên):**

- `:489` cấp mảng `ssize_`; `:505` **khởi tạo mọi `ssize_[li] = 0`**.
- `build_structs()` (`:4640`) duyệt `i = 0 .. struct_count()-1` theo **thứ tự đăng ký** và gọi
  `layout_struct(i)` tại `:4688`; không có bước sắp theo phụ thuộc (DFS/topological), nên struct
  lồng chỉ có layout nếu nó tình cờ đứng trước trong thứ tự đó (hoặc đã được layout trước do
  `import` module của nó).
- Layout của một struct ghi `ssize_[si]` tại `:2247` (nhánh rỗng/poly) và `:2312` (nhánh
  thường); vòng field ở `:2287-2300` đọc kích thước từng trường qua `this.type_size(ft)`.
- `struct_size(gidx)` (`:2774-2783`) chỉ **đọc** `ssize_[gidx]` — không kiểm tra đã tính chưa.
- `type_size` (`:2287-2300`) gọi `type_size` của struct lồng; nếu struct lồng chưa được layout
  (chưa nằm trong danh sách xếp trước — phụ thuộc thứ tự xuất hiện/import), `ssize_` vẫn 0 nên
  trường bị tính **0 byte**. Vì layout mỗi struct chỉ tính một lần và lưu lại, kết quả sai bị
  đóng băng cho cả compilation unit.
- `pre_plain` đúng vì `A` được xếp layout trước `B` (theo thứ tự khai báo); `pre_arena` sai vì
  `Arena` không được nằm trong danh sách struct cần layout của TU không `import arena`.

**Hệ quả:** mọi `sizeof`/`alignof` của struct chứa `Arena` (hoặc bất kỳ struct nào chưa được
layout trước) sai; `optional<string>`/`new string()` vẫn đúng vì đường cấp phát không dùng
`ssize_` của struct lồng. Số trong bảng layout chuẩn ([STD8-ABI.md](STD8-ABI.md) §2) đo bằng
module `std/` đã compile sẵn (`.vym`) nên không bị: `string` = 32, `vector` = 32, `hash_map` = 48,
`hash_set` = 40.

**Đề xuất:** `struct_size(gidx)` phải **tính** layout khi `ssize_[gidx]` chưa được đặt (ví dụ
khởi tạo `ssize_` = `-1` ở `:505` rồi `struct_size` gọi `layout_struct` nếu `< 0`), hoặc xếp
layout **đóng** theo thứ tự phụ thuộc (DFS) thay vì thứ tự xuất hiện; thêm test cho cả 4 ca
`import` ở trên.

**Tiêu chí nghiệm thu:** **12 dòng `sf1:*` (6 ca × 2 nền)** đều đạt với `pre_arena` = 16 và
`s_only`/`s_a`/`string-only`/`string-then-arena` = 32; `import` các thứ tự khác nhau cho cùng
`sizeof`. Script đã có cờ chọn kỳ vọng:

    python theory/std8_layout.py                  # bug (mặc định): sf1:* = 24/32/24/32/8/16 -> 123/123
    python theory/std8_layout.py --expect fixed   # đã-sửa: sf1:* = 32/32/32/32/16/16
    # hoặc: IRIS_STD8_EXPECT=fixed python theory/std8_layout.py

Trên 0.7.0, `--expect fixed` đỏ đúng **6 dòng** (`s_only`, `s_a`, `pre_arena` × 2 nền) và báo
`117/123`, exit 1 — đó là tín hiệu "chưa sửa", không phải hồi quy; khi Vyn sửa S-F1 xong phải
thành `123/123` (12/12 dòng `sf1:*` đạt). Các nhóm khác không đổi theo cờ. `sf2:*` chưa có chế
độ `fixed` (sẽ bổ sung khi S-F2 được sửa).

## S-F2 — `slice<T>` không sinh nổi asm sạch (Win H6.2b, Linux declare trùng)

**Kỳ vọng:** `slice<int32>` (struct `{T* data_; uint64 len_;}` — `std/slice.vyn:21-23`) sinh được
mã cho mọi nền như các kiểu `std/` khác; layout 16 B `{ptr@0, len@8}`.

**Thực tế:**

| Nền | Lệnh | Kết quả |
|---|---|---|
| Win64 | `vyn --llvm a_slice.vyn -o a_slice.ll` | **exit 1**, stderr `type mangling is out of scope for H6.2b`; vẫn ghi **IR một phần** có `%struct.slice_int32_t_ = type { ptr, i64 }` (16/8) nhưng **không có `define` nào** (chỉ `declare`/struct) |
| Linux | `vyn --platform linux-x64 --llvm a_slice.vyn -o a_slice.ll` | **exit 0**; IR có `%struct.slice_int32_t_ = type { ptr, i64 }` nhưng **`declare` trùng**: `declare i8 @"_ZN5sliceIiE10Ev"(ptr)` ×2 và `declare i8 @"_ZN5sliceIiE10E2[]"(ptr, i8)` ×2 |
| Linux + clang | `clang++ -target x86_64-unknown-linux-gnu -x ir -S a_slice.ll` | **lỗi**: `a_slice.ll:13:12: error: invalid redefinition of function '_ZN5sliceIiE10Ev'` |

`std/slice.vyn` standalone `-c` vẫn OK; lỗi chỉ lộ khi một TU **instantiate** `slice<int32>`
(ktrúc/method `E`/`E2[]` bị mangle trùng).

**Bằng chứng thoả thuận layout/calling:** mirror `slicep<T>` (`{ T* data_; uint64 len_; }` +
constructor) được compile như module bình thường; đo được: `%struct.slicep_int32_t_ = { ptr, i64 }`
→ 16/8; `define` trần không attr; `take_sp` đọc `len_` (@8) từ `%rdx` (Win) / `%rsi` (Linux);
`make_sp` trả `%rax` + `%rdx` ở **cả hai** nền (giống `std::span<int>` trên Linux, khác Win64 C++
`sret %rcx`).

**Đề xuất:** (1) thêm `slice` vào danh sách mangle template được phép (bỏ nhánh H6.2b cho kiểu
này); (2) khử `declare` trùng trong emitter (chỉ phát một `declare` cho mỗi symbol, hoặc không
phát cho method vốn là `define` nội tại). Nghiệm thu: `std8_layout.py` `sf2:win:h62b` chuyển
sang điều kiện "có ít nhất 1 `define` take/make", `sf2:linux:clang-fail` rỗng, và `slice<int32>`
cho asm trực tiếp (bỏ cần mirror `slicep`).

**Lưu ý:** khác với `sf1:*`, nhóm `sf2:*` **chưa có** chế độ `fixed` trong cờ `--expect` (cờ
hiện chỉ đổi `sf1:*`); sẽ bổ sung khi S-F2 được sửa.
