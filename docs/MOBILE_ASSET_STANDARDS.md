# Mobile Asset Standards, Scale Contract & Triangle Budgets (Android/iOS Mid-Range · Unity 6 URP & BIRP)

Tài liệu này quy chuẩn hóa **tiêu chuẩn chung cho mọi loại asset**, **thước đo tỷ lệ toàn cục** và **công thức ước lượng số lượng tam giác (Triangle Budget) cố định** cho các dự án Unity 6 (**cả URP lẫn BIRP** — xem skill nền tảng độc lập [u3d-mobile-optimization](../skills/u3d-mobile-optimization/SKILL.md)) hướng tới **Mobile Android/iOS tầm trung**.

---

## 1. Mục tiêu phần cứng & Ngân sách khung hình (Mid-Range Android Baseline)

- **Thiết bị tham chiếu:** Android tầm trung (Snapdragon 6 Gen 1 / 778G / Dimensity 7050; GPU Adreno 642L / Mali-G68; 4–6 GB RAM; màn hình ~1080p với URP Render Scale `0.75–0.85`).
- **Mục tiêu hiệu năng & nhiệt:** Ổn định **60 FPS** (`<= 11–12 ms` thực thi để giữ headroom nhiệt không tụt xung) hoặc **30 FPS** cho chế độ High.

| Hạng mục (trong Camera Frustum) | Mục tiêu 60 FPS (Khuyến nghị) | Trần tối đa 30 FPS | Ghi chú kỹ thuật |
| --- | --- | --- | --- |
| **Visible Triangles (Main Pass)** | `80,000 – 150,000` | `<= 220,000` | Chưa tính Shadow pass; bắt buộc dùng `LODGroup` + Shadow Caster LOD |
| **SetPass Calls / Batches** | `50 – 100` | `<= 140` | Dùng chung Trim Sheet/Atlas + SRP Batcher + GPU Instancing |
| **Resident Texture VRAM** | `180 – 280 MB` | `<= 350 MB` | Bắt buộc nén **ASTC** (`6×6` Albedo/Mask, `4×4`/`5×5` Normal) |
| **Alpha Overdraw (Foliage/VFX)** | `<= 2–3 lớp` chồng | `<= 4 lớp` | Dùng mesh cutout ôm sát tán lá, hạn chế card vuông rỗng |
| **Unity Terrain Layers / Tile** | `<= 4 layers` (1 splat pass) | `<= 4 layers` | Vượt 4 layer làm nhân đôi số pass vẽ toàn bộ Terrain |
| **Realtime Point/Spot Lights** | `0 – 2` (ưu tiên Baked) | `<= 4` | Ánh sáng tĩnh kiến trúc bake Lightmap + Light Probes |

### Phân bổ ngân sách tam giác trong 1 khung hình (Frame Budget Allocation)

| Nhóm nội dung | Tỷ trọng chuẩn | Ví dụ ở mức `120,000 tris` |
| --- | --- | --- |
| **Kiến trúc** (Nhà, cổng, tường, cầu, sân) | `40% – 45%` | `48,000 – 54,000 tris` |
| **Cây cối & Đá** (Trees, shrubs, rocks) | `20% – 25%` | `24,000 – 30,000 tris` |
| **Nhân vật & Thú** (Player, NPC, wildlife) | `15% – 20%` | `18,000 – 24,000 tris` |
| **Địa hình** (Unity Terrain) | `10% – 15%` | `12,000 – 18,000 tris` |
| **Đạo cụ & VFX** (Props, particles) | `5% – 10%` | `6,000 – 12,000 tris` |

---

## 2. Công thức ước lượng Triangle Budget cố định cho từng công trình

Không để AI tự sinh lưới không kiểm soát (ví dụ đúc 3D từng viên ngói khiến 1 cổng đá tốn 43k tris). Trước khi dựng bất kỳ công trình hoặc prop nào, **chốt trần tam giác cố định** bằng 2 bước:

### Bước A — Xác định mật độ góc nhìn từ độ rộng Scene
- Ước lượng số công trình nhìn thấy đồng thời trong 1 góc camera rộng nhất của scene ($N_{\text{vis}}$):
  $$\text{AvgBuildingBudget} = \frac{\text{FrameArchBudget}}{N_{\text{vis}}}$$
  *Ví dụ:* Cảnh sân đình rộng `60 × 60 m` thấy đồng thời ~8 công trình/cụm kiến trúc trong camera toàn cảnh, ngân sách kiến trúc `50,000 tris` → trung bình **`~6,250 tris/công trình`** (trong đó công trình Hero nhận gấp `1.5–2×`, nhà phụ nhận `0.4–0.6×`).

