# Báo cáo bàn giao cuối — đợt `std/` 0.7.0 (gửi đội Vyn)

> **Từ:** Iris · **Ngày:** 2026-12-26 · **Đáp:** thông báo mở nhánh 0.7.1 (2026-12-26)
> **Đích đo của gói:** tag `0.7.0` = `3cb3c78`; stage 1 `vyn 0.7.0 (106d8d24d9d1)`.
> **Gói bàn giao 0.7.0:** commit `78c1468` trên `main` (`origin/main`, đã push 2026-12-25) —
> sha256 các tệp ở §7. Báo cáo này được thêm sau `78c1468` (không đổi tệp nào của gói ngoài
> cập nhật `docs/SEND-TO-VYN.md`).
> **Từ báo cáo này Iris không mở finding/issue mới.** Mọi ý tưởng mới ghi ở §6 "Để sau".

## 0. Trạng thái nhánh 0.7.1 mà Iris thấy (2026-12-26)

- Bản local `D:\project\Ivy\ivyc`, nhánh `0.7.1` = `14f7020` (từ `main` `c2914b2`; `origin/main`
  trên GitHub lúc kiểm vẫn là `c2914b2`; tag `0.7.0` = `3cb3c78` giữ nguyên).
- `git diff --stat 0.7.0..0.7.1`: mã biên dịch **chỉ** đổi `selfhost/mir/mir_builder.vyn` (I3b,
  issue 0002 / C1 trong `unsafe`: `493eac2`, `4f45937`, `14f7020`), cùng corpus
  `o3_move_c1_rejected.vyn` + golden + docs. `selfhost/hir`, `selfhost/codegen` và `std/`
  **không đổi**.
- ⇒ Tại commit `14f7020`, 0.7.1 chưa có bản sửa nào cho S-F1, S-F2, L-F1/L-F2, L-F4. Năm cổng
  ở §1 đo trên 0.7.0 vẫn áp dụng nguyên trạng cho 0.7.1 `14f7020`; khi đội có stage 1 0.7.1
  kèm bản sửa, Iris chạy lại đủ 5 cổng và đối chiếu.

## 1. Kết quả 5 cổng ABI/layout đã thống nhất (đo lại 2026-12-26, stage 1 0.7.0)

Môi trường: Win64 + Linux x64 (`--platform linux-x64`), clang++ 21.1.6, g++ 12.2 (WSL Debian 12),
`IRIS_VYN` = stage 1 build từ tag 0.7.0.

| # | Cổng (lệnh) | Kết quả 0.7.0 | exit | Chi tiết |
|---|---|---|---|---|
| 1 | `python theory/std8_layout.py` (`--expect bug`, mặc định) | **123/123** | 0 | 8 kiểu `std/` + `rt.__vyn_file`, 2 nền — mốc bug hiện tại |
| 1' | `python theory/std8_layout.py --expect fixed` | **117/123** | 1 | đỏ đúng 6 dòng `sf1:*`: `sf1:win:string-only`, `sf1:win:string-then-arena`, `sf1:win:arena-field`, `sf1:linux:string-only`, `sf1:linux:string-then-arena`, `sf1:linux:arena-field` (đo 24/24/8, mong 32/32/16) — tiêu chí S-F1: phải thành **123/123** sau khi sửa |
| 2 | `python theory/abi_fixtures.py` | **0/30** | 1 | Win64: A1/A2 chưa đóng (symbol/tham số/trả về); không thuộc phạm vi sửa đợt này |
| 3 | `python theory/abi_fixtures_linux.py` | **0/30** | 1 | symbol Itanium **30/30 OK**; chữ ký IR struct by-value sai (L-F1) |
| 4 | `python theory/abi_crosslink_linux.py` | **28/30** | 1 | 13/15 hình dạng OK; chỉ `U24` SAI (`take_U24` trả rác, `make_U24.a` = 0 thay vì 7) (L-F2) |
| 5 | `python theory/abi_l2_linux.py` | **20/21** | 1 | chỉ `dtor_base` SAI (`x` giữ 1, không thành 9); `dtor_slot`/`dtor_d0` OK; 9/9 lời gọi ảo OK; `_ZTV`/`_ZTI`/`_ZTS`/thunk OK (L-F4) |

## 2. Trạng thái từng finding / mục

