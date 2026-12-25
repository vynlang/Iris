# Bố cục bộ nhớ & ABI của `string` / `string_view` / `span<T>` / `vector<T>`

> ## ⚠️ Trạng thái 0.7.0 — đọc trước
>
> **Thực tế Vyn 0.7.0 đã vượt qua phần "bố cục Vyn" của trang này.** Bố cục chuẩn hiện hành và
> quyết định bitcast/thunk/tên nằm ở **[STD8-ABI.md](STD8-ABI.md)**; bug `sizeof`/`slice<T>` ở
> **[FINDINGS-v0.7.0.md](FINDINGS-v0.7.0.md)**.
>
> - Vyn 0.7.0 có `string` = **32 B** `{ptr@0, len@8, cap@16, Arena@24}` (không SSO),
>   `vector<T>` = **32 B** cùng 4 trường, `slice<T>` = **16 B** `{ptr@0, len@8}`. Vyn **không
>   còn `string_view` riêng** trong `std/` 0.7.0; `optional`/`expected` giữ bố cục Vyn riêng
>   (xem [EXPECTED-ABI.md](../EXPECTED-ABI.md)).
> - Hệ quả: **không bitcast** `string`/`vector<T>` sang `std::string`/`std::vector<T>` ở bất kỳ
>   thư viện nào; `slice<T>` khớp layout `std::span<T>` cả hai nền nhưng by-value chỉ khớp Linux.
>   Các mục S3/S4/S6/S7/S9/S11/S12/S13/S14 dưới đây mô tả **thiết kế đề xuất cũ**, không phải mã
>   đang chạy — trạng thái từng dòng ghi ở cột `TT` của bảng §0.
> - **Sửa** câu sai cũ: `std::string_view` của MSVC là `{ptr@0, len@8}` còn của **libstdc++ là
>   `{len@0, ptr@8}`** (cùng 16 B, **đảo trường**; đo lại 2026-12-25, `STD8-ABI.md` §3). Chỉ
>   `std::span<T>` mới `{ptr@0, len@8}` ở cả hai. Mọi chỗ bên dưới từng nói "string_view giống
>   nhau" đã được sửa theo số đo này.
> - Số đo C++ của MSVC/libstdc++/libc++ trong trang này vẫn là số đo thật của chúng; phần
>   "đối chiếu Vyn" là thứ đã thay đổi.

> **Nguyên tắc:** đây là thư viện chuẩn **của Vyn**, có ABI riêng — tên kiểu riêng, symbol
> riêng, bất biến riêng. Nó **không** phải `std::` của C++ và không vay ABI của ai.
>
> Nhưng Vyn đặt tên và bố cục theo C/C++ (bề mặt cú pháp của Vyn là C/C++; ngoại lệ duy nhất
> là C3), và một trong các mục tiêu của Vyn là **quan hệ với C++**. Vì vậy bố cục được *chọn*
> sao cho bit tương thích với STL của target, để chỗ nối chỉ cần một phép **bitcast**, không
> cần viết thêm một lớp adapter FFI nào.
>
> Rust xuất hiện trong tài liệu này **chỉ với vai trò thước đo chi phí** (mục tiêu số 2 của
> dự án), không phải nguồn của thiết kế. Không có `String`, `str`, `Vec`, `slice` trong
> từ vựng của Vyn.
>
> **Đo trên:** MSVC `cl.exe 19.51.36248`, `/std:c++20`, `x86` và `x64`, Release (/MD) và
> Debug (/MDd). **Và Linux thật:** WSL `Debian 12`, `g++ 12.2.0` x86_64 — `theory/linux_std.py`
> (§2.9). Mọi con số dưới đây là output máy; lệnh tái lập ở §10.
>
> **Một đặc tả, hai thunk** — ~~quyết định cũ của trang~~ (xem banner đầu trang): `span<T>` và
> `vector<T>` giống nhau giữa MSVC và libstdc++; **`string_view` thì không** — libstdc++ là
> `{len@0, ptr@8}` còn MSVC là `{ptr@0, len@8}` (cùng 16 B, đảo trường; đo lại 2026-12-25,
> `STD8-ABI.md` §3). Trong Vyn 0.7.0 không có `string_view` riêng và `string`/`vector<T>` không
> bitcast nên phần thunk dưới đây chỉ còn là **thiết kế đề xuất lịch sử**, không phải mã đang chạy.

## 0. Tóm tắt quyết định

| Mã | TT | Quyết định (đề xuất cũ) | Lý do / trạng thái 0.7.0 |
|---|---|---|---|
| **S1** | ❌ | `string_view` = `{ptr, len}` | **sai**: Vyn 0.7.0 **không còn `string_view`** trong `std/`; và libstdc++ `std::string_view` là `{len@0, ptr@8}`, chỉ MSVC mới `{ptr@0, len@8}` (đo lại, §2.9/sửa đính chính) |
| **S2** | ❌ | `span<T>` = `{ptr, len}` | Vyn 0.7.0 đổi thành **`slice<T>`** `{ptr@0, len@8}` 16 B — khớp `std::span<T>` layout cả 2 nền; by-value chỉ Linux khớp (STD8-ABI §4) |
| **S3** | ❌ | `string` = `{union{char buf[16]; char* ptr}; len; cap}` | Vyn 0.7.0: **32 B** `{ptr@0, len@8, cap@16, Arena@24}`, **không SSO** — khác MSVC lẫn libstdc++/libc++ |
| **S4** | ❌ | `vector<T>` = `{first, last, end}` | Vyn 0.7.0: **32 B** `{ptr@0, len@8, cap@16, Arena@24}` (4 trường) — khác `std::vector` 24 B |
| **S5** | ✅ | Chỉ `T` trivial qua biên ABI | giữ — `std::vector<T>` gọi `T::~T`; Vyn không có hook đó |
| **S6** | ❌ | `string`/`vector<T>` cấp bằng CRT heap; phía C++ phải /MD | Vyn 0.7.0 cấp qua **`Arena`** (trường `arena_`), không phải CRT heap; không hứa free chéo |
| **S7** | ❌ | Chỉ bitcast khi `_ITERATOR_DEBUG_LEVEL == 0` | **không áp**: Vyn 0.7.0 không bitcast `string`/`vector<T>` |
| **S8** | ✅ | `string` là kiểu **của Vyn**: symbol `Ustring@@`, không phải `V?$basic_string@…@std@@` | giữ — ABI riêng, tên riêng |
| **S9** | ❌ | Cấp phát theo cùng ngưỡng 15/31/47/… và 1.5x của MSVC | Vyn 0.7.0 **không SSO**, không cấp qua CRT — chính sách 1.5x không áp |
| **S10** | ✅ | Bố cục do Vyn **định nghĩa trước**, rồi *kiểm* xem có khớp STL không; STL đổi thì Vyn **không** đổi theo | giữ — nay là "đo và không hứa khớp" |
| **S11** | ⚠️ mở | **Một** bố cục cho mọi target; khác biệt nằm trong **thunk** ở biên | **mâu thuẫn với 0.7.0**: `string`/`vector<T>` không bitcast ở đâu để thunk; calling convention aggregate lệch C ABI trên cả 2 nền (L-F1/A6; `slice↔span` chỉ Linux khớp). Là **quyết định mở** của dự án/Olympia — xem STD8-ABI §0/§5 |
| **S12** | ❌ | `basic_string<C>` dùng cùng bố cục với `string` | Vyn 0.7.0 không có `basic_string<C>`/`wstring`/`u16string`/`u32string` trong `std/`; phần §2.8 là số của C++ |
| **S13** | ❌ | SSO = `16 / sizeof(C) - 1` ký tự | Vyn 0.7.0 không có SSO; phần đo 15/7/3 là của MSVC |
| **S14** | ❌ | Cấp `(cap + 1) * sizeof(C)` byte | không áp cho Vyn 0.7.0 (không `basic_string<C>`, cấp qua `Arena`) |

