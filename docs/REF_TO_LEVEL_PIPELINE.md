# End-to-End Pipeline: Từ 1 Ảnh Ref → Asset Sạch → Unity Terrain → Level Design (Unity 6 Mobile)

Tài liệu này mô tả quy trình tổng khép kín chuyển từ **một ảnh tham chiếu ban đầu** sang **một màn chơi (Level) Unity 6 URP tối ưu cho Mobile Android tầm trung**, đảm bảo tuân thủ xuyên suốt **tỷ lệ kích thước**, **ngân sách tam giác cố định**, **tạo mesh/texture sạch theo từng bộ phận** và **mặt đất bằng Unity Terrain**.

```mermaid
flowchart TD
    S1["Stage 1: Ref Audit/Clarify + Camera/Homography Solver (rectify_ground_plane.py)"]
    S1B["Stage 1B: Multi-Tier Elevation Anchors (world3d) + Gate 2.5 Plausibility Solve -> placement-catalog.json"]
    S2["Stage 2: Asset Isolation + Crop-Locked Sub-Part Sheets"]
    S3["Stage 3: Image-to-PBR + Part Mesh/LOD + Assembly <-> Study Ref-Check"]
    S4["Stage 4: Ref-Matched 4-Layer Unity Terrain (Sculpt Plateaus -> Paint Splatmap)"]
    S5["Stage 5: Tri-View Overlay Gate (OverviewIso + TopDown90 + Rotated Junction)"]
    S6["Stage 6: Final Level Assembly (Prefabs, Grounding, Foliage, Lighting)"]
    S7["Stage 7: Mobile Android QA & Budget Audit Gate"]

    S1 --> S1B
    S1B --> S2 --> S3
    S1B --> S4 --> S5
    S3 --> S6
    S5 --> S6 --> S7
```

> **Context-Saving Quick Slice Index (tài liệu tham khảo sâu — chỉ đọc đúng Stage bằng `StartLine/EndLine`):**
>
> | Stage | Dải dòng |
> | :--- | :--- |
> | Stage 1 — Ref Audit, Camera Calib, Multi-Tier `world3d` & Gate 2.5 | `L35–L51` |
> | Stage 2 — Asset Inventory & Crop-Locked Sub-Part Sheets | `L52–L71` |
> | Stage 3 — Part-by-Part Mesh, LOD & Image-to-PBR | `L72–L114` |
> | Stage 4 — 4-Layer Unity Terrain (`Sculpt → Paint`) | `L115–L139` |
> | Stage 5 — Tri-View Overlay Gate & Stage 6 — Assembly & Stage 7 — QA | `L140–L185` |

---

## Stage 1 — Phân tích Ảnh Ref đa góc nhìn & Khóa Tỷ lệ / Budget

Một tấm ảnh 2D duy nhất luôn có góc khuất và biến dạng phối cảnh. Không bao giờ nhảy thẳng vào dựng 3D khi chưa có cái nhìn tổng quan 360°:

1. **Phân tích & Làm rõ Ảnh Ref (Ref Clarification — nếu cần):**
   - Xác định trục camera, hướng nắng/bóng đổ, các lớp không gian (Tiền cảnh / Trung cảnh / Hậu cảnh) và các phân vùng chức năng (Sân chính, Lối đi, Khu nhà, Bờ rìa/Vườn).
   - **Nếu ảnh Ref gốc bị mờ, độ phân giải thấp hoặc thiếu rõ nét ở các góc khuất/chi tiết kiến trúc:** Chạy trước 1 lượt gen làm rõ / nâng chi tiết ảnh Ref (dùng **Template 1** kèm `STYLE_ANCHOR` trong [AI_REF_PROMPT_TEMPLATES.md](AI_REF_PROMPT_TEMPLATES.md)) mà **tuyệt đối giữ nguyên bố cục, hình khối và tỷ lệ**, không thiết kế lại.
   - **Hiệu chuẩn không gian 3D & Chiếu ngược mặt đất thuần toán học (xem skill [u3d-level-layout](../skills/u3d-level-layout/SKILL.md) và [PROJECT_STRUCTURE_RULES.md](PROJECT_STRUCTURE_RULES.md)):**
     - **Tuyệt đối không dùng AI vẽ ảnh Top-Down để đo tọa độ vùng lõi nhìn thấy được** (model tạo ảnh không giải Homography, dễ lệch 3–6 m và tự bịa đường/tường).
     - Xác định loại chiếu (`ortho_3pt` cho ảnh isometric/ortho hoặc `perspective_4pt` cho ảnh phối cảnh), chấm 3–4 góc sân/lưới mặt đất kèm thước `1.70 m` rồi chạy `python -B <kit>/scripts/python/rectify_ground_plane.py` để giải `Assets/Data/Layout/camera-calibration.json` và chiếu ngược trực tiếp mặt phẳng `Y = 0` sang **`rectified-ground.png`** (phủ lưới mét `1 m / 5 m`, **0% ảo giác**).
     - Lập bảng độ cao đa tầng (`elevationTiers`: đếm bậc thang + đo pixel vách đá + khóa trục kiến trúc), chấm tọa độ **chân đế tiếp đất theo đúng `tierId`/`groundY`** + chiều cao `H` trực tiếp trên `reference.png` (`Assets/Data/Layout/ground-anchors.json` → kiểm chứng bằng `anchor-check.png` để tránh lệch mái `H·cot(φ)` hoặc lệch parallax tầng thấp), khóa lưới **Manhattan `0° / 90°`**, chạy Gate 2.5 (`spatial_layout_solver.py --calib` kiểm tra cả tính hợp lý kiến trúc `SUSPECT_SPLIT_AXIS` / `WALL_STEP_JOG`) → xuất **`Assets/Data/Layout/placement-catalog.json`** thuần 3D (`"coordinateSpace": "world3d"`). *(Template 5 AI Top-Down chỉ dùng tùy chọn để outpaint vùng đen ngoài khung ảnh nếu mở rộng map).*
2. **Khóa Thước đo Tỷ lệ & Ngân sách (Scale & Budget Lock):**
   - Áp dụng [MOBILE_ASSET_STANDARDS.md](MOBILE_ASSET_STANDARDS.md): lấy chiều cao nhân vật **`1.70 m`** làm neo suy ra kích thước thực (`W × D × H`) của từng công trình, bề rộng đường, độ cao nền/bậc cấp.
   - Đếm số công trình nhìn thấy cùng lúc trong góc camera rộng nhất → **chốt trần Triangle Budget cố định** và **Texture/Material Budget** cho từng loại asset ngay trong `Assets/Data/Layout/asset-manifest.json` (và hồ sơ `docs/studies/<level>.md`).

---

## Stage 2 — Tách Thành phần (Asset Inventory) & Gen lại Ảnh Ref Rõ nét

1. **Phân tách danh mục thực thể từ ảnh tổng:**
   Tách sạch scene thành các hạng mục độc lập (không trộn lẫn vào 1 script monolithic):
   - **Ground Layers** (chuyển sang Stage 4 — Unity Terrain)
   - **Hero Landmarks** (vd: Cổng đá Paifang, Chính Điện)
   - **Modular Buildings** (vd: Chợ chữ L, Nhà dân mái ngói, Nhà mái rơm, Tháp canh, Tường vườn)
   - **Foliage & Natural Kit** (vd: Cây cổ thụ, Cây phong đỏ, Bụi hoa, Đá tảng)
   - **Story Props** (vd: Bàn gỗ, Xe đẩy, Chum vại, Giá vải, Đèn lồng)
   - **Inhabitants / Wildlife** (NPC, Gà, Thú)
