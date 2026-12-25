# Iris — Vyn Iris Research

Nghiên cứu ABI của [Vyn](https://github.com/vynlang/vyn) để tương thích với C/C++
(ưu tiên C++), kèm mô hình chi phí gọi Vyn ↔ C++ so với Rust/Zig.

Kho này chứa **tài liệu**, cộng các công cụ kiểm chứng lý thuyết trong `theory/` (xem
§Kiểm thử lý thuyết). Không có compiler, không có
fixture của Vyn: mọi thứ chạy được với Vyn đều thuộc kho vyn và chỉ được thêm vào sau
khi một tài liệu ở đây chốt yêu cầu của nó.

## Nguồn chân lý

| Mục | Giá trị |
|---|---|
| Kho được mô tả | `https://github.com/vynlang/vyn` |
| Ảnh chụp đo | tag `0.7.0` (`3cb3c78`, 2026-12-23); `main` local `106d8d2` chỉ khác `selfhost/I_NOTES.md` |
| Phiên bản trong ảnh chụp | `vyn 0.7.0` (Olympia) |
| Compiler dùng để đo | stage 1 build từ nguồn 0.7.0 — `vyn 0.7.0 (106d8d24d9d1)`, SHA `AA9A7F75C435CCFE…`, 27 451 392 B (`selfhost/build.ps1`, `BOOTSTRAP PASS`, stage1 == stage2). Seed `vyn-stage0.exe` (O4, `DBF69163…`) **không** chứa O6a/O6b nên không dùng để đo 0.7.0 |
| Toolchain đối chứng | `clang++ 21.1.6`, target `x86_64-pc-windows-msvc` và `x86_64-unknown-linux-gnu` |

Đường dẫn `selfhost/…`, `spec/…`, `docs/…` trong các tài liệu ở đây trỏ vào **kho
vyn tại ảnh chụp trên**, không phải kho này.

Đo lại trên 0.7.0 (2026-12-24): `abi_fixtures.py` **0/30**, `vyn_lifetime_probe.py`
**5/5 GAP**, `verify.py` **43/45** (2 `n/a`, thiếu libc++). Mới của 0.7.0: `--platform
linux-x64` có Itanium thật (symbol `_Z5add64ll`, `_ZTV`/`_ZTI`/`_ZN…` khớp clang/g++).
Ba cổng Linux mới: `abi_fixtures_linux.py` **0/30** (symbol 30/30 đúng, IR 0/30 — A6 chưa),
`abi_crosslink_linux.py` **28/30** (cross-link thật với g++ trong WSL, chỉ `U24` hỏng) và
`abi_l2_linux.py` **20/21** — fixture L2 thật cho vtable/RTTI/thunk: 9/9 lời gọi ảo hai chiều
qua biên, 9/9 kiểm tĩnh `_ZTV`/`_ZTI`/`_ZTS`/`_ZThn16_` đúng, chỉ `dtor_base` SAI vì `~DB`
của Vyn không gọi `~DA` (L-F4) — xem [HANDOFF-FREEZE.md](docs/HANDOFF-FREEZE.md) §7 và
[docs/linux/FINDINGS-v0.7.0.md](docs/linux/FINDINGS-v0.7.0.md). `verify.py` tự chạy cả ba dưới
dạng dòng INFO `linux_vyn` / `linux_xlink` / `linux_l2` (không đổi 45 khẳng định chặn; thiếu
Vyn/WSL thì bỏ qua).

Đo 8 kiểu `std/` + `rt.__vyn_file` trên 0.7.0 (2026-12-25): `theory/std8_layout.py`
**123/123** (Win64 = Linux), đối chiếu STL thật (`clang++ 21.1.6` + MSVC STL trên Windows;
`g++ 12.2` + libstdc++ trong WSL). Kết quả: **không bitcast** `string`/`vector<T>`/
`optional`/`expected`/`unique_ptr<T>`; `slice<T>` ↔ `std::span<T>` khớp layout cả hai nền
nhưng **by-value chỉ Linux**. Hai finding mới — **S-F1 (P0)**: `sizeof` của struct chứa
`Arena` sai theo thứ tự `import` (`string` 24/32, `struct B { Arena a; }` = 0 Win / 1 Linux;
nghi `hir_builder.vyn:505` `ssize_[li]=0`); **S-F2 (P1)**: `slice<T>` instantiate hỏng
mangling (`type mangling is out of scope for H6.2b`, IR có `declare` trùng tên) — chi tiết
tại [docs/stdlib/STD8-ABI.md](docs/stdlib/STD8-ABI.md) và
[docs/stdlib/FINDINGS-v0.7.0.md](docs/stdlib/FINDINGS-v0.7.0.md).

## Tài liệu

| Tệp | Nội dung | Trạng thái |
|---|---|---|
| **[docs/HANDOFF-FREEZE.md](docs/HANDOFF-FREEZE.md)** | 🧊 **Iris TẠM ĐÓNG BĂNG — bàn giao `ivyc`**: việc đầu tiên (**V1, đang crash `0xC0000374`**, không cần C++), việc thứ hai (**A1+A2, 2 file**), danh mục **17 mảng đã đo xong** (bạn **không** phải đo lại), bốn cạm bẫy đã làm tài liệu Iris sai, và **điều kiện mở lại** | 🧊 đọc trước |
| **[docs/READINESS.md](docs/READINESS.md)** | **Đã đủ ABI chưa?** — đối chiếu 7 mặt cắt và 4 mức L0–L3 với trạng thái **mã**: đặc tả **5/7 mặt cắt đủ**, mã `0/30` fixture. Không còn gì Iris chặn | 📊 đọc trước |
| [docs/ABI-MAP.md](docs/ABI-MAP.md) | Bản đồ ABI: layout, symbol, vtable, calling convention, bảng nợ G1–G10, mức L0–L3, quyết định D1–D4; **§2.5 bảng Linux/Itanium 17 hình dạng, §10 cái gì giống/khác giữa hai ABI** | 🟡 nháp để chốt |
| [docs/UNWRITTEN.md](docs/UNWRITTEN.md) | **Còn gì Iris CHƯA viết** (chỉ ABI): chia bốn loại không thể lẫn — viết được **ngay** (§1, gồm `__stdcall`/`__fastcall` x86, libc++, PMF truyền Itanium x86, `tuple`, `expected<float,E>`); đo **một phần** (§2); **không viết được** vì chờ A1/A2, D3, runtime (§3); **thuộc người khác** — Olympia (§4); và lỗ hổng Iris **nhận** (§5) | 📋 bản đồ |
| [docs/STDCALL-X86.md](docs/STDCALL-X86.md) | **H1 — `__stdcall`/`__fastcall` x86**: mã mangling là **một ký tự** sau `Y` (`A`/`G`/`I`), **không có** `@N` hậu tố; ai dọn stack (`ret 24`/`ret 16`/`ret 0`); **`__fastcall(2 int)` = `ret 0`** vì cả hai tham số ở `ecx`/`edx`; **Itanium không có callconv** (attribute bị bỏ qua) | 🟢 đo xong 7/7 + 3/3 |
| [docs/PMF-PASSING.md](docs/PMF-PASSING.md) | **H2 — truyền PMF trên Itanium**: cùng 8 B nhưng `void*` đi `ptr`, `long long` đi `i64`, **PMF đi `byval`** ⇒ quy ước phụ thuộc **kiểu**, không **kích thước**; x86 vào `byval`/ra `sret`, x64 vào 2×`i64`/ra `{i64,i64}` | 🟢 đo xong 7/7 |
| [docs/LIBCXX-LAYOUT.md](docs/LIBCXX-LAYOUT.md) | **H3 — libc++ vs libstdc++**: 8/9 kiểu khớp từng byte; **chỉ `std::string` khác** (24 vs 32 B, thứ tự trường **ngược**, SBO 23 vs 15). Cờ `optional` ở **byte khác nhau** (`none` của libstdc++ có `98 ff` ở byte 0) ⇒ bitcast chỉ an toàn cho `vector`/`unique_ptr`/`string_view` — **lưu ý 0.7.0:** kết luận này chỉ giữa **hai thư viện C++** (`string_view` chỉ khớp `sizeof`, libstdc++ `{len,ptr}` vs MSVC `{ptr,len}`); Vyn 0.7.0 `string` 32 B không SSO, `vector<T>` 32 B 4 trường, `slice<T>` ↔ `std::span<T>` mới khớp `{ptr,len}` | 🟢 đo xong 7/7 (Linux) |
| [docs/STDFN-SBO.md](docs/STDFN-SBO.md) | **H4 — SBO của `std::function`**: chữ ký **không** đổi `sizeof` (6 chữ ký); SBO **thật** đo bằng **đếm cấp phát**: libstdc++ **16 B**, libc++ **24 B** (không phải `sizeof−8`). **Phía MSVC: SBO 48/32 B** — quy tắc `SBO = sizeof − k×con trỏ` | 🟢 đo xong 5/5 + 2/2 |
| [docs/FLOAT-AGGREGATE.md](docs/FLOAT-AGGREGATE.md) | **P4 — struct chứa `float`/`double`**: "đi qua `xmm`" **sai cho cả hai ABI**. MSVC x64 **nén vào thanh ghi nguyên** (`{float}`→`i32`, `{float,int}`→`i64`), còn lại `sret`; Itanium x64 **tách `coerce`**; Itanium x86 **luôn `sret`**; MSVC x86 tách từng trường | 🟢 6/6 |
| [docs/TUPLE-LAYOUT.md](docs/TUPLE-LAYOUT.md) | **H7 — `tuple<A,B,C>`**: **ĐẢO NGƯỢC** thứ tự khai báo (`<char,double>` → `T0@8 T1@0`), **không** tối ưu (`<char,double,char>` = 24 B). **MSVC x64/x86 = Itanium x64/x86, 8/8 từng byte** | 🟢 5/5 |
| [docs/STDFN-COST.md](docs/STDFN-COST.md) | **H5 — callback có cấp phát**: vượt SBO **không** làm lời gọi đắt (Δ ≤ 1.6 chu kỳ); tiền trả một lần lúc **TẠO**: **+47…+270 chu kỳ**. Ba thư viện khác nhau rõ rệt | 🟢 3 nền |
| [docs/FN-TYPE-MANGLING.md](docs/FN-TYPE-MANGLING.md) | **G3 nối tiếp — mã kiểu HÀM**: Itanium **`F…E`** (`FviE`); MSVC **`P6A`** (con trỏ) ≠ **`$$A6A`** (kiểu hàm trần) ≠ **`A6A`** (tham chiếu); `void(void)` = `$$A6AXXZ` **không có `@Z`**; con trỏ hai cấp **`PEA`** x64 / **`PA`** x86 | 🟢 13/13 |
| [docs/PMF-CODE.md](docs/PMF-CODE.md) | **G3-d — mã kiểu PMF**: `<callconv><cv><ref>A`, **bảng bit** của thuộc tính (`A/B/C/D` = không/const/volatile/const-volatile, `G/H` = `&/&&`); `__stdcall` = **`G`** ở **cả** mã hàm và PMF; x64 **bỏ qua** callconv; **`noexcept` không được mã hoá** | 🟢 8/8 + 6/6 |
| [docs/VBASE-STRUCT.md](docs/VBASE-STRUCT.md) | **P1 — struct by-value của lớp kế thừa ảo**: **luôn** ở bộ nhớ — `sret` (ba nền) hoặc **`inalloca`** (MSVC x86, nền duy nhất). `sizeof` **×8**: `{int}` + 1 base ảo = **32 B** x64 / **16 B** x86; có đối chứng âm | 🟢 6/6 |
| [docs/PMF-MSC.md](docs/PMF-MSC.md) | **P2 — PMF phía MSVC**: x86 có **ba** kích thước (4/8/**12 B**) và **ba** quy ước — vào `byval` cả ba, ra `i32`/`i64`/**`sret`**; x64 vào `ptr`, ra `ptr` (8 B) / **`sret`** (16 B). Đối chứng: con trỏ hàm 4 B đi `ptr` | 🟢 7/7 |
| [docs/RTTI-DEEP.md](docs/RTTI-DEEP.md) | **P3 — typeinfo cây kế thừa sâu**: `sizeof(_ZTI)` = 16 B (không base) / **24 B ở mọi độ sâu** / 56 B (đa kế thừa) / 40 B (base ảo). `__si` **không** phình theo độ sâu; `_ZTS` không gộp | 🟢 12/12 |
| [docs/WIDE-TYPES.md](docs/WIDE-TYPES.md) | **§5 — `unique_ptr<T[]>` + 4 kiểu ký tự rộng**: `T[]` **không** thêm byte (4/4 môi trường); deleter có trạng thái mới tốn 1 từ. `wchar_t` **2 B MSVC** / **4 B Itanium** (theo *họ*, không bit-ness); mã thật `w`/`Ds`/`Di`/`Du` — tài liệu cũ ghi `_W/_S/_U/_Q` **sai** | 🟢 10/10 |
| [docs/ABI-SYMBOLS.md](docs/ABI-SYMBOLS.md) | Thiết kế symbol / name mangling: hợp đồng hiện tại, đối chiếu clang cho cả hai ABI, **§4A bảng mã Itanium đo thật** (25 kiểu + 5 quy tắc + `std::` cái nào ổn định), yêu cầu tối thiểu, fixture | 🟡 nháp để chốt |
| [docs/ABI-VTABLE.md](docs/ABI-VTABLE.md) | Layout vtable, RTTI, thunk; kế hoạch L2 → L3; **§4 Itanium đo thật** — 5 slot, hai slot dtor, `_ZTI` ba hình dạng, bảng phụ `-16` + `_ZThn16_`, và vì sao trên Linux L2 **không thể** không có typeinfo | 🟡 nháp để chốt |
| [docs/ABI-CALL-COST.md](docs/ABI-CALL-COST.md) | Mô hình và giao thức đo chi phí gọi Vyn ↔ C++ so với Rust/Zig↔C/C++; **§9** Linux có đổi kết luận không | 🟡 nháp để chốt |
| [docs/windows/TYPE-MAP.md](docs/windows/TYPE-MAP.md) | Ánh xạ kiểu Vyn ↔ C++ trên Windows, đo bằng **MSVC thật** (`cl.exe` 19.51) + clang: hai họ kiểu (nguyên thuỷ Vyn vs thuần C theo `--target`), mã đúng x86/x64; trạng thái quyết định V1–V5; cổng `#pragma vyn cnumber` + cảnh báo | 🟢 đã chốt · chờ sửa |
| [docs/windows/FINDINGS-v0.6.0.md](docs/windows/FINDINGS-v0.6.0.md) | 12 phát hiện của Iris đối với đội triển khai (F1–F12): sai mangling, sai độ rộng, lỗ hổng biểu đạt, ngữ nghĩa `#pragma vyn cnumber` — mỗi mục kèm mức P0–P3, `file:dòng`, output đo | 🟢 sẵn sàng chuyển |
| [docs/linux/FINDINGS-v0.7.0.md](docs/linux/FINDINGS-v0.7.0.md) | Phát hiện trên **Vyn 0.7.0 / Linux x86_64** (L-F1…L-F4): A5 đúng 30/30, A7 vtable/RTTI/thunk **chạy thật** trừ dtor base (L-F4: `~DB` không gọi `~DA`); struct by-value thiếu `byval`/`sret`/`coerce` trong IR (A6) và **`U24` 24 B hỏng thật** khi link + gọi với g++; `int64`→`l` (`long`) cần chốt văn bản — kèm `file:dòng`, lệnh đo, cổng `abi_fixtures_linux.py` + `abi_crosslink_linux.py` + `abi_l2_linux.py` | 🔴 chờ đội `ivyc` |
| [docs/FOR-DEV-TEAM.md](docs/FOR-DEV-TEAM.md) | **Một trang cho đội `ivyc`**: Iris đang đo ra cái gì hỏng trong Vyn — `file:dòng`, hiện tượng, đặc tả bản vá, và lệnh đo lại. Hôm nay `0/30` = A1 (mangle, 15 dòng) + A2 (`byval`/`sret`, 15 dòng) + callconv; chuỗi V crash/rò rỉ. Không giải thích ABI, chỉ việc phải sửa | 🔴 việc đang mở |
| [docs/HANDOFF-DROP-GLUE.md](docs/HANDOFF-DROP-GLUE.md) | **Bàn giao cho đội phát triển Vyn**: hai lỗi vòng đời giá trị — copy ctor khai báo bị bỏ qua (**crash thật**, `0xC0000374`, có đối chứng âm và đối chứng C++ đúng trên cùng nguồn) và field không có drop glue (rò rỉ); `file:dòng` cho cả hai đầu cần sửa, **thứ tự commit bắt buộc** (D1 trước D2), bảy cạm bẫy, bảy fixture nghiệm thu | 🔴 chặn, đã bàn giao |
| [docs/stdlib/NONTRIVIAL-ELEM-ABI.md](docs/stdlib/NONTRIVIAL-ELEM-ABI.md) | **Vòng đời phần tử** — vì sao `vector<T>` với `T` không trivial chưa qua biên được, đo bằng `vyn-stage0` chứ không đọc spec: bốn lỗ hổng (không chaining dtor của field, không gọi được `~T()`, copy ctor parse nhưng **không được gọi** = bit-copy, không có move ctor), **bốn giả định cũ đã bị bác bỏ** kèm §1, chỗ memcpy hỏng (double free) và chỗ **tình cờ đúng** (SSO) | 🔴 chặn tới khi G-a/G-b/G-c xong |
| [docs/stdlib/OWNERSHIP-ABI.md](docs/stdlib/OWNERSHIP-ABI.md) | Đặc tả quyền sở hữu; luật đặt tên: **mượn tên STL chỉ khi bitcast được** (không có `Box`/`Rc`/`Arc` của Rust). `unique_ptr<T>` (1 từ, **layout** khớp `std::unique_ptr` cả hai nền — **lưu ý 0.7.0:** chỉ layout, **không by-value**: C++ hidden ref/`sret`, Vyn raw ptr/`%rax`), `unique_ptr<T,D>` (2 từ, **deleter ở word 0**), `rc_ptr<T>` (đếm không nguyên tử, nội bộ, control block một khối; **tên riêng** vì khác bố cục `std::shared_ptr`), `arc_ptr<T>` **chưa chốt** (§3.4 nói vì sao: chưa có thread, và đặc tả không kiểm được thì không viết), `??_G` ở slot 0, cặp `operator new`/`delete`, quá-aligned; bảng 8 kiểu không tương thích | 🟢 đã chốt (O1–O10) |
| [docs/stdlib/STRING-VEC-ABI.md](docs/stdlib/STRING-VEC-ABI.md) | Đặc tả bố cục & ABI của thư viện chuẩn Vyn: `string`, `string_view`, `span<T>`, `vector<T>` (bỏ tiền tố `std::`) — **lưu ý 0.7.0:** Vyn dùng `string` 32 B `{ptr,len,cap,Arena}` (không SSO), `vector<T>` 32 B 4 trường, `slice<T>` 16 B (`span` cũ), không có `string_view` riêng; **không bitcast** `string`/`vector<T>`, `slice↔span` chỉ by-value Linux; S11 (một đặc tả + thunk) **mâu thuẫn 0.7.0 → quyết định mở**; đối chứng chi phí với Rust; bảng S1–S14 có cột TT 0.7.0 | 🟡 lịch sử/đối chiếu (S11 mở) |
| [docs/VERIFY.md](docs/VERIFY.md) | **Cách tự kiểm chứng mà không cần tin Iris**: 45 khẳng định, lệnh tái sinh từng cái, giới hạn của phép kiểm, quy trình nghiệm thu khẳng định mới | 🟢 chốt |
| [docs/HANDOFF-G2-G4.md](docs/HANDOFF-G2-G4.md) | Đặc tả chuyển giao để đội triển khai đóng **G2** (mangle struct `U<ten>@@`) và **G4** (`byval`/`sret`/phân loại aggregate): gốc `file:dòng`, bảng vàng 17 hình dạng đo bằng clang **và** `cl.exe` (cross-link hai chiều, hai target), quy tắc x64/x86, cạm bẫy, thứ tự commit, tiêu chí nghiệm thu | 🟢 sẵn sàng chuyển |
| [docs/ERROR-MODEL.md](docs/ERROR-MODEL.md) | **Có nên triển khai `try`/`catch`/`throw`?** So bốn cái giá (chu kỳ, code size, borrow soundness, bề mặt FFI), bốn phương án (full EH / shim+`expected` / `try` lan truyền / dispatch kiểu `switch`), và chốt theo lớp: ABI hôm nay, cú pháp rẻ, full EH chỉ khi đủ ba điều kiện đo được. **Độ ổn định thấp** — quyết định sẽ được làm lại khi ngôn ngữ phát triển (§9) | 🟡 tạm chốt |
| [docs/EXCEPTION-POLICY.md](docs/EXCEPTION-POLICY.md) | **Chính sách exception ở biên**: Vyn không có exception (lý do trong `spec/dropped.md` §2.3), nhưng đo được rằng nó **không** miễn phí — không CFI ⇒ `terminate`, có CFI mà không landing pad ⇒ C++ đi xuyên và **drop glue bị bỏ qua**; Win64 không tắt được `.pdata`; 11/21 bề mặt std là `noexcept`. Chốt: shim `catch(...)` ở biên + CFI luôn phát + không dùng `nounwind` làm hàng rào. **Tạm chốt**, có thể làm lại khi có runtime/borrow check/đo workload thật | 🟡 tạm chốt |
| [docs/SEXP-MODEL.md](docs/SEXP-MODEL.md) | **Trình biên dịch mẫu bằng Python để thử lý thuyết lỗi**: cùng một chương trình 3 tầng hạ xuống 5 mô hình (`direct`, EH ngoài vòng, EH mỗi lời gọi, `expected`, shim `std::expected`→`Sex`), đo ns/lời gọi trên Windows + Linux; kết quả: EH ngoài vòng ≈ miễn phí, `throw` ~2.8–4.0 µs, `expected`/shim +0.9–1.3 ns **mỗi tầng**, hoà vốn ở `p* < 0.07%` lỗi; kèm giới hạn (máy không phải phòng đo, `T=int`, C++ không phải Vyn). Kết luận **tạm chốt**, có thể làm lại | 🟡 đo được, kết luận tạm |
| [docs/EXPECTED-ABI.md](docs/EXPECTED-ABI.md) | **ABI của `optional<T>`/`expected<T,E>` trên MSVC và Itanium** — đặc tả đầy đủ: bố cục (payload @0, tag byte ngay sau payload, công thức `sizeof`), ngữ nghĩa tag, calling convention **cả bốn nền**, mangling hai nền, điều kiện bitcast, đường chuyển khi không bitcast. Phát hiện chính: bố cục **khớp từng byte** giữa MSVC STL và libstdc++, nhưng convention **lệch ở đúng một ô** — kiểu *trivially copyable + có default ctor người dùng* (chính là `std::optional`) trả về trong `RAX` trên Itanium và qua hidden pointer trên MSVC; nên Vyn phải phát kiểu có **hai cờ** `trivially_copyable` + `has_user_ctor`. Itanium **không** mã hoá kiểu trả về trong symbol (`_Z10make_opt_iv` cho cả `optional<int>` và `int`). **0.7.0:** Vyn làm ngược — `{hasValue@0, value, error}`, `optional<int>` 8/4, `expected<int,int>` 12/4 (không union) ⇒ **không bitcast**, thunk nếu buộc; tên `optional`/`expected` giữ nguyên, không hứa bitcast | 🟡 đo xong + lệch 0.7.0 |
| [docs/windows/CLASS-LAYOUT.md](docs/windows/CLASS-LAYOUT.md) | **Class / kế thừa / con trỏ thành viên trên Windows (MSVC)** — *tính năng ngôn ngữ*, không phải STL: con trỏ hàm = 1 word; **PMF không phải một con trỏ** và rộng theo *lớp* (8 → 16 B, và **12 B = 3 từ** ở x86 + kế thừa ảo) ⇒ cặp `{fn, env}` 2 từ **không đủ** ở mọi nền; cùng 8 B nhưng khác số phân loại (PMF đi `ptr`, `struct` đi `i64`; PMF trả `RAX` **không** `sret`); con trỏ dữ liệu thành viên chỉ là offset 4 B; cross-link `clang`↔`cl` hai chiều hai target; chi phí gọi `pmf_cost`. **Bản đối xứng**: [docs/linux/CLASS-LAYOUT.md](docs/linux/CLASS-LAYOUT.md) | 🟢 đo xong; `fn` 2 hay 3 từ chưa chốt |
| [docs/windows/TYPE-CLASS.md](docs/windows/TYPE-CLASS.md) · [docs/linux/TYPE-CLASS.md](docs/linux/TYPE-CLASS.md) | **Phân loại kiểu "lạ" ở biên, riêng từng nền tảng** (tính năng ngôn ngữ, như `CLASS-LAYOUT`): `long double` = **`double` trên MSVC** nhưng **`x86_fp80` trên Itanium** (bốn nền, ba bố cục); `__int128` = **lỗi biên dịch trên 32-bit**, và bốn đường truyền khác nhau trên 64-bit (`ptr`+`<2xi64>` vs coerce+struct); `_Float16` = **lỗi biên dịch trên x86**; `_BitInt` **tạm bỏ qua** | 🟢 đo xong 5/5 |
| [docs/TEMPLATE-MANGLING.md](docs/TEMPLATE-MANGLING.md) | **G9 đo THỰC** — bảng vàng symbol template trên **4 nền**, và vì sao "chèn chữ" **không** cứu được: Itanium dùng `S0_`/`T0_` (quy chiếu ngược tới tham số template), MSVC **nhân `@` theo độ sâu lồng nhau** (`Box<J>` = 3 `@`, `Box<Box<J>>` nhiều hơn), non-type param có mã riêng (`Li3E` / `$02`) | 🟢 đo xong 4/4 |
| [docs/PACK-BITFIELD.md](docs/PACK-BITFIELD.md) | **G10 — ĐÓNG BĂNG, TRẠNG THÁI BẤT ĐỊNH**: `#pragma pack(1)`, bitfield, `alignas(32)` là ba tính năng **bị đóng băng**; Vyn có thể triển khai hoặc không. Ghi rõ trạng thái bất định thay vì giả vờ đã chốt, kèm ba điều kiện bỏ đóng băng phải **đo được** | 🧊 bất định |
| [docs/linux/CLASS-LAYOUT.md](docs/linux/CLASS-LAYOUT.md) | **Cùng tính năng ấy trên Linux (Itanium)**: PMF **luôn** 16 B (x64) / 8 B (x86) cho **cả 5 hình dạng** — không phụ thuộc lớp, tức *thêm* đa kế thừa/`virtual`/kế thừa ảo **không** thêm byte nào; cái giá là lớp thường 16 B thay vì 8 B; con trỏ dữ liệu thành viên **8 B** ở x64; PMF trả bằng hai thanh ghi, **không** `sret`; cross-link `g++`↔`clang++` hai chiều | 🟢 đo xong |
| [docs/stdlib/FUNCTION-ABI.md](docs/stdlib/FUNCTION-ABI.md) | **`std::function<Sig>` — *kiểu STL*, phạm vi hẹp đúng một câu: *bitcast được không***. Ba bố cục **64 / 40 / 32 B** (không có con số chung); "SBO 64 B" **sai** — ngân sách thật **48 / 32 / 16 B**, nên **một ngưỡng SBO duy nhất cho mọi nền không tồn tại**; bốn lý do độc lập loại bitcast (ba bố cục, có `virtual`, ngưỡng khác nhau, Vyn không có `manager` để C++ huỷ `env`). Class/kế thừa **không** ở đây — đó là tính năng ngôn ngữ, xem hai dòng trên | 🟡 đo xong; kiểu `func<>` của Vyn **tạm hoãn** (§4A) — dùng `import cpp <functional>` |
| [docs/stdlib/STD-FUNCTION-USAGE.md](docs/stdlib/STD-FUNCTION-USAGE.md) | **Đo THẬT trên mã nguồn 15 dự án C++ lớn** (godot, tensorflow, llvm, opencv, grpc, protobuf, drogon, spdlog, abseil, fmt, …) để trả lời *"không bitcast được có đau không?"*: `std::function` ở chữ ký API công khai **9/15 dự án, 328 lần** — nhưng chỉ **2.1%** (23/1080) nằm trên ranh giới **DLL/plugin/shared library**, ở **3/15** dự án. ⇒ **không** đổi tên `func<>` thành `function`; kiểu `func<>` của Vyn **TẠM HOÃN** — đường chính thức là **nhập thẳng** `import cpp <functional>` (spec `vyn05.md` §5 đã có) | 🟢 đo xong |
| **[docs/stdlib/STD8-ABI.md](docs/stdlib/STD8-ABI.md)** | **Nguồn chân lý 0.7.0 cho 8 kiểu `std/` + `rt.__vyn_file`** (đo bằng `theory/std8_layout.py`, **123/123**, Win64 = Linux): layout + calling convention (IR rule + asm Vyn vs C++ thật) + **quyết định bitcast/thunk/tên từng kiểu** — `slice<T>` ↔ `std::span<T>` khớp layout (by-value chỉ Linux); `unique_ptr<T>` chỉ layout; `string`/`vector<T>`/`hash_map`/`hash_set`/`optional`/`expected` **không bitcast**; `rt.__vyn_file` 8 B `{uint64 handle}` = `FILE*`, không export; giữ tên hiện có (tên không hứa bitcast), **S11 là quyết định mở** | 🟢 đo xong, đã chốt quyết định |
| **[docs/stdlib/FINDINGS-v0.7.0.md](docs/stdlib/FINDINGS-v0.7.0.md)** | **Hai finding mới trên 0.7.0**: **S-F1 (P0)** `sizeof` sai khi struct chứa `Arena` (phụ thuộc thứ tự `import`; `string` 24/32, `struct B { Arena a; }` = 0 Win / 1 Linux; nghi `hir_builder.vyn:505` `ssize_[li]=0`); **S-F2 (P1)** `slice<T>` instantiate hỏng mangling (`type mangling is out of scope for H6.2b`, IR có `declare` trùng tên, clang lỗi) — mỗi mục có kỳ vọng, thực tế, `file:dòng`, hệ quả, đề xuất, tiêu chí nghiệm thu | 🔴 chờ đội `ivyc` |
| [docs/DESIGN-BACKLOG.md](docs/DESIGN-BACKLOG.md) | **Còn phải thiết kế gì**: bảng tồn đọng quyết định chia ba tầng (bit / ngữ nghĩa / chính sách biên), 11 kiểu còn thiếu đặc tả, 11 cơ chế ở biên chưa chốt (exception, RTTI, con trỏ hàm, template, pack, kế thừa ảo, new/delete, TLS…), thứ tự đề nghị — mỗi dòng ghi rõ đo được ngay hay bị chặn, và "không thiết kế bây giờ" |
| [docs/NEXT-STEPS.md](docs/NEXT-STEPS.md) | **Một trang duy nhất trả lời "làm gì tiếp"**: bốn chuỗi độc lập (V vòng đời giá trị, A ABI, S thư viện chuẩn, M đo chi phí) với thứ tự bắt buộc bên trong từng chuỗi, cái nào chặn cái nào, cổng tự kiểm của từng chuỗi, điều kiện bật CI, và ba việc bắt đầu được **hôm nay** không chờ gì | 🟢 tra cứu, điều phối |
| [verify.py](verify.py) | Chạy lại **toàn bộ** khẳng định trong `docs/` bằng toolchain của chính máy đang chạy: bảng vàng, đối chiếu bảng tài liệu với số đo mới, cross-link clang↔`cl` hai chiều hai target, probe 5/5, parity STL 54/54, hợp đồng sở hữu 47/47, họ `basic_string<C>` 92/92, vòng đời phần tử 50/50, **và bốn khẳng định Linux** (libstdc++ thật, bảng vàng Itanium, g++↔clang++ mangling, bảng ABI-MAP §2.5), cộng **exception**, **sexp**, **expected** và **callable**; ghi `verify.json` kèm phiên bản toolchain | ✅ 17/17 hôm nay |
| [theory/abi_crosslink.py](theory/abi_crosslink.py) | Kiểm chứng chéo: cùng một TU C++, callee/caller tráo `clang++` ↔ `cl.exe`, so hash struct nhận được — chứng minh bảng vàng là ABI MSVC thật, không phải "clang tự nghĩ ra" | ✅ x64+x86, 16 hình dạng, 2 chiều |
| [theory/abi_msvc_theory.py](theory/abi_msvc_theory.py) | Kiểm chứng lý thuyết: phát LLVM IR đúng hình dạng MSVC x64 rồi cho clang++ link với C++ thật | ✅ 5/5 probe đạt |
| [theory/abi_sweep.py](theory/abi_sweep.py) | In **bảng vàng MSVC** cho G2/G4: sinh 17 hình dạng struct, hỏi `clang++` cho cả x64 và x86, in ra symbol + chữ ký IR mà Vyn phải sinh (đầu vào của HANDOFF §2) | ✅ 17/17 hình dạng |
| [theory/abi_fixtures.py](theory/abi_fixtures.py) | **Cổng nghiệm thu G2/G4**: sinh fixture Vyn, chạy `vyn --llvm`, so symbol + chữ ký IR với bảng vàng clang; thoát mã 1 khi còn dòng đỏ | 🔴 0/30 hôm nay (G1+G2+G4 chưa đóng) |
| [theory/call_cost.py](theory/call_cost.py) | Protocol v0 đo chi phí gọi: T0/T1 (C++), T5/T6 (Rust/Zig qua shim `extern "C"`), T7/T8 (gọi C trực tiếp) — `rdtsc`+`lfence`, tiến trình riêng, xen kẽ A/B/B/A, trừ vòng rỗng | ✅ bảng nền ở [ABI-CALL-COST.md](docs/ABI-CALL-COST.md) §6 |
| [theory/call_cost_m1.py](theory/call_cost_m1.py) | **Protocol v1 (M1)** trên Vyn 0.7.0: T0/T2/T3/T4/T3c/T5c (Linux) + T0/T4/T3c/T5 (Windows), 31 mẫu, trung vị+MAD, paired chain ratio, JSONL + disasm; T2/T3 Windows chặn bởi A1/A2 | 🟡 đo một phần scalar, chưa kết luận "rẻ hơn" — [ABI-CALL-COST.md](docs/ABI-CALL-COST.md) §10 |
| [theory/stl_parity.py](theory/stl_parity.py) | Kiểm chứng parity bố cục STL: sinh probe C++, biên dịch `cl` cho **cả x86 và x64**, đối chiếu 54 con số (size, offset, ngưỡng SSO, 0 cấp phát khi adopt, **thunk S11** khứ hồi byte-exact sang bố cục libstdc++/libc++ dựng mô phỏng) | ✅ 54/54 đạt |
| [theory/ownership_parity.py](theory/ownership_parity.py) | Kiểm chứng hợp đồng sở hữu: `sizeof`/offset của `unique_ptr`/`shared_ptr` trên x86+x64, recipe chuyển nhượng bằng bitcast, deleter ở word 0, `delete` qua base ảo (`??_G` slot 0, COL ở `-1`), 1 vs 2 khối của `shared_ptr`, aligned new cho `alignas(32)` | ✅ 47/47 đạt |
| [theory/string_family.py](theory/string_family.py) | Đo họ `basic_string<C>` (C = 1/2/4 byte) trên x86+x64: `sizeof`/align, ngưỡng SSO 15/7/3, khối SSO do Vyn dựng cho C++ đọc và `push_back`, khối heap do Vyn cấp cho C++ nhận và tự giải phóng đúng một lần, `sizeof(wchar_t) == 2` | ✅ 92/92 đạt |
| [theory/vector_nontrivial.py](theory/vector_nontrivial.py) | Đo phía C++ cho `vector<T>` không trivial, x86+x64: huỷ gọi `~T()` đúng `n` lần; grow **move-construct** từng phần tử (`3 move / 0 copy / 3 dtor`); `T` trivial thì realloc bằng memcpy; **memcpy làm gì** — chuỗi SSO thì đúng (dữ liệu trong object), chuỗi dài thì hai chủ → **double free**, kiểu tự trỏ thì con trỏ nội bộ vẫn trỏ chỗ cũ | ✅ 50/50 đạt |
| [theory/vyn_lifetime_probe.py](theory/vyn_lifetime_probe.py) | Bảng trạng thái **của Vyn** (không phải của C++): chạy `vyn-stage0` trên 5 fixture (lỗ hổng field glue có hai fixture — có `~H` và **không** có `~H`, để bản vá nửa vời không lọt) và in `GAP`/`OK`/`CHG` cho từng lỗ hổng vòng đời; in `CAN SUA TAI LIEU` khi một lỗ hổng được vá — để tài liệu không bị lạc hậu âm thầm | ⚪ 5/5 lỗ hổng còn (khớp tài liệu) |
| [theory/abi_linux.py](theory/abi_linux.py) | **Bảng vàng Itanium** (Linux) + ba phép đo thật: 17 hình dạng trên `x86_64`/`i686-unknown-linux-gnu`; `g++` ↔ `clang++` có đọc cùng một Itanium không (G-L1 — thay cho cross-link `cl.exe` của Windows); mangling `std::` ổn định đến đâu (G-L2); `_ZTV`/`_ZTI`/thunk đọc từ IR (G-L3) | ✅ 17/17 · G-L1 khớp · G-L3 đạt |
| [theory/abi_l2_linux.py](theory/abi_l2_linux.py) | **Fixture L2 thật** trên Vyn 0.7.0 (WSL, g++ 12.2, `-no-pie`): C++ gọi ảo class Vyn (`VA`/`VD` override/`VC` qua `VB*` + `_ZThn16_`), Vyn gọi ảo C++ (`CppDerived` qua `CppBase*`), `_ZTV`/`_ZTI`/`_ZTS`/thunk/slot D2+D0 kiểm cả tĩnh IR lẫn chạy thật; phát hiện L-F4: `~DB` không gọi `~DA` | 🟡 **20/21** — 1 SAI `dtor_base` (L-F4) |
| [theory/linux_std.py](theory/linux_std.py) | Đo **libstdc++ thật**, không mô phỏng: chạy C++ trong WSL `Debian` (`g++ 12.2`) đọc từng word của `std::string`, in layout/SSO/tăng trưởng/mangled name; **bác bỏ** câu cũ "0 copy trên Linux" — `cap`@16 thay vì @24, tức `string` phải qua thunk, còn `vector<T>` bitcast được | ✅ 11/11 khẳng định |
| [theory/std8_layout.py](theory/std8_layout.py) | Đo **8 kiểu `std/` + `rt.__vyn_file` trên Vyn 0.7.0** (stage 1, Win64 + Linux): layout từ `%struct.*`/GEP/asm hạ IR (không `offsetof`, không tin tài liệu), calling convention từ asm; **không** chạy lại phần C++ đối chứng (lệnh ở `STD8-ABI.md` §7) | ✅ 123/123 (cần `IRIS_VYN` = stage 1 0.7.0) |
| [docs/linux/TYPE-MAP.md](docs/linux/TYPE-MAP.md) | **Bản đối xứng cho Linux (LP64)**: `long` 8 B (`l`) vs `long long` 8 B (`x`), `wchar_t` 4 B, `long double` 16 B; bảng mã Itanium đo bằng `g++` + `clang++`; phải chốt `int64` là `l` hay `x`; bố cục LP64 so với Windows; chỗ Linux **an toàn hơn** (linker bắt được `l` ≠ `x`) và chỗ vẫn im lặng | 🟢 mới, đo thật |
| [theory/pmf_cost.py](theory/pmf_cost.py) | Đo **chi phí gọi qua biên**: cùng một method, 5 đường (gọi trực tiếp / wrapper nhận PMF / PMF trần / PMF đa kế thừa / thunk `extern "C"`). Trả lời bằng chu kỳ câu *"bỏ PMF thì FFI đắt thêm bao nhiêu?"* — kết quả: thunk **rẻ hơn** PMF, nên lý do giữ PMF là *mất khả năng dispatch lúc chạy* | ✅ 5/5 (Windows) · 5/5 (Linux) |
| [theory/callable_layout.py](theory/callable_layout.py) | Đo **con trỏ hàm / con trỏ thành viên** (*tính năng ngôn ngữ*): `sizeof` bằng **cả `cl` và `clang`** (để phát hiện lệch giữa bảng vàng và ABI thật), quy ước truyền đọc từ IR, cross-link `clang`↔`cl` **và** `g++`↔`clang++` hai chiều hai target, và đối chiếu bảng §1 của **cả hai** `CLASS-LAYOUT.md` với số đo mới | ✅ 13/13 (Windows) · 8/8 (Linux) |
| [theory/std_function_layout.py](theory/std_function_layout.py) | Đo **`std::function<Sig>`** (*kiểu STL*): ba bố cục 64/40/32 B, `cl` và `clang` phải đồng ý về nó, `Sig` không đổi `sizeof`, và **đếm `operator new`** để biết env bao nhiêu byte thì không cấp phát (48/32/16 B) | ✅ 4/4 (Windows) · 3/3 (Linux) |
| [theory/type_class.py](theory/type_class.py) | Đo **cách truyền/trả về** của kiểu "lạ" trên **4 nền** bằng một `clang` (`-cc1 -triple`): `long double`, `__int128`, `_Float16`, `_BitInt(65)`, + `double`/`float` đối chứng | ✅ 5/5 (Windows) · 5/5 (Linux) |
| [theory/g9_mangling.py](theory/g9_mangling.py) | **G9**: symbol THẬT của template trên **4 nền** (một `clang` sinh cả symbol MSVC) — `I..E`/`??$…@`, mã kiểu, không trùng giữa hai specialization | ✅ 4/4 (Windows) · 4/4 (Linux) |
| [theory/odr_msvc.py](theory/odr_msvc.py) | **G9/ODR phía MSVC** bằng `cl.exe` + `link.exe` thật: template nằm ở section **`selection 2 (pick any)`** = COMDAT; hàm thường `1 (pick no duplicates)` làm đối chứng; link hai TU cùng instantiate không `LNK2005`; exe chạy in `7` | ✅ 5/5 (chỉ Windows) |
| [theory/g9_type_codes.py](theory/g9_type_codes.py) | **Bảng vàng mã kiểu** 12 kiểu builtin của Vyn cho cả hai ABI — sinh từ compiler, không chép tay. Bảng chữ cái **không theo thứ tự nào đoán được**; MSVC bỏ `unsigned`; 64 bit có `_` | ✅ 12/12 (Windows) · 12/12 (Linux) |
| [theory/doc_for_dev.py](theory/doc_for_dev.py) | `docs/FOR-DEV-TEAM.md` **không lạc hậu**: số khẳng định khớp `verify.py`, có mục mangling, có G9 | ✅ 3/3 (Windows) · 3/3 (Linux) |
| [theory/h1_stdcall_x86.py](theory/h1_stdcall_x86.py) | **H1**: ba callconv × ba arity, symbol từ `dumpbin` + `ret N` từ **asm thật** (`cl /FAs`) | ✅ 7/7 (chỉ Windows) |
| [theory/h1_stdcall_itanium.py](theory/h1_stdcall_itanium.py) | **H1 phía Itanium**: không có callconv trong symbol; `__attribute__((stdcall))` bị bỏ qua trên x86_64 | ✅ 3/3 (Windows) · 3/3 (Linux) |
| [theory/h2_pmf_passing.py](theory/h2_pmf_passing.py) | **H2**: PMF 8 B/16 B đi đường nào — `byval` / `coerce` / `sret` / thanh ghi, đối chứng với `void*` và `long long` cùng 8 B | ✅ 7/7 (Windows) · 7/7 (Linux) |
| [theory/h3_libcxx.py](theory/h3_libcxx.py) | **H3**: `sizeof`/`alignof` của 9 kiểu chạy thật dưới `-stdlib=libc++` và `-stdlib=libstdc++` | ✅ 7/7 (Linux; cần `libc++-dev`) |
| [theory/h4_stdfn_sbo.py](theory/h4_stdfn_sbo.py) | **H4**: SBO thật bằng **đếm cấp phát** (`operator new` bị thay) — libstdc++ 16 B, libc++ 24 B | ✅ 5/5 (Linux) |
| [theory/h4a_stdfn_sbo_msvc.py](theory/h4a_stdfn_sbo_msvc.py) | **H4/MSVC**: thay `operator new` cục bộ trong TU — MSVC cho phép, không cần `/NODEFAULTLIB`; đếm cấp phát tìm SBO từng byte | ✅ 2/2 (chỉ Windows) |
| [theory/p4_float_aggregate.py](theory/p4_float_aggregate.py) | **P4**: 9 hình dạng × 4 nền, **1 hình dạng / 1 file** để không gán nhầm | ✅ 6/6 (cả hai nền) |
| [theory/h7_tuple_layout.py](theory/h7_tuple_layout.py) | **H7**: 8 hình dạng × 4 nền — biên dịch **và chạy**, in offset bằng `&get<I>(t) - &t` | ✅ 5/5 (cần `cl.exe` + `clang++`) |
| [theory/h5_stdfn_cost.py](theory/h5_stdfn_cost.py) | **H5**: rdtsc + lfence, mỗi chế độ một tiến trình, xen kẽ A/B, min qua nhiều lần — tách chi phí **tạo** khỏi **gọi** | ✅ cả hai nền |
| [theory/g3_fn_type_codes.py](theory/g3_fn_type_codes.py) | **G3**: 13 hình dạng × 4 nền, một kiểu / một file, dùng `typedef` vì abstract declarator | ✅ 13/13 (cả hai nền) |
| [theory/g3d_pmf_code.py](theory/g3d_pmf_code.py) | **G3-d**: 12 biến thể × 2 nền, mỗi biến thể đổi **một** thuộc tính | ✅ 8/8 |
| [theory/g3d_pmf_xcheck.py](theory/g3d_pmf_xcheck.py) | **G3-d**: kiểm chéo với H1 (`__stdcall`=`G` ở mã hàm) và chứng minh `noexcept` không mã hoá | ✅ 6/6 |
| [theory/p1_vbase_struct.py](theory/p1_vbase_struct.py) | **P1**: 7 hình dạng × 4 nền + **đối chứng âm** (cùng 4 B, thường vs ảo); mỗi nền **một thư mục riêng** | ✅ 6/6 |
| [theory/p2_pmf_msvc.py](theory/p2_pmf_msvc.py) | **P2**: 5 hình dạng × 2 nền MSVC, cả chiều vào lẫn chiều ra + đối chứng con trỏ hàm | ✅ 7/7 (Windows) |
| [theory/p3_zti_deep.py](theory/p3_zti_deep.py) | **P3**: 5 cây (1/3/5 tầng, base ảo giữa cây, đa kế thừa) — `sizeof(_ZTI)` qua `nm -S` + `dynamic_cast` chạy thật, có **đối chứng âm** | ✅ 12/12 |
| [theory/s5_wide_types.py](theory/s5_wide_types.py) | **§5**: 4 môi trường `unique_ptr` + 4 kiểu rộng trên 4 nền + **mã mangling thật** (biên dịch rồi đọc `nm`) | ✅ 10/10 |
| [theory/mangle_clang_vs_cl.py](theory/mangle_clang_vs_cl.py) | **`clang -triple msvc` có thay được `cl.exe`?** — 12 kiểu (kể cả `unsigned long long` → `_K`): **12/12 khớp chính xác**. Điều kiện để bảng vàng `g9_mangling` tái lập được khi không có MSVC | ✅ 2/2 (chỉ Windows) |
| [theory/std_function_usage.py](theory/std_function_usage.py) | **Đo trên mã nguồn thật**: clone 15 dự án C++ lớn, bỏ comment/chuỗi rồi phân loại từng `std::function` thành *qua biên* (tham số/trả về/field trong header) hay *nội bộ* | ✅ 3/3 · 384 qua biên / 2396 |
| [theory/std_function_public.py](theory/std_function_public.py) | Cùng dữ liệu, xếp theo **API công khai** (macro export / `include/`) vs **nội bộ** (`detail/internal/impl/test`) | ✅ 3/3 · 328 công khai / 56 nội bộ / **0 không rõ** |
| [theory/std_function_boundary.py](theory/std_function_boundary.py) | Câu quyết định: `std::function` có nằm trên **ranh giới DLL/plugin/shared library** không (macro export, thư mục plugin, `add_library(SHARED)`) | ✅ 3/3 · **23/1080 = 2.1%**, 3/15 dự án |
| [theory/std_survey.py](theory/std_survey.py) | Khảo sát các kiểu std **còn lại** (`unique_ptr`, `shared_ptr`, `function`, `optional`, `variant`, `map`, `unordered_map`, `deque`, `list`, `array`, `wstring`, `u16string`, `pair`, `tuple`): `sizeof`/`alignof` trên x86+x64 kèm `is_trivially_copyable`/`is_trivially_destructible` — đầu vào để quyết định kiểu nào bitcast được | ✅ 15 kiểu, 2 target |

## Tự kiểm chứng trong một lệnh

```
python verify.py        # 45 khẳng định: 10 MSVC + 4 Linux + exception + sexp + expected
                        #             + callable + pmf_cost + std_function
#             + stdfn_usage + stdfn_public + stdfn_boundary + stdfn_defer
#             + type_class + g9_mangling + g9_type_codes + odr_msvc + mangle_clang_vs_cl
#             + doc_for_dev + stdcall_x86 + stdcall_itanium + pmf_passing
#             + libcxx_layout + stdfn_sbo + stdfn_sbo_msvc + float_aggregate
#             + tuple_layout + stdfn_cost + fn_type_codes
#             + pmf_code + pmf_code_xcheck + vbase_struct + pmf_msvc + zti_deep + wide_types
```

Không tin bảng trong tài liệu? `doc_table` đọc chính bảng đó rồi **so với số đo lại** bằng
`clang++` trên máy bạn; `crosslink` kiểm xem clang có khớp `cl.exe` thật không. Lệch chỗ nào
in đúng ô đó. Chi tiết và giới hạn: [docs/VERIFY.md](docs/VERIFY.md).

Workflow CI (`.github/workflows/verify.yml`) có **hai** job — `windows` (MSVC + clang) và
`linux` (`g++ 15.2.0` + `clang++ 21.1.8` của `ubuntu-latest`) — và **đã chạy thật, cả hai
xanh** ([run 48956700423](https://github.com/vynlang/Iris/actions/runs/48956700423)): Linux xác
nhận độc lập `libstdc++ x86_64: sizeof=32 cap@2 sso=15 grow=30/60` (bảng §2.9 của
[STRING-VEC-ABI.md](docs/stdlib/STRING-VEC-ABI.md)), **và** `g++` ↔ `clang++` đọc cùng một
Itanium (bảng [ABI-SYMBOLS.md](docs/ABI-SYMBOLS.md) §4A) trên một `g++` cách máy Iris ba năm.
Trigger `push` vẫn **tắt** (chỉ `workflow_dispatch`) cho tới khi Iris xong — điều kiện ở
[VERIFY.md](docs/VERIFY.md) §7.

## Bốn mức tương thích

Mỗi mức là một **tập fixture**, không phải một lời hứa:

| Mức | Nghĩa | Hôm nay |
|---|---|---|
| **L0** | Gọi hàm tự do không mang kiểu class, cả hai chiều | ❌ (chỉ `extern "C"` chạy — đó là ABI C) |
| **L1** | Truyền/trả struct thuần by-value, tham chiếu, con trỏ | ❌ |
| **L2** | Gọi hàm ảo xuyên biên, không RTTI | ❌ |
| **L3** | RTTI, `dynamic_cast`, bắt exception qua biên | ❌ (chưa có kế hoạch mở) |

L0/L1 hôm nay cùng bị chặn bởi hai nợ **G2 + G4**; đặc tả sửa và bảng đối chiếu ở
[docs/HANDOFF-G2-G4.md](docs/HANDOFF-G2-G4.md).

## Phát biểu cần kiểm chứng

> Chi phí gọi Vyn ↔ C++ thấp hơn Rust/Zig ↔ C/C++ (đi qua shim `extern "C"`), đo
> trên chuỗi gọi dài.

Đây là **giả thuyết**, không phải kết luận. [ABI-CALL-COST.md](docs/ABI-CALL-COST.md)
định nghĩa chính xác "chi phí gọi", ma trận treatment, giao thức đo và tiêu chí nghiệm
thu để câu trên có thể sai được.

## Nguyên tắc

1. **Không có khẳng định ABI nào không kèm lệnh tái lập hoặc `file:dòng`.** Không chép
   bảng của Itanium ABI / MS decorated names mà không có output máy đối chiếu.
2. **Corpus → code → spec → docs** là thứ tự tin cậy khi lệch nhau. Tài liệu ở đây cấp
   dưới corpus, trên docs của kho vyn.
3. **Không sửa kho vyn** cho tới khi tài liệu tương ứng chốt (mục *điều kiện đóng nợ*
   trong ABI-MAP §5).
4. Mỗi con số chi phí phải gắn: commit, máy, toolchain, fixture, và một đoạn disassembly
   chứng minh không có lệnh thừa.

## Quyết định

| Mã | Nội dung | Trạng thái |
|---|---|---|
| **D1** | ABI danh nghĩa = ABI nền tảng đích (Itanium trên POSIX, MSVC trên Windows), không có ABI "Vyn" | ✅ chốt |
| **D2** | Làm **MSVC trước** về thứ tự; **Linux là ABI thứ hai song song**, không phải giai đoạn sau. Fixture phải chạy cả hai từ đầu — bảng Itanium là **yêu cầu**, không phải tham chiếu | ✅ chốt lại 2026-12-12 |
| **D3** | RTTI/L3 có mở trong 7.x hay không: **dự án chính quyết định**, Iris không tự quyết. Trong tài liệu này L3 được coi là *ngoài phạm vi* cho tới khi có quyết định đó | ⏳ chờ chủ dự án |
| **D4** | `extern "C"` là ABI C, độc lập D1, không đổi tên | ✅ chốt |

Hệ quả của D2 (mới): mỗi dòng nợ ABI có **hai** cột đối chiếu — `clang -target
x86_64-pc-windows-msvc` **và** `-target x86_64-unknown-linux-gnu`. Bảng Itanium ở
[ABI-SYMBOLS.md](docs/ABI-SYMBOLS.md) §4A và [ABI-VTABLE.md](docs/ABI-VTABLE.md) §4 là
**yêu cầu của 7.x**, không phải "để sau". Trên Linux, D3 (RTTI) chặn sớm hơn: `_ZTI` là
slot 1 của `_ZTV` và bắt buộc.

## Kiểm thử lý thuyết

Không cần Vyn, vẫn kiểm chứng được "hình dạng IR trong tài liệu là đủ":
`theory/abi_msvc_theory.py` phát tay LLVM IR theo đúng quy ước MSVC x64, biên dịch nó
cùng một TU C++ thật bằng `clang++ -target x86_64-pc-windows-msvc`, link, rồi chạy.

| Probe | Chứng minh điều gì | Kết quả |
|---|---|---|
| `free_fn` | symbol `?add@@YAHHH@Z` (có `A` sau `Y`) resolve được | ✅ chạy đúng |
| `byval_16` | struct 16 B truyền bằng `ptr`, mangle `U…@@` | ✅ chạy đúng |
| `sret_12` | struct 12 B trả qua `sret`, mã trả `?A…` | ✅ chạy đúng |
| `vtable` | `??_7Shape@@6B@` = `[area, ??_G]`, vptr field 0, C++ gọi ảo vào code của ta | ✅ trả 42 |
| `vyn_symbol_control` | symbol kiểu Vyn 0.6 (`?add@@YHHH@Z`) **phải** fail | ✅ undefined symbol |

Chạy: `python theory/abi_msvc_theory.py` (cần `clang++`; đặt `IRIS_CLANG` nếu không có
trên PATH). Toàn bộ 5/5 đạt trên clang 21.1.6, Windows x64, 2026-12-07.

## Việc tiếp theo

Thứ tự công việc còn lại nằm ở **một chỗ duy nhất**: [docs/NEXT-STEPS.md](docs/NEXT-STEPS.md)
(bốn chuỗi V/A/S/M, cái nào chặn cái nào, cổng của từng chuỗi). Ở đây chỉ giữ những điều
kiện áp dụng cho **mọi** lần merge:

1. **D2 đã chốt lại (Linux song song); D3 chờ dự án chính** — D3 không chặn bước nào đến
   hết A3 **trên Windows**, nhưng trên Linux A7 (vtable) cần một quyết định D3 tối thiểu.
2. **Ba tài liệu ABI vẫn là bản nháp** (`ABI-MAP`, `ABI-SYMBOLS`, `ABI-VTABLE`): đã đo lại
   trên 0.7.0 (`3cb3c78`) — `abi_fixtures.py` vẫn `0/30`, `vyn_lifetime_probe.py` vẫn `5/5 GAP`
   — nên số liệu Win64 không đổi; trên Linux 0.7.0 đã có backend Itanium thật (A5/A7), nhưng
   cổng Iris hiện chỉ đo đường Win64.
3. Trước khi merge bất cứ thay đổi tài liệu nào: `python verify.py` phải xanh **43/45** (2 Linux-only, 4 Windows-only), và
   nếu đổi số trong bảng §2 của HANDOFF, §2.5 của ABI-MAP, §1 của `windows/CLASS-LAYOUT.md` / `linux/CLASS-LAYOUT.md`, hay §2 của `stdlib/FUNCTION-ABI.md`
   thì phải đổi kèm nguồn (nếu không `doc_table` / `linux_doc` / `callable` sẽ đỏ ngay).
4. Fixture chỉ được thêm vào kho vyn **sau** khi tài liệu tương ứng chốt (ABI-MAP §5).
5. **CI đã dựng, chưa bật** (`.github/workflows/verify.yml`, chỉ `workflow_dispatch`). Bật
   sau khi `abi_fixtures.py` đạt 30/30 **trên cả Windows và Linux**, tức A1+A2 **và** A5+A6
   đã đóng. Điều kiện đầy đủ: [docs/VERIFY.md](docs/VERIFY.md) §7.