S10 là khác biệt then chốt so với "làm cho giống STL": nguồn chân lý là tài liệu này, không phải
`<xstring>`. Nếu bản MSVC sau đổi `std::string`, Vyn vẫn 32 byte và vẫn đúng; chỉ đường
bitcast là mất, và bộ test §9 sẽ **báo đỏ** thay vì âm thầm sai.

## 1. Hiện trạng: chưa có gì để tương thích

Khảo sát kho `vynlang/vyn` @ `dec8e07`:

- `spec/` **không** định nghĩa `string`, `string_view`, `span`, `vector` (tìm
  `string|Vec<` trong `spec/*.md` chỉ ra 6 dòng, toàn bộ là ví dụ `std::string_view` trong
  `ownership.md` và token `string_literal` trong `vyn05.md`).
- `selfhost/` **không** có kiểu chuỗi/vector nào: tìm `^struct (Str|String|Vec|…)` chỉ ra
  fixture trong `corpus/`. Compiler tự viết tay bằng `const char*` + đếm độ dài.

Nên đây là **thiết kế mới**, không phải tái cấu trúc, và không bị ràng buộc bởi cách self-host
đang làm. Cú pháp ngoại lai của C++ đi vào Vyn qua `import cpp <string>;` (spec `vyn05.md`
§5: `import_decl = "import" ( … | "cpp" ( "<" header ">" | string_literal ) ) ";"`) — nghĩa là
`std::string` tồn tại trong Vyn như **kiểu ngoại lai**, tách hẳn khỏi `string` của Vyn.

## 2. Bố cục thật của STL MSVC (đo)

### 2.1. Kích thước

| Kiểu | x64 (/MD) | x86 (/MD) | x64 (/MDd, IDL=2) | x86 (/MDd) |
|---|---|---|---|---|
| `std::string` | **32** | **24** | 40 | 28 |
| `std::vector<T>` | **24** | **12** | 32 | 16 |
| `std::string_view` | 16 | 8 | 16 | 8 |
| `std::span<T>` | 16 | 8 | 16 | 8 |

`alignof(std::string) = 8` (x64), `= 4` (x86). `string_view`/`span` không đổi trong Debug;
chỉ `string`/`vector` đổi vì thừa hưởng `_Container_base12`.

Điểm phải nhớ: **SSO trên x86 vẫn là 16 byte**, nên `sizeof(std::string)` x86 = 16 + 4 + 4 = 24,
không phải 12.

### 2.2. Vị trí trường (đọc từng word)

    x64: size=32  len@16  cap@24
    x86: size=24  len@16  cap@20

    struct <target>_string {
        union { char buf[16]; char* ptr; } bx;   // offset 0, 16 byte, CẢ HAI target
        size_t len;                              // offset 16 (x64: u64, x86: u32)
        size_t cap;                              // offset 24 (x64) / 20 (x86)
    };

`std::vector<T>` là `{ first, last, end }` — đo `d(last-first)=3`, `d(end-first)=10` sau
`reserve(10)` + 3 lần `push_back`.

### 2.3. Quy tắc SSO

    n= 0 sso=1 cap=15 off=0 w3=000000000000000f
    n=15 sso=1 cap=15 off=0 w3=000000000000000f
    n=16 sso=0 cap=31 off=…  w3=000000000000001f

- Ngưỡng: `cap <= 15` ⇒ dữ liệu **trong** đối tượng; `cap > 15` ⇒ word0 là con trỏ heap.
  Không có tag riêng — SSO được suy ra từ `cap`.
- `cap` của chuỗi SSO **luôn 15** (không phải `len`), chừa đúng byte 16 cho NUL.
- Chuỗi lớn: cấp `cap + 1` byte (n=100 ⇒ cap=111 ⇒ 112 byte, đo bằng hook `operator new`).

### 2.4. Chính sách tăng trưởng (để Vyn không cấp phát thêm khi hai bên cùng nối)

    append 1 ký tự : 15 -> 31 -> 47 -> 70 -> 105 -> 157        (1.5x, lần đầu gấp đôi)
    reserve(n)      : làm tròn lên chuỗi 15 + 16k: 31, 47, 63, 79, 95, 111, 159
    vector push_back: 1, 2, 3, 4, 6, 9, 13, 19, 28, 42          (1.5x)

### 2.5. Ba thư viện chuẩn, ba bố cục — và "clang" không phải một bố cục

Chốt trước cho khỏi nhầm: **clang không có thư viện chuẩn riêng**. Nó là compiler; thư viện
chuẩn là lựa chọn của target/flag — MSVC STL trên Windows, libstdc++ trên Linux (mặc định),
libc++ trên macOS/FreeBSD/Android.

Đo tại máy này, `clang++ 21.1.6`, target `x86_64-pc-windows-msvc`, **không** truyền `-stdlib`:

    sizeof(std::string)      = 32
    sizeof(std::string_view) = 16
    sizeof(std::vector<int>) = 24
    _ITERATOR_DEBUG_LEVEL    = 0
    symbol: ?take@@YAXV?$basic_string@DU?$char_traits@D@std@@V?$allocator@D@2@@std@@@Z

Tức clang **dùng MSVC STL** ở đây: cùng 32 byte, cùng symbol, cùng ngưỡng SSO. Với Vyn (D2) thì
không có vấn đề gì — "build bằng clang" và "build bằng MSVC" là **cùng một** thư viện chuẩn.

Nhưng libc++ (thư viện của LLVM, mặc định trên macOS/FreeBSD) thì khác hẳn: **24 byte**.

| | MSVC STL | libstdc++ (GCC) | libc++ (LLVM) |
|---|---|---|---|
| `sizeof` x64 / x86 | **32 / 24** (đo) | **32 / 24** (đo Linux thật, §2.9) | **24 / 12** |
| word 0 | `union{char buf[16]; char* ptr}` | `char* ptr` | `cap:63` + `is_long:1` |
| word 1 | `size_t len` | `size_t len` | `size_t len` |
| word 2 | `size_t cap` | `union{char buf[16]; size_t cap}` | `char* ptr` |
| word 3 | — | `—` | — |
| SSO khi | `cap <= 15` | `ptr == &buf` | `word0 & 1 == 0` |
| SSO chứa | 15 ký tự | 15 ký tự | 22 ký tự |
| tăng trưởng | 1.5x (đo: 15→31→47→70) | **2x** (đo: 15→30→60) | **2x**, rồi làm tròn mốc 8 B |
| cấp phát khi lớn | `cap + 1` byte | `cap + 1` phần tử | `align8(cap + 1)` |
| giải phóng | `operator delete` → `free` | `allocator::deallocate` | `allocator::deallocate` |
| họ symbol | `?$basic_string@…@std@@` | `NSt7__cxx1112basic_stringI…` | `NSt3__112basic_stringI…` |

