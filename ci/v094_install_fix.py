from pathlib import Path
import sys,re,xml.etree.ElementTree as ET
root=Path(sys.argv[1])
gradle=root/"app/build.gradle.kts"
s=gradle.read_text()
s,n=re.subn(r'(\bversionCode\s*=\s*)\d+',r'\g<1>11',s)
assert n==1, "Expected one app versionCode"
s,n=re.subn(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.4"',s)
assert n==1, "Expected one app versionName"
gradle.write_text(s)
# The upstream ExecuTorch AAR exports an instrumentation entry aimed at
# another package. It is not part of the production reader.
manifest=root/"app/src/main/AndroidManifest.xml"
android="http://schemas.android.com/apk/res/android"
tools="http://schemas.android.com/tools"
ET.register_namespace("android",android)
ET.register_namespace("tools",tools)
tree=ET.parse(manifest)
m=tree.getroot()
for element in list(m.findall("instrumentation")):
    if element.get("{"+android+"}name")=="androidx.test.runner.AndroidJUnitRunner":
        m.remove(element)
ET.SubElement(m,"instrumentation",{
    "{"+android+"}name":"androidx.test.runner.AndroidJUnitRunner",
    "{"+tools+"}node":"remove"})
tree.write(manifest,encoding="utf-8",xml_declaration=True)
print("CR 0.9.4: bumped package version, removed upstream instrumentation")
