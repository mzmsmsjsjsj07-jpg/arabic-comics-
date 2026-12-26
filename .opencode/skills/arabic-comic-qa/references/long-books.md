# Long books and interrupted sessions

Use the same project and fast.py for every batch. At 100 manifest pages the scheduler starts a local SQLite journal automatically. Do not create separate projects per batch, delete the cache, supply a whole book to the model or keep the only copy of translations in chat. Keep page IDs, chapter labels and source-index.json stable. Never fabricate pages or combine unrelated chapters. For a new book follow [initialization](book.md) once.

## Resume after a break

~~~powershell
$S = ".opencode/skills/arabic-comic-qa/scripts"
py -3 "$S/fast.py" work/book.json --status
py -3 "$S/fast.py" work/book.json
~~~

- Read current_pages, total_pages, text_pages_saved, text_saved, pending_text, held and inventory_left. text_pages_saved counts inventoried pages with at least one translation, all assigned translations present and no open review item. This excludes silent pages and does not imply visual approval. Use book.py coverage for actual proofs and approvals.
- The compact status lists up to five pages with held items. --status also writes a local progress.json snapshot with the complete held list, pending_ids and awaiting_inventory. Refresh the snapshot before using it. Do not load a thousand-page report into chat. Read the relevant entries locally.
- Translate the offered task with the current OpenCode model. Follow [the reply protocol](fast.md). Submit one checked reply before starting the next. The next task comes in the response. After a disconnect fetch the current task again. Compare the batch token before submitting any unsent file. If the token changed, never transfer old slot numbers to another task. Already committed work stays on disk.
- If stage is review and inventory_left is positive, continue with book.py prepare on the next unmapped group. Compare the original images, map, preflight and return to fast.py. A held item does not block eligible later work. Resolve blocked items before release. Only use --retry-held after correcting the cause. Never let the end of a model response stand in for the end of a book.
- Use batches of 5–10 mapped pages for build and visual inspection. Build and review completed groups regularly. At text_done, finish pending image work and inspect book.py coverage. For a long issue read only the targeted chapter or a few unresolved entries at a time. Continue until every page is accounted for. Only a successful pack and verify with --complete establishes full release under the existing checks.
- Before a context reset report the project path, last completed stage, next page IDs and any blocker. In a new session start from status. Do not promise that a closed OpenCode process, an expired quota or an unavailable model can keep translating.

## Storage and recovery

Keep the entire project folder together, including .comic-turbo/book.json/longbook.sqlite3 and the earlier translations folder. Do not edit the database or copy it mid-write. Back up the project when idle. Each submitted batch commits accepted text, held rows and controller state together. The scheduler reads only the active range and nearby context from the indexed pages. It checks the manifest fingerprint on every call. Initial indexing, edits and full-book QA can still require the whole manifest. A change to the source, assigned role, chapter or other translation inputs may require translation again. Older checkpoints are read with their original keys.

If a legacy checkpoint was restored externally, run fast.py work/book.json --reindex once. This rebuilds the queue using available translations. It cannot recover missing original files, deleted translations or a corrupt database. For a damaged journal keep a copy and use the last intact backup. No material is sent to a remote service by these scripts.

## Optional local adapter

A host with its own authorized model bridge can launch fast.py work/book.json --stream. The first stdout line is the current JSON object. While stage is translate, write exactly one UTF-8 JSON reply object per line, flush, then read the next line. Do not pipeline requests or supply Markdown. The lock is released between replies. Exiting at EOF with work pending returns code 1. Code 0 means text_done. Code 1 also covers review, and code 2 indicates invalid input. The default OpenCode file workflow does not require this adapter. No API key, daemon or model is included.

## Groups of visually reviewed proofs

After checking the actual images, a reviewer can record an object mapping each reviewed page ID to the exact token from its current proof. Only submit reviewed IDs. Do not generate this object by gathering receipts blindly. Run book.py approve-set work reviewed.json. The command writes the group once after validating every supplied receipt. An invalid token rejects the group. Single-page approve remains available.

For an offline endurance check run endurance.py in the scripts directory. It creates its own temporary 1,000-page text inventory and intentionally terminates a test child during its transaction. It never uses a reader project.
