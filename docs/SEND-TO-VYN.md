# Danh mục gửi đội Vyn — đợt `std/` 0.7.0

> **Ngày:** 2026-12-25 · **Cập nhật:** 2026-12-26 (báo cáo bàn giao cuối `docs/REPORT-VYN-2026-12-26.md`) · **Kho gốc:** `D:\project\vyn-iris\` (mọi đường dẫn dưới đây tính từ gốc này)
> **Vyn đích:** tag `0.7.0` (`3cb3c78`), đo bằng stage 1 `vyn 0.7.0 (106d8d24d9d1)`
> **Nguyên tắc:** Iris chỉ đọc IR/asm của Vyn, **không sửa mã Vyn**. Không có khẳng định nào dưới
> đây thiếu lệnh đo lại hoặc `file:dòng`.

## 1. Gửi ngay — bộ đề xuất 0.7.0 (7 tệp)

| # | Đường dẫn | Nội dung | Vì sao gửi | Kiểm |
|---|---|---|---|---|
| 1 | `docs/stdlib/FINDINGS-v0.7.0.md` | **S-F1 (P0)** `sizeof` phụ thuộc thứ tự `import`, trường `Arena` = 0 byte; **S-F2 (P1)** `slice<T>` instantiate hỏng mangling (Win H6.2b, Linux `declare` trùng). Có kỳ vọng, thực tế, `file:dòng`, đề xuất, tiêu chí nghiệm thu | **Việc phải sửa** trong `ivyc` — bản chính | `std8_layout.py` 123/123 |
| 2 | `docs/stdlib/STD8-ABI.md` | Bố cục + calling convention đo thật của 8 kiểu `std/` + `rt.__vyn_file`; so STL; **quyết định bitcast/thunk/tên** từng kiểu; S11 mở | **Tài liệu quyết định** đi kèm finding | `std8_layout.py` 123/123 |
| 3 | `docs/FOR-DEV-TEAM.md` | Trang một cửa cho đội `ivyc` (mục **3d** mới: S-F1/S-F2 + kết luận 8 kiểu + lệnh đo) | Làm **mục lục** / điểm vào cho đội | `doc_for_dev.py` 3/3 |
| 4 | `docs/linux/FINDINGS-v0.7.0.md` | L-F1…L-F4 (Linux x86_64: A6 thiếu `byval`/`sret`, `U24` hỏng thật, `int64`→`l`, `~DB` không gọi `~DA`) + cross-ref S-F1/S-F2 | Bối cảnh Linux; L-F1/A6 là **gốc chung** của by-value với S-F1 | 3 cổng Linux (28/30, 20/21) |
| 5 | `theory/std8_layout.py` | Script tái lập 123 phép đo (2 nền, không cần WSL; phần C++ đối chứng chạy riêng); cờ `--expect bug` (mặc định) / `--expect fixed` (kỳ vọng đã-sửa S-F1) | Để đội đo lại sau khi sửa | **123/123** (bug); 117/123 (fixed trên 0.7.0) |
| 6 | `docs/REPLY-VYN-2026-12-25.md` | Trả lời 3 điểm đội Vyn: fixture tối giản + lệnh cho S-F1/S-F2/L-F1/L-F2/L-F4; chuỗi D0/D2/base dtor + IR/asm L-F4; chốt L-F3 giữ `l`/`m`; cờ `--expect fixed` | **Gửi kèm** (trả lời ngày 2026-12-25) | số trong đó tái lập được bằng các lệnh đi kèm |
| 7 | `docs/REPORT-VYN-2026-12-26.md` | **Báo cáo bàn giao cuối**: kết quả 5 cổng, trạng thái từng finding (S-F1, S-F2, L-F1/L-F2, L-F3, L-F4, S11, `rt.__vyn_file`, interop `hash_map`/`hash_set`), giới hạn đã biết, mục "để sau", commit + sha256 gói | **Gửi chốt bàn giao** trước khi Vyn chạy 0.7.1 | số đo lại 2026-12-26 khớp bảng §7; checksum §7 của báo cáo |

## 2. Tài liệu cũ đã sửa cho khớp 0.7.0 (gửi kèm khi đội cần đối chiếu)

| Đường dẫn | Đã sửa gì |
|---|---|
| `docs/stdlib/STRING-VEC-ABI.md` | Banner 0.7.0; bảng S1–S14 thêm cột **TT** (0.7.0); sửa câu sai `string_view` libstdc++ `{len@0, ptr@8}`; S11 ⚠️ mở |
| `docs/EXPECTED-ABI.md` | Banner 0.7.0: `optional`/`expected` Vyn `{hasValue@0, …}` ≠ C++ `{payload@0, tag}` ⇒ **không bitcast**; `vyn_optional` mẫu cũ sẽ đỏ trên 0.7.0 |
| `docs/stdlib/OWNERSHIP-ABI.md` | Banner 0.7.0: `unique_ptr<T>` 8 B chỉ khớp **layout**, không by-value (C++ hidden ref/`sret`, Vyn raw ptr/`%rax`) |
| `docs/LIBCXX-LAYOUT.md` | Lưu ý 0.7.0: kết luận "khớp từng byte" chỉ giữa hai thư viện C++ (và `string_view` chỉ khớp `sizeof`); không áp cho Vyn 0.7.0 |
| `docs/DESIGN-BACKLOG.md` | Cập nhật trạng thái 8 kiểu (`optional`/`expected`, `rt.__vyn_file`, `hash_map`/`hash_set`, thunk `string`/S11) |
| `docs/UNWRITTEN.md` | §4: `rt.__vyn_file` đã đo 8 B (chờ Olympia quyết export); `hash_map`/`hash_set` đã đo layout, vẫn không hứa interop |

> Hai tệp nội bộ đã cập nhật nhưng **không bắt buộc gửi**: `README.md`, `docs/NEXT-STEPS.md`.

## 3. Tài liệu nền (không đổi trong đợt này — gửi khi đội hỏi sâu)

| Đường dẫn | Dùng khi |
|---|---|
| `docs/HANDOFF-G2-G4.md` | Đặc tả bản vá G2/G4 (`byval`/`sret`/phân loại aggregate) — gốc của A2/A6 |
| `docs/HANDOFF-FREEZE.md` | Trạng thái bàn giao `ivyc` (việc đầu tiên, điều kiện mở lại) |
| `docs/HANDOFF-DROP-GLUE.md` | Chuỗi V (V1–V4) — copy ctor bị bỏ qua, drop glue thiếu đệ quy |
| `docs/ABI-MAP.md`, `docs/ABI-SYMBOLS.md`, `docs/ABI-VTABLE.md` | Bản đồ ABI, mangling, vtable (bản nháp để chốt) |
| `docs/stdlib/NONTRIVIAL-ELEM-ABI.md` | Vì sao `vector<T>` với `T` không trivial chưa qua biên được |
| `docs/windows/FINDINGS-v0.6.0.md` | F1–F12 trên 0.6.0 (nền lịch sử) |

## 4. Cổng đo / script tái lập (kèm khi gửi)

| Đường dẫn | Việc |
|---|---|
| `theory/std8_layout.py` | **Chính** — 8 kiểu `std/` + `rt.__vyn_file`, 123/123 (mặc định `--expect bug`); `--expect fixed` cho kỳ vọng đã-sửa S-F1 (0.7.0: 117/123) |
| `theory/abi_fixtures.py` | Chuỗi A Win64 (hôm nay `0/30`) |
| `theory/abi_fixtures_linux.py` | Chuỗi A Linux (hôm nay `0/30`, symbol 30/30) |
| `theory/abi_crosslink_linux.py` | Cross-link Vyn↔g++ trong WSL (hôm nay `28/30`) |
| `theory/abi_l2_linux.py` | L2 vtable/RTTI/thunk (hôm nay `20/21`, còn `dtor_base`) |
| `theory/doc_for_dev.py` | Kiểm `FOR-DEV-TEAM.md` không lạc hậu (3/3) |

Điều kiện chạy: đặt `IRIS_VYN` = đường dẫn **stage 1 build từ nguồn 0.7.0** (seed stage0 không
chứa O6a/O6b nên không dùng để đo 0.7.0); `IRIS_VYN_STD` nếu repo `std/` nằm chỗ khác; WSL
Debian cho các cổng Linux.

## 5. Không gửi (nội bộ Iris)

`README.md` · `docs/NEXT-STEPS.md` · `docs/DESIGN-BACKLOG.md` · `docs/UNWRITTEN.md` ·
`docs/READINESS.md` · `docs/VERIFY.md` · `verify.py` · `results_m1.json` · `results_m1.jsonl`
(nội bộ Iris / dữ liệu thô M1).

## 6. Copy nhanh — danh sách đường dẫn gửi ngay

```text
docs/stdlib/FINDINGS-v0.7.0.md
docs/stdlib/STD8-ABI.md
docs/FOR-DEV-TEAM.md
docs/linux/FINDINGS-v0.7.0.md
theory/std8_layout.py
docs/REPLY-VYN-2026-12-25.md
docs/REPORT-VYN-2026-12-26.md
```

Kèm khi gửi (tài liệu cũ đã sửa):

```text
docs/stdlib/STRING-VEC-ABI.md
docs/EXPECTED-ABI.md
docs/stdlib/OWNERSHIP-ABI.md
docs/LIBCXX-LAYOUT.md
docs/DESIGN-BACKLOG.md
docs/UNWRITTEN.md
```

## 7. Trạng thái kiểm trước khi gửi (2026-12-25; đo lại 2026-12-26 cho báo cáo bàn giao cuối)

| Kiểm | Kết quả |
|---|---|
| `python theory/std8_layout.py` | **123/123**, exit 0 (`--expect bug`, mặc định) |
| `python theory/std8_layout.py --expect fixed` | **117/123**, exit 1 — đỏ đúng 6 dòng `sf1:*` (`s_only`, `s_a`, `pre_arena` × 2 nền), chờ Vyn sửa S-F1 |
| `python theory/doc_for_dev.py` | **3/3**, exit 0 |
| `python verify.py` | **43/45** (0 FAIL, 5 INFO; 45 khẳng định chặn giữ nguyên) |
| Git | gói 0.7.0 = commit `78c1468` trên `main` (`origin/main`, đã push 2026-12-25); báo cáo bàn giao cuối `docs/REPORT-VYN-2026-12-26.md` ở commit kế tiếp (kèm sha256 trong báo cáo §7) |
| 5 cổng (đo lại 2026-12-26, stage 1 0.7.0) | `std8_layout.py` 123/123; `--expect fixed` 117/123 (6 dòng `sf1:*` đỏ); `abi_fixtures.py` 0/30; `abi_fixtures_linux.py` 0/30 (symbol 30/30); `abi_crosslink_linux.py` 28/30; `abi_l2_linux.py` 20/21 |

**Hai điều phải nói kèm khi gửi để không bị hiểu quá:**

1. **S-F1** là nguyên nhân đọc từ mã nguồn 0.7.0 (`hir_builder.vyn:505`, `:2247`, `:2287-2300`,
   `:2312`, `:2774-2788`, `:4688`) khớp với mọi phép đo, **chưa build bản vá để kiểm chứng**.
2. Asm của `slice` lấy từ **mirror `slicep<T>`** (cùng layout), vì chính `slice<int32>` hỏng (S-F2).

**Quyết định đã chốt (không cần đội Vyn trả lời, trừ khi muốn mở lại):** giữ nguyên tên hiện có
(tên không hứa bitcast); không bitcast `string`/`vector<T>`/`hash_map`/`hash_set`/`optional`/
`expected`/`unique_ptr<T>`; `slice<T>` ↔ `std::span<T>` by-value chỉ Linux; by-value aggregate
khác chờ G4/A6. **Còn chờ Olympia quyết:** S11 (một đặc tả + thunk), export `rt.__vyn_file`,
interop `hash_map`/`hash_set`.
