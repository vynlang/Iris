# Layout vtable, RTTI, thunk (Iris — ABI-VTABLE)

> **Kho:** tài liệu này sống ở kho `vyn-iris` (chỉ tài liệu). Mọi đường dẫn
> `selfhost/…`, `spec/…`, `docs/…` trỏ vào **kho vynlang/vyn** tại commit `dec8e07`
> (nhánh `i1-review-findings`, `vyn 0.6.0`).

> Đo bằng `selfhost/bootstrap/vyn-stage0.exe` và `clang++ 21.1.6`. Tài liệu mẹ:
> [ABI-MAP.md](ABI-MAP.md). Đây là mặt cắt **hỏng nặng nhất**: tên bảng là của Itanium,
> nội dung bảng là của MSVC, và không bảng nào là bảng thật của ABI nào.

> **D2 đã chốt: MSVC trước.** Hình dạng đích của vtable MSVC đã được kiểm chứng bằng
> `theory/abi_msvc_theory.py` (ABI-MAP §8): bảng `??_7Shape@@6B@` = `[slot 0, ??_G…]`,
> không offset-to-top, không typeinfo, vptr ở field 0 — C++ gọi ảo vào code của ta và
> nhận đúng 42. Nghĩa là L2 **không cần** RTTI; chỉ L3 (do dự án chính quyết) mới cần.
>
> **Linux là ABI thứ hai, song song (2026-12-12).** §4 đo **toàn bộ** Itanium trên Linux
> thật (WSL Debian, `clang++ 21.1.8`): `_ZTV` có `[null, @_ZTI, D1, D0, slot…]`,
> `_ZTI`/`_ZTS` **luôn có** khi có dtor ảo và là **kiểu cụ thể** theo hệ thống kế thừa
> (`__class_type_info` / `__si_class_type_info` / `__vmi_class_type_info`), đa kế thừa sinh
> bảng thứ hai với offset-to-top `inttoptr (-16)` và thunk `_ZThn16_…`. Hệ quả: trên Linux
> **L2 không thể tránh typeinfo** — khác MSVC, nơi `-fno-rtti` cho bảng trần. Đó là lý do
> **D3 đến sớm hơn trên Linux**.

## 1. Hiện trạng

Nguồn: `emit_vtable_symbol` (`selfhost/codegen/emitter.vyn:5435`) và `emit_vtables`
(`:5464`). Ký tự `< > , : & * ( )` trong tên struct bị đổi thành `_` trước khi ghép
tên, nên `Square` → `_ZTVSquare`, `ns::S` → `_ZTVns_S`.

```llvm
@_ZTVShape  = internal constant [ 2 x ptr ] [ @"?area@Shape@@YHAAV@Z", @"?1Shape@@AEXAAV@Z" ]
@_ZTVSquare = internal constant [ 2 x ptr ] [ @"?area@Square@@YHAAV@Z", @"?1Shape@@AEXAAV@Z" ]
```

(Ghi chú: `Square` **không** override dtor nên slot dtor vẫn trỏ vào `Shape::~Shape` —
điều này đúng ý, nhưng xem §1.3.)

Thứ tự slot do MIR quyết định: entry của base trước, theo thứ tự kế thừa; entry mới của
derived nối sau; override thay slot theo **tên method trần** (`vtable_put`). Vptr là
field 0 của struct, được ghi trong hàm khởi tạo:

```llvm
%tmp.0 = getelementptr %struct.Square, ptr %q.0, i32 0, i32 0
store ptr @_ZTVSquare, ptr %tmp.0
```

Gọi ảo (`call_virtual`):

```llvm
%tmp.1 = load ptr, ptr %tmp.0              ; vptr
%tmp.2 = getelementptr ptr, ptr %tmp.1, i32 0   ; slot 0
%tmp.3 = load ptr, ptr %tmp.2              ; fn
%tmp.5 = call i32 %tmp.3(ptr %tmp.4)       ; this = cùng con trỏ, không adjust
```

