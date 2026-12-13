# Chuyển giao: đóng G2 và G4 (Vyn → ABI MSVC)

> **Dành cho:** đội triển khai `ivyc`. **Nguồn:** Iris. Đo 2026-12-08 bằng `clang++ 21.1.6`
> (`-target x86_64-pc-windows-msvc`, `-target i686-pc-windows-msvc`) và `cl.exe 19.51.36248`.
> Tài liệu mẹ: [ABI-MAP.md](ABI-MAP.md) §3 (bảng nợ), §8 (bằng chứng IR).

**Phạm vi:** chỉ hai mục **G2** (mangle struct) và **G4** (`byval`/`sret`/phân loại aggregate).
Không có đề xuất nào khác trong tài liệu này. Mọi khẳng định về ABI dưới đây đều kèm lệnh đo.

**Vì sao hai mục này phải làm cùng lúc:** G2 sửa tên, G4 sửa chữ ký. Sửa một cái thì chương
trình vẫn không link/chạy đúng, nên không có cách nghiệm thu riêng lẻ. Chúng chia sẻ đúng một
hàm phân loại — đó là lý do gộp một đợt.

## 0. Điều kiện hoàn thành, phát biểu một câu

Với 17 khai báo ở §2, `vyn --llvm` phải in ra **cùng symbol và cùng chữ ký IR** như clang,
và object do Vyn sinh phải **link + chạy đúng** với object do `cl.exe` sinh — cả hai chiều,
trên cả x64 và x86.

## 1. Hiện trạng: hai dòng gây ra tất cả

### G2 — struct bị mangle thành `H` (int)

    selfhost/codegen/emitter.vyn:2081-2084
    // H6.2f: ... falls back to "H" (int) for a type it does not know, and a struct
    // by value takes that path.
    if (this.is_struct_type(t)) { this.ps("H"); return; }
    this.fail(line, col, "type mangling is out of scope for H6.2b");

Hệ quả: `use(MyBig)` và `use(int)` cùng ra `?use@@Y_JH@Z`, hoặc bị coi là cùng kiểu. Trong
cùng một TU hai `define` trùng tên là IR **không hợp lệ**; nếu lọt qua, C++ gọi nhầm hàm.
`find_struct` (`emitter.vyn:502`) đã trả về chỉ số struct, và `is_struct_type`
(`:537`) đã phân biệt đúng — dữ liệu đủ, chỉ thiếu phép mã hoá tên.

### G4 — chữ ký chỉ có `llvm_type`, không phân loại

    selfhost/codegen/emitter.vyn:5088-5107     ; signature: define <ret> @sym(<llvm_type> %arg0, ...)
    selfhost/codegen/emitter.vyn:5110-5129     ; prologue: alloca + store từng tham số

Không có `sret`, không có `byval`, không phân loại kích thước. Struct 24 byte vẫn đi như
một giá trị nguyên. Hệ quả: sai dữ liệu mà **không báo lỗi** — loại lỗi nguy hiểm nhất.

## 2. Bảng vàng (đo, không suy luận)

Sinh bằng `python theory/abi_sweep.py` (chính script này in ra bảng dưới, chạy lại được bất cứ
lúc nào). "reg i32 x2" = hai tham số `i32`; "byval align 4" = `ptr byval(%struct.X) align 4`;
"sret" = trả về qua `ptr sret(%struct.X) align N`.

| Struct | x64 tham số | x64 trả về | x86 tham số | x86 trả về |
|---|---|---|---|---|
| `U1 { char }` | i8 | i8 | byval align 4 | i8 |
| `U2c { char, char }` | i16 | i16 | byval align 4 | i16 |
| `U2s { short }` | i16 | i16 | byval align 4 | i16 |
| `U3 { char ×3 }` | **ptr** | **sret align 1** | byval align 4 | sret align 1 |
| `U4i { int }` | i32 | i32 | i32 | i32 |
| `U4f { float }` | i32 | i32 | float | i32 |
| `U5 { int, char }` | i64 | i64 | byval align 4 | i64 |
| `U8ii { int, int }` | i64 | i64 | i32 ×2 | i64 |
| `U8ll { long long }` | i64 | i64 | i64 | i64 |
| `U8d { double }` | i64 | i64 | double | i64 |
| `U8mix { int, char, char }` | i64 | i64 | byval align 4 | i64 |
| `U12 { int ×3 }` | **ptr** | **sret align 4** | i32 ×3 | sret align 4 |
| `U16 { long long ×2 }` | **ptr** | **sret align 8** | i64 ×2 | sret align 8 |
| `U24 { long long ×3 }` | **ptr** | **sret align 8** | byval align 4 | sret align 8 |
| `E {}` (rỗng, size 1) | i8 | i8 | byval align 4 | **void** |
| `C5 { char[5] }` | **ptr** | **sret align 1** | byval align 4 | sret align 1 |
| `A3 { int[3] }` | **ptr** | **sret align 4** | byval align 4 | sret align 4 |

