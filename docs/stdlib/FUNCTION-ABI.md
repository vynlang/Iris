# `std::function<Sig>` ở biên — bitcast được không?

> **Phạm vi:** trang này nói về **một kiểu STL**, `std::function<Sig>`. Nó trả lời đúng một
> câu: *Vyn có thể dùng lại bố cục của `std::function` không, hay phải chuyển bằng hàm?*
>
> **Không** nằm ở đây: class, kế thừa, kế thừa ảo, method ảo, con trỏ thành viên, và chi phí
> gọi qua biên. Đó là **tính năng ngôn ngữ C++**, không phải STL — chúng thuộc
> **[../windows/CLASS-LAYOUT.md](../windows/CLASS-LAYOUT.md)** và
> **[../linux/CLASS-LAYOUT.md](../linux/CLASS-LAYOUT.md)**, viết theo từng nền tảng đúng như
> [TYPE-MAP.md](../windows/TYPE-MAP.md). Việc tách này không phải cho gọn: một tính năng
> ngôn ngữ phải được mô tả theo nền tảng đích, còn một kiểu STL thì dùng chung một câu hỏi
> trên mọi nền — trộn chúng làm cả hai khó kiểm.
>
> **Trạng thái:** 🟡 đo xong; **kết luận đã chốt: không bitcast được** (§0). Phần còn mở là
> *chính sách* (§5).
>
> Mọi số do `python theory/std_function_layout.py` sinh ra (khẳng định `std_function` trong
> `verify.py`, chạy trên **Windows và Linux**). Máy đo: `cl.exe` 19.51 (`vcvars64` +
> `vcvars32`), `clang++` 21.1.6, `g++` (Debian 12).

## 0. Ba kết luận

1. **`std::function<Sig>` không có một bố cục — nó có ba.** 64 B (MSVC x64), 40 B (MSVC
   x86), 32 B (libstdc++ x64). Không có câu trả lời "cỡ `function` là 64 B" trung thực.
2. **"SBO 64 B" là câu sai một nửa.** 64 B là **cả object**; chỗ dành cho `env` (không cấp
   phát) chỉ tới **48 B** trên MSVC x64, **32 B** trên MSVC x86, **16 B** trên libstdc++.
   Ba ngưỡng khác nhau, nên **một ngưỡng SBO duy nhất cho mọi nền không tồn tại**.
3. **Kết luận: KHÔNG bitcast `std::function` sang một kiểu của Vyn, và không bitcast ngược.**
   Ba bố cục khác nhau, có con trỏ `virtual` tới manager, và ngưỡng SBO khác nhau. Bitcast
   đúng trên một nền sẽ sai trên hai nền còn lại — mà sai ở đây là **hỏng lúc chạy**, không
   phải lỗi biên dịch. Đường đúng là **không bitcast** — xem §4A cho quyết định **tạm hoãn**
   kiểu `func<>` và cách dùng `import cpp <functional>`.

> **Nhưng nó có đáng lo không, và tên kiểu của Vyn nên là gì?** Câu đó **không** trả lời được
> bằng bố cục — nó cần biết `std::function` có thật sự đi qua biên API/module trong thực tế.
> Đo trên **mã nguồn thật của 15 dự án C++ lớn** ở **[STD-FUNCTION-USAGE.md](STD-FUNCTION-USAGE.md)**:
> `std::function` nằm trong chữ ký API ở **9/15** dự án (328 lần), nhưng chỉ **2.1%**
> (23/1080) nằm trên ranh giới DLL/plugin/shared library, tập trung ở **3/15** dự án. Đó là
> cơ sở để **giữ tên `func<>`** và **không** hứa bitcast. Còn kiểu `func<>` của Vyn thì
> **tạm hoãn** (§4A): đường chính thức để gọi callback C++ là `import cpp <functional>`.

## 1. Bố cục — `cl` và `clang` phải đồng ý

`sizeof` của `std::function` là kiểu STL chứ không phải primitive, nên nó **phụ thuộc
header**: `cl` dùng STL của MSVC, `clang` dùng STL nó tìm được. Nếu hai trình biên dịch lệch
nhau thì mọi quy tắc suy từ một trong hai đều sai — nên phép đo chạy **cả hai** và đòi chúng
khớp (kiểm `F-x64`, `F-x86`).

