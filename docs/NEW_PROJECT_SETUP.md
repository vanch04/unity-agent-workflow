# Hướng dẫn Khởi tạo & Setup Dự án Unity 6 Mới (`NEW_PROJECT_SETUP.md`)

Tài liệu này hướng dẫn mang bộ kit `unity-agent-workflow` vào **bất kỳ dự án Unity 6 nào** (mới hoàn toàn **Type A** hoặc có sẵn thư viện asset **Type B**, chạy **URP** hoặc **BIRP**, **Mobile** hoặc **PC**) mà không cần lồng dự án game vào trong kho bộ kit.

---

## 0. Yêu cầu môi trường

- **Unity 6 (`6000.x`)** + **Unity CLI** (`unity --version`) và plugin Unity chính chủ của Antigravity (`using-unity` + `unity-pipeline`).
- **Blender `5.2+`** (`blender --version` hoặc đặt biến môi trường `BLENDER_BIN`) — bắt buộc cho mọi bước tạo 3D mesh/foliage.
- **Python `3.10+`** (pure stdlib, không cần `pip install`). **Lưu ý Windows:** Nếu `python --version` bị chặn bởi Microsoft Store AppExecutionAlias stub (`Access denied / cannot be accessed`), vào *Settings → Apps → Advanced app settings → App execution aliases* tắt `python.exe`/`python3.exe` (hoặc cài Python chính thức vào `PATH` / trỏ tới Python đi kèm Blender `5.2`) để `hooks.json` (`PreToolUse` guard) luôn chạy ổn định.

---

## Bước 1 — Gắn Bộ Kit vào Dự án Unity Đích (chọn 1 trong 3 cách)

### Cách A — Cài Global Plugin dùng chung cho mọi dự án *(Khuyến nghị)*
```powershell
git clone https://github.com/vanch04/unity-agent-workflow.git "$env:USERPROFILE\.gemini\config\plugins\unity-agent-workflow"
```
→ Tự động nạp `plugin.json`, `hooks.json` (Safety Guard `PreToolUse`), `rules/AGENTS.md`, và toàn bộ 18 skill `u3d-*` cho mọi dự án Unity trên máy.

### Cách B — Gắn theo Team Repo (Git Submodule)
Chạy tại thư mục gốc `<YourUnityProject>`:
```bash
git submodule add https://github.com/vanch04/unity-agent-workflow.git .agents/plugins/unity-agent-workflow
```

### Cách C — Kế thừa qua `<YourUnityProject>/.agents/skills.json` *(ẩn pipeline/platform không dùng)*
Giữ bộ kit ở một thư mục độc lập (`<kit>`) và tạo `<YourUnityProject>/.agents/skills.json`:

| Loại dự án đích | Danh sách `"exclude"` khuyến nghị |
| --- | --- |
| **URP Mobile** (Android/iOS/WebGL) | `["u3d-birp-rendering"]` |
| **BIRP Mobile** (Android/iOS) | `["u3d-urp-rendering"]` |
| **URP PC / Desktop** | `["u3d-birp-rendering", "u3d-mobile-optimization"]` |
| **BIRP PC / Desktop** | `["u3d-urp-rendering", "u3d-mobile-optimization"]` |

```json
{
  "inherits": [
    {
      "path": "<path-to-kit>/.agents/skills.json",
      "exclude": ["u3d-birp-rendering"]
    }
  ]
}
```
*(Nếu bộ kit nằm cùng thư mục cha với dự án game, có thể dùng đường dẫn tương đối ví dụ `"../unity-agent-workflow/.agents/skills.json"`.)*

---

## Bước 2 — Cài Package Unity (`com.unity.pipeline` + Shared UPM Packages)

> **Tuyệt đối không sửa tay `Packages/manifest.json`** — luôn cài qua `unity` CLI hoặc Unity Package Manager UI.

1. Cài cầu nối Editor/Play Mode `com.unity.pipeline`:
   ```bash
   unity pipeline install --project-path "<YourUnityProject>"
   ```
2. Cài **Core UPM Package** (bắt buộc cho cả URP & BIRP) + **đúng 1 gói Shader** theo Render Pipeline của dự án (xem chi tiết tại [packages/README.md](../packages/README.md)):

   **Dự án URP:**
   ```bash
   unity command package add --project-path "<YourUnityProject>" --name "file:<relPathToKit>/packages/com.vanch.u3d-workflow.core" --confirm true --wait true
   unity command package add --project-path "<YourUnityProject>" --name "file:<relPathToKit>/packages/com.vanch.u3d-workflow.urp"  --confirm true --wait true
   ```

   **Dự án BIRP:**
   ```bash
   unity command package add --project-path "<YourUnityProject>" --name "file:<relPathToKit>/packages/com.vanch.u3d-workflow.core" --confirm true --wait true
   unity command package add --project-path "<YourUnityProject>" --name "file:<relPathToKit>/packages/com.vanch.u3d-workflow.birp" --confirm true --wait true
   ```
   *(Hoặc dùng Git URL: `https://github.com/vanch04/unity-agent-workflow.git?path=/packages/com.vanch.u3d-workflow.core` và `.urp` / `.birp`.)*

---

## Bước 3 — Khởi tạo Khung Sandbox Multi-Scene & Tài liệu Dự án (`0` Domain Reload)

