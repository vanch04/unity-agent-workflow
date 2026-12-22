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
- Validate via automated PlayMode test: simulate >= 300 seconds across multiple seeds and assert every animal moves, respects all exclusion zones, and produces identical final transforms on deterministic replay.
- In camera follow mode, fade foreground foliage along the camera-to-animal sightline using a Shader Graph screen-space dither node bound to a global `_FollowFocus` uniform.

## Village NPCs (anchors, footing, IK, schedules)

- Store approved world coordinates (`id`, `name`, `worldX`, `worldZ`, `stature`) in a versioned `ScriptableObject` or JSON asset; never silently drift authored anchors.
- **Footing:** Sample rendered terrain, flagstones, and stair colliders/meshes around each anchor (`FootingSolver`) to fit sole elevation and gentle ground slope within strict tolerances (target <= 3 mm sole contact error).
- **Motion & Props:** Combine deterministic daily schedules (roaming, building entry/exit, conversations, harvesting, martial forms) with limb IK (`Animation Rigging` `TwoBoneIKConstraint` or custom C# solver) and rigid hand-socket constraints for carried tools.
- **Testing:** Validate via PlayMode tests over a full schedule cycle (e.g., 96 s sampled at 24 Hz): assert sole contact error, rigid hand socket error, obstacle clearance, and execution of every resident's primary and variation actions.
