# Panel assignments and final review

## Check the file the user actually opens

Run from the project root with Pillow, NumPy and SciPy. The input can be a CBZ, ZIP, image or a directory of finished images. Keep masks and intermediates out of that directory.

~~~sh
python .opencode/skills/arabic-comic-qa/scripts/scan_book.py "review/localized.cbz"
~~~

This read-only scan needs no JSON. Read findings by page name and absolute pixel bounds. Compare each candidate with the original. Eyes, highlights, windows and intentionally empty bubbles may be flagged. Small, dark or textured bubbles may be missed. A clean scan covers possible blank light shapes only. Use scripts/cbz.py for archive comparison. A scan does not establish which line belongs in an empty bubble.

When one panel has oversized dialogue over a sound effect and the next has an empty bubble, consider a misplaced reply. Verify the source words, panel boundary, speaker tail and neighboring lettering first. Do not move text on proximity alone. Restore damaged regions from pristine pixels and rerender only verified IDs. With only a photo, report the uncertainty and keep the source request specific to the matching original page.

## Before drawing a multi-panel page

Freeze the original inventory before OCR results are filtered. Store a unique ID per region within each page. Keep sounds, captions, signs and speech separate. Assign a panel polygon to each region through its anchor. Trace the actual panel interior. Exclude gutters and surrounding artwork. For intentional cross-panel lettering use a verified dedicated shape covering just that lettering. Never silently expand the source panel.

Use one request per page. Adapt [the example](../assets/panels.json) to the project coordinates, font and approved size range. Coordinates are absolute. Consult layout.md for shape and typography. The example includes a preserved effect and an independent reply, with translations intentionally in a different order.

~~~sh
python .opencode/skills/arabic-comic-qa/scripts/panels.py review/plan.json
~~~

The planner matches by ID and uses geometry only from the frozen inventory. It holds all proposals if an item is missing, duplicated, assigned to a conflicting destination, unresolved or unable to fit. Set required to false and action to keep with a reason only for verified exceptions. A translated sound effect requires explicit source classification as sfx and translate_sfx set to true on that anchor. Follow artwork.md for protecting the illustration. Retained items reserve their full boxes.

Only render when ready is true. Feed the returned blocks to the existing renderer by ID. The tool never edits a page. Check the planned line breaks at reading size. Use native measurements if the renderer differs. Keep source IDs and ordering when exporting the actual QA batch even if a translation service returned shuffled results.

## After rendering

Use the same inventory in the full pages manifest described in checks.md. Set require_panels to true at the root. For each translated region log the actual destination as target_id, actual panel, actual kind, logical drawn string, and native measured lines including outlines. Do not copy intended values into a missing draw log. Include source and working images as required by the other checks. A page with no text still needs its confirmed panel list when require_panels is true. Do not feed an incomplete planner example to the post-render checker.

~~~sh
python .opencode/skills/arabic-comic-qa/scripts/qa.py review/batch.json
~~~

Resolve panel_mismatch, wrong_destination, surface_mismatch and out-of-panel lines before export. A failed check does not interrupt an unrelated application automatically. Use the return code in the calling workflow. Exit 0 means no findings from that command, 1 holds for investigation, and 2 indicates invalid input or invocation. Treat any failure to run as unverified. After export run the final-file scan and review affected pages visually. Report page names, actual checks, unresolved issues and skipped steps.
