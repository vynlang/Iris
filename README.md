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
| Ảnh chụp đo | commit `dec8e07` (`I2: re-measure the audit numbers…`, 2026-12-07), nhánh `i1-review-findings` |
| Phiên bản trong ảnh chụp | `vyn 0.6.0`, dòng 0.7.0 chưa phát hành (`CHANGELOG.md`) |
| Compiler dùng để đo | `selfhost/bootstrap/vyn-stage0.exe` — seed `0.5.0 (1707dd08d832)` |
| Toolchain đối chứng | `clang++ 21.1.6`, target `x86_64-pc-windows-msvc` và `x86_64-unknown-linux-gnu` |

Đường dẫn `selfhost/…`, `spec/…`, `docs/…` trong các tài liệu ở đây trỏ vào **kho
vyn tại ảnh chụp trên**, không phải kho này.

## Tài liệu

| Tệp | Nội dung | Trạng thái |
|---|---|---|
| [docs/ABI-MAP.md](docs/ABI-MAP.md) | Bản đồ ABI: layout, symbol, vtable, calling convention, bảng nợ G1–G10, mức L0–L3, quyết định D1–D4; **§2.5 bảng Linux/Itanium 17 hình dạng, §10 cái gì giống/khác giữa hai ABI** | 🟡 nháp để chốt |
| [docs/ABI-SYMBOLS.md](docs/ABI-SYMBOLS.md) | Thiết kế symbol / name mangling: hợp đồng hiện tại, đối chiếu clang cho cả hai ABI, **§4A bảng mã Itanium đo thật** (25 kiểu + 5 quy tắc + `std::` cái nào ổn định), yêu cầu tối thiểu, fixture | 🟡 nháp để chốt |
| [docs/ABI-VTABLE.md](docs/ABI-VTABLE.md) | Layout vtable, RTTI, thunk; kế hoạch L2 → L3; **§4 Itanium đo thật** — 5 slot, hai slot dtor, `_ZTI` ba hình dạng, bảng phụ `-16` + `_ZThn16_`, và vì sao trên Linux L2 **không thể** không có typeinfo | 🟡 nháp để chốt |
| [docs/ABI-CALL-COST.md](docs/ABI-CALL-COST.md) | Mô hình và giao thức đo chi phí gọi Vyn ↔ C++ so với Rust/Zig↔C/C++; **§9** Linux có đổi kết luận không | 🟡 nháp để chốt |
| [docs/windows/TYPE-MAP.md](docs/windows/TYPE-MAP.md) | Ánh xạ kiểu Vyn ↔ C++ trên Windows, đo bằng **MSVC thật** (`cl.exe` 19.51) + clang: hai họ kiểu (nguyên thuỷ Vyn vs thuần C theo `--target`), mã đúng x86/x64; trạng thái quyết định V1–V5; cổng `#pragma vyn cnumber` + cảnh báo | 🟢 đã chốt · chờ sửa |
| [docs/windows/FINDINGS-v0.6.0.md](docs/windows/FINDINGS-v0.6.0.md) | 12 phát hiện của Iris đối với đội triển khai (F1–F12): sai mangling, sai độ rộng, lỗ hổng biểu đạt, ngữ nghĩa `#pragma vyn cnumber` — mỗi mục kèm mức P0–P3, `file:dòng`, output đo | 🟢 sẵn sàng chuyển |
| [docs/FOR-DEV-TEAM.md](docs/FOR-DEV-TEAM.md) | **Một trang cho đội `ivyc`**: Iris đang đo ra cái gì hỏng trong Vyn — `file:dòng`, hiện tượng, đặc tả bản vá, và lệnh đo lại. Hôm nay `0/30` = A1 (mangle, 15 dòng) + A2 (`byval`/`sret`, 15 dòng) + callconv; chuỗi V crash/rò rỉ. Không giải thích ABI, chỉ việc phải sửa | 🔴 việc đang mở |
| [docs/HANDOFF-DROP-GLUE.md](docs/HANDOFF-DROP-GLUE.md) | **Bàn giao cho đội phát triển Vyn**: hai lỗi vòng đời giá trị — copy ctor khai báo bị bỏ qua (**crash thật**, `0xC0000374`, có đối chứng âm và đối chứng C++ đúng trên cùng nguồn) và field không có drop glue (rò rỉ); `file:dòng` cho cả hai đầu cần sửa, **thứ tự commit bắt buộc** (D1 trước D2), bảy cạm bẫy, bảy fixture nghiệm thu | 🔴 chặn, đã bàn giao |
| [docs/stdlib/NONTRIVIAL-ELEM-ABI.md](docs/stdlib/NONTRIVIAL-ELEM-ABI.md) | **Vòng đời phần tử** — vì sao `vector<T>` với `T` không trivial chưa qua biên được, đo bằng `vyn-stage0` chứ không đọc spec: bốn lỗ hổng (không chaining dtor của field, không gọi được `~T()`, copy ctor parse nhưng **không được gọi** = bit-copy, không có move ctor), **bốn giả định cũ đã bị bác bỏ** kèm §1, chỗ memcpy hỏng (double free) và chỗ **tình cờ đúng** (SSO) | 🔴 chặn tới khi G-a/G-b/G-c xong |
| [docs/stdlib/OWNERSHIP-ABI.md](docs/stdlib/OWNERSHIP-ABI.md) | Đặc tả quyền sở hữu; luật đặt tên: **mượn tên STL chỉ khi bitcast được** (không có `Box`/`Rc`/`Arc` của Rust). `unique_ptr<T>` (1 từ, bit-tương thích `std::unique_ptr`, đo cả hai nền), `unique_ptr<T,D>` (2 từ, **deleter ở word 0**), `rc_ptr<T>` (đếm không nguyên tử, nội bộ, control block một khối; **tên riêng** vì khác bố cục `std::shared_ptr`), `arc_ptr<T>` **chưa chốt** (§3.4 nói vì sao: chưa có thread, và đặc tả không kiểm được thì không viết), `??_G` ở slot 0, cặp `operator new`/`delete`, quá-aligned; bảng 8 kiểu không tương thích | 🟢 đã chốt (O1–O10) |
| [docs/stdlib/STRING-VEC-ABI.md](docs/stdlib/STRING-VEC-ABI.md) | Đặc tả bố cục & ABI của thư viện chuẩn Vyn: `string`, `string_view`, `span<T>`, `vector<T>` (bỏ tiền tố `std::`), trùng bit với STL của target — đo trên MSVC x86+x64 **và trên Linux thật qua WSL**; hợp đồng cấp phát CRT; **một đặc tả, hai thunk** (S11): ba trong bốn kiểu giống hệt nhau ở MSVC lẫn libstdc++, chỉ `string` cần thunk; đối chứng chi phí với Rust | 🟢 đã chốt (S1–S14) |
| [docs/VERIFY.md](docs/VERIFY.md) | **Cách tự kiểm chứng mà không cần tin Iris**: 16 khẳng định, lệnh tái sinh từng cái, giới hạn của phép kiểm, quy trình nghiệm thu khẳng định mới | 🟢 chốt |
| [docs/HANDOFF-G2-G4.md](docs/HANDOFF-G2-G4.md) | Đặc tả chuyển giao để đội triển khai đóng **G2** (mangle struct `U<ten>@@`) và **G4** (`byval`/`sret`/phân loại aggregate): gốc `file:dòng`, bảng vàng 17 hình dạng đo bằng clang **và** `cl.exe` (cross-link hai chiều, hai target), quy tắc x64/x86, cạm bẫy, thứ tự commit, tiêu chí nghiệm thu | 🟢 sẵn sàng chuyển |
| [docs/ERROR-MODEL.md](docs/ERROR-MODEL.md) | **Có nên triển khai `try`/`catch`/`throw`?** So bốn cái giá (chu kỳ, code size, borrow soundness, bề mặt FFI), bốn phương án (full EH / shim+`expected` / `try` lan truyền / dispatch kiểu `switch`), và chốt theo lớp: ABI hôm nay, cú pháp rẻ, full EH chỉ khi đủ ba điều kiện đo được. **Độ ổn định thấp** — quyết định sẽ được làm lại khi ngôn ngữ phát triển (§9) | 🟡 tạm chốt |
| [docs/EXCEPTION-POLICY.md](docs/EXCEPTION-POLICY.md) | **Chính sách exception ở biên**: Vyn không có exception (lý do trong `spec/dropped.md` §2.3), nhưng đo được rằng nó **không** miễn phí — không CFI ⇒ `terminate`, có CFI mà không landing pad ⇒ C++ đi xuyên và **drop glue bị bỏ qua**; Win64 không tắt được `.pdata`; 11/21 bề mặt std là `noexcept`. Chốt: shim `catch(...)` ở biên + CFI luôn phát + không dùng `nounwind` làm hàng rào. **Tạm chốt**, có thể làm lại khi có runtime/borrow check/đo workload thật | 🟡 tạm chốt |
| [docs/SEXP-MODEL.md](docs/SEXP-MODEL.md) | **Trình biên dịch mẫu bằng Python để thử lý thuyết lỗi**: cùng một chương trình 3 tầng hạ xuống 5 mô hình (`direct`, EH ngoài vòng, EH mỗi lời gọi, `expected`, shim `std::expected`→`Sex`), đo ns/lời gọi trên Windows + Linux; kết quả: EH ngoài vòng ≈ miễn phí, `throw` ~2.8–4.0 µs, `expected`/shim +0.9–1.3 ns **mỗi tầng**, hoà vốn ở `p* < 0.07%` lỗi; kèm giới hạn (máy không phải phòng đo, `T=int`, C++ không phải Vyn). Kết luận **tạm chốt**, có thể làm lại | 🟡 đo được, kết luận tạm |
| [docs/EXPECTED-ABI.md](docs/EXPECTED-ABI.md) | **ABI của `optional<T>`/`expected<T,E>` trên MSVC và Itanium** — đặc tả đầy đủ: bố cục (payload @0, tag byte ngay sau payload, công thức `sizeof`), ngữ nghĩa tag, calling convention **cả bốn nền**, mangling hai nền, điều kiện bitcast, đường chuyển khi không bitcast. Phát hiện chính: bố cục **khớp từng byte** giữa MSVC STL và libstdc++, nhưng convention **lệch ở đúng một ô** — kiểu *trivially copyable + có default ctor người dùng* (chính là `std::optional`) trả về trong `RAX` trên Itanium và qua hidden pointer trên MSVC; nên Vyn phải phát kiểu có **hai cờ** `trivially_copyable` + `has_user_ctor`. Itanium **không** mã hoá kiểu trả về trong symbol (`_Z10make_opt_iv` cho cả `optional<int>` và `int`) | 🟡 đo xong, chờ fixture |
| [docs/DESIGN-BACKLOG.md](docs/DESIGN-BACKLOG.md) | **Còn phải thiết kế gì**: bảng tồn đọng quyết định chia ba tầng (bit / ngữ nghĩa / chính sách biên), 11 kiểu còn thiếu đặc tả, 11 cơ chế ở biên chưa chốt (exception, RTTI, con trỏ hàm, template, pack, kế thừa ảo, new/delete, TLS…), thứ tự đề nghị — mỗi dòng ghi rõ đo được ngay hay bị chặn, và "không thiết kế bây giờ" |
| [docs/NEXT-STEPS.md](docs/NEXT-STEPS.md) | **Một trang duy nhất trả lời "làm gì tiếp"**: bốn chuỗi độc lập (V vòng đời giá trị, A ABI, S thư viện chuẩn, M đo chi phí) với thứ tự bắt buộc bên trong từng chuỗi, cái nào chặn cái nào, cổng tự kiểm của từng chuỗi, điều kiện bật CI, và ba việc bắt đầu được **hôm nay** không chờ gì | 🟢 tra cứu, điều phối |
| [verify.py](verify.py) | Chạy lại **toàn bộ** khẳng định trong `docs/` bằng toolchain của chính máy đang chạy: bảng vàng, đối chiếu bảng tài liệu với số đo mới, cross-link clang↔`cl` hai chiều hai target, probe 5/5, parity STL 54/54, hợp đồng sở hữu 47/47, họ `basic_string<C>` 92/92, vòng đời phần tử 50/50, **và bốn khẳng định Linux** (libstdc++ thật, bảng vàng Itanium, g++↔clang++ mangling, bảng ABI-MAP §2.5), cộng **exception**, **sexp** và **expected**; ghi `verify.json` kèm phiên bản toolchain | ✅ 16/16 hôm nay |
| [theory/abi_crosslink.py](theory/abi_crosslink.py) | Kiểm chứng chéo: cùng một TU C++, callee/caller tráo `clang++` ↔ `cl.exe`, so hash struct nhận được — chứng minh bảng vàng là ABI MSVC thật, không phải "clang tự nghĩ ra" | ✅ x64+x86, 16 hình dạng, 2 chiều |
| [theory/abi_msvc_theory.py](theory/abi_msvc_theory.py) | Kiểm chứng lý thuyết: phát LLVM IR đúng hình dạng MSVC x64 rồi cho clang++ link với C++ thật | ✅ 5/5 probe đạt |
| [theory/abi_sweep.py](theory/abi_sweep.py) | In **bảng vàng MSVC** cho G2/G4: sinh 17 hình dạng struct, hỏi `clang++` cho cả x64 và x86, in ra symbol + chữ ký IR mà Vyn phải sinh (đầu vào của HANDOFF §2) | ✅ 17/17 hình dạng |
| [theory/abi_fixtures.py](theory/abi_fixtures.py) | **Cổng nghiệm thu G2/G4**: sinh fixture Vyn, chạy `vyn --llvm`, so symbol + chữ ký IR với bảng vàng clang; thoát mã 1 khi còn dòng đỏ | 🔴 0/30 hôm nay (G1+G2+G4 chưa đóng) |
| [theory/call_cost.py](theory/call_cost.py) | Protocol v0 đo chi phí gọi: T0/T1 (C++), T5/T6 (Rust/Zig qua shim `extern "C"`), T7/T8 (gọi C trực tiếp) — `rdtsc`+`lfence`, tiến trình riêng, xen kẽ A/B/B/A, trừ vòng rỗng | ✅ bảng nền ở [ABI-CALL-COST.md](docs/ABI-CALL-COST.md) §6 |
| [theory/stl_parity.py](theory/stl_parity.py) | Kiểm chứng parity bố cục STL: sinh probe C++, biên dịch `cl` cho **cả x86 và x64**, đối chiếu 54 con số (size, offset, ngưỡng SSO, 0 cấp phát khi adopt, **thunk S11** khứ hồi byte-exact sang bố cục libstdc++/libc++ dựng mô phỏng) | ✅ 54/54 đạt |
| [theory/ownership_parity.py](theory/ownership_parity.py) | Kiểm chứng hợp đồng sở hữu: `sizeof`/offset của `unique_ptr`/`shared_ptr` trên x86+x64, recipe chuyển nhượng bằng bitcast, deleter ở word 0, `delete` qua base ảo (`??_G` slot 0, COL ở `-1`), 1 vs 2 khối của `shared_ptr`, aligned new cho `alignas(32)` | ✅ 47/47 đạt |
| [theory/string_family.py](theory/string_family.py) | Đo họ `basic_string<C>` (C = 1/2/4 byte) trên x86+x64: `sizeof`/align, ngưỡng SSO 15/7/3, khối SSO do Vyn dựng cho C++ đọc và `push_back`, khối heap do Vyn cấp cho C++ nhận và tự giải phóng đúng một lần, `sizeof(wchar_t) == 2` | ✅ 92/92 đạt |
| [theory/vector_nontrivial.py](theory/vector_nontrivial.py) | Đo phía C++ cho `vector<T>` không trivial, x86+x64: huỷ gọi `~T()` đúng `n` lần; grow **move-construct** từng phần tử (`3 move / 0 copy / 3 dtor`); `T` trivial thì realloc bằng memcpy; **memcpy làm gì** — chuỗi SSO thì đúng (dữ liệu trong object), chuỗi dài thì hai chủ → **double free**, kiểu tự trỏ thì con trỏ nội bộ vẫn trỏ chỗ cũ | ✅ 50/50 đạt |
| [theory/vyn_lifetime_probe.py](theory/vyn_lifetime_probe.py) | Bảng trạng thái **của Vyn** (không phải của C++): chạy `vyn-stage0` trên 5 fixture (lỗ hổng field glue có hai fixture — có `~H` và **không** có `~H`, để bản vá nửa vời không lọt) và in `GAP`/`OK`/`CHG` cho từng lỗ hổng vòng đời; in `CAN SUA TAI LIEU` khi một lỗ hổng được vá — để tài liệu không bị lạc hậu âm thầm | ⚪ 5/5 lỗ hổng còn (khớp tài liệu) |
| [theory/abi_linux.py](theory/abi_linux.py) | **Bảng vàng Itanium** (Linux) + ba phép đo thật: 17 hình dạng trên `x86_64`/`i686-unknown-linux-gnu`; `g++` ↔ `clang++` có đọc cùng một Itanium không (G-L1 — thay cho cross-link `cl.exe` của Windows); mangling `std::` ổn định đến đâu (G-L2); `_ZTV`/`_ZTI`/thunk đọc từ IR (G-L3) | ✅ 17/17 · G-L1 khớp · G-L3 đạt |
| [theory/linux_std.py](theory/linux_std.py) | Đo **libstdc++ thật**, không mô phỏng: chạy C++ trong WSL `Debian` (`g++ 12.2`) đọc từng word của `std::string`, in layout/SSO/tăng trưởng/mangled name; **bác bỏ** câu cũ "0 copy trên Linux" — `cap`@16 thay vì @24, tức `string` phải qua thunk, còn `vector<T>` bitcast được | ✅ 11/11 khẳng định |
| [docs/linux/TYPE-MAP.md](docs/linux/TYPE-MAP.md) | **Bản đối xứng cho Linux (LP64)**: `long` 8 B (`l`) vs `long long` 8 B (`x`), `wchar_t` 4 B, `long double` 16 B; bảng mã Itanium đo bằng `g++` + `clang++`; phải chốt `int64` là `l` hay `x`; bố cục LP64 so với Windows; chỗ Linux **an toàn hơn** (linker bắt được `l` ≠ `x`) và chỗ vẫn im lặng | 🟢 mới, đo thật |
| [theory/std_survey.py](theory/std_survey.py) | Khảo sát các kiểu std **còn lại** (`unique_ptr`, `shared_ptr`, `function`, `optional`, `variant`, `map`, `unordered_map`, `deque`, `list`, `array`, `wstring`, `u16string`, `pair`, `tuple`): `sizeof`/`alignof` trên x86+x64 kèm `is_trivially_copyable`/`is_trivially_destructible` — đầu vào để quyết định kiểu nào bitcast được | ✅ 15 kiểu, 2 target |

