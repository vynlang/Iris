# Việc của đội `ivyc` — những gì Iris đo được và Vyn chưa làm

> **Dành cho:** đội phát triển `ivyc`.
> **Trả lời một câu:** *Iris đo ra cái gì đang hỏng trong Vyn, ở dòng nào, và sửa xong thì đo lại bằng lệnh gì?*
>
> Trang này **không** giải thích ABI. Nó chỉ liệt kê **việc phải sửa**. Mỗi dòng có
> `file:dòng`, có lệnh đo lại, và có tài liệu đặc tả nếu cần đọc chi tiết.
>
> Hiện trạng đo ngày 2026-12-12, Vyn `0.6.0` (`dec8e07`), `cl.exe 19.51.36248` + `g++ 12.2.0`,
> x64 + x86, **hai ABI song song**; đo lại trên **0.7.0** (`3cb3c78`, stage 1) ngày 2026-12-24/25
> (`abi_fixtures.py` vẫn `0/30`, Linux `abi_crosslink_linux.py` 28/30 + `abi_l2_linux.py` 20/21,
> `std8_layout.py` **123/123**) — xem mục **3d**.
> Hàng nào cũng **tái sinh được** bằng lệnh trong cột cuối — không có con số nào ở đây là
> chép miệng. Số liệu của chính trang này được kiểm bằng `python theory/doc_for_dev.py`
> (khẳng định `doc_for_dev`): nó đỏ khi trang lạc hậu so với `verify.py`.

## 0. Hôm nay Iris đỏ ở đâu

| Lệnh | Kết quả hôm nay | Đường tới xanh |
|---|---|---|
| `python theory/abi_fixtures.py` (từ `D:\project\vyn-iris`) | 🔴 `0/30 dong dat` (cổng này hôm nay đo nền **host**) | **A1+A2** bên dưới |
| `python verify.py` dòng `vyn` | ⚪ `Vyn dat 0/30` | cùng một cổng |
| `python verify.py` dòng `life` | ⚪ `5/5 lỗ hổng còn` | **V1–V4** bên dưới |

Hai dòng đó là **INFO**, không phải đỏ chặn: chúng đo Vyn hôm nay, không phải tuyên bố của
Iris. Khi bạn sửa xong, chúng đổi thành `CHG`/số mới — đó là cách bạn biết mình đã đóng.

## 1. Chuỗi A — hai dòng sinh ra cả 30 lỗi (ABI / mangling)

`abi_fixtures.py` sinh 17 hình dạng struct (§2 của [HANDOFF-G2-G4.md](HANDOFF-G2-G4.md)),
cho `vyn --llvm` và so symbol + chữ ký IR với bảng vàng đo bằng `clang++`/`cl.exe`. Hôm nay
**0/30** vì đúng **hai** chỗ, cả hai nằm trong `selfhost/codegen/emitter.vyn`:

| # | Hiện tượng | Nguyên nhân | `file:dòng` | Đặc tả bản vá |
|---|---|---|---|---|
| **A1** | Vyn sinh `?take_U1@@Y_JH@Z`; clang cần `?take_U1@@YA_JUU1@@@Z` | struct bị mangle thành `H` (int) — chưa có phép mã hoá tên; và thiếu đoạn callconv `A` sau `Y` | `emitter.vyn:2081-2084` (mangle), ghi chú ở [ABI-SYMBOLS.md](ABI-SYMBOLS.md) §3 B1+B2 | [HANDOFF-G2-G4.md](HANDOFF-G2-G4.md) §4, ~40 dòng |
| **A2** | Vyn sinh `(%struct.U3 %arg0)`; clang cần `ptr` (x64) hoặc `ptr byval(...) align 4` (x86); trả về cần `sret` | chữ ký chỉ có `llvm_type`, không phân loại aggregate theo kích thước | `emitter.vyn:5088-5129` (signature + prologue) | same §5, ~120 dòng |

**A1 và A2 cấm tách đợt.** Sửa một cái thì chương trình vẫn không link, nên không đóng cái
nào; hai cái chia sẻ đúng một hàm phân loại.

**Loại A2 nguy hiểm hơn A1**: symbol sai thì linker la lên (ồn ào, dễ thấy); chữ ký sai thì
chương trình **chạy và trả kết quả sai** — im lặng.

Cổng nghiệm thu có sẵn: `python theory/abi_fixtures.py` in `30/30 dong dat` và thoát 0. Còn
đỏ thì thoát 1, cắm thẳng CI được, không cần ai đọc tay.

## 2. Chuỗi V — vòng đời giá trị (crash + rò rỉ, **không cần C++**)

