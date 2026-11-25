from pathlib import Path
import re,sys
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
def edit(path,pairs):
    s=path.read_text()
    for old,new in pairs:
        assert s.count(old)==1,(path.name,old[:100],s.count(old))
        s=s.replace(old,new)
    path.write_text(s)

# Allow modest OCR bounding-box padding, without relaxing the pixel mask
# used to erase or draw. Never assign to a neighboring ambiguous balloon.
p=app/"BalloonMaskDetector.kt"
edit(p,[
("if(area.width()<r.width() || area.height()<r.height())return false","if(area.width()<r.width()*.94f || area.height()<r.height()*.94f)return false"),
("return safe>=total*.84f && contains(bubble,r.centerX(),r.centerY())","return safe>=total*.76f && contains(bubble,r.centerX(),r.centerY())"),
])
# Keep rendering inside verified masks; expose each rejection instead of
# throwing away its reason. No translation is substituted with a guess.
p=app/"BubbleTextRenderer.kt"
edit(p,[
("val skipped: Int)","val skipped: Int, val reasons:Map<String,Int> = emptyMap())"),
("        var skipped=0","        var skipped=0\n        val reasons=linkedMapOf<String,Int>()\n        fun skip(reason:String) {skipped++;reasons[reason]=(reasons[reason]?:0)+1}"),
("                skipped++;continue","                skip(if(item.ocrReviewReason.isNotBlank())\"OCR غير محسوم\" else \"ناتج الترجمة غير صالح\");continue"),
("if(bubble==null || bubble.id in used || owners.any {it?.id!=bubble.id}) {skipped++;continue}","if(bubble==null || bubble.id in used || owners.any {it?.id!=bubble.id}) {skip(\"حدود الفقاعة غير مؤكدة\");continue}"),
("if(fitted==null) {skipped++;continue}","if(fitted==null) {skip(\"النص لا يتسع داخل الفقاعة\");continue}"),
("if(unsafe || patches.isEmpty()) {skipped++;continue}","if(unsafe || patches.isEmpty()) {skip(\"تنظيف الحروف غير آمن\");continue}"),
("return Result(out,painted,skipped)","return Result(out,painted,skipped,reasons)"),
])
# Retry failed/empty OPUS chunks as clauses, with all clauses required.
p=app/"ResilientPageTranslator.kt"
s=p.read_text()
start=s.index("                        val piece=Tasks.await(bot.translate(part))")
end=s.index("                        chunks.add(piece)",start)+len("                        chunks.add(piece)")
s=s[:start]+"""                        chunks.addAll(translateRecovering(part,cancelled,0))"""+s[end:]
anchor="    private fun compactEnglish(s:String)"
assert s.count(anchor)==1
s=s.replace(anchor,r'''    private fun translateRecovering(part:String,cancelled:()->Boolean,depth:Int):List<TranslationResult> {
        if(cancelled())throw CancellationException("أُلغيت الترجمة")
        try {
            val piece=Tasks.await(bot.translate(part))
            check(piece.arabic.any {it in '\u0621'..'\u064A'} &&
                WarningCode.EMPTY_OUTPUT !in piece.warnings &&
                WarningCode.NON_ARABIC_OUTPUT !in piece.warnings &&
                WarningCode.UNTRANSLATED_ENGLISH !in piece.warnings &&
                WarningCode.UNSUPPORTED_SOURCE_SCRIPT !in piece.warnings) {
                "تعذرت ترجمة إحدى جمل الفقاعة"
            }
            return listOf(piece)
        } catch(error:Exception) {
            if(cancelled())throw CancellationException("أُلغيت الترجمة")
            if(depth>=2)throw error
            val words=part.trim().split(Regex("\\s+"))
            if(words.size<6)throw error
            val cuts=(2..words.size-2).filter {i ->
                words[i-1].lastOrNull() in listOf(',',';','.',':','!','?') ||
                    words[i].lowercase() in setOf("but","because","although","while","and")
            }
            val cut=cuts.minByOrNull {kotlin.math.abs(words.size-2*it)} ?:throw error
            return translateRecovering(words.take(cut).joinToString(" "),cancelled,depth+1)+
                translateRecovering(words.drop(cut).joinToString(" "),cancelled,depth+1)
        }
    }

'''+anchor)
p.write_text(s)

