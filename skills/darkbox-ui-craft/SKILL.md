---
name: darkbox-ui-craft
description: Enforce intentional, high-contrast, anti-slop visual craft, unambiguous row actions, responsive layout discipline, and purposeful motion on web UIs.
---

# DarkBox UI Craft Skill

When designing or refining any web interface or dashboard:
1. **Avoid generic AI defaults:** Do not default to flat dark-slate/indigo monochrome templates or identical grey outline buttons. Establish clear semantic color hierarchy across primary CTAs, live/healthy accents, warning/cooldown states, and destructive actions.
2. **Honest status separation:** Never merge "UI/server is loaded" with "accounts authenticated & ready to run" into one ambiguous green badge. Separate engine state, account login readiness, and demo mode explicitly.
3. **Zero-guesswork identity, 1-step actions & crisp 1-line rows:**
   - Every agent/worker card MUST explicitly display its vendor badge + model (e.g., `AGY · gemini-4-neon-xhigh`, `CODEX · gpt-6.3-astra`, `GROK · grok-4.7`) so operators never guess which model backs each slot.
   - Put row-specific actions (`Device Login` / `Re-login`, per-slot `Copy login`, `×` remove) and one explicit per-account role selector (`Off | Builder · Primary | Builder · Backup | Judge · Primary | Judge · Backup | Command Advisor`) in a dedicated right-aligned non-wrapping `.slot-actions` column so desktop rows stay on **one clean horizontal line** — never make users decode hidden math between top `N×` counters and identical bottom checkboxes. Wrap cleanly only on narrow mobile `<= 680px`.
   - Eliminate redundant 2-step controls: selecting a project from an action dropdown should open the confirmation dialog immediately (using an unselected placeholder that resets on cancel), and role switching must be 1-click move/auto-swap rather than blocking warning deadlocks.
4. **Typography, contrast & scroll feedback:** Meet WCAG AA contrast on body text, secondary captions, and badges. Use `font-variant-numeric: tabular-nums` for counters, percentages, timers, and scores. Scroll newly revealed code/verification panels into view inside scrollable modals.
5. **Purposeful motion:** Use subtle, meaningful CSS animations (active working pulses, live progress rails, smooth state transitions) and always honor `@media (prefers-reduced-motion: reduce)`.
6. **Zero-clipping bilingual responsive QA:** Inspect rendered PNGs in every supported UI language (`EN`, `VI`, etc.) at both desktop (`1440x900`) and mobile (`390x844`) viewports — `0px` horizontal overflow, zero clipped `<select>`/button text, and zero modal/footer overlap.
