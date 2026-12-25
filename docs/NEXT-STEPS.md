# Thứ tự công việc còn lại — một trang, không duyệt

> **Dành cho:** đội phát triển `ivyc` và bất kỳ ai tiếp quản Iris.
> **Trả lời một câu:** *việc tiếp theo là gì, sau nó là gì, và cái gì chờ cái gì?*
>
> Trang này **không** lặp lại nội dung kỹ thuật. Mỗi bước trỏ về tài liệu đã viết. Nó chỉ
> giữ **thứ tự** — thứ dễ sai nhất và cũng không có ở đâu khác, vì mỗi handoff chỉ biết
> phần của mình.
>
> Đo trên: Vyn 0.7.0 (tag `3cb3c78`; `main` `106d8d2` chỉ khác `selfhost/I_NOTES.md`), stage 1
> build từ nguồn 0.7.0 (`vyn 0.7.0 (106d8d24d9d1)`, SHA `AA9A7F75…`, `BOOTSTRAP PASS`; seed
> `vyn-stage0.exe` O4 không chứa O6a/O6b), `clang++ 21.1.6`, `cl.exe 19.51.36248`, x64 + x86. Trạng thái của hai chuỗi V và A **không** phải điều trang này tự khai: chúng
> được `python verify.py` in ra ở các dòng INFO `vyn`, `life`, `linux_vyn`, `linux_xlink` và
> `linux_l2`, và
> `theory/vyn_lifetime_probe.py` in `CHG` cho từng lỗ hổng vừa được vá. Khi những dòng đó
> đổi, trang này phải đổi theo — đó là lý do chúng không phải khẳng định chặn.

> **Trước trang này — 🧊 Iris TẠM ĐÓNG BĂNG và bàn giao:** [HANDOFF-FREEZE.md](HANDOFF-FREEZE.md).
> Trang đó ghi việc đầu tiên (**V1, đang crash**), việc thứ hai (**A1+A2, 2 file**), và danh mục
> **17 mảng đã đo xong** — bạn **không** phải đo lại.
>
> Vì sao đóng băng: [READINESS.md](READINESS.md) — **đặc tả đủ 5/7 mặt cắt; `0/30` fixture là việc
> của mã, không phải của đặc tả.**

## 0. Một trang, năm phút (đọc trước tiên)

Nếu bạn chỉ có năm phút và phải biết **sửa chỗ nào**, đây là bảng đó. Mỗi dòng là một việc
**đang đỏ**, có `file:dòng` trong kho `ivyc`, và có lệnh đo lại sau khi sửa.

| # | Việc | Ở đâu | Đo lại bằng | Ai |
|---|---|---|---|---|
| 1 | copy ctor bị bỏ qua (**đang crash** `0xC0000374`) | [HANDOFF-DROP-GLUE.md](HANDOFF-DROP-GLUE.md) §5 | `python theory/vyn_lifetime_probe.py` | đội Vyn, **hôm nay**, không cần C++ |
| 2 | drop glue field/mảng chưa đệ quy (rò rỉ) | same §6 | same | đội Vyn |
| 3 | struct by value mangle thành `H` (int) → symbol trùng | `selfhost/codegen/emitter.vyn:2081-2084` | `python theory/abi_fixtures.py` | đội Vyn |
| 4 | chữ ký thiếu `byval`/`sret`/phân loại → **sai dữ liệu im lặng** | `selfhost/codegen/emitter.vyn:5088-5129` | same | đội Vyn |
| 5 | thiếu đoạn callconv `A` sau `Y` → không bao giờ trùng symbol clang | [ABI-SYMBOLS.md](ABI-SYMBOLS.md) §3 B2 | same | đội Vyn |
| 6 | `T&`/`const T&`/`T*` dùng chung một mã → overload link nhầm | [ABI-SYMBOLS.md](ABI-SYMBOLS.md) §3 B3 | A1 | đội Vyn |
| 7 | `this.e.~T()` là **lỗi cú pháp** | [stdlib/NONTRIVIAL-ELEM-ABI.md](stdlib/NONTRIVIAL-ELEM-ABI.md) §2.2 | `verify.py` dòng `life` | đội Vyn |
| 8 | **trên Linux**: mangle sai sang hệ MSVC (`H`/`U`/`?A`) — không link được với bất kỳ C++ nào | [ABI-SYMBOLS.md](ABI-SYMBOLS.md) §4A | `python theory/abi_linux.py` | đội Vyn, song song với dòng 3+5 |
| 9 | **trên Linux**: `byval`/`sret` theo luật MSVC — x86 Linux **luôn** `sret`, x64 Linux ≤16 B trong thanh ghi | [HANDOFF-G2-G4.md](HANDOFF-G2-G4.md) §5.7 | `python theory/abi_linux.py` | đội Vyn, song song với dòng 4 |

`0/30 dong dat` của `theory/abi_fixtures.py` hôm nay = **dòng 3+4+5**. Tách ra thì không
đúng: dòng 3 sinh ra 15/30, dòng 4 sinh ra 15/30 còn lại, và dòng 5 nằm trong cả 30 symbol.
Vì vậy A1 (mangle) và A2 (`byval`/`sret`) **cấm tách đợt** (§2).

## 1. Bốn chuỗi độc lập

Không phải một hàng đợi, mà **bốn chuỗi** chạy song song được. Các chuỗi giao nhau ở đúng
ba điểm, mỗi điểm ghi rõ bên dưới: S cần V (§3), M cần A (§4), và cả ba cùng đụng cây
`ivyc` nên phải xếp đợt commit chung (§1, mục *Phụ*).

