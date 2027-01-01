# Custom Private Skills & Rules (`custom-skills/`)

Drop your own private or community skills and custom `.md` operating rules here — `custom-skills/.gitignore` automatically prevents them from being committed or pushed to Git.

## Quick Setup (2 Steps)
1. **Add skills or custom rules here:**
   - Skill folder: `custom-skills/<my-skill>/SKILL.md` (plus optional `scripts/` or `references/`).
   - Optional private rules file: `custom-skills/my-rules.md`.
2. **Wire into `foundry.toml` and sync to all 5 vendor CLIs (`codex`, `claude`, `grok`, `agy`, `opencode`):**
   ```toml
   [foundry]
   # rules_file = "./custom-skills/my-rules.md"   # optional private rules override

   [environment]
   extra_skill_dirs = ["./custom-skills"]
   ```
   Then run:
   ```bash
   python3 -m darkbox_foundry.cli -c foundry.toml sync-skills
   ```

> **Tip:** Keep only high-signal, non-overlapping skills here (5–8 focused skills) so agent prompts stay sharp. Cross-project tools and skills created by the AI team itself automatically live in `./evo-arsenal/skills/`.
