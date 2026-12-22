---
name: u3d-reference-architecture
description: "Analyze visual references and author Unity 6 buildings, roofs, facades, props, or character models via Editor-time C# builders or external imports. Use for standalone study prefabs, coordinate matching, and authorized world integration."
---

# Unity Reference Architecture

Reconstruct supplied architectural or character forms with controlled, baked Unity 6 geometry driven from visual evidence.

Read [modeling and integration](references/modeling-and-integration.md) for Editor-time builder patterns and coordinate conversion. Read [visual comparison](references/visual-comparison.md) before judging reference fidelity. Read [asset integration](references/asset-integration.md) when importing external FBX/glTF/GLB assets. Inspect [AgentScripts guide](../../AgentScripts/README.md) before authoring new C# builders.

## Start from visual evidence

Inspect the supplied reference image, analysis board, and existing model. Separate directly observed forms from inferred dimensions and hidden construction. Document dimensional interpretations in `docs/studies/<name>.md` when labels conflict or are incomplete.

Identify footprint, roof type, ridge directions, valley intersections, pitch, eaves, gables, bay rhythm, wall thickness, real openings vs. shallow recesses, plinths, and functional circulation. Match primary massing and roof silhouette before tuning fine material wear.

## Build at Editor time, isolate before integrating

Author procedural generators outside `Assets/` under `AgentScripts/Builders/` and execute them via `unity command script run` (`--dry-run` first) to avoid domain reloads. Bake generated geometry into `.asset` meshes, Colliders, `LODGroup`, and Prefabs under `Assets/_Project/Prefabs/`.

For standalone preview, mount the Prefab in an isolated Study Scene (`Assets/_Project/Scenes/Studies/`) with orthographic/perspective presets, roof/external-wall cutaway toggles, dimension guides, and neutral lighting. Keep `MainWorld` untouched unless integration is authorized.

For integration, reuse the exact same Prefab or builder with `includePresentation = false` so studio plinths and guides never enter the village. Apply placement transform externally, convert any right-handed coordinates strictly through `CoordBridge`, and verify clearance against terrain, paths, foliage, and NPCs.

## Evaluate and hand off

Evaluate the model from multiple angles and a fixed comparison camera across all 6 visual axes. Use [urp-rendering](../u3d-urp-rendering/SKILL.md) for shared shaders/materials and [qa-release](../u3d-qa-release/SKILL.md) for Play-mode capture evidence.
