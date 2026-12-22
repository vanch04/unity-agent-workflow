# Unity 6 Workflow Kit (`unity-workflow`)

Bộ khung quy trình hoàn chỉnh chuyển thể từ kiến trúc phát triển `jx3d` sang **Unity 6 (URP Render Graph + `unity-cli` + `com.unity.pipeline`)**.

## Triết lý vận hành

- **Code-First ở Editor, Native ở Runtime:** Giữ mã nguồn C# (Builder nằm ngoài `Assets/` tại `AgentScripts/`), dữ liệu JSON/`ScriptableObject` và seed xác định làm nguồn chân lý; bake ra Mesh `.asset`, Prefab, Collider, `LODGroup`, NavMesh và Lightmap để runtime tận dụng tối đa SRP Batcher, GPU Resident Drawer và Occlusion Culling.
- **Độc lập trước, tích hợp sau:** Mọi công trình hoặc nhân vật mới đều được dựng và duyệt trong Study Scene tách riêng (`Scenes/Studies/`) trước khi gắn vào bản đồ chính.
- **Không phụ thuộc tên object ngầm:** Loại bỏ hoàn toàn pattern duyệt scene + regex `mesh.name`; thay bằng URP Rendering Layers, Shader Graph keywords và registry tường minh.
- **QA 3 tầng có bằng chứng:** Kiểm tra biên dịch/console (`console status`) → EditMode/PlayMode Unit Tests (`test run`) → Play-mode Verification Loop (`job wait` + `capture game_view` + pixel diff).

## Cấu trúc thư mục

| Đường dẫn | Mục đích |
| --- | --- |
| [AGENTS.md](AGENTS.md) | Hợp đồng quy tắc cho AI agent & lập trình viên, định tuyến vào `.skill/`. |
| [.gitignore.unity](.gitignore.unity) | Mẫu `.gitignore` chuẩn Unity 6 (đổi tên thành `.gitignore` khi copy sang repo Unity). |
| [docs/PROJECT_CONTEXT.md](docs/PROJECT_CONTEXT.md) | Hợp đồng hệ tọa độ (`CoordBridge`), URP 6, `IRegionController`, chất lượng và nhân vật. |
| [docs/WORKFLOW.md](docs/WORKFLOW.md) | Runbook cài đặt, vòng lặp làm việc nhanh bằng `unity-cli`, kiểm thử 3 tầng, tối ưu Web và phát hành. |
| [artifacts/game-progress.md](artifacts/game-progress.md) | Nhật ký bàn giao xuyên phiên làm việc. |
| [AgentScripts/README.md](AgentScripts/README.md) | Cách viết & chạy C# Builder ngoài `Assets/` qua `unity command script run` không gây Domain Reload. |
| [AgentScripts/Builders/SampleStudyBuilder.cs](AgentScripts/Builders/SampleStudyBuilder.cs) | Mẫu C# Builder dựng Study Prefab + Mesh `.asset` + `LODGroup` + tách đế trưng bày. |
| [scripts/compare_captures.py](scripts/compare_captures.py) | Script Python (không cần Node/npm) kiểm tra ảnh chụp `capture game_view` (variance + luma diff với baseline). |
| [.skill/README.md](.skill/README.md) | Danh mục 7 skill chuyên trách (`u3d-*`) kèm validator `validate_pack.py`. |

## Cách đưa vào dự án Unity 6 mới

1. Tạo dự án Unity 6 (URP 3D) và cài `unity-cli` cùng package `com.unity.pipeline` (`unity pipeline install`).
2. Sao chép toàn bộ nội dung trong `unity-workflow/` vào thư mục gốc của dự án Unity mới (đổi `.gitignore.unity` thành `.gitignore`).
3. Điền thông tin thực tế của dự án (tên repo, phiên bản Editor, vùng khởi đầu, bảng màu Art Bible) vào [docs/PROJECT_CONTEXT.md](docs/PROJECT_CONTEXT.md).
4. Kiểm tra tính toàn vẹn của bộ skill bất cứ khi nào sửa tài liệu:

```bash
python .skill/scripts/validate_pack.py --self-test
```
