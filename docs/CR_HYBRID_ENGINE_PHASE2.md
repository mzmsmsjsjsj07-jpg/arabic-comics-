# CR Hybrid Engine 0.9.26 experimental
This branch retains the existing offline translation model, OCR, bubble segmentation and Arabic layout.
- Reject blank, non-Arabic or obviously repetitive decoder output; retry once by splitting longer dialogue at an existing sentence/clause boundary. This is not semantic translation verification.
- Restore selected glyph pixels using local paper color sampled from verified nearby background. Never modify pixels outside the cleanup selection and safe mask. This is classical local restoration, not LaMa and not intended to reconstruct complex artwork.
- Refresh cache identifiers and increment build version to 33 (0.9.26).
- Branch-only APK workflow with existing signing and private delivery fallback.
Local standalone JVM checks on the new quality and restoration helpers: 11 assertions passed. Android build, integration, real comic evaluation and signing remain to be verified. New neural inpainting and a replacement translation model are not integrated. Do not uninstall an existing version if signing is incompatible; back up user data.
