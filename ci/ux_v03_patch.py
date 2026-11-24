#!/usr/bin/env python3
"""CR v0.3: integrate ComicBot into the reader and resume the last viewed page.
Apply to extracted v0.2 project after ci/repair_kotlin.py. The original ZIP is retained.
"""
from pathlib import Path
import sys
root = Path(sys.argv[1]).resolve() / "app/src/main/java/dev/comictranslate/cr"

def edit(name, function):
    p = root / name
    source = p.read_text(encoding="utf8")
    changed = function(source)
    if changed == source:
        raise RuntimeError("No modifications applied to " + name)
    p.write_text(changed, encoding="utf8")

def one(s, old, new, label=""):
    n=s.count(old)
    if n!=1: raise RuntimeError(f"{label}: expected exactly one match, got {n}: {old[:100]}")
    return s.replace(old,new)

def region(s, start, stop, replacement):
    a=s.index(start); b=s.index(stop,a+len(start))
    return s[:a]+replacement+s[b:]

def home(s):
    s=one(s,"        hero()\n","        resumeHero()\n","home call")
    new="""    /** The exact last viewed comic page replaces the decorative banner. */
    private fun resumeHero() {
        val book = ComicLibrary.all(this).filter { it.lastReadAt > 0L }
            .maxByOrNull { it.lastReadAt } ?: return
        val card = FrameLayout(this).apply {
            background = CrUi.shape(CrUi.surface, 22, ctx = this@HomeActivity)
            clipToOutline = true
            isClickable = true
            isFocusable = true
            contentDescription = "استئناف قراءة " + book.title
            setOnClickListener { openBook(book) }
        }
        val page = ImageView(this).apply {
            scaleType = ImageView.ScaleType.CENTER_CROP
            contentDescription = "آخر صفحة قرأتها"
        }
        card.addView(page, FrameLayout.LayoutParams(-1, -1))
        val fade = View(this).apply {
            background = android.graphics.drawable.GradientDrawable(
                android.graphics.drawable.GradientDrawable.Orientation.BOTTOM_TOP,
                intArrayOf(0xF0040E27.toInt(), 0xA0040E27.toInt(), 0x00040E27))
        }
        card.addView(fade, FrameLayout.LayoutParams(-1, -1))
        val caption = CrUi.vertical(this).apply {
            gravity = Gravity.RIGHT or Gravity.BOTTOM
            setPadding(CrUi.dp(this@HomeActivity, 16), 0,
                CrUi.dp(this@HomeActivity, 16), CrUi.dp(this@HomeActivity, 16))
        }
        caption.addView(CrUi.text(this, "استئناف القراءة ‹", 23f, true, CrUi.cyan))
        caption.addView(CrUi.text(this, book.title, 17f, true).apply { maxLines = 1 })
        caption.addView(CrUi.text(this, "آخر صفحة: " + (book.lastPage + 1) +
            " من " + book.count, 13f, false, CrUi.white))
        card.addView(caption, FrameLayout.LayoutParams(-1, -1))
        body.addView(card, LinearLayout.LayoutParams(-1, CrUi.dp(this, 216)))
        Thread {
            val bitmap = try {
                ComicLibrary.page(applicationContext, book, book.lastPage, 1100)
            } catch (_: Exception) { null }
            if (bitmap != null) runOnUiThread {
                if (!isDestroyed && !isFinishing && card.isAttachedToWindow)
                    page.setImageBitmap(bitmap)
            }
        }.start()
    }

"""
    return region(s,"    private fun hero() {","    private fun emptyBooks() {",new)

