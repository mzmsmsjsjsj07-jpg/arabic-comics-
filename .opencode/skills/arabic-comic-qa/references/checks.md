# Batch checks in OpenCode

Prefer existing project IDs. With Python 3.9+ export a UTF-8 JSON snapshot like [batch.json](../assets/batch.json) into a separate review folder. Keep one inventory for the entire book and export the relevant slice per batch. Run the whole ordered inventory before delivery. Never fill the inventory from the localized output. An item missed by both lists is invisible to this checker.

~~~sh
python .opencode/skills/arabic-comic-qa/scripts/qa.py review/batch.json
~~~

Use python3 or py -3 if appropriate. The script reads local data and prints UTF-8 JSON. It does not translate, edit pages, call an API or modify the manifest. On shells with legacy redirection, capture UTF-8 bytes or parse stdout directly. Exit 0 means no automatic findings, 1 means inspect findings, 2 means fix the invocation or data. If Python is unavailable, perform the comparisons manually and report the limitation.

## Fields

- **mode** — text for dialogue projects or pages for lettered output. The latter uses Pillow for pixel and dimension checks. Missing evidence stays unverified.
- **inventory** — ordered list of expected page IDs and ordered region IDs from the source pass. Use strings, including leading zeroes. A confirmed silent page has an empty region list. Include it in both lists.
- **pages** — actual pages in delivered order. Each regions list holds one object per region in source reading order. Use id, src and ar for translated items. Keep the logical Unicode string before shaping. Record kind on each page-mode source anchor. Use bubble, thought, caption for a boxed caption, or art for text on drawings. See [artwork safeguards](artwork.md). Speaker helps check dialogue.
- **action** — translate by default. Use keep plus reason for a deliberate exception, or review plus reason for an unresolved item. Never use keep to hide a failure. Audit every keep manually.
- **glossary** — optional map of exact source terms to lists of accepted Arabic forms. Limit to unambiguous terms. The checker uses case-insensitive source matches and normalized target substrings. Verify ambiguous names and inflections manually.
- **Page images** — for pages mode add original, output and mask paths to each page object. Use relative paths under the manifest folder, preferably lossless PNGs of identical dimensions. The grayscale mask must be independent of the final diff. Use opaque white for allowed edits, black for protected pixels. Include both cleaning and new lettering zones. Lossy recompression may trigger false positives. If real masks are missing, omit the field and review manually.
- **Geometry** — on each translated region supply safe as an inscribed rectangle and lines as a list of measured final line rectangles including stroke and marks. Use absolute page pixels [left, top, right, bottom] with right and bottom exclusive. Supply one box per line in top-to-bottom order. Touching edges do not overlap. Rectangles estimate collisions. Check actual glyph masks and curved edges separately.

For page-mode anchors supply shape and pad from [page layout](layout.md). Set reserved at page level for protected rectangles. Provide the clean-only image for final ink checks. Keep the entire clean-only page identical to the rendered version except for new lettering. All reported lines must include every visible stroke and outline.

For speaker, source-position, draw and blank checks also follow [balloon checks](balloons.md). The minimal object below needs the independent anchors and draw log for full verification.

Example page object for pages mode

~~~json
{"id":"014","original":"src/014.png","output":"ar/014.png","mask":"masks/014.png",
 "regions":[{"id":"b01","kind":"bubble","src":"Come back!","ar":"عُد!",
             "safe":[100,80,210,165],"lines":[[130,105,180,139]]}]}
~~~

## Triage and checkpoint

Fix errors first. Review flags are clues. Digits may be written out, a repeated word may be a stutter, an English code may be intentional, and a negative statement can be idiomatic. Never auto-replace or delete text to silence a flag. Record justified exceptions separately with their IDs. For each translated balloon, still compare the image, subject, addressee, claims, and emphasis.

Save a small project checkpoint such as

~~~json
{"book":"issue-01","revision":"r2","accepted":["012"],"open":[{"id":"013/b02","why":"confirm speaker from next panel","attempts":1}],"next":"013","scene":"Mira addresses Sam. The gate is open.","glossary":"terms.json","visual_checked":["012"]}
~~~

On resume, check revision, assets and glossary before trusting an accepted entry. Reopen unresolved items, load only the local scene and relevant terms, then advance. Keep a copy of the last valid checkpoint if a write is interrupted. For final reporting, count each page once, separate pending from accepted and state which checks ran. Never add these files to a CBZ.

## Quick CBZ check without JSON

For source and localized CBZ files that preserve relative page names, use Python with Pillow. Run from the project root.

~~~sh
python .opencode/skills/arabic-comic-qa/scripts/cbz.py "original.cbz" "arabic.cbz"
~~~

Compare recognized image entries in place without extraction. Inspect name, count, archive entry order, decoding, dimensions and possible repeated output images. File extensions may differ. A changed folder or filename needs an explicit source-to-output map for comparison. Reader sorting may differ from archive order. Confirm the intended sequence separately. Duplicate images can be intentional. A clean result cannot establish that pages were translated, that content matches filenames or that every archive entry was checked. Hidden files and unrecognized extensions are skipped. Oversized images are flagged for review.
