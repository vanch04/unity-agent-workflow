# Báo cáo Chẩn đoán Tính Ổn Định & Đề xuất Chuẩn hóa Khâu Gen 3D (`unity-agent-workflow`)

- **Ngày lập:** 2026-12-30
- **Phạm vi kiểm tra:** Portable Kit `unity-agent-workflow` (`v4.7/v4.8`, 18 skills, `u3d_blender_lib`, `qa_precheck.py`, `roles.json`) và dữ liệu chạy thực tế trên sample `jx3d-birp-sample` (`ngu-doc` & `ngu-doc-v48`).
- **Mục tiêu:** Giải quyết dứt điểm tình trạng **mỗi lần chạy ra một kết quả/chất lượng khác nhau ("quay gacha")**, chuyển quy trình gen 3D từ phụ thuộc ngẫu hứng của LLM sang **định nghĩa khách quan, đo đếm được và lặp lại ổn định**.

## 1. Bối cảnh & Thực trạng sau đợt nâng cấp Parallel DAG

Đợt sửa hạ tầng vừa qua đã khắc phục thành công các lỗi hệ thống lớn (khôi phục `effort: xhigh`/`high` cho `blender-asset`, nâng `qa-blender-asset` lên `high`, bỏ bug giáng effort sau Image Handshake, chia thread CPU `U3D_BLENDER_THREADS`, chặn contact sheet mờ ở `qa_precheck.py`, nới luật Creative Latitude `<= 8–10%`, thêm `bake_selected_to_active_pbr`).

Tuy nhiên, kết quả chạy thực tế trên `ngu-doc-v48` cho thấy **độ biến thiên giữa các lượt chạy vẫn rất cao**:
- `step-04a1-hero-main-hall` PASS ở `attempt-02` (`1.490` dòng code), trong khi `step-04e1-sculpt-ice-toad-grotto` phình lên **`2.957` dòng code** và fail QA 3 lần liên tiếp với các lỗi đảo chiều nhau (`attempt-01`: cóc bị *đất sét mờ chấm bi* → `attempt-03`: sửa xong lại thành *nhựa trơn bóng lộn + nhũ băng bay lơ lửng*).
- Kết luận cốt lõi: **Bộ skill không thiếu về số lượng (đã có 18 skill chạm trần ~4,5 KB/file), mà thiếu tính khách quan và thiếu công thức code chuẩn hóa.**

## 2. Năm Vấn đề Gốc đã kiểm chứng

### Vấn đề 1 — Quá nhiều luật cấm trừu tượng (WHAT), thiếu khối dựng sẵn bằng code (HOW)
- Mỗi lượt `blender-asset` phải nạp 4 skill + 2 lesson + `AGENTS.md` + `art-direction.md`, phần lớn là danh sách điều cấm.
- Trong khi đó, `u3d_blender_lib/arch_primitives.py` mới chỉ phủ các khối kiến trúc cơ bản (`PartBuilder`, mái, tường, ống). Toàn bộ phần tạo hình khó (tượng organic, đầu rồng, vách đá karst, nhũ băng, lan can chạm khắc) không có module dựng sẵn → LLM phải tự viết mới 1.500–3.000 dòng `bmesh`/math từ con số 0 mỗi lần chạy.
- File code càng dài (`> 1.200` dòng), xác suất sửa lỗi A làm vỡ bộ phận B (hiệu ứng domino) càng cao.

### Vấn đề 2 — Tiêu chí chia tách Asset mang tính cảm tính
- Các skill hiện tại dùng từ ngữ chủ quan như *"tách tượng organic phức tạp"*, *"focal point tinh xảo"*.
- Vì không có định nghĩa khách quan và ngưỡng định lượng, ở mỗi lượt chạy `map-director` và Builder lại tách/gộp theo một kiểu khác nhau (ví dụ `step-04e1` vẫn gộp chung vách hang karst + cầu thang + lan can + 4 đầu rồng + thác nước + tượng Cóc Băng vào 1 file duy nhất).

### Vấn đề 3 — Đứt gãy quy trình Texture ("nói một đằng, chạy một nẻo")
- `u3d-material-textures/SKILL.md` yêu cầu dùng raw texture plates + `image_to_pbr.py`, cấm dùng procedural noise thay thế.
- Kiểm tra thực tế 14 script Blender gần nhất trong `jx3d-birp-sample/AgentBuilders/Blender/`: **12/14 script vẫn tự viết `PIL`/`numpy` vẽ texture procedural từ đầu** rồi đem bake.
- Vì mỗi lượt chạy LLM tự bịa một công thức `PIL`/`numpy` khác nhau, màu sắc, độ nhám (roughness) và chất liệu bề mặt thay đổi hoàn toàn giữa các lần chạy.

