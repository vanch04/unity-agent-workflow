# Agent Shared Scripts (`agent/scripts/`)

Toàn bộ script tự động hóa dùng chung cho mọi dự án Unity trong `projects/` được gom tập trung tại đây — **không copy trùng lặp vào từng project con**.

## 1. Python Pipeline & QA Tools (`agent/scripts/python/`)

Thuần Python stdlib (không yêu cầu `pip install`, tự hỗ trợ PNG & JPG trên Windows):

| Script | Vai trò |
| --- | --- |
| `validate_pack.py` | Kiểm tra frontmatter, metadata `openai.yaml` và mọi liên kết Markdown nội bộ trong `agent/skills/`. |
| `export_context_worktree.py` | Tự động xuất snapshot Context & Worktree chính (`docs/WORKSPACE_WORKTREE.md` + `projects/<name>/docs/PROJECT_WORKTREE.md`) để mọi phiên AI sau nạp đúng trạng thái ngay từ lượt đầu. |
| `rectify_ground_plane.py` | Giải Camera/Homography (`ortho_camera`, `ortho_3pt`, `perspective_4pt`), chiếu ngược mặt đất `Y=0` thành ảnh Top-Down gắn lưới mét Unity (0% ảo giác) và quy đổi `ground-anchors.json` sang `(X, Z, H)` kèm `anchor-check.png`. |
| `overlay_compare.py` | Chồng đè trực tiếp 50/50 + viền cạnh Sobel cyan của Unity Graybox/Final lên `reference.png` và ghép bảng kiểm duyệt 2×2. |
| `grid_topdown_plan.py` | Thư viện & tool phủ lưới tọa độ mét `1 m / 5 m` và vẽ đè khung `placement-catalog.json` lên ảnh Top-Down. |
| `crop_ref.py` | Cắt chính xác vùng chi tiết từ ảnh Master Turnaround (PNG/JPG) làm đầu vào khóa Sub-Part Ref chống lệch dáng. |
| `image_to_pbr.py` | Chuyển ảnh hoa văn/bề mặt phẳng sang PBR URP (`_D` Delighted, `_N` Multi-Scale Scharr Normal, `_M` Cavity MaskMap) + trích xuất Contour 2.5D JSON (`--contour-out`). |
| `compare_captures.py` | Kiểm tra ảnh chụp Play Mode (variance, `--max-mean-delta`, `--max-changed`, `--min-changed`, `--roi`, `--diff-out`). |
| `build_contact_sheet.py` | Ghép lưới Contact Sheet đa góc / nhiều đối tượng có nhãn và Scale Lineup so chiều cao. |

## 2. Unity Out-of-Assets C# Scripts (`agent/scripts/unity/`)

Chạy trực tiếp qua `unity command script run` (nằm ngoài `Assets/` → biên dịch in-memory ~1–2 giây, **0 Domain Reload**):

| Thư mục | Vai trò |
| --- | --- |
| `agent/scripts/unity/Checks/` | **Dùng chung trực tiếp cho MỌI project:** `AuditMobileBudget.cs` (kiểm toán trần tam giác Mobile, Terrain `<= 4` layers, shader URP, ASTC/mipmaps, LOD, MeshCollider) và `SampleSceneProbe.cs` (`RuntimeMetrics` JSON, chuyển camera preset, kiểm định khoảng hở tiếp xúc mặt đất `< 5 mm`). |
| `agent/scripts/unity/Templates/` | **Mẫu khởi tạo:** `SampleStudyBuilder.cs` và `SampleTerrainBuilder.cs` (xuất tài sản chuẩn vào `Assets/_AI_Generated/`). Builder đặc thù của từng project đặt tại `projects/<name>/AgentBuilders/`. |

### Lệnh chạy chuẩn từ thư mục gốc `unity-agent-workflow/`

```bash
# Kiểm toán Mobile Budget dùng chung (không cần copy vào project con!)
unity command script run --project-path "projects/<name>" --caller plugin --skill u3d-qa-release -- \
  --file "..\..\agent\scripts\unity\Checks\AuditMobileBudget.cs" --entry AuditMobileBudget.RunJson

# Đọc RuntimeMetrics / Play Mode snapshot
unity command script run --project-path "projects/<name>" --caller plugin --skill u3d-qa-release -- \
  --file "..\..\agent\scripts\unity\Checks\SampleSceneProbe.cs" --entry SampleSceneProbe.SnapshotJson

# Chạy Builder đặc thù của project con
unity command script run --project-path "projects/<name>" --caller plugin --skill u3d-level-layout -- \
  --file "AgentBuilders/BuildLevelFromLayoutCatalog.cs" --entry BuildLevelFromLayoutCatalog.BuildGrayboxGate
```

## Quy tắc bắt buộc cho C# Builders

1. **Đúng phân vùng `Assets/_AI_Generated/`:** Mọi Mesh, Texture, Material, Prefab và Terrain do AI sinh ra phải lưu vào `Assets/_AI_Generated/{Meshes,Textures,Materials,Prefabs,Terrain}/` theo [PROJECT_STRUCTURE_RULES.md](../../docs/PROJECT_STRUCTURE_RULES.md).
2. **Bảo toàn GUID + làm mới GPU Unity 6:** Khi cập nhật Mesh `.asset` đã có, dùng `existing.Clear()` + gán trực tiếp mảng `vertices/normals/colors/uv/triangles` + `RecalculateTangents()` + `UploadMeshData(false)` (không dùng `DeleteAsset` hay `CopySerialized` trên Mesh Unity 6).
3. **Vật liệu URP 6 chuẩn:** Chỉ dùng `Universal Render Pipeline/Lit` hoặc Shader Graph của dự án (cấm Built-in `Default-Diffuse`).
4. **Hàm smoothstep an toàn:** Luôn viết hàm `SmoothStepEdge(e0, e1, x)` chuẩn GLSL thay vì nhầm sang `Mathf.SmoothStep(from, to, t)` của Unity.
