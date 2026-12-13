# Chính sách exception ở biên Vyn ↔ C++

> **Ngắn:** Vyn **không có** exception, và đó là quyết định **có lý do** của ngôn ngữ — không
> phải bỏ quên. Nhưng "bỏ" ở tầng ngôn ngữ **không** làm câu hỏi biến mất ở tầng ABI: khi C++
> ném, chuyện gì xảy ra với **khung Vyn** và với **drop glue** của nó? Tài liệu này đo câu đó,
> rồi chốt **một** chính sách ở biên.
>
> Số đo: `python theory/exception_boundary.py` — **6/6** kiểm tra, claim `exception` trong
> [VERIFY.md](VERIFY.md). Chạy được trên cả Windows (MSVC target) và Linux (Itanium).

## 1. Vyn đã quyết gì, và vì sao

`spec/dropped.md` §2.3 của Vyn loại `try`/`catch`/`throw`, với ba lý do — trích nguyên ý:

1. **Unwinding cần runtime**: bảng landing-pad và personality routine; Vyn không có runtime ngoài
   `std/rt.vyn`.
2. **`throw` đi xuyên khung mà compiler không thấy**, nên borrow/lifetime đã chứng minh trước đó
   có thể sai ngay tại điểm `catch`.
3. **Lỗi phải hiện trong chữ ký hàm**; `expected<T, E>` làm được điều đó, `throw` thì không.

Thay thế: `expected<T, E>`, `optional<T>`, mã lỗi + `switch`.

Iris **không mở lại** quyết định này. Việc của Iris là **hệ quả ABI**: một khi Vyn không có bảng
unwind cho cleanup, thì "C++ ném" là chuyện của C++, nhưng cái giá rơi vào **drop glue của Vyn**.

## 2. Đo: bốn biến thể, và cái giá thật

Cùng một chương trình: C++ `throw 7` từ một hàm `extern "C"`, đi qua một khung "kiểu Vyn", rồi
được `catch` ở `main`. Bốn khung khác nhau ở **có bảng unwind hay không** và **có landing pad
hay không**.

### 2.1 Linux / Itanium (DWARF)

| Biến thể | CFI (`.eh_frame`) | Landing pad | Kết quả đo | Nghĩa |
|---|---|---|---|---|
| `plain` | **không** (`-fno-asynchronous-unwind-tables -fno-unwind-tables`) | không | `exit -6`, `terminate called after throwing an instance of 'int'` | thiếu CFI ⇒ unwinder **không đi qua được** khung; `std::terminate` |
| `cfi` | **có** | không | `caught 11` | **Không có landing pad vẫn cho exception đi xuyên** — miễn là có CFI |
| `dtor_noeh` | có | không (vì `-fno-exceptions`) | `caught 12`, **không có dòng `dtor`** | **drop glue bị bỏ qua**: local của khung không được huỷ ⇒ rò rỉ |
| `dtor_eh` | có | **có** | `dtor 13` rồi `caught 13` | chỉ khi có bảng EH thì cleanup mới chạy |

Dòng 2 và 3 là câu trả lời cho "bỏ exception thì mất gì": **không mất khả năng đi xuyên** — mất
**khả năng dọn dẹp**. Một khung Vyn có `rc_ptr`, `string`, `vector` cục bộ mà bị C++ ném xuyên
qua sẽ **không chạy drop glue**, im lặng.

### 2.2 Windows / MSVC target (x64 COFF)

| Biến thể | Kết quả đo |
|---|---|
| `plain` (kể cả `-fno-asynchronous-unwind-tables -fno-unwind-tables`) | `caught 10` |
| `cfi` | `caught 11` |
| `dtor_noeh` | `caught 12`, **không có `dtor`** |
| `dtor_eh` | `dtor 13` rồi `caught 13` |

Khác biệt quan trọng: trên **Win64 không tắt được bảng unwind**. `.pdata` là bắt buộc cho mọi hàm
x64, nên `-fno-*-unwind-tables` không bỏ nó đi. Nghĩa là trên Windows **không có "bức tường không
CFI"** để dựng: exception của C++ **luôn** đi xuyên được khung Vyn, và **luôn** bỏ qua drop glue
nếu Vyn không có bảng cleanup. Đây không phải trường hợp hiếm — là mặc định.

### 2.3 Bề mặt std thực sự `noexcept` (nếu cấm ném tuyệt đối)

21 phép thường dùng, hỏi `noexcept(expr)` — [theory/exception_boundary.py](../theory/exception_boundary.py):

| Nền | `noexcept` | Ghi chú |
|---|---|---|
| MSVC STL (clang++ 21) | **11/21** | `map::size()` **không** noexcept |
| libstdc++ (g++ 12) | **12/21** | `map::size()` noexcept |

**Chín** phép không noexcept ở **cả hai**: `vector::reserve`, `vector::push_back`,
`vector::at`, `string::substr`, `string::append`, `string::at`, `make_unique`, `optional::value`,
`map::insert` — cộng `map::size`, chỉ noexcept trên libstdc++. Đây đúng là nửa bề mặt mà người ta
dùng hằng ngày. Nếu chính sách
là "chỉ gọi hàm `noexcept`", thì **một nửa API phổ biến phải đi qua shim** — không phải "vài chỗ
đặc biệt".

### 2.4 Hình dạng IR

| Nền | Hàm chỉ gọi | Hàm có `try/catch` |
|---|---|---|
| Itanium | `call`, không `personality` | `invoke` + `landingpad` + `personality = @__gxx_personality_v0` |
| MSVC | `call`, không personality | `invoke` + `catchswitch`/`catchpad` + `personality = @__CxxFrameHandler3` |

