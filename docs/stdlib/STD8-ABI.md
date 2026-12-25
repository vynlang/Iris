# ABI của 8 kiểu `std/` + `rt.__vyn_file` trên Vyn 0.7.0 (Win64 và Linux x64)

> **Trạng thái: chốt quyết định (yêu cầu `#2`), ghi bug kèm theo.** Đây là bản đối chiếu
> **output thật** của stage 1 build từ nguồn `vyn 0.7.0` với STL C++ (clang++/MSVC STL trên
> Windows, g++/libstdc++ trong WSL Debian). Không sửa mã Vyn; chỉ đọc IR/asm.
>
> **Tái lập phần Vyn:** `python theory/std8_layout.py` — **123/123 dòng đạt** (2 nền Win64 +
> Linux x64). Số đo C++ đối chứng lấy từ `stl.cpp`/`stl2.cpp`/`ref*.cpp` (lệnh ở §7).
>
> **Finding kèm theo:** [FINDINGS-v0.7.0.md](FINDINGS-v0.7.0.md) — S-F1 (P0: `sizeof` phụ
> thuộc thứ tự import, trường `Arena` bị tính 0 byte) và S-F2 (P1: `slice<T>` không sinh nổi
> asm sạch trên cả hai nền).
>
> **Tài liệu này thay thế phần "bố cục Vyn" trong** [STRING-VEC-ABI.md](STRING-VEC-ABI.md),
> [OWNERSHIP-ABI.md](OWNERSHIP-ABI.md) và [EXPECTED-ABI.md](../EXPECTED-ABI.md) ở chỗ chúng
> mô tả bố cục **đề xuất** của Vyn 0.6/0.7 sớm. Các bảng STL C++ trong những trang đó vẫn
> đúng như số đo của chúng; chỉ phần "Vyn" là đã bị thực tế 0.7.0 vượt qua (trừ `string_view`
> của libstdc++ — xem §3).

## 0. Chốt trước, giải thích sau

| Kiểu Vyn 0.7.0 | Bố cục đo được (Win64 = Linux) | STL gần nhất | Bitcast? | Thunk? | Tên |
|---|---|---|---|---|---|
| `string` | **32 / 8** — `{ptr@0, len@8, cap@16, Arena@24}` | `std::string` MSVC 32 / libstdc++ 32 / libc++ 24 | **không** (lệch trường/cờ ở cả hai; không SSO) | không áp (không bitcast) | giữ `string` |
| `vector<T>` | **32 / 8** — `{ptr@0, len@8, cap@16, Arena@24}` | `std::vector<T>` 24 / 12 | **không** (4 trường có arena vs 3 con trỏ) | không áp | giữ `vector<T>` |
| `slice<T>` | **16 / 8** — `{ptr@0, len@8}` | `std::span<T>` 16 / 8 (cả MSVC + libstdc++) | **layout khớp**; by-value chỉ Linux khớp | chờ G4/A6; Win cần thunk nếu muốn by-value | giữ `slice<T>` (không đổi thành `span`) |
| `unique_ptr<T>` | **8 / 8** — `{ptr@0}` | `std::unique_ptr<T>` 8 / 8 | **layout khớp, không by-value** (C++ là kiểu nontrivial) | nếu qua biên giá trị: thunk 1 lần | giữ `unique_ptr<T>` |
| `optional<T>` | **8 / 4** `{i1@0, T@4}` (T=i32); **16 / 8** `{i1@0, T@8}` (T=i64) | `std::optional<T>`: 8 / 4 `{payload@0, tag@4}`; 16 / 8 `{payload@0, tag@8}` | **không** (tag Vyn ở trước, C++ ở sau) | thunk 1 lần nếu bắt buộc | giữ `optional<T>` |
| `expected<T,E>` | **12 / 4** `{i1@0, i32@4, i32@8}`; **24 / 8** `{i1@0, i64@8, i32@16}` | `std::expected<T,E>`: 8 / 4 `{union@0, tag@4}`; 16 / 8 `{union@0, tag@8}` | **không** (không union, tag ở trước, 12 vs 8) | thunk 1 lần nếu bắt buộc | giữ `expected<T,E>` |
| `hash_map<K,V>` | **48 / 8** — `{keys@0, vals@8, states@16, cap@24, count@32, Arena@40}` | `std::unordered_map` (khác hẳn) | **không** | không hứa interop | giữ tên riêng, **không** đặt `unordered_map` |
| `hash_set<T>` | **40 / 8** — `{keys@0, states@8, cap@16, count@24, Arena@32}` | `std::unordered_set` (khác hẳn) | **không** | không hứa interop | giữ tên riêng, **không** đặt `unordered_set` |
| `rt.__vyn_file` | **8 / 8** — `{i64@0 handle}` = `FILE*` | `FILE` của libc (con trỏ) | không export, **không** bitcast/thunk | — | giữ nguyên (nội bộ) |