2. **Cô lập đa góc nhìn & Tách đệ quy bộ phận chi tiết (Ref Isolation & Recursive Sub-Split):**
   - Trong ảnh tổng thể, nhiều prop/nhà bị che một phần, góc nghiêng hoặc thiếu chi tiết mặt sau.
   - Với từng Hero Building, Prop quan trọng hoặc Nhân vật, sử dụng skill chuyên trách [u3d-asset-generation](../skills/u3d-asset-generation/SKILL.md) (và các skill con `u3d-ref-blueprint` → `u3d-material-textures` → `u3d-mesh-architecture` hoặc `u3d-foliage-craft` → `u3d-study-verification`) cùng **Template 2** kèm khối `STYLE_ANCHOR` trong [AI_REF_PROMPT_TEMPLATES.md](AI_REF_PROMPT_TEMPLATES.md) để **gen lại tờ Ref đa góc nhìn độc lập** trên nền `#808080` không bóng đổ, khóa tỷ lệ `1.70 m` (`artifacts/references/isolated/<asset-slug>-turnaround*.png`):
     - *Asset đơn giản / 2 mặt trước–sau đối xứng:* 1 tờ **3 góc** (`Front + 1.70 m` | `Side` | `3/4 Iso`).
     - ***Công trình phức hợp đa mái / mặt sau khác mặt trước (Bắt buộc 5 góc — xóa sổ điểm mù):*** Bộ **2 tờ đồng bộ (Template 2A + 2B)** gồm `Front + 1.70 m | Rear | Side` (khóa chung đường đáy `Y=0`) **+** **`90° Top-Down Orthographic Roof Plan` | `Front 3/4 Iso` | `Rear 3/4 Iso`** để thấy rõ 100% dãy mái sau, trục nóc, khe giao mái và giếng trời trước khi dựng 3D!
   - **Đo thước Pixel (`0.5 m` ruler) & Lập Sơ đồ Giao Mái (Roof Topology Plan):** Đo trực tiếp tọa độ pixel các tầng cao độ trên `Front/Side/Top-Down` quy đổi ra mét và lập bảng **Observed vs. Inferred + Roof Topology** theo [STUDIES_TEMPLATE.md](templates/STUDIES_TEMPLATE.md) trước khi viết code mesh.
   - **Tách đệ quy cho công trình lớn / nhiều chi tiết:** Cắt trực tiếp vùng bộ phận từ Turnaround đã duyệt (`crop_ref.py`) rồi dùng **Template 3** làm rõ cụm chi tiết phức tạp (đấu củng, mặt tiền cửa, chạm khắc) mà tuyệt đối không phát sinh chi tiết mâu thuẫn với Turnaround cha.

---

## Stage 3 — Phân rã Bộ phận & Quy trình AI tạo Mesh + Gen Texture Sạch

### 3.1. Tách công trình thành từng phần để dựng & lắp ghép (Part-by-Part Decomposition)
Tuyệt đối không sinh 1 công trình thành 1 cục mesh khổng lồ duy nhất. Với mỗi công trình (ví dụ 1 ngôi nhà), tách thành các **Part độc lập tuân thủ lưới `1.0 m` / `0.5 m`**:

| Nhóm Part | Các mảnh con (Modules) | Vai trò lắp ghép & tái sử dụng |
| --- | --- | --- |
| **1. Foundation** | `Plinth_Corner`, `Plinth_Straight_3m`, `Steps_3m` (có **skirt âm `-0.40 m`**) | Tự thích ứng nền Terrain dốc nhẹ, không hở chân |
| **2. Structure / Frame** | `Column_3m`, `Beam_3m`, `Bracket_Set` | Khung chịu lực đồng bộ kích thước bay (`3.0 m`) |
| **3. Wall Modules** | `Wall_Solid_3m`, `Wall_Window_3m`, `Wall_Door_3m`, `Gable_End` | Hoán đổi nhanh mặt đứng; hỗ trợ bật/tắt Wall Cutaway |
| **4. Roof Modules** | `Roof_Slope_3m`, `Roof_Corner_Eave`, `Roof_Ridge_3m`, `Roof_Valley` | Giữ silhouette mái cong 3D; mặt mái giữa phẳng + Normal Map ngói |
| **5. Trim & Interior Props** | `Door_Leaf`, `Window_Lattice`, `Lantern`, `Table`, `Jar` | Gắn qua Snap Socket hoặc Nested Prefab |

