# Bàn giao: copy semantics + drop glue (vòng đời giá trị)

> **Đọc trang này nếu** bạn sẽ sửa `hir_builder.vyn` hoặc `emitter.vyn`. Hai lỗi dưới đây không
> cần Iris, không cần ABI, không cần C++ — chúng là lỗi của chính Vyn và một trong hai **đang
> crash**.
>
> **Đo bằng:** `vyn-stage0.exe` (Vyn 0.6.0, `dec8e07`), `clang++ 21.1.6`
> (`-target x86_64-pc-windows-msvc -O0`), `cl.exe 19.51.36248`. Mọi con số ở đây chạy lại được
> bằng lệnh trong §3, §4.
>
> **Không sửa gì trong kho `ivyc` khi làm Iris** — mọi ghi chú này nằm ở `D:\project\vyn-iris`.

## 0. Điều kiện hoàn thành

Năm fixture, **cả `x64` và `x86`**, đều phải xanh:

| # | Fixture | Kỳ vọng | Hôm nay |
|---|---|---|---|
| 1 | copy ctor khai báo, `Buf b = a;` | `COPY` in **một** lần, exit **0** | 🔴 `0xC0000374` |
| 2 | copy ctor khai báo, đếm lời gọi | copy ctor gọi **đúng 1** lần | 🔴 **0** lần |
| 3 | `struct H { Logger l; ~H(){} }` | `~Logger` chạy **đúng 1** lần | 🔴 **0** lần |
| 4 | `struct H { Logger l; }` (không `~H`) | `~Logger` chạy **đúng 1** lần | 🔴 **0** lần |
| 5 | `struct H { Logger a[2]; }` | `~Logger` chạy **đúng 2** lần | 🔴 **0** lần |

Đoạn "hôm nay" là output thật, không phải suy đoán — xem §3, §4.

## 1. Hai lỗi, và thứ tự sửa là một phần của thiết kế

### D1 — copy constructor khai báo bị bỏ qua (S0, đang crash)

Vyn **parse** được `Buf(const Buf& o)` (`parser.vyn:4476` là nhánh dtor; ctor có `const C&` nhận
bình thường), nhưng `Buf b = a;` hạ thành **bit-copy** và copy ctor **không được gọi**. Với kiểu
sở hữu tài nguyên, hai object cùng chủ một khối ⇒ double free.

Đo (§3): cùng một nguồn, **C++ exit 0** (in `COPY`, deep copy, hai khối riêng), **Vyn
`0xC0000374`** (`STATUS_HEAP_CORRUPTION`).

### D2 — field không có drop glue (rò rỉ)

`record_dtor_var` chỉ đăng ký biến mà **bản thân kiểu** có dtor. Struct chứa field có dtor thì
field **không bao giờ** được huỷ. Đo (§4): `~H` chạy, `~Logger` không.

### Thứ tự: **D1 trước D2**

Đây là chỗ dễ làm sai nhất, và lý do không hiển nhiên:

- D2 làm **nhiều chỗ hơn** chạy dtor. Nếu bit-copy còn, mỗi chỗ thêm glue là **một chỗ mới có
  thể double free**.
- Sửa D2 trước "trông có tiến bộ": test rò rỉ chuyển xanh, nhưng bạn vừa mở rộng bề mặt của D1
  từ "struct bị copy trực tiếp" sang "mọi struct lồng nhau".
- D1 sửa xong thì D2 chỉ còn là *thêm lời gọi*, không còn là *thêm lời gọi sai chỗ*.

Ghi rõ để không ai đảo: **D2 xanh mà D1 đỏ là trạng thái tệ hơn hôm nay**, vì hôm nay D1 chỉ nổ
ở nơi lập trình viên tự copy, còn sau D2 nó nổ ở mọi nơi có struct lồng nhau.

## 2. Bản đồ định vị

