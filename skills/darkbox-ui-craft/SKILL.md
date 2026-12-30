---
name: darkbox-ui-craft
description: Enforce intentional, high-contrast, anti-slop visual craft, responsive layout discipline, and purposeful motion on web UIs.
---

# DarkBox UI Craft Skill

When designing or refining any web interface or dashboard:
1. **Avoid generic AI defaults:** Do not default to flat dark-slate/indigo monochrome templates or identical grey outline buttons. Establish clear semantic color hierarchy across primary CTAs, live/healthy accents, warning/cooldown states, and destructive actions.
2. **Typography & readability:** Meet WCAG AA contrast on body text, secondary captions, and badges. Use `font-variant-numeric: tabular-nums` for counters, percentages, timers, and scores.
3. **Purposeful motion:** Use subtle, meaningful CSS animations (active working pulses, live progress rails, smooth state transitions) and always honor `@media (prefers-reduced-motion: reduce)`.
4. **Zero-clipping responsive QA:** Verify rendered pixels at both desktop (`1440x900`) and mobile (`390x844`) viewports — `0px` horizontal overflow, zero clipped dropdown/button text, and zero modal/footer overlap.
