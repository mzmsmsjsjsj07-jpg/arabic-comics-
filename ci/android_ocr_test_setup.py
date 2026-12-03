from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import sys,shutil
root=Path(sys.argv[1])
app=root/"app"
test=app/"src/androidTest/java/dev/comictranslate/cr/OfflineOcrDeviceTest.kt"
test.parent.mkdir(parents=True,exist_ok=True)
shutil.copyfile("ci/OfflineOcrDeviceTest.kt",test)
shutil.copyfile("ci/Issue11ServiceProbe.kt",test.with_name("Issue11ServiceProbe.kt"))
assets=app/"src/androidTest/assets"
assets.mkdir(parents=True,exist_ok=True)
font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",28)
im=Image.new("RGB",(320,160),"white")
ImageDraw.Draw(im).multiline_text((30,30),"HELLO\nTHERE!",fill="black",font=font,spacing=8)
im.save(assets/"ocr-dialogue.png")
im=Image.new("RGB",(800,800),(56,64,78))
d=ImageDraw.Draw(im)
for oval,text in [((35,110,385,292),"HELLO THERE"),((415,490,765,672),"KEEP GOING")]:
    d.ellipse(oval,fill="white",outline="black",width=4)
    x=(oval[0]+oval[2])/2;y=(oval[1]+oval[3])/2
    d.text((x,y),text,font=font,fill="black",anchor="mm")
im.save(assets/"ocr-page.png")
for module in ("app","comicbot"):
    p=root/module/"build.gradle.kts"
    s=p.read_text()
    # Preserve the arm64 release configuration; only emulator tests use x86_64.
    s+='''
if (providers.gradleProperty("crEmulatorTest").orNull == "true") {
    android {
        defaultConfig {
            ndk {
                abiFilters.clear()
                abiFilters.add("x86_64")
            }
        }
    }
}
'''
    if module=="app":
        s+='''
android {
    defaultConfig {
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }
}
dependencies {
    androidTestImplementation("androidx.test:runner:1.6.2")
    androidTestImplementation("androidx.test.ext:junit:1.2.1")
    androidTestImplementation("org.opencv:opencv:4.12.0")
    androidTestImplementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1")
}
'''
    p.write_text(s)
print("Installed actual Android OCR and rendering regression tests")
