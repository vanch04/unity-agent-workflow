# Unity Agent Workflow — Báo cáo Phân tích & Đặc tả Nâng cấp (`v4.4 → v4.5 / v4.6 / v4.7`)

> **Mục đích tài liệu:** Bản bàn giao kỹ thuật trọn gói (self-contained) để một AI/Engineer khác có thể đọc và triển khai trực tiếp mà không cần lịch sử chat trước đó.  
> **Repo gốc:** `<kit>/` (`unity-agent-workflow`)  
> **Baseline kiểm định:** Commit `bea7dd4` (`v4.4+`), ngày kiểm định `2026-12-28` / `2026-12-29`.  
> **Mục tiêu cuối (North Star):** Cho phép người dùng ném hàng loạt thư mục map + ảnh ref (`inbox/<mapId>/`) để hệ thống AI tự đọc ref, tự tái sử dụng asset dùng chung, tự lập kế hoạch DAG và tự chạy sản xuất hàng loạt map Unity 6 (100% Blender-only meshes + Blind QA cô lập) với độ an toàn cao.

---

## 1. Hiện trạng kỹ thuật (`v4.4+`) — Đã kiểm định trực tiếp trên ổ đĩa

### 1.1. Phần đã hoàn thiện & PASS 100%
- `validate_pack.py --self-test`: **PASS** (`18` skills, `plugin.json`, `rules/AGENTS.md`, `skill-router.json`, `.agents/skills.json`, `lessons/arch-styles+art-styles`, `0` YAML, toàn bộ Markdown links hợp lệ).
- `scripts/python/u3d_pretool_guard.py --self-test`: **PASS** (`33/33` test cases cho `hooks.json` PreToolUse guard).
- `scripts/orchestrator/qa_precheck.py --self-test`: **PASS** (0-token deterministic Pre-QA gate).
- `scripts/python/overlay_compare.py --self-test`: **PASS** (đã có flood-fill/adaptive fix).
- `scripts/python/lint_shaders.py --self-test`: **PASS**.
- Cú pháp PowerShell & JSON: `run_pipeline.ps1` (`0` lỗi AST), `watch_dispatch.ps1` (`0` lỗi AST), toàn bộ JSON hợp lệ (`0` lỗi).
- Vệ sinh tham chiếu cũ: `0` hits cho `scripts/dispatch`, `u3d-environment-life`, `u3d-interaction`, `samples/jx3d`.
- Python compile (`26` files): `25/26` file compile bình thường; riêng `scripts/orchestrator/runners/u3d_stage_qa_workflow.py` có top-level `await` ở dòng 647 (đúng thiết kế cho runtime async `run_workflow` của AGY UI).
- Hạ tầng lưu lịch sử theo từng bước đã tách sạch: `<project>/artifacts/dispatch/runs/<stepId>/attempt-XX/{builder-result.json,qa-report.json,qa-sandbox/}` — rất thuận lợi để nâng cấp chạy song song mà không đụng file.

### 1.2. 3 lỗi/lệch pha cần vá NGAY trước khi code tính năng mới
Hiện working tree có 2 file chưa commit (`M scripts/orchestrator/config/roles.json`, `M scripts/tool-registry.json`) chứa các vấn đề sau:

1. **[CRITICAL] `scripts/tool-registry.json` bị rút gọn làm sai tên hàm C# và tên cờ CLI thật:**
   - Do ép kích thước dưới `maxRegistryBytes: 4096` (`4,053 B`), bản sửa chưa commit đã cắt ngắn tên method và CLI flags:
     - `AuditPrefabGeometryJson,CaptureStudySheetJson` → bị cắt thành `AuditPrefab,CaptureStudy`
     - `PaintDomainWarpedGrassJson` → `PaintDomainWarpedGrass`
     - `PlaceDirectSlotsJson,SmoothCoastlineTerrainJson,BakeTerrainColorMapJson` → bị mất hậu tố `Json`
     - `InspectShadersAndDetailsJson,CaptureMultiViewPanelJson` → `InspectShaders,CaptureMultiView`
     - `AuditGroundingJson` → `AuditGrounding`
     - `image_to_pbr.py`: `--make-seamless|--alpha-cutout` → bị sửa sai thành `--seamless|--cutout`
     - `blender_asset_template.py`: `--out-dir` → bị sửa sai thành `--out`
   - **Yêu cầu sửa:** Khôi phục 100% tên method C# và cờ CLI chính xác. Nâng `maxRegistryBytes` lên `4608` (hoặc `5120`) trong `tool-registry.json` & `validate_pack.py` (nếu có check), hoặc rút gọn key metadata JSON (như `forbidsRewriting`/`verifiedOn`) thay vì cắt tên hàm/cờ.

