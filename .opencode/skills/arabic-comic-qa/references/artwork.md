# Lettering directly on the drawing

## Work from the untouched page

1. Determine the surface from the source. A light patch over a face, sky or hair is not automatically a balloon. Classify free lettering, effects and unboxed narration as art. Keep an existing caption box only if it is in the original. Do not add a new bubble, rectangle, frosted backing or blur to disguise removal.
2. Mark the old glyphs including their real outline, shadow and antialias fringe. Exclude interior counters where art remains visible, gaps between letters and punctuation, hatching, panel borders, eyes, hair and other features. Use separate connected strokes or a verified source text layer. An OCR rectangle is only a search area. Never turn its full extent into the erase mask.
3. Fit Arabic before erasing. Keep visual emphasis close to the source. Example — for a startled “WHAT…” try «ماذا…» with a real ellipsis, the source angle and a similar footprint. Check the meaning first. Do not replace an interruption with a question. Use the original foreground treatment or a narrow contrasting stroke around individual letters when needed. Avoid a glow, a thick halo or a shadow spanning the entire word. Keep dots and marks legible at phone size.
4. Restore only exposed old strokes. Prefer a clean source layer. On plain gradients interpolate within each small glyph hole from matching local colors. On repeating texture match grain or halftone phase from the same surface. Do not sample across contours. Preserve crossing ink lines using a clean source or verified continuation. Stop on ambiguous faces, anatomy, fine linework or missing artwork. Do not invent hidden facial details.
5. Have the existing renderer composite at native resolution on a separate transparent layer. Keep context for sampling but copy back only approved glyph pixels. Preserve all drawing outside the authorized masks exactly. Never paste a resized crop back over the panel. Do not use a general smoothing pass or a full-area inpaint.
6. Compare original, clean-only and rendered versions side by side at 100% and 200%, then review the full page. Check edges, streaks, lost texture, posterized blocks, residual letters, visible seams and scale. Inspect the protected features before accepting. Check the exported page again at reading size. Keep the source region unchanged and the proposed Arabic in the review log if the result is unsafe.

## Connect the renderer to qa.py

Use the pages workflow in checks.md. Record kind on source anchors. Free lettering uses art. The aliases unboxed, free_text, on_art, sfx, sign, title and logo also request these checks. Use on_art set to true to retain an existing semantic kind. Set box to a verified placement rectangle for Arabic. Set zone to a larger, non-overlapping region containing all original strokes, all new lettering and a margin of surrounding artwork. Keep both in full-page pixels. For overlapping effects audit each layer separately before composing the page.

Example of a complete manifest for one region

~~~json
{
  "mode":"pages",
  "inventory":[{"id":"037","regions":["t1"],"anchors":{
    "t1":{"kind":"art","box":[125,90,345,184],"zone":[95,65,375,210]}
  }}],
  "pages":[{"id":"037","original":"src/037.png","cleaned":"clean/037.png","output":"ar/037.png",
    "mask":"allowed/037.png","source_ink":"old/037.png","target_ink":"new/037.png","protected":"protect/037.png",
    "regions":[{"id":"t1","src":"WHAT…","ar":"ماذا…","drawn":"ماذا…",
      "safe":[125,90,345,184],"lines":[[155,107,309,166]]}]
  }]
}
~~~

Use matching, lossless, unscaled working copies. All masks are full-resolution grayscale PNGs, white 255 for membership, black 0 elsewhere. Export support from the real native alpha channel wherever opacity is nonzero. Never derive allowed masks from a post-edit diff. Never widen them to make the test pass.

- source_ink marks the verified original glyphs being removed.
- target_ink marks only intended Arabic strokes and their approved outline. Exclude any background layer.
- protected marks artwork that must stay intact across both stages. White means protected here. Mark genuine features that surround or intersect the text. If none exists, supply a black mask and review the warning.
- mask marks the union of all approved page edits including other balloons. Keep protected pixels out of this mask.

Run from the project root with Python, Pillow and NumPy. SciPy enables the independent balloon scan.

~~~sh
python .opencode/skills/arabic-comic-qa/scripts/qa.py review/batch.json
~~~

Check for art_layers/ID in checked. Review all findings. Missing evidence cannot certify the page. A nonzero exit holds automatic acceptance. Correct the affected stage and rerun before promoting the candidate. A changed pixel outside its stage mask is an error even if a later layer hides it. The checker also flags dense rectangular masks, shifted lettering, protected-pixel changes and loss of strong edges outside source strokes. Short solid glyphs may trigger density warnings. Verify mask quality manually. Pixel checks cannot prove that invented detail under removed letters is correct.

## When only a screenshot exists

Select two nearby comparable patches of drawing, excluding lettering, borders and solid backgrounds. Use the suspected patch as area and the comparison patch as reference. Substitute actual pixel coordinates.

~~~sh
python .opencode/skills/arabic-comic-qa/scripts/artguard.py "photo.jpg" --area 80 150 240 200 --reference 80 205 240 255
~~~

This diagnostic compares strong local luminance edges. It always returns review status and exit 1 on a valid photo because it lacks the original. Different natural textures, camera focus, moiré and compression can affect this comparison. Do not count it as proof of damage, automatic detection across a book or restoration. Use the original page and intermediate layers for a reliable comparison.

## Checked book rendering in 3.2

Use a verified full-resolution art_clean file whenever available. On a confirmed simple background only, the page map can instead contain "art_repair":"smooth". Include art_ink and protected in both cases. This option applies to all direct lettering on that page. It fits a local color plane to a narrow ring around confirmed old strokes. It changes only their masked pixels. It rejects oversized patches, insufficient contrast, nearby protected features and texture in the sampling ring. It cannot infer hidden detail or verify that a hand-supplied mask identifies text. Use a separately prepared clean source for a face, complex drawing, mixed surfaces, halftones or a failed check. Do not relax a threshold or fabricate masks.

For direct lettering only, set ink_color on the item to black (default), white or auto. The book renderer evaluates the light and dark alternatives on the thick strokes of the Arabic shape. Inspect print_colors in the proof manifest and check for poor local contrast on every line. The independent letter.py and turbo.py letter commands supply black transparent lettering for external compositors. This automatic color choice requires the clean baseline during book.py build.

## Title and logo colour

For a verified art anchor set ink_color to source to sample the dominant original stroke colour inside that zone, or set a reviewed #RRGGBB value. Supply a matching Arabic font_file, stroke width and bounds. The saved proof records the resolved colour and rechecks contrast. Complex outlines, multiple fills and logos integrated into figures still need reviewed layers. Smooth cleanup retries independent stroke clusters once when a single background fit fails. It cannot reconstruct covered illustration details.
