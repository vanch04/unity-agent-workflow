# Bộ Prompt Mẫu Gen Ảnh Ref Đồng Bộ Style (AI Style-Lock Prompt Templates)

Tài liệu này cung cấp các **mẫu prompt chuẩn hóa** cho công đoạn làm rõ ảnh Ref, tách tài sản đa góc nhìn (Turnaround Sheet), tách đệ quy bộ phận chi tiết (Recursive Sub-Part Sheet) và tạo Ref vật liệu/texture không bóng gắt (Delighted PBR).

Mục tiêu cốt lõi: **mọi ảnh được AI gen ra trong cùng một dự án phải thống nhất tuyệt đối về phong cách mỹ thuật, niên đại, bảng màu, độ cũ mòn và ánh sáng trung tính** để làm căn cứ chính xác cho bước dựng mesh 3D và gen texture trong Unity 6.

> **Context-Saving Quick Slice Index (`read_file` chỉ đúng dải dòng cần dùng — không đọc hết file!):**
>
> | Mục cần dùng | Dải dòng (`StartLine–EndLine`) |
> | :--- | :--- |
> | `0. STYLE_ANCHOR` (khóa phong cách) | `L21–L38` |
> | `1. Template 1` — Clarify Ref mờ (Stage 1 & 2) | `L39–L60` |
> | `2A. Turnaround Elevation` (Front/Side/Rear) | `L61–L96` |
> | `2B. Top-Down 90° Roof Plan` (công trình đa mái) | `L97–L118` |
> | `3. Template 3` — Crop Sub-Part Lock | `L119–L149` |
> | `4A / 4B / 4C / 4D` — Seamless PBR / Trim / 2.5D Cutout / **Botanical Foliage Atlas** | `L150–L230` |
> | `5. Template 5` — Outpainting ngoài khung & `6. Checklist` | `L231–L272` |

---

## 0. Khối Neo Phong Cách Bắt Buộc (`STYLE_ANCHOR`)

Trước khi sinh ảnh cho bất kỳ asset nào, khóa 1 khối `STYLE_ANCHOR` duy nhất cho dự án (lưu trong `<project>/docs/art-direction.md` qua skill `u3d-art-direction`, hoặc `docs/PROJECT_CONTEXT.md`) khớp đúng tỷ lệ `visualStyleMix` (vd: `semi_realistic_pbr`, `handpainted_stylized`, `anime_cel_toon`, `ink_wash_painterly`, hoặc preset mix như `wuxia_jx3d_signature`) và **dán nguyên văn vào đầu mọi prompt**. Không đổi tính từ mô tả phong cách giữa các lần gen!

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

**Quy tắc Phủ kín Điểm mù (3-View vs. 5-View Full Coverage — BẮT BUỘC):**
- **Asset đơn giản / 2 mặt trước–sau đối xứng nông** (vd: Cổng đá Paifang, đèn lồng, bàn ghế, chum vại): Dùng **1 tờ 3 góc nhìn (Template 2A rút gọn: `Front + 1.70 m` | `Side` | `3/4 Iso`)**.
- **Công trình phức hợp / nhiều khối mái giao nhau / có giếng trời hoặc mặt sau khác mặt trước** (vd: Chính Điện đa mái cánh + Bảo Hạ + Hậu Điện, Nhà chữ L): **TUYỆT ĐỐI KHÔNG chỉ sinh 3 góc thiên về mặt trước** (vì thiếu góc nhìn sau & mặt bằng mái từ trên xuống sẽ buộc AI đoán mò vùng khuất, dẫn đến thiếu dãy mái sau, hở gác mái và giao mái sai!). Bắt buộc dùng **bộ 2 tờ đồng bộ (Template 2A + Template 2B)** phủ kín `360° + 90° Top-Down Roof Plan`:
  - **Template 2A (Elevations Sheet):** `Front Orthographic (+1.70 m)` | `Rear Orthographic` | `Side Orthographic` (cùng 1 đường đáy `Y=0` và chiều cao tuyệt đối!).
  - **Template 2B (Roof Plan & Iso Sheet — neo trực tiếp vào Template 2A):** **`90° Top-Down Orthographic Roof Plan`** (nhìn thẳng góc từ đỉnh xuống thấy rõ 100% số dãy mái, trục nóc, khe giao chữ T/chữ L, mái Bảo Hạ, giếng trời!) | `Front 3/4 Iso` | `Rear 3/4 Iso`.

