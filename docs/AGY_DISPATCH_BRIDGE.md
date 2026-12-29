# Dual-Mode Orchestrator Guide v4.7 (`100% Shared: AGY UI + CLI + Hybrid DAG + Batch Queue`)

Chạy **cùng 1 file `artifacts/dispatch/pipeline.json` duy nhất** bằng **AGY UI (`run_workflow`)** hoặc **CLI (`scripts/orchestrator/run_pipeline.ps1`)** — toàn bộ bộ máy điều phối gom tập trung trong `scripts/orchestrator/`, dùng chung `100%` vai trò (`config/roles.json`), checklist (`qa-skills/qa-*.md`), JSON schemas (`schemas/*.json`), và **QA Sandbox 6 lớp cô lập lưu trực tiếp trong dự án** (`artifacts/dispatch/runs/<stepId>/attempt-XX/qa-sandbox/`) để dễ kiểm chứng từng bước và resume chéo UI↔CLI.

```text
                artifacts/dispatch/pipeline.json   (mẫu: docs/templates/pipeline.template.json)
                + scripts/orchestrator/config/roles.json
                + scripts/orchestrator/qa-skills/qa-*.md
                + scripts/orchestrator/schemas/{result,qa-report}-schema.json
                                │
          ┌─────────────────────┴─────────────────────┐
          ▼                                           ▼
  [AGY UI — mặc định, nhanh]             [CLI — headless / cô lập OS]
  scripts/orchestrator/runners/          scripts/orchestrator/run_pipeline.ps1 -Mode cli|watch
    u3d_stage_qa_workflow.py               (gọi runners/watch_dispatch.ps1)
  - Card UI trực quan, with_budget       - --mode plan --sandbox, allow: []
  - Không truyền b_res sang Blind QA     - Tự dò agy.exe + blender.exe
  - Hỗ trợ taskFile + taskPrompt         - Hỗ trợ taskFile + taskPrompt + staticOnlyNote
                                │
                                ▼
  artifacts/dispatch/runs/<stepId>/attempt-XX/
    ├── builder-result.json / builder.stderr.log
    ├── qa-report.json      / qa.stderr.log
    └── qa-sandbox/         (Read-Only, lưu lại không xóa, 6 lớp cô lập)
        ├── AGENTS.md       (Boundary Stopper chặn leo ngược lên thư mục cha)
        ├── qa-skill.md
        ├── ref/            (Whitelist ảnh)
        └── evidence/       (Whitelist ảnh + raw audit JSON/MD)
```

## 1. Cách chạy cả 2 hướng từ cùng 1 `pipeline.json`

1. **Khởi tạo từ mẫu:** Copy [pipeline.template.json](templates/pipeline.template.json) → `<project>/artifacts/dispatch/pipeline.json`.
2. **Kiểm tra trạng thái & in sẵn lệnh cho cả UI lẫn CLI:**
   ```powershell
   .\scripts\orchestrator\run_pipeline.ps1 -Mode status -ProjectPath "<PATH_TO_UNITY_PROJECT>"
   ```
3. **Hướng A — AGY UI (`run_workflow`, không cần watcher):**
   ```text
   run_workflow(
     ScriptPath="<kit>/scripts/orchestrator/runners/u3d_stage_qa_workflow.py",
     Args={"pipelinePath": "<project>/artifacts/dispatch/pipeline.json"}
   )
   ```
4. **Hướng B — CLI (In-project 6-layer isolated Blind QA Sandbox & Multi-Map Batch):**
   ```powershell
   .\scripts\orchestrator\run_pipeline.ps1 -Mode cli -ProjectPath "<PATH_TO_UNITY_PROJECT>" -AllowAllTools    # chạy 1 lượt DAG
   .\scripts\orchestrator\run_pipeline.ps1 -Mode watch -ProjectPath "<PATH_TO_UNITY_PROJECT>" -AllowAllTools  # chạy nền liên tục
   .\scripts\orchestrator\run_pipeline.ps1 -Mode intake -ProjectPath "<PATH_TO_UNITY_PROJECT>"                # quét inbox/<mapId>/ (0 token)
   .\scripts\orchestrator\run_pipeline.ps1 -Mode batch -ProjectPath "<PATH_TO_UNITY_PROJECT>" -AllowAllTools  # chạy hàng loạt batch-queue.json
   ```

