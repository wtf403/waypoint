# Waypoint flame widget preview

Open [index.html](index.html) locally in a browser. The preview is self-contained and works offline; it contains the 18 selectable scenes, a smooth adjustable flame, typography controls, and sample streak and daily completion values. Selecting a scene loads its example state, and the controls below the large preview adjust the displayed count and progress. A dash denotes an unavailable sample, not a measured zero.

This is a design preview, not a native widget, background service, or live Reminders integration. No timer or live account data is included.

## Artwork and fonts

The six original approved generated designs are embedded as WebP artwork. The twelve additional generated mood designs are embedded as standalone SVG paths, with simplified color/gradient details. All artwork is private project material; this commit does not grant public redistribution or deployment rights.

The default streak numerals use the original [Waypoint Digits TrueType font](../widget-font/WaypointDigits-Regular.ttf), built from the 0–9 vector paths in [widget-art/digits.svg](../widget-art/digits.svg), with measured visible glyph bounds and aligned flame height. Original SVG paths remain a selectable fallback. The numeral design is an original approximation, not the proprietary reference font. Mood captions use Dosis Medium. The embedded Dosis, Fredoka, Nunito, and Baloo 2 typefaces are licensed under the SIL Open Font License 1.1. Their complete license and copyright notices are included in the HTML's **Font licenses** section. The proprietary reference font and source screenshots are not included.