### 3.2. Quy trình khép kín để AI tạo Mesh Sạch, LOD theo độ phức tạp & Texture khớp Ref (xem [u3d-asset-generation](../skills/u3d-asset-generation/SKILL.md))
1. **Khóa ngân sách từng Part & đầu tư đúng chi tiết:** Chia tổng Triangle Budget cho từng Part và **sử dụng chủ động `50%–85%` trần LOD0** cho công trình Hero/chính để điêu khắc chi tiết thật (mái cong, đầu đao, đấu củng, chân cột chạm, khung cửa có chiều sâu) thay vì dựng khối hộp trơ trụi — ngân sách Mobile nhằm loại bỏ **hình học thừa**, không phải cắt bỏ chi tiết tạo dáng.
2. **Tách rõ Geometry vs. Normal Map:**
   - *Hình học 3D:* Mô hình hóa mọi chi tiết làm nên silhouette và chiều sâu kiến trúc (mái cong, diềm mái, cột, đấu củng, bậc cấp, hốc cửa thật, song cửa, đầu hồi, lan can).
   - *Bề mặt lặp phẳng:* Ngói giữa mái, mạch gạch đá, vân gỗ, rơm rạ mịn, phù điêu nông → dùng **Trim Sheet / Tileable PBR + Normal Map**, **cấm** sinh hàng nghìn hình trụ/hộp nhỏ.
3. **Kỷ luật Topology sạch & Chống lỗi vặt Kiến trúc Đa mái (Compound Roof Mesh Hygiene):**
   - **Xóa sạch mặt ẩn** (mặt áp đất, mặt áp tường kín, mặt bên trong ống đặc) và giữ khối lõi gác mái nằm gọn bên dưới đáy khe mái (`yTop < minValleyY - 0.15 m`) để không bao giờ lộ mảng sàn/bậc thừa ở mặt sau.
   - **Giữ đối xứng tuyệt đối hai sườn mái của cùng 1 đầu hồi & Cấm chồng mái bừa (`union-by-overlap`):** Không bao giờ bẻ 1 bên mái ngắn/thẳng hơn bên kia để né va chạm; không đặt góc bay/sừng vểnh lên cạnh mái đâm vào khối khác — xử lý khớp nối bằng cắt theo đường giao tuyến mái sạch.
   - **Mọi phụ kiện dưới mái bám theo đúng hàm cong `Pt(u, t)`:** Gầm mái (`Soffit`) phải đi đủ từng đoạn `vSegs` (cấm nối 1 mặt phẳng từ `t=1 -> t=0` gây xé tam giác đen dưới góc mái vểnh); mọi thanh rui `Chuan`, đấu củng `Dougong`, ván chắn đầu hồi phải sample tọa độ từ `Pt(u, t)` (cấm hardcode hằng số `Y` làm thanh rui bay lơ lửng).
   - **Winding & Normals chuẩn Unity Left-Handed:** Dùng helper kiểm hướng (`QuadFacing`/`TriFacing`) đảm bảo mọi mặt hướng ra ngoài; tính đủ `RecalculateTangents()`; độ dày tối thiểu `0.10 m`; hạn chế `Cull Off` trừ tán lá.
   - **UV chuẩn Texel Density (`256–512 px/m`) & Chống lỗi UV đặc thù (`L-MESH-05`, `L-MESH-07`, `L-MESH-08`):** Mái hình thang/mái hông tính `U` song song theo tọa độ thế giới `X/Z` (hết co ngói/uốn éo); bệ đá/bậc thang dùng UV mét thế giới; mặt cắt chi tiết 2.5D ép sang vật liệu trim liền mạch với UV theo cung chu vi (hết sọc kẻ kẻ) và đơn giản hóa đỉnh an toàn không bỏ đỉnh lõm.
   - **Hoa văn đúng thể loại kiến trúc (`L-MESH-09`):** Tham chiếu file style tương ứng trong [lessons/README.md](../lessons/README.md) (`lessons/arch-styles/`) và dựng hoa văn góc mái/đầu hồi từ contour 2.5D thật + đường sống mái chạy trọn vào khe — cấm dùng hình chóp/khối thô.
