# Vòng đời phần tử: `vector<T>` với `T` không trivial

> Trang này trả lời **một** câu: khi nào Vyn được phép đặt `T` không trivial vào một container
> ở biên ABI — và hôm nay nó **không** được phép vì lý do gì, đo được.
>
> Đây là trang **sửa sai**. Bốn giả định trong `OWNERSHIP-ABI.md` và `STRING-VEC-ABI.md` đã bị
> phép đo bác bỏ; §1 ghi lại nguyên văn cái sai và số đo bác bỏ nó.
>
> **Đo trên:** `vyn-stage0.exe` (Vyn 0.6.0, commit `dec8e07`), `cl.exe 19.51.36248`
> (`/std:c++20 /MD /O1 /EHsc`), `x86` + `x64`. Tái lập: `python theory/vector_nontrivial.py`
> (**50 kiểm tra**) và các lệnh trong §2.

## 0. Tóm tắt quyết định

| Mã | Quyết định | Căn cứ |
|---|---|---|
| **V1** | `vector<T>` chỉ qua biên khi `T` **trivial** (copy được bằng `memcpy` **và** không cần huỷ) | hôm nay Vyn không gọi được `~T()`, không gọi copy/move ctor — §2 |
| **V2** | "Trivial" là tính chất **đo được** trên target, không phải định nghĩa lý thuyết | `std_survey.py` + §4 |
| **V3** | `T` không trivial ⇒ ở biên dùng `vector<unique_ptr<T>>` hoặc handle mờ, **không** `vector<T>` | §6 |
| **V4** | Drop glue là việc của **compiler**, không phải của thư viện | thư viện không có cú pháp nào gọi `~T` — §2.2 |
| **V5** | Hôm nay `T x = y` là **bit-copy** kể cả khi `T` có copy ctor ⇒ mọi struct có dtor mà bị copy là double-free tiềm năng | S0, §2.3 |
| **V6** | Relocation của `vector<T>` phải là move-construct + huỷ nguồn; `memcpy` chỉ đúng khi `T` trivial | §5.1 |
| **V7** | `std::string` memcpy-relocate **tình cờ** đúng — ghi nhận, **không** được dựa vào | §5.3 |
| **V8** | Phần tử đa hình tra cho C++ `delete` phải có `??_G` ở slot 0 | `OWNERSHIP-ABI.md` O6 |
| **V9** | Không `vector<bool>` | proxy bit, không có `T*` |
| **V10** | Vyn không có exception ⇒ drop chỉ cần huỷ **tiền tố đã construct**, không cần unwind table | §7 |
| **V11** | Bốn fixture nghiệm thu bắt buộc (§8) | cổng tự kiểm |
| **V12** | Ba gói theo thứ tự: field glue → explicit dtor call → move/copy ctor | §9 |

## 1. Bốn giả định đã bị bác bỏ

Ghi nguyên văn để người sau không lặp lại:

| # | Đã viết | Đo được | Kết luận |
|---|---|---|---|
| 1 | "Vyn **không có** destructor do người dùng định nghĩa" (`OWNERSHIP-ABI.md` §1) | `struct Logger { ~Logger() {...} }` biên dịch, IR có `?1Logger@@AEXAAV@Z`, RAII gọi đúng lúc | **SAI**. Vyn **có** dtor. Lý do O3 phải viết lại (§3.1) |
| 2 | "Vyn không có hook huỷ ⇒ RAII của Vyn không dọn được bộ nhớ C++ cấp" (`OWNERSHIP-ABI.md` O3) | dtor do người dùng viết **chạy được** ⇒ Vyn *có* hook, chỉ thiếu *drop glue* cho field | đúng hệ quả, **sai lý do** — sửa ở §3.1 |
| 3 | "`cap = len` sẽ làm C++ cấp phát lại" (`STRING-VEC-ABI.md` §3.6) | đo được, giữ nguyên: `cap()` của `u32string` rỗng = 3, ≠ `len` | **đúng**, không sửa |
| 4 | "memcpy một `std::string` SSO để lại con trỏ treo" (bản nháp của trang này) | memcpy chuỗi SSO **đúng**: ký tự nằm trong object nên bản sao đọc buffer của chính nó | **SAI**. Chỉ chuỗi **dài** mới hỏng, và hỏng kiểu **double free**, không phải đọc treo — §5.2 |