**Sửa lần hai (2026-12-12), đo trên Linux thật.** Bản trước của bảng này viết libstdc++ là
"`ptr` ở word 0, SSO tự trỏ, 32/24". Đo lại trong WSL Debian (`g++ 12.2`) thì:
`ptr @0`, `len @8`, **`cap @16`** (union với `buf[16]`), SSO 15 ký tự ở **offset 16**, và
`std::string(5,'y').data()` = `&s + 16` — **không tự trỏ**. Cả ba word khớp tên nhưng `cap`
ở word 2 chứ không phải word 3. Vẫn sai bố cục như kết luận cũ, nhưng vì lý do khác: không
phải "con trỏ sai chỗ" mà là "**`cap` sai chỗ, và SSO chiếm vùng của `cap`**".

Nguồn (đọc mã nguồn upstream, không phải nhớ):

- **libstdc++** — `libstdc++-v3/include/bits/basic_string.h`: `_M_dataplus` dòng 229,
  `_M_string_length` dòng 230, `union { _M_local_buf[16]; _M_allocated_capacity }` dòng 236,
  `_M_is_local()` dòng 292 (so sánh con trỏ). Tăng trưởng: `bits/basic_string.tcc`,
  `_M_create_plus` dòng 144 — dòng 154–160 là `__capacity = 2 * __old_capacity`, dòng 164 cấp
  `__capacity + 1` ("leave room for NUL"). (nhánh `gcc-mirror/gcc` master)
- **libc++** — `libcxx/include/string`: `struct __long` dòng 876 (bitfield `__is_long_:1` +
  `__cap_:63`), `struct __short` dòng 887, `__min_cap` dòng 887, `union __rep` dòng 898;
  `__recommend` dòng 2290 (làm tròn 8 B, nhân đôi ở `__grow_by_and_replace` dòng 2705);
  `__set_long_cap`/`__get_long_cap` dòng 2197/2203. (nhánh `release/21.x`)
- **MSVC STL** — đo trực tiếp (§10).

Hệ quả cho S3, nói thẳng:

| Thư viện | Kích thước | Bitcast được? |
|---|---|---|
| MSVC STL | 32 / 24 | **có** — đúng thứ tự trường, đúng ngưỡng SSO |
| libstdc++ | 32 / 24 | **không** — trùng kích thước và trùng `ptr`@0, nhưng `cap` ở word 2 (Vyn: word 3), và SSO của libstdc++ chiếm chính vùng `cap` |
| libc++ | 24 / 12 | **không** — lệch cả kích thước lẫn thứ tự |

Điều này cũng cho thấy `sizeof` **một mình không đủ** làm cổng kiểm tra: libstdc++ khớp 32 byte
mà bitcast vẫn sai. Cổng đúng là kiểm **offset từng trường**, như `theory/stl_parity.py` đang làm.

### 2.6. `vector<T>`: cả ba thư viện lại giống nhau

| | MSVC STL | libstdc++ | libc++ |
|---|---|---|---|
| ba trường | `first, last, end` | `_M_start, _M_finish, _M_end_of_storage` | `__begin_, __end_, __cap_` |
| `sizeof` x64 / x86 | **24 / 12** (đo) | 24 / 12 | 24 / 12 |
| tăng trưởng | 1.5x (đo) | **2x** | **2x** |
| vector rỗng | `nullptr` ×3 | `nullptr` ×3 | `nullptr` ×3 |

Nguồn: MSVC đo (§10); libstdc++ `bits/stl_vector.h` — ba trường ở dòng 100–102, `_M_check_len`
ở dòng 2272 (dòng 2281: `if (__n < size()) __n = size();` — tức nhân đôi); libc++
`libcxx/include/__vector/vector.h` dòng 560–562.

Vì sao vector lại thống nhất còn string thì không: vector chỉ là **ba con trỏ liền nhau** + allocator
rỗng (EBO). Không có SSO, không union, không phụ thuộc endianness, không cờ ẩn trong capacity. Ba
thư viện không có chỗ nào để "sáng tạo" khác nhau — và không ai muốn.

| | Bitcast được với Vyn? |
|---|---|
| `vector<T>` | **cả ba** (MSVC, libstdc++, libc++) |
| `string` | **chỉ MSVC STL** |

Đây là chỗ tuyên bố "0 copy" mạnh nhất và yếu nhất nằm cạnh nhau: **vector 0 copy ở mọi
target**; **string 0 copy chỉ trên Windows (D2)**. Trên Linux `string` **phải** qua thunk
(§2.7) — bản trước của trang này viết "0 copy trên Linux sau khi thêm bảng libstdc++", câu đó
**sai** và đã xoá: cùng 32 byte và cùng `ptr`@0, nhưng `cap` ở word 2 làm mọi lần đọc `cap`
từ phía C++ nhận byte của buffer.

### 2.7. Ba bố cục khác nhau thì làm thế nào — **một kiểu, ba thunk** (S11)

Có hai lối, và chúng khác nhau ở chỗ đặt sự phức tạp:

| | **A. Một bố cục + thunk ở biên** (đề xuất) | **B. Mỗi platform một bố cục** |
|---|---|---|
| `sizeof(string)` | luôn 32 (x64), 24 (x86) | 32 / 32 / 24 tuỳ target |
| move/copy nội bộ Vyn | `memcpy` thuần | trên Linux phải dời `cap`+`buf` **mỗi lần** move |
| SSO | không tự trỏ | libstdc++/MSVC đều để `buf` trong union với `cap` ⇒ ràng buộc lan vào ngôn ngữ |
| bitcast ở biên | Windows: 0 lệnh; nơi khác: thunk | mọi nơi: 0 lệnh |
| compiler/std | một layout, truy cập trường trực tiếp | mọi truy cập trường đi qua bảng |
| rủi ro | thunk sai ⇒ test bắt | bố cục sai ⇒ UB im lặng |

Chọn **A**. Lý do quyết định: trên libstdc++ thì `buf` SSO **dùng chung 16 byte với `cap`**,
nên bố cục đó không có chỗ cho một `cap` độc lập như Vyn cần; nếu Vyn mượn nó thì *mọi* lần
move một `string` trong Vyn phải dời vùng 16 byte đó. Đó là thuế đánh vào toàn bộ chương
trình Vyn để tiết kiệm vài lệnh ở một chỗ ít xảy ra. Ngược lại, thunk chỉ tốn một lần ở biên.

Chi phí thunk — **0 cấp phát ở cả ba** (đo lại trên Linux thật, §2.9):

| Đích | chuỗi **lớn** | chuỗi **SSO** |
|---|---|---|
| MSVC | không có thunk (giống hệt) | không có thunk |
| libstdc++ | 3 word: `D.ptr←src.ptr, D.len←src.len, D.w3←src.cap` | `memcpy(D+16, buf, 16); D.ptr = D+16; D.len = len` |
| libc++ | `D.cap←cap|1; D.len←len; D.ptr←ptr` | `D[0]=len; memcpy(D+1, bytes, len+1)` |

Kể cả nhánh SSO chỉ là một `memcpy` ≤ 23 byte. Đường chuỗi dài là 3–4 lệnh `mov`, không nhánh
cấp phát, không gọi hàm ngoài. So với Rust (1 `malloc` + n byte mỗi hop) thì đây vẫn là 0 cấp
phát.