### 1.1 So với Itanium: thiếu hai slot đầu

Itanium ABI đặt **offset-to-top** ở index 0 và **con trỏ typeinfo** ở index 1, slot hàm
bắt đầu từ index 2. Vyn đặt hàm ở index 0. Nghĩa là: một lời gọi ảo của C++ đọc index 0
sẽ nhảy vào *hàm* (được), nhưng bất kỳ mã C++ nào duyệt bảng (`dynamic_cast`,
`typeid`, so sánh vptr, `std::type_info`, exception matching) sẽ đọc index 0 như một
offset và index 1 như typeinfo — **sai kiểu, sai giá trị**.

`clang` cho cùng class:

```llvm
@_ZTVN2ns1SE = linkonce_odr unnamed_addr constant { [5 x ptr] } {
  [5 x ptr] [
    ptr null,                    ; offset-to-top
    ptr @_ZTIN2ns1SE,            ; typeinfo
    ptr @_ZN2ns1S2vfEi,          ; slot 0
    ptr @_ZN2ns1SD2Ev,           ; slot 1
    ptr @_ZN2ns1SD0Ev ] }        ; slot 2
@_ZTIN2ns1SE = constant { ptr, ptr } {
  ptr getelementptr inbounds (ptr, ptr @_ZTVN10__cxxabiv117__class_type_infoE, i64 2),
  ptr @_ZTSN2ns1SE }
@_ZTSN2ns1SE = constant [8 x i8] c"N2ns1SE\00"
```

### 1.2 So với MSVC: bảng trần, nhưng thiếu COL

`clang -target x86_64-pc-windows-msvc -fno-rtti` sinh:

```llvm
@"??_7S@@6B@" = linkonce_odr unnamed_addr constant { [2 x ptr] } {
  [2 x ptr] [ ptr @"?vf@S@@UEAAHH@Z", ptr @"??_GS@@UEAAPEAXI@Z" ] }
```

Tức là bảng MSVC cũng **không** có offset-to-top/typeinfo *trong bảng*, và slot dtor là
**scalar deleting destructor** (`??_G`, nhận thêm `bool` để biết có gọi `operator
delete` hay không). Vyn dùng `?1Shape…` (dtor thường, một tham số) ⇒ nếu gọi ảo qua
con trỏ C++ với slot dtor, MSVC sẽ truyền 2 tham số cho hàm 1 tham số.

Ngoài bảng, MSVC còn **RTTICompleteObjectLocator** nằm ngay *trước* vftable (truy cập
qua `vfptr[-1]`) và các mô tả `??_R0..R4`. Chưa có gì trong số đó.

### 1.3 Ba thứ chưa tồn tại

| Thứ | Ai cần | Hôm nay |
|---|---|---|
| `_ZTI`/`_ZTS` (Itanium) hoặc `??_R0` (MSVC) | `typeid`, `dynamic_cast`, bắt exception | không có |
| secondary vtable + this-adjustment | đa kế thừa đa hình (L2) | không có; `%struct.C = { ptr }` mất base thứ hai |
| thunk (`_ZTh`, `_ZTv`, adjustor) | gọi ảo từ base không phải base đầu | không có |
| `_ZTC` / `_ZTT` (construction vtable, VTT) | ctor của base ảo | không có (chưa có kế thừa ảo) |
| linkage `linkonce_odr`/`comdat` | gộp định nghĩa vtable giữa các module | `internal constant` (mỗi module một bản, không gộp) |

## 2. Đích: L2 trước, L3 sau

**L2** (gọi ảo hai chiều) cần đúng **bố cục slot** và **this-adjustment**, *không* cần
RTTI. Cụ thể:

1. `_ZTV`/`??_7` phải có đúng tiền tố slot của ABI đích (Itanium: 2 slot đầu; MSVC: 0).
2. override phải thay **đúng slot** theo quy tắc ABI, không theo thứ tự khai báo
   (Itanium: theo thứ tự khai báo trong base *đầu tiên* khai báo nó).