Bài học ghi lại: cả bốn chỗ đều là chỗ tôi suy ra từ *đọc spec* thay vì *chạy compiler*. Cùng
một loại lỗi, bốn lần.

## 2. Hiện trạng Vyn — đo bằng `vyn-stage0`, không đọc spec

### 2.1. Cái Vyn **làm được**

| Khả năng | Bằng chứng (IR do `vyn-stage0` phát) |
|---|---|
| destructor do người dùng định nghĩa | `define void @"?1Logger@@AEXAAV@Z"(ptr %arg0)` |
| RAII: biến cục bộ ra khỏi scope thì `~T()` chạy | `call void @"?1Logger@@AEXAAV@Z"(ptr %b.1)` ngay trước `ret` |
| dtor của **struct template specialization** | `call void @"?1Vec_Logger_@@AEXAAV@Z"(ptr %v.0)` |
| constructor có member-init list | `Logger(int32 v) : id(v)` → `store i32 %tmp.2, ptr %tmp.1` |
| `template <typename T>` struct + function, `sizeof(T)` trong template | §2.4 |

### 2.2. Cái Vyn **không** làm được — bốn lỗ hổng

**(a) Không chaining dtor của field.** Đây là lỗ hổng nặng nhất.

```vyn
struct Logger { int32 id; ~Logger() { printf("dtor Logger\n"); } };
struct H { Logger l; ~H() { printf("dtor H\n"); } };
int32 main() { H h; return 0; }
```

IR của `vyn_main` (nguyên văn, rút gọn):

    %h.0 = alloca %struct.H
    store %struct.H zeroinitializer, ptr %h.0
    call void @"?1H@@AEXAAV@Z"(ptr %h.0)      ; ~H chạy
    ret i32 %tmp.0

**Không có** `call void @"?1Logger@@AEXAAV@Z"`. `~H` chạy, `~Logger` **không**. Nguyên nhân đọc
được trong `hir_builder.vyn:2758` (`record_dtor_var`): nó chỉ đăng ký biến cục bộ mà **bản thân
kiểu đó** có dtor; không có bước đệ quy vào field.

Hệ quả trực tiếp: mọi struct chứa field có dtor đều **rò rỉ** khi ra khỏi scope. Đây không phải
chuyện của `vector` — nó là chuyện của toàn ngôn ngữ, và `vector<T>` chỉ là ca dễ thấy nhất.

Biến thể tệ hơn, và là lý do [`vyn_lifetime_probe.py`](../../theory/vyn_lifetime_probe.py) theo dõi
lỗ hổng này bằng **hai** fixture: bỏ `~H` khỏi `H` (`struct H { Logger l; }`) thì **không có gì
chạy cả** — không `~H`, không `~Logger`. Một bản vá chỉ xử lý trường hợp chủ sở hữu *có* `~H` sẽ
làm fixture thứ nhất xanh và để fixture thứ hai đỏ; hai dòng riêng buộc phải sửa đúng gốc
(`needs_drop` đệ quy), không phải vá triệu chứng.

**(b) Không có cú pháp gọi dtor tường minh.** Cả hai dạng đều là lỗi cú pháp:

    this.e.~Logger();        // error: expected member name after '.' or '->'
    this.e.~T();             // error: expected member name after '.' or '->'

Nghĩa là một container **không thể viết** "huỷ phần tử thứ i" — dù `T` cụ thể hay là tham số
kiểu. Đây là lý do V4: glue phải do compiler sinh, thư viện không có cách nào tự làm.

**(c) Copy constructor được parse nhưng không được gọi.** `C b = a;` sinh ra:

    %tmp.1 = load %struct.C, ptr %a.0
    store %struct.C %tmp.1, ptr %b.1        ; bit-copy thô