| Chuỗi | Vì ai | Đóng cái gì | Bước |
|---|---|---|---|
| **V** — vòng đời giá trị | lập trình viên Vyn, cả khi **không** dùng C++ | crash `0xC0000374` + rò rỉ | V1 → V2 → V3 → V4 |
| **A** — ABI / mangling | FFI sang C++ | L0/L1/L2 trên **hai** ABI | A1 → A2 → A3 → A4 (**MSVC**) ∥ A5 → A6 → A7 (**Itanium**) |
| **S** — thư viện chuẩn | API của std Vyn | `vector<T>` không trivial, `Map`/`Deque` | S1 → S2 |
| **M** — đo chi phí | phát biểu "rẻ hơn Rust/Zig" | lời hứa chưa kiểm được | M1 → M2 |

**V độc lập hoàn toàn với A.** Chuỗi V không cần C++, không cần ABI, không cần toolchain
MSVC. Đây là điểm quan trọng nhất của trang: một đội chỉ có `vyn-stage0` vẫn làm được toàn
bộ chuỗi V hôm nay.

**A chặn M.** Chi phí gọi chỉ đo được khi chương trình **link và chạy** — tức A1/A2 xong.
**S chờ V.** `vector<T>` không trivial cần drop glue (V2), cú pháp gọi dtor (V3), move ctor
(V4).

## 2. Chuỗi V — vòng đời giá trị (làm được hôm nay, không cần C++)

| Bước | Nội dung | Tài liệu | Trạng thái |
|---|---|---|---|
| **V1** | copy ctor khai báo phải **thật sự được gọi** (`Buf b = a;`) | [HANDOFF-DROP-GLUE.md](HANDOFF-DROP-GLUE.md) §5 | 🔴 đang crash |
| **V2** | drop glue đệ quy cho field + mảng | same §6 | 🔴 |
| **V3** | cú pháp gọi dtor tường minh (`this.e.~T()`) | [stdlib/NONTRIVIAL-ELEM-ABI.md](stdlib/NONTRIVIAL-ELEM-ABI.md) §2.2(b) | 🔴 lỗi cú pháp |
| **V4** | move constructor được gọi | same §2.2(d) | 🔴 lỗi cú pháp |

**Thứ tự V1 → V2 là bắt buộc, không phải khuyến nghị.** Đảo lại làm trạng thái **tệ hơn
hôm nay**: V2 làm nhiều chỗ hơn chạy dtor, nên nếu copy semantics còn bit-copy thì mỗi chỗ
thêm glue là một chỗ mới có thể double free. Luận cứ đầy đủ ở
[HANDOFF-DROP-GLUE.md](HANDOFF-DROP-GLUE.md) §1.

V3 và V4 **không** phụ thuộc V1/V2 (V3 chạm `parser.vyn` §7.3; V4 thì **chưa ai định vị**)
nên có thể làm song song — nhưng chúng **không** có ích cho `vector<T>` cho tới khi V2 xong.

**Cổng:** [`theory/vyn_lifetime_probe.py`](../theory/vyn_lifetime_probe.py) — 5 dòng
`GAP`/`OK`/`CHG`. Hôm nay `5/5 lỗ hổng còn`. Một dòng đổi sang `CHG` là lúc cập nhật
`NONTRIVIAL-ELEM-ABI.md` §0/§8 và §0 của HANDOFF-DROP-GLUE.

**Phụ:** [docs/windows/FINDINGS-v0.6.0.md](windows/FINDINGS-v0.6.0.md) F1–F12 cùng chạm
cây `ivyc`; nếu một bản vá chạm cùng file với F nào thì xếp hai việc vào một đợt và chạy lại
fixture **một** lần thay vì hai.

## 3. Chuỗi A — ABI và mangling

| Bước | Nội dung | Tài liệu | Trạng thái |
|---|---|---|---|
| **A1** | mangle: `U<ten>@@` + `A` sau `Y` + `?A` cho struct return (G1+G2) | [HANDOFF-G2-G4.md](HANDOFF-G2-G4.md) §4 | 🔴 |
| **A2** | `byval`/`sret`/phân loại aggregate, x64 **và** x86 (G4) | same §5 | 🔴 |
| **A3** | `T*`/`T&`/`const` có mã riêng (G3); `_ZTV`→`??_7` + slot dtor `??_G` (G5) | [ABI-SYMBOLS.md](ABI-SYMBOLS.md) §5, [ABI-VTABLE.md](ABI-VTABLE.md) §2 | 🔴 |
| **A4** | đa kế thừa đa hình: vptr phụ + adjustor thunk (G6) | [ABI-MAP.md](ABI-MAP.md) §2.2 | 🔴 |
| **A5** | **hai backend mangler, chọn theo target, không theo host** (D-S1): Itanium `_Z<len><ten><ma>` + substitution | [ABI-SYMBOLS.md](ABI-SYMBOLS.md) §4A, §5 | 🔴 |
| **A6** | **phân loại aggregate riêng cho Itanium** (x64: ≤16 B trong thanh ghi, `i24`/`i40`/`<2 x float>`/`coerce`; x86: **luôn** `sret`) | [HANDOFF-G2-G4.md](HANDOFF-G2-G4.md) §5.7, [linux/TYPE-MAP.md](linux/TYPE-MAP.md) | 🔴 |
| **A7** | **`_ZTI`/`_ZTS`** + vtable hai slot đầu + **hai** slot dtor (D1/D2 & D0) + bảng phụ `_ZThn16_` | [ABI-VTABLE.md](ABI-VTABLE.md) §4 | 🟡 Linux: chạy thật 20/21 (`abi_l2_linux.py`), còn L-F4 chuỗi dtor base; Windows A3/A4 🔴 |
| **A8** | `arc_ptr<T>` (đếm nguyên tử 8+8, `acq_rel`) — **có điều kiện**, xem dưới | [stdlib/OWNERSHIP-ABI.md](stdlib/OWNERSHIP-ABI.md) §3.4 | ⚪ chờ điều kiện |