Symbol (giống hệt nhau ở hai target — chỉ chữ ký IR là khác):

    long long take_U1(U1)        ?take_U1@@YA_JUU1@@@Z
    U1        make_U1(long long) ?make_U1@@YA?AUU1@@_J@Z
    long long take_U24(U24)      ?take_U24@@YA_JUU24@@@Z
    U24       make_U24(long long)?make_U24@@YA?AUU24@@_J@Z

### 2.1 Tên lồng nhau (đo cùng lúc)

    ns::S        →  U S@ns@@          ?f_ns@@YA_JUS@ns@@@Z
    Outer::Inner →  U Inner@Outer@@   ?f_outer@@YA_JUInner@Outer@@@Z
    a::b::Deep   →  U Deep@b@a@@      ?f_deep@@YA_JUDeep@b@a@@@Z

Quy tắc: `U` + các thành phần tên **đảo ngược**, nối bằng `@`, kết thúc bằng `@`. Tức
`ns::S` = `U` `S` `@` `ns` `@` — đúng ba mảnh. Đây là chỗ dễ sai nhất: thiếu `@` cuối là
symbol sai mà vẫn biên dịch được.

### 2.2 Đã kiểm chứng chéo với MSVC thật (x64 **và** x86)

Không chỉ tin clang: 7 hình dạng ở bảng trên được biên dịch **hai chiều** — callee bằng clang +
caller bằng `cl.exe`, và ngược lại — rồi link bằng `cl` và chạy. Cả hai chiều in ra cùng một
kết quả (`sum=3438233013 chk=3438233013`). Nghĩa là **chữ ký IR của clang đúng là ABI của
MSVC trên x64**, không phải một biến thể riêng.

x86 cũng đã cross-link **hai chiều** (cùng 7 hình dạng, `cl.exe` của `HostX64\x86` + `vcvars32`)
và cho cùng kết quả. Thêm một phép đo củng cố: asm của `cl.exe` cho thấy callee x86 đọc tham
số từ stack (`mov eax, DWORD PTR _v$[esp-4]`) với **mọi** hình dạng, kể cả `U12` mà clang in
thành `i32 ×3` — nên trên x86 in `byval` cho **mọi** struct là tương thích cả hai.

Hai hình dạng biên cũng đã cross-link riêng ở x64: struct **rỗng** (`E`) và struct **5 byte**
(`C5`, clang trả `sret align 1`). Cả hai chiều đều ra `e=7 c=6 first=1 last=5`.

Lệnh tái lập (x64, một TU hai chế độ qua `-DCALLEE`):

```powershell
$c = "D:\Cpp\Clang\bin\clang++.exe"; $d = Join-Path $env:TEMP "iris-g4"; New-Item -ItemType Directory -Force $d | Out-Null
$vc = "D:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat"
# x86 dung: -target i686-pc-windows-msvc + vcvars32.bat, moi thu con lai y nguyen
# xc.cpp: 7 struct + take_*/make_*, nhánh CALLEE định nghĩa, nhánh còn lại gọi và in tổng
& $c -target x86_64-pc-windows-msvc -O1 -c -DCALLEE $d\xc.cpp -o $d\callee_clang.obj
& $c -target x86_64-pc-windows-msvc -O1 -c          $d\xc.cpp -o $d\caller_clang.obj
cmd /c "\"$vc\" >nul && cl /nologo /O2 /c $d\xc.cpp /Fo$d\caller_cl.obj"
cmd /c "\"$vc\" >nul && cl /nologo /O2 /DCALLEE /c $d\xc.cpp /Fo$d\callee_cl.obj"
cmd /c "\"$vc\" >nul && cl /nologo /O2 $d\caller_cl.obj $d\callee_clang.obj /Fe$d\mix1.exe && $d\mix1.exe"
cmd /c "\"$vc\" >nul && cl /nologo /O2 $d\caller_clang.obj $d\callee_cl.obj /Fe$d\mix2.exe && $d\mix2.exe"
```