| Việc | `file:dòng` | Ghi chú |
|---|---|---|
| Chặn field glue | `hir_builder.vyn:2762` (`record_dtor_var`) | `if (find_dtor(t.base) < 0) return;` — chỉ xét dtor **của chính kiểu**, không đệ quy field |
| Bỏ qua kiểu con trỏ | `:2759` | `t.ptr_depth > 0` → return. Đúng: con trỏ không sở hữu |
| Không đăng ký khi ngoài scope | `:2765` | `dsc_n_ <= 0` |
| Dựng một lời gọi dtor | `:2779` (`build_dtor_stmt`) | nhận **tên biến**, không nhận đường dẫn field — xem cạm bẫy §7.1 |
| Duyệt scope, thứ tự ngược | `:2815` (`emit_dtor_calls`) | trong → ngoài; trong mỗi scope, ngược thứ tự khai báo |
| Bẫy NRVO | `:2839` | `is_returned_local(nm) == 0` mới huỷ — xem §7.2 |
| `break`/`continue`/`nextcase` | `:3036` (`wrap_scope_dtors`) | dùng chung danh sách; danh sách đúng thì đường nhảy đúng |
| Chỗ gọi `record_dtor_var` | `:5269`, `:5282` | `rec_dtor` flag: aggregate init bypass ctor thì **không** đăng ký (H26) |
| Máy móc gọi ctor | `:2898` (`build_ctor_call`), dùng ở `:5252` | **đã có sẵn** — D1 là chuyện định tuyến, không phải chuyện thiếu máy |
| **D1: bit-copy** | `emitter.vyn:4841-4854` (chú thích H6.2e) + `:4869-4878` | chú thích tự nói: "A struct initialized from another value goes through the generic store below (a whole-struct load/store)" |

## 3. Tái lập D1 — có đối chứng âm

Nguồn (6 dòng có ý nghĩa):

```vyn
#pragma vyn cnumber
extern "C" {
    int printf(const char* fmt, ...);
    void* __vyn_alloc(unsigned long long n);
    void __vyn_free(void* p);
}
struct Buf {
    int32* p;
    Buf(int32 v) { unsafe { this.p = (int32*)__vyn_alloc(4); *this.p = v; } }
    Buf(const Buf& o) { unsafe { this.p = (int32*)__vyn_alloc(4); *this.p = *o.p; printf("COPY\n"); } }
    ~Buf() { unsafe { printf("free %d\n", *this.p); __vyn_free(this.p); } }
};
int32 main() { Buf a(42); Buf b = a; return 0; }
```

Chạy:

    vyn-stage0 cc.vyn -o cc.ll
    clang++ -target x86_64-pc-windows-msvc -O0 cc.ll rt.obj -o cc.exe
    cc.exe                                  # exit = -1073740940

`-1073740940` = `0xC0000374` = `STATUS_HEAP_CORRUPTION`.

**Đối chứng âm (bắt buộc):** bỏ đúng dòng `Buf b = a;` → `free 42`, **exit 0**. Nên crash là do
copy, không phải do `__vyn_alloc`/`__vyn_free` hay do link.

**Đối chứng dương phía C++:** cùng cấu trúc nguồn, `clang++` cho `COPY` / `free 42` / `free 42` /
**exit 0**. Tức **C++ đúng, Vyn sai** ở cùng một input — đây là định nghĩa của một lỗi, không phải
một lựa chọn thiết kế.

IR của `vyn_main` (nguyên văn, rút gọn) — chú ý **không** có `?0Buf@@` ở call site:

    %tmp.0 = load %struct.Buf, ptr %a.0
    store %struct.Buf %tmp.0, ptr %b.1     ; bit-copy, copy ctor bi bo qua
    call void @"?1Buf@@AEXAAV@Z"(ptr %b.1)
    call void @"?1Buf@@AEXAAV@Z"(ptr %a.0)  ; hai dtor tren cung mot khoi

## 4. Tái lập D2 — field glue

```vyn
struct Logger { int32 id; ~Logger() { printf("dtor Logger\n"); } };
struct H { Logger l; ~H() { printf("dtor H\n"); } };
int32 main() { H h; return 0; }
```

`vyn_main` chỉ có `call void @"?1H@@AEXAAV@Z"(ptr %h.0)`. Không có lời gọi `?1Logger@@` nào.
Bỏ `~H` khỏi `H` thì cũng **không** có gì chạy — biến thể tệ hơn, vì không còn dấu vết nào.

## 5. Sửa D1

### 5.1. Nguyên tắc

Spec đã chốt ngữ nghĩa: `spec/ownership.md` §1 — "Vyn **không thay đổi** ngữ nghĩa C++;
`T x = y;` vẫn là **copy** (ngữ nghĩa C++ gốc)". Nên hướng sửa là **theo C++**, không phải phát
minh cơ chế mới:

