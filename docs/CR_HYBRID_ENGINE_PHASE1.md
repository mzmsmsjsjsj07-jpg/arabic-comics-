# CR Hybrid Engine — phase 1
Experimental branch based on 0.9.25. Existing offline PaddleOCR, Baberu, Bubble-Pop, OPUS-MT and original mask/layout protections remain in place. No new model or runtime network dependency.
- Preserve complete OCR lines against higher-confidence fragments; permit corroborated expansions and clear corrections.
- Retry focused low-confidence or empty OCR crops with reverse polarity, capped at 2 million pixels. The processed image is never used for drawing. Failed retries retain original evidence.
- Reject geometric fallback masks mislabeled as neural proposals when the neural model returns no mask.
- Add eight deterministic JVM unit tests to the existing Android test build. Tests and device regression have not been run at commit time.
Before release: run Android unit tests and device OCR regression, compare dark/colored balloons, low contrast, missing words and artwork pixel changes with 0.9.25, and verify APK signing/version and offline operation. No new release has been generated. Future phases: evaluate a separate commercially compatible inpainting model and contextual translation backend; neither is integrated.