**Quyết định tên (trả lời câu hỏi đổi tên):** giữ **nguyên** tên hiện có trong 0.7.0
(`string`, `vector`, `optional`, `expected`, `slice`, `unique_ptr`, `hash_map`, `hash_set`).
Tên **không hứa bitcast**: nó là tên của kiểu Vyn, ABI riêng, không phải tên STL. Không đổi tên
ai và không sửa mã Vyn (Iris chỉ đo). Mâu thuẫn giữa bố cục cũ S1–S14/S11 (một số điều kiện
"cùng bit STL") và thực tế 0.7.0 là **quyết định mở của dự án/Olympia** — ghi nhận ở đây và ở
[DESIGN-BACKLOG.md](../DESIGN-BACKLOG.md), không chốt thay.

**Các by-value aggregate còn lại:** mọi kiểu khác đi theo giá trị qua biên **chờ G4/A6** (S-F1/L-F1),
ngoại lệ duy nhất khớp được ở cả layout lẫn quy ước là `slice<T> ↔ std::span<T>` **trên Linux**.

## 1. Cách đo và tái lập

```powershell
# stage 1 build từ nguồn 0.7.0 (stage0 không chứa O6a/O6b nên không dùng để đo 0.7.0)
$env:IRIS_VYN     = (Get-Content 'D:\AppData\Local\Temp\opencode\vyn070-stage1.txt' -Raw).Trim()
$env:IRIS_VYN_STD = 'D:\project\Ivy\ivyc\std'   # nếu repo nguồn nằm chỗ khác
python theory/std8_layout.py
```

Script (trong thư mục tạm, **không ghi vào repo vyn**):

1. Biên dịch 10 module `std/` (`alloc`, `arena`, `vector`, `string`, `slice`, `unique_ptr`,
   `optional`, `expected`, `hash_map`, `hash_set`) + module mirror `slicep` cho cả `win` và
   `linux-x64` thành `.vym`/`.obj`.
2. Sinh probe Vyn, chạy `--llvm` cho hai nền; `sizeof`/`alignof` đọc từ thân hàm `ret i64 N`.
3. Đọc `%struct.*` + offset suy từ **thứ tự trường** và GEP index của các hàm `touch_*`
   (không dùng `offsetof`); áp luật layout LLVM với `ptr=8/8, i64=8/8, i32=4/4, i1=1/1` ⇒
   **Win64 = Linux** cho mọi kiểu dưới đây.
4. Kiểm `define` của `take_*`/`make_*`: IR **không** có `byval`/`sret`/`coerce`/`inalloca`.
5. Hạ IR → asm bằng `clang++ -target x86_64-pc-windows-msvc` / `x86_64-unknown-linux-gnu`,
   `-S -O2`, đọc thanh ghi của tham số/trả về.
6. Probe riêng cho `slice<int32>` (S-F2), mirror `slicep<T>`, 6 ca thứ tự import (S-F1), và
   module `rt` cho `__vyn_file`.

