# Unity Agent Workflow v4.0 — Finalized Architecture & Implementation Spec

> Nâng cấp từ `v3.8` sau đợt thực chiến pilot Ngũ Độc Giáo (`samples/jx3d-urp-sample`, Unity `6000.7.1f1` URP Mobile) và đối chiếu Ba Lăng Huyện (`samples/jx3d-birp-sample`). Bản sao lưu `v3.8` có thể tạo ngoài thư mục kit (ví dụ `../unity-agent-workflow-backup-v3.8/`).

## 1. Luật cốt lõi v4.0 (Đã chốt & triển khai)

1. **100% Blender-Only cho mọi 3D Mesh (Cấm sinh mesh bằng C#):**
   - Toàn bộ 3D mesh (kiến trúc, cầu gỗ, sàn, prop, tượng linh vật, đá hero, thân/cành/cụm tán cây) được dựng/sculpt, unwrap UV, bake PBR (`_D/_N/_M/_E`) bằng **Blender 5.2 headless Python** và xuất **3-LOD FBX** vào Unity.
   - Unity C# chỉ dùng cho: lắp scene theo JSON, paint terrain/grass, gắn shader/material, lighting, camera, collider/navmesh, và chạy audit/capture QA.
2. **Mỗi khâu có Blind QA Agent cô lập vật lý 100%:**
   - 4 vai trò Builder (`blender-asset`, `shader-lookdev`, `flora-terrain`, `level-assembly`) đi cặp với 4 QA skill riêng (`scripts/dispatch/qa-skills/qa-{blender-asset,shader,flora,level}.md`).
   - `watch_dispatch.ps1` dựng thư mục trắng `artifacts/dispatch/qa-sandbox/<stepId>/`, chỉ copy `qa-skill.md` + `ref/*` + `evidence/*`, chạy `agy -p` bên trong sandbox với **không `--add-dir`**, `--mode plan`, và `qa-session-settings.json` (`allow: []`).
   - Nếu QA trả `FAIL` -> dừng pipeline ngay (`status: "qa_failed"`), trả `qa-report-<stepId>.json` về **Orchestrator** để đẩy task sửa nhắm đúng lỗi.
3. **Khóa chuẩn Unity 6.x URP Flora, Weathering & Ortho-Safety:**
   - Custom URP Terrain Detail grass bắt buộc dùng **`DetailRenderMode.Grass` + `useInstancing = false`** (tránh nổ vertex `(0,0,0)` khi `useInstancing = true` và tránh thẻ trắng opaque `VertexLit` khi `useInstancing = false`).
   - Padding cầu gỗ `>= 0.55 m`, sàn `>= 0.45 m`; rải cỏ sinh thái Domain-Warped FBM (`anchoredPct >= 85%`); cutout lá `0%` cành gỗ.
   - Mọi shader sương/nước/transparent dùng depth fade bắt buộc có nhánh `unity_OrthoParams.w` (cấm `LinearEyeDepth` trần).
   - Khóa shader Weathering (`WeatheredArch` world-space rêu/ẩm/hue variation, `0` tris) ngay từ `HC-0` / `Stage 2`.
   - Bắt buộc Stress Camera tại gốc `(0,0,0)`, gầm cầu gỗ, mép nước và Eye-Level 1:1 từng zone trước `HC-3`.
