# Quy Tắc Tổ Chức Thư Mục Chuẩn (Portable Kit & Mọi Dự án Unity 6)

Tài liệu này khóa chuẩn cấu trúc cho **bộ Portable Skill Kit `unity-agent-workflow/`** và **bất kỳ dự án Unity 6 đích nào (`<project>/`)** — không cần lồng dự án game vào bên trong kho skill, không copy trùng script dùng chung và tuyệt đối không làm hỏng tài sản gốc của artist.

---

## 1. Cấu trúc Bộ Skill Portable (`<kit>/` = `unity-agent-workflow/`)

Bộ kit hoạt động độc lập theo chuẩn **Antigravity Plugin (`plugin.json`)** lẫn **`.agents/skills.json`** — thả thẳng vào `~/.gemini/config/plugins/unity-agent-workflow/` (dùng toàn máy) hoặc `<project>/.agents/plugins/unity-agent-workflow/` (dùng theo team repo):

```text
unity-agent-workflow/
├── plugin.json                      # Manifest Antigravity Plugin (name, logo, author, skills/ + rules/ + hooks)
├── hooks.json                       # Antigravity PreToolUse Safety Guard (chặn sửa manifest/ProjectSettings/source gốc, cấm console clear)
├── assets/logo.svg                  # Biểu tượng Plugin 256×256 SVG nền trong suốt
├── .agents/skills.json              # {"entries": [{"path": "skills"}]} — auto-discovery 1 cấp
├── README.md                        # Hướng dẫn cài đặt & tự kiểm
├── rules/AGENTS.md                  # Bộ luật cốt lõi tự nạp khi bật Plugin
├── skills/                          # 18 skills u3d-* phẳng 1 cấp (<= 4.5 KB/skill, 0 file .yaml)
│   ├── skill-router.json            # Bộ định tuyến 3 tầng JSON (6 core + 12 specialized + lessons + styles + packages)
│   ├── README.md
│   └── u3d-*/SKILL.md
├── lessons/                         # Tầng 3: 7 bộ kinh nghiệm kỹ thuật + 3 arch-styles + 5 art-styles (<= 9 KB/file)
│   ├── README.md
│   ├── mesh-and-roof-lessons.md
│   ├── proportion-and-ref-lessons.md
│   ├── pbr-and-weathering-lessons.md
│   ├── layout-spatial-lessons.md
│   ├── unity-cli-and-ops-lessons.md
│   ├── foliage-and-organic-lessons.md
│   ├── terrain-lessons.md
│   ├── arch-styles/{east-asian-classical,european-medieval-fantasy,modern-urban-scifi}.md
│   └── art-styles/{semi-realistic-pbr,handpainted-stylized,anime-cel-toon,lowpoly-flat-minimal,ink-wash-painterly}.md
├── packages/                        # 3 Unity 6 UPM Packages (Single Source of Truth: core math/IRegionController/Samples~ + 3 URP + 3 BIRP shaders)
├── scripts/                         # Out-of-Assets CLI tools (gọi thẳng với --project-path, 0 Domain Reload, KHÔNG copy sang project đích)
│   ├── README.md
│   ├── python/                      # 13 script Python 0 pip dependency (validate_pack, query_asset_catalog, image_to_pbr, verify_terrain_grass_blend, ...)
│   └── unity/{Checks,Tools}/        # 6 C# Checks (BootstrapAiSandbox, VerifySceneGeometry, ...) + 2 C# Tools (AssetStudyTools, LevelAssemblyTools)
└── docs/                            # Đặc tả tinh gọn + templates/ mẫu khởi tạo dự án
    ├── NEW_PROJECT_SETUP.md         # Hướng dẫn setup dự án Unity 6 mới (Type A/B, URP/BIRP, Plugin, UPM, Bootstrap)
    ├── PROJECT_STRUCTURE_RULES.md   # File này
    ├── WORKFLOW.md                  # Runbook Unity 6 CLI, HC-0..HC-3 & phân tách 4 lớp kiến trúc
    ├── REF_TO_LEVEL_PIPELINE.md     # Quy trình 7 chặng từ ảnh Ref -> Level Design
    ├── MOBILE_ASSET_STANDARDS.md    # Chuẩn Asset Mobile Android (Tris, Scale 1.70 m, Pivot, LOD, ASTC)
    ├── VERIFICATION_CONTRACTS.md    # Ngưỡng QA định lượng & RuntimeMetrics
    ├── AI_REF_PROMPT_TEMPLATES.md   # Mẫu prompt STYLE_ANCHOR (Templates 1..5)
    └── templates/                   # Copy sang dự án Unity mới khi cần
```