**Ba giới hạn phải nói rõ:**

- **`slice<int32>` Win64 không sinh được asm từ chính `slice`**: `--llvm` thoát mã 1 với
  `type mangling is out of scope for H6.2b` và chỉ ghi **IR một phần** (có
  `%struct.slice_int32_t_ = type { ptr, i64 }`, không có `define`). Layout 16/8 lấy từ partial IR
  đó. Asm của `slice` lấy từ **mirror `slicep<T>`** (`{ T* data_; uint64 len_; }`, cùng layout) —
  xem S-F2.
- **IR Linux của `slice<int32>`** thoát mã 0 nhưng có `declare` trùng (`_ZN5sliceIiE10Ev` ×2,
  `_ZN5sliceIiE10E2[]` ×2) nên clang từ chối (S-F2). Vì vậy asm `slice` ở cả hai nền dùng mirror.
- Phần **C++ đối chứng** (§3, §4) là chương trình thật biên dịch + chạy ngoài `std8_layout.py`;
  script không chạy lại chúng. Lệnh ở §7.

## 2. Bố cục đo được

| Kiểu | Trường trong IR | Offset | `sizeof` / `alignof` | Nguồn khai báo Vyn |
|---|---|---|---|---|
| `string` | `ptr, i64, i64, %struct.Arena` | 0, 8, 16, 24 | **32 / 8** | `std/string.vyn:19-24` (`data_, len_, cap_, arena_`) |
| `vector<T>` | `ptr, i64, i64, %struct.Arena` | 0, 8, 16, 24 | **32 / 8** | `std/vector.vyn:22-27` (`data_, len_, cap_, arena_`) |
| `slice<T>` | `ptr, i64` | 0, 8 | **16 / 8** | `std/slice.vyn:21-23` (`data_, len_`) |
| `unique_ptr<T>` | `ptr` | 0 | **8 / 8** | `raw_` |
| `optional<int32>` | `i1, i32` | 0, 4 | **8 / 4** | `hasValue, value` |
| `optional<int64>` | `i1, i64` | 0, 8 | **16 / 8** | `hasValue, value` |
| `expected<int32,int32>` | `i1, i32, i32` | 0, 4, 8 | **12 / 4** | `hasValue, value, error` |
| `expected<int64,int32>` | `i1, i64, i32` | 0, 8, 16 | **24 / 8** | `hasValue, value, error` |
| `hash_map<int32,int32>` | `ptr, ptr, ptr, i64, i64, %struct.Arena` | 0, 8, 16, 24, 32, 40 | **48 / 8** | `keys_, vals_, states_, cap_, count_, arena_` |
| `hash_set<int32>` | `ptr, ptr, i64, i64, %struct.Arena` | 0, 8, 16, 24, 32 | **40 / 8** | `keys_, states_, cap_, count_, arena_` |
| `rt.__vyn_file` | `i64` | 0 | **8 / 8** | `std/rt.vyn:503` (`handle`; **không export**) |

Ghi chú:

- `Arena` là struct mờ (opaque) `sizeof(Arena) = 8`, `alignof = 8` — đo trực tiếp (`sz_arena`,
  `al_arena`).
- Tất cả kích thước/align của hai nền **trùng nhau** ở từng dòng (bảng trên chỉ có một cột số).
  Lý do là mọi kiểu nguyên thuỷ của Vyn ở đây có cùng kích thước/align trên Win64 và Linux x64.
- `optional<T>`/`expected<T,E>` trong Vyn 0.7.0 **không dùng union**: `hasValue` nằm **đầu**
  struct, payload nằm sau, chồng cả `error` (không tối ưu như `expected` C++).
