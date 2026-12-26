# U3D Workflow Core (`com.vanch.u3d-workflow.core`)

Package nền tảng **không phụ thuộc Render Pipeline** — cài được cho cả dự án **URP** lẫn **BIRP**.

## Thành phần

- `Runtime/Math/WorkflowMath.cs`:
  - `SmoothStepEdge(float edge0, float edge1, float x)`: chuẩn GLSL `smoothstep` thay thế cho `Mathf.SmoothStep` (vốn hay gây nhầm tham số khi sculpt terrain/mask).
  - `CoordBridge`: chuyển đổi tọa độ và góc xoay Right-Handed ↔ Left-Handed (Unity `+Y` up).
- `Runtime/World/IRegionController.cs`: Giao diện chuẩn cho kiến trúc Multi-Region Additive Scenes (`u3d-world-expansion`).
- `Samples~/Builders/`: Chứa `SampleStudyBuilder.cs` và `SampleTerrainBuilder.cs` (đặt trong `Samples~/` để Unity không tự biên dịch vào build game; copy ra `<project>/AgentBuilders/` khi cần chạy ngoài `Assets/`).