def reader(s):
    s=one(s,"import android.app.Activity\n","""import android.app.Activity
import dev.comictranslate.bot.android.AndroidComicBot
import dev.comictranslate.bot.android.ComicPageAnalyzer
import dev.comictranslate.bot.android.PageCandidate
""","reader imports")
    s=one(s,"    private var busy = false\n","""    private var busy = false
    private lateinit var bot: AndroidComicBot
    private lateinit var analyzer: ComicPageAnalyzer
    private lateinit var translateButton: TextView
    private lateinit var translationPanel: ScrollView
    private lateinit var translationLines: LinearLayout
    private var translatedBitmap: Bitmap? = null
    private var translatedPage = -1
    private var viewingArabic = false
""","reader fields")
    s=one(s,"        book=found\n","""        book=found
        bot=AndroidComicBot(applicationContext,MlKitLocalBackend())
        analyzer=ComicPageAnalyzer(bot)
""","reader bot init")
    s=one(s,"        val translate=CrUi.text(this,\"ترجمة  文\",14f,true,CrUi.cyan).apply {","        translateButton=CrUi.text(this,\"ترجمة\",14f,true,CrUi.cyan).apply {","reader translate button")
    s=one(s,"        bar.addView(translate)\n","        bar.addView(translateButton)\n","reader button append")
    s=one(s,"        layout.addView(scroll,LinearLayout.LayoutParams(-1,0,1f))\n","""        layout.addView(scroll,LinearLayout.LayoutParams(-1,0,1f))
        translationLines=CrUi.vertical(this,10)
        translationPanel=ScrollView(this).apply {
            visibility=View.GONE
            background=CrUi.shape(CrUi.surface,12,ctx=this@ComicReaderActivity)
            addView(translationLines)
        }
        layout.addView(translationPanel,LinearLayout.LayoutParams(-1,CrUi.dp(this,125)))
""","reader panel")
    s=one(s,"        layout.addView(status,LinearLayout.LayoutParams(-1,CrUi.dp(this,24)))\n",
          "        layout.addView(status,LinearLayout.LayoutParams(-1,CrUi.dp(this,42)))\n","reader status")
    s=one(s,"        val token=loadToken.incrementAndGet()\n","""        val token=loadToken.incrementAndGet()
        translatedBitmap=null
        translatedPage=-1
        viewingArabic=false
        if (::translationPanel.isInitialized) translationPanel.visibility=View.GONE
        if (::translateButton.isInitialized) translateButton.text="ترجمة"
""","reader nav state")
    s=one(s,"                    status.text=\"اسحب للأعلى لقراءة الصفحة · استخدم الأزرار للتنقل\"",
          "                    status.text=\"اضغط ترجمة لتعريب الصفحة مباشرة باستخدام ComicBot\"","reader instructions")
    replacement="""    /** One tap: prepare on-device model, OCR, translate and show on same page. */
    private fun translateCurrent() {
        if(busy)return
        val bitmap=current ?:return
        if(translatedPage==book.lastPage && translatedBitmap!=null) {
            viewingArabic=!viewingArabic
            image.setImageBitmap(if(viewingArabic) translatedBitmap else bitmap)
            translateButton.text=if(viewingArabic) "الأصل" else "العربية"
            status.text=if(viewingArabic) "الصفحة المعربة؛ اضغط الأصل للعودة" else "الصفحة الأصلية"
            return
        }
        val requested=loadToken.get()
        val page=book.lastPage
        busy=true
        spinner.visibility=View.VISIBLE
        translateButton.isEnabled=false
        backPage.isEnabled=false
        nextPage.isEnabled=false
        status.text="يجري تجهيز نموذج ComicBot المحلي؛ يتطلب الإنترنت في أول استخدام فقط"
        bot.prepareModel(wifiOnly=false).addOnCompleteListener { prepared ->
            if (!active(requested,page)) return@addOnCompleteListener
            if (!prepared.isSuccessful) {
                failed("تعذر تجهيز حزمة الترجمة: " +
                    (prepared.exception?.localizedMessage ?: "تحقق من الاتصال ثم أعد المحاولة"))
                return@addOnCompleteListener
            }
            status.text="يجري التعرف على النصوص وترجمتها…"
            analyzer.analyze(bitmap).addOnCompleteListener { analyzed ->
                if (!active(requested,page)) return@addOnCompleteListener
                if (!analyzed.isSuccessful) {
                    failed("فشل تحليل الصفحة: " +
                        (analyzed.exception?.localizedMessage ?: "خطأ غير معروف"))
                    return@addOnCompleteListener
                }
                val candidates=analyzed.result
                displayText(candidates)
                if(candidates.isEmpty()) {
                    failed("لم يعثر ComicBot على نص إنجليزي؛ جرّب صفحة أوضح")
                    return@addOnCompleteListener
                }
                Thread {
                    try {
                        val result=SafeBubblePainter.renderAutomatic(bitmap,candidates)
                        runOnUiThread {
                            if(!active(requested,page))return@runOnUiThread
                            translatedBitmap=result.image
                            translatedPage=page
                            viewingArabic=result.painted>0
                            image.setImageBitmap(if(viewingArabic) result.image else bitmap)
                            translateButton.text=if(viewingArabic) "الأصل" else "العربية"
                            status.text="ترجم ComicBot " + candidates.count { it.translation.arabic.isNotBlank() } +
                                " فقاعة؛ عُرض " + result.painted +
                                " داخل الصورة، والبقية في لوحة النصوص"
                            done()
                        }
                    } catch(error:Exception) {
                        runOnUiThread {
                            if(active(requested,page))failed("تعذر رسم الترجمة: " +
                                (error.localizedMessage ?: "خطأ غير معروف"))
                        }
                    }
                }.start()
            }
        }
    }

    private fun displayText(candidates:List<PageCandidate>) {
        translationLines.removeAllViews()
        if(candidates.isEmpty()) {translationPanel.visibility=View.GONE;return}
        translationLines.addView(CrUi.text(this,"ترجمة نصوص الصفحة",17f,true,CrUi.cyan))
        candidates.forEachIndexed { i, item ->
            translationLines.addView(CrUi.text(this,
                (i+1).toString()+". "+
                    item.translation.arabic.ifBlank { "لم تتوفر ترجمة لهذه الفقاعة" },
                15f,false,CrUi.white))
            translationLines.addView(CrUi.text(this,item.translation.sourceEnglish,11f,false,CrUi.muted))
        }
        translationPanel.visibility=View.VISIBLE
    }

    private fun active(token:Int,page:Int):Boolean =
        !isFinishing && !isDestroyed && loadToken.get()==token && book.lastPage==page

    private fun done() {
        busy=false
        spinner.visibility=View.GONE
        translateButton.isEnabled=true
        backPage.isEnabled=book.lastPage>0
        nextPage.isEnabled=book.lastPage<book.count-1
    }
    private fun failed(message:String) {status.text=message;done()}

    override fun onDestroy() {
        loadToken.incrementAndGet()
        if (::analyzer.isInitialized) analyzer.close()
        if (::bot.isInitialized) bot.close()
        super.onDestroy()
    }
"""
    a=s.index("    private fun translateCurrent() {")
    b=s.rfind("\n}")
    if a>=b:raise RuntimeError("No reader class closing")
    return s[:a]+replacement+s[b:]

