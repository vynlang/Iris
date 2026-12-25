# Bố cục & ABI của quyền sở hữu: `unique_ptr<T>`, `unique_ptr<T, D>`, `rc_ptr<T>`

> ## ⚠️ Trạng thái 0.7.0 — đọc trước
>
> **Vyn 0.7.0 đã có `unique_ptr<T>`** (trường `raw_`: `{ptr@0}`, **8 B / 8**, Win64 = Linux — đo
> bằng `theory/std8_layout.py`, 123/123; `STD8-ABI.md` §2). Nhưng:
>
> - **Chỉ layout khớp** `std::unique_ptr<T>` (8 B, con trỏ @0). **Không by-value object**:
>   `std::unique_ptr<T>` là kiểu **nontrivial** nên C++ truyền bằng **con trỏ ẩn** (`%rcx` Win64 /
>   `%rdi` Linux) và trả bằng **`sret`** (`%rcx`/`%rdi`) — đo asm `ref3.cpp`; Vyn truyền **raw
>   ptr** (`%rcx`/`%rdi`) và trả **`%rax`** (`make_uptr`) — **lệch ở chiều trả về** (và bản chất
>   tham số khác: C++ là tham chiếu ẩn tới object, Vyn là giá trị con trỏ).
> - Vì vậy: tên `unique_ptr` giữ nguyên, **tên không còn là lời hứa bitcast đầy đủ** — chỉ hứa
>   layout/con trỏ. Qua biên theo giá trị cần thunk (hoặc chỉ dùng con trỏ thô / `T*`).
> - Nguồn chân lý hiện tại: [STD8-ABI.md](STD8-ABI.md) §0/§4/§5,
>   [FINDINGS-v0.7.0.md](FINDINGS-v0.7.0.md). Các bảng `std::unique_ptr<T,D>`/`rc_ptr`/`arc_ptr`
>   dưới đây vẫn là đề xuất (chưa có trong `std/` 0.7.0, trừ `unique_ptr<T>`).
> - `ownership_parity.py` (47 kiểm) đo **C++**; không chạy lại phần Vyn 0.7.0 — số Vyn ở
>   `std8_layout.py`.

> `arc_ptr<T>` (đếm nguyên tử) **chưa** thuộc hợp đồng — xem §3.4.

> **Nguyên tắc** (như `STRING-VEC-ABI.md`): đây là kiểu **của Vyn**, ABI riêng, tên symbol
> riêng. Bố cục được *chọn* để bit tương thích với STL của target ở những chỗ **an toàn**,
> và **cố ý không** tương thích ở những chỗ tương thích sẽ là bẫy.
>
> Quy tắc chọn (S10): Vyn định nghĩa bố cục trước, rồi *kiểm* xem có khớp không. STL đổi thì
> Vyn không đổi theo — chỉ đường bitcast mất, và test báo đỏ.
>
> **Đo trên:** MSVC `cl.exe 19.51.36248`, `/std:c++20`, `/MD`, `x86` + `x64`; IR do
> `clang++ 21.1.6 -target x86_64-pc-windows-msvc`. Tái lập: `python theory/ownership_parity.py`
> (**47 kiểm tra**, output ở §9). Mọi con số dưới đây là output máy.

## Luật đặt tên: mượn tên STL **chỉ khi** bitcast được

