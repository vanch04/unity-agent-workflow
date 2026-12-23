---
name: u3d-reference-architecture
description: "Analyze visual references and author Unity 6 buildings, roofs, facades, props, or character models via Editor-time C# builders or external imports. Use for standalone study prefabs, coordinate matching, and authorized world integration."
---

# Unity Reference Architecture

Reconstruct supplied architectural or character forms with controlled, baked Unity 6 geometry driven from visual evidence.

Read [modeling and integration](references/modeling-and-integration.md) for Editor-time builder patterns and coordinate conversion. Read [visual comparison](references/visual-comparison.md) before judging reference fidelity. Read [asset integration](references/asset-integration.md) when importing external FBX/glTF/GLB assets. For the full closed-loop AI asset production workflow (blurry-ref clarification, multi-view turnaround & recursive sub-part splitting, detail-preserving part meshes, complexity-driven LODs, ref-matched textures, and reject/redo gate), delegate to [u3d-asset-generation](../u3d-asset-generation/SKILL.md). Inspect [mobile asset standards](../../../docs/MOBILE_ASSET_STANDARDS.md), [AI ref prompt templates](../../../docs/AI_REF_PROMPT_TEMPLATES.md), [ref-to-level pipeline](../../../docs/REF_TO_LEVEL_PIPELINE.md), [AgentScripts guide](../../scripts/README.md), and [study template](../../../docs/templates/STUDIES_TEMPLATE.md) before authoring new C# builders or study notes.

## Start from multi-view visual evidence & scale/budget lock

Inspect the supplied reference image, establish multi-view understanding (top-down master plan, elevations, hidden sides), and separate assets into an inventory (buildings, landmarks, foliage, props). For occluded or blurry props/buildings, generate or refine a clean orthographic turnaround reference sheet (`artifacts/references/isolated/<slug>.png`) before modeling.

Lock real-world proportions against the **`1.70 m` human reference** (`1.0 m` / `0.5 m` snap grid) and assign a **fixed Mobile Android LOD0/LOD1/LOD2 triangle budget** from `MOBILE_ASSET_STANDARDS.md` BEFORE building geometry. Separate directly observed forms from inferred dimensions in `docs/studies/<name>.md`.

## Clean part-by-part mesh & texture pipeline (Mobile-first)

Decompose every structure into reusable modular parts (`Foundation` with `-0.35..-0.50 m` terrain skirt, `Frame`, `ExternalWalls`, `Roof`, `Interior & TrimProps`, primitive `Colliders`) rather than monolithic meshes. Keep 3D geometry for major silhouettes and push repeating surface detail (mid-roof tiles, brick joints, shallow reliefs) into shared **Trim Sheets / Normal Maps** (`256–512 px/m` texel density, delighted seamless Albedo, ASTC compression). Delete hidden faces, avoid Z-fighting, enforce Unity LH outward normals, and assemble clean Nested Prefabs under `Assets/_Project/Prefabs/`.

Author procedural generators outside `Assets/` under `AgentBuilders/` and execute them via `unity command script run --caller plugin --skill u3d-reference-architecture` (`--dry-run` first) to avoid domain reloads. Separate dimensions/anchors into `Assets/_Project/Data/` catalogs, update Mesh `.asset` files **in-place** (`existing.Clear()` + direct buffer copy + `RecalculateTangents()` + `UploadMeshData(false)`) to preserve `.meta` GUIDs and refresh Unity 6 GPU buffers immediately, bind real URP Lit / Shader Graph materials (never Built-in `Default-Diffuse`), and bake primitive Colliders, complexity-appropriate `LODGroup`, and Prefabs under `Assets/_Project/Prefabs/`.

For standalone preview, mount the Prefab in an isolated Study Scene (`Assets/_Project/Scenes/Studies/`) with orthographic/perspective presets, roof/external-wall cutaway toggles, dimension guides, and neutral lighting. Keep `MainWorld` untouched unless integration is authorized.

For integration, reuse the exact same Prefab or builder with `includePresentation = false` so studio plinths and guides never enter the village. Apply placement transform externally, convert any right-handed coordinates strictly through `CoordBridge`, and verify clearance against terrain, paths, foliage, and NPCs.

## Evaluate and hand off

Evaluate the model from multiple angles and a fixed comparison camera across all 6 visual axes. Use [urp-rendering](../u3d-urp-rendering/SKILL.md) for shared shaders/materials and [qa-release](../u3d-qa-release/SKILL.md) for Play-mode capture evidence.
