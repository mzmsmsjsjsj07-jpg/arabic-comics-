# From OCR to a checked page

Use book.py for a source CBZ. Keep the project outside the skill. These commands assume an initialized project and the scripts directory in $S.

~~~powershell
py -3 "$S/book.py" extract work --pages 1-5
py -3 "$S/book.py" draft work draft-001.json --pages 1-5
~~~

Draft reads existing OCR and writes a fresh JSON file. It leaves the book untouched. Its items are unverified, ordered by geometry only and marked review. Never just flip the flags. Compare against each source image. Remove drawing fragments, repair text, add missing bubbles and signs, split connected lobes and specify real panel rectangles, IDs, speaking turns and reading order. Replace UNASSIGNED. For translated items set action to translate, remove the temporary reason, and set the correct kind. Use a reason for justified keeps. A confirmed silent page needs pass_reason. Set verified true only after this independent inventory. See assets/trace-map.json for a synthetic example with no OCR dependency.

For a genuine flat light balloon, thought or caption set flat true and shape trace. For new flat entries map also supplies trace if shape is absent. The box is a native-pixel hint enclosing all old letters and a little paper around them, inside the correct panel. Do not include adjacent text. A light seed inside that hint can select the intended surface. Otherwise the builder looks for an unambiguous light component. Keep enough space to fit the Arabic. Do not supply source_box or source_shape for trace. The build calculates both and records the exact writable runs in the proof snapshot. Polygon and ellipse shapes remain available for verified manual insets.

Give connected replies separate IDs. If all traced items sharing a surface have separate hints and disjoint combined source and target bounds, the engine infers their clips. Otherwise supply a separate non-overlapping lobe rectangle for every item. Confirm tails and speakers. Keep the seed inside both box and lobe. The lobe should include the entire assigned reply and clear space around it. Audit dark components in the gap. A narrow connection is a warning to inspect, never a reason to merge or delete. A merged source segment that cannot be separated reliably must stay under review.

For lettering on a face, clothing, a sign or any textured area do not use flat or trace. Supply kind art, zone enclosing box, and project-relative art_clean, art_ink and protected files on the page map, as described in artwork.md. The documented smooth option can replace art_clean on a simple surface. Without safe evidence the page stays on hold. Do not fill the source rectangle or blur it.

~~~powershell
py -3 "$S/book.py" map work checked-001.json
py -3 "$S/book.py" preflight work --pages 1-5
py -3 "$S/fast.py" work/book.json
py -3 "$S/fast.py" work/book.json --reply reply.json
py -3 "$S/book.py" build work --pages 1-5
~~~

Fast mode checks individual lines and returns the next task directly. See [fast batches](fast.md) for the reply schema. Check the cited ID and role before retrying. For a genuine alarm fix the Arabic. For an uncertain reading check speaker, addressee, quotation and pronoun context. The checker is heuristic. It cannot infer identities from the drawing. A corrected explicit ar in the project supersedes cached text.

Build compares available source OCR against the mapped source areas. An uncovered word with at least two adjacent Latin letters and confidence of at least 85 triggers unmapped_ocr_word. On a real miss add the missing source ID, geometry, transcript and translation. For confirmed false recognition after inspecting the exact crop, store its reference and a specific reason in the inventory row's ocr_notes object. Never dismiss real text with a note. The receipt binds the OCR file when present. A missing OCR file means visual inventory alone is used. Do not delete evidence to clear findings.

Look for review.json in proofs/ID, correct the project records and rebuild just that page. For a clipped word extend only the relevant hint inside its panel. For an open surface, uncertain colour, or a failed fit, inspect source and use a verified polygon, original mask or shorter faithful Arabic. Do not weaken thresholds. Compare page, clean layer and draw log before approval. Follow book.md for approve, status and pack. Rebuilding an earlier project with version 3.4 requires renewed visual approval. Never edit source-index.json or reuse old tokens.


## Local recovery

Only confirmed flat items are eligible. A second pass can retry an open edge, a nearby mark, a colour fringe or a clipped character. It measures the paper around the seed, checks enclosed strokes, and keeps non-text edges out of cleanup. For a surface leaking to the page margin the search can be local. Inspect the full panel for additional replies, including outside that field. An isolated successful trace does not certify coverage of a page.

Read the inspect object in preflight and draw.json. Each entry names an inventory ID. Check local_retry against the original, look_beyond_field_for_replies against the entire panel, and check_speaker_and_division against the two tails and reading order. Do not copy recovery, auto_lobe or traced fields from a proof back into the manifest.

For a false unassigned-ink alert, inspect the source at native scale. If it is punctuation, include it in its own source bounds. For a second speaker add a new ID. For confirmed non-text artwork only, supply a binary full-resolution protected mask and document exactly which features you inspected in the page field protection_reason. White pixels mark features to preserve. Those pixels may explain unassigned ink and cannot be changed by erasure or Arabic lettering. This never overrides missing OCR, translation or speaker checks. Never mask a whole area to hide unresolved text. Compare the protected detail on the saved output against the original.