Cả hai lần in `sum=3438233013 chk=3438233013`. Nếu hai số `sum`/`chk` khác nhau ở bất kỳ
chiều nào, hình dạng IR đang dùng không còn khớp ABI.

## 3. Quy tắc rút ra (đủ để viết code, không cần đọc thêm)

**Kích thước là tất cả — không phải nội dung field.** Cả hai chiều, cả hai target, câu hỏi chỉ
là *struct này có kích thước bằng 1, 2, 4 hay 8 byte không*:

- `size ∈ {1,2,4,8}` → đi trong **một** thanh ghi (`i8`/`i16`/`i32`/`i64`), cả tham số lẫn
  giá trị trả về.
- `size ∈ {3,5,6,7}` → **không vừa một thanh ghi**: tham số thành `ptr`, trả về thành `sret`.
  Đây là chỗ dễ sai nhất — `C5` 5 byte và `U5` 8 byte xử lý **khác hẳn** nhau dù trông giống.
- `size > 8` → tham số `ptr`, trả về `sret`.

**x64 — tham số:** `size ∈ {1,2,4,8}` → `i8`/`i16`/`i32`/`i64`; còn lại → `ptr` (không
`byval`).

**x64 — trả về:** `size ∈ {1,2,4,8}` → cùng kiểu nguyên đó (`U1` trả `i8`, không phải `i64`);
còn lại → `void` + tham số 0 `ptr sret(%struct.X) align <alignof>`.

**Ngoại lệ duy nhất: struct rỗng.** Trên x64 trả `i8`; trên x86 trả **`void`** (`clang` coi
là không có giá trị). Đã cross-link với `cl` ở x64 nên khớp; x86 chưa kiểm riêng trường hợp
này — nếu đội không muốn giữ ngoại lệ thì `fail()` rõ ràng khi gặp struct by-value rỗng.

**x64 — float/double trong struct không đi XMM.** `{float}` nhận ở `ecx`, `{double}` ở `rcx`
(đo bằng cả `cl` và `clang`, asm ở §2.2). Không cần xử lý lớp SSE cho aggregate — đây là
chỗ nhiều người sửa sai.

**x86 — tham số:** `byval(%struct.X) align <alignof>` cho mọi struct, **trừ** khi clang in
thành các tham số vô hướng rời (`i32`,`i64`,`float`,`double`, hoặc nhiều `i32`/`i64`). Hai
cách in này tương đương ở mức nhị phân trên x86 (đã kiểm bằng asm của `cl`), nên chọn một
cách cho đơn giản: **luôn `byval`**. Quy tắc này giữ code emitter ít nhánh hơn hẳn.

**x86 — trả về:** ≤ 8 byte → `i64`; > 8 byte → `sret` như x64 (`align` = alignof).

**Chung:** `align` của `sret` là `alignof` của struct (`U12`→4, `Big`→8, `U3`→1).

## 4. G2 — sửa mangle (khoảng 40 dòng)

### 4.1 Mã hoá tên struct

Thêm hàm, đặt cạnh `find_struct`:

    // U<ten>@<ns>@@ — cac thanh phan ten dao nguoc, noi bang '@', ket thuc bang '@'.
    // "ns::S" -> "US@ns@@";  "a::b::Deep" -> "UDeep@b@a@@"
    void emit_struct_type_code(const char* name /* co the chua "::" */) {
        this.ps("U");
        long np = this.name_part_count(name);        // da co san, :2090
        long k = np - 1;
        while (k >= 0) {
            this.emit_name_part(name, k);            // da co san
            this.ps("@");
            k = k - 1;
        }
    }

