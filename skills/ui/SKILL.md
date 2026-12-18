---
name: ui
description: Build or restyle a UI screen with deliberate, non-generic design and a responsive check. Use when the user types $ui or asks for a page, screen, component, layout or styling change; follows the project's design system and bans default AI-looking styles.
---

# $ui: a screen that looks designed, not generated

## Before you write markup
- Find the existing design system: tokens, theme file, component library, fonts. Use it. If none exists, define a small token set (4-6 colours, one or two typefaces, a spacing scale) in one place.
- Use the product's real content and copy, never filler text.

## Anti-slop rules
- No purple-to-blue gradient heroes, no glowing borders, no glassmorphism, no neon on near-black unless the brand already uses it.
- Not every block is a rounded card with the same shadow. Vary hierarchy with type size, weight and spacing first.
- One accent colour used with intent. Body text meets WCAG AA contrast.
- No emoji as icons; use the project's icon set or plain text.
- Buttons say what happens ("Save changes"), not "Submit".

## Build and check
1. Implement with semantic HTML and the project's framework conventions.
2. Check at 375px and 1280px wide: no horizontal overflow, no clipped or overlapping text, tap targets of at least 40px.
3. Keyboard focus is visible, and images and icon buttons have labels.
4. If a browser or screenshot tool is available, render both widths and look at them before you finish.

## Report
The files changed, the tokens used or added, and what you checked at each width.
