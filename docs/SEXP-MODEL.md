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

Đo bằng harness hiện tại: **min của 5 lượt × 3 vòng trong** cho mỗi mô hình, sau khi đã khởi động
tất cả mô hình và đo baseline (§5.2). Ba lần chạy độc lập, lấy lần thứ nhất làm đại diện:

| Mô hình | Thành công | Lỗi | Tỉ lệ | Ba lần chạy (thành công) |
|---|---|---|---|---|
| `direct` | **4.01 ns** | — | 1.00× | 4.01 / 3.51 / 5.28 |
| `eh_outer` | 4.10 ns | — | 1.02× | 4.10 / 5.93 / 4.78 |
| `eh` (catch mỗi lời gọi) | 5.70 ns | **4.02 µs** | 1.42× | 5.70 / 5.14 / 6.89 |
| `expected` | 6.68 ns | 6.84 ns | 1.67× | 6.68 / 10.02 / 5.89 |
| `shim` (qua `std::expected` → `Sex`) | 7.88 ns | 9.60 ns | **1.96×** | 7.88 / 10.16 / 8.17 |

### 4.2 Linux x86_64 (Itanium, DWARF)

| Mô hình | Thành công | Lỗi | Tỉ lệ | Hai lần chạy (thành công) |
|---|---|---|---|---|
| `direct` | **3.09 ns** | — | 1.00× | 3.09 / 4.08 |
| `eh_outer` | 3.52 ns | — | 1.14× | 3.52 / 2.71 |
| `eh` | 3.85 ns | **2.83 µs** | 1.25× | 3.85 / 3.92 |
| `expected` | 4.02 ns | 4.36 ns | 1.30× | 4.02 / 4.11 |
| `shim` | 4.53 ns | 6.48 ns | **1.47×** | 4.53 / 5.07 |

### 4.3 Đọc số

1. **EH gần như miễn phí trên đường không ném — nếu `catch` nằm ngoài vòng nóng.** `eh_outer`
   chênh `direct` trong khoảng nhiễu. Đó là mô hình zero-cost thật.
2. **Đặt `try`/`catch` ở từng lời gọi thì không miễn phí**: `eh` hơn `eh_outer` ~1.6 ns/lời gọi
   (Windows, SEH) / ~0.3 ns (Linux, Itanium). Đây là cái giá của việc bắt lỗi *tại chỗ*, không
   phải của EH nói chung — và nó cũng nằm sát ngưỡng nhiễu, nên đọc là "có tốn", không đọc là "tốn
   đúng 1.6 ns".
3. **`throw` đắt gấp ~700–1000 lần một lời gọi**: 4.0 µs (SEH) / 2.8 µs (Itanium). Đúng như mọi
   phép đo exception khác — và đây là khẳng định **duy nhất** trong tài liệu có biên đủ lớn để kiểm
   trên máy nhiễu (§5).
4. **`expected`/`shim` trả tiền trên **mọi** lời gọi, không chỉ khi lỗi.** `expected` +0.9 ns mỗi
   tầng; `shim` thêm một lời gọi + một phép chuyển `std::expected` → `Sex`: +1.3 ns mỗi tầng.
   Trên chuỗi 3 tầng, đó là **1.7×–2.0×**.
5. **Điểm hoà vốn theo tỉ lệ lỗi `p* ≈ 0.04–0.07%`** (Windows 0.064%, Linux 0.036% với bảng §4).
   Dưới ngưỡng đó, EH rẻ hơn **về chu kỳ**; trên ngưỡng đó, `expected` rẻ hơn. Công thức:
   `p* = (C_expected − C_eh_outer) / ((C_expected − C_eh_outer) + (C_throw − C_expected_err))`.
   Vì `throw` đắt ~4 µs, mẫu số gần như chỉ là `C_throw`, nên `p*` tỉ lệ nghịch với giá một lần
   ném — chứ không phụ thuộc nhiều vào việc `expected` có nhanh hay không. **Đây là lý do `p*` nhỏ
   không phải bằng chứng `expected` rẻ**: nó chỉ nói "ném lỗi thì rất đắt", điều ai cũng biết.

## 5. Giới hạn — phải đọc trước khi trích số

- **Đây là C++, không phải Vyn.** EH được mô phỏng bằng exception C++; `Sex` là struct 2 từ, không
  chắc là bố cục `sexpected<T,E>` cuối cùng. Số là **bậc độ lớn**, không phải hợp đồng.
- **Chuỗi 3 tầng, payload `int`.** Với `T` lớn hơn (32 B), chi phí copy của `expected` tăng; với
  chuỗi dài hơn, "thuế theo tầng" của `expected` tăng tuyến tính, còn EH chỉ trả ở điểm `catch`.
  Đây là biến quan trọng nhất chưa đo.
- **Máy không phải phòng đo** (không ghim nhân, không tắt turbo): **cùng một binary** chạy lại
  có thể lệch 30–50%; đã thấy `eh_outer` lúc 4.98 ns, lúc 2.08 ns, lúc thấp hơn cả `direct`.
  Vì vậy chỉ nên đọc **bậc độ lớn** và **tỉ lệ**, và chỉ khi chênh > 20%.
