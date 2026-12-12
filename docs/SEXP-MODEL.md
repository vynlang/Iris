# Sexp — trình biên dịch mẫu bằng Python để thử nghiệm mô hình lỗi

> **Đây không phải backend của Vyn.** Nó là một trình biên dịch **nhỏ** (lexer → parser → codegen)
> đọc một ngôn ngữ kiểu Vyn, rồi hạ **cùng một chương trình** xuống năm mô hình lỗi khác nhau, để
> đo cái giá của từng mô hình trên **cùng một mã nguồn**. Mục đích: biến câu "nên làm `try` hay
> chuyển `std::expected` sang `sexpected`" từ tranh luận thành số đo.
>
> Chạy: `python theory/sexp_compiler.py` → **6/6** kiểm tra, claim `sexp` trong [VERIFY.md](VERIFY.md).
> Số dưới đây đo trên Windows (clang++ 21, MSVC target) và Linux (clang++ 21, Itanium).

## 1. Nó biên dịch cái gì

Ngôn ngữ nhỏ, đủ để có chuỗi gọi và một điểm lỗi:

```
fn leaf(int x) -> int { if (x < 0) { fail 7; } return x; }
fn mid(int x) -> int  { auto v = try leaf(x); return v + 1; }
fn top(int x) -> int  { auto v = try mid(x);  return v; }
fn run(int x) -> int  { auto v = try top(x);  return v; }
```

`try` ở đây là **cùng một cú pháp** ở mọi backend; chỉ cách hạ nó là khác. Đó là điểm của thí
nghiệm: người viết không đổi, chỉ mô hình đổi.

## 2. Năm mô hình được sinh ra

| Backend | `try e` hạ thành | Lỗi đi bằng | `run` (root) |
|---|---|---|---|
| `direct` | gọi thẳng | không có kênh lỗi | trả `int` — **sàn** |
| `eh_outer` | gọi thẳng | `throw Err` | **không** bắt trong `run`; harness bắt ngoài vòng |
| `eh` | gọi thẳng | `throw Err` | `try { … } catch (Err)` **trong mỗi lời gọi** |
| `expected` | gọi, kiểm `err`, `return` sớm | `Sex{value, err}` | `int`, unwrap |
| `shim` | như `expected`, nhưng `leaf` là C++ trả `std::expected<int,int>`, **shim `extern "C"` chuyển sang `Sex`** | `Sex` | `int`, unwrap |

`eh_outer` là mô hình "EH zero-cost" đúng nghĩa: `catch` đặt **ngoài** vòng nóng. `eh` là mô hình
"`try`/`catch` tại từng lời gọi" — đắt hơn, và cho biết **đặt catch ở đâu** quan trọng bao nhiêu.

## 3. Cách đo

- clang++ `-O2`, mọi hàm `__attribute__((noinline))`.
- Mỗi phép: 500.000 lời gọi × 7 lần, lấy **min**; trừ vòng rỗng cùng số vòng.
- Đọc `x` qua `volatile` mỗi vòng để compiler không hoist lời gọi ra khỏi vòng.
- Đơn vị: **ns/lời gọi** (chuỗi 3 tầng `run → top → mid → leaf`), không phải chu kỳ — máy này
  không phải phòng đo, xem giới hạn §5.
- Harness và mã sinh ra nằm trong `theory/sexp_compiler.py` (`HARNESS`); `--keep` giữ lại file.

## 4. Kết quả

### 4.1 Windows x64 (MSVC target, SEH)

| Mô hình | Thành công | Lỗi | Tỉ lệ |
|---|---|---|---|
| `direct` | **4.19 ns** | — | 1.00× |
| `eh_outer` | 4.98 ns | — | 1.19× |
| `eh` (catch mỗi lời gọi) | 5.56 ns | **3.693 ns** | 1.32× |
| `expected` | 7.48 ns | 6.96 ns | 1.78× |
| `shim` (qua `std::expected` → `Sex`) | 9.27 ns | 7.48 ns | **2.21×** |

### 4.2 Linux x86_64 (Itanium, DWARF)