2. **[ENV RISK] `hooks.json` gọi `python -B scripts/python/u3d_pretool_guard.py` dễ vướng Windows Store stub:**
   - Trên máy Windows mục tiêu, lệnh `python` mặc định có thể trỏ vào Microsoft Store AppExecutionAlias stub (`Access denied / cannot be accessed`), trong khi Python thật có thể nằm trong bản cài chính thức hoặc đi kèm Blender (`<BlenderInstallDir>\<ver>\python\bin\python.exe`).
   - **Yêu cầu sửa:** Ghi rõ trong `NEW_PROJECT_SETUP.md` bước tắt Windows Store App Execution Alias / kiểm tra `python --version`, và cân nhắc bổ sung wrapper/fallback tìm Python thật để PreToolUse guard không fail im lặng.

3. **[DOCS DRIFT] Role mới `shader-lookdev-birp` trong `roles.json` chưa đồng bộ vào docs:**
   - `roles.json` đã tách `shader-lookdev` (URP) và `shader-lookdev-birp` (BIRP), cả 2 cùng map `pairedQa: "qa-shader"` (`stage: "shader-lookdev"`, tương thích hoàn toàn với `qa_precheck.py` và `qa-report-schema.json`).
   - **Yêu cầu sửa:** Cập nhật `docs/AGY_DISPATCH_BRIDGE.md` (dòng 58) và `docs/WORKFLOW_V4_UPGRADE_PLAN.md` (dòng 11) cho khớp 5 Builder roles.

---

## 2. Chẩn đoán kiến trúc điều phối hiện tại (`v4.4`)

- **Đã đạt (Context Isolation):** Mỗi bước Builder và mỗi bước Blind QA đều mở phiên agent/tiến trình độc lập, context sạch, không lẫn lịch sử chat hay code.
- **Chưa đạt (Sequential State Machine — 0% Parallelism & Chưa có Auto-Planner):**
  1. Cả `u3d_stage_qa_workflow.py` (`for step in steps: await agent(...)`) lẫn `watch_dispatch.ps1` đều chạy **100% tuần tự**.
  2. Chưa có cơ chế tự đọc thư mục ref để sinh `pipeline.json`; con người/Orchestrator bên ngoài vẫn phải viết tay `pipeline.json` cho từng map.
- **Ràng buộc vật lý bắt buộc phải tôn trọng trong Unity:**
  - **Bắt buộc tuần tự (`resourceLock: "unity"`):** Mọi tác vụ chạm vào Unity Editor (`shader-lookdev`, `shader-lookdev-birp`, `flora-terrain`, `level-assembly`) bị khóa đơn tiến trình (Single-Process Lock). Không được để 2 sub-agent cùng ghi vào 1 project Unity cùng lúc.
  - **Chạy song song hoàn toàn (`resourceLock: "none"`):** Nhiều tiến trình `blender-asset` (Blender 5.2 headless trên thư mục asset riêng), toàn bộ `qa-*` Blind QA Critics (sandbox read-only riêng), và các tool Python độc lập (`image_to_pbr.py`, `lint_shaders.py`, `qa_precheck.py`).

---

## 3. Kiến trúc đích: Autonomous Map Factory (`Director-to-DAG`)

