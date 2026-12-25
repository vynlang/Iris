# Tự kiểm chứng — không cần tin Iris

Tài liệu trong kho này chỉ có giá trị nếu người nhận **tự dựng lại được kết luận trên máy của
mình**. Trang này là quy trình đó: một lệnh, **mười ba** khẳng định, kết quả ghi kèm dấu
vân tay toolchain.

```
python verify.py            # đầy đủ, ~1 phút
python verify.py --fast     # bỏ stl_parity
```

## 1. Vì sao phải kiểm chứng lại

| Rủi ro | Nếu không kiểm | Kiểm bằng gì |
|---|---|---|
| Số liệu sinh từ máy Iris | Tin một bảng không biết nguồn | `golden` + `doc_table` đo lại bằng clang trên máy bạn |
| Toolchain trôi (clang/cl cập nhật) | Quy tắc trong tài liệu âm thầm sai | `doc_table` so bảng tài liệu với số đo mới; lệch là FAIL |
| Chỉ có suy luận, không có mã | Không biết bảng đúng với MSVC thật hay chỉ đúng với clang | `crosslink`: link clang ↔ `cl.exe` **hai chiều**, **hai target** |

## 2. Bốn mươi lăm khẳng định và cách chúng bị phá

| ID | Khẳng định | Cách kiểm | FAIL nghĩa là |
|---|---|---|---|
| `toolchain` | Có `clang++` và `cl.exe` dùng được | in phiên bản | thiếu toolchain, không kiểm được gì |
| `golden` | Bảng vàng 17 hình dạng dựng lại được | gọi `theory/abi_sweep.py` | clang không chạy hoặc script hỏng |
| `doc_table` | **Bảng trong `HANDOFF-G2-G4.md` §2 khớp số đo lại** | parse bảng tài liệu, so từng ô | tài liệu lạc hậu **hoặc** toolchain đổi hành vi — cả hai đều phải xem lại trước khi triển khai |
| `crosslink` | Chữ ký IR của clang = ABI MSVC thật | cùng một TU, callee/caller tráo clang↔`cl`, so hash struct | clang và MSVC bất đồng ⇒ không được dùng bảng vàng |
| `probes` | IR tự phát (mangle + `sret` + vtable) link được với C++ thật | `theory/abi_msvc_theory.py` | mô hình trong tài liệu sai ở mức cơ bản |
| `stl_parity` | Bố cục `string`/`vector` trùng bit với MSVC | `theory/stl_parity.py`, 54 con số | đặc tả `STRING-VEC-ABI.md` sai trên máy bạn |
| `ownership` | `unique_ptr<T>`/`unique_ptr<T,D>` khớp ABI MSVC (phần **bitcast được**); `rc_ptr` là tên riêng nên **không** hứa bitcast, `arc_ptr` chưa chốt nên **không** kiểm — đúng như đặc tả | `theory/ownership_parity.py`, 47 kiểm tra | đặc tả `stdlib/OWNERSHIP-ABI.md` sai trên máy bạn |
| `string_family` | `basic_string<C>` với `C` = 1/2/4 byte: `sizeof`, ngưỡng SSO, chuyển nhượng khối SSO và khối heap | `theory/string_family.py`, 92 kiểm tra | bảng §2.8 của `stdlib/STRING-VEC-ABI.md` sai trên máy bạn |
| `elem_life` | Vòng đời phần tử của `vector<T>` không trivial: huỷ gọi `~T()` đúng n lần, grow move-construct từng phần tử (không copy), memcpy hỏng chỗ nào (chuỗi dài → double free) và tình cờ đúng chỗ nào (SSO) | `theory/vector_nontrivial.py`, 50 kiểm tra | các số ở §4–§5 của `stdlib/NONTRIVIAL-ELEM-ABI.md` sai trên máy bạn |
| `linux_std` | Bố cục **libstdc++ thật** (không mô phỏng): `sizeof(string)=32`, `ptr`@0, `len`@8, `cap`@**16**, SSO 15 ký tự ở offset 16 và **không** tự trỏ, tăng trưởng `string` 2×, `vector` ba con trỏ bitcast được | `theory/linux_std.py`, chạy C++ **trong WSL** (`g++`), 11 khẳng định | bảng §2.5/§2.9 của `stdlib/STRING-VEC-ABI.md` sai, tức lập luận "một bố cục + thunk" sai |
| `linux_golden` | Bảng vàng **Itanium** cho 17 hình dạng, cả `x86_64` **và** `i686-unknown-linux-gnu`; `U3`→`i24`, x86 **luôn** `sret` | `theory/abi_linux.py`, thoát khác 0 khi bảng sai | luật trong `ABI-MAP.md` §2.5 / `HANDOFF-G2-G4.md` §5.7 sai, hoặc clang mất target Linux |
| `linux_mangle` | `g++` và `clang++` **thật** đọc cùng một Itanium (G-L1), và `std::vector<int>` giữ đúng tên đã ghi (G-L2) | `theory/abi_linux.py` qua `cross_check_compilers()` + `std_names()` | hai hiện thực Itanium bất đồng ⇒ bảng `ABI-SYMBOLS.md` §4A không dùng được |
| `linux_doc` | **Bảng trong `ABI-MAP.md` §2.5 khớp số đo lại** (17 dòng, 4 cột) | parse bảng tài liệu, so từng ô với `abi_linux.golden()` | tài liệu Linux lạc hậu **hoặc** toolchain đổi hành vi |
| `exception` | **Chính sách exception ở biên** đo được: không CFI ⇒ `terminate` (Linux); có CFI, không landing pad ⇒ C++ bắt được nhưng **drop glue bị bỏ qua**; có EH ⇒ dtor chạy; **Win64 không tắt được `.pdata`** | `theory/exception_boundary.py`, 6 kiểm tra, cả hai nền | kết luận trong `EXCEPTION-POLICY.md` sai, hoặc nền đổi hành vi unwind |
| `expected` | **ABI `optional`/`expected` trên MSVC và Itanium**: bố cục khớp từng byte (payload @0, tag ngay sau payload, 1 = value, 0 = error) **nhưng calling convention lệch ở đúng một ô** — kiểu *trivially copyable + có default ctor người dùng* (chính là `std::optional`) trả về bằng `RAX` trên Itanium và bằng hidden pointer trên MSVC; mangling khác nhau, và Itanium **không** mã hoá kiểu trả về | `theory/expected_layout.py`, 15 kiểm tra, Windows + Linux | `EXPECTED-ABI.md` §2/§4/§5/§6 sai, hoặc STL đổi bố cục |
| `sexp` | **Mô hình `try` vs `expected`** đo được: lỗi trả bằng hộp tốn ngang thành công; `throw` đắt hơn **≥20×** (thực tế ~200–1000×, 2.8–4.0 µs); EH ngoài vòng ≤2× gọi thẳng; hoà vốn ở `p* < 0.5%` lỗi. Sáu khẳng định đều có biên ≥20× vì máy đo đổi xung nhịp ~4× — các so sánh 5% (`shim` vs `direct`) **in ra nhưng không chấm** | `theory/sexp_compiler.py`, 6 kiểm tra, Windows + Linux | `SEXP-MODEL.md` §4 sai, hoặc compiler tối ưu mất phép đo |
| `callable` | **Con trỏ hàm / con trỏ thành viên — TÍNH NĂNG NGÔN NGỮ, không phải STL**, đo **5 hình dạng PMF × 4 nền**: thường / `virtual` / đa kế thừa / đa kế thừa + `virtual` / kế thừa ảo. Con trỏ hàm = 1 word; PMF **không phải một con trỏ**, rộng theo *lớp* (MSVC x64 8 → 16 B, **x86 4 → 8 → 12 B** ở kế thừa ảo; Itanium luôn 16/8 B); cùng 8 B nhưng khác số phân loại (PMF đi `ptr`, `struct` 8 B đi `i64`; PMF trả `RAX` **không** `sret`); con trỏ **dữ liệu** thành viên chỉ là offset; cross-link hai chiều `clang`↔`cl` **và** `g++`↔`clang++` | `theory/callable_layout.py`, 13 kiểm tra (Windows) / 8 (Linux); **có** đối chiếu bảng §1 của **cả hai** tài liệu nền tảng với số đo lại | `windows/CLASS-LAYOUT.md` §1/§2/§3 hoặc `linux/CLASS-LAYOUT.md` §1/§2/§3 sai, hoặc clang bất đồng với ABI thật về member pointer |
| `pmf_cost` | **Chi phí gọi qua biên, đo chứ không ước lượng**: 5 đường gọi cùng một method (trực tiếp / wrapper nhận PMF / PMF trần / PMF đa kế thừa / thunk `extern "C"` riêng). Kết quả quyết định: thunk `extern "C"` **rẻ hơn** PMF trực tiếp **1.1–2.1 chu kỳ**, nên lý do giữ PMF là *thunk không mang được dữ liệu* (không dispatch lúc chạy), không phải chu kỳ của thunk; bỏ PMF rồi buộc người dùng tự viết wrapper sẽ đắt hơn **0.7–1.1 chu kỳ** | `theory/pmf_cost.py`, 5 kiểm tra, Windows + Linux; kiểm `K5` chứng minh **không tail call** và **không inline xuyên TU** — hai lỗi đã thật sự làm sai phép đo lần đầu; kiểm `K4` chấm theo **cấu trúc** (đếm lệnh `call` của hai tầng), **không** theo chu kỳ, vì hiệu số A1−A2 (~1 chu kỳ) nhỏ hơn nhiễu của máy đo (2–6 chu kỳ) — bản đầu chấm bằng chu kỳ đỏ ~1/4 số lần chạy | Một trong 5 đường bị compiler tối ưu mất, hoặc `windows/CLASS-LAYOUT.md` §4 / `linux/CLASS-LAYOUT.md` §4 ghi số khác |
| `std_function` | **`std::function<Sig>` — KIỂU STL**, tách riêng vì nó trả lời câu khác: *bitcast được không*. Ba bố cục (**64 / 40 / 32 B**, không có con số chung); `cl` và `clang` phải đồng ý về nó; `Sig` không đổi `sizeof`; ngân sách SBO **đếm bằng `operator new`** = **48 / 32 / 16 B** — nên "SBO 64 B" sai và **một ngưỡng SBO duy nhất cho mọi nền không tồn tại** | `theory/std_function_layout.py` (Windows + Linux); kiểm `F-*` **HỎNG khi đọc được 0 số từ IR** thay vì tính là "đồng ý" | `stdlib/FUNCTION-ABI.md` §1/§2 sai, `cl` và `clang` dùng hai header STL khác nhau, hoặc STL MSVC đổi ngưỡng SBO |
| `stdfn_usage` | **Đo THẬT trên mã nguồn, không suy đoán**: clone **15 dự án C++ lớn** (godot, protobuf, opencv, tensorflow, llvm, fmt, spdlog, nlohmann, boost-signals2, imgui, abseil, grpc, redis-plus-plus, yaml-cpp, drogon), bỏ comment và chuỗi rồi phân loại từng `std::function` thành *qua biên* (tham số hàm / kiểu trả về / field trong header) hay *nội bộ*. Kết quả: **384 qua biên / 2396 lần xuất hiện**, **12/15 dự án** có nó trong chữ ký API | `theory/std_function_usage.py` | dự án không clone được bị tính là 0, hoặc bộ phân loại đếm cả comment/chỗi |

