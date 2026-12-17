# G10 — `#pragma pack`, bitfield, `alignas`: trạng thái **bất định** (đóng băng)

> **Nợ G10** trong [`ABI-MAP.md`](ABI-MAP.md) §3 (mức **S2** — chỉ chặn trường hợp biên).
>
> **Quyết định: ĐÓNG BĂNG.** `#pragma pack(1)`, bitfield, `alignas(32)` là ba tính năng **bị
> đóng băng**. Vyn có thể triển khai hoặc không — và tài liệu này ghi lại **trạng thái bất định**
> đó, thay vì giả vờ đã chốt, hoặc giả vờ đã từ chối.
>
> Đây **không** phải "chưa làm kịp". Là cách nói đúng sự thật: *ba tính năng này chưa có quyết
> định, và cho tới khi có, chúng không được phép trở thành một phần của hợp đồng ABI.*

## 0. Vì sao "bất định" phải được viết ra

Ba lựa chọn thường gặp, cả ba đều sai:

| Cách nói | Vì sao sai |
|---|---|
| "Vyn hỗ trợ `#pragma pack`" | **Sai**, và làm người dùng đọc header C++ có pack mà tin rằng nó chạy đúng |
| "Vyn từ chối `#pragma pack`" | Cũng **chưa đúng** — chưa có kiểm nào thực hiện việc từ chối |
| Không viết gì | Tệ nhất: người đọc lấp chỗ trống bằng giả định. Giả định thường là "hỗ trợ" |

**Bất định** là lựa chọn thứ tư, và là lựa chọn đúng: nói rõ *chưa chốt*, nói rõ *hệ quả* nếu
dùng, và nói rõ *ai có quyền chốt*.

## 1. Trạng thái từng tính năng

| Tính năng | Trạng thái | Đo được không | Hệ quả nếu người dùng gặp phải hôm nay |
|---|---|---|---|
| `#pragma pack(n)` | 🧊 **bị đóng băng — bất định** | Có (`offsetof`) | Header C++ pack(1) và Vyn đọc theo pack chuẩn ⇒ **đọc lệch bit**, không có triệu chứng sớm |
| bitfield (`unsigned x : 3`) | 🧊 **bị đóng băng — bất định** | Có (`offsetof` + đọc bit) | Thứ tự bit và vị trí bit là **do compiler**, Vyn chưa mô tả ⇒ giá trị rác |
| `alignas(N)` / thuộc tính căn chỉnh | 🧊 **bị đóng băng — bất định** | Có (`alignof`) | `sizeof`/`alignof` lệch ⇒ mảng `T[N]` lệch bước ⇒ đọc sai phần tử thứ 2 trở đi |

Ba tính năng này **cùng một nhóm** vì cùng một lý do: chúng làm **bố cục không còn hàm của kiểu**,
mà là hàm của *(kiểu, pragma, thuộc tính, version compiler)*. Mọi bảng bố cục trong Iris — kể cả
bảng vàng 17 hình dạng của `HANDOFF-G2-G4.md` — **chỉ đúng khi không có ba thứ này**.

Điều này đã được ghi là nợ ở hai chỗ khác, và cả hai vẫn đúng:

- `docs/VERIFY.md` §4: *"**Không** chứng minh layout bitfield, `#pragma pack`, `alignas` (nợ G10) —
  bảng chỉ đúng…"*
- `docs/HANDOFF-G2-G4.md:342`: *"Bitfield, `#pragma pack`, `alignas` (G10) vẫn ngoài phạm vi"*

## 2. Vì sao đóng băng, không phải triển khai ngay

