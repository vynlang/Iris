# G9 — mangling template: đo thật, và vì sao "chèn chữ" không cứu được

> **Nợ G9** trong [`ABI-MAP.md`](ABI-MAP.md) §3 (mức **S1** — link được nhưng gọi sai/hỏng lúc
> chạy): emitter của Vyn hiện đưa template specialization vào symbol **bằng chữ**
> (`mangle_args`, `hir_builder.vyn:9211`), không qua mã kiểu của ABI.
>
> Tài liệu này **đo** "đúng là gì": symbol thật mà `clang` sinh cho template trên **bốn nền**.
> Nó không sửa emitter — nó là **bảng vàng** mà bản sửa phải khớp.
>
> **Bốn phép đo, năm khẳng định** — chạy tất cả bằng `python verify.py`:
>
> | Script | Khẳng định | Đo cái gì |
> |---|---|---|
> | `theory/g9_mangling.py` | `g9_mangling` (4/4) | symbol thật, 4 nền, thường + lồng nhau |
> | `theory/g9_type_codes.py` | `g9_type_codes` (12/12) | **bảng vàng mã kiểu** 12 kiểu Vyn |
> | `theory/odr_msvc.py` | `odr_msvc` (5/5) | ODR/COMDAT bằng `cl.exe` + `link.exe` thật |
> | `theory/mangle_clang_vs_cl.py` | `mangle_clang_vs_cl` (2/2) | clang có thay được `cl.exe` |

## 0. Vì sao lỗi này nguy hiểm hơn nó trông

Ba tính chất chồng lên nhau:

1. **Không có lỗi biên dịch.** Vyn sinh ra một symbol *hợp lệ*, chỉ là **sai**. Compiler hài lòng.
2. **Lỗi hiện ra ở linker hoặc ở lúc chạy**, cách xa nguồn: nếu C++ cũng định nghĩa
   `tmax<int32>` thì hai bên **không gặp nhau** (`undefined reference`), hoặc tệ hơn — gặp **nhầm**
   specialization (`tmax<int64>` gọi vào `tmax<int32>`) và đọc sai độ rộng.
3. **Chìa khoá của template là *kiểu*, không phải *tên*.** Bất kỳ sơ đồ nào mang "chữ" vào tên
   đều mất thông tin ngay khi kiểu không viết được bằng chữ ngắn — xem §3.

## 1. Số đo — bốn nền, template thường

Nguồn đo (`theory/g9_mangling.py`):

```cpp
template <class T> T tmax(T a, T b) { return a > b ? a : b; }
template <class T, class U> T tmax2(T a, U b) { return a > (T)b ? a : (T)b; }
long tmax_plain(long a, long b) { return a > b ? a : b; }
```

| Nền | `tmax<int>` | `tmax<long>` | `tmax2<long,int>` | `tmax_plain(long,long)` |
|---|---|---|---|---|
| **msvc-x64** | `??$tmax@H@@YAHHH@Z` | `??$tmax@J@@YAJJJ@Z` | `??$tmax2@JH@@YAJJH@Z` | `?tmax_plain@@YAJJJ@Z` |
| **msvc-x86** | `??$tmax@H@@YAHHH@Z` | `??$tmax@J@@YAJJJ@Z` | `??$tmax2@JH@@YAJJH@Z` | `?tmax_plain@@YAJJJ@Z` |
| **linux-x64** | `_Z4tmaxIiET_S0_S0_` | `_Z4tmaxIlET_S0_S0_` | `_Z5tmax2IliET_S0_T0_` | `_Z10tmax_plainll` |
| **linux-x86** | `_Z4tmaxIiET_S0_S0_` | `_Z4tmaxIlET_S0_S0_` | `_Z5tmax2IliET_S0_T0_` | `_Z10tmax_plainll` |

Bốn điều **phải** đúng, và phép đo kiểm cả bốn:

| Mã | Điều kiện | Kết quả |
|---|---|---|
| **G9-A** | Itanium mang **kiểu** vào tên (`IiE`/`IlE`), không phải `IintE`/`IlongE` | ✅ `_Z4tmaxIiET_S0_S0_` |
| **G9-B** | `tmax<int>` và `tmax<long>` ra **hai symbol khác nhau** (không trùng) | ✅ `…IiE…` ≠ `…IlE…` |
| **G9-C** | MSVC dùng `??$…@` với mã kiểu `H`(int)/`J`(long) | ✅ `??$tmax@H@` ≠ `??$tmax@J@` |
| **G9-D** | Không có tên kiểu viết **chữ thô** trong symbol | ✅ 0 ca |

