# Waypoint Digits · original digits-only TrueType

A private, original vector-derived numeral font. Uses the exact independently
drawn ../widget-art/digits.svg source (SHA-256
dd6234f8afa0b31bd0ef47d51d29cf962c81eb5aa66978f9f1a91857d5222ab5).
No screenshot crops, third-party glyph outlines, proprietary typeface binary or
claim of exact Duolingo typography. Existing user project artwork; no new public
redistribution license is implied.

**Install in app/widget bundle or embed as a browser font, not system-wide.**
- Family: Waypoint Digits
- Style: Regular • PostScript name: WaypointDigits-Regular
- File: WaypointDigits-Regular.ttf
- Units per em 1000; ascender 1000, descender −100, line gap 0, cap height 970.
- Baseline corresponds to source y=99; round terminals have optical overshoot.
- Proportional advance widths for 0–9: 710, 510, 750, 740, 790, 750, 770,
  740, 780, 770. Left sidebearings 20, 17, 27, 7, 8, 7, 20, 10, 20, 20.
  The original 6-unit nominal interdigit spacing is built into advances; no
  extra pair kerning or tracking is needed for the original design.
- Only U+0030–0039 and U+0020 mapped, plus required .notdef glyph. No letters.
  For other punctuation/text choose a separate fallback font.
- TTF SHA-256 1a553f29ae1003d7d8d029d8620607da0ac41ac66158cdcc455696b42c5bf786.

## Rebuild on macOS

Use the official FontTools Python project in an isolated environment; this build
was verified with version 4.69.1, universal wheel SHA-256
20e9dfac71694d9eeae48bb53c877bdf43b914794d69a769940728a1929cc835.
The font source includes no third-party glyphs. Requires native Swift/CoreGraphics
and the Python library. The provided requirement hashes pin the reviewed wheel;
install it from an independently verified local copy, not a global environment.

Run the isolated environment's Python on widget-font/build.py. It verifies the
exact SVG source hash, parses its M/L/H/V/C/Z commands, compiles expand.swift
inside a temporary directory, expands the original 18-unit rounded strokes with
native CoreGraphics, transforms them into font coordinates, and converts cubic
curves into smooth quadratic TrueType outlines (0.5-font-unit conversion error).
FontTools writes the standard TTF tables and verifies glyph map/contours. The
font timestamps are deterministic. Regeneration across CoreGraphics OS versions
may differ slightly; compare the actual resulting digest and render before release.

Verification on Mac: Fontconfig/FreeType recognizes family and style; HarfBuzz
shaped all ten digits with their expected proportional advances; Chromium loaded
the actual embedded TTF (document.fonts.check=true) and displayed all ten digits,
0/24/372/1000 at 23px compact widget and 65px larger reference scale with smooth
closed shapes, visible counters and no digit clipping.

Reference: https://github.com/fonttools/fonttools (MIT); Apple CoreGraphics
CGPath stroke expansion. No font dependency is bundled except the generated
original TTF. WOFF2 conversion is optional; the exact TTF works in browsers.
