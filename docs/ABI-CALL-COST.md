# Chi phí gọi Vyn ↔ C++ (Iris — ABI-CALL-COST)

> **Kho:** tài liệu này sống ở kho `vyn-iris` (chỉ tài liệu). Mọi đường dẫn
> `selfhost/…`, `spec/…`, `docs/…` trỏ vào **kho vynlang/vyn** tại commit `dec8e07`
> (nhánh `i1-review-findings`, `vyn 0.6.0`).

> Tài liệu mẹ: [ABI-MAP.md](ABI-MAP.md). §1–§4 định nghĩa phép đo; §6 là **bảng nền đã đo**
> (Protocol v0, chưa có Vyn); §10 là **kết quả Protocol v1 (M1)** trên Vyn 0.7.0 (scalar;
> chưa kết luận "rẻ hơn" — xem §10.4).

## 0. Câu cần kiểm chứng

> Vyn ↔ C++ (Vyn gọi C++, C++ gọi Vyn) có chi phí gọi thấp hơn Rust/Zig → C → C++
> (đi qua shim `extern "C"`), đo trên chuỗi gọi dài.

Câu này chỉ có nghĩa khi "chi phí gọi" được định nghĩa trước khi đo, và phải **sai
được**. Mục §1–§4 là định nghĩa đó; §5 nói vì sao chưa đo.

## 1. Định nghĩa

Với mỗi treatment, đo hai chế độ:

| Ký hiệu | Cách đo |
|---|---|
| **N1** | Một lời gọi trên mỗi vòng lặp, tham số lấy từ biến `volatile` để không bị hằng hoá |
| **Nk** | Chuỗi `k = 1024` lời gọi liên tiếp *bên kia biên*, mỗi lời gọi dùng kết quả lời gọi trước (`x = f(x)`), để mỗi lời gọi phụ thuộc lời gọi trước và không thể xếp ống |

Đại lượng báo cáo:

- `cycles_per_call` = (số chu kỳ của vòng lặp có gọi − số chu kỳ của vòng lặp rỗng cùng
  số vòng) / số lời gọi. 31 lần lặp, báo **trung vị** và **MAD**; không báo trung bình
  (bị nhiễu bởi burst).
- `ns_per_call` = cùng phép đo quy đổi bằng tần số CPU đo tại chỗ.
- `boundary_overhead` = `T_arm − T0` (treatment nền C++→C++ trực tiếp), cùng đơn vị.
- `chain_ratio` = `T_arm(Nk) / T0(Nk)` — đại lượng dùng để phát biểu "rẻ hơn", vì nó
  khử được cả chi phí vòng lặp lẫn hằng số đo.

Chỉ số phụ (bắt buộc, không thương lượng): số lệnh trong thân hàm được gọi (đếm từ
disassembly), sự có mặt của `memcpy`/copy stack, và số `call`/lời gọi.

## 2. Ma trận treatment

Cùng một nghĩa: `int32 add(int32, int32)`, `Pair add_pair(Pair, Pair)`,
`int32 Shape::area()` ảo. Mỗi treatment là một **chương trình riêng**, biên dịch riêng.

| Mã | Ai gọi ai | Đường đi | Vai trò |
|---|---|---|---|
| **T0** | C++ → C++ | gọi trực tiếp, `noinline`, cùng TU | nền (denominator) |
| **T1** | C++ → C++ | gọi ảo qua vtable | nền cho L2 |
| **T2** | Vyn → C++ | symbol C++ gọi trực tiếp từ Vyn (đích của Iris) | **treatment chính** |
| **T3** | C++ → Vyn | C++ gọi hàm Vyn export theo symbol C++ | **treatment chính** (chiều ngược) |
| **T4** | Vyn → C | `extern "C"`, kiểu nguyên thuỷ | đối chứng "Vyn không cần ABI C++" |
| **T5** | Rust → C++ | shim `extern "C"` viết bằng C++ (mô hình `cxx`/bindgen thực tế) | **đối thủ** |
| **T6** | Zig → C++ | cùng shim như T5 | **đối thủ** |
| **T7** | Rust → C | `extern "C"` trực tiếp (bindgen) | sàn của "không shim" |
| **T8** | Zig → C | `extern "C"` trực tiếp | sàn của "không shim" |