Rồi thay dòng `H` ở `:2083`:

    if (this.is_struct_type(t)) { this.emit_struct_type_code(t.base); return; }

### 4.2 Trả về struct cần tiền tố `?A`

`emit_mangled_name` in mã kiểu trả về trực tiếp (`:2274`). Với struct, MSVC đòi `?A` **trước**
mã kiểu: `?make_U24@@YA?AUU24@@_J@Z`. Vậy tại `:2271-2275`:

    if (this.streq(f.ret.base, "void")) { this.ps("X"); }
    else {
        if (this.is_struct_type(f.ret)) { this.ps("?A"); }   // <-- them
        this.emit_mangle_type(f.ret, line, col);
    }

Đừng đặt `?A` trong `emit_mangle_type`: nó còn được dùng cho **tham số** (`:2286`), nơi KHÔNG
có `?A` (`take_U24@@YA_JUU24@@@Z`). Đây là lỗi dễ mắc và nó chỉ lộ ra khi so symbol thật.

### 4.3 Giữ nguyên phần khác

- Enum vẫn dùng underlying type (`:2060-2080`) — không đổi.
- Template specialization: nếu gặp, cứ `fail()` rõ ràng như hiện nay. **Không** mở rộng phạm
  vi trong đợt này (xem G9).

Nghiệm thu G2: với 17 symbol ở §2, `llvm-nm` trên `.obj` của Vyn phải in đúng chuỗi; thêm
trường hợp âm: `use(int)` và `use(MyBig)` phải ra **hai** symbol khác nhau.

## 5. G4 — sửa truyền/trả (khoảng 120 dòng)

### 5.1 Một hàm phân loại, dùng chung

    // Tra ve: 0 = khong phai aggregate; 1 = di trong thanh ghi (co the nhieu slot);
    //         2 = ptr;  3 = byval (x86).
    // CAN THEM: 2 co rieng — trivially_copyable (Itanium) va has_user_ctor (MSVC),
    // xem khoi canh bao o §5.5. Thieu mot co la sai im lang o mot nen.
    long agg_class(AType t) { ... }
    long agg_slots(AType t) { ... }   // so slot thanh ghi (x64: 1; x86: size/4)

Dùng `sizeof_type` (`:1313`) và `sizeof_align` (`:1375`) — đã đúng, đừng viết lại.

### 5.2 Chữ ký (`:5088-5107`)

- Nếu `func.ret` là aggregate có `size ∉ {1,2,4,8}`: in `void`, và chèn trước vòng lặp tham số:
  `ptr dead_on_unwind noalias writable sret(%struct.X) align <alignof> %sret` (tham số 0).
- Với mỗi tham số là aggregate: in `llvm_type` đúng như bảng §3 thay vì `llvm_type(p.type, 0)`.
  Trên x86 dùng `byval`. Trên x64 dùng `i8/i16/i32/i64/ptr`.
- **Không** đổi cách in `%struct.X` (tên có `::` đã được xử lý riêng) — chỉ đổi hình dạng
  tham số.

### 5.3 Prologue (`:5110-5129`)

Tham số aggregate đi trong thanh ghi phải được `store` vào `alloca` ngay đầu hàm, giống hệt
tham số vô hướng hiện nay — code đã có, chỉ cần `llvm_type` khớp với chữ ký mới. Với `sret`,
`alloca` không tạo mới: hàm ghi thẳng vào con trỏ nhận được.

### 5.4 Call site

Đây là chỗ **dễ bỏ sót nhất**: `call` phải dùng đúng hình dạng tham số như `define`. Nếu chỉ
sửa declaration mà quên call site, chương trình vẫn biên dịch (LLVM cho phép `call` với chữ ký
khác `define` nếu khai báo sai) và hỏng lúc chạy. Hãy tìm mọi chỗ dựng `call ` và đi qua cùng
một hàm `emit_call_arg`.

### 5.5 Trả về

- `size ∈ {1,2,4,8}`: hàm trả `i8`/`i16`/`i32`/`i64` **tương ứng kích thước**, không phải lúc
  nào cũng `i64`. Cách rẻ nhất: giữ struct trong `alloca`, `load` đúng kiểu đó từ đó.