### 2A. Master Elevation Turnaround Sheet (Front + Side + Rear/3-4)
```text
[STYLE_ANCHOR]

Task: Clean 3D game-asset architectural orthographic elevation turnaround sheet for a single isolated asset: <ASSET_NAME> extracted from the supplied scene reference.

Layout (3-panel clean sheet on solid flat neutral mid-grey #808080 background, ALL panels locked to the EXACT same horizontal ground baseline Y=0 and identical vertical scale):
- Left panel: Orthographic Front Elevation (100% straight-on perpendicular, zero perspective distortion).
- Middle panel: Orthographic Side Profile (90-degree straight-on side view showing exact depth, roof overlaps, and front-to-back bays).
- Right panel:
  * For simple symmetric assets: Clean 3/4 Isometric View showing full depth and overhangs.
  * For complex multi-roof / asymmetric-rear buildings: Orthographic Rear Elevation (100% straight-on back view, exact same height & Y=0 baseline as Front, clearly resolving the rear roof ranges, rear eaves, and rear wall bays!).

Scale & Proportion Lock:
- Real-world footprint and height: Width <W> m × Depth <D> m × Height <H> m.
- Include a subtle, clean 1.70 m neutral grey human silhouette scale reference standing cleanly beside the Front Elevation (aligned to the exact ground baseline Y=0).
- Ground baseline must be completely flat with zero ground island, zero grass clumps, and zero cast shadow underneath.

Required architectural / form details to show clearly:
- <Liệt kê 4–6 đặc điểm silhouette & cấu trúc quan sát được từ ref, vd:>
  1. <Stepped stone plinth (H m, N steps) with sloped kerbs>
  2. <Exact bay count front/side/rear, column rhythm, doorway recess>
  3. <Lower eave valance / dougong bracket tier & curved corner eaves>
  4. <Exact upper roof count, ridge orientations, porch roof type, rear roof ranges & ridge ornaments>

Negative constraints: No cast shadows on background or floor, no background scenery, no sky, no grass/terrain patch, no dramatic sunlight, no perspective distortion on orthographic panels, no floating disconnected pieces, no unreadable fake calligraphy text, no watermarks. **Archetype Isolation & Dry-Static Contract (`L-MESH-19`):** for `ARCH_SHELL` / `HYBRID_SHELL` sheets, omit separate hero organic statues (`ORGANIC_SCULPT`) and loose foreground prop clusters (`REPEATABLE_PART`: basins, braziers, skulls, lanterns) — show clean, empty flat docking sockets where they will mount. For ALL static assets (shells, statues, props), **omit dynamic fluids & VFX** (no waterfalls, no water jets/streams shooting from spouts, no splashes, no flowing liquid streams, no flames, no smoke/mist) — depict dry empty spout mouths, dry stone troughs/basins, and empty brazier bowls ready for Unity Stage 3 VFX/water shaders.
```

### 2B. Top-Down 90° Roof Plan & 360° Iso Sheet (Bắt buộc cho Công trình Đa mái / Phức hợp!)
```text
[STYLE_ANCHOR]

Input condition: Use the attached approved Elevation Turnaround Sheet (Template 2A) AND the original scene reference crop as the STRICT structural ground truth.

Task: Clean 3-panel Roof Topology Plan & 360-degree Isometric Reference Sheet for "<ASSET_NAME>" on a solid uniform flat neutral mid-grey #808080 background, eliminating ALL hidden roof and rear-side blind spots before 3D mesh modeling.

Layout (3 clean isolated panels on #808080, zero overlap):
- Left panel: PURE 90-DEGREE TOP-DOWN ORTHOGRAPHIC ROOF PLAN looking straight down vertically at the roof complex (ZERO tilt, ZERO visible walls). Clearly resolve every single roof range, ridge axis direction, T/L valley intersection seam, front Bao Sha porch roof footprint, twin side wings, rear hall roof range, inner courtyard/lightwell opening (if present), and exact positions of all ridge finials!
- Middle panel: Clean Front-Right 3/4 Isometric View matching the scene reference angle.
- Right panel: Clean Rear-Left 3/4 Isometric View clearly revealing the entire back facade, rear roof ranges, rear eaves, and rear gable junctions (ZERO blind spots!).

Strict Lock Rules:
- 100% consistent with Template 2A elevations (exact same plinth footprint <W> m × <D> m, bay count, roof count, ridge heights, and ornament count), preserving clean empty docking sockets for any decoupled statues/foreground prop clusters and dry empty spout mouths/troughs/basins with zero dynamic water or flames (`L-MESH-19`).
- Show clean, structurally valid architectural roof valleys where roofs meet — never invent floating fragments or contradictory roof slopes.

Negative constraints: No ground plaza tiles, no trees/foliage, no cast shadows on #808080 background, no text labels/arrows/dimensions, no perspective tilt on the 90-degree Top-Down Roof Plan, no decoupled foreground props/statues on Hero Shell sheets, no dynamic water/waterfalls/spout jets/flames/mist, no watermarks.
```