## 2. Khác biệt then chốt giữa hai ABI — không thể dùng một công thức

| | Itanium | MSVC |
|---|---|---|
| Bọc specialization | `I` … `E` | `$` … `@` |
| Tên hàm | `4tmax` (độ dài + tên) | `tmax` (không độ dài) |
| Tham số sau khi mang kiểu | **`S0_` / `T0_`** — quy chiếu ngược tới tham số template thứ 0 | **mã kiểu chép lại** (`J`, `H`) |
| Mã kiểu `int` / `long` | `i` / `l` | `H` / `J` |
| Hàm thường cùng tên | `_Z10tmax_plainll` | `?tmax_plain@@YAJJJ@Z` |

**Điểm dễ sai nhất:** sau khi mang kiểu template, Itanium **không** chép lại tham số — nó viết
`S0_S0_` (cùng kiểu `T`), `T0_` (kiểu template thứ hai). Nếu emitter chép lại thì symbol **vẫn
khác** symbol thật dù trông "có vẻ đúng".

## 2A. Bảng vàng mã kiểu — tra cứu, sinh tự động

Đây là phần **người viết `mangle_args`** sẽ tra. Sinh bằng
`theory/g9_type_codes.py` (khẳng định `g9_type_codes`, 12/12), **không chép tay** — nên nó không
thể lệch khỏi compiler.

| Vyn | C++ | Itanium: symbol | MSVC: symbol | mã It | mã MSVC |
|---|---|---|---|---|---|
| `int8` | `signed char` | `_Z2idIaET_S0_` | `??$id@C@@YACC@Z` | `a` | `C` |
| `uint8` | `unsigned char` | `_Z2idIhET_S0_` | `??$id@E@@YAEE@Z` | `h` | `E` |
| `int16` | `short` | `_Z2idIsET_S0_` | `??$id@F@@YAFF@Z` | `s` | `F` |
| `uint16` | `unsigned short` | `_Z2idItET_S0_` | `??$id@G@@YAGG@Z` | `t` | `G` |
| `int32` | `int` | `_Z2idIiET_S0_` | `??$id@H@@YAHH@Z` | `i` | `H` |
| `uint32` | `unsigned int` | `_Z2idIjET_S0_` | `??$id@I@@YAII@Z` | `j` | `I` |
| `int64` | `long long` | `_Z2idIxET_S0_` | `??$id@_J@@YA_J_J@Z` | `x` | `_J` |
| `uint64` | `unsigned long long` | `_Z2idIyET_S0_` | `??$id@_K@@YA_K_K@Z` | `y` | `_K` |
| `float32` | `float` | `_Z2idIfET_S0_` | `??$id@M@@YAMM@Z` | `f` | `M` |
| `float64` | `double` | `_Z2idIdET_S0_` | `??$id@N@@YANN@Z` | `d` | `N` |
| `char` | `char` | `_Z2idIcET_S0_` | `??$id@D@@YADD@Z` | `c` | `D` |
| `bool` | `bool` | `_Z2idIbET_S0_` | `??$id@_N@@YA_N_N@Z` | `b` | `_N` |

Ba cạm bẫy **thấy được ngay trong bảng**, và không cái nào đoán ra được:

1. **Bảng chữ cái Itanium là `a c d f h i j s t x y b`** — không theo kích thước, không theo thứ tự
   khai báo, và **`b`(bool) nằm cuối**. MSVC còn lạ hơn: `C D E F G H I _J _K M N _N`.
2. **MSVC bỏ qua `unsigned`**: `uint32` → `I` (không phải `J`); `long` (có dấu) mới là `J`.
   Trong khi **Itanium phân biệt**: `int32`=`i` và `uint32`=`j`.
3. **64 bit có tiền tố `_`** ở MSVC (`_J`, `_K`), **không có** ở Itanium (`x`, `y`). Ai tự viết
   `"J"` cho `int64` sẽ sinh symbol **thiếu `_`** — sai, và sai im lặng.

> **Lỗi phép đo đã mắc:** lần đầu gộp cả 12 kiểu vào **một file**, `define` của `id<…>` và `fN`
> xuất hiện **xen kẽ**, bước ghép gán nham mã kiểu cho tên kiểu — **lệch một bậc ở cả 10 dòng**.
> Bảng trông hợp lý, chỉ sai. Sửa: biên dịch **từng kiểu một mình**. Đây là lỗi thứ tư cùng loại
> trong dự án: *bảng đúng định dạng, sai nội dung*.

## 3. Độ sâu: template lồng nhau làm sơ đồ "chèn chữ" vỡ hoàn toàn

