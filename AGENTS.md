# Unity 6 Agent Workflow Kit (`unity-agent-workflow`)

> Entry-point rule file when opening or referencing this kit repository directly. For the full plugin-loaded ruleset, see [rules/AGENTS.md](rules/AGENTS.md) and [skills/skill-router.json](skills/skill-router.json).

- **Portable Drop-In Kit:** Install this folder directly into `~/.gemini/config/plugins/unity-agent-workflow/` (Global Plugin for all Unity projects), `<AnyUnityProject>/.agents/plugins/unity-agent-workflow/` (Per-Project Plugin/Submodule), or inherit `.agents/skills.json` from any external Unity project — **zero need to nest Unity projects inside this repository**.
- **Follow all rules in [rules/AGENTS.md](rules/AGENTS.md):** Non-destructive `Assets/_AI_Generated/` isolation, Copy-Before-Optimize + mandatory `ExportAiAssetReport.cs`, Interactive Step-by-Step checkpoints (`HC-0` → `HC-3`), `No Silent Downgrade` on Asset Generation (`max 1–2 assets/batch`), and 3-tier dynamic routing (`skills/skill-router.json` → `skills/u3d-*/` → `lessons/` + `lessons/arch-styles/` + `lessons/art-styles/`).
- **Validate Kit Edits:** Always run `python -B scripts/python/validate_pack.py --self-test` after modifying skills, lessons, docs, or configs.