def painter(s):
    s=one(s,"import dev.comictranslate.bot.android.PageCandidate",
          "import dev.comictranslate.bot.android.PageCandidate\nimport dev.comictranslate.bot.core.WarningCode","painter import")
    s=one(s,"    fun render(source: Bitmap, candidates: List<PageCandidate>): Outcome {",
"""    fun render(source: Bitmap, candidates: List<PageCandidate>): Outcome =
        renderInternal(source,candidates,automatic=false)

    fun renderAutomatic(source: Bitmap, candidates: List<PageCandidate>): Outcome =
        renderInternal(source,candidates,automatic=true)

    private fun renderInternal(source: Bitmap, candidates: List<PageCandidate>,
        automatic: Boolean): Outcome {""","painter entry")
    s=one(s,"        var skipped = 0\n        for (entry in candidates) {",
"""        var skipped = 0
        val occupied=mutableListOf<Rect>()
        val blocked=setOf(
            WarningCode.EMPTY_OUTPUT,WarningCode.NON_ARABIC_OUTPUT,
            WarningCode.UNTRANSLATED_ENGLISH,WarningCode.UNSUPPORTED_SOURCE_SCRIPT,
            WarningCode.MISSING_NUMBERS,WarningCode.CHARACTER_NAME_MISSING,
            WarningCode.OCR_INPUT_SUSPECT,WarningCode.POSSIBLE_SEMANTIC_MISMATCH,
            WarningCode.ACTION_MEANING_MISSING,WarningCode.POLARITY_SUSPECT
        )
        for (entry in candidates) {""","painter safety")
    s=one(s,"            if (!entry.translation.approvedForRendering || arabic.isBlank() || entry.ocrReviewReason.isNotBlank()) {",
"""            val eligible=if(automatic)
                arabic.any { it.code in 0x0600..0x06FF } &&
                    entry.translation.warnings.none { it in blocked } &&
                    entry.ocrConfidence>=.45f && entry.ocrReviewReason.isBlank()
                else entry.translation.approvedForRendering
            if (!eligible || arabic.isBlank() || entry.ocrReviewReason.isNotBlank()) {""","painter eligibility")
    s=one(s,"            if (box.width() < 32 || box.height() < 22 || box.width() * box.height() > 3_000_000) {",
"""            if (box.width() < 32 || box.height() < 22 || box.width() * box.height() > 3_000_000 ||
                occupied.any { Rect.intersects(it,box) }) {""","painter no overlap")
    s=one(s,"            painted++\n","            occupied.add(box)\n            painted++\n","painter mark")
    return s