Đo thêm (cùng máy, cùng `clang`):

```cpp
template <class T> struct Box { T v; };
template <class T> T take(Box<T> b);
template <class T> void nest(Box<Box<T>> b);
template <class T, int N> void withint(Arr<T, N> a);
```

| Nội dung | Itanium x64 | MSVC x64 |
|---|---|---|
| `take<long>(Box<long>)` | `_Z4takeIlET_3BoxIS0_E` | `??$take@J@@YAJU?$Box@J@@@Z` |
| `nest<long>(Box<Box<long>>)` | `_Z4nestIlEv3BoxIS0_IT_EE` | `??$nest@J@@YAXU?$Box@U?$Box@J@@@@@Z` |
| `withint<long,3>(Arr<long,3>)` | `_Z7withintIlLi3EEv3ArrIT_XT0_EE` | `??$withint@J$02@@YAXU?$Arr@J$02@@@Z` |

Ba điều rút ra, và mỗi điều là một lý do **không thể** giữ `mangle_args`:

1. **Itanium dùng quy chiếu ngược, không chép.** `Box<Box<T>>` = `3BoxIS0_IT_EE` — `S0_` trỏ về
   tham số #0. Nếu chép `l` vào chỗ `S0_` thì symbol **sai**, dù bốn phía khác đều đúng. **Không
   có cách nào biết khi nào dùng `S0_` mà không có mô hình mangle thật.**
2. **MSVC nhân bội cặp `@` theo độ sâu.** `Box<J>` = `U?$Box@J@@@Z` (ba `@`), `Box<Box<J>>` =
   `U?$Box@U?$Box@J@@@@@Z` (nhiều `@` hơn). Số `@` **phụ thuộc độ sâu lồng**, không phải hằng số.
3. **Tham số không phải kiểu (`int N`) có mã riêng.** `3` → `Li3E` (Itanium) / `$02` (MSVC, `3-1`).
   "Chèn chữ" sẽ ra `I3E` / `@3@`.

⇒ Kết luận cho bản sửa: **G9 không thể vá bằng cách "làm `mangle_args` thông minh hơn"**. Nó cần
**mô hình mangle của ABI đích** — cùng gốc với G1/G2 (`emitter.vyn:2226-2291` không có mô hình
nào, chỉ có một hàm thủ công).

## 4. Trạng thái — đây là **bảng vàng**, không phải bản sửa

| Việc | Trạng thái |
|---|---|
| Đo symbol thật của `clang` cho template trên 4 nền | ✅ xong (`theory/g9_mangling.py`, 4/4) |
| Đo độ sâu: lồng nhau + tham số không phải kiểu | ✅ xong (§3) |
| Đo ODR/COMDAT phía **MSVC** bằng `cl.exe` thật | ✅ xong (§5) — `selection 2 (pick any)` |
| Đo `clang` có thay được `cl.exe` | ✅ xong (§5.1) — **12/12** kiểu khớp |
| Bảng vàng **mã kiểu** 12 kiểu Vyn, cả hai ABI | ✅ xong (§2A, `g9_type_codes` 12/12) |
| **Đặc tả M1** — điều kiện từ chối R1–R5 + cách nghiệm thu | ✅ xong (§6.2, §6.3) |
| Hiện thực M1 trong emitter | ❌ **chưa** — nợ duy nhất còn lại của bước rẻ nhất |
| Sửa `mangle_args` đúng ABI (M2) | ❌ chưa — cần mô hình mangle đầy đủ, cùng G1/G2 |

## 5. ODR / COMDAT — đo bằng **link thật trên CẢ HAI ABI**

Template là `inline`, nên hai module cùng dùng `tmax<long>` sinh **hai** bản code. Ai thắng?

| ABI | Cách đo | Symbol là gì | Link hai TU cùng instantiate |
|---|---|---|---|
| **Itanium** | `clang++` + link thật | `define linkonce_odr … comdat` | ✅ gộp làm một |
| **MSVC** | **`cl.exe` 19.51.36248.0** + `link.exe` thật | `selection 2 (pick any)` (COMDAT) | ✅ gộp, **không `LNK2005`** |

Bằng chứng MSVC (không regex, đọc thẳng `dumpbin /symbols a.obj`):

```text
000 01058D98 ABS    notype  Static    | @comp.id
006 00000000 SECT3  notype  Static    | .text$mn
    Section length    8, #relocs 0, #linenums 0, checksum 1316FEF8, selection    2 (pick any)
00E 00000000 SECT3  notype ()  External | ??$tmax@J@@YAJJJ@Z (long __cdecl tmax<long>(long,long))

00A 00000000 SECT5  notype  Static    | .text$mn
    Section length    3, #relocs 0, #linenums 0, checksum 3DEC8164, selection    1 (pick no duplicates)
00C 00000000 SECT5  notype ()  External | ?plainf@@YAJJ@Z (long __cdecl plainf(long))
```