Chiều ngược lại (C++ → Vyn) đọc cùng bảng đó theo hướng ngược: nếu bên kia đang ở dạng lớn thì
lấy con trỏ, nếu đang SSO thì chép ≤ 23 byte vào `buf` của Vyn. Chuỗi lớn thì không cấp phát.

**Đã đo, không còn là suy đoán.** `theory/stl_parity.py` (§9) dựng bản mô phỏng byte-exact của
cả hai bố cục kia, chạy thunk cho mọi độ dài 0…64 ở cả x86 và x64, đếm `malloc`:

| Kiểm tra | x64 | x86 |
|---|---|---|
| vòng khứ hồi sai byte (T1/T2) | 0 | 0 |
| cấp phát khi Vyn → libc++ | **0** | **5** |
| cấp phát khi libc++ → Vyn | **7** | **0** |
| giữ nguyên con trỏ khi chuỗi lớn (T4) | ✓ | ✓ |
| cờ `is_long` ở bit 0 (T5) | ✓ | ✓ |

Hai con số khác 0 đó **không** nằm trong đường chuỗi dài — chúng là **cửa sổ SSO**: chuỗi dài
16…22 byte (x64) hoặc 11…15 byte (x86) là *lớn* với bên này nhưng *SSO* với bên kia, nên phải
một lần `malloc` để đổi nhà. Với libc++, cửa sổ **luôn nghiêng về phía bất lợi của x86** (10 <
15), với libstdc++ — cùng ngưỡng 15 — cửa sổ rỗng ở cả hai kiến trúc.

Và một bẫy chỉ lộ ra khi chạy thật: **libc++ lưu *allocation size* trong `cap_`, không phải
capacity** (`capacity = (cap_ & ~1) - 1`). Thunk ghi thẳng `cap` vào đó sẽ làm lệch 1 byte mỗi
lần khứ hồi — im lặng, không crash. Test khứ hồi bắt được ngay ở lần chạy đầu.
Ngược lại, libc++ có thể có `is_long=1` với chuỗi **ngắn** (sau khi `shrink/reserve`); khi đó
Vyn **không** biểu diễn được (không có dạng heap ≤ 15 byte) nên thunk phải chép về SSO và giải
phóng khối cũ — đây là trường hợp duy nhất chiều ngược lại `free`.

Bốn ràng buộc:

1. **Chỉ chuyển nhượng khi cùng heap** (§4). Khác CRT ⇒ luôn copy, không steal.
2. Chuyển theo giá trị: thunk ghi thẳng vào slot `sret` của bên gọi, không tạo bản trung gian.
3. ~~`string_view` **không cần** thunk — cả ba đều là `{ptr, len}` 16 byte (§2.5).~~ **Sai** với
   libstdc++: `std::string_view` ở đó là `{len, ptr}` (đảo trường; đo lại 2026-12-25). Chỉ
   `std::span<T>` mới `{ptr, len}` cả ba. (Vyn 0.7.0 dùng `slice<T>` cho tầng mượn.)
4. Với libc++ còn một cạm bẫy ngữ nghĩa: chuỗi 16–22 byte là **lớn** với Vyn nhưng **SSO** với
   libc++, nên thunk phải chọn dạng theo ngưỡng của **đích**, không theo ngưỡng của nguồn.

Việc phải làm nếu chấp nhận S11:

1. ✅ Bảng mô tả layout theo target — `{cap_offset, sso_rule, sso_cap, long_flag, cap_bias}` — là
   **dữ liệu cho bộ sinh mã**, không phải `#ifdef` rải trong std. (Phải có `cap_bias = -1` cho
   libc++) §9 đã dựng đủ ba dạng.
2. ✅ Mở rộng `theory/stl_parity.py`: thunk cho cả hai bố cục lạ, khứ hồi byte-exact 0…64 byte,
   đếm `malloc` (bảng trên).
3. ⬜ Linux/macOS cần CI thật; máy này chỉ kiểm được MSVC + mô phỏng.

### 2.9. Linux: đo **thật** bằng `theory/linux_std.py` (WSL Debian, g++ 12.2)

Trang này trước đây chỉ có mô phỏng cho libstdc++/libc++. Từ 2026-12-12 có phép đo thật:
`theory/linux_std.py` chạy một chương trình C++ **trong WSL Debian** (`g++ 12.2.0`,
`x86_64`, kernel `4.4.0-26100-Microsoft`), đọc từng word của object, và in kết quả JSON.
Nó **bác bỏ** hai câu của bản trước và giữ đúng một câu.

| # | Đo được trên Linux | Giá trị | Hệ quả cho Vyn |
|---|---|---|---|
| 1 | `sizeof(std::string)` / `alignof` | **32 / 8** | **trùng** MSVC ⇒ `sizeof` không phải cổng kiểm |
| 2 | word 0 là `ptr`? | **đúng** (`ptr`@0) | *cũng* trùng với Vyn (S3 đặt `ptr`@0) |
| 3 | word 1 là `len`? | **đúng** | trùng |
| 4 | word 2 là `cap`? word 3 là `cap`? | **word 2 = cap**, word 3 = 656 (rác) | **khác Vyn** — Vyn đặt `cap`@word 3 |
| 5 | SSO tối đa | **15 ký tự** | trùng S13 |
| 6 | `data()` của chuỗi SSO | `&s + 16` | `buf` ở offset 16, union với `cap` |
| 7 | con trỏ SSO có tự trỏ? | **không** (`sso_ptr_self = 0`) | **sửa bảng §2.5**: libstdc++ *không* tự trỏ |
| 8 | tăng trưởng `string` | **15 → 30 → 60 → 120** (2×) | khác MSVC (1.5×) |
| 9 | tăng trưởng `vector<int>` | **1 → 2 → 4 → 8 → 16 → 32** (2×) | khác MSVC (1.5×) |
| 10 | cấp phát cho 100 ký tự | **1 lần, 101 byte** = `cap + 1` | trùng S14 (`cap+1`), khác S9 (ngưỡng) |
| 11 | `vector<int>` 3 phần tử, `reserve(10)` | `last-first = 3`, `end-first = 10` | **bit giống hệt** ⇒ **không cần thunk** |
| 12 | symbol của `std::` | `_ZNSt7__cxx1112basic_string…` | không phải `??` (MSVC) ⇒ mangler phải biết target |

Từ mười hai dòng đó, câu trả lời cho "**một đặc tả, hai thunk**":

| | MSVC | libstdc++ | Thunk? |
|---|---|---|---|
| `string` | bit giống hệt | `cap`@2 thay vì @3 | **có**, 3 word (nhánh lớn) / `memcpy` 16 B (nhánh SSO) |
| `string_view` | `{ptr,len}` | **`{len,ptr}`** | **có** (đảo trường — sửa 2026-12-25) |
| `span<T>` | `{ptr,len}` | `{ptr,len}` | không |
| `vector<T>` | `{first,last,end}` | `{first,last,end}` | **không** |

Ghi chú 0.7.0: bảng trên là **giữa hai STL C++**. Vyn 0.7.0 `string` 32 B 4 trường và
`vector<T>` 32 B 4 trường **không bitcast** sang bảng này; `slice<T>` mới khớp `std::span<T>`
(xem `STD8-ABI.md`).

