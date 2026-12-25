# Iris đã đủ ABI chưa? — trả lời bằng số, không bằng cảm giác

> **Câu hỏi:** *Iris đã viết đủ lượng ABI cho mức tương thích **cơ bản** hiện tại chưa — hay đội
> `ivyc` còn lâu?*
>
> **Trả lời một dòng:** **Về đặc tả: đã đủ hết những gì đo được. Về mã: `ivyc` còn nguyên — `0/30`
> fixture, `0/4` bước A xong.** Iris không còn chặn ai; đội đang chặn chính mình.
>
> Trang này **không** dạy ABI. Nó chỉ đối chiếu *cái đã viết* với *cái cần để chạy*. Mọi con số đọc
> được bằng `python verify.py` và `python theory/abi_fixtures.py`.

## 1. Bảng đối chiếu — 7 mặt cắt ABI

[`ABI-MAP.md`](ABI-MAP.md) §1 chia ABI thành 7 mặt cắt. Đây là trạng thái **đặc tả** so với
**mã**, hai cột khác nhau và đừng lẫn:

| # | Mặt cắt | Đặc tả Iris | Mã `ivyc` | Chặn L0/L1? |
|---|---|---|---|---|
| 1 | Bố cục struct/thừa kế | 🟢 **đủ** — struct thuần, `MSVC`/`Itanium` thừa kế ảo ([VBASE-STRUCT.md](VBASE-STRUCT.md)) | 🔴 đa kế thừa đa hình sai | chặn L1 |
| 2 | Symbol / mangling | 🟢 **đủ** — R1–R5 template, kiểu hàm, PMF, ký tự rộng ([TEMPLATE-MANGLING.md](TEMPLATE-MANGLING.md), [FN-TYPE-MANGLING.md](FN-TYPE-MANGLING.md), [PMF-CODE.md](PMF-CODE.md), [WIDE-TYPES.md](WIDE-TYPES.md)) | 🔴 A1/A5 chưa làm | **chặn L0** |
| 3 | Vtable / RTTI | 🟢 **đủ** — `_ZTV`/`_ZTI` 3 hình dạng, cây sâu ([ABI-VTABLE.md](ABI-VTABLE.md), [RTTI-DEEP.md](RTTI-DEEP.md)); `??_7`/`??_G` đo xong | 🔴 A3/A4/A7 chưa làm | chặn L2 |
| 4 | Calling convention | 🟢 **đủ** — 17+9 hình dạng × 4 nền: `byval`/`sret`/`coerce`/`inalloca` ([HANDOFF-G2-G4.md](HANDOFF-G2-G4.md), [FLOAT-AGGREGATE.md](FLOAT-AGGREGATE.md), [VBASE-STRUCT.md](VBASE-STRUCT.md), [PMF-PASSING.md](PMF-PASSING.md), [PMF-MSC.md](PMF-MSC.md)) | 🔴 A2/A6 chưa làm | **chặn L1** |
| 5 | Exception / unwind | 🟡 **cố ý mỏng** — [EXCEPTION-POLICY.md](EXCEPTION-POLICY.md) tạm chốt | ⚪ chưa | chặn L3 |
| 6 | Chi phí gọi | 🟡 **một phần** — `std::function`/callback đo xong ([STDFN-COST.md](STDFN-COST.md)); M1 (scalar) đo được trên 0.7.0: Linux T2/T3/T4/T3c/T5c + Windows T4/T3c/T5 chạy đúng 31/31, nhưng **A2/A4 chưa đạt ⇒ chưa phân biệt được** ([ABI-CALL-COST.md](ABI-CALL-COST.md) §10) | ⚪ T2/T3 Windows chờ A1/A2; `Pair`/L2 chờ A6/L2 | không |
| 7 | Bố cục kiểu STL | 🟢 **đủ** — `stl_parity` 54/54, `string`/`vector`/`tuple`/`unique_ptr`/libc++ ([H3](LIBCXX-LAYOUT.md), [H7](TUPLE-LAYOUT.md), [WIDE-TYPES.md](WIDE-TYPES.md)) | — | không |