| Nền | `sizeof` | `alignof` | `std::function<int(int)>` |
|---|---|---|---|
| MSVC x64 | 64 | 8 | 64 |
| MSVC x86 | 40 | 8 | 40 |
| libstdc++ x64 | 32 | 8 | 32 |

`std::function<int(int)>` bằng đúng `std::function<void()>` ở cả ba nền — `Sig` không đổi
kích thước object. Đó cũng là lý do phép đo chỉ cần `clang` đọc **hằng số** `sizeof` từ IR,
chứ không cần chạy binary của target.

## 2. Ngân sách SBO — đếm bằng `operator new`

Không suy từ tài liệu, mà **đếm**. Thay `operator new` toàn cục bằng bộ đếm, rồi nhét `env`
kích thước tăng dần vào một `std::function` (lambda capture `struct Buf<N> { char b[N]; }`),
sau đó đếm số lần cấp phát:

| Nền | `sizeof` | `env` **không** cấp phát tới | `env` đầu tiên cấp phát | `env` 128 B |
|---|---|---|---|---|
| MSVC x64 | 64 | **48 B** | 56 B | 1 lần |
| MSVC x86 | 40 | **32 B** | 40 B | 1 lần |
| libstdc++ x64 | 32 | **16 B** | 24 B | 1 lần |

Số đo thô (Windows x64): `env8=0 env16=0 env24=0 env32=0 env40=0 env48=0 env56=1 env64=1 …`
Windows x86: `env32=0 env40=1`. Linux: `env16=0 env24=1`.

> **Phản chứng cho "SBO 64 B":** nếu 64 B là ngân sách thật thì `env56` phải ra `0`. Đo được
> **`env56 = 1`**. Ngân sách thật là **48 B**, và 16 B kia là phần vtable + con trỏ manager.

Nghĩa là: env của Vyn nếu muốn **0 cấp phát trên cả ba nền** thì phải ≤ **16 B** — không
phải 48, càng không phải 64. Chọn ngưỡng theo MSVC (48 B) thì trên Linux mọi callback như
vậy **cấp phát**, và đó là chi phí im lặng, không phải lỗi.

## 3. Vì sao không bitcast được — bốn lý do độc lập

Mỗi lý do **một mình** đã đủ để loại bitcast; cả bốn cùng đúng:

| Lý do | Số đo |
|---|---|
| **Ba bố cục khác nhau** | 64 / 40 / 32 B — một kiểu Vyn không thể vừa cả ba |
| **Có `virtual`** | `std::function` gọi `manager`/invoker qua con trỏ ảo; bố cục là vtable + SBO + manager, không phải "hai từ" |
| **Ngưỡng SBO khác nhau** | 48 / 32 / 16 B — một `env` 40 B vừa MSVC x64, **cấp phát** trên libstdc++ |
| **Không có `manager` ở Vyn** | C++ huỷ `env` qua `manager` của nó (§5). Vyn chưa có cơ chế đó — bitcast sẽ khiến C++ huỷ `env` bằng luật của C++, hoặc không huỷ gì |

## 4. Quan hệ với con trỏ hàm / con trỏ thành viên — khác loại, nên khác tài liệu

`fn` của Vyn **không** phải `std::function`, và điều đó không phải thiếu sót:

- `fn` (con trỏ hàm) là **1 từ**, gọi được từ cả ba nền, không cấp phát, không mang trạng
  thái. Bố cục và cross-link của nó đo ở
  [../windows/CLASS-LAYOUT.md](../windows/CLASS-LAYOUT.md) §1, §3 và
  [../linux/CLASS-LAYOUT.md](../linux/CLASS-LAYOUT.md) §1, §3.
- `std::function<Sig>` là **64/40/32 B**, mang trạng thái, có ngưỡng SBO. Cái Vyn cần nếu
  muốn mang trạng thái là cặp `{fn, env}` **của Vyn**, không phải `std::function`.

Hai thứ khác nhau nên **không bitcast** — nhưng đường đi của chúng **không** phải "Vyn sinh
hàm chuyển": đó là **hoãn** (§4A). Cách dùng `std::function` từ Vyn là **khai báo nó là kiểu
ngoại lai**, qua `import cpp <functional>` đã có trong spec — không cần Vyn có kiểu riêng.

## 4A. Hoãn: `func<>` **không** triển khai ở giai đoạn này

