# Thiết kế symbol / name mangling (Iris — ABI-SYMBOLS)

> **Kho:** tài liệu này sống ở kho `vyn-iris` (chỉ tài liệu). Mọi đường dẫn
> `selfhost/…`, `spec/…`, `docs/…` trỏ vào **kho vynlang/vyn** tại commit `dec8e07`
> (nhánh `i1-review-findings`, `vyn 0.6.0`).

> Đo bằng `selfhost/bootstrap/vyn-stage0.exe` (seed `0.5.0 (1707dd08d832)`) và
> `clang++ 21.1.6`. Tài liệu mẹ: [ABI-MAP.md](ABI-MAP.md).

## 1. Hợp đồng hiện tại

Chỉ có **một** hàm sinh tên: `emit_mangled_name` (`selfhost/codegen/emitter.vyn:2226-2291`)
và một bảng mã kiểu con `emit_mangle_type` (`:2019-2085`). Cả hai đều cứng, không đọc
`--target`.

Hình dạng hàm tự do / method hôm nay:

```
"?" <name> "@" <scope> "@" "@" "Y" <ret> <param>* "@Z"
                              ^   ^     ^
                              |   |     +-- mã kiểu của giá trị trả về
                              |   +-------- luôn là 'Y', không có access/callconv
                              +------------ '@' thứ hai đóng scope
```

Constructor / destructor (`emitter.vyn:2246-2262`):

```
"?0" <Class> "@" "@" "AE" "X" "AAV" <param>* "@Z"     // ctor, 'X' = void
"?1" <Class> "@" "@" "AE" "X" "AAV" "@Z"              // dtor, 'this' luôn là AAV
```

Quan sát: `AE` ở đây **không** phải cặp access/callconv của MSVC; nó chỉ là hai ký tự
cố định do code chọn. Bảng mã kiểu (`:2019-2085`):

| Kiểu Vyn | Mã in ra | Ghi chú |
|---|---|---|
| `int8_t` / `uint8_t` | `C` / `E` | |
| `int16_t` / `uint16_t` | `F` / `G` | |
| `int32_t` / `uint32_t` | `H` / `I` | |
| `int64_t` / `uint64_t` | `_J` / `_K` | |
| `int128_t` / `uint128_t` | `_J` | ⚠️ mất dấu, trùng `int64_t` |
| `size_t` / `uptr_t` | `_K` | |
| `ptrdiff_t` | `J` | |
| `float16_t` / `float32_t` / `bfloat16_t` | `M` | |
| `float64_t` / `float128_t` | `N` | ⚠️ `float128` trùng `float64` |
| `bool` | `_N` | |
| `char` / `short` / `int` / `long` / `long long` | `D` / `F(G)` / `H(I)` / `J(K)` / `_J(_K)` | ngoặc = bản unsigned |
| `void` | `?A` | nhưng **return** void in `X` (đặc biệt trong `emit_mangled_name`) |
| `max_align_t` | `PEAV` | |
| `T&` (kể cả `const T&`) | `AAV` | dùng chung cho **mọi** kiểu tham chiếu |
| `T*` (kể cả `T**`, `const T*`) | `PAV` | dùng chung cho **mọi** con trỏ |
| mảng `T[N]` | `PAV` | H10.6 (C10): decay thành con trỏ ở call site |
| struct by value | `H` | **trùng với `int32_t`** — xem §3 |
| unscoped enum | mã của kiểu nền | |
| scoped enum `E` | `W4` `E` `@@` | không có tiền tố namespace |

Ví dụ đo được (đúng nguyên văn output `--llvm`):

```llvm
define i32        @"?g@@YHH@Z"(i32 %0, i32 %1)                   ; int32 g(int32, int32)
define i64        @"?use_big@@Y_JH@Z"(%struct.Big %arg0)        ; struct Big by value
define %struct.Big @"?make_big@@YH_J@Z"(i64 %arg0)               ; trả struct Big
define i32        @"?area@Shape@@YHAAV@Z"(ptr %arg0)            ; method, this = AAV
define void       @"?0Square@@AEXAAVH@Z"(ptr %arg0, i32 %1)      ; ctor
define void       @"?1Shape@@AEXAAV@Z"(ptr %arg0)                ; dtor
```

`extern "C"` không mangle (`:2294-2303`); `main` của người dùng đổi tên thành
`vyn_main` (có wrapper `main` gọi vào) — cả hai đều là quy ước nội bộ, không thuộc ABI.

Bảng ánh xạ từng kiểu Vyn ↔ C++ (ILP32/LLP64, mã đúng đo bằng MSVC thật, mã Vyn phát
hiện tại, trạng thái V1–V5, cổng `#pragma vyn cnumber`): [windows/TYPE-MAP.md](windows/TYPE-MAP.md).

## 2. Vì sao tên symbol là hợp đồng ABI

C++ không có "runtime" để tra tên: mọi thứ là resolve lúc link.

