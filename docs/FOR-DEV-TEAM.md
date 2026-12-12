# Việc của đội `ivyc` — những gì Iris đo được và Vyn chưa làm

> **Dành cho:** đội phát triển `ivyc`.
> **Trả lời một câu:** *Iris đo ra cái gì đang hỏng trong Vyn, ở dòng nào, và sửa xong thì đo lại bằng lệnh gì?*
>
> Trang này **không** giải thích ABI. Nó chỉ liệt kê **việc phải sửa**. Mỗi dòng có
> `file:dòng`, có lệnh đo lại, và có tài liệu đặc tả nếu cần đọc chi tiết.
>
> Hiện trạng đo ngày 2026-12-12, Vyn `0.6.0` (`dec8e07`), `cl.exe 19.51.36248`, x64 + x86.
> Hàng nào cũng **tái sinh được** bằng lệnh trong cột cuối — không có con số nào ở đây là
> chép miệng.

## 0. Hôm nay Iris đỏ ở đâu

| Lệnh | Kết quả hôm nay | Đường tới xanh |
|---|---|---|
| `python theory/abi_fixtures.py` (từ `D:\project\vyn-iris`) | 🔴 `0/30 dong dat` | **A1+A2** bên dưới |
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

A1+A2 đóng ⇒ L0/L1 mở ⇒ đo chi phí gọi được ([NEXT-STEPS.md](NEXT-STEPS.md) §5 chuỗi M).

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
python verify.py                         # toan bo: 10 khang dinh + 2 dong INFO
```

`verify.py` **in `CHG`** khi một lỗ hổng vừa được vá (không chỉ in đỏ), nên bạn không cần
đọc toàn bộ tài liệu để biết mình có làm sai lệch cái gì không. Nếu nó in `CAN SUA TAI LIEU`
thì tài liệu Iris đã lạc hậu và cần cập nhật — báo lại, đừng tự sửa `docs/`.

Đặt `IRIS_VYN`, `IRIS_CLANG`, `IRIS_VCVARS_X64|X86` nếu đường dẫn khác mặc định.
