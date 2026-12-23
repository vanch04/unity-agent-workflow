# Verification Contracts & Quantitative Invariants (Unity 6)

Tài liệu này chuyển thể trực tiếp bộ tiêu chuẩn kiểm chứng định lượng của `jx3d` (`verify.mjs`, `verify-wildlife.mjs`, `verify-village-npcs.mjs`, `verify-npc-animation.mjs`, `check-npc.mjs`) sang **Unity 6 + `unity-cli` + `com.unity.pipeline`**.

---

## 1. Hợp đồng `RuntimeMetrics` JSON (thay cho `window.metrics`)

Mọi kịch bản kiểm tra Play Mode đọc trạng thái qua `AgentScripts/Checks/SampleSceneProbe.cs` (hoặc runtime service tương đương chỉ đọc trạng thái, không để lại log rác trong `Assets/`). Schema JSON tối thiểu:

```json
{
  "unityVersion": "6000.x",
  "graphicsDeviceType": "Direct3D12",
  "qualityTier": "High",
  "resolution": { "width": 1920, "height": 1080 },
  "frameCount": 120,
  "clock": { "elapsedSeconds": 0.0, "isPaused": true, "seed": 84261 },
  "camera": {
    "preset": "Home",
    "target": [0.0, 0.0, 0.0],
    "yawDeg": 46.0,
    "pitchDeg": 28.35,
    "orthoSize": 12.71
  },
  "weather": {
    "mode": "Sun",
    "daylight": "Afternoon",
    "storm": false,
    "intensity": 0.0,
    "reflections": true,
    "snowfall": 0.0,
    "coverage": 0.0
  },
  "activeRegions": ["Courtyard"],
  "counts": { "wildlife": 0, "npcs": 0, "activeRenderers": 0 }
}
```

---

## 2. Hợp đồng `ScenarioRunner` (thay cho URL Query Flags của web)

Thay vì phụ thuộc tham số URL (`?still`, `?low`, `?rain`, `?view=training`, `?npc=23&work`), điều khiển trạng thái tái lập bằng **1 hàm cấu hình kịch bản** gọi qua `unity command script run` / `script eval` (hoặc `ScenarioConfig` ScriptableObject):

| Tham số `jx3d` gốc | Tương đương trong Unity 6 | Mục đích kiểm chứng |
| --- | --- | --- |
| `?still` | `WorldClock.PauseAt(0f)` | Đóng băng thời gian để chụp đối chiếu deterministically |
| `?low` / `?quality=medium` | `QualitySettings.SetQualityLevel(tierIndex, true)` | Kiểm thử các URP Pipeline Asset (`High` / `Medium` / `Low`) |
| `?rain` / `?storm` / `?snow` / `?time=dawn` | `WeatherController.ApplyPreset(mode, daylight, intensity, coverage)` | Chuyển nhanh thời tiết & ánh sáng không cần bấm UI thủ công |
| `?view=training` / `?view=map` | `CameraController.JumpToPreset("Training")` | Nhảy chính xác tới mốc camera (bỏ qua lerp để chụp ổn định) |
| `?npc=23&still` / `?npc=6&work` | `CameraController.FocusNpc(23, followWork: true)` | Soi từng NPC tại điểm neo hoặc khi đang diễn hoạt |
| `?npc-check` (`sampleNpcMotion`) | `AgentScripts/Checks/` gọi `WorldClock.Seek(t)` trong vòng lặp | Lấy mẫu chuyển động định lượng mà không phải đợi thời gian thực |

---

## 3. Bảng bất biến định lượng (Quantitative Invariants)

Chia nhỏ theo 4 nhóm — mỗi nhóm chạy đúng tầng kiểm thử phù hợp:

### A. Bất biến thị giác có trạng thái (`scripts/compare_captures.py`)

| Loại kiểm chứng | Cờ lệnh `compare_captures.py` | Ngưỡng tham khảo (rút từ `jx3d`) | Ý nghĩa |
| --- | --- | --- | --- |
| **Ảnh không trống / không bị lock màn hình** | *(mặc định)* | `8 < meanLuma < 245` và `lumaStdDev > 12` | Bắt màn hình đen/trắng hoặc màn hình xanh đặc khi lock Windows |
| **Hoàn nguyên về baseline (Reversible)** | `--max-mean-delta 2.0` | `Home` sau orbit/pan, `Sun` sau `Rain/Snow` | Chứng minh reset camera / thời tiết không để rò rỉ trạng thái |
| **Chặn hồi quy ngoài phạm vi** | `--max-changed <P>` | Ví dụ `<= 1.0%` cho vùng không sửa | Đảm bảo sửa khu vực A không làm hỏng khung hình khu vực B |
| **Chứng minh hiệu ứng có tác dụng (Delta)** | `--min-changed <P>` | Mưa `> 40%`, Bão vs Mưa `> 25%`, Phủ tuyết `> 30%`, Tuyết rơi `> 0.02%`, Phản chiếu `> 0.1%`, Camera orbit/zoom `> 10%`, Chuyển động `> 0.005%` | Bắt nút bấm chết, shader mất tác dụng, hoặc animation đứng im |
| **Bỏ qua viền HUD / lề Studio** | `--roi x,y,w,h` | Vùng trung tâm model (vd: 60% × 76%) | Chống lệch kết quả do nhãn chữ hoặc nền ngoài |