Luật công bằng — vi phạm là kết quả vô hiệu:

1. **Shim bị tính.** Với T5/T6, một lời gọi = Rust → shim `extern "C"` → hàm C++. Không
   được biên dịch shim vào cùng TU với C++ để nó bị inline; shim phải là một đơn vị
   biên dịch riêng, giống cách `cxx` sinh code.
2. **Cùng nghĩa.** Không treatment nào được chuyển quyền sở hữu, cấp phát, hay trả
   chuỗi; tham số là số và struct thuần.
3. **Cùng toolchain.** Mọi treatment C/C++/Rust/Zig biên dịch bằng cùng clang 21.1.6;
   Vyn dùng đúng LLVM đó. Ghi rõ phiên bản Rust/Zig.
4. **Cùng mức tối ưu.** `-O2`, **không** LTO, **không** PGO, **không** `-march=native`
   (hoặc bật cho tất cả, nhưng phải ghi).
5. **Không inline qua biên.** Mọi hàm đích có `noinline` (C++: `__attribute__((noinline))`;
   Vyn: thuộc tính tương đương khi có) — nếu không, phép đo không đo lời gọi.

## 3. Giao thức chạy

1. **Máy**: ghi CPU, số nhân, tần số cơ bản, RAM, OS build; tắt turbo nếu được, ghim
   tiến trình vào một nhân; tắt các tiến trình nền nặng.
2. **Thứ tự**: chạy xen kẽ T0/A/T0/A… (A/B/B/A) để khử trôi nhiệt; mỗi lần là **tiến
   trình mới**.
3. **Warmup**: 3 vòng 10^5 lời gọi trước khi đo; bỏ 5 lần đo đầu.
4. **Đồng hồ**: `rdtsc` có `lfence` hai đầu (hoặc `QueryPerformanceCounter` với độ phân
   giải đã kiểm); không dùng `GetTickCount`/`clock()`.
5. **Chống DCE**: tổng kết quả được in ra ở cuối và so với checksum kỳ vọng; nếu checksum
   sai thì lần đo bị loại.
6. **Báo cáo**: JSON một dòng mỗi lần đo:
   `{treatment, mode, calls, cycles, ns, checksum, cpu, host_id, toolchain, flags, commit}`.
   Tệp kèm: disassembly của hàm đích (`llvm-objdump -d --no-show-raw-insn`).

## 4. Tiêu chí nghiệm thu

Phát biểu "rẻ hơn" chỉ được dùng khi **cả bốn** điều sau đúng:

- **A1** `T2(N1) ≤ T0(N1) + 1.0` chu kỳ/lời gọi. Vượt quá thì phải chỉ ra lệnh thừa và
  lý do ABI.
- **A2** `chain_ratio(T2) ≤ chain_ratio(T5)` và khoảng tin cậy 95% của hai phân phối
  **không giao nhau**. Nếu giao nhau → kết luận "không phân biệt được", không được nói
  "rẻ hơn".
- **A3** Disassembly: T2 có **đúng một** `call` cho mỗi lời gọi, không `memcpy` cho
  `Pair` (16 B), tham số truyền trong thanh ghi như T0 (hoặc lệch đúng bằng lệch ABI
  đã ghi trong ABI-MAP §2.3).
- **A4** Mọi mục nợ mà treatment cần (L0/L1/L2) đã đóng theo ABI-MAP §5. Nếu chưa, con
  số chỉ là "Vyn qua `extern "C"`", phải ghi rõ trong mọi trích dẫn.

## 5. Vì sao hôm nay chưa đo được nhánh Vyn

Để T2/T3 chạy được cần tối thiểu:

- **G2** (symbol trùng khi có struct by-value) — nếu không, chương trình không link;
- **G4** (`byval`/`sret`) — nếu không, `Pair` bị copy sai chỗ và phép đo "gọi" đo luôn
  cả việc dựng lại object;
- **G6** (đa kế thừa) — nếu không, T1/T2 với class có base thứ hai là UB.

Hiện trạng (ABI-MAP §3): G2, G4, G6 đều **mở**. Vì thế:

**Protocol v0** (làm được ngay, không cần Vyn): dựng T0, T1, T5, T6, T7, T8, chạy đủ
giao thức §3, công bố bảng nền. Bảng này là mẫu số cho mọi tuyên bố sau này. Nó cũng
cho biết **shim `extern "C"` đắt bao nhiêu** — tức là ngưỡng mà Vyn phải vượt.

**Protocol v1** (sau khi G2/G4 đóng): thêm T2/T4.

**Protocol v2** (sau L2): thêm T1/T3 với gọi ảo.

## 6. Kết quả Protocol v0 (chưa có Vyn)

Chạy `theory/call_cost.py`, 21 tiến trình mỗi treatment, xen kẽ A/B/B/A, mỗi lần đo
trừ vòng rỗng cùng số vòng. Đơn vị: chu kỳ/lời gọi, **min trên 21 lần**.

| Mã | Đường | N1 | Nk | N1 − T0 | Nk / T0 |
|---|---|---|---|---|---|
| T0 | C++ → C++ | **5.006** | 5.161 | — | 1.000 |
| T1 | C++ → C++ ảo | 9.575 | 8.371 | +4.569 | 1.622 |
| T5 | Rust → shim → C++ | 6.914 | 6.850 | **+1.908** | 1.327 |
| T6 | Zig → shim → C++ | 7.400 | 7.155 | **+2.394** | 1.386 |
| T7 | Rust → C | 5.243 | 4.991 | +0.237 | 0.967 |
| T8 | Zig → C | 5.187 | 5.280 | +0.181 | 1.023 |

Ba kết luận được phép rút ra, và một điều **không**:

1. **Bản thân ranh giới gần như miễn phí.** T7/T8 (gọi C trực tiếp, `extern "C"`, `noinline`)
   chênh T0 dưới 0.25 chu kỳ — trong sai số. Tức "gọi xuyên ngôn ngữ" không phải chi phí;
   chi phí nằm ở **shim**.
2. **Giá của shim `extern "C"` là +1.7…+2.2 chu kỳ/lời gọi** (T5−T7, T6−T8). Đây là ngưỡng
   mà Vyn phải vượt: tuyên bố "rẻ hơn Rust/Zig" chỉ đứng nếu **T2 ≈ T0 + 0** trong khi T5
   đã là T0 + 1.9.
3. **Gọi ảo đắt gấp ba lần một lời gọi trực tiếp** (+4.6) — nên L2 không phải nơi tiết kiệm
   chi phí, và mọi so sánh L2 phải quy về T0/T1 chứ không quy về "gọi hàm".
4. **Không** được trích bảng này như kết quả cho Vyn: đây là **mẫu số**, chưa có treatment Vyn
   nào (A4). Câu "Vyn rẻ hơn" vẫn chưa kiểm được hôm nay.

   > **Đừng đọc +1.9 như tổng chi phí của mô hình `expected`.** Đó là giá **một** lời gọi shim
   > rỗng. Khi `sexpected` đi qua nhiều khung, mỗi khung cộng thêm ~0.9–1.4 ns (trả struct + kiểm
   > tag + rẽ nhánh), nên chuỗi 3 tầng đắt 1.8–2.2× — đo ở [SEXP-MODEL.md](SEXP-MODEL.md) §4.
   > Hai con số không mâu thuẫn: một cái là **cửa khẩu**, một cái là **thuế theo tầng**.

Hai điều chỉnh kỹ thuật bắt buộc phải ghi, vì lần chạy đầu đã sai:

- **Tail call làm hỏng phép so sánh.** Ở lần chạy đầu, Rust/Zig tự biến `step_fn` thành
  `jmp` (tail call) nên T7 **nhanh hơn** T0 dù cùng một lời gọi. Sửa bằng cách bắt mọi bên
  gọi làm thêm một phép `xor` **sau** lời gọi — giống hệt nhau ở cả sáu treatment, và không
  thể tail-call. Không có bước này, bảng trên vô nghĩa.
- **Máy này không phải phòng đo.** Không ghim nhân, không tắt turbo; MAD 2–12 chu kỳ. Vì thế
  báo **min** (bền với nhiễu) và chỉ so **trong cùng một lượt chạy xen kẽ**. Số tuyệt đối
  đừng dùng để so với máy khác; hiệu số giữa các treatment trong cùng bảng thì được.

