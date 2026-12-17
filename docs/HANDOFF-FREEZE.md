# 🧊 Iris TẠM ĐÓNG BĂNG — bàn giao cho đội Dev (`ivyc`)

> **Trạng thái:** Iris **dừng đo** từ hôm nay. Không có dòng nào ở [`UNWRITTEN.md`](UNWRITTEN.md) §1,
> §2, §5 còn mở mà Iris tự làm được. Việc tiếp theo **hoàn toàn** thuộc đội `ivyc`.
>
> **Người đọc:** đội `ivyc`. Đọc trang này **trước** [`NEXT-STEPS.md`](NEXT-STEPS.md).
>
> **Không đóng băng vì chán.** Đóng băng vì đo xong hết những gì **đo được một mình**. Đo tiếp bây
> giờ là đo lại thứ đã có số, trong khi `abi_fixtures.py` vẫn `0/30`.

## 1. Một câu

**Đặc tả đủ. Mã `0/30`.** → [READINESS.md](READINESS.md) có bảng đối chiếu đầy đủ.

```powershell
python verify.py                    # 43/45 Windows, 29/45 Linux — 0 dòng SAI
python theory/abi_fixtures.py       # 0/30 -> 30/30   <- CỔNG CỦA BẠN
python theory/vyn_lifetime_probe.py # 5/5 -> 0/5 GAP  <- CỔNG CỦA BẠN
```

## 2. Việc đầu tiên — **không cần Iris, không cần C++**

`python theory/vyn_lifetime_probe.py` in `5/5 GAP`, trong đó `copy_ctor_called` **đang crash
`0xC0000374`**. Đó là lỗi bộ nhớ trên máy Windows, **không** phải "thiếu vài byte ABI", và nó
**không cần** đợi A1/A2.

Chuỗi V độc lập hoàn toàn với ABI: chỉ cần `vyn-stage0`, không cần `cl.exe`, không cần WSL.

| Bước | Việc | Tài liệu |
|---|---|---|
| **V1** | copy ctor khai báo phải **thật sự được gọi** | [HANDOFF-DROP-GLUE.md](HANDOFF-DROP-GLUE.md) §5 |
| **V2** | drop glue đệ quy field + mảng | same §6 |
| **V3** | cú pháp gọi dtor (`this.e.~T()`) | [stdlib/NONTRIVIAL-ELEM-ABI.md](stdlib/NONTRIVIAL-ELEM-ABI.md) §2.2 |
| **V4** | move constructor | same §2.2(d) |

**V1 → V2 là bắt buộc, không phải khuyến nghị.** Đảo lại làm trạng thái **tệ hơn hôm nay**.

## 3. Việc thứ hai — chuỗi A, `0/30`

Cả 30 dòng đỏ nằm trong **hai file**:

| Lỗi | `file:dòng` | Sinh ra |
|---|---|---|
| struct by-value mangle thành `H` | `selfhost/codegen/emitter.vyn:2081-2084` | 15/30 |
| thiếu `byval`/`sret`/phân loại | `selfhost/codegen/emitter.vyn:5088-5129` | 15/30 |
| thiếu callconv `A` sau `Y` | [ABI-SYMBOLS.md](ABI-SYMBOLS.md) §3 B2 | cả 30 symbol |

**A1+A2 cấm tách đợt** — chúng chia sẻ đúng một hàm phân loại aggregate, sửa một cái thì chương
trình vẫn không chạy.

## 4. Bạn **không** phải đo lại gì

Đây là toàn bộ những gì Iris đã đo xong. Nếu một câu trong mô tả của bạn mâu thuẫn với số ở đây,
**số thắng** — và báo để Iris sửa.