Nghĩa là "viết stdlib một lần" **đúng như thiết kế**, với đúng một ngoại lệ: `string` cần thunk
ở biên Linux. Chín trên mười kiểu xuất xưởng không cần — vì vector không có SSO, không union,
không phụ thuộc traits, và ba thư viện chuẩn không có chỗ nào để sáng tạo khác nhau.

Giới hạn của phép đo, nói rõ: máy này có WSL Debian nên đo được **libstdc++ x86_64 thật**;
**libc++ không** build được (thiếu header `<cstdio>` của libc++ trong distro), và **i686
Linux** chưa đo trực tiếp. Hai ô đó vẫn là mô phỏng của `stl_parity.py` và được đánh dấu như
vậy ở bảng §2.5. Khi có libc++, `linux_std.py` tự chạy thêm và bảng §2.9 sẽ có cột thứ hai.


| Kiểu | `sizeof(C)` | x64 (/MD) | x86 (/MD) | SSO (ký tự) | `cap()` chuỗi rỗng |
|---|---|---|---|---|---|
| `string` / `u8string` | 1 | 32 B, align 8 | 24 B, align 4 | 15 | 15 |
| `wstring` | 2 | 32 B, align 8 | 24 B, align 4 | 7 | 7 |
| `u16string` | 2 | 32 B, align 8 | 24 B, align 4 | 7 | 7 |
| `u32string` | 4 | 32 B, align 8 | 24 B, align 4 | 3 | 3 |

- `wchar_t` trên Windows là **2 byte**, không phải 4 (đo `sizeof(wchar_t) == 2`) ⇒ `wstring` và
  `u16string` **cùng bố cục, cùng ngưỡng**, nhưng vẫn là hai kiểu khác nhau (khác
  `char_traits`).
- SSO đúng bằng `16 / sizeof(C) - 1` ký tự ⇒ 15/7/3. Vẫn suy ra từ `cap` như S3, không cần tag:
  `cap <= 16/sizeof(C) - 1` ⇒ dữ liệu nằm trong object.
- Tăng trưởng, đo bằng **ký tự** (khác nhau theo `sizeof(C)` — xem S14):

      C=1: 15 -> 31 -> 47 -> 70 -> 105 -> 157
      C=2: 15 -> 23 -> 34 -> 51 ->  76        (sau 100 ký tự: cap 114)
      C=4:  3 ->  7 -> 11 -> 16 ->  24 -> 36 -> 54 -> 81   (sau 100: cap 121)

- Cấp phát: `(cap + 1) * sizeof(C)` byte. Đo: cap 114, C=2 ⇒ **230 B**; cap 121, C=4 ⇒ **488 B**.
- Chuyển nhượng chạy thật: khối do Vyn cấp bằng `operator new`, đóng gói `{ptr,len,cap}` rồi
  bitcast sang `std::wstring`/`std::u32string` — C++ đọc đúng nội dung, và khi `push_back` vượt
  `cap` thì **tự giải phóng khối của Vyn đúng một lần** rồi cấp khối `(cap+1)*sizeof(C)` mới.
  Đo trên cả ba cỡ phần tử, cả x64 và x86 (`theory/string_family.py`).

## 3. Thiết kế

### 3.1. "ABI riêng" nghĩa là gì — đo được, không phải khẩu hiệu

Điểm dễ hiểu nhầm: **không có** hai thư viện chuẩn nào chia sẻ symbol với nhau — kể cả trong
cùng một STL. Đo bằng `cl /FA` trên một TU khai báo năm hàm, tất cả cùng nhận một chuỗi:

| Kiểu tham số | Symbol (output nguyên văn) |
|---|---|
| `std::string` | `?f_std@@YAXV?$basic_string@DU?$char_traits@D@std@@V?$allocator@D@2@@std@@@Z` |
| `std::pmr::string` | `?f_pmr@@YAXV?$basic_string@DU?$char_traits@D@std@@V?$polymorphic_allocator@D@pmr@2@@std@@@Z` |
| `std::wstring` | `?f_wide@@YAXV?$basic_string@_WU?$char_traits@_W@std@@V?$allocator@_W@2@@std@@@Z` |
| `std::u16string` | `?f_u16@@YAXV?$basic_string@_SU?$char_traits@_S@std@@V?$allocator@_S@2@@std@@@Z` |
| `string` (Vyn) | `?f_vyn@@YAXUstring@@@Z` |

Bốn dòng đầu **đều là STL của MSVC**, và vẫn là bốn họ symbol khác nhau. Sang libstdc++/libc++
thì không còn chữ nào giống nữa. Đo trên Linux thật (§2.9, dòng 12): symbol `std::string` là
`_ZNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEE…` — và có thêm một **tag ABI** trên biến
toàn cục: `std::string g;` cho `_Z2gsB5cxx11`, tức `[abi:cxx11]`. Tag đó là một phần của tên
mangled, nên C++ dựng bằng `_GLIBCXX_USE_CXX11_ABI=0` sẽ **không** link được với C++ dựng mặc
định — dấu hiệu rằng họ tên của `std::string` trên Linux còn phụ thuộc cả **cấu hình build**,
không chỉ thư viện. Nên "Vyn có symbol riêng" **không phải** cái giá của việc tách khỏi C++: đó
là điều kiện bình thường của mọi thư viện chuẩn. Thứ duy nhất các bên phải thoả thuận là **bố
cục**, không phải tên.

Về phía Vyn, "bỏ `std::` ở đầu" đúng theo nghĩa đen: kiểu tên `string`, symbol `Ustring@@`,
không có `basic_string`, không `char_traits`, không allocator trong chữ ký — vì `string` của
Vyn **không** tham số hoá theo traits/allocator. Đó là quyết định thiết kế, không phải thiếu sót.

Hệ quả:

| | Hệ quả |
|---|---|
| **Tên** | hàm Vyn nhận/trả `string` có symbol riêng; C++ muốn gọi phải khai báo đúng kiểu `string` (header mirror do Vyn sinh), không dùng `std::string` thay thế |
| **Bit** | hai kiểu **cùng bố cục** trên target MSVC ⇒ chuyển giá trị = cast, không copy |
| **Bất biến** | do Vyn định nghĩa (§3.3), không phải do `<xstring>` |
| **Cấp phát** | do Vyn định nghĩa (§4), không phải `std::allocator` |

Nói cách khác: **hai cái tên, một hình dạng**. Chỗ nối C++ không cần lớp adapter vì không có gì
để chuyển đổi — chỉ có một lần đọc lại cùng 32 byte dưới tên khác.

Ghi chú: để symbol đúng là `Ustring@@`, header mirror phải khai `struct string` ở phạm vi toàn
cục. Nếu TU của người dùng đã có `::string`, buộc phải đổi tên — và symbol đổi theo. Đó là ràng
buộc của "bỏ `std::`", không phải lỗi của thiết kế; tài liệu này chọn đúng như vậy.

### 3.2. Bốn kiểu

> **Đề xuất cũ — Vyn 0.7.0 đã làm khác.** Thực tế 0.7.0 (`STD8-ABI.md` §2):
> `string` = 32 B `{ptr, len, cap, Arena}` (không SSO), `vector<T>` = 32 B cùng 4 trường,
> `slice<T>` = 16 B `{ptr, len}` (không có `string_view` riêng). Khối dưới đây giữ lại để đối
> chiếu lịch sử, **không** phải bố cục đang chạy.

    // tầng mượn — con trỏ + độ dài, không sở hữu
    struct string_view { const char* ptr; size_t len; }        // 16 B / 8 B
    struct span<T>     { T* ptr;           size_t len; }        // 16 B / 8 B

    // tầng sở hữu
    struct string {                                             // 32 B / 24 B
        union { char buf[16]; char* ptr; } bx;
        size_t len;
        size_t cap;
    }
    struct vector<T> { T* first; T* last; T* end; }             // 24 B / 12 B