`?0C@@AEXAAV@Z` (copy ctor) **không** được gọi. Vyn nhận cú pháp `C(const C& o)` (§2.5) nhưng
ngữ nghĩa copy vẫn là C-style bit-copy. Với kiểu có dtor, điều này cho ra hai object cùng sở hữu
một tài nguyên ⇒ double free. Đây là **S0** (§5.2 có phép đo tương ứng phía C++).

**(d) Không có move constructor.** `C(C&& o)` → `error: expected ',' between parameters`. Nên
relocation kiểu move-construct hiện **không viết được bằng Vyn**.

### 2.3. Vì sao đúng bốn lỗ hổng này chặn `vector<T>`

Một `vector<T>` không trivial cần đúng bốn thao tác, mỗi thao tác ứng một lỗ hổng:

| Thao tác | C++ làm gì (đo §4) | Vyn hôm nay |
|---|---|---|
| huỷ vector | `~T()` cho từng phần tử | **(b)** không gọi được |
| grow | move-construct từng phần tử sang khoi mới | **(c)(d)** không có move/copy ctor |
| bỏ khoi cũ | `~T()` từng phần tử cũ | **(b)** |
| struct chứa `vector` | chaining `~vector()` | **(a)** không chaining |

Không lỗ hổng nào vá được ở tầng thư viện. Đó là nội dung của V4.

### 2.4. Cái Vyn làm được, ghi để công bằng

`template <typename T> struct Vec { T* data; int32 len; ~Vec() {...} };` biên dịch, và dtor của
`Vec<Logger>` **được gọi tự động**. Nghĩa là *khung* container hoạt động; chỉ *vòng đời phần tử*
là thiếu. Đây là tin tốt: không phải viết lại từ đầu.

### 2.5. §2.2(c) không phải chuyện lý thuyết — nó crash hôm nay

Sau khi viết §2.2(c) tôi mới dựng được phép đo chạy thật, và kết quả nặng hơn "hai object cùng sở
hữu": nó **giết tiến trình**. Nguồn (`Buf` cấp 4 byte, copy ctor khai báo deep copy, dtor free):

```vyn
struct Buf {
    int32* p;
    Buf(int32 v) { unsafe { this.p = (int32*)__vyn_alloc(4); *this.p = v; } }
    Buf(const Buf& o) { unsafe { this.p = (int32*)__vyn_alloc(4); *this.p = *o.p; printf("COPY\n"); } }
    ~Buf() { unsafe { printf("free %d\n", *this.p); __vyn_free(this.p); } }
};
int32 main() { Buf a(42); Buf b = a; return 0; }
```

| Ai biên dịch | Copy ctor được gọi | Kết quả chạy |
|---|---|---|
| `vyn-stage0` | **không** (không có `?0Buf@@` ở call site) | `exit = -1073740940` = `0xC0000374` `STATUS_HEAP_CORRUPTION` |
| `clang++` cùng cấu trúc nguồn | **có** (in `COPY`) | `free 42` / `free 42` / `exit = 0` |

Đối chứng âm: bỏ đúng dòng `Buf b = a;` → `free 42`, `exit = 0`. Nên nguyên nhân là phép copy, không
phải runtime.

Hai hệ quả cho tài liệu này:

1. **§2.2(c) là mức S0 theo đúng nghĩa đen** — không phải "ngữ nghĩa sai" mà "chương trình chết".
2. **§9 đã phải đổi thứ tự** vì phép đo này: copy semantics (G-0) phải sửa **trước** drop glue
   (G-a), nếu không glue chỉ làm lỗi lan rộng.

Lưu ý công bằng cho Vyn: nếu **không** khai báo copy ctor, C++ cũng bit-copy và cũng double free —
đó là lỗi của người viết, và Vyn giữ đúng ngữ nghĩa đó theo `spec/ownership.md` §1. Cái **sai** là
khi copy ctor **có** mà bị bỏ qua. Thi công: [`HANDOFF-DROP-GLUE.md`](../HANDOFF-DROP-GLUE.md) §3, §5.

## 3. Sửa lại phần đã viết sai

### 3.1. `OWNERSHIP-ABI.md` O3 — giữ quyết định, đổi lý do

Bản cũ viết: "Vyn không có hook huỷ ⇒ RAII của Vyn không dọn được bộ nhớ C++ cấp."

