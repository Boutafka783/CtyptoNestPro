#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""يحدّث صفحة /privacy في index.js (الخادم) ويضبط بريد الدعم الافتراضي.

الاستعمال:  python3 patch_privacy.py index.js
يحفظ نسخة احتياطية index.js.bak ثم يعدّل الملف نفسه.
"""
import re
import shutil
import sys
from pathlib import Path

EMAIL = "tijara6@gmail.com"

NEW_ROUTE = r"""app.get('/privacy', (req, res) => {
    const n = escHtml(APP_NAME);
    sendLegal(res, legalPage(n + ' — سياسة الخصوصية / Privacy Policy',
        '<h1>' + n + ' — سياسة الخصوصية</h1>' +
        '<p>آخر تحديث: 10 نوفمبر 2026.</p>' +
        '<p><b>الجهة المشغلة:</b> Tawfik (مطوّر فردي)، تونس. ' + CONTACT_AR + '</p>' +
        '<h2>ما الذي نعالجه</h2><ul>' +
        '<li><b>محتوى الطلبات:</b> النصوص والصور والصوت التي ترسلها إلى المساعد تُرسَل إلى خوادمنا ثم إلى مزوّدي الذكاء الاصطناعي (Google Gemini وOpenAI وAnthropic حسب المحرك) لتوليد الرد. لا ترسل معلومات حساسة.</li>' +
        '<li><b>توليد الفيديو والموسيقى والصور:</b> عند طلبك التوليد يُرسَل وصفك (وأي صورة أو صوت ترفقه) إلى مزوّدي التوليد الذين نستعين بهم، مثل Replicate وAgnes AI وHugging Face، ثم تُحفظ النتيجة مرتبطة بمعرّف جهازك لتسليمها لك.</li>' +
        '<li><b>الردود مُنشأة بالذكاء الاصطناعي</b> وقد تحتوي أخطاء. يمكنك الإبلاغ عن أي رد من داخل التطبيق.</li>' +
        '<li><b>المعرّفات:</b> معرّف الجهاز ومفتاح الترخيص ورصيد النقاط لربط مشترياتك بجهازك.</li>' +
        '<li><b>المشتريات:</b> تتم عبر Google Play؛ نحتفظ برمز الشراء ومعرّف المنتج لمنع تكرار منح النقاط ولمكافحة الاحتيال. لا نرى بيانات بطاقتك.</li>' +
        '<li><b>الإشعارات:</b> نستخدم Firebase Cloud Messaging لإعلامك باكتمال المهام.</li>' +
        '<li><b>البلاغات والدوائر المحفوظة:</b> البلاغات التي ترسلها، والدوائر التي تحفظها لمشاركتها بكود.</li></ul>' +
        '<h2>الأذونات على الجهاز</h2><p>يطلب التطبيق الأذونات عند استخدام الميزة المرتبطة بها فقط، ويعرض إفصاحاً واضحاً قبل الطلب:</p><ul>' +
        '<li><b>الميكروفون:</b> للأوامر الصوتية وللاستماع إلى كلمة التنبيه. أثناء عمل الاستماع في الخلفية يظهر إشعار دائم. يتم التعرف على الكلام عبر خدمة الكلام في نظام أندرويد.</li>' +
        '<li><b>الكاميرا:</b> للميزات التي تطلب فيها تحليل ما تراه الكاميرا.</li>' +
        '<li><b>تسجيل الشاشة والتقاطها:</b> لا يبدأ إلا بعد موافقتك على نافذة النظام، ويُستخدم فقط لما طلبته (تسجيل أو تحليل). ما تطلب تحليله قد يُرسَل إلى مزوّدي الذكاء الاصطناعي.</li>' +
        '<li><b>جهات الاتصال:</b> تُقرأ على جهازك فقط للبحث عن الاسم الذي تذكره في أمر اتصال أو رسالة. لا نرفع قائمة جهات اتصالك.</li>' +
        '<li><b>الموقع والبلوتوث والواي فاي القريب:</b> لميزة الربط مع الأجهزة القريبة؛ يشترط أندرويد إذن الموقع لفحص الأجهزة القريبة. لا نجمع موقعك ولا نخزنه.</li>' +
        '<li><b>الإشعارات والمنبهات:</b> لإعلامك بانتهاء المهام ولتشغيل المنبهات والمؤقتات التي تطلبها.</li></ul>' +
        '<h2>المشاركة</h2><p>لا نبيع بياناتك ولا نعرض إعلانات. نشارك المحتوى اللازم فقط مع مزوّدي الذكاء الاصطناعي والتوليد والاستضافة (Firebase/Google Cloud) لتقديم الخدمة. قد تُعالَج البيانات في دول غير تونس بحسب مواقع خوادم هؤلاء المزوّدين.</p>' +
        '<h2>الأمان</h2><p>تُنقل البيانات بين التطبيق وخوادمنا عبر اتصال مشفّر (HTTPS)، ونستخدم تدابير أمنية معقولة لحمايتها.</p>' +
        '<h2>الاحتفاظ والحذف</h2><p>نحتفظ بالبيانات المرتبطة بجهازك حتى تطلب حذفها، ونحذفها خلال 30 يوماً كحد أقصى من الطلب. لحذفها: <a href="/delete-data">صفحة حذف البيانات</a>. سجلات الشراء المطلوبة لمنع الاحتيال والالتزامات القانونية قد نحتفظ بها.</p>' +
        '<h2>الأطفال</h2><p>التطبيق غير موجّه للأطفال دون 13 عاماً.</p>' +
        '<section class="en" dir="ltr"><h1>' + n + ' — Privacy Policy</h1><p>Last updated: 10 November 2026.</p>' +
        '<p><b>Operator:</b> Tawfik (individual developer), Tunisia. ' + CONTACT_EN + '</p>' +
        '<h2>What we process</h2><ul>' +
        '<li><b>Request content:</b> text, images and audio you send to the assistant are sent to our servers and then to AI providers (Google Gemini, OpenAI, Anthropic, depending on the engine) to produce a reply. Do not send sensitive information.</li>' +
        '<li><b>Video, music and image generation:</b> when you request generation, your prompt (and any image or audio you attach) is sent to the generation providers we use, such as Replicate, Agnes AI and Hugging Face, and the result is stored against your device ID so we can deliver it.</li>' +
        '<li><b>Replies are AI-generated</b> and may contain mistakes. You can report any reply inside the app.</li>' +
        '<li><b>Identifiers:</b> device ID, license key and credit balance, to tie your purchases to your device.</li>' +
        '<li><b>Purchases:</b> handled by Google Play; we keep the purchase token and product ID to prevent duplicate credit grants and fraud. We never see your card details.</li>' +
        '<li><b>Notifications:</b> Firebase Cloud Messaging tells you when jobs finish.</li>' +
        '<li><b>Reports and saved circuits:</b> reports you submit and circuits you save to share by code.</li></ul>' +
        '<h2>Device permissions</h2><p>The app asks for permissions only when you use the related feature, with a clear on-screen disclosure first:</p><ul>' +
        '<li><b>Microphone:</b> for voice commands and wake-word listening. A persistent notification is shown while background listening runs. Speech recognition is done by the Android system speech service.</li>' +
        '<li><b>Camera:</b> for features where you ask the assistant to analyse what the camera sees.</li>' +
        '<li><b>Screen capture and recording:</b> starts only after you approve the system prompt and is used only for what you asked (recording or analysis). Content you ask to analyse may be sent to AI providers.</li>' +
        '<li><b>Contacts:</b> read on your device only to look up the name you mention in a call or message command. We do not upload your contact list.</li>' +
        '<li><b>Location, Bluetooth and nearby Wi-Fi:</b> for linking with nearby devices; Android requires the location permission to scan for nearby devices. We do not collect or store your location.</li>' +
        '<li><b>Notifications and alarms:</b> to tell you when tasks finish and to run the alarms and timers you request.</li></ul>' +
        '<h2>Sharing</h2><p>We do not sell your data and show no ads. We share only what is needed with AI, generation and hosting providers (Firebase/Google Cloud) to run the service. Data may be processed in countries other than Tunisia, depending on where those providers operate.</p>' +
        '<h2>Security</h2><p>Data travels between the app and our servers over encrypted connections (HTTPS), and we use reasonable security measures to protect it.</p>' +
        '<h2>Retention and deletion</h2><p>Data tied to your device is kept until you ask us to delete it, and we delete it within 30 days at most of the request: see the <a href="/delete-data">data deletion page</a>. Purchase records needed for fraud prevention and legal duties may be retained.</p>' +
        '<h2>Children</h2><p>The app is not directed to children under 13.</p></section>'));
});"""


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("الاستعمال: python3 patch_privacy.py index.js")
    path = Path(sys.argv[1])
    src = path.read_text(encoding="utf-8")

    start = src.find("app.get('/privacy', (req, res) => {")
    if start < 0:
        sys.exit("لم أجد مسار /privacy في الملف. لم يُعدَّل شيء.")
    end_m = re.compile(r"^\}\);[ \t]*$", re.M).search(src, start)
    if not end_m:
        sys.exit("لم أجد نهاية مسار /privacy. لم يُعدَّل شيء.")
    out = src[:start] + NEW_ROUTE + src[end_m.end():]

    old_email = "const SUPPORT_EMAIL = (process.env.SUPPORT_EMAIL || '').trim();"
    new_email = "const SUPPORT_EMAIL = (process.env.SUPPORT_EMAIL || '%s').trim();" % EMAIL
    if old_email in out:
        out = out.replace(old_email, new_email, 1)
        print("[+] بريد الدعم الافتراضي:", EMAIL)
    else:
        print("[!] لم أجد سطر SUPPORT_EMAIL كما هو؛ اضبط المتغير على Render يدوياً.")

    shutil.copyfile(path, str(path) + ".bak")
    path.write_text(out, encoding="utf-8")
    print("[+] تم تحديث /privacy. النسخة الاحتياطية:", str(path) + ".bak")


if __name__ == "__main__":
    main()
