# Quy Tắc Tổ Chức Thư Mục Chuẩn (Portable Kit & Mọi Dự án Unity 6)

Tài liệu này khóa chuẩn cấu trúc cho **bộ Portable Skill Kit `unity-agent-workflow/`** và **bất kỳ dự án Unity 6 đích nào (`<project>/`)** — không cần lồng dự án game vào bên trong kho skill, không copy trùng script dùng chung và tuyệt đối không làm hỏng tài sản gốc của artist.

---

## 1. Cấu trúc Bộ Skill Portable (`<kit>/` = `unity-agent-workflow/`)

Bộ kit hoạt động độc lập theo chuẩn **Antigravity Plugin (`plugin.json`)** lẫn **`.agents/skills.json`** — thả thẳng vào `~/.gemini/config/plugins/unity-agent-workflow/` (dùng toàn máy) hoặc `<project>/.agents/plugins/unity-agent-workflow/` (dùng theo team repo):

```text
unity-agent-workflow/
├── plugin.json                      # Manifest Antigravity Plugin (auto-load skills/ + rules/AGENTS.md)
├── .agents/skills.json              # {"entries": [{"path": "skills"}]} — auto-discovery 1 cấp
├── AGENTS.md                        # Entry-point gọn khi mở trực tiếp repo kit
├── README.md                        # Hướng dẫn cài đặt & tự kiểm
├── rules/AGENTS.md                  # Bộ luật cốt lõi tự nạp khi bật Plugin
├── skills/                          # 20 skills u3d-* phẳng 1 cấp (<= 6 KB/skill, 0 file .yaml)
│   ├── skill-router.json            # Bộ định tuyến 3 tầng JSON (6 core + 14 specialized + lessons + styles)
│   ├── README.md
│   └── u3d-*/SKILL.md
├── lessons/                         # Tầng 3: 6 bộ kinh nghiệm kỹ thuật + 3 arch-styles + 5 art-styles (<= 12 KB/file)
│   ├── README.md
│   ├── mesh-and-roof-lessons.md
│   ├── proportion-and-ref-lessons.md
│   ├── pbr-and-weathering-lessons.md
│   ├── layout-and-unity-cli-lessons.md
│   ├── foliage-and-organic-lessons.md
│   ├── terrain-lessons.md
│   ├── arch-styles/{east-asian-classical,european-medieval-fantasy,modern-urban-scifi}.md
│   └── art-styles/{semi-realistic-pbr,handpainted-stylized,anime-cel-toon,lowpoly-flat-minimal,ink-wash-painterly}.md
├── scripts/                         # Bộ công cụ dùng chung (gọi thẳng với --project-path, KHÔNG copy sang project đích)
│   ├── README.md
│   ├── python/                      # 12 script Python 0 pip dependency (gồm query_asset_catalog.py)
│   └── unity/{Checks,Templates}/    # 4 C# Checks + 2 C# Starter Templates + 2 URP Mobile Shaders (ngoài Assets/)
└── docs/                            # 6 tài liệu đặc tả tinh gọn + templates/ mẫu khởi tạo dự án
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

### 2.1. Ngoài `Assets/` (chỉ chứa thứ đặc thù của riêng dự án)

```text
<project>/
├── .agents/                 # (Tùy chọn) plugins/unity-agent-workflow/ HOẶC skills.json kế thừa + exclude pipeline không dùng
├── Assets/                  # Cây Unity chuẩn (Mục 2.2)
├── Packages/                # Unity managed (cấm sửa tay manifest.json)
├── ProjectSettings/         # Unity managed (cấm sửa tay ProjectSettings.asset)
├── AgentBuilders/           # CHỈ chứa C# Editor Builder đặc thù của dự án (ngoài Assets/ -> 0 domain reload)
├── docs/                    # Tài liệu riêng của dự án
│   ├── PROJECT_CONTEXT.md   # Tạo từ <kit>/docs/templates/PROJECT_CONTEXT.template.md
│   ├── PROJECT_WORKTREE.md  # Tự xuất bởi <kit>/scripts/python/export_context_worktree.py --project <project>
│   └── studies/             # Hồ sơ <map>-production-plan.md & Study từng công trình/vùng
└── artifacts/               # Dữ liệu làm việc & kiểm chứng của riêng dự án
    ├── compare.html         # Copy từ <kit>/docs/templates/compare.html
    ├── game-progress.md     # Tạo từ <kit>/docs/templates/game-progress.template.md
    ├── ai-asset-report.md   # ★ Báo cáo AI Asset chung (tự xuất sau MỌI thay đổi trong _AI_Generated/)
    ├── ai-asset-report.json # ★ Machine-readable AI Asset Ledger & Change Delta
    ├── catalog/             # Thumbnail contact sheets & báo cáo chỉ mục thư viện asset sẵn có
    ├── references/          # Ảnh ref gốc, isolated/, multiview/
    ├── qa-baseline/         # Ảnh chuẩn baseline (bảo vệ nguyên vẹn)
    └── qa-runs/             # Ảnh chụp QA từng lượt chạy (gitignored)
