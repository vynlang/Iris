# Thứ tự công việc còn lại — một trang, không duyệt

> **Dành cho:** đội phát triển `ivyc` và bất kỳ ai tiếp quản Iris.
> **Trả lời một câu:** *việc tiếp theo là gì, sau nó là gì, và cái gì chờ cái gì?*
>
> Trang này **không** lặp lại nội dung kỹ thuật. Mỗi bước trỏ về tài liệu đã viết. Nó chỉ
> giữ **thứ tự** — thứ dễ sai nhất và cũng không có ở đâu khác, vì mỗi handoff chỉ biết
> phần của mình.
>
> Đo trên: Vyn 0.6.0 (`dec8e07`), `vyn-stage0.exe`, `clang++ 21.1.6`, `cl.exe 19.51.36248`,
> x64 + x86. Trạng thái của hai chuỗi V và A **không** phải điều trang này tự khai: chúng
> được `python verify.py` in ra ở hai dòng INFO `vyn` và `life`, và
> `theory/vyn_lifetime_probe.py` in `CHG` cho từng lỗ hổng vừa được vá. Khi những dòng đó
> đổi, trang này phải đổi theo — đó là lý do chúng không phải khẳng định chặn.

## 0. Một trang, năm phút (đọc trước tiên)

Nếu bạn chỉ có năm phút và phải biết **sửa chỗ nào**, đây là bảng đó. Mỗi dòng là một việc
**đang đỏ**, có `file:dòng` trong kho `ivyc`, và có lệnh đo lại sau khi sửa.

| # | Việc | Ở đâu | Đo lại bằng | Ai |
|---|---|---|---|---|
| 1 | copy ctor bị bỏ qua (**đang crash** `0xC0000374`) | [HANDOFF-DROP-GLUE.md](HANDOFF-DROP-GLUE.md) §5 | `python theory/vyn_lifetime_probe.py` | đội Vyn, **hôm nay**, không cần C++ |
| 2 | drop glue field/mảng chưa đệ quy (rò rỉ) | same §6 | same | đội Vyn |
| 3 | struct by value mangle thành `H` (int) → symbol trùng | `selfhost/codegen/emitter.vyn:2081-2084` | `python theory/abi_fixtures.py` | đội Vyn |
| 4 | chữ ký thiếu `byval`/`sret`/phân loại → **sai dữ liệu im lặng** | `selfhost/codegen/emitter.vyn:5088-5129` | same | đội Vyn |
| 5 | thiếu đoạn callconv `A` sau `Y` → không bao giờ trùng symbol clang | [ABI-SYMBOLS.md](ABI-SYMBOLS.md) §3 B2 | same | đội Vyn |
| 6 | `T&`/`const T&`/`T*` dùng chung một mã → overload link nhầm | [ABI-SYMBOLS.md](ABI-SYMBOLS.md) §3 B3 | A1 | đội Vyn |
| 7 | `this.e.~T()` là **lỗi cú pháp** | [stdlib/NONTRIVIAL-ELEM-ABI.md](stdlib/NONTRIVIAL-ELEM-ABI.md) §2.2 | `verify.py` dòng `life` | đội Vyn |

`0/30 dong dat` của `theory/abi_fixtures.py` hôm nay = **dòng 3+4+5**. Tách ra thì không
đúng: dòng 3 sinh ra 15/30, dòng 4 sinh ra 15/30 còn lại, và dòng 5 nằm trong cả 30 symbol.
Vì vậy A1 (mangle) và A2 (`byval`/`sret`) **cấm tách đợt** (§2).

## 1. Bốn chuỗi độc lập

Không phải một hàng đợi, mà **bốn chuỗi** chạy song song được. Các chuỗi giao nhau ở đúng
ba điểm, mỗi điểm ghi rõ bên dưới: S cần V (§3), M cần A (§4), và cả ba cùng đụng cây
`ivyc` nên phải xếp đợt commit chung (§1, mục *Phụ*).

| Chuỗi | Vì ai | Đóng cái gì | Bước |
|---|---|---|---|
| **V** — vòng đời giá trị | lập trình viên Vyn, cả khi **không** dùng C++ | crash `0xC0000374` + rò rỉ | V1 → V2 → V3 → V4 |
| **A** — ABI / mangling | FFI sang C++ | L0/L1/L2 | A1 → A2 → A3 → A4 |
| **S** — thư viện chuẩn | API của std Vyn | `vector<T>` không trivial, `Map`/`Deque` | S1 → S2 |
| **M** — đo chi phí | phát biểu "rẻ hơn Rust/Zig" | lời hứa chưa kiểm được | M1 → M2 |

