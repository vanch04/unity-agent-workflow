# Cầu nối Điều phối Chuyên môn v4.1 (`Hybrid Sub-Agents + Specialist Pipeline + Blind QA Sandbox`)

Hướng dẫn vận hành mô hình **Hybrid**:
- **Native Subagent (`invoke_subagent`, `Model: "flash"`)**: Dùng cho tác vụ đọc/song song không đụng Unity Editor (gắn nhãn Vision thư viện `data/`, sinh ảnh turnaround/texture song song, nghiên cứu codebase) — trả kết quả tức thì không cần polling.
- **Specialist Pipeline + Blind QA (`scripts/dispatch/watch_dispatch.ps1`)**: Dùng cho các khâu dựng nặng (`blender-asset`, `shader-lookdev`, `flora-terrain`, `level-assembly`) cần **Blind QA Critic cô lập vật lý 100%** ngoài cây repo.

## 1. Kiến trúc 3 tầng khép kín

```text
[Orchestrator (u3d-scene-director)]
  │ Ghi pipeline.json (hoặc task.json + khối "qa") với status = "queued"
  ▼
[scripts/dispatch/watch_dispatch.ps1]
  │ 1. Đọc roles.json -> tự nạp model/mode/effort/skills/lessons/pairedQa theo role
  │ 2. Chạy Builder (tự dò agy.exe + blender.exe -> tiêm BLENDER_BIN/PATH)
  │    - Nếu Builder trả structured_output.status = blocked/failed/partial -> DỪNG NGAY (0 tốn quota QA)
  │ 3. Dựng Ephemeral QA Sandbox NGOÀI repo tại: %TEMP%\u3d-qa-sandbox\<stepId>-<stamp>\
  │    - Chỉ copy: qa-skill.md + ref/* + evidence/* (chống ghi đè tên file, chặn rò raw JSON catalog/docs)
  │ 4. Chạy Blind QA Agent bên trong %TEMP% sandbox:
  │    - Cwd = %TEMP%\...\ | --mode plan | --sandbox | KHÔNG --add-dir | allow: []
  │ 5. Lưu artifacts/dispatch/qa-report-<stepId>.json & xóa sạch %TEMP% sandbox
  │    - PASS -> tự chạy tiếp khâu N+1
  │    - FAIL -> dừng (status = "qa_failed"); nếu lặp >= maxQaRetries (mặc định 2) -> status = "needs_human"
```

## 2. Phân tầng Model & 4 Cặp Builder / Blind QA (`scripts/dispatch/roles/roles.json`)

| Role Builder | Model / Effort mặc định | Chuyên môn | Blind QA mặc định (`pairedQa`) | Model QA mặc định |
| :--- | :---: | :--- | :--- | :---: |
| `blender-asset` | `gemini-4-neon-high` / `high` | Toàn bộ 3D mesh (kiến trúc, cầu, prop, tượng, đá) qua Blender 5.2 headless → Cycles PBR bake → 3-LOD FBX + `lod-stats.json`. | `qa-blender-asset` | `gemini-4-carbon-medium` |
| `shader-lookdev` | `gemini-4-neon-high` / `high` | Shader URP/BIRP (`URP_MobileWeatheredArch`, `URP_MobileOrthoSafeMist`, Water, Terrain), `lint_shaders.py` → `shader-audit.json`, 3-copy strip. | `qa-shader` | `gemini-4-carbon-medium` |
| `flora-terrain` | `gemini-4-neon-high` / `high` | Cây cỏ dựng từ Blender + cutout `0%` cành gỗ, 5-species Studio Lineup, TerrainAntiTile, Domain-Warped FBM grass (`DetailRenderMode.Grass`, `useInstancing=false`). | `qa-flora` | `gemini-4-carbon-medium` |
| `level-assembly` | `gemini-4-carbon-high` / `medium` | Lắp prefab vào Region Scene qua JSON (`3A–3D`), Stress Camera `(0,0,0)`/gầm cầu, Eye-Level 1:1, Play Mode probes. | `qa-level` | `gemini-4-carbon-medium` |

*Tiết kiệm quota:* Dùng `gemini-4-carbon-medium` cho toàn bộ Blind QA Critics và `gemini-4-carbon-high` cho `level-assembly` giúp giảm **50%–70%** lượng quota 5h so với chạy `gemini-4-neon-xhigh` ở mọi khâu. Vẫn có thể ghi đè `step.model` hoặc `qa.model` cho từng bước khi cần.

## 3. Khởi động Watcher & Resume sau `qa_failed`

Double-click `scripts/dispatch/start_watcher.bat` hoặc chạy trên PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File "<PATH_TO_KIT>\scripts\dispatch\watch_dispatch.ps1" -AllowAllTools
```

- *An toàn:* `-AllowAllTools` **chỉ áp dụng cho Builder**; mọi **Blind QA Agent** luôn khóa cứng ở `%TEMP%` + `--mode plan --sandbox` + `qa-session-settings.json` (`allow: []`) + **không `--add-dir`**. (Thêm `-KeepQaSandbox` nếu cần giữ thư mục `%TEMP%` để debug.)
- *Resume sau `qa_failed`:* Đọc `artifacts/dispatch/qa-report-<stepId>.json` → cập nhật `taskFile` của bước lỗi → đổi `step.status = "queued"` và `pipeline.status = "queued"`. Watcher tự bỏ qua mọi bước đã `"done"` và chạy lại đúng bước lỗi.
- *Circuit Breaker (`needs_human`):* Khi `qaFailCount >= maxQaRetries` (mặc định `2`), Watcher trả `status: "needs_human"` (`exitCode = 4`) — Orchestrator **dừng vòng lặp tự sửa** và hỏi user qua `ask_question`.

## 4. Mẫu `artifacts/dispatch/pipeline.json`

```json
{
  "pipelineId": "map-stage2-batch1",
  "status": "queued",
  "projectPath": "<PATH_TO_UNITY_PROJECT>",
  "maxQaRetries": 2,
  "timeout": "0s",
  "steps": [
    {
      "stepId": "sculpt-hero-dragon",
      "role": "blender-asset",
      "taskFile": "artifacts/dispatch/step-sculpt.md",
      "qa": {
        "refFiles": ["artifacts/references/turnarounds/dragon/*.png"],
        "evidenceFiles": ["artifacts/qa-runs/dragon/*.png", "artifacts/qa-runs/dragon/lod-stats.json"]
      }
    }
  ]
}
```
*(Không cần lặp lại `mode`, `effort`, `model`, `qaRole` trong từng bước nếu dùng đúng chuẩn `roles.json`!)*
