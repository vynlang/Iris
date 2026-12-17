# Class, kế thừa và con trỏ thành viên trên Windows (MSVC ABI)

> **Kho:** tài liệu sống ở `vyn-iris`. Mọi `selfhost/…`, `spec/…` trỏ vào kho vynlang/vyn
> tại `dec8e07` (`vyn 0.6.0`).
>
> **Bản đối xứng của [../linux/CLASS-LAYOUT.md](../linux/CLASS-LAYOUT.md).** Cả hai cùng tồn
> tại **song song** (D2, ABI-MAP §4), không phải bản này thay bản kia.
>
> **Đây là tài liệu về TÍNH NĂNG NGÔN NGỮ, không phải về STL.** Class, kế thừa, kế thừa ảo,
> method ảo và con trỏ thành viên là cú pháp lõi của C++ — chúng tồn tại y như vậy ở mọi
> chương trình C++, không phụ thuộc `<vector>` hay `<functional>`. Vì thế, đúng như
> [TYPE-MAP.md](TYPE-MAP.md), nó được viết **theo từng nền tảng**, không gộp thành một tài
> liệu "chung cho mọi nền".
>
> **Nguồn số liệu:** `cl.exe` 19.51 (`vcvars64` + `vcvars32`) và `clang++` 21.1.6, cùng máy
> Iris. `sizeof` đo bằng **cả hai** trình biên dịch (kiểm `Z3`: khớp 11/11 số ở cả hai
> target); quy ước truyền đọc từ IR của `clang -target …-windows-msvc`; cross-link thật
> `clang`↔`cl` hai chiều. Lệnh tái lập ở §6.

## 0. Bốn khác biệt phải nhớ trước khi đọc bảng

1. **Con trỏ hàm là 1 từ**: 8 B ở x64, 4 B ở x86. Loại kiểu hàm *không* cần thêm gì.
2. **Con trỏ thành viên (PMF) không phải một con trỏ, và rộng theo *lớp*, không theo chữ
   ký.** Cùng một chữ ký `int (X::*)(int)`, ba lớp, ba kích thước: 8 B → 8 B → 16 B.
3. **Kế thừa ảo trên x86 cho ra 12 B — không phải 8, không phải 16.** Đây là kích thước
   duy nhất trong tài liệu này mà không phải luỹ thừa của từ.
4. **Cùng 8 byte, khác số phân loại**: PMF 8 B đi `ptr`, còn `struct` 8 B đi `i64`; và PMF
   trả về trong `RAX` **không `sret`**, khác `optional<int>` 8 B.

## 1. Bố cục — `sizeof` đo bằng `cl` **và** `clang`

| Kiểu | khoá đo | x64 | x86 |
|---|---|---|---|
| `void *` | `dataps` | 8 | 4 |
| `void (*)()` | `fnptr` | 8 | 4 |
| `int (*)(int,int,int)` | `fnptr3` | 8 | 4 |
| `int (Plain::*)(int)` — lớp thường | `pmf_plain` | 8 | 4 |
| `int (Virt::*)(int)` — lớp có `virtual` | `pmf_virt` | 8 | 4 |
| `int (Multi::*)(int)` — **đa kế thừa** | `pmf_multi` | **16** | 8 |
| `int (MultiVirt::*)(int)` — **đa kế thừa + `virtual`** | `pmf_mv` | **16** | 8 |
| `int (VD::*)(int)` — **kế thừa ảo** | `pmf_vbase` | **16** | **12** |
| `int Plain::*` — con trỏ **dữ liệu** | `memptr` | 4 | 4 |

Đọc theo chiều dọc: PMF **không** là con trỏ đơn. Ban đầu THUNK đặt mã, rồi sau khi bị yêu
cầu kế thừa, nó mở rộng tới **hai** từ để mang trạng thái object ảo; lớp có đa kế thừa cần
thêm một từ để mang **adjustor** (this lệch khỏi đầu object). Trên x86, kế thừa ảo cần
**ba** từ.

Led phản chứng — "PMF nhiều nhất 2 từ" là câu **sai**:

> `sizeof(int (VD::*)(int))` ở x86 = **12 B = 3 từ**, không phải 8. `cl` và `clang` đều nói
> vậy (kiểm `Z5`). Một trường khai `{word, word}` sẽ **tràn** đúng ở hình dạng này — và chỉ
> ở nền này. Ai muốn "2 từ là đủ" phải nói kèm điều kiện: *x64, hoặc x86 không có kế thừa
> ảo*.

Ghi chú `alignof`: `alignof(pmf)` = 8 (x64) / 4 (x86) — kể cả PMF 12 B ở x86 cũng chỉ cần
`align 4`.

## 2. Quy ước truyền — đọc từ IR của clang

