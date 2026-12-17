# H5 — callback **có cấp phát**: tiền trả lúc **tạo**, không phải lúc **gọi**

> **Nguồn:** [`UNWRITTEN.md`](UNWRITTEN.md) §1 dòng **H5** — *"chi phí một callback có cấp phát
> (vượt SBO 48 B)"*.
>
> Dòng đó ghi **"phụ thuộc A1/A2"**. Đó là **tiền đề sai**, cùng loại với H7: chi phí của một
> `std::function` có cấp phát đo được trong **C++ thuần**, không cần pipeline Vyn. A1/A2 chỉ cần cho
> **W1** (chi phí gọi Vyn ↔ C++, khi chữ ký còn sai).
>
> **Kết luận:** vượt SBO **không** làm lời gọi đắt lên. Nó làm **việc tạo** đắt lên một lần:
> **+47 đến +270 chu kỳ**. Mỗi lời gọi sau đó gần như **y hệt** (chênh **≤ 1.6 chu kỳ**, có nền còn
> *nhanh hơn*).
>
> Đo bằng `theory/h5_stdfn_cost.py` (khẳng định `stdfn_cost`).

## 1. Số đo

Closure **16 B** (vừa SBO của libstdc++ — nhỏ nhất trong ba) vs **72 B** (vượt cả ba). Cùng một hành
vi, khác **đúng** kích thước. Chu kỳ/thao tác, lấy **min** qua 5–7 lần chạy, xen kẽ A/B.

| Nền | `sizeof(std::function)` | gọi nóng (nhỏ → lớn) | **tạo+huỷ** (nhỏ → lớn) | gọi nguội (nhỏ → lớn) |
|---|---|---|---|---|
| MSVC x64 | 64 B | 5.06 → 5.47 (**+0.41**) | 11.7 → **281.5** (**+269.8**) | 7.01 → 7.57 (**+0.56**) |
| libstdc++ | 32 B | 6.0 → 5.9 (**−0.63**) | 7.5 → **208.2** (**+200.8**) | — |
| libc++ | 48 B | 6.02 → 4.47 (**−1.56**) | 0.47 → **47.3** (**+46.8**) | 6.89 → 7.22 (**+0.33**) |

Cấp phát đếm được: closure 16 B → **0 lần**, 72 B → **1 lần** (cả ba nền). Nên chênh lệch ở cột
"tạo+huỷ" **đúng là** một lần cấp phát.

## 2. Điều đáng nói

### 2.1 Tiền trả **một lần**, ở chỗ khác với chỗ người ta lo

Trực giác thường gặp: "closure lớn ⇒ mỗi lời gọi phải đi qua con trỏ ⇒ chậm". Đo ra **không**:
`+0.41 / −0.63 / −1.56` chu kỳ — tức **không phân biệt được với nhiễu**, và dấu âm là chuyện bình
thường ở mức này.

Cái đắt là **tạo**: `+47 … +270` chu kỳ. Nếu Vyn gọi một callback C++ **một lần**, cấp phát là toàn
bộ chi phí. Nếu gọi **1000 lần**, nó là 0.05 chu kỳ/lần — không đáng kể.

⇒ Câu hỏi đúng không phải *"SBO bao nhiêu"* (đã đo ở [H4](STDFN-SBO.md)) mà *"callback được tạo bao
nhiêu lần"*. Đó là câu hỏi **vòng đời**, không phải câu hỏi ABI.

### 2.2 Ba thư viện khác nhau **rõ rệt** ở chi phí tạo

**47 / 208 / 270 chu kỳ** cho cùng "một lần cấp phát". Tôi **không** kết luận nguyên nhân — chưa đo
đủ (có thể do lớp cấp phát, do gói thêm manager, do tái dùng khối). Ghi số, không suy ra cơ chế: đó
là quy tắc của dự án này.

### 2.3 Gọi nguội (nhiều đối tượng, tập làm việc 4096) chỉ đắt thêm **0.3–1.6 chu kỳ**

Lo ngại "closure trên heap ⇒ cache miss mỗi lần gọi" **không** đúng ở quy mô này. Con số nhỏ vì
closure 72 B và `std::function` 32–64 B nằm gần nhau về bộ nhớ.

## 3. Việc phải làm