> **Gốc của luật này là bản chất ngôn ngữ, không phải sở thích.** Vyn giữ **tên** và **cách
> dùng** của C++ (80–90% cú pháp lấy trực tiếp từ C++), thêm ràng buộc ở chỗ C++ để ngỏ — nhưng
> **không** phải superset chạy nguyên. Cách nói chính xác, theo chính README của Vyn: *"nếu C3
> là modern C, thì Vyn là modern C++"* — quen, **không** drop-in.
>
> **Đừng nhầm với Safe C / Safe C++** ([safe-c-project/safe-c](https://github.com/safe-c-project/safe-c)).
> Dự án đó giữ **nguyên ngôn ngữ**, thêm một chế độ kiểm tra (`-fsafe-c`/`-fsafe-cxx`), thoát
> bằng `__unsafe`, và **ABI tương thích** với C/C++: file vẫn là C/C++ chuẩn, compiler khác bỏ
> qua attribute. Vyn **không** như vậy — nó là **ngôn ngữ mới cùng họ**, có ABI riêng, và
> `unverified`/`unsafe` **không** biến mã C++ thành mã Vyn hợp lệ. Thời còn tên **Ivy** mới có
> thể nói "superset"; Vyn thì không, và tài liệu này không được nói hộ.
>
> Mã C++ chuyển sang được **từng phần**, và phần nào vào cửa nào là tuỳ mã: vướng kiểm tra
> borrow → `unverified`; cần thao tác thô → `unsafe`; còn lại **phải sửa**. Vì vậy tên Rust
> không có chỗ đứng ở đây.

Vyn dùng lại tên kiểu của STL ở đúng chỗ nó **thay thế được** kiểu STL đó:

| Nguyên tắc | Hệ quả |
|---|---|
| Mượn tên STL ⇔ bitcast đã **đo** được | `unique_ptr<T>`, `unique_ptr<T, D>` (**ghi chú 0.7.0:** `unique_ptr<T>` chỉ khớp **layout** 8 B, không by-value object — xem banner) |
| Bố cục khác STL ⇒ **tên riêng của Vyn** | `rc_ptr<T>`, `arc_ptr<T>` — và vì tên khác, không ai bitcast nhầm |
| Không có kiểu STL tương ứng ⇒ tên riêng | `rc_ptr<T>` (đếm không nguyên tử) không có kiểu STL nào để mượn |

> **0.7.0 chốt:** giữ tên hiện có; tên **không hứa bitcast**. `unique_ptr<T>` giữ tên nhưng chỉ
> hứa hình dạng 8 B `{ptr}`, không hứa truyền/nhận object by value như `std::unique_ptr<T>`.

Vyn **không** có `Box`, `Rc`, `Arc` — đó là tên Rust. `rc_ptr`/`arc_ptr` là tên **của Vyn**, viết
snake_case + `_ptr` cho đồng dạng với `unique_ptr`, và **không** hứa bố cục giống `Rc`/`Arc` của
Rust (§3.2): đếm không nguyên tử / nguyên tử, một khối, không có `weak` riêng như Rust.

Trang này đã sai **hai** lần về tên, và cả hai lần đều vì cùng một lý do — đặt tên theo thứ khác
rồi mới nghĩ đến hệ quả:

1. `Box<T>`/`Rc<T>`/`Arc<T>` (Rust) — Vyn không theo mô hình Rust.
2. `shared_ptr<T>` của Vyn — trùng tên `std::shared_ptr` nhưng **khác bố cục**, buộc O5 phải
   giải thích "trùng tên không trùng bố cục", tức tự tạo ra một cái bẫy rồi dán nhãn cảnh báo.

Nay luật gọn: **tên STL là một lời hứa bitcast**. Kiểu đếm tham chiếu của Vyn (`rc_ptr`, và
`arc_ptr` khi có) không mang tên STL, nên không ai bitcast nhầm — cái tên đã nói điều đó, không
cần O5 dài dòng.

## 0. Tóm tắt quyết định

| Mã | Quyết định | Lý do (đo được) |
|---|---|---|
| **O1** | `unique_ptr<T>` = **1 từ**, chỉ con trỏ; null = rỗng | cùng **layout** với `std::unique_ptr<T>`: 8 B (x64) / 4 B (x86), con trỏ ở offset 0. **0.7.0:** chỉ layout khớp; **không** by-value (C++ nontrivial → con trỏ ẩn/sret; Vyn raw ptr `%rcx`/`%rdi`, trả `%rax`) |
| **O2** | `unique_ptr<T, D>` = **2 từ** `{deleter, ptr}` — deleter **trước** | MSVC đặt deleter ở word 0 (đo), `sizeof` 16/8 B |
| **O3** | Vyn **không bao giờ** để RAII của mình giải phóng bộ nhớ C++ cấp | RAII của Vyn giải phóng bằng `__vyn_free`→`free`, không phải `operator delete`; và Vyn không có drop glue để gọi dtor của kiểu khác (§1) |
| **O4** | `rc_ptr<T>` = 2 từ `{ptr, control}`; control block **một khối** với object | như `make_shared`: 1 lần cấp phát thay vì 2 |
| **O5** | Kiểu đếm tham chiếu của Vyn **không** bitcast `std::shared_ptr`; trao cho C++ thì qua **hàm helper** | control block là của Vyn, không phải của MSVC; `shared_ptr(raw)` cấp **2** khối, `make_shared` cấp **1** — hình dạng không suy ra được ngữ nghĩa. Và `arc_ptr` chưa chốt (§3.4) |
| **O6** | Object đa hình trao cho C++ `delete` phải có `??_G` ở **slot 0** của vftable | `delete` qua base ảo đi vào slot 0; slot đó là scalar deleting dtor (2 tham số: `this`, `bool`) |
| **O7** | Ở biên chỉ dùng cặp `operator new`/`operator delete`, không `malloc`/`free` | hai cặp này không thay thế nhau; `free` sau `new` là hỏng heap, không phải "hơi sai" |
| **O8** | Chỉ `/MD`. `/MT`, `/MDd` ngoài phạm vi | kế thừa S6/S7: hai CRT khác nhau thì `delete` chéo là undefined |
| **O9** | `alignof(T) > 16` phải cấp bằng aligned new **tường minh** | `__STDCPP_DEFAULT_NEW_ALIGNMENT__ = 16`; `new` của `alignas(32)` vẫn gọi `??2@YAPEAX_K@Z` (đo trên clang 21) |
| **O10** | Không khẳng định nào ở đây thiếu kiểm tra tự động | 47 kiểm tra trong `theory/ownership_parity.py` |
| **O11** | `arc_ptr<T>` **chưa** thuộc hợp đồng; mở khi có thread + test TSan có biến thể sai | §3.4. Viết trước là đặc tả không thể phản chứng |

## 1. Hiện trạng Vyn: có gì, thiếu gì

Đọc `spec/ownership.md` và `spec/vyn07.md` @ `dec8e07`:

- **Có** RAII: biến sở hữu ra khỏi phạm vi thì `~T()` được gọi tự động
  (`ownership.md:38`), ví dụ trong spec là `~free(p)` cho con trỏ `malloc`.
- **Có** `move()` builtin (`ownership.md:62-100`) và trạng thái moved-out ở mức
  compile-time.
- **Có** `new`/`delete` nhưng **chỉ trong `unsafe`** (`dropped.md:206`); `new T` hạ xuống
  `lower_new` (`emitter.vyn:4313`).
- **Có** destructor do người dùng định nghĩa: `struct Logger { ~Logger() { … } };` biên dịch, và
  RAII gọi nó đúng lúc. Đo bằng `vyn-stage0`: dtor phát ra `?1Logger@@AEXAAV@Z`, gọi ở cuối scope.
  (Bản đầu của trang này viết "không có" — **sai**; xem `NONTRIVIAL-ELEM-ABI.md` §1.)
- **Không có** *drop glue*: một struct chứa field có dtor **không** huỷ field đó. `~H()` chạy,
  `~Logger` thì không — đo được, `NONTRIVIAL-ELEM-ABI.md` §2.2a. Nguyên nhân:
  `record_dtor_var` (`hir_builder.vyn:2758`) chỉ đăng ký biến mà **bản thân kiểu** có dtor,
  không đệ quy vào field.
- **Không có** cú pháp gọi dtor tường minh: `x.~T()` là lỗi cú pháp, cả với `T` cụ thể lẫn tham
  số kiểu (`NONTRIVIAL-ELEM-ABI.md` §2.2b). Nên thư viện generic không thể tự huỷ phần tử.
- **Không có** move constructor (`C(C&&)` là lỗi cú pháp) và copy constructor được parse nhưng
  **không được gọi** — `C b = a` vẫn là bit-copy (`NONTRIVIAL-ELEM-ABI.md` §2.2c/d).

Hệ quả trực tiếp, và là gốc của cả trang này:

1. Vyn **không thể** nhận một con trỏ do C++ cấp rồi để RAII của mình dọn — RAII của Vyn giải
   phóng bằng đường của Vyn (`__vyn_free` → `free`), không phải `operator delete` (O3). Lý do
   **không** phải "Vyn không có dtor" mà là "Vyn không có drop glue đệ quy và không gọi được dtor
   của kiểu khác" — hai câu này khác nhau: câu sau là một hạng mục còn thiếu, không phải giới hạn
   vĩnh viễn.
2. Vyn **không thể** huỷ từng phần tử của `vector<T>` khi `T` không trivial — đó chính là lý do
   S5 trong `STRING-VEC-ABI.md` cấm `T` không trivial, và toàn bộ việc này nằm ở
   `NONTRIVIAL-ELEM-ABI.md` (gói G-a/G-b/G-c).
3. Mọi thứ "sở hữu" ở biên phải mang **hàm giải phóng đi kèm** — tức `unique_ptr<T, D>`, không
   phải `unique_ptr<T>` trần.

## 2. Bố cục đo được

### 2.1 `unique_ptr` của Vyn và `std::unique_ptr` của target

    x64: unique_ptr<T>            8 B, align 8, con trỏ offset 0
    x64: unique_ptr<T, void(*)(T*)> 16 B, align 8, deleter offset 0, con trỏ offset 8
    x86: unique_ptr<T>            4 B, align 4
    x86: unique_ptr<T, void(*)(T*)>  8 B, align 4

Thứ tự **deleter trước, con trỏ sau** là điều dễ đoán sai: trực giác bảo "con trỏ là thứ
chính, phải đứng đầu". Đo được thì ngược lại, vì MSVC dùng `compressed_pair` và đặt thành phần
rỗng/khác rỗng theo thứ tự khai báo của nó. Nếu Vyn đặt con trỏ ở word 0 cho `unique_ptr<T, D>` thì
mọi lần chuyển nhượng đều gọi sai hàm.

**Linux bất đồng với Windows — đo 2026-12-12 (libstdc++ 12.2, WSL Debian, `g++ -std=c++20`):**

    x64 libstdc++: unique_ptr<int>             8 B  align 8
    x64 libstdc++: unique_ptr<int, D4>        16 B  align 8   con trỏ ở offset 8, không phải 0
    x64 libstdc++: shared_ptr<int>            16 B
    x64 libstdc++: weak_ptr<int>              16 B

`std::unique_ptr<int>` (deleter mặc định `default_delete`, **rỗng**) chỉ **8 B** — libstdc++ nén
deleter rỗng đi hẳn. Trên MSVC cùng kiểu là **cùng 8 B** (bảng trên), nên `unique_ptr<T>` vẫn bitcast
được trên cả hai. Nhưng `unique_ptr<T, D>` khi `D` **có trạng thái** (ví dụ một functor mang `char tag`):
MSVC 16 B với deleter ở word 0; libstdc++ 16 B với **con trỏ ở offset 8**, tức con trỏ đứng
**sau** deleter ở cả hai — chỉ khác chỗ MSVC đặt deleter ở word 0 còn libstdc++ để nó ở
một offset phụ thuộc `D`. Nghĩa là **thứ tự** giống nhau, nhưng **offset không được suy ra từ
kích thước `D`** — đây là chi tiết hiện thực của `compressed_pair`.

Hệ quả cho S11: `unique_ptr<T>` (deleter rỗng) là **một bố cục cho mọi target**. `unique_ptr<T, D>` với `D`
có trạng thái **không** bitcast được xuyên ABI — phải qua thunk hoặc chỉ nhận con trỏ hàm
(`void(*)(T*)`, kích thước con trỏ, cùng offset trên cả hai). Cụ thể hoá: **`unique_ptr<T, D>` chỉ hứa
interop khi `D` là con trỏ hàm**; mọi `D` khác là "chỉ dùng trong Vyn".

### 2.2 Chuyển nhượng bằng bitcast — chạy thật

> **Lưu ý 0.7.0:** probe này truyền `struct Ptr1 { C* p; }` **bằng tham chiếu** rồi bitcast sang
> `std::unique_ptr<C>&` phía trong thân hàm C++ — nó **không** chứng minh `std::unique_ptr` truyền
> **by value** khớp Vyn. Đo asm `ref3.cpp` (2026-12-25): `take_up(std::unique_ptr<int>)` của C++
> nhận **con trỏ ẩn** `%rcx`/`%rdi`, `make_up` trả bằng `sret` `%rcx`/`%rdi`; Vyn `take_uptr`
> nhận raw ptr `%rcx`/`%rdi`, `make_uptr` trả `%rax`. Kết quả dưới đây vẫn đúng cho **tham
> chiếu** tới một khối 8 B.

Probe `adopt`: cấp `C* raw = new C{7}` phía C++, đóng gói vào `struct Ptr1 { C* p; }` (tên
probe, không phải tên kiểu Vyn), bitcast sang `std::unique_ptr<C>&`, rồi `reset()`:

    adopt_value        7      // đọc được giá trị qua bitcast
    adopt_dtor         1      // ~C() gọi đúng một lần
    adopt_null_after   1      // unique_ptr tự set con trỏ về null

Nghĩa là **recipe chuyển nhượng hoạt động**: C++ cấp → Vyn giữ 1 từ → Vyn trả lại → C++ huỷ.
Điều kiện là bộ nhớ phải do `operator new` cấp (O7) và CRT phải là một (O8).

### 2.3 `delete` qua base ảo, và `??_G`

    poly_dtor                      1     // ~B() gọi đúng một lần qua con trỏ base
    has_deleting_dtor              1     // ??_GS@@UEAAPEAXI@Z được phát
    vtable_slot0_is_deleting_dtor  1     // [ptr @"??_R4S@@6B@", ptr @"??_GS@@UEAAPEAXI@Z", ptr @"?f@S@@…"]

Dòng cuối xác nhận bố cục: **COL của RTTI nằm ngay trước bảng** (`vfptr[-1]`), `??_G` là slot 0,
hàm ảo đầu tiên là slot 1 — khớp `ABI-VTABLE.md` §1.2. Với Vyn, đây là ràng buộc cứng (O6): nếu
slot 0 là `~T()` một tham số (như hiện nay, `?1Shape…`), thì `delete p` phía C++ sẽ gọi hàm đó
với hai tham số và **không** giải phóng bộ nhớ.

### 2.4 `shared_ptr`: hình dạng không nói lên ngữ nghĩa

    sizeof_shared            16 B (x64) / 8 B (x86)
    shared_alloc_split       2      // shared_ptr<T>(new T)  -> object + control block
    shared_alloc_one         1      // make_shared<T>(...)   -> một khối

Hai object cùng 16 B, cùng "2 từ", nhưng một cái cấp 2 khối và một cái cấp 1. Không có cách nào
suy ra từ `sizeof` — nên O5: không bitcast. Muốn trao cho C++ một object có bộ đếm thì phải gọi
constructor của C++ (qua một hàm helper), không phải đóng gói lại bố cục của mình.

### 2.5 Cái bẫy cùng kích thước

    vec_int      24 B (x64) / 12 B (x86)
    vec_string   24 B (x64) / 12 B (x86)     <-- giống hệt
    vec_dtor_calls 1                          // nhưng huỷ phải gọi ~string() từng phần tử

`vector<string>` **trông** bitcast được vì cùng kích thước, nhưng khi huỷ, `std::vector` gọi
`~T()` từng phần tử. Đây là lý do S5 tồn tại, và là lý do trang này không được phép chỉ nhìn
`sizeof`.

### 2.6 Quá-aligned

    default_new_align    16
    aligned_new_used     0      // alignas(32) vẫn gọi ??2@YAPEAX_K@Z, KHÔNG gọi ??2@YAPEAX_KI@Z

Đo thêm ngoài script: 64/64 lần `new A` (với `alignas(32)`) trả về địa chỉ chia hết 32 — nhưng
đó là **may mắn của allocator**, không phải bảo đảm: compiler đã gọi `operator new` thường. Nên
O9: Vyn phải cấp bằng aligned new tường minh, không dựa vào `new`.

## 3. Thiết kế

### 3.1 Ba kiểu đã chốt, và kiểu nào ra biên

| Kiểu Vyn | Bố cục | Bit-tương thích với | Ghi chú |
|---|---|---|---|
| `unique_ptr<T>` | 1 từ: `ptr` (`raw_` @0, 8 B) | `std::unique_ptr<T>` — **chỉ layout** (đo 0.7.0, cả hai nền); **không** by-value (C++ con trỏ ẩn/`sret`, Vyn raw ptr/`%rax`) | sở hữu duy nhất; đường cấp/giải phóng (`operator new`/`delete` hay `Arena`) chưa đo trong đợt này |
| `unique_ptr<T, D>` | 2 từ: `{deleter, ptr}` | `std::unique_ptr<T, D>` khi `D` là con trỏ hàm | **chỉ ở biên**; deleter đứng trước (O2) |
| `rc_ptr<T>` | 2 từ: `{ptr, control}` | — không có kiểu STL tương ứng | đếm **không** nguyên tử; nội bộ, **không** ra biên thread |

`rc_ptr<T>` không bao giờ qua biên: không có kiểu C++ nào cùng ngữ nghĩa (C++ không có
`shared_ptr` không nguyên tử), nên trao nó đi chỉ có thể là lỗi.

Bản **nguyên tử** `arc_ptr<T>` **chưa chốt** — Vyn 0.7 chưa có thread, và lý do chưa chốt
không phải "thiếu thời gian": xem §3.4. Bố cục dự phóng của nó ở §3.2; nó **không** phải hợp
đồng cho đến khi A8 đóng.

`unique_ptr<T>` **không** mang deleter: nó cấp và giải phóng bằng đúng cặp
`operator new`/`operator delete` của target, nên dùng được **cả nội bộ lẫn ở biên**. Chỉ khi bộ
nhớ đến từ nơi khác (C++, allocator riêng, `_aligned_malloc`) mới dùng `unique_ptr<T, D>`.

### 3.2 Control block của `rc_ptr<T>` (và hình dạng **dự phóng** của `arc_ptr`)

    rc_ptr<T>:           [ strong: 4 | weak: 4 | T ]     (x64: pad lên 8 cho alignof(T))
                          ^ control          ^ ptr trỏ vào đây
    arc_ptr<T>:          [ strong: 8 | weak: 8 | T ]     <-- CHUA CHOT, xem §3.4

- Một khối: object nằm ngay sau control (như `make_shared`, đo được là 1 lần cấp phát — O4).
- `ptr` trỏ tới `T`, không trỏ tới control ⇒ `unique_ptr<T>`, `rc_ptr<T>`, `arc_ptr<T>` cùng một
  quy ước "con trỏ trỏ tới object".
- Thứ tự bộ nhớ: `rc_ptr` dùng đếm thường (`+`/`-`), **cấm** đi qua biên thread — nó là kiểu
  nội bộ. Bản nguyên tử (khi có) phải giảm `strong` bằng `release`, luồng đọc cuối cùng dùng
  `acquire`, và giảm `weak` về 0 mới giải phóng khối — nhưng đó là **dự phóng**, chưa có test.
- Số đếm khởi tạo bằng 1 (strong) và 1 (weak — weak ngầm cho chính chủ sở hữu, như `shared_ptr`).
- Khác Rust: `rc_ptr` **không** có `weak` tách riêng cho người dùng; `weak` chỉ để phá vòng
  tham chiếu nội bộ.

### 3.3 Vì sao `rc_ptr` không đi kèm deleter

Vì nó tự biết cách giải phóng: hàm `release` của Vyn đọc control block. Đây là điểm khác
`unique_ptr<T, D>`: `unique_ptr` không tự biết, nên phải mang theo; `rc_ptr` tự biết, nên vẫn
2 từ mà không cần tham số deleter — và vì thế nó **không** bit-tương thích `std::shared_ptr`
(control block khác bố cục — O5).

### 3.4 `arc_ptr<T>` **chưa chốt** — và vì sao hai kiểu buộc phải khác nhau

> **Đa luồng không thuộc Iris và chưa có thiết kế.** Nó đứng sau Olympia (O0–O5), tức sau khi
> cơ chế an toàn bộ nhớ chạy thật — xem [OLYMPIA_PLAN.md](https://github.com/vynlang/vyn/blob/main/OLYMPIA_PLAN.md)
> §6.4: *"chưa có thread, nên đây là may mắn tạm thời, không phải bằng chứng an toàn"*.
> `arc_ptr` chỉ là **hệ quả** của quyết định đó, không phải một bước riêng.
>
> Hình dạng API đã rõ vì nó **không phải quyết định mới**: cùng tên, cùng cách dùng C++
> (`thread`, `mutex`, `lock_guard`, `condition_variable`), thêm ràng buộc ở chỗ C++ để người
> viết tự chịu. Mã C++ đua nhau **không** paste nguyên được — nó vào `unverified` (bỏ kiểm
> borrow, **không** cấp quyền thô), và ở đó ngữ nghĩa là **của C++**: race vẫn là UB, không phải
> "an toàn". Mức tương thích đúng như C3 với C: quen, không drop-in, nhiều chỗ phải sửa. Điều
> này chỉ viết được khi O3 tách `unsafe` khỏi `unverified`.

Vyn 0.7 chưa có `thread`/`spawn`, nên chưa có `arc_ptr` trong hợp đồng. Đây là quyết định có
lý do, không phải bỏ quên.

**Vì sao `rc_ptr` và `arc_ptr` không thể là một kiểu.** Ba lý do, cứng dần:

1. **Bố cục khác nhau, và bố cục là hợp đồng compile-time.** `rc_ptr` đếm 4+4 byte, `arc_ptr` dự
   phóng 8+8 (§3.2). Không cờ runtime nào cứu được: control block đã được cấp theo một hình
   dạng, và mã đã sinh để đọc đúng hình dạng đó. Gộp làm một nghĩa là hoặc đệm thừa 8 byte cho
   **mọi** `rc_ptr`, hoặc thêm một tầng gián tiếp cho **mọi** lần đếm.
2. **Chi phí nguyên tử là chi phí *luôn trả*, không phải chi phí *điều kiện*.** Tăng/giảm nguyên
   tử trên x86-64 mang `lock` prefix: vài chục chu kỳ, và nó kéo cache line sang trạng thái
   Modified trên core đang chạy — hai lần ghi bộ nhớ cho một thao tác mà chương trình đơn luồng
   không cần. **Chưa đo trong kho này** (sẽ là một phần của A8); con số chỉ để định hướng, không
   phải khẳng định.
3. **Không nâng cấp tại chỗ được.** `rc_ptr` → `arc_ptr` không thể là bitcast (counter khác kích
   thước), cũng không thể là "bật cờ nguyên tử" trên control block cũ: luồng khác đã có thể
   đang đọc nó bằng đếm thường. Nên chuyển đổi chỉ có thể là cấp control block mới + copy `T` +
   giảm `rc_ptr` cũ — một lần cấp phát và một lần copy, **mất identity** của object. Đó chính là
   lý do §3.1 nói `rc_ptr` không bao giờ ra biên: đưa nó sang thread khác là bài toán thiết kế,
   không phải một phép cast.

**Vì sao chưa chốt `arc_ptr` thay vì viết trước cho đủ bộ.** Luật của kho: không có khẳng định
nào không kiểm được. Thứ tự bộ nhớ sai chỉ lộ dưới tranh chấp thật, mà hôm nay không có `spawn`
để tạo tranh chấp — nên viết `arc_ptr` bây giờ là viết một đặc tả **không thể phản chứng**: đúng
hay sai đều xanh. Đó đúng là loại tài liệu mà cả kho này đang chống lại.

**Điều kiện mở (A8):**

1. Vyn có `spawn`/`thread`, hoặc một API chia sẻ object giữa hai luồng thật.
2. Có test hai luồng cùng `clone`/`drop` một `arc_ptr` nhiều lần, chạy dưới TSan, **và** một
   biến thể cố ý sai (đếm thường thay vì `acq_rel`) phải bị TSan bắt. Nếu biến thể sai vẫn xanh
   thì test không đo được gì — cùng quy tắc "trường hợp âm" ở `VERIFY.md` §6.
3. Chốt bố cục 8+8 và thứ tự bộ nhớ thành bảng có số đo, thay dòng `CHUA CHOT` ở §3.2.

Cho đến lúc đó, mọi chỗ nói `arc_ptr` trong tài liệu này là **dự phóng có điều kiện**, không
phải hợp đồng.

## 4. Hợp đồng cấp phát và giải phóng

### 4.1 Ai cấp, người đó giải phóng

| Đường | Cấp bằng | Giải phóng bằng |
|---|---|---|
| Vyn → Vyn | `operator new` | `operator delete` |
| Vyn → C++ (trao `unique_ptr<T>`) | `operator new` | C++ `delete` (cùng CRT) |
| C++ → Vyn | C++ `new` | `unique_ptr<T, D>` mang deleter của C++, hoặc trả lại cho C++ |
| Bộ nhớ đặc biệt (`_aligned_malloc`, pool) | — | **bắt buộc** `unique_ptr<T, D>` |

Không có dòng nào ghi `malloc`/`free`: chúng chỉ tồn tại trong `unsafe` nội bộ Vyn, không qua
biên (O7). Lý do không phải giáo điều: `operator new`/`delete` và `malloc`/`free` là hai cặp
khác nhau, và với CRT debug thì chúng dùng sổ đăng ký khác nhau — trộn là hỏng, không phải lệch.

### 4.2 Mảng: `delete[]` khác `delete`

MSVC có **hai** destructor ảo hoá: `??_G` (scalar, `delete p`) và `??_E` (vector, `delete[] p`).
Object Vyn tra cho C++ phải nói rõ nó được cấp như scalar hay như mảng; nếu cấp bằng
`operator new[]` thì vftable phải có `??_E` ở slot 0, không phải `??_G`. Trong đợt này Vyn chỉ
trao **scalar**; mảng thuộc về `vector<T>` (đã có `{first,last,end}`), không trao `new[]`.

### 4.3 Quá-aligned (O9)

    alignof(T) <= 16 :  operator new / operator delete thường
    alignof(T) >  16 :  bắt buộc aligned new tường minh
                        (C++: operator new(size, align_val_t); C: _aligned_malloc)

Đo được: compiler hiện tại **không** tự chuyển sang aligned new cho `alignas(32)` (§2.6). Nếu Vyn
dựa vào `new` trần thì object 32-byte-aligned có thể sai địa chỉ, và lỗi chỉ xuất hiện khi
allocator đổi hành vi — loại lỗi tệ nhất để truy.

## 5. Đa hình + sở hữu (nối với `ABI-VTABLE.md`)

Quy tắc O6 nói gọn: **slot 0 của vftable là `??_G`**, và Vyn phải phát nó như hàm hai tham số
(`this`, `bool` — `bool` cho biết có gọi `operator delete` hay không). Ba hệ quả:

1. Class Vyn có huỷ tử ảo ⇒ phải có `??_G`, kể cả khi không ai `delete` nó trong code Vyn.
2. `delete p` phía C++ với `p` trỏ vào object Vyn ⇒ đi qua slot 0 ⇒ object phải do
   `operator new` của cùng CRT cấp (§4.1).
3. `unique_ptr<Base>` giữ object dẫn xuất: an toàn **chỉ khi** huỷ tử của `Base` là ảo; nếu không,
   `delete` gọi `~Base()` và bỏ qua `~Derived()` — cùng quy tắc như C++, nhưng phải ghi vì Vyn
   không có cơ chế kiểm tra.

## 6. Ba động từ ở biên (mở rộng §5 của `STRING-VEC-ABI.md`)

| Động từ | Kiểu ở biên | Ai giải phóng | Bitcast? |
|---|---|---|---|
| **borrow** | `T*`, `T&`, `&T` | bên sở hữu | có, 0 chi phí |
| **transfer** | `unique_ptr<T>` (1 từ) | bên nhận, bằng `operator delete` | có (recipe §2.2) |
| **adopt** | `unique_ptr<T, D>` (2 từ) | bên nhận, bằng `D` | có, deleter ở word 0 |
| **share** | `arc_ptr<T>` — **chưa chốt** (§3.4) | control block của Vyn | **không** (O5) — qua hàm helper |

## 7. Không tương thích — và thay bằng gì

Số đo từ `python theory/std_survey.py` (15 kiểu, x64/x86):

| Kiểu C++ | x64 | Trivial copy/dtor | Vì sao không bitcast | Ở biên dùng gì |
|---|---|---|---|---|
| `shared_ptr<T>` | 16 B | không/không | control block là của MSVC; 1 vs 2 khối (§2.4) | `unique_ptr<T>` + copy, hoặc hàm helper phía C++ — **chưa** có kiểu Vyn tương ứng (§3.4) |
| `function<Sig>` | **64 B** | không/không | SBO khác nhau theo target (x86: 40 B) | cặp `{fn, env}` 2 từ, hoặc con trỏ hàm C |
| `map<K,V>` | 16 B | không/không | node đỏ-đen, allocator node | `span<pair<K,V>>` hoặc copy |
| `unordered_map<K,V>` | 64 B | không/không | 64 B cấu trúc ẩn (bucket list) | như trên |
| `deque<T>` | 40 B | không/không | map-of-block + iterator 4 từ | `vector<T>` |
| `list<T>` | 16 B | không/không | node; huỷ từng node | `vector<T>` hoặc handle mờ |
| `variant<A,B>` | 16 B | **có/có** | bố cục index là của MSVC, không chuẩn hóa | `variant<A,B>` của Vyn; chuyển bằng hàm |
| `optional<T>` | 8 B | **có/có** | như trên (cách mã hoá "rỗng") | `optional<T>` của Vyn |

Nguyên tắc chung: **hình dạng đơn giản không phải giấy phép**. `map` 16 B trông dễ nhất trong
bảng, nhưng cái thiếu là ngữ nghĩa node/allocator, không phải kích thước.

## 8. Cái giá phải nói rõ

- `unique_ptr<T, D>` **gấp đôi** kích thước `unique_ptr<T>` (16 vs 8 B ở x64). Vì vậy nó chỉ ở biên, không
  lan vào kiểu nội bộ — nếu không, mọi container của Vyn sẽ to gấp đôi.
- `rc_ptr` một khối làm `ptr` không còn trỏ tới đầu khối cấp phát ⇒ không thể
  `realloc`/`free` trực tiếp; mọi đường giải phóng phải đi qua control block.
- Kiểu đếm tham chiếu của Vyn **không** bit-tương thích `std::shared_ptr` ⇒ mỗi lần trao object
  có bộ đếm cho C++ cần một hàm helper phía C++ (`std::shared_ptr<T>(raw, deleter)`). Đó là một
  lời gọi hàm, không phải một phép cast — chi phí này phải được tính vào số đo FFI ở
  `ABI-CALL-COST.md`, không được giấu.

## 9. Kế hoạch kiểm chứng

`python theory/ownership_parity.py` — 47 kiểm tra, chia ba nhóm:

| Nhóm | Kiểm tra | Chứng minh |
|---|---|---|
| kích thước | `sizeof`/`alignof`/offset của `std::unique_ptr`, `std::unique_ptr<T,D>`, `std::shared_ptr`, `Ptr1`, `unique_ptr<T,D>` của Vyn trên x64 **và** x86 | bố cục §2.1 đúng |
| hành vi | adopt bitcast (giá trị, huỷ 1 lần, null sau reset), deleter ở word 0, `delete` qua base ảo, move không cấp/huỷ, `shared_ptr` 1 vs 2 khối, `vector<string>` cùng cỡ | ngữ nghĩa §2.2–2.5 đúng |
| IR | `??_G` tồn tại; `vftable[0] = ??_G`, COL ở `-1`; `alignas(32)` **không** dùng aligned new | ràng buộc §2.3, §2.6 đúng |

Kết quả hôm nay:

    47/47 kiem tra dat

Điều script **không** chứng minh: rằng Vyn đã hiện thực đúng các quy tắc này. **Cập nhật
0.7.0:** Vyn đã có `unique_ptr<T>` (`raw_`, 8 B) — đo bằng `theory/std8_layout.py`; `rc_ptr`/
`unique_ptr<T,D>` chưa có trong `std/` 0.7.0; `arc_ptr` chưa nằm trong hợp đồng (§3.4). Phần lớn
trang này vẫn là **đặc tả đề xuất**, không phải báo cáo hiện trạng.

## 10. Tái lập

    python theory/ownership_parity.py     # 47 kiểm tra, x86 + x64, /MD
    python theory/std_survey.py           # bảng 15 kiểu còn lại (§7)

Cả hai tự dò `vcvars`; đặt `IRIS_VCVARS_X64`/`IRIS_VCVARS_X86` nếu máy có nhiều bản Visual
Studio. Khi Vyn hiện thực `unique_ptr<T>`, thêm fixture vào `theory/abi_fixtures.py` để cổng nghiệm thu
chạy cùng — hiện cổng đó đang đỏ 0/30 vì G1/G2/G4.