Hai giá trị `selection` là **hằng số của COFF**, không phải suy luận:

- `2 (pick any)` = **COMDAT** ⇒ linker gộp ⇒ template `inline` đúng ODR. Đối ứng Itanium
  `linkonce_odr` + `comdat`.
- `1 (pick no duplicates)` = **không** COMDAT ⇒ thân hàm nằm cùng section với symbol phụ thuộc.
  Hàm thường `plainf` ra `1`, template `tmax` ra `2`. **Đó là đối chứng**: chứng minh không phải
  "mọi section đều `pick any`".

Và exe **chạy thật**, in ra `7` (= `tmax(1,2)+plainf(1)` + `tmax(3,4)`), không chỉ link xong.

⇒ Tin tốt cho Vyn: nếu emitter phát **`linkonce_odr`/`weak`/COMDAT** cho template instantiation
thì "zero-FFI" **không** chỉ đúng trong một module. Nếu phát `strong`, hai TU sẽ **lỗi link trùng**
(`LNK2005` / `multiple definition`).

### 5.1 `clang -triple msvc` có thay được `cl.exe` không? — **có, 12/12**

`theory/g9_mangling.py` chỉ dùng `clang`. Điều đó **chỉ hợp lệ nếu** clang và `cl.exe` sinh cùng
chuỗi — nhất là ở vùng biên (`unsigned long long` mã hoá `_K`, không phải `K`). Đo thật trên 12
kiểu:

| Kiểu | `cl.exe` | `clang -triple msvc` |
|---|---|---|
| `char` | `??$tmax@D@@YADDD@Z` | giống |
| `unsigned int` | `??$tmax@I@@YAIII@Z` | giống |
| `long` | `??$tmax@J@@YAJJJ@Z` | giống |
| `unsigned long long` | `??$tmax@_K@@YA_K_K0@Z` | giống |
| *(12 kiểu)* | **kết quả: 12/12 khop chinh xac** | |

⇒ Có thể dùng `clang` làm chuẩn MSVC **không cần MSVC cài đặt**, kể cả trên CI Linux. Đây là điều
kiện để bảng vàng §1 tái lập được ở mọi nơi.

> **Ba lỗi phép đo đã mắc ở phần MSVC (giữ lại vì đều là loại "bộ đọc sai, thế giới đúng"):**
>
> 1. **Regex `\?` khớp mọi symbol MSVC** ⇒ `weak=True` vô nghĩa (symbol nào cũng có `?`).
> 2. **`dumpbin` in section header *trước* symbol.** Bộ đọc đầu tiên gán symbol vào section
>    *chưa* thấy `selection` ⇒ đọc `tmax` là "thường" (sai). Sự thật: `pick any`.
> 3. **Regex `@Y[A-Z@\d]*` cắt cụt tên chứa `_`** (`??$tmax@_J@@YA_J_J0@Z` → `??$tmax@_J@@YA`),
>    làm 2/12 "khác nhau" — thực ra khớp hoàn toàn. Lỗi y hệt lỗi `IbE|IjE` ở §7.
>
> **Chung một bài học:** cả ba lần, kết luận sai đến từ **bộ đọc tôi viết**, không từ compiler.

## 6. Bước rẻ nhất: **từ chối** trong khi chưa làm đúng

`DESIGN-BACKLOG.md` §5 bước 4: *"không cần làm đúng, chỉ cần **fail** thay vì sinh symbol sai"*.

### 6.1 Ba mức hiện trạng, và cái nào đang là nợ

| Mức | Hành vi | Trạng thái |
|---|---|---|
| **M0** | Sinh symbol bằng **chữ** (hiện tại) | ❌ **đang là lỗi S1** — link sai im lặng |
| **M1** | **Từ chối rõ**: `error` thay vì sinh symbol sai | ❌ **chưa làm** — bước rẻ nhất |
| **M2** | Mangle đúng theo ABI đích | ❌ chưa (cần mô hình mangle, cùng G1/G2) |

### 6.2 Đặc tả M1 — kiểm tra được, không phải "cảm giác an toàn"

Vyn **phải** từ chối (lỗi biên dịch, không sinh symbol) khi **bất kỳ** điều sau đúng:

| Mã | Điều kiện bị từ chối | Vì sao (đo được ở đâu) |
|---|---|---|
| **R1** | Tham số template là **struct/class/enum** | Mã kiểu aggregate phụ thuộc `sizeof` và kế thừa (§3, `G2`) |
| **R2** | Tham số template là **template khác** (lồng) | Itanium dùng `S0_` quy chiếu ngược; MSVC nhân `@` theo độ sâu (§3) |
| **R3** | Tham số là **non-type** (`int N`, `bool B`) | Mã riêng `Li3E` / `$02` (§3) |
| **R4** | Có **parameter pack** hoặc **default argument** | Số tham số thực tế không cố định ⇒ symbol không xác định |
| **R5** | Tham số là **kiểu "lạ"** (`long double`, `__int128`, `_Float16`) | ABI khác nhau theo nền ([TYPE-CLASS.md](windows/TYPE-CLASS.md)) — mã kiểu phải chọn theo nền |

Ngược lại, **được phép** (đã đo, §1 + §2A): tham số là **12 kiểu scalar builtin** ở cột trái.

### 6.3 Cách nghiệm thu M1

Một test chạy được, không phải lời hứa:

```text
t max<T>(T) voi T = int32          ->  sinh symbol `_Z4maxIiET_…` / `??$max@H@@…`   (DAT)
t max<T>(T) voi T = struct S        ->  loi bien dich "G9: chua ho tro R1"          (DAT)
t max<T>(Box<T>)                    ->  loi bien dich "G9: chua ho tro R2"          (DAT)
t max<T, int N>(…)                  ->  loi bien dich "G9: chua ho tro R3"          (DAT)
```

Năm dòng trên là **tiêu chí nghiệm thu** cho bước rẻ nhất: không cần mô hình mangle đầy đủ, chỉ cần
biến S1 **im lặng** thành lỗi **ồn ào** ở đúng chỗ chưa đo được.

## 7. Phản chứng — nếu bảng trên sai thì đo ra sao

| Kết luận | Nếu **sai** thì đo ra |
|---|---|
| Itanium mang `i`/`l`, không phải chữ `int`/`long` | symbol sẽ là `_Z4tmaxIintET_…`; đo được `IiE`/`IlE` |
| Hai specialization khác ký tự | `tmax<int>` và `tmax<long>` ra **cùng** một symbol; đo được hai symbol khác nhau (G9-B) |
| Itanium dùng `S0_` chứ không chép tham số | `tmax2<long,int>` sẽ là `…S0_S1_…` hoặc `…T0_S1_…`; đo được `_Z5tmax2IliET_S0_T0_` — **chép** cho T, **quy chiếu** cho T0 |
| MSVC dùng COMDAT cho template | section của `tmax<long>` sẽ có `selection 1` như hàm thường; đo được **`selection 2 (pick any)`** (§5) |
| `clang -triple msvc` tương đương `cl.exe` | 12 symbol sẽ **khác** nhau ở `_J`/`_K`; đo được **12/12** khớp (§5.1) |
| Độ sâu không phải hằng số | `Box<J>` và `Box<Box<J>>` sẽ có cùng số `@`; đo được `@J@@@Z` vs `U?$Box@J@@@@@Z` |

> **Lỗi phép đo đã mắc (giữ lại):** bản đầu tôi dò `int` bằng `IbE|IjE` trong symbol Itanium.
> Mã thật là **`IiE`** (`i` = int, `l` = long), nên `G9-B` **đỏ dù dữ liệu đúng** — tôi tưởng
> phát hiện lỗi, thực ra là lỗi regex của chính mình. Đây là lần thứ ba trong dự án một khẳng
> định sai vì **bộ đọc** sai, không vì **thế giới** sai. Bài học: khẳng định phải so **hai symbol
> có thật** với nhau, không so với **mã tôi đoán trước**.

## 8. Tái lập

```powershell
python theory/g9_mangling.py           # `g9_mangling`        (4/4, moi nen)
python theory/g9_type_codes.py         # `g9_type_codes`      (12/12, moi nen)
python theory/odr_msvc.py              # `odr_msvc`           (5/5,  can MSVC)
python theory/mangle_clang_vs_cl.py    # `mangle_clang_vs_cl` (2/2,  can MSVC)
python verify.py                       # ca bon, cung 27 khang dinh khac
```

Script chỉ cần `clang++` (tra `PATH` trước, rồi đường dẫn trên máy này). Không cần `cl`,
không cần linker: `clang -cc1 -triple x86_64-pc-windows-msvc` sinh **symbol MSVC** dù không có
MSVC — điều đó cho phép đo cả bốn nền bằng **một** trình biên dịch.