3. đa kế thừa: vptr phụ + thunk chỉnh `this` (Itanium) hay adjustor (MSVC).
4. dtor slot phải là **dtor đúng biến thể** của ABI (Itanium `D1`/`D0`, MSVC `??_G`).
5. vtable phải được phát với linkage gộp (`linkonce_odr` + `comdat`).

**L3** (RTTI) là quyết định riêng (D3): nếu không mở, phải nói rõ "Vyn class không có
RTTI; `dynamic_cast`/`typeid` lên nó là UB" và **từ chối** mọi khai báo C++ cần RTTI
qua biên.

## 3. Thứ tự thực hiện đề xuất

1. **Bảng phẳng, một base, không RTTI** — sửa `_ZTV` thành `linkonce_odr` và đẩy
   `[offset-to-top, typeinfo]` vào trước cho Itanium; hoặc bỏ tiền tố `_ZTV` và dùng
   `??_7` cho MSVC. Đây là thay đổi nhỏ nhất mở được L2 một phần.
2. **this-adjustment** — cần layout lại đa kế thừa trước (G6), nên là việc của cả một
   campaign, không phải một patch codegen.
3. **RTTI (L3)** — quyết định sau khi L2 có fixture xanh.

## 4. Linux / Itanium: đo **thật**, không suy luận

Nguồn: `theory/abi_linux.py` (mục `vtable`), chạy `clang++ 21.1.8 -target
x86_64-unknown-linux-gnu -S -emit-llvm` trên WSL `Debian 12`; IR nguyên văn dưới đây là
output máy, không phải trích spec. Ba class dùng để đo: `A`, `B` (mỗi class một `int` +
`virtual ~` + một hàm ảo), `C : A, B` override cả hai, `D : A` không override gì.

### 4.1 Bảng một base — **năm** slot, không phải ba

```llvm
@_ZTV1A = constant { [5 x ptr] } { [5 x ptr] [
  ptr null,              ; (1) offset-to-top = 0
  ptr @_ZTI1A,           ; (2) typeinfo
  ptr @_ZN1AD2Ev,        ; (3) dtor "base object" D2  ← chiếm slot như một hàm ảo
  ptr @_ZN1AD0Ev,        ; (4) dtor "deleting" D0
  ptr @_ZN1A1fEi ] }     ; (5) hàm ảo đầu tiên
```

Ba điều bản trước của trang này **đoán sai** (nay đã sửa bằng số đo):

| Bản trước viết | Đo ra |
|---|---|
| slot 0 hàm, slot 1 dtor, slot 2 dtor | **hai** slot dtor (D1/D2 **và** D0), rồi mới đến hàm ảo |
| `[offset-to-top, typeinfo]` là "hai slot đầu" | đúng, nhưng đó là **index 0 và 1**, và dtor là **index 2–3** |
| `_ZTI` chỉ cần cho `typeid`/`dynamic_cast` (L3) | **sai**: `_ZTI1A` **luôn** được phát khi class có dtor ảo, và nằm ở index 1 |

Vì vậy **trên Linux L2 không thể "không RTTI"**: bảng *phải* trỏ tới một `_ZTI` thật, nếu
không thì bất kỳ `dynamic_cast`/`typeid`/bắt exception nào của C++ đọc index 1 sẽ nhận con
trỏ rác. MSVC có `-fno-rtti` cho bảng trần; Itanium **không** có tương đương.

### 4.2 Dtor slot: D2 hay D1 — và khi nào dùng cái nào

Base `A` có bảng `[null, TI, D2, D0, f]`: slot "complete object destructor" là **D2** ở đây
vì A không có base ảo — nhưng với `D : A` bảng của D lại là
`[null, TI, D2 của A, D0 của D, f của A]`: slot D1 **kế thừa** dtor của base (đúng: gọi
`delete (A*)d` phải chạy `A::~A` rồi `operator delete`), còn slot D0 là **của D**.

