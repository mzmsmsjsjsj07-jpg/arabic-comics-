# Classic Turbo integration

For new work use [fast batches](fast.md). Keep the following protocol for existing integrations. The checkpoint format is shared.

Use the current agent for translation. The script is a local scheduler and cache. It never calls DeepSeek, requests API keys or changes quotas. Run only the stages needed. Keep a single writer and the same manifest path through resume. Preserve original files and approved work.

## Prepare once

- Read the existing checkpoint. Reuse the current project's verified OCR, masks and Arabic. Do not OCR a whole book again. Map existing records into a UTF-8 book.json in the project root using the batch format in checks.md. Resolve image paths under that root. Keep each page ID unique across chapters, for example c02-p001. Put chapter on each page, using the same ID for all its pages. Include a one-line scene summary only when useful.
- Preserve the source inventory and order. Each region needs a stable id and src. Preserve existing ar and leave it empty only for work to do. Map speakers, addressees, turns and relevant context. Record intentional keeps and unresolved OCR as described in checks.md. Only verified source inventory can establish coverage. If the project lacks records, build them in source order with the existing extractor and visual checks. Extend the same file as chapters become available. Never ask the user to write the manifest.
- Put cast, glossary and style at book level. Use revision to invalidate saved translations after a global meaning change, engine_revision after changing the local OCR or QA environment. Update scene or region context when surrounding dialogue changes meaning. Existing nonempty ar is authoritative. Do not edit the user's accepted pages to force a retry.
- For raw CBZ files use book.md. For an existing project, reuse its own pipeline. Never put the cache into a reader archive.

## Fast translation loop

Use the project root. On Windows use py -3 in place of python where appropriate.

~~~sh
python .opencode/skills/arabic-comic-qa/scripts/turbo.py next book.json
python .opencode/skills/arabic-comic-qa/scripts/turbo.py save book.json --reply reply.json --keep-valid
python .opencode/skills/arabic-comic-qa/scripts/turbo.py export book.json
~~~

Repeat next and save until remaining is zero, then export once. Next returns at most ten contiguous pending pages in one chapter with IDs, relevant names and glossary, and two preceding turns. For dense chapters set --batch 3 on both next and save. Maintain continuity across a batch, but handle gaps using already accepted neighbors. Never attach whole images when text is sufficient. Read uncertain crops only as needed.

Translate the returned text in scene order and write a compact reply using the actual batch token and IDs. Example

~~~json
{"batch":"replace-with-returned-token","pages":{"c02-p001":{"b01":"انتظر!","b02":"سأعود حالًا."}}}
~~~

For each submitted page include every requested ID. You may save one page or the complete batch. Call next again after every save. Do not reuse stale tokens. Save before context compression. The script stores responses per region using atomic local writes. Unsaved model output cannot be recovered. Export writes a separate draft JSON with a content-specific filename. Use it for the renderer. Keep using the original manifest path for next and save.

## Parallel stages

~~~sh
python .opencode/skills/arabic-comic-qa/scripts/turbo.py ocr book.json --workers 4
python .opencode/skills/arabic-comic-qa/scripts/turbo.py letter book.json --workers 4
python .opencode/skills/arabic-comic-qa/scripts/turbo.py qa book.json --workers 4
python .opencode/skills/arabic-comic-qa/scripts/turbo.py scan book.json --workers 4
~~~

- ocr runs source_check.py logic against each original and its existing anchors. Use for uncertain English extraction. It caches reports, never substitutes unverified words for src. Review source flags before translation.
- letter uses letter.py for independent transparent lettering layers. Supply the planning fields from panels.md and proofs.md including fonts and canvas. Page canvas can override book canvas. Consume only layers.json from a completed invocation and use sibling JSON render logs. This step does not clean or composite pages. Keep the project's cleaning and compositing workflow. Reuse verified masks only while their source pixels, geometry and settings match.
- qa runs the current checks per page. Use mode pages and actual draw logs for visual checks. Keep a separate full-book check for overall archive order. scan checks each output image for blank candidates. When original is available, scan uses paired comparison. Avoid repeating an identical scan already performed by QA. Still check the actual final archive.
- Each finished page is recorded in .comic-turbo beside the manifest. Identical inputs reuse completed results including review flags. Files in failed are not accepted. A stale file in the cache is never approval. After a crash rerun the same command. Use --refresh to bypass local stage caches. To avoid duplicate work wait for the current run to finish or stop before restarting. Keep cached dialogue private.
- Exit 0 means the command completed without findings. Exit 1 holds affected pages for review. Exit 2 indicates an input error. Do not repeat unchanged commands in a loop. Inspect the listed report paths and fix the earliest issue. Review failures, uncertain or dense scenes, changed settings and a representative successful page from each chapter. Preserve stricter user requests for complete visual review.
- On high memory use or slow disks reduce workers to 2 or 1. Never spawn simultaneous model requests to simulate local parallelism. Report completed pages, cache hits, remaining pages, failures and review IDs. stderr shows measured stage throughput and approximate ETA, not the time DeepSeek needs. Track model time separately. Never promise a speedup from worker count.

Batch size also uses batch_chars (default 7500 estimated UTF-8 payload bytes before shared context). A single dense page remains intact. Translation replies reject duplicate JSON keys. Status, cached approvals and the book commands apply to projects created by book.py. Do not discard old work. For migration, export an existing 2.7 draft with the old scripts and preserve known-good ar fields before updating, since some turn-sensitive keys changed.

## Mixed batches and context

Use --keep-valid with save for normal long runs. Default save without that option validates the entire submitted set before writing. With --keep-valid every complete submitted page is checked independently for IDs, input validity and dialogue agreement. Valid pages are checkpointed, and pages with validation errors appear under review with exit status 1. A stale batch token, an unknown page ID or malformed outer JSON invalidates the whole submission. Use next again after every save. Unexpected interruptions can leave individual region checkpoints. Remaining pages are pending language work only. Check awaiting_inventory and unresolved even at zero. Unresolved review items prevent export. The following field supplies up to two next turns within the chapter, for context only. Do not translate or return them under another ID.

New books default to translation_scope page. A cast or glossary edit then invalidates only relevant translation pages based on assigned characters, source terms and context. Confirmed vocatives are retained during QA. If a change affects an implicit reference, update its scene or region context. Update revision when the change is global. Older projects retain their original book-wide scope. Keep the same scope when resuming to reuse old translations. Existing explicit ar values remain authoritative. Reissue next after upgrading, since in-flight tokens now bind following context as well.