| Mô hình | Thành công | Lỗi | Tỉ lệ |
|---|---|---|---|
| `direct` | **3.29 ns** | — | 1.00× |
| `eh_outer` | 2.08 ns | — | 0.63× (nhiễu/ICF — xem §5) |
| `eh` | 3.18 ns | **2.456 ns** | 0.97× |
| `expected` | 4.55 ns | 4.39 ns | 1.38× |
| `shim` | 6.39 ns | 6.10 ns | **1.94×** |

### 4.3 Đọc số

1. **EH gần như miễn phí trên đường không ném — nếu `catch` nằm ngoài vòng nóng.** `eh_outer`
   chênh `direct` trong khoảng nhiễu. Đó là mô hình zero-cost thật.
2. **Đặt `try`/`catch` ở từng lời gọi thì không miễn phí**: `eh` hơn `eh_outer` ~0.6 ns/lời gọi
   (Windows) / ~1.1 ns (Linux). Đây là cái giá của việc bắt lỗi *tại chỗ*, không phải của EH nói
   chung.
3. **`throw` đắt gấp ~400–700 lần một lời gọi**: 3.7 µs (SEH) / 2.5 µs (Itanium). Đúng như mọi
   phép đo exception khác.
4. **`expected`/`shim` trả tiền trên **mọi** lời gọi, không chỉ khi lỗi.** `expected` +1.1 ns mỗi
   tầng; `shim` thêm một lời gọi + một phép chuyển `std::expected` → `Sex`: +1.4 ns mỗi tầng.
   Trên chuỗi 3 tầng, đó là **1.8×–2.2×**.
5. **Điểm hoà vốn theo tỉ lệ lỗi `p* ≈ 0.12–0.18%`.** Dưới ngưỡng đó, EH rẻ hơn **về chu kỳ**;
   trên ngưỡng đó, `expected` rẻ hơn. Công thức: `p* = (C_expected − C_eh) / ((C_expected − C_eh)
   + (C_throw − C_expected_err))`.

## 5. Giới hạn — phải đọc trước khi trích số

- **Đây là C++, không phải Vyn.** EH được mô phỏng bằng exception C++; `Sex` là struct 2 từ, không
  chắc là bố cục `sexpected<T,E>` cuối cùng. Số là **bậc độ lớn**, không phải hợp đồng.
- **Chuỗi 3 tầng, payload `int`.** Với `T` lớn hơn (32 B), chi phí copy của `expected` tăng; với
  chuỗi dài hơn, "thuế theo tầng" của `expected` tăng tuyến tính, còn EH chỉ trả ở điểm `catch`.
  Đây là biến quan trọng nhất chưa đo.
- **Máy không phải phòng đo** (không ghim nhân, không tắt turbo): **cùng một binary** chạy lại
  có thể lệch 30–50%; đã thấy `eh_outer` lúc 4.98 ns, lúc 2.08 ns, lúc thấp hơn cả `direct`.
  Vì vậy chỉ nên đọc **bậc độ lớn** và **tỉ lệ**, và chỉ khi chênh > 20%.
- **Đã thử `--depth`** (1, 3, 8, 16 tầng): xu hướng đúng là thuế `expected`/`shim` tăng theo tầng
  còn EH ngoài vòng gần như đứng yên, nhưng nhiễu lớn hơn hiệu ứng ở depth ≤ 16, nên **không**
  công bố bảng scaling ở đây. Script có `--depth N` để tự đo trên máy khác.
- **`noinline` + vòng `volatile`** là cần thiết để không bị hoist, nhưng bản thân vòng đo đã tốn
  ~1.7 ns/lời gọi; đã trừ bằng vòng rỗng, nhưng không trừ được nhiễu.
- **Không đo code size** (bảng unwind/LSDA) — đó là cái giá thứ hai của EH, và chưa có trong bảng.

## 5.1 Một cập nhật: conversion ở shim có thể biến mất

