# Unity 6 Project Skills (`u3d-*`)

Bộ 7 skill dự án chuyển thể từ mô hình điều phối của `jx3d` sang **Unity 6 (URP Render Graph + `unity-cli` + `com.unity.pipeline`)**.

## Chọn skill theo nhiệm vụ

| Skill | Áp dụng khi |
| --- | --- |
| [u3d-scene-director](u3d-scene-director/SKILL.md) | Yêu cầu rộng nhiều phân hệ, cần khởi tạo, phân quyền file hoặc bàn giao phiên |
| [u3d-reference-architecture](u3d-reference-architecture/SKILL.md) | Phân tích ảnh/bản vẽ, dựng Study Prefab qua `AgentScripts/`, căn tọa độ và tích hợp asset |
| [u3d-urp-rendering](u3d-urp-rendering/SKILL.md) | URP 6 Render Graph, Shader Graph, Rendering Layers, ánh sáng, Volume hậu kỳ và profiling |
| [u3d-world-expansion](u3d-world-expansion/SKILL.md) | Thêm khu vực mới, Additive Scenes, Addressables, `LODGroup`, Occlusion Culling và vòng đời tài nguyên |
| [u3d-environment-life](u3d-environment-life/SKILL.md) | Cây cối, gió, thời tiết (mưa/tuyết/phản chiếu), thú hoang (Jobs/Burst) và lịch trình/IK cho NPC |
| [u3d-interaction](u3d-interaction/SKILL.md) | Camera tham chiếu, Cinemachine, Input System, UI Toolkit (UXML/USS) và gameplay theo yêu cầu |
| [u3d-qa-release](u3d-qa-release/SKILL.md) | Kiểm thử 3 tầng (`test run`, Play-mode loop, capture diff), tối ưu Web/Build, Git và phát hành |

## Phối hợp với bộ skill Unity chính thức (`using-unity`)

Bộ `.skill/` này giữ **kỷ luật dự án, kiến trúc cảnh và hợp đồng bằng chứng**. Khi cần thao tác chi tiết vào cơ chế Unity Engine (lệnh CLI, `com.unity.pipeline`, URP Post-processing, UI Toolkit, NavMesh, `craft-game-floors`, `optimize-web`), hãy gọi song song skill tương ứng trong `using-unity`.

## Cách agent đọc

Bắt đầu từ [AGENTS.md](../AGENTS.md), [PROJECT_CONTEXT.md](../docs/PROJECT_CONTEXT.md) và [WORKFLOW.md](../docs/WORKFLOW.md). Yêu cầu rộng dùng `u3d-scene-director`; yêu cầu hẹp đọc trực tiếp đúng 1 skill chuyên trách và chỉ tải file trong `references/` khi cần.

## Kiểm tra bộ skill

Chạy từ thư mục gốc dự án sau khi chỉnh sửa `.skill/`:

```bash
python .skill/scripts/validate_pack.py --self-test
```