> **Trạng thái: TẠM HOÃN.** Không phải "chưa làm kịp" — là **quyết định**: giai đoạn này Vyn
> **không** có kiểu `func<Sig>`/cặp `{fn, env}`. Người dùng gọi callback C++ **trực tiếp**
> qua kiểu ngoại lai.

### 4A.1. Cách dùng — `import cpp` đã có sẵn trong spec, không cần tính năng mới

**Bằng chứng từ spec thật của Vyn** (`../vyn/spec/vyn05.md` §5, dòng 225–227), nguyên văn:

```text
- `import cpp <vector>;` / `import cpp "foo.hpp";` — symbols vào namespace
  `cpp::`, ABI tương thích trực tiếp, không cần re-declare, không cần
  `extern "C"`.
```

Grammar (`vyn05.md` dòng 113): `| "cpp" ( "<" header ">" | string_literal )`.

Nghĩa là `std::function` **đã** vào được Vyn mà không phải viết gì thêm:

```vyn
import cpp <functional>;

// khai bao bien/tham so mang kieu ngoai lai, ten khong bi chinh lai
cpp::std::function<KieuTraVe(KieuThamSo1, KieuThamSo2, ...)> ten_bien;
```

Đây **không** phải "lời hứa interop bị bỏ": chính `import cpp` là lời hứa đó, và nó đang gánh
việc. Vyn không cần một bản sao `func<>` để gọi được C++; cần thì **nhập thẳng** kiểu của C++
và chấp nhận bố cục của nó — đúng như bất kỳ kiểu STL nào khác (`std::string`, `std::vector`,
`cpp::std::int32_t` trong `spec/types.md`).

Khẳng định `std_function_defer` (`theory/std_function_defer.py`) kiểm **H1** đúng việc này: tìm
`import cpp` trong `../vyn/spec/*.md` — hiện khớp `types.md`, `vyn05.md`.


### 4A.2. Vì sao hoãn là quyết định đúng, không phải né việc

| Vì sao | Cơ sở |
|---|---|
| **Đường "nhập thẳng" đã phủ hết ca dùng thật** | đo trên 15 dự án ([STD-FUNCTION-USAGE.md](STD-FUNCTION-USAGE.md)): `std::function` ở API công khai **9/15** dự án. Không ca nào cần Vyn *sở hữu* kiểu callback riêng để **gọi** chúng |
| **`func<>` không thể là bitcast — đã đo** | 64/40/32 B, có con trỏ `virtual` tới manager, SBO 48/32/16 B (§1–§3). Một kiểu `func<>` của Vyn chỉ dùng được với C++ **qua hàm chuyển do Vyn sinh** |
| **Sinh hàm chuyển là việc của *drop glue* + lifetime, chưa có** | Ai gọi deleter của `env`, và ai sống lâu hơn ai (§5) — cả hai là câu hỏi **ngữ nghĩa** mở, chờ V2. Làm `func<>` bây giờ là hứa trước khi biết mình hứa gì |
| **Hai kiểu callback song song là nợ kỹ thuật tự nguyện** | giữ `func<>` + `import cpp std::function` = hai cách làm một việc. Chỉ nên có cách thứ hai khi cách thứ nhất **chứng minh không đủ** |
| **Chi phí FFI: nhập thẳng không thêm lớp nào** | `import cpp <functional>` cho đúng bố cục của C++, không trampoline, không cấp phát thêm — đúng quy tắc "không đánh đổi chi phí FFI" |

### 4A.3. Khi nào mở lại

Điều kiện để `func<>` ra khỏi trạng thái hoãn — phải **đo được**, không phải cảm giác:

1. Có ca thật mà `import cpp` **không** làm được: ví dụ Vyn cần **giữ** callback qua biên
   theo luật của Vyn (lifetime, huỷ), hoặc cần truyền callback **từ** Vyn **vào** C++ mà
   không được phép cấp phát.
2. V2 đã chốt **ai gọi deleter của `env`** (drop glue) — nếu không thì hàm chuyển không viết
   được đúng.
3. Có phép đo cho thấy đường `import cpp` **tốn** hơn mức chấp nhận được (ví dụ: phải
   `new`/`delete` mỗi lần gọi) — lúc đó mới có lý do làm kiểu riêng.

