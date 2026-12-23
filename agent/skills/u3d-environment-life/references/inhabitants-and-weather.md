# Inhabitants, wildlife, and weather (Unity 6)

## Shared deterministic clock (`WorldClock`)

- Drive foliage wind, airborne leaves, precipitation, roof runoff, puddle ripples, wildlife wandering, and NPC routines from a single `WorldClock` service (`ElapsedSeconds`, `IsPaused`, `TimeScale`).
- Support instant deterministic scrubbing (`WorldClock.Seek(seconds)`) in EditMode/PlayMode tests and QA capture scripts so any moment in a schedule or storm cycle can be reproduced exactly.

## Weather architecture

- **Daylight & Atmosphere:** Store `Dawn`, `Noon`, `Afternoon`, `Rain`, `Storm`, and `Snow` lighting/fog presets in `WeatherPreset` ScriptableObjects rather than hardcoding hex values across scripts.
- **Precipitation & Runoff:** Pair GPU particle systems (VFX Graph on desktop/high-end or lightweight ParticleSystem/instanced quads on Web/mobile) with the baked static `RainCatchment` height map so rain and snow stop cleanly on roofs and overhangs.
- **Snow accumulation:** Drive snow coverage in Shader Graph from slope (`normalWS.y`), baked catchment exposure, and road wear mask so sheltered eaves and traveled footpaths remain readable.

## Forest wildlife (deterministic roaming)

- Author reusable animal templates (e.g., deer stag/doe, pig, cat) with shared atlased materials and per-species `SkinnedMeshRenderer` rigs.
- Run fixed-timestep (e.g., 30 Hz) seeded wandering in **C# Jobs + Burst** with zero per-frame managed allocations, checking static obstacle footprints, village/yard exclusion zones, shore boundaries, and neighbor separation.
- **EditMode deterministic test (no GPU, fast):** Run pure-C# wildlife logic in EditMode over `>= 300 seconds` across `>= 3` seeds and assert counts per species, every animal moved (`travel > 0`), exclusion clearances (village, training yard, water `> 6 m`, road `> 1 m`, pair separation `> 2.12 m`), and **bit-for-bit identical transforms** on replay (`Seek(0)` -> `Seek(300)`). See [VERIFICATION_CONTRACTS.md](../../../../docs/VERIFICATION_CONTRACTS.md).
- In camera follow mode, fade foreground foliage along the camera-to-animal sightline using a Shader Graph screen-space dither node bound to a global `_FollowFocus` uniform.

## Village NPCs (anchors, footing, IK, schedules)

- Store approved world coordinates (`id`, `name`, `worldX`, `worldZ`, `stature`) in a versioned `ScriptableObject` or JSON asset; never silently drift authored anchors.
- **Footing:** Sample rendered terrain, flagstones, and stair colliders/meshes around each anchor (`FootingSolver`) to fit sole elevation and gentle ground slope within strict tolerances (target <= 3 mm sole contact error).
- **Motion & Props:** Combine deterministic daily schedules (roaming, building entry/exit, conversations, harvesting, martial forms) with limb IK (`Animation Rigging` `TwoBoneIKConstraint` or custom C# solver) and rigid hand-socket constraints for carried tools.
- **Testing (decomposed by layer):**
  - *EditMode:* Verify catalog integrity (`id`, `worldX`, `worldZ`, `stature`) and pure schedule state transitions.
  - *PlayMode / Out-of-Assets Probe (`agent/scripts/unity/Checks/SampleSceneProbe.cs`):* Verify static sole grounding (`< 5 mm` across 2 feet × 3 sample points) and run a full sampled schedule cycle (e.g., `96 s` at `24 Hz`) asserting zone limits, primary + variation activity coverage, zero backwards walking (`backstep < 0.05 m/s`), zero obstacle hits, standing sole contact `< 9 mm`, planted foot slide `< 9 mm`, IK reach `< 9 mm`, rigid hand socket `< 13 mm`, and inter-NPC separation `> 0.80 m`.
  - *Visual Contact Sheet:* Capture multi-angle/multi-NPC grids and a shared-scale lineup via `python agent/scripts/python/build_contact_sheet.py` so all residents can be reviewed in one pass.