- còn lại (3,5,6,7, >8): `ret void`, mọi `return expr` phải `store` vào con trỏ `sret`.

> **Cạm bẫy đã đo — quy tắc "8 byte thì trả `i64`" là SAI cho `optional`/`expected`.**
> MSVC phân loại **trả về** theo POD (*trivially copyable* **và** không có ctor/dtor do người dùng
> định nghĩa), còn Itanium theo *trivially copyable*. `std::optional<int>` thoả vế đầu của Itanium
> nhưng trượt vế sau của MSVC, nên cùng 8 byte mà **Itanium trả `i64`, MSVC trả `sret`**.
> Vì vậy `agg_class` cần **hai cờ riêng**, không phải một:
>
> | cờ | hệ quả |
> |---|---|
> | `trivially_copyable` | Itanium: thanh ghi; và được `memcpy` |
> | `has_user_ctor` | MSVC: `sret` khi **trả về** (tham số vẫn vào thanh ghi) |
>
> `optional`/`expected` phải bật **cả hai**. Chỉ bật một là hỏng im lặng ở một nền — không lỗi
> biên dịch, không lỗi link. Bảng đo và fixture canh: [EXPECTED-ABI.md](EXPECTED-ABI.md) §5, §10.

### 5.6 x86

Chỉ cần: `byval(...) align <alignof>` cho tham số, `sret` như x64. Không cần tách slot.

### 5.7 Linux (Itanium) — **nhánh riêng, không phải biến thể của §5**

Bảng vàng Linux ở [ABI-MAP.md](ABI-MAP.md) §2.5 (`python theory/abi_linux.py`). Bốn câu,
không phải ba, vì x86 Linux **không** giống x86 MSVC:

**x64 Linux — tham số.** Tổng kích thước ≤ 16 B thì đưa vào **số nguyên** theo độ rộng
1/2/4/8/…/16, không có `byval`; **trừ** khi struct chỉ chứa một scalar đã đúng kiểu
(`float`, `double`, `i8`…`i64`) thì giữ đúng kiểu đó. `U3` → `i24` (không phải `ptr`!),
`C5` → `i40`, `U12` → `i64, i32` (hai tham số). > 16 B → `byval(%struct.X) align 8`.

**x64 Linux — trả về.** ≤ 16 B → cùng kiểu đã tách: `i8`…`i64`, `i24`, `i40`, `float`,
`double`, hoặc **struct literal** `{ i64, i32 }` cho 12/16 B. > 16 B → `void` +
`sret align 8`. Struct rỗng → `void`.

**x64 Linux — lớp SSE (đo thêm, ngoài 17 mẫu).** Struct **toàn** float/double dùng
`<2 x float>` / `{ double, double }` / `float, double`; struct có cả `int` thì gộp lại
thành `i64`:

| C++ | tham số (x64) | trả về (x64) |
|---|---|---|
| `F1 { float a; }` | `float` | `float` |
| `F2 { float a, b; }` | **`<2 x float>`** | `<2 x float>` |
| `D2 { double a, b; }` | `double, double` | `{ double, double }` |
| `FD { float a; double b; }` | `float, double` | `{ float, double }` |
| `FI { float a; int b; }` | `i64` | `i64` |

Nghĩa là: **không** có chuyện "Linux thì luôn i64" — dòng `F2` là `<2 x float>`, và Vyn
phải phát đúng kiểu vector đó, không phải `i64` rồi bitcast. Số học dấu phẩy động đi qua
thanh ghi `xmm`, khác hẳn MSVC x64 (nơi `{float}` đi trong `ecx` — HANDOFF §3).

**x86 Linux — tham số.** Gần như **luôn** `byval(%struct.X) align 4`; ngoại lệ là struct
bọc đúng **một** scalar (`int` → `i32`, `float` → `float`, `long long` → `i64`,
`double` → `double`) thì đi trong thanh ghi, và `U8ii { int32 a, b; }` → `i32, i32`.
Còn `F2 { float, float }` → `float, float`; xem ghi chú cuối §5.7.

