# Study Template: `<Asset / Building / Character Name>`

> Sao chép mẫu này sang `docs/studies/<slug>.md` cho mỗi công trình, bộ đạo cụ hoặc bộ nhân vật mới trước khi đưa vào `MainWorld`. Giữ rõ ranh giới giữa **dạng quan sát trực tiếp từ ảnh** và **kích thước suy diễn**.

## 1. Mục tiêu và tài liệu đầu vào

- **Tên tài sản:** `<AssetName>`
- **Loại Study:** `<Architecture | Character Collection | Hero Prop | Render Pass>`
- **Ảnh / bản vẽ gốc & góc nhìn cô lập:** `artifacts/references/<file>.png` + Turnaround (`artifacts/references/isolated/<slug>-turnaround*.png` — **bắt buộc đủ 5 góc Template 2A + 2B** gồm `Front + 1.70 m | Rear | Side` & `90° Top-Down Roof Plan | Front/Rear 3/4` nếu là công trình đa mái / mặt sau khác mặt trước!)
- **Hạng Asset & Trần Triangle Budget (Mobile Android):** `<Hero Landmark | Medium Building | Small Structure | Prop>` — LOD0: `<= <N> tris` (mục tiêu dùng `50–85%` vào chi tiết 3D thật) · LOD1: `<= <45%> tris` · LOD2: `<= <20%> tris` (xem [MOBILE_ASSET_STANDARDS.md](../MOBILE_ASSET_STANDARDS.md))
- **Material / Trim Sheet dùng chung:** `Assets/_AI_Generated/<Map>/Materials/` (bắt buộc trích xuất qua `<kit>/scripts/python/image_to_pbr.py --weathering`, Texel Density `256–512 px/m`)
- **Catalog / Contour dữ liệu:** `Assets/Data/Contours/<Map>/*.json`
- **Builder ngoài `Assets/`:** `AgentBuilders/Build<AssetName>.cs`
- **Study Scene độc lập:** `Assets/Scenes/Studies/<AssetName>_Study.unity`
- **Prefab đầu ra:** `Assets/_AI_Generated/<Map>/Prefabs/<Category>/<AssetName>.prefab`

## 2. Khóa kích thước bằng Thước Pixel (Pixel-Ruler Lock) & Sơ đồ Giao Mái (Roof Topology Plan)

> **Cấm ước lượng bằng mắt!** Đo trực tiếp tọa độ pixel từ `Front`, `Side`, `Rear` và `90° Top-Down Roof Plan` quy đổi theo thước `1.70 m` / chiều rộng footprint, ghi rõ mục tiêu `H/W` (`sai số <= 5%`).

| Đại lượng | Giá trị trong Model (m) | Nguồn (Pixel-Ruler / Suy diễn) | Ghi chú xử lý sai khác |
| --- | --- | --- | --- |
| Chiều rộng tổng / chiều sâu (X × Z) | `0.00 × 0.00` | `<Observed / Pixel-Ruler>` | `Tỷ lệ H/W mục tiêu (Front / Side)` |
| Cao độ bệ nền / bậc cấp (`Y = 0 -> Y_deck`) | `0.00` | `Pixel-Ruler` (`Y = 0` tiếp đất) | `Váy chôn đất -0.35..-0.50 m dưới Y=0` |
| Cao độ thân tường / diềm rèm (`Y`) | `0.00 -> 0.00` | `Pixel-Ruler` | `Số gian Front / Side / Rear` |
| Cao độ mái dưới / mái trên / đỉnh trang trí | `0.00 / 0.00 / 0.00` | `Pixel-Ruler` | |
| Lưới nhịp cột chính | `0, ...` | `Observed` | |

### Sơ đồ Topology Khối Mái & Giao Tuyến (Bắt buộc cho nhà đa mái!)

