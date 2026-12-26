# Arabic Comic QA · 3.7

أدوات لتعريب الكوميكس والمانغا داخل OpenCode. تساعدك على مراجعة الحوار والضمائر، وضبط النص العربي داخل الفقاعات، واستئناف ترجمة الكتب على دفعات.

[دليل التثبيت والاستخدام بالعربية](README-AR.md) · [اختبارات الجودة](TESTS-AR.md) · [تعليمات الوكيل](.opencode/skills/arabic-comic-qa/SKILL.md)

## جرّب صفحة واحدة

بعد تثبيت المتطلبات أدناه، افتح جلسة OpenCode من جذر المشروع وضع نسخة من صفحة تملك حق استخدامها في مجلد input. جرّب الطلب التالي.

> استخدم arabic-comic-qa لترجمة الصفحة الأولى فقط من input. احتفظ بالأصل، واحفظ نسخة في output. راجع اتجاه النص وحدود الفقاعات، واعرض أي حوار يحتاج إلى مراجعة قبل المتابعة.

يتولى النموذج الذي تختاره الترجمة. راجع إعدادات الخصوصية لدى مزوّد النموذج قبل استخدام صفحات خاصة.

## Quick start

Arabic Comic QA combines an OpenCode skill with Python tools for dialogue review, right-to-left lettering, balloon layout and resumable batch processing. Bring your own translation model. OCR availability depends on your local setup.

Clone or extract the repository and open a terminal at its root. To use an existing project, back up any older skill and copy the hidden directory `.opencode/skills/arabic-comic-qa` into the same path there.

Run these commands in a Python virtual environment. On Windows you can use `py -3` in place of `python`.

```sh
python -m pip install -r .opencode/skills/arabic-comic-qa/requirements.txt
python .opencode/skills/arabic-comic-qa/scripts/book.py doctor
python .opencode/skills/arabic-comic-qa/scripts/selftest.py
```

Start a fresh OpenCode session in the project. Ask it to use **arabic-comic-qa** on one sample page. Check small text, speaker identity and balloon edges before processing a chapter. Keep originals separately.

## Contributing

Report the Python version, operating system, command, expected result and actual result. Use synthetic examples. Keep credentials, private dialogue and comic scans out of issues and commits. Run the self-test before submitting a change.

## License

[GNU GPL v3.0 only](LICENSE) · Copyright 2026 mzmsmsjsjsj07-jpg and contributors.