Cho tới lúc đó: **`func<>` hoãn, `import cpp` là đường chính thức.** Tài liệu này giữ nguyên
các số đo `std::function` vì chúng là **cơ sở** để biết khi nào điều kiện 1 và 3 thành đúng.


## 5. Chính sách còn mở — đo `sizeof` không trả lời được

| Câu hỏi | Vì sao chưa chốt |
|---|---|
| Ai gọi deleter của `env`, và gọi bằng hook nào | là **ngữ nghĩa**, chờ V2 (drop glue). `std::function` gọi `manager` của nó, Vyn không có `manager` |
| `noexcept` trên callback | chưa đo `nounwind` trong chữ ký IR của hàm `noexcept` vs không; đụng [EXCEPTION-POLICY.md](../EXCEPTION-POLICY.md) |
| Ngưỡng SBO có phải **hợp đồng** hay chỉ là **quan sát** | STL đổi ngưỡng giữa phiên bản là chuyện đã xảy ra với `string` (S10). Hứa "0 cấp phát" là hứa vào chi tiết hiện thực |
| Callback gọi **ngược** vào Vyn (C++ giữ `env` của Vyn) | cần lifetime: ai sống lâu hơn ai. Cùng lớp vấn đề với `rc_ptr`/`weak` (A8) |

## 6. Chưa đo — không được giả vờ

| Việc | Vì sao |
|---|---|
| **libc++** (macOS) | `std::function` 48 B theo tài liệu libc++, **chưa đo trên máy này** |
| SBO theo `Sig` khác `void()` / `int(int)` | `sizeof` hai `Sig` này đã đo (không đổi); ngưỡng SBO mới đo cho `void()` |
| Chi phí callback **có cấp phát** (env > ngưỡng SBO) | §2 biết ngưỡng, chưa đo giá của một lần cấp phát trong đường gọi |

## 7. Phản chứng — phép đo sẽ ra sao nếu kết luận sai

| Kết luận | Nếu **sai** thì đo ra |
|---|---|
| Ba bố cục khác nhau | hai nền cho cùng `sizeof`; đo được 64 / 40 / 32 |
| Ngân sách SBO thật là 48 B (x64) | `env48` sẽ ra 1; đo được **0**. Nếu `env56` ra 0 thì ngưỡng lớn hơn 48 — đo được **1** |
| `cl` và `clang` đồng ý về `std::function` | `F-x64`/`F-x86` sẽ in `cl != clang`; đo được khớp |
| `Sig` không đổi `sizeof` | `stdfn_int` sẽ khác `stdfn`; đo được 64 = 64, 40 = 40, 32 = 32 |
| **Không đọc được số nào ≠ "đồng ý"** | nếu kiểm không đòi `bool(keys)`, nó "đạt" khi `clang` trả đúng **0 số** — đã xảy ra thật (§8 lỗi 1) |

## 8. Tái lập

```powershell
python theory/std_function_layout.py    # khang dinh `std_function` trong verify.py
```

Script tự chọn nền: Windows ⇒ `cl` (x64 + x86) + `clang` (đọc `sizeof` từ IR, vì clang ở
máy này **không có đường dẫn tới header STL của MSVC**); Linux/WSL ⇒ `clang++`. Nền nào
thiếu trình biên dịch thì dòng đó **bỏ qua và in lý do**, không được tính là đạt.

### Ba lỗi phép đo đã mắc (giữ lại vì tái diễn được)

1. **So sánh với tập rỗng = "đồng ý".** `check("not diff")` cho qua khi `clang` không đọc
   được số nào, tức "cl và clang đồng ý" với **không có gì**. Nay kiểm đòi `bool(keys)`.
2. **Tên trong IR bị mangle.** `??_C@_0L@GCECLGKE@stdfn?5?$CFzu?6?$AA@` — mẫu `stdfn\(`
   không bao giờ khớp, và `noundef <so>` nằm **sau** literal chứ không trước. Nay khớp
   `stdfn.*?noundef (\d+)`.
3. **Mã khẳng định trùng.** `"sf"` đã là `string_family`, nên nhánh `elif` đầu tiên nuốt mất
   và khẳng định mới lặng lẽ chạy **script sai** — `std_function` in ra `92/92` của
   `string_family`. Đổi thành `"sfn"`. Đây là loại lỗi mà "19/19 xanh" hoàn toàn không phát
   hiện được, nên nó được ghi ở đây chứ không chỉ trong commit.