| Kiểu `T` có | `T x = y` phải làm gì |
|---|---|
| copy ctor do người dùng | **gọi copy ctor** |
| không copy ctor, không dtor | bit-copy (như hôm nay — đúng) |
| không copy ctor, **có** dtor | bit-copy — **vẫn đúng theo C++** (implicit copy ctor cũng bit-copy) |
| move ctor (khi Vyn có cú pháp) | gọi move ctor cho rvalue |

Dòng thứ ba quan trọng: **không** được "sửa" nó bằng cách cấm — C++ cũng double-free ở đó, và
Vyn tuyên bố giữ ngữ nghĩa C++. Cái sai là dòng thứ nhất.

### 5.2. Đường sửa

Máy móc đã có: `build_ctor_call` (`:2898`) dựng `Ctor(&dest, args...)` từ **chỉ số hàm** ctor.
Cần:

1. Một `find_copy_ctor(sname)` cạnh `find_ctor` (`:2610`) — nhận diện `S::S` có đúng một tham
   số `const S&` (hoặc `S&`). Hình dạng tên đã dùng được: `name_is_struct_ctor` (`:2542`).
2. Ở `build_decl` (`hir_builder.vyn:5219-5282`), khi `inst` có initializer là một **giá trị cùng
   kiểu** và kiểu đó có copy ctor: dựng
   `build_ctor_call(copy_ctor_idx, dest, vt, /*args=*/{src}, 1, …)` thay vì để emitter
   bit-copy.
3. Ở `emitter.vyn:4869`, nhánh whole-struct `store` giữ nguyên cho các trường hợp còn lại.

### 5.3. Bẫy riêng của D1

- **Đừng chỉ sửa khởi tạo.** `b = a;` (gán, không khai báo) là đường **khác**; nếu bỏ sót thì
  fixture 1 xanh mà chương trình thật vẫn nổ. Tôi **chưa** định vị được dòng hạ của phép gán —
  cần người trong đội xác nhận, đừng giả định nó dùng chung đường với `build_decl`.
- **Tham số truyền theo giá trị** cũng là copy: `void f(Buf b)` phải gọi copy ctor.
- **Trả về theo giá trị** đi qua `__ret` (NRVO) — xem §7.2, cùng một cạm bẫy.
- **`this` là con trỏ**, nên `build_ctor_call` đẩy `self` với `is_ref = 1`; giữ nguyên quy ước đó.

## 6. Sửa D2

### 6.1. Nguyên tắc

Cần một khái niệm **"kiểu này có cần huỷ không"** (drop-needed), đệ quy:

    needs_drop(T)  = có ~T() do người dùng
                  || (T là struct  && ∃ field f: needs_drop(f.type))
                  || (T là mảng[N]E && needs_drop(E))

`record_dtor_var` phải dùng `needs_drop(t)` thay cho `find_dtor(t.base) >= 0` (`:2762`).
Nhưng chỉ đổi điều kiện là **chưa đủ**: `build_dtor_stmt` sẽ không tìm được dtor nào để gọi cho
struct chỉ-có-field-cần-huỷ (`find_dtor` trả `-1` ở `:2785`), và lời gọi sẽ bị bỏ im lặng
(`if (st >= 0)` ở `:2841`). Nên phải sửa **cả hai đầu**.

### 6.2. Hai lựa chọn, chọn theo thứ tự này

**Cách A — mở rộng tại chỗ (khuyến nghị làm trước).** Thay `build_dtor_stmt` bằng
`build_drop_stmts(path, type, line, col)` trả về **chuỗi** stmt:

    build_drop_stmts(x, S):
        nếu S có ~S()            -> một stmt: S::~S(&x)
        nếu không, với từng field f (ngược thứ tự khai báo):
                                 -> build_drop_stmts(x.f, f.type)
        nếu S là mảng[N]E        -> N lần, chỉ số hằng: build_drop_stmts(x[i], E)

Ưu: không cần cú pháp mới, không cần hàm tổng hợp, sửa được **hôm nay**.
Nhược: code phình theo độ sâu lồng; mảng động (`T*` + `len`) **không** xử lý được — đó là việc
của `vector<T>` (xem `stdlib/NONTRIVIAL-ELEM-ABI.md`).

**Cách B — hàm tổng hợp `drop_in_place(S*)`.** Sinh một hàm ẩn cho mỗi kiểu cần, thân là chính
đệ quy trên, nhận `S*`. Cần cho mảng động và cho phần tử đa hình. Làm sau, khi `vector<T>` cần.