`string`/`vector<T>` **không** có tham số traits/allocator. Đây là điểm khác `std::` có chủ
đích: nó làm chữ ký ngắn, symbol ngắn, và loại bỏ hẳn một trục biến thiên (allocator) khỏi ABI.

### 3.3. Bất biến của `string` — hợp đồng với mọi hàm STL

Vi phạm là UB phía C++:

| # | Bất biến | Ghi chú |
|---|---|---|
| I1 | `bx.ptr[len] == 0` | `c_str()`/`data()` của C++ giả định NUL cuối |
| I2 | `len <= cap` | |
| I3 | `cap >= 15` **luôn luôn** | kể cả chuỗi rỗng; MSVC khởi tạo `cap=15` |
| I4 | `cap <= 15` ⇒ dữ liệu ở `bx.buf`, **không** đọc `bx.ptr` | nhánh "lớn" là `cap > 15` |
| I5 | `cap > 15` ⇒ `bx.ptr` là con trỏ heap, vùng cấp phát `cap + 1` byte | byte `cap+1` là NUL dự phòng |
| I6 | word thứ hai của `bx` (byte 8..15) không được đọc; Vyn đặt 0 | đo: mọi chuỗi lớn của MSVC có word1 = 0 |
| I7 | Vùng nhớ do `malloc` cấp, không `new`, không arena riêng | xem §4 |

`vector<T>`: `first <= last <= end`, `end - first` là capacity, `T` trivial; vector rỗng có
cả ba con trỏ `nullptr`.

### 3.4. Vì sao chỉ cần đúng thứ tự trường

`std::string` không có tag: SSO hay heap suy ra **từ `cap`**. Nên một khối 32 byte do Vyn dựng,
với `cap` đúng, **là** một `std::string` hợp lệ — không cần constructor, không cần placement
new. Đã kiểm bằng probe (§10):

    [1] sso-adopt   len=5 cap=15 str='hello' c_str='hello'
    [2] heap-adopt  len=20 cap=40 str='heap-owned-by-malloc'
    [3] split       ptr=… size=100 res=111  (sso=0)

[2] là khối do `malloc` cấp bị **huỷ tử của `std::string` giải phóng** — chứng minh cả hợp
đồng cấp phát (§4), không chỉ bố cục.

### 3.5. Cái giá phải nói rõ

1. **Phụ thuộc chi tiết triển khai của target.** MSVC giữ bố cục này ổn định từ VS2010, nhưng
   nó không phải hợp đồng chuẩn. Vì vậy S10: Vyn định nghĩa trước, và bộ test §9 báo đỏ nếu lệch.
2. **Chỉ MSVC STL là bit tương thích.** libstdc++ trùng kích thước (32) nhưng thứ tự trường
   khác (`ptr@0, len@8, union{cap,buf}@16`) và phát hiện SSO bằng `ptr == &buf`; libc++ thì
   24 byte (§2.5). Trên Windows (D2) cả MSVC lẫn clang đều dùng MSVC STL nên không phải lo; các
   target khác cần bảng riêng — **cơ chế** (mỗi target một bảng) là quyết định ở đây, không phải
   bản thân con số 32.
3. **SSO 15 ký tự** thay vì 22–23 nếu tự do thiết kế. Đổi lại: chuỗi ≤ 15 ký tự (tên, khoá,
   nhãn — đa số trường hợp) không cấp phát ở **cả hai** phía.

### 3.6. `basic_string<C>` — một kiểu, bốn bí danh

- Chỉ **một** kiểu generic: `basic_string<C>`. Bí danh: `string` = `basic_string<u8>`,
  `wstring` = `basic_string<wchar>`, `u16string` = `basic_string<u16>`,
  `u32string` = `basic_string<u32>`.
- Bố cục y hệt S3, chỉ khác đơn vị: `{ union { C buf[16]; C* ptr }; size_t len; size_t cap }`
  với `len`/`cap` là **số ký tự**, không phải số byte (S12).
- Bất biến: NUL ở `len` (trong `buf[len]` hoặc `ptr[len]`); `cap` của chuỗi SSO **luôn** bằng
  `16/sizeof(C) - 1`, không phải `len` (S13) — nếu Vyn đặt `cap = len` thì C++ sẽ coi chuỗi 3
  ký tự `u32` là "đầy" và cấp phát lại ngay.
- `wstring` và `u16string` **cùng bố cục nhưng khác kiểu** — giống MSVC (`char_traits<wchar_t>`
  ≠ `char_traits<char16_t>`). Vyn phải giữ chúng khác kiểu để không cho phép gán chéo.
- Cấp `(cap + 1) * sizeof(C)` byte qua CRT động (S6a), giải phóng cùng đường.
- **Không** hứa khớp từng bước tăng trưởng với MSVC khi `sizeof(C) != 1` (S14): dãy đo được ở
  §2.8 không suy ra được một công thức sạch. Hứa: ngưỡng SSO, đơn vị `cap`, kích thước cấp phát.
  Hệ quả phải nói rõ: nếu C++ `push_back` vào chuỗi **do Vyn cấp**, có thể có **một** lần cấp
  lại — đo vào `ABI-CALL-COST.md` khi có số, không giấu.

## 4. Hợp đồng cấp phát — phần dễ hỏng nhất

Chuyển nhượng chỉ an toàn nếu bên nhận giải phóng đúng cách bên cho đã cấp. Chuỗi lớn của MSVC
bị giải phóng bằng `operator delete` → `free` của CRT **động** (ucrt).

| Mã | Quy tắc |
|---|---|
| **S6a** | `string`/`vector<T>` cấp bằng `malloc`/`realloc`/`free` của CRT động (`ucrtbase`) — không `new`, không arena riêng |
| **S6b** | Cấm qua biên khi Vyn dùng `--crt-static` (mỗi module một heap ⇒ free chéo là hỏng) |
| **S6c** | Cấm khi phía C++ dùng `/MT` hoặc thay `operator new` toàn cục bằng arena của nó |
| **S6d** | Cấm `std::pmr::string`/`basic_string` với allocator riêng: allocator **nhúng trong đối tượng**, bố cục khác hẳn |
| **S6e** | Hai bên cùng CRT: cùng `/MD` và cùng phiên bản ucrt |

Đã đo: `malloc` cấp → `std::string` nhận → huỷ tử C++ giải phóng → không rò rỉ, không crash,
trên cả x86 và x64.

**Cổng kiểm tra ở biên** (header mirror do Vyn sinh):

    static_assert(sizeof(string) == 32 && alignof(string) == 8);
    static_assert(sizeof(std::string) == sizeof(string));      // chỉ khi bật bitcast
    #if _ITERATOR_DEBUG_LEVEL != 0
    #error "vyn std types require _ITERATOR_DEBUG_LEVEL=0"
    #endif

S7 chỉ có nghĩa nếu nó chặn được lúc biên dịch: Debug build **không build được** header, thay vì
hỏng âm thầm ở runtime.

## 5. Mặt API ở biên — ba động từ