Chuỗi này độc lập hoàn toàn với ABI: chỉ cần `vyn-stage0`, không cần MSVC, không cần C++.
Đây là lỗi của Vyn **kể cả khi không dùng interop**, nên gấp hơn chuỗi A với người dùng Vyn.

| # | Hiện tượng | `file:dòng` / đặc tả | Đo lại |
|---|---|---|---|
| **V1** | copy ctor khai báo bị **bỏ qua** → `Buf b = a;` crash `0xC0000374` | [HANDOFF-DROP-GLUE.md](HANDOFF-DROP-GLUE.md) §5 | `python theory/vyn_lifetime_probe.py` |
| **V2** | drop glue chỉ đăng ký dtor của **chính** kiểu, chưa đệ quy field + mảng → rò rỉ | same §6 | same |
| **V3** | `this.e.~T()` là **lỗi cú pháp** — không có cú pháp gọi dtor tường minh | [stdlib/NONTRIVIAL-ELEM-ABI.md](stdlib/NONTRIVIAL-ELEM-ABI.md) §2.2(b) | `verify.py` dòng `life` |
| **V4** | move constructor không được gọi | same §2.2(d) | same |

**Làm V1 → V2 theo đúng thứ tự.** Đảo lại từng làm Iris suýt sai, dấu vết để trong chính
[HANDOFF-DROP-GLUE.md](HANDOFF-DROP-GLUE.md).

## 3. Chuỗi A, phần sau (chưa đỏ vì chưa ai đo)

| # | Việc | Tài liệu |
|---|---|---|
| **A3** | `T*`/`T&`/`const T&` phải có **mã riêng** (hôm nay dùng chung `AAV`/`PAV` → hai overload link nhầm); `_ZTV`→`??_7`, slot dtor `??_G` | [ABI-SYMBOLS.md](ABI-SYMBOLS.md) §3 B3, §5; [ABI-VTABLE.md](ABI-VTABLE.md) §2 |
| **A4** | đa kế thừa đa hình: vptr phụ + adjustor thunk | [ABI-MAP.md](ABI-MAP.md) §2.2 |
| **A5** | **G9**: template specialization vào symbol bằng **chữ** (`mangle_args`) thay vì mã kiểu của ABI → `tmax<int64>` gọi vào `tmax<int32>`, hoặc không gặp C++ lúc link. **Fix rẻ nhất không cần làm đúng**: từ chối rõ khi chưa mangle được (R1–R5) | [TEMPLATE-MANGLING.md](TEMPLATE-MANGLING.md) §6.2 đặc tả, §6.3 tiêu chí nghiệm thu |

A1+A2 đóng ⇒ L0/L1 mở ⇒ đo chi phí gọi được ([NEXT-STEPS.md](NEXT-STEPS.md) §5 chuỗi M).

## 3b. Linux không phải "làm lại chuỗi A" — nó là chuỗi A **thứ hai**, chạy song song

Từ 2026-12-12 (D2 chốt lại) Linux là ABI thứ hai **song song** với Windows, không phải giai
đoạn sau. Nghĩa là: mỗi dòng A1/A2/A3 bên trên có **một dòng tương ứng** cho Itanium, và
đội có thể giao cho **hai người** chạy cùng lúc.

| Dòng | Trên Windows (MSVC) | Trên Linux (Itanium) | Đo bằng |
|---|---|---|---|
| A1 | `?take@@YA_JUU1@@@Z` | `_Z7take_U12U1` — `_Z` + **độ dài tên** + tên + mã kiểu | `python theory/abi_linux.py` |
| A2 | x64: `ptr`/`sret`; x86: `byval` | x64: ≤16 B trong thanh ghi (`i24`,`i40`,`<2 x float>`); x86: **luôn `sret`** | same, `--vtable` |
| A3 | vtable `??_7` + `??_G` | `_ZTV` có `[null, @_ZTI, D1, D0, …]` — **`_ZTI` bắt buộc** | same |

Bốn điều cần biết trước khi động vào mã, mỗi điều đã làm **tài liệu Iris sai một lần**:

1. **Struct by-value là TÊN, không phải bố cục.** `Big` → `3Big`. Nhánh `ps("H")` ở
   `emitter.vyn:2081-2084` không "sửa thành `llvm_type`" được — phải dựng tên đầy đủ.
2. **`long` là 8 byte trên Linux** (`l`), `long long` cũng 8 byte nhưng mã **`x`**. Hai mã
   cho cùng độ rộng: `int64` phải chọn một, không chọn ngầm.
3. **x86 Linux trả MỌI struct qua `sret`**, kể cả 1 byte — không có nhánh `EAX:EDX` như x86
   MSVC. Dùng chung mã cho hai ABI là sai ngay ở đây.
