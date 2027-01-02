# Unity 6 Agent Workflow Kit (`v6.0` — Clean Architecture)

Portable, non-destructive Unity 6 (**URP 6** & **BIRP**) production kit for Antigravity.

## Highlights
- **Deterministic Engine Core (0 AI Tokens):**
  - `com.vanch.u3d-workflow.core` includes `U3DAssetImportGuard` (`AssetPostprocessor` auto-locking Blender FBX `Normals=Import`, `CalculateMikk` tangents, sRGB/Linear, and Mobile ASTC on `Assets/_AI_Generated/` without touching artist originals).
  - `LookdevPresetEngine.cs` deterministically locks Sun/Ambient, tight URP `Cascade 0 <= 40 m`, persistent SSAO & ACES `VolumeProfile`, and clean `SharedPlates` materials (`_UseWorldSpaceUV = 1`, zero accidental mud/moss).
  - Clean mobile UPM shaders (`URP_MobileWeatheredArch`, `URP_MobileFoliageCutout` with `VFACE` + sky ambient floor, `URP_MobileStylizedWater`, `URP_MobileTerrainAntiTile`, `URP_MobileTerrainGrassBlended`, `URP_MobileOrthoSafeMist` + BIRP equivalents).
- **5 Core Skills + Modular `presets/` (~85% Less Prompt Bloat):**
  - `u3d-director`, `u3d-layout-terrain`, `u3d-lookdev`, `u3d-assets` (3-Track Hybrid: Modular Arch / Image-to-3D Sculpt / Lightweight Cutout Foliage), `u3d-assembly-qa`.
- **Single Pure-Python Orchestrator (`scripts/orchestrator/runner.py`) & Unity-Render Blind QA:**
  - Async parallel DAG waves (`maxParallel`, `maxBlenderParallel`, single-process `unity` lock), automatic **3-Second Unity Study Capture Hook** (`AssetStudyTools.ImportAndCaptureUnityStudyJson`) so Blind QA **ALWAYS grades real Unity renders (never Blender Cycles)**, lean 0-token `precheck.py`, `pauseAfter` Human Gates, and live **Dashboard MCP App** (`scripts/mcp/u3d_workflow_mcp.py`).

## Documentation
- Architecture & CLI reference: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- Non-destructive project rules: [docs/PROJECT_STRUCTURE_RULES.md](docs/PROJECT_STRUCTURE_RULES.md)
- Reference prompt templates: [docs/AI_REF_PROMPT_TEMPLATES.md](docs/AI_REF_PROMPT_TEMPLATES.md)
- UPM package setup: [packages/README.md](packages/README.md)
