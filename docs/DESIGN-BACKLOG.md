# Còn phải thiết kế những gì — bảng tồn đọng quyết định

> Đây là danh sách **quyết định**, không phải danh sách việc code. Mỗi dòng phải trả lời được ba
> câu: (a) nó là quyết định **bit** (bố cục/mangling/phân loại) hay **ngữ nghĩa** (drop glue,
> move, sở hữu) hay **chính sách ở biên** (exception, RTTI, thread); (b) **đo được ngay** hay
> phải chờ một cái khác; (c) nếu chọn sai thì **phá cái gì**. Nguyên tắc của Iris: không viết
> hợp đồng khi chưa có số đo, và không hứa "tương thích" ở tầng nào chưa đo tầng đó.

## 0. Ba tầng, và thứ tự của chúng

| Tầng | Là gì | Ví dụ đã chốt | Ví dụ còn mở |
|---|---|---|---|
| **Bit** | bố cục, phân loại tham số, mangling, vtable | **Vyn 0.7.0 đo xong 8 kiểu `std/` + `rt.__vyn_file`** ([stdlib/STD8-ABI.md](stdlib/STD8-ABI.md)): layout Win64 = Linux; `slice<T>` ↔ `std::span<T>` khớp layout (by-value chỉ Linux); `unique_ptr<T>` khớp layout 8 B nhưng không by-value; `string`/`vector<T>` 32 B 4 trường **không** bitcast; bảng Itanium §2.5 | by-value aggregate ngoài `slice` (G4/A6); `optional`/`expected` thunk; `variant` ở biên; `function`; mangling template (G9); `#pragma pack` (G10) |
| **Ngữ nghĩa** | ai giải phóng, khi nào, bằng hook nào | `unique_ptr<T>` = `operator delete`; `rc_ptr` một khối | drop glue `vector<T>` không trivial (V2); move ctor; `weak` |
| **Chính sách biên** | thứ không nằm trong kiểu nhưng quyết định kiểu có dùng được không | `extern "C"` = C ABI (D4); `unverified` ≠ `unsafe` | exception qua biên; RTTI (D3); thread/TLS |

Thứ tự **không** đi từ trên xuống: một quyết định chính sách có thể **vô hiệu hoá** cả tầng bit.
Ví dụ: nếu chọn "C++ không được ném xuyên khung Vyn" thì mọi hàm ở biên phải `nounwind` — và
điều đó đổi **hợp đồng** của mọi con trỏ hàm, không chỉ của một kiểu. Vì vậy mục §2 phải chốt
**trước** khi viết thêm kiểu mới.

## 1. Kiểu ở biên — còn thiếu đặc tả