Kiểu ngoại lai vào Vyn bằng `import cpp <string>;`, `import cpp <vector>;` (spec `vyn05.md`
§5). `std::string` khi đó là **một kiểu khác** `string`, dù bit giống nhau — nên chuyển đổi
luôn là hành động **tường minh**, không có ép ngầm.

| Động từ | Vyn | Ý nghĩa | Chi phí |
|---|---|---|---|
| **borrow** | `s.as_view() -> string_view`; `v.as_span() -> span<T>`; `s.as_std_view() -> std::string_view` | nhìn, không sở hữu | 0 |
| **move** | `string::from_std(std::string) -> string`; `s.into_std() -> std::string` | chuyển quyền sở hữu | 32 B memcpy (x64) / 24 B (x86) |
| **copy** | `string::from(string_view)`, `vector<T>::from(span<T>)` | sao chép | 1 cấp phát + n byte |

Quy tắc thiết kế API để chi phí thực tế tiến về 0:

- **Tham số**: nhận `string_view` / `span<T>` theo giá trị; **không** nhận `string`/`vector<T>`
  trừ khi hàm thật sự lấy quyền sở hữu. Phía C++ thấy `std::string_view`/`std::span` — cũng 0.
- **Trả về**: trả `string`/`vector<T>` theo giá trị; ABI MSVC x64 trả 32 B/24 B qua `sret`
  (`TYPE-MAP.md` §4), tức một `memcpy` vào stack bên gọi, không cấp phát thêm.
- **Không** đặt `std::string` trong chữ ký nếu `string_view` là đủ. Mỗi lần `std::string` xuất
  hiện trong chữ ký là một lần ai đó phải quyết định ai sở hữu.

### 5.1. Chuyển đổi là cast, không phải hàm

Vì hai kiểu cùng bit, `from_std`/`into_std` không chứa vòng lặp: chúng là `memcpy` 32 byte,
và sau khi inline thì thường còn 4 lệnh `mov` (hoặc 0, nếu đối tượng được trả trong `sret`).
Đoạn mã sinh ra không có `call` — đây là điểm khác căn bản so với một lớp adapter viết tay.

## 6. Chi phí: Vyn so với Rust (thước đo, không phải nguồn thiết kế)

Cùng một phép đo trên cùng máy: đếm `operator new` và số byte cấp phát.

| Thao tác | Rust (an toàn) | Rust (`unsafe`) | Vyn |
|---|---|---|---|
| `&str` → `std::string_view` | 0 cấp phát, 0 copy | 0 / 0 | **0 / 0** (`string_view`) |
| `String` → `std::string` | 1 cấp phát + n byte | *không có đường chuẩn*: C++ không dựng được `std::string` từ raw parts | **0 / 0** (32 B) |
| `std::string` → `String` | 1 cấp phát + n byte | `Vec::from_raw_parts` 0 cấp phát, nhưng phải "quên" đối tượng C++ và cấm C++ dùng lại | **0 / 0** |
| `Vec<T>` → `std::vector<T>` | 1 cấp phát + n·sizeof(T) | bitcast **không được**: Rust `(ptr,cap,len)` ≠ MSVC `(first,last,end)` | **0 / 0** (`vector<T>`) |
| `std::vector<T>` → `Vec<T>` | 1 cấp phát + n·sizeof(T) | `from_raw_parts`, cùng ràng buộc | **0 / 0** |
| mỗi hop qua shim `extern "C"` | +1 lần chuyển đổi mỗi chiều | — | **0** (gọi trực tiếp, không shim) |

Số đo thật cho chuỗi 100 ký tự:

    -- 1. Vyn -> C++ : adopt (bitcast 32 bytes) --
       allocs vyn=0 cxx=0 bytes=0 len=100
    -- 3. Rust-style : (ptr,len) -> std::string (always copies) --
       allocs=1 bytes=112 len=100

Chuỗi 100 byte: bên C++ cấp **112 byte** (cap 111 + NUL) và copy 100 byte. Vyn: 0 byte, 0 copy.

Trên chuỗi N hop (API C++ nhận `std::string` theo giá trị — kiểu API phổ biến nhất):

| | cấp phát | byte copy | tầng chuyển đổi |
|---|---|---|---|
| Rust qua shim C | N | N × L | 2N |
| Vyn | **0** | **0** | **0** |

Đây là toàn bộ nội dung định lượng của tuyên bố "rẻ hơn Rust". Nó **không** nói Vyn gọi hàm
nhanh hơn; nó nói **không có phép biến đổi dữ liệu nào xảy ra**: chi phí của cả chuỗi gần bằng
chi phí một lần cấp phát duy nhất lúc tạo chuỗi.

### 6.1. Chỗ Vyn *không* hơn Rust

Nói cho cân, để tài liệu không thành quảng cáo:

- `&str` ↔ `string_view`: **hoà**. Cả hai đều 0 chi phí.
- Rust đạt được 0 cấp phát bằng `unsafe` + `from_raw_parts` cho **một** chiều của vector. Cái
  Rust không có là *đường an toàn* và *chiều còn lại*.
- Nếu chuỗi ≤ 15 ký tự và chỉ qua biên một lần, chênh lệch là một lần `malloc` (~50–100 ns).
  Tuyên bố chỉ có nghĩa với **chuỗi dài N hop**, đúng như cách nó được phát biểu.

## 7. `vector<T>` và `span<T>`

> **Trạng thái 0.7.0:** `vector<T>` của Vyn là **32 B** `{ptr, len, cap, Arena}` — **không**
> bitcast sang `std::vector<T>` (24 B); tầng mượn của Vyn là `slice<T>` ↔ `std::span<T>` (layout
> khớp, by-value chỉ Linux). Các dòng dưới đây là thiết kế đề xuất cũ.

- `vector<T>` = `{first, last, end}`, giống hệt `std::vector<T>` — **cả ba** thư viện chuẩn
  (MSVC, libstdc++, libc++) đều dùng đúng hình dạng này (§2.6), nên vector bitcast được ở mọi
  target, không như `string`.
- **Chỉ `T` trivial.** `std::vector<T>` gọi `T::~T` khi huỷ, và khi grow thì move-construct
  từng phần tử (đo được: 3 move + 3 dtor cho 3 phần tử, 0 copy — `NONTRIVIAL-ELEM-ABI.md` §4).
  Vyn **không có** cách nào viết điều đó: không cú pháp gọi dtor tường minh, không move ctor, và
  copy là bit-copy. Nên bộ sinh mã phải từ chối ở biên. Cho phép: số nguyên, số thực, con trỏ,
  `enum`, struct chỉ chứa các loại trên. Hệ quả đo được: `vector<string>` **cùng** 24 B (x64) /
  12 B (x86) với `vector<int>` nhưng huỷ phải gọi `~string()` từng phần tử — xem
  [NONTRIVIAL-ELEM-ABI.md](NONTRIVIAL-ELEM-ABI.md) §1–§4. Gỡ hạn chế này cần drop glue ở
  compiler, không phải đổi bố cục.
- **Cấm `vector<bool>`**: MSVC dùng proxy bit, không có `T*`. Đây không phải vector.
- `span<T>` ↔ `std::span<T>`: 16 byte, `{ptr, len}`; đã `static_assert` + memcpy qua lại.

## 8. Khi nào KHÔNG bitcast

