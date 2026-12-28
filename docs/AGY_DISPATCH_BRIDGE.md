# Dual-Mode Pipeline Guide v4.2 (`100% Shared: AGY UI + CLI`)

Chạy **cùng 1 file `artifacts/dispatch/pipeline.json` duy nhất** bằng **AGY UI (`run_workflow`)** hoặc **CLI (`scripts/run_pipeline.ps1` / `watch_dispatch.ps1`)** — dùng chung `100%` vai trò (`roles.json`), checklist (`qa-skills/qa-*.md`), JSON schemas (`result-schema.json`, `qa-report-schema.json`), file kết quả (`result-<stepId>.json`, `qa-report-<stepId>.json`) và trạng thái bước (`done` tự skip để **chạy bước 1 ở CLI, resume bước 2 ở UI hoặc ngược lại**).

```text
                artifacts/dispatch/pipeline.json   (mẫu: docs/templates/pipeline.template.json)
                + scripts/dispatch/roles/roles.json
                + scripts/dispatch/qa-skills/qa-*.md
                + result-schema.json / qa-report-schema.json
                                │
          ┌─────────────────────┴─────────────────────┐
          ▼                                           ▼
  [AGY UI — mặc định, nhanh]             [CLI — headless / cô lập OS]
  scripts/workflows/                     scripts/run_pipeline.ps1 -Mode cli|watch
    u3d_stage_qa_workflow.py               (gọi scripts/dispatch/watch_dispatch.ps1)
  - Card UI trực quan, with_budget       - Blind QA cô lập vật lý ở %TEMP%
  - ~16s cho vòng Build->QA (flash)      - --mode plan --sandbox, allow: []
  - Không cần mở PowerShell watcher      - Tự dò agy.exe + blender.exe
```

## 1. Cách chạy cả 2 hướng từ cùng 1 `pipeline.json`

1. **Khởi tạo từ mẫu:** Copy [pipeline.template.json](templates/pipeline.template.json) → `<project>/artifacts/dispatch/pipeline.json`.
2. **Kiểm tra trạng thái & in sẵn lệnh cho cả UI lẫn CLI:**
   ```powershell
   .\scripts\run_pipeline.ps1 -Mode status -ProjectPath "<PATH_TO_UNITY_PROJECT>"
   ```
3. **Hướng A — AGY UI (`run_workflow`, không cần watcher):**
   ```text
   run_workflow(
     ScriptPath="<kit>/scripts/workflows/u3d_stage_qa_workflow.py",
     Args={"pipelinePath": "<project>/artifacts/dispatch/pipeline.json"}
   )
   ```
4. **Hướng B — CLI (`%TEMP%` Blind QA Sandbox):**
   ```powershell
   .\scripts\run_pipeline.ps1 -Mode cli -ProjectPath "<PATH_TO_UNITY_PROJECT>" -AllowAllTools   # chạy 1 lượt
   .\scripts\run_pipeline.ps1 -Mode watch -ProjectPath "<PATH_TO_UNITY_PROJECT>" -AllowAllTools # chạy nền liên tục
   ```

*(Hoặc double-click `scripts/dispatch/start_watcher.bat` như cũ.)*

## 2. Phân tầng Model & 4 Cặp Builder / Blind QA (`scripts/dispatch/roles/roles.json`)

| Role Builder | CLI Model / Effort | UI Tier (auto-map) | Blind QA (`pairedQa`) | Chuyên môn |
| :--- | :---: | :---: | :--- | :--- |
| `blender-asset` | `gemini-4-neon-high` / `high` | `pro` | `qa-blender-asset` (`flash` / `carbon-medium`) | Toàn bộ 3D mesh qua Blender 5.2 → Cycles PBR → 3-LOD FBX + `lod-stats.json`. |
| `shader-lookdev` | `gemini-4-neon-high` / `high` | `pro` | `qa-shader` (`flash` / `carbon-medium`) | Shader URP/BIRP, `lint_shaders.py` → `shader-audit.json`, 3-copy strip. |
| `flora-terrain` | `gemini-4-neon-high` / `high` | `pro` | `qa-flora` (`flash` / `carbon-medium`) | Cây cỏ Blender + cutout `0%` cành gỗ, `DetailRenderMode.Grass` (`useInstancing=false`). |
| `level-assembly` | `gemini-4-carbon-high` / `medium` | `pro` | `qa-level` (`flash` / `carbon-medium`) | Lắp scene JSON (`3A–3D`), Stress Camera `(0,0,0)`/gầm cầu, Play Mode probes. |

*Resume & Circuit Breaker:* Khi bước trả `qa_failed`, sửa task rồi đặt `step.status = "queued"` & `pipeline.status = "queued"` — cả CLI lẫn UI đều tự bỏ qua các bước đã `"done"`. Khi `qaFailCount >= maxQaRetries` (mặc định `2`), cả hai đều dừng ở `status: "needs_human"` để hỏi người dùng qua `ask_question`.
