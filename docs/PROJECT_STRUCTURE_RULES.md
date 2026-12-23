# Quy Tắc Tổ Chức Thư Mục Bắt Buộc (Workspace & Unity Project)

Tài liệu này khóa chuẩn cấu trúc thư mục cho **toàn bộ kho `unity-agent-workflow/`** và **mọi dự án Unity con nằm trong `projects/<project>/`**. Mọi AI Agent và lập trình viên **BẮT BUỘC tuân thủ nghiêm ngặt** — không tự ý sinh thư mục lẻ tẻ, không copy trùng script dùng chung và không trộn lẫn tài sản AI gen với tài sản chuẩn/làm tay của game.

---

## 1. Phân tách Cấp Root `unity-agent-workflow/` (Bộ Workflow dùng chung)

Kho root chỉ có **4 thư mục chính** + 3 file/folder cấu hình chuẩn:

```text
unity-agent-workflow/
├── AGENTS.md                        # Entry-point duy nhất ở root để Agent tự nạp luật
├── README.md                        # Tổng quan nhanh cho người dùng
├── .agents/
│   └── skills.json                  # Trỏ {"entries":[{"path":"agent/skills"}]} -> auto-discovery cho mọi project con
│
├── docs/                            # TOÀN BỘ TÀI LIỆU (Cả người & Agent đọc tại đây!)
│   ├── WORKSPACE_WORKTREE.md        # Snapshot tự xuất: Git worktree, cây root, 9 skills, scripts & danh sách projects
│   ├── PROJECT_STRUCTURE_RULES.md   # File này — luật phân vùng thư mục
│   ├── WORKFLOW.md                  # Runbook vận hành & Unity CLI
│   ├── REF_TO_LEVEL_PIPELINE.md     # Quy trình 7 bước v2 từ 1 ảnh Ref -> Level Design
│   ├── DECOMPOSITION_PLAYBOOK.md    # Chia nhỏ bài toán & 4 lớp kiến trúc
│   ├── MOBILE_ASSET_STANDARDS.md    # Chuẩn Asset Mobile Android (Tris, Scale, Pivot, LOD, ASTC)
│   ├── VERIFICATION_CONTRACTS.md    # Ngưỡng QA định lượng & RuntimeMetrics
│   ├── AI_REF_PROMPT_TEMPLATES.md   # Mẫu prompt STYLE_ANCHOR cho gen ref
│   └── templates/                   # Mẫu copy khi khởi tạo project Unity mới
│       ├── PROJECT_CONTEXT.template.md
│       ├── STUDIES_TEMPLATE.md
│       ├── game-progress.template.md
│       ├── compare.html
│       └── .gitignore.unity
│
├── agent/                           # TOÀN BỘ HỆ THỐNG CHO AGENT (Skills + Scripts dùng chung)
│   ├── skills/                      # 9 skills u3d-* (tự nạp qua .agents/skills.json)
│   └── scripts/
│       ├── README.md
│       ├── python/                  # 9 script Python dùng chung (validate_pack, export_context_worktree,
│       │                            # rectify_ground_plane, overlay_compare, grid_topdown_plan, crop_ref,
│       │                            # image_to_pbr, compare_captures, build_contact_sheet)
│       └── unity/                   # C# chạy qua `unity command script run` (ngoài Assets/)
│           ├── Checks/              # Dùng chung trực tiếp cho MỌI project: AuditMobileBudget.cs, SampleSceneProbe.cs
│           └── Templates/           # Mẫu khởi tạo: SampleStudyBuilder.cs, SampleTerrainBuilder.cs
│
├── references/                      # Kho tham khảo bên ngoài (vd: jx3d_webgl/)
└── projects/                        # CHỈ CHỨA CÁC PROJECT UNITY ỨNG DỤNG THỰC TẾ
    └── <project-name>/
```

---

## 2. Cấu trúc Bắt buộc của Mọi Project Unity Con (`projects/<project-name>/`)

### 2.1. Ngoài `Assets/` (chỉ chứa thứ đặc thù của riêng project đó)

```text
projects/<project-name>/
├── Assets/                  # Cây Unity chuẩn (xem Mục 2.2)
├── Packages/                # Unity managed (cấm sửa tay manifest.json)
├── ProjectSettings/         # Unity managed (cấm sửa tay ProjectSettings.asset)
├── AgentBuilders/           # CHỈ chứa C# Editor Builder đặc thù của project này (0 domain reload)
│   └── Legacy/              # (Tùy chọn) Lưu trữ builder cũ nếu cần giữ đối chứng
├── docs/                    # CHỈ chứa tài liệu RIÊNG của project này
│   ├── PROJECT_CONTEXT.md   # (Tạo từ docs/templates/PROJECT_CONTEXT.template.md — mô tả kiến trúc & mục tiêu)
│   ├── PROJECT_WORKTREE.md  # (Tự xuất bởi export_context_worktree.py — bản đồ Unity version, scene, Assets/ & _AI_Generated/)
│   └── studies/             # Hồ sơ Study & Level Plan của từng công trình/vùng
└── artifacts/               # Chỉ dữ liệu làm việc & kiểm chứng của riêng project này
    ├── compare.html         # (Copy từ docs/templates/compare.html)
    ├── game-progress.md     # (Tạo từ docs/templates/game-progress.template.md)
    ├── references/          # Ảnh ref gốc, isolated/, multiview/
    ├── qa-baseline/         # Ảnh chuẩn baseline (bảo vệ nguyên vẹn)
    └── qa-runs/             # Ảnh chụp QA từng lượt chạy (gitignored)
```

### 2.2. Bên trong `Assets/` — Chuẩn Unity Production + Tách riêng `Assets/_AI_Generated/`

**NGUYÊN TẮC VÀNG:** Giữ cấu trúc `Assets/` chuẩn Unity cho toàn bộ code/scene/art sản xuất, và **cô lập 100% tài sản do AI tạo ra vào `Assets/_AI_Generated/`** để dễ quản lý, tái gen, kiểm toán và thay thế dần bằng model artist về sau mà không bao giờ ghi đè tài sản làm tay!

```text
Assets/
├── Art/                     # Tài sản mỹ thuật thủ công / nhập từ artist / đã chốt production
│   ├── Materials/
│   ├── Models/
│   ├── Shaders/             # Shader URP / Shader Graph tùy chỉnh của game
│   └── Textures/
├── Audio/                   # SFX, nhạc nền, ambience
├── Data/                    # Dữ liệu cấu hình game (ScriptableObject, JSON catalogs)
│   ├── Layout/              # placement-catalog.json, camera-calibration.json, ground-anchors.json
│   └── Contours/            # Dữ liệu silhouette contour 2.5D JSON (nếu dùng)
├── Prefabs/                 # Prefab gameplay / production chính thức (từ Art/ hoặc đã chốt)
├── Scenes/                  # Toàn bộ Scene phân rõ vai trò
│   ├── Regions/             # Scene vùng chơi chính / Additive Regions
│   ├── Studies/             # Study Scene tách riêng & Graybox Verification Gate
│   └── Legacy/              # (Tùy chọn) Scene cũ giữ làm đối chứng
├── Scripts/                 # Toàn bộ C# Runtime & Editor chính thức của game
│   ├── Runtime/
│   │   ├── Core/
│   │   └── Interaction/
│   └── Editor/
├── Settings/                # URP Pipeline Assets, Renderer Assets, InputSystem, Volumes
│   └── Volumes/
│
└── _AI_Generated/           # ★ KHU CÔ LẬP RIÊNG CHO TOÀN BỘ ASSET DO AI GEN
    ├── Meshes/              # Mesh .asset do AI Builder bake ra (Buildings/, Foliage/, Props/)
    ├── Textures/            # PBR Textures trích xuất / sinh tự động (Architecture/, Terrain/)
    ├── Materials/           # URP/Lit Materials của AI (Architecture/, Graybox/)
    ├── Prefabs/             # Prefab lắp ghép từ AI (Buildings/, Foliage/, Modules/)
    ├── Terrain/             # TerrainData & <= 4 TerrainLayer .asset sinh từ catalog
    └── Legacy_WebGLPort/    # (Tùy chọn) Gói dữ liệu thử nghiệm cũ nếu giữ lại
```

---

## 3. Quy Tắc Cấm Tạo Rác (Anti-Clutter Rules cho AI Agent)

1. **KHÔNG copy trùng script dùng chung vào project con:**
   - Luôn gọi trực tiếp Python tools từ `<workspace-root>/agent/scripts/python/*.py`.
   - Luôn gọi trực tiếp Unity Checks từ `<workspace-root>/agent/scripts/unity/Checks/*.cs` (qua `--file "../../agent/scripts/unity/Checks/AuditMobileBudget.cs"` hoặc đường dẫn tuyệt đối).
   - **Cấm** tạo thêm thư mục `scripts/` hay `AgentScripts/Checks/` bên trong `projects/<name>/`.
2. **KHÔNG tạo thư mục `_Project/` hoặc tên thử nghiệm bừa bãi (`MobilePilot/`, `Test1/`, `TempAssets/`) trong `Assets/`:**
   - Mọi tài sản sinh bởi AI Builder **PHẢI** đặt đúng nhóm bên trong `Assets/_AI_Generated/{Meshes,Textures,Materials,Prefabs,Terrain}/`.
   - Mọi Graybox material **PHẢI** đặt vào `Assets/_AI_Generated/Materials/Graybox/` để dễ loại trừ khỏi bản Build.
   - Mọi file JSON cấu hình layout/calibration đặt vào `Assets/Data/Layout/`; mọi JSON contour đặt vào `Assets/Data/Contours/`.
3. **KHÔNG tạo file C# Builder hay Verification Probe bên trong `Assets/`:**
   - Editor Builder đặc thù của project nằm ngoài `Assets/` tại `projects/<name>/AgentBuilders/`.
   - Probe kiểm chứng chung nằm tại `<workspace-root>/agent/scripts/unity/Checks/`.
4. **Di chuyển file trong `Assets/` BẮT BUỘC bảo toàn GUID:**
   - Mọi thao tác đổi tên/di chuyển tài sản trong `Assets/` phải chạy bằng `AssetDatabase.MoveAsset` trong Unity Editor (không dùng lệnh move ngoài OS bỏ quên `.meta`).
5. **Thay thế dần bằng Art thật (AI → Artist Handoff):**
   - Khi thay một Prefab AI gen (`Assets/_AI_Generated/Prefabs/Buildings/...`) bằng model artist thật, đặt model vào `Assets/Art/Models/` + `Assets/Prefabs/` rồi chỉ cần cập nhật trường `"prefab"` trong `Assets/Data/Layout/placement-catalog.json` — không đụng chạm code hay mất dữ liệu bố cục.