> **0.7.0 chốt:** `string`/`vector<T>` **không** bitcast sang `std::string`/`std::vector<T>` ở
> bất kỳ thư viện nào (kể cả MSVC); `slice<T>` bitcast layout được với `std::span<T>` cả hai
> nền nhưng chỉ by-value trên Linux. Bảng dưới là quy tắc của thiết kế đề xuất cũ.

| Tình huống | Xử lý |
|---|---|
| Build nội bộ Vyn, không qua C++ | vẫn dùng bố cục này (S10) — không có "chế độ thứ hai" |
| Phía C++ build /MDd (IDL>0) | header `#error`; bảng bố cục debug **hoãn** |
| `string` → libstdc++ | cùng 32 B, cùng `ptr`@0, nhưng Vyn đặt `cap`@word 3 còn libstdc++ đặt @word 2 (SSO dùng chung vùng đó) ⇒ **thunk S11**, không bitcast (§2.9) |
| `string` → libc++ | 24 B (x64) / 12 B (x86) ⇒ **không** bitcast; cần bảng bố cục thứ hai nếu muốn 0 copy |
| `vector<T>` → libstdc++/libc++ | **bitcast được** (§2.6); chỉ cần `T` trivial |
| `--crt-static` | cấm qua biên (S6b) |
| API C++ nhận allocator riêng / `pmr` | chỉ borrow (`string_view`), không chuyển nhượng |

## 9. Kế hoạch kiểm chứng

Tiêu chí nghiệm thu (kiểm tự động, không đọc bằng mắt):

1. `sizeof`/`alignof`/`offsetof` khớp bảng §2.1–2.2 trên **cả x86 và x64** — kiểm **offset từng
   trường**, không chỉ `sizeof`: libstdc++ khớp 32 byte mà thứ tự vẫn sai (§2.5).
2. `sizeof(string) == sizeof(std::string)`; symbol `Ustring@@` ≠ symbol `basic_string`.
3. Khối do Vyn dựng đưa cho `std::string` đọc đúng; `std::string` thật đọc qua `string` đúng
   `ptr/len/cap`.
4. Đường move: **0** lần `operator new`.
5. Nối thêm 1 ký tự sau khi move (còn capacity) không cấp phát lại.
6. Vòng ngẫu nhiên `len ∈ [0, 4096]`: `string → std::string → string` giữ nguyên byte, không rò rỉ.
7. Header mirror từ chối biên dịch khi `_ITERATOR_DEBUG_LEVEL != 0`.
8. Nếu thêm target POSIX: `string` **không** bitcast được sang libstdc++ (khớp `sizeof` 32 B và
   `ptr`@0, nhưng `cap` lệch một word — đo ở §2.9); `vector<T>` bitcast được với cả libstdc++ lẫn
   libc++. Cổng: `python theory/linux_std.py` — chạy C++ **thật** trong WSL, không mô phỏng.
9. Thunk S11 (§2.7): khứ hồi **byte-exact** cho mọi `len ∈ [0, 64]`, cấp phát đúng như bảng cửa sổ
   SSO, và cờ `is_long` của libc++ nằm ở bit 0.
10. `basic_string<C>` (§2.8, §3.6): với `C ∈ {1, 2, 4}`, trên **cả hai** target — `sizeof`/`align`
    khớp; `cap()` chuỗi rỗng = `16/sizeof(C) - 1`; khối SSO do Vyn dựng đọc/`push_back` được;
    khối heap do Vyn cấp bị C++ **giải phóng đúng một lần** khi vượt `cap`, và khối mới đúng
    `(cap + 1) * sizeof(C)` byte; `sizeof(wchar_t) == 2`.

Hiện thực: `theory/stl_parity.py` (mục 1–9) và `theory/string_family.py` (mục 10). Kết quả hôm nay:

    OK   x64  string size                      got=32       want=32
    OK   x64  cap offset                       got=24       want=24
    OK   x64  adopt allocations (A6)           got=0        want=0
    OK   x86  string size                      got=24       want=24
    OK   x86  cap offset                       got=20       want=20
    OK   x64  thunk cxx sso (T3)               got=22       want=22
    OK   x64  thunk roundtrip (T1/T2)          got=0        want=0
    OK   x64  thunk alloc to cxx (T2)          got=0        want=0
    OK   x64  thunk alloc from cxx (T2)        got=7        want=7
    OK   x86  thunk cxx sso (T3)               got=10       want=10
    …
    54/54 kiem tra dat
    => parity dung: string/vector co the bitcast sang std::string/std::vector

và họ `basic_string<C>`:

    54/54 kiem tra dat
    => parity dung: string/vector co the bitcast sang std::string/std::vector

Dòng `=> parity dung` đó nói về **MSVC** — `stl_parity.py` chỉ đo target MSVC. Đọc nó như
"bitcast được ở mọi target" chính là chỗ bản trước của trang này hiểu sai; §2.9 là chỗ sửa:
trên Linux `string` **không** bitcast được (chỉ `vector<T>` là bitcast được).

và họ `basic_string<C>`:

    92/92 kiem tra dat

## 10. Tái lập

    # MSVC: sinh probe.cpp, biên dịch + chạy cho x86 và x64, đối chiếu 54 con số
    python theory/stl_parity.py

    # họ basic_string<C>: 92 con số cho C = 1, 2, 4 byte, x86 + x64
    python theory/string_family.py

    # Linux THAT (WSL Debian + g++ 12.2): layout, SSO, tang truong, mangled name
    python theory/linux_std.py

    # giữ lại probe để xem tay
    python theory/stl_parity.py --keep .\out
    .\out\probe_x64.exe
    .\out\probe_x86.exe

Mọi bảng trong §2 và §6 đều đọc ra từ `probe.cpp` do script sinh. Riêng bảng symbol ở §3.1 đo
bằng `cl /FA` trên một TU khai báo song song `struct string` và `std::string` (đã làm, output
nguyên văn ở §3.1).

**Giới hạn của phép đo — phần này đã thay đổi, đọc kỹ:**

| Phép đo | Bản trước | Bây giờ |
|---|---|---|
| MSVC STL layout | thật (`cl.exe`) | thật (`cl.exe`) — không đổi |
| libstdc++ layout/SSO/tăng trưởng | **mô phỏng** | **thật**: `theory/linux_std.py`, g++ 12.2 trong WSL, x86_64 |
| libc++ | mô phỏng | mô phỏng (distro chưa có header libc++) |
| thuật toán thunk S11 | mô phỏng byte-exact | mô phỏng byte-exact (chưa chạy với `.so` thật) |
| i686 Linux | mô phỏng | mô phỏng (mới đo x86_64) |

Được chứng minh thêm từ 2026-12-12: bố cục libstdc++ **x86_64 thật** khớp với cái §2.5 mô tả
sau khi sửa (`ptr`@0, `len`@8, `cap`@16, SSO 15 ký tự ở offset 16, **không** tự trỏ). Chưa được
chứng minh: thunk chạy với `libstdc++.so` thật hai bên link — việc đó cần `abi_fixtures.py`
chạy trên Linux, tức chờ G1/G2/G4.

Môi trường đo: MSVC `19.51.36248` (VS 18), Windows SDK `10.0.26100.0`. Linux: WSL
`Debian 12 (bookworm)`, `g++ 12.2.0-14+deb12u1`, `x86_64`, kernel `4.4.0-26100-Microsoft`.

