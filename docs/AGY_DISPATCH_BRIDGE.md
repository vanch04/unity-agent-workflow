# Cầu nối Điều phối Chuyên môn v4.0 (`Specialist Pipeline + Blind QA Sandbox`)

Hướng dẫn vận hành luồng **Orchestrator (điều phối tổng thể) → Specialist Builders (`agy -p`) → Blind QA Critics (cô lập vật lý 100%)** qua `scripts/dispatch/watch_dispatch.ps1`.

## 1. Kiến trúc 3 tầng khép kín

```text
[Orchestrator]
  │ Ghi pipeline.json (hoặc task.json + khối "qa") với status = "queued"
  ▼
[scripts/dispatch/watch_dispatch.ps1]
  │ 1. Chạy Builder của khâu N (role riêng, context hẹp, Blender-only cho mọi 3D mesh)
  │ 2. Dựng Ephemeral QA Sandbox: artifacts/dispatch/qa-sandbox/<stepId>/
  │    - Chỉ copy đúng: qa-skill.md + ref/* + evidence/* (KHÔNG docs, KHÔNG code, KHÔNG result.json)
  │ 3. Chạy Blind QA Agent bên trong sandbox:
  │    - Cwd = sandboxDir | KHÔNG --add-dir | --mode plan | qa-session-settings.json (allow: [])
  │ 4. Lưu kết quả vào artifacts/dispatch/qa-report-<stepId>.json
  │    - PASS -> tự chạy tiếp khâu N+1
  │    - FAIL -> DỪNG NGAY (status = "qa_failed"), báo ngược Orchestrator để đẩy task sửa
```

## 2. 4 Vai trò Builder & 4 Blind QA Skill (`scripts/dispatch/roles/roles.json`)

| Role Builder | Chuyên môn | Blind QA Skill riêng |
| :--- | :--- | :--- |
| `blender-asset` | Toàn bộ 3D mesh (kiến trúc, cầu, prop, tượng, đá) qua Blender 5.2 headless -> Cycles PBR bake -> 3-LOD FBX. | `scripts/dispatch/qa-skills/qa-blender-asset.md` |
| `shader-lookdev` | Shader URP/BIRP (`WeatheredArch`, `OrthoSafeMist`, Water, Terrain), Ortho lint, 3-copy material variation. | `scripts/dispatch/qa-skills/qa-shader.md` |
| `flora-terrain` | Cây cỏ dựng từ Blender + cutout `0%` cành gỗ, TerrainAntiTile, Domain-Warped FBM grass (`DetailRenderMode.Grass`, `useInstancing=false`). | `scripts/dispatch/qa-skills/qa-flora.md` |
| `level-assembly` | Lắp prefab vào Region Scene qua JSON (`3A–3D`), Stress Camera `(0,0,0)`/gầm cầu, Play Mode probes. | `scripts/dispatch/qa-skills/qa-level.md` |

## 3. Khởi động Watcher

Double-click `scripts/dispatch/start_watcher.bat` hoặc chạy trên PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File "<PATH_TO_KIT>\scripts\dispatch\watch_dispatch.ps1" -AllowAllTools
```

*Lưu ý an toàn:* Cờ `-AllowAllTools` **chỉ áp dụng cho Builder**; mọi phiên **Blind QA Agent** luôn bị khóa cứng ở `--mode plan` + `qa-session-settings.json` (`allow: []`) + **không có `--add-dir`**.

## 4. Mẫu `artifacts/dispatch/pipeline.json`

```json
{
  "pipelineId": "map-stage2-batch1",
  "status": "queued",
  "projectPath": "<PATH_TO_UNITY_PROJECT>",
  "model": "gemini-4-neon",
  "timeout": "0s",
  "steps": [
    {
      "stepId": "sculpt-hero-dragon",
      "role": "blender-asset",
      "taskFile": "artifacts/dispatch/step-sculpt.md",
      "mode": "accept-edits",
      "effort": "high",
      "qa": {
        "qaRole": "qa-blender-asset",
        "effort": "medium",
        "refFiles": ["artifacts/references/turnarounds/dragon/*.png"],
        "evidenceFiles": ["artifacts/qa-runs/dragon/*.png", "artifacts/qa-runs/dragon/lod-stats.json"]
      }
    }
  ]
}
```