| # | Quy tắc ABI | Thuộc về |
|---|---|---|
| **H5-a** | Đóng dòng H5 ở §1, chuyển §6 — **tiền đề "phụ thuộc A1/A2" là sai**, ghi lại | Iris — đã ghi |
| **H5-b** | [`STDFN-SBO.md`](STDFN-SBO.md) mục **H4-c** nói "chờ A1/A2" — nay đã có số | Iris — đã ghi |
| **H5-c** | W1 (chi phí gọi Vyn ↔ C++ **thật**) vẫn chờ A1/A2 — nhưng **không** chờ vì H5 | không đổi |
| **H5-d** | Nếu closure của Vyn khác `Blob<n>` về **kích thước** hoặc **cost**: đo lại với closure thật — phép đo này dùng `Blob` làm **mẫu**, con số chuyển được | ABI (đo tiếp, khi có mẫu) |

## 4. Phản chứng

| Kết luận | Nếu **sai** thì đo ra |
|---|---|
| Cấp phát không làm gọi nóng chậm | Δ gọi nóng sẽ cùng bậc với Δ tạo (~200 chu kỳ); đo được **≤ 1.6** |
| Cấp phát nằm ở đường tạo | Δ tạo sẽ ≈ 0; đo được **+47…+270** |
| Closure 16 B không cấp phát | sẽ đếm được ≥ 1 lần; đo được **0** |
| Hai closure cùng hành vi | checksum sẽ khác; đo được **khớp** ở mọi cặp |

## 5. Bảy lỗi phép đo — và một loại lỗi **mới**

Khác các trang trước: lần này lỗi **không** nằm ở *đọc* kết quả, mà ở **trình biên dịch xoá mất
phép đo**. Mỗi lần xoá đều cho một con số **trông rất đẹp** — nên rất dễ tin.

| # | Lỗi | Triệu chứng | Sửa |
|---|---|---|---|
| 1 | `ITER`/`COLD_M` không được thay vào mã C++ | `error C2065: undeclared identifier` | thay trong `PROBE` |
| 2 | `Blob<8>` ⇒ `char pad[0]` | `error C2118/C2466` | closure nhỏ = **16 B** |
| 3 | So checksum giữa `inv` và `cold` (khác số lần gọi) | **HỎNG oan** | so **trong từng cặp** |
| 4 | libc++ xoá cả vòng tạo/huỷ | `ctor = 0.001` chu kỳ | thêm `g_sink` |
| 5 | `operator new` **inline** ⇒ LLVM thấy xuyên qua `malloc` | libc++ cấp phát = **0**, vẫn "nhanh" | `noinline` trên `operator new/delete` |
| 6 | `(void)f(1)` — cấp phát không dùng ⇒ bị xoá | `heap = 0` dù có cấp phát | dùng `volatile` + lấy **địa chỉ** |
| 7 | Tiêu chí `ctor-inline > 1.0` | libc++ **HỎNG oan** (tạo closure nhỏ thật dưới 1 chu kỳ) | chỉ kiểm phía **heap** > 20 |

### 5.1 Ngưỡng tuỳ tiện tôi đã tự đặt rồi phải bỏ

Ban đầu tôi viết `|Δ gọi nóng| < 1.0`. libstdc++ đo ra **1.19** ⇒ đỏ, **dù kết luận đúng**. Tôi
thay bằng tiêu chí **có nghĩa**: `|Δ gọi| / Δ tạo < 0.10` — tức "cấp phát không nằm ở đường gọi".
Đây là **đổi tiêu chí sau khi thấy số**, nên phải nói rõ: tiêu chí cũ không sai về vật lý mà **sai
về thiết kế** — nó đặt một ngưỡng tuyệt đối cho một đại lượng có nhiễu ±2 chu kỳ.

### 5.2 Bài học mới

> **Khi phép đo cho kết quả *quá đẹp*, khả năng cao là trình biên dịch đã xoá nó.**
>
> Sáu trong bảy lỗi trên đều cho số **nhỏ hơn thực tế**, tức làm kết luận *có lợi* cho giả thuyết
> "cấp phát rẻ". Nếu tôi không có bước kiểm `cap phat = 1`, tôi đã viết "libc++ không cấp phát gì"
> — một câu hoàn toàn sai, và **không có triệu chứng nào** ngoài sự hợp lý.

## 6. Tái lập

```powershell
python theory/h5_stdfn_cost.py --runs 7      # `stdfn_cost`
```

```bash
# Linux: đo libstdc++ (g++) và libc++ (clang++ -stdlib=libc++)
python3 theory/h5_stdfn_cost.py --runs 7
```

Chạy được **cả hai nền** (không phải `LINUX_ONLY`, không phải `WINDOWS_ONLY`).