### 6.3. `build_dtor_stmt` nhận **tên**, không nhận đường dẫn — đây là cạm bẫy lớn nhất

`build_dtor_stmt` (`:2779`) và `build_ctor_call` (`:2898`) đều dựng `self.sval = <tên biến>` và
`self.type.is_ref = 1`. Emitter hạ IdentRef-có-ref thành **địa chỉ của biến**. Với field, bạn cần
địa chỉ của `x.f`, không phải của `x`.

Ba cách, chọn một và ghi lý do vào commit:

1. Dựng HExpr member-access (`.` lvalue) rồi đánh dấu `is_ref = 1` — sạch nhất nếu emitter đã hạ
   member access thành GEP (nó có: `getelementptr %struct.S, ptr %tmp.0, i32 0, i32 i`).
2. Tạo alloca tạm + `store ptr` địa chỉ field rồi truyền tên tạm — rẻ nhưng sinh thêm lệnh.
3. Sinh hàm `drop_in_place` (cách B) — tránh hoàn toàn vấn đề, vì bên trong hàm con trỏ đã là
   tham số.

Đừng chọn cách "truyền tên `x` và trông chờ emitter tự tìm field" — nó sẽ huỷ **cả object** thay
vì một field, và nếu `S` có `~S()` thì bạn gọi nó hai lần.

## 7. Bảy cạm bẫy

### 7.1. Thứ tự huỷ
Trong một scope: **ngược thứ tự khai báo**. Trong một struct: **ngược thứ tự field** (C++ huỷ field
từ cuối lên đầu). `emit_dtor_calls` đã làm đúng cho scope (`:2831` duyệt `k = hi-1` xuống `lo`);
đừng phá nó khi thêm glue.

### 7.2. NRVO — `is_returned_local`
`:2839` bỏ qua biến đang được trả về. Khi thêm glue, điều kiện này phải **phủ cả field**: nếu
`return h;` (NRVO) mà glue vẫn huỷ `h.l` thì giá trị trả về bị huỷ trước khi người gọi dùng.
Đây là lỗi sẽ không lộ ra ở fixture nhỏ — nó lộ ở `return` của struct lồng.

### 7.3. Đa hình — gọi qua vtable, không gọi trực tiếp
Nếu field/kiểu có dtor **ảo**, `find_dtor` vẫn tìm ra hàm cụ thể và gọi trực tiếp ⇒ sai khi object
thực là lớp dẫn xuất. Ở ABI MSVC, `delete p` đi vào **slot 0 của vftable**, và slot đó là **scalar
deleting destructor `??_G`**, nhận `(this, bool)` — không phải `~T()` một tham số. Xem
`D:\project\vyn-iris\docs\ABI-VTABLE.md` §1.2 và `OWNERSHIP-ABI.md` O6.

### 7.4. Mảng
`struct H { Logger a[2]; }` cần **2** lần gọi, và chỉ số phải là **hằng** để GEP không phụ thuộc
biến vòng lặp. Nếu sinh vòng lặp, phải chắc nó không bị tối ưu vào đường `ret`.

### 7.5. Đường nhảy
`break`/`continue`/`nextcase` dùng `wrap_scope_dtors` (`:3036`). Nó lấy danh sách từ `dsnm_`, nên
**nếu `record_dtor_var` đúng thì đường nhảy đúng miễn phí**. Nếu bạn sửa `emit_dtor_calls` mà
không sửa `record_dtor_var`, đường nhảy sẽ **không** có glue — và ngược lại.

### 7.6. `rec_dtor` của aggregate init
`:5219-5282`: `T x = {…}` bypass ctor nên **không** đăng ký dtor (H26, `ORACLE_BUGS.md`). Khi
thêm glue, quyết định này phải xét lại: `T x = {…}` với field có dtor **vẫn cần** huỷ field, dù
ctor bị bypass. Đây là chỗ dễ tạo rò rỉ mới trong khi đang sửa rò rỉ cũ.

### 7.7. `ptr_depth`
`:2759` bỏ qua con trỏ. Đúng cho `T*` không sở hữu; **sai** nếu Vyn có kiểu sở hữu dạng con trỏ
(`unique_ptr<T>`). Khi `unique_ptr<T>` xuất hiện, đây là chỗ phải mở — và mở đúng cách là **kiểu**, không phải
`ptr_depth`.

## 8. Fixture bàn giao

