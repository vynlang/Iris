# `std::function` qua biên — đo trên dự án C++ thật, không suy đoán

> **Câu hỏi:** `vyn function` không bitcast được sang `std::function`. Chuyện đó **có thật sự
> đau** không? Nó chỉ đau nếu `std::function` thật sự **đi qua biên API/module** trong thực tế.
> Nếu nó chỉ là chi tiết nội bộ của thư viện, thì "không bitcast được" không phải vấn đề.
>
> **Trả lời: có thật, nhưng hẹp hơn dự đoán — và hẹp đúng chỗ ta cần.**
>
> Mọi số dưới đây do ba script sinh ra, chạy trên **mã nguồn thật** clone từ GitHub:
> `theory/std_function_usage.py`, `theory/std_function_public.py`,
> `theory/std_function_boundary.py` (khẳng định `stdfn_usage`, `stdfn_public`,
> `stdfn_boundary`). **15 dự án clone được 15/15**; dự án không clone được **không** được
> tính là 0.

## 0. Ba kết luận

1. **`std::function` xuất hiện trong chữ ký API ở 9/15 dự án** (328 lần ở API công khai). Nó
   là cách C++ phổ biến nhất để nhận callback qua giao diện. "Không bitcast được" **là vấn đề
   thật**, không phải lo xa.
2. **Nhưng chỉ 2.1% số lần nằm trên ranh giới DLL/plugin/shared library** (23/1080), và tập
   trung ở **3/15** dự án (godot, opencv, drogon). Phần lớn `std::function` là chữ ký giữa các
   module **trong cùng một executable** — cùng một trình biên dịch, cùng một header.
3. **Kết luận cho Vyn: KHÔNG đổi tên thành `function`; kiểu `func<>` của Vyn TẠM HOÃN.**
   Vì `std::function` chủ yếu nằm sau header C++ (được biên dịch lại), nơi bố cục không đi
   ra khỏi tiến trình — Vyn **không cần** bitcast để dùng được: nó **nhập thẳng** kiểu qua
   `import cpp <functional>` (spec đã có) và chấp nhận bố cục của C++, y như `std::string`.
   Kiểu `func<>` riêng của Vyn **tạm hoãn** cho tới khi V2 chốt drop glue / lifetime
   ([FUNCTION-ABI.md](FUNCTION-ABI.md) §4A).

## 1. Phép đo 1 — `std::function` có nằm trong chữ ký API không?

Quét toàn bộ `.h/.hpp/.cpp` của 15 dự án lớn (bỏ comment và chuỗi trước khi đếm — nếu không
`// std::function` trong comment sẽ bị đếm thành sử dụng thật), phân loại từng lần:

- **QUA BIÊN** = tham số hàm / kiểu trả về / field của class, trong **header**.
- **nội bộ** = biến cục bộ trong thân hàm, hoặc `using`/`typedef` cục bộ.

| Dự án | tệp | qua biên | tham số | field | nội bộ |
|---|---|---|---|---|---|
| godot (`core`) | 3 | 5 | 8 | 0 | 2 |
| protobuf (`src/google`) | 13 | 5 | 15 | 0 | 3 |
| opencv (`modules`) | 28 | 5 | 14 | 0 | 14 |
| tensorflow (`tensorflow/core`) | 335 | **144** | 405 | 0 | 325 |
| llvm (`llvm`) | 375 | **115** | 368 | 28 | 396 |
| fmt | 1 | 1 | 1 | 0 | 3 |
| spdlog (`include`) | 12 | **16** | 16 | 0 | 4 |
| nlohmann | 1 | 0 | 0 | 0 | 1 |
| abseil (`absl`) | 23 | 5 | 21 | 0 | 34 |
| grpc (`src`) | 33 | 15 | 45 | 0 | 22 |
| redis-plus-plus | 4 | 2 | 2 | 0 | 10 |
| drogon (`lib`) | 84 | **70** | 91 | 65 | 217 |
| boost-signals2, imgui, yaml-cpp | 0–1 | 0–1 | — | — | — |
| **TỔNG** | — | **384** | — | — | — |

Nguyên văn một dòng đo được (spdlog, đây là API công khai của thư viện):