4. **Sinh LOD theo độ phức tạp từng tài sản:**
   - **Đơn giản (`< 150 tris`):** Chỉ `LOD0` → Culled (`1 tầng`).
   - **Trung bình (`150 – 1,200 tris`):** `LOD0` → `LOD1` (~45%) → Culled (`2 tầng`).
   - **Phức tạp / Hero / Cây lớn (`> 1,200 tris`):** Đủ `3 tầng` `LOD0` → `LOD1` (~45%) → `LOD2` (~18–25% hoặc cross-card) → Culled.
5. **Phân tích lại từ Ref để Gen Texture khớp từng Part (Clean Ref-Matched Texture Pipeline):**
   - Đối chiếu lại **cả ảnh Ref tổng lẫn tờ Turnaround / Sub-Part** cho từng bộ phận để chốt màu Albedo thực, vị trí rêu/ố ẩm, độ nhám (Smoothness) và độ nổi (BumpScale). Có thể dùng **Template 4** ([AI_REF_PROMPT_TEMPLATES.md](AI_REF_PROMPT_TEMPLATES.md)) tạo mẫu bề mặt phẳng.
   - **Nguyên tắc Albedo trung tính (Delighted) & Seamless 2×2:** Không dính bóng nắng gắt hay highlight giả; kiểm tra ghép 2×2 không lộ đường nối hoặc sọc sóng lặp; đủ 3 kênh PBR chuẩn URP (`Albedo _D` sRGB ASTC 6×6, `Normal _N` Linear ASTC 5×5, `MaskMap _M` Linear ASTC 6×6, Mipmaps ON, `Read/Write = OFF`).
   - **Padding chống bleed mipmap:** Với Atlas (Prop / Foliage / NPC), giữ lề trống tối thiểu `8–16 px` và bleed màu nền ra ngoài alpha mask.
6. **Bake GUID-safe + Collider đơn giản + Lắp ghép Assembly Prefab:**
   - Xuất Mesh `.asset` qua Builder ngoài `Assets/` (`<project>/AgentBuilders/`). Trên Unity 6, cập nhật Mesh tại chỗ bằng `existing.Clear()` + copy mảng đỉnh/normal/tangent/UV/triangles + `UploadMeshData(false)` (giữ nguyên GUID `.meta` và cập nhật GPU tức thì).
   - Gắn `LODGroup`, `StaticEditorFlags`, **URP Rendering Layer Masks**, và **`BoxCollider`/`CapsuleCollider`** nguyên thủy. Ghép các Part Prefab thành **Nested Assembly Prefab** sạch (không nhúng đế Studio).