Đúng phải là: **Vyn có hook huỷ** (`~T()` do người dùng viết chạy được), nhưng:

1. Nó chỉ chạy cho **biến cục bộ có kiểu tự khai báo dtor** — không chaining field (§2.2a).
2. Nó là C++-style: một `~T()` do người dùng viết, **không** phải một trait/hook mà thư viện
   generic cài được.

Nên quyết định O3 (ra biên chỉ dùng cặp `operator new`/`operator delete`) **vẫn đúng**, nhưng lý
do phải viết lại là "Vyn không có drop glue đệ quy", không phải "Vyn không có dtor". Hai câu này
khác nhau ở chỗ: câu thứ hai nghe như giới hạn vĩnh viễn, câu thứ nhất là một hạng mục còn thiếu.

### 3.2. `STRING-VEC-ABI.md` S5 — vẫn đúng, nay có số

S5 cấm `T` không trivial qua biên. Đúng, và nay giải thích được **chính xác** vì sao, thay vì
"Vyn không có hook": vì `vector<string>` cần gọi `~string()` cho từng phần tử, và Vyn không có
cú pháp nào để viết điều đó (§2.2b).

## 4. C++ làm gì — 50 con số đo được

`python theory/vector_nontrivial.py`, x64 **và** x86, kết quả giống nhau trừ `sizeof`:

| Nhóm | Số đo | Ý nghĩa |
|---|---|---|
| huỷ | `destroy_dtors_3 = 3`, `destroy_dtors_7 = 7` | huỷ vector gọi `~T()` **đúng một lần mỗi phần tử** |
| grow | `grow_moves = 3`, `grow_copies = 0`, `grow_dtors = 3`, `grow_no_copy = 1` | 3 phần tử cũ được **move-construct** sang khoi mới rồi **huỷ** — không copy, không memcpy |
| trivial | `trivial_moved_ptr_changed = 1`, `trivial_values_ok = 1` | `vector<Plain>` realloc **có** đổi địa chỉ khoi nhưng không gọi ctor/dtor nào |
| `sizeof` | `vec_int = 24`, `vec_str = 24`, `same_size = 1` (x86: 12/12) | `vector<int>` và `vector<string>` **cùng kích thước** — hình dạng không nói gì về ngữ nghĩa |

Dòng `grow_moves = 3 / grow_copies = 0` là bằng chứng định lượng cho V6: MSVC **không** memcpy
khi `T` không trivial. Nếu Vyn memcpy, nó sẽ khác C++ ở đúng chỗ này.

## 5. `memcpy` — chỗ nào hỏng, chỗ nào không

Đây là phần tôi đã viết sai một lần, nên ghi cả hai chiều.

### 5.1. `T` không trivial tự trỏ: memcpy **hỏng**

    struct SelfRef { int v; int* p; SelfRef() : v(7), p(&v) {} ... };

    selfref_before          = 1     // trước khi copy: p trỏ đúng &v
    memcpy_selfref_broken   = 1     // sau memcpy: p vẫn trỏ &a.v, không trỏ &m->v
    move_selfref_ok         = 1     // move-ctor sửa lại: p trỏ &n.v

Đây là lý do **tổng quát** để V6 đúng: memcpy sao chép **byte**, không sửa con trỏ nội bộ.

### 5.2. `std::string` dài: hỏng kiểu **double free**, không phải đọc treo

    long_is_heap            = 1     // 40 ký tự -> dữ liệu ngoài object
    long_memcpy_two_owners  = 1     // hai object cùng trỏ một khoi heap
    long_memcpy_double_free = 1     // huỷ cả hai -> free hai lần cùng một con trỏ

Lần đo đầu tôi kỳ vọng "con trỏ nội bộ trỏ về object cũ ⇒ đọc treo". Sai. Với `std::string`
**dài**, con trỏ heap không mang offset nên memcpy chép **đúng giá trị con trỏ**; cái hỏng là
**quyền sở hữu** — hai object cùng nghĩ mình chủ khoi đó. Triệu chứng là double free (heap
corruption, `0xC0000374`), không phải đọc rác. Triệu chứng khác nhau ⇒ cách truy lỗi khác nhau,
nên phải ghi đúng.

