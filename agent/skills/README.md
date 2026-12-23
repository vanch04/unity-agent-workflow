# Unity 6 Project Skills (`agent/skills/`)

Bộ 9 skill chuyên trách dùng chung trong `unity-agent-workflow` (tự động nạp cho mọi dự án con trong `projects/` qua [`.agents/skills.json`](../../.agents/skills.json)) cho **Unity 6 (URP Render Graph + `unity-cli` + `com.unity.pipeline` + Mobile-First Layout & Asset Factory)**.

## Chọn skill theo nhiệm vụ

| Skill | Áp dụng khi |
| --- | --- |
| [u3d-scene-director](u3d-scene-director/SKILL.md) | Yêu cầu rộng nhiều phân hệ, cần khởi tạo cấu trúc project theo `PROJECT_STRUCTURE_RULES.md`, phân quyền file hoặc bàn giao phiên |
| [u3d-level-layout](u3d-level-layout/SKILL.md) | Giải Camera/Homography (`rectify_ground_plane.py`) & chiếu ngược mặt đất `Y=0` (0% ảo giác) → chấm chân đế & khóa lưới Manhattan `0°/90°` vào `Assets/Data/Layout/placement-catalog.json` → Unity Terrain 4 layer (Sculpt → Paint) → Direct-Overlay 50/50 Graybox Gate (`overlay_compare.py`) |
| [u3d-asset-generation](u3d-asset-generation/SKILL.md) | Quy trình khép kín tạo Asset 3D Mobile sạch vào `Assets/_AI_Generated/`: làm rõ ref mờ → turnaround đa góc & cắt crop khóa Sub-Part → `image_to_pbr.py` (Normal/AO/2.5D Contour) → dựng mesh chi tiết theo part + LOD theo độ phức tạp → ghép Nested Prefab → kiểm tra Ref & lặp lại nếu lỗi |
| [u3d-reference-architecture](u3d-reference-architecture/SKILL.md) | Phân tích mặt bằng tổng thể từ ref, căn hệ tọa độ (`CoordBridge`), nhập FBX/glTF/GLB ngoài và tích hợp công trình vào Region Scene |
| [u3d-urp-rendering](u3d-urp-rendering/SKILL.md) | URP 6 Render Graph, Shader Graph, Rendering Layers, ánh sáng, Volume hậu kỳ và profiling |
| [u3d-world-expansion](u3d-world-expansion/SKILL.md) | Thêm khu vực mới, Additive Scenes, Addressables, `LODGroup`, Occlusion Culling và vòng đời tài nguyên |
| [u3d-environment-life](u3d-environment-life/SKILL.md) | Cây cối, gió, thời tiết (mưa/tuyết/phản chiếu), thú hoang (Jobs/Burst) và lịch trình/IK cho NPC |
| [u3d-interaction](u3d-interaction/SKILL.md) | Camera tham chiếu, Cinemachine, Input System, UI Toolkit (UXML/USS) và gameplay theo yêu cầu |
| [u3d-qa-release](u3d-qa-release/SKILL.md) | Kiểm thử 3 tầng (`AuditMobileBudget`, `test run`, Play-mode loop, capture diff), tối ưu Web/Build, Git và phát hành |

## Phối hợp với bộ skill Unity chính thức (`using-unity`)

Bộ `agent/skills/` này giữ **kỷ luật cấu trúc dự án, quy trình tạo tài sản/mặt bằng và hợp đồng bằng chứng**. Khi cần thao tác chi tiết vào cơ chế Unity Engine (lệnh CLI, `com.unity.pipeline`, URP Post-processing, UI Toolkit, NavMesh, `craft-game-floors`, `optimize-web`), hãy gọi song song skill tương ứng trong `using-unity`.

## Cách agent đọc

Bắt đầu từ [AGENTS.md](../../AGENTS.md), [PROJECT_STRUCTURE_RULES.md](../../docs/PROJECT_STRUCTURE_RULES.md), [DECOMPOSITION_PLAYBOOK.md](../../docs/DECOMPOSITION_PLAYBOOK.md) và [WORKFLOW.md](../../docs/WORKFLOW.md). Yêu cầu rộng dùng `u3d-scene-director`, yêu cầu hẹp đọc trực tiếp đúng 1 skill chuyên trách và chỉ tải file trong `references/` khi cần.

## Kiểm tra bộ skill và script QA

Chạy từ thư mục gốc `unity-agent-workflow/` sau khi chỉnh sửa `agent/skills/` hoặc `agent/scripts/`:

```bash
python -B agent/scripts/python/validate_pack.py --self-test
python -B agent/scripts/python/rectify_ground_plane.py --self-test
python -B agent/scripts/python/overlay_compare.py --self-test
python -B agent/scripts/python/compare_captures.py --self-test
python -B agent/scripts/python/build_contact_sheet.py --self-test
```
