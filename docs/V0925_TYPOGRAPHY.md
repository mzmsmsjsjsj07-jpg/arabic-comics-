# 0.9.25 typography
Expand candidate aspect ratios from 6 to 12, deduplicate identical safe rectangles, raise the allowed font-size cap from 2.6% to 3.6% of page size, use compact line spacing (1.04), and binary-search at 0.5 px granularity. Reject layouts with incomplete final line or out-of-bounds line positions. Retain original pixel mask verification and cleanup guards. 
Local JVM check of the standalone search algorithm: 7/7 assertions passed; example 43.5 px maximum found in 8 probes. This is not Android StaticLayout or Arabic visual verification; fit is approximately monotonic, and the algorithm does not guarantee globally optimal line breaks. Android compilation pending.
0.9.24 signed APK delivered in private prerelease; full Issue 11 translation still unverified.