### Vấn đề 4 — Thiếu "Mẫu neo kỹ thuật" (Golden Reference Scripts)
- `scripts/blender/blender_asset_template.py` hiện chỉ là ví dụ ghép 1 bệ + 1 trụ + 1 khối cầu (~30 dòng `build_lod0_parts`).
- Không có script mẫu chuẩn cho **Hero Kiến trúc đa tầng** và **Hero Điêu khắc Organic** (`High-Poly → Retopo → bake_selected_to_active_pbr`), nên mỗi lượt chạy agent tự chọn một trường phái code khác nhau (trong 14 script quét được: 9 script cũ bỏ qua `build_and_export_lods`, chỉ 2 script mới dùng `subsurf/remesh`).

### Vấn đề 5 — Đi thẳng từ Ảnh 2D sang Code Blender mà không khóa Blueprint số liệu
- Luồng hiện tại nhảy thẳng từ ảnh turnaround 2D sang viết ~2.000 dòng Python. Khi chạy lại hoặc chạy giữa các asset cùng map, agent tự ước lượng lại toàn bộ kích thước, vị trí bộ phận và cách gán vật liệu → thiếu tính nhất quán.

## 3. Bộ Giải pháp Đề xuất (Khách quan, Đo đếm được, Dễ thực thi)

### Giải pháp 1 — Hệ Phân loại 4 Họ Hình Học + 4 Ngưỡng Tách Định Lượng (Ưu tiên P0)
Thay toàn bộ tính từ cảm tính trong `u3d-scene-director`, `u3d-ref-blueprint` và `u3d-mesh-architecture` bằng **bảng phân loại khách quan** mà mọi agent đọc vào đều ra đúng 1 quyết định giống nhau:

| Mã Họ (Archetype) | Dấu hiệu nhận diện khách quan | Công thức dựng bắt buộc |
| :--- | :--- | :--- |
| **`ARCH_SHELL`** | Kết cấu cứng có mặt phẳng, trục đối xứng, tầng bậc (nền, cột, tường, mái, cầu thang, bệ). | `PartBuilder` (`arch_primitives.py`) + Shared PBR Plates. |
| **`ORGANIC_SCULPT`** | Hình khối sinh học/điêu khắc cong hữu cơ (tượng thú/thần, đầu rồng, sọ/sừng lớn, phù điêu). | High-Poly Sculpt/Subsurf → `retopo_highpoly_to_lowpoly` → `bake_selected_to_active_pbr`. |
| **`NATURAL_MASS`** | Địa chất/tự nhiên phi đối xứng hoặc hiệu ứng bề mặt riêng (vách hang karst, tảng đá, nhũ băng, thác/hồ). | Displaced/layered rock-ice mesh hoặc water/transparent mesh tách riêng. |
| **`REPEATABLE_PART`** | Bất kỳ bộ phận nào lặp lại `>= 2` lần (4 đầu rồng, dãy lan can chạm khắc, cụm nhũ băng, đèn, cờ). | Dựng **1 mẫu gốc duy nhất** (1 FBX prefab), nhân bản bằng JSON trong Unity. |

**4 Ngưỡng Tách Bắt Buộc (Split Triggers — chạm bất kỳ 1 điều kiện nào là phải tách Nested Sub-Asset):**
1. **`Archetype Mixing`:** Công trình chứa `>= 2` họ hình học khác nhau → tách riêng từng họ thành file `.py` / `.fbx` độc lập (không viết chung `ARCH_SHELL` với `ORGANIC_SCULPT`).
2. **`Repeat >= 2`:** Chi tiết lặp từ `2` lần trở lên → tách thành `REPEATABLE_PART`, dựng 1 lần rồi instance trong Unity (tuyệt đối không copy-paste vòng lặp nhân bản trong Blender).
3. **`Shader Split`:** Bộ phận dùng shader đặc biệt (nước/băng bán trong suốt, lá alpha cutout, phát sáng mạnh) → tách khỏi khối opaque để không làm hỏng bake PBR và LOD.
4. **`Hard Ceiling`:** Mục tiêu mỗi script Blender **`<= 800–1.000` dòng code**, tối đa **`1` `ORGANIC_SCULPT` / file**, và mỗi sub-asset **`<= 6.000` tris LOD0**. Vượt ngưỡng phải tách tiếp trước khi code.

**Minh họa áp dụng trên `step-04e1` (Hang Cóc Băng):**
- `PF_ND_IceGrotto_Base` (`ARCH_SHELL` + nền hang `NATURAL_MASS`): vách hang, bệ, cầu thang (~600 dòng).
- `PF_ND_GiantIceToad` (`ORGANIC_SCULPT`): duy nhất tượng Cóc Băng High-Poly → Retopo → Bake (~500 dòng).
- `PF_ND_IceGrotto_Repeats` (`REPEATABLE_PART` + `Shader Split`): 1 đầu rồng, 1 đoạn lan can chạm khắc, 1 cụm nhũ băng, 1 tấm thác nước (~400 dòng) → lắp ghép & nhân bản trong Unity.

