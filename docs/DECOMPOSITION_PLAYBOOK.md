# Decomposition Playbook (Chia nhỏ vấn đề cho Unity 6 AI Workflow)

Tài liệu này quy chuẩn hóa nguyên tắc cốt lõi rút ra từ dự án `jx3d` khi chuyển sang **Unity 6 (URP Render Graph + `unity-cli` + `com.unity.pipeline`)**: **mọi bài toán lớn phải được bẻ nhỏ thành từng lát cắt kiểm chứng được độc lập trước khi ghép vào hệ thống chung.**

---

## 1. Chia theo chặng (Vertical-Slice Stage Gates)

Không dựng toàn bộ bản đồ, hệ thống hay game trong một lượt. Đi qua từng chặng theo thứ tự và **chỉ chuyển chặng khi cổng nghiệm thu đạt**:

| Chặng | Phạm vi nhỏ nhất | Đầu ra bắt buộc | Cổng chuyển chặng (Done Gate) |
| --- | --- | --- | --- |
| **0. Contract** | Dự án Unity 6 URP, `CoordBridge`, `WorldClock`, Rendering Layer Masks, Global Scale & Mobile Budget ([MOBILE_ASSET_STANDARDS.md](MOBILE_ASSET_STANDARDS.md)) | `PROJECT_CONTEXT.md` đã điền đủ, trần Tris/Texture Mobile đã chốt | `0` console error, có Git restore point |
| **1. Multi-View Ref & Asset Isolation** | 1 ảnh gốc → góc nhìn đa chiều + danh mục tài sản + gen lại ảnh ref rõ nét từng prop/nhà bị che | `docs/studies/<name>.md` + `artifacts/references/isolated/` + `AssetManifest` | Tách rõ **quan sát** vs **suy diễn**; mọi kích thước tuân thủ thước `1.70 m` |
| **2. Part-by-Part Clean Mesh & Texture** | Tách công trình thành từng Part (`Foundation` skirt `-0.4 m`, `Wall`, `Frame`, `Roof`, `Trim`) | Mesh `.asset` (GUID-safe) + Trim Sheet/ASTC + `LODGroup` + `BoxCollider` → Assembly Prefab trong `Scenes/Studies/` | Đạt **đúng trần Tris Mobile** + Contact Sheet + 6 trục thị giác |
| **3. Unity Terrain (Sculpt → Paint)** | Ground thế giới dùng Unity Terrain (`<= 4` `TerrainLayer` 1-pass Mobile) | `TerrainData` đã **Sculpt heightmap trước** rồi **Paint splatmap sau** | Cao độ sân/đường phẳng khớp thước tỷ lệ; `drawInstanced = true` |
| **4. Graybox Scale Blockout** | Đặt khối proxy / LOD2 lên Terrain đã sculpt | Chụp kiểm tra góc camera tham chiếu & góc chơi | Tỷ lệ công trình, đường đi & khoảng trống khớp 100% |
| **5. Level Assembly & Expansion** | Gắn Assembly Prefab theo Placement Catalog, Grounding, Foliage Instancing, Lighting/NavMesh | `IRegionController` (Additive Scene) với seed độc lập | Không hở chân trên Terrain; không lệch RNG vùng cũ |
| **6. Mobile QA & Budget Audit** | `AuditMobileBudget.cs` + `SampleSceneProbe.cs` + Play-mode Loop + Build Report | Báo cáo EditMode/PlayMode + ảnh diff/contact sheet + `artifacts/game-progress.md` | Đạt đủ trần Tris/Batch/VRAM Mobile Android & bất biến thị giác |

> **Luật chống làm lại:** Không tinh chỉnh vật liệu khi blockout/camera còn sai. Không nhân rộng 30 công trình hay 100 cây khi **1 mẫu đại diện** chưa đạt silhouette và bóng đổ.

---

## 2. Chia theo ranh giới kiến trúc (Data ≠ Geometry ≠ Placement ≠ Probe)

Tách 4 lớp này thành các file/thư mục tách biệt để sửa 1 lớp không kéo gãy 3 lớp còn lại:

| Lớp | Nơi đặt | Chỉ sở hữu | Không được chứa |
| --- | --- | --- | --- |
| **1. Data Catalog** | `Assets/_Project/Data/` (`ScriptableObject` hoặc JSON) | Tọa độ anchor, kích thước, stature, weather preset, camera preset, manifest | Logic dựng mesh, logic render |
| **2. Asset Factory / Builder** | `AgentScripts/Builders/*.cs` (ngoài `Assets/`) | Sinh Mesh `.asset` (giữ nguyên GUID), gán URP Lit/Shader Graph material, Collider, `LODGroup`, Rendering Layer Masks, cờ `includePresentation` | Vị trí world trong `MainWorld`, logic gameplay, đế trưng bày gắn cứng |
| **3. Placement & Region** | `Assets/_Project/Scenes/Regions/*.unity` + `IRegionController` | Transform đặt Prefab vào world, địa hình nối biên, ánh sáng/Volume vùng, exclusion zone, NavMesh | Code dựng lại hình học tĩnh lúc runtime |
| **4. Verification Probe** | `AgentScripts/Checks/*.cs`, `Assets/Tests/EditMode/`, `Assets/Tests/PlayMode/` | Đọc `RuntimeMetrics`, ép kịch bản (`ScenarioRunner`), đo tiếp xúc/va chạm/replay, xuất JSON | Không để lại log tạm hay hook debug bừa bãi trong script production |