`uwtable` có trên **cả bốn** hàm ở Itanium — kể cả hàm không hề `try/catch`. Đó là bằng chứng
rằng "có bảng unwind" và "có xử lý exception" là **hai** quyết định khác nhau.

## 3. Ba lựa chọn ở biên, và giá của từng cái

| | Cơ chế | Khung Vyn có landing pad? | Giá | Hệ quả |
|---|---|---|---|---|
| **A. Barrier** (khuyến nghị) | Mọi lời gọi Vyn→C++ **có thể ném** đi qua shim `catch (...)`; Vyn không bao giờ unwind | không | 1 lời gọi shim cho API có thể ném (~nửa bề mặt std, §2.3) | C++ ném ⇒ dừng ở biên với thông báo, hoặc chuyển thành `expected`; drop glue Vyn **không** bị bỏ qua |
| **B. Full EH** | Personality + cleanup landing pad cho mọi local có drop glue | **có** | Bảng cleanup mỗi hàm + runtime EH; borrow check phải xét điểm `catch` | C++ ném xuyên Vyn chạy **đúng** destructor; nhưng mở lại đúng ba lý do Vyn đã loại (§1) |
| **C. Không làm gì** | Tuyên bố "C++ không được ném xuyên Vyn" | không | 0 | **Không thực thi được**: `noexcept` không có trong symbol, và C++ có thể ném từ bất kỳ đâu. Kết quả đo ở §2.1/§2.2: rò rỉ im lặng |

Vì sao C không thực thi được: `noexcept` **không** được mã hoá trong mangling (cả Itanium lẫn
MSVC), nên linker không bắt được lệch. Nó chỉ có thể là ràng buộc ở **front-end** — tức Vyn phải
biết khai báo nào là `noexcept`, và từ chối phần còn lại, hoặc sinh shim.

## 4. Chốt đề nghị

1. **Barrier ở biên (A).** Shim `catch (...)` là nơi **duy nhất** có landing pad. Vyn frame
   không bao giờ là điểm `catch`.
2. **`noexcept` là ràng buộc của kiểu import, không phải lời khuyên.** Hàm C++ không `noexcept`
   chỉ được gọi qua shim; front-end từ chối lời gọi trực tiếp. Không thể kiểm bằng symbol (§3).
3. **Luôn phát CFI**, kể cả khi không có EH: `.eh_frame` (Itanium), `.pdata`/`.xdata` (Win64).
   Cần cho backtrace, profiler, sanitizer — và để lỗi "unwinder không thấy khung" không xảy ra.
   Đo được: §2.4 cho thấy `uwtable` độc lập với `personality`.
4. **Không dùng `nounwind` như hàng rào.** `nounwind` là **lời hứa** với optimizer, không phải
   barrier runtime; C++ ném xuyên qua là UB. Hàng rào thật là landing pad trong shim.
5. **Callback cũng qua shim.** Con trỏ hàm C++ được Vyn gọi (kể cả callback của `function<Sig>`)
   cũng phải là `noexcept` hoặc được bọc; không có "callback ném xuyên Vyn".
6. **`extern "C"` (D4) miễn nhiễm theo định nghĩa**: C không ném. Rủi ro chỉ nằm ở ABI C++ danh
   nghĩa — tức phần "zero-FFI" mà Iris đang đo.

> **Độ ổn định: thấp–trung bình.** Sáu điểm trên là chính sách **tạm chốt** cho Vyn 0.6, không
> phải hiến chương. Chúng dựa vào ba giả định có thể đổi: chưa có runtime unwind; borrow check chưa
> mô hình hoá `catch`; chưa đo tỉ lệ lỗi thật. Khi một trong ba đổi, mở lại
> [ERROR-MODEL.md](ERROR-MODEL.md) §9 và **làm lại quyết định**, kèm số đo mới — đừng chỉ thêm
> ngoại lệ.

## 5. Phải đo tiếp

| Việc | Vì sao | Đo bằng |
|---|---|---|
| Giá của shim | 1 lời gọi + `invoke` không được giấu vào "zero-FFI" | mở rộng `theory/call_cost.py` (chuỗi M). **Đã có bậc độ lớn**: shim rỗng +1.7…+2.2 chu kỳ (`ABI-CALL-COST.md` §6); mô hình 3 tầng cho thấy `expected`/shim còn cộng ~0.9–1.4 ns **mỗi tầng** — xem `SEXP-MODEL.md` |
| Kích thước CFI | nếu `.eh_frame`/`.pdata` tốn byte thì phải biết tốn bao nhiêu | `readelf --debug-dump=frames` (Linux), `dumpbin /unwindinfo` (Win) |
| `std::bad_alloc` | `catch (...)` gộp mọi loại; `new` trong std ném `bad_alloc` — có cần bắt riêng? | quyết định thiết kế, chưa đo |
| Chính sách khi shim bắt được | abort có thông báo, hay trả `expected<T, E>`? | quyết định ngôn ngữ, không phải ABI |

## 6. Ba câu **không** được nói

- **"Vyn không có exception nên không cần bàn."** Sai: §2 đo được hậu quả cụ thể — drop glue bị
  bỏ qua, và trên Win64 không có cách tắt đường đi xuyên.
- **"Thêm `nounwind` là xong."** Sai: `nounwind` không chặn unwinding; nó chỉ cho optimizer biết
  được phép giả định không có. Vi phạm là UB, không phải lỗi link.
- **"C++ không được ném xuyên Vyn" là đủ.** Sai: không có cơ chế nào thực thi câu đó nếu không có
  shim hoặc bảng cleanup; đo ở §2 cho thấy nó *vẫn* xuyên, và *vẫn* bỏ qua drop glue.