| Kiểu | Câu hỏi phải trả lời | Trạng thái | Đo được ngay? | Chặn bởi |
|---|---|---|---|---|
| `optional<T>` / `expected<T,E>` ở biên | Có bitcast sang `std::optional`/`std::expected` không, hay chỉ chuyển bằng hàm? Cách mã hoá "rỗng" là của ai? | 🟢 **đo xong Vyn 0.7.0** ([STD8-ABI.md](stdlib/STD8-ABI.md) §2/§4): Vyn `{bool@0, T, …}` — `optional<int>` 8/4, `optional<i64>` 16/8, `expected<int,int>` **12/4**, `expected<i64,int>` 24/8; C++ `{payload@0, tag@4/8}` — 8/4 và 16/8. **Không bitcast** (tag ngược chỗ, expected không union, calling convention lệch); thunk nếu buộc qua biên. Hai STL C++ vẫn khớp nhau từng byte ([EXPECTED-ABI.md](EXPECTED-ABI.md)) | **có** — `sizeof`/offset/tag của cả hai nền | chờ G4 cho thunk |
| `unique_ptr<T[]>` | Cùng 1 từ nhưng deleter là `delete[]`; có dùng chung bố cục `unique_ptr<T>` không? | ✅ **đo xong** ([WIDE-TYPES.md](WIDE-TYPES.md), `wide_types` 10/10): `unique_ptr<S>` = `unique_ptr<S[]>` ở **4/4** môi trường (8 B x64 / 4 B x86); deleter **rỗng** tốn **0 B**, deleter **có trạng thái** (`void(*)(void*)`) tốn **1 từ** ⇒ `delete` vs `delete[]` là **tham số kiểu** | **có** | — |
| `weak` của `rc_ptr` | Counter thứ hai nằm đâu, dùng chung khối hay khối riêng? | ❌ chưa có đặc tả | **có** (bố cục), **không** (đua thật — chưa có thread) | A8 cùng lý do |
| `function<Sig>` / callback | Cặp `{fn, env}` 2 từ có đủ cho C++ gọi không? ~~SBO 64 B (x64) / 40 B (x86) là của MSVC, không chuẩn hoá~~ (giả thiết ban đầu — **sai**, xem cột kết quả) | 🟢 **đo xong phần bit + chi phí** — class/PMF ở [windows/CLASS-LAYOUT.md](windows/CLASS-LAYOUT.md) + [linux/CLASS-LAYOUT.md](linux/CLASS-LAYOUT.md), `std::function` ở [FUNCTION-ABI.md](stdlib/FUNCTION-ABI.md): con trỏ hàm = 1 từ (đủ); **PMF không phải 1 con trỏ**, tối đa **3 từ** (MSVC x86 + kế thừa ảo = 12 B) ⇒ 2 từ **không đủ** ở mọi nền; SBO thật **48/32/16 B**; `std::function` 64/40/32 B ⇒ **không bitcast được**. **Đã quyết: PMF đi vào hợp đồng 7.x** (§0A). **Đã đo độ phổ biến thật** trên mã nguồn 15 dự án C++ lớn ([stdlib/STD-FUNCTION-USAGE.md](stdlib/STD-FUNCTION-USAGE.md)): `std::function` ở chữ ký **API công khai 9/15 dự án** (328 lần) nhưng chỉ **2.1%** (23/1080) nằm trên **ranh giới DLL/plugin/shared library**, ở **3/15** dự án ⇒ **quyết định: giữ tên `func<>`**, `std::function` là kiểu **ngoại lai** tên riêng dùng qua `import cpp <functional>`; kiểu `func<>` của Vyn **TẠM HOÃN** (không triển khai) — xem [FUNCTION-ABI.md](stdlib/FUNCTION-ABI.md) §4A | **có** (`theory/callable_layout.py` + `theory/pmf_cost.py` + `theory/std_function_*.py`) | còn chốt **bố cục** `fn` (2 hay 3 từ, xem `CLASS-LAYOUT.md` §5) và env |
| `variant<A,B>` | Index do ai mã hoá; `visit` qua biên thế nào | 🟡 **đo xong bố cục**: `payload` @0, index **1 byte ngay sau payload** (không căn chỉnh), `0xff` = valueless; MSVC và libstdc++ giống nhau. `visit` chưa đặc tả | **có** — `sizeof`/offset/index của cả hai nền (`theory/variant_layout.py`) | — |
| `pair`/`tuple` | `pair` trivial đã chốt; `tuple` chưa | 🟢 **`tuple` đo xong** ([TUPLE-LAYOUT.md](TUPLE-LAYOUT.md)): **đảo ngược** thứ tự khai báo (`<char,double>` → `T0@8 T1@0`), **không** tối ưu (`<char,double,char>` = 24 B); MSVC x64/x86 = Itanium x64/x86 **8/8 từng byte** | **có** — `theory/h7_tuple_layout.py` | — |
| `rt.__vyn_file` | 7 kiểu chạm ABI của Olympia (§2.3) | 🟡 **đo xong layout 0.7.0** ([STD8-ABI.md](stdlib/STD8-ABI.md) §2): `std/rt.vyn:503` `{i64@0 handle}` = `FILE*`, **8/8** cả 2 nền; `__vyn_file_open_read/close/read` nhận `i64`; **không export**; `lib/vynrt.c:194` `{void* handle}`; giữ nguyên, không bitcast/thunk | **có** (layout) — còn xuất/nhập kiểu ở biên | **Olympia** mở ABI export |
| `hash_map` / `hash_set` | S2 chốt "thuần Vyn, **không** interop"; Olympia lại xếp vào 7 kiểu chạm ABI | 🟡 **đo xong layout 0.7.0** ([STD8-ABI.md](stdlib/STD8-ABI.md) §2): `hash_map<K,V>` **48/8** `{keys,vals,states,cap,count,Arena}`, `hash_set<T>` **40/8** `{keys,states,cap,count,Arena}`; **vẫn không hứa interop** với `unordered_map`/`unordered_set` (khác hẳn khối 64 B); giữ tên riêng | **có** (layout) | Olympia (chính sách) |
| `Map`/`Deque` thuần Vyn | Đã chốt **không** hứa interop (S2) | ✅ | — | — |
| `arc_ptr<T>` | 8+8, `acq_rel` | ⚪ A8, ba điều kiện | chỉ bố cục | thread + TSan |
| thunk `string` cho libstdc++/libc++ | Hình dạng thunk: đổi `cap` ở đâu, ai gọi | ⚪ **0.7.0 không còn áp**: `string` Vyn là 32 B `{ptr,len,cap,Arena}` (không SSO) ≠ `std::string` MSVC/libstdc++ (32, SSO) lẫn libc++ (24) ⇒ **không bitcast**, nên không có "thunk `cap`". S11 (một đặc tả + thunk) **mâu thuẫn** với thực tế 0.7.0 — **quyết định mở của dự án/Olympia** ([STD8-ABI.md](stdlib/STD8-ABI.md) §0) | chưa cần | chờ quyết định S11 |