```

### 2.2. Bên trong `Assets/` — Chuẩn Cô lập `Assets/_AI_Generated/` cho CẢ HAI Loại Dự án

**NGUYÊN TẮC VÀNG (BẤT DI BẤT DỊCH):**
1. **Không bao giờ sửa trực tiếp tài sản gốc của artist** (`Assets/Art/`, `Assets/ArtResources/`, `Assets/Prefabs/`, `Assets/Terrain_Data/`). Mọi nhu cầu tối ưu/biên tập (bọc Prefab chuẩn pivot đáy `Y=0`, thêm `LODGroup`, thay `MeshCollider` bằng `BoxCollider`/`CapsuleCollider`, bật `GPU Instancing`, đổi shader BIRP↔URP, nén/resize texture, nhân bản `TerrainData`) **PHẢI copy/clone sang `Assets/_AI_Generated/Optimized/` (hoặc `Assets/_AI_Generated/Terrain/`) trước rồi mới sửa bản copy**.
2. **Mọi thay đổi trong `Assets/_AI_Generated/` PHẢI xuất lại báo cáo chung** (`artifacts/ai-asset-report.md` & `.json`) qua `<kit>/scripts/unity/Checks/ExportAiAssetReport.cs`.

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

#### B. Loại B — Dự án Production Có Sẵn Thư Viện Asset (`BIRP` hoặc `URP`)
Giữ nguyên **100% READ-ONLY** toàn bộ thư mục gốc của team (`ArtResources/`, `Scenes/`, `Terrain_Data/`, `Prefabs/`, `Editor/`...) và gom **TOÀN BỘ** dữ liệu, asset tối ưu, asset tự gen, terrain, graybox và scene AI vào một sandbox duy nhất:

```text
Assets/_AI_Generated/
├── Data/{Catalogs,Layout,Contours}/           # asset-library-catalog.json, ai-asset-manifest.json, layout & contours
├── Generated/{Meshes,Textures,Materials,Prefabs}/   # Asset AI tạo mới 100% cho hạng mục thiếu (Gap Assets)
├── Optimized/{Meshes,Textures,Materials,Prefabs}/   # ★ Bản COPY & TỐI ƯU từ thư viện gốc (KHÔNG sửa bản gốc!)
├── Terrain/<MapName>/                         # TerrainData & <= 4 TerrainLayer (hoặc clone layer) của AI
├── Materials/Graybox/                         # Vật liệu Graybox dùng cho Direct-Overlay Verification Gate
└── Scenes/{Regions,Studies,Legacy}/           # Scene AI hoàn chỉnh & Study/Graybox scenes
```

---

## 3. Quy Tắc Chống Tạo Rác (Anti-Clutter Rules)

1. **KHÔNG copy trùng script dùng chung vào dự án đích:** Luôn gọi trực tiếp `<kit>/scripts/python/*.py` và `<kit>/scripts/unity/Checks/*.cs` (cấm tạo `scripts/` hay `AgentScripts/Checks/` trùng trong `<project>/`).
2. **KHÔNG dùng tên thư mục thử nghiệm bừa bãi (`_Project/`, `Test1/`, `TempAssets/`) trong `Assets/`:** Mọi tài sản AI đặt đúng trong `Assets/_AI_Generated/`; Graybox materials đặt trong `Assets/_AI_Generated/Materials/Graybox/`.
3. **KHÔNG đặt Editor Builder hay Verification Probe bên trong `Assets/`:** Builder đặc thù đặt ở `<project>/AgentBuilders/`; Check dùng chung nằm ở `<kit>/scripts/unity/Checks/`.
4. **Di chuyển file trong `Assets/` BẮT BUỘC bảo toàn GUID:** Luôn dùng `AssetDatabase.MoveAsset` trong Unity Editor (không move thủ công ngoài OS làm rách `.meta`).
5. **Thay thế dần bằng Art thật (AI → Artist Handoff):** Đặt model artist mới vào `Assets/Art/` + `Assets/Prefabs/` rồi đổi trường `"prefab"` trong `placement-catalog.json` — không đụng code bố cục. Luôn chạy `ExportAiAssetReport.cs` sau mọi thay đổi trong `Assets/_AI_Generated/`.
6. **Thăng hạng Script Dùng chung ra `<kit>/scripts/` sau khi User xác nhận:** Sau khi thử nghiệm một script trong `<project>/AgentBuilders/` (hoặc script tiện ích) thành công và **người dùng xác nhận cách làm đó là ổn**, kiểm tra tính tái sử dụng đa dự án — nếu dùng chung được, tách bỏ hardcode riêng của map/dự án rồi **lưu ra `<kit>/scripts/{python,unity/Checks,unity/Templates}/`**, ghi vào `<kit>/scripts/README.md` và skill tương ứng để mọi dự án sau dùng lại trực tiếp (không viết lại từ đầu).