**A1+A2 phải làm cùng một đợt** — sửa một cái thì chương trình vẫn không link/chạy, nên
không nghiệm thu riêng được; chúng chia sẻ đúng một hàm phân loại aggregate.

**Đo lại trên 0.7.0 (2026-12-24):** `abi_fixtures.py` vẫn `0/30` — A1/A2 (Win64) và A6
(phân loại aggregate Itanium) **chưa làm**. A5 (Itanium mangling) và A7 (vtable/RTTI/thunk
Linux) **đã có mã thật** trên `--platform linux-x64` (`_Z5add64ll`, `_ZTV4Base`, `_ZTI4Base`,
`_ZN4Base4areaEv` khớp clang/g++). Hai cổng Linux mới của Iris:
- `abi_fixtures_linux.py`: symbol Itanium **30/30** đúng, nhưng chữ ký IR **0/30** (A6 chưa —
  struct vẫn `%struct.U*`, không `coerce`/`byval`/`sret`);
- `abi_crosslink_linux.py` (link + chạy thật trong WSL với g++): **28/30**, chỉ `U24` (24 B)
  sai thật (`take_U24` trả rác, `make_U24.a` = 0) — 13/15 hình dạng còn lại chạy đúng nhờ
  LLVM backend tự hạ `%struct.*` ≤16 B.
- `abi_l2_linux.py` (fixture L2 thật, Vyn↔g++ trong WSL): **20/21** — 9/9 lời gọi ảo hai
  chiều đúng (C++ gọi Vyn `VA`/`VD`/`VC` qua thunk `VB*`; Vyn gọi C++ `CppDerived` qua
  `CppBase*`), `_ZTV`/`_ZTI`/`_ZTS`/`_ZThn16_` + slot D2/D0 đúng; **1 SAI: `dtor_base`** —
  `~DB` của Vyn không gọi `~DA` (L-F4). A7 **chạy qua biên thật**, chưa trọn 21/21.
- Chi tiết cho đội `ivyc` (kỳ vọng/thực tế, `file:dòng`, lệnh đo, đề xuất):
  [linux/FINDINGS-v0.7.0.md](linux/FINDINGS-v0.7.0.md).

**A1+A2 đóng ⇒ L0 và L1 mở trên Windows.** A3+A4 đóng ⇒ L2 trên Windows. L3 (RTTI) là
**quyết định D3 của dự án chính**, không phải việc của đội — và A3 đóng thì L2 **không cần**
RTTI trên Windows (đã kiểm bằng probe `vtable`).

**Linux là ABI thứ hai song song — không phải "làm lại A1/A2 sau".** A5/A6/A7 là công việc
**ngang hàng** với A1/A2, chạy **song song** được:

| Trên Windows | Việc tương ứng trên Linux | Dùng chung gì |
|---|---|---|
| A1 — mangle MSVC | **A5** — backend Itanium | cùng khung `emit_mangled_name`, khác backend |
| A2 — `byval`/`sret` x64/x86 MSVC | **A6** — phân loại Itanium | cùng điểm gọi, **khác bảng** (đừng chung hàm) |
| A3/G5 — vtable `??_7` + `??_G` | **A7** — vtable `_ZTV` + `_ZTI` + D1/D0 | cùng `emit_vtables`, khác hình dạng |
| A4/G6 — adjustor thunk | **A7** — thunk `_ZThn16_` | cùng thứ tự slot |

Hệ quả cho kế hoạch: **không** được hứa "L1 xong" chỉ bằng dòng A1+A2. Tiêu chí nghiệm thu
phải nói rõ **nền**: `abi_fixtures.py` đạt `30/30` **trên cả hai** nền, hoặc ghi rõ "chỉ
Windows". Và vì Linux x64/x86 có **cùng một symbol**, một fixture Linux xanh trên x64
**không** chứng minh gì cho x86 — cả hai phải chạy.

**A3 và D3 dính nhau trên Linux.** `_ZTI` là slot 1 của `_ZTV` và **bắt buộc** kể cả khi
không ai gọi `typeid`; MSVC có `-fno-rtti` cho bảng trần, Itanium **không** có tương đương
([ABI-VTABLE.md](ABI-VTABLE.md) §4.1). Nên trên Linux, L2 cần A7, và A7 cần một quyết định
D3 — kể cả khi quyết định đó là "typeinfo tối thiểu, không `dynamic_cast`".

**A8 chưa mở, và đây là quyết định có lý do.** `rc_ptr`/`arc_ptr` không thể là một kiểu: bố cục
counter khác nhau (4+4 vs 8+8) là hợp đồng compile-time, và `rc_ptr` → `arc_ptr` không nâng cấp
tại chỗ được. Nhưng viết `arc_ptr` hôm nay là viết đặc tả **không thể phản chứng** — thứ tự bộ
nhớ sai chỉ lộ dưới tranh chấp thật, mà Vyn 0.7 chưa có `spawn`. Điều kiện mở (đủ cả ba):