---

## 2. Cấu trúc Bắt buộc của Mọi Dự án Unity Đích (`<project>/`)

### 2.1. Ngoài `Assets/` (Hỗ trợ Dự án Nhiều Scene — Mỗi Scene 1 Hộp Context Riêng)

```text
<project>/
├── .agents/                    # (Tùy chọn) plugins/unity-agent-workflow/ HOẶC skills.json kế thừa + exclude pipeline không dùng
├── Assets/                     # Cây Unity chuẩn (Mục 2.2)
├── Packages/                   # Unity managed (cấm sửa tay manifest.json)
├── ProjectSettings/            # Unity managed (cấm sửa tay ProjectSettings.asset)
├── AgentBuilders/              # CHỈ chứa C# Editor Builder đặc thù của dự án (ngoài Assets/ -> 0 domain reload)
│   ├── shared/                 # Helper đặc thù dùng chung nội bộ game này (chưa đưa ra <kit>/scripts/)
│   └── scenes/<sceneId>/       # ★ Builder tách riêng cho từng map/scene (không quét sang map khác!)
├── docs/                       # Tài liệu riêng của dự án
│   ├── PROJECT_CONTEXT.md      # Cấu hình toàn game (~1.5 KB, tạo từ templates/PROJECT_CONTEXT.template.md)
│   ├── PROJECT_WORKTREE.md     # Tự xuất bởi export_context_worktree.py (thu gọn Maps/<sceneId>/ thành 1 dòng/map)
│   ├── SCENES_INDEX.json       # ★ Bảng định tuyến toàn bộ scene (< 3 KB, tạo/cập nhật bởi BootstrapAiSandbox.cs)
│   ├── art-direction.md        # Art Direction chung toàn game (HC-0 global; scene riêng chỉ thêm art-override.md nếu đổi biome)
│   └── scenes/<sceneId>/       # ★ HỘP CONTEXT RIÊNG TỪNG SCENE (Agent chỉ mở đúng 1 folder!)
│       ├── SCENE_CONTEXT.md    # Context, spatial lock, tiến độ & handoff riêng scene (<= 4 KB)
│       ├── production-plan.md  # Checklist HC-0..HC-3 riêng của scene
│       ├── art-override.md     # (Tùy chọn) Ghi đè biome/mood riêng cho scene
│       └── studies/            # Blueprint các Hero asset độc bản của scene này
└── artifacts/                  # Dữ liệu làm việc & kiểm chứng của riêng dự án
    ├── compare.html            # Copy từ <kit>/docs/templates/compare.html
    ├── game-progress.md        # (Dự án 1 map / legacy; dự án nhiều map ghi thẳng vào docs/scenes/<sceneId>/SCENE_CONTEXT.md)
    ├── ai-asset-report.md      # ★ Báo cáo AI Asset chung gọn (<= 8 KB KPI + Subtree + Delta + Top 25)
    ├── ai-asset-report.json    # ★ Machine DB đầy đủ (truy vấn qua query_asset_catalog.py --mode report)
    ├── catalog/                # Thumbnail contact sheets chung của thư viện gốc
    ├── references/<sceneId>/   # Ảnh ref, turnaround tách riêng theo scene
    ├── qa-baseline/<sceneId>/  # Ảnh chuẩn baseline tách riêng theo scene (bảo vệ nguyên vẹn)
    └── qa-runs/<sceneId>/      # Ảnh chụp QA tạm theo scene (gitignored)
```