Đặt ở `selfhost/corpus/codegen/`, tên theo lệ đồ án hiện có. Mỗi fixture kèm IR kỳ vọng (so
`--llvm`) **và** exit code khi chạy thật:

| Tên đề nghị | Nội dung | Kiểm gì |
|---|---|---|
| `h1x_copy_ctor_deep.vyn` | §3 | exit 0, `COPY` một lần, hai `free` khác địa chỉ |
| `h1x_copy_ctor_count.vyn` | copy ctor tăng biến đếm toàn cục | đếm = 1 |
| `h1x_field_dtor.vyn` | §4 | `~Logger` một lần |
| `h1x_field_dtor_nested.vyn` | `struct A{B b;} struct B{C c;}` | `~C` một lần, thứ tự ngược |
| `h1x_field_dtor_array.vyn` | `Logger a[2]` | hai lần |
| `h1x_field_dtor_nrvo.vyn` | `return h;` với `h` có field cần huỷ | field **không** bị huỷ trước khi trả |
| `h1x_field_dtor_break.vyn` | `break` ra khỏi scope có glue | glue chạy đúng một lần |

Đủ bảy fixture này thì D1/D2 coi như đóng — và mỗi cái là một cái bẫy trong §7, nên chúng không
phải test hình thức.

## 9. Không thuộc phạm vi

- **`vector<T>` với `T` không trivial** — cần thêm cú pháp gọi dtor và move ctor; xem
  `D:\project\vyn-iris\docs\stdlib\NONTRIVIAL-ELEM-ABI.md` §2.2, §9.
- **ABI / mangling / `sret`** — G1/G2/G4, xem `HANDOFF-G2-G4.md`. Trang này **không** đụng tới.
- **RTTI / `dynamic_cast`** — `spec/deferred.md` §2.3, đóng khung cho 7.x.
- **Kiểm tra borrow/move của Vyn** — hôm nay `Buf b = a;` không bị ownership checker chặn. Đó là
  một câu hỏi riêng (và đúng ra **nên** chặn khi không có copy ctor). Không sửa ở đây.

## 10. Ghi chú về tài liệu trong kho

`selfhost/mir/MIR_NOTES.md:1092` (mục **G4**) viết: *"the port's HIR builder does **not** inject
the destructor calls"*. **Câu đó đã lạc hậu** — hôm nay nó **có** inject, cho kiểu tự khai báo dtor
(`record_dtor_var`/`emit_dtor_calls` tồn tại và chạy; đo ở §4). Cái còn thiếu là **đệ quy vào
field**, không phải "không inject". Ai đọc G4 để lên kế hoạch sẽ ước lượng sai khối lượng — nên
sửa lại dòng đó khi commit D2.

## 11. Tái lập một lệnh

    cd D:\project\vyn-iris
    python theory/vyn_lifetime_probe.py     # 5 dong trang thai, chay vyn-stage0
    python theory/vector_nontrivial.py      # phia C++: 50 kiem tra, x86 + x64
    python verify.py                        # toan bo cong

`vyn_lifetime_probe.py` in `GAP`/`OK`/`CHG` cho từng lỗ hổng (5 dòng: lỗ hổng field glue có **hai** fixture — có `~H` và không có `~H` — vì một bản vá chỉ xử lý trường hợp có `~H` sẽ để dòng kia đỏ). Khi D1 hoặc D2 được vá, dòng tương
ứng đổi sang `CHG` và script in `CAN SUA TAI LIEU` — đó là lúc cập nhật
`docs/stdlib/NONTRIVIAL-ELEM-ABI.md` §0/§8 và bảng §0 của trang này.

Đặt `IRIS_VYN=<đường dẫn vyn-stage0.exe>` nếu binary ở chỗ khác.

## 12. Tóm tắt cho người chỉ huy

1. **D1 trước D2.** Đảo thứ tự làm trạng thái tệ hơn hôm nay.
2. **D1 là chuyện định tuyến**, không phải thiếu máy: `build_ctor_call` đã có.
3. **D2 phải sửa cả hai đầu** (`record_dtor_var` **và** `build_dtor_stmt`), nếu không lời gọi bị
   bỏ im lặng ở `:2841`.
4. **`build_dtor_stmt`/`build_ctor_call` nhận tên, không nhận đường dẫn** — chọn cách 1/2/3 ở
   §6.3 và ghi lý do vào commit.
5. **NRVO và phương thức ảo là hai chỗ sẽ nổ muộn** — có fixture riêng ở §8.