Tái lập:

    python theory/call_cost.py --runs 21 --out results_v0.json

JSON kèm phiên bản `clang`/`rustc`/`zig`, host, tham số vòng lặp, toàn bộ mẫu thô và
disassembly của `step_fn`.

## 7. Sai lầm phải tránh

| Sai lầm | Hậu quả |
|---|---|
| Bật LTO/PGO cho nhánh Vyn mà không cho nhánh Rust | So sánh vô nghĩa |
| Để hàm đích inline | Đo hằng số, không đo lời gọi |
| Bỏ shim ra khỏi phép đo của Rust/Zig | Rust "thắng" giả tạo |
| So hàm rỗng (`void f() {}`) | Đo prologue/epilogue, không đo ABI |
| Báo trung bình cộng | Nhiễu burst làm sai lệch |
| Đo cả khởi động tiến trình | Pha loãng khác biệt |
| Trích dẫn số mà không kèm commit + disassembly | Không tái lập được |

## 8. Trạng thái

| Việc | Trạng thái |
|---|---|
| Định nghĩa metric, ma trận, giao thức | ✅ tài liệu này |
| Protocol v0 (T0/T1/T5–T8) | ✅ `theory/call_cost.py`, kết quả §6 |
| Protocol v1 (T2/T4), scalar | 🟡 đo một phần trên Vyn 0.7.0 — `theory/call_cost_m1.py`, kết quả §10: Linux T2/T3/T4/T3c/T5c; Windows T4/T3c/T5; T2/T3 Windows bị chặn bởi A1/A2; `Pair` 16 B chưa đo |
| Protocol v2 (T1/T3 ảo) | 🚧 chờ L2 |
| Protocol v0 trên Linux | ⬜ chưa chạy — xem §9 (M1 có T5c proxy, không thay T5) |

## 9. Linux: phép đo có đổi kết luận không?

Câu hỏi đúng để hỏi trước khi bỏ công đo lại trên Linux không phải "số có khác không" mà
"**vì sao** số có thể khác". Ba lý do, mỗi lý do có một phép kiểm rẻ hơn đo `rdtsc`:

| Nguồn khác biệt | Có làm thay đổi `chain_ratio(T2)` không | Kiểm bằng |
|---|---|---|
| `byval`/`sret` cho `Pair` 16 B | **Có** — Linux x64 trả `U16` bằng `coerce{i64,i64}` (2 thanh ghi); MSVC x64 cũng trả 16 B trong `RAX:RDX`, nhưng `U12` thì Linux `coerce{i64,i32}` còn MSVC x86 rơi về `sret` — lệch nằm ở dòng có kích thước lẻ | `theory/abi_linux.py` §ABI-MAP 2.5 |
| gọi ảo (T1) | **Có** — Linux thêm hai slot đầu; lời gọi vẫn là một `load` + một `call`, nên **chi phí/lời gọi không đổi**, nhưng bảng to hơn ⇒ hụt cache | đếm slot trong `theory/abi_linux.py --vtable` |
| `extern "C"` (T4–T8) | **Không** — ABI C giống nhau trên cả hai (D4) | spec; không đo lại |

Kết luận trước khi đo: **phép so T2 với T5 trên Linux là cùng một câu hỏi như trên
Windows** — nó nói về `callconv`, không nói về biên ngôn ngữ. Nhưng con số `T0` tuyệt đối
**không** dùng lại được: ABI C của x86_64 SysV đặt tham số khác MSVC x64, nên `N1 − T0`
của Windows không chuyển thẳng.

Nếu chạy Protocol v0 trên Linux (sau khi G2/G4 đóng — Protocol v1), luật công bằng §2 thêm
hai mục:

6. **Ghi libc/ABI**: `glibc` phiên bản, `libstdc++` phiên bản, `-D_GLIBCXX_USE_CXX11_ABI=1`
   (mặc định; **không** trộn với 0 trong cùng bin — hai `std::string` khác ABI);
7. **Ghi mangling**: nếu treatment C++ dùng `std::string` qua biên, symbol của nó phụ thuộc
   `[abi:cxx11]` (ABI-SYMBOLS §4A.1), nên mọi treatment phải cùng một cờ đó.