- Overload set là **cùng một tên nguồn, nhiều symbol**. Nếu mangle không phân biệt tham
  số, hoặc là hai hàm đụng symbol (lỗi cứng, §3), hoặc là gọi nhầm hàm.
- ODR: một symbol phải xác định duy nhất một `definition`; inline/template cần
  `linkonce_odr`/`comdat` để gộp.
- Kế thừa ảo, ctor phụ (`C1`/`C2`/`C3`), dtor (`D0`/`D1`/`D2`), thunk, guard
  biến static, VTT — tất cả đều được gọi theo **tên đã mangle**, không phải theo slot.

Vì thế: không có "tên symbol riêng của Vyn" nào có thể gọi xuyên biên được. Muốn L0
phải mangle đúng; không có đường vòng.

## 3. Ba lỗi cứng

### B1 — Struct by value mangle thành `H` (int32)

`emit_mangle_type` không có nhánh struct: rơi vào `H`.

```vyn
struct Big { int64 a; int64 b; int64 c; }
int64 use(int32 b) { return b; }
int64 use(Big b) { return b.a; }
```

```
define i64 @"?use@@Y_JH@Z"(i32 %arg0)
define i64 @"?use@@Y_JH@Z"(%struct.Big %arg0)
```

Compile `-c` chết:

```
error: LLVM IR parse error: vyn: vyn-module:14:12: error: invalid redefinition of
function '?use@@Y_JH@Z'
```

Đây là **S0**: bất kỳ chữ ký nào trùng số tham số + kiểu nguyên thuỷ đều có thể đụng
symbol. Không thể "tránh bằng cách đặt tên khác" vì C++ gọi theo khai báo, không theo
tên Vyn.

### B2 — Thiếu đoạn access/callconv

Ngay cả hàm tự do cũng lệch:

| | Tự do | Method thường | Method ảo |
|---|---|---|---|
| clang MSVC | `?free_fn@@YAHHN@Z` | `?stat@S@ns@@SAHH@Z` | `?vf@S@ns@@UEAAHH@Z` |
| Vyn | `?g@@YHH@Z` | `?area@Shape@@YHAAV@Z` | (không phân biệt gì) |

Vyn bỏ đoạn `A` (callconv) sau `Y`, và với method thì dùng `Y` (global) thay cho
`Q`/`U`/`E` + `E`(thiscall) + `A`. Kết quả: symbol **không bao giờ** trùng tên với
clang/MSVC, kể cả hàm tự do.

### B3 — Mọi tham chiếu/con trỏ là một mã

`T&` và `const T&` đều `AAV`; `T*`, `const T*`, `T**` đều `PAV`. Hệ quả:

```vyn
void f(Shape& s, const Shape& c) {}
```

sinh một symbol duy nhất dù hai hàm khác nhau về mặt C++ (và hai overload này trong C++
là hợp lệ → link nhầm). Tương tự `int32[4]` ≡ `int32*` (H10.6 C10 ghi nhận).

## 4. Đối chiếu: bảng tham chiếu đo bằng clang

Cùng một tệp C++ (`ns::S` có `virtual ~S`, `virtual int vf(int)`, ctor mặc định,
`operator+=`, `operator==`, static `stat`), biên dịch `-O0 -S -emit-llvm`:

| Khai báo C++ | Itanium | MSVC x64 |
|---|---|---|
| `int free_fn(int, double)` | `_Z7free_fnid` | `?free_fn@@YAHHN@Z` |
| `int take_val(S)` | `_Z8take_valN2ns1SE` | `?take_val@@YAHUS@ns@@@Z` |
| `int take_ref(S const&)` | `_Z8take_refRKN2ns1SE` | `?take_ref@@YAHAEBUS@ns@@@Z` |
| `int take_ptr(S*)` | `_Z8take_ptrPN2ns1SE` | `?take_ptr@@YAHPEAUS@ns@@@Z` |
| `int take_enum(Color)` (scoped) | `_Z9take_enum5Color` | `?take_enum@@YAHW4Color@@@Z` |
| `int S::vf(int)` (virtual) | `_ZN2ns1S2vfEi` | `?vf@S@ns@@UEAAHH@Z` |
| `int S::stat(int)` (static) | `_ZN2ns1S4statEi` | `?stat@S@ns@@SAHH@Z` |
| `S::S(S const&)` | `_ZN2ns1SC2ERKS0_` | `??0S@ns@@QEAA@AEBU01@@Z` |
| `S::~S()` | `_ZN2ns1SD2Ev` | `??1S@ns@@UEAA@XZ` |
| `S::~S()` (scalar deleting) | (n/a) | `??_GS@ns@@UEAAPEAXI@Z` |
| `bool S::operator==(S const&)` | `_ZNK2ns1SeqERKS0_` | `??8S@ns@@QEBA_NAEBU01@@Z` |
| `S& S::operator+=(S const&)` | `_ZN2ns1SpLERKS0_` | `??YS@ns@@QEAAAEAU01@AEBU01@@Z` |
| `T tmax<T>(T, T)` (`T=int`) | `_Z4tmaxIiET_S0_S0_` | `??$tmax@H@@YAHHH@Z` |
| `int use_all(S&, S&)` | `_Z7use_allRN2ns1SES1_` | `?use_all@@YAHAEAUS@ns@@0@Z` |