*(Hoặc double-click `scripts/orchestrator/start_watcher.bat`. Thêm `-CleanQaSandbox` nếu muốn tự xóa `qa-sandbox/` sau khi chấm. Lưu ý: bản AGY UI `u3d_stage_qa_workflow.py` chạy song song thật theo `maxParallel` / `maxBlenderParallel` / `unity_lock`, còn bản CLI `watch_dispatch.ps1` kiểm định DAG 0-token và chạy tuần tự đúng thứ tự tô-pô `dependsOn`.)*

## 2. Phân tầng Model (`100% gemini-4-neon`) & 10 Role Builder / 7 Blind QA (`scripts/orchestrator/config/roles.json`)

| Role Builder | CLI Model / Effort | UI Tier (auto-map) | Blind QA (`pairedQa`) | Chuyên môn |
| :--- | :---: | :---: | :--- | :--- |
| `map-director` | `gemini-4-neon` / `high` | `pro` | `qa-setup` (`gemini-4-neon` / `medium`, UI `pro`) | Stage 0 Auto-Planner (`v4.6`): Đọc `inbox/<mapId>/` + `intake-bundle.json` + thư viện `Shared/`, xuất `art-direction.md`, `production-plan.md` & `<mapId>.pipeline.json` (DAG). |
| `scene-setup` | `gemini-4-neon` / `medium` | `pro` | `qa-setup` (`gemini-4-neon` / `medium`, UI `pro`) | Stage 0 (`HC-0`): UPM, `BootstrapAiSandbox`, `art-direction.md`, `production-plan.md`, index Type B. |
| `level-layout` | `gemini-4-neon` / `high` | `pro` | `qa-layout` (`gemini-4-neon` / `medium`, UI `pro`) | Stage 1 (`HC-1`): `rectify_ground_plane.py` `world3d`, Gate 2.5 `spatial_layout_solver.py`, Terrain + Graybox + Tri-View. |
| `asset-library` | `gemini-4-neon` / `medium` | `pro` | `qa-asset-library` (`gemini-4-neon` / `medium`, UI `pro`) | Stage 2A Type B (`HC-2`): Contact Sheet `1.70 m`, lọc `>= 60%` vs `GAP`, turntable 4 góc, Read-Only. |
| `blender-asset` | `gemini-4-neon` / `high` | `pro` | `qa-blender-asset` (`gemini-4-neon` / `medium`, UI `pro`) | Stage 2B (`HC-2`): Toàn bộ 3D mesh qua Blender 5.2 → Cycles PBR → 3-LOD FBX + `lod-stats.json`. |
| `shader-lookdev` | `gemini-4-neon` / `high` | `pro` | `qa-shader` (`gemini-4-neon` / `medium`, UI `pro`) | Stage 2C/3 URP: Shader URP, `lint_shaders.py` → `shader-audit.json`, 3-copy strip. |
| `shader-lookdev-birp` | `gemini-4-neon` / `high` | `pro` | `qa-shader` (`gemini-4-neon` / `medium`, UI `pro`) | Stage 2C/3 BIRP: Shader BIRP (`MultiMatAtlas`/`CrackedIce`/`SnowRock`), `lint_shaders.py`, 3-copy strip. |
| `flora-terrain` | `gemini-4-neon` / `high` | `pro` | `qa-flora` (`gemini-4-neon` / `medium`, UI `pro`) | Stage 2D/3D: Cây cỏ Blender + cutout `0%` cành gỗ, `DetailRenderMode.Grass` (`useInstancing=false`). |
| `level-assembly` | `gemini-4-neon` / `high` | `pro` | `qa-level` (`gemini-4-neon` / `medium`, UI `pro`) | Stage 3 (`HC-3`): Lắp scene JSON (`3A–3D`), Stress Camera `(0,0,0)`/gầm cầu, Play Mode probes. |
| `mobile-optimization` | `gemini-4-neon` / `high` | `pro` | `qa-level` (`gemini-4-neon` / `medium`, UI `pro`) | Stage 4 (Opt-In): Copy-Before-Optimize (`OPT_*`), LOD welding, `AuditMobileBudget` sau khi chốt Level Design. |

*Resume & Circuit Breaker:* Khi bước trả `qa_failed`, sửa task rồi đặt `step.status = "queued"` & `pipeline.status = "queued"` — cả CLI lẫn UI đều tự bỏ qua các bước đã `"done"`, đồng thời tạo thư mục `attempt-02/` mới để giữ nguyên lịch sử vòng trước. Khi `qaFailCount >= maxQaRetries` (mặc định `2`), cả hai đều dừng ở `status: "needs_human"` để hỏi người dùng qua `ask_question`.