Điểm đáng chú ý cho tuyên bố "rẻ hơn Rust/Zig": trên Linux, bản thân C++ **cũng** không có
shim — shim `extern "C"` của T5/T6 là *do người viết binding thêm vào*, không do ABI. Đó
là lý do §6 kết luận chi phí nằm ở **shim**, và kết luận đó **không** phụ thuộc ABI nền.

## 10. Kết quả Protocol v1 (M1) — Vyn 0.7.0, scalar

Chạy `python theory/call_cost_m1.py --platform both --runs 31 --out results_m1.json` ngày
2026-12-24: 31 mẫu hợp lệ mỗi treatment sau khi bỏ 5 lần đầu, xen kẽ A/B/B/A, mỗi lần một tiến
trình, ghim nhân, warmup 300 000 lời gọi, `rdtsc`+`lfence`, trừ vòng rỗng. Mọi treatment chạy
được đều có checksum 65537, **0** mẫu sai checksum, `step_fn` có đúng **1** `call`, **0**
`memcpy`. Dữ liệu: [results_m1.json](../results_m1.json) + `results_m1.jsonl` (một dòng mỗi lần
đo).

**Môi trường.** Vyn `0.7.0 (106d8d24d9d1)` — stage 1 build từ nguồn 0.7.0 (SHA `AA9A7F75…`,
`BOOTSTRAP PASS`); clang 21.1.6 biên dịch mọi object C/C++ (Windows: target mặc định MSVC;
Linux: `--target=x86_64-unknown-linux-gnu`, không header libc); link + chạy Linux trong WSL
Debian bằng `clang++ 21.1.8` (chỉ là trình liên kết) + `g++ 12.2.0` + glibc 2.36; Windows link
bằng `clang++ 21.1.6`; Rust 1.97.1 (chỉ Windows, T5). Máy `LAPTOP-LOB4EM4L`, Intel64 Family 6
Model 154 Stepping 4; TSC đo tại chỗ ~2.496 GHz (Linux `taskset -c 0`; Windows
`SetProcessAffinityMask(1)`).

**Caveat cờ tối ưu của Vyn.** Vyn 0.7.0 không có cờ `-O` và không có thuộc tính `noinline`.
Object Vyn được phát ở codegen level 2 (Default), **không có IR optimizer passes**
(`selfhost/codegen/codegen.vyn:614`, chỉ đọc), nên code Vyn sinh không tương đương `-O2`. Hàm
đích nằm ở TU khác, không LTO, nên không inline qua biên — nhưng disasm dưới đây cho thấy lệnh
thừa của codegen Vyn. Phải ghi caveat này mọi khi trích số.

### 10.1 Linux (đơn vị: chu kỳ TSC/lời gọi)

`N1 trung vị ± MAD` và `Nk/T0 (paired)` là trung vị 31 mẫu; `paired` = tỉ số
`Nk(treatment)/Nk(T0)` theo từng cặp cùng số lần chạy, CI 95% bootstrap trung vị.

| Mã | Đường | N1 min | N1 trung vị ± MAD | Nk min | Nk trung vị | Nk/T0 (paired) trung vị [CI95] |
|---|---|---|---|---|---|---|
| T0 | C++ → C++ | 2.142 | 2.144 ± 0.001 | 2.099 | 2.166 | — |
| T2 | Vyn → C++ | 2.083 | 2.144 ± 0.006 | 2.129 | 2.191 | 1.014 [0.986, 1.017] |
| T3 | C++ → Vyn | 2.085 | 2.145 ± 0.002 | 2.131 | 2.192 | 1.013 [1.010, 1.015] |
| T4 | Vyn → C (`extern "C"`) | 2.143 | 2.144 ± 0.001 | 2.189 | 2.197 | 1.015 [1.010, 1.044] |
| T3c | C++ → Vyn (`extern "C"`) | 2.144 | 2.239 ± 0.094 | 2.125 | 2.187 | 1.013 [1.010, 1.042] |
| T5c | C++ → shim → C++ (proxy) | 2.143 | 2.145 ± 0.002 | 2.167 | 2.172 | 1.006 [1.002, 1.032] |