| Khối Mái | Kiểu mái (`Hip / Straight Gable / Xie Shan / T-Porch`) | Trục nóc & Phạm vi (`X`, `Z`, `Y`) | Cạnh Tự Do (được vểnh góc) | Cạnh Giao Cắt (CẤM sừng/gờ thừa, cắt gọn theo khe) |
| --- | --- | --- | --- | --- |
| `<Mái váy dưới>` | `<4-Sided Hip Skirt>` | `...` | `4 góc ngoài` | `Cổ mái trên ẩn dưới mái tầng 2` |
| `<Mái chính / Hậu điện>` | `<...>` | `...` | `...` | `...` |
| `<Cánh phụ / Bảo Hạ>` | `<...>` | `...` | `...` | `Bắt buộc giữ đối xứng độ dốc 2 sườn mái!` |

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

- **Shader chuẩn:** `Universal Render Pipeline/Lit` hoặc Shader Graph (tuyệt đối không dùng Built-in `Default-Diffuse`).
- **GUID Preservation (Unity 6 GPU-Safe):** Builder cập nhật Mesh `.asset` tại chỗ bằng `existing.Clear()` + `SetVertices`/`SetNormals`/`SetUVs`/`SetTriangles` + `RecalculateTangents()` + `UploadMeshData(false)` + `EditorUtility.SetDirty`.
- **LODGroup:** Sinh theo ma trận độ phức tạp (`Tier A/B/C/D`), giữ đúng dáng silhouette ở `LOD1/LOD2`.
- **Rendering Layer Masks:** Ghi rõ bitmask được gán cho từng nhóm con.

## 5. Đánh giá 6 trục thị giác & Tự kiểm Cận cảnh 4 Khớp nối (TRƯỚC `HC-2`)

> **Bắt buộc chụp Study bằng `RenderTexture(1280×720, aspect=16/9)`** (cấm phụ thuộc Game View dock), đặt sàn `StudyOnly_Y0_GroundBaseline` gọn trong tầm camera, ghép Lineup `Front/Side/Rear/Top-Down` vs Turnaround và zoom sát 4 khớp nối trước khi đưa người dùng duyệt!

| Hạng mục tự kiểm | Trạng thái | Ghi chú cụ thể / Sai lệch còn lại |
| --- | --- | --- |
| 1. Massing, Footprint & Tỷ lệ `H/W` (`Front/Side <= 5%`) | `[ ]` | |
| 2. Roof Topology & Rear/Top-Down Completeness (đủ dãy mái sau, đối xứng 2 sườn đầu hồi) | `[ ]` | |
| 3. Zoom Khớp nối 1 — Góc mái vểnh, Soffit (`vSegs`) & Rui `Chuan` (`0` tam giác xé / `0` rui bay) | `[ ]` | |
| 4. Zoom Khớp nối 2 & 3 — Giao mái Trước (`Bảo Hạ`) & Giao mái Sau (`0` sừng đâm / `0` gác mái lộ) | `[ ]` | |
| 5. Facade rhythm, Carved PBR & Material fidelity | `[ ]` | |
| 6. Zoom Khớp nối 4 — Chân bệ/Bậc thang `Y=0`, Grounding & Circulation (`1.70 m`) | `[ ]` | |

## 6. Hợp đồng tích hợp vào `MainWorld` (chỉ điền khi được phép tích hợp)

- **Vùng nhận (Additive Scene):** `Assets/Scenes/Regions/<Region>.unity` *(hoặc `Assets/_AI_Generated/Scenes/Regions/<Region>.unity` ở dự án Type B)*
- **Chế độ build:** `includePresentation = false`
- **Placement Transform (đặt ngoài Prefab):**
  - World Position / Anchor (`CoordBridge` nếu chuyển từ Right-Handed): `(x, y, z)`
  - Rotation (Yaw): `0.0°`
  - Scale: `(1, 1, 1)` *(nếu dùng non-uniform scale để khớp bố cục ảnh, ghi rõ lý do)*
- **Kiểm tra lân cận sau khi gắn:** Cây cối/rễ không đâm tường, lối đi & cửa thông thoáng, bóng đổ đúng hướng, NPC anchor xung quanh không bị cản.