Quy tắc rút ra: **slot dtor thứ nhất phải là D1 của class nếu nó override dtor, ngược lại
là D1/D2 của base nơi định nghĩa nó**; slot thứ hai **luôn** là D0 của class đang sở hữu
bảng. Vyn hôm nay phát **một** slot, trỏ `?1Shape…` (dtor thường một tham số) — sai cả số
lượng lẫn biến thể.

### 4.3 Đa kế thừa: bảng thứ hai, offset-to-top âm, thunk `_ZThn16_`

`C : A, B` với `A` ở offset 0 và `B` ở offset **16** (vptr 8 + `int a` 4 + pad 4):

```llvm
@_ZTV1C = constant { [6 x ptr], [5 x ptr] } {
  [6 x ptr] [ ptr null, ptr @_ZTI1C,
              ptr @_ZN1CD2Ev, ptr @_ZN1CD0Ev, ptr @_ZN1C1fEi, ptr @_ZN1C1gEi ],
  [5 x ptr] [ ptr inttoptr (i64 -16 to ptr),      ; offset-to-top = -16
              ptr @_ZTI1C,
              ptr @_ZThn16_N1CD1Ev,               ; thunk: this -= 16, rồi gọi D1
              ptr @_ZThn16_N1CD0Ev,
              ptr @_ZThn16_N1C1gEi ] }
```

- **offset-to-top là số byte âm**, không phải "chỉ số từ". Bản trước ghi `-56`/`-8` như
  "word" — đo lại thì đơn vị là **byte** và giá trị phụ thuộc layout (ở đây −16).
- Bảng thứ hai dùng **D1** (không phải D2) cho slot dtor đầu — vì nó là "base object
  destructor" của `C` khi nhìn qua `B*`.
- Thunk có tên `_ZThn16_N1C…`: `Th` + `n` + offset (dạng `n16_`, âm thì `n16_` với dấu
  trong mã) + `_` + symbol đích. Có cả thunk cho dtor, không chỉ cho hàm thường.
- `_ZTI1C` là **`__vmi_class_type_info`** (không phải `__class_type_info`):
  `{ ptr, ptr, i32 0, i32 2, ptr @_ZTI1A, i64 2, ptr @_ZTI1B, i64 4098 }` — hai base, mỗi
  base là `(offset << 8) | cờ`, `2` = offset 0 + public non-virtual, `4098` = `16 << 8` + 2.
  Nghĩa là RTTI Itanium **mã hoá cả offset của từng base**, không chỉ tên.

### 4.4 Kế thừa đơn: `__si_class_type_info`, có con trỏ tới base

`D : A` cho `_ZTI1D = { ptr, ptr @_ZTS1D, ptr @_ZTI1A }` — kiểu **ba** trường, khác kiểu
hai trường của class không base. Ba hình dạng `_ZTI` là ba `constant` **khác kích thước**:

| Hệ thống kế thừa | Loại `_ZTI` | Dạng |
|---|---|---|
| không base | `__class_type_info` | `{ ptr, ptr }` |
| một base không ảo | `__si_class_type_info` | `{ ptr, ptr, ptr }` |
| nhiều base / base ảo | `__vmi_class_type_info` | `{ ptr, ptr, i32, i32, (ptr, i64)… }` |

Sinh `_ZTI` "đại khái" là **không** đủ: C++ đọc nó theo `vtable[-1]` rồi `dynamic_cast`
theo đúng `kind` + `base_count`. Sai kích thước = đọc rác.

### 4.4b Ba biến thể dtor, và cái nào **thật sự** được phát ra

Itanium định nghĩa ba biến thể: **D0** (deleting), **D1** (complete object),
**D2** (base object). Đo trên Linux thật thì trình biên dịch **không** phát cả ba:

- `A` (không kế thừa gì): chỉ có `_ZN1AD2Ev` và `_ZN1AD0Ev`. **Không có D1** — vì với class
  không base ảo, D1 và D2 là cùng một việc, và bảng của `A` trỏ thẳng D2.
- `D : A`: có `_ZN1DD2Ev`, `_ZN1DD0Ev` (**không** có D1) — và bảng của `D` trỏ
  `A::D2` cho slot dtor đầu (kế thừa, đúng: `delete (A*)d` chạy `~A` rồi `operator delete`).
- `C : A, B` (đa kế thừa): bảng **thứ hai** trỏ thunk `_ZThn16_N1CD1Ev` — một thunk **D1**
  mà symbol đích của nó **không tồn tại** trong cùng module (thân thunk rỗng, bị inline
  hết). Nghĩa là: **tên thunk không suy ra được tên hàm đích** — phải sinh đúng cặp.

Đây là chỗ dễ sai nhất khi hiện thực: viết "luôn phát D0+D1+D2" là phát thừa symbol so với
clang, và viết "slot đầu luôn là D1" là sai với class không base ảo.
### 4.5 Hệ quả cho Vyn — xếp lại thứ tự trên Linux

| Việc | MSVC | Linux |
|---|---|---|
| bảng phẳng, một base, có gọi ảo | L2, **không** cần RTTI | L2, **cần** `_ZTI` + `_ZTS` (index 1) |
| dtor slot | một slot `??_G` (2 tham số) | **hai** slot D1/D2 + D0 |
| đa kế thừa | COL + adjustor, L2 | bảng phụ + `_ZThnN_` + `__vmi_class_type_info`, L2 |
| `linkonce_odr` + comdat | cần | cần |

Nên trên Linux, **A3 (vtable) và D3 (RTTI) không tách được**: không có `typeinfo` thì bảng
không hợp lệ với bất kỳ trình biên dịch C++ nào. Đây là điều chỉ đo mới thấy — đọc spec
Itanium thì thấy "typeinfo ở slot 1" nhưng không thấy rằng nó **bắt buộc ngay cả khi bạn
không dùng `typeid`**.

### 4.6 Chưa đo (nói rõ để không ai trích quá)

- `_ZTC`/`_ZTT` (construction vtable / VTT) với **base ảo** — chưa có fixture, chưa đo.
- thunk `_ZTv` (virtual-base adjustor) — chưa đo, chỉ suy từ spec, nên **không** ghi số.
- ABI `-fno-rtti` của GCC trên Itanium: GCC **có** cờ này, nhưng bảng vẫn giữ `_ZTI` trỏ
  tới typeinfo rút gọn; chưa đo hành vi của nó, nên trang này **không** dựa vào cờ đó.

Tái lập: `python theory/abi_linux.py` (bảng gọi hàm) và khối `vtable` trong cùng script cho
IR nguyên văn. Đặt `IRIS_WSL_DISTRO` nếu distro khác `Debian`.

## 5. Fixture nghiệm thu

| Fixture | Kiểm gì |
|---|---|
| `abi_vtable_single_base` | C++ gọi `Shape&.area()` trên object do Vyn tạo và ngược lại |
| `abi_vtable_override` | `Square::area` được gọi qua base, không gọi nhầm base |
| `abi_vtable_dtor_slot` | xoá object qua con trỏ base (slot dtor đúng biến thể) |
| `abi_vtable_multi_base` | base thứ hai nhận đúng `this` (hiện fail cứng: §1.3) |
| `abi_layout_vptr` | đọc vptr từ C++, so với `_ZTV`/`??_7` của module Vyn |

Cơ chế: fixture biên dịch **một** chương trình C++ và **một** module Vyn, link chung,
chạy; cộng thêm một bước đọc object bằng `llvm-nm` để so **tên** bảng. Chỉ so output
chương trình là chưa đủ: gọi nhầm slot vẫn có thể ra số đúng.