7. **Cổng Kiểm tra Ref, Chụp `16:9` Chống méo & Tự kiểm 4 Khớp nối (TRƯỚC `HC-2`):**
   - Đưa Assembly Prefab vào Study Scene (`Scenes/Studies/`) đứng cạnh khối người `1.70 m` (sàn `Y=0` trung tính đặt gọn trong tầm camera, không bake vào Prefab). **Bắt buộc render Study bằng `RenderTexture(1280×720, aspect=16/9)`** (cấm phụ thuộc cửa sổ Game View dock dễ gây bẹp tỷ lệ).
   - Ghép **Lineup 1:1** (`Front/Side/Rear/Top-Down` Turnaround vs 3D, sai số tỷ lệ `H/W <= 5%`), **Zoom cận cảnh 4 khớp nối bắt buộc** (*Góc mái/Soffit/Rui*, *Giao mái trước*, *Dãy mái & khe sau*, *Chân bệ/Bậc thang `Y=0`*) và chạy `AuditMobileBudget.cs`.
   - **Nếu phát hiện bất kỳ lỗi vặt nào** (mái lệch, thiếu dãy mái sau, rui bay lơ lửng, xé soffit góc, gờ đâm xuyên, sai dáng Bảo Hạ, lệch màu texture, sai tỷ lệ `1.70 m` hoặc lỗi audit) → **tự quay lại sửa triệt để ngay tại đúng công đoạn gây lỗi** (bổ sung view điểm mù / sửa toán học mesh / sửa texture) rồi kiểm lại đạt 100% mới trình người dùng duyệt tại `HC-2`!

---

## Stage 4 — Unity Terrain cho Ground (Sculpt trước → Paint Layer sau)

Thay vì tạo lưới tĩnh phẳng hoặc shader đường hardcode khó chỉnh sửa, **toàn bộ mặt đất thế giới dùng Unity Terrain** qua skill chuyên trách [u3d-terrain-craft](../skills/u3d-terrain-craft/SKILL.md) và [terrain-lessons.md](../lessons/terrain-lessons.md) (`L-TER-01..06`) để Level Designer & AI tùy chỉnh tự do mà vẫn đạt chuẩn hiệu năng Mobile:

1. **Trích xuất Mask đa Biome & Khóa tối đa 4 Layers / Tile cho Mobile 1-Pass (`L-TER-03`, `L-TER-06`):**
   - Dùng `rectified_to_terrain_mask.py --biome {temperate,autumn,snow,desert,urban}` (hoặc `--palette <palette.json>` tùy biến cho map tuyết/sa mạc/đô thị) kết hợp raster đường/sân từ `placement-catalog.json` (tuyệt đối không dùng 2D Tilemap cũ).
   - Gom toàn bộ bề mặt đất về đúng **4 `TerrainLayer` cốt lõi** (vượt 4 layer buộc URP chạy thêm splat pass, tốn gấp đôi bandwidth GPU trên Android!):
     - **Layer 0 (Base):** Cỏ / Rêu / Tuyết / Cát nền chính theo biome (`GrassMoss` / `BaseBiome`)
     - **Layer 1 (Primary Path):** Đường đất nện / đường mòn / đá lát (`PackedDirt`)
     - **Layer 2 (Wear / Edge):** Sỏi đá rìa đường / chuyển tiếp khô mòn (`GravelEdge`)
     - **Layer 3 (Accent / Special):** Đất ẩm rêu chân tường / bờ nước ướt `+0.35 m` / đá nền (`DampSoil` hoặc `StoneTransition`)
   - *Lưu ý cho sân lát đá vuông (Plaza):* Hạ cốt Terrain dưới sân `-0.03 m` chống Z-fighting (`L-TER-04`) rồi đặt tấm sàn/mesh plaza phẳng phía trên, kết hợp sơn rêu/đất mềm ở viền ngoài bằng Layer 0/2 để không bao giờ lộ đường cắt giả.