### 2.2. Bên trong `Assets/` — Chuẩn Cô lập `Assets/_AI_Generated/` cho CẢ HAI Loại Dự án

**NGUYÊN TẮC VÀNG (DESIGN-FIRST & AGENT READ-ONLY):**
1. **Agent KHÔNG bao giờ sửa trực tiếp tài sản gốc của artist** (`Assets/Art/`, `Assets/ArtResources/`, `Assets/Prefabs/`, `Assets/Terrain_Data/`). *(Các chỉnh sửa thủ công của chính người dùng như `Core.prefab` được giữ nguyên, Agent không can thiệp.)*
2. **TẠM VÔ HIỆU HÓA BƯỚC OPTIMIZE / COPY-OPTIMIZE TRONG GIAI ĐOẠN LEVEL DESIGN (Design-First):** Khi làm Level Design (Stage 1–3) trên kho asset có sẵn, **xếp thẳng asset gốc từ source vào scene ở chế độ read-only** qua `<kit>/scripts/unity/Tools/LevelAssemblyTools.cs` (bọc `Slot_<Id>` giữ chuẩn Z-up & `pivotMinY`) — **KHÔNG copy, KHÔNG clone material, KHÔNG decimate/tạo `OPT_*`**. Chỉ tạo mới asset trong `Assets/_AI_Generated/` khi thật sự thiếu mẫu (`GAP`) và được duyệt. Bước Copy-Before-Optimize vào `Shared/Optimized/` chỉ mở lại khi người dùng chốt Level Design đẹp và yêu cầu chạy **Optimization Pass** riêng!
3. **Bắt buộc tự QA trước khi trình User (`VerifySceneGeometry.cs` + 7-Point Visual Self-Audit):** Mọi thay đổi trong `Assets/_AI_Generated/` đều xuất lại `artifacts/ai-asset-report.md` & `.json`, và mọi checkpoint đều phải qua tự kiểm hình học + tự kiểm ảnh trước khi gửi feedback.

#### A. Loại A — Dự án Greenfield / Tự gen từ đầu (URP Mobile)
```text
Assets/
├── Art/{Materials,Models,Shaders,Textures}/   # Tài sản thủ công / đã chốt production
├── Audio/
├── Data/{Layout,Contours}/                    # Catalog bố cục & 2.5D contours
├── Prefabs/                                   # Prefab gameplay / production chính thức
├── Scenes/{Regions,Studies,Legacy}/
├── Scripts/{Runtime,Editor}/
├── Settings/{Volumes}/
└── _AI_Generated/                             # ★ KHU CÔ LẬP AI (phẳng hoặc chia theo <Map> / Generated+Optimized)
    ├── Meshes/  Textures/  Materials/{Graybox}/  Prefabs/{Buildings,Foliage,Modules}/
    └── Terrain/
```

#### B. Loại B — Dự án Production Có Sẵn Thư Viện Asset (`BIRP` hoặc `URP`, Hỗ trợ 1 → 100+ Scenes)
Giữ nguyên **100% READ-ONLY** toàn bộ thư mục gốc của team (`ArtResources/`, `Scenes/`, `Terrain_Data/`, `Prefabs/`, `Editor/`...) và khởi tạo 2 tầng cô lập (**`Shared/`** tái sử dụng toàn game + **`Maps/<sceneId>/`** đóng hộp từng scene) bằng `<kit>/scripts/unity/Checks/BootstrapAiSandbox.cs`:

```text
Assets/_AI_Generated/
├── Data/Catalogs/                             # ★ Dùng chung toàn game: asset-library-summary.json (< 6 KB), catalog.json, ai-asset-manifest.json
├── Shared/                                    # ★ Tài sản AI dùng lại cho NHIỀU map (nhà phổ thông, cây, đá, tường, vật liệu)
│   ├── Optimized/{Meshes,Textures,Materials,Prefabs}/   # Bản COPY & TỐI ƯU từ thư viện gốc (KHÔNG sửa bản gốc!)
│   ├── Generated/{Meshes,Textures,Materials,Prefabs}/   # Asset AI tự tạo mới dùng lại đa map
│   └── Materials/Graybox/                               # Vật liệu Graybox dùng cho Tri-View Overlay Gate
└── Maps/<sceneId>/                            # ★ HỘP CÔ LẬP 100% CHO TỪNG SCENE (Agent chỉ đụng đúng 1 map!)
    ├── Scenes/                                # <SceneName>.unity, <SceneName>_GrayboxGate.unity, Studies/
    ├── Data/                                  # camera-calibration.json, ground-anchors.json, spatial-constraints.json, placement-catalog.json, terrain-mask.json
    ├── Terrain/                               # TerrainData & <= 4 TerrainLayer riêng của map này
    └── UniqueAssets/                          # Chỉ Landmark độc bản của riêng map này (nếu có)
```

> **Quy tắc chống loãng Context cho Multi-Scene:** Khi làm việc trên scene `<sceneId>`, Agent chỉ đọc `docs/PROJECT_CONTEXT.md` + `docs/SCENES_INDEX.json` + đúng `docs/scenes/<sceneId>/{SCENE_CONTEXT.md,production-plan.md}` và chỉ thao tác trong `Assets/_AI_Generated/Maps/<sceneId>/` + `Shared/`. Tuyệt đối không quét chéo sang `docs/scenes/<map-khác>/` hay `Maps/<map-khác>/` (trừ khi ghép biên `neighbors` trong `u3d-world-expansion`).

---

## 3. Quy Tắc Chống Tạo Rác (Anti-Clutter Rules)

1. **KHÔNG copy trùng script dùng chung vào dự án đích:** Luôn gọi trực tiếp `<kit>/scripts/python/*.py` và `<kit>/scripts/unity/Checks/*.cs` (cấm tạo `scripts/` hay `AgentScripts/Checks/` trùng trong `<project>/`).
2. **KHÔNG dùng tên thư mục thử nghiệm bừa bãi (`_Project/`, `Test1/`, `TempAssets/`) trong `Assets/`:** Mọi tài sản AI đặt đúng trong `Assets/_AI_Generated/`; Graybox materials đặt trong `Assets/_AI_Generated/Materials/Graybox/`.
3. **KHÔNG đặt Editor Builder hay Verification Probe bên trong `Assets/`:** Builder đặc thù đặt ở `<project>/AgentBuilders/`; Check dùng chung nằm ở `<kit>/scripts/unity/Checks/`.
4. **Di chuyển file trong `Assets/` BẮT BUỘC bảo toàn GUID:** Luôn dùng `AssetDatabase.MoveAsset` trong Unity Editor (không move thủ công ngoài OS làm rách `.meta`).
5. **Thay thế dần bằng Art thật (AI → Artist Handoff):** Đặt model artist mới vào `Assets/Art/` + `Assets/Prefabs/` rồi đổi trường `"prefab"` trong `placement-catalog.json` — không đụng code bố cục. Luôn chạy `ExportAiAssetReport.cs` sau mọi thay đổi trong `Assets/_AI_Generated/`.
6. **Thăng hạng Script/Shader Dùng chung ra `<kit>/scripts/` hoặc `<kit>/packages/` sau khi User xác nhận:** Sau khi thử nghiệm thành công trong `<project>/AgentBuilders/` và **người dùng xác nhận ổn**, tách bỏ hardcode riêng của dự án rồi lưu công cụ CLI ngoài `Assets/` vào `<kit>/scripts/{python,unity/Checks,unity/Tools}/`, hoặc lưu Runtime C#/Shader/Builder mẫu vào `<kit>/packages/com.vanch.u3d-workflow.{core,birp,urp}/` (nguồn duy nhất, không tạo bản copy mirror).