Không chọn thuần DAG tĩnh (không tự chạy được nhiều map) và cũng không chọn thuần AI tự do không rào chắn (dễ vỡ Unity lock, lặp vô hạn, đốt sạch quota). Giải pháp chuẩn là **kiến trúc 3 tầng ghép `Director (B) → Hybrid Parallel DAG (A) → Multi-Map Batch Queue`**:

### Giai đoạn 1 (`v4.5`) — Nâng cấp Động cơ Thực thi lên Hybrid Parallel DAG

#### 3.1.1. Mở rộng Schema `pipeline.json` (Tương thích ngược 100% với `v4.4`)
Thêm các trường tùy chọn sau (nếu bỏ trống, hệ thống giữ nguyên hành vi tuần tự `v4.4`):

```json
{
  "version": "4.5",
  "pipelineId": "map-ngudoc-batch",
  "status": "queued",
  "projectPath": "<PATH_TO_UNITY_PROJECT>",
  "model": "gemini-4-neon",
  "maxParallel": 3,
  "maxBlenderParallel": 2,
  "staggerSeconds": 3,
  "failPolicy": "cancel-dependents",
  "steps": [
    {
      "stepId": "sculpt-dragon",
      "role": "blender-asset",
      "dependsOn": [],
      "resourceLock": "none",
      "taskFile": "artifacts/dispatch/steps/sculpt-dragon.md",
      "qa": { "qaRole": "qa-blender-asset", "refFiles": [], "evidenceFiles": [] }
    },
    {
      "stepId": "build-gate",
      "role": "blender-asset",
      "dependsOn": [],
      "resourceLock": "none",
      "taskFile": "artifacts/dispatch/steps/build-gate.md",
      "qa": { "qaRole": "qa-blender-asset", "refFiles": [], "evidenceFiles": [] }
    },
    {
      "stepId": "assemble-zone1",
      "role": "level-assembly",
      "dependsOn": ["sculpt-dragon", "build-gate"],
      "resourceLock": "unity",
      "taskFile": "artifacts/dispatch/steps/assemble-zone1.md",
      "qa": { "qaRole": "qa-level", "refFiles": [], "evidenceFiles": [] }
    }
  ]
}
```

#### 3.1.2. Cập nhật `scripts/orchestrator/config/roles.json`
Gắn trường `"resourceLock"` mặc định cho từng role:
- `blender-asset` → `"resourceLock": "none"`, `"pool": "blender"`
- `shader-lookdev`, `shader-lookdev-birp`, `flora-terrain`, `level-assembly` → `"resourceLock": "unity"`, `"pool": "unity"`
- Tất cả `qaCritics` (`qa-blender-asset`, `qa-shader`, `qa-flora`, `qa-level`) → `"resourceLock": "none"`, `"pool": "qa"`

#### 3.1.3. Đặc tả triển khai cho 2 Runner
1. **AGY UI (`scripts/orchestrator/runners/u3d_stage_qa_workflow.py`):**
   - Kiểm tra đồ thị `dependsOn` ngay lúc khởi động (phát hiện cycle / missing dependency → fail-fast trước khi tốn token).
   - Khởi tạo đồng bộ hóa:
     - `total_sem = asyncio.Semaphore(maxParallel)` (mặc định `3`)
     - `blender_sem = asyncio.Semaphore(maxBlenderParallel)` (mặc định `2` — chống OOM RAM/VRAM khi nhiều Blender Cycles bake cùng lúc)
     - `unity_lock = asyncio.Lock()` (chỉ 1 step `resourceLock == "unity"` chạy tại 1 thời điểm; **nhả `unity_lock` ngay sau khi Builder xong** để Blind QA của chính step đó chạy ngoài khóa Unity!)
     - `state_lock = asyncio.Lock()` bảo vệ mọi thao tác cập nhật `pipe_doc` và gọi `_save_json_atomic(pipeline_path, pipe_doc)`.
   - Vòng lặp DAG scheduler:
     - Tìm tất cả step có `status == "queued"` và mọi `dep` trong `dependsOn` đều `done`.
     - Launch song song qua `asyncio.create_task` (cách nhau `staggerSeconds` để tránh dính rate-limit API).
     - Khi 1 task kết thúc (`asyncio.wait(..., return_when=FIRST_COMPLETED)`), đánh giá tiếp các step mới đủ điều kiện.
   - Xử lý `failPolicy`:
     - `"cancel-dependents"` (mặc định): Khi step `X` chuyển sang `needs_human` / `failed`, chỉ đánh dấu `status: "blocked_by_dep"` cho các step phụ thuộc trực tiếp/gián tiếp vào `X`; các nhánh độc lập khác vẫn chạy xong và lưu kết quả sạch.
     - `"halt-all"`: Dừng toàn bộ ngay khi có 1 step fail.

