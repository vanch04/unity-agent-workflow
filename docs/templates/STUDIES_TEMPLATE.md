# Study Template: `<Asset / Building / Character Name>`

> Sao chép mẫu này sang `docs/studies/<slug>.md` cho mỗi công trình, bộ đạo cụ hoặc bộ nhân vật mới trước khi đưa vào `MainWorld`. Giữ rõ ranh giới giữa **dạng quan sát trực tiếp từ ảnh** và **kích thước suy diễn**.

## 1. Mục tiêu và tài liệu đầu vào

- **Tên tài sản:** `<AssetName>`
- **Loại Study:** `<Architecture | Character Collection | Hero Prop | Render Pass>`
- **Ảnh / bản vẽ gốc & góc nhìn cô lập:** `artifacts/references/<file>.png` (kèm ảnh ref riêng đã làm rõ/re-gen tại `artifacts/references/isolated/<slug>.png` nếu prop/nhà bị che khuất trong ảnh tổng)
- **Hạng Asset & Trần Triangle Budget (Mobile Android):** `<Hero Landmark | Medium Building | Small Structure | Prop>` — LOD0: `<= <N> tris` · LOD1: `<= <45%> tris` · LOD2: `<= <20%> tris` (xem [MOBILE_ASSET_STANDARDS.md](MOBILE_ASSET_STANDARDS.md))
- **Material / Trim Sheet dùng chung:** `<MAT_Arch_Trim / MAT_Prop_Atlas>` (Texel Density mục tiêu: `256–512 px/m`)
- **Catalog dữ liệu (nếu có):** `Assets/_Project/Data/<slug>-catalog.json` (hoặc `ScriptableObject`)
- **Builder ngoài `Assets/`:** `AgentScripts/Builders/Build<AssetName>.cs`
- **Study Scene độc lập:** `Assets/_Project/Scenes/Studies/<AssetName>Study.unity`
- **Prefab đầu ra:** `Assets/_Project/Prefabs/<Category>/<AssetName>.prefab`

## 2. Diễn giải kích thước (Observed vs. Inferred)

| Đại lượng | Giá trị trong Model (m) | Nguồn (Quan sát trực tiếp / Suy diễn) | Ghi chú xử lý sai khác |
| --- | --- | --- | --- |
| Chiều rộng tổng (X) | `0.00` | `<Observed / Inferred>` | `<Ghi rõ nếu nhãn bản vẽ không cộng khớp>` |
| Chiều sâu tổng (Z) | `0.00` | `<Observed / Inferred>` | |
| Cao độ nền / chân đế (Y) | `0.00` | `Observed` (feet/plinth at `Y = 0`) | |
| Cao độ diềm mái / đỉnh mái | `0.00 / 0.00` | `<Observed / Inferred>` | |
| Độ dốc mái / góc xoay | `0.0°` | `<Observed / Inferred>` | |
| Lưới cột chính | `0, ...` | `<Observed / Inferred>` | |

## 3. Phân rã bộ phận để dựng & lắp ghép (Part-by-Part Modular Decomposition)

Dựng từng mảnh sạch (không mặt ẩn, không Z-fighting, đúng lưới `1.0 m / 0.5 m`, Pivot chuẩn) rồi ghép thành **Assembly Prefab** (Nested Prefabs) để vừa tái sử dụng vừa bật/tắt cắt lớp trong Study Scene:

- `Foundation` — Chân đế, bậc tam cấp, bó vỉa kèm **skirt chôn đất `Y = -0.35 m .. -0.50 m`** để không hở chân trên Unity Terrain dốc (`Budget: ~10% tris`).
- `Frame` — Hệ cột, kèo, xà theo nhịp `2m / 3m / 4m` (`Budget: ~15% tris`).
- `ExternalWalls` — Các module tường thẳng / cửa sổ / cửa ra vào mở thật (`Budget: ~25% tris`; tắt khi bật *Wall Cutaway*).
- `Roof` — Silhouette mái cong, diềm mái, đầu hồi (giữ 3D cho viền mái; ngói giữa mái đẩy sang Normal Map / Trim Sheet, `Budget: ~35% tris`; tắt khi bật *Roof Cutaway*).
- `Interior & TrimProps` — Đạo cụ, khung cửa, đèn gắn qua Snap Sockets (`Budget: ~15% tris`).
- `Colliders` — Chỉ dùng **`BoxCollider` / `CapsuleCollider`** đơn giản hóa (tránh `MeshCollider` nặng cho Mobile).
- `PresentationIsland` — **Chỉ sinh khi `includePresentation = true`** trong Study Scene; tuyệt đối không có trong Prefab gắn vào `MainWorld`.

## 4. Vật liệu, LOD và Hợp đồng Render

- **Shader chuẩn:** `Universal Render Pipeline/Lit` hoặc Shader Graph thuộc `Assets/_Project/Shaders/` (tuyệt đối không dùng Built-in `Default-Diffuse` / `Standard`).
- **GUID Preservation:** Builder cập nhật Mesh `.asset` tại chỗ (`CopySerialized`) để mọi Prefab/Scene tham chiếu không bị mất liên kết khi rebuild.
- **LODGroup:** `LOD0` (chi tiết gần) → `LOD1` (giảm 40–60%) → `LOD2` / Culled.
- **Rendering Layer Masks:** Ghi rõ bitmask được gán cho từng nhóm con.

## 5. Đánh giá 6 trục thị giác (Study Review)

Chụp ảnh lưới 4 góc + cutaway + ảnh trung tính (`scripts/build_contact_sheet.py`) vào `artifacts/qa-runs/<slug>-study/` và kiểm riêng 6 trục:

| Trục | Trạng thái | Ghi chú cụ thể / Sai lệch còn lại |
| --- | --- | --- |
| 1. Massing & footprint | `[ ]` | |
| 2. Roof character / Silhouette | `[ ]` | |
| 3. Facade rhythm / Proportions | `[ ]` | |
| 4. Material identity & wear | `[ ]` | |
| 5. Grounding & shadows | `[ ]` | |
| 6. Function & circulation | `[ ]` | |

## 6. Hợp đồng tích hợp vào `MainWorld` (chỉ điền khi được phép tích hợp)

- **Vùng nhận (Additive Scene):** `Assets/_Project/Scenes/Regions/<Region>.unity`
- **Chế độ build:** `includePresentation = false`
- **Placement Transform (đặt ngoài Prefab):**
  - World Position / Anchor (`CoordBridge` nếu chuyển từ Right-Handed): `(x, y, z)`
  - Rotation (Yaw): `0.0°`
  - Scale: `(1, 1, 1)` *(nếu dùng non-uniform scale để khớp bố cục ảnh, ghi rõ lý do)*
- **Kiểm tra lân cận sau khi gắn:** Cây cối/rễ không đâm tường, lối đi & cửa thông thoáng, bóng đổ đúng hướng, NPC anchor xung quanh không bị cản.
