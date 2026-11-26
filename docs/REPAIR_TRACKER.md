# CR ComicBot — ordered repair tracker

Baseline: 0.9.8, successful CI run 45656376887 (Kotlin unit tests, release packaging, signature checks). This is not evidence of successful on-device translation. Do not treat old manual debug builds as current releases.

| ID | Priority | Work | Status | Acceptance gate |
|---|---|---|---|---|
| CR-01 | P0 | Build/download dependencies | CI verified | Full current workflow succeeds |
| CR-02 | P0 | Persistent signing | Blocked on secret provisioning | Same certificate fingerprint on successive builds; upgrade install succeeds without data loss |
| CR-03 | P0 | PaddleOCR inference | Synthetic CPU gate passed 6/6 (run 45659114375); Android gate added, pending | Detector sees each synthetic line, recognizer reads baseline text; then measure real-page recall |
| CR-04 | P0 | Baberu Android inference | Python smoke passed; direct Android inference test added, pending | Actual Kotlin ONNX runs on device without fallback, with expected transcription |
| CR-05 | P0 | Speech-balloon segmentation | 0.9.9: OCR-backed large balloon policy; 9 local policy assertions passed; CI and real-page tests pending | Annotated balloon coverage and no overlap with adjacent panels |
| CR-06 | P0 | Ink removal | 0.9.10 bounded glyph cleanup; 10 local Kotlin assertions passed; CI/device tests pending | No changed pixels outside approved mask; no missed original letters |
| CR-07 | P1 | Full-dialogue translation | Partial | All known lines accounted for; translation preserves meaning and negation |
| CR-08 | P1 | Arabic RTL and typography | Partial | Fits balloon, readable, no overflow; visual review |
| CR-09 | P1 | RAM and model lifecycle | Partial | Repeated pages with measured peak memory, no OOM, no leaked sessions |
| CR-10 | P1 | Translation speed | Untested | Record cold/warm seconds per page and device details |
| CR-11 | P1 | Background task reliability | Partial | Cancel/resume, foreground notifications, precise page failure reasons |
| CR-12 | P2 | Reader responsiveness | Partial | Page swipe/zoom, cache eviction, CBZ ordering and resume |
| CR-13 | P0 | Issue 11 regression | Blocked on original fixtures | Annotated original pages 3, 4, 19, 22; compare against previous good output; no regressions |
| CR-14 | P0 | Android install and end-to-end offline test | Emulator offline tests added; physical-device upgrade pending | Install/update, airplane mode OCR/translation/rendering, launch and read |

Order: stabilize packaging (01–02), prove engines (03–04), verify geometry and rendering (05–06), improve translation/typesetting (07–08), profile/runtime/reader (09–12), run real fixture and device gates (13–14). Real-page fixtures and end-to-end tests inform all stages, not just the last stage.

## Release rules
- Track each fix against a test; distinguish authored, CI verified, and device verified.
- A build using an ephemeral certificate is a test APK, never an upgrade-ready stable release.
- Stable builds need a PKCS12 key alias cr-release, provisioned via GitHub Actions secrets CR_SIGNING_KEYSTORE_B64 and CR_SIGNING_PASSWORD. Store the key securely outside Git. Do not expose signing secrets in source, artifacts or logs. Previously generated ephemeral keys cannot be recovered from the APK.
- Record APK SHA-256, signing certificate fingerprint, dependency/model versions and actual quality results.
- Do not claim real comic-page accuracy from synthetic or JVM tests.

## 0.9.10 validation update
CI 45666005259: unit tests, APK assembly and signature checks passed. Emulator test timed out before any test result; device verification remains open. Emulator now uses bounded ADB commands, explicit boot diagnostics and manual workflow dispatch to avoid blocking normal builds. No translation-engine changes in this step.

## 0.9.11 balloon ownership
Replaces single-center-pixel rejection with 20/25 central mask samples, at least 47/81 overall samples, 72% bounding overlap and an ambiguity margin. Rendering retains the existing safe-mask checks. Seven unit assertions added, not yet executed. No change to colored/open balloon support.

## 0.9.12 colored balloons
Adds light saturated backgrounds, seed-relative color boundaries, uniform-background verification and relative text contrast. Six color-policy assertions added; CI and real page validation pending. Dark/reversed and open balloons remain unsupported. Heuristic, not a learned segmentation model.

## 0.9.13 dark balloons
Separate dark components, require OCR evidence rather than blind crop proposals, reverse glyph contrast and use white Arabic text on dark backgrounds. Six unit assertions added; full image and Android OCR recall remain unverified. Open balloons remain unsupported.

## 0.9.14 small outline gaps
Adds virtual barriers for 1–3 pixel light gaps between supported dark segments at detector resolution. Preserves original bitmap and existing mask/OCR safety checks. Eight assertions added, pending CI. Wide openings, completely borderless captions and real-page recall remain unverified. Potential false splits must be checked on real pages.

## 0.9.15 clipped caption candidates
Accept bounded, dense rectangular flat-color regions touching exactly one page edge, with OCR evidence and existing uniformity/ownership/safe-rendering checks. No blind scanning for these regions. Six policy assertions added, execution pending. Text directly on artwork or with no distinguishable background remains unresolved; full-page real-image and Android tests are still needed.

## 0.9.16 mask audit
0.9.13–0.9.15 normal CI builds succeeded (45695935617, 45696590855, 45697493357). Audit of resolved 0.9.15 mask identified unrestricted hole filling. Limit filled enclosed holes to max(24, 8% of owned area) and retain margin around larger holes. Seven assertions executed successfully with local Kotlin on modified resolved source; integrated CI and real-page testing pending. Heuristic may reject oversized glyphs or dense connected text, and does not distinguish all small artwork from glyphs. No claim of complete segmentation.

## 0.9.17 translation completeness
0.9.16 normal CI passed (45698762553). Reject decoder outputs without EOS; retry only token-limit failures by splitting words in order. Remove silent input character truncation. Four regression tests added; execution pending. This prevents one silent truncation path, not all semantic omissions; real dialogue evaluation remains required.

## 0.9.18 context-preserving retry
0.9.17 CI passed (45700560788). Keep whole-dialogue inference as the first attempt. When token limits force a split, prefer balanced sentence or clause boundaries and avoid common abbreviation breaks. Four additional regression tests added, pending CI. This improves segmentation only; semantic translation quality is not yet measured, and the OPUS model remains unchanged.

## 0.9.19 Arabic typography
Uses system sans-serif-medium with Arabic locale, adaptive safe-rectangle inset, balanced line breaking, font padding and increased line spacing. Layout scoring favors balanced lines while retaining readable font size. Six policy assertions added, execution pending. No external font bundled; font appearance varies by Android device. Actual visual review and full page tests remain necessary.

## 0.9.20 translation performance
Bounded 128-entry in-memory LRU of exact input / complete successful output, on the existing single translation worker; clear on close. No OCR quality reductions, no cross-session persistent cache, no page-render cache invalidation because output is unchanged. Unit tests for repeat calls, eviction, case-sensitive inputs, and failures added; CI pending. Actual speedup depends on repeated dialogues and is not benchmarked.

## Memory-pressure recovery (0.9.20 maintenance)
On Baberu allocation or inference OOM, disable specialist for the current OCR instance; close loaded native sessions on inference OOM, preserve existing Paddle fallback. No measured RAM savings or device verification yet. Previous three builds still running when changed.

## OPUS memory maintenance (0.9.20)
Reuse encoder output tensor within its owning result scope, close SessionOptions, and release partially initialized sessions and tokenizer on initialization failure. Close all model handles even if one close throws. No model or decoding changes. Compilation, output equivalence and measured memory remain pending.

## Reader bitmap memory maintenance (0.9.20)
Adapt combined cache budget to JVM heap (one sixth, clamped to 8–96 MiB), discard outdated queued prefetch tasks, clear caches on memory-pressure callback and reader destruction. Do not manually recycle displayed bitmaps. Translation resolution unchanged. This budget covers cache entries only, not native model memory, displayed bitmaps or temporary decoding. CI and device memory profiling pending.

## Reader display responsiveness (0.9.20)
Move uncached translated PNG decoding to a dedicated serial executor, reuse cached bitmaps immediately, guard results with page/navigation token and reader lifetime, and avoid deleting an existing translation on temporary decode failure. No changes to translation output. CI and swipe/device latency testing pending.

## Background resume maintenance (0.9.20)
Distinguish stale persisted working status after process death from a live job; present paused and allow explicit restart. Preserve completed page PNGs and atomically replace PNG and completion-marker files using same-directory rename after sync; check cancellation before publishing a new page. Existing completed markers remain reusable. No automatic restart after force-stop. CI/device interruption testing pending.

## Integrated review — release candidate checklist
Verified routine CI: translation cache 45702431127, Baberu memory 45702556915, OPUS memory 45702813557, reader cache 45703023571. Reader display 45703736937 and background resume 45704021891 were in progress at initial review. Do not declare device readiness from these results.

Before accepting candidate:
- Verify the final APK's package/version, certificate, zip alignment and bundled assets from current commit.
- Install as a test build; isolated signing does not guarantee upgrade compatibility. Back up existing user data before any uninstall.
- In airplane mode, translate a two-balloon test and real Issue 11 pages 3, 4, 19, 22 (original fixtures needed). Count dialogue recall and unrendered balloons; compare source/Arabic images for artwork damage and text overflow.
- Test repeated swipes, original/Arabic toggles, cancel/resume and process restart; measure peak memory and elapsed time.
- Keep open: stable key provisioning, physical device test, real-page quality metrics, manual emulator validation. No accuracy percentage or stable release claim until evidence exists.

## 0.9.21 connected balloon correction
User's Issue 11 screenshots show untranslated and empty connected lobes. Add conservative projection-neck split to the shared detector, with bounded recursion, area checks and independent labels. Existing renderer safety stays in place. Three synthetic regression tests added, pending execution. Original comic files are not committed. Real-page and Android end-to-end verification remain open; the split can miss wide joins or reject OCR boxes crossing a split.

## 0.9.22 unmatched dialogue recovery
Prioritize uniform balloon candidates intersecting unmatched OCR boxes before covered balloons in focused retry budget. Recount unmatched evidence after rescans only when nearby recognized text contains the original normalized text. No rendering safety relaxations. Reviewed resolved 0.9.21 Kotlin source; no real-page inference result or new unit test yet. CI pending.