4. **`U3` (3 byte) đi `i24` trong thanh ghi trên Linux x64**, nhưng `ptr` trên MSVC x64. Một
   hàm phân loại "chung" sẽ sai im lặng ở đúng hình dạng này.

Đặc tả đầy đủ, có `file:dòng` và bảng `byval`/`sret` từng hình dạng:
[HANDOFF-G2-G4.md](HANDOFF-G2-G4.md) §5.7, [ABI-SYMBOLS.md](ABI-SYMBOLS.md) §4A,
[ABI-VTABLE.md](ABI-VTABLE.md) §4, [linux/TYPE-MAP.md](linux/TYPE-MAP.md).

**Đổi lại, Linux có một điểm dễ hơn Windows:** symbol **giống hệt nhau** ở x64 và x86 (17/17
đo được). Trên Windows, đổi target làm symbol đổi (`PEA` ↔ `PA`) nên một symbol sai lộ ra
ngay; trên Linux nó **không** lộ. Vì vậy fixture Linux phải so **cả chữ ký IR**, không chỉ
tên — nếu không, "link được" không có nghĩa là "gọi đúng".

## 3c. G9 — mangling template: **bảng vàng đã có**, không phải đi đo lại

G9 là nợ **S1** (link được nhưng gọi sai/hỏng lúc chạy). Tin tốt: Iris đã đo xong **toàn bộ**
bảng vàng, nên đây là dòng hiếm hoi đội **không phải đo lại từ đầu** — chỉ phải làm đúng, hoặc
**từ chối rõ** rồi làm đúng sau.

| Cần gì | Có ở đâu |
|---|---|
| Mã kiểu 12 kiểu builtin, **cả hai ABI** | [TEMPLATE-MANGLING.md](TEMPLATE-MANGLING.md) §2A — `theory/g9_type_codes.py` (12/12) |
| Symbol thật, 4 nền, thường + lồng nhau + non-type param | same §1, §3 — `theory/g9_mangling.py` (4/4) |
| Điều kiện **phải từ chối** (R1–R5) + tiêu chí nghiệm thu | same §6.2, §6.3 |
| ODR/COMDAT: hai TU cùng instantiate có lỗi link không | same §5 — `odr_msvc.py` (5/5), cả hai ABI đều **gộp**, không `LNK2005` |
| `clang` có thay `cl.exe` khi đo không | same §5.1 — **12/12** khớp, nên đo được cả trên CI Linux |

Ba điều **không đoán được**, phải tra bảng:

1. **MSVC bỏ qua `unsigned`**: `uint32` → `I`, chỉ `long` có dấu mới là `J`. Itanium thì **phân
   biệt** (`i` vs `j`).
2. **64 bit có tiền tố `_` ở MSVC** (`_J`, `_K`), **không** ở Itanium (`x`, `y`). Tự viết `"J"`
   cho `int64` ⇒ symbol **thiếu `_`** ⇒ sai im lặng.
3. **Itanium dùng `S0_`/`T0_` quy chiếu ngược**, không chép lại tham số. Chép lại thì symbol vẫn
   sai dù trông đúng.

**Đường rẻ nhất (mức M1)**: không cần mô hình mangle đầy đủ — chỉ cần **error** thay vì sinh symbol
sai khi gặp R1–R5 (struct/enum, template lồng, non-type param, variadic, kiểu "lạ"). Đặc tả và
tiêu chí nghiệm thu chạy được ở §6.2–§6.3 của tài liệu trên.

## 3d. Đợt đo 0.7.0 — 8 kiểu `std/` + `rt.__vyn_file` (đo xong, không phải "chưa có")

Đo bằng `theory/std8_layout.py` (**123/123**, Win64 = Linux, stage 1) ngày 2026-12-25; đối chiếu
STL thật (clang++/MSVC STL trên Windows, g++/libstdc++ trong WSL). Quyết định bitcast/thunk/tên
cho từng kiểu ở **[stdlib/STD8-ABI.md](stdlib/STD8-ABI.md)**; bug kèm `file:dòng` ở
**[stdlib/FINDINGS-v0.7.0.md](stdlib/FINDINGS-v0.7.0.md)**.