2. **Tạo bộ Texture `TerrainLayer` từ Ref (cấm Perlin C# cho bản Final — `L-TER-01`):**
   - Sinh 4 bộ Tileable PBR sạch từ **Template 4A + `image_to_pbr.py`** theo thông số trong `art-direction.md` (`512²` hoặc `1024²`, không bóng nắng gắt, seamless 2×2; `Smoothness` thấp `0.06–0.18` trừ bờ ướt): Albedo (`_D`), Normal (`_N`), MaskMap (`_M`). *(Chỉ cho phép C# Perlin ở bước Graybox `HC-1`).*
   - Tạo `TerrainLayer` `.asset` với `tileSize` lớn (`8×8 m` – `14×14 m`) + macro modulation để triệt lặp ô bàn cờ (`L-TER-05`).
3. **Cấu hình `TerrainData` chuẩn Mobile & Chống giãn UV Vách Dốc (`L-TER-02`):**
   - Kích thước phủ đủ vùng chơi + rìa khung hình (vd `128 × 128 m` hoặc `256 × 256 m`); `heightmapResolution`: `257` hoặc `513`; `alphamapResolution`: `512`; `terrain.drawInstanced = true`, `heightmapPixelError = 8..12`, `basemapDistance = 60..100 m`.
   - **Cấm để trơ sườn Terrain dựng đứng `> 40°`:** Mọi bậc thềm/vách đá/bờ kè dốc `> 40°` bắt buộc ốp bằng prefab đá kè/tường chắn (`RetainingWall` / `CliffRockKit`, cắm skirt âm `-0.50 m`) để tránh lỗi kéo giãn UV sọc dọc trên heightmap.
4. **Thứ tự thao tác bắt buộc: SCULPT TRƯỚC → PAINT SAU (`L-TER-04`, `L-TER-05`):**
   - **Bước 4A — Sculpt Heightmap:** Khóa cao độ các tầng `elevationTiers` từ `placement-catalog.json`; **san phẳng plateau** tại mọi footprint công trình & sân (hạ `-0.03 m` dưới slab đá, vát biên bằng `SmoothStepEdge(e0, e1, d)` — cấm `Mathf.SmoothStep`); đào sâu lòng sông/hồ `-1.5..-2.5 m` dưới mặt nước.
   - **Bước 4B — Paint Splatmap / Alphamap:** Phủ nền Layer 0 (`100%`) → tô dải đường Layer 1 từ mask + vector đường (cọ biên mềm + nhiễu hữu cơ) → dặm sỏi mòn Layer 2 dọc vai đường & vùng dốc `> 22°` → dặm đất ẩm/rêu Layer 3 tại chân tường, bờ nước `waterY + 0.35 m` và dưới tán cây.
   - *Mẫu tự động hóa:* Xem [SampleTerrainBuilder.cs](../packages/com.vanch.u3d-workflow.core/Samples~/Builders/SampleTerrainBuilder.cs) (chạy ngoài `Assets/` qua `unity command script run`). Với map mở rộng nhiều vùng, nối biên bằng `Terrain.SetNeighbors` (`u3d-world-expansion`, `L-TER-06`).

---

## Stage 5 — Direct-Overlay 50/50 + Edge Graybox Verification Gate trên Terrain

Trước khi gắn các Prefab chi tiết hay rải đạo cụ:
1. Dùng chính `Assets/Data/Layout/placement-catalog.json` + thông số Camera đã giải ở Stage 1 đặt các khối Graybox đúng kích thước `W × D × H` (có thanh cyan đánh dấu mặt tiền và khối nhân vật `1.70 m`) lên Unity Terrain đã sculpt & paint.
2. Chụp đồng thời **Unity Ref Camera** (cùng độ phân giải với `reference.png`) và **Unity 90° Top-Down**, rồi chạy **`python -B <kit>/scripts/python/overlay_compare.py`** để:
   - **Chồng đè trực tiếp 50/50 + viền cạnh Sobel cyan** của Graybox lên ngay `reference.png` (`graybox-overlay.png`) — mọi sai lệch dù chỉ `30–50 cm` về vị trí, chiều cao hay góc mái đều lộ ngay tức thì (khắc phục hoàn toàn điểm mù khi chỉ đặt 2 ảnh cạnh nhau!).
   - Ghép bảng 2×2 `layout-overlay-gate.png` đối chiếu song song `rectified-ground.png` vs `Unity TopDown90`.
3. Nếu còn khối nào chưa ôm khít công trình trên `reference.png` → chỉnh ngay trong `placement-catalog.json` (tốn vài giây) và chạy lại vòng Overlay Gate trước khi chuyển sang Stage 6!

---

## Stage 6 — Level Design Assembly (Đặt Props, Grounding, Foliage & Lighting)

1. **Đặt Công trình & Tường theo Placement Catalog:**
   - Đọc danh sách `(AssetId, WorldPos, YawDeg, UniformScale)` từ `Assets/Data/Layout/placement-catalog.json` (tuyệt đối giữ tỷ lệ đồng nhất `scale = 1` nếu không có lý do bố cục đặc biệt đã ghi chú).
   - Hạ cốt đặt khớp bề mặt `Terrain.SampleHeight(pos)` tại tâm footprint — nhờ **chân móng âm `-0.40 m`** (Plinth Skirt), công trình bám chắc xuống đất không bao giờ bị hở đáy.
2. **Đặt Đạo cụ kể chuyện (Story Props) & kiểm tra lưu thông:**
   - Đặt bàn, quầy, chum, xe kéo, giàn phơi theo cụm chức năng quanh lối vào và hiên nhà.
   - Bám sát cao độ bề mặt thật (`Physics.Raycast` / `Terrain.SampleHeight`) với sai số tiếp xúc `< 5 mm`, giữ hành lang đi lại tối thiểu `1.2 m`.
3. **Phủ Đá tảng & Cây cối theo cụm tự nhiên (Foliage Composition):**
   - Đặt đá tảng che điểm nối giữa chân tường, bậc cấp và nền Terrain.
   - Đặt cây lớn tạo khung hình và bóng râm; nhóm bụi cây, cỏ và hoa dọc chân tường, góc râm và rìa đường (tuyệt đối không rải đều như bàn cờ).
   - Bật **GPU Instancing** / Terrain Tree & Detail với `LODGroup` (Billboard ở xa) để giữ số batch & alpha overdraw trong trần Mobile.
4. **Ánh sáng, Bake & Culling chuẩn Mobile:**
   - Thiết lập 1 Directional Sun chính (Mixed/Baked), ánh sáng trời Trilight/Skybox mềm, hạn chế Realtime Point Light (ưu tiên Baked + Light Probes cho đèn lồng/nội thất).
   - Bake **Occlusion Culling** và **NavMeshSurface** sau khi khóa vị trí tĩnh.

---

## Stage 7 — Mobile Android QA & Budget Audit Gate

Không bàn giao level trước khi vượt qua đủ 4 cổng kiểm định:

1. **Mobile Budget Audit (`<kit>/scripts/unity/Checks/AuditMobileBudget.cs`):**
   - Chạy qua `unity command script run` để kiểm tra tự động:
     - Số tris từng công trình & tổng scene không vượt ngân sách đã chốt;
     - Unity Terrain `<= 4` `TerrainLayer`, bật `drawInstanced`;
     - Không tồn tại Built-in shader (pink/nặng), không có texture quá khổ (`> 2048`) hoặc `Read/Write = true` thừa;
     - Các công trình/cây lớn có đủ `LODGroup` và không dùng `MeshCollider` nặng cho prop nhỏ.
2. **Grounding & Console Audit:**
   - Chạy `SampleSceneProbe.AuditGroundingJson` xác nhận tiếp xúc đất `< 5 mm` trên Terrain & sàn đá.
   - Xác nhận `0` compile error và `0` console error từ cursor đã lưu.
3. **Play-mode Visual QA & Contact Sheet:**
   - Thực hiện đủ Play-mode Verification Loop (`job wait` `Time.frameCount` → `capture game_view` → `compare_captures.py` kiểm tra cả hoàn nguyên & biến thiên → `build_contact_sheet.py` gom lưới góc nhìn → đối chiếu bằng `artifacts/compare.html`).
4. **Visual 6-Axis & Thermal/Overdraw Review:**
   - Duyệt mắt thường cả 6 trục (Massing, Roof, Facade, Material/Texel consistency, Grounding trên Terrain, Function) và kiểm tra góc nhìn Mobile (`16:9` ngang & `9:19` dọc nếu áp dụng).
