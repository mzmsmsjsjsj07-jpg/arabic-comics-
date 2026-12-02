from pathlib import Path
import sys

root = Path(sys.argv[1])
sources = root / "app/src/main/java/dev/comictranslate/cr"
service = sources / "ComicTranslateService.kt"
text = service.read_text()
start = text.index("            Tasks.await(bot.prepareModel(false))")
stop = text.index("            val typeface=resources.getFont", start)
text = text[:start] + """            Tasks.await(bot.prepareModel(false),180,java.util.concurrent.TimeUnit.SECONDS)
""" + text[stop:]
point = "                        val src=ComicLibrary.page(applicationContext,book,i,2048)"
assert text.count(point) == 1
text = text.replace(point, """                        update(book.id,"working",i,book.count,painted,errors,
                            "قراءة نص الصفحة "+(i+1)+" / "+book.count)
""" + point)
point = "                } catch(memory:OutOfMemoryError) {"
assert text.count(point) == 1
text = text.replace(point, """                } catch(timeout:java.util.concurrent.TimeoutException) {
                    android.util.Log.w("CR-Translate","Translation timed out on page "+(i+1),timeout)
                    val reason="استغرقت ترجمة إحدى الفقاعات وقتًا طويلًا في الصفحة "+(i+1)
                    getSharedPreferences(PAGE_PREFS,MODE_PRIVATE).edit()
                        .putString(book.id+"."+i+".failure",reason).commit()
                    update(book.id,"paused",processed,book.count,painted,errors+1,reason)
                    notificationManager.notify(NOTIFICATION_ID,
                        makeNotification(book.title,processed,book.count,reason,ongoing=false))
                    return
""" + point)
point = "        } catch(error:Exception) {\n            val message=\"تعذرت الترجمة: \""
assert text.count(point) == 1
text = text.replace(point, """        } catch(timeout:java.util.concurrent.TimeoutException) {
            val message="استغرقت تهيئة نموذج الترجمة وقتًا طويلًا. يمكنك إعادة المحاولة."
            android.util.Log.w("CR-Translate","Translation model setup timed out",timeout)
            update(book.id,"paused",processed,book.count,painted,errors+1,message)
            notificationManager.notify(NOTIFICATION_ID,
                makeNotification(book.title,processed,book.count,message,ongoing=false))
""" + point)
service.write_text(text)

translator = sources / "ResilientPageTranslator.kt"
text = translator.read_text()
point = "            } catch(error:Exception) {\n                if(cancelled())throw CancellationException("
assert text.count(point) == 1
text = text.replace(point, """            } catch(timeout:java.util.concurrent.TimeoutException) {
                throw timeout
""" + point)
point = "        val output=Tasks.await(bot.translate(DialogueOutputPolicy.prepareEnglish(part)))"
assert text.count(point) == 1
text = text.replace(point, """        val output=Tasks.await(bot.translate(DialogueOutputPolicy.prepareEnglish(part)),
            150,java.util.concurrent.TimeUnit.SECONDS)""")
translator.write_text(text)

gradle = root / "app/build.gradle.kts"
gradle.write_text(gradle.read_text().replace(".preview28", ".preview29")
                  .replace("0.9.28", "0.9.29").replace("versionCode = 35", "versionCode = 36"))
