---
name: darkbox-3d-bob
description: Build, verify, and export 3D models (GLB/STL/OBJ/STEP/FBX), product renders, and animations via the optional single-binary `bob` 3D engine (MIT `bndrwe/bob`) using progressive spec discovery and geometry self-checks.
---

# DarkBox 3D Engine Skill (`bob` — Optional External Engine)

Activate this skill ONLY when a project needs 3D assets, CAD parts, product renders, Three.js/Unity/Unreal/Remotion 3D scenes, or physics/character animations:

1. **Detect before installing:** Run `command -v bob` (checks `$EVO_ARSENAL/bin/bob` and `$PATH`). If missing, do **not** run blind host installers (`curl | sh`); emit `ACTION_NEEDED:` or download only the official MIT `bndrwe/bob` release static binary (`bob-linux-x86_64`) after verifying its published SHA-256 checksum into `$EVO_ARSENAL/bin/bob`.
2. **Use progressive spec discovery (never guess syntax):** Run `bob spec` (~1,200 tokens) once to load the core language, then `bob spec <feature>` (e.g., `bob spec photo`, `bob spec gear`, `bob spec rig`, `bob spec fur`) only for features you actually need.
3. **Iterate with fast checks before expensive renders:**
   - Run `--preview` or `--fast` drafts first to verify composition, framing, and proportions.
   - Read Bob's compact machine-readable geometry checks after every build (`closed solid`, `holes`, `volume`, `bounding box`, `parts almost touching`) and fix structural errors immediately from exact line/column feedback.
4. **Export cleanly & inspect visually:** Export the requested format (`GLB`/`STL`/`OBJ`/`STEP`/`FBX` or PNG/MP4), keep rendered proof PNGs in the workspace so Zone 2 Vision Judges can inspect them, and never claim a render is clean without viewing the actual output image.
5. **Know scope limits:** `bob` excels at parametric parts, product/architectural props, stylized/low-to-mid-poly Three.js & Remotion assets, physics drops, and fast CPU path-tracing; for heavy cinematic VFX or photorealistic human characters, note the limit honestly and export GLB/FBX for Blender/Unreal refinement.
