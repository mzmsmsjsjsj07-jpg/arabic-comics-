# Source checks and type layers

## Source first

For an image of a screen, distinguish the foreground page from the dim pages behind it, overlays, controls, borders and selection marks. Trace the foreground viewport as a polygon and mark source_type as photo or screenshot in the page inventory. Mark a clipped source region partial true. Check the neighboring page, speaker and tense before completing it. If unavailable, translate only the visible fragment with an ellipsis and label it provisional. Never infer hidden words. For a real page keep the original native pixels.

Use the planning format in [panels](panels.md) with canvas [width,height] at the root. Put viewport in inventory next to panels using the same box and shape format as a panel. Each anchor may have a separate source_box containing the English lettering and a box for the proposed Arabic. Mark the real inset shape, margins, placement, minimum, maximum, stroke and font. When working with a single panel give it an explicit ID as well.

Run from the OpenCode project root. Python 3.9+, NumPy, Pillow with RAQM and fontTools support the lettering step. The optional image audit uses SciPy and a local Tesseract executable with English data. Work offline. Use existing OCR for other source languages.

~~~sh
python .opencode/skills/arabic-comic-qa/scripts/source_check.py input.jpg review/plan.json
python .opencode/skills/arabic-comic-qa/scripts/letter.py review/plan.json review/proof01 --source input.jpg --proof
~~~

Read the report before editing. The audit runs sparse English OCR and filters words by the centers of their boxes within the supplied viewport and region rectangles. It flags suspected clipping, low confidence, missing groups, mismatch with the supplied transcript, lost interruption dashes and some blue rectangular overlays. Confidence thresholds are heuristic. This is not general balloon detection. Cropped letters may be missed at high confidence. A frame candidate might be part of the artwork. Confirm visually. Obtain clean source pixels in place of a marked screenshot. Never erase all blue pixels. The switch --no-ocr on source_check.py skips OCR and records the omission.

## Two styles in a single balloon

Assign two different IDs and two non-overlapping subregions inside the same balloon. Give the two anchors the same group name and panel. Set style to speech on the first and cry on the second. Keep reading order in the inventory. Plan a larger size and suitable weight for the cry, preserve the original interruption and ensure the emphasis remains visible. For instance “I DON'T --” may be interrupted as «أنا لا—» followed by «آآآخ!» in a separate run. Confirm the sound from the original image. A stylized cry is not automatically an independent art effect. Count two runs and one physical balloon. Keep narrow connectors and tails free of lettering.

Use font_file and optionally fallback_fonts (a list of trusted local font files) at the root or on an individual anchor. Resolve paths from the JSON directory. Coverage is checked before measuring. An alternate font replaces the entire run, triggering new shaping and layout. Do not insert unsupported punctuation as square missing glyphs. Confirm joining and typography visually even when coverage passes.

## What the commands produce

Use a fresh output directory. The --proof option lets a marked fragment be typeset for review. A successful proof writes proof.png and draw.json, sets ready to false and exits 1 intentionally. Unresolved geometry or missing glyphs can prevent file creation. Check the actual report. Use neither a proof nor a generated artwork mock-up as a finished page.

For complete, verified source material, omit --proof. A source audit with unresolved issues prevents automatic output. If a human has reviewed the original, resolved the source flags, and logged the decisions in the project, a standalone lettering request may omit --source. Never clear photo or partial status just to force approval. Use a verified original. Exit 0 means a candidate lettering layer is ready, 1 means review, and 2 means a data, font, path or dependency issue.

~~~sh
python .opencode/skills/arabic-comic-qa/scripts/letter.py review/approved.json review/run02
~~~

The transparent black PNG contains only glyphs at absolute page coordinates. The script does not remove English, edit backgrounds, redraw the picture or composite the final page. Keep the original. Use the existing cleaning workflow and place the layer at (0,0) on its matching clean-only page without scaling. The render_log holds actual glyph bounds, text, size and ID. Merge by ID with the source transcript and approved Arabic before running qa.py on the finished page. Keep stage masks and approval checks. Compare the post-composite page to the original at reading size. Inspect the exported file too.
