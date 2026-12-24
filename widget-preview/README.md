# Waypoint flame gallery

From the repository root, start the private browser preview:

```sh
python3 widget-preview/serve.py --port 57220
```

Open [http://127.0.0.1:57220/](http://127.0.0.1:57220/). The gallery loads the actual scene files in [widget-art/manifest.json](../widget-art/manifest.json). Select a scene to see its large square widget. Group by habit state, time of day, season or celebration/occasion; filter within a group or search for a scene. Streak, daily completion, numeral font and flame size/height remain adjustable below the large preview.

The catalog and sample counts are illustrative, not live Reminders data. A dash means unknown or unscheduled sample progress rather than a measured zero. There is no timer, app backend connection or automatic real-world mood assignment.

The local server binds exclusively to `127.0.0.1`, verifies each preferred asset's path, size and SHA-256 against the manifest, and serves only its normalized presentation manifest, the preview HTML and the exact whitelisted scene bytes. It does not expose a repo directory listing, unrelated files, secrets or a public route. Restart the preview server after catalog or source changes.

## Artwork and fonts

Artwork and vector alternatives are described in [widget-art/manifest.json](../widget-art/manifest.json). The gallery uses the catalog's preferred actual art format, preserving the original illustration when SVG tracing reduces fidelity. All art is private project material; no public redistribution or deployment rights are granted here.

The default streak numerals use the original [Waypoint Digits TrueType font](../widget-font/WaypointDigits-Regular.ttf), built from the [0–9 vector paths](../widget-art/digits.svg). Measured visible glyph bounds align the default flame height; original SVG digits remain selectable. Mood captions use Dosis Medium. Dosis, Fredoka, Nunito and Baloo 2 are SIL Open Font License 1.1 fonts; full license and attribution texts are in the preview's **Font licenses** section. The proprietary reference font and source screenshots are not included.
