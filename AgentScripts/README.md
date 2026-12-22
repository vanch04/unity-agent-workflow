# AgentScripts (Editor-Time Procedural Builders)

Thư mục `AgentScripts/` nằm **ngoài `Assets/`** một cách có chủ đích:

- Unity **không tự import** file trong thư mục này, nên khi chỉnh sửa builder sẽ **không kích hoạt Domain Reload** (tiết kiệm 10–25 giây mỗi vòng lặp).
- Chạy trực tiếp bằng `com.unity.pipeline` qua `unity command script run`, biên dịch in-memory trong ~1–2 giây, có đầy đủ quyền truy cập `UnityEngine` và `UnityEditor` để dựng Mesh, Material, Collider, `LODGroup`, lưu `.asset` và đóng gói Prefab.

## Quy ước đặt file

- `AgentScripts/Builders/*.cs` — Các builder sinh công trình, địa hình, cây cối, NPC hoặc lắp ghép vùng (mỗi builder dùng **seed độc lập**, tái tạo lại kết quả y hệt).
- `AgentScripts/Checks/*.cs` — Các script kiểm chứng tự động (ví dụ: đo khoảng hở bàn chân NPC, kiểm tra va chạm thú, xuất JSON metrics).

## Lệnh chạy chuẩn

```bash
# 1. Kiểm tra lỗi biên dịch trước khi chạy (không sửa scene/asset)
unity command script run --project-path <project> --file AgentScripts/Builders/SampleStudyBuilder.cs --dry-run

# 2. Thực thi entry point tĩnh
unity command script run --project-path <project> --file AgentScripts/Builders/SampleStudyBuilder.cs --entry SampleStudyBuilder.Build

# 3. Truyền tham số JSON nếu cần (ví dụ: seed hoặc cờ tạo đế trưng bày)
unity command script run --project-path <project> --file AgentScripts/Builders/SampleStudyBuilder.cs --entry SampleStudyBuilder.BuildWithArgs --args '[84261, false]'
```

## Quy tắc bắt buộc cho Builder

1. **Tách tài sản và đế trưng bày:** Cung cấp tham số `includePresentation` (`true` cho Study Scene, `false` cho Prefab tích hợp vào MainWorld).
2. **Idempotent (chạy lại không nhân đôi rác):** Xóa hoặc ghi đè sạch bản cũ trong `Assets/_Project/Generated/<Name>/` trước khi tạo mới, gọi `AssetDatabase.SaveAssets()`.
3. **Gắn đủ metadata render:** Gán đúng URP `renderingLayerMask`, `StaticEditorFlags`, Collider và `LODGroup` ngay trong builder thay vì dựa vào tên `GameObject` lúc runtime.
4. **Không để lại mã xác minh tạm thời trong `Assets/`:** Toàn bộ script kiểm chứng một lần đặt trong `AgentScripts/Checks/`.