---

## 3. Chia bài toán kiểm chứng theo tháp tốc độ (Test Decomposition)

Thay vì nhồi mọi thứ vào 1 lần bấm Play nặng nề, tách bài kiểm chứng thành 4 tầng chạy từ nhanh đến nặng:

1. **Tầng A — Static & Pack Checks (~1 giây, không cần Unity):**
   - `python .skill/scripts/validate_pack.py --self-test`
   - `python scripts/compare_captures.py --self-test`
   - `python scripts/build_contact_sheet.py --self-test`
   - `unity command script run --dry-run` cho các Builder/Check ngoài `Assets/`.
2. **Tầng B — Pure-Logic EditMode Tests (~1–3 giây, không cần Play Mode / GPU):**
   - Tương đương `verify-wildlife.mjs` (Node SSR) bên `jx3d`.
   - Kiểm tra toán `CoordBridge`, mô phỏng đàn thú 300s × 3 seed + replay bit-for-bit, lịch trình NPC thuần logic, ràng buộc Catalog.
3. **Tầng C — Engine/Physics/Visual PlayMode Loop (từ chục giây đến vài phút):**
   - Kiểm tra va chạm thật, raycast tiếp xúc đế chân (< 5–9 mm), IK/trượt chân/socket đạo cụ, chuyển đổi trạng thái hình ảnh (**Reversible + Delta invariants** qua `compare_captures.py`), xoay camera 4×90°, và xuất **Contact Sheet** (`build_contact_sheet.py`).
4. **Tầng D — Platform Build & Web Verification (theo milestone):**
   - Player Build, Build Report, `optimize-web` (Brotli/Gzip, KTX2, Addressables, Chrome + Safari) và `craft-game-floors` Scorecard.

---

## 4. Chia nhỏ khâu chẩn đoán & duyệt hình ảnh (One-Variable Isolation)

### Khi tối ưu hiệu năng hoặc sửa lỗi render
Chỉ đổi **1 biến duy nhất** trên cùng 1 camera preset, `WorldClock`, Quality Tier và độ phân giải:
1. Kiểm `console status` / `console get --since <cursor>` → loại bỏ lỗi shader/script trước.
2. Cách ly Pass/Volume: tắt tạm Volume/Post hoặc từng `ScriptableRendererFeature` (Planar Reflection / Rain Catchment) để đo đúng phần gây lỗi hoặc tốn GPU.
3. Cách ly Fill-rate / Overdraw: hạ tạm Render Scale còn 50% — nếu GPU time giảm mạnh, nút thắt là pixel/overdraw (thường do lá alpha-test).
4. Cách ly Culling: chụp góc quay lưng lại vùng đông vật thể để kiểm tra Frustum/Occlusion Culling và `LODGroup`.
5. Cách ly CPU: đo `GC.Alloc` từng frame trong vòng lặp Wildlife/NPC (mục tiêu ≈ 0 B/frame).

### Khi duyệt nhiều asset hoặc nhiều góc nhìn
- Không bắt người hoặc AI mở hàng chục ảnh rời rạc.
- Dùng `scripts/build_contact_sheet.py` gom:
  - **1 Study Building / Prop** → lưới 2×2 hoặc 1×4 (`front`, `quarter`, `side`, `rear` + `cutaway`).
  - **Nhiều NPC / Prop** → lưới `7×5` (hoặc `5×N`) kèm nhãn ID & chiều cao, cộng thêm 1 ảnh **Scale Lineup** đặt cạnh nhau ở cùng tỷ lệ.
- Dùng `artifacts/compare.html` để kéo so trực tiếp `reference` vs `capture` ở 3 chế độ (`slide` / `mix` / `diff`) theo từng vùng zoom.

---

## 5. Chia quyền sở hữu khi làm song song hoặc qua nhiều phiên

- **1 Git Worktree = 1 Unity Editor:** Luôn gắn `--project-path <path>` trên mọi lệnh `unity command`. Không bao giờ điều khiển Editor đang mở ở worktree khác.
- **Tách quyền sở hữu file trước khi chạy song song:** Mỗi luồng phụ trách riêng 1 Study Prefab, 1 Additive Scene, hoặc 1 script `AgentScripts/`.
- **1 Integration Owner duy nhất** cho các hợp đồng dùng chung: `CoordBridge`, `WorldClock`, URP Rendering Layer Masks, `QualityProfile`, `MainWorld` camera bounds và `docs/PROJECT_CONTEXT.md`.
- **Bàn giao gọn sau mỗi lát cắt:** Cập nhật `artifacts/game-progress.md` theo đúng lát cắt vừa xong (phạm vi, file đổi, bằng chứng, giới hạn còn lại, lát cắt tiếp theo).