Mở dự án trong Unity Editor, sau đó chạy trực tiếp script từ `<kit>/scripts/` (**không copy script vào `Assets/`**):

```bash
# 1. Bật auto-tick để Editor chạy mượt khi ở nền
unity command editor set_auto_tick --project-path "<YourUnityProject>" --enabled true

# 2. Khởi tạo thư mục cô lập Assets/_AI_Generated/{Data/Catalogs,Shared,Maps}/ + AgentBuilders/ + docs/SCENES_INDEX.json
unity command script run --project-path "<YourUnityProject>" \
  --file "<kit>/scripts/unity/Checks/BootstrapAiSandbox.cs" \
  --entry BootstrapAiSandbox.InitProjectJson --args '[""]'

# 3. Tạo hộp context riêng cho Scene/Map đầu tiên (lặp lại cho mỗi map mới)
unity command script run --project-path "<YourUnityProject>" \
  --file "<kit>/scripts/unity/Checks/BootstrapAiSandbox.cs" \
  --entry BootstrapAiSandbox.InitSceneJson --args '["map-01","Map 01"]'
```

Sau đó copy các file mẫu từ `<kit>/docs/templates/` sang dự án đích:
- [`.gitignore.unity`](templates/.gitignore.unity) → `<YourUnityProject>/.gitignore` (loại trừ `Library/`, `Temp/`, `obj/`, `artifacts/qa-runs/` và bảo vệ `docs/`, `AgentBuilders/`, `.agents/`).
- [`PROJECT_CONTEXT.template.md`](templates/PROJECT_CONTEXT.template.md) → `<YourUnityProject>/docs/PROJECT_CONTEXT.md` (điền Archetype, Pipeline, Platform, ngân sách Mobile/PC).
- [`compare.html`](templates/compare.html) → `<YourUnityProject>/artifacts/compare.html` (xem đối chiếu QA trực quan).
- [`pipeline.template.json`](templates/pipeline.template.json) → `<YourUnityProject>/artifacts/dispatch/pipeline.json` *(khi muốn chạy Dual-Mode Orchestrator UI + CLI)*.

Xuất snapshot cấu trúc dự án lần đầu:
```bash
python -B "<kit>/scripts/python/export_context_worktree.py" --project "<YourUnityProject>"
```

---

## Bước 4 — Nhánh Khởi động Theo Loại Dự án

### Type A — Dự án Greenfield (Tự dựng Level & Asset từ đầu)
1. Bắt đầu từ **Phase 0 (`HC-0`)**: gửi ảnh Ref cho Agent → Agent tạo `<YourUnityProject>/docs/art-direction.md` (từ [`art-direction.template.md`](templates/art-direction.template.md)) và `docs/scenes/<sceneId>/production-plan.md` → **dừng chờ bạn duyệt**.
2. Tiếp tục lần lượt `HC-1` (Camera Calibration + Spatial Gate 2.5 + Terrain Graybox) → `HC-2` (Asset 100% Blender-only, tối đa 1–2 asset/lô) → `HC-3` (`3A → 3D`).

### Type B — Dự án Có Sẵn Thư Viện Asset (`Assets/ArtResources/`, `Assets/Art/`, `Assets/Prefabs/`)
1. **Khóa Read-Only thư mục gốc:** Toàn bộ thư mục artist gốc tuyệt đối không bị Agent sửa/đổi tên/di chuyển (đã được bảo vệ tự động thêm bởi `hooks.json`).
2. **Lập chỉ mục Incremental Hash128** (chỉ chạy `< 1s` khi re-index):
   ```bash
   unity command script run --project-path "<YourUnityProject>" \
     --file "<kit>/scripts/unity/Checks/IndexAssetLibrary.cs" \
     --entry IndexAssetLibrary.IndexToJson --args '["Assets/ArtResources"]'
   ```
3. Đọc bản tóm tắt gọn `Assets/_AI_Generated/Data/Catalogs/asset-library-summary.json` (`< 6 KB`) và lọc ứng viên offline qua `scripts/python/query_asset_catalog.py` — **không đọc trực tiếp toàn bộ `asset-library-catalog.json`**.
4. Chạy theo chính sách **Design-First**: xếp thẳng asset gốc read-only qua `LevelAssemblyTools.cs`, chỉ bật **Optimization Pass** khi Level Design đã chốt đẹp và bạn yêu cầu.

---

## Bước 5 — Kiểm tra Sẵn sàng (Smoke Check)

```bash
# Kiểm tra kết nối Unity Editor & Console sạch (0 error)
unity status --project-path "<YourUnityProject>" --format json
unity command console status --project-path "<YourUnityProject>"

# Kiểm tra cấu hình Orchestrator đồng bộ AGY UI <-> CLI (nếu đã tạo pipeline.json)
powershell -ExecutionPolicy Bypass -File "<kit>/scripts/orchestrator/run_pipeline.ps1" -Mode status -ProjectPath "<YourUnityProject>"
```

Xem thêm kiến trúc thư mục tại [PROJECT_STRUCTURE_RULES.md](PROJECT_STRUCTURE_RULES.md), quy trình tổng thể tại [WORKFLOW.md](WORKFLOW.md), và điều phối UI/CLI tại [AGY_DISPATCH_BRIDGE.md](AGY_DISPATCH_BRIDGE.md).