- `rt.__vyn_file`: IR `define i64 @__vyn_file_open_read(i64 %arg0)`,
  `define void @__vyn_file_close(i64 %arg0)`, `define i64 @__vyn_file_read(i64 %arg0, i64 %arg1, i64 %arg2)`
  ở cả hai nền. Prototype C trong `lib/vynrt.h:99-117` là `__vyn_file*`; định nghĩa trong
  `lib/vynrt.c:194` là `{ void* handle; }` = `FILE*`. Vyn biểu diễn đúng con trỏ đó bằng `i64`.
  Kiểu không được export, nên giữ nguyên, **không** bitcast/thunk.

## 3. Đối chiếu STL (đo thật, x64)

Nguồn C++: `stl.cpp` + `stl2.cpp` chạy trên MSVC STL (clang++ hướng
`x86_64-pc-windows-msvc`, 21.1.6) và libstdc++ (g++ 12.2 trong WSL Debian, `x86_64`). Bytes in
ra nguyên văn (`dump()`).

| Kiểu | Vyn 0.7.0 | MSVC STL x64 | libstdc++ x64 | libc++ x64 |
|---|---|---|---|---|
| `string` | 32: `{ptr@0, len@8, cap@16, Arena@24}`, **không SSO** | 32: `{buf/ptr@0, len@16, cap@24}` + SSO 15 | 32: `{ptr@0, len@8, buf/cap@16}` + SSO 15 | 24 (H3, không đo lại) |
| `vector<T>` | 32: 4 trường (có `Arena`) | 24: `{first, last, end}` | 24: `{first, last, end}` | 24 |
| `span<T>` / `slice<T>` | `slice<int32>` 16: `{ptr@0, len@8}` | `span<int>` 16: `{ptr@0, len@8}` | `span<int>` 16: `{ptr@0, len@8}` | 16 |
| `string_view` | (Vyn không còn `string_view` riêng trong 0.7.0) | 16: `{ptr@0, len@8}` | 16: **`{len@0, ptr@8}`** | 16 |
| `unique_ptr<int>` | 8: `{ptr@0}` | 8: `{ptr@0}` | 8: `{ptr@0}` | 8 |
| `optional<int>` | 8/4: `{i1@0, i32@4}` | 8/4: `{payload@0, tag@4}` bytes `0700000001000000` | 8/4: cùng dạng, cùng bytes | — |
| `optional<long long>` | 16/8: `{i1@0, i64@8}` | 16/8: `{payload@0, tag@8}` bytes `0700000000000000 0100000000000000` | 16/8: cùng bytes | — |
| `expected<int,int>` | 12/4: `{i1@0, i32@4, i32@8}` | 8/4: `{union@0, tag@4}` bytes `0700000001000000` | 8/4: cùng layout; bytes `07000000017f0000` (byte 5 là padding rác) | — |
| `expected<long long,int>` | 24/8: `{i1@0, i64@8, i32@16}` | 16/8: `{payload@0, tag@8}` bytes(v) `0700000000000000 0100000000000000` | 16/8: cùng bytes | — |

Đọc bảng này:

- **`string_view` của libstdc++ không phải `{ptr, len}`** — nó là `{len@0, ptr@8}` (đo: bytes
  `0500000000000000` ở offset 0, con trỏ ở offset 8). Câu cũ "string_view giống hệt nhau ở MSVC
  và libstdc++" trong `STRING-VEC-ABI.md` là **sai**; cái đảo trường, cùng 16 B. Chỉ
  `std::span<T>` mới `{ptr@0, len@8}` ở cả hai.
- **`string` Vyn 0.7.0 không bitcast được sang `std::string` của bất kỳ thư viện nào**: Vyn có 4
  trường (không SSO, có `Arena`), MSVC 3 trường + SSO, libstdc++ 3 trường + SSO, libc++ 24 B.
  `sizeof` trùng 32 với MSVC/libstdc++ chỉ là trùng kích thước.
- **`vector<T>` Vyn 0.7.0 không phải `std::vector`**: 4 trường vs 3 con trỏ; `cap_` là số đếm
  `i64`, không phải `end` pointer.