2. **CLI (`scripts/orchestrator/runners/watch_dispatch.ps1`):**
   - Chuyển vòng chạy `pipeline.json` từ đồng bộ sang **non-blocking scheduler loop**:
     - Quản lý danh sách `$runningJobs` (tối đa `maxParallel`, đếm riêng `$runningBlender <= maxBlenderParallel`, và 1 biến `$unityLockOwner`).
     - Spawn tiến trình worker nền (`Start-Process` / PowerShell Job) cho từng step đủ `dependsOn`; mỗi step ghi output vào `runs/<stepId>/attempt-XX/`.
     - **Single-Writer Pattern:** Chỉ duy nhất vòng lặp chính của `watch_dispatch.ps1` đọc kết quả khi tiến trình con kết thúc và ghi atomic vào `pipeline.json` → tuyệt đối `0` race condition ghi file.
     - Ngay khi Builder của 1 step `"unity"` xong, nhả `$unityLockOwner = $null` rồi mới đẩy phần `qa_precheck.py` + Blind QA của step đó chạy ở pool `"none"` (cho phép step Unity tiếp theo chạy song song trong lúc Blind QA đang chấm!).

---

### Giai đoạn 2 (`v4.6`) — Auto-Intake & `map-director` (Tự đọc ref → Tự sinh DAG)

#### 3.2.1. Quy ước thư mục đầu vào tối giản cho người dùng
Người dùng chỉ cần thả thư mục map vào `inbox/`:
```text
inbox/
  <mapId>/
    brief.txt          # (tùy chọn) 2-5 dòng ghi chú phong cách / biome / yêu cầu riêng
    overview/          # (tùy chọn) ảnh tổng thể / bản đồ
    zones/             # (tùy chọn) ảnh cận cảnh các khu vực
    heroes/            # (tùy chọn) ảnh công trình / tượng landmark chính
    *.png / *.jpg      # (hoặc thả lẫn tất cả ảnh vào gốc để AI tự phân loại)
```

#### 3.2.2. Pipeline Tự lập kế hoạch (`scripts/python/intake_map_folder.py` + Role `map-director`)
1. `intake_map_folder.py` (0-token): Quét `inbox/<mapId>/`, gọi `index_ref_catalog.py`, kiểm tra độ phân giải ảnh, đóng gói `artifacts/intake/<mapId>/intake-bundle.json`.
2. Role mới `map-director` (chạy 1 phiên ngắn):
   - Đọc `intake-bundle.json` + ảnh trong `inbox/<mapId>/` + tóm tắt thư viện tài nguyên (`asset-library-summary.json` / `query_asset_catalog.py`).
   - **Tự ưu tiên tái sử dụng Tier 1** từ `Assets/_AI_Generated/Shared/` (cây, đá, cầu, hàng rào đã pass QA ở các map trước) để giữ đồng bộ art style và tiết kiệm 40–60% quota.
   - Tự xuất ra 3 file chuẩn:
     - `docs/scenes/<mapId>/art-direction.md`
     - `docs/scenes/<mapId>/production-plan.md`
     - `artifacts/dispatch/pipelines/<mapId>.pipeline.json` (đúng chuẩn `v4.5` DAG với `dependsOn` + `resourceLock`).

---

### Giai đoạn 3 (`v4.7`) — Multi-Map Batch Queue & Overnight Safety

1. **File điều phối đa map (`artifacts/dispatch/batch-queue.json`):**
   - Danh sách `maps[]` với trạng thái độc lập (`queued` / `planning` / `running` / `done` / `needs_human` / `paused_quota`).
   - Hỗ trợ **chạy gối đầu liên map (Cross-Map Pipelining):** Các step `resourceLock: "none"` (Blender sculpt/bake, `image_to_pbr`, Blind QA) của **Map N+1** có thể chạy song song ngay trong lúc Unity (`resourceLock: "unity"`) đang lắp **Map N**.
2. **Cách ly lỗi theo từng Map:**
   - Nếu Map `N` chạm `needs_human` sau `maxQaRetries`, hệ thống đóng băng riêng Map `N`, sinh trang tổng hợp lỗi `artifacts/qa-runs/<mapId>/review-summary.html`, và **tự động chuyển tiếp sang Map `N+1`**.
3. **2 chế độ Checkpoint & Phanh Quota:**
   - `mode: "supervised"` (dùng cho map mẫu đầu tiên — giữ điểm dừng `HC-0/1/2` cho người duyệt).
   - `mode: "unattended-batch"` (chạy đêm hàng loạt — thay điểm dừng người dùng bằng `qa_precheck.py` + Blind QA gate).
   - **Quota Circuit Breaker (`minWeeklyQuotaPct`, mặc định `10`):** Trước mỗi step/map mới, đọc `agy usage --json`; nếu quota Weekly còn dưới ngưỡng thì dừng sạch sẽ ở ranh giới step (`status: "paused_quota"`) để tránh hỏng giữa chừng.
4. **Tự động nuôi Kho Asset Dùng Chung (`Shared Library Auto-Register`):**
   - Mọi asset Blender gắn tag `"reusable": true` sau khi pass `qa-blender-asset` tự động copy/đăng ký vào `Assets/_AI_Generated/Shared/` và cập nhật `asset-library-catalog.json` cho các map kế tiếp trong batch dùng ngay.

---

## 4. Checklist Kiểm định Bắt buộc cho AI Triển khai

Sau khi hoàn thành từng giai đoạn (đặc biệt là các bản vá ngay + `v4.5`), AI triển khai phải chạy và đạt **100% PASS** toàn bộ kiểm tra sau:

1. **Vá lỗi nền tảng:**
   - Khôi phục tên hàm C# và cờ CLI nguyên vẹn trong `scripts/tool-registry.json`.
   - Đồng bộ `shader-lookdev-birp` vào `docs/AGY_DISPATCH_BRIDGE.md` và `docs/WORKFLOW_V4_UPGRADE_PLAN.md`.
2. **Self-test toàn bộ kit:**
   - `python -B scripts/python/validate_pack.py --self-test` → `PASS`
   - `python -B scripts/python/u3d_pretool_guard.py --self-test` → `PASS`
   - `python -B scripts/orchestrator/qa_precheck.py --self-test` → `PASS`
   - `python -B scripts/python/lint_shaders.py --self-test` → `PASS`
   - `python -B scripts/python/overlay_compare.py --self-test` → `PASS`
3. **Kiểm tra cú pháp & mô phỏng DAG (`v4.5`):**
   - PowerShell AST parse check trên `run_pipeline.ps1` và `watch_dispatch.ps1` → `0` lỗi.
   - Viết unit test khô (`--self-test` hoặc mock pipeline) kiểm chứng 4 kịch bản DAG:
     1. 2 step `resourceLock: "none"` chạy song song thật sự (thời gian tổng < tổng thời gian cộng dồn).
     2. 2 step `resourceLock: "unity"` **không bao giờ** chồng chéo thời gian thực thi.
     3. Phát hiện vòng lặp phụ thuộc (`cycle` trong `dependsOn`) → fail-fast `0` token.
     4. `failPolicy: "cancel-dependents"` hủy đúng step phụ thuộc nhưng vẫn để nhánh độc lập hoàn thành `done`.