---

## 3. Template 3 — Tách Đệ Quy Bộ Phận Lớn / Nhiều Chi Tiết (Crop-Conditioned Sub-Part Lock)

**Quy tắc CHỐNG LỆCH REF (Bắt buộc):**
- **Tuyệt đối không gen Sub-Part bằng text thuần!** Trước khi gọi công cụ tạo ảnh, **luôn dùng `python -B <kit>/scripts/python/crop_ref.py <master-turnaround> --box x0,y0,x1,y1 --out crop-<part>.png`** cắt trực tiếp vùng bộ phận từ tờ **Master Turnaround duy nhất đã duyệt**, rồi đính kèm chính ảnh crop đó làm đầu vào image-to-image/clarify.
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

### 4B. Architectural Trim & Carved Relief Sheet (đưa thẳng vào `<kit>/scripts/python/image_to_pbr.py`!)
**Cấm dùng `Mathf.Sin/Cos` để vẽ hoa văn chạm khắc!** Thay vào đó, gen 1 tấm **Orthographic Carved Trim Sheet `1:1`** phẳng (từ ảnh Ref đã duyệt), rồi chạy `python -B <kit>/scripts/python/image_to_pbr.py <trim.png> --out-dir <Assets/.../Textures> --stem T_<Asset>_Trim --size 1024 --wrap-x --weathering 0.50 --weather-style <roof|stone|wood|gold>` để sinh tức thì bộ **Weathered Delighted Albedo (`_D`) + Multi-Scale Normal (`_N`) + URP Cavity MaskMap (`_M`)** rồi map UV theo đúng từng băng ngang:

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

### 4C. 2.5D Ornament Silhouette Cutout Sheet (cho `<kit>/scripts/python/image_to_pbr.py --contour-out`)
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

### 4D. 2×2 Botanical Foliage & Grass Cutout Atlas (Nền trắng `#FFFFFF` · `image_to_pbr.py --alpha-cutout --chroma-mode white --dilate-px 18`)
**Dùng khi:** Tạo cành lá, chùm hoa đào/mai/tùng/trúc hoặc bụi cây hữu cơ cho [u3d-foliage-craft](../skills/u3d-assets/SKILL.md) mà **tuyệt đối không để viền lem mipmap** (`L-FOL-01`):

