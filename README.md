# Unity 6 Workflow Kit (`unity-agent-workflow`)

Kho tổng hợp toàn bộ **quy trình, tài liệu, bộ skill và bộ script dùng chung** để phát triển cảnh/game 3D trên **Unity 6 (URP Render Graph + `unity-cli` + `com.unity.pipeline`)** hướng tới hiệu năng Mobile Android tầm trung — tách biệt hoàn toàn với các dự án Unity ứng dụng trong `projects/`.

## Cấu trúc kho gốc (`unity-agent-workflow/`)

Xem chi tiết hợp đồng thư mục (cả Root lẫn cây chuẩn Unity `Assets/` + `Assets/_AI_Generated/`) tại **[docs/PROJECT_STRUCTURE_RULES.md](docs/PROJECT_STRUCTURE_RULES.md)**.

| Đường dẫn | Mục đích |
| --- | --- |
| [AGENTS.md](AGENTS.md) | Hợp đồng quy tắc chuẩn cho AI Agent, định tuyến vào `docs/` và `agent/`. |
| [.agents/skills.json](.agents/skills.json) | Cấu hình auto-discovery trỏ vào `agent/skills/` để mọi project con trong `projects/` tự nạp đủ 9 skill (không cần cài global). |
| [docs/](docs/WORKFLOW.md) | **Kho tài liệu chung cho cả người và Agent:** `WORKSPACE_WORKTREE.md` *(tự xuất)*, `PROJECT_STRUCTURE_RULES.md`, `WORKFLOW.md`, `REF_TO_LEVEL_PIPELINE.md`, `DECOMPOSITION_PLAYBOOK.md`, `MOBILE_ASSET_STANDARDS.md`, `VERIFICATION_CONTRACTS.md`, `AI_REF_PROMPT_TEMPLATES.md` và `docs/templates/`. |
| [agent/skills/](agent/skills/README.md) | **Bộ 9 skill chuyên trách (`u3d-*`):** `u3d-scene-director`, `u3d-level-layout`, `u3d-asset-generation`, `u3d-reference-architecture`, `u3d-urp-rendering`, `u3d-world-expansion`, `u3d-environment-life`, `u3d-interaction`, `u3d-qa-release`. |
| [agent/scripts/python/](agent/scripts/README.md) | **Bộ 9 script Python dùng chung (0 pip dependency):** `validate_pack.py`, `export_context_worktree.py`, `rectify_ground_plane.py`, `overlay_compare.py`, `grid_topdown_plan.py`, `crop_ref.py`, `image_to_pbr.py`, `compare_captures.py`, `build_contact_sheet.py`. |
| [agent/scripts/unity/](agent/scripts/README.md) | **Bộ script C# ngoài `Assets/` (0 domain reload):** `Checks/` dùng chung cho mọi project (`AuditMobileBudget.cs`, `SampleSceneProbe.cs`) và `Templates/` (`SampleStudyBuilder.cs`, `SampleTerrainBuilder.cs`). |
| `references/` | Dự án tham khảo bên ngoài (ví dụ `references/jx3d_webgl/`). |
| `projects/` | **Các dự án Unity 6 ứng dụng thực tế** (mỗi project tuân thủ cây Unity chuẩn + tách riêng `Assets/_AI_Generated/`). |

## Khởi tạo dự án Unity 6 mới trong `projects/`

1. Tạo dự án Unity 6 (URP 3D) tại `projects/<ten-du-an>/` và cài `com.unity.pipeline` (`unity pipeline install --project-path projects/<ten-du-an>`).
2. Copy các file mẫu cần thiết từ `docs/templates/`:
   - `.gitignore.unity` → `projects/<ten-du-an>/.gitignore`
   - `PROJECT_CONTEXT.template.md` → `projects/<ten-du-an>/docs/PROJECT_CONTEXT.md`
   - `game-progress.template.md` → `projects/<ten-du-an>/artifacts/game-progress.md`
   - `compare.html` → `projects/<ten-du-an>/artifacts/compare.html`
3. **Không copy** `agent/scripts/python/` hay `agent/scripts/unity/Checks/` sang project con — gọi trực tiếp từ thư mục dùng chung ở root. Mọi tài sản AI sinh ra đặt trong `Assets/_AI_Generated/`, còn Builder đặc thù của project đặt trong `projects/<ten-du-an>/AgentBuilders/`.

## Kiểm định toàn vẹn bộ Skill & Script dùng chung

Chạy từ thư mục gốc `unity-agent-workflow/` bất cứ khi nào sửa tài liệu, skill hoặc script:

```bash
python -B agent/scripts/python/validate_pack.py --self-test
python -B agent/scripts/python/export_context_worktree.py --self-test
python -B agent/scripts/python/rectify_ground_plane.py --self-test
python -B agent/scripts/python/overlay_compare.py --self-test
python -B agent/scripts/python/grid_topdown_plan.py --self-test
python -B agent/scripts/python/crop_ref.py --self-test
python -B agent/scripts/python/image_to_pbr.py --self-test
python -B agent/scripts/python/compare_captures.py --self-test
python -B agent/scripts/python/build_contact_sheet.py --self-test
```
