# Fit long dialogue on a crowded page

## Assign the words first

- Inspect the source and retain each balloon, sign, monitor, newspaper headline and separate reply as its own ID. Follow the original tail and speaker, including when the translated page has already spilled across a border. A screen or newspaper close to the balloon must keep its own position.
- Use the untouched page for the shape. Trace an interior polygon around the body of the balloon. Exclude the tail, gaps and frame lines. Use an ellipse only when it lies inside the actual shape. A rectangular OCR box around text is insufficient. If a new fit risks merging turns, resolve the source split before rendering anything.
- Work at native resolution. Keep the Arabic in logical order. Check the actual font, stroke, punctuation and baseline. Measure full lines with shaping enabled. Reserve white outlines and effects inside their own surface. When text spills onto a neighboring illustration, reflow it inside the designated region.

## Run a page preflight

Use Python, NumPy, Pillow with RAQM and an existing Arabic-capable font. Adjust the example below to the source. Set the readable size range from nearby successful lettering at the same scale. Units are pixels. Run in the OpenCode project root.

~~~sh
python .opencode/skills/arabic-comic-qa/scripts/layout.py review/layout.json
~~~

~~~json
{
  "font_file":"fonts/Arabic.ttf",
  "reserved":[[530,140,560,267]],
  "items":[
    {"id":"dialogue","text":"أتدري كم طفلًا سيصاب وهو يحاول تقليد هذه الحركات المذهلة؟",
     "box":[80,60,500,330],"shape":[[80,175],[115,105],[220,60],[355,70],[470,120],[500,190],[463,275],[285,330],[132,285]],
     "pad":10,"minimum":22,"maximum":34,"gap":4,"stroke":1},
    {"id":"headline","box":[380,280,620,425],"shape":"inscribed",
     "fixed":[[394,290,580,328],[400,337,571,379]]}
  ]
}
~~~

- All coordinates are **absolute page pixels**, including polygon vertices and returned baseline origins. Never add the crop offset twice. Use [left, top, right, bottom] with exclusive right and bottom for rectangles. Each ID occurs once. Resolve the font relative to the JSON file or with an absolute path. Override font_file on a specific item when needed.
- shape accepts a simple polygon as ordered vertices, the string ellipse for an oval inside box, or inscribed for a verified fully usable rectangle. Set pad to a positive inner clearance for shape boundaries. For a pre-inset box avoid counting the same margin twice. Supply exclude as a list of forbidden rectangles specific to one item when needed.
- reserved holds protected page areas such as existing text that will not be drawn in this pass. Do not duplicate these as fixed. A fixed item has observed line rectangles including stroke. It remains in place. Use all fixed items to audit an existing layout without loading a font. This checks supplied geometry only.
- The planner considers fixed items first and fits the other items in the order supplied. Place tight or important regions first. Preserve source reading order in the actual manifest regardless of planning order. For each size it considers multiple line counts, vertical positions and word breaks. It only uses spans clear throughout a line band and avoids crossing existing text. A conservative failure does not prove a fit impossible.
- Exit 0 gives a proposal. Exit 1 signals outside_shape, collision or no_safe_fit. Exit 2 means check input or dependencies. Never publish partial proposals when fits is false. Try a different wrapping, revise a verbose phrase, or adjust within the approved size range. For example «هل يمكنك أن تتخيل عدد الأطفال الذين…» may become «أتتخيل كم طفلًا…» if tone and meaning hold. Never merge an independent question to save space.
- Use planned lines top to bottom with the specified RTL, Arabic language, font size, baseline anchor ls and stroke. Measure again if the production renderer differs. Review possible awkward breaks around pronouns and short particles.

## Verify the actual render

Copy each approved source box, shape, pad and optional exclude into its inventory anchor in the QA manifest. Copy reserved to the matching page. Supply actual post-render bounding rectangles as lines, the surface bounding rectangle as safe and the observed text per ID as drawn. Never pass planned boxes off as measured output. Run scripts/qa.py in pages mode. The checker re-evaluates the shape, every line pair and protected rectangles. With a matching clean-only page it also counts changed pixels outside the union of all reported lines, including strokes the log missed. Use lossless copies without scaling or recompression. Review the full page at phone size. If the checks fail, return to the original, rerender the affected IDs only and recheck the whole page.