| Lý do | Cơ sở |
|---|---|
| **Không ai chặn.** Mức S2 = chỉ chặn trường hợp biên; FFI vẫn chạy cho mọi trường hợp không pack | `ABI-MAP.md` §3 |
| **Đo rẻ, nhưng *làm đúng* thì không.** `offsetof` cho ra số ngay; nhưng để *đúng* cần mô hình pack của **hai** ABI, tương tác với bitfield endianness, và `alignas` trên từng nền | chính tài liệu này §1 |
| **Ba tính năng này không bao giờ đứng một mình.** `#pragma pack(1)` thường đi cùng `#pragma pack(pop)` và thường bọc struct có bitfield ⇒ làm một cái mà không làm cả ba thì vẫn sai | kinh nghiệm ngành, chưa đo |
| **Chưa có ca dùng thật nào đo được.** Chưa quét mã nguồn C++ thật để biết ba tính năng này phổ biến tới đâu ở **biên** (khác với `std::function`, đã đo 15 dự án) | **chưa đo** — đây là việc cần làm trước khi bỏ đóng băng |

## 3. Điều kiện bỏ đóng băng — phải đo được, không phải cảm giác

Đúng tinh thần "no contract without measurement", ba điều kiện:

1. **Đo độ phổ biến ở biên.** Quét mã nguồn thật (như `theory/std_function_usage.py` đã làm cho
   `std::function`): `#pragma pack` / bitfield / `alignas` xuất hiện bao nhiêu lần trong **chữ ký
   API công khai**, không chỉ trong nội bộ. Nếu chỉ nội bộ, bố cục không qua biên ⇒ tiếp tục đóng
   băng là đúng.
2. **Có mô hình pack của cả hai ABI.** `offsetof` trên `pack(1)`, `pack(2)`, `#pragma pack(push/pop)`
   lồng, cộng bitfield (thứ tự bit, zero-width, kiểu base khác nhau) — trên MSVC và Itanium.
3. **Có phản chứng viết được.** Ví dụ: *"nếu Vyn đọc struct `pack(1)` theo bố cục chuẩn thì
   `offsetof(S, b)` sẽ là 8 thay vì 1; đo được 1 ⇒ bố cục chuẩn là sai."*

Cho tới khi cả ba đúng: **trạng thái là bất định, và phải được nói là bất định.**

## 4. Cái phải làm **ngay** dù đóng băng: từ chối rõ

Đóng băng là quyết định về **thiết kế**, không phải giấy phép để **im lặng**:

```text
Header C++ co #pragma pack / bitfield / alignas  ->  Vyn phai BAO LOI "G10: khong ho tro",
                                                     khong duoc doc theo bo cuc chuan
```

Đây là khoảng trống **duy nhất** được phép sửa khi vẫn giữ đóng băng: biến một sai sót **im lặng**
thành một lỗi **ồn ào**. Cùng logic với G9 (`TEMPLATE-MANGLING.md` §5). Chưa có kiểm nào thực hiện
việc này — đó là **nợ trong nợ**, và được ghi ở đây để không bị lãng quên.

## 5. Phản chứng

| Kết luận | Nếu **sai** thì đo ra |
|---|---|
| Đóng băng là chấp nhận được | Ba tính năng này xuất hiện **thường xuyên ở chữ ký API công khai** (đo như `std_function_usage.py`); khi đó đóng băng chặn quá nhiều ca thật ⇒ phải nâng ưu tiên |
| Mức S2 là đúng | Có ca thật mà struct pack qua biên làm FFI **không chạy** ⇒ mức phải là S0/S1 |
| Bảng bố cục hiện tại đúng | Một struct trong bảng vàng có bitfield/pack mà `clang` cho `offsetof` khác đi ⇒ bảng đó phải có ghi chú phạm vi |

## 6. Tái lập

Khi có người bỏ đóng băng, việc đầu tiên là **đo**, không phải code:

```powershell
# do nay chua co; day la viec phai lam (dieu kien 1 o §3)
python theory/pack_usage.py
```

Chưa có script nào cho G10, và điều đó **đúng**: chưa có gì để đo ngoài dự định. Viết script đo chỉ
có nghĩa khi ai đó muốn bỏ đóng băng.
