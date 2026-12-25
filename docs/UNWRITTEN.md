# Iris chưa viết gì — bản đồ lỗ hổng tài liệu (chỉ ABI)

> ## 🧊 **TẠM ĐÓNG BĂNG (từ hôm nay)**
> Iris **dừng đo**, bàn giao cho đội `ivyc` → **[HANDOFF-FREEZE.md](HANDOFF-FREEZE.md)**.
> §1, §2, §5 **không còn dòng nào mở** mà Iris tự làm được. Các §3/§4 vẫn treo vì chờ người khác
> (D3, Olympia, runtime) — đúng như bản chất của chúng.
>
> **Cách mở lại:** thêm một dòng ở §1 với **câu hỏi đo được**, không với "viết thêm tài liệu".
> Điều kiện đầy đủ: [HANDOFF-FREEZE.md](HANDOFF-FREEZE.md) §7.

> **Câu hỏi của trang này:** *trong phạm vi **ABI thuần** (không ngữ nghĩa ngôn ngữ, không runtime,
> không thư viện chuẩn dùng chung), Iris còn **thiếu đặc tả** ở đâu?*
>
> Mỗi dòng ghi **ba** thứ: thiếu gì · vì sao chưa viết (chờ gì) · viết được **ngay** hay phải chờ.
> Dòng nào ghi "viết được ngay" mà không ai làm thì đó là lỗi ưu tiên, không phải lỗi khả thi.
>
> Đừng hiểu trang này là "TODO của Vyn". Nó là **tự kiểm của Iris**: chỗ nào Iris có thể đo mà chưa
> đo, nằm ở §1.
>
> **Phạm vi công việc (quy tắc cứng).** Iris **chỉ** làm **thiết kế + tài liệu ABI**: đo, viết đặc tả,
> khẳng định kiểm chứng. Iris **không** sửa **mã Vyn** — `mangle_args`, `emitter.vyn`, backend
> Itanium… **là việc của `ivyc`**. Vì vậy mọi mục ở đây ghi **"ABI phải ra sao"**, **không** ghi
> *"ai sửa ở đâu"*. Khi một phép đo xong, dòng đó **rời** trang này — không chuyển thành danh sách
> việc cho đội khác.

## 0. Trả lời một câu

Trong 7 mặt cắt ABI của [`ABI-MAP.md`](ABI-MAP.md) §1, Iris đã đo **3** (layout, symbol, bố cục kiểu
STL), đo **một phần** 2 (vtable/RTTI, calling convention), và **chưa đo được** 2 (unwind, chi phí
gọi). Lỗ hổng **thật sự** còn lại — không phải "chưa kịp", mà "chưa có gì để đo" — nằm ở §3.

## 1. Iris **viết được ngay** mà chưa viết (lỗi ưu tiên của Iris)

Đây là phần **đáng đọc nhất**: mọi dòng ở đây đã có đủ toolchain, đủ câu hỏi, chỉ cần một buổi đo.