**Năm trên bảy mặt cắt đặc tả đã đủ.** Hai cái còn lại (#5, #6) **không phải việc Iris**: #5 chờ
runtime thật; #6 đã có phép đo M1 (một phần, scalar — chưa kết luận được), phần còn lại chờ
A1/A2/A6 + L2.

## 2. Bảng đối chiếu — bốn mức tương thích

| Mức | Nghĩa | Đặc tả | Mã | Fixture |
|---|---|---|---|---|
| **L0** | hàm tự do không mang kiểu class | 🟢 | 🔴 | `0/30` |
| **L1** | struct by-value, tham chiếu, con trỏ | 🟢 | 🔴 | `0/30` |
| **L2** | gọi ảo xuyên biên | 🟢 | 🟡 Linux: A7 chạy thật trừ chuỗi dtor base (L-F4); Windows 🔴 | **Linux 20/21** (`abi_l2_linux.py`) |
| **L3** | RTTI / `dynamic_cast` | 🟢 (đo xong) | 🔴 | chưa có (chờ D3) |

`theory/abi_fixtures.py` hôm nay: **`0/30 dong dat, 30 dong do`**.
Kiểm lại trên Vyn 0.7.0 (2026-12-24): vẫn `0/30`, `vyn_lifetime_probe.py` vẫn `5/5 GAP`.
Cổng Linux mới: `abi_fixtures_linux.py` `0/30` (symbol Itanium 30/30 đúng, IR 0/30 — thiếu A6),
`abi_crosslink_linux.py` `28/30` (chỉ `U24` sai thật khi link + chạy với g++), và
**`abi_l2_linux.py` `20/21`** (fixture L2 thật: 9/9 lời gọi ảo hai chiều, `_ZTV`/`_ZTI`/`_ZTS`/
`_ZThn16_` + slot dtor đúng; chỉ `dtor_base` đỏ vì `~DB` của Vyn không gọi `~DA` — L-F4).

Không một dòng nào trong 30 dòng đó đỏ vì **thiếu đặc tả**. Cả ba nguyên nhân đều đã có đặc tả
từ trước khi việc này được hỏi:

| Nguyên nhân | Đã đặc tả ở | Iris còn gì để làm |
|---|---|---|
| struct by-value mangle thành `H` (`emitter.vyn:2081-2084`) | [ABI-SYMBOLS.md](ABI-SYMBOLS.md) §3 B2 | **không** |
| thiếu `byval`/`sret` (`emitter.vyn:5088-5129`) | [HANDOFF-G2-G4.md](HANDOFF-G2-G4.md) §5 | **không** |
| thiếu callconv `A` sau `Y` | [ABI-SYMBOLS.md](ABI-SYMBOLS.md) §3 B2 | **không** |

Ba lỗi này sinh ra **15/30**, **15/30**, và **30/30** symbol. Chúng nằm trong **hai file**, đã có
`file:dòng`, đã có lệnh đo lại.

## 3. Vì sao "còn lâu" — và cái đó **không** phải lỗi Iris

Nếu đặc tả đã đủ, tại sao `ivyc` vẫn `0/30`? Ba lý do, xếp theo sức nặng:

| # | Lý do | Bằng chứng |
|---|---|---|
| 1 | **Chuỗi V (vòng đời giá trị) gần như không nhúc nhích** — `5/5` lỗ hổng còn, trong đó `copy_ctor_called` **đang crash** `0xC0000374` | `theory/vyn_lifetime_probe.py` in 5 dòng `GAP` |
| 2 | **A1+A2 chưa bắt đầu**. Chúng **cấm tách đợt**, nên đây là một đợt lớn chứ không phải hai việc nhỏ | [NEXT-STEPS.md](NEXT-STEPS.md) §3 |
| 3 | **Linux là ABI thứ hai song song**, không phải "làm sau" — A5/A6/A7 nằm ngang hàng A1/A2 | [FOR-DEV-TEAM.md](FOR-DEV-TEAM.md) §3b |

Chuỗi V độc lập hoàn toàn với ABI: **không cần C++, không cần toolchain MSVC, không cần Iris**.
Nó có thể chạy hôm nay bằng `vyn-stage0` trần. Việc nó chưa chạy **không** phải vì thiếu đặc tả.

## 4. Cái Iris thật sự còn nợ

Không phải "nhiều" — và không cái nào chặn L0/L1:

| Thứ | Trạng thái | Chặn gì |
|---|---|---|
| `arc_ptr` bố cục 8+8 + thứ tự bộ nhớ (A8) | ⚪ chờ `spawn`/thread — [NEXT-STEPS.md](NEXT-STEPS.md) §3 | không |
| `#pragma pack`/bitfield/`alignas` (G10) | 🧊 đóng băng, ba điều kiện mở ([PACK-BITFIELD.md](PACK-BITFIELD.md)) | không |
| Chi phí gọi Vyn↔C++ (mặt cắt #6) | 🟡 **đã đo một phần (M1, scalar)** — chưa kết luận "rẻ hơn"; A2/A4 chờ mã/L2 ([ABI-CALL-COST.md](ABI-CALL-COST.md) §10) | không |
| `char8_t` như kiểu hạng nhất | ⛔ **việc Vyn (F11)**, không phải ABI | không |

Ba dòng đầu đã ghi rõ **chờ cái gì**. Không dòng nào là "Iris lười".

## 5. Quy tắc "§1 và §5 phải ngắn dần" — đã chạy

[`UNWRITTEN.md`](UNWRITTEN.md) §7 đặt quy tắc đó. Kiểm nó có thật không:

| Đợt | §1 (viết được ngay) | §5 (Iris nhận nợ) | §2 (đo một phần) |
|---|---|---|---|
| Trước đợt này | 7 dòng H1–H7 | 4 dòng | 4 dòng P1–P4 |
| **Nay** | **0 chưa đóng** (7/7 đóng) | **1 dòng** — và dòng đó **không phải việc Iris** | **0 chưa đóng** (4/4 đóng) |

Đóng thêm 5 khẳng định lớn kể từ lần kiểm trước: `vbase_struct`, `pmf_msvc`, `zti_deep`,
`wide_types` — và `wide_types` tìm ra **bốn chỗ tài liệu cũ sai** (`_W`/`_S`/`_U`/`_Q` không tồn
tại; mã thật là `w`/`Ds`/`Di`/`Du`).

## 6. Kết luận — nói thẳng

**"Đủ cho tương thích cơ bản chưa?"** — **Đặc tả: đủ. Mã: chưa có gì.**

Nếu đội `ivyc` hỏi *"còn phải chờ Iris đo gì nữa mới làm A1+A2?"* thì câu trả lời là **không chờ
gì**. Hai lỗi trong `emitter.vyn` đã có `file:dòng`, đã có bảng vàng 4 nền, đã có fixture
`0/30 → 30/30` làm cổng nghiệm thu.

Nếu hỏi *"Iris còn phải viết gì?"* thì: **chỉ còn những thứ đang chờ người khác** (§4). Iris đã
hết việc đo được một mình.

**Chỗ đáng lo không phải Iris mà là chuỗi V.** `copy_ctor_called` đang **crash**. Đó là `0xC0000374`
trên máy Windows, không phải "thiếu vài byte ABI" — và nó **không cần** đợi A1/A2 để sửa.

## 7. Tự kiểm

Trang này **không** có khẳng định riêng, và cố ý: mọi con số ở trên **đọc lại được** bằng hai lệnh
có sẵn, nên thêm một bản sao chỉ tạo thêm chỗ lạc hậu.

```powershell
python verify.py                    # 43/45 Windows, 29/45 Linux — 0 dòng SAI
python theory/abi_fixtures.py       # 0/30 -> 30/30   (cổng chuỗi A)
python theory/vyn_lifetime_probe.py # 5/5 -> 0/5 GAP  (cổng chuỗi V)
python theory/abi_l2_linux.py       # 20/21 -> 21/21  (L2 vtable/RTTI/thunk Linux)
```

Trang này **phải sửa** khi: `abi_fixtures.py` khác `0/30`, hoặc một dòng §1/§2/§5 của
[`UNWRITTEN.md`](UNWRITTEN.md) được mở lại.
