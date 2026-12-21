# Phase 13 Visual Design System

## Scope and evidence

This design system is based on the verified `main` baseline
`07deb363691ed4b3c4f3255a20f4f82a1cc1f9260fe5758b4040af19519ad6c9`.
The dashboard styling was updated in `platform/web/index.html` and
`platform/web/style.css`; the existing JavaScript command, API and safety paths
were left unchanged. See the [dashboard report](PHASE_13_DASHBOARD_REDESIGN_REPORT.md)
and [asset inventory](PHASE_13_ASSET_INVENTORY.md).

## Brand

- Product name: **VYRON-X AI FIRE FIGHTING CAR**.
- Visual language: dark industrial command surfaces, restrained fire gradients,
  clear sensor/status labels and legible control affordances.
- Use the wordmark and VYRON-X crest for identity. Board artwork is illustrative
  and must not imply support for boards outside the six firmware targets.
- Fire/thermal illustrations are concept art. They are never a live camera,
  detection result, suppression confirmation or operational status.

## Color tokens

| Token role | Hex | Use |
|---|---|---|
| Fire red | `#D71920` | Primary brand accent |
| Emergency red | `#FF2020` | Critical/E-stop states only |
| Flame orange | `#FF5A1F` | Fire alert and selected/high-priority action |
| Ember orange | `#FF7A18` | Secondary fire accent |
| Flame yellow | `#FFC247` | Caution and thermal-inspired accent |
| Thermal highlight | `#FFE36E` | High-temperature decorative highlight |
| Charcoal | `#111315` | Dark secondary surface |
| Deep black | `#080A0C` | Main canvas |
| Steel grey | `#252A30` | Raised panels and control surfaces |
| Smoke grey | `#9BA3AA` | Muted/supporting text |
| Off-white | `#F5F7FA` | Primary text |
| Safe green | Existing semantic green token | Safe/operational state |
| Information cyan | Existing semantic cyan token | Connectivity/information |
| Unknown grey | Existing muted token | Offline, disabled or unknown state |

Use the fire gradient for limited emphasis, not as the background for every
panel. The exact visual tokens are centralized in the dashboard stylesheet so
components can share the palette instead of reproducing values independently.
Status colors always have a text label or other non-color indicator.

## Palette contrast spot-check

WCAG relative-luminance ratios for the requested palette against dark surfaces:

| Foreground | Surface | Ratio | Guidance |
|---|---|---:|---|
| `#F5F7FA` | `#080A0C` | 18.48:1 | Passes normal-text contrast |
| `#F5F7FA` | `#111315` | 17.35:1 | Passes normal-text contrast |
| `#F5F7FA` | `#252A30` | 13.47:1 | Passes normal-text contrast |
| `#9BA3AA` | `#252A30` | 5.65:1 | Passes normal-text contrast |
| `#D71920` | `#080A0C` | 3.82:1 | Use as non-text accent or large text, not ordinary small text |
| `#FF2020` | `#080A0C` | 5.17:1 | Passes normal-text contrast |
| `#FF5A1F` | `#111315` | 5.97:1 | Passes normal-text contrast |
| `#FF7A18` | `#111315` | 7.14:1 | Passes normal-text contrast |
| `#FFC247` | `#111315` | 11.58:1 | Passes normal-text contrast |
| `#FFE36E` | `#111315` | 14.60:1 | Passes normal-text contrast |

These are palette-pair checks, not a browser audit of every rendered component.
The `#D71920` CSS custom property is currently not used for text or applied
rules. Actual page-level contrast remains `NOT VERIFIED` until inspected in a
browser with the final rendered foreground/background combinations.

## Component language

- **Canvas and panels:** charcoal/near-black layered surfaces, subtle borders,
  consistent spacing and restrained shadows.
- **Navigation and identity:** clear active state, visible product naming and
  distinct connection/operating status.
- **Actions:** consistent shape, focus ring, hover state and disabled state.
  Emergency actions remain unmistakable and require the existing application
  safety flow; visual styling does not authorize or send commands.
- **Telemetry and alerts:** labeled values, semantic status text and sufficient
  separation between warning, critical and unknown.
- **Controls:** touch-sized targets and spacing suited to handheld use; disabled
  or unavailable features remain visibly disabled.
- **Typography:** readable system-font stack, a clear heading/body/metadata
  hierarchy and no reliance on decorative type for critical information.

## Motion and accessibility

- Honor `prefers-reduced-motion`; transitions and status movement are suppressed
  or reduced when the user requests less motion.
- Maintain keyboard-visible focus and descriptive labels for controls and
  dashboard sections.
- Do not communicate status with color alone; include text or an equivalent
  accessible label.
- Avoid pulsing/flashing for routine telemetry. Emergency alerts must remain
  legible without animation.
- Contrast and screen-reader behavior have not been independently certified by
  an automated accessibility audit or a browser-based test; see remaining
  verification in the dashboard report.

## Asset placement

The centralized `assets/` directory remains unchanged. Suitable branding and
documentation illustrations are reused in the README. Dashboard background
imagery is intentionally avoided where it could be mistaken for live camera,
AI vision or actuator feedback. The per-file recommendations and exclusions
are recorded in the [asset usage matrix](PHASE_13_ASSET_USAGE_MATRIX.md) and
[asset inventory](PHASE_13_ASSET_INVENTORY.md).