- **Nguồn nhiễu gốc là xung nhịp, và nó lớn hơn ta tưởng: ~4×.** Cùng một binary, cùng một phép
  đo, `direct` đã ra 0.81 ns và 4.40 ns ở hai lần chạy — tức 0.3 ns/tầng và 1.5 ns/tầng cho cùng
  ba lời gọi `noinline`. Không có tối ưu nào giải thích được khoảng đó; chỉ có tần số CPU thay đổi.
  Hệ quả: **mọi khẳng định so sánh hai mô hình phải có biên ≥ 20× mới kiểm được trên máy này.**
  Chênh lệch `shim` so với `direct` (~5%) **nằm dưới** ngưỡng đó — nó là số *đo được* nhưng **không**
  là khẳng định *kiểm được*, và script không khẳng định nó.
- **Vì vậy bộ kiểm của harness chỉ còn những khẳng định biên lớn**: `S1` dải hợp lý cho `direct`;
  `S2` lỗi-trả-hộp tốn ngang thành công; `S3`/`S3b` ném lỗi đắt hơn ≥20×; `S4` catch ngoài vòng
  ≤2× mỗi-lời-gọi (ban đầu để 1.3×, đã phải nới vì nhiễu phá); `S5` `p* < 0.5%`. Các so sánh 5% (`shim` vs `direct`) in ra nhưng không chấm.
  Đây là chỗ dễ tự lừa nhất: một script chấm đúng 100% trên máy nhiễu 4× **không** làm số liệu đúng hơn.

### 5.2 Cách đo đã đổi để giảm nhiễu (và giới hạn của nó)

Ba thay đổi trong `theory/sexp_compiler.py`, giữ lại để lần sau khỏi lặp lại sai lầm:

1. **Khởi động tất cả mô hình trước khi đo** — lần đo đầu tiên luôn "nguội" và làm mô hình đo
   trước bị phạt; trước đây `direct` bị đúng lỗi này.
2. **Đo baseline sau khi khởi động, lấy min nhiều lượt** — nếu đo vòng rỗng trước, phép trừ cho ra
   số vô nghĩa (đã có lần `eh` ra 0.07 ns/lời gọi, không thể).
   **Và baseline chỉ được trừ khi nó thật sự nhỏ hơn mọi số đo.** Trên WSL `empty_loop` đo ra
   **1.5–1.8 ns** còn `direct` đo ra **1.2–1.4 ns** — vòng rỗng bị tối ưu thành một phép tăng biến
   đếm, còn `run` thì có việc thật, nên phép trừ cho ra **`direct = −0.33 ns/lưới`**. Số âm đó
   vô nghĩa nhưng `S1` vẫn chấm DAT (vì `−0.33 < 4.0`), và `S4` đảo theo lần chạy — một khẳng
   định đỏ/xanh ngẫu nhiên. Nay: nếu `baseline ≥ min(job)` thì in `WARN`, **không trừ**, và `S1`
   đòi `direct > 0`. Đã kiểm 6/6 lần xanh trên WSL sau khi sửa.
3. **Đo từng mô hình 9 lượt, lấy min** — nhiễu xung nhịp chỉ làm **chậm** đi, nên min là ước lượng
   đúng; trung bình thì không.

Giới hạn còn lại: ba cách trên khử được nhiễu *ngẫu nhiên*, **không** khử được nhiễu *hệ thống*
theo tần số. Muốn hết phải ghim xung nhịp (`powercfg`), ghim nhân (`start /affinity`), hoặc đo bằng
số chu kỳ `rdtsc` có hiệu chỉnh — chưa làm, và cũng không cần cho kết luận §6.
- **Đã thử `--depth`** (1, 3, 8, 16 tầng): xu hướng đúng là thuế `expected`/`shim` tăng theo tầng
  còn EH ngoài vòng gần như đứng yên, nhưng nhiễu lớn hơn hiệu ứng ở depth ≤ 16, nên **không**
  công bố bảng scaling ở đây. Script có `--depth N` để tự đo trên máy khác.
- **`noinline` + vòng `volatile`** là cần thiết để không bị hoist, nhưng bản thân vòng đo đã tốn
  ~1.7 ns/lời gọi; đã trừ bằng vòng rỗng, nhưng không trừ được nhiễu.
- **Không đo code size** (bảng unwind/LSDA) — đó là cái giá thứ hai của EH, và chưa có trong bảng.

## 5.1 Một cập nhật: conversion ở shim có thể biến mất

> Tên `sexpected`/`Sex` trong tài liệu này là **tên nháp của bài đo**; tên chính thức của kiểu
> trong Vyn là `expected<T,E>` ([EXPECTED-ABI.md](EXPECTED-ABI.md) §0, mục 5).

`EXPECTED-ABI.md` đo được rằng `std::optional<int>` và `std::expected<int,int>` của MSVC STL và
libstdc++ **khớp nhau từng byte**. Với `T`/`E` trivial, `Sex` có thể **bitcast** thay vì chuyển —
nghĩa là mô hình `shim` ở §4 mất phần conversion (~2 ns trên chuỗi 3 tầng), nhưng **giữ** thuế
kiểm tag ở mỗi tầng. Vì vậy bảng §4 là **cận trên** cho chi phí biên, không phải chi phí cuối.

## 6. Kết luận cho thiết kế

1. **"Không triển khai EH" không miễn phí — nhưng cái giá không phải "+1.7…+2.2 chu kỳ cho shim".**
   Đó là giá của **một** lời gọi shim đo ở `ABI-CALL-COST.md` §6. Khi `expected` đi qua nhiều tầng,
   giá là **thuế theo tầng**: +1.1…1.4 ns/tầng ở đây, tức 1.8–2.2× trên chuỗi 3 tầng.
2. **EH chỉ thắng về chu kỳ khi lỗi hiếm** (`p < ~0.07%`). Nếu API của Vyn ném thường xuyên hơn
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