- Tổng thời gian ~0.859 ns/lời gọi (trung vị N1, TSC 2.496 GHz).
- **Disasm T2** (`step_fn`, object Vyn): `pushq %rax; movq %rdi,(%rsp); movq (%rsp),%rdi;
  movl $1,%esi; callq _Z6cppaddll; xorq $0x5a5a5a5a,%rax; popq %rcx; retq` — 1 `call`, tham số
  vẫn ở `%rdi`/`%rsi`, không `memcpy`, nhưng có **spill + reload** `x` qua stack (2 lệnh thừa
  so T0: `pushq %rax; movl $1,%esi; callq; xorq; popq %rcx; retq`).
- **Disasm T3** (đích do Vyn sinh, `_Z6cppaddll` ở `T3_vyn_tgt.o`): `movq %rdi,-0x8(%rsp);
  movq %rsi,-0x10(%rsp); movq -0x8(%rsp),%rax; addq -0x10(%rsp),%rax; retq` — spill cả hai
  tham số vào red zone rồi nạp lại (clang chỉ `leaq (%rdi,%rsi),%rax; retq`).
- **T3c** (đích Vyn `extern "C"`): cùng kiểu spill red zone. **T5c**: shim là `jmp` (1 đích
  nhảy, không inline).

### 10.2 Windows

| Mã | Đường | N1 min | N1 trung vị ± MAD | Nk min | Nk trung vị | Nk/T0 (paired) trung vị [CI95] |
|---|---|---|---|---|---|---|
| T0 | C++ → C++ | 1.924 | 2.084 ± 0.109 | 1.943 | 2.108 | — |
| T4 | Vyn → C (`extern "C"`) | 1.924 | 2.144 ± 0.116 | 1.944 | 2.162 | 1.028 [0.998, 1.063] |
| T3c | C++ → Vyn (`extern "C"`) | 1.875 | 2.152 ± 0.068 | 1.917 | 2.190 | 1.061 [0.955, 1.090] |
| T5 | Rust → shim → C++ | 1.975 | 2.144 ± 0.116 | 1.901 | 2.174 | 1.036 [0.974, 1.065] |
| T2, T3 | Vyn ↔ C++ (symbol C++) | — | — | — | — | **bị chặn**: link fail (A1/A2) |

- **T2/T3 chưa link được trên Windows**: Vyn sinh `?cppadd@@Y_J_J_J@Z`, clang/MSVC cần
  `?cppadd@@YA_J_J0@Z` (thiếu `A` sau `Y`, tham số thứ hai cùng kiểu `_J` phải là `0`; A1/A2
  chưa sửa). Đây là cùng lỗi đã ghi ở [ABI-SYMBOLS.md](ABI-SYMBOLS.md) §3 B2, đo lại trên 0.7.0.
- **Disasm T2** không có (không build); **T4** (`step_fn` Vyn): `subq $0x28,%rsp; movq %rcx,
  0x20(%rsp); movq 0x20(%rsp),%rcx; movl $1,%edx; callq; xorq; addq $0x28,%rsp; retq` — 1
  `call`, tham số `%rcx`/`%rdx`, không `memcpy`, có spill/reload `x`.
- **T3c** (đích Vyn `cadd`): `subq $0x10,%rsp; movq %rcx,0x8(%rsp); movq %rdx,(%rsp);
  movq 0x8(%rsp),%rax; addq (%rsp),%rax; addq $0x10,%rsp; retq` — spill cả hai tham số.
- **T5**: Rust `step_fn` đúng 1 `call`, shim `jmp`; T5 không tái hiện khoảng +1.9 chu kỳ của
  bảng §6 (xem caveat sàn đo dưới đây).

### 10.3 Đối chiếu tiêu chí nghiệm thu §4