`EXPECTED-ABI.md` đo được rằng `std::optional<int>` và `std::expected<int,int>` của MSVC STL và
libstdc++ **khớp nhau từng byte**. Với `T`/`E` trivial, `Sex` có thể **bitcast** thay vì chuyển —
nghĩa là mô hình `shim` ở §4 mất phần conversion (~2 ns trên chuỗi 3 tầng), nhưng **giữ** thuế
kiểm tag ở mỗi tầng. Vì vậy bảng §4 là **cận trên** cho chi phí biên, không phải chi phí cuối.

## 6. Kết luận cho thiết kế

1. **"Không triển khai EH" không miễn phí — nhưng cái giá không phải "+1.7…+2.2 chu kỳ cho shim".**
   Đó là giá của **một** lời gọi shim đo ở `ABI-CALL-COST.md` §6. Khi `expected` đi qua nhiều tầng,
   giá là **thuế theo tầng**: +1.1…1.4 ns/tầng ở đây, tức 1.8–2.2× trên chuỗi 3 tầng.
2. **EH chỉ thắng về chu kỳ khi lỗi hiếm** (`p < ~0.15%`). Nếu API của Vyn ném thường xuyên hơn
   thế, `expected` rẻ hơn — nhưng khi đó đã có vấn đề thiết kế API, không phải vấn đề ABI.
3. **Vì vậy quyết định vẫn đứng, nhưng lý do phải đổi**: không phải "expected rẻ hơn", mà là
   **"expected rẻ hơn *ở tỉ lệ lỗi mà Vyn quan tâm*, và không đòi runtime/borrow-soundness"**.
   Nếu một ngày đo được API lỗi dày, đó là lúc mở lại [ERROR-MODEL.md](ERROR-MODEL.md) §6 lớp 3 —
   bằng số, không bằng cảm giác.
4. **Giảm thuế theo tầng là việc có thể làm mà không cần EH**: trả `sexpected` trong **thanh ghi**
   (2 từ), hoặc tách kênh lỗi (trả `T` + một thanh ghi `err`), hoặc để `try` là **branch trên cờ**
   thay vì struct. Đây là hướng tối ưu *trước khi* cân nhắc EH, và nó đo được bằng chính harness
   này (thay `Sex` bằng các biến thể bố cục).
5. **Nếu phải chọn hôm nay: bỏ unwinding, giữ `try` như toán tử lan truyền + `switch`, shim
   `catch(...)` chỉ ở biên.** Không phải vì expected nhanh hơn — số đo nói ngược lại khi lỗi thưa —
   mà vì (i) hai cái giá quyết định (borrow soundness, runtime/code size) không nằm trong bảng ns,
   (ii) bỏ EH bây giờ dễ hơn thêm EH sau này, (iii) thuế theo tầng hiện tại là của **cách hạ naïve**,
   chưa phải của ý tưởng. Cổng mở lại: đo `p` (lỗi/lời gọi fallible) trên workload thật; nếu
   `p > p*` **và** tối ưu lan truyền không xuống được dưới ~0.5 ns/tầng, mở lại lớp 3 của
   [ERROR-MODEL.md](ERROR-MODEL.md) §6.
6. **Độ ổn định của kết luận này: thấp–trung bình.** Đây là kết luận *tạm chốt* cho Vyn 0.6, có
   thể bị làm lại khi ngôn ngữ phát triển — xem [ERROR-MODEL.md](ERROR-MODEL.md) §9. Số đo trong
   tài liệu này là **đầu vào** của lần làm lại đó, không phải câu trả lời cuối.

## 7. Tái lập

```
python theory/sexp_compiler.py            # Windows: MSVC target
python theory/sexp_compiler.py --keep     # giữ file C++ sinh ra để đọc
python theory/sexp_compiler.py --depth 8  # chuỗi 8 tầng (mặc định 3)
wsl -d Debian -- bash -lc "cd /mnt/d/project/vyn-iris && python3 theory/sexp_compiler.py"
```

Mã sinh ra là C++17/23 thường — đọc được, sửa được, và **không** phải đặc tả Vyn. Nếu số ở đây
khác số trong tài liệu, nghi ngờ tài liệu trước.
