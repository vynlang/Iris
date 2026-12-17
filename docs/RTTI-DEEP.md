# P3 — typeinfo cho **cây kế thừa sâu**: `__si` **không** phình, "3 trường" là đúng cho mọi độ sâu

> **Nguồn:** [`UNWRITTEN.md`](UNWRITTEN.md) §2 dòng **P3** — *"hình dạng `__si_class_type_info` cho
> **cây sâu**"*.
>
> **Kết luận:** `__si_class_type_info` giữ nguyên **24 B** (3 trường) ở **mọi** độ sâu — 1 tầng, 3
> tầng, 5 tầng. Nó chỉ trỏ tới base **trực tiếp**; độ sâu **không** tính vào. Chỉ có hai thứ đẩy
> sang `__vmi_class_type_info` lon hơn: **đa kế thừa** (56 B) và **base ảo** (40 B).
>
> Đo bằng `theory/p3_zti_deep.py` (khẳng định `zti_deep`, **12/12**).

## 0. Cách đo — kích thước `_ZTI`, không phải "chạy được"

Bảng "ba hình dạng" của [ABI-VTABLE.md](ABI-VTABLE.md) §4.4 mới có **một tầng** (`D : A`). Đoán
rằng "cây sâu thì `__si` to ra" là **suy luận hợp lý mà sai** — đúng loại lỗi P1/P3 sinh ra để bắt.

Phép đo **then chốt**: `nm -S` đọc **kích thước** của symbol `_ZTI`. `vtable[-1] == &typeid(T)` thì
đúng ở **cả ba** hình dạng, nên nó **không** phân biệt được gì — phải đọc `sizeof`.

## 1. Số đo — `sizeof(_ZTI)`, x64

| Cây | `sizeof` | Loại |
|---|---|---|
| không base (`A`) | **16 B** | `__class_type_info` — 2 trường |
| 1 tầng (`B : A`) | **24 B** | `__si_class_type_info` — 3 trường |
| **3 tầng** (`C : B : A`) | **24 B** | **`__si`** |
| **5 tầng** (`E : D : C : B : A`) | **24 B** | **`__si`** |
| đa kế thừa (`K : A, M`) | **56 B** | `__vmi_class_type_info` |
| base ảo (`VD : virtual A`) | **40 B** | `__vmi_class_type_info` |

## 2. Ba điều đáng nhớ

### 2.1 Độ sâu **không** vào typeinfo

`E` năm tầng vẫn 24 B như `B` một tầng. `E` chỉ trỏ tới `D`; `D` trỏ tới `C`; … **Chuỗi con trỏ**
mã hoá độ sâu, không phải mảng. `dynamic_cast` đi bộ chuỗi đó — chi phí **tuyến tính theo độ sâu**,
bố cục **hằng số**.

⇒ Vyn sinh `_ZTI` cho lớp một base chỉ cần **một** hình dạng, không cần biết độ sâu.

### 2.2 `virtual` **đẩy sang `__vmi`** — dù chỉ một base

`D : A` = 24 B, nhưng `VD : virtual A` = **40 B**. Một base ảo **không** phải "một base" theo nghĩa
`__si`. Đây là chỗ dễ sai nhất khi sinh: thấy "một base" rồi chọn `__si` ⇒ **sai 16 B**, đọc rác.

### 2.3 `_ZTS` **không** bị gộp — mỗi tầng một tên

19/19 cặp (lớp, tầng) có `vtable[-1]` trỏ đúng `typeid` của chính nó; 5 tầng vẫn 5 tên riêng, **0**
cặp trùng. Nghĩa là Vyn **phải phát** `_ZTS` cho **từng** lớp, không được tái dùng.

## 3. `dynamic_cast` qua cây sau — đo bằng chạy thật

| Ca | Kết quả |
|---|---|
| `A*` → `E*` (đối tượng thật là `E`) | **1** |
| `B*` → `E*` | **1** |
| `E*` → `A*` | **1** |
| `E*` → `B*` | **1** |
| đối tượng **chỉ** là `A`, ép `E*` | **null** ✅ |
| đối tượng **chỉ** là `A`, ép `D*` | **null** ✅ |

Hai ca cuối là **phản chứng**: nếu `dynamic_cast` luôn trả khác null thì nó không kiểm gì. Tôi chạy
riêng một chương trình đối chứng âm (thêm `AtoE-neg` trên đối tượng đã đúng, và `Z→E` khác cây) và
thu được `0` — phép đo **phân biệt được**, không phải "mua".

## 4. Hệ quả cho ABI

| # | Quy tắc ABI | Thuộc về |
|---|---|---|
| **P3-a** | Chọn `__si` khi và chỉ khi: **đúng một** base **và** base đó **không** `virtual`. Độ sâu **không** liên quan | ABI (Itanium) |
| **P3-b** | `__si` = **3 trường** (24 B), bất kể cây sâu bao nhiêu | ABI (Itanium) |
| **P3-c** | Một base **ảo** ⇒ `__vmi` (40 B), **không** phải `__si` — đây là bẫy | ABI (Itanium) |
| **P3-d** | `_ZTS` phát cho **từng** lớp; không tái dùng giữa các tầng | ABI (Itanium) |

## 5. Phản chứng

| Kết luận | Nếu **sai** thì đo ra |
|---|---|
| độ sâu không vào typeinfo | 5 tầng sẽ > 24 B (vd 56 B); đo được **24** |
| `virtual` ⇒ `__vmi` | `VD` sẽ = 24 B; đo được **40** |
| đa kế thừa ⇒ `__vmi` | `K` sẽ ≤ 24 B; đo được **56** |
| `_ZTS` không gộp | 5 tầng sẽ có cặp trùng tên; đo được **0** cặp |
| `dynamic_cast` có tác dụng | ca âm sẽ không null; đo được **null** ở 2/2 |

## 6. Lỗi phép đo — **hai** lỗi, và lỗi thứ hai nguy hiểm hơn

| # | Lỗi | Triệu chứng |
|---|---|---|
| 1 | Hàm ảo chỉ **khai báo** (`virtual ~A();`) ⇒ vtable/dtor không phát | `undefined reference to 'D::~D()'` suốt **cả năm** cây — trông như "cây sâu không biên dịch được", thực ra chỉ thiếu thân hàm |
| 2 | Tiêu chí viết `all(...)` trên **danh sách rỗng** | `VT-TI-DUNG DAT 0/0` — **ba** khẳng định **ĐẠT** trong khi **không đo được gì**. Tôi chỉ phát hiện vì đọc số `0/0`, không vì dòng `DAT` |
| 3 | `static_cast<V*>(&t)` — chuyển `T*` sang kiểu không liên quan | viết nhầm; sửa thành `reinterpret_cast<void**>(&t)` |
| 4 | Patch bằng script có chuỗi ba-nháy lồng nhau | **SyntaxError**, patch **không chạy**, tôi tưởng đã sửa — phải chuyển sang `edit` |

Lỗi #2 là **cùng họ** với lỗi `sizes()` ở P1: phép đo rỗng, **không lỗi, không cảnh báo**, và **tự
động đạt**. Nay có khẳng định riêng `CO-SO-DO` / `CO-SO-SIZE` để **không được đạt khi rỗng**.

## 7. Tái lập

```bash
python3 theory/p3_zti_deep.py     # `zti_deep` (12/12) — cần clang++ + nm
```

Chạy **cả Windows lẫn Linux** (phần symbol cần `nm`; trên Windows dùng `nm` của LLVM nếu có trong
`PATH`, không thì các khẳng định `_ZTI` sẽ báo "không đo được" thay vì đạt oan).