| Tiêu chí | Linux | Windows | Kết luận |
|---|---|---|---|
| **A1** `T2(N1) ≤ T0(N1)+1.0` | T2 2.144 vs T0 2.144 (min 2.083 vs 2.142) → **đạt** | T2 **không link** | đạt trên Linux; Windows chưa kiểm |
| **A2** `chain_ratio(T2) ≤ chain_ratio(T5)`, CI không giao | **không có T5** (WSL thiếu rustc/zig; T5c chỉ là proxy, 1.006 [1.002, 1.032] giao với T2 1.014 [0.986, 1.017]) | T2 **không link**; T5 1.036 [0.974, 1.065] phủ 1.0 | **không phân biệt được** |
| **A3** 1 `call`/lời gọi, không `memcpy`, tham số thanh ghi | T2 đúng 1 `call`, không `memcpy`, `%rdi/%rsi` — **nhưng** có spill/reload `x`; T3 đích Vyn spill red zone; **`Pair` 16 B chưa đo** | T4/T3c/T5: 1 `call`, không `memcpy`, tham số thanh ghi; T2/T3 không có disasm | đạt phần scalar; lệnh thừa Vyn + `Pair` còn nợ |
| **A4** mọi nợ L0/L1/L2 đã đóng | L0/L1/L2 **chưa** (`abi_fixtures.py` 0/30, Linux A6 chưa, L2 chờ A7) | A1/A2 chưa | **chưa đạt** — số chỉ là "Vyn scalar qua symbol C++/`extern "C"`" |

### 10.4 Kết luận được phép — và điều không

1. **Linux, scalar `int64 add(int64, int64)`:** Vyn→C++ qua symbol C++ thật (T2) **link, chạy
   đúng 31/31**, N1 trung vị bằng T0, Nk paired 1.014×T0 (chênh ~0.03 chu kỳ/lời gọi). Không có
   bằng chứng chi phí gọi cao hơn T0; nhưng chênh lệch **nằm trong nhiễu/sàn đo** (xem dưới).
2. **Windows:** chỉ đo được T4/T3c/T5; cả ba có paired trung vị 1.028/1.061/1.036 với CI 95% đều
   **phủ 1.0** → không phân biệt được với T0. T2/T3 (Vyn ↔ C++ symbol C++) bị chặn ở link
   (mangling Win64 A1/A2).
3. **A2 và A4 chưa đạt ⇒ không được nói "Vyn rẻ hơn Rust/Zig".** Câu trả lời đúng hôm nay là
   **"không phân biệt được"** (A2), không phải "rẻ hơn", và mọi con số Vyn ở đây chỉ là scalar
   (chưa có `Pair` by-value, chưa có L2/gọi ảo).
4. **Sàn đo:** với disasm 1 `call` + `lea` + `xor`, chuỗi phụ thuộc dữ liệu chỉ còn `lea` (1
   chu kỳ) + `xor` (1 chu kỳ) ≈ 2 chu kỳ; `call`/`ret` cố định, được dự đoán nên bị CPU che.
   Mọi treatment đều chạm ~1.9–2.1 tick TSC (TSC 2.496 GHz có thể thấp hơn xung lõi). Vì thế
   phép đo không phân giải nổi khác biệt dưới ~0.1 chu kỳ, và cũng không tái hiện được +1.9
   của bảng §6: chạy lại `theory/call_cost.py` (M0, 3 mẫu) hôm nay cho T0 min 2.911 / T5 min
   2.206. **Không trộn số tuyệt đối giữa §6 và §10** (khác phiên/máy trạng thái); hai lần chạy
   M1 đầy đủ liên tiếp cũng đã lệch nhau (T3 Linux paired 1.013–1.040; T0 min 2.03 ↔ 2.14).
5. Muốn A2/A3/A4 thật sự đóng: A1+A2 (Windows) + A6 (Linux) + `Pair` 16 B + T5 trên Linux (cần
   rustc/zig trong WSL) + L2 (gọi ảo). Ngoài ra, nếu metric Nk vẫn chạm sàn `lea`+`xor`, cần
   một treatment có chuỗi phụ thuộc dài hơn đủ để lộ chi phí call (ví dụ `Pair`/giá trị lớn hơn
   hoặc xen kẽ phép toán) — ghi cho Protocol v2, chưa đổi giao thức ở đây.

### 10.5 Tái lập

```powershell
$env:IRIS_VYN = <stage1 0.7.0>
python theory/call_cost_m1.py --platform both --runs 31 --out results_m1.json
```

`--keep <dir>` giữ artefact `.o`/`.exe` để xem disasm; JSON kèm version, host, flags, tham số
vòng lặp, thống kê, `paired_chain_ratio`, disasm `step_fn` + hàm đích + shim.
