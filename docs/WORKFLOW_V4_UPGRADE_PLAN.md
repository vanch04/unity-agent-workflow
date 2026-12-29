# Unity Agent Workflow v4.0 — Finalized Architecture & Implementation Spec

> Nâng cấp từ `v3.8` sau đợt thực chiến pilot Ngũ Độc Giáo (Unity `6000.7.1f1` URP Mobile) và đối chiếu Ba Lăng Huyện (BIRP Library-First). Bản sao lưu `v3.8` và các project thử nghiệm được giữ tách biệt ngoài kho bộ kit.

## 1. Luật cốt lõi v4.0 (Đã chốt & triển khai)

1. **100% Blender-Only cho mọi 3D Mesh (Cấm sinh mesh bằng C#):**
   - Toàn bộ 3D mesh (kiến trúc, cầu gỗ, sàn, prop, tượng linh vật, đá hero, thân/cành/cụm tán cây) được dựng/sculpt, unwrap UV, bake PBR (`_D/_N/_M/_E`) bằng **Blender 5.2 headless Python** và xuất **3-LOD FBX** vào Unity.
   - Unity C# chỉ dùng cho: lắp scene theo JSON, paint terrain/grass, gắn shader/material, lighting, camera, collider/navmesh, và chạy audit/capture QA.
2. **Mỗi khâu có Blind QA Agent cô lập 6 lớp & lưu lịch sử ngay trong dự án (`v4.5`):**
   - 9 vai trò Builder (`scene-setup`, `level-layout`, `asset-library`, `blender-asset`, `shader-lookdev`, `shader-lookdev-birp`, `flora-terrain`, `level-assembly`, `mobile-optimization`; `gemini-4-neon`, `high`/`medium`) đi cặp với 7 QA skill riêng (`scripts/orchestrator/qa-skills/qa-{setup,layout,asset-library,blender-asset,shader,flora,level}.md`, `gemini-4-neon` / `medium`).
   - Cả CLI (`watch_dispatch.ps1`) và AGY UI (`u3d_stage_qa_workflow.py`) đều tạo và lưu hộp cô lập tại `artifacts/dispatch/runs/<stepId>/attempt-XX/qa-sandbox/` với đủ 6 lớp cô lập: CWD khóa trong `qa-sandbox/` (`--mode plan --sandbox`, không `--add-dir`), `qa-settings.json` (`allow: []`), Boundary Stopper (`AGENTS.md` + `.qa-sandbox-boundary`), Whitelist đầu vào (`ref/*` + `evidence/*`), không rò rỉ `b_res`/log Builder sang QA, và gắn thuộc tính Read-Only.
   - Nếu QA trả `FAIL` -> dừng pipeline ngay (`status: "qa_failed"`), lưu nguyên `attempt-XX/qa-report.json` + `qa-sandbox/` về **Orchestrator** để đẩy task sửa nhắm đúng lỗi.
3. **Khóa chuẩn Unity 6.x URP Flora, Weathering & Ortho-Safety:**
   - Custom URP Terrain Detail grass bắt buộc dùng **`DetailRenderMode.Grass` + `useInstancing = false`** (tránh nổ vertex `(0,0,0)` khi `useInstancing = true` và tránh thẻ trắng opaque `VertexLit` khi `useInstancing = false`).
   - Padding cầu gỗ `>= 0.55 m`, sàn `>= 0.45 m`; rải cỏ sinh thái Domain-Warped FBM (`anchoredPct >= 85%`); cutout lá `0%` cành gỗ.
   - Mọi shader sương/nước/transparent dùng depth fade bắt buộc có nhánh `unity_OrthoParams.w` (cấm `LinearEyeDepth` trần).
   - Khóa shader Weathering (`WeatheredArch` world-space rêu/ẩm/hue variation, `0` tris) ngay từ `HC-0` / `Stage 2`.
   - Bắt buộc Stress Camera tại gốc `(0,0,0)`, gầm cầu gỗ, mép nước và Eye-Level 1:1 từng zone trước `HC-3`.
