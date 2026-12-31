---
name: darkbox-ui-craft
description: Enforce intentional, high-contrast, anti-slop visual craft, unambiguous row actions, responsive layout discipline, and purposeful motion on web UIs.
---

# DarkBox UI Craft Skill

When designing or refining any web interface or dashboard:
1. **Avoid generic AI defaults:** Do not default to flat dark-slate/indigo monochrome templates or identical grey outline buttons. Establish clear semantic color hierarchy across primary CTAs, live/healthy accents, warning/cooldown states, and destructive actions.
2. **Honest status separation:** Never merge "UI/server is loaded" with "accounts authenticated & ready to run" into one ambiguous green badge. Separate engine state, account login readiness, and demo mode explicitly.
3. **Zero-guesswork row controls:** Put row-specific actions (`Device Login` / `Re-login`, per-slot `Copy login`, `×` remove) directly on each row, and make role switching 1-click flexible (auto-move or auto-swap) rather than trapping the user behind conflicting warning banners.
4. **Typography, contrast & scroll feedback:** Meet WCAG AA contrast on body text, secondary captions, and badges. Use `font-variant-numeric: tabular-nums` for counters, percentages, timers, and scores. Scroll newly revealed code/verification panels into view inside scrollable modals.
5. **Purposeful motion:** Use subtle, meaningful CSS animations (active working pulses, live progress rails, smooth state transitions) and always honor `@media (prefers-reduced-motion: reduce)`.
6. **Zero-clipping bilingual responsive QA:** Inspect rendered PNGs in every supported UI language (`EN`, `VI`, etc.) at both desktop (`1440x900`) and mobile (`390x844`) viewports — `0px` horizontal overflow, zero clipped `<select>`/button text, and zero modal/footer overlap.