- **`optional`/`expected` Vyn khác bố cục C++** ở đúng chỗ nguy hiểm: tag/`hasValue` của Vyn ở
  **đầu** (offset 0), của C++ ở **cuối** payload; `expected` Vyn không phải union nên 12 B vs 8 B
  (và 24 vs 16). `sizeof` khác nhau là cái bắt được; nếu chỉ so `sizeof` optional<int> (cùng 8)
  thì **không** bắt được vì thứ tự ngược.
- `unique_ptr<int>` và `slice`/`span` khớp layout; phần by-value ở §4.

Phần **libc++** giữ nguyên số của [LIBCXX-LAYOUT.md](../LIBCXX-LAYOUT.md) (đo bằng
`theory/h3_libcxx.py`); đợt này không đo lại.

## 4. Calling convention — đo trên IR và asm

### 4.1 Quy tắc: IR Vyn không mang phân loại ABI

Mọi hàm `take_*`/`make_*` có `define` dạng **struct trần**, không `byval`, `sret`, `coerce`,
`inalloca`:

```llvm
define i32 @take_vector(%struct.vector_int32_t_ %arg0)
define %struct.vector_int32_t_ @make_vector()
define i32 @take_opt(%struct.optional_int32_t_ %arg0)
define %struct.expected_int32_t_int32_t_ @make_exp()
```

Vì không có phân loại C trong IR, LLVM backend lower **từng trường theo thứ tự khai báo** vào
thanh ghi tham số của target (Win64: `rcx, rdx, r8, r9` rồi stack; SysV: `rdi, rsi, rdx, rcx,
r8, r9` rồi stack) — kể cả trường `i1` cũng chiếm một vị trí thanh ghi. Trả về cũng vậy: từng
trường rơi vào thanh ghi trả (`%al` + `%edx`, thêm `%ecx` cho trường thứ ba); struct lớn không
nhét đủ thanh ghi thì backend dùng con trỏ ẩn (`sret`-style) — đo được ở `make_vector`/`make_string`/
`make_hmap`/`make_hset`.

Đây đúng là gốc của L-F1/A6: **C ABI phân loại cả aggregate** (MS x64: gói ≤ 8 B vào một thanh
ghi, > 8 B qua con trỏ ẩn; SysV: ≤ 16 B chia eightbyte), còn IR trần của Vyn không nói gì nên
backend rơi về luật mặc định. Hai bên chỉ tình cờ khớp khi việc "xếp trường lần lượt" trùng với
kết quả phân loại aggregate — ví dụ `span` trên Linux.

### 4.2 Bảng thanh ghi

**Vyn 0.7.0** (asm từ `--llvm` + `clang -S -O2`, hai target):

