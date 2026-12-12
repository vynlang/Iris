# Còn phải thiết kế những gì — bảng tồn đọng quyết định

> Đây là danh sách **quyết định**, không phải danh sách việc code. Mỗi dòng phải trả lời được ba
> câu: (a) nó là quyết định **bit** (bố cục/mangling/phân loại) hay **ngữ nghĩa** (drop glue,
> move, sở hữu) hay **chính sách ở biên** (exception, RTTI, thread); (b) **đo được ngay** hay
> phải chờ một cái khác; (c) nếu chọn sai thì **phá cái gì**. Nguyên tắc của Iris: không viết
> hợp đồng khi chưa có số đo, và không hứa "tương thích" ở tầng nào chưa đo tầng đó.

## 0. Ba tầng, và thứ tự của chúng

| Tầng | Là gì | Ví dụ đã chốt | Ví dụ còn mở |
|---|---|---|---|
| **Bit** | bố cục, phân loại tham số, mangling, vtable | `string_view`/`span`/`vector<T>`/`unique_ptr` cùng bit STL; bảng Itanium §2.5 | `optional`/`variant` ở biên; `function`; mangling template (G9); `#pragma pack` (G10) |
| **Ngữ nghĩa** | ai giải phóng, khi nào, bằng hook nào | `unique_ptr<T>` = `operator delete`; `rc_ptr` một khối | drop glue `vector<T>` không trivial (V2); move ctor; `weak` |
| **Chính sách biên** | thứ không nằm trong kiểu nhưng quyết định kiểu có dùng được không | `extern "C"` = C ABI (D4); `unverified` ≠ `unsafe` | exception qua biên; RTTI (D3); thread/TLS |

Thứ tự **không** đi từ trên xuống: một quyết định chính sách có thể **vô hiệu hoá** cả tầng bit.
Ví dụ: nếu chọn "C++ không được ném xuyên khung Vyn" thì mọi hàm ở biên phải `nounwind` — và
điều đó đổi **hợp đồng** của mọi con trỏ hàm, không chỉ của một kiểu. Vì vậy mục §2 phải chốt
**trước** khi viết thêm kiểu mới.

## 1. Kiểu ở biên — còn thiếu đặc tả

| Kiểu | Câu hỏi phải trả lời | Trạng thái | Đo được ngay? | Chặn bởi |
|---|---|---|---|---|
| `optional<T>` / `expected<T,E>` ở biên | Có bitcast sang `std::optional`/`std::expected` không, hay chỉ chuyển bằng hàm? Cách mã hoá "rỗng" là của ai? | 🟡 **đo xong**: hai STL khớp từng byte; đề nghị bitcast **có điều kiện** ([EXPECTED-ABI.md](EXPECTED-ABI.md)) | **có** — `sizeof`/offset/tag của cả hai nền | O6 — nay có số đo thay cho suy đoán |
| `unique_ptr<T[]>` | Cùng 1 từ nhưng deleter là `delete[]`; có dùng chung bố cục `unique_ptr<T>` không? | ❌ chưa có đặc tả | **có** | — |
| `weak` của `rc_ptr` | Counter thứ hai nằm đâu, dùng chung khối hay khối riêng? | ❌ chưa có đặc tả | **có** (bố cục), **không** (đua thật — chưa có thread) | A8 cùng lý do |
| `function<Sig>` / callback | Cặp `{fn, env}` 2 từ có đủ cho C++ gọi không? SBO 64 B (x64) / 40 B (x86) là của MSVC, không chuẩn hoá | ❌ chưa chốt | **có** | chính sách con trỏ hàm (§2) |
| `variant<A,B>` | Index do ai mã hoá; `visit` qua biên thế nào | ❌ chưa chốt | **có** | — |
| `pair`/`tuple` | `pair` trivial đã chốt; `tuple` chưa | ❌ `tuple` | **có** | — |
| `rt.__vyn_file` | 7 kiểu chạm ABI của Olympia (§2.3) nhưng Iris chưa mô tả | ❌ chưa có đặc tả | **có**? | Olympia mở ABI |
| `hash_map` / `hash_set` | S2 chốt "thuần Vyn, **không** interop"; Olympia lại xếp vào 7 kiểu chạm ABI | ⚠️ hai câu phải gặp nhau | **có** | Olympia |
| `Map`/`Deque` thuần Vyn | Đã chốt **không** hứa interop (S2) | ✅ | — | — |
| `arc_ptr<T>` | 8+8, `acq_rel` | ⚪ A8, ba điều kiện | chỉ bố cục | thread + TSan |
| thunk `string` cho libstdc++/libc++ | Hình dạng thunk: đổi `cap` ở đâu, ai gọi | ⚪ S11 — *tính chất* đã đo, *thunk* chưa thiết kế | **có** (đọc `cap` của libstdc++) | có đường gọi C++ thật |

## 2. Cơ chế ở biên — chưa có đặc tả, và đắt nếu sai

Đây là nhóm **không phải kiểu** nhưng quyết định kiểu nào sống được. Xếp theo mức phá hoại nếu
chọn sai muộn.

| Chủ đề | Quyết định phải ra | Vì sao chặn | Đo được ngay? |
|---|---|---|---|
| **Mô hình lỗi (cú pháp)** | `try` lan truyền + `switch`/`match` trên `expected` — rẻ, không đụng ABI; xem [ERROR-MODEL.md](ERROR-MODEL.md) §6 | — | không cần đo |
| **Exception / unwind** | ~~chưa chốt~~ → **tạm chốt trong [EXCEPTION-POLICY.md](EXCEPTION-POLICY.md)**: shim `catch(...)` ở biên + CFI luôn phát; `nounwind` **không** phải hàng rào. Đo: không CFI ⇒ `terminate`; có CFI mà thiếu landing pad ⇒ C++ đi xuyên và **drop glue bị bỏ qua**; Win64 không tắt được `.pdata`. **Độ ổn định thấp** — sẽ làm lại khi có runtime/borrow check/đo workload thật ([ERROR-MODEL.md](ERROR-MODEL.md) §9) | — | đã đo (6 kiểm tra, claim `exception`) |
| **RTTI / `typeid` / `dynamic_cast`** | D3 của dự án chính: typeinfo tối thiểu (chỉ đủ slot `_ZTI`) hay đủ để `dynamic_cast`; MSVC `-fno-rtti` có tương đương không | Linux: `_ZTI` là slot 1 của `_ZTV`, **bắt buộc** kể cả khi không ai gọi `typeid` (A7) | có — đã đo §4 `ABI-VTABLE.md`; còn thiếu hình dạng `__si_class_type_info` cho cây sâu |
| **Con trỏ hàm & con trỏ thành viên** | Mã hoá kiểu hàm trong mangling; `__cdecl`/`__stdcall`; con trỏ thành viên (MSVC 8/16 B, Itanium 16 B, có thunk `this`-adjust) | G3 mới phủ `T*`/`T&`; **kiểu hàm** chưa có mã. PMF là chỗ dễ sai nhất và chưa đo | có — `sizeof`/mangling/`clang` IR cho cả hai nền |
| **Template: mangling + COMDAT/ODR** | G9: hiện chèn **chữ** vào symbol. Cần `I..E` (Itanium) / `??$…@` (MSVC); ai được sinh bản sao, weak/COMDAT, ai định nghĩa `inline` | Symbol sai thì link sai **im lặng** — không có lỗi biên dịch | có — so symbol của ba bản instantiation |
| **`#pragma pack`, bitfield, `alignas`** | G10: bố cục chỉ có **một** biến thể. Phải từ chối rõ khi C++ pack khác, thay vì đoán | Sai một bit là đọc rác; không có triệu chứng sớm | có — `offsetof` với `pack(1)`, bitfield, `alignas(32)` |
| **Kế thừa ảo** | G6 mới là đa kế thừa **thường**; base ảo cần `vbase_offset` + thunk khác | Đụng `dynamic_cast` và `this`-adjust | có — vtable + `-fdump-lang-class` |
| **`new`/`delete`** | Sized delete, aligned new (`align_val_t`), nothrow; `operator new` bị thay thế toàn cục | S6a/S6c đã cấm một phần; aligned new quyết định `vector<alignas(32)>` có dùng được không | có — đo IR (đã có probe `alignas(32)`) |
| **Thread / TLS / atomic / mutex** | Bố cục `mutex` (MSVC 80 B SRW lock vs libstdc++ 40 B pthread), TLS model, `atomic<T>` | **Đứng sau Olympia §6.4**, chưa có `spawn` | bố cục: có; ngữ nghĩa: không |
| **Phân loại kiểu còn thiếu** | `long double` (MSVC 8 B vs Itanium 16 B, x87 `F80`), `__int128` (lỗi trên i686), `_BitInt`, `char8_t`, `_Float16` | Bảng phân loại hiện phủ số nguyên/float/aggregate; kiểu lạ rơi vào "không biết" | **có, ngay** — chỉ cần `clang -cc1 -triple` + IR |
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
2. **`optional`/`expected` + `function`/callback** — đo hai nền, đóng hai lỗ ❌, và trả lời dứt
   điểm mâu thuẫn O6 (Olympia đòi khớp C++ vs §7 ghi "không bitcast").
3. **Phân loại kiểu còn thiếu** (`long double`, `__int128`, `_BitInt`, `char8_t`) — đo ngay được,
   và mỗi dòng thêm vào bảng là một dòng bớt "không biết".
4. **G9/G10 từ chối rõ** — không cần làm đúng, chỉ cần **fail** thay vì sinh symbol/bố cục sai.
   Đây là việc rẻ nhất có giá trị an toàn cao nhất.

A1+A2 vẫn là **đường găng** của mọi thứ khác; bốn việc trên chạy song song được vì không đụng
`emit_mangled_name`.

## 6. Không thiết kế bây giờ (và vì sao)

| Thứ | Vì sao hoãn |
|---|---|
| `arc_ptr` | Chưa có `spawn` ⇒ đặc tả không thể phản chứng (A8, ba điều kiện) |
| Thread/mutex/TLS | Olympia §6.4: chưa có thiết kế đa luồng; mọi bố cục sẽ đổi |
| `hash_map`/`hash_set` interop | S2 chốt không hứa; Olympia sẽ mở lại |
| `std::pmr`, allocator-bearing | S6d đã cấm qua biên — quyết định đúng, không cần mở |
| `Map`/`Deque` | Thuần Vyn, không hứa ABI; làm sau V2 |

## 7. Cách dùng bảng này

Mỗi dòng khi "chốt" phải để lại **ba thứ**, nếu không thì nó vẫn là ý kiến:

1. một mục trong tài liệu tương ứng, có **bảng số đo** (kèm lệnh sinh ra nó);
2. một **claim** trong `verify.py` hoặc một script trong `theory/` chạy lại được;
3. một **phản chứng**: phép đo sẽ ra sao nếu quyết định này sai — nếu không viết được câu đó thì
   chưa phải quyết định, chỉ là mô tả.