Cùng một kích thước, khác số phân loại. Đây là chỗ một bảng "phân loại theo `sizeof`" sẽ
sai **im lặng**: sai ở đây không có lỗi biên dịch, chỉ có dữ liệu sai lúc chạy.

| Hình dạng | x64 | x86 |
|---|---|---|
| tham số `void (*)()` | `ptr` | `ptr` |
| tham số `int (Plain::*)(int)` (8 B) | **`ptr`** | `byval align 4` |
| tham số `int (Multi::*)(int)` (16 B) | `ptr` | `byval align 4` |
| trả về PMF | `ptr` (RAX), **không `sret`** | `i32` (EAX) |
| tham số `struct U8ll` (8 B, một `long long`) | **`i64`** | `i64` |
| tham số `struct U8ii` (8 B, hai `int`) | `i64` | **`i32`, `i32`** |
| trả về `struct U8ll` (8 B) | `i64` (RAX) | `i64` (EDX:EAX) |

Ba chỗ dễ đọc sai:

- **`U8ii` ≠ `U8ll`** dù cùng 8 B: hai `int` đi thành **hai thanh ghi `i32`**, một
  `long long` đi thành **một `i64`**. "Struct 8 B thì một `i64`" là câu sai.
- **PMF trả về không `sret`** dù 8 B hay 16 B — ngược mọi quy tắc "≥16 B thì `sret`". Nếu
  bộ phát code từng suy `sret` từ `sizeof`, đây là chỗ sai im lặng.
- **PMF ở x86 trả trong `EAX`** (4 B) chứ không phải `EDX:EAX`, vì `sizeof` của nó ở đó là
  4 B.

Nguyên văn IR đo được (`clang -target x86_64-pc-windows-msvc -O0`):

```llvm
define noundef i32 @"?take_pmf_plain@@YAHPEAUPlain@@P81@EAAHH@Z@Z"(ptr noundef %0, ptr %1)
define noundef i64 @"?take_u8ll@@YA_JUU8ll@@@Z"(i64 %0)          ; struct 8 B: THANH GHI
define ptr         @"?make_pmf@@YAP8Plain@@EAAHH@ZXZ"()           ; PMF: RAX, khong sret
define i64         @"?make_u8ll@@YA?AUU8ll@@XZ"()                ; struct 8 B: RAX
```

## 3. Cross-link thật — phép đo quyết định

IR chỉ nói *clang* làm gì. Câu hỏi thật là: **`cl` (ABI MSVC thật) có làm đúng như vậy
không?** Phép đo: cùng một TU, compile một nửa bằng trình biên dịch này, nửa kia bằng trình
biên dịch kia, link, chạy, so giá trị.

Bốn hình dạng mỗi lượt: PMF lớp thường (`41`), PMF lớp **đa kế thừa** (`42`), con trỏ hàm
(`41`), con trỏ **dữ liệu** thành viên (`77`). Ba tổ hợp link: `ref`, `mix1`, `mix2`.

| Target | Cặp | Kết quả |
|---|---|---|
| x64 | `clang` ↔ `cl`, hai chiều | ✅ 4/4 hình dạng, 3/3 tổ hợp, giá trị đúng |
| x86 | `clang` ↔ `cl`, hai chiều | ✅ 4/4 hình dạng, 3/3 tổ hợp, giá trị đúng |

Phép đo này bắt **hai** loại sai cùng lúc, và đó là lý do nó đáng làm:

- **Lệch mangling** ⇒ linker báo undefined symbol. (Không xảy ra.)
- **Khớp mangling nhưng lệch quy ước** ⇒ chương trình chạy, in ra số **sai**. (Không xảy
  ra.) Đây là loại sai mà `sizeof` không bắt được và IR một phía không bắt được.

## 4. Chi phí gọi qua biên — đo, không ước lượng

`python theory/pmf_cost.py` (khẳng định `pmf_cost`). Năm đường gọi **cùng một method của
cùng một object**, khác nhau đúng ở chỗ qua biên thế nào; số là chu kỳ mỗi lần gọi:

| Mã | Đường | x64 |
|---|---|---|
| A0 | gọi trực tiếp, method inline được (mốc) | 2.27 |
| A1 | qua wrapper nhận `{obj, pmf}` rồi gọi `(o->*p)(k)` | 4.55 |
| A2 | **gọi thẳng PMF**, clang không hằng số hoá được | 3.41 |
| A3 | như A2 nhưng PMF của lớp **đa kế thừa** (adjustor thunk) | 3.41 |
| A4 | **thunk `extern "C"` riêng cho method** (nếu từ chối PMF) | 2.27 |

Ba số quyết định: **A4 − A2 = −1.14** (thunk *rẻ hơn* gọi PMF trực tiếp);
A4 − A1 = −2.27 (wrapper hai tầng là trường hợp tệ nhất); A2 − A0 = **+1.14** (giá của một
lời gọi gián tiếp).