# Distinguish partial pages, untranslated text and exceptions.
# Keep per-page diagnostics locally, without copying comic dialogue.
p=app/"ComicTranslateService.kt"
s=p.read_text()
s=s.replace("translated_v093/","translated_v095/").replace("-v093","-v095")
p.write_text(s)
edit(p,[
("        var lastError=\"\"","        var lastError=\"\"\n        var lastDetail=\"\""),
("                val target=translatedFile(book,i)","                val target=translatedFile(book,i)\n                lastDetail=\"\""),
("                            if(result.detected==0) {","""                            lastDetail="صفحة "+(i+1)+": اكتشاف "+result.detected+
                                " · ترجمة "+result.translated+" · غير محسوم "+result.unassignedEnglish+
                                " · فشل الترجمة "+result.failed+
                                " · إعادة قراءة "+result.recheckedBalloons
                            if(!result.firstFailure.isNullOrBlank())lastDetail+=" · "+result.firstFailure
                            if(result.detected==0) {"""),
("                                    if(picture.painted==0) {","""                                    lastDetail+=" · رسم "+picture.painted+" · مرفوض "+picture.skipped
                                    if(picture.reasons.isNotEmpty())lastDetail+=" · "+
                                        picture.reasons.entries.joinToString("، "){it.key+": "+it.value}
                                    if(picture.painted==0) {"""),
("                                    if(complete)painted++ else {","                                    if(renderedAll && !residualFree)lastDetail+=\" · فحص بقايا الإنجليزية غير ناجح\"\n                                    if(complete)painted++ else {"),
("                                        partialPages++\n                                        errors++","                                        partialPages++"),
("                    lastError=\"صفحة \"+(i+1)+\": \"+reason","                    lastError=\"صفحة \"+(i+1)+\": \"+reason\n                    lastDetail=(lastDetail+\" · \"+lastError).trim()"),
('                processed=i+1\n                val message="ترجمة الصفحات "+processed+" / "+book.count+\n                    " · معربة: "+painted+" · أخطاء: "+errors','''                if(lastDetail.isNotBlank()) {
                    getSharedPreferences("cr_translation_details",MODE_PRIVATE).edit()
                        .putString(book.id+"."+i,lastDetail.take(1200)).apply()
                }
                processed=i+1
                val message="ترجمة الصفحات "+processed+" / "+book.count+
                    " · كاملة: "+painted+" · جزئية: "+partialPages+" · فاشلة: "+errors+
                    (if(lastDetail.isBlank())"" else "\\n"+lastDetail.take(220))'''),
("painted==0 && errors>0 -> \"failed\"","painted==0 && partialPages==0 && errors>0 -> \"failed\""),
('                painted==0 && errors>0 -> "فشل تعريب الصفحات. "+lastError+','                result=="failed" -> "فشل تعريب الصفحات. "+lastError+'),
('                painted==0 -> "لم يعثر OCR على نصوص إنجليزية قابلة للترجمة في هذه الصفحات"','                painted==0 && partialPages==0 -> "لم يعثر OCR على نصوص إنجليزية قابلة للترجمة في هذه الصفحات"'),
])
p=app/"ComicReaderActivity.kt"
s=p.read_text().replace("translated_v093/","translated_v095/").replace("-v093","-v095")
p.write_text(s)
edit(p,[
('                    "\\nعدد الأخطاء: "+state.errors)','''                    "\\nالصفحات الفاشلة: "+state.errors+
                    "\\n\\n"+(0 until book.count).mapNotNull {i ->
                        getSharedPreferences("cr_translation_details",MODE_PRIVATE)
                            .getString(book.id+"."+i,null)
                    }.joinToString("\\n\\n"))''')
])
gradle=root/"app/build.gradle.kts"
s=gradle.read_text()
s,n=re.subn(r'(\bversionCode\s*=\s*)\d+',r'\g<1>12',s)
assert n==1
s,n=re.subn(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.5"',s)
assert n==1
gradle.write_text(s)
print("CR 0.9.5: page diagnostics, separate incomplete pages, bounded sentence retry")