**V độc lập hoàn toàn với A.** Chuỗi V không cần C++, không cần ABI, không cần toolchain
MSVC. Đây là điểm quan trọng nhất của trang: một đội chỉ có `vyn-stage0` vẫn làm được toàn
bộ chuỗi V hôm nay.

**A chặn M.** Chi phí gọi chỉ đo được khi chương trình **link và chạy** — tức A1/A2 xong.
**S chờ V.** `vector<T>` không trivial cần drop glue (V2), cú pháp gọi dtor (V3), move ctor
(V4).

## 2. Chuỗi V — vòng đời giá trị (làm được hôm nay, không cần C++)

| Bước | Nội dung | Tài liệu | Trạng thái |
|---|---|---|---|
| **V1** | copy ctor khai báo phải **thật sự được gọi** (`Buf b = a;`) | [HANDOFF-DROP-GLUE.md](HANDOFF-DROP-GLUE.md) §5 | 🔴 đang crash |
| **V2** | drop glue đệ quy cho field + mảng | same §6 | 🔴 |
| **V3** | cú pháp gọi dtor tường minh (`this.e.~T()`) | [stdlib/NONTRIVIAL-ELEM-ABI.md](stdlib/NONTRIVIAL-ELEM-ABI.md) §2.2(b) | 🔴 lỗi cú pháp |
| **V4** | move constructor được gọi | same §2.2(d) | 🔴 lỗi cú pháp |

**Thứ tự V1 → V2 là bắt buộc, không phải khuyến nghị.** Đảo lại làm trạng thái **tệ hơn
hôm nay**: V2 làm nhiều chỗ hơn chạy dtor, nên nếu copy semantics còn bit-copy thì mỗi chỗ
thêm glue là một chỗ mới có thể double free. Luận cứ đầy đủ ở
[HANDOFF-DROP-GLUE.md](HANDOFF-DROP-GLUE.md) §1.

V3 và V4 **không** phụ thuộc V1/V2 (V3 chạm `parser.vyn` §7.3; V4 thì **chưa ai định vị**)
nên có thể làm song song — nhưng chúng **không** có ích cho `vector<T>` cho tới khi V2 xong.

**Cổng:** [`theory/vyn_lifetime_probe.py`](../theory/vyn_lifetime_probe.py) — 5 dòng
`GAP`/`OK`/`CHG`. Hôm nay `5/5 lỗ hổng còn`. Một dòng đổi sang `CHG` là lúc cập nhật
`NONTRIVIAL-ELEM-ABI.md` §0/§8 và §0 của HANDOFF-DROP-GLUE.

**Phụ:** [docs/windows/FINDINGS-v0.6.0.md](windows/FINDINGS-v0.6.0.md) F1–F12 cùng chạm
cây `ivyc`; nếu một bản vá chạm cùng file với F nào thì xếp hai việc vào một đợt và chạy lại
fixture **một** lần thay vì hai.

## 3. Chuỗi A — ABI và mangling

| Bước | Nội dung | Tài liệu | Trạng thái |
|---|---|---|---|
| **A1** | mangle: `U<ten>@@` + `A` sau `Y` + `?A` cho struct return (G1+G2) | [HANDOFF-G2-G4.md](HANDOFF-G2-G4.md) §4 | 🔴 |
| **A2** | `byval`/`sret`/phân loại aggregate, x64 **và** x86 (G4) | same §5 | 🔴 |
| **A3** | `T*`/`T&`/`const` có mã riêng (G3); `_ZTV`→`??_7` + slot dtor `??_G` (G5) | [ABI-SYMBOLS.md](ABI-SYMBOLS.md) §5, [ABI-VTABLE.md](ABI-VTABLE.md) §2 | 🔴 |
| **A4** | đa kế thừa đa hình: vptr phụ + adjustor thunk (G6) | [ABI-MAP.md](ABI-MAP.md) §2.2 | 🔴 |

**A1+A2 phải làm cùng một đợt** — sửa một cái thì chương trình vẫn không link/chạy, nên
không nghiệm thu riêng được; chúng chia sẻ đúng một hàm phân loại aggregate.