| # | Thiếu gì | Vì sao chưa | Ghi chú |
|---|---|---|---|
| **H1** | ~~`__stdcall`/`__fastcall` x86~~ → **ĐÃ ĐÓNG** ✅ [STDCALL-X86.md](STDCALL-X86.md) | Đo 2026-12-12: `A`/`G`/`I` sau `Y`; `ret 24` vs `ret 16` vs `ret 0`; `__fastcall` dùng `ecx`/`edx`; **Itanium không có** callconv (attribute bị bỏ qua) | Dòng này **đã đóng nên phải rời §1** — giữ ở đây làm mẫu cho quy tắc "§1 phải ngắn dần" |
| **H2** | ~~Quy ước truyền PMF trên Itanium~~ → **ĐÃ ĐÓNG** ✅ [PMF-PASSING.md](PMF-PASSING.md) | Đo 2026-12-12: x86 vào **`byval`**, ra **`sret`**; x64 vào **2×`i64`**, ra **`{i64,i64}`**; `void*` 8 B đi `ptr` ⇒ **quy ước phụ thuộc kiểu, không kích thước** | `pmf_passing` 7/7 |
| **H3** | ~~Bố cục libc++~~ → **ĐÃ ĐÓNG** ✅ [LIBCXX-LAYOUT.md](LIBCXX-LAYOUT.md) | Đo 2026-12-12: `libc++-dev` **có sẵn trong apt** (14.0.6) — không phải "ngoài phạm vi", chỉ là **chưa cài**. 8/9 kiểu khớp libstdc++; **chỉ `string`** khác (24 vs 32 B). Nhưng cờ `optional` ở **byte khác nhau** ⇒ bitcast chỉ an toàn cho `vector`/`unique_ptr`/`string_view` | `libcxx_layout` 7/7 |
| **H4** | ~~`std::function` SBO theo chữ ký~~ → **ĐÃ ĐÓNG** ✅ [STDFN-SBO.md](STDFN-SBO.md) | Đo 2026-12-12: chữ ký **không** đổi `sizeof`. SBO **thật**: MSVC **48/32 B**, libstdc++ **16 B**, libc++ **24 B**. Quy tắc `SBO = sizeof − k×con trỏ`, `k = 2` (MSVC, libstdc++) / `3` (libc++) | `stdfn_sbo` 5/5 (Linux) + `stdfn_sbo_msvc` 2/2 (MSVC) |
| **H5** | ~~Chi phí callback có cấp phát~~ → **ĐÃ ĐÓNG** ✅ [STDFN-COST.md](STDFN-COST.md) | Tiền đề "phụ thuộc A1/A2" **sai** — đo được trong C++ thuần. Vượt SBO **không** làm gọi đắt: Δ gọi nóng **≤ 1.6 chu kỳ**; cái đắt là **TẠO**: **+47…+270 chu kỳ** (MSVC 270, libstdc++ 201, libc++ 47) | `stdfn_cost` |
| **H6** | ~~`sizeof(long double)`~~ → **ĐÃ ĐO cả hai ABI: MSVC `8 8`, Itanium `16 16`** (`sizeof alignof`) | Đo bằng `cl 19.51` và `clang++ 21.1.8` (WSL) | Nay [`windows/TYPE-CLASS.md`](windows/TYPE-CLASS.md) §1 ghi đúng; dòng này **giữ lại để làm mẫu**: một ô "chưa đo" đóng trong 5 phút |
| **H7** | ~~`tuple<A,B,C>` bố cục~~ → **ĐÃ ĐÓNG** ✅ [TUPLE-LAYOUT.md](TUPLE-LAYOUT.md) | Câu hỏi **sai tiền đề**: không phải "khai báo hay tối ưu" mà là **ĐẢO NGƯỢC** — `<char,double>` cho `T0@8 T1@0`; `<char,double,char>` = **24 B** (không tối ưu). **MSVC x64/x86 và Itanium x64/x86 giống nhau 8/8 từng byte** (ngược với `string` ở H3) | `tuple_layout` 5/5 |

## 1A. Đã **bàn giao** — không còn là việc của Iris

Khác §1: **đo xong rồi**, phần còn lại là **viết mã**. Việc của Iris với nhóm này đã hết cho tới khi
mã chạy và có **hành vi** để đo lại.

| Nhóm | Ai làm | Iris còn gì |
|---|---|---|
| **A1 mangle / A2 `byval`-`sret`** — đặc tả đầy đủ ở [TEMPLATE-MANGLING.md](TEMPLATE-MANGLING.md) (bảng vàng R1–R5), [FLOAT-AGGREGATE.md](FLOAT-AGGREGATE.md) (P4), [PMF-PASSING.md](PMF-PASSING.md) (H2), [FN-TYPE-MANGLING.md](FN-TYPE-MANGLING.md) (G3), [PMF-CODE.md](PMF-CODE.md) (G3-d) | `ivyc` | **không còn gì đo được** — mọi hình dạng đã có số. Đo lại chỉ sau khi mã chạy |
| **`fn` 2 hay 3 từ** | Dự án (quyết định thiết kế) | Đã có đủ số: PMF tối đa **3 từ** (MSVC x86 + kế thừa ảo), `std::function` **không** bitcast được. Đây là **đánh đổi**, không phải phép đo |
| **`func<Sig>` của Vyn** | tạm hoãn (dùng `import cpp <functional>`) | H4/H5/G3 đo xong cả ba phương diện: `sizeof`+SBO, chi phí cấp phát, **mã kiểu hàm** để gọi tên |

## 2. Đo **một phần** — đã có khung, còn hình dạng chưa phủ