### Bước B — Công thức theo kích thước thực ($W \times D \times H$) và Hạng công trình
Với công trình có kích thước bao $W \times D \times H$ (mét), tính trần **LOD0**:
$$\text{Tris}_{\text{LOD0}} = \text{Clamp}\!\left(\text{Base}_{\text{tier}} + K_{\text{tier}} \times \sqrt{W \times D \times H},\ \text{Min}_{\text{tier}},\ \text{Max}_{\text{tier}}\right)$$

| Hạng Asset | Kích thước điển hình | $\text{Base}$ | $K$ | Trần LOD0 (Tris) | LOD1 (~50% screen) | LOD2 (~15% screen) | Quy tắc chi tiết |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Small Prop** (chum, bàn, ghế, đèn, giỏ) | `< 1.5 m` | `60` | `120` | **`80 – 400`** | `40 – 180` | Culled (`< 2%`) | Ưu tiên hộp/trụ 6–10 cạnh + Normal Map |
| **Medium Prop** (xe đẩy, quầy hàng, tượng nhỏ) | `1.5 – 4.0 m` | `300` | `250` | **`400 – 1,500`** | `200 – 700` | Culled (`< 3%`) | Tối đa 1 Material (Prop Atlas) |
| **Small Structure** (nhà mái rơm, chòi, cổng phụ) | `4 × 6 × 4 m` | `900` | `180` | **`1,500 – 3,500`** | `700 – 1,500` | `300 – 650` | Ngói/rơm giữa mái dùng mặt phẳng + Normal Map |
| **Medium Building** (nhà chữ L, chợ, tửu điếm) | `8 × 12 × 5 m` | `1,800` | `200` | **`3,500 – 7,000`** | `1,600 – 3,200` | `700 – 1,300` | Lắp ghép từ các Part modular dùng chung Trim Sheet |
| **Hero Landmark** (Cổng Paifang, Chính Điện, Tháp) | `10 × 6 × 8 m` | `3,500` | `260` | **`6,000 – 12,000`** | `2,800 – 5,500` | `1,200 – 2,200` | Giữ 3D cho silhouette mái cong/cột/đấu củng lớn; phù điêu dùng Normal/Trim |
| **Wall / Fence Module** (1 nhịp `3 m` hoặc `4 m`) | `3 × 0.5 × 2.5 m` | `120` | `80` | **`150 – 500`** | `80 – 220` | `40 – 100` | Tái sử dụng qua Prefab + Static Batching/Instancing |
| **Hero Tree** | cao `5 – 10 m` | `800` | `120` | **`1,200 – 2,800`** | `600 – 1,200` | `12 – 40` (Cross-card) | Thân 6–8 cạnh + cụm lá cutout ôm tán |
| **Shrub / Rock** | `0.5 – 2.0 m` | `40` | `70` | **`60 – 300`** | `30 – 120` | Culled | GPU Instancing bật sẵn |
| **NPC / Character** | cao `1.2 – 1.75 m` | `1,800` | — | **`2,000 – 4,500`** | `1,000 – 2,000` | `500 – 800` | 1 SkinnedMeshRenderer + 1 Material duy nhất |

> **Quy tắc chi tiết thông minh cho Mobile (Mobile-Smart Detail Rule — Tránh cả 2 cực đoan):**
> - **Mục đích của ngân sách Mobile** là **chặn AI đúc hình học thừa/lãng phí** (mặt đáy áp đất không thấy, hàng nghìn viên ngói 3D phẳng, đá lát sân 90k tris, `MeshCollider` nặng), **KHÔNG PHẢI để làm công trình trơ trụi hay thô sơ dạng hộp chữ nhật**.
> - **Sử dụng ngân sách chủ động (`50% – 85%` trần LOD0 cho Hero & công trình chính):** Hãy chi phần lớn tam giác được cấp vào **đường nét kiến trúc & silhouette 3D thật** (mái cong võng, đầu đao góc mái, hệ đấu củng/con sơn nhiều tầng, tảng đá trống chạm chân cột, khung cửa/song cửa có chiều sâu thật, bậc cấp vát, bờ nóc/đầu hồi).
> - **Chỉ đẩy sang Normal Map / Trim Sheet** các chi tiết bề mặt phẳng lặp đi lặp lại (hàng trăm viên ngói giữa mái, khe mạch đá/gạch, vân gỗ, rơm rạ mịn, phù điêu nông).
> - **Sinh LOD theo độ phức tạp thực tế (không cứng nhắc):**
>   - **Đơn giản (`< 150 tris`):** `LOD0` → Culled (`1 tầng`, không cần vẽ thêm LOD1).
>   - **Trung bình (`150 – 1,200 tris`):** `LOD0` → `LOD1` (~45%) → Culled (`2 tầng`).
>   - **Phức tạp / Hero / Cây tán dày (`> 1,200 tris`):** Đủ `3 tầng` `LOD0` → `LOD1` (~45%) → `LOD2` (~18–25% hoặc cross-card tắt đổ bóng) → Culled.
> - Tham khảo quy trình khép kín tạo asset & bộ prompt đồng bộ style tại [AI_REF_PROMPT_TEMPLATES.md](AI_REF_PROMPT_TEMPLATES.md) và skill chuyên trách [u3d-asset-generation](../skills/u3d-asset-generation/SKILL.md).