| `stdfn_public` | Cùng dữ liệu, xếp theo **API công khai** (macro `dllexport`/`XXX_API`, `include/`) vs **nội bộ** (`detail/internal/impl/test`) vs **không rõ**. Kết quả: **328 công khai / 56 nội bộ / 0 không rõ**, **9/15 dự án** có ở API công khai | `theory/std_function_public.py` | còn dòng "không rõ" (bản đầu có **191/385** — đã soi tay 60 tệp và sửa; "không rõ" là chỗ giấu sai số) |

| `stdfn_boundary` | **Câu quyết định**: `std::function` có nằm trên **ranh giới DLL/plugin/shared library** không (macro export/`visibility`, thư mục `plugin/extension/api`, `add_library(... SHARED ...)`). Kết quả: **23/1080 = 2.1%** nằm trong phạm vi đó, tập trung ở **3/15** dự án (godot, opencv, drogon) | `theory/std_function_boundary.py` | quét nhị phân thật; nếu `std::function` phổ biến qua DLL thì kết luận đổi tên `func<>` phải soát lại |
| `stdfn_defer` | Khẳng định cho **quyết định tạm hoãn** kiểu `func<>` ([stdlib/FUNCTION-ABI.md](stdlib/FUNCTION-ABI.md) §4A): (H1) cú pháp `import cpp` có thật trong `../vyn/spec/*.md` — khớp `types.md`, `vyn05.md`; (H2) `std::function` ở API công khai 9/15 dự án, đọc từ kết quả đo thật; (H3) mục §4A tồn tại và điều kiện mở lại #1 chưa có bằng chứng; (H4) ba bố cục 64/40/32 B ⇒ một kiểu duy nhất không thể bitcast cả ba | `theory/std_function_defer.py` | H1 quét nhầm tài liệu Iris (tự chứng minh điều mình trích dẫn) — bản đầu đã mắc đúng lỗi này, nay chỉ quét `../vyn/spec` |
| `type_class` | Phân loại kiểu "lạ" trên **4 nền**: `long double` = `double` trên MSVC nhưng `x86_fp80` trên Itanium; `__int128`/`_Float16` = **lỗi biên dịch** trên 32-bit; `double`/`float` đối chứng để phép đo không trống | `theory/type_class.py` | tìm `i128` trong IR (không bao giờ có) — đọc sai ra `i64`/`void`; hardcode đường dẫn Clang của Windows ⇒ đỏ trên WSL |
| `g9_mangling` | **G9**: symbol thật của template trên 4 nền (`I..E` / `??$…@`), mã kiểu `i`/`l` và `H`/`J`, hai specialization **không trùng**, không có chữ thô. Bảng vàng cho bản sửa `mangle_args` | `theory/g9_mangling.py` | dò `int` bằng `IbE|IjE` (mã thật là `IiE`) ⇒ khẳng định đỏ dù dữ liệu đúng |
| `odr_msvc` | **G9/ODR phía MSVC** bằng `cl.exe` 19.51 + `link.exe` thật: `tmax<long>` nằm ở section `selection 2 (pick any)` (COMDAT), `plainf` ở `selection 1` (đối chứng); link hai TU cùng instantiate không `LNK2005`; exe chạy in `7` | `theory/odr_msvc.py` | regex `\?` khớp mọi symbol ⇒ `weak=True` vô nghĩa; đọc `dumpbin` sai thứ tự ⇒ tưởng template là "thường" |
| `mangle_clang_vs_cl` | **`clang -triple msvc` thay được `cl.exe`**: 12 kiểu (kể cả `unsigned long long` → `_K`), **12/12 khớp chính xác** ⇒ bảng vàng `g9_mangling` tái lập được không cần MSVC | `theory/mangle_clang_vs_cl.py` | regex `@Y[A-Z@\d]*` cắt cụt tên chứa `_` ⇒ 2/12 "khác" giả tạo |
| `g9_type_codes` | **Bảng vàng mã kiểu** cho 12 kiểu builtin của Vyn, cả hai ABI: Itanium `a c d f h i j s t x y b`, MSVC `C D E F G H I _J _K M N _N` — **không theo thứ tự nào đoán được**; MSVC bỏ `unsigned`; 64 bit có tiền tố `_` ở MSVC | `theory/g9_type_codes.py` | gộp 12 kiểu một file ⇒ `define` xen kẽ ⇒ ghép lệch một bậc ở cả 10 dòng (nay đo từng kiểu một mình) |
| `doc_for_dev` | `docs/FOR-DEV-TEAM.md` **không lạc hậu**: số khẳng định khớp `verify.py`, có đủ mục mangling, có G9 | `theory/doc_for_dev.py` | trang đó đã lạc hậu **hai lần** (13 khẳng định → 28; thiếu hẳn G9) và không phép đo nào bắt — đây là lý do script tồn tại |
| `stdcall_x86` | **H1**: ba callconv × ba arity bằng `cl.exe` x86 — mangling `A`/`G`/`I` sau `Y`, `ret N` đọc từ **asm thật** (`/FAs`): `__cdecl` 0, `__stdcall` 24, `__fastcall` 16, `__fastcall(2 int)` = **0** vì tham số ở `ecx`/`edx` | `theory/h1_stdcall_x86.py` | bốn lỗi bộ đọc: chờ `@N` (chỉ có ở mangling C); `PROC..ENDP` bắt chéo block; `(\w+?)` dừng trước `@@` |
| `stdcall_itanium` | **H1 phía Itanium**: mangled name luôn `_Z<len><name><types>`, không có chỗ cho callconv; `__attribute__((stdcall))` bị **bỏ qua** trên x86_64 | `theory/h1_stdcall_itanium.py` | tiêu chí sai: so số symbol trong khi ba hàm có ba tên |
| `pmf_passing` | **H2**: PMF trên Itanium — x86 vào `byval` ra `sret`; x64 vào 2×`i64` ra `{i64,i64}`; đối chứng `void*`(ptr) và `long long`(i64) **cùng 8 B** ⇒ quy ước phụ thuộc **kiểu**, không **kích thước** | `theory/h2_pmf_passing.py` | tìm theo tên nguồn trong khi IR dùng tên mangled ⇒ **bảng trống mà exit 0**; tiêu chí H2-E đòi `ptr` (chỉ có ở x86) |
| `libcxx_layout` | **H3**: 9 kiểu chạy thật dưới `-stdlib=libc++` và `libstdc++` — chỉ `string` khác (24 vs 32 B); `vector`/`optional`/`variant`/`unique_ptr`/`string_view` khớp byte | `theory/h3_libcxx.py` (**Linux-only**) | ba lần sửa bộ parse `-fdump-record-layouts` trước khi chuyển sang chạy chương trình in `sizeof` |
| `stdfn_sbo` | **H4**: SBO thật của `std::function` bằng **đếm cấp phát** — libstdc++ **16 B**, libc++ **24 B**; `sizeof` không đổi theo 6 chữ ký | `theory/h4_stdfn_sbo.py` (**Linux-only**) | suy SBO = `sizeof − 8` ⇒ sai ở cả hai thư viện (16/24, không phải 24/40) |
| `stdfn_sbo_msvc` | **H4/MSVC**: SBO thật bằng thay `operator new` — x64 `sizeof=64/SBO=48`, x86 `sizeof=40/SBO=32`, ngưỡng đo từng byte, **đơn điệu** | `theory/h4a_stdfn_sbo_msvc.py` | tiêu chí `sbo == sizeof − 16` đúng ở x64 nhưng **sai ở x86** (32 ≠ 24) — overhead là **con trỏ**, không phải 16 byte |
| `float_aggregate` | **P4**: 9 hình dạng chứa `float`/`double` × 4 nền — MSVC x64 nén vào `i32`/`i64` hoặc `sret`, **không `xmm`**; Itanium x64 tách `coerce`; Itanium x86 luôn `sret` | `theory/p4_float_aggregate.py` | bốn lần sửa regex tên mangled trước khi đổi sang **1 hình dạng / 1 file** |
| `pmf_code` | **G3-d**: mã kiểu PMF = `<callconv><cv><ref>A`; bảng bit thuộc tính `A/B/C/D` = không/const/volatile/const-volatile, `G/H` = `&/&&`; x64 **bỏ qua** callconv; **`noexcept` không mã hoá** | `theory/g3d_pmf_code.py` | tiền đề "noexcept đổi mã" của tôi **sai** — đó chính là kết quả đo |
| `pmf_code_xcheck` | **G3-d**: `__stdcall` = `G` ở **cả** mã hàm (`?fs@@YGXH@Z`) và PMF; `const noexcept` == `const` ⇒ noexcept không vào mã | `theory/g3d_pmf_xcheck.py` | khai báo hàm **không có `define`** ⇒ 0 symbol; tiêu chí `CV-PHA-CONST` viết **ngược** |
| `vbase_struct` | **P1**: struct by-value của lớp **kế thừa ảo** — luôn `sret`, riêng MSVC x86 dùng **`inalloca`**; `sizeof` **×8** (32 B x64 / 16 B x86 cho `{int}` + 1 base ảo); Itanium x86 **mù phân loại** | `theory/p1_vbase_struct.py` | **bốn** lần đỏ vì tiền đề (một luật cho bốn nền); `sizes()` dùng **cùng thư mục** ⇒ mất 3/4 nền mà vẫn in `DAT` |
| `pmf_msvc` | **P2**: PMF phía **MSVC** — x86 có **ba** kích thước (4/8/**12 B**) và **ba** quy ước: vào `byval` cả ba, ra `i32`/`i64`/**`sret`**; x64 vào `ptr`, ra `ptr` (8 B) hoặc **`sret`** (16 B) | `theory/p2_pmf_msvc.py` | **năm** lỗi (lặp lỗi `typedef`; `sizes()` sai đối số ⇒ `{}` không lỗi; cắt chu kỳ sai; **tiền đề** đòi 16 B `sret`) |
| `zti_deep` | **P3**: typeinfo cho **cây kế thừa sâu** — `sizeof(_ZTI)` = 16 B (không base) / **24 B ở 1, 3 và 5 tầng** / 56 B (đa kế thừa) / 40 B (base ảo); `dynamic_cast` đúng 2 chiều và trả **null** khi sai | `theory/p3_zti_deep.py` | **bốn** lỗi: hàm ảo thiếu thân; `all()` trên **danh sách rỗng** ⇒ 3 khẳng định ĐẠT với **0/0**; `static_cast` sai; patch script lỗi cú pháp |
| `wide_types` | **§5**: `unique_ptr<T[]>` **không** thêm byte (4/4 môi trường); `wchar_t` **2 B MSVC** / **4 B Itanium** ở cả x86 và x64; mã mangling thật `w`/`Ds`/`Di`/`Du`, `char8_t` (`Du`) **khác** `unsigned char` (`h`) | `theory/s5_wide_types.py` | **bốn** lỗi ghép khóa (dict lồng vs phẳng ⇒ 4 HỎNG oan); và một **khẳng định sai của tôi** in đậm **trước khi đo** (`char8_t` "trùng mã") |

Ngoài bốn mươi lăm khẳng định, `verify.py` in thêm **năm** dòng **INFO** cho tiến độ Vyn
(`abi_fixtures.py`, `vyn_lifetime_probe.py`, và ba cổng Linux `abi_fixtures_linux.py`,
`abi_crosslink_linux.py`, `abi_l2_linux.py`). Năm dòng này *không* chặn: chúng đo Vyn hôm nay,
không phải tuyên bố của tài liệu. Hôm nay dòng `vyn` ghi `0/30` vì G1/G2/G4 chưa đóng, dòng
`life` ghi `5/5 lỗ hổng còn` (khớp `stdlib/NONTRIVIAL-ELEM-ABI.md` §2.2), dòng `linux_vyn` ghi
`0/30` (symbol Itanium 30/30, IR 0/30 — A6 chưa), dòng `linux_xlink` ghi `28/30` (chỉ `U24`
hỏng) và dòng `linux_l2` ghi `20/21` (fixture L2 thật — SAI `dtor_base`, L-F4). Thiếu Vyn hoặc
WSL thì ba dòng Linux ghi `bo qua` và vẫn tính là đạt, không phải khẳng định sai.

## 3. Điều `verify.py` **không** chứng minh

Ghi rõ để không ai trích dẫn quá mức:

1. **Không** chứng minh Vyn tuân theo bảng. Bảng là *yêu cầu*; Vyn có đạt hay không do
   `theory/abi_fixtures.py` trả lời, và hôm nay là 0/30.
2. **Không** chứng minh chi phí gọi Vyn ↔ C++ thấp hơn Rust/Zig. Phát biểu đó chỉ đo được
   sau khi L1 chạy (G1+G2+G4 xong). Protocol v0 hiện chỉ có nhánh C++/Rust/Zig.
3. **Không** chứng minh Vyn link được với C++ **trên Linux**. Bốn khẳng định Linux
   (`linux_std`, `linux_golden`, `linux_mangle`, `linux_doc`) đo **phía C++/Itanium và bảng
   tài liệu**; không cái nào link một module Vyn với C++. Ba dòng INFO `linux_vyn`,
   `linux_xlink` và `linux_l2` đo phía Vyn trên Linux (lần lượt `0/30`, `28/30`, `20/21` hôm nay)
   nhưng **không chặn**: "Linux xanh" nghĩa là *luật đã đo đúng*, **không** phải *Vyn đã đúng*.
   `linux_std` cũng chỉ đo **bố cục**, không chứng minh thunk S11 chạy được.
   **libc++: NAY ĐÃ ĐO** ([LIBCXX-LAYOUT.md](LIBCXX-LAYOUT.md), `libcxx_layout`) — `libc++-dev` có trong apt Debian; chỉ **macOS** vẫn ngoài phạm vi. Máy không có WSL/Linux thì `linux_*` in `bo qua` và vẫn
   tính là đạt (như `toolchain`), vì thiếu Linux không phải lỗi tài liệu.
4. **Không** chứng minh layout bitfield, `#pragma pack`, `alignas` (nợ G10) — bảng chỉ đúng
   khi Vyn tính `sizeof`/`alignof` khớp MSVC.
5. **Không** chứng minh tính ổn định lâu dài: `verify.json` ghi phiên bản toolchain, nên khi
   nó đổi, chạy lại là biết ngay tài liệu còn đúng hay không.

## 4. Nghiệm thu một tuyên bố mới (dành cho đội sau)

Quy tắc của kho: **không có số nào trong `docs/` mà không tái sinh được bằng một lệnh.**
Khi thêm một khẳng định:

1. Viết khẳng định dưới dạng kiểm được (số cụ thể, hành vi cụ thể) — không viết "nhanh hơn", 
   viết "T2 ≤ 8 cyc/call trên chuỗi 64 lời gọi".
2. Thêm script vào `theory/` sinh ra đúng con số/hành vi đó từ toolchain, in kết luận
   `N/M đạt` và trả mã thoát khác 0 khi sai.
3. Thêm một dòng vào `CLAIMS` trong `verify.py` và một dòng vào bảng §2 của trang này.
4. Chỉ merge khi `python verify.py` xanh; `verify.json` là biên bản.

## 5. Chạy trên máy khác

| Biến | Ý nghĩa |
|---|---|
| `IRIS_CLANG` | đường dẫn `clang++` (mặc định `D:\Cpp\Clang\bin\clang++.exe`) |
| `IRIS_VYN` | đường dẫn compiler Vyn cho `abi_fixtures.py`; không có thì check đó bỏ qua |
| `IRIS_VCVARS_X64` / `IRIS_VCVARS_X86` | ép đường dẫn `vcvars64.bat`/`vcvars32.bat` nếu máy có nhiều bản VS |
| `IRIS_WSL_DISTRO` | tên distro WSL cho `linux_std`/`abi_linux` (mặc định `Debian`); bỏ qua nếu đang chạy trên Linux |

`theory/abi_crosslink.py` tự dò `vcvars*.bat` trong `C:\Program Files[ (x86)]` và
`D:\Program Files[ (x86)]`; nếu `cl` đã sẵn trên PATH (ví dụ runner CI) thì dùng luôn.

Nếu `cl.exe` không có: `crosslink` và `stl_parity` ghi `n/a (không kiểm được ở đây)` trên nền
không có MSVC (vd runner Linux), còn trên Windows mà thiếu MSVC thì là FAIL thật — thiếu MSVC
thì không kết luận được gì về ABI MSVC.

## 6. Điều kiện để coi một kết luận là "đã chứng minh"

1. Có script tái sinh, chạy bằng toolchain của người kiểm.
2. Có trường hợp âm (một biến thể *phải* fail) để chứng minh phép đo không "luôn xanh":
   `probes` có `vyn_symbol_control` (symbol kiểu Vyn 0.6 phải undefined); `doc_table` fail
   khi sửa một ô trong bảng.
3. Có dấu vân tay toolchain trong biên bản (`verify.json`).

Thiếu một trong ba, kết luận đó chỉ là ghi chú, không phải bằng chứng.

## 7. CI: đã chạy thật trên hai nền, **chưa bật trigger**

`.github/workflows/verify.yml` có **hai** job: `windows` (MSVC + clang) và `linux`
(`g++ 13`/`clang 21` của `ubuntu-latest`). Hiện chỉ có `workflow_dispatch` — không có trigger
`push`/`pull_request`, nên nó chỉ chạy khi bấm tay. Đây là lựa chọn có chủ ý: Iris chưa xong.

**Đã chạy thật** (run `48936528275`, 2026-12-12) trên nhánh `ci/linux-and-next-steps`:

| Job | Kết quả | Ghi chú |
|---|---|---|
| `windows` | 🟢 xanh | `9/10 khẳng định đạt (1 không kiểm được ở đây)` — `probes` bị bỏ qua vì runner chạy MSVC **preview** 14.52, xem dưới |
| `linux` | 🟢 xanh | `2/10 khẳng định đạt (8 không kiểm được ở đây)` — 8 khẳng định kia cần `cl.exe`; `linux_std` **xanh**: `sizeof=32 cap@2 sso=15 grow=30/60` |

> Run đó chạy **trước** khi thêm `linux_golden`/`linux_mangle`/`linux_doc`. Con số của run cũ
> vẫn giữ nguyên để đối chiếu, không sửa lại cho đẹp.

**Run `48956700423`** (cùng nhánh, sau khi thêm ba khẳng định Linux) — cả hai job vẫn xanh:

| Job | Kết quả | Ghi chú |
|---|---|---|
| `windows` | 🟢 xanh | `12/13` — `linux_mangle` là `n/a` (runner Windows không có `g++`/WSL); `linux_std` cũng `n/a` cùng lý do |
| `linux` | 🟢 xanh | `5/13` — `linux_std`, `linux_golden`, `linux_mangle`, `linux_doc` **xanh hết**, cộng `toolchain`; 8 dòng MSVC là `n/a` |

**Sau khi thêm `exception`, `sexp` và `expected` (16 khẳng định)** — chưa chạy lại CI, nên ghi **kỳ vọng** thay vì
con số đã đo: `windows` → `15/16` (`linux_mangle` là `n/a`, `exception` **xanh** vì trên MSVC
target nó đo được "Win64 không tắt được `.pdata`" và "drop glue bị bỏ qua"), `linux` → `8/16`
(thêm `exception`, `sexp`, `expected`). Số thật sẽ được ghi đè khi run kế tiếp; đừng trích con số kỳ vọng như bằng
chứng.

**Sau khi thêm `callable` (17 khẳng định)** — cũng là **kỳ vọng**, chưa có run nào:
`windows` → `16/17` (`linux_mangle` là `n/a`), `linux` → `9/17`. Khác ba khẳng định trước,
`callable` xanh trên **cả hai** job nhưng đo **những thứ khác nhau**: trên Windows nó đo
`cl` x64+x86 + cross-link `clang`↔`cl`, trên Linux nó đo `clang++`/`g++` + cross-link
`g++`↔`clang++`. Cột Itanium của bảng `CLASS-LAYOUT.md` chỉ được đối chiếu trên job Linux,
cột MSVC chỉ trên job Windows — mỗi nền tự kiểm cột của mình, và đó là lý do khẳng định này
**không** thay thế được cho một lần chạy đủ ba nền.

**Sau khi tách tài liệu theo nền tảng, thêm `std_function`, ba phép đo trên dự án C++ thật,
quyết định tạm hoãn `func<>`, phân loại kiểu "lạ" và G9 + ODR phía MSVC + H1–H4 + P4 (36 khẳng định)** — chạy
**thật** trên máy Iris, không phải kỳ vọng:

| Nền | `verify.py` | Ghi chú |
|---|---|---|
| Windows | **43/45** (2 Linux-only) | `callable` 13 kiểm tra, `pmf_cost` 5, `std_function` 4, ba phép đo trên dự án thật 3/3 mỗi phép, `stdfn_defer` 4, `type_class` 5, `g9_mangling` 4, `g9_type_codes` 12, `odr_msvc` 5, `mangle_clang_vs_cl` 2, `doc_for_dev` 3, `stdcall_x86` 7, `stdcall_itanium` 3, `pmf_passing` 7, `libcxx_layout` 7, `stdfn_sbo` 5, `stdfn_sbo_msvc` 2, `float_aggregate` 6, `tuple_layout` 5, `stdfn_cost` 5 × 3 nền, `fn_type_codes` 13, `pmf_code` 8, `pmf_code_xcheck` 6, `vbase_struct` 6, `pmf_msvc` 7, `zti_deep` 12, `wide_types` 10 |
| Linux (WSL Debian 12) | **29/45** | 13 dòng "không kiểm được" (cần MSVC/`cl.exe` — `golden`, `doc_table`, `crosslink`, `probes`, `stl_parity`, `ownership`, `string_family`, `elem_life`, `expected`, …) |
| `tuple_layout` | **H7**: `tuple` **đảo ngược** thứ tự khai báo, **không** tối ưu kích thước; MSVC = Itanium **8/8 từng byte** | `theory/h7_tuple_layout.py` (**Windows-only**) | câu hỏi trong `UNWRITTEN` **sai tiền đề** |
| `stdfn_cost` | **H5**: cấp phát trả lúc **tạo** (+47…+270 chu kỳ), **không** phải lúc gọi (Δ ≤ 1.6 chu kỳ); đếm cấp phát 0/1 đúng ngưỡng SBO | `theory/h5_stdfn_cost.py` | **bảy** lỗi, sáu là trình biên dịch **xoá phép đo** và cho số *đẹp hơn thực tế* |
| `fn_type_codes` | **G3**: mã kiểu hàm — Itanium `F…E`, MSVC `P6A`/`$$A6A`/`A6A`; `void(void)` = `$$A6AXXZ` không có `@Z`; con trỏ hai cấp `PEA` x64 / `PA` x86 | `theory/g3_fn_type_codes.py` | hai lỗi **cú pháp** (abstract declarator) có thông báo lỗi trỏ sai chỗ; **hai khẳng định rỗng `True`** tự bắt được trước khi vào tài liệu |

Việc tách này không chỉ đổi chỗ: `callable` trước đây đo **lẫn** hai loại (tính năng ngôn ngữ
+ `std::function`), nên một phép đo có 3 nhóm kiểm tra trả lời 3 câu hỏi khác nhau và tài liệu
`FUNCTION-ABI.md` phải mang cả class/kế thừa — trong khi class là **tính năng ngôn ngữ**, phải
mô tả theo nền tảng đích như `TYPE-MAP.md`. Nay: `docs/windows/CLASS-LAYOUT.md` +
`docs/linux/CLASS-LAYOUT.md` cho tính năng ngôn ngữ, `docs/stdlib/FUNCTION-ABI.md` cho kiểu
STL, và hai khẳng định `callable` / `std_function` tương ứng.

Dòng Linux đáng chú ý: `linux_mangle OK … khop 8 symbol; string [abi:cxx11]=True
span Lm..615=True` — tức bảng `ABI-SYMBOLS.md` §4A được xác nhận trên **một máy khác**
(`ubuntu-latest`: `g++ 15.2.0`, `clang++ 21.1.8`, x86_64), không chỉ trên WSL `Debian 12`
(`g++ 12.2.0`) của máy Iris. Hai phiên bản `g++` cách nhau ba năm vẫn đọc **cùng một Itanium** —
đó là điều `G-L1` muốn chứng minh.

Đó là **lần đo độc lập đầu tiên** khẳng định §2.9 của `stdlib/STRING-VEC-ABI.md`: trên
libstdc++ thật của Ubuntu runner (không phải WSL của máy Iris), `string` vẫn `cap`@16, SSO 15,
tăng trưởng 2×. Cổng `Gate — khang dinh Linux phai xanh` đòi `linux_std` phải `true`; nó FAIL
nếu ai đó sửa bảng trong tài liệu mà không sửa phép đo.

Ba lỗi mà CI **bắt được** (đã sửa, ghi lại vì chúng là bằng chứng CI có ích):

1. `linux_std` gọi `wsl` vô điều kiện ⇒ trên Linux thật thì "không đo được". Nay
   `theory/linux_std.py` chọn đường: chạy tại chỗ trên Linux, qua WSL trên Windows.
2. `toolchain` đòi cả `cl.exe` trên mọi nền ⇒ Linux luôn đỏ. Nay chỉ đòi `clang++` (mọi nền)
   + `cl.exe` (Windows).
3. Một khối trong `fingerprint()` sort hai *generator* — máy Iris không chạy nhánh đó (nó thấy
   `cl` trên PATH), runner thì có. Đây là lỗi thật, và nó chỉ hiện trên máy khác.

**MSVC preview trên runner.** `windows-latest` hôm nay cài MSVC `14.52.37025` (preview);
`clang` từ chối STL đó bằng `error STL1000: Unexpected STL version`. `cl.exe` tự biên dịch vẫn
được — chỉ probe của Iris đỏ. Vì vậy khi output có `STL1000`, `verify.py` ghi khẳng định đó là
`n/a (không kiểm được ở đây)` thay vì `FAIL`: môi trường runner đổi theo ngày, và biến nó thành
màu đỏ sẽ dạy người đọc bỏ qua màu đỏ. Mọi khẳng định khác vẫn chạy đủ trên runner đó.

Bật khi và chỉ khi **cả hai** điều kiện đúng:

1. `python verify.py` xanh hết khẳng định kiểm được trên **cả hai** nền;
2. `python theory/abi_fixtures.py` đạt **30/30** trên **cả Windows và Linux** — tức A1+A2
   (MSVC) **và** A5+A6 (Itanium) đã đóng, L1 chạy được trên cả hai.

Trước điều kiện 2, mỗi push sẽ đỏ vì lý do đã biết (Vyn chưa sửa) — CI đỏ thường xuyên sẽ
dạy người đọc bỏ qua màu đỏ, tệ hơn không có CI.

Cách bật: thêm vào khối `on:` của workflow

```yaml
  push: { branches: [main] }
```

rồi (tuỳ chọn) đặt nhánh bảo vệ yêu cầu check `verify / windows` **và** `verify / linux`. Bước
`vyn fixtures` đã có sẵn, đang comment ở cuối tệp — bỏ comment cùng lúc với việc bật trigger.