Ba điểm cần nhớ khi đọc bảng:

- Itanium có **substitution** (`S0_`, `S1_`, `T_`): cùng một kiểu lặp lại thì lần hai
  là một tham chiếu ngắn. Nghĩa là bộ mangle không thể "dịch từng kiểu một cách cục
  bộ" — phải giữ bảng thay thế trong suốt một symbol.
- MSVC có **back-reference số** (`0` ở `AEAUS@ns@@0@`) vì cùng lý do.
- MSVC phân biệt `U` (virtual), `Q` (public non-virtual), `S` (static), `E` (thiscall),
  `A` (ptr64)… — Vyn hôm nay không có khái niệm nào trong số này ở tầng tên.

## 5. Đích cần đạt

**D-S1**: thay `emit_mangled_name`/`emit_mangle_type` bằng một **mangler theo target**
có hai backend, chọn theo ABI đích (D1), không theo host.

Yêu cầu tối thiểu cho L0/L1:

1. namespace lồng nhau (Itanium `N…E`, MSVC `a@b@@`);
2. hàm tự do, method thường/ảo/static (access + callconv đúng mã);
3. ctor `C1`/`C2`, dtor `D1`/`D2` (Itanium) và `??0`/`??1` (MSVC);
4. kiểu nguyên thuỷ, con trỏ, tham chiếu, `const` (Itanium `K`, MSVC `B`), mảng;
5. struct/class by value (mã đầy đủ, nested name);
6. enum scoped/unscoped;
7. template specialization (`I…E` + substitution / `??$…@`);
8. toán tử (`pl`, `mi`, `eq`… / `??H`, `??8`…);
9. `extern "C"` giữ nguyên, không đổi;
10. bảng substitution/back-reference đúng trong từng symbol.

Không cần cho 7.x: inline namespace, ABI tag, `decltype` trong template arg,
`noexcept` trong kiểu hàm (nhưng phải **từ chối** rõ nếu C++ bên kia dùng).

## 6. Fixture nghiệm thu

Thứ tự theo **D2: MSVC trước** — baseline đỏ/xanh tính trên `clang -target
x86_64-pc-windows-msvc`; bảng Itanium (§4) chỉ là tham chiếu cho giai đoạn sau.

Hình dạng symbol đích đã được kiểm chứng độc lập, không cần Vyn: xem
`theory/abi_msvc_theory.py` và ABI-MAP §8 (`?add@@YAHHH@Z`, `?sum16@@YAHUP16@@@Z`,
`?make12@@YA?AUP12@@H@Z` đều link và chạy với C++ thật; dạng Vyn hiện tại thì không).

Fixture ABI **không** so stdout chương trình, mà so danh sách symbol. Đề xuất cơ chế:
mỗi fixture là một cặp

```
selfhost/corpus/abi/symbol/<tên>.vyn        # khai báo Vyn
selfhost/corpus/abi/symbol/<tên>.cpp        # cùng khai báo, C++
```

và một bước trong `check_golden.ps1` biên dịch cả hai rồi so `llvm-nm --defined-only`
(cắt bỏ `vyn_main`, `feat.00`, `__vyn_*`). Fixture đầu tiên:

| Fixture | Nội dung | Trạng thái hôm nay |
|---|---|---|
| `abi_symbol_free_fn` | `int32 add(int32, int32)` | ❌ thiếu `A` (B2) |
| `abi_symbol_overload_scalar` | `int32 f(int32)`, `int32 f(int64)` | ✅ (khác mã kiểu) |
| `abi_symbol_overload_struct` | `int64 f(int32)`, `int64 f(Big)` | ❌ trùng symbol (B1) |
| `abi_symbol_ref_const` | `f(S&)`, `f(S const&)` | ❌ trùng symbol (B3) |
| `abi_symbol_method_static` | `S::stat(int32)` static vs non-static | ❌ (B2) |
| `abi_symbol_ctor_dtor` | ctor mặc định + dtor ảo | ❌ (B2) |
| `abi_symbol_operator` | `operator+=`, `operator==` | ❌ (B2) |
| `abi_symbol_template` | `tmax<int32>` | ❌ chữ, không mã (G9) |

## 7. Non-goals

- Không phát minh scheme mới. Symbol là chi tiết triển khai **trừ** khi nó là hợp đồng
  link với C++; khi đó nó phải đúng nguyên văn của ABI đích.
- Không cần symbol "đẹp" hay "ổn định qua các bản" cho hàm Vyn-only; chỉ cần ổn định
  trong một lần build.
- Không hỗ trợ gọi C++ template *chưa instantiate* — chỉ specialization cụ thể.