### 5.3. `std::string` ngắn (SSO): memcpy **đúng** — và đây là cái bẫy

    sso_is_short                 = 1    // 7 ký tự -> dữ liệu nằm trong object
    sso_memcpy_ptr_not_into_src  = 1    // bản sao đọc buffer của chính nó
    sso_memcpy_value_ok          = 1

    relocate_value_ok            = 1    // memcpy-rồi-bỏ-nguồn (không huỷ nguồn) vẫn đúng
    relocate_double_free         = 0

Nghĩa là: memcpy-relocate `std::string` **tình cờ** đúng, vì (i) dữ liệu SSO nằm trong object và
(ii) con trỏ heap không mang offset. Một bộ test chỉ thử chuỗi ngắn sẽ **xanh** và kết luận sai
rằng memcpy an toàn.

Đây chính là V7: ghi nhận hiện tượng, **không** đưa vào hợp đồng. Hợp đồng nói "trivial mới
memcpy"; nếu một ngày MSVC đổi `std::string` (ví dụ thêm con trỏ nội bộ), test đỏ chứ không âm
thầm sai.

## 6. Thiết kế: hai tầng, và ranh giới giữa chúng

### 6.1. Tầng compiler — drop glue

Cần một hàm sinh tự động, `drop_in_place(T*, count)`, đệ quy theo cấu trúc `T`:

    drop(T)                    nếu T có ~T() do người dùng:  call T::~T(p)
    drop(T)                    nếu T là struct:              drop(field_i) cho từng field
    drop(T)                    nếu T là mảng [N]E:           drop(E) × N
    drop(T)                    nếu T là int/float/ptr/enum:  không làm gì
    drop_vector(T* p, n)       nếu T cần drop:              drop(T) × n ; __vyn_free(p)
                               nếu T không cần drop:        __vyn_free(p)

Ba tính chất phải giữ, mỗi cái kiểm được:

1. **Đệ quy** — không đệ quy thì `struct H { Logger l; }` vẫn rò rỉ (§2.2a).
2. **Đa hình** — nếu `T` có dtor ảo, gọi qua slot 0 của vftable (`??_G`, xem `ABI-VTABLE.md`
   §1.2), không gọi trực tiếp.
3. **Không cấp phát, không ném** — glue chỉ gọi dtor và `__vyn_free`; Vyn không có exception nên
   không cần bảng unwind (V10).

### 6.2. Tầng thư viện — `vector<T>`

Sau khi có glue, `vector<T>` chỉ còn là bố cục đã chốt (`STRING-VEC-ABI.md` S4) cộng ba lời gọi
glue:

| Thao tác | Cần gì |
|---|---|
| `~vector()` | `drop_vector(data, len)` |
| `grow` | move-construct `len` phần tử sang khoi mới, `drop_vector(data_old, len)`, `__vyn_free(data_old)` |
| `erase`/`insert` | move-construct phần đuôi, `drop_in_place` phần bị bỏ |
| `clear` | `drop_in_place(data, len)`, `len = 0` |

### 6.3. Ranh giới

`vector<T>` bit-tương thích `std::vector<T>` **chỉ khi** `T` trivial (V1). Khi `T` không trivial,
bố cục vẫn giống nhưng **ngữ nghĩa** khác ⇒ cấm qua biên, và phải báo lỗi **lúc biên dịch**
(một `static_assert` trong header mirror), không phải lúc chạy.

## 7. Vì sao thiếu exception lại làm bài này dễ hơn

C++ phải xử lý "construct phần tử thứ k thì ném ⇒ huỷ k phần tử trước". Vyn **không có**
`try`/`catch`/`throw` (`dropped.md` §2.3) ⇒ mọi thao tác của `vector<T>` là toàn phần hoặc
không làm gì. Nên V10: glue chỉ cần huỷ **tiền tố đã construct**, không cần cleanup landing pad.

Đây là một trong ít chỗ Vyn **đơn giản hơn** C++, và nên nói rõ khi so sánh chi phí FFI — nhưng
chỉ sau khi glue tồn tại; hôm nay nó chưa có nên không được tính vào bất kỳ số đo nào.

