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

## 2. Mười sáu khẳng định và cách chúng bị phá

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

Ngoài mười sáu khẳng định, `verify.py` in thêm **hai** dòng **INFO** cho tiến độ Vyn
(`abi_fixtures.py` và `vyn_lifetime_probe.py`). Hai dòng này *không* chặn: chúng đo Vyn hôm nay,
không phải tuyên bố của tài liệu. Hôm nay dòng `vyn` ghi `0/30` vì G1/G2/G4 chưa đóng, và dòng
`life` ghi `5/5 lỗ hổng còn` (khớp `stdlib/NONTRIVIAL-ELEM-ABI.md` §2.2).

## 3. Điều `verify.py` **không** chứng minh

Ghi rõ để không ai trích dẫn quá mức:

1. **Không** chứng minh Vyn tuân theo bảng. Bảng là *yêu cầu*; Vyn có đạt hay không do
   `theory/abi_fixtures.py` trả lời, và hôm nay là 0/30.
2. **Không** chứng minh chi phí gọi Vyn ↔ C++ thấp hơn Rust/Zig. Phát biểu đó chỉ đo được
   sau khi L1 chạy (G1+G2+G4 xong). Protocol v0 hiện chỉ có nhánh C++/Rust/Zig.
3. **Không** chứng minh Vyn link được với C++ **trên Linux**. Bốn khẳng định Linux
   (`linux_std`, `linux_golden`, `linux_mangle`, `linux_doc`) đo **phía C++/Itanium và bảng
   tài liệu**; không cái nào link một module Vyn với C++ — đó là `theory/abi_fixtures.py`, hôm
   nay `0/30`. Nên "Linux xanh" nghĩa là *luật đã đo đúng*, **không** phải *Vyn đã đúng*.
   `linux_std` cũng chỉ đo **bố cục**, không chứng minh thunk S11 chạy được.
   libc++ và macOS vẫn ngoài phạm vi. Máy không có WSL/Linux thì `linux_*` in `bo qua` và vẫn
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