```cpp
SPDLOG_API void apply_all(const std::function<void(std::shared_ptr<logger>)> &fun);
```

Đó chính là dạng **không bitcast được**: Vyn không thể truyền `fn` của mình vào tham số này
mà không có hàm chuyển.

## 2. Phép đo 2 — chỗ đó có phải **API công khai** không?

"Qua biên" chưa đủ: một header thường trong `src/` cũng là "header". Nên đo lại, xếp mỗi lần
xuất hiện theo **có export ra ngoài thư viện không**:

- **công khai** = tệp có `__declspec(dllexport)` / `XXX_API` / `visibility("default")`, **hoặc**
  nằm trong `include/`, **hoặc** là header thường không nằm trong `detail/internal/impl`.
- **nội bộ** = nằm trong `detail/details/internal/impl/private/test`, hoặc tệp tên `*_impl.h`.

| Dự án | API công khai | nội bộ |
|---|---|---|
| godot | 5 | 0 |
| protobuf | 5 | 0 |
| opencv | 5 | 0 |
| tensorflow | **114** | 30 |
| llvm | **115** | 0 |
| spdlog | 5 | 11 |
| abseil | 0 | 5 |
| grpc | 15 | 0 |
| redis-plus-plus | 2 | 0 |
| drogon | **62** | 8 |
| fmt, imgui | 0 | 1 mỗi |
| nlohmann, boost-signals2, yaml-cpp | 0 | 0 |
| **TỔNG** | **328** | **56** |

> **Phản chứng ghi lại một lỗi thật:** bản đầu của phép đo này xếp **191/385 lần** vào "không
> rõ". Tôi soi tay 60 tệp thì thấy đó là interface ảo, tham số hàm public, method của lớp
> export — **đều là API thật**, chỉ là bộ phân loại quá bảo thủ (đòi đúng macro export).
> Sau khi xem tay: **0 lần "không rõ"**. Đây là lý do "không rõ" không được phép sống trong
> kết luận — nó là chỗ giấu sai số.

## 3. Phép đo 3 — có thật sự qua **ranh giới DLL/module** không?

Câu hỏi khó nhất, và là câu quyết định: `std::function` nằm trong `include/` của một thư viện
thì **vẫn** được biên dịch lại cùng phần còn của chương trình — cùng một trình biên dịch, cùng
một `sizeof`. Nó chỉ thật sự là *bài toán ABI* khi nó **đi qua DLL / shared library / plugin**.

Đo trên phạm vi có bằng chứng ranh giới: `__declspec(dllexport)` /
`visibility("default")` / `Q_DECL_EXPORT` / `PYBIND11_MODULE`, thư mục
`plugin/extensions/module/api/export/sdk`, và `add_library(... SHARED ...)`.

| Dự án | trong phạm vi biên | tổng | tỉ lệ | có shared lib |
|---|---|---|---|---|
| godot | **6** | 8 | 75.0% | — |
| opencv | **14** | 14 | 100% | — |
| drogon | **3** | 156 | 1.9% | — |
| tensorflow | 0 | 405 | 0% | — |
| llvm | 0 | 396 | 0% | — |
| grpc | 0 | 45 | 0% | yes |
| protobuf, spdlog, abseil, redis, fmt, imgui, nlohmann, boost-signals2, yaml-cpp | 0 | 0–21 | 0% | một số |
| **TỔNG** | **23** | **1080** | **2.1%** | 3/15 |

**Đọc thẳng:** chỉ **2.1%** số `std::function` trong chữ ký hàm nằm ở nơi có ranh giới module
thật, và chỉ **3/15** dự án có nó. Godot (GDExtension) và OpenCV (plugin) là hai trường hợp
điển hình: **API extension/plugin** — đúng chỗ mà việc "giữ tên C++" quan trọng.

## 4. Vậy Vyn phải làm gì

Kết luận rút từ số, không từ sở thích:

| Việc | Vì sao số liệu nói vậy |
|---|---|
| **KHÔNG đổi tên `func<>` thành `function`** | `std::function` là tên của STL với **bố cục khác trên 2/3 nền**. Đổi tên để "giống" sẽ hứa một thứ không làm được — chính là cái bẫy "SBO 64 B" đã mắc |
| **Kiểu `func<>` của Vyn: TẠM HOÃN** | Chưa cần: `import cpp` phủ hết ca dùng thật. Sinh hàm chuyển cần drop glue + lifetime (V2). Xem [FUNCTION-ABI.md](FUNCTION-ABI.md) §4A |
| **Đường chính thức: `import cpp <functional>` (nhập thẳng kiểu ngoại lai)** | 328 lần ở API công khai ⇒ phải gọi được từ Vyn. `import cpp` đã có trong spec và cho đúng bố cục C++, không thêm lớp trampoline nào |
| **Chỉ ở phạm vi DLL/plugin mới cần bàn bố cục** | 2.1% ca. Trong 97.9% còn lại, C++ và Vyn ở cùng một ảnh nhị phân ⇒ chuyển bằng hàm là **miễn phí về bố cục**, chỉ tốn một lời gọi |
| **Ngưỡng SBO: vẫn 16 B** | `std::function` của libstdc++ chỉ 16 B; env của Vyn vượt 16 B sẽ cấp phát khi đi qua C++ |
| **Không hứa bitcast — nhưng cũng không cấm dùng** | `func<>` là kiểu của Vyn; nó **chuyển được** sang `std::function` qua hàm, hết |

> **Cái đã đổi so với trước khi đo:** trước đây câu "không bitcast được" nghe như một khuyết
> điểm lớn. Sau khi đo: nó là khuyết điểm **hẹp**, ở đúng **2.1%** ca, và ở đó cách xử lý đã
> biết (hàm chuyển). Việc đổi tên `func<>` **không** phải để tránh bài toán — nó là để **nói
> thật** về bài toán, song song với việc cung cấp đường chuyển.

## 5. Cái phép đo này KHÔNG trả lời

| Việc | Vì sao |
|---|---|
| `std::function` sau khi **qua DLL** có `sizeof` khác không | Không đo được nếu không build cả hai phía; đây là câu hỏi tiếp theo nếu muốn chốt godot/opencv |
| Dự án **đóng** (Khronos, Unreal nội bộ, …) | Chỉ đo được mã công khai |
| Ma trận đầy đủ thay vì 15 dự án | 15 dự án là mẫu có chủ đích (engine, database, compiler, runtime), không phải mẫu ngẫu nhiên — đừng trích "%" như tỉ lệ dân số |
| `std::function` trong **thuộc tính/annotation** (frameworks) | Chưa quét; có thể làm tăng tỉ lệ |

## 6. Tái lập

```powershell
python theory/_stdfn_corpus.py      # clone 15 du an MOT lan vao ~/.cache/vyn-iris/stdfn-corpus
python theory/std_function_usage.py    --corpus ~/.cache/vyn-iris/stdfn-corpus   # §1
python theory/std_function_public.py   --corpus ~/.cache/vyn-iris/stdfn-corpus   # §2
python theory/std_function_boundary.py --corpus ~/.cache/vyn-iris/stdfn-corpus   # §3
python theory/_stdfn_corpus.py --clean
```

Cần mạng + `git`. Bản sao được giữ ở **một commit cố định** (in ra SHA), nên kết quả tái lập
được — chạy lại cho đúng cùng số. Dự án nào không clone được thì in lý do và **không** được ghi
0: khẳng định `U1`/`P1`/`B1` sẽ đỏ nếu thiếu một dự án.

> **Lỗi thật gặp phải khi chạy lần đầu (giữ lại làm phản chứng):** ba phép đo, mỗi phép
> *tự clone* 15 repo, tổng ~25 phút ⇒ trong `verify.py` (timeout 600 s) **hai khẳng định
> báo `FAIL` dù chúng đúng** — chúng chỉ hết giờ. Đã sửa: clone **một lần** vào kho bản sao,
> ba phép đo đọc chung kho đó, và **đọc thẳng** thay vì copy (copy vài GB trên Windows là
> phần tốn thời gian lớn nhất: một phép đo từ **592 s xuống 335 s**). Đây là ví dụ cho việc
> *"phép đo đúng"* và *"cách chạy phép đo đúng"* là hai việc khác nhau.