| # | Hiện tượng | Mức | `file:dòng` | Đề xuất |
|---|---|---|---|---|
| **S-F1** | `sizeof` phụ thuộc **thứ tự `import`**; struct có trường `Arena` bị tính **0 byte**: `import string;` → `sizeof(string)` = 24 (đúng 32); `import string; import arena;` → 24; `import arena; import string;` → 32; `struct Pre { Arena a; uint64 b; }` = 8 (đúng 16); `struct B { Arena a; }` = 0 (Win) / 1 (Linux) | **P0** | `selfhost/hir/hir_builder.vyn:505` (`ssize_[li] = 0`), `:2247`, `:2287-2300`, `:2312`, `:2774-2788`; `:4688` (gọi `layout_struct(i)` trong `build_structs()`, `i = 0..n-1` theo thứ tự đăng ký) | `struct_size` phải tính layout khi chưa có (ví dụ `ssize_ = -1` rồi gọi `layout_struct` nếu `< 0`), hoặc xếp layout theo DFS phụ thuộc; thêm test 4 ca `import` |
| **S-F2** | `slice<T>` instantiate hỏng: Win64 `--llvm` exit 1 `type mangling is out of scope for H6.2b` (vẫn ghi partial IR, không `define`); Linux exit 0 nhưng `declare` trùng `_ZN5sliceIiE10Ev` ×2 / `_ZN5sliceIiE10E2[]` ×2 → clang lỗi `invalid redefinition of function` | **P1** | `emitter.vyn:4464` (`vt_emit_spec_value :4455-4462`), `std/slice.vyn:21-23` | mở mangle template cho `slice`; khử `declare` trùng |

**Kết luận đã chốt cho 8 kiểu (không đổi mã Vyn):** giữ nguyên tên hiện có, tên **không** hứa
bitcast; **không** bitcast `string`/`vector<T>`/`hash_map`/`hash_set`/`optional`/`expected`/
`unique_ptr<T>` (chỉ `unique_ptr<T>` khớp layout 8 B nhưng C++ là nontrivial → hidden ref/`sret`);
`slice<T>` ↔ `std::span<T>` khớp layout 16 B cả hai nền nhưng **by-value chỉ Linux**; by-value
aggregate ngoài `slice` **chờ G4/A6** (cùng gốc L-F1/A6: IR Vyn phát `%struct.*` trần, không
`byval`/`sret`/`coerce`); `rt.__vyn_file` 8 B `{uint64 handle}` = `FILE*`, không export, chờ
Olympia quyết; `hash_map`/`hash_set` giữ tên riêng, **không hứa interop**. S11 (một đặc tả + thunk)
mâu thuẫn 0.7.0 — quyết định mở của dự án/Olympia. **Không đổi 45 khẳng định chặn của `verify.py`.**

## 4. Đừng đoán — Iris đã tự sai bốn lần

Khi viết tài liệu này, bốn giả định **suy ra từ đọc spec** đã bị phép đo bác bỏ
([stdlib/NONTRIVIAL-ELEM-ABI.md](stdlib/NONTRIVIAL-ELEM-ABI.md) §1). Cùng một loại lỗi, bốn
lần. Nên: **chạy compiler trước, viết tài liệu sau.** Nếu một câu trong tài liệu Iris mâu
thuẫn với output của `cl.exe`/`clang++`, output thắng — và báo lại để Iris sửa.

Và một ghi chú nằm trong **kho của bạn**: `MIR_NOTES.md:1092` đã lạc hậu — nó nói HIR builder
không inject dtor; đọc mã hôm nay thì `record_dtor_var` **có** đăng ký biến (chỉ đăng ký
theo dtor của chính kiểu, thiếu đệ quy field — đó là V2). Sửa dòng đó khi commit V2.

## 5. Nghiệm thu: một lệnh, không đọc tay

```
cd D:\project\vyn-iris
python theory/abi_fixtures.py            # chuoi A: 0/30 -> 30/30
python theory/vyn_lifetime_probe.py      # chuoi V: in CAP/OK/CHG cho tung lo hong
python verify.py                         # toan bo: 45 khang dinh + 2 dong INFO
python theory/doc_for_dev.py             # chinh trang nay: so lieu con khop? (F1-F3)
python theory/abi_linux.py               # Linux: mangling g++ vs clang++, vtable Itanium
python theory/std8_layout.py             # std/ 8 kieu + rt.__vyn_file: 123/123 (can IRIS_VYN = stage 1 0.7.0)
python theory/std8_layout.py --expect fixed   # ky vong sau khi sua S-F1: sf1:* = 32/32/32/32/16/16; 0.7.0 ra 117/123
```

`verify.py` **in `CHG`** khi một lỗ hổng vừa được vá (không chỉ in đỏ), nên bạn không cần
đọc toàn bộ tài liệu để biết mình có làm sai lệch cái gì không. Nếu nó in `CAN SUA TAI LIEU`
thì tài liệu Iris đã lạc hậu và cần cập nhật — báo lại, đừng tự sửa `docs/`.

Đặt `IRIS_VYN`, `IRIS_CLANG`, `IRIS_VCVARS_X64|X86`, `IRIS_WSL_DISTRO` nếu đường dẫn/tên
distro khác mặc định. Không cần WSL nếu bạn đang ở trên Linux: script tự chọn đường.