## 8. Nghiệm thu — bốn fixture bắt buộc

| # | Ca | Kỳ vọng đo được | Trạng thái |
|---|---|---|---|
| 1 | `struct H { Logger l; }` ra khỏi scope | `~Logger` chạy **đúng 1 lần** | 🔴 hôm nay 0 lần |
| 2 | `vector<Logger>` 5 phần tử bị huỷ | `~Logger` chạy **đúng 5 lần** | 🔴 cần glue |
| 3 | `vector<Logger>` grow từ 3 sang 6 | 3 move + 3 dtor (như C++, §4), **0** copy | 🔴 |
| 4 | `vector<Logger>` bitcast sang `std::vector<Logger>` | **từ chối biên dịch** (V1) | 🔴 chưa có cổng |

Ca 4 là ca dễ bỏ sót nhất và cũng là ca bảo vệ người dùng: thiếu nó thì người ta sẽ bitcast, và
lỗi xuất hiện ở chỗ khác hoàn toàn (heap corruption trong một thư viện C++ không liên quan).

## 9. Lộ trình — bốn gói, theo thứ tự phụ thuộc

> **Thứ tự ở đây đã sửa một lần** (sau khi đo được §2.5). Bản trước của mục này nói "G-a phải
> trước cả hai" và **sai**: G-a làm *nhiều chỗ hơn* chạy dtor, nên nếu copy semantics còn bit-copy
> thì mỗi chỗ thêm glue là một chỗ mới có thể double free. Ghi lại để không ai đảo lại.

| Gói | Nội dung | Vì sao phải ở vị trí này |
|---|---|---|
| **G-0** | copy ctor khai báo phải **thật sự được gọi** (vá §2.2c → vá S0) | **đang crash**: `Buf b = a;` với copy ctor khai báo → bit-copy → `0xC0000374` (§2.5). Sửa trước hay G-a sẽ **mở rộng** lỗi này ra mọi struct lồng nhau |
| **G-a** | drop glue đệ quy cho field + mảng (vá §2.2a) | không có nó thì mọi struct lồng nhau rò rỉ, kể cả `unique_ptr<Logger>` |
| **G-b** | cú pháp/biểu thức gọi dtor tường minh (vá §2.2b) | cần cho `drop_in_place` của container |
| **G-c** | move constructor **thật sự được gọi** (vá §2.2d) | cần cho grow/erase của `vector<T>` không trivial |

G-0 và G-a **phải sửa cùng nhau hoặc theo đúng thứ tự này**, và cả hai đều chạm
`record_dtor_var`/`emit_dtor_calls` (`hir_builder.vyn:2757-2850`) nên đừng làm ở hai nhánh song
song. G-b cần một node AST mới. G-c là gói riêng, chỉ `vector<T>` cần.

Chi tiết thi công — `file:dòng` cho cả hai đầu cần sửa, bảy cạm bẫy, bảy fixture nghiệm thu:
**[`docs/HANDOFF-DROP-GLUE.md`](../HANDOFF-DROP-GLUE.md)**. Trang đó bàn giao cho đội phát triển
Vyn và **không** cần đọc phần ABI của tài liệu này.

## 10. Tái lập

    python theory/vector_nontrivial.py      # 50 kiem tra, x86 + x64
    python theory/ownership_parity.py       # 47 kiem tra
    python theory/string_family.py          # 92 kiem tra
    python theory/vyn_lifetime_probe.py     # trang thai 4 lo hong cua Vyn
    python verify.py                        # 9 khang dinh + 2 dong INFO

Các lệnh đo Vyn trong §2 (dùng `vyn-stage0.exe`, đặt `IRIS_VYN` nếu khác đường dẫn):

    vyn-stage0 t2.vyn -o t2.ll      # dtor cua struct template: co
    vyn-stage0 t3.vyn -o t3.ll      # field co dtor: KHONG duoc goi
    vyn-stage0 c3.vyn -o c3.ll      # copy ctor: parse duoc, KHONG duoc goi
    vyn-stage0 c4.vyn -o c4.ll      # move ctor: loi cu phap