## 2. Cơ chế ở biên — chưa có đặc tả, và đắt nếu sai

Đây là nhóm **không phải kiểu** nhưng quyết định kiểu nào sống được. Xếp theo mức phá hoại nếu
chọn sai muộn.

| Chủ đề | Quyết định phải ra | Vì sao chặn | Đo được ngay? |
|---|---|---|---|
| **Mô hình lỗi (cú pháp)** | `try` lan truyền + `switch`/`match` trên `expected` — rẻ, không đụng ABI; xem [ERROR-MODEL.md](ERROR-MODEL.md) §6 | — | không cần đo |
| **Exception / unwind** | ~~chưa chốt~~ → **tạm chốt trong [EXCEPTION-POLICY.md](EXCEPTION-POLICY.md)**: shim `catch(...)` ở biên + CFI luôn phát; `nounwind` **không** phải hàng rào. Đo: không CFI ⇒ `terminate`; có CFI mà thiếu landing pad ⇒ C++ đi xuyên và **drop glue bị bỏ qua**; Win64 không tắt được `.pdata`. **Độ ổn định thấp** — sẽ làm lại khi có runtime/borrow check/đo workload thật ([ERROR-MODEL.md](ERROR-MODEL.md) §9) | — | đã đo (6 kiểm tra, claim `exception`) |
| **RTTI / `typeid` / `dynamic_cast`** | D3 của dự án chính: typeinfo tối thiểu (chỉ đủ slot `_ZTI`) hay đủ để `dynamic_cast`; MSVC `-fno-rtti` có tương đương không | Linux: `_ZTI` là slot 1 của `_ZTV`, **bắt buộc** kể cả khi không ai gọi `typeid` (A7) | có — đã đo §4 `ABI-VTABLE.md`; hình dạng `__si_class_type_info` cho **cây sâu** ✅ **đo xong** ([RTTI-DEEP.md](RTTI-DEEP.md)): `__si` giữ **24 B** ở 1/3/5 tầng; **đa kế thừa 56 B**, **base ảo 40 B** ⇒ `__vmi` |
| **Con trỏ hàm & con trỏ thành viên** | Mã hoá kiểu hàm trong mangling; `__cdecl`/`__stdcall`; con trỏ thành viên (MSVC 4/8/12/16 B theo *lớp*, Itanium 8/16 B theo target, có thunk `this`-adjust) | ~~G3 mới phủ `T*`/`T&`; kiểu hàm chưa có mã~~ → ✅ **`fn_type_codes` 13/13**: `T*`/`T&` **và** **kiểu hàm** + **mã PMF** ([FN-TYPE-MANGLING.md](FN-TYPE-MANGLING.md), [PMF-CODE.md](PMF-CODE.md)) | 🟢 **đo xong** ([FUNCTION-ABI.md](stdlib/FUNCTION-ABI.md)): **5 hình dạng** PMF (thường / `virtual` / đa kế thừa / đa kế thừa + `virtual` / kế thừa ảo) ở **4 nền**; mangling + quy ước truyền cross-link **hai chiều**; chi phí gọi qua biên đo được (§5A). ✅ **đo thêm** `__stdcall`/`__fastcall` x86 ([STDCALL-X86.md](STDCALL-X86.md)): `A`/`G`/`I` sau `Y`, callee-pop `ret N`, `__fastcall` dùng `ecx`/`edx`; **Itanium không có callconv**. ✅ **đo thêm** quy ước truyền PMF **Itanium** ([PMF-PASSING.md](PMF-PASSING.md)): x86 `byval`+`sret`, x64 2×`i64`+`{i64,i64}` — **quy ước phụ thuộc kiểu, không `sizeof`**. ✅ **đo nốt** phía **MSVC** ([PMF-MSC.md](PMF-MSC.md), `pmf_msvc` 7/7): x86 có **ba** kích thước (4/8/**12 B**) và **ba** quy ước — vào `byval` cả ba, ra `i32`/`i64`/**`sret`**; x64 vào `ptr`, ra `ptr` nếu 8 B và **`sret`** nếu 16 B. Đối chứng: con trỏ hàm 4 B đi `ptr`, **không** `byval` |
| **Template: mangling + COMDAT/ODR** | G9: hiện chèn **chữ** vào symbol. Cần `I..E` (Itanium) / `??$…@` (MSVC); ai được sinh bản sao, weak/COMDAT, ai định nghĩa `inline` | Symbol sai thì link sai **im lặng** — không có lỗi biên dịch | 🟢 **đã đo bảng vàng** ([TEMPLATE-MANGLING.md](TEMPLATE-MANGLING.md), 4/4): `I`/`E` bọc kiểu, `S0_`/`T0_` quy chiếu ngược, `Li3E` cho non-type; MSVC `??$…@` và **nhân `@` theo độ sâu**. Còn **chưa** sửa `mangle_args` (cần mô hình mangle, cùng G1/G2); bước rẻ nhất = **từ chối rõ** |
| **`#pragma pack`, bitfield, `alignas`** | G10: bố cục chỉ có **một** biến thể. Phải từ chối rõ khi C++ pack khác, thay vì đoán | Sai một bit là đọc rác; không có triệu chứng sớm | 🧊 **ĐÓNG BĂNG — trạng thái bất định** ([PACK-BITFIELD.md](PACK-BITFIELD.md)): có thể triển khai hoặc không. Chưa có quyết định, và không được phép trở thành hợp đồng ABI. Cái phải làm ngay dù đóng băng: **từ chối rõ** thay vì im lặng |
| **Kế thừa ảo** | G6 mới là đa kế thừa **thường**; base ảo cần `vbase_offset` + thunk khác | Đụng `dynamic_cast` và `this`-adjust | 🟢 **đo xong** ([VBASE-STRUCT.md](VBASE-STRUCT.md), `vbase_struct` 6/6): **PMF** của lớp kế thừa ảo 16 B x64 / **12 B** x86; **struct by-value** của lớp đó **luôn** ở bộ nhớ — `sret`, riêng MSVC x86 dùng **`inalloca`**; `sizeof` = **32 B** (x64) / **16 B** (x86) cho `{int}` + 1 base ảo (×8 so với struct thường) |
| **`new`/`delete`** | Sized delete, aligned new (`align_val_t`), nothrow; `operator new` bị thay thế toàn cục | S6a/S6c đã cấm một phần; aligned new quyết định `vector<alignas(32)>` có dùng được không | có — đo IR (đã có probe `alignas(32)`) |
| **Thread / TLS / atomic / mutex** | Bố cục `mutex` (MSVC 80 B SRW lock vs libstdc++ 40 B pthread), TLS model, `atomic<T>` | **Đứng sau Olympia §6.4**, chưa có `spawn` | bố cục: có; ngữ nghĩa: không |
| **Phân loại kiểu còn thiếu** | `long double` (MSVC 8 B vs Itanium 16 B, x87 `F80`), `__int128` (lỗi trên i686), `_BitInt`, `char8_t`, `_Float16` | 🟢 **đo xong** ([windows/TYPE-CLASS.md](windows/TYPE-CLASS.md) + [linux/TYPE-CLASS.md](linux/TYPE-CLASS.md), 5/5): `long double` = **`double` trên MSVC**, **`x86_fp80` trên Itanium**; `__int128` và `_Float16` = **lỗi biên dịch** trên 32-bit; `_BitInt` **tạm bỏ qua** (đòi G9) | **có** — `theory/type_class.py` |
| **Symbol yếu / COMDAT / inline** | Ai thắng khi hai module cùng định nghĩa; `inline` của C++ nghĩa là gì ở Vyn | Không có mô hình link thì "zero-FFI" chỉ đúng một module | có |

## 3. Ngữ nghĩa Vyn — đã chốt nhưng chưa có đường thi hành

| Việc | Chốt ở đâu | Chặn |
|---|---|---|
| **V2 — drop glue** (`unique_ptr`, `rc_ptr`, `string`, `vector` gọi hook giải phóng) | `NEXT-STEPS.md` §2 | là điều kiện vào của **mọi** kiểu sở hữu |
| Move ctor gọi qua biên (không chỉ `memcpy`) | `NONTRIVIAL-ELEM-ABI.md` G-a…G-c | V2 |
| Gọi dtor tường minh / huỷ tiền tố đã construct | same, V10 | V2 |
| `unique_ptr<T,D>` có deleter **có trạng thái** | O-spec đã chốt bố cục; chưa có test | V2 |

## 4. Đo — cái biến "thiết kế" thành "đã kiểm"

| Bước | Đo gì | Chờ |
|---|---|---|
| **M1** | T2 (Vyn→C++) và T4 (struct by-value) | A1+A2 |
| **M2** | T1/T3 gọi ảo | A3+A4 (L2) |

Cho đến khi M1 xong, phát biểu trung tâm của Iris **chưa được kiểm** — và `ABI-CALL-COST.md` §6
đã ghi rõ ngưỡng: T2 phải ≈ T0 + 0, nếu > 6.9 chu kỳ thì "Vyn rẻ hơn Rust" sai và phải viết lại.

## 5. Thứ tự đề nghị

1. ~~Chính sách exception~~ **xong** — [EXCEPTION-POLICY.md](EXCEPTION-POLICY.md). Rẻ nhất, và sai thì
   phải sửa mọi hợp đồng con trỏ hàm. Đầu ra: một mục trong `ABI-MAP.md` + bảng "cái gì bị từ
   chối" trong `FOR-DEV-TEAM.md`.
2. **`optional`/`expected` + `function`/callback** — ~~đo hai nền, đóng hai lỗ ❌~~ **xong phần đo**:
   `optional`/`expected` ở [EXPECTED-ABI.md](EXPECTED-ABI.md) (15/15), **class/kế thừa/PMF** —
   *tính năng ngôn ngữ*, nên viết theo **từng nền tảng** như `TYPE-MAP.md` — ở
   [windows/CLASS-LAYOUT.md](windows/CLASS-LAYOUT.md) +
   [linux/CLASS-LAYOUT.md](linux/CLASS-LAYOUT.md) (13/13 Windows, 8/8 Linux), **`std::function`**
   — *kiểu STL*, nên trả lời đúng một câu "bitcast được không" — ở
   [stdlib/FUNCTION-ABI.md](stdlib/FUNCTION-ABI.md) (4/4 Windows, 3/3 Linux), chi phí gọi ở
   `theory/pmf_cost.py` (5/5 hai nền). Mâu thuẫn O6 đã có số thay cho
   suy đoán. **Hai quyết định đã chốt:** PMF **vào** hợp đồng biên (§0A — từ chối nó sẽ đẩy
   người dùng sang wrapper hai tầng, đắt hơn 0.7–1.1 chu kỳ mỗi lần gọi, và mất khả năng
   dispatch lúc chạy), và ngưỡng SBO **16 B** nếu muốn 0 cấp phát trên cả ba nền. **Còn lại là
   bố cục**: `fn` 2 từ hay 3 từ
   ([windows/CLASS-LAYOUT.md](windows/CLASS-LAYOUT.md) §5 / [linux/CLASS-LAYOUT.md](linux/CLASS-LAYOUT.md) §5).
   **Kiểu `func<Sig>` của Vyn: TẠM HOÃN** — đường chính thức để gọi callback C++ là
   `import cpp <functional>;` (spec `vyn05.md` §5 đã có), xem
   [stdlib/FUNCTION-ABI.md](stdlib/FUNCTION-ABI.md) §4A.
3. **Phân loại kiểu còn thiếu** (`long double`, `__int128`, `_BitInt`, `char8_t`) — đo ngay được,
   và mỗi dòng thêm vào bảng là một dòng bớt "không biết".
4. **G9 từ chối rõ** — *bit* đã đo xong ([TEMPLATE-MANGLING.md](TEMPLATE-MANGLING.md)): bảng
   vàng 4 nền + độ sâu lồng nhau, cho thấy **không thể** vá `mangle_args` bằng chữ (Itanium
   dùng `S0_` quy chiếu ngược; MSVC nhân `@` theo độ sâu). Việc còn lại là làm đúng, hoặc **từ
   chối rõ** — fail thay vì sinh symbol sai. Đây là việc rẻ nhất có giá trị an toàn cao nhất.
5. **G10 giữ đóng băng** — `#pragma pack`/bitfield/`alignas` là tính năng **bị đóng băng, trạng
   thái bất định** ([PACK-BITFIELD.md](PACK-BITFIELD.md)). Không triển khai bây giờ; điều kiện
   bỏ đóng băng là **đo được** (độ phổ biến ở biên + mô hình pack hai ABI + phản chứng). Cái
   phải làm ngay dù đóng băng: **từ chối rõ** khi gặp, thay vì đọc theo bố cục chuẩn.

A1+A2 vẫn là **đường găng** của mọi thứ khác; bốn việc trên chạy song song được vì không đụng
`emit_mangled_name`.

## 6. Không thiết kế bây giờ (và vì sao)

| Thứ | Vì sao hoãn |
|---|---|
| `arc_ptr` | Chưa có `spawn` ⇒ đặc tả không thể phản chứng (A8, ba điều kiện) |
| Thread/mutex/TLS | Olympia §6.4: chưa có thiết kế đa luồng; mọi bố cục sẽ đổi |
| `hash_map`/`hash_set` interop | S2 chốt không hứa; 0.7.0 đã đo layout (48/40) nhưng vẫn **không** hứa interop; Olympia sẽ mở lại nếu muốn ([STD8-ABI.md](stdlib/STD8-ABI.md) §0) |
| `std::pmr`, allocator-bearing | S6d đã cấm qua biên — quyết định đúng, không cần mở |
| **`func<Sig>` / cặp `{fn, env}` của Vyn** | Đường `import cpp <functional>` đã dùng được kiểu C++ nguyên bản (đo: 9/15 dự án dùng nó ở API công khai). Làm kiểu riêng bây giờ là: (a) hai cách làm một việc, (b) sinh hàm chuyển khi **chưa** chốt ai gọi deleter của `env` (V2), (c) hứa trước khi biết hứa gì. **Mở lại theo ba điều kiện đo được** ở [FUNCTION-ABI.md](stdlib/FUNCTION-ABI.md) §4A.3 |
| `Map`/`Deque` | Thuần Vyn, không hứa ABI; làm sau V2 |

## 7. Cách dùng bảng này

Mỗi dòng khi "chốt" phải để lại **ba thứ**, nếu không thì nó vẫn là ý kiến:

1. một mục trong tài liệu tương ứng, có **bảng số đo** (kèm lệnh sinh ra nó);
2. một **claim** trong `verify.py` hoặc một script trong `theory/` chạy lại được;
3. một **phản chứng**: phép đo sẽ ra sao nếu quyết định này sai — nếu không viết được câu đó thì
   chưa phải quyết định, chỉ là mô tả.