---

## 3. Thước đo Tỷ lệ Toàn cục (Global Scale & Proportion Contract)

Mọi công đoạn từ phân tích ảnh Ref, sinh Asset, sculpt Terrain đến đặt Level Design **bắt buộc dùng chung 1 thước đo mét thực tế (`1 Unity Unit = 1.0 m`)** neo theo chiều cao nhân vật:

| Thành phần | Quy chuẩn kích thước (m) | Bội số Grid snap | Ghi chú kết nối |
| --- | --- | --- | --- |
| **Nhân vật chuẩn (Human Reference)** | Cao `1.70 m` (`1.65–1.75 m`), vai rộng `0.45 m`, trẻ em `1.20–1.25 m` | — | Luôn đặt 1 khối proxy `1.70 m` trong Study Scene khi duyệt tỷ lệ |
| **Cửa đi đơn / Cửa chính đôi** | Đơn: rộng `1.0 – 1.2 m`, cao `2.1 – 2.2 m`; Đôi: rộng `2.0 – 2.4 m`, cao `2.4 – 2.8 m` | `0.5 m` | Đảm bảo NavMesh Agent (`radius 0.35 m`) đi lọt thoải mái |
| **Chiều cao 1 tầng kiến trúc** | Nhà dân: `2.70 – 3.00 m`; Chính điện / Đình: `3.60 – 4.20 m` | `0.5 m` | Khớp chiều cao module tường & cột |
| **Bậc tam cấp** | Cao mỗi bậc `0.15 – 0.18 m`, mặt bậc sâu `0.30 – 0.35 m` | `0.15 m` | Khớp `CharacterController.stepOffset` & IK bàn chân |
| **Bàn / Quầy / Lan can / Ghế** | Bàn/Lan can: cao `0.80 – 0.90 m`; Ghế: cao `0.45 m` | `0.25 m` | Đồng nhất giữa mọi nội thất & prop |
| **Lưới nhịp cột (Structural Bay)** | `2.0 m` / `3.0 m` / `4.0 m` | `1.0 m` | Cho phép hoán đổi tường đặc / cửa sổ / cửa ra vào |
| **Bề rộng lối đi & Đường làng** | Lối vườn: `1.8 – 2.5 m`; Đường chính / Xe kéo: `4.0 – 6.0 m` | `1.0 m` | Tránh tắc nghẽn khi đặt NPC/xe kéo |
| **Chân móng âm (Plinth Skirt)** | Kéo sâu xuống **`Y = -0.35 m` đến `-0.50 m`** dưới cốt sàn `Y = 0` | — | **Bắt buộc** để đặt lên Unity Terrain dốc nhẹ không bao giờ bị hở đáy |

---

## 4. Chuẩn chung kết nối Asset (Unified Asset & Modular Contract)

### 4.1. Quy ước Pivot & Orientation
- **Hệ trục:** `+Y` hướng lên, `+Z` là mặt tiền (Front), `+X` sang phải.
- **Công trình hoàn chỉnh / Cây / Đá / Nhân vật / Prop đặt sàn:** Pivot tại **tâm mặt đáy tiếp đất (`X=0, Y=0, Z=0`)**. Chân móng mở rộng xuống dưới `Y < 0` làm skirt chôn đất.
- **Module kiến trúc lắp ghép (Wall, Fence, Eave, Roof Bay):** Pivot tại **góc trái-dưới (`X=0, Y=0, Z=0`)** phát triển về `+X` và `+Y` theo bội số `1.0 m` (hoặc `0.5 m`), để khi xoay `0° / 90° / 180° / 270°` mọi module khớp khít không cần dịch lẻ số thập phân.
- **Snap Sockets (tùy chọn cho nhà phức tạp):** Tạo Empty Child `Socket_<Role>_<Index>` (vd: `Socket_Lantern_01`, `Socket_Door_01`, `Socket_Roof_01`) để AI/Builder gắn prop hoặc ghép module chính xác 100%.