| Mục | Mức | Kết quả 0.7.0 (đo được) | Chốt cho 0.7.1 |
|---|---|---|---|
| **S-F1** — `sizeof` phụ thuộc thứ tự `import`; trường `Arena` = 0 B | P0 | `sf1:*` = 24/32/24/32/8/16 (đúng: 32/32/32/32/16/16) cả 2 nền; `--expect fixed` 117/123. Nguyên nhân `selfhost/hir/hir_builder.vyn:505` (`ssize_[li] = 0`), `:2774-2788`, `:4640`/`:4688`; đội đã xác nhận tĩnh; **chưa vá thử** | **Sửa trong 0.7.1** (ưu tiên 1). Nghiệm thu: `std8_layout.py --expect fixed` → 123/123; `--expect bug` vẫn 123/123 |
| **S-F2** — `slice<T>`: Win64 lỗi H6.2b; Linux `declare` trùng | P1 | Win: exit 1 `type mangling is out of scope for H6.2b` (`emitter.vyn:4464`), IR một phần không `define`; Linux: exit 0 nhưng `declare` trùng `_ZN5sliceIiE10Ev` ×2, `_ZN5sliceIiE10E2[]` ×2 → clang lỗi `invalid redefinition of function` | **Sửa trong 0.7.1** (sau 3 mục P0). Nghiệm thu: Win `--llvm` exit 0 + có `define`; Linux không `declare` trùng + clang biên dịch được; `slice<int32>` cho asm trực tiếp (bỏ cần mirror `slicep`) |
| **L-F1** — IR struct by-value thiếu `byval`/`sret`/`coerce`/`inalloca` | P0 | `abi_fixtures_linux.py` 0/30 (symbol 30/30); mọi `%struct.*` phát trần | **Sửa trong 0.7.1** cùng L-F2. Nghiệm thu: `abi_fixtures_linux.py` 30/30 |
| **L-F2** — `U24` (24 B) hỏng thật khi link + gọi g++ | P0 | `abi_crosslink_linux.py` 28/30; chỉ `U24` SAI | **Sửa trong 0.7.1** cùng L-F1. Nghiệm thu: `abi_crosslink_linux.py` 30/30, giữ 13/15 hình dạng còn lại |
| **L-F4** — D2 của lớp dẫn xuất không gọi dtor base | P0 | `_ZN2DBD2Ev` chỉ store `y = 8`, `ret void` — không `call _ZN2DAD2Ev`; `abi_l2_linux.py` 20/21 (`dtor_base` SAI got=0 want=1); D0 và slot D2/D1 đúng | **Sửa trong 0.7.1** (cùng đợt hoặc ngay sau L-F1+L-F2). Nghiệm thu: `abi_l2_linux.py` 21/21, giữ 19 kiểm còn lại. Ghi chú phụ vptr store trong D2: để sau, không phải cổng |
| **L-F3** — mangle `int64`/`uint64` | P2 | `int64`→`l`, `uint64`→`m` (`emitter.vyn:3307-3317`), khớp `docs/linux/TYPE-MAP.md` §2.1 | **Đã chốt (đóng): giữ `l`/`m`**, không đổi sang `x`/`y`; C++ khai `long long` sẽ link fail — hành vi mong muốn. Không sửa mã |
| **S11** — "một đặc tả + thunk" cho `string` vs thực tế 0.7.0 | — | `string` 32 B `{ptr,len,cap,Arena}` không SSO ≠ STL (MSVC/libstdc++ 32 có SSO, libc++ 24) ⇒ không bitcast | **Để sau** — quyết định của dự án/Olympia; không nằm trong 0.7.1 |
| **`rt.__vyn_file`** | — | 8/8 B `{i64@0}` = `FILE*`, `std/rt.vyn:503`, không export; `open_read/close/read` nhận `i64` | **Để sau** — chờ Olympia quyết có export/ABI biên hay không; Iris giữ nguyên, không bitcast/thunk |
| **Interop `hash_map`/`hash_set`** | — | `hash_map<K,V>` 48/8 `{keys,vals,states,cap,count,Arena}`; `hash_set<T>` 40/8 `{keys,states,cap,count,Arena}`; tên riêng | **Để sau** — chính sách thuộc Olympia; giữ tên riêng, **không hứa interop** |

**Phạm vi đề nghị cho 0.7.1 (chốt):** S-F1 → L-F1/L-F2 → L-F4 → S-F2. L-F3 đóng. S11,
`rt.__vyn_file`, interop `hash_map`/`hash_set` chuyển "để sau" (Olympia).

