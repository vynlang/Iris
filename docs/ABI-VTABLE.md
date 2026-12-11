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

## 4. Fixture nghiệm thu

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
