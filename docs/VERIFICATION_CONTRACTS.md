# Verification Contracts & Quantitative Invariants (Unity 6)

Tài liệu quy chuẩn hóa bộ tiêu chuẩn kiểm chứng định lượng cho **Unity 6 (`unity-cli` + `com.unity.pipeline`)**, cổng **0-token Pre-QA Gate (`qa_precheck.py`)**, và **Blind QA Sandbox 6 lớp** dùng chung cho mọi dự án.

---

## 1. Hợp đồng `playmode-snapshot.json` (`SampleSceneProbe.cs`)

Mọi kịch bản kiểm tra Play Mode đọc trạng thái qua `<kit>/scripts/unity/Checks/SampleSceneProbe.cs` (chạy ngoài `Assets/`, không để lại log rác trong project). Schema JSON chuẩn:

```json
{
  "unityVersion": "6000.7.1f1",
  "graphicsDeviceType": "Direct3D12",
  "qualityTier": "URP-Mobile",
  "isPlaying": true,
  "frameCount": 120,
  "timeSeconds": 2.0,
  "screenWidth": 1280,
  "screenHeight": 720,
  "loadedScenes": ["Map_MobilePilot"],
  "activeRendererCount": 420,
  "camera": {
    "name": "Main Camera",
    "orthographic": true,
    "orthographicSize": 18.0,
    "fieldOfView": 45.0,
    "position": { "x": 0.0, "y": 28.0, "z": -28.0 },
    "eulerAngles": { "x": 35.0, "y": 45.0, "z": 0.0 }
  }
}
```

---

## 2. Hợp đồng Chuyển trạng thái Tái lập (`unity-pipeline`)

Điều khiển trạng thái chụp tái lập trực tiếp qua `unity command` / `script eval` / `script run` ngoài `Assets/`:

| Mục đích kiểm chứng | Lệnh / API Unity 6 | Ghi chú |
| --- | --- | --- |
| **Giữ Editor chạy nền ổn định** | `unity command editor set_auto_tick --enabled true` | Bắt buộc trên Windows khi cửa sổ Unity mất focus |
| **Phát hiện hộp thoại treo** | `unity command editor status --format json` | Nếu `status == "blocked_by_dialog"` → dừng ngay, báo user |
| **Chuyển Quality Tier** | `QualitySettings.SetQualityLevel(tierIndex, true)` | Kiểm thử các URP Pipeline Asset (`High` / `Medium` / `Low`) |
| **Chụp Stress / Multi-View Panel** | `QaCaptureAndInspectTools.CaptureMultiViewPanelJson` | Ghép panel `2×1` / `2×2` (`(0,0,0)`, gầm cầu, mép nước, Eye-Level 1:1) |
| **Chụp nhanh Game/Scene View** | `unity command capture game_view\|scene_view --output-path ...` | Kiểm tra nhanh khung hình/HUD không cần viết C# |
| **Kiểm tiếp đất theo Root** | `SampleSceneProbe.AuditGroundingJson` | Đo khoảng hở tiếp xúc mặt đất `< 5 mm` cho công trình/prop |

---

## 3. Bảng Bất biến Định lượng (4 Tầng Kiểm định)

### A. Tầng 0 — Cổng 0-Token Pre-QA Gate (`scripts/orchestrator/qa_precheck.py`)

| Stage | File đầu vào bắt buộc | Ngưỡng cứng (Fail ngay với 0 token AI nếu vi phạm) |
| --- | --- | --- |
| **`blender-asset`** | `lod-stats.json` | `0` non-manifold, `0` degenerate, đạt ngân sách tam giác theo Tier A–D, `LOD1 <= 65%`, `LOD2 <= 25%` |
| **`shader-lookdev`** | `shader-audit.json` | `0` compile/lint errors, `0` warnings, `0` Ortho-safety violations (`unity_OrthoParams.w`) |
| **`flora-terrain`** | `grass-report.json` | `useInstancing == false`, `renderMode == "Grass"` (cấm `VertexLit`), `anchoredPct >= 85%`, cầu `>= 0.55 m`, bến `>= 0.45 m`, `|meanLumaDelta| <= 18`, `meanHueDeltaDeg <= 18`, `clashPixelPct <= 8%` |
| **`level-assembly`** | `budget.json`, `playmode-snapshot.json`, *(tùy chọn `ai-asset-report.md`)* | `consoleErrors == 0`, `shaderErrors == 0`, Mobile LOD0 `<= 150,000` tris, `allOriginalsIntact == true` |

### B. Tầng 1 — Hình học & Bố cục (`VerifySceneGeometry.cs` + `spatial_layout_solver.py`)

| Hệ thống | Kịch bản kiểm chứng | Ngưỡng bắt buộc |
| --- | --- | --- |
| **Bố cục Gate 2.5** | `spatial_layout_solver.py --audit` | `0` errors (`drift <= 2.2 m`, khoảng đệm giao thông `>= 1.70 m`) |
| **Hiệu chuẩn Camera** | `rectify_ground_plane.py` + `overlay_compare.py` | `reprojectionErrorPx < 1.5 px`; Stage 2 Plinth overlay lệch `<= 2–3%` |
| **Tiếp xúc & Khớp nối Scene** | `VerifySceneGeometry.cs` + `SampleSceneProbe.AuditGroundingJson` | `0` floating objects, `0` boats on land, `0` disconnected docks, `0` pink shaders, khoảng hở đế `< 5 mm` |

### C. Tầng 2 — Bất biến Thị giác Có trạng thái (`scripts/python/compare_captures.py`)

| Loại kiểm chứng | Cờ lệnh `compare_captures.py` | Ngưỡng chuẩn | Ý nghĩa |
| --- | --- | --- | --- |
| **Ảnh không trống / không lock màn hình** | *(mặc định)* | `8 < meanLuma < 245` và `lumaStdDev > 12` | Bắt khung hình đen/trắng hoặc xanh đặc khi lock Windows |
| **Hoàn nguyên về baseline (Reversible)** | `--max-mean-delta 2.0` | Khung hình sau khi reset camera / lighting / Play Mode | Chứng minh không rò rỉ trạng thái |
| **Chặn hồi quy ngoài phạm vi** | `--max-changed <P>` | `<= 1.0%` cho vùng không sửa | Đảm bảo sửa khu vực A không hỏng khu vực B |
| **Chứng minh hiệu ứng có tác dụng (Delta)** | `--min-changed <P>` | Thay đổi lighting/mist/reflection/camera `> 5–10%` | Bắt shader hoặc preset không kích hoạt |
| **Bỏ qua viền HUD / lề Studio** | `--roi x,y,w,h` | Vùng trung tâm đối tượng (vd: 60% × 76%) | Chống nhiễu do nhãn chữ hoặc nền ngoài |

---

## 4. Hợp đồng Đóng gói Bằng chứng Trực quan

1. **Consolidated Contact Sheet (Giảm ~50–65% vision tokens):** Gom nhiều góc máy vào bảng `2×1` / `2×2` / `3×2` qua `QaCaptureAndInspectTools.CaptureMultiViewPanelJson` hoặc `scripts/python/build_contact_sheet.py` trước khi stage vào `qa-sandbox/evidence/`.
2. **Before/After Slider:** Dùng [compare.html](templates/compare.html) (copy sang `<project>/artifacts/compare.html`) để đối chiếu trực quan 3 chế độ (`Slider`, `Overlay`, `Diff`).
3. **Bảo vệ Baseline:** Không tự ý ghi đè `artifacts/qa-baseline/`; chỉ cập nhật khi người dùng phê duyệt mốc mới kèm ghi chú Unity version, Graphics API và commit SHA.