**x86 Linux — trả về.** **Mọi** struct → `sret align 4`, kể cả 1 byte và kể cả struct rỗng.
Không có nhánh "≤ 8 B thì trả trong `EAX:EDX`" như x86 MSVC. Đây là chỗ **không được**
dùng chung mã với §5.6.

Ba điều tuyệt đối không được làm khi implement:

1. **Đừng dùng chung hàm phân loại với MSVC.** `U3` là `ptr` (MSVC x64) nhưng `i24`
   (Linux x64); `U1` trả `AL` (MSVC x86) nhưng `sret` (Linux x86). Một hàm "chung có
   `if target == …`" sẽ sớm có nhánh sai; hai hàm, hai bảng, hai bộ fixture.
2. **Đừng mangle theo bố cục.** Itanium dùng **tên** (`3Big`), không dùng `H`/`U`/`?A`.
   Xem [ABI-SYMBOLS.md](ABI-SYMBOLS.md) §4A — 26 dòng đo thật, cả `long` = `l` 8 byte.
3. **Đừng suy từ `sizeof`.** Linux x64 dùng **tổng ≤ 16 B**, không phải "1/2/4/8 chính
   xác"; MSVC x64 mới dùng đúng luỹ thừa hai.

**x86 Linux — biến thể float.** `F2 { float, float }` trên x86 Linux truyền thành **hai**
tham số `float, float` (không `byval`), nhưng trả về vẫn `sret`. Nghĩa là nhánh "một
scalar thì trong thanh ghi" của x86 Linux **không** chỉ đúng cho struct một field — `F2`
cũng được tách. Điều này **chưa** có trong bảng vàng 17 mẫu; cần thêm vào
`SHAPES` của `theory/abi_sweep.py` (một dòng) trước khi implement.


## 6. Cạm bẫy (mỗi cái đã từng làm sai kết quả đo)

| Cạm bẫy | Sự thật đo được |
|---|---|
| "≤ 8 byte thì đi thanh ghi" | Chỉ 1/2/4/8 B đi thanh ghi; `U3` và `C5` (5 B) đi bằng **`ptr`** |
| "trả về luôn `i64`" | Trả về đúng cỡ: `U1`→`i8`, `U2`→`i16`, `U4`→`i32`, 3/5/6/7 B→`sret` |
| "float thì đi XMM" | `{float}` → `ecx`, `{double}` → `rcx` (cả cl và clang) |
| "`?A` là mã của `void`" | `?A` cũng là tiền tố **trả về struct**; tham số thì không có |
| "tên struct chỉ cần `U`+tên" | Phải đảo thứ tự namespace và có `@` kết thúc |
| "sửa declaration là đủ" | Call site phải khớp; LLVM không bắt lỗi này |
| "x86 giống x64 nhưng 32-bit" | x86 dùng `byval` cho gần như mọi struct |

Cạm bẫy **riêng của Linux** — bốn cái dưới đây đã làm sai tài liệu này một lần rồi:

| Cạm bẫy | Sự thật đo được |
|---|---|
| "Itanium giống MSVC ở tầng IR" | `U3` → `ptr` (MSVC) nhưng `i24` (Linux); `U1` → `AL` (MSVC x86) nhưng `sret` (Linux x86) |
| "struct nhỏ thì đi thanh ghi" | Chỉ đúng **x64**. x86 Linux `sret` cho **mọi** struct trả về, kể cả 1 B |
| "Linux mangled name = thêm `_Z`" | `_Z` + **độ dài** + tên + kiểu; struct by-value = **tên** (`3Big`), không dùng `H`/`U`; `long` = `l` 8 B |
| "mô phỏng libstdc++ là đủ" | `std::string` mang `__cxx11` trong symbol, `std::span` mang `Lm18446744073709551615` — cả hai **phụ thuộc thư viện chuẩn**, phải đo (ABI-SYMBOLS §4A.1) |
| "x64 và x86 Linux khác symbol" | **17/17 giống nhau**: trên Linux, đổi target không làm lộ symbol sai |

## 7. Việc mở và việc phụ thuộc

**Mở:**

1. **Struct rỗng trả về trên x86** (`void`) chưa cross-link riêng — chỉ có IR của clang. Nếu
   đội không muốn giữ ngoại lệ này thì `fail()` rõ ràng khi gặp struct by-value rỗng.
