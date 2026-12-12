# Mô hình lỗi: có nên triển khai `try` / `catch` / `throw`?

> **Trả lời ngắn.** Không triển khai **unwinding của Vyn** là **hợp lý** — nhưng chỉ khi triển
> khai **ba thứ thay thế**: lỗi là giá trị có trong chữ ký, **shim `catch(...)` ở biên**, và CFI
> luôn phát. "Không triển khai" mà chỉ *tuyên bố* thì **không** hợp lý: đã đo được rò rỉ im lặng
> ([EXCEPTION-POLICY.md](EXCEPTION-POLICY.md) §2).
>
> Còn nếu muốn cú pháp quen như C++ thì hướng đúng **không phải** `catch` ẩn, mà là **`try` như
> toán tử lan truyền** + dispatch tường minh (`switch`/`match`) — tức "switch case" mà bạn nói.
> Tài liệu này so bốn giá của bốn phương án, và chốt lớp nào làm hôm nay.

## 1. Bốn cái giá khác nhau (đừng gộp)

| Giá | Đo bằng | Số đo hiện có |
|---|---|---|
| **Happy path** (chu kỳ/lời gọi) | vòng đo T-series | shim `extern "C"` = **+1.7…+2.2 chu kỳ/lời gọi** (`ABI-CALL-COST.md` §6) |
| **Code size** | byte bảng unwind/LSDA mỗi hàm | **chưa đo** — `.pdata` 12 B/hàm trên Win64 (định dạng, không phải số đo của Iris) |
| **Ngữ nghĩa** | có làm sai chứng minh borrow không | `throw` xuyên khung ⇒ borrow proof có thể sai tại `catch` (lý do #2 của Vyn, `spec/dropped.md` §2.3) |
| **Bề mặt FFI** | bao nhiêu API phải qua shim | **11/21** noexcept (MSVC), **12/21** (libstdc++) ⇒ chín phép phổ biến **luôn** cần shim |

Quyết định "có nên làm EH" phải so **cả bốn**. Câu "EH zero-cost nên cứ làm" chỉ đúng ở dòng 1 —
và chỉ trên đường không ném.

## 2. Nếu triển khai đầy đủ: được gì, mất gì

**Được:** C++ chạy nguyên không cần shim (source compat tăng); `throw` xuyên Vyn chạy đúng
destructor; không phải giải thích "một nửa std cần adapter".

**Mất — và đây là phần không đo bằng chu kỳ:**

1. **Borrow soundness.** `catch` là điểm **quan sát** sau khi control flow nhảy qua khung mà
   compiler không thấy. Mọi chứng minh "biến này còn sống, không ai alias" phải đúng lại tại
   `catch`, hoặc `catch` phải nằm trong `unverified`. Cả hai đều làm yếu lý do tồn tại của Vyn.
2. **Runtime.** Personality routine + `_Unwind_*`/`__CxxFrameHandler3`; Vyn hiện không có runtime
   ngoài `std/rt.vyn`.
3. **Bảng cleanup cho mọi hàm có local cần drop.** Không phải chỉ hàm `try` — mọi hàm có
   `rc_ptr`/`string`/`vector` cục bộ đều cần landing pad, vì C++ có thể ném xuyên qua.
4. **`noexcept` trong hệ kiểu.** Không có nó thì không phân biệt được "gọi được trực tiếp" và
   "phải qua shim"; mà `noexcept` **không** có trong mangling (đã đo, `EXCEPTION-POLICY.md` §3).
5. **Mâu thuẫn với chính sách "lỗi phải trong chữ ký"**: `throw` là lỗi **không** trong chữ ký.
   Muốn cả hai thì phải nói rõ cái nào thắng ở đâu.

## 3. Nếu không triển khai: khi nào hợp lý, khi nào không

**Hợp lý** khi có đủ ba:

- lỗi trả về **có trong chữ ký** (`expected<T,E>`, `optional<T>`, mã lỗi) — không có ngoại lệ ẩn;
- **shim ở biên** bắt `catch(...)` trước khi unwind vào khung Vyn — nửa bề mặt std không gọi
  trực tiếp được, nhưng gọi được **qua shim**;
- **CFI luôn phát** để backtrace/profiler/sanitizer hoạt động, và để lỗi "unwinder không thấy
  khung" không xảy ra.

**Không hợp lý** khi:

- chỉ tuyên bố "C++ không được ném xuyên Vyn" mà không có shim — đo được: nó **vẫn** xuyên, và
  **vẫn** bỏ qua drop glue (Windows: không tắt được `.pdata`, nên đây là mặc định);
- shim bị coi là "chi phí ẩn" không tính vào số đo FFI — nó là **một lời gọi**, phải nằm trong
  `ABI-CALL-COST.md` như mọi lời gọi khác.

## 4. Bốn phương án, xếp theo mức xâm lấn ngôn ngữ

| | Phương án | Đụng ngôn ngữ? | Chi phí | Khi nào đúng |
|---|---|---|---|---|
| **A** | Full EH: `try`/`catch`/`throw` của Vyn | **có** — đổi hệ kiểu + borrow check | runtime + LSDA mọi hàm có drop + sửa borrow proof | chỉ khi có bằng chứng shim là nút cổ chai, **và** đã thiết kế lại borrow check cho `catch` |
| **B** | **Shim + `expected`** (khuyến nghị) | không | 1 lời gọi cho API có thể ném (~nửa bề mặt); 0 cho API `noexcept` | hôm nay; đây là chính sách đã chốt ở `EXCEPTION-POLICY.md` |
| **C** | **`try` là toán tử lan truyền**: `try f()` = nếu lỗi thì `return` sớm | **có**, nhưng **nhỏ** — chỉ là cú pháp, không unwind | 1 branch; không bảng unwind; không runtime | khi muốn cú pháp gần C++ mà không mất soundness |
| **D** | **Dispatch kiểu `switch`**: mã lỗi + `switch`/`match` trên tagged union | không (đã có `expected`) | 1 branch (thường dự đoán được) | khi muốn **liệt kê đủ** nhánh lỗi, không muốn `?`/`try` ẩn |

B, C, D **không loại trừ nhau**: B là tầng ABI, C và D là tầng cú pháp. Đây là điểm dễ nhầm
nhất: "không làm EH" **không** có nghĩa "không có cách viết gọn cho lỗi".

## 5. "Nghĩ khác đi như `switch case`" — cụ thể hoá

> **Cảnh báo:** các đoạn dưới là **hình thức minh hoạ**, không phải đặc tả cú pháp Vyn. `try` đã
> bị `spec/dropped.md` §2.3 loại như **từ khoá của EH**; nếu dùng lại, nó phải là toán tử lan
> truyền (không unwind) và tên/ngữ nghĩa phải được spec quyết định. `case Ok(f)` cũng chưa có
> trong Vyn — chỉ để so hình thức.

Ba cách viết cùng một luồng, cùng **không** unwind:

```vyn
// D: dispatch tường minh — liệt kê đủ, không ẩn gì
switch (open(path)) {
  case Ok(f):   use(f);
  case Err(e):  log(e); return e;
}

// C: toán tử lan truyền — giống `?` của Rust, KHÔNG phải `throw`
auto f = try open(path);      // lỗi -> return sớm, kiểu trả về phải là expected
use(f);

// B: shim ở biên — C++ ném thì shim bắt, Vyn nhận expected
auto v = try vec.at(3);       // shim: catch (const std::out_of_range&) -> Err
```

So chi phí trên đường **thành công**:

| Cách | Đường thành công | Đường lỗi |
|---|---|---|
| EH (`throw`) | ~0 chu kỳ, nhưng trả bằng code size + soundness | unwinder, đắt, hiếm |
| `try` operator | **1 branch** (dự đoán đúng gần như luôn) | `return` sớm, ~0 |
| `switch`/`match` | 1 branch (hoặc jump table nếu enum dày) | nhánh riêng, ~0 |
| shim | **+1 lời gọi** (+1.7…+2.2 chu kỳ) + branch | `catch` chạy một lần, hiếm |

### 5.1 Số đo mới: thuế theo tầng, không phải chỉ một lời gọi shim

`theory/sexp_compiler.py` hạ **cùng một chương trình 3 tầng** xuống năm mô hình và đo
(`docs/SEXP-MODEL.md`). Kết quả Windows x64, ns/lời gọi (chuỗi `run → top → mid → leaf`):

| Mô hình | Thành công | Lỗi |
|---|---|---|
| direct | 4.19 | — |
| EH, `catch` ngoài vòng | 4.98 | — |
| EH, `try`/`catch` mỗi lời gọi | 5.56 | **3.693 ns** |
| `expected` (thuần Vyn) | 7.48 | 6.96 |
| shim: `std::expected` → `Sex` | 9.27 | 7.48 |

Điều này **sửa lại cách đọc** dòng "shim" ở bảng trên:

- **+1.7…+2.2 chu kỳ là giá của một lời gọi shim rỗng**, đo ở `ABI-CALL-COST.md` §6. Nó **không**
  phải tổng chi phí của mô hình `expected`.
- Khi `sexpected` đi qua nhiều khung, mỗi khung trả **~1.1–1.4 ns** cho việc trả struct + kiểm tag
  + rẽ nhánh. Trên chuỗi 3 tầng: **1.8× (expected) … 2.2× (shim)** so với gọi thẳng.
- `throw` đắt ~3.7 µs (SEH) / 2.5 µs (Itanium) — gấp ~400–700 lần một lời gọi. Điểm hoà vốn theo
  tỉ lệ lỗi: **p\\* ≈ 0.12–0.18%**. Dưới ngưỡng đó EH rẻ hơn **về chu kỳ**; trên đó `expected` rẻ hơn.
- Hệ quả: câu "expected rẻ hơn EH" **không đúng vô điều kiện**. Đúng là: expected rẻ hơn ở tỉ lệ
  lỗi mà Vyn quan tâm, **và** không đòi runtime/borrow-soundness. Nếu API nào ném dày hơn ~0.2%,
  đó là tín hiệu thiết kế API, không phải lý do thêm EH.

**Cập nhật:** `EXPECTED-ABI.md` đo được `std::optional`/`std::expected` của MSVC và libstdc++
khớp nhau từng byte khi `T`/`E` trivial, nên phép chuyển ở shim có thể **bitcast** và về 0. Thuế
theo tầng thì không: mỗi khung vẫn kiểm tag. Vì vậy bảng trên là **cận trên** của chi phí biên.

Điểm quan trọng: **`try`/`switch` không cần bảng unwind, không cần runtime, không làm sai borrow
proof** — vì control flow là **tường minh**, compiler thấy hết. Đó chính là "nghĩ khác đi" đúng
nghĩa: giữ cú pháp quen, bỏ cơ chế ẩn.

Còn `switch` trên mã lỗi **không** thay được shim: C++ vẫn ném, và phải có ai đó bắt. `switch`
chỉ là cách Vyn *xử lý* lỗi sau khi shim đã chuyển nó thành giá trị.

## 6. Khuyến nghị theo lớp

| Lớp | Làm gì | Trạng thái |
|---|---|---|
| **0. ABI** | shim `catch(...)` ở biên; CFI luôn phát; `noexcept` là ràng buộc front-end | 🟡 tạm chốt (`EXCEPTION-POLICY.md`, §9) |
| **1. Cú pháp** | `try` là toán tử lan truyền; `switch`/`match` trên `expected` | ⚪ đề nghị — **rẻ**, không đụng ABI |
| **2. Tiện ích** | shim tự sinh từ khai báo C++ (`catch (const std::exception&)` → `Err(what())`; `catch (...)` → `Err(Unknown)`) | ⚪ cần thiết kế API |
| **3. Full EH** | chỉ mở lại khi **cả ba**: (i) đo được shim chiếm phần lớn chi phí trên workload thật, (ii) thiết kế borrow check xử lý `catch`, (iii) có runtime | ❌ không làm bây giờ — **có thể mở lại** (§9) |

**Điều kiện để mở lại lớp 3** phải viết được thành phép đo, không phải cảm giác: ví dụ "trên
workload X, shim chiếm >30% thời gian biên, và X là workload người dùng thật". Nếu không viết
được câu đó thì chưa phải nhu cầu, chỉ là lo lắng.

## 7. Phải đo tiếp

| Việc | Vì sao |
|---|---|
| **Code size của CFI/LSDA** mỗi hàm | để trả lời "EH zero-cost" cho đúng: zero ở chu kỳ, không zero ở byte |
| **Giá shim trên API ném thật** (`vector::at`, `std::stoi`) | +1.7…+2.2 là shim rỗng; shim có `catch` có thể khác. Đã có mô hình 3 tầng (`SEXP-MODEL.md`) nhưng chưa phải API thật |
| **Tỉ lệ lời gọi qua shim** trên một chương trình thật | nếu 5% thì không đáng bàn; nếu 50% thì mở lại lớp 3 |
| **Thuế theo tầng với `T` lớn** (32–64 B) | mô hình hiện tại chỉ đo `T = int`; payload lớn làm `expected` đắt thêm, còn EH thì không |

## 8. Tóm lại

- **Không triển khai unwinding của Vyn: hợp lý** — vì cái mất (borrow soundness) không đo được
  bằng chu kỳ, còn cái được (C++ chạy nguyên) chỉ cần cho phần **có thể ném**.
- **Nhưng "không triển khai" phải trả bằng shim + thuế lan truyền**, và cả hai phải được **đếm**
  trong chi phí FFI, không được giấu. Giá đã biết: ~1.7–2.2 chu kỳ cho **một** lời gọi shim, cộng
  ~1.1–1.4 ns **mỗi tầng** khi `expected` đi qua nhiều khung (`SEXP-MODEL.md`).
- **"Nghĩ khác như `switch case`" là hướng đúng**, và rẻ hơn cả ba: `try` lan truyền + dispatch
  tường minh cho **cùng cú pháp quen** mà **không** kéo theo runtime, bảng unwind, hay lỗ hổng
  borrow.

## 9. Độ ổn định: **tạm chốt, có thể làm lại**

> Quyết định "không unwinding" trong tài liệu này **không phải bất biến**. Nó đúng với dữ liệu
> hôm nay và được giữ có chủ đích cho Vyn 0.6 — nhưng khi ngôn ngữ phát triển, nó **sẽ được làm
> lại**, không phải chỉ "nới lỏng" thêm ngoại lệ.

Ba giả định dưới đây là chỗ tựa của quyết định; cả ba đều có thể đổi:

| Giả định hôm nay | Điều gì làm nó sai |
|---|---|
| Chưa có runtime unwind, borrow check chưa mô hình hoá `catch` | đội ivyc làm runtime và thiết kế borrow check cho đường unwind |
| Tỉ lệ lỗi `p` của API Vyn thấp (chưa đo trên workload thật) | đo được `p > p*` (0.1–0.2%) trên workload thật |
| Thuế lan truyền ~1 ns/tầng là chấp nhận được | tối ưu không xuống được, **và** code size CFI không còn là vấn đề |

Khi **một** trong ba đổi: mở lại lớp 3 (§6), đo lại bằng `SEXP-MODEL.md`, rồi **ghi đè** §6/§8
kèm commit và ngày. Không được giữ câu "Vyn không có exception" như một sự thật bất biến sau khi
các giả định đã đổi.

Điều **không** nên đổi, vì không phụ thuộc ba giả định trên:

- lỗi phải có trong chữ ký ở biên Vyn↔Vyn;
- `extern "C"` không ném;
- chi phí shim và thuế lan truyền phải được **đếm**, không được giấu.