## 3. Những gì đã xác nhận (hai phía)

- **Đội Vyn xác nhận tĩnh (2026-12-25):** S-F1 (`hir_builder.vyn:505`, `:2774-2788`, `:4640`/`:4688`);
  S-F2 (`emitter.vyn:4464`, `vt_emit_spec_value :4455-4462`); L-F1/L-F2 (không có `byval`/`sret`/
  `coerce`/`inalloca` trong `selfhost/**/*.vyn`); L-F3 (`emitter.vyn:3307-3317`); L-F4
  (`vt_it_emit_d0` `emitter.vyn:10419-10457`).
- **Iris đo thật (stage 1 0.7.0):** bảng §1; chuỗi D0/D2/base dtor kèm IR/asm nguyên văn trong
  `docs/REPLY-VYN-2026-12-25.md` §2.5.
- **Quyết định đã chốt (2026-12-25, không cần trả lời):** giữ tên hiện có (tên không hứa bitcast);
  không bitcast `string`/`vector<T>`/`hash_map`/`hash_set`/`optional`/`expected`/`unique_ptr<T>`;
  `slice<T>` ↔ `std::span<T>` by-value chỉ Linux; by-value aggregate khác chờ G4/A6; L-F3 giữ
  `int64`→`l`, `uint64`→`m`.

## 4. Giới hạn đã biết

1. **S-F1** chưa được vá thử — nguyên nhân đọc từ mã 0.7.0 khớp mọi phép đo; nghiệm thu thực sự là
   `--expect fixed` 123/123 sau khi sửa.
2. Asm của `slice` trong `STD8-ABI.md` lấy từ mirror `slicep<T>` (cùng layout `{ptr,len}`) vì
   `slice<int32>` hỏng (S-F2).
3. `theory/std8_layout.py` không chạy lại phần C++ đối chứng (chạy riêng); script chỉ đọc IR của
   Vyn cho 2 nền.
4. `sf2:*` chưa có chế độ `fixed` trong `--expect` (cờ hiện chỉ đổi `sf1:*`); Iris bổ sung khi
   S-F2 được sửa — nghiệm thu S-F2 hiện theo tiêu chí văn bản ở §2.
5. Các cổng Linux (số 3–5) cần WSL + g++ (12.2, Debian 12); `abi_l2_linux.py` link `-no-pie` vì
   Vyn phát relocation `R_X86_64_32S` cho `_ZTV`.
6. `abi_fixtures.py` (Win64) hiện 0/30 (A1/A2 chưa đóng) — không nằm trong phạm vi đợt này; giữ
   làm cổng chặn hồi quy.
7. `abi_fixtures_linux.py` 0/30 là **chữ ký IR**; symbol Itanium đạt 30/30.
8. Mọi số ở §1 đo bằng stage 1 build từ tag 0.7.0 (`vyn 0.7.0 (106d8d24d9d1)`); seed
   `vyn-stage0.exe` không chứa O6a/O6b nên không dùng.
9. Ghi chú phụ L-F4 (không có cổng riêng): IR C++ còn store vptr về vtable lớp hiện tại trong D2
   (`_ZTV2DB` trong `_ZN2DBD2Ev`, `_ZTV2DA` trong `_ZN2DAD2Ev`); IR Vyn hiện không có store vptr
   nào trong dtor — không ảnh hưởng `dtor_base` nhưng sẽ lộ nếu thân dtor/base gọi hàm ảo.
10. S11, `rt.__vyn_file`, interop `hash_map`/`hash_set` là **quyết định chính sách** (Olympia),
    không phải lỗi biên dịch; không nằm trong 0.7.1.

## 5. Xác nhận trạng thái (Iris)

- Không còn finding nào đang mở thuộc phần `ivyc` phải sửa trong phạm vi Iris: S-F1, S-F2, L-F1,
  L-F2, L-F4 → **sửa trong 0.7.1**; L-F3 → **đã chốt, đóng**; S11, `rt.__vyn_file`, interop
  `hash_map`/`hash_set` → **để sau** (Olympia).
- **Không mở finding/issue mới sau báo cáo này.**
- Iris không sửa mã Vyn; mọi tệp của Iris chỉ nằm trong `D:\project\vyn-iris` (gói `78c1468` +
  báo cáo này).