| # | Đã đo | Còn thiếu | Chờ gì |
|---|---|---|---|
| **P1** | ~~struct by-value của lớp kế thừa ảo~~ → **ĐÃ ĐÓNG** ✅ [VBASE-STRUCT.md](VBASE-STRUCT.md) | Kế thừa ảo **luôn** ở bộ nhớ: `sret` (ba nền) hoặc **`inalloca`** (MSVC x86 — nền duy nhất). `sizeof` **×8**: `{int}` + 1 base ảo = **32 B** (x64) / **16 B** (x86); MSVC x86 = **đúng nửa** x64. Itanium x86 **mù phân loại** (mọi struct đều `sret`). Đối chứng âm: cùng 4 B, thường vs ảo **khác** ở 3/4 nền | `vbase_struct` 6/6 |
| **P2** | ~~cách **truyền** PMF phía MSVC~~ → **ĐÃ ĐÓNG** ✅ [PMF-MSC.md](PMF-MSC.md) | MSVC x86 có **ba** kích thước (4/8/**12 B**) và **ba** quy ước: **vào** `byval` cả ba; **ra** `i32`/`i64`/**`sret`**. x64: vào `ptr`; ra `ptr` nếu 8 B, **`sret`** nếu 16 B. Đối chứng: con trỏ hàm 4 B đi `ptr`, **không** `byval` | `pmf_msvc` 7/7 |
| **P3** | ~~hình dạng `__si_class_type_info` cho **cây sâu**~~ → **ĐÃ ĐÓNG** ✅ [RTTI-DEEP.md](RTTI-DEEP.md) | `sizeof(_ZTI)` đọc từ `nm -S`: không base **16 B**, một base **24 B**, **3 tầng 24 B**, **5 tầng 24 B** — `__si` **không** phình theo độ sâu, chỉ trỏ base **trực tiếp**. Đa kế thừa **56 B**, base **ảo 40 B** ⇒ đều sang `__vmi`. `_ZTS` **không** gộp (0/19 cặp trùng) | `zti_deep` 12/12 |
| **P4** | ~~struct chứa `float`~~ → **ĐÃ ĐÓNG** ✅ [FLOAT-AGGREGATE.md](FLOAT-AGGREGATE.md) | 9 hình dạng × 4 nền: **"đi qua `xmm`" SAI cho cả hai ABI**. MSVC x64 **nén vào thanh ghi nguyên** (`{float}`→`i32`, `{float,int}`→`i64`), còn lại `sret`; Itanium x64 **tách `coerce`** (`{double,int}`→`double`+`i32`); Itanium x86 **luôn `sret`**; MSVC x86 tách từng trường. Hai ABI khác **7/9** hình dạng | `float_aggregate` 6/6 |

## 3. **Không viết được bây giờ** — chờ cái khác, và biết chờ cái gì

| # | Thiếu gì | Chờ chính xác cái gì |
|---|---|---|
| **W1** | Chi phí gọi Vyn ↔ C++ (mặt cắt #6) | **A1+A2** (G1/G2/G4). Không phải "khó" mà là **không đo được** khi chữ ký còn sai — đo chi phí gọi một hàm gọi sai là vô nghĩa |
| **W2** | Unwind **đủ chính xác** | Runtime/borrow-check thật. [`EXCEPTION-POLICY.md`](EXCEPTION-POLICY.md) đã tạm chốt + đo 6 kiểm tra; phần "độ ổn định thấp" là **cố ý**, sẽ làm lại |
| **W3** | RTTI / `dynamic_cast` qua biên | **D3** — dự án chính quyết L3 có mở; Iris không tự quyết ([`ABI-MAP.md`](ABI-MAP.md) §4) |
| **W4** | `long double` như kiểu **đầy đủ** trên từng nền | Quyết định của dự án: Vyn đã có `float128`; `long double` chỉ vào qua `#pragma vyn cnumber`. Đo xong ([`windows/TYPE-CLASS.md`](windows/TYPE-CLASS.md)) |
| **W5** | `#pragma pack`/bitfield/`alignas` (G10) | 🧊 **Đóng băng, trạng thái bất định** — [`PACK-BITFIELD.md`](PACK-BITFIELD.md) ghi rõ ba điều kiện bỏ đóng băng |

## 4. Chưa có đặc tả — nhưng **thuộc về** người khác, không phải Iris

Ghi ra để không ai nhầm "Iris thiếu sót" với "chưa ai làm":

| Thứ | Ai quyết | Vì sao không phải Iris |
|---|---|---|
| `rt.__vyn_file` (7 kiểu chạm ABI của Olympia) | Olympia | **Đã đo xong layout 0.7.0** ([stdlib/STD8-ABI.md](stdlib/STD8-ABI.md) §2, [stdlib/FINDINGS-v0.7.0.md](stdlib/FINDINGS-v0.7.0.md)): `std/rt.vyn:503` `{uint64 handle}` = `FILE*`, **8 B/8 B** cả 2 nền, **không export**, `__vyn_file_open_read/close/read` nhận `i64` (khớp `lib/vynrt.c:194` `{void* handle}`). Còn lại **chờ Olympia** quyết có export/đặt ABI ở biên không; Iris giữ nguyên, không bitcast/thunk |
| `hash_map`/`hash_set` interop | Olympia (S2 chốt không hứa) | **Đã đo layout 0.7.0** (`hash_map` 48/8 `{keys,vals,states,cap,count,Arena}`, `hash_set` 40/8 `{keys,states,cap,count,Arena}` — `STD8-ABI.md` §2) nhưng vẫn **không hứa interop** với `std::unordered_*`; tên riêng giữ nguyên — quyết định chính sách thuộc Olympia |
| Thread / mutex / TLS / atomic | Olympia §6.4 | Chưa có thiết kế đa luồng ⇒ mọi bố cục sẽ đổi ⇒ đo bây giờ là phí |
| `weak` của `rc_ptr` (bố cục) | Dự án | **Bố cục** đo được; **đua thật** thì chưa có thread để thử |
| Ngữ nghĩa `try`/`switch` trên `expected` | Dự án | Là **cú pháp ngôn ngữ**, không phải ABI |

## 5. Chưa có đặc tả — và Iris **nhận** đây là lỗ hổng của mình

Khác §4: những dòng này **là** ABI, đo được, nhưng Iris chưa làm vì lý do ưu tiên.

| Thứ | Hiện trạng | Viết được không |
|---|---|---|
| ~~`unique_ptr<T[]>`~~ → **ĐÃ ĐÓNG** ✅ [WIDE-TYPES.md](WIDE-TYPES.md) | `unique_ptr<S>` = `unique_ptr<S[]>` o **4/4** môi trường (8 B x64 / 4 B x86); `unique_ptr<void, void(*)(void*)>` = **16 B** — deleter **có dữ liệu** mới tốn, `delete` vs `delete[]` là **tham số kiểu** | `wide_types` 10/10 |
| ~~`wchar_t`/`char16_t`/`char32_t`/`char8_t`~~ → **ĐÃ ĐÓNG** ✅ [WIDE-TYPES.md](WIDE-TYPES.md) | `wchar_t` = **2 B** trên MSVC (x86 **và** x64) nhưng **4 B** trên Itanium (x86 **và** x64) — phụ thuộc **họ ABI**, không bit-ness. `char16_t` 2 B, `char32_t` 4 B, `char8_t` 1 B — ổn định. Mã thật: **`w`**/**`Ds`**/**`Di`**/**`Du`**; tài liệu cũ ghi `_W`/`_S`/`_U`/`_Q` **sai** | `wide_types` 10/10 |
| ~~Hình dạng **function type** trong mangling~~ → **ĐÃ ĐÓNG** ✅ [FN-TYPE-MANGLING.md](FN-TYPE-MANGLING.md) | 13 hình dạng × 4 nền: Itanium **`F…E`** (`FviE`, `PFviE`, `FvizE`, `M1CFviE`); MSVC **`P6A`** (con trỏ) vs **`$$A6A`** (kiểu hàm trần) vs **`A6A`** (tham chiếu). `void(void)` = `$$A6AXXZ` — **không có `@Z`**. Con trỏ hai cấp: **`PEA`** x64 / **`PA`** x86 | `fn_type_codes` 13/13 |
| `char8_t` như kiểu hạng nhất | `⛔ chưa hỗ trợ` trong `TYPE-MAP.md` | Không phải việc Iris — là việc Vyn (F11) |

## 6. Việc **đã đóng**

Ghi lại để chứng minh quy tắc ở §7 chạy được, không chỉ nói suông:

| Dòng | Đóng bằng | Ghi chú |
|---|---|---|
| **H1** | [STDCALL-X86.md](STDCALL-X86.md) — `stdcall_x86` 7/7, `stdcall_itanium` 3/3 | **năm** lỗi bộ đọc |
| **H2** | [PMF-PASSING.md](PMF-PASSING.md) — `pmf_passing` 7/7 | bảng **trống hợp lệ** suýt bị nhận là "không đo được" |
| **H3** | [LIBCXX-LAYOUT.md](LIBCXX-LAYOUT.md) — `libcxx_layout` 7/7 | **ba lần** sửa bộ đọc parse text trước khi đổi sang **chạy chương trình thật** |
| **H4** | [STDFN-SBO.md](STDFN-SBO.md) — `stdfn_sbo` 5/5 + `stdfn_sbo_msvc` 2/2 | **bốn** kỹ thuật đọc byte thất bại trước khi dùng "đếm cấp phát"; rồi tiêu chí `sizeof−16` sai ở x86 |
| **P4** | [FLOAT-AGGREGATE.md](FLOAT-AGGREGATE.md) — `float_aggregate` 6/6 | **bốn** lần sửa regex tên mangled trước khi đổi sang **1 hình dạng / 1 file** |
| **H7** | [TUPLE-LAYOUT.md](TUPLE-LAYOUT.md) — `tuple_layout` 5/5 | câu hỏi trong `UNWRITTEN` **sai tiền đề**; ba lỗi biên dịch, một lỗi `\n` **lặp lại từ H4** |
| **H5** | [STDFN-COST.md](STDFN-COST.md) — `stdfn_cost` 5 kiểm tra × 3 nền | **bảy** lỗi, sáu trong đó là **trình biên dịch xoá phép đo** — mỗi lần xoá cho số *đẹp hơn thực tế* |
| **G3** | [FN-TYPE-MANGLING.md](FN-TYPE-MANGLING.md) — `fn_type_codes` 13/13 | hai lỗi **cú pháp** (abstract declarator) với thông báo lỗi trỏ sai chỗ; **hai khẳng định rỗng** `True` tự bắt được |
| **G3-d** | [PMF-CODE.md](PMF-CODE.md) — `pmf_code` 8/8 + `pmf_code_xcheck` 6/6 | ba lỗi đều là **tiền đề tôi tự đặt** (khai báo không `define`, tiêu chí viết ngược) — không phải bộ đọc |
| **P1** | [VBASE-STRUCT.md](VBASE-STRUCT.md) — `vbase_struct` 6/6 | **bốn** lần đỏ vì **tiền đề** (một luật cho bốn nền); rồi `sizes()` dựng cùng thư mục ⇒ **mất 3/4 nền** mà vẫn in `DAT` |
| **P2** | [PMF-MSC.md](PMF-MSC.md) — `pmf_msvc` 7/7 | **năm** lỗi: lặp lại lỗi `typedef` abstract declarator (đã ghi ở PMF-CODE §6); gọi `sizes()` sai đối số ⇒ `{}` **không lỗi**; sửa `/Fe:` trước khi biết nguyên nhân; cắt chu kỳ bằng `find("(")` đầu tiên ⇒ `par` rỗng; tiêu chí đòi 8 B và 16 B x64 đều `sret` — **tiền đề của tôi** |
| **P3** | [RTTI-DEEP.md](RTTI-DEEP.md) — `zti_deep` 12/12 | **bốn** lỗi: hàm ảo thiếu thân (trông như "cây sâu không biên dịch"); `all()` trên **danh sách rỗng** ⇒ **ba** khẳng định ĐẠT với **0/0**; `static_cast` sai kiểu; patch script lỗi cú pháp **không chạy** mà tôi tưởng đã sửa |
| **§5** | [WIDE-TYPES.md](WIDE-TYPES.md) — `wide_types` 10/10 | **bốn** lỗi ghép khóa (dict lồng vs phẳng ⇒ 4 khẳng định HỎNG oan); và một **khẳng định SAI của tôi** (`char8_t` "trùng mã `unsigned char`") in đậm trong trang **trước khi đo** — đo lại thì `Du` vs `h`, khác hẳn |
| **H6** | MSVC `8 8`, Itanium `16 16` | 5 phút |

Đó là ví dụ của điều đáng lo nhất về trang này: **một ô "chưa đo" có thể đóng nhanh hơn việc viết
nó ra.** Nên §1 không phải danh sách "khó", mà là danh sách "chưa ai bỏ 5 phút".

## 7. Tự kiểm

Trang này **không** có khẳng định tự động: nó liệt kê **cái chưa có**, nên không có phép đo nào
chứng minh "vẫn còn thiếu" — chỉ có phép đo chứng minh "đã có" (khi một dòng ở §1/§5 được
viết, nó chuyển thành một khẳng định trong `verify.py`).

Vì vậy nó **tự vô hiệu**: khi một dòng được đóng, dòng đó **phải** bị xoá khỏi trang này. Một dòng
đã đóng mà còn nằm đây là **tự tài liệu sai** — cùng loại lỗi với `docs/FOR-DEV-TEAM.md` đã lạc hậu
hai lần (nay được `theory/doc_for_dev.py` bắt).

Quy tắc: **§1 và §5 phải ngắn dần theo thời gian.** §3 và §4 thì không — chúng chờ người khác.