| Mảng | Đã đặc tả | Khẳng định |
|---|---|---|
| Mã kiểu, 12 kiểu builtin (2 ABI) | [TEMPLATE-MANGLING.md](TEMPLATE-MANGLING.md) §2A | `g9_type_codes` |
| Mangling thật 4 nền + ODR/COMDAT | same §1, §3, §5 | `g9_mangling`, `odr_msvc` |
| `T*`/`T&`/`const` + **kiểu hàm** | [FN-TYPE-MANGLING.md](FN-TYPE-MANGLING.md) | `fn_type_codes` 13/13 |
| Mã con trỏ thành viên | [PMF-CODE.md](PMF-CODE.md) | `pmf_code`, `pmf_code_xcheck` |
| Truyền PMF — Itanium | [PMF-PASSING.md](PMF-PASSING.md) | `pmf_passing` |
| Truyền PMF — MSVC | [PMF-MSC.md](PMF-MSC.md) | `pmf_msvc` |
| `byval`/`sret` 17 hình dạng | [HANDOFF-G2-G4.md](HANDOFF-G2-G4.md) §5 | `abi_fixtures` (bảng vàng) |
| aggregate có `float` | [FLOAT-AGGREGATE.md](FLOAT-AGGREGATE.md) | `float_aggregate` |
| struct của lớp **kế thừa ảo** | [VBASE-STRUCT.md](VBASE-STRUCT.md) | `vbase_struct` |
| `__stdcall`/`__fastcall` x86 | [STDCALL-X86.md](STDCALL-X86.md) | `stdcall_x86` |
| vtable hai nền + `_ZTI` | [ABI-VTABLE.md](ABI-VTABLE.md) | `linux_golden` |
| RTTI cây sâu (`__si`/`__vmi`) | [RTTI-DEEP.md](RTTI-DEEP.md) | `zti_deep` 12/12 |
| `string`/`vector`/`span`/`unique_ptr` | [stdlib/STRING-VEC-ABI.md](stdlib/STRING-VEC-ABI.md) | `stl_parity` 54/54 |
| Bố cục libc++ | [LIBCXX-LAYOUT.md](LIBCXX-LAYOUT.md) | `libcxx_layout` |
| `tuple` | [TUPLE-LAYOUT.md](TUPLE-LAYOUT.md) | `tuple_layout` |
| `std::function` SBO + chi phí | [STDFN-SBO.md](STDFN-SBO.md), [STDFN-COST.md](STDFN-COST.md) | `stdfn_sbo`, `stdfn_cost` |
| `unique_ptr<T[]>` + ký tự rộng | [WIDE-TYPES.md](WIDE-TYPES.md) | `wide_types` 10/10 |

## 5. Bốn điều đã làm tài liệu Iris **sai** — đừng lặp

1. **Struct by-value là TÊN, không phải bố cục.** `Big` → `3Big`, không phải `H`.
2. **`long` 8 byte trên Linux** (`l`), `long long` cũng 8 nhưng mã **`x`**. Hai mã một độ rộng.
3. **x86 Linux `sret` MỌI struct**, kể cả 1 byte — không có `EAX:EDX` như MSVC x86.
4. **`wchar_t` 2 B trên MSVC nhưng 4 B trên Itanium** — theo **họ ABI**, không theo bit-ness.

Và: **chạy compiler trước, viết tài liệu sau.** Bốn lần Iris suy luận từ đọc spec đều bị phép đo bác.
Lần thứ năm (`char8_t` "trùng mã `unsigned char`") Iris in đậm vào tài liệu **trước khi đo** — và sai.

## 6. Iris còn nợ gì — và tại sao chưa làm

Không cái nào chặn L0/L1. Mỗi dòng ghi **chờ chính xác cái gì**:

| Thứ | Chờ |
|---|---|
| `arc_ptr` bố cục 8+8 + thứ tự bộ nhớ (A8) | `spawn`/thread — Olympia §6.4 |
| Chi phí gọi Vyn↔C++ (mặt cắt #6) | mã #2 và #4 của bạn xong |
| `#pragma pack`/bitfield/`alignas` (G10) | ba điều kiện ở [PACK-BITFIELD.md](PACK-BITFIELD.md) |
| Unwind đủ chính xác | runtime/borrow-check thật |
| `char8_t` như kiểu hạng nhất | **việc Vyn (F11)**, không phải ABI |

## 7. Khi nào Iris mở lại

Đóng băng **không** phải giải thể. Iris mở lại khi có **hành vi mới để đo**, không phải khi có người
nhờ viết thêm:

| Điều kiện | Vì sao cần đo lại |
|---|---|
| `abi_fixtures.py` > `0/30` | từ `1/30` trở lên là có chương trình chạy được → mặt cắt #6 (chi phí gọi) **đo được lần đầu** |
| Có fixture L2/L3 thật | vtable/RTTI xuyên biên chỉ kiểm được bằng chạy thật, không bằng IR |
| `spawn`/thread có thiết kế | mở A8 (`arc_ptr`) — hôm nay viết là đặc tả **không thể phản chứng** |
| D3 chốt RTTI của dự án | L3 mở hay đóng hẳn |

**Cách mở lại:** mở một dòng ở [`UNWRITTEN.md`](UNWRITTEN.md) §1 với **câu hỏi đo được**, không
với "viết thêm tài liệu". Quy tắc cũ vẫn giữ: *không có đặc tả nào không kèm phép đo.*

## 8. Cam kết giữ nguyên khi đóng băng

- `verify.py` **45 khẳng định**, `0` dòng SAI trên cả hai nền. Mọi số trong tài liệu đọc lại được.
- Mỗi trang đặc tả có mục **"Hệ quả cho ABI"** + mục **"Phản chứng"** (nếu sai thì đo ra cái gì).
- Mỗi trang có mục **"Lỗi phép đo"** ghi lại chính lỗi của Iris — để lần sau không lặp.
- Iris **không** sửa mã Vyn. `mangle_args`, `emitter.vyn`, backend Itanium là việc của `ivyc`.

> **Nếu bạn thấy tài liệu Iris sai:** đừng tự sửa `docs/`. Chạy phép đo, gửi output. Nếu output
> khác tài liệu thì **output thắng** và Iris sửa — đó là toàn bộ lý do Iris tồn tại.