### Giải pháp 2 — Kho Shared PBR Material Plates cố định theo Map (Ưu tiên P0)
- Trước khi chạy nhánh `step-04*`, tạo 1 bước chuẩn hóa vật liệu cấp map (hoặc dùng kho chung `Assets/_AI_Generated/Maps/<mapId>/Materials/SharedPlates/`): sinh sẵn 5–8 bộ `_D/_N/_M` chuẩn (đá rêu, gỗ tối, mái rơm, băng ngọc, đồng cổ...) qua `image_to_pbr.py` và lưu danh mục `material-library.json`.
- **Cấm Builder tự viết `PIL`/`numpy` vẽ texture** cho vật liệu đã có trong `material-library.json`. Điều này triệt tiêu hoàn toàn hiện tượng nhảy màu/nhảy roughness giữa các lần chạy.

### Giải pháp 3 — 2 Golden Reference Scripts + Module `organic_primitives.py` (Ưu tiên P1)
- Bổ sung vào `scripts/blender/`:
  1. `golden_arch_hero.py`: Mẫu chuẩn đầy đủ cho `ARCH_SHELL` (nhiều sub-mesh semantic, gắn Shared PBR Plates, gọi `build_and_export_lods` + `render_turnaround_and_lods`).
  2. `golden_organic_sculpt.py`: Mẫu chuẩn đầy đủ cho `ORGANIC_SCULPT` (dựng khối giải phẫu mượt → High-Poly detail → `retopo_highpoly_to_lowpoly` → `bake_selected_to_active_pbr` → LOD).
  3. `u3d_blender_lib/organic_primitives.py`: Các hàm dựng hình tái sử dụng cho khối organic (lathe/loft cơ thể mượt, vách đá karst phân tầng, cụm nhũ băng tự nhiên, lan can/trụ chạm khắc theo profile).
- Trỏ trực tiếp từ `u3d-mesh-architecture/SKILL.md` vào 2 mẫu này để mọi lượt chạy dùng chung 1 khung code.

### Giải pháp 4 — Khóa Component Blueprint JSON trước khi code Blender (Ưu tiên P2)
- Bổ sung 1 file nhỏ `<asset>-blueprint.json` (20–40 dòng) được chốt trước khi sinh script Blender, ghi rõ: danh sách sub-asset (kèm `archetype`), kích thước tổng `W×H×D`, danh sách `materialId` lấy từ `material-library.json`, và tọa độ socket lắp ráp trong Unity.
- Khi cần retry QA, Builder chỉ sửa đúng sub-asset/sub-mesh bị lỗi theo `blueprint.json` mà không làm trôi kích thước hay đổi phong cách các phần đã đạt.

### Giải pháp 5 — Kiểm định 0-Token cho Tính Nhất Quán trong `qa_precheck.py` (Ưu tiên P2)
- Bổ sung các kiểm tra nhẹ (0 token) sau bước dựng Blender:
  - Cảnh báo nếu script vượt trần kích thước (`> 1.200` dòng) hoặc trộn nhiều họ hình học chưa tách.
  - Cảnh báo nếu script dùng `PIL`/`ImageDraw` tự vẽ texture trong khi map đã khai báo `material-library.json`.

## 4. Lộ trình Triển khai Đề xuất

| Giai đoạn | Hạng mục triển khai | File tác động chính | Hiệu quả kỳ vọng |
| :--- | :--- | :--- | :--- |
| **Phase 1 (Ngay)** | Đưa bảng **4 Họ Hình Học + 4 Ngưỡng Tách** vào bộ skill & template; lập **Shared PBR Plates** cho map đang chạy. | `u3d-scene-director`, `u3d-ref-blueprint`, `u3d-mesh-architecture`, `material-library.json` | Giảm mạnh biến thiên cấu trúc & màu/chất liệu; triệt tiêu file >2.000 dòng. |
| **Phase 2 (Ngắn hạn)** | Thêm `golden_arch_hero.py`, `golden_organic_sculpt.py` và `u3d_blender_lib/organic_primitives.py`. | `scripts/blender/*`, `scripts/tool-registry.json` | Mọi lượt chạy đi chung 1 khuôn code Blender; tượng organic hết bị thô/nhựa. |
| **Phase 3 (Hoàn thiện)** | Chuẩn hóa `<asset>-blueprint.json` và thêm check 0-token trong `qa_precheck.py`. | `qa_precheck.py`, `docs/templates/` | Lượt retry chỉ sửa cục bộ, không phá phần đã pass. |