1. Vyn có `spawn`/`thread`, hoặc API chia sẻ object giữa hai luồng thật — **đa luồng đứng sau
   Olympia** và chưa có thiết kế ([OLYMPIA_PLAN.md](https://github.com/vynlang/vyn/blob/main/OLYMPIA_PLAN.md) §6.4);
2. test hai luồng `clone`/`drop` dưới TSan, **kèm biến thể cố ý sai** (đếm thường) mà TSan phải bắt;
3. bố cục 8+8 + thứ tự bộ nhớ được chốt thành bảng có số đo.

Đường chuyển mã C++ sang **không phải một cửa**: tuỳ mã, nó vào `unverified` (O3 — tắt kiểm borrow,
**không** cấp quyền thô) hay `unsafe` (cần thao tác thô), phần còn lại **phải sửa**. Mức tương
thích đúng như C3 với C ("nếu C3 là modern C, Vyn là modern C++"): quen, **không** drop-in. Ở
trong `unverified`, ngữ nghĩa là **của C++** — race vẫn là UB, không phải "an toàn" — nên nó
không thay được TSan, chỉ cho mã cũ chạy.

Chi tiết: [stdlib/OWNERSHIP-ABI.md](stdlib/OWNERSHIP-ABI.md) §3.4.

**Cổng:** [`theory/abi_fixtures.py`](../theory/abi_fixtures.py) — hôm nay `0/30 dong dat`.
Khi in `30/30 dong dat` thì A1+A2 xong. Script thoát mã 1 khi còn dòng đỏ nên cắm thẳng CI
được.

## 4. Chuỗi S — thư viện chuẩn

| Bước | Nội dung | Điều kiện vào | Tài liệu |
|---|---|---|---|
| **S1** | `vector<T>` với `T` không trivial qua biên được | **V2+V3+V4** xong | [stdlib/NONTRIVIAL-ELEM-ABI.md](stdlib/NONTRIVIAL-ELEM-ABI.md) §6 |
| **S2** | `Map`/`HashMap`/`Deque` thuần Vyn, **không** hứa interop | **không phụ thuộc gì** | [stdlib/OWNERSHIP-ABI.md](stdlib/OWNERSHIP-ABI.md) §7 |

`string`, `string_view`, `span<T>`, `vector<T>` với `T` **trivial**, `unique_ptr<T>`/`unique_ptr<T,D>` đã
chốt xong — không cần làm gì thêm
([STRING-VEC-ABI.md](stdlib/STRING-VEC-ABI.md) S1–S14, [OWNERSHIP-ABI.md](stdlib/OWNERSHIP-ABI.md) O1–O10).

> **Cập nhật 0.7.0 (2026-12-25, `theory/std8_layout.py` 123/123):** 8 kiểu `std/` + `rt.__vyn_file`
> đã **đo xong** trên stage 1 ([stdlib/STD8-ABI.md](stdlib/STD8-ABI.md), finding
> [stdlib/FINDINGS-v0.7.0.md](stdlib/FINDINGS-v0.7.0.md)). Thực tế 0.7.0 khác đề xuất ở trên:
> `string` 32 B `{ptr,len,cap,Arena}` (không SSO), `vector<T>` 32 B 4 trường, `slice<T>` 16 B
> `{ptr,len}` (thay `string_view`/`span<T>`), `unique_ptr<T>` 8 B chỉ khớp **layout** (không
> by-value), `optional`/`expected` `{bool@0,…}` (không bitcast), `hash_map` 48 B / `hash_set` 40 B,
> `rt.__vyn_file` 8 B `{uint64 handle}` = `FILE*`. **Quyết định:** giữ tên hiện có (tên **không**
> hứa bitcast); không bitcast `string`/`vector<T>`/`optional`/`expected`; `slice↔span` chỉ by-value
> Linux; by-value aggregate ngoài `slice` **chờ G4/A6**. **S11 mở** (mâu thuẫn 0.7.0). Hai bug mới:
> **S-F1 (P0)** `sizeof` sai theo thứ tự `import` khi struct chứa `Arena`; **S-F2 (P1)** `slice<T>`
> instantiate hỏng mangling. Bảng dưới đây giữ nguyên làm **kế hoạch triển khai**, đọc kèm STD8-ABI.

### 4.1 Còn kiểu nào phải triển khai

Bảng này trả lời câu "viết gì tiếp", không phải "đặc tả gì tiếp". Cột **chặn** là thứ phải xong
**trước** khi viết kiểu đó; ô trống nghĩa là làm được ngay hôm nay.

| Kiểu | Đặc tả | Chặn | Ghi chú |
|---|---|---|---|
| `string_view`, `span<T>`/`slice<T>`, `optional<T>` (`T` trivial), `pair` | ✅ chốt (**0.7.0:** `slice<T>` thay `string_view`/`span`, đo layout 16 B nhưng S-F2 hỏng instantiate; `optional` bố cục Vyn `{bool@0}`) | — | Chỉ là bố cục + method, **không cấp phát**. Làm ngay được, không cần V hay A |
| `unique_ptr<T>`, `unique_ptr<T,D>` | ✅ chốt (O1–O10); **0.7.0:** `unique_ptr<T>` 8 B chỉ khớp layout, **không** by-value | **V2** | Drop glue phải gọi `operator delete`; `delete` chỉ có trong `unsafe` (§3 O7). C++ truyền hidden ref/`sret`, Vyn raw ptr/`%rax` — thunk nếu buộc |
| `rc_ptr<T>` | ✅ chốt (O4/O5) | **V2** | Drop glue giảm counter rồi giải phóng khối; **không** cần thread, chỉ `arc_ptr` mới cần |
| `string` | ✅ chốt (S1–S14); **0.7.0:** 32 B `{ptr,len,cap,Arena}` (không SSO), **không bitcast**; S11 mở | **V2** | Hết "bitcast trên Windows + thunk `cap` Linux" — thực tế 0.7.0 khác STL cả hai nền |
| `vector<T>` (`T` trivial) | ✅ chốt; **0.7.0:** 32 B 4 trường `{ptr,len,cap,Arena}`, **không bitcast** | **V2** | Giải phóng buffer trong drop glue |
| `vector<T>` (`T` không trivial) | ✅ chốt (S1) | **V2+V3+V4** | Cần gọi dtor phần tử + move ctor |
| `Map`, `HashMap`, `HashSet`, `Deque` | ✅ chốt "**không** interop" (§S2); **0.7.0:** `hash_map` 48 B, `hash_set` 40 B (đo layout, vẫn không hứa interop) | **V2** (node) | Thuần Vyn, không hứa ABI; làm song song được |
| `arc_ptr<T>` | ⚪ A8, có điều kiện | thread + TSan | Không viết trước (NEXT-STEPS §3) |
| `rt.__vyn_file` | 🟡 **đo xong layout 0.7.0** ([STD8-ABI.md](stdlib/STD8-ABI.md) §2): 8 B `{uint64 handle}` = `FILE*`, `std/rt.vyn:503`, **không export** | quyết định export (Olympia) | Nằm trong 7 kiểu chạm ABI của Olympia (§2.3); Iris không bitcast/thunk, giữ nguyên |
| `optional<T>`/`expected<T,E>` **ở biên** | 🟡 đo xong **cả 2 nền**, lệch 0.7.0: `optional<int>` 8/4 `{i1@0,i32@4}`, `expected<int,int>` 12/4 | O6 + fixture 30/30 | Vyn bố cục `{bool@0, T, …}` ≠ C++ `{payload@0, tag}` ⇒ **không bitcast**; thunk nếu buộc; non-trivial thì chuyển bằng hàm (`EXPECTED-ABI.md` banner) |
| `unique_ptr<T[]>`, `weak` của `rc_ptr` | ❌ chưa có đặc tả | quyết định | Cùng bố cục 1 từ nhưng deleter/ngữ nghĩa khác — đừng suy ra từ `unique_ptr<T>` |
| `fn` (con trỏ hàm + PMF) ở biên, `function<Sig>` — tài liệu **tách theo nền tảng** (`CLASS-LAYOUT.md`) và **theo loại** (`stdlib/FUNCTION-ABI.md` = STL) | 🟢 **PMF đã quyết đi vào hợp đồng 7.x**; `function<Sig>` **không** bitcast được; kiểu `func<Sig>` của Vyn **TẠM HOÃN** (dùng `import cpp <functional>`, xem [FUNCTION-ABI.md](stdlib/FUNCTION-ABI.md) §4A) | chốt bố cục `fn` (2 hay 3 từ) + env | `fn` = 1 từ, đã cross-link ba nền; PMF **không phải 1 con trỏ**, tối đa **3 từ** (MSVC x86 + kế thừa ảo); `std::function` 64/40/32 B, SBO thật 48/32/16 B ([windows/CLASS-LAYOUT.md](windows/CLASS-LAYOUT.md) §5 / [linux/CLASS-LAYOUT.md](linux/CLASS-LAYOUT.md) §5) |

Dòng `❌` còn lại là **lỗ đặc tả** (`unique_ptr<T[]>`, `weak`), không phải lỗi triển khai: chúng
chưa có số đo nên chưa được phép viết thành hợp đồng. `hash_set` và `rt.__vyn_file` nằm trong
danh sách 7 kiểu của Olympia
(§2.3: `vector`, `string`, `hash_map`, `hash_set`, `slice`, `unique_ptr`, `optional`/`expected`,
`rt.__vyn_file`) — **0.7.0 đã đo layout cả 8** bằng `theory/std8_layout.py` (123/123;
[STD8-ABI.md](stdlib/STD8-ABI.md)); còn lại là **quyết định chính sách của Olympia** (export
`rt.__vyn_file`, interop `hash_map`/`hash_set`, S11), không còn là việc đo của Iris.

### 4A. Kiểu nào tiếp theo — trả lời bằng số, không bằng cảm giác

Sau `std::function` (quyết định: tạm hoãn, `import cpp` là đường chính thức —
[stdlib/FUNCTION-ABI.md](stdlib/FUNCTION-ABI.md) §4A), bảng trên còn 11 kiểu. Chọn theo **cái gì
mở khoá nhiều nhất**, không theo cái gì dễ nhất:

> **Cập nhật 0.7.0:** đợt đo `theory/std8_layout.py` (123/123) đã trả lời phần **layout** của
> 8 kiểu `std/` + `rt.__vyn_file` ([STD8-ABI.md](stdlib/STD8-ABI.md)). Câu "còn 11 kiểu" giờ là
> **còn quyết định + calling convention**, không còn là "chưa đo". Cụ thể: `optional`/`expected`
> Vyn **không** khớp C++ từng byte như dự đoán cũ (tag ở đầu, expected 12/4 vs 8/4) ⇒ không
> bitcast; by-value aggregate **vẫn chặn chung** ở **G4/A6** (cả 2 nền: Vyn phát `%struct.*` trần,
> C++ có hidden ref/`sret`/eightbyte) — trừ `slice<T>` ↔ `std::span<T>` trên Linux. `rt.__vyn_file`
> 8 B đã đo, chỉ chờ Olympia quyết export. **S-F1 (P0)** `sizeof` chứa `Arena` và **S-F2 (P1)**
> `slice<T>` mangling là hai bug mới của 0.7.0 ([FINDINGS-v0.7.0.md](stdlib/FINDINGS-v0.7.0.md)).

| Ứng viên | Cần gì | Mở khoá bao nhiêu | Rủi ro nếu đo lại thấy khác |
|---|---|---|---|
| **`optional`/`expected` ở biên** | mô hình trả-về **đúng cho struct by-value** (§4A.1), rồi fixture **30/30** hai nền | **7 kiểu**: 4 kiểu còn bị chặn bởi V2 + `rt.__vyn_file` + `hash_map` của Olympia đều là *struct trả về by-value*. Đây là **chỗ tắc chung** | **đã đo 0.7.0: lệch** (tag ở đầu; `expected<int,int>` 12/4) ⇒ không bitcast, thunk — rủi ro đã thành sự thật |
| `unique_ptr<T[]>`, `weak` | chỉ đặc tả bố cục | 2 kiểu, không chặn ai | trung bình — deleter khác `<T>` |
| `fn` 2 hay 3 từ | một quyết định | không chặn kiểu nào; đụng mọi con trỏ hàm | — |

#### 4A.1. Phát hiện chặn thật: `vyn-stage0` chưa mô hình hoá struct by-value

Chạy `theory/abi_fixtures.py` hôm nay được **0/30**, và lý do **không** phải `optional`: nó là
`struct U1 { int64 a; }` — kiểu **trivial đơn giản nhất**. IR sinh ra:

```llvm
define i64 @"?take_U1@@Y_JH@Z"(%struct.U1 %arg0)      ; thieu A sau Y  (G1)
define %struct.U1 @"?make_U1@@YH_J@Z"(i64 %arg0)      ; thieu ?A truoc kieu tra ve (G2)
```

Cả hai lỗi đã đặc tả từ trước — **G1/G2** ([ABI-SYMBOLS.md](ABI-SYMBOLS.md) §3 B1+B2,
[FOR-DEV-TEAM.md](FOR-DEV-TEAM.md) A1, [HANDOFF-G2-G4.md](HANDOFF-G2-G4.md) §4, ~40 dòng). Nhưng
luận cứ này **chưa được ghi**: G2 không chỉ là "symbol xấu", nó là **trần của mọi kiểu đã chốt**.

Vì vậy thứ tự đề nghị, theo luận cứ đo được (không theo độ dễ):

1. **G1+G2** (mangler: callconv `A`, kèm mã kiểu trả về) — rẻ, đã đặc tả, và **không có nó thì
   không fixture nào chạy**, nên mọi "✅ chốt" của 5 kiểu đã chốt vẫn chưa kiểm được.
2. **`optional`/`expected`** — sau khi (1) xanh, chốt bằng fixture **30/30** hai nền. Đây là kiểu
   đầu tiên **định nghĩa thế nào là "chốt"**, nên làm nó cũng là làm quy trình.
3. **V1→V2** (vòng đời) — mở 4 kiểu còn lại. Song song được với (2) vì khác mã.
4. `fn` 2 hay 3 từ — độc lập, chốt khi có người cần.

**Phản chứng:** nếu (1) xong mà fixture vẫn `SAI`, thì giả thiết "G1/G2 là chặn" sai và phải đọc
lại IR — script đã in đủ symbol/tham số/trả về cho từng dòng để tự phá.

**Đo 0.7.0 bổ sung cho (2)–(3):** `theory/std8_layout.py` (123/123, Win64 = Linux) xác nhận
chặn thật của by-value **không only G2** mà là **G4/A6** trên **cả hai nền**: IR Vyn phát tham số
và trả về `%struct.*` trần, không `byval`/`sret`/`coerce`/`inalloca`; backend lower từng trường
vào thanh ghi (Win64 `rcx,rdx,r8,r9`; SysV `rdi,rsi,rdx,rcx,r8,r9`), còn C ABI phân loại
aggregate (MS x64 ≤8 B = 1 reg, >8 B = hidden ptr; SysV ≤16 B = eightbyte) — xem
[STD8-ABI.md](stdlib/STD8-ABI.md) §4. Trên Linux điều này đã lộ ra thật với `U24` (L-F2,
[linux/FINDINGS-v0.7.0.md](linux/FINDINGS-v0.7.0.md)); trên Win64 `abi_fixtures.py` vẫn `0/30`
(thiếu `?A`/`?U` + callconv). Vì vậy thứ tự (1) G1+G2 → (2) vẫn đúng, nhưng (2) phải gồm **cả
G4/A6** (phân loại aggregate hai nền), không chỉ symbol. Thêm hai bug P0/P1 của 0.7.0 ảnh hưởng
bước này: **S-F1** (`sizeof` chứa `Arena` sai theo thứ tự `import`) và **S-F2** (`slice<T>`
instantiate hỏng mangling) — [FINDINGS-v0.7.0.md](stdlib/FINDINGS-v0.7.0.md).

Toàn bộ câu hỏi "còn phải **quyết định** gì" (khác với "còn phải **code** gì") nằm ở
**[DESIGN-BACKLOG.md](DESIGN-BACKLOG.md)** — 11 kiểu thiếu đặc tả, 11 cơ chế ở biên chưa chốt, và
thứ tự đề nghị. Bảng dưới đây chỉ là phần **viết được ngay** của danh sách đó.

**S2 không hứa interop vì có lý do đo được:** `map` 16 B và `unordered_map` 64 B trông dễ
bitcast nhất trong bảng, nhưng cái thiếu là ngữ nghĩa node/allocator, không phải kích thước
(`OWNERSHIP-ABI.md` §7). Hình dạng đơn giản không phải giấy phép.

## 5. Chuỗi M — đo chi phí

| Bước | Nội dung | Điều kiện vào | Kết quả hôm nay |
|---|---|---|---|
| **M0** | protocol v0: T0/T1/T5–T8, **không** có Vyn | ✅ xong | [ABI-CALL-COST.md](ABI-CALL-COST.md) §6 |
| **M1** | protocol v1: thêm **T2** (Vyn→C++) và **T4** (struct by-value) | **A1+A2** xong | 🟡 đo một phần trên 0.7.0 (`theory/call_cost_m1.py`, scalar): Linux T2/T3/T4/T3c/T5c + Windows T4/T3c/T5 chạy đúng 31/31, checksum 65537; T2/T3 Windows chặn bởi A1/A2; `Pair` chưa; **A2/A4 chưa đạt ⇒ chưa được nói "rẻ hơn"** — [ABI-CALL-COST.md](ABI-CALL-COST.md) §10 |
| **M2** | protocol v2: T1/T3 gọi ảo | **A3+A4** xong (L2) | 🚧 chờ |

M0 đã trả lời được một nửa câu hỏi, và câu trả lời đó là ngưỡng cho Vyn:

- ranh giới gần như **miễn phí** (T7/T8 chênh T0 < 0.25 chu kỳ);
- giá của shim `extern "C"` là **+1.7…+2.2 chu kỳ/lời gọi** (T5−T7, T6−T8).

Nên M1 chỉ đứng nếu **T2 ≈ T0 + 0** trong khi T5 đã là T0 + 1.9. Nếu T2 > 6.9 thì tuyên bố
"Vyn rẻ hơn Rust" **sai** và phải viết lại — đó chính là mục đích của bộ đo này. Đây là bước
duy nhất có thể **bác bỏ** phát biểu trung tâm của Iris.

## 6. Cái chặn mọi thứ

| Việc | Ai | Trạng thái |
|---|---|---|
| **D3** — RTTI/L3 có mở trong 7.x không | **dự án chính**, không phải đội | ⏳ chờ |
| Máy có MSVC + clang | đội chạy `verify.py` | cần cho `crosslink`/`stl_parity` |
| Ảnh chụp cây mới hơn | Iris | đã đo lại trên 0.7.0 (`3cb3c78`, 2026-12-24): kết quả không đổi (`0/30`, `5/5 GAP`); đo lại khi cây đổi |

D3 **không** chặn bước nào đến hết A3 trên **Windows**; nó chỉ chặn L3 và M2 ở đó. Trên
**Linux** thì khác: A7 (vtable) cần một quyết định D3 — dù chỉ là "typeinfo tối thiểu" —
vì `_ZTI` là slot 1 của `_ZTV` và không bỏ được ([ABI-VTABLE.md](ABI-VTABLE.md) §4.1).

## 7. Cổng tự kiểm: cái nào đỏ nghĩa là gì

`python verify.py` — **45 khẳng định** + 5 dòng INFO. **Không dòng INFO
nào chặn**, vì chúng đo Vyn hôm nay, không phải tuyên bố của tài liệu:

| Dòng | Đỏ/`GAP` nghĩa là | Sửa ở đâu |
|---|---|---|
| `toolchain` | thiếu clang hoặc MSVC → không kiểm được gì | cài toolchain, không phải bug tài liệu |
| `doc_table` | bảng trong HANDOFF lệch số đo **hoặc** toolchain đổi | xem lại trước khi triển khai A1/A2 |
| `crosslink` | clang và `cl.exe` bất đồng → không được dùng bảng vàng | đừng triển khai cho tới khi khớp |
| `elem_life` | số C++ trong NONTRIVIAL §4–§5 sai trên máy bạn | đặc tả S1 sai |
| `linux_golden` | bảng vàng Itanium (17 hình dạng, x64+x86) không đo lại được | toolchain clang thiếu target Linux, hoặc bug trong `abi_linux.py` |
| `linux_mangle` | `g++` và `clang++` **bất đồng** trên Itanium, hoặc `vector` mất tên đã ghi | đừng implement A5 cho tới khi khớp |
| `linux_doc` | bảng Linux trong ABI-MAP §2.5 lệch số đo | sinh lại 17 dòng từ `abi_linux.golden()` |
| **INFO** `vyn` | `abi_fixtures.py` chưa 30/30 | chuỗi A |
| **INFO** `life` | còn lỗ hổng vòng đời | chuỗi V |
| **INFO** `linux_vyn` | `abi_fixtures_linux.py` chưa 30/30 (hôm nay `0/30`: symbol Itanium 30/30, IR 0/30) | cổng Linux A5/A6 |
| **INFO** `linux_xlink` | `abi_crosslink_linux.py` chưa 30/30 (hôm nay `28/30`, chỉ `U24` hỏng) | cross-link Vyn↔g++ trong WSL |
| **INFO** `linux_l2` | `abi_l2_linux.py` chưa 21/21 (hôm nay `20/21`, SAI `dtor_base` = L-F4) | fixture L2 vtable/RTTI/thunk Vyn↔C++ trong WSL |

Quy trình nghiệm thu một khẳng định mới: [VERIFY.md](VERIFY.md) §4. Điều kiện để coi một
kết luận là "đã chứng minh": [VERIFY.md](VERIFY.md) §6.

## 8. Bật CI

`.github/workflows/verify.yml` có **hai job** (`windows`, `linux`), **đã chạy thật và cả hai xanh** ([run 48936528275](https://github.com/vynlang/Iris/actions/runs/48936528275)); trigger `push` **vẫn tắt** (chỉ `workflow_dispatch`). Bật khi và
chỉ khi **cả hai**:

1. `python verify.py` xanh hết khẳng định kiểm được trên **cả hai** nền (local: **13/13**;
   runner Linux: 3 khẳng định Linux xanh, 10 dòng MSVC là `n/a` — không phải đỏ);
2. `theory/abi_fixtures.py` đạt **30/30** trên **cả Windows và Linux** — tức A1+A2 **và**
   A5+A6 đóng. Chỉ 30/30 trên Windows là chưa đủ để bật CI hai nền.

Trước điều kiện 2, mỗi push sẽ đỏ vì lý do đã biết; CI đỏ thường xuyên dạy người đọc bỏ qua
màu đỏ, tệ hơn không có CI. Cách bật: [VERIFY.md](VERIFY.md) §7.

## 9. Ba việc có thể bắt đầu **hôm nay**, không chờ gì

1. **V1** — sửa copy ctor bị bỏ qua. Đây là lỗi duy nhất trong toàn bộ Iris **đang crash**,
   và nó không cần ABI, không cần C++, không cần MSVC. `file:dòng` cho cả hai đầu ở
   [HANDOFF-DROP-GLUE.md](HANDOFF-DROP-GLUE.md) §2 và §5.
2. **A1+A2** — `30/30 dong dat` của `abi_fixtures.py` là thứ đo được ngay, tự động, có sẵn.
3. **S2** — `Map`/`HashMap`/`Deque` thuần Vyn không phụ thuộc bước nào, và không hứa
   interop nên không phải chờ ABI.

## 10. Ghi chú cho người tiếp quản Iris

- **Đừng đảo V1 ↔ V2** (§1) và **đừng tách A1 ↔ A2** (§2). Hai chỗ đó là hai lần Iris đã
  suýt sai và đã ghi lại dấu vết sửa trong chính tài liệu gốc.
- **Đừng suy ra từ đọc spec.** Bốn giả định đã bị phép đo bác bỏ trong một đợt
  ([NONTRIVIAL-ELEM-ABI.md](stdlib/NONTRIVIAL-ELEM-ABI.md) §1); cùng một loại lỗi, bốn lần.
  Chạy compiler trước, viết tài liệu sau.
- **Đừng nâng trạng thái Vyn lên thành khẳng định chặn.** Đó là lý do các dòng `vyn`, `life`,
  `linux_vyn`, `linux_xlink`, `linux_l2` là INFO: khi Vyn tiến bộ, `verify.py` phải in số mới,
  không phải đỏ.
- **`MIR_NOTES.md:1092` trong kho `ivyc` đã lạc hậu** — nó nói HIR builder không inject
  dtor; đọc mã hôm nay thì `record_dtor_var` **có** đăng ký biến (chỉ đăng ký theo dtor của
  chính kiểu, thiếu đệ quy field — đó là V2). Sửa dòng đó khi commit V2.

## 11. Tái lập

    cd D:\project\vyn-iris
    python verify.py                        # 45 khang dinh + 5 dong INFO
    python theory/vyn_lifetime_probe.py     # trang thai chuoi V (5 dong)
    python theory/abi_fixtures.py           # cong nghiem thu chuoi A Win64 (0/30 hom nay)
    python theory/abi_fixtures_linux.py     # cong Linux: symbol Itanium + chu ky IR (0/30 hom nay)
    python theory/abi_crosslink_linux.py    # cross-link that Vyn <-> g++ trong WSL (28/30 hom nay)
    python theory/abi_l2_linux.py           # fixture L2: vtable/RTTI/thunk Vyn <-> C++ (20/21 hom nay)
    python theory/call_cost_m1.py --platform both --runs 31 --out results_m1.json  # M1 (can IRIS_VYN 0.7.0)
    python theory/abi_linux.py              # mangling that: g++ vs clang++ (G-L1/G-L2)
    python theory/abi_linux.py --vtable     # hinh dang vtable Itanium (G-L3)

Đặt `IRIS_VYN=<vyn-stage0.exe>`, `IRIS_CLANG`, `IRIS_VCVARS_X64|X86`, `IRIS_WSL_DISTRO` nếu
đường dẫn/tên distro khác.

Muốn đo hành vi 0.7.0 thì đặt `IRIS_VYN` trỏ tới **stage 1 build từ nguồn 0.7.0**
(`powershell -NoProfile -File selfhost\build.ps1 -TempRoot <dir> -Stage1File <file>`), không
phải seed `selfhost/bootstrap/vyn-stage0.exe` (seed O4 không chứa O6a/O6b).