### 4.2. Chuẩn Texture, Texel Density & Chia sẻ Material (Mobile)
- **Texel Density chuẩn:**
  - Kiến trúc chính / Hero / Prop gần: **`512 px/m`** (tối thiểu `256 px/m` cho mặt phụ/xa).
  - Mặt đất (Unity Terrain Layer) & tường ngoại vi: **`256 px/m`** (1 tile `4×4 m` dùng texture `1024×1024`, hoặc `2×2 m` dùng `512×512`).
- **Hợp đồng chia sẻ Material (chống bùng nổ Draw Calls):**
  - Toàn bộ kiến trúc cùng phong cách dùng chung **1–2 Architectural Trim Sheets** (`2048²` hoặc `1024²`) + **Tileable Wall/Roof/Stone PBR maps** thay vì mỗi căn nhà 1 bộ texture riêng.
  - Đạo cụ nhỏ gom vào **Prop Texture Atlas** (`1024²` hoặc `2048²`).
  - Cây cỏ/hoa gom vào **Botanical Cutout Atlas** (`1024²` có padding `>= 8 px` chống lem mipmap).
- **Cấu hình Import chuẩn Android Mobile:**
  - Albedo (`_D`): **sRGB ON**, Mipmaps ON, **ASTC 6×6**, `Read/Write = OFF`.
  - Normal (`_N`): **Texture Type = Normal map** (Linear), Mipmaps ON, **ASTC 5×5** (hoặc `4×4` cho Hero).
  - URP MaskMap (`_M` — `R=Metallic, G=AO, B=0, A=Smoothness`): **sRGB OFF (Linear)**, **ASTC 6×6**, `Read/Write = OFF`.

### 4.3. Quy ước Đặt tên & Cấu trúc Prefab (`Assets/_AI_Generated/` + `Assets/`)
```text
Assets/
├── Data/{Layout,Contours}/        # Type A Greenfield (trên Type B: đặt trong Assets/_AI_Generated/Maps/<sceneId>/Data/)
├── Scenes/{Studies,Regions}/      # Type A Greenfield (trên Type B: đặt trong Assets/_AI_Generated/Maps/<sceneId>/Scenes/ — KHÔNG sửa Assets/Scenes/ gốc!)
└── _AI_Generated/                 # ★ Khu cô lập tài sản AI (xem PROJECT_STRUCTURE_RULES.md cho cả Type A & Type B)
    ├── Textures/
    │   ├── TrimSheets/            # T_Trim_<Asset>_D/N/M
    │   ├── Terrain/               # T_Terrain_Grass/Dirt/Gravel/Mud_D/N/M
    │   └── Atlases/               # T_Atlas_Props_*, T_Atlas_Botany_*
    ├── Materials/                 # Dùng chung toàn vùng (MAT_Arch_Trim, MAT_Foliage_Atlas, ...)
    ├── Meshes/<AssetGroup>/       # MSH_<Part>_LOD0.asset, MSH_<Part>_LOD1.asset (GUID-stable)
    ├── Prefabs/
    │   ├── Modules/               # Part rời: PF_Mod_Wall_3m, PF_Mod_RoofBay_3m, PF_Mod_Column
    │   ├── Buildings/             # Lắp ghép từ Modules: PF_Bld_MainHall, PF_Bld_MarketL
    │   ├── Props/                 # PF_Prop_CeramicJar, PF_Prop_WoodTable
    │   └── Foliage/               # PF_Tree_AutumnOak, PF_Rock_BoulderA
    └── Terrain/                   # TerrainData (.asset) + <= 4 TerrainLayers (.terrainlayer)
```

### 4.4. Collider & Physics chuẩn Mobile
- **Tuyệt đối tránh `MeshCollider` chi tiết** cho nhà/cây/prop trên Mobile.
- Tách nhóm `Colliders` bên trong Prefab chỉ dùng **`BoxCollider`** và **`CapsuleCollider`** nguyên thủy (hoặc 1 proxy Convex Mesh cực nhẹ `< 64 tris` cho địa hình đặc biệt).
- Các vật trang trí nhỏ (cỏ, hoa, lá, chum trang trí trong tầm không va chạm) **tắt Collider** hoàn toàn.
