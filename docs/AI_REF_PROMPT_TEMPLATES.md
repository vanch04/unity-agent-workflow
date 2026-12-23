# Bộ Prompt Mẫu Gen Ảnh Ref Đồng Bộ Style (AI Style-Lock Prompt Templates)

Tài liệu này cung cấp các **mẫu prompt chuẩn hóa** cho công đoạn làm rõ ảnh Ref, tách tài sản đa góc nhìn (Turnaround Sheet), tách đệ quy bộ phận chi tiết (Recursive Sub-Part Sheet) và tạo Ref vật liệu/texture không bóng gắt (Delighted PBR).

Mục tiêu cốt lõi: **mọi ảnh được AI gen ra trong cùng một dự án phải thống nhất tuyệt đối về phong cách mỹ thuật, niên đại, bảng màu, độ cũ mòn và ánh sáng trung tính** để làm căn cứ chính xác cho bước dựng mesh 3D và gen texture trong Unity 6.

---

## 0. Khối Neo Phong Cách Bắt Buộc (`STYLE_ANCHOR`)

Trước khi sinh ảnh cho bất kỳ asset nào, khóa 1 khối `STYLE_ANCHOR` duy nhất cho dự án (lưu trong `docs/PROJECT_CONTEXT.md` hoặc `docs/studies/style-anchor.md`) và **dán nguyên văn vào đầu mọi prompt**. Không đổi tính từ mô tả phong cách giữa các lần gen!

```text
[STYLE_ANCHOR — Dán nguyên văn vào đầu mọi prompt trong cùng dự án]
Art direction: <ví dụ: Semi-realistic stylized historical Vietnamese / East Asian autumn village game art, clean readable architectural forms, subtle hand-weathered PBR surfaces — NOT cartoonish, NOT photorealistic DSLR>.
Era & materials: <ví dụ: Traditional hand-dressed warm grey limestone with pale olive lichen, aged dark brown oak joinery, hand-troweled off-white lime plaster with faint damp base stains, weathered grey & golden-amber terracotta barrel tiles>.
Lighting & neutral studio contract: Flat, even, overcast diffuse studio illumination; zero harsh directional sunlight, zero dramatic rim lighting, zero cast floor shadows, zero fog, zero bloom.
Color discipline: Natural muted-warm autumn palette matching the supplied master reference image; preserve exact material albedo values without oversaturation.
```

> **Kỷ luật đồng bộ khi gọi công cụ tạo ảnh (`image-generator`):**
> - Luôn **đính kèm ảnh Ref tổng (hoặc ảnh Turnaround cha)** làm ảnh đầu vào nếu công cụ hỗ trợ image-to-image / editing, kết hợp dán nguyên văn `[STYLE_ANCHOR]`.
> - Luôn khóa nền trung tính `#808080` (neutral flat mid-grey) cho mọi sheet tách tài sản/bộ phận.

---

## 1. Template 1 — Làm rõ & Nâng chi tiết Ảnh Ref mờ / bị che (Ref Clarification & Upscale)

**Dùng khi:** Ảnh Ref ban đầu độ phân giải thấp, bị mờ, bị nén mạnh hoặc bị cây/bóng đổ che khuất các chi tiết cấu tạo quan trọng.

```text
[STYLE_ANCHOR]

Task: Clarify, sharpen, and restore architectural and material details of the supplied reference image WITHOUT redesigning or altering its layout.

Strict preservation rules:
- Keep the exact camera angle, framing, horizon, building footprints, relative heights, roof silhouettes, road paths, and tree placements identical to the input reference.
- Clarify blurred or obscured structural joinery: clearly resolve roof eave brackets, upturned corner tiles, timber columns/lintels, recessed window frames, stone step courses, wall copings, and prop silhouettes.
- Keep lighting direction and color mood faithful to the input reference; do NOT invent new buildings, modern elements, extra characters, or dramatic cinematic post-processing.

Focus regions to sharpen:
- <Liệt kê vùng cần làm rõ, vd: Left L-shaped market workshop interior, Paifang carved lintel brackets, Main Hall timber doorway & guardian lions, thatched roof eaves>

Negative constraints: No layout changes, no extra objects, no modern electrical poles/wires/signs, no text/watermarks, no anime/cartoon outlines, no extreme HDR contrast.
```

---

## 2. Template 2 — Tách Asset Độc Lập Đa Góc Nhìn & Khóa Tỷ Lệ (Standalone Asset Multi-View Turnaround)

**Dùng khi:** Tách một công trình, tượng đài, đạo cụ lớn hoặc cây cối từ cảnh tổng ra thành bảng thiết kế kỹ thuật (tương tự `paifang-turnaround.jpg`) để khóa tỷ lệ và chi tiết trước khi dựng 3D.

```text
[STYLE_ANCHOR]

Task: Clean 3D game-asset architectural turnaround reference sheet for a single isolated asset: <ASSET_NAME> extracted from the supplied scene reference.

Layout (3-panel or 4-panel clean sheet on solid flat neutral mid-grey #808080 background):
- Left panel: Orthographic Front Elevation (straight-on, zero perspective distortion).
- Middle panel: Orthographic Side Profile (90-degree side view, exact same vertical scale and ground baseline as Front Elevation).
- Right panel: Clean 3/4 Isometric Perspective View showing full depth, roof intersection, and structural overhangs.
- (Optional 4th panel if rear differs from front): Orthographic Rear Elevation aligned to the same horizontal ground line.

Scale & Proportion Lock:
- Real-world footprint and height: Width <W> m × Depth <D> m × Height <H> m.
- Include a subtle, clean 1.70 m neutral grey human silhouette scale reference standing cleanly beside the Front Elevation (aligned to the exact ground baseline Y=0) — or keep strict proportional alignment across all views.
- Ground baseline must be completely flat with zero ground island, zero grass clumps, and zero cast shadow underneath.

Required architectural / form details to show clearly:
- <Liệt kê 4–6 đặc điểm silhouette & cấu trúc quan sát được từ ref, vd:>
  1. <Stepped stone landing deck (0.54 m high, 4 steps) with sloped kerbs>
  2. <Four limestone piers with carved drum-scroll buttresses at base and lotus finials at top>
  3. <Three-bay double-tier carved lintel plaques and projecting bracket frieze>
  4. <Three concave curved stone roofs with raised tile ribs, upturned corners, and central ridge crest>

Negative constraints: No cast shadows on background or floor, no background scenery, no sky, no grass/terrain patch, no dramatic sunlight, no perspective distortion on orthographic panels, no floating disconnected pieces, no unreadable fake calligraphy text, no watermarks.
```

---

## 3. Template 3 — Tách Đệ Quy Bộ Phận Lớn / Nhiều Chi Tiết (Crop-Conditioned Sub-Part Lock)

**Quy tắc CHỐNG LỆCH REF (Bắt buộc):**
- **Tuyệt đối không gen Sub-Part bằng text thuần!** Trước khi gọi công cụ tạo ảnh, **luôn dùng `python -B scripts/crop_ref.py <master-turnaround> --box x0,y0,x1,y1 --out crop-<part>.png`** cắt trực tiếp vùng bộ phận từ tờ **Master Turnaround duy nhất đã duyệt**, rồi đính kèm chính ảnh crop đó làm đầu vào image-to-image/clarify.
- **Không trộn 2 ảnh ref mâu thuẫn** (ví dụ không pha thêm búp sen trên đầu cột từ ảnh khác nếu Master Turnaround không có!).
- Sau khi gen, **ghép `crop-<part>.png` cạnh tờ Sub-Part mới** kiểm tra mắt thường trước khi code 3D — sai 1 chi tiết so với Turnaround cha thì **loại ngay và gen lại**.

```text
[STYLE_ANCHOR]

Input condition: Use the attached cropped region from the approved Master Turnaround as the STRICT structural ground truth.

Task: High-detail isolated SUB-PART orthographic concept sheet for "<SUBPART_NAME>" belonging to parent asset "<PARENT_ASSET_NAME>".
Strict Lock Rule:
- Preserve 100% of the exact silhouette, motifs, drum/scroll shape, pier termination, roof ridge ridges, and proportions visible in the attached crop.
- NEVER invent, add, or swap ornaments, finials, scrolls, or structural elements that do NOT exist in the attached Master Turnaround crop.

Sub-part dimensions & attachment anchor:
- Sub-part real-world size: <W_part> m × <D_part> m × <H_part> m.
- Attachment interface: <Mô tả mặt tiếp giáp với phần cha, vd: Sits flush on top of 0.45 m square piers at Y = 4.60 m; spans 3.80 m clear bay width>.

Views on solid flat neutral mid-grey #808080 background:
- Left: Large Front Orthographic Close-Up sharpening every carved contour, bracket profile, bevel, and joint already present in the input crop.
- Middle: Orthographic Side Cross-Section Profile showing exact overhang depth, bracket projection, and structural thickness.
- Right: Close-up 3/4 Orthographic View showing how corners, joints, and underside soffits terminate cleanly.

Negative constraints: Do NOT invent extra finials/statues/scrolls absent from the input crop; do NOT show cast shadows, ground plane, foliage, or dramatic spotlighting; no floating fragments; no text watermarks.
```

---

## 4. Template 4 — Ref Texture / Trim Sheet Liền Mạch Không Bóng (Seamless Delighted PBR Ref)

**Dùng khi:** Cần mẫu bề mặt chuẩn xác từ ảnh Ref (ngói mái, tường vữa loang rêu, đá lát sân, rơm lợp, đá khối xếp mạch, hoặc dải Trim Sheet gỗ/đá) để gen hoặc vẽ bộ texture Albedo / Normal / MaskMap cho từng bộ phận.

### 4A. Tileable Surface (1:1 vuông liền mạch 2×2)
```text
[STYLE_ANCHOR]

Task: Perfectly flat, top-down orthographic 1:1 square seamless PBR albedo texture reference for "<MATERIAL_NAME>" matching "<ASSET_NAME>" from the scene reference.

Real-world physical coverage: Represents exactly <TILE_M> m × <TILE_M> m (e.g., 2.0 m × 2.0 m) of surface area.

Material details observed from reference:
- <Mô tả chính xác cấu trúc, kích thước viên gạch/ngói/thớ gỗ, tỷ lệ rêu/bẩn, bảng màu trung thực>
- Example (Grey Roof Tiles): Weathered concave terracotta barrel roof tiles in staggered vertical columns and horizontal overlapping rows, muted dark slate-grey and warm charcoal variations, faint olive moss tucked into recessed tile valleys, subtle ceramic roughness variation.

Strict PBR Albedo rules (Delighted & Seamless):
- 100% orthographic straight-on perpendicular view (zero perspective taper, zero lens distortion).
- Completely flat overcast diffuse lighting: ZERO directional sun shadows, ZERO specular glare highlights, ZERO vignette darkening at corners.
- Edge-to-edge seamless pattern: left edge wraps cleanly into right edge, top edge wraps cleanly into bottom edge, with no oversized standout blotch that creates obvious tiling repeats at 2×2.

Negative constraints: No 3D perspective angle, no harsh shadow streaks, no glowing highlights, no borders/frames, no watermarks or text.
```

### 4B. Architectural Trim & Carved Relief Sheet (đưa thẳng vào `scripts/image_to_pbr.py`!)
**Cấm dùng `Mathf.Sin/Cos` để vẽ hoa văn chạm khắc!** Thay vào đó, gen 1 tấm **Orthographic Carved Trim Sheet `1:1`** phẳng (từ ảnh Ref đã duyệt), rồi chạy `python -B scripts/image_to_pbr.py <trim.png> --out-dir <Assets/.../Textures> --stem T_<Asset>_Trim --size 1024 --wrap-x` để sinh tức thì bộ **Delighted Albedo (`_D`) + Multi-Scale Normal (`_N`) + URP Cavity MaskMap (`_M`)** rồi map UV theo đúng từng băng ngang:

```text
[STYLE_ANCHOR]

Task: Clean horizontal-band orthographic 1:1 square PBR Architectural Carved Relief Trim Sheet for "<ASSET_NAME>", strictly matching the motifs in the approved turnaround/sub-part sheets.

Exact horizontal bands (100% perpendicular flat straight-on view, seamless left-to-right):
- Band 1 (top 0%–25%): <vd: Recessed stone lintel plaque with beveled hexagonal cartouche frame, central carved lotus rosette, flowing cloud scrolls (xiang yun), and geometric Greek-key (hui wen) corner borders>
- Band 2 (25%–50%): <vd: Continuous carved cloud-scroll & lotus frieze band bounded by crisp stepped stone moldings>
- Band 3 (50%–75%): <vd: Weathered concave/convex stone barrel roof tiles with crisp overlapping courses, faint olive moss in valleys, and a straight row of round carved eave drip-tile discs (wa dang) along the bottom edge>
- Band 4 (75%–100%): <vd: Hand-dressed warm weathered ashlar limestone courses, beveled plinth trim, and carved circular Bao Gu Shi drum-ring medallion texture>

Strict rules: Perfectly straight horizontal parallel band dividers, 100% flat perpendicular orthographic camera, shadowless overcast diffuse illumination, crisp dark carved groove contrast (ready for height-to-normal extraction), zero perspective, zero vignette, zero text/watermarks.
```

### 4C. 2.5D Ornament Silhouette Cutout Sheet (cho `scripts/image_to_pbr.py --contour-out`)
**Dùng khi:** Cần dựng chi tiết điêu khắc có đường viền phức tạp (đầu rồng `Chiwen`, búp sen/hạt châu lửa giữa nóc, con sơn `Que Ti`, bệ trống đá `Bao Gu Shi`) bằng script Unity mà vẫn giữ **100% dáng nghệ thuật & hoa văn thật** của ảnh Ref:

```text
[STYLE_ANCHOR]

Task: Crisp flat straight-on orthographic silhouette cutout sheet of isolated carved ornaments from "<ASSET_NAME>" arranged cleanly side-by-side on a SOLID UNIFORM flat mid-grey #808080 background (with generous empty grey margin around each piece so automated contour tracing separates them cleanly).

Items (exact front orthographic view, strictly matching the approved Master Turnaround):
- Left third: <vd: Carved limestone dragon-head Chiwen ridge finial curving cleanly upward>
- Center third: <vd: Carved multi-petal stone lotus-bud / flaming-pearl central ridge crest>
- Right third: <vd: Carved stepped cloud-scroll Que Ti archway corner spandrel>

Strict rules: 100% straight-on flat orthographic front view, solid uniform #808080 background with ZERO cast shadow or floor line, sharp dark outer outline contrast against #808080, zero overlap between items, zero text or labels.
```

---

## 5. Template 5 (Tùy chọn) — Outpainting Vùng Khuất Ngoài Khung Ảnh 90° Top-Down

**Lưu ý quan trọng (v2):** **KHÔNG** dùng AI gen ảnh Top-Down để đo tọa độ/góc xoay của vùng lõi đã nhìn thấy trong ảnh Ref gốc (hãy luôn dùng `scripts/rectify_ground_plane.py` chiếu ngược thuần toán học — `0%` ảo giác!). Chỉ dùng Template 5 như bước **tùy chọn** khi cần mở rộng ý tưởng **vùng đen ngoài khung hình (blind-spot outpainting / world expansion)** — đính kèm chính ảnh `rectified-ground.png` làm lõi cố định và yêu cầu giữ nguyên phần lõi đã có.

```text
[STYLE_ANCHOR]

Input condition: Inspect the attached clarified oblique scene reference image and reconstruct its EXACT spatial layout from a pure 90-degree vertical top-down orthographic camera looking straight down at the ground.

Task: Clean 90-degree Top-Down Orthographic Architectural Site Plan / Master Layout Map of the scene in the attached reference.

Strict spatial & compass lock:
- Orientation: Up = North (+Z Rear), Down = South (-Z Front), Right = East (+X), Left = West (-X).
- Camera: 100% vertical straight-down 90-degree orthographic architectural site plan — ZERO isometric tilt, ZERO perspective lean on walls or roofs (vertical walls must NOT be visible; show clean roof footprints from directly overhead!).
- Anchor landmark: <vd: Central square Flagstone Courtyard Plaza (~21 m × 19 m) centered in the middle of the map>.
- Mandatory adjacency & placement relationships (MUST match input ref):
  1. <vd: Hero Limestone Paifang Gate stands centered along the south edge of the Flagstone Plaza, directly aligned on the north-south axis with the Hero Main Hall across the plaza>
  2. <vd: Hero Main Hall sits centered along the north edge of the Flagstone Plaza, flanked immediately on its east side by the East Watch Tower and enclosed by stone garden walls>
  3. <vd: L-Shaped Western Market stands to the north-west of the Paifang with its projecting wing on the west side and open shopfront facing the dirt lane & plaza>
  4. <vd: Thatched Cottage with small front-left drying shelter sits closely outside the south-east corner of the Flagstone Plaza>
  5. <vd: Warm packed dirt roads curve in from south-west past the SW framing cottages, form a wide junction in front of the Paifang, branch north-west past the Western Market, and run behind the East Watch Tower>
  6. <vd: Show exact tree canopy locations & lush garden shrub beds around the north-west, east, and south-east edges>

Lighting & clarity rules:
- Flat overcast noon shadowless lighting — ZERO long directional shadows hiding road boundaries, plaza edges, or building setbacks!
- Clear color separation between: (1) Flagstone Plaza, (2) Packed Dirt Roads & Gravel Shoulders, (3) Autumn Grass/Moss Meadow, (4) Damp Soil/Garden Beds, and (5) Distinct roof materials.

Negative constraints: NO 3/4 tilt, NO isometric projection, NO visible vertical wall facades, NO long cast shadows, NO invented extra buildings, NO modern roads/cars, NO text labels or compass graphics drawn inside the artwork (metric grid will be overlaid mathematically by scripts/grid_topdown_plan.py).
```

---

## 6. Checklist Chống Lệch Style (Style-Lock Anti-Drift Gate)

Trước khi chấp nhận bất kỳ ảnh ref nào mới gen để chuyển sang bước dựng mesh/texture:

| Kiểm tra | Đạt chuẩn | Bắt buộc gen lại nếu |
| :--- | :--- | :--- |
| **Đồng bộ `STYLE_ANCHOR`** | Cùng bảng màu, độ cũ mòn, ngôn ngữ kiến trúc với ảnh Ref gốc & các sheet trước đó | Bị trôi sang hoạt hình, quá bóng hiện đại hoặc sai niên đại kiến trúc |
| **Trung tính ánh sáng (Delighted)** | Ánh sáng tán xạ phẳng, nhìn rõ màu thật cả mặt khuất | Dính nắng gắt, bóng đổ đen che mất chi tiết mặt đứng hoặc nền có bóng đổ |
| **Chuẩn hình chiếu & Tỷ lệ** | Front & Side thẳng trục orthographic, cùng cốt đáy `Y=0`, khớp thước `1.70 m` | Méo phối cảnh mạnh ở mặt đứng, hoặc kích thước giữa các góc nhìn không khớp nhau |
| **Đủ độ rõ chi tiết** | Nhìn rõ hình khối lớn, khớp nối cột-dầm-mái và chất liệu bề mặt | Chi tiết bị nhòe/lẫn vào nhau *(với asset lớn → kích hoạt Template 3 tách bộ phận con!)* |