### B. Bất biến mô phỏng thuần logic (EditMode Tests — Không cần GPU)

| Hệ thống | Kịch bản kiểm chứng | Ngưỡng bắt buộc |
| --- | --- | --- |
| **`CoordBridge`** | Round-trip Three.js ↔ Unity, đảo yaw, đảo winding | Sai số `< 1e-5` m / rad |
| **Đàn thú hoang (`Wildlife`)** | Mô phỏng `>= 300s` trên `>= 3` seed độc lập | Đủ số lượng từng loài; mọi con đều di chuyển (`travel > 0`); không lọt vào vùng cấm/làng/sân tập; cách bờ nước `> 6 m`; cách đường `> 1 m`; khoảng cách cặp thú `> 2.12 m` |
| **Deterministic Replay** | Chạy `Seek(0)` → `Seek(300)` hai lần cùng seed | Vị trí & góc quay khớp **bit-for-bit** |

### C. Bất biến cơ học & tiếp xúc (PlayMode Tests / `AgentScripts/Checks/`)

| Hệ thống | Kịch bản kiểm chứng | Ngưỡng bắt buộc |
| --- | --- | --- |
| **Định vị NPC tĩnh (Anchor & Sole Contact)** | Đo 2 bàn chân × 3 điểm đế trên collider/terrain thật | Đúng anchor `worldX/worldZ` đã duyệt; sai số hở/lún đế chân `< 5 mm` (`0.005 m`) |
| **Hoạt ảnh & Lịch trình NPC (Routine Cycle)** | Lấy mẫu chu kỳ (vd `96s` ở `24 Hz`) cho toàn bộ NPC | Trong bán kính vùng cho phép (`<= radius + 5 mm`); đủ hoạt động chính & biến thể; không đi giật lùi (`backstep < 0.05 m/s`); `0` va chạm vật cản; chạm đất khi đứng `< 9 mm`; trượt chân trụ `< 9 mm`; sai số IK `< 9 mm`; sai số socket đạo cụ tay `< 13 mm`; cự ly tối thiểu giữa 2 NPC `> 0.80 m` |
| **Tương tác cặp NPC (Dialogue)** | Hai NPC hẹn gặp trò chuyện | Khoảng cách `< 1.65 m`, hướng mặt đối diện (`dot < -0.99`), luân phiên nói/nghe đồng bộ |

### D. Bất biến Camera & Input (PlayMode Tests)

- **Xoay đủ 360° vượt biên `±180°`:** Thực hiện 4 lượt kéo `90°` liên tiếp — mỗi lượt đạt `90° ± 1°` (bắt lỗi kẹp góc / lật dấu Euler).
- **WASD theo hướng camera:** Kiểm tra tích vô hướng vector dịch chuyển với trục `right`/`forward` của camera; sai lệch hướng `< 3 cm` trên bước `> 0.5 m`.
- **Mất focus (`OnApplicationFocus(false)`):** Nhả sạch phím giữ và trạng thái kéo chuột, không bị trôi camera khi quay lại cửa sổ.

---

## 4. Hợp đồng duyệt trực quan (Visual Evidence Packaging)

1. **Multi-Asset / Multi-Angle Contact Sheet:** Dùng `python scripts/build_contact_sheet.py` gom các ảnh chụp trong `artifacts/qa-runs/<run>/` thành 1 ảnh lưới có nhãn ID/tên/chiều cao (và 1 ảnh `scale-lineup.png` nếu là bộ nhân vật/công trình) trước khi review.
2. **Before/After Slider:** Mở [artifacts/compare.html](../artifacts/compare.html) (hoặc mở kèm tham số `?ref=...&cur=...`) để đối chiếu 3 chế độ (`Kéo so sánh`, `Chồng ảnh`, `Sai khác`) ở từng vùng zoom.
3. **Không bao giờ ghi đè `artifacts/qa-baseline/`** trong các lần chạy thường xuyên; chỉ cập nhật baseline khi có quyết định rõ ràng kèm Unity version, Graphics API, GPU và revision commit.