```text
[STYLE_ANCHOR]

ATTACHED STYLE ANCHORS (MANDATORY): Attach 1-2 authentic existing project foliage/texture assets (from art-direction.md) + cropped scene ref; match their EXACT realistic/painterly brushwork, color saturation, and matte lighting — ZERO cartoon outlines, ZERO pastel/cyan bounce, ZERO drawn dirt mounds underneath grass stems!

Task: Ultra-crisp 1:1 square (1024x1024) 2x2 BOTANICAL FOLIAGE / GRASS CUTOUT ATLAS for "<SPECIES_NAME>" strictly matching the attached Style Anchor textures and locked art-direction.md.

CRITICAL PURE-WHITE CUTOUT BACKDROP CONTRACT:
- The ENTIRE background MUST be a 100% SOLID, FLAT, UNIFORM PURE WHITE (#FFFFFF) with ZERO gradient, ZERO cast shadows, ZERO vignette, ZERO colored ambient bounce light, and ZERO text/borders/dividers! *(Reserve #0848D8 cobalt-blue ONLY for rare pure-white snow/cloud sprites; for any light blossom petals on white BG, use warm cream/ivory/buttercup/dusty-rose so petals separate cleanly from #FFFFFF.)*
- Keep >= 6% clean pure-white margin around outer borders AND cleanly separate the 4 clusters into a strict 2x2 grid (ZERO overlap between quadrants):
  1. Top-Left quadrant: Dense hero branch spray (or Wild Field Meadow Grass tuft with clean bare stems along a flat base, NO soil mound).
  2. Top-Right quadrant: Airy outer-canopy lacy twig spray (or Dry Verge Grass & slender sedge tuft).
  3. Bottom-Left quadrant: Mixed accent branch (or Woodland Shade Fern & deep sedge cluster).
  4. Bottom-Right quadrant: Compact radial rosette cluster (or Wild Meadow Grass with understated buttercup-yellow & dusty-rose blossoms).

Flat orthographic studio scan, even overcast diffuse lighting, zero cast shadows, razor-sharp un-outlined botanical edges against pure #FFFFFF. Process via:
python -B <kit>/scripts/python/image_to_pbr.py <sheet.jpg> --box ... --alpha-cutout --chroma-mode white --bg-tolerance 24 --alpha-feather 108 --dilate-px 18 [--seat-bottom]
```

---

## 5. Template 5 (Tùy chọn) — Outpainting Vùng Khuất Ngoài Khung Ảnh 90° Top-Down

**Lưu ý quan trọng (v2):** **KHÔNG** dùng AI gen ảnh Top-Down để đo tọa độ/góc xoay của vùng lõi đã nhìn thấy trong ảnh Ref gốc (hãy luôn dùng `<kit>/scripts/python/rectify_ground_plane.py` chiếu ngược thuần toán học — `0%` ảo giác!). Chỉ dùng Template 5 như bước **tùy chọn** khi cần mở rộng ý tưởng **vùng đen ngoài khung hình (blind-spot outpainting / world expansion)** — đính kèm chính ảnh `rectified-ground.png` làm lõi cố định và yêu cầu giữ nguyên phần lõi đã có.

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

Negative constraints: NO 3/4 tilt, NO isometric projection, NO visible vertical wall facades, NO long cast shadows, NO invented extra buildings, NO modern roads/cars, NO text labels or compass graphics drawn inside the artwork (metric grid will be overlaid mathematically by `<kit>/scripts/python/grid_topdown_plan.py`).
```

---

## 6. Checklist Chống Lệch Style (Style-Lock Anti-Drift Gate)

Trước khi chấp nhận bất kỳ ảnh ref nào mới gen để chuyển sang bước dựng mesh/texture:

| Kiểm tra | Đạt chuẩn | Bắt buộc gen lại nếu |
| :--- | :--- | :--- |
| **Đồng bộ `STYLE_ANCHOR`** | Cùng bảng màu, độ cũ mòn, ngôn ngữ kiến trúc với ảnh Ref gốc & các sheet trước đó | Bị trôi sang hoạt hình, quá bóng hiện đại hoặc sai niên đại kiến trúc |
| **Trung tính ánh sáng (Delighted)** | Ánh sáng tán xạ phẳng, nhìn rõ màu thật cả mặt khuất | Dính nắng gắt, bóng đổ đen che mất chi tiết mặt đứng hoặc nền có bóng đổ |
| **Chuẩn hình chiếu & Tỷ lệ** | Front & Side thẳng trục orthographic, cùng cốt đáy `Y=0`, khớp thước `1.70 m` | Méo phối cảnh mạnh ở mặt đứng, hoặc kích thước giữa các góc nhìn không khớp nhau |
| **Đủ độ rõ & Phủ kín điểm mù** | Nhìn rõ hình khối lớn, khớp nối cột-dầm-mái, và với nhà đa mái phải có đủ **Rear Ortho + 90° Top-Down Roof Plan** (Template 2A+2B) nhìn rõ 100% dãy mái sau, khe giao mái & giếng trời | Chi tiết bị nhòe/lẫn vào nhau *(dùng Template 3)*, hoặc nhà phức hợp chỉ có 3 góc mặt trước khiến mặt sau & giao mái bị che khuất *(bắt buộc bổ sung Template 2B trước khi dựng 3D!)* |