## 6. "Để sau" (không mở finding mới trong đợt này)

1. S11 — bố cục cũ "một đặc tả + thunk" cho `string` mâu thuẫn `string` 32 B `{ptr,len,cap,Arena}`
   không SSO (Olympia quyết).
2. Export `rt.__vyn_file` ra biên (Olympia quyết) — layout đã đo 8/8 `{i64@0}`.
3. Interop `hash_map`/`hash_set` với `std::unordered_*` (Olympia quyết) — giữ tên riêng, không hứa.
4. L-F4 phụ: store vptr trong thân D2 + dtor field ngược thứ tự + base ảo (D3) — chỉ làm khi cần,
   không có cổng hiện tại.
5. By-value aggregate ngoài `slice` (G4/A6) — chờ đợt sau; `abi_fixtures.py` Win64 0/30 (A1/A2)
   vẫn là cổng chặn hồi quy.
6. `sf2:*` chế độ `fixed` trong `theory/std8_layout.py` — bổ sung cùng lúc sửa S-F2.
7. Các ý tưởng mới khác: xem `docs/DESIGN-BACKLOG.md` (không phải finding của đợt này).

## 7. Gói bàn giao — commit & checksum

- **Gói 0.7.0 (đối chiếu):** commit `78c1468` (2026-12-25) trên `main` = `origin/main`
  (https://github.com/vynlang/Iris/commit/78c1468). Không tệp nào của gói đổi sau commit đó.
- **Checksum SHA-256 của nội dung blob trong git** (`git show 78c1468:<tệp>`, mọi tệp LF — 0 CRLF):
  dùng để đối chiếu bất kể CRLF/LF khi checkout. Trong working tree Windows (`core.autocrlf=true`),
  hai tệp cũ `docs/FOR-DEV-TEAM.md` và `theory/doc_for_dev.py` đang ở dạng CRLF nên hash tệp
  trực tiếp khác; hãy chuẩn hoá CRLF→LF trước (hoặc dùng `git show 78c1468:<tệp>`).

| Tệp | SHA-256 |
|---|---|
| `docs/stdlib/FINDINGS-v0.7.0.md` | `4359fcc785fba3bfa5f3dd6e6fcfaa890492297e78d186bc8d5af6451e9c6718` |
| `docs/stdlib/STD8-ABI.md` | `332afc5b4daea228a345153caa46e0101a3e96d4a2b10a79876a29720f84bf48` |
| `docs/FOR-DEV-TEAM.md` | `1acf4d19c0dcbf7efc710db2890961912c425e398f8d31556bcdedea4385945f` |
| `docs/linux/FINDINGS-v0.7.0.md` | `03d16c2616aa78888cb7476d3b07d71951adf30081aeb668873356e0241965a7` |
| `docs/REPLY-VYN-2026-12-25.md` | `06be96a0134f972431d37ef5fdda6cd18b67dd7b86cafc6a1493425cc5124b54` |
| `theory/std8_layout.py` | `bbbbd5ec50d94aad6e3c3b3c5bd9d917afb8713a2e4b425c8172566a00b1d157` |
| `theory/abi_fixtures.py` | `351197bce3b8269eda3f2788716d6f062a37680e216a6b6a1f60e34614f63d5d` |
| `theory/abi_fixtures_linux.py` | `b30b629129c10029f1e56e8212443dd37ad7eb4ec59eb8aabc239bade914fd1a` |
| `theory/abi_crosslink_linux.py` | `9e4cbdea8e3bfe6744eba467e5c92288a7bda433f43b178de5b2df5d0ba13e72` |
| `theory/abi_l2_linux.py` | `6294c9bdd2272c8bace6daf00042c4330ffe39a70dfb24dce1a60b82106e6872` |
| `theory/doc_for_dev.py` | `98958996d30635f1710b45698a9c0f44ce63861555b65751e1fe4e827dcb998a` |

- Báo cáo này (`docs/REPORT-VYN-2026-12-26.md`) nằm trong commit kế tiếp trên `main` sau
  `78c1468`; khi gửi, Iris kèm hash commit đó trong tin nhắn.
- Cách đối chiếu nhanh: `git show 78c1468:<tệp> | sha256sum` (Git Bash/WSL) — hoặc
  `Get-FileHash -Algorithm SHA256 <tệp>` sau khi chuẩn hoá CRLF→LF nếu working tree là CRLF.