# Unity 6 Agent Workflow Kit v4.7 (`unity-agent-workflow`)

Bộ **Portable Skill Pack & Antigravity Plugin** khép kín cho quy trình thiết kế Level, tạo Asset 3D Mobile **100% Blender-Only → Cycles PBR → 3-LOD FBX**, **Unified Dual-Mode Hybrid DAG Orchestrator (`scripts/orchestrator/`, 100% `gemini-4-neon`, 10 Roles / 7-Stage 0-token `qa_precheck.py` + `tool-registry.json` + Auto-Intake & Multi-Map Batch Queue) + Blind QA Sandbox 6 lớp cô lập**, `hooks.json` PreToolUse Safety Guard, tối ưu kho Asset sẵn có không phá bản gốc (BIRP & URP), và tích hợp plugin chính chủ **Unity (`using-unity` + `unity-pipeline`)** trên **Unity 6**.

> **Thiết kế Độc lập (Zero Project Nesting):** Kho này **chỉ chứa bộ skill, kinh nghiệm, script và tài liệu chuẩn** — mang thả thẳng vào **bất kỳ dự án Unity nào** mà không cần lồng project game vào làm thư mục con.

---

## 1. Cấu trúc Bộ Skill Portable

```text
unity-agent-workflow/
├── plugin.json                  # Manifest Antigravity Plugin gốc (name, logo, author, skills + rules + hooks + MCP App)
├── hooks.json                   # Antigravity PreToolUse safety guard (chặn sửa manifest/ProjectSettings/source gốc, cấm console clear, Human Gate git push)
├── mcp_config.json              # Antigravity MCP App Dashboard thuần Python stdlib (0 Node/npm) -> Side Pane & Full-Page Sidebar
├── assets/logo.svg              # Biểu tượng Plugin 256×256 SVG nền trong suốt (tương thích Light & Dark theme)
├── .agents/skills.json          # Đăng ký auto-discovery 1 cấp cho workspace/inherits
├── rules/AGENTS.md              # Bộ luật cốt lõi tự nạp khi bật Plugin
├── skills/                      # 18 skills phẳng 1 cấp (6 Core + 12 Specialized, <= 4.5 KB/skill)
│   ├── skill-router.json        # Bộ định tuyến 3 tầng JSON (Core -> Specialized -> Lessons, Styles, Packages & Official Unity Plugin)
│   ├── README.md                # Mục lục 18 skills & kiến trúc 3 tầng
│   └── u3d-*/SKILL.md
├── lessons/                     # Tầng 3: Kinh nghiệm thực chiến xuyên dự án (<= 9 KB/file, 58 lessons)
│   ├── README.md
│   ├── biome-recipes.md         # 7 công thức sinh cảnh (HC-0 bake vào art-direction.md)
│   ├── mesh-and-roof-lessons.md # L-MESH-01..18 (mái đa khối, UV song song, Pre-UV, semantic LOD, 1-Atlas shader, snow-cap ridge clearance)
│   ├── proportion-and-ref-lessons.md # L-REF-01..06 (5 góc 2A+2B, Overlay 50/50 khóa bệ đá, 16:9 RT, turnaround-first)
│   ├── pbr-and-weathering-lessons.md # L-PBR-01..07 (weathering, eave trim lock, ASTC, _MainTex_ST, continuous curbs, WeatheredArch 0-tri)
│   ├── layout-spatial-lessons.md     # L-LAY-01..11 (world3d, plausibility, road-graph, frontage, 4-angle turntable, wall/fence seams)
│   ├── unity-cli-and-ops-lessons.md  # L-CLI-01..07 (Unity 6 CLI/pipeline, Design-First, Hash128, Multi-Scene, Pre-HC Self-QA, ask_question, Official Unity Plugin)
│   ├── foliage-and-organic-lessons.md # L-FOL-01..09 (#FFFFFF 0%-twig cutout, S-curve, FBM grass DetailRenderMode.Grass, archetype silhouettes)
│   ├── terrain-lessons.md       # L-TER-01..08 (Gaussian coast, ref PBR, cliff > 40°, anti-tile, live Contact AO & _TerrainColorMap)
│   ├── arch-styles/             # 6 thể loại kiến trúc (chỉ nạp đúng 1 style đang làm!)
│   │   ├── east-asian-classical.md
│   │   ├── wuxia-jiangnan-town.md
│   │   ├── wuxia-frontier-desert.md
│   │   ├── wuxia-nomad-tribal.md
│   │   ├── european-medieval-fantasy.md
│   │   └── modern-urban-scifi.md
│   └── art-styles/              # 5 phong cách thị giác (mix 1 Primary + 1–2 Secondary tại HC-0 -> art-direction.md)
│       ├── semi-realistic-pbr.md
│       ├── handpainted-stylized.md
│       ├── anime-cel-toon.md
│       ├── lowpoly-flat-minimal.md
│       └── ink-wash-painterly.md
├── packages/                    # 3 Unity 6 UPM Packages (Single Source of Truth: core math/interface + 8 shaders URP/BIRP)
│   ├── com.vanch.u3d-workflow.core/ # WorkflowMath, IRegionController, Samples~/Builders/
│   ├── com.vanch.u3d-workflow.birp/ # 3 shaders BIRP: TerrainAntiTile, TerrainGrassBlended, FoliageCutout
│   └── com.vanch.u3d-workflow.urp/  # 5 shaders URP 6: TerrainAntiTile, TerrainGrassBlended, FoliageCutout, WeatheredArch, OrthoSafeMist
├── scripts/                     # Out-of-Assets CLI tools (0 Domain Reload, chạy với mọi --project-path)
│   ├── README.md
│   ├── tool-registry.json       # ★ Danh mục 27 tool đã kiểm định (<= 7 KB) tự bơm vào prompt Builder theo role
│   ├── orchestrator/            # ★ Điều phối Dual-Mode UI + CLI + DAG + Batch (run_pipeline.ps1, dag_scheduler.py, batch_runner.py, qa_precheck.py 0-token, 10 roles / 7 qa-skills)
│   ├── mcp/                     # ★ Live CLI & Context MCP App Dashboard thuần Python (`u3d_workflow_mcp.py` + `dashboard_app.html`, 0 Node/npm)
│   ├── blender/                 # Thư viện u3d_blender_lib/ (incl. arch_primitives.py) + blender_asset_template.py (Cycles PBR + 3-LOD FBX + studio render)
│   ├── python/                  # 19 công cụ Python (validate_pack, u3d_pretool_guard, intake_map_folder, register_shared_asset, lint_shaders, overlay_compare, ...)
│   └── unity/
│       ├── Checks/              # 6 C# Checks ngoài Assets/ (BootstrapAiSandbox, VerifySceneGeometry, IndexAssetLibrary, ExportAiAssetReport, AuditMobileBudget, SampleSceneProbe)
│       └── Tools/               # 4 C# Tools ngoài Assets/: AssetStudyTools, LevelAssemblyTools, FloraAndTerrainTools, QaCaptureAndInspectTools
└── docs/                        # Đặc tả v4.7 (NEW_PROJECT_SETUP, AGY_DISPATCH_BRIDGE, WORKFLOW_V4_5_TO_V4_7_HANDOFF_REPORT, ...) + mẫu khởi tạo dự án
    ├── NEW_PROJECT_SETUP.md     # ★ Hướng dẫn đầy đủ setup dự án Unity 6 mới (Type A/B, URP/BIRP, Plugin, UPM, Bootstrap)
    ├── PROJECT_STRUCTURE_RULES.md
    ├── MOBILE_ASSET_STANDARDS.md
    ├── AI_REF_PROMPT_TEMPLATES.md
    ├── REF_TO_LEVEL_PIPELINE.md
    ├── WORKFLOW.md
    ├── VERIFICATION_CONTRACTS.md
    └── templates/               # Copy sang dự án Unity mới (.gitignore.unity, SCENE_CONTEXT, SCENES_INDEX, art-direction, production-plan, ...)
```

---

## 2. Cách mang vào Bất kỳ Dự án Unity nào (3 Cách Cài Đặt)

### Cách A — Cài Global Plugin dùng chung cho MỌI project trên máy *(Khuyến nghị)*
Copy hoặc `git clone` kho này vào thư mục plugin toàn cục của Antigravity:
```powershell
git clone https://github.com/vanch04/unity-agent-workflow.git "$env:USERPROFILE\.gemini\config\plugins\unity-agent-workflow"
```
→ Mở bất kỳ dự án Unity nào, Agent tự động nạp `rules/AGENTS.md` + 18 skills `u3d-*` ngay lập tức.

### Cách B — Thả trực tiếp vào 1 Dự án Unity cụ thể (Team VCS / Git Submodule)
Đặt vào `.agents/plugins/unity-agent-workflow/` ở thư mục gốc dự án Unity của team:
```bash
git submodule add https://github.com/vanch04/unity-agent-workflow.git .agents/plugins/unity-agent-workflow
```

### Cách C — Kế thừa qua `.agents/skills.json` (có thể ẩn skill pipeline không dùng)
Giữ kho này ở bất kỳ đâu trên máy, rồi tạo `<YourUnityProject>/.agents/skills.json`:
```json
{
  "inherits": [
    {
      "path": "/absolute/path/to/unity-agent-workflow/.agents/skills.json",
      "exclude": ["u3d-birp-rendering"]
    }
  ]
}
```
*(Đổi `"exclude"` sang `["u3d-urp-rendering"]` nếu dự án dùng Built-in Render Pipeline; thêm `"u3d-mobile-optimization"` vào `"exclude"` chỉ khi dự án thuần PC Desktop).*

---

## 3. Khởi tạo nhanh trên Dự án Unity Đích (Multi-Scene Ready)

> Xem hướng dẫn đầy đủ từng bước cho cả **Type A (Greenfield URP/BIRP)** và **Type B (Có sẵn thư viện Asset)** tại **[docs/NEW_PROJECT_SETUP.md](docs/NEW_PROJECT_SETUP.md)**.

1. Cài `com.unity.pipeline` và UPM packages dùng chung vào dự án Unity đích:
   ```bash
   unity pipeline install --project-path "<YourUnityProject>"
   unity command package add --project-path "<YourUnityProject>" --name "file:<relPathToKit>/packages/com.vanch.u3d-workflow.core" --confirm true --wait true
   unity command package add --project-path "<YourUnityProject>" --name "file:<relPathToKit>/packages/com.vanch.u3d-workflow.<urp|birp>" --confirm true --wait true
   ```
2. Khởi tạo khung sandbox 2 tầng (`Shared/` + `Maps/<sceneId>/` + `docs/SCENES_INDEX.json`) trực tiếp từ ngoài dự án (`0` Domain Reload):
   ```bash
   unity command script run --project-path "<YourUnityProject>" --caller plugin --skill u3d-scene-director -- \
     --file "<kit>/scripts/unity/Checks/BootstrapAiSandbox.cs" --entry BootstrapAiSandbox.InitProjectJson --args '[""]'
   unity command script run --project-path "<YourUnityProject>" --caller plugin --skill u3d-scene-director -- \
     --file "<kit>/scripts/unity/Checks/BootstrapAiSandbox.cs" --entry BootstrapAiSandbox.InitSceneJson --args '["map-01","Map\u002001"]'
   ```
3. *(Tùy chọn)* Copy `docs/templates/{PROJECT_CONTEXT.template.md,compare.html,.gitignore.unity}` sang dự án đích và xuất worktree lần đầu:
   ```bash
   python -B "<kit>/scripts/python/export_context_worktree.py" --project "<YourUnityProject>"
   ```
4. **Không copy** `<kit>/scripts/` vào dự án đích — gọi trực tiếp qua `--project-path "<YourUnityProject>"`. Với dự án có thư viện gốc, luôn đọc `asset-library-summary.json` (`< 6 KB`) và lọc ứng viên bằng `scripts/python/query_asset_catalog.py` (không đọc trực tiếp toàn bộ catalog JSON).

---

## 4. Tự kiểm Toàn vẹn Bộ Skill & Script

Chạy tại thư mục gốc của kit sau mọi chỉnh sửa:

```bash
python -B scripts/python/validate_pack.py --self-test
python -B scripts/python/u3d_pretool_guard.py --self-test
python -B scripts/mcp/u3d_workflow_mcp.py --self-test
python -B scripts/orchestrator/qa_precheck.py --self-test
python -B scripts/orchestrator/dag_scheduler.py --self-test
python -B scripts/orchestrator/batch_runner.py --self-test
python -B scripts/python/intake_map_folder.py --self-test
python -B scripts/python/register_shared_asset.py --self-test
python -B scripts/python/lint_shaders.py --self-test
python -B scripts/blender/blender_asset_template.py --self-test
python -B scripts/python/index_ref_catalog.py --self-test
python -B scripts/python/query_ref_catalog.py --self-test
python -B scripts/python/export_context_worktree.py --self-test
python -B scripts/python/query_asset_catalog.py --self-test
python -B scripts/python/rectify_ground_plane.py --self-test
python -B scripts/python/spatial_layout_solver.py --self-test
python -B scripts/python/rectified_to_terrain_mask.py --self-test
python -B scripts/python/overlay_compare.py --self-test
python -B scripts/python/grid_topdown_plan.py --self-test
python -B scripts/python/crop_ref.py --self-test
python -B scripts/python/image_to_pbr.py --self-test
python -B scripts/python/verify_terrain_grass_blend.py --self-test
python -B scripts/python/compare_captures.py --self-test
python -B scripts/python/build_contact_sheet.py --self-test
```
