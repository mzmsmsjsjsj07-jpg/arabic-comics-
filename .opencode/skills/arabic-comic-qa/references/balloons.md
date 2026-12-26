# Prevent lost replies and merged balloons

## During extraction and translation

- Inspect the original before the cleaning pass. Freeze the page ID, each physical balloon's ID, inset rectangle, reading order and speaker (if known) in inventory. Keep small tails that intersect a larger neighbor. A narrow connector can join two phrases by one speaker. A separate tail toward another character can signal a reply. Trace both before assigning text. Preserve silent bubbles and purely decorative marks with evidence.
- Separate the source crop by balloon before OCR. Assign OCR runs by overlap with each interior, not the nearest speaker's face. Re-read tiny punctuation-only items and low-confidence crops. Flag one OCR run covering multiple interiors or one expected balloon without OCR. Keep unknown speech for review.
- Have the model return one exact ID and one translation per required balloon. Translate connected turns together, then separate by speaker and beat. Join the result back by stable ID. Reject dropped IDs, unexpected IDs or two items mapped onto one balloon. Never zip a filtered OCR list against a positional list of boxes.
- Example of a possible error — «رحل! رحل؟» appears in a single bubble and a neighboring reply is blank. If the source shows A saying “Gone!” and B answering “Gone?”, put «رحل!» in A and «رحل؟» in B. Keep a deliberate echo by one speaker when supported by the original. Confirm whether “gone” means left, disappeared or died from context. Never insert a guessed line based on this example.
- Log the actual logical text sent to the renderer per ID as drawn, before shaping and after wrapping. Keep line breaks or replace them with spaces. Do not copy ar into drawn without observing the call. Avoid cross-balloon fallbacks. If a region fails, keep or restore its original pixels on the working copy and mark it pending. Rebuild just the affected layers from the preserved original.

## Scan a screenshot or a final page

From the OpenCode project root run

~~~sh
python .opencode/skills/arabic-comic-qa/scripts/balloons.py "review/page.png"
~~~

The scan uses Pillow, NumPy and SciPy. It looks for light, enclosed, mostly empty areas and returns candidate page rectangles even without OCR or a translation log. Review every candidate before approving. It can flag white artwork and miss small, touching, transparent, textured or colored balloons. For a small panel, supply its crop and track the coordinate offset. Never auto-fill candidate regions.

For specific interiors, use Pillow with an independent UTF-8 JSON map of IDs to original inset boxes, for example {"a":[30,50,160,110],"b":[55,125,137,170]}. Keep borders and nearby text outside these boxes. Coordinates are [left, top, right, bottom] with exclusive right and bottom.

~~~sh
python .opencode/skills/arabic-comic-qa/scripts/balloons.py "review/page.png" --boxes "review/boxes.json"
~~~

Add --scan to run both. With the same-size clean-only image, add --cleaned "review/clean.png" to measure actual changes from the pre-lettering layer. Use matched, lossless images with no extra changes. Otherwise the test measures contrast against the median gray level. A blank finding means inspect that region. Contrast alone cannot identify Arabic, the correct speaker or a correct line. Check dark-on-light and reversed lettering visually. Confirm suspicious geometry on the full-resolution page.

## Integrate with batch checks

Use the same qa.py command as in checks.md and mode pages. Under inventory add anchors keyed by stable region ID. The box is an independent safe interior in the source where lettering may go. Each box should contain the full expected line area. Set required to false only for verified intentional exceptions. Supply rendered line bounds in absolute page pixels and drawn from the real renderer. Keep the mapping fixed even when a translation is skipped.

~~~json
{
  "mode":"pages",
  "inventory":[{"id":"021","regions":["a","b"],"anchors":{
    "a":{"kind":"bubble","shape":"inscribed","box":[30,50,160,110],"speaker":"A"},
    "b":{"kind":"bubble","shape":"inscribed","box":[55,125,137,170],"speaker":"B"}
  }}],
  "pages":[{"id":"021","original":"src/021.png","cleaned":"clean/021.png","output":"ar/021.png","mask":"masks/021.png",
    "regions":[
      {"id":"a","speaker":"A","src":"Gone!","ar":"رحل!","drawn":"رحل!","safe":[30,50,160,110],"lines":[[60,65,126,97]]},
      {"id":"b","speaker":"B","src":"Gone?","ar":"رحل؟","drawn":"رحل؟","safe":[55,125,137,170],"lines":[[67,130,125,162]]}
    ]
  }]
}
~~~

Omit cleaned if unavailable. The independent light-area scan runs by default. If NumPy or SciPy is missing, the script flags manual review and still checks supplied boxes with Pillow. Exit 0 indicates no findings, 1 blocks auto-acceptance for inspection and 2 indicates bad input or invocation. Check the saved output again after export. Without the source, report a suspected omission and the location only. Never certify an exact correction from an empty result alone.

## Partial lettering

As of 3.2 scan_book.py and paired.py also suggest interrupted lines just above a large paper-white or yellow gap. Paired scans require evidence of disappearing dark pixels from the corresponding source area. Use --empty-only to request the narrower empty-shape scan. Always report its reduced scope. Reinspect the coordinates rather than erasing or adding lettering automatically. With the book workflow use the stronger per-pixel test from the actual saved proof described in [recovery](recovery.md). It can detect damage even when most of a line is still visible.