**A1+A2 đóng ⇒ L0 và L1 mở.** A3+A4 đóng ⇒ L2. L3 (RTTI) là **quyết định D3 của dự án
chính**, không phải việc của đội — và A3 đóng thì L2 **không cần** RTTI (đã kiểm bằng probe
`vtable`).

**Cổng:** [`theory/abi_fixtures.py`](../theory/abi_fixtures.py) — hôm nay `0/30 dong dat`.
Khi in `30/30 dong dat` thì A1+A2 xong. Script thoát mã 1 khi còn dòng đỏ nên cắm thẳng CI
được.

## 4. Chuỗi S — thư viện chuẩn

| Bước | Nội dung | Điều kiện vào | Tài liệu |
|---|---|---|---|
| **S1** | `vector<T>` với `T` không trivial qua biên được | **V2+V3+V4** xong | [stdlib/NONTRIVIAL-ELEM-ABI.md](stdlib/NONTRIVIAL-ELEM-ABI.md) §6 |
| **S2** | `Map`/`HashMap`/`Deque` thuần Vyn, **không** hứa interop | **không phụ thuộc gì** | [stdlib/OWNERSHIP-ABI.md](stdlib/OWNERSHIP-ABI.md) §7 |

`string`, `string_view`, `span<T>`, `vector<T>` với `T` **trivial**, `Box`/`Box<T,D>` đã
chốt xong — không cần làm gì thêm
([STRING-VEC-ABI.md](stdlib/STRING-VEC-ABI.md) S1–S14, [OWNERSHIP-ABI.md](stdlib/OWNERSHIP-ABI.md) O1–O10).

**S2 không hứa interop vì có lý do đo được:** `map` 16 B và `unordered_map` 64 B trông dễ
bitcast nhất trong bảng, nhưng cái thiếu là ngữ nghĩa node/allocator, không phải kích thước
(`OWNERSHIP-ABI.md` §7). Hình dạng đơn giản không phải giấy phép.

## 5. Chuỗi M — đo chi phí

| Bước | Nội dung | Điều kiện vào | Kết quả hôm nay |
|---|---|---|---|
| **M0** | protocol v0: T0/T1/T5–T8, **không** có Vyn | ✅ xong | [ABI-CALL-COST.md](ABI-CALL-COST.md) §6 |
| **M1** | protocol v1: thêm **T2** (Vyn→C++) và **T4** (struct by-value) | **A1+A2** xong | 🚧 chờ |
| **M2** | protocol v2: T1/T3 gọi ảo | **A3+A4** xong (L2) | 🚧 chờ |

M0 đã trả lời được một nửa câu hỏi, và câu trả lời đó là ngưỡng cho Vyn:

- ranh giới gần như **miễn phí** (T7/T8 chênh T0 < 0.25 chu kỳ);
- giá của shim `extern "C"` là **+1.7…+2.2 chu kỳ/lời gọi** (T5−T7, T6−T8).

Nên M1 chỉ đứng nếu **T2 ≈ T0 + 0** trong khi T5 đã là T0 + 1.9. Nếu T2 > 6.9 thì tuyên bố
"Vyn rẻ hơn Rust" **sai** và phải viết lại — đó chính là mục đích của bộ đo này. Đây là bước
duy nhất có thể **bác bỏ** phát biểu trung tâm của Iris.

## 6. Cái chặn mọi thứ

| Việc | Ai | Trạng thái |
|---|---|---|
| **D3** — RTTI/L3 có mở trong 7.x không | **dự án chính**, không phải đội | ⏳ chờ |
| Máy có MSVC + clang | đội chạy `verify.py` | cần cho `crosslink`/`stl_parity` |
| Ảnh chụp cây mới hơn | Iris | mọi số liệu hiện từ `dec8e07`; đo lại khi cây đổi |

D3 **không** chặn bước nào đến hết A3. Nó chỉ chặn L3 và M2.

## 7. Cổng tự kiểm: cái nào đỏ nghĩa là gì

`python verify.py` — 10 khẳng định + 2 dòng INFO. **Không dòng INFO nào chặn**, vì chúng đo
Vyn hôm nay, không phải tuyên bố của tài liệu:

| Dòng | Đỏ/`GAP` nghĩa là | Sửa ở đâu |
|---|---|---|
| `toolchain` | thiếu clang hoặc MSVC → không kiểm được gì | cài toolchain, không phải bug tài liệu |
| `doc_table` | bảng trong HANDOFF lệch số đo **hoặc** toolchain đổi | xem lại trước khi triển khai A1/A2 |
| `crosslink` | clang và `cl.exe` bất đồng → không được dùng bảng vàng | đừng triển khai cho tới khi khớp |
| `elem_life` | số C++ trong NONTRIVIAL §4–§5 sai trên máy bạn | đặc tả S1 sai |
| **INFO** `vyn` | `abi_fixtures.py` chưa 30/30 | chuỗi A |
| **INFO** `life` | còn lỗ hổng vòng đời | chuỗi V |

Quy trình nghiệm thu một khẳng định mới: [VERIFY.md](VERIFY.md) §4. Điều kiện để coi một
kết luận là "đã chứng minh": [VERIFY.md](VERIFY.md) §6.

## 8. Bật CI

`.github/workflows/verify.yml` có **hai job** (`windows`, `linux`), **đã chạy thật và cả hai xanh** ([run 48936528275](https://github.com/vynlang/Iris/actions/runs/48936528275)); trigger `push` **vẫn tắt** (chỉ `workflow_dispatch`). Bật khi và
chỉ khi **cả hai**:

1. `python verify.py` xanh **10/10** (hôm nay đã vậy, trên máy này **và** trên CI hai nền);
2. `theory/abi_fixtures.py` đạt **30/30** — tức A1+A2 đóng và L1 chạy được.

Trước điều kiện 2, mỗi push sẽ đỏ vì lý do đã biết; CI đỏ thường xuyên dạy người đọc bỏ qua
màu đỏ, tệ hơn không có CI. Cách bật: [VERIFY.md](VERIFY.md) §7.

## 9. Ba việc có thể bắt đầu **hôm nay**, không chờ gì

1. **V1** — sửa copy ctor bị bỏ qua. Đây là lỗi duy nhất trong toàn bộ Iris **đang crash**,
   và nó không cần ABI, không cần C++, không cần MSVC. `file:dòng` cho cả hai đầu ở
   [HANDOFF-DROP-GLUE.md](HANDOFF-DROP-GLUE.md) §2 và §5.
2. **A1+A2** — `30/30 dong dat` của `abi_fixtures.py` là thứ đo được ngay, tự động, có sẵn.
3. **S2** — `Map`/`HashMap`/`Deque` thuần Vyn không phụ thuộc bước nào, và không hứa
   interop nên không phải chờ ABI.

## 10. Ghi chú cho người tiếp quản Iris

- **Đừng đảo V1 ↔ V2** (§1) và **đừng tách A1 ↔ A2** (§2). Hai chỗ đó là hai lần Iris đã
  suýt sai và đã ghi lại dấu vết sửa trong chính tài liệu gốc.
- **Đừng suy ra từ đọc spec.** Bốn giả định đã bị phép đo bác bỏ trong một đợt
  ([NONTRIVIAL-ELEM-ABI.md](stdlib/NONTRIVIAL-ELEM-ABI.md) §1); cùng một loại lỗi, bốn lần.
  Chạy compiler trước, viết tài liệu sau.
- **Đừng nâng trạng thái Vyn lên thành khẳng định chặn.** Đó là lý do dòng `vyn` và `life`
  là INFO: khi Vyn tiến bộ, `verify.py` phải in `CHG`, không phải đỏ.
- **`MIR_NOTES.md:1092` trong kho `ivyc` đã lạc hậu** — nó nói HIR builder không inject
  dtor; đọc mã hôm nay thì `record_dtor_var` **có** đăng ký biến (chỉ đăng ký theo dtor của
  chính kiểu, thiếu đệ quy field — đó là V2). Sửa dòng đó khi commit V2.

## 11. Tái lập

    cd D:\project\vyn-iris
    python verify.py                        # 10 khang dinh + 2 dong INFO
    python theory/vyn_lifetime_probe.py     # trang thai chuoi V (5 dong)
    python theory/abi_fixtures.py           # cong nghiem thu chuoi A (0/30 hom nay)

Đặt `IRIS_VYN=<vyn-stage0.exe>`, `IRIS_CLANG`, `IRIS_VCVARS_X64|X86` nếu đường dẫn khác.
