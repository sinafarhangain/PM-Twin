"""Persian source strings with an English rendering. Presentation only."""
EN = {
"مرکز پایش و نگهداری هوشمند":"Smart Monitoring & Maintenance Center",
"دوقلوی دیجیتال سلول ماشین‌کاری · چهار دستگاه فرز":"Machining cell digital twin · four milling machines",
"حالت شبیه‌سازی · داده مصنوعی":"Simulation Mode · synthetic data",
"● آماده به کار":"● Ready","● شبیه‌سازی در حال اجرا":"● Simulation running","● شبیه‌سازی متوقف":"● Simulation paused",
"● اجرا تکمیل شد":"● Run completed","● اجرا متوقف شد":"● Run stopped","● خطا در اجرا":"● Run error",
"● وضعیت نامشخص":"● Unknown state","● توقف؛ منتظر تأیید تعمیر اپراتور":"● Paused; awaiting maintenance approval",
"● خطا در به‌روزرسانی":"● Refresh error",
"نمای ترکیبی کارگاه":"Workshop overview","برای مشاهده جزئیات هر دستگاه، کارت آن را انتخاب کنید.":"Select a machine card to see its details.",
"هشدارهای اجرای جاری":"Current run alerts","رخدادهای ثبت‌شده توسط موتور پیش‌بینی و تشخیص خرابی":"Events from the risk model and failure detection",
"گام":"Step","دستگاه":"Machine","شدت":"Severity","شرح هشدار":"Alert","هشداری ثبت نشده است":"No alerts recorded",
"سوابق تعمیرات اجرای جاری":"Current run maintenance","تعمیرات پیشگیرانه و اصلاحی، دستی و خودکار":"Preventive and corrective, manual and automatic",
"نوع تعمیر":"Type","روش":"Method","فرسودگی":"Wear","هنوز تعمیری ثبت نشده است":"No maintenance recorded",
"توقف کامل اجرای جاری؟":"Stop the current run?","اجرای فعلی با وضعیت توقف در تاریخچه ذخیره می‌شود؛ برای ادامه باید اجرای جدیدی آغاز کنید.":"The run is saved as stopped. Start a new run to continue.",
"بازگشت":"Back","توقف کامل":"Stop run","کنترل شبیه‌سازی":"Simulation control",
"اجرای کنترل‌شده · تعداد گام قابل انتخاب · Seed = ۱":"Controlled run · selectable steps · Seed = 1",
"هنوز اجرایی آغاز نشده است":"No run started yet","سیاست تعمیرات":"Maintenance policy",
"دستی با تأیید اپراتور":"Manual approval","تعمیر خودکار":"Automatic","تعداد گام‌های شبیه‌سازی":"Simulation steps",
"تعداد گام برای اجرای جدید":"Steps for new run","محدوده مجاز: ۱ تا ۱۰٬۰۰۰ گام":"Allowed: 1 to 10,000 steps",
"فاصله زمانی هر گام":"Step interval","خیلی سریع · ۰٫۲۵ ثانیه":"Very fast · 0.25 s","سریع · ۰٫۵ ثانیه":"Fast · 0.5 s",
"استاندارد · ۱ ثانیه":"Standard · 1 s","آرام · ۲ ثانیه":"Slow · 2 s",
"شروع اجرای جدید":"Start new run","توقف موقت":"Pause","ادامه اجرا":"Resume",
"تعداد دستگاه‌ها":"Machines","دستگاه‌های فعال":"Active","دستگاه‌های متوقف":"Stopped","هشدارهای باز":"Open alerts","میانگین ریسک":"Average risk",
"در انتظار شروع":"Waiting to start","متوقف؛ نیازمند تعمیر":"Stopped; needs repair","تعمیر پیشگیرانه در انتظار تأیید":"Preventive repair pending",
"تعمیر اصلاحی در انتظار تأیید":"Corrective repair pending","تعمیر شد؛ منتظر قرائت جدید":"Repaired; awaiting reading",
"بحرانی":"Critical","نیازمند بررسی":"Check","عادی":"Normal","احتمال خرابی":"Failure risk",
"داده سنسوری هنوز دریافت نشده است":"No sensor data yet","ناحیه A · تیپ دستگاه":"Zone A · machine type",
"با شروع شبیه‌سازی، داده‌های واقعی موتور در این بخش نمایش داده می‌شوند.":"Simulated engine data appears here once a run starts.",
"سرعت چرخش":"Speed","گشتاور":"Torque","فرسودگی ابزار":"Tool wear","توان":"Power","دمای محیط":"Air temp","دمای فرایند":"Process temp",
"اختلاف دما":"Temp difference","تنش ابزار":"Tool strain","تأیید تعمیر دستگاه":"Approve maintenance",
"تعداد گام‌ها را مشخص کنید.":"Enter the number of steps.","تعداد گام باید عدد صحیح باشد.":"Steps must be a whole number.",
"تعداد گام باید بین ۱ و ":"Steps must be between 1 and "," باشد.":".",
"اجرای کنترل‌شده · ":"Controlled run · "," گام · Seed = ۱":" steps · Seed = 1",
"اجرای جدید با ":"New run started with "," گام آغاز شد.":" steps.",
"شروع شبیه‌سازی ناموفق بود: ":"Could not start: ","شبیه‌سازی متوقف شد.":"Simulation paused.","توقف موقت انجام نشد: ":"Could not pause: ",
"ادامه شبیه‌سازی آغاز شد.":"Simulation resumed.","ادامه اجرا ممکن نیست: ":"Cannot resume: ",
"اجرای جاری متوقف و در تاریخچه ثبت شد.":"Run stopped and saved.","توقف کامل انجام نشد: ":"Could not stop: ",
"دستی":"manual","خودکار":"automatic","سیاست تعمیرات به حالت ":"Maintenance policy set to "," تغییر کرد.":".",
"تغییر سیاست تعمیرات انجام نشد: ":"Could not change policy: ","سرعت انتخاب‌شده نامعتبر است: ":"Invalid speed: ",
"سرعت اجرای شبیه‌سازی تغییر کرد.":"Simulation speed changed.","تغییر سرعت انجام نشد: ":"Could not change speed: ",
"برای این دستگاه تعمیر در انتظار تأیید وجود ندارد.":"No pending maintenance for this machine.","اپراتور":"Operator",
"تعمیر دستگاه ":"Maintenance for "," تأیید و ثبت شد.":" approved and recorded.","ثبت تعمیر انجام نشد: ":"Could not record: ",
"فرز ":"Mill ","ناحیه ":"Zone "," · تیپ ":" · type ","گام ":"Step "," از ":" of ","فرسودگی: ":"Wear: "," دقیقه · ":" min · ","شماره ابزار: ":"Tool #",
"این اجرا بسته شده است؛ تعمیر معطل‌مانده دیگر قابل ثبت نیست.":"This run is closed; pending maintenance can no longer be recorded.",
"پیشگیرانه":"Preventive","اصلاحی":"Corrective","تعمیر ":""," برای این دستگاه در انتظار تأیید اپراتور است.":" maintenance is awaiting operator approval.",
"ریسک و داده‌های نمایش‌داده‌شده مربوط به قبل از تعمیر هستند.":"Risk and readings shown are from before the repair.",
"دستگاه متوقف است؛ تعمیر آن باید توسط اپراتور تأیید شود.":"Machine stopped; an operator must approve the repair.",
"آخرین داده مربوط به گام ":"Latest reading is from step "," است.":".",
"با شروع شبیه‌سازی، داده‌های سنسوری و ریسک پیش‌بینی‌شده نمایش داده می‌شوند.":"Sensor readings and estimated risk appear once a run starts.",
"همه دستگاه‌ها متوقف‌اند؛ پس از تأیید تعمیر دستگاه‌های معطل، اجرا را ادامه دهید.":"All machines are stopped. Approve pending repairs, then resume.",
"هشدار":"Warning","اطلاع":"Info",
"خرابی فیزیکی تشخیص داده شد و تعمیر اصلاحی خودکار اجرا شد.":"Physical failure detected; automatic corrective repair performed.",
"تعمیر پیشگیرانه به‌صورت خودکار اجرا شد.":"Preventive maintenance performed automatically.",
"خرابی فیزیکی تشخیص داده شد؛ دستگاه متوقف و منتظر تعمیر است.":"Physical failure detected; machine stopped, awaiting repair.",
"ریسک از آستانه عبور کرده؛ تعمیر پیشگیرانه نیازمند تأیید اپراتور است.":"Risk crossed the threshold; preventive maintenance needs operator approval.",
"ریسک دستگاه وارد محدوده نیازمند بررسی شده است.":"Machine risk entered the check range.",
"روند دستگاه منتخب":"Selected machine trend","ریسک (٪)":"Risk (%)","آستانه":"Threshold",
}
_ORDER = sorted(EN, key=len, reverse=True)
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٫٬٪−", "0123456789.,%-")


def translate(text: str, lang: str) -> str:
    if lang == "fa":
        return text
    if text in EN:
        return EN[text]
    for source in _ORDER:
        text = text.replace(source, EN[source])
    return text.translate(_DIGITS)