| Probe | Việc đọc/ghi | Win64 | Linux x64 |
|---|---|---|---|
| `take_vector` / `take_string` | đọc `len_` (@8) | `%rdx` (ptr ở `%rcx`) | `%rsi` (ptr ở `%rdi`) |
| `take_uptr` | đọc `raw_` (@0) | `%rcx` | `%rdi` |
| `take_opt` | đọc `value` (@4) | `%edx` (bool `%cl` ở O0) | `%esi` (bool `%dil` ở O0) |
| `take_exp` | đọc `value` (@4), `error` (@8) | `%rdx`, `%r8` (bool `%cl`) | `%rsi`, `%rdx` (bool `%dil`) |
| `take_hmap` | đọc `cap_` (@24, trường #4) | `%r9` | `%rcx` |
| `take_hset` | đọc `cap_` (@16, trường #3) | `%r8` | `%rdx` |
| `make_vector` / `make_string` | trả 32 B | con trỏ ẩn `%rcx` | con trỏ ẩn `%rdi` |
| `make_hmap` / `make_hset` | trả 48/40 B | con trỏ ẩn `%rcx` | con trỏ ẩn `%rdi` |
| `make_uptr` | trả 8 B | `%rax` (raw ptr, **không** sret) | `%rax` |
| `make_opt` | trả 8 B | `%al` + `%edx` (không gói 1 thanh ghi) | `%al` + `%edx` |
| `make_exp` | trả 12 B | `%al` + `%edx` + `%ecx` | `%al` + `%edx` + `%ecx` |
| `take_sp` (mirror `slicep`) | đọc `len_` (@8) | `%rdx` (ptr `%rcx`) | `%rsi` (ptr `%rdi`) |
| `make_sp` (mirror `slicep`) | trả 16 B | `%rax` + `%rdx` | `%rax` + `%rdx` |

(O0 xác nhận thứ tự trường: `optional` → bool `%cl`/`%dil`, value `%edx`/`%esi`; `expected` →
thêm `%r8d`/`%edx`; `vector`/`string` → ptr `%rcx`/`%rdi`, len `%rdx`/`%rsi`.)

**C++ đối chứng** (asm `clang++ 21.1.6 -S -O2`, `ref.cpp`/`ref2.cpp`/`ref3.cpp`/`ref4.cpp`):

| Probe C++ | Win64 (`x86_64-pc-windows-msvc`) | Linux (`x86_64-unknown-linux-gnu`) |
|---|---|---|
| `struct {void*; u64×3}` 32 B (`take_v`/`take_v32`) | con trỏ ẩn `%rcx` | stack (`24(%rbp)`) |
| `std::span<int>` by value (`take_sp`) | con trỏ ẩn `%rcx` | `%rdi`, `%rsi` (16 B = 2 eightbyte) |
| `std::span<int>` trả (`make_sp`) | `sret` `%rcx` | `%rax` + `%rdx` |
| `std::unique_ptr<int>` by value (`take_up`) | con trỏ ẩn `%rcx` | con trỏ ẩn `%rdi` |
| `std::unique_ptr<int>` trả (`make_up`) | `sret` `%rcx` | `sret` `%rdi` |
| `std::optional<int>` (`mk_oi`/`tk_oi`) | `sret` `%rcx` / con trỏ ẩn `%rcx` | `%rax` / `%rdi` (8 B gói 1 reg) |
| `std::optional<long long>` (`mk_oll`/`tk_oll`) | `sret` `%rcx` / con trỏ ẩn `%rcx` | `%rax`(+`%rdx`) / `%rdi`+`%rsi` |
| `std::expected<int,int>` (`mk_ei`/`tk_ei`) | `sret` `%rcx` / con trỏ ẩn `%rcx` | `%rax` / `%rdi` |
| `std::expected<long long,int>` (`mk_ell`/`tk_ell`) | `sret` `%rcx` / con trỏ ẩn `%rcx` | `%rax`(+`%rdx`) / `%rdi`+`%rsi` |
| `struct O{bool,int}` 8 B (`take_o`/`mk_opt`) | `%rcx` gói (đọc `shrq $32`) / `%rax` | `%rdi` / `%rax` |
| `struct E{bool,int,int}` 12 B (`take_e`/`mk_exp`) | con trỏ ẩn `%rcx` (`movl 8(%rcx)`) / `sret` `%rcx` | `%rdi`+`%rsi` / `%rax`+`%rdx` |
| `struct U{int*}` 8 B (`tk_u`/`mk_u`) | `%rcx` / `%rax` | `%rdi` / `%rax` |

### 4.3 So sánh — chỗ khớp, chỗ lệch

| Kiểu | Vyn layout vs STL | Vyn by-value vs STL | Kết luận |
|---|---|---|---|
| `slice<T>` ↔ `std::span<T>` | khớp 16 `{ptr,len}` | **Linux khớp** (`rdi,rsi` / `rax,rdx`); **Win64 lệch**: Vyn `rcx,rdx` / `rax,rdx` vs C++ con trỏ ẩn `rcx` / `sret rcx` | layout khớp; by-value chỉ Linux; ghi nhận là ngoại lệ duy nhất đang khớp |
| `unique_ptr<T>` | khớp 8 `{ptr}` | lệch: Vyn truyền raw ptr `rcx`/`rdi` (trả `rax`); C++ là kiểu nontrivial → con trỏ ẩn `rcx`/`rdi`, trả `sret rcx`/`rdi` | layout khớp nhưng **không by-value** |
| `string`/`vector<T>` | khác bố cục | Vyn `len` ở `rdx`/`rsi`; C++ (32 B / nontrivial) con trỏ ẩn `rcx`/`rdi` | **không bitcast, không hứa by-value** |
| `optional<T>` | khác (tag trước vs sau) | Vyn trả `al`+`edx`, nhận tách trường (`edx`/`esi`); C++ Win `sret rcx` (kể cả 8 B), Linux gói 1 reg `rax`/`edi` | **không bitcast**; thunk nếu bắt buộc |
| `expected<T,E>` | khác (không union, 12 vs 8) | Vyn trả `al`+`edx`+`ecx`, nhận `rdx,r8`/`rsi,rdx`; C++ Win `sret rcx`/con trỏ ẩn `rcx` (kể cả 8 B), Linux 8 B `rax`/`rdi`, 16 B `rax`+`rdx`/`rdi`+`rsi` | **không bitcast**; thunk nếu bắt buộc |
| `hash_map`/`hash_set` | khác hẳn STL | Vyn trả `sret rcx`/`rdi`, nhận tách trường (`r9`/`rcx`, `r8`/`rdx`) | **không hứa interop** |
| `rt.__vyn_file` | 8 `{i64}` = con trỏ `FILE*` | truyền `i64` (một thanh ghi) — trùng con trỏ | giữ nguyên nội bộ, không export/không bitcast |

## 5. Quyết định từng kiểu

1. **`string`** — giữ bố cục 32 B `{ptr,len,cap,Arena}` và tên `string`; **không** bitcast sang
   `std::string` (MSVC/libstdc++/libc++ đều lệch); thunk chuyển đổi không áp cho tới khi có quyết
   định ngược lại. Ghi lại: các mục S3/S4/S9/S11/S12/S13/S14 cũ mô tả thiết kế khác — đã đánh dấu
   trong `STRING-VEC-ABI.md`.
2. **`vector<T>`** — giữ `{ptr,len,cap,Arena}`; **không** bitcast sang `std::vector<T>` (24 B).
3. **`slice<T>` ↔ `std::span<T>`** — layout 16 B khớp cả hai nền; by-value khớp **chỉ Linux**.
   Trên Win64 muốn nhận/trả `std::span` by value phải có thunk hoặc chờ A6 (phân loại MS x64).
   Không đổi tên `slice` → `span`; không gọi `slice` là `string_view` (libstdc++ đảo trường).
4. **`unique_ptr<T>`** — layout 8 B khớp `std::unique_ptr<T>`; chỉ dùng được như con trỏ thô khi
   qua biên, **không** by-value object (C++ nontrivial → invisible ref/sret; Vyn trả `rax`).
   Giữ tên; không hứa bitcast object.
5. **`optional<T>` / `expected<T,E>`** — giữ bố cục Vyn (tag đầu, không union); **không** bitcast.
   Nếu buộc phải qua biên theo giá trị thì viết thunk chuyển `hasValue`/payload ↔ tag-last và
   chờ G4. Ghi rõ S-F1 ảnh hưởng tới `sizeof` của struct lồng `Arena` (kiểu này không chứa
   `Arena` nên số ở trên không bị ảnh hưởng).
6. **`hash_map<K,V>` / `hash_set<T>`** — ABI riêng của Vyn; giữ tên `hash_map`/`hash_set`, không
   đặt `unordered_map`/`unordered_set`, không hứa interop.
7. **`rt.__vyn_file`** — giữ `{uint64 handle}` = `FILE*`, không export, không bitcast, không thunk.
8. **Mọi by-value aggregate khác** — chờ G4/A6, ngoại lệ `slice ↔ span` Linux ở trên.

## 6. Finding kèm theo (đầy đủ ở [FINDINGS-v0.7.0.md](FINDINGS-v0.7.0.md))

- **S-F1 (P0)** — `sizeof` phụ thuộc **thứ tự import** và struct có trường `Arena` bị tính **0
  byte**: `import string;` ⇒ `sizeof(string) = 24` (đáng lẽ 32); `import arena; import string;` ⇒
  32; `import vector; import string;` ⇒ 32; `struct Pre { Arena a; uint64 b; }` ⇒ 8 (đáng lẽ 16);
  `sizeof(Arena)` = 8 vẫn đúng; `new string()` cấp 32 B, `vector<string>` = 32,
  `optional<string>` = 40 đúng. Win = Linux. Nghi nguồn `ssize_` (`hir_builder.vyn:505`, `:2247`,
  `:2312`, đọc `:2774-2783`, vòng field `:2287-2300`).
- **S-F2 (P1)** — `slice<T>`: Win64 `--llvm` lỗi `type mangling is out of scope for H6.2b`
  (exit 1, partial IR vẫn có layout 16/8); Linux exit 0 nhưng `declare` trùng
  `_ZN5sliceIiE10Ev`/`_ZN5sliceIiE10E2[]` ⇒ clang từ chối `invalid redefinition of function`.
  Mirror `slicep` chứng minh layout/calling thoả thuận (16/8, làm tròn `rax+rdx`, tham số `rdx`/`rsi`).

## 7. Tái lập phần C++ đối chứng (§3, §4)

```powershell
$d = 'D:\AppData\Local\Temp\opencode\std8-probe'   # chứa stl.cpp, stl2.cpp, ref*.cpp
# Windows (MSVC STL, clang++ 21.1.6)
& 'D:\Cpp\Clang\bin\clang++.exe' -std=c++23 "$d\stl.cpp"  -o "$d\stl_win.exe";  & "$d\stl_win.exe"
& 'D:\Cpp\Clang\bin\clang++.exe' -std=c++23 "$d\stl2.cpp" -o "$d\stl2_win.exe"; & "$d\stl2_win.exe"
# hạ IR → asm đối chứng (đã dùng cho bảng §4.2)
& 'D:\Cpp\Clang\bin\clang++.exe' -std=c++23 -target x86_64-pc-windows-msvc -S -O2 `
    "$d\ref4.cpp" -o "$d\ref4_win.s"
```

```sh
# Linux (libstdc++, g++ 12.2 trong WSL Debian)
wsl -d Debian -e sh -c "cd /mnt/d/AppData/Local/Temp/opencode/std8-probe &&
  g++ -std=c++23 stl.cpp -o stl_linux && ./stl_linux &&
  g++ -std=c++23 stl2.cpp -o stl2_linux && ./stl2_linux"
```

`std8_layout.py` không phụ thuộc WSL: chỉ cần `clang++` (hoặc `IRIS_CLANG`) để hạ IR Vyn → asm.
Nó in bảng 123 dòng `| Kiem | Ket qua | Chi tiet |` và dòng cuối `123/123 dong dat, 0 dong do.`

## 8. Việc còn mở

- **S-F1/S-F2** chờ đội `ivyc` sửa (`hir_builder.vyn` / mangler `slice`); Iris không sửa mã Vyn.
- **S11** (bố cục cũ "một đặc tả, thunk ở biên" vs thực tế 0.7.0) — quyết định của dự án/Olympia.
- **By-value ngoài `slice↔span` Linux** — chờ G4/A6 (phân loại tham số C trong IR).
- **libc++** — chưa đo lại trong đợt này (giữ số H3).