def translator(s):
    s=one(s,"        showStatus(\"اختر صفحة كوميكس، ثم ثبّت نموذج الترجمة المحلي لمرة واحدة. \" +\n            if (paddleEnabled) \"PaddleOCR مفعّل.\" else \"OCR الحالي: ML Kit؛ PaddleOCR اختياري.\")",
"""        if(source==null) showStatus("اختر صورة؛ سيبدأ ComicBot الترجمة تلقائيًا")""","translation initial")
    s=one(s,"        modelButton = button(content, \"٢ · تجهيز نموذج الترجمة المحلي\") { prepareModel() }\n        analyzeButton = button(content, \"٣ · استخراج النص وترجمته\") { analyze() }",
"""        modelButton = button(content, "ترجم الصفحة الآن") { translateNow() }
        analyzeButton = button(content, "إعادة الترجمة") { translateNow() }.apply {
            visibility=View.GONE
        }""","translation buttons")
    s=one(s,"        modelButton.isEnabled = !busy && !modelReady\n        analyzeButton.isEnabled = !busy && modelReady && source != null\n        previewButton.isEnabled = !busy && regions.isNotEmpty()",
"""        modelButton.isEnabled = !busy && source != null
        analyzeButton.isEnabled = false
        previewButton.isEnabled = !busy && paintedPreview != null""","translation controls")
    s=one(s,"                    showStatus(\"تم اختيار الصورة (${decoded.width} × ${decoded.height}). \" +\n                        \"النصوص ستُستخرج من النسخة المعروضة؛ إذا كانت ضخمة يُصغّرها التطبيق لتجنب نفاد الذاكرة.\")",
"""                    showStatus("تم تحميل الصورة؛ يبدأ ComicBot الترجمة الآن")
                    translateNow()""","translation auto")
    start="    private fun prepareModel() {"
    stop="    private fun drawReviewRows() {"
    replacement="""    /** A single button now handles ML model setup, OCR and text translation. */
    private fun translateNow() {
        if(busy || source==null) return
        setBusy(true)
        showStatus("تجهيز نموذج الإنجليزية والعربية؛ أول مرة قد يلزم اتصال الإنترنت")
        bot.prepareModel(wifiOnly=false).addOnCompleteListener { model ->
            if(isFinishing || isDestroyed)return@addOnCompleteListener
            if(!model.isSuccessful) {
                setBusy(false)
                showStatus("فشل تجهيز نموذج اللغة: " +
                    (model.exception?.localizedMessage ?: "تحقق من الإنترنت"))
                return@addOnCompleteListener
            }
            modelReady=true
            analyze()
        }
    }

    private fun analyze() {
        val bitmap=source ?: return
        paintedPreview=null
        previewVisible=false
        photo.setImageBitmap(bitmap)
        regions.clear()
        resultsView.removeAllViews()
        setBusy(true)
        showStatus("ComicBot يتعرف على الفقاعات ويترجمها الآن…")
        analyzer.analyze(bitmap).addOnCompleteListener { task ->
            if(isFinishing || isDestroyed)return@addOnCompleteListener
            if(!task.isSuccessful) {
                setBusy(false)
                showStatus("فشل تحليل الصفحة: " +
                    (task.exception?.localizedMessage ?: "خطأ غير معروف"))
                return@addOnCompleteListener
            }
            regions=task.result.toMutableList()
            drawReviewRows()
            if(regions.isEmpty()) {
                setBusy(false)
                showStatus("لم يتم العثور على نص إنجليزي. جرّب صورة أوضح.")
                return@addOnCompleteListener
            }
            val snapshot=regions.toList()
            Thread {
                try {
                    val outcome=SafeBubblePainter.renderAutomatic(bitmap,snapshot)
                    runOnUiThread {
                        if(isFinishing || isDestroyed)return@runOnUiThread
                        paintedPreview=outcome.image
                        previewVisible=outcome.painted>0
                        photo.setImageBitmap(if(previewVisible) outcome.image else bitmap)
                        setBusy(false)
                        showStatus("تُرجمت " + regions.size + " فقاعة، وعُرض " +
                            outcome.painted + " داخل الصفحة؛ راجع البقية أدناه")
                    }
                } catch(error:Exception) {
                    runOnUiThread {
                        if(!isFinishing && !isDestroyed) {
                            setBusy(false)
                            showStatus("تعذر عرض المعاينة: " + error.localizedMessage)
                        }
                    }
                }
            }.start()
        }
    }

"""
    s=region(s,start,stop,replacement)
    s=one(s,"        if (previewVisible) {\n            photo.setImageBitmap(original)\n            previewVisible = false\n            previewButton.text = \"٤ · معاينة العربية المعتمدة داخل الصورة\"\n            return\n        }",
"""        if (paintedPreview != null) {
            previewVisible = !previewVisible
            photo.setImageBitmap(if (previewVisible) paintedPreview else original)
            return
        }""","translation toggle")
    s=one(s,"        previewButton = button(content, \"٤ · معاينة النص العربي داخل الصورة\") { preview() }",
          '        previewButton = button(content, "عرض الأصل / الصفحة المعربة") { preview() }',"translation preview label")
    s=one(s,"        saveButton = button(content, \"٥ · حفظ المعاينة PNG\") { savePreview() }",
          '        saveButton = button(content, "حفظ الصورة المعربة PNG") { savePreview() }',"translation save label")
    return s

edit("HomeActivity.kt",home)
edit("ComicReaderActivity.kt",reader)
edit("SafeBubblePainter.kt",painter)
edit("MainActivity.kt",translator)
print("CR v0.3 UX/translation patch applied")
