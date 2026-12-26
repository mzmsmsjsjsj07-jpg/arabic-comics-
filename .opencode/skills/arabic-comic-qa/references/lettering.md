# Arabic lettering and artwork

## Isolate the first faulty stage

| Symptom | Compare | Smallest repair |
| --- | --- | --- |
| Empty or half-translated bubble | Source crop, OCR polygons, IDs, translation, final layer | Recover missed text, split merged IDs or restore the missing layer. Keep the tail with its speaker. |
| Repeated line | OCR overlap, region ID, cached text and layer list | Remove the duplicated detection or render pass. Keep deliberate repeated speech. |
| Black or white rectangle | Clean-only image, alpha, mask and composite | Restore from the original and regenerate only the glyph mask. Check inverted masks and alpha. |
| Dots clipped or lines collide | Actual glyph bounds, baseline, stroke and line gap | Rewrap and measure the marked line. Reserve space above and below for Arabic marks. |
| Arabic disconnected or reversed | Stored Unicode, font coverage, shaping and bidi stages | Supply logical Unicode to one shaping engine. Remove manual reversal or a second shaping pass. |
| Remaining English or a halo | Source glyph mask vs. clean-only crop at 200% | Include only verified antialias fringes. Avoid widening into the outline or background. |

For unboxed dialogue, captions, titles and sound effects drawn directly over art, follow [artwork safeguards](artwork.md) before changing pixels.

## Before touching the art

- Work on a copy. Keep the original, cleaned layer, Arabic layer and permitted edit mask separate. Associate them with stable IDs and the same full-resolution coordinates. Map any resized OCR crops back to the original. Never erase before confirming a usable translation and fit.
- Trace the actual interior. Exclude tails, shared borders, nearby faces and line art. Reserve breathing room based on the source. For an oval or irregular bubble, use per-row interior spans from an inset mask or an inscribed safe rectangle. A detector's outer box includes unsafe corners.
- Remove original letters using a tight glyph mask within the allowed area. Sample a matching local color only on genuinely flat interiors. Preserve gradients, halftones, texture and strokes. Avoid blanket fills, blur and uniform rectangles. On risky lettering over artwork, retain the source and log the proposed translation separately.
- Match font weight, emphasis, contrast and scale to neighboring dialogue. Use a font that actually covers Arabic, marks, numerals and the needed Latin characters. Center dialogue when the source is centered. Use right-aligned RTL for prose captions when suitable. Keep source panel order.

Use [page layout](layout.md) for curved balloons, long dialogue and nearby text. Use the single-rectangle helper below only for a verified inscribed safe box.

## Optional measurement helper

Prefer measuring with the production renderer. For Pillow with RAQM available, use scripts/fit.py for one centered paragraph in a safe rectangle. It returns a proposed wrap and measured coordinates without rendering a page. Use a trusted local font. Create a UTF-8 request such as

~~~json
{"text":"ميرا، لا تفتحي البوابة الشرقية!","font_file":"fonts/Arabic.ttf","width":310,"height":148,"minimum":20,"maximum":32,"pad":6,"gap":4,"stroke":0}
~~~

Run from the project root with the actual request path.

~~~sh
python .opencode/skills/arabic-comic-qa/scripts/fit.py review/fit.json
~~~

Resolve the font relative to the request or use an absolute path. Use forward slashes in Windows JSON paths. All sizes are pixels. Match the project's readable minimum and neighboring maximum. Keep names or quantities together with a nonbreaking space where needed. The helper prioritizes size, then fewer lines and balanced widths. Try a smaller maximum within the readable range if the first wrap breaks a phrase. Never truncate or shrink below the approved floor.

Use the returned lines top to bottom. Origins use left baseline anchor ls, RTL direction and ar language with the same font and stroke. Boxes are relative to the request rectangle. Add its top-left offset for page coordinates. A different renderer, font fallback or added effects require fresh measurement. If no fit is found, tighten the Arabic with the same meaning and retry. Flag persistent failures. Do not install dependencies or substitute a non-shaping renderer just to get a result.

## Inspect the result

Check the Arabic ink including stroke against the inset mask. Check neighboring layers for collisions. Compare the original, clean-only and final crops at native resolution and at phone reading size. Inspect dots, marks, ellipses, mixed numbers like 12:30 and Latin codes such as A-17. Check tails, borders, halos and leftover source fragments. Review the full page for flow and font consistency. Compare lossless working copies before final compression, then reopen the delivered file.