## Tự kiểm chứng trong một lệnh

```
python verify.py        # 16 khẳng định: 10 MSVC + 4 Linux + exception + sexp + expected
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
2. **Ba tài liệu ABI vẫn là bản nháp** (`ABI-MAP`, `ABI-SYMBOLS`, `ABI-VTABLE`): rà lại trên
   một cây mới hơn (seed 0.6.0 thay vì 0.5.0) trước khi tuyên bố chúng chốt — mọi số liệu
   hiện lấy từ ảnh chụp `dec8e07`.
3. Trước khi merge bất cứ thay đổi tài liệu nào: `python verify.py` phải xanh **16/16**, và
   nếu đổi số trong bảng §2 của HANDOFF hoặc §2.5 của ABI-MAP thì phải đổi kèm nguồn (nếu
   không `doc_table` / `linux_doc` sẽ đỏ ngay).
4. Fixture chỉ được thêm vào kho vyn **sau** khi tài liệu tương ứng chốt (ABI-MAP §5).
5. **CI đã dựng, chưa bật** (`.github/workflows/verify.yml`, chỉ `workflow_dispatch`). Bật
   sau khi `abi_fixtures.py` đạt 30/30 **trên cả Windows và Linux**, tức A1+A2 **và** A5+A6
   đã đóng. Điều kiện đầy đủ: [docs/VERIFY.md](docs/VERIFY.md) §7.