Đọc thẳng: **thunk không đắt vì chu kỳ, mà vì nó không mang được dữ liệu.** Một thunk phải
là *một con trỏ hàm cho mỗi cặp (method, class)* ⇒ dispatch lúc chạy không viết được; bỏ PMF
rồi buộc người dùng tự viết wrapper sẽ rơi vào A1, đắt hơn PMF **0.7–1.1 chu kỳ**.

> **Chỉ hiệu số trong cùng một lần chạy mới dùng được.** Máy đo đổi xung nhịp giữa các lần
> chạy: cùng một chương trình cho `A0` = 2.27 / 6.07 ns ở hai lần. Dấu của `A4 − A2` thì ổn
> định qua mọi lần chạy; số tuyệt đối thì không. Đó là lý do `pmf_cost` đo **cả năm đường
> trong một tiến trình** rồi so trong tiến trình đó, chứ không đo năm chương trình.

> **`K4` chấm theo cấu trúc, không theo chu kỳ** — và đây là bài học phải giữ: bản đầu tiên
> của `K4` viết `A1 >= A2 - 0.05`, tức chấm bằng chu kỳ với biên 0.05 trong khi hiệu số
> thật ~1 chu kỳ và nhiễu ~2–6 chu kỳ. Nó đỏ ở ~1/4 số lần chạy trên WSL. Nay `K4` đòi
> **đếm được hai tầng**: `step_fn` có đúng 1 `call` tới wrapper **và** thân `call_pmf_wrap`
> có ≥1 `call` tới method. Hiệu số chu kỳ chỉ **in ra**, không chấm. Một khẳng định có biên
> nhỏ hơn nhiễu của chính nó là khẳng định sai, không phải khẳng định chặt.

## 5. Cái gì suy ra được cho Vyn

Class/kế thừa là **tính năng ngôn ngữ**, nên ở đây Vyn **không** có lựa chọn "có hỗ trợ
hay không", chỉ có lựa chọn **bố cục**:

| Lựa chọn | Được gì | Mất gì |
|---|---|---|
| `fn` = **3 từ** cố định | đúng mọi nền kể cả x86 + kế thừa ảo; một quy tắc, không cần metadata | 8 B mỗi giá trị trên x64 |
| `fn` = **2 từ** + từ chối PMF của lớp kế thừa ảo trên x86 | nhỏ hơn | cần metadata `vbase` ở biên để kiểm; một quy tắc nữa phải viết đúng |
| `fn` = **1 từ** cho con trỏ hàm, PMF là kiểu riêng lớn hơn | chính xác nhất | hai loại `fn` trong ngôn ngữ, mỗi loại một luật truyền |

Bắt buộc, không phải khuyến nghị:

1. **Không dùng `sizeof` để phân loại.** Cùng 8 B, PMF đi `ptr` còn `struct` đi `i64`. Bộ
   phát code phải phân loại theo *loại* kiểu.
2. **PMF trả về không `sret`** dù 16 B. Không suy `sret` từ độ rộng.
3. **Adjustor thunk là của nền, không phải của Vyn**: đa kế thừa đắt thêm 0–0.5 chu kỳ do
   MSVC sinh. Vyn chỉ cần **lưu đúng bit pattern** của PMF, không đọc/normalize nó.

## 6. Tái lập

```powershell
python theory/callable_layout.py   # §1, §2, §3 (khẳng định `callable`)
python theory/pmf_cost.py          # §4 (khẳng định `pmf_cost`)
```

Hai script tự chọn nền. Trên Windows chúng đo `cl` x64+x86, `clang` (IR) và cross-link
`clang`↔`cl`; phần Itanium của `callable_layout.py` cũng in ra nhưng **không** thuộc tài
liệu này — nó thuộc [../linux/CLASS-LAYOUT.md](../linux/CLASS-LAYOUT.md).

### Hai lỗi phép đo đã mắc (giữ lại vì tái diễn được)

1. **Tail call biến hai tầng gọi thành một.** `call_pmf_wrap` viết `return (o->*p)(k)` bị
   clang đổi thành `jmpq *%rax`, nên A1 đo ra 2.27 — *nhanh hơn* A2 dù phải chậm hơn. Sửa
   bằng rào `__asm__("" : "+r"(r))` sau lời gọi; kiểm `K5` đòi thấy `call` chứ không `jmp`.
2. **Inline xuyên TU làm thunk biến mất.** `shim_m` gọi `o->m(k)` với `m` inline trong
   struct ⇒ clang inline `m` vào `shim_m`, A4 đo bằng A0. Sửa bằng `-fno-inline` cho TU shim.