2. **Bitfield, `#pragma pack`, `alignas`** (G10) vẫn ngoài phạm vi: bảng trên chỉ đúng khi
   layout do Vyn tính khớp `sizeof`/`alignof` của MSVC.

**Phụ thuộc — phải có để test G2/G4 chạy được:**

- **G3** (`T*`, `T&` hiện là `PAV`/`AAV`). Đo được mã đúng: `T*` = `PEAU<X>@@` (x64) /
  `PAU<X>@@` (x86); `T&` = `AEAU<X>@@` (x64) / `AAU<X>@@` (x86). Không có G3 thì fixture L1
  dùng con trỏ vẫn fail link — nhưng G2/G4 vẫn nghiệm thu được bằng fixture by-value.
- **F1/F2** (`char`/`signed char`) và **F4/F5** (`size`/`iptr` theo target): test của G2 dùng
  `long long` và `int`, nên không bị chặn. Nhưng nếu sửa cùng đợt thì chỉ cần một lần chạy
  toàn bộ fixture.

## 8. Thứ tự thực hiện và commit đề xuất

### 8.0 Trạng thái hôm nay: baseline đỏ

`python theory/abi_fixtures.py` sinh fixture Vyn (15 hình dạng by-value), chạy `vyn --llvm`,
rồi so **symbol**, **tham số** và **kiểu trả về** với bảng vàng của clang. Kết quả hôm nay:

   0/30 dong dat, 30 dong do.

Cả 30 dòng đỏ vì ba lý do tách bạch, mỗi dòng ghi rõ cái nào sai:

| Lỗi | Biểu hiện trong output | Sửa ở |
|---|---|---|
| G1 | symbol `?take_U1@@Y_J...` thiếu `A` sau `Y` | (đã có đặc tả riêng — ABI-SYMBOLS) |
| G2 | `..._J` thay vì `..._JUU1@@` | §4 |
| G4 | tham số `%struct.U1` thay vì `i8`/`ptr`; trả về `%struct.U1` thay vì `i8`/`sret` | §5 |

Đây là **cổng nghiệm thu**: khi `abi_fixtures.py` in `30/30 dong dat` thì G2+G4 coi như xong.
Script thoát mã 1 khi còn dòng đỏ, nên cắm thẳng vào CI.

| # | Nội dung | Nghiệm thu |
|---|---|---|
| 1 | G2: `emit_struct_type_code` + `?A` cho return | `llvm-nm` khớp 17 symbol; `use(int)` ≠ `use(Big)` |
| 2 | G4: hàm phân loại + chữ ký + prologue (x64) | IR khớp bảng §3 trên x64 |
| 3 | G4: call site + return (x64) | chạy đúng khi link với `cl` sinh object |
| 4 | G4: nhánh x86 (`byval`) | IR khớp bảng §3 trên x86 |
| 5 | Fixture 17 hình dạng + cross-link (§2.2) | script tự động, cả hai chiều, hai target |

Mỗi bước là một commit độc lập; bước 1 và 2 không phá gì hiện có (chưa ai phụ thuộc vào
`H` cho struct vì nó vốn sai).

## 9. Iris nghiệm thu lại thế nào

Khi bước 1–4 xong, thêm **T2** (Vyn → C++) và **T4** (Vyn → C++ struct by-value) vào
`theory/call_cost.py` và chạy lại `docs/ABI-CALL-COST.md` §6. Kỳ vọng:

- T2 phải **≈ T0** (5.0 chu kỳ/lời gọi). Nếu cao hơn T5 (Rust qua shim, 6.9) thì tuyên bố
  "Vyn rẻ hơn Rust" sai và phải viết lại — đó chính là mục đích của cả bộ đo này.
- Nếu T2 ≈ T0 nhưng T4 cao hơn T2, chi phí nằm ở phân loại aggregate chứ không ở ranh giới.

## 10. Tái lập mọi con số trong tài liệu này

    python theory/abi_sweep.py        # bảng §2 + symbol
    python theory/abi_msvc_theory.py  # 5 probe IR (ABI-MAP §8)

Cả hai chỉ cần `clang++`; không cần Vyn, không cần sửa gì.