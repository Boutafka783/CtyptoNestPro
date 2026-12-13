# -*- coding: utf-8 -*-
"""
mech_patch.py (النسخة الميكانيكية المتقدمة V2)
يولّد المختبر الميكانيكي كاملاً + إصلاحات mech_fix.js:
  - نواة ديناميكية (mech_dynamics.js + زر 🧪 ديناميكا، مفعّلة افتراضياً): عزم وقصور حقيقيان للمحرك والتروس والمخروطي والدودي (قفل ذاتي) والجريدة والسقاطة والحدافة والفرامل
  - فيزياء فعلية: سير ناقل، سقاطة، لسان سقاطة، جنيف، توربين، مشفّر، مسمار حركة، قابض، ذراع روبوت
  - وسم القطع الشكلية بصدق وحذف التلميحات الكاذبة
  - تراجع/إعادة متعدد، تصدير/استيراد JSON، حفظ حقول إضافية
  - تحسين أداء الرسم، وإصلاح الأسماء المكررة
  - أدوات قياس حقيقية (measure_tools.js): قدمة، شريط، منقلة، ميزان ماء، سرعة دوران، مؤشر اختبار، عزم، ليزر
  - مقاومة المواد (mech_strength.js): إجهاد السن (لويس) والعمود (فون ميزس)، معامل أمان، تشوّه دائم، كسر، كلل S-N ومينر، وزر 🔬
  - حزمة قطع حقيقية (mech_real.js): 64 قطعة كانت شكلية صارت على نماذج فيزيائية فعلية (ترس، نابض مخمّد، فرامل، قابض، وصلة أعمدة جديدة)
إضافة V3: مصمم النقل الميكانيكي (mech_design.js): معالج تصميم + مكتبة معايير/مواد + تقرير BOM (CSV/HTML) + رسم DXF بالأبعاد، وزر 📈 إظهار/إخفاء الرسوم.
إضافة V2: مكتب تحليل ميكانيكي (محامل، أعمدة، عوارض، انبعاج، اهتزازات، هيدروليك، تمدد حراري).
للاختبار فقط (دون تعديل المشروع): python3 mech_patch.py --test
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.environ.get("PROJECT_DIR", ".")
PKG_DIR = os.path.join(ROOT, "app", "src", "main", "java", "com", "zevorix", "assistant")
ASSETS_DIR = os.path.join(ROOT, "app", "src", "main", "assets")
MAIN_SCREEN = os.path.join(PKG_DIR, "ui", "MainScreen.kt")
MANIFEST = os.path.join(ROOT, "app", "src", "main", "AndroidManifest.xml")
MECH_HTML_PATH = os.path.join(ASSETS_DIR, "mech_sim.html")
MECH_ACTIVITY_PATH = os.path.join(PKG_DIR, "MechSimulatorActivity.kt")

# ==============================================================================
# 1. mech_sim.html  (واجهة المختبر الميكانيكي)
# ==============================================================================
MECH_HTML = r'''<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
<title>Mechanical Lab</title>
<link rel="stylesheet" href="mech_style.css">
</head>
<body>
<header>
  <h1>المختبر الميكانيكي ⚙️</h1>
  <label>g <input id="gs" type="range" min="0" max="20" step="0.1" value="9.8" oninput="setG(this.value)"><span id="gv">9.8</span></label>
  <button id="btnPause" onclick="togglePause()">⏸</button>
  <button class="" id="zx-lang" type="button" data-zx-skip onclick="zxToggle()">🌐 EN</button>
  <button id="btnToolsToggle" type="button" data-zx-skip aria-expanded="false" aria-controls="mechTools" onclick="toggleMechTools()">🧰 الأدوات ▼</button>
  <button id="btnClose" onclick="if(window.Android&&Android.close){Android.close();}else{history.back();}">✕</button>
</header>

<!-- حاوية الأدوات الجديدة -->
<div class="toolbar-container" id="mechTools" style="display:none">
  <div class="toolbar" id="tools">
    <button onclick="addBody('motor')">+ محرك</button>
    <button onclick="addBody('dc_motor')">+ محرك DC</button>
    <button onclick="addBody('gear')">+ ترس</button>
    <button onclick="addBody('worm')">+ ترس دودي</button>
    <button onclick="addBody('bevel')">+ ترس مخروطي</button>
    <button onclick="addBody('flywheel')">+ حدافة</button>
    <button onclick="addBody('pulley')">+ بكرة</button>
    <button onclick="addBody('spring')">+ نابض</button>
    <button onclick="addBody('ball')">+ كرة</button>
    <button onclick="addBody('weight')">+ ثقل</button>
    <button onclick="addBody('pendulum')">+ بندول</button>
    <button onclick="addBody('wheel')">+ عجلة</button>
    <button onclick="addBody('rod')">+ ذراع</button>
    <button onclick="addBody('rack')">+ جريدة</button>
    <button onclick="addBody('belt')">+ حزام</button>
    <button onclick="addBody('chain')">+ سلسلة</button>
    <button onclick="addBody('pump')">+ مضخة</button>
    <button onclick="addBody('piston')">+ مكبس</button>
    <button onclick="addBody('valve')">+ صمام</button>
    <button onclick="addBody('reservoir')">+ خزان</button>
    <button onclick="addBody('actuator')">+ مشغل خطي</button>
    <button onclick="addBody('cam')">+ كامة</button>
    <button onclick="addBody('crank')">+ عمود مرفق</button>
    <button onclick="addBody('slider')">+ منزلق</button>
    <button onclick="addBody('anchor')">+ مسمار تثبيت</button>
    <button onclick="addBody('beam')">+ عارضة</button>
    <button onclick="addBody('limit_switch')">+ مفتاح حدي</button>
    <button class="danger" onclick="delSel()">حذف المحدد</button>
    <button class="danger" onclick="clearAll()">مسح</button>
  </div>
  
  <div class="toolbar" id="tools3">
    <button onclick="addBody('gripper')">+ قابض</button>
    <button onclick="addBody('conveyor')">+ سير ناقل</button>
    <button onclick="addBody('lead_screw')">+ مسمار حركة</button>
    <button onclick="addBody('differential')">+ ترس تفاضلي</button>
    <button onclick="addBody('shock_absorber')">+ ممتص صدمات</button>
    <button onclick="addBody('steering')">+ توجيه</button>
    <button onclick="addBody('universal_joint')">+ مفصل عام</button>
    <button onclick="addBody('clutch')">+ قابض احتكاكي</button>
    <button onclick="addBody('ratchet')">+ سقاطة</button>
    <button onclick="addBody('pawl')">+ لسان سقاطة</button>
    <button onclick="addBody('geneva')">+ آلية جنيف</button>
    <button onclick="addBody('escapement')">+ ميزان ساعة</button>
    <button onclick="addBody('flyball_governor')">+ منظم طرد مركزي</button>
    <button onclick="addBody('propeller')">+ مروحة</button>
    <button onclick="addBody('turbine')">+ توربين</button>
    <button onclick="addBody('windmill')">+ طاحونة</button>
    <button onclick="addBody('encoder')">+ مشفّر</button>
    <button onclick="addBody('pressure_gauge')">+ مقياس ضغط</button>
    <button onclick="addBody('dynamometer')">+ مقياس قوة</button>
  </div>

  <div class="toolbar" id="tools4">
    <button onclick="addBody('bearing')">+ محمل كروي</button>
    <button onclick="addBody('bearing_block')">+ بيت محمل</button>
    <button onclick="addBody('shaft')">+ عمود دوران</button>
    <button onclick="addBody('coupling')">+ وصلة عمود</button>
    <button onclick="addBody('brake')">+ فرامل</button>
    <button onclick="addBody('disc_brake')">+ قرص فرامل</button>
    <button onclick="addBody('gearbox')">+ علبة تروس</button>
    <button onclick="addBody('planetary_gear')">+ ترس كوكبي</button>
    <button onclick="addBody('chain_sprocket')">+ عجلة جنزير</button>
    <button onclick="addBody('idler')">+ ترس وسيط</button>
    <button onclick="addBody('tensioner')">+ شداد حزام</button>
    <button onclick="addBody('belt_tensioner')">+ بكرة شداد</button>
    <button onclick="addBody('hydraulic_cylinder')">+ أسطوانة هيدروليكية</button>
    <button onclick="addBody('hydraulic_motor')">+ محرك هيدروليكي</button>
    <button onclick="addBody('filter')">+ مرشح زيت</button>
    <button onclick="addBody('oil_cooler')">+ مبرد زيت</button>
    <button onclick="addBody('heat_exchanger')">+ مبادل حراري</button>
    <button onclick="addBody('fan')">+ مروحة تبريد</button>
    <button onclick="addBody('radiator')">+ مشعاع</button>
    <button onclick="addBody('compressor')">+ ضاغط هواء</button>
    <button onclick="addBody('air_tank')">+ خزان هواء</button>
    <button onclick="addBody('regulator')">+ منظم ضغط</button>
    <button onclick="addBody('lubricator')">+ مزيت</button>
    <button onclick="addBody('flow_meter')">+ مقياس تدفق</button>
    <button onclick="addBody('thermometer')">+ مقياس حرارة</button>
    <button onclick="addBody('spring_damper')">+ مخمّد نابضي</button>
    <button onclick="addBody('torsion_spring')">+ نابض لوي</button>
    <button onclick="addBody('counterweight')">+ ثقل موازن</button>
    <button onclick="addBody('hinge')">+ مفصلة</button>
    <button onclick="addBody('linear_rail')">+ سكة خطية</button>
    <button onclick="addBody('linear_bearing')">+ محمل خطي</button>
    <button onclick="addBody('shaft_support')">+ دعامة عمود</button>
    <button onclick="addBody('mechanical_seal')">+ مانع تسرب</button>
    <button onclick="addBody('gasket')">+ حشية</button>
    <button onclick="addBody('filter_screen')">+ شبكة ترشيح</button>
    <button onclick="addBody('exhaust')">+ مخرج عادم</button>
    <button onclick="addBody('intake')">+ مدخل هواء</button>
    <button onclick="addBody('combustion_chamber')">+ غرفة احتراق</button>
    <button onclick="addBody('cam_follower')">+ تابع كامة</button>
    <button onclick="addBody('eccentric')">+ لامركزي</button>
    <button onclick="addBody('vibration_motor')">+ محرك اهتزاز</button>
    <button onclick="addBody('load_cell')">+ خلية وزن</button>
    <button onclick="addBody('clamp')">+ ملزمة تثبيت</button>
    <button onclick="addBody('vise')">+ منجلة</button>
    <button onclick="addBody('drill')">+ مثقاب</button>
    <button onclick="addBody('saw')">+ منشار</button>
    <button onclick="addBody('lathe')">+ مخرطة</button>
    <button onclick="addBody('gear_sensor')">+ حساس ترس</button>
  </div>

  <div class="toolbar" id="tools5">
    <button onclick="addBody('servo_motor')">+ محرك سيرفو</button>
    <button onclick="addBody('stepper_motor')">+ محرك خطوي</button>
    <button onclick="addBody('generator')">+ مولد كهربائي</button>
    <button onclick="addBody('alternator')">+ مولد تيار متناوب</button>
    <button onclick="addBody('starter_motor')">+ محرك بادئ</button>
    <button onclick="addBody('solenoid')">+ ملف لولبي</button>
    <button onclick="addBody('electromagnet')">+ مغناطيس كهربائي</button>
    <button onclick="addBody('linear_actuator')">+ مشغل خطي كهربائي</button>
    <button onclick="addBody('ball_screw')">+ لولب كروي</button>
    <button onclick="addBody('telescopic_rail')">+ سكة تلسكوبية</button>
    <button onclick="addBody('guide_rail')">+ دليل خطي</button>
    <button onclick="addBody('linear_encoder')">+ مشفّر خطي</button>
    <button onclick="addBody('proximity_sensor')">+ حساس اقتراب</button>
    <button onclick="addBody('photo_sensor')">+ حساس ضوئي</button>
    <button onclick="addBody('temperature_sensor')">+ حساس حرارة</button>
    <button onclick="addBody('flow_control')">+ منظم تدفق</button>
    <button onclick="addBody('check_valve')">+ صمام عدم رجوع</button>
    <button onclick="addBody('relief_valve')">+ صمام تنفيس</button>
    <button onclick="addBody('directional_valve')">+ صمام اتجاهي</button>
    <button onclick="addBody('hydraulic_filter')">+ مرشح هيدروليكي</button>
    <button onclick="addBody('hydraulic_accumulator')">+ مراكم هيدروليكي</button>
    <button onclick="addBody('hydraulic_manifold')">+ مجمع هيدروليكي</button>
    <button onclick="addBody('pneumatic_cylinder')">+ أسطوانة هوائية</button>
    <button onclick="addBody('pneumatic_valve')">+ صمام هوائي</button>
    <button onclick="addBody('vacuum_pump')">+ مضخة تفريغ</button>
    <button onclick="addBody('silencer')">+ كاتم صوت</button>
    <button onclick="addBody('nozzle')">+ فوهة</button>
    <button onclick="addBody('spray_nozzle')">+ فوهة رش</button>
    <button onclick="addBody('sprocket')">+ مسنن سلسلة</button>
    <button onclick="addBody('gear_rack')">+ ترس وجريدة</button>
    <button onclick="addBody('helical_gear')">+ ترس حلزوني</button>
    <button onclick="addBody('internal_gear')">+ ترس داخلي</button>
    <button onclick="addBody('friction_wheel')">+ عجلة احتكاك</button>
    <button onclick="addBody('brake_caliper')">+ كاليبر فرامل</button>
    <button onclick="addBody('disc_coupling')">+ وصلة قرصية</button>
    <button onclick="addBody('flexible_coupling')">+ وصلة مرنة</button>
    <button onclick="addBody('flywheel_clutch')">+ قابض حدافة</button>
    <button onclick="addBody('oil_pump')">+ مضخة زيت</button>
    <button onclick="addBody('water_pump')">+ مضخة ماء</button>
    <button onclick="addBody('lubrication_unit')">+ وحدة تزييت</button>
    <button onclick="addBody('filter_dryer')">+ مجفف ومرشح هواء</button>
    <button onclick="addBody('pneumatic_regulator')">+ منظم هواء</button>
    <button onclick="addBody('pressure_switch')">+ مفتاح ضغط</button>
    <button onclick="addBody('flow_switch')">+ مفتاح تدفق</button>
    <button onclick="addBody('thermostat')">+ منظم حرارة</button>
    <button onclick="addBody('cooling_coil')">+ ملف تبريد</button>
    <button onclick="addBody('condenser')">+ مكثف</button>
    <button onclick="addBody('evaporator')">+ مبخر</button>
    <button onclick="addBody('combustion_engine')">+ محرك احتراق</button>
    <button onclick="addBody('crankshaft')">+ عمود مرفق المحرك</button>
    <button onclick="addBody('camshaft')">+ عمود كامات</button>
    <button onclick="addBody('connecting_rod')">+ ذراع توصيل</button>
    <button onclick="addBody('cylinder_head')">+ رأس أسطوانة</button>
    <button onclick="addBody('piston_ring')">+ حلقة مكبس</button>
    <button onclick="addBody('fuel_injector')">+ حاقن وقود</button>
    <button onclick="addBody('air_filter')">+ مرشح هواء</button>
    <button onclick="addBody('muffler')">+ كاتم عادم</button>
    <button onclick="addBody('exhaust_manifold')">+ مجمع عادم</button>
    <button onclick="addBody('differential_lock')">+ قفل تفاضلي</button>
    <button onclick="addBody('cv_joint')">+ مفصل سرعة ثابتة</button>
    <button onclick="addBody('torsion_bar')">+ قضيب التواء</button>
    <button onclick="addBody('leaf_spring')">+ نابض ورقي</button>
    <button onclick="addBody('coilover')">+ ممتص صدمات لولبي</button>
    <button onclick="addBody('rubber_mount')">+ قاعدة مطاطية</button>
    <button onclick="addBody('vibration_isolator')">+ عازل اهتزاز</button>
    <button onclick="addBody('load_hook')">+ خطاف حمولة</button>
    <button onclick="addBody('chain_block')">+ رافعة سلسلة</button>
    <button onclick="addBody('winch')">+ ونش</button>
    <button onclick="addBody('hoist')">+ رافعة</button>
    <button onclick="addBody('scissor_lift')">+ رافعة مقصية</button>
    <button onclick="addBody('hydraulic_jack')">+ رافعة هيدروليكية</button>
    <button onclick="addBody('clamp_cylinder')">+ أسطوانة تثبيت</button>
    <button onclick="addBody('linear_gripper')">+ قابض خطي</button>
    <button onclick="addBody('rotary_table')">+ منضدة دوارة</button>
    <button onclick="addBody('indexing_table')">+ منضدة تقسيم</button>
    <button onclick="addBody('turntable_bearing')">+ محمل منضدة دوارة</button>
    <button onclick="addBody('workpiece')">+ قطعة تشغيل</button>
    <button onclick="addBody('tool_holder')">+ حامل أداة</button>
    <button onclick="addBody('milling_cutter')">+ قاطع تفريز</button>
    <button onclick="addBody('grinding_wheel')">+ قرص تجليخ</button>
    <button onclick="addBody('drill_chuck')">+ ظرف مثقاب</button>
    <button onclick="addBody('gear_hob')">+ قاطع تروس</button>
    <button onclick="addBody('welding_torch')">+ شعلة لحام</button>
    <button onclick="addBody('cnc_spindle')">+ مغزل CNC</button>
    <button onclick="addBody('coolant_tank')">+ خزان سائل تبريد</button>
    <button onclick="addBody('chip_conveyor')">+ ناقل رايش</button>
    <button onclick="addBody('machine_guard')">+ حاجز آلة</button>
    <button onclick="addBody('safety_interlock')">+ قفل أمان</button>
    <button onclick="addBody('emergency_stop')">+ إيقاف طوارئ</button>
    <button onclick="addBody('control_panel')">+ لوحة تحكم</button>
  </div>



  <div class="toolbar" id="tools7">
    <!-- حزمة ميكانيكية إضافية: مثبتات ومحامل ونقل حركة وهيدروليك وتصنيع وروبوتات -->
    <button onclick="addBody('hex_bolt')">+ مسمار سداسي الرأس</button>
    <button onclick="addBody('socket_head_bolt')">+ مسمار ألن</button>
    <button onclick="addBody('countersunk_screw')">+ مسمار غاطس</button>
    <button onclick="addBody('set_screw')">+ مسمار تثبيت جانبي</button>
    <button onclick="addBody('shoulder_bolt')">+ مسمار كتف</button>
    <button onclick="addBody('eye_bolt')">+ مسمار حلقي</button>
    <button onclick="addBody('wing_nut')">+ صامولة فراشة</button>
    <button onclick="addBody('lock_nut')">+ صامولة قفل</button>
    <button onclick="addBody('castle_nut')">+ صامولة تاجية</button>
    <button onclick="addBody('rivet')">+ برشام</button>
    <button onclick="addBody('blind_rivet')">+ برشام أعمى</button>
    <button onclick="addBody('dowel_pin')">+ دبوس توجيه</button>
    <button onclick="addBody('taper_pin')">+ دبوس مخروطي</button>
    <button onclick="addBody('roll_pin')">+ دبوس زنبركي</button>
    <button onclick="addBody('clevis_pin')">+ دبوس شوكة</button>
    <button onclick="addBody('shim_plate')">+ صفيحة معايرة</button>
    <button onclick="addBody('wear_plate')">+ صفيحة مقاومة تآكل</button>
    <button onclick="addBody('gusset_plate')">+ صفيحة تقوية</button>
    <button onclick="addBody('stiffener')">+ دعامة تقوية</button>
    <button onclick="addBody('support_column')">+ عمود دعم</button>
    <button onclick="addBody('i_beam')">+ عارضة I</button>
    <button onclick="addBody('t_slot_extrusion')">+ قطاع ألمنيوم T</button>
    <button onclick="addBody('profile_connector')">+ وصلة قطاعات</button>
    <button onclick="addBody('corner_connector')">+ وصلة زاوية</button>
    <button onclick="addBody('anti_vibration_mount')">+ قاعدة مانعة للاهتزاز</button>
    <button onclick="addBody('shock_mount')">+ حامل صدمات</button>
    <button onclick="addBody('angular_contact_bearing')">+ محمل تماس زاوي</button>
    <button onclick="addBody('tapered_roller_bearing')">+ محمل مخروطي</button>
    <button onclick="addBody('crossed_roller_bearing')">+ محمل بكرات متصالبة</button>
    <button onclick="addBody('linear_guide_carriage')">+ عربة سكة خطية</button>
    <button onclick="addBody('linear_guide_block')">+ كتلة توجيه خطية</button>
    <button onclick="addBody('bearing_housing')">+ مبيت محمل</button>
    <button onclick="addBody('split_bearing_housing')">+ مبيت محمل مشطور</button>
    <button onclick="addBody('bearing_locknut')">+ صامولة قفل محمل</button>
    <button onclick="addBody('oil_seal')">+ مانع تسرب زيتي</button>
    <button onclick="addBody('labyrinth_seal')">+ مانع تسرب متاهة</button>
    <button onclick="addBody('o_ring')">+ حلقة O</button>
    <button onclick="addBody('quad_ring')">+ حلقة رباعية</button>
    <button onclick="addBody('packing_gland')">+ حشوة عمود</button>
    <button onclick="addBody('flange_gasket')">+ حشية شفة</button>
    <button onclick="addBody('hollow_shaft')">+ عمود مجوف</button>
    <button onclick="addBody('stepped_shaft')">+ عمود متدرج</button>
    <button onclick="addBody('eccentric_shaft')">+ عمود لا مركزي</button>
    <button onclick="addBody('splined_hub')">+ محور مسنن داخلي</button>
    <button onclick="addBody('taper_lock_bush')">+ جلبة تثبيت مخروطية</button>
    <button onclick="addBody('shaft_adapter')">+ مهايئ عمود</button>
    <button onclick="addBody('jaw_coupling')">+ قارنة فكّية</button>
    <button onclick="addBody('grid_coupling')">+ قارنة شبكية</button>
    <button onclick="addBody('oldham_coupling')">+ قارنة أولدهام</button>
    <button onclick="addBody('bellows_coupling')">+ قارنة منفاخية</button>
    <button onclick="addBody('disc_pack_coupling')">+ قارنة صفائح</button>
    <button onclick="addBody('chain_coupling')">+ قارنة سلسلة</button>
    <button onclick="addBody('gear_coupling')">+ قارنة تروس</button>
    <button onclick="addBody('fluid_coupling')">+ قارنة مائعة</button>
    <button onclick="addBody('drive_shaft')">+ عمود نقل الحركة</button>
    <button onclick="addBody('propeller_shaft')">+ عمود كردان</button>
    <button onclick="addBody('half_shaft')">+ نصف عمود</button>
    <button onclick="addBody('brake_disc')">+ قرص فرامل السيارة</button>
    <button onclick="addBody('brake_master_cylinder')">+ أسطوانة فرامل رئيسية</button>
    <button onclick="addBody('brake_pedal')">+ دواسة فرامل</button>
    <button onclick="addBody('parking_brake')">+ فرامل يد</button>
    <button onclick="addBody('clutch_fork')">+ شوكة قابض</button>
    <button onclick="addBody('gearbox_housing')">+ غلاف علبة تروس</button>
    <button onclick="addBody('transfer_case')">+ علبة تحويل الحركة</button>
    <button onclick="addBody('reduction_gearbox')">+ علبة تخفيض</button>
    <button onclick="addBody('speed_increaser')">+ علبة زيادة سرعة</button>
    <button onclick="addBody('cycloidal_reducer')">+ مخفض سيكلويدي</button>
    <button onclick="addBody('harmonic_drive')">+ ناقل توافقي</button>
    <button onclick="addBody('idler_gear')">+ ترس وسيط مستقل</button>
    <button onclick="addBody('gear_segment')">+ قطاع ترس</button>
    <button onclick="addBody('gear_housing')">+ مبيت تروس</button>
    <button onclick="addBody('roller_chain')">+ سلسلة بكرات</button>
    <button onclick="addBody('leaf_chain')">+ سلسلة صفائحية</button>
    <button onclick="addBody('silent_chain')">+ سلسلة صامتة</button>
    <button onclick="addBody('chain_master_link')">+ وصلة سلسلة رئيسية</button>
    <button onclick="addBody('v_belt')">+ حزام V</button>
    <button onclick="addBody('timing_pulley')">+ بكرة توقيت</button>
    <button onclick="addBody('rope_pulley')">+ بكرة حبل</button>
    <button onclick="addBody('snatch_block')">+ بكرة رفع جانبية</button>
    <button onclick="addBody('cable_sheave')">+ بكرة كابل</button>
    <button onclick="addBody('belt_scraper')">+ كاشط حزام</button>
    <button onclick="addBody('conveyor_roller')">+ أسطوانة ناقل</button>
    <button onclick="addBody('conveyor_drive_drum')">+ أسطوانة قيادة ناقل</button>
    <button onclick="addBody('conveyor_tail_drum')">+ أسطوانة نهاية ناقل</button>
    <button onclick="addBody('screw_conveyor')">+ ناقل لولبي</button>
    <button onclick="addBody('bucket_elevator')">+ رافعة دلاء</button>
    <button onclick="addBody('vibratory_feeder')">+ مغذي اهتزازي</button>
    <button onclick="addBody('rotary_feeder')">+ مغذي دوار</button>
    <button onclick="addBody('ball_transfer_unit')">+ وحدة كرات نقل</button>
    <button onclick="addBody('rotary_indexer')">+ مقسم دوار</button>
    <button onclick="addBody('barrel_cam')">+ كامة أسطوانية</button>
    <button onclick="addBody('face_cam')">+ كامة وجهية</button>
    <button onclick="addBody('valve_seat')">+ مقعد صمام</button>
    <button onclick="addBody('valve_guide')">+ دليل صمام</button>
    <button onclick="addBody('engine_crankcase')">+ علبة عمود المرفق</button>
    <button onclick="addBody('oil_pickup_tube')">+ أنبوب سحب الزيت</button>
    <button onclick="addBody('piston_pin')">+ بنز مكبس</button>
    <button onclick="addBody('connecting_rod_bearing')">+ محمل ذراع التوصيل</button>
    <button onclick="addBody('harmonic_balancer')">+ موازن اهتزاز المحرك</button>
    <button onclick="addBody('turbocharger_turbine')">+ توربين شاحن توربيني</button>
    <button onclick="addBody('turbocharger_compressor')">+ ضاغط شاحن توربيني</button>
    <button onclick="addBody('wastegate')">+ صمام تنفيس توربو</button>
    <button onclick="addBody('intercooler')">+ مبرد هواء الشحن</button>
    <button onclick="addBody('exhaust_flex_pipe')">+ أنبوب عادم مرن</button>
    <button onclick="addBody('radiator_core')">+ قلب المشعاع</button>
    <button onclick="addBody('expansion_tank')">+ خزان تمدد</button>
    <button onclick="addBody('hydraulic_piston_accumulator')">+ مراكم مكبسي</button>
    <button onclick="addBody('bladder_accumulator')">+ مراكم غشائي</button>
    <button onclick="addBody('hydraulic_circuit_block')">+ كتلة دائرة هيدروليكية</button>
    <button onclick="addBody('hydraulic_quick_disconnect')">+ وصلة فصل هيدروليكية سريعة</button>
    <button onclick="addBody('counterbalance_valve')">+ صمام موازنة حمل</button>
    <button onclick="addBody('load_holding_valve')">+ صمام تثبيت حمل</button>
    <button onclick="addBody('telescopic_hydraulic_cylinder')">+ أسطوانة هيدروليكية تلسكوبية</button>
    <button onclick="addBody('double_rod_cylinder')">+ أسطوانة مزدوجة القضيب</button>
    <button onclick="addBody('rodless_cylinder')">+ أسطوانة بلا قضيب</button>
    <button onclick="addBody('air_motor')">+ محرك هوائي</button>
    <button onclick="addBody('vane_air_motor')">+ محرك هوائي بريش</button>
    <button onclick="addBody('vacuum_generator')">+ مولد تفريغ</button>
    <button onclick="addBody('vacuum_cup_mount')">+ حامل كأس شفط</button>
    <button onclick="addBody('air_bearing')">+ محمل هوائي</button>
    <button onclick="addBody('hydrostatic_bearing')">+ محمل هيدروستاتيكي</button>
    <button onclick="addBody('magnetic_bearing')">+ محمل مغناطيسي</button>
    <button onclick="addBody('tilting_pad_bearing')">+ محمل وسادات مائلة</button>
    <button onclick="addBody('bearing_oil_ring')">+ حلقة تشحيم محمل</button>
    <button onclick="addBody('shaft_grounding_ring')">+ حلقة تأريض عمود</button>
    <button onclick="addBody('keyless_locking_assembly')">+ مجموعة قفل بلا مفتاح</button>
    <button onclick="addBody('shrink_disc')">+ قرص تثبيت انكماشي</button>
    <button onclick="addBody('hydraulic_mounting_nut')">+ صامولة تركيب هيدروليكية</button>
    <button onclick="addBody('blind_flange')">+ شفة عمياء</button>
    <button onclick="addBody('weld_neck_flange')">+ شفة عنق لحام</button>
    <button onclick="addBody('orifice_flange')">+ شفة فتحة قياس</button>
    <button onclick="addBody('spectacle_blind')">+ شريحة عزل نظارية</button>
    <button onclick="addBody('grooved_coupling')">+ قارنة أخدودية</button>
    <button onclick="addBody('pipe_dismantling_joint')">+ وصلة فك أنابيب</button>
    <button onclick="addBody('pipe_repair_clamp')">+ مشبك إصلاح أنبوب</button>
    <button onclick="addBody('expansion_loop')">+ حلقة تمدد أنابيب</button>
    <button onclick="addBody('spring_hanger')">+ علاقة زنبركية</button>
    <button onclick="addBody('constant_load_hanger')">+ علاقة حمل ثابت</button>
    <button onclick="addBody('water_hammer_arrestor')">+ مانع طرق مائي</button>
    <button onclick="addBody('pipe_rack')">+ جسر حوامل أنابيب</button>
    <button onclick="addBody('machine_door')">+ باب آلة</button>
    <button onclick="addBody('telescopic_guard')">+ غطاء تلسكوبي</button>
    <button onclick="addBody('chip_tray')">+ صينية رايش</button>
    <button onclick="addBody('coolant_nozzle')">+ فوهة تبريد آلة</button>
    <button onclick="addBody('machine_leveling_wedge')">+ إسفين تسوية آلة</button>
    <button onclick="addBody('foundation_bolt')">+ مسمار أساس</button>
    <button onclick="addBody('lathe_chuck_jaw')">+ فك ظرف مخرطة</button>
    <button onclick="addBody('three_jaw_chuck')">+ ظرف ثلاثي الفكوك</button>
    <button onclick="addBody('four_jaw_chuck')">+ ظرف رباعي الفكوك</button>
    <button onclick="addBody('tool_post')">+ حامل أداة مخرطة</button>
    <button onclick="addBody('tailstock_quill')">+ كم غراب متحرك</button>
    <button onclick="addBody('milling_spindle')">+ عمود دوران آلة تفريز</button>
    <button onclick="addBody('tool_changer_arm')">+ ذراع مبدل أدوات</button>
    <button onclick="addBody('tool_magazine')">+ مخزن أدوات CNC</button>
    <button onclick="addBody('dovetail_slide')">+ منزلق ذيل حمامة</button>
    <button onclick="addBody('cable_carrier')">+ سلسلة حمل كابلات</button>
    <button onclick="addBody('slip_ring')">+ حلقة انزلاق</button>
    <button onclick="addBody('mechanical_limit_stop')">+ محدد نهاية ميكانيكي</button>
    <button onclick="addBody('overtravel_stop')">+ مصد تجاوز الحركة</button>
    <button onclick="addBody('safety_edge')">+ حافة أمان حساسة</button>
    <button onclick="addBody('overspeed_trip')">+ قاطع زيادة سرعة</button>
    <button onclick="addBody('mechanical_timer')">+ مؤقت ميكانيكي</button>
    <button onclick="addBody('roller_limit_switch')">+ مفتاح حدي ببكرة</button>
    <button onclick="addBody('lifting_spreader')">+ عارضة توزيع رفع</button>
    <button onclick="addBody('chain_sling')">+ حمالة سلسلة</button>
    <button onclick="addBody('turnbuckle')">+ شداد لولبي</button>
    <button onclick="addBody('hand_winch')">+ ونش يدوي</button>
    <button onclick="addBody('electric_hoist')">+ رافعة كهربائية</button>
    <button onclick="addBody('lever_hoist')">+ رافعة ذراع</button>
    <button onclick="addBody('scissor_platform')">+ منصة رفع مقصية</button>
    <button onclick="addBody('hydraulic_lift_table')">+ طاولة رفع هيدروليكية</button>
    <button onclick="addBody('forklift_fork')">+ شوكة رافعة شوكية</button>
    <button onclick="addBody('marine_rudder')">+ دفة سفينة</button>
    <button onclick="addBody('anchor_windlass')">+ ونش مرساة</button>
    <button onclick="addBody('pto_shaft')">+ عمود مأخذ قدرة</button>
    <button onclick="addBody('plow_share')">+ سكين محراث</button>
    <button onclick="addBody('seed_drill_meter')">+ وحدة توزيع بذور</button>
    <button onclick="addBody('solar_tracker_drive')">+ محرك تتبع شمسي</button>
    <button onclick="addBody('wind_turbine_blade')">+ شفرة توربين رياح</button>
    <button onclick="addBody('electromagnetic_brake')">+ فرامل كهرومغناطيسية</button>
    <button onclick="addBody('eddy_current_brake')">+ فرامل تيارات دوامية</button>
    <button onclick="addBody('mechanical_odometer')">+ عداد مسافة ميكانيكي</button>
    <button onclick="addBody('torque_wrench')">+ مفتاح عزم</button>
    <button onclick="addBody('bearing_puller')">+ ساحب محمل</button>
    <button onclick="addBody('arbor_press')">+ مكبس عمودي يدوي</button>
    <button onclick="addBody('hydraulic_press_frame')">+ هيكل مكبس هيدروليكي</button>
    <button onclick="addBody('die_set')">+ مجموعة قالب</button>
    <button onclick="addBody('extruder_screw')">+ لولب بثق</button>
    <button onclick="addBody('rolling_mill_roll')">+ أسطوانة درفلة</button>
    <button onclick="addBody('wire_straightener')">+ مقوم أسلاك</button>
    <button onclick="addBody('welding_positioner')">+ منصة تدوير لحام</button>
    <button onclick="addBody('welding_fixture')">+ عدة تثبيت لحام</button>
    <button onclick="addBody('modular_fixture_block')">+ كتلة تثبيت معيارية</button>
    <button onclick="addBody('machine_probe')">+ مسبار قياس آلة</button>
    <button onclick="addBody('tool_length_probe')">+ مسبار طول أداة</button>
    <button onclick="addBody('face_mill')">+ قاطع تسوية</button>
    <button onclick="addBody('end_mill')">+ قاطع طرفي</button>
    <button onclick="addBody('thread_mill')">+ قاطع قلاوظ</button>
    <button onclick="addBody('grinding_dresser')">+ مقوم حجر جلخ</button>
    <button onclick="addBody('bandsaw_wheel')">+ عجلة منشار شريطي</button>
    <button onclick="addBody('dust_extraction_hood')">+ غطاء شفط غبار</button>
    <button onclick="addBody('cyclone_separator')">+ فاصل إعصاري</button>
    <button onclick="addBody('centrifugal_compressor')">+ ضاغط طرد مركزي</button>
    <button onclick="addBody('screw_compressor')">+ ضاغط لولبي</button>
    <button onclick="addBody('roots_blower')">+ منفاخ روتس</button>
    <button onclick="addBody('submersible_pump')">+ مضخة غاطسة</button>
    <button onclick="addBody('mechanical_agitator')">+ خلاط ميكانيكي</button>
    <button onclick="addBody('agitator_impeller')">+ ريشة خلاط</button>
    <button onclick="addBody('filter_press_plate')">+ لوح مكبس ترشيح</button>
    <button onclick="addBody('vibrating_screen')">+ غربال اهتزازي</button>
    <button onclick="addBody('rotary_airlock')">+ قفل هوائي دوار</button>
    <button onclick="addBody('conveyor_belt_cleaner')">+ منظف حزام ناقل</button>
    <button onclick="addBody('conveyor_scale')">+ ميزان ناقل</button>
    <button onclick="addBody('industrial_wheel')">+ عجلة صناعية</button>
    <button onclick="addBody('polyurethane_roller')">+ بكرة بولي يوريثان</button>
    <button onclick="addBody('hydraulic_tensioner')">+ شداد هيدروليكي</button>
    <button onclick="addBody('pneumatic_clutch')">+ قابض هوائي</button>
    <button onclick="addBody('mechanical_speed_limiter')">+ محدد سرعة ميكانيكي</button>
    <button onclick="addBody('safety_rope_pull_switch')">+ مفتاح حبل طوارئ</button>
    <button onclick="addBody('grease_gun')">+ مسدس شحم</button>
    <button onclick="addBody('automatic_grease_pump')">+ مضخة شحم آلية</button>
    <button onclick="addBody('bearing_temperature_sensor')">+ حساس حرارة محمل</button>
    <button onclick="addBody('dial_indicator')">+ ساعة قياس</button>
    <button onclick="addBody('vernier_caliper')">+ قدمة ورنية</button>
    <button onclick="addBody('micrometer')">+ ميكرومتر</button>
    <button onclick="addBody('surface_plate')">+ لوح قياس سطحي</button>
    <button onclick="addBody('machine_vise')">+ ملزمة آلة</button>
    <button onclick="addBody('toe_clamp')">+ مشبك قدم</button>
    <button onclick="addBody('t_slot_nut')">+ صامولة مجرى T</button>
    <button onclick="addBody('locating_pin')">+ دبوس تحديد</button>
    <button onclick="addBody('adjustable_support')">+ دعامة قابلة للضبط</button>
    <button onclick="addBody('welding_table')">+ طاولة لحام</button>
    <button onclick="addBody('gas_regulator')">+ منظم غاز</button>
    <button onclick="addBody('hose_reel')">+ بكرة خرطوم</button>
    <button onclick="addBody('tool_balancer')">+ موازن أداة</button>
    <button onclick="addBody('articulated_support_arm')">+ ذراع دعم مفصلية</button>
    <button onclick="addBody('folding_support_leg')">+ رجل دعم قابلة للطي</button>
    <button onclick="addBody('friction_hinge')">+ مفصلة احتكاكية</button>
    <button onclick="addBody('door_closer')">+ غالق باب</button>
    <button onclick="addBody('sliding_door_track')">+ سكة باب منزلق</button>
    <button onclick="addBody('window_regulator')">+ آلية رفع نافذة</button>
    <button onclick="addBody('seat_adjuster')">+ آلية ضبط مقعد</button>
    <button onclick="addBody('magnetic_catch')">+ قفل مغناطيسي</button>
    <button onclick="addBody('toggle_clamp_handle')">+ مقبض مشبك ركبة</button>
    <button onclick="addBody('pipe_wrench')">+ مفتاح أنابيب</button>
    <button onclick="addBody('torque_multiplier')">+ مضاعف عزم</button>
    <button onclick="addBody('induction_bearing_heater')">+ سخان محمل حثي</button>
    <button onclick="addBody('shaft_alignment_tool')">+ أداة محاذاة عمود</button>
    <button onclick="addBody('pulley_alignment_tool')">+ أداة محاذاة بكرات</button>
    <button onclick="addBody('machine_foundation')">+ أساس آلة</button>
    <button onclick="addBody('chemical_anchor')">+ مرساة كيميائية</button>
    <button onclick="addBody('leveling_screw')">+ مسمار تسوية</button>
    <button onclick="addBody('thermal_expansion_slide')">+ منزلق تمدد حراري</button>
    <button onclick="addBody('pipe_spring_support')">+ دعم نابضي لأنبوب</button>
    <button onclick="addBody('hydraulic_adapter')">+ مهايئ هيدروليكي</button>
    <button onclick="addBody('pneumatic_push_in_fitting')">+ وصلة هواء سريعة</button>
    <button onclick="addBody('camlock_coupling')">+ قارنة كاملوك</button>
    <button onclick="addBody('three_way_valve')">+ صمام ثلاثي الاتجاه</button>
    <button onclick="addBody('proportional_valve')">+ صمام تناسبي</button>
    <button onclick="addBody('pneumatic_guided_cylinder')">+ أسطوانة هوائية موجهة</button>
    <button onclick="addBody('pneumatic_rodless_cylinder')">+ أسطوانة هوائية بلا قضيب</button>
    <button onclick="addBody('vacuum_filter')">+ مرشح تفريغ</button>
    <button onclick="addBody('journal_bearing')">+ محمل عمود انزلاقي</button>
    <button onclick="addBody('thrust_pad_bearing')">+ محمل وسادات دفع</button>
    <button onclick="addBody('bearing_cooling_jacket')">+ غلاف تبريد محمل</button>
    <button onclick="addBody('shaft_locking_key')">+ مفتاح قفل عمود</button>
    <button onclick="addBody('withdrawal_sleeve')">+ جلبة سحب</button>
    <button onclick="addBody('threaded_flange')">+ شفة ملولبة</button>
    <button onclick="addBody('pipe_reducer')">+ مخفض قطر أنبوب</button>
    <button onclick="addBody('pipe_hanger')">+ علاقة أنابيب</button>
    <button onclick="addBody('pipe_seismic_brace')">+ دعامة زلزالية أنبوب</button>
    <button onclick="addBody('pipe_insulation_shield')">+ درع عزل أنبوب</button>
    <button onclick="addBody('pipe_manifold')">+ مجمع أنابيب</button>
    <button onclick="addBody('pipe_header')">+ رأس توزيع أنابيب</button>
    <button onclick="addBody('machine_scraper')">+ كاشط مجاري آلة</button>
    <button onclick="addBody('quick_change_toolpost')">+ حامل أداة سريع التبديل</button>
    <button onclick="addBody('ballscrew_nut')">+ صامولة مسمار كروي</button>
    <button onclick="addBody('waterjet_impeller')">+ دافع نفاث مائي</button>
    <button onclick="addBody('tractor_three_point_hitch')">+ وصلة جر ثلاثية</button>
    <button onclick="addBody('irrigation_sprinkler')">+ مرش ري دوار</button>
    <button onclick="addBody('mechanical_tachometer')">+ مقياس سرعة ميكانيكي</button>
    <button onclick="addBody('hydraulic_pullers')">+ ساحب هيدروليكي</button>
    <button onclick="addBody('press_brake_punch')">+ سن مكبس ثني</button>
    <button onclick="addBody('tube_bender_die')">+ قالب ثني أنابيب</button>
    <button onclick="addBody('weld_fume_extractor')">+ شفاط أبخرة لحام</button>
    <button onclick="addBody('air_blow_gun')">+ مسدس نفخ هواء</button>
    <button onclick="addBody('mechanical_float')">+ عوامة ميكانيكية</button>
    <button onclick="addBody('bourdon_tube_gauge')">+ مقياس أنبوب بوردون</button>
    <button onclick="addBody('height_gauge')">+ مقياس ارتفاع</button>
    <button onclick="addBody('gauge_block')">+ كتلة قياس معيارية</button>
    <button onclick="addBody('support_jack')">+ رافعة إسناد</button>
    <button onclick="addBody('pneumatic_toggle_clamp')">+ مشبك ركبة هوائي</button>
    <button onclick="addBody('bearing_separator')">+ فاصل محمل</button>
    <button onclick="addBody('laser_alignment_bracket')">+ حامل محاذاة ليزر</button>
    <button onclick="addBody('pipe_expansion_joint')">+ وصلة تمدد أنبوب</button>
    <button onclick="addBody('hydraulic_rotary_union')">+ وصلة دوارة هيدروليكية</button>
    <button onclick="addBody('pneumatic_logic_valve')">+ صمام منطق هوائي</button>
    <button onclick="addBody('foil_air_bearing')">+ محمل هوائي رقائقي</button>
    <button onclick="addBody('keyless_locking_device')">+ جهاز قفل بلا مفتاح</button>
    <button onclick="addBody('flange_adapter')">+ مهايئ شفة</button>
    <button onclick="addBody('pipe_saddle')">+ سرج أنبوب</button>
    <button onclick="addBody('machine_way_cover')">+ غطاء مجرى آلة</button>
    <button onclick="addBody('tool_changer_carousel')">+ قرص مبدل أدوات</button>
    <button onclick="addBody('rotary_table_drive')">+ محرك طاولة دوارة</button>
    <button onclick="addBody('hydraulic_power_unit')">+ وحدة قدرة هيدروليكية</button>
    <button onclick="addBody('pneumatic_power_unit')">+ وحدة قدرة هوائية</button>
    <button onclick="addBody('centrifugal_separator')">+ فاصل طرد مركزي</button>
    <button onclick="addBody('air_receiver_drain')">+ مصرف خزان هواء</button>
    <button onclick="addBody('pressure_vessel_shell')">+ جسم وعاء ضغط</button>
    <button onclick="addBody('spring_safety_valve')">+ صمام أمان زنبركي</button>
    <button onclick="addBody('pump_baseplate')">+ قاعدة مضخة</button>
    <button onclick="addBody('pump_wear_ring')">+ حلقة تآكل مضخة</button>
    <button onclick="addBody('compressor_aftercooler')">+ مبرد لاحق للضاغط</button>
    <button onclick="addBody('mixing_paddle')">+ مجداف خلط</button>
    <button onclick="addBody('screen_mesh')">+ شبكة غربال</button>
    <button onclick="addBody('silo_slide_gate')">+ بوابة منزلقة للصومعة</button>
    <button onclick="addBody('conveyor_impact_bed')">+ سرير امتصاص صدمات ناقل</button>
    <button onclick="addBody('idler_stand')">+ حامل بكرات وسيطة</button>
    <button onclick="addBody('automatic_chain_tensioner')">+ شداد سلسلة آلي</button>
    <button onclick="addBody('overspeed_governor')">+ منظم زيادة سرعة</button>
    <button onclick="addBody('emergency_pull_cord')">+ حبل إيقاف طوارئ</button>
    <button onclick="addBody('oil_sampling_valve')">+ صمام أخذ عينة زيت</button>
    <button onclick="addBody('mechanical_level_switch')">+ مفتاح مستوى ميكانيكي</button>
    <button onclick="addBody('differential_pressure_gauge')">+ مقياس فرق ضغط</button>
    <button onclick="addBody('spring_scale')">+ ميزان زنبركي</button>
    <button onclick="addBody('height_micrometer')">+ ميكرومتر ارتفاع</button>
    <button onclick="addBody('rotary_vise')">+ ملزمة دوارة</button>
    <button onclick="addBody('diamond_pin')">+ دبوس ماسي</button>
    <button onclick="addBody('fixture_tower')">+ برج تثبيت</button>
    <button onclick="addBody('welding_rotator')">+ مدور لحام</button>
    <button onclick="addBody('flashback_arrestor')">+ مانع رجوع اللهب</button>
    <button onclick="addBody('balancer_reel')">+ بكرة موازنة أدوات</button>
    <button onclick="addBody('torque_hinge')">+ مفصلة عزم</button>
    <button onclick="addBody('sliding_door_roller')">+ بكرة باب منزلق</button>
    <button onclick="addBody('seat_rail')">+ سكة مقعد</button>
    <button onclick="addBody('quarter_turn_latch')">+ قفل ربع دورة</button>
    <button onclick="addBody('chain_wrench')">+ مفتاح سلسلة</button>
    <button onclick="addBody('bearing_heater')">+ سخان محمل</button>
    <button onclick="addBody('vibration_isolator_spring')">+ نابض عزل اهتزاز</button>
    <button onclick="addBody('expansion_anchor')">+ مرساة تمددية</button>
    <button onclick="addBody('pneumatic_elbow_fitting')">+ كوع هواء</button>
    <button onclick="addBody('dry_break_coupling')">+ قارنة فصل جاف</button>
    <button onclick="addBody('four_way_valve')">+ صمام رباعي الاتجاه</button>
    <button onclick="addBody('guided_cylinder')">+ أسطوانة موجهة</button>
    <button onclick="addBody('vacuum_reservoir')">+ خزان تفريغ</button>
    <button onclick="addBody('adapter_sleeve')">+ جلبة محول</button>
    <button onclick="addBody('slip_on_flange')">+ شفة منزلقة</button>
    <button onclick="addBody('pipe_drain_point')">+ نقطة تصريف أنبوب</button>
    <button onclick="addBody('tailstock_center')">+ سن غراب متحرك</button>
    <button onclick="addBody('linear_scale')">+ مسطرة قياس خطية</button>
    <button onclick="addBody('marine_steering_linkage')">+ وصلة توجيه بحرية</button>
    <button onclick="addBody('agricultural_coulter')">+ قرص فتح تربة</button>
    <button onclick="addBody('wind_vane')">+ ريشة اتجاه الرياح</button>
    <button onclick="addBody('mechanical_force_gauge')">+ مقياس قوة ميكانيكي</button>
    <button onclick="addBody('arbor_press_frame')">+ هيكل مكبس عمودي</button>
    <button onclick="addBody('wire_drawing_die')">+ قالب سحب أسلاك</button>
    <button onclick="addBody('welding_rotator_roller')">+ بكرة مدور لحام</button>
    <button onclick="addBody('vacuum_workholding')">+ قاعدة تثبيت بالتفريغ</button>
    <button onclick="addBody('tool_break_sensor')">+ حساس كسر أداة</button>
    <button onclick="addBody('industrial_fan')">+ مروحة صناعية</button>
    <button onclick="addBody('screw_pump')">+ مضخة لولبية</button>
    <button onclick="addBody('static_mixer')">+ خلاط ساكن</button>
    <button onclick="addBody('bucket_wheel')">+ عجلة دلاء</button>
    <button onclick="addBody('conveyor_hopper')">+ قادوس ناقل</button>
    <button onclick="addBody('rubber_roller')">+ بكرة مطاطية</button>
    <button onclick="addBody('spring_loaded_idler')">+ بكرة وسيطة زنبركية</button>
    <button onclick="addBody('mechanical_pressure_switch')">+ مفتاح ضغط ميكانيكي</button>
    <button onclick="addBody('mechanical_thermometer')">+ ميزان حرارة ميكانيكي</button>
    <button onclick="addBody('thread_pitch_gauge')">+ مقياس خطوة قلاوظ</button>
    <button onclick="addBody('modular_vise')">+ ملزمة معيارية</button>
    <button onclick="addBody('workholding_v_block')">+ كتلة V تثبيت</button>
    <button onclick="addBody('agricultural_tine')">+ سن عزاقة</button>
    <button onclick="addBody('anemometer_cup')">+ كؤوس مقياس الرياح</button>
    <button onclick="addBody('mechanical_power_takeoff')">+ مأخذ قدرة ميكانيكي</button>
    <button onclick="addBody('hydraulic_hand_pump')">+ مضخة يدوية هيدروليكية</button>
    <button onclick="addBody('rotary_lobe_pump')">+ مضخة فصوص دوارة</button>
    <button onclick="addBody('mechanical_agitator_shaft')">+ عمود خلاط ميكانيكي</button>
    <button onclick="addBody('filter_bag_housing')">+ بيت كيس ترشيح</button>
    <button onclick="addBody('rotary_screen')">+ غربال دوار</button>
    <button onclick="addBody('conveyor_skirt')">+ حاجز جانبي للناقل</button>
    <button onclick="addBody('nip_roller')">+ بكرة ضغط</button>
    <button onclick="addBody('electromagnetic_clutch')">+ قابض كهرومغناطيسي</button>
    <button onclick="addBody('mechanical_door_interlock')">+ قفل باب ميكانيكي</button>
    <button onclick="addBody('lubrication_metering_valve')">+ صمام قياس تشحيم</button>
    <button onclick="addBody('float_level_gauge')">+ مقياس مستوى عوامة</button>
    <button onclick="addBody('vernier_height_gauge')">+ مقياس ارتفاع ورني</button>
    <button onclick="addBody('adjustable_vise')">+ ملزمة قابلة للضبط</button>
    <button onclick="addBody('fixture_locator')">+ محدد موضع قطعة</button>
    <button onclick="addBody('gas_cylinder_cart')">+ عربة أسطوانة غاز</button>
    <button onclick="addBody('overhead_tool_rail')">+ سكة أدوات علوية</button>
    <button onclick="addBody('piano_hinge')">+ مفصلة بيانو</button>
    <button onclick="addBody('window_lifter_motor')">+ محرك رافع نافذة</button>
    <button onclick="addBody('compression_latch')">+ قفل ضغط</button>
    <button onclick="addBody('impact_socket')">+ لقمة صدمات</button>
    <button onclick="addBody('soft_foot_shim')">+ صفيحة تصحيح قدم</button>
    <button onclick="addBody('pipe_anchor_support')">+ مرتكز تثبيت أنبوب</button>
    <button onclick="addBody('hydraulic_elbow')">+ كوع هيدروليكي</button>
    <button onclick="addBody('servo_hydraulic_valve')">+ صمام سيرفو هيدروليكي</button>
    <button onclick="addBody('pneumatic_mini_cylinder')">+ أسطوانة هوائية صغيرة</button>
    <button onclick="addBody('vacuum_regulator')">+ منظم تفريغ</button>
    <button onclick="addBody('hydraulic_swivel')">+ مفصل دوار هيدروليكي</button>
    <button onclick="addBody('pipe_wall_sleeve')">+ جلبة عبور جدار</button>
    <button onclick="addBody('machine_bed_extension')">+ امتداد قاعدة آلة</button>
    <button onclick="addBody('pto_guard')">+ غطاء مأخذ قدرة</button>
    <button onclick="addBody('wind_turbine_hub')">+ محور توربين رياح</button>
    <button onclick="addBody('torque_meter')">+ مقياس عزم</button>
    <button onclick="addBody('gear_puller')">+ ساحب ترس</button>
    <button onclick="addBody('stamping_die')">+ قالب كبس</button>
    <button onclick="addBody('tube_expander')">+ موسع أنابيب</button>
    <button onclick="addBody('mechanical_depth_stop')">+ محدد عمق ميكانيكي</button>
    <button onclick="addBody('centrifugal_fan')">+ مروحة طرد مركزي</button>
    <button onclick="addBody('progressive_cavity_pump')">+ مضخة تجويف متقدم</button>
    <button onclick="addBody('agitator_shaft')">+ عمود خلاط</button>
    <button onclick="addBody('filter_cartridge')">+ خرطوشة ترشيح</button>
    <button onclick="addBody('rotary_airlock_valve')">+ صمام قفل هوائي دوار</button>
    <button onclick="addBody('conveyor_plow')">+ محراث تحويل ناقل</button>
    <button onclick="addBody('feed_roll')">+ أسطوانة تغذية</button>
    <button onclick="addBody('centrifugal_governor_weight')">+ ثقل منظم طرد مركزي</button>
    <button onclick="addBody('safety_light_curtain_mount')">+ حامل ستارة ضوئية</button>
    <button onclick="addBody('automatic_lubricator')">+ مشحم آلي</button>
    <button onclick="addBody('sight_level_column')">+ عمود بيان مستوى</button>
    <button onclick="addBody('venturi_meter')">+ مقياس فنتوري</button>
    <button onclick="addBody('feeler_gauge')">+ مقياس خلوص</button>
    <button onclick="addBody('step_block')">+ كتلة درجات</button>
    <button onclick="addBody('fixture_base')">+ قاعدة عدة تثبيت</button>
    <button onclick="addBody('gas_hose_reel')">+ بكرة خرطوم غاز</button>
    <button onclick="addBody('tool_cable_retractor')">+ ساحب كابل أداة</button>
    <button onclick="addBody('lift_off_hinge')">+ مفصلة قابلة للفك</button>
    <button onclick="addBody('window_regulator_gear')">+ ترس آلية رفع نافذة</button>
    <button onclick="addBody('slam_latch')">+ مزلاج إغلاق تلقائي</button>
    <button onclick="addBody('breaker_bar')">+ ذراع فك براغي</button>
    <button onclick="addBody('bearing_mounting_tool')">+ أداة تركيب محمل</button>
    <button onclick="addBody('pipe_variable_support')">+ دعم متغير الحمل لأنبوب</button>
    <button onclick="addBody('pneumatic_tee_fitting')">+ وصلة T هواء</button>
    <button onclick="addBody('compact_cylinder')">+ أسطوانة مدمجة</button>
    <button onclick="addBody('vacuum_breaker')">+ قاطع تفريغ</button>
    <button onclick="addBody('fluid_film_bearing')">+ محمل غشاء مائع</button>
    <button onclick="addBody('pipe_roller_support')">+ حامل بكرات أنبوب</button>
    <button onclick="addBody('machine_tool_changer')">+ مبدل أدوات آلة</button>
    <button onclick="addBody('tractor_drawbar')">+ قضيب جر جرار</button>
    <button onclick="addBody('irrigation_valve')">+ صمام ري</button>
    <button onclick="addBody('press_ram')">+ مكبس ضاغط</button>
    <button onclick="addBody('metal_shear_blade')">+ شفرة قص معادن</button>
    <button onclick="addBody('welding_positioner_chuck')">+ ظرف منصة لحام</button>
    <button onclick="addBody('fixture_clamp_arm')">+ ذراع مشبك تثبيت</button>
    <button onclick="addBody('machine_work_light_mount')">+ حامل مصباح آلة</button>
    <button onclick="addBody('rotary_damper')">+ مخمّد دوراني</button>
    <button onclick="addBody('hydraulic_pump_drive')">+ وصلة قيادة مضخة هيدروليكية</button>
    <button onclick="addBody('pneumatic_air_prep')">+ وحدة تجهيز هواء</button>
    <button onclick="addBody('pipe_spring_hanger')">+ علاقة زنبركية لأنبوب</button>
    <button onclick="addBody('pipe_support_shoe')">+ حذاء دعم أنبوب</button>
    <button onclick="addBody('gearbox_mount')">+ حامل علبة تروس</button>
    <button onclick="addBody('engine_mount_bracket')">+ حامل تثبيت المحرك</button>
    <button onclick="addBody('gearbox_oil_pump')">+ مضخة زيت علبة تروس</button>
    <button onclick="addBody('marine_propeller')">+ مروحة سفينة</button>
    <button onclick="addBody('tractor_pto_clutch')">+ قابض مأخذ قدرة جرار</button>
    <button onclick="addBody('wind_turbine_nacelle')">+ حاضنة توربين رياح</button>
    <button onclick="addBody('hydraulic_press_ram')">+ مكبس هيدروليكي</button>
    <button onclick="addBody('extruder_barrel')">+ أسطوانة بثق</button>
    <button onclick="addBody('welding_table_clamp')">+ مشبك طاولة لحام</button>
    <button onclick="addBody('pneumatic_tool_balancer')">+ موازن أداة هوائي</button>
    <button onclick="addBody('sliding_window_track')">+ سكة نافذة منزلقة</button>
    <button onclick="addBody('seat_recliner')">+ آلية إمالة مقعد</button>
    <button onclick="addBody('overcenter_latch')">+ مزلاج تجاوز المركز</button>
    <button onclick="addBody('ratchet_extension')">+ امتداد سقاطة</button>
    <button onclick="addBody('rotor_balance_weight')">+ ثقل موازنة دوار</button>
    <button onclick="addBody('pipe_snubber')">+ مخمّد أنبوب</button>
    <button onclick="addBody('hydraulic_bulkhead_fitting')">+ وصلة جدار هيدروليكية</button>
    <button onclick="addBody('pneumatic_rotary_actuator')">+ مشغل دوار هوائي</button>
    <button onclick="addBody('pneumatic_cushion_cylinder')">+ أسطوانة هوائية مخمدة</button>
    <button onclick="addBody('bearing_oil_bath')">+ حوض زيت محمل</button>
    <button onclick="addBody('shaft_locking_device')">+ جهاز قفل عمود</button>
    <button onclick="addBody('lap_joint_flange')">+ شفة وصلة حرة</button>
    <button onclick="addBody('pipe_trunnion')">+ محور ارتكاز أنبوب</button>
    <button onclick="addBody('machine_chip_breaker')">+ كاسر رايش</button>
    <button onclick="addBody('agricultural_roller')">+ أسطوانة زراعية</button>
    <button onclick="addBody('mechanical_load_indicator')">+ مؤشر حمل ميكانيكي</button>
    <button onclick="addBody('hydraulic_test_point')">+ نقطة اختبار هيدروليكية</button>
    <button onclick="addBody('screw_jack_gearbox')">+ علبة تروس رافعة لولبية</button>
    <button onclick="addBody('welding_cable_hanger')">+ حامل كابل لحام</button>
    <button onclick="addBody('marine_shaft_seal')">+ مانع تسرب عمود بحري</button>
    <button onclick="addBody('seed_meter_drive')">+ نظام قيادة موزع بذور</button>
    <button onclick="addBody('hydraulic_hand_valve')">+ صمام يدوي هيدروليكي</button>
    <button onclick="addBody('pneumatic_muffler')">+ كاتم هواء</button>
    <button onclick="addBody('bearing_end_cover')">+ غطاء نهاية محمل</button>
    <button onclick="addBody('orifice_plate')">+ صفيحة فتحة معايرة</button>
    <button onclick="addBody('pipe_guide_support')">+ مرشد أنبوب</button>
    <button onclick="addBody('machine_way_bellows')">+ منفاخ حماية مجرى آلة</button>
    <button onclick="addBody('cnc_tool_pot')">+ حامل أداة CNC</button>
    <button onclick="addBody('agricultural_disc_harrow')">+ قرص محراث مسنن</button>
    <button onclick="addBody('hydraulic_power_pack')">+ حزمة قدرة هيدروليكية</button>
    <button onclick="addBody('press_brake_die')">+ قالب مكبس ثني</button>
    <button onclick="addBody('welding_torch_holder')">+ حامل شعلة لحام</button>
    <button onclick="addBody('air_receiver')">+ خزان هواء مضغوط</button>
    <button onclick="addBody('mechanical_float_valve')">+ صمام عوامة ميكانيكي</button>
    <button onclick="addBody('flow_orifice_meter')">+ مقياس تدفق بفتحة</button>
    <button onclick="addBody('parallel_block')">+ كتلة توازٍ</button>
    <button onclick="addBody('pipe_expansion_bellows')">+ منفاخ تمدد أنبوب</button>
    <button onclick="addBody('rotary_union')">+ وصلة دوارة</button>
    <button onclick="addBody('wind_turbine_pitch_bearing')">+ محمل ضبط ريش توربين</button>
    <button onclick="addBody('mechanical_spring_scale')">+ ميزان زنبركي ميكانيكي</button>
    <button onclick="addBody('hydraulic_cylinder_mount')">+ حامل أسطوانة هيدروليكية</button>
    <button onclick="addBody('machine_fixture_plate')">+ لوحة تثبيت آلة</button>
    <button onclick="addBody('marine_thrust_bearing')">+ محمل دفع بحري</button>
    <button onclick="addBody('agricultural_pto_shaft')">+ عمود قدرة زراعي</button>
  </div>

  <div class="toolbar" id="tools6">
    <!-- مكونات ميكانيكية إضافية موسعة -->
    <button onclick="addBody('frame')">+ هيكل ميكانيكي</button>
    <button onclick="addBody('base_plate')">+ لوحة قاعدة</button>
    <button onclick="addBody('mounting_bracket')">+ حامل تثبيت</button>
    <button onclick="addBody('angle_bracket')">+ زاوية تثبيت</button>
    <button onclick="addBody('flange')">+ شفة ربط</button>
    <button onclick="addBody('spacer')">+ فاصل ميكانيكي</button>
    <button onclick="addBody('washer')">+ وردة معدنية</button>
    <button onclick="addBody('bolt')">+ مسمار ربط</button>
    <button onclick="addBody('nut')">+ صامولة</button>
    <button onclick="addBody('stud')">+ قضيب ملولب</button>
    <button onclick="addBody('threaded_rod')">+ قضيب قلاوظ</button>
    <button onclick="addBody('keyway')">+ مجرى مفتاح</button>
    <button onclick="addBody('shaft_key')">+ مفتاح عمود</button>
    <button onclick="addBody('circlip')">+ حلقة تثبيت</button>
    <button onclick="addBody('retaining_ring')">+ حلقة حجز</button>
    <button onclick="addBody('bushing')">+ جلبة</button>
    <button onclick="addBody('sleeve_bearing')">+ محمل انزلاقي</button>
    <button onclick="addBody('thrust_bearing')">+ محمل دفع</button>
    <button onclick="addBody('pillow_block')">+ بيت محمل قائم</button>
    <button onclick="addBody('shaft_collar')">+ طوق عمود</button>
    <button onclick="addBody('splined_shaft')">+ عمود مسنن طولي</button>
    <button onclick="addBody('flexible_shaft')">+ عمود مرن</button>
    <button onclick="addBody('chain_guide')">+ دليل سلسلة</button>
    <button onclick="addBody('belt_guide')">+ دليل حزام</button>
    <button onclick="addBody('belt_guard')">+ غطاء حزام</button>
    <button onclick="addBody('gear_guard')">+ غطاء تروس</button>
    <button onclick="addBody('shaft_guard')">+ غطاء عمود</button>
    <button onclick="addBody('mechanical_stop')">+ محدد حركة</button>
    <button onclick="addBody('buffer_stop')">+ مصد نهاية</button>
    <button onclick="addBody('torsion_hinge')">+ مفصلة زنبركية</button>
    <button onclick="addBody('gas_spring')">+ نابض غازي</button>
    <button onclick="addBody('extension_spring')">+ نابض شد</button>
    <button onclick="addBody('compression_spring')">+ نابض ضغط</button>
    <button onclick="addBody('disc_spring')">+ نابض قرصي</button>
    <button onclick="addBody('wave_spring')">+ نابض متموج</button>
    <button onclick="addBody('rubber_bumper')">+ مصد مطاطي</button>
    <button onclick="addBody('vibration_mount')">+ قاعدة عزل اهتزاز</button>
    <button onclick="addBody('leveling_foot')">+ قدم ضبط</button>
    <button onclick="addBody('caster_wheel')">+ عجلة دوارة حرة</button>
    <button onclick="addBody('track_roller')">+ بكرة مسار</button>
    <button onclick="addBody('idler_roller')">+ أسطوانة حرة</button>
    <button onclick="addBody('guide_roller')">+ أسطوانة توجيه</button>
    <button onclick="addBody('linear_stop')">+ محدد خطي</button>
    <button onclick="addBody('drawer_slide')">+ سكة انزلاق</button>
    <button onclick="addBody('telescopic_shaft')">+ عمود تلسكوبي</button>
    <button onclick="addBody('universal_bellows')">+ غطاء منفاخ</button>
    <button onclick="addBody('bellows')">+ منفاخ مرن</button>
    <button onclick="addBody('pipe_elbow')">+ كوع أنبوب</button>
    <button onclick="addBody('pipe_tee')">+ وصلة أنبوب T</button>
    <button onclick="addBody('pipe_union')">+ وصلة فك وتركيب</button>
    <button onclick="addBody('hose')">+ خرطوم مرن</button>
    <button onclick="addBody('quick_coupler')">+ وصلة سريعة</button>
    <button onclick="addBody('pipe_clamp')">+ مشبك أنبوب</button>
    <button onclick="addBody('sight_glass')">+ نافذة فحص</button>
    <button onclick="addBody('oil_sump')">+ حوض زيت</button>
    <button onclick="addBody('grease_nipple')">+ بلف تشحيم</button>
    <button onclick="addBody('lubrication_line')">+ خط تزييت</button>
    <button onclick="addBody('mechanical_counter')">+ عداد ميكانيكي</button>
    <button onclick="addBody('torque_limiter')">+ محدد عزم</button>
    <button onclick="addBody('overrunning_clutch')">+ قابض حر</button>
    <button onclick="addBody('centrifugal_clutch')">+ قابض طرد مركزي</button>
    <button onclick="addBody('brake_drum')">+ طبلة فرامل</button>
    <button onclick="addBody('brake_shoe')">+ حذاء فرامل</button>
    <button onclick="addBody('brake_band')">+ شريط فرامل</button>
    <button onclick="addBody('flyweight')">+ ثقل طرد مركزي</button>
    <button onclick="addBody('balance_weight')">+ ثقل موازنة</button>
    <button onclick="addBody('vibration_damper')">+ مخمّد اهتزاز</button>
    <button onclick="addBody('torsional_damper')">+ مخمّد التواء</button>
    <button onclick="addBody('pendulum_governor')">+ منظم بندولي</button>
    <button onclick="addBody('ratchet_wheel')">+ عجلة سقاطة</button>
    <button onclick="addBody('index_pin')">+ دبوس تقسيم</button>
    <button onclick="addBody('detent')">+ قفل تعشيق</button>
    <button onclick="addBody('toggle_clamp')">+ مشبك قلاب</button>
    <button onclick="addBody('quick_release_pin')">+ دبوس تحرير سريع</button>
    <button onclick="addBody('linear_actuator_mount')">+ حامل مشغل خطي</button>
    <button onclick="addBody('hydraulic_hose')">+ خرطوم هيدروليكي</button>
    <button onclick="addBody('pneumatic_hose')">+ خرطوم هوائي</button>
    <button onclick="addBody('hydraulic_reservoir')">+ خزان هيدروليكي</button>
    <button onclick="addBody('pneumatic_filter')">+ مرشح هوائي</button>
    <button onclick="addBody('pneumatic_lubricator')">+ مزيت هوائي</button>
    <button onclick="addBody('air_dryer')">+ مجفف هواء</button>
    <button onclick="addBody('vacuum_ejector')">+ قاذف تفريغ</button>
    <button onclick="addBody('hydraulic_orbit_motor')">+ محرك مداري هيدروليكي</button>
    <button onclick="addBody('flow_divider')">+ مقسم تدفق</button>
    <button onclick="addBody('pressure_reducing_valve')">+ صمام تخفيض ضغط</button>
    <button onclick="addBody('sequence_valve')">+ صمام تسلسلي</button>
    <button onclick="addBody('shuttle_valve')">+ صمام تحويل</button>
    <button onclick="addBody('needle_valve')">+ صمام إبرة</button>
    <button onclick="addBody('butterfly_valve')">+ صمام فراشة</button>
    <button onclick="addBody('ball_valve')">+ صمام كروي</button>
    <button onclick="addBody('gate_valve')">+ صمام بوابة</button>
    <button onclick="addBody('pneumatic_gripper')">+ قابض هوائي إصبعي</button>
    <button onclick="addBody('rotary_actuator')">+ مشغل دوار</button>
    <button onclick="addBody('linear_slide')">+ منزلق خطي</button>
    <button onclick="addBody('cross_slide')">+ منزلق عرضي</button>
    <button onclick="addBody('machine_table')">+ طاولة آلة</button>
    <button onclick="addBody('machine_column')">+ عمود آلة</button>
    <button onclick="addBody('machine_bed')">+ سرير مخرطة</button>
    <button onclick="addBody('tailstock')">+ غراب متحرك</button>
    <button onclick="addBody('chuck')">+ ظرف تثبيت</button>
    <button onclick="addBody('collet')">+ قميط تثبيت</button>
    <button onclick="addBody('vise_jaw')">+ فك منجلة</button>
    <button onclick="addBody('angle_plate')">+ لوح زاوية</button>
    <button onclick="addBody('fixture_plate')">+ لوح تجهيز</button>
    <button onclick="addBody('drill_press')">+ مثقاب عمودي</button>
    <button onclick="addBody('bandsaw')">+ منشار شريطي</button>
    <button onclick="addBody('grinder')">+ آلة تجليخ</button>
    <button onclick="addBody('milling_table')">+ طاولة تفريز</button>
    <button onclick="addBody('cnc_axis')">+ محور CNC</button>
    <button onclick="addBody('linear_motor')">+ محرك خطي</button>
    <button onclick="addBody('rotary_encoder')">+ مشفّر دوار</button>
    <button onclick="addBody('limit_bumper')">+ مصد مفتاح حدي</button>
    <button onclick="addBody('safety_cover')">+ غطاء حماية</button>
    <button onclick="addBody('guard_door')">+ باب حماية</button>
    <button onclick="addBody('interlock_switch')">+ مفتاح تعشيق أمان</button>
    <button onclick="addBody('mechanical_fuse')">+ وصلة قص أمان</button>
    <button onclick="addBody('shear_pin')">+ مسمار قص</button>
    <button onclick="addBody('lifting_eye')">+ حلقة رفع</button>
    <button onclick="addBody('shackle')">+ قيد رفع</button>
    <button onclick="addBody('pulley_block')">+ مجموعة بكرات</button>
    <button onclick="addBody('cable_drum')">+ أسطوانة كابل</button>
    <button onclick="addBody('wire_rope')">+ حبل سلكي</button>
    <button onclick="addBody('cable_tensioner')">+ شداد كابل</button>
    <button onclick="addBody('screw_jack')">+ رافعة لولبية</button>
    <button onclick="addBody('worm_jack')">+ رافعة دودية</button>
    <button onclick="addBody('chain_tensioner')">+ شداد سلسلة</button>
    <button onclick="addBody('track_link')">+ وصلة جنزير</button>
    <button onclick="addBody('track_sprocket')">+ مسنن جنزير</button>
    <button onclick="addBody('rubber_track')">+ جنزير مطاطي</button>
    <button onclick="addBody('wheel_hub')">+ صرة عجلة</button>
    <button onclick="addBody('axle')">+ محور عجلات</button>
    <button onclick="addBody('stub_axle')">+ محور قصير</button>
    <button onclick="addBody('kingpin')">+ مسمار محور توجيه</button>
    <button onclick="addBody('tie_rod')">+ ذراع توجيه</button>
    <button onclick="addBody('steering_rack')">+ جريدة توجيه</button>
    <button onclick="addBody('steering_pinion')">+ ترس توجيه</button>
    <button onclick="addBody('suspension_arm')">+ ذراع تعليق</button>
    <button onclick="addBody('control_arm')">+ ذراع تحكم</button>
    <button onclick="addBody('ball_joint')">+ مفصل كروي</button>
    <button onclick="addBody('rod_end_bearing')">+ محمل طرف قضيب</button>
    <button onclick="addBody('rubber_bush')">+ جلبة مطاطية</button>
    <button onclick="addBody('stabilizer_bar')">+ قضيب اتزان</button>
    <button onclick="addBody('suspension_spring')">+ نابض تعليق</button>
    <button onclick="addBody('damper_mount')">+ حامل ممتص صدمات</button>
    <button onclick="addBody('engine_mount')">+ حامل محرك</button>
    <button onclick="addBody('gear_selector')">+ ذراع اختيار تروس</button>
    <button onclick="addBody('shift_fork')">+ شوكة تعشيق</button>
    <button onclick="addBody('synchromesh')">+ مزامن تروس</button>
    <button onclick="addBody('planet_carrier')">+ حامل تروس كوكبية</button>
    <button onclick="addBody('sun_gear')">+ ترس شمسي</button>
    <button onclick="addBody('ring_gear')">+ ترس حلقي</button>
    <button onclick="addBody('planet_gear')">+ ترس كوكبي صغير</button>
    <button onclick="addBody('bevel_pinion')">+ ترس مخروطي صغير</button>
    <button onclick="addBody('crown_gear')">+ ترس تاجي</button>
    <button onclick="addBody('hypoid_gear')">+ ترس هايبود</button>
    <button onclick="addBody('spur_gear')">+ ترس مستقيم</button>
    <button onclick="addBody('double_helical_gear')">+ ترس حلزوني مزدوج</button>
    <button onclick="addBody('gear_train')">+ مجموعة تروس</button>
    <button onclick="addBody('gear_pinion')">+ ترس قائد صغير</button>
    <button onclick="addBody('friction_disc')">+ قرص احتكاك</button>
    <button onclick="addBody('clutch_plate')">+ صفيحة قابض</button>
    <button onclick="addBody('pressure_plate')">+ صفيحة ضغط</button>
    <button onclick="addBody('release_bearing')">+ محمل تحرير قابض</button>
    <button onclick="addBody('one_way_bearing')">+ محمل اتجاه واحد</button>
    <button onclick="addBody('needle_bearing')">+ محمل إبر</button>
    <button onclick="addBody('roller_bearing')">+ محمل أسطواني</button>
    <button onclick="addBody('spherical_bearing')">+ محمل كروي ذاتي المحاذاة</button>
    <button onclick="addBody('bearing_seal')">+ مانع غبار المحمل</button>
    <button onclick="addBody('shaft_encoder')">+ مشفّر عمود</button>
    <button onclick="addBody('torque_sensor')">+ حساس عزم</button>
    <button onclick="addBody('force_sensor')">+ حساس قوة</button>
    <button onclick="addBody('vibration_sensor')">+ حساس اهتزاز</button>
    <button onclick="addBody('rpm_sensor')">+ حساس سرعة دوران</button>
    <button onclick="addBody('pressure_transducer')">+ مرسل ضغط</button>
    <button onclick="addBody('flow_sensor')">+ حساس تدفق</button>
    <button onclick="addBody('oil_level_sensor')">+ حساس مستوى زيت</button>
    <button onclick="addBody('temperature_probe')">+ مسبار حرارة</button>
    <button onclick="addBody('mechanical_thermostat')">+ ثرموستات ميكانيكي</button>
    <button onclick="addBody('centrifugal_pump')">+ مضخة طرد مركزي</button>
    <button onclick="addBody('gear_pump')">+ مضخة تروس</button>
    <button onclick="addBody('piston_pump')">+ مضخة مكبسية</button>
    <button onclick="addBody('diaphragm_pump')">+ مضخة غشائية</button>
    <button onclick="addBody('peristaltic_pump')">+ مضخة تمعجية</button>
    <button onclick="addBody('hydraulic_filter_housing')">+ بيت مرشح هيدروليكي</button>
    <button onclick="addBody('oil_separator')">+ فاصل زيت</button>
    <button onclick="addBody('air_oil_separator')">+ فاصل زيت وهواء</button>
    <button onclick="addBody('cooling_fan_shroud')">+ غطاء مروحة تبريد</button>
    <button onclick="addBody('impeller')">+ دافع مضخة</button>
    <button onclick="addBody('volute_casing')">+ غلاف حلزوني</button>
    <button onclick="addBody('diffuser')">+ ناشر تدفق</button>
    <button onclick="addBody('water_turbine_runner')">+ دوار توربين مائي</button>
    <button onclick="addBody('steam_turbine_stage')">+ مرحلة توربين بخاري</button>
    <button onclick="addBody('gas_turbine_compressor')">+ ضاغط توربين غازي</button>
    <button onclick="addBody('exhaust_pipe')">+ أنبوب عادم</button>
    <button onclick="addBody('intake_manifold')">+ مجمع سحب</button>
    <button onclick="addBody('throttle_body')">+ بوابة خانق</button>
    <button onclick="addBody('flywheel_ring_gear')">+ ترس حدافة</button>
    <button onclick="addBody('timing_belt')">+ حزام توقيت</button>
    <button onclick="addBody('timing_chain')">+ سلسلة توقيت</button>
    <button onclick="addBody('valve_spring')">+ نابض صمام</button>
    <button onclick="addBody('rocker_arm')">+ ذراع هزاز</button>
    <button onclick="addBody('pushrod')">+ قضيب دفع</button>
    <button onclick="addBody('tappet')">+ رافع صمام</button>
    <button onclick="addBody('engine_block')">+ كتلة محرك</button>
    <button onclick="addBody('oil_filter')">+ مرشح زيت محرك</button>
    <button onclick="addBody('fuel_pump')">+ مضخة وقود</button>
    <button onclick="addBody('water_jacket')">+ قميص تبريد</button>
    <button onclick="addBody('radiator_fan')">+ مروحة مشعاع</button>
    <button onclick="addBody('thermostatic_valve')">+ صمام حراري</button>
    <button onclick="addBody('heat_sink')">+ مشتت حراري</button>
  </div>

  <div class="toolbar" id="tools2">
    <select id="slot"><option value="1">خانة 1</option><option value="2">خانة 2</option><option value="3">خانة 3</option></select>
    <button onclick="saveScene()">💾 حفظ</button>
    <button onclick="loadSaved()">📂 تحميل</button>
    <button onclick="exportImage()">🖼 صورة</button>
    <button onclick="undo()">↩ تراجع</button>
  </div>

</div> <!-- نهاية حاوية الأدوات -->

<div id="stage">
  <canvas id="cv"></canvas>
  <div id="props"><div class="ph"><b id="pTitle"></b><button onclick="hideProps()">إغلاق</button></div><div id="pFields"></div></div>
  <div id="out" onclick="this.style.display='none'"></div>
</div>
<div id="ai">
  <button id="btnMic" onclick="toggleVoice()" title="تحدث">🎤</button>
  <input id="aiText" placeholder="مثال: صمم نظام تروس مع محرك وجريدة">
  <button id="btnGen" class="primary" onclick="askGenerate()">ارسم</button>
  <button id="btnExp" onclick="askExplain()">اشرح</button>
  <button id="btnFix" onclick="askFix()">أصلح</button>
</div>
<script src="robot_parts.js"></script>
<script src="robot_physics.js"></script>
<script>
var W = 300, H = 300, dpr = window.devicePixelRatio || 1;
var PX_PER_M = 100;            // 100 بكسل = 1 متر
var G = 9.8 * PX_PER_M;        // الجاذبية بالبكسل/ث²
var bodies = [], paused = false, sel = null, drag = null, uid = 1;
var busy = false, busyTimer = null, last = 0, acc = 0;
var GROUND = 10, E_BALL = 0.6, E_WHEEL = 0.3, BOB_R = 12, MESH_GAP = 14;
var MU = 0.8, ROLL_RES = 0.5;                 // احتكاك الأرض ومقاومة التدحرج
var PITCH = 2 * Math.PI * 3.3;                // خطوة الأسنان (تتوافق مع عدد أسنان الترس)

function resize() {
  var r = cv.getBoundingClientRect();
  W = Math.max(50, r.width); H = Math.max(50, r.height);
  cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}
window.addEventListener("resize", resize);

function setG(v) {
  v = num(v, 9.8, 0, 20);
  G = v * PX_PER_M;
  document.getElementById("gv").textContent = v.toFixed(1);
}
function togglePause() {
  paused = !paused;
  document.getElementById("btnPause").textContent = paused ? "▶" : "⏸";
}

function mk(type, x, y, o) {
  var b = { id: uid++, type: type, x: x, y: y, vx: 0, vy: 0, angle: 0, w: 0, rpm: 0, size: 30,
            k: 60, rest: 90, bx: x, by: y, bvx: 0, bvy: 0, len: 120, th: 0, om: 0, seen: false,
            fixed: (type === "ball" || type === "wheel" || type === "rod" || type === "weight") ? false : true,
            ex: x, ey: y, ox: x, oy: y, eox: x, eoy: y, at: null, bt: null,
            state: true, val: 0, ecc: 12, spd: 1, ori: 0, ph: -Math.PI / 2,
            volt: 12, deg: 0, fw: 0, hit: false };
  if (type === "motor") { b.size = 28; b.rpm = 30; }
  else if (type === "dc_motor") { b.size = 28; b.rpm = 30; b.volt = 12; }
  else if (type === "gear") { b.size = 40; }
  else if (type === "worm") { b.size = 20; }
  else if (type === "bevel") { b.size = 30; }
  else if (type === "flywheel") { b.size = 45; }
  else if (type === "pulley") { b.size = 34; }
  else if (type === "ball") { b.size = 18; }
  else if (type === "wheel") { b.size = 22; }
  else if (type === "weight") { b.size = 18; }
  else if (type === "anchor") { b.size = 8; }
  else if (type === "beam") { b.len = 150; b.size = 14; }
  else if (type === "pendulum") { b.th = 0.9; }
  else if (type === "rack") { b.len = 160; }
  else if (type === "pump") { b.size = 24; b.rpm = 30; }
  else if (type === "piston") { b.len = 60; }
  else if (type === "valve") { b.size = 16; }
  else if (type === "reservoir") { b.size = 60; b.len = 90; b.val = 0.6; }
  else if (type === "cam") { b.size = 26; b.ecc = 12; b.rpm = 30; }
  else if (type === "crank") { b.size = 10; b.len = 45; b.rpm = 30; }
  else if (type === "actuator") { b.rest = 50; b.len = 110; b.deg = 0; }
  else if (type === "slider") { b.size = 16; b.len = 140; b.k = 40; }
  else if (type === "limit_switch") { b.size = 14; }
  else if (type === "hydraulic_cylinder") { b.len = 110; b.size = 22; b.spd = 1; b.val = 0.15; }
  else if (type === "hydraulic_motor") { b.size = 24; b.rpm = 0; }
  else if (type === "air_tank") { b.len = 90; b.size = 55; b.pressure = 4; }
  else if (type === "compressor") { b.size = 26; b.rpm = 0; b.pressure = 0; }
  else if (type === "spring_damper") { b.len = 100; b.size = 20; b.k = 80; b.damp = 3; }
  else if (type === "torsion_spring") { b.size = 28; b.k = 45; }
  else if (type === "brake") { b.size = 24; b.state = true; }
  else if (type === "clutch") { b.size = 24; b.state = true; }
  else if (type === "robot_base") { b.size = 34; b.len = 92; b.fixed = false; b.cmdV = 0; b.cmdW = 0; b.heading = 0; b.battery = 100; b.autonomy = false; }
  else if (type === "robot_joint") { b.size = 14; b.angle = 0; b.minAngle = -90; b.maxAngle = 90; b.fixed = true; }
  else if (type === "robot_wheel") { b.size = 18; b.rpm = 0; b.fixed = true; }
  else if (type === "robot_servo") { b.size = 19; b.deg = 0; b.minAngle = -90; b.maxAngle = 90; }
  else if (type === "robot_battery") { b.size = 20; b.volt = 12; b.capacity = 2200; b.charge = 100; }
  else if (type === "robot_controller") { b.size = 23; b.state = true; }
  else if (type === "motor_driver") { b.size = 22; b.volt = 12; b.state = true; }
  else if (type === "lidar" || type === "ultrasonic" || type === "robot_camera" || type === "imu" || type === "line_sensor") { b.size = 15; b.range = type === "lidar" ? 150 : 90; }
  else if (type === "robot_leg" || type === "arm_link") { b.size = 12; b.len = 58; b.deg = 0; }
  else if (type === "robot_track") { b.size = 20; b.len = 95; }
  else if (type === "drone_rotor") { b.size = 20; b.rpm = 0; }
  else if (TYPES.indexOf(type) >= 0) { b.size = 24; b.len = 90; b.rpm = 0; }
  o = o || {};
  for (var key in o) { if (o.hasOwnProperty(key)) b[key] = o[key]; }
  if (type === "spring") { b.bx = b.x; b.by = b.y + b.rest * 1.3; }
  if (isLinkT(type)) { b.ex = b.x + b.len; b.ey = b.y; b.ox = b.x; b.oy = b.y; b.eox = b.ex; b.eoy = b.ey; }
  return b;
}

function addBody(t) {
  var x = clamp(W / 2 + (Math.random() - 0.5) * 80, 40, W - 40), y;
  if (t === "ball") y = 50;
  else if (t === "wheel") y = 60;
  else if (t === "weight") y = 50;
  else if (t === "spring" || t === "pendulum") y = 40;
  else if (t === "anchor") y = H * 0.3;
  else if (isLinkT(t)) { y = H * 0.3; x = clamp(W / 2 - 60, 10, Math.max(10, W - 140)); }
  else if (t === "rack") y = H * 0.7;
  else if (t === "pump") { x = clamp(W * 0.2, 40, W - 40); y = H * 0.65; }
  else if (t === "valve") { x = clamp(W * 0.4, 40, W - 40); y = H * 0.65; }
  else if (t === "piston") { x = clamp(W * 0.62, 60, Math.max(60, W - 60)); y = H * 0.65; }
  else if (t === "reservoir") { x = clamp(W * 0.5, 60, W - 60); y = H * 0.75; }
  else if (t === "cam") { x = clamp(W * 0.5, 50, W - 50); y = H * 0.7; }
  else if (t === "crank") { x = clamp(W * 0.5, 60, W - 60); y = H * 0.5; }
  else if (t === "actuator") { x = clamp(W * 0.2, 30, W - 30); y = H * 0.6; }
  else if (t === "slider") { x = clamp(W * 0.6, 60, Math.max(60, W - 60)); y = H * 0.6; }
  else if (t === "beam") { x = clamp(W * 0.5, 80, Math.max(80, W - 80)); y = H * 0.8; }
  else if (t === "limit_switch") { x = clamp(W * 0.8, 30, W - 30); y = H - GROUND - 14; }
  else y = H * 0.45;
  var b = mk(t, x, y, {});
  bodies.push(b); sel = b;
}
var activeRobotBase = null;
function robotPart(type, x, y, extra) {
  var b = mk(type, clamp(x, 18, W-18), clamp(y, 18, H-24), extra || {});
  if (type === "robot_base") activeRobotBase = b;
  else if (activeRobotBase) { b.robotBaseId = activeRobotBase.id; b.localX = b.x - activeRobotBase.x; b.localY = b.y - activeRobotBase.y; }
  bodies.push(b); return b;
}
function delSel() {
  if (!sel) return;
  var i = bodies.indexOf(sel);
  if (i >= 0) bodies.splice(i, 1);
  sel = null; hideProps();
}
function clearAll() { if (bodies.length) pushUndo(); bodies = []; sel = null; hideProps(); document.getElementById("out").style.display = "none"; }

// ---------------------------------------------------------------- الفيزياء

function gearPath(r, n) {
  var ri = r - 3, ro = r + 8, s = 2 * Math.PI / n;
  ctx.beginPath();
  for (var i = 0; i < n; i++) {
    var a0 = i * s;
    var pts = [[ri, a0], [ro, a0 + s * 0.15], [ro, a0 + s * 0.45], [ri, a0 + s * 0.6]];
    for (var k = 0; k < pts.length; k++) {
      var px = Math.cos(pts[k][1]) * pts[k][0], py = Math.sin(pts[k][1]) * pts[k][0];
      if (i === 0 && k === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    }
  }
  ctx.closePath();
}

function drawSpring(x1, y1, x2, y2) {
  var dx = x2 - x1, dy = y2 - y1, L = Math.sqrt(dx * dx + dy * dy) || 1;
  var ux = dx / L, uy = dy / L, px = -uy, py = ux;
  var lead = Math.min(14, L * 0.2), n = 10, coil = L - 2 * lead;
  ctx.beginPath(); ctx.moveTo(x1, y1);
  ctx.lineTo(x1 + ux * lead, y1 + uy * lead);
  for (var i = 1; i <= n; i++) {
    var t = lead + coil * (i - 0.5) / n, s = (i % 2 === 0) ? -9 : 9;
    ctx.lineTo(x1 + ux * t + px * s, y1 + uy * t + py * s);
  }
  ctx.lineTo(x2 - ux * lead, y2 - uy * lead);
  ctx.lineTo(x2, y2);
  ctx.stroke();
}

function ring(x, y, r) {
  ctx.save();
  ctx.setLineDash([4, 4]); ctx.strokeStyle = "#e2e8f0"; ctx.lineWidth = 1;
  ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.stroke();
  ctx.restore();
}
function rectRing(x, y, hw, hh) {
  ctx.save();
  ctx.setLineDash([4, 4]); ctx.strokeStyle = "#e2e8f0"; ctx.lineWidth = 1;
  ctx.strokeRect(x - hw, y - hh, hw * 2, hh * 2);
  ctx.restore();
}

function mkSet(a) { var o = {}; a.forEach(function (t) { o[t] = 1; }); return o; }
var SHAPE_SETS = [mkSet(["shaft","linear_rail","hydraulic_cylinder","compressor","radiator","air_tank","gearbox","heat_exchanger","oil_cooler","lathe","drill","saw","servo_motor","stepper_motor","generator","alternator","starter_motor","solenoid","electromagnet","linear_actuator","ball_screw","pneumatic_cylinder","vacuum_pump","hydraulic_accumulator","hydraulic_manifold","combustion_engine","crankshaft","camshaft","cylinder_head","winch","hoist","hydraulic_jack","scissor_lift","control_panel","coolant_tank","chip_conveyor"]), mkSet(["hinge","bearing","bearing_block","linear_bearing","shaft_support","coupling","idler","chain_sprocket","planetary_gear","disc_brake","fan","vibration_motor","sprocket","helical_gear","internal_gear","friction_wheel","brake_caliper","disc_coupling","flexible_coupling","rotary_table","indexing_table","turntable_bearing","grinding_wheel","drill_chuck","cnc_spindle","milling_cutter","gear_hob","robot_wrist"]), mkSet(["proximity_sensor","photo_sensor","temperature_sensor","pressure_switch","flow_switch","thermostat","safety_interlock","emergency_stop","check_valve","relief_valve","directional_valve","pneumatic_valve","flow_control","nozzle","spray_nozzle","fuel_injector"])];
function draw() {
  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = "#334155"; ctx.fillRect(0, H - GROUND, W, GROUND);
  ctx.font = "11px system-ui"; ctx.textAlign = "center";

  for (var hi = 0; hi < bodies.length; hi++) {          // خراطيم المضخة → المكبس
    var hb = bodies[hi];
    if (hb.type !== "piston") continue;
    var hl = pistonLink(hb);
    if (!hl.p) continue;
    ctx.save();
    ctx.lineWidth = 3; ctx.strokeStyle = hl.blocked ? "#ef4444" : "#38bdf8";
    ctx.setLineDash([8, 6]); ctx.lineDashOffset = hl.blocked ? 0 : -(performance.now() / 50) % 14;
    ctx.beginPath(); ctx.moveTo(hl.p.x, hl.p.y); ctx.lineTo(hb.x, hb.y); ctx.stroke();
    ctx.restore();
  }

  for (var i = 0; i < bodies.length; i++) {
    var b = bodies[i];
    ctx.save();
    if (b.type === "ball") {
      ctx.translate(b.x, b.y); ctx.rotate(b.angle);
      ctx.fillStyle = "#f87171"; ctx.beginPath(); ctx.arc(0, 0, b.size, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = "rgba(127,29,29,.8)"; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(b.size, 0); ctx.stroke();
      ctx.fillStyle = "rgba(255,255,255,.35)"; ctx.beginPath(); ctx.arc(-b.size * 0.3, -b.size * 0.3, b.size * 0.25, 0, Math.PI * 2); ctx.fill();
    } else if (b.type === "wheel") {
      ctx.translate(b.x, b.y); ctx.rotate(b.angle);
      ctx.fillStyle = "#0a0a0a"; ctx.strokeStyle = "#94a3b8"; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(0, 0, b.size, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.lineWidth = 1.5; ctx.strokeStyle = "#64748b";
      ctx.beginPath(); ctx.arc(0, 0, b.size * 0.55, 0, Math.PI * 2); ctx.stroke();
      for (var sp = 0; sp < 4; sp++) {
        var sa = sp * Math.PI / 2;
        ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(Math.cos(sa) * b.size * 0.55, Math.sin(sa) * b.size * 0.55); ctx.stroke();
      }
      ctx.fillStyle = "#94a3b8"; ctx.beginPath(); ctx.arc(0, 0, 3, 0, Math.PI * 2); ctx.fill();
    } else if (b.type === "motor") {
      ctx.translate(b.x, b.y);
      ctx.fillStyle = "#0c4a6e"; ctx.strokeStyle = "#38bdf8"; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(0, 0, b.size, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.rotate(b.angle);
      ctx.lineWidth = 4; ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(b.size - 4, 0); ctx.stroke();
      ctx.rotate(-b.angle);
      ctx.fillStyle = "#e2e8f0"; ctx.fillText("M " + Math.round(b.rpm) + "rpm", 0, b.size + 16);
    } else if (b.type === "dc_motor") {
      ctx.translate(b.x, b.y);
      ctx.fillStyle = "#431407"; ctx.strokeStyle = "#f97316"; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(0, 0, b.size, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.rotate(b.angle);
      ctx.lineWidth = 4; ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(b.size - 4, 0); ctx.stroke();
      ctx.rotate(-b.angle);
      // نقطتا التوصيل (+) و (−) للربط الكهربائي لاحقاً
      ctx.fillStyle = "#ef4444"; ctx.beginPath(); ctx.arc(-b.size * 0.45, -b.size - 5, 4, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "#1e293b"; ctx.strokeStyle = "#94a3b8"; ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.arc(b.size * 0.45, -b.size - 5, 4, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.fillStyle = "#e2e8f0"; ctx.fillText("DC " + Math.round(b.volt) + "V " + Math.round(motorRpm(b)) + "rpm", 0, b.size + 16);
    } else if (b.type === "gear") {
      ctx.translate(b.x, b.y); ctx.rotate(b.angle);
      gearPath(b.size, teethOf(b.size));
      ctx.fillStyle = "rgba(251,191,36,.25)"; ctx.strokeStyle = "#fbbf24"; ctx.lineWidth = 2;
      ctx.fill(); ctx.stroke();
      ctx.beginPath(); ctx.arc(0, 0, 5, 0, Math.PI * 2); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(b.size * 0.6, 0); ctx.stroke();
    } else if (b.type === "bevel") {
      ctx.translate(b.x, b.y); ctx.rotate(b.angle);
      gearPath(b.size, teethOf(b.size));
      ctx.fillStyle = "rgba(52,211,153,.22)"; ctx.strokeStyle = "#34d399"; ctx.lineWidth = 2;
      ctx.fill(); ctx.stroke();
      ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.arc(0, 0, b.size * 0.62, 0, Math.PI * 2); ctx.stroke();
      ctx.beginPath(); ctx.arc(0, 0, b.size * 0.25, 0, Math.PI * 2); ctx.stroke();
      for (var bv = 0; bv < 8; bv++) {
        var bva = bv * Math.PI / 4;
        ctx.beginPath(); ctx.moveTo(Math.cos(bva) * b.size * 0.25, Math.sin(bva) * b.size * 0.25);
        ctx.lineTo(Math.cos(bva) * b.size * 0.9, Math.sin(bva) * b.size * 0.9); ctx.stroke();
      }
    } else if (b.type === "worm") {
      var wl = b.size, wh = b.size * 0.55, wph = ((b.angle * 2.5) % 8 + 8) % 8;
      ctx.translate(b.x, b.y);
      ctx.fillStyle = "rgba(244,114,182,.18)"; ctx.fillRect(-wl, -wh, wl * 2, wh * 2);
      ctx.save();
      ctx.beginPath(); ctx.rect(-wl, -wh, wl * 2, wh * 2); ctx.clip();
      ctx.strokeStyle = "#f472b6"; ctx.lineWidth = 2;
      for (var wx = -wl - 16 + wph; wx < wl + 8; wx += 8) {      // خطوط حلزونية تتحرك مع الدوران
        ctx.beginPath(); ctx.moveTo(wx, wh); ctx.lineTo(wx + wh * 0.9, -wh); ctx.stroke();
      }
      ctx.restore();
      ctx.strokeStyle = "#f472b6"; ctx.lineWidth = 2.5;
      ctx.strokeRect(-wl, -wh, wl * 2, wh * 2);
      ctx.beginPath(); ctx.moveTo(-wl - 8, 0); ctx.lineTo(-wl, 0); ctx.moveTo(wl, 0); ctx.lineTo(wl + 8, 0); ctx.stroke();
    } else if (b.type === "flywheel") {
      ctx.translate(b.x, b.y); ctx.rotate(b.angle);
      ctx.fillStyle = "#1e293b"; ctx.strokeStyle = "#94a3b8"; ctx.lineWidth = 7;
      ctx.beginPath(); ctx.arc(0, 0, b.size - 3, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.lineWidth = 3; ctx.strokeStyle = "#64748b";
      for (var fs = 0; fs < 6; fs++) {
        var fa = fs * Math.PI / 3;
        ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(Math.cos(fa) * (b.size - 8), Math.sin(fa) * (b.size - 8)); ctx.stroke();
      }
      ctx.fillStyle = "#94a3b8"; ctx.beginPath(); ctx.arc(0, 0, b.size * 0.18, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "#fbbf24"; ctx.beginPath(); ctx.arc(b.size - 3, 0, 4, 0, Math.PI * 2); ctx.fill();
    } else if (b.type === "pulley") {
      ctx.translate(b.x, b.y); ctx.rotate(b.angle);
      ctx.strokeStyle = "#c084fc"; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(0, 0, b.size, 0, Math.PI * 2); ctx.stroke();
      ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(0, 0, b.size - 6, 0, Math.PI * 2); ctx.stroke();
      for (var s = 0; s < 3; s++) {
        var a = s * Math.PI * 2 / 3;
        ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(Math.cos(a) * (b.size - 6), Math.sin(a) * (b.size - 6)); ctx.stroke();
      }
    } else if (b.type === "spring") {
      ctx.strokeStyle = "#4ade80"; ctx.lineWidth = 2.5; ctx.lineJoin = "round";
      drawSpring(b.x, b.y, b.bx, b.by);
      ctx.fillStyle = "#94a3b8"; ctx.fillRect(b.x - 8, b.y - 6, 16, 6);
      ctx.fillStyle = "#4ade80"; ctx.beginPath(); ctx.arc(b.bx, b.by, BOB_R, 0, Math.PI * 2); ctx.fill();
    } else if (b.type === "pendulum") {
      var tx = b.x + Math.sin(b.th) * b.len, ty = b.y + Math.cos(b.th) * b.len;
      ctx.strokeStyle = "#a855f7"; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(b.x, b.y); ctx.lineTo(tx, ty); ctx.stroke();
      ctx.fillStyle = "#94a3b8"; ctx.beginPath(); ctx.arc(b.x, b.y, 4, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "#a855f7"; ctx.beginPath(); ctx.arc(tx, ty, 15, 0, Math.PI * 2); ctx.fill();
    } else if (b.type === "weight") {
      var ws = b.size;
      ctx.translate(b.x, b.y);
      ctx.fillStyle = "#64748b"; ctx.strokeStyle = "#e2e8f0"; ctx.lineWidth = 2.5;
      ctx.fillRect(-ws, -ws, ws * 2, ws * 2); ctx.strokeRect(-ws, -ws, ws * 2, ws * 2);
      ctx.strokeStyle = "#cbd5e1"; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(0, -ws - 4, 4, 0, Math.PI * 2); ctx.stroke();
      ctx.fillStyle = "#e2e8f0"; ctx.fillText("W", 0, 4);
    } else if (b.type === "anchor") {
      ctx.translate(b.x, b.y);
      ctx.fillStyle = "#fbbf24"; ctx.strokeStyle = "#78350f"; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(0, 0, b.size, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(-b.size * 0.5, -b.size * 0.5); ctx.lineTo(b.size * 0.5, b.size * 0.5);
      ctx.moveTo(b.size * 0.5, -b.size * 0.5); ctx.lineTo(-b.size * 0.5, b.size * 0.5); ctx.stroke();
    } else if (b.type === "beam") {
      var bhw = b.len / 2, bhh = b.size / 2;
      ctx.translate(b.x, b.y);
      ctx.fillStyle = "#475569"; ctx.fillRect(-bhw, -bhh, b.len, b.size);
      ctx.save();
      ctx.beginPath(); ctx.rect(-bhw, -bhh, b.len, b.size); ctx.clip();
      ctx.strokeStyle = "#64748b"; ctx.lineWidth = 1.5;
      for (var bx2 = -bhw - b.size; bx2 < bhw; bx2 += 12) {
        ctx.beginPath(); ctx.moveTo(bx2, bhh); ctx.lineTo(bx2 + b.size, -bhh); ctx.stroke();
      }
      ctx.restore();
      ctx.strokeStyle = "#94a3b8"; ctx.lineWidth = 2; ctx.strokeRect(-bhw, -bhh, b.len, b.size);
    } else if (b.type === "rod") {
      var rl = dist(b.x, b.y, b.ex, b.ey), ra = Math.atan2(b.ey - b.y, b.ex - b.x);
      ctx.translate(b.x, b.y); ctx.rotate(ra);
      ctx.fillStyle = "#64748b"; ctx.strokeStyle = "#cbd5e1"; ctx.lineWidth = 1.5;
      ctx.fillRect(-6, -5, rl + 12, 10); ctx.strokeRect(-6, -5, rl + 12, 10);
      ctx.fillStyle = "#0f172a"; ctx.strokeStyle = b.at ? "#fbbf24" : "#cbd5e1";
      ctx.beginPath(); ctx.arc(0, 0, 3.5, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.strokeStyle = b.bt ? "#fbbf24" : "#cbd5e1";
      ctx.beginPath(); ctx.arc(rl, 0, 3.5, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    } else if (isBelt(b)) {
      var chn = (b.type === "chain");
      var bA = b.at ? findBody(b.at.id) : null, bB = b.bt ? findBody(b.bt.id) : null;
      ctx.lineWidth = chn ? 5 : 3; ctx.strokeStyle = chn ? "#fbbf24" : "#d4d4d8"; ctx.lineJoin = "round";
      if (bA && bB && bA !== bB) {
        var r1 = beltR(bA), r2 = beltR(bB), dd = dist(bA.x, bA.y, bB.x, bB.y);
        if (dd > Math.abs(r1 - r2) + 1) {
          var ph = Math.atan2(bB.y - bA.y, bB.x - bA.x), al = Math.acos((r1 - r2) / dd);
          if (chn) { ctx.setLineDash([7, 4]); ctx.lineDashOffset = -(bA.angle * r1); }
          ctx.beginPath();
          ctx.moveTo(bA.x + r1 * Math.cos(ph + al), bA.y + r1 * Math.sin(ph + al));
          ctx.lineTo(bB.x + r2 * Math.cos(ph + al), bB.y + r2 * Math.sin(ph + al));
          ctx.arc(bB.x, bB.y, r2, ph + al, ph - al, true);
          ctx.lineTo(bA.x + r1 * Math.cos(ph - al), bA.y + r1 * Math.sin(ph - al));
          ctx.arc(bA.x, bA.y, r1, ph - al, ph + al, true);
          ctx.closePath(); ctx.stroke();
        }
      } else {
        ctx.setLineDash([6, 4]);
        ctx.beginPath(); ctx.moveTo(b.x, b.y); ctx.lineTo(b.ex, b.ey); ctx.stroke();
      }
      ctx.setLineDash([]);
      ctx.fillStyle = "#0f172a"; ctx.lineWidth = 2;
      ctx.strokeStyle = b.at ? "#fbbf24" : (chn ? "#fcd34d" : "#d4d4d8");
      ctx.beginPath(); ctx.arc(b.x, b.y, 5, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.strokeStyle = b.bt ? "#fbbf24" : (chn ? "#fcd34d" : "#d4d4d8");
      ctx.beginPath(); ctx.arc(b.ex, b.ey, 5, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    } else if (b.type === "rack") {
      ctx.translate(b.x, b.y);
      var hw = b.len / 2;
      ctx.fillStyle = "#9a3412"; ctx.strokeStyle = "#fb923c"; ctx.lineWidth = 2;
      ctx.fillRect(-hw, -7, b.len, 14); ctx.strokeRect(-hw, -7, b.len, 14);
      var n = Math.floor(b.len / PITCH), x0 = -n * PITCH / 2;
      ctx.fillStyle = "#c2410c";
      for (var t = 0; t < n; t++) {
        var tx0 = x0 + t * PITCH;
        ctx.beginPath();
        ctx.moveTo(tx0 + PITCH * 0.1, -7); ctx.lineTo(tx0 + PITCH * 0.3, -15);
        ctx.lineTo(tx0 + PITCH * 0.7, -15); ctx.lineTo(tx0 + PITCH * 0.9, -7);
        ctx.closePath(); ctx.fill(); ctx.stroke();
      }
    } else if (b.type === "pump") {
      ctx.translate(b.x, b.y);
      ctx.fillStyle = "rgba(37,99,235,.35)"; ctx.strokeStyle = "#60a5fa"; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(0, 0, b.size, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.rotate(b.angle);
      var pr = b.size * 0.6;
      ctx.strokeStyle = "#93c5fd"; ctx.fillStyle = "#93c5fd"; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.moveTo(-pr, 0); ctx.lineTo(pr, 0); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(pr, 0); ctx.lineTo(pr - 7, -5); ctx.lineTo(pr - 7, 5); ctx.closePath(); ctx.fill();
      ctx.rotate(-b.angle);
      ctx.fillStyle = "#e2e8f0"; ctx.fillText("P " + Math.round(b.rpm) + "rpm", 0, b.size + 16);
    } else if (b.type === "piston") {
      var pv = clamp(b.val, 0, 1), pl = b.len, pyH = 14;
      ctx.translate(b.x, b.y); ctx.rotate(b.ori >= 0.5 ? -Math.PI / 2 : 0);
      var hx = -pl / 2 + 6 + (pl - 12) * pv;
      ctx.fillStyle = "rgba(56,189,248,.28)"; ctx.fillRect(-pl / 2, -pyH, hx + pl / 2, pyH * 2);
      ctx.strokeStyle = "#38bdf8"; ctx.lineWidth = 2.5; ctx.strokeRect(-pl / 2, -pyH, pl, pyH * 2);
      ctx.strokeStyle = "#cbd5e1"; ctx.lineWidth = 5;
      ctx.beginPath(); ctx.moveTo(hx, 0); ctx.lineTo(hx + pl, 0); ctx.stroke();
      ctx.fillStyle = "#94a3b8"; ctx.fillRect(hx - 3, -pyH + 2, 6, pyH * 2 - 4);
    } else if (b.type === "valve") {
      var vs = b.size, vOpen = !!b.state;
      ctx.translate(b.x, b.y);
      ctx.fillStyle = vOpen ? "rgba(34,197,94,.35)" : "rgba(239,68,68,.35)";
      ctx.strokeStyle = vOpen ? "#22c55e" : "#ef4444"; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(0, -vs); ctx.lineTo(vs, 0); ctx.lineTo(0, vs); ctx.lineTo(-vs, 0); ctx.closePath(); ctx.fill(); ctx.stroke();
      ctx.beginPath();
      if (vOpen) { ctx.moveTo(-vs * 0.6, 0); ctx.lineTo(vs * 0.6, 0); } else { ctx.moveTo(0, -vs * 0.6); ctx.lineTo(0, vs * 0.6); }
      ctx.stroke();
      ctx.fillStyle = "#e2e8f0"; ctx.fillText(vOpen ? "مفتوح" : "مغلق", 0, vs + 14);
    } else if (b.type === "reservoir") {
      var rw = b.len, rh = b.size, lvl = clamp(b.val, 0, 1);
      ctx.translate(b.x, b.y);
      ctx.fillStyle = "rgba(56,189,248,.4)"; ctx.fillRect(-rw / 2, rh / 2 - rh * lvl, rw, rh * lvl);
      ctx.strokeStyle = "#94a3b8"; ctx.lineWidth = 3; ctx.lineJoin = "round";
      ctx.beginPath(); ctx.moveTo(-rw / 2, -rh / 2); ctx.lineTo(-rw / 2, rh / 2); ctx.lineTo(rw / 2, rh / 2); ctx.lineTo(rw / 2, -rh / 2); ctx.stroke();
      ctx.fillStyle = "#e2e8f0"; ctx.fillText("خزان", 0, rh / 2 + 14);
    } else if (b.type === "cam") {
      var cma = b.size + b.ecc, cmb = b.size;
      ctx.translate(b.x, b.y); ctx.rotate(b.angle);
      ctx.fillStyle = "rgba(45,212,191,.25)"; ctx.strokeStyle = "#2dd4bf"; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.ellipse(0, 0, cma, cmb, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(cma * 0.8, 0); ctx.stroke();
      ctx.fillStyle = "#2dd4bf"; ctx.beginPath(); ctx.arc(0, 0, 4, 0, Math.PI * 2); ctx.fill();
    } else if (b.type === "crank") {
      var kl = b.len, kx = Math.cos(b.angle) * kl, ky = Math.sin(b.angle) * kl;
      ctx.translate(b.x, b.y);
      ctx.save();
      ctx.setLineDash([3, 4]); ctx.strokeStyle = "#475569"; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(-kl - 8, 0); ctx.lineTo(kl + 8, 0); ctx.stroke();
      ctx.restore();
      ctx.strokeStyle = "#f472b6"; ctx.lineWidth = 5; ctx.lineCap = "round";
      ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(kx, ky); ctx.stroke();
      ctx.fillStyle = "#0f172a"; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.arc(0, 0, b.size * 0.6, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.beginPath(); ctx.arc(kx, ky, 6, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.fillStyle = "#f472b6"; ctx.fillRect(kx - 5, -5, 10, 10);
    } else if (b.type === "actuator") {
      var aL = actLen(b), aHous = b.rest * 0.85;
      ctx.translate(b.x, b.y); ctx.rotate(b.deg * Math.PI / 180);
      ctx.strokeStyle = "#cbd5e1"; ctx.lineWidth = 5; ctx.lineCap = "round";   // القضيب: خط متغير الطول
      ctx.beginPath(); ctx.moveTo(aHous, 0); ctx.lineTo(aL, 0); ctx.stroke();
      ctx.fillStyle = "rgba(251,146,60,.35)"; ctx.strokeStyle = "#fb923c"; ctx.lineWidth = 2.5;
      ctx.fillRect(-8, -8, aHous + 8, 16); ctx.strokeRect(-8, -8, aHous + 8, 16);
      ctx.fillStyle = "#0f172a"; ctx.beginPath(); ctx.arc(0, 0, 4, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.fillStyle = b.state ? "#fbbf24" : "#64748b";
      ctx.beginPath(); ctx.arc(aL, 0, 5, 0, Math.PI * 2); ctx.fill();
    } else if (b.type === "slider") {
      ctx.strokeStyle = "#64748b"; ctx.lineWidth = 4; ctx.lineCap = "round";
      ctx.beginPath(); ctx.moveTo(b.bx - b.len / 2, b.y); ctx.lineTo(b.bx + b.len / 2, b.y); ctx.stroke();
      ctx.lineWidth = 2; ctx.strokeStyle = "#94a3b8";
      ctx.beginPath();
      ctx.moveTo(b.bx - b.len / 2, b.y - 8); ctx.lineTo(b.bx - b.len / 2, b.y + 8);
      ctx.moveTo(b.bx + b.len / 2, b.y - 8); ctx.lineTo(b.bx + b.len / 2, b.y + 8);
      ctx.stroke();
      ctx.fillStyle = "#0e7490"; ctx.strokeStyle = "#22d3ee"; ctx.lineWidth = 2.5;
      ctx.fillRect(b.x - b.size, b.y - 11, b.size * 2, 22); ctx.strokeRect(b.x - b.size, b.y - 11, b.size * 2, 22);
      ctx.fillStyle = "#0f172a"; ctx.beginPath(); ctx.arc(b.x, b.y, 3, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    } else if (b.type === "limit_switch") {
      var lh = !!b.hit;
      ctx.translate(b.x, b.y);
      if (lh) { ctx.shadowColor = "#ef4444"; ctx.shadowBlur = 16; }
      ctx.fillStyle = lh ? "rgba(239,68,68,.6)" : "rgba(51,65,85,.9)"; ctx.strokeStyle = lh ? "#ef4444" : "#64748b"; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(0, 0, b.size, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.shadowBlur = 0;
      ctx.fillStyle = lh ? "#fecaca" : "#22c55e";
      ctx.beginPath(); ctx.arc(0, 0, b.size * 0.4, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "#e2e8f0"; ctx.fillText(lh ? "ON" : "LS", 0, b.size + 14);
    } else if (b.type === "robot_base") {
      ctx.translate(b.x,b.y); ctx.rotate(b.heading || 0);
      ctx.fillStyle="#164e63";ctx.strokeStyle="#67e8f9";ctx.lineWidth=2.5;
      ctx.beginPath();ctx.roundRect(-b.len/2,-b.size/2,b.len,b.size,10);ctx.fill();ctx.stroke();
      ctx.fillStyle="#e0f2fe";ctx.font="bold 11px system-ui";ctx.fillText("ROBOT",0,4);
      ctx.fillStyle="#fbbf24";ctx.beginPath();ctx.arc(b.len*.28,0,4,0,Math.PI*2);ctx.fill();
      ctx.strokeStyle="#a5f3fc";ctx.beginPath();ctx.moveTo(0,-b.size/2);ctx.lineTo(0,-b.size/2-12);ctx.stroke();
    } else if (b.type === "robot_joint" || b.type === "robot_servo") {
      ctx.translate(b.x,b.y);ctx.rotate((b.deg||0)*Math.PI/180);
      ctx.fillStyle="#7c3aed";ctx.strokeStyle="#c4b5fd";ctx.lineWidth=2;ctx.beginPath();ctx.arc(0,0,b.size,0,Math.PI*2);ctx.fill();ctx.stroke();
      ctx.beginPath();ctx.moveTo(0,0);ctx.lineTo(b.size+8,0);ctx.stroke();ctx.fillStyle="#fff";ctx.font="9px system-ui";ctx.fillText("J",0,3);
    } else if (b.type === "robot_wheel" || b.type === "drone_rotor") {
      ctx.translate(b.x,b.y);ctx.rotate(b.angle||0);ctx.fillStyle="#111827";ctx.strokeStyle="#94a3b8";ctx.lineWidth=3;ctx.beginPath();ctx.arc(0,0,b.size,0,Math.PI*2);ctx.fill();ctx.stroke();
      for(var rw=0;rw<4;rw++){ctx.beginPath();ctx.moveTo(0,0);ctx.lineTo(Math.cos(rw*Math.PI/2)*b.size*.85,Math.sin(rw*Math.PI/2)*b.size*.85);ctx.stroke();}
    } else if (b.type === "lidar" || b.type === "ultrasonic" || b.type === "robot_camera" || b.type === "imu" || b.type === "line_sensor") {
      ctx.translate(b.x,b.y);ctx.fillStyle=b.type==="robot_camera"?"#1d4ed8":"#0f766e";ctx.strokeStyle="#99f6e4";ctx.lineWidth=2;ctx.beginPath();ctx.arc(0,0,b.size,0,Math.PI*2);ctx.fill();ctx.stroke();
      ctx.fillStyle="#f8fafc";ctx.font="9px system-ui";ctx.fillText(b.type==="lidar"?"L":b.type==="ultrasonic"?"US":b.type==="robot_camera"?"CAM":b.type==="imu"?"IMU":"IR",0,3);
      if(b.type==="lidar"||b.type==="ultrasonic"||b.type==="robot_camera"){ctx.globalAlpha=.16;ctx.fillStyle="#38bdf8";ctx.beginPath();ctx.moveTo(0,0);ctx.arc(0,0,b.range||90,-.55,.55);ctx.closePath();ctx.fill();}
    } else if (b.type === "robot_battery" || b.type === "robot_controller" || b.type === "motor_driver") {
      ctx.translate(b.x,b.y);ctx.fillStyle=b.type==="robot_battery"?"#854d0e":"#1e40af";ctx.strokeStyle="#fde68a";ctx.lineWidth=2;ctx.beginPath();ctx.roundRect(-b.size,-b.size*.65,b.size*2,b.size*1.3,5);ctx.fill();ctx.stroke();ctx.fillStyle="#fff";ctx.font="9px system-ui";ctx.fillText(b.type==="robot_battery"?"BAT":b.type==="motor_driver"?"DRV":"CPU",0,3);
    } else if (b.type === "arm_link" || b.type === "robot_leg" || b.type === "robot_track") {
      ctx.translate(b.x,b.y);ctx.rotate((b.deg||0)*Math.PI/180);ctx.fillStyle=b.type==="robot_leg"?"#475569":"#334155";ctx.strokeStyle="#cbd5e1";ctx.lineWidth=2;ctx.beginPath();ctx.roundRect(-b.len/2,-b.size/2,b.len,b.size,5);ctx.fill();ctx.stroke();
    } else if (window.CUSTOM_DRAW && CUSTOM_DRAW[b.type]) {
      CUSTOM_DRAW[b.type](b);
    } else {
      // رسم رمزي للمكونات الميكانيكية الموسعة
      ctx.translate(b.x, b.y);
      var label = NAMES[b.type] || b.type, radius = clamp(b.size || 24, 10, 60);
      var palette = ["#38bdf8","#34d399","#f59e0b","#c084fc","#fb7185"];
      var ci = Math.abs(b.type.length * 7 + b.type.charCodeAt(0)) % palette.length;
      ctx.strokeStyle = palette[ci]; ctx.fillStyle = "rgba(30,41,59,.92)"; ctx.lineWidth = 2.5;
      if (SHAPE_SETS[0][b.type]) {
        ctx.beginPath(); ctx.rect(-radius*1.45,-radius*.55,radius*2.9,radius*1.1); ctx.fill(); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(-radius,-radius*.25); ctx.lineTo(radius,radius*.25); ctx.stroke();
      } else if (SHAPE_SETS[1][b.type]) {
        ctx.beginPath(); ctx.arc(0,0,radius,0,Math.PI*2); ctx.fill(); ctx.stroke();
        ctx.beginPath(); ctx.arc(0,0,radius*.38,0,Math.PI*2); ctx.stroke();
        for (var gi=0;gi<4;gi++){var ga=gi*Math.PI/2;ctx.beginPath();ctx.moveTo(Math.cos(ga)*radius*.4,Math.sin(ga)*radius*.4);ctx.lineTo(Math.cos(ga)*radius*.9,Math.sin(ga)*radius*.9);ctx.stroke();}
      } else if (SHAPE_SETS[2][b.type]) {
        ctx.beginPath(); ctx.moveTo(0,-radius); ctx.lineTo(radius,radius*.75); ctx.lineTo(-radius,radius*.75); ctx.closePath(); ctx.fill(); ctx.stroke();
        ctx.beginPath(); ctx.arc(0,0,radius*.22,0,Math.PI*2); ctx.stroke();
      } else {
        ctx.beginPath(); ctx.rect(-radius,-radius*.7,radius*2,radius*1.4); ctx.fill(); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(-radius*.6,0); ctx.lineTo(radius*.6,0); ctx.stroke();
      }
      ctx.fillStyle = "#e2e8f0"; ctx.font = "10px system-ui"; ctx.textAlign = "center";
      ctx.fillText(label, 0, radius + 14);
    }
    ctx.restore();
  }

  if (sel && bodies.indexOf(sel) >= 0) {
    if (sel.type === "spring") ring(sel.bx, sel.by, BOB_R + 5);
    else if (sel.type === "pendulum") ring(sel.x + Math.sin(sel.th) * sel.len, sel.y + Math.cos(sel.th) * sel.len, 20);
    else if (isLink(sel)) { ring(sel.x, sel.y, 12); ring(sel.ex, sel.ey, 12); }
    else if (sel.type === "rack") {
      ctx.save(); ctx.setLineDash([4, 4]); ctx.strokeStyle = "#e2e8f0"; ctx.lineWidth = 1;
      ctx.strokeRect(sel.x - sel.len / 2 - 4, sel.y - 19, sel.len + 8, 34); ctx.restore();
    }
    else if (sel.type === "piston") ring(sel.x, sel.y, sel.len / 2 + 14);
    else if (sel.type === "reservoir") {
      ctx.save(); ctx.setLineDash([4, 4]); ctx.strokeStyle = "#e2e8f0"; ctx.lineWidth = 1;
      ctx.strokeRect(sel.x - sel.len / 2 - 6, sel.y - sel.size / 2 - 6, sel.len + 12, sel.size + 12); ctx.restore();
    }
    else if (sel.type === "cam") ring(sel.x, sel.y, sel.size + sel.ecc + 6);
    else if (sel.type === "crank") ring(sel.x, sel.y, sel.len + 10);
    else if (sel.type === "actuator") { var stp = actTip(sel); ring(sel.x, sel.y, 12); ring(stp.x, stp.y, 12); }
    else if (sel.type === "slider") rectRing(sel.x, sel.y, sel.size + 5, 16);
    else if (sel.type === "beam") rectRing(sel.x, sel.y, sel.len / 2 + 5, sel.size / 2 + 5);
    else if (sel.type === "weight") rectRing(sel.x, sel.y, sel.size + 5, sel.size + 5);
    else ring(sel.x, sel.y, (isRot(sel) ? sel.size + 12 : sel.size + 6));
    if (sel.fixed && hasFixed(sel)) {
      ctx.fillStyle = "#fbbf24"; ctx.textAlign = "left";
      ctx.fillText("📌", sel.x - 6, sel.y - 14 - ((isCircBody(sel) || sel.type === "weight") ? sel.size : 0));
      ctx.textAlign = "center";
    }
  }
  ctx.fillStyle = "#64748b"; ctx.textAlign = "left";
  ctx.fillText("g = " + (G / PX_PER_M).toFixed(1) + " m/s²", 8, 14);
}

function loop(t) {
  var dt = Math.min(0.05, ((t - last) / 1000) || 0);
  last = t;
  if (!paused) {
    acc += dt;
    var n = 0;
    while (acc >= 1 / 120 && n < 10) { step(1 / 120); acc -= 1 / 120; n++; }
  }
  draw();
  requestAnimationFrame(loop);
}

// ---------------------------------------------------------------- لوحة الخصائص
function hideProps() { props.style.display = "none"; }
function hasFixed(b) { return b.type !== "spring" && b.type !== "pendulum" && !isBelt(b) && NEW_TYPES.indexOf(b.type) < 0; }
function fieldsFor(b) {
  var f = [];
  if (isCircBody(b)) f.push({ k: "size", l: "نصف القطر", min: 8, max: 120, step: 1 });
  if (isMotor(b)) f.push({ k: "rpm", l: b.type === "dc_motor" ? "السرعة عند 12V (rpm)" : "السرعة rpm", min: -300, max: 300, step: 1 });
  if (TYPES.indexOf(b.type) >= 0 && !isCircBody(b) && !isLink(b) &&
      ["spring","pendulum","rod","rack","beam","weight","pump","piston","valve","reservoir","cam","crank","actuator","slider","limit_switch"].indexOf(b.type) < 0) {
    f.push({ k: "size", l: "الحجم", min: 8, max: 80, step: 1 });
    f.push({ k: "len", l: "الطول", min: 20, max: 300, step: 1 });
    if (["shaft","fan","compressor","hydraulic_motor","vibration_motor","drill","lathe"].indexOf(b.type) >= 0)
      f.push({ k: "rpm", l: "السرعة rpm", min: -500, max: 500, step: 1 });
  }

  if (b.type === "dc_motor") f.push({ k: "volt", l: "الجهد V", min: 1, max: 48, step: 1 });
  if (b.type === "flywheel") f.push({ k: "rpm", l: "سرعة ابتدائية rpm", min: -300, max: 300, step: 1 });
  if (b.type === "weight") f.push({ k: "size", l: "نصف الضلع", min: 8, max: 60, step: 1 });
  if (b.type === "beam") {
    f.push({ k: "len", l: "الطول", min: 40, max: 400, step: 1 });
    f.push({ k: "size", l: "السماكة", min: 6, max: 40, step: 1 });
  }
  if (b.type === "spring") {
    f.push({ k: "k", l: "ثابت النابض k", min: 5, max: 400, step: 1 });
    f.push({ k: "rest", l: "الطول الطبيعي", min: 30, max: 300, step: 1 });
  }
  if (b.type === "pendulum") f.push({ k: "len", l: "الطول", min: 40, max: 300, step: 1 });
  if (b.type === "rod") f.push({ k: "len", l: "الطول", min: 20, max: 300, step: 1 });
  if (b.type === "rack") f.push({ k: "len", l: "الطول", min: 60, max: 400, step: 1 });
  if (b.type === "pump") {
    f.push({ k: "size", l: "نصف القطر", min: 12, max: 60, step: 1 });
    f.push({ k: "rpm", l: "سرعة الضخ rpm", min: 0, max: 300, step: 1 });
  }
  if (b.type === "piston") {
    f.push({ k: "len", l: "الطول", min: 40, max: 200, step: 1 });
    f.push({ k: "spd", l: "السرعة", min: 0.1, max: 5, step: 0.1 });
    f.push({ k: "ori", l: "الاتجاه (0 أفقي، 1 رأسي)", min: 0, max: 1, step: 1 });
  }
  if (b.type === "valve") f.push({ k: "size", l: "الحجم", min: 10, max: 40, step: 1 });
  if (b.type === "reservoir") {
    f.push({ k: "len", l: "العرض", min: 40, max: 250, step: 1 });
    f.push({ k: "size", l: "الارتفاع", min: 30, max: 120, step: 1 });
    f.push({ k: "val", l: "مستوى السائل (0-1)", min: 0, max: 1, step: 0.05 });
  }
  if (b.type === "cam") {
    f.push({ k: "size", l: "نصف القطر", min: 10, max: 80, step: 1 });
    f.push({ k: "ecc", l: "الانحراف", min: 0, max: 40, step: 1 });
    f.push({ k: "rpm", l: "السرعة rpm", min: -300, max: 300, step: 1 });
  }
  if (b.type === "crank") {
    f.push({ k: "len", l: "طول الذراع", min: 15, max: 120, step: 1 });
    f.push({ k: "rpm", l: "السرعة rpm", min: -300, max: 300, step: 1 });
  }
  if (b.type === "actuator") {
    f.push({ k: "len", l: "أقصى طول", min: 40, max: 300, step: 1 });
    f.push({ k: "rest", l: "أدنى طول", min: 20, max: 250, step: 1 });
    f.push({ k: "deg", l: "الزاوية (0 يمين، 90 أسفل)", min: -180, max: 180, step: 1 });
    f.push({ k: "spd", l: "السرعة", min: 0.1, max: 5, step: 0.1 });
  }
  if (b.type === "slider") {
    f.push({ k: "len", l: "طول السكة", min: 60, max: 400, step: 1 });
    f.push({ k: "size", l: "نصف عرض الكتلة", min: 8, max: 60, step: 1 });
    f.push({ k: "k", l: "ثابت الإرجاع (0 = حر)", min: 0, max: 400, step: 1 });
  }
  if (b.type === "limit_switch") f.push({ k: "size", l: "الحجم", min: 8, max: 40, step: 1 });
  if (b.type === "hydraulic_cylinder") {
    f.push({ k: "len", l: "طول الأسطوانة", min: 50, max: 220, step: 1 });
    f.push({ k: "spd", l: "معامل السرعة", min: 0.1, max: 4, step: 0.1 });
  }
  if (b.type === "hydraulic_motor") f.push({ k: "spd", l: "معامل السرعة", min: 0.1, max: 4, step: 0.1 });
  if (b.type === "compressor") f.push({ k: "pressure", l: "الضغط المتراكم bar", min: 0, max: 10, step: 0.1 });
  if (b.type === "air_tank") f.push({ k: "pressure", l: "ضغط الخزان bar", min: 0, max: 10, step: 0.1 });
  if (b.type === "spring_damper") {
    f.push({ k: "k", l: "صلابة النابض k", min: 5, max: 500, step: 1 });
    f.push({ k: "damp", l: "التخميد", min: 0, max: 20, step: 0.1 });
  }
  if (b.type === "torsion_spring") f.push({ k: "k", l: "ثابت الالتواء", min: 5, max: 300, step: 1 });
  // حقول الروبوت: تحل محل أي حقل عام بنفس المفتاح
  function put() {
    for (var n = 0; n < arguments.length; n++) {
      var d = arguments[n];
      f = f.filter(function (x) { return x.k !== d.k; });
      f.push(d);
    }
  }
  if (b.type === "robot_base") put({k:"cmdV",l:"السرعة",min:-100,max:100,step:1},{k:"cmdW",l:"الدوران",min:-2.5,max:2.5,step:0.1},{k:"battery",l:"شحن البطارية %",min:0,max:100,step:1});
  if (b.type === "robot_joint" || b.type === "robot_servo") put({k:"deg",l:"زاوية المفصل °",min:-180,max:180,step:1},{k:"minAngle",l:"الحد الأدنى °",min:-180,max:0,step:1},{k:"maxAngle",l:"الحد الأعلى °",min:0,max:180,step:1});
  if (b.type === "robot_battery") put({k:"volt",l:"الجهد V",min:3,max:48,step:1},{k:"capacity",l:"السعة mAh",min:500,max:20000,step:100},{k:"charge",l:"الشحن %",min:0,max:100,step:1});
  if (b.type === "lidar" || b.type === "ultrasonic") put({k:"range",l:"مدى الاستشعار",min:20,max:250,step:5});
  if (b.type === "arm_link" || b.type === "robot_leg" || b.type === "robot_track") put({k:"len",l:"الطول",min:20,max:180,step:1},{k:"deg",l:"زاوية الوصلة °",min:-180,max:180,step:1});
  return f;
}
var MM_PER_PX = 1000 / PX_PER_M;                       // 10 مم لكل بكسل
var LEN_KEYS = { size: 1, len: 1, rest: 1, ecc: 1, range: 1 };  // حقول الأطوال
function applyProp(b, f, raw) {
  var v = parseFloat(raw);
  if (!isFinite(v)) return;
  v = clamp(v, f.min, f.max);
  if (f.k === "len" && b.type === "rod") setRodLen(b, v);
  else b[f.k] = v;
  if (b.type === "rack") { var hw = Math.min(b.len / 2, W / 2); b.x = clamp(b.x, hw, W - hw); }
  if (b.type === "actuator" && b.rest > b.len - 5) b.rest = b.len - 5;
  if (b.type === "flywheel" && f.k === "rpm") { b.w = b.rpm * 2 * Math.PI / 60; b.fw = b.w; }
  if ((isCircBody(b) || b.type === "weight") && b.y + b.size > H - GROUND && !b.fixed) b.y = H - GROUND - b.size;
}
function showProps(b) {
  document.getElementById("out").style.display = "none";
  document.getElementById("pTitle").textContent = NAMES[b.type] || b.type;
  pFields.innerHTML = "";
  var defs = fieldsFor(b);
  defs.forEach(function (f) {
    var lab = document.createElement("label");
    lab.appendChild(document.createTextNode(f.l));
    var inp = document.createElement("input");
    // الأطوال تُعرض بالمليمتر (الحالة الداخلية بالبكسل: 100 بكسل = 1 متر)
    var u = LEN_KEYS[f.k] ? MM_PER_PX : 1;
    inp.type = "number"; inp.min = f.min * u; inp.max = f.max * u; inp.step = f.step * u;
    var show = function () { return Math.round(b[f.k] * u * 100) / 100; };
    inp.value = show();
    inp.addEventListener("input", function () { applyProp(b, f, parseFloat(inp.value) / u); });
    inp.addEventListener("change", function () { applyProp(b, f, parseFloat(inp.value) / u); inp.value = show(); });
    lab.appendChild(inp);
    if (u !== 1) lab.appendChild(document.createTextNode(" mm"));
    pFields.appendChild(lab);
  });
  if (hasFixed(b)) {
    var fb = document.createElement("button");
    var paintFix = function () {
      fb.textContent = b.fixed ? "📌 إلغاء التثبيت" : "📌 تثبيت";
      fb.className = b.fixed ? "primary" : "";
    };
    fb.addEventListener("click", function () {
      b.fixed = !b.fixed;
      if (b.fixed) { b.vx = 0; b.vy = 0; b.ox = b.x; b.oy = b.y; b.eox = b.ex; b.eoy = b.ey; }
      paintFix();
    });
    paintFix();
    pFields.appendChild(fb);
  }
  if (b.type === "brake" || b.type === "clutch") {
    var mb = document.createElement("button");
    var paintM = function () {
      mb.textContent = b.type === "brake" ? (b.state ? "🟢 الفرامل محررة" : "🔴 تفعيل الفرامل") : (b.state ? "🟢 القابض موصول" : "🔴 القابض مفصول");
      mb.className = b.state ? "primary" : "danger";
    };
    mb.addEventListener("click", function () { b.state = !b.state; paintM(); });
    paintM(); pFields.appendChild(mb);
  }
  if (b.type === "valve") {
    var vb = document.createElement("button");
    var paintV = function () {
      vb.textContent = b.state ? "🟢 مفتوح (اضغط للإغلاق)" : "🔴 مغلق (اضغط للفتح)";
      vb.className = b.state ? "primary" : "danger";
    };
    vb.addEventListener("click", function () { b.state = !b.state; paintV(); });
    paintV();
    pFields.appendChild(vb);
  }
  if (b.type === "actuator") {
    var ab = document.createElement("button");
    var paintA = function () {
      ab.textContent = b.state ? "⏸ إيقاف المشغل" : "▶ تشغيل المشغل";
      ab.className = b.state ? "primary" : "";
    };
    ab.addEventListener("click", function () { b.state = !b.state; paintA(); });
    paintA();
    pFields.appendChild(ab);
  }
  if (["flow_meter","thermometer","air_tank","compressor","hydraulic_cylinder","hydraulic_motor"].indexOf(b.type) >= 0) {
    var meter = document.createElement("span"); meter.style.fontSize = "12px";
    if (b.type === "flow_meter") meter.textContent = "القراءة الحالية: " + (b.reading || 0).toFixed(2) + " وحدة تدفق";
    else if (b.type === "thermometer") meter.textContent = "الحرارة التقديرية: " + (b.reading || 20).toFixed(1) + " °C";
    else if (b.type === "air_tank" || b.type === "compressor") meter.textContent = "الضغط الحالي: " + (b.pressure || 0).toFixed(2) + " bar";
    else if (b.type === "hydraulic_cylinder") meter.textContent = "التدفق: " + (b.flow || 0).toFixed(2) + " دورة/ث";
    else meter.textContent = "سرعة المحرك الهيدروليكي: " + ((b.w || 0) * 60 / (2 * Math.PI)).toFixed(1) + " rpm";
    pFields.appendChild(meter);
  }
  if (b.type === "robot_base") {
    var drive = document.createElement("div"); drive.style.display="flex"; drive.style.flexWrap="wrap"; drive.style.gap="6px";
    function cmd(label,v,w){var bt=document.createElement("button");bt.textContent=label;bt.onclick=function(){b.autonomy=false;b.cmdV=v;b.cmdW=w;};drive.appendChild(bt);}
    cmd("⬆ أمام",45,0);cmd("⬇ خلف",-35,0);cmd("↶ يسار",0,-1.2);cmd("↷ يمين",0,1.2);
    var stop=document.createElement("button");stop.textContent="⏹ توقف";stop.className="danger";stop.onclick=function(){b.cmdV=0;b.cmdW=0;b.autonomy=false;};drive.appendChild(stop);
    var auto=document.createElement("button");auto.textContent=b.autonomy?"إيقاف الذاتي":"تشغيل تجوال ذاتي";auto.onclick=function(){b.autonomy=!b.autonomy;b.cmdV=0;b.cmdW=0;showProps(b);};drive.appendChild(auto);
    pFields.appendChild(drive);
  }
  if (HINTS[b.type] || TYPES.indexOf(b.type) >= 0) {
    var hint = document.createElement("span");
    hint.style.fontSize = "12px";
    hint.textContent = HINTS[b.type] || "عنصر ميكانيكي إضافي للتركيب والتوضيح البصري. يمكن تغيير موضعه وحجمه وخصائصه؛ لا تمثل وظيفته محاكاة هندسية كاملة.";
    pFields.appendChild(hint);
  }
  if (isLink(b) && (b.at || b.bt)) {
    var ub = document.createElement("button");
    ub.textContent = "فك الربط";
    ub.addEventListener("click", function () { b.at = null; b.bt = null; ub.style.display = "none"; });
    pFields.appendChild(ub);
  }
  props.style.display = "block";
}

// ---------------------------------------------------------------- السحب والإفلات
function pt(e) { var r = cv.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; }

function segDist(px, py, x1, y1, x2, y2) {
  var dx = x2 - x1, dy = y2 - y1, l2 = dx * dx + dy * dy;
  var t = l2 ? clamp(((px - x1) * dx + (py - y1) * dy) / l2, 0, 1) : 0;
  return dist(px, py, x1 + t * dx, y1 + t * dy);
}

function pick(p) {
  var best = null, bd = 1e9;
  function test(b, part, d, r) {
    if (d <= r && d < bd) { bd = d; best = { b: b, part: part }; }
  }
  for (var i = bodies.length - 1; i >= 0; i--) {
    var b = bodies[i];
    if (b.type === "spring") {
      test(b, "bob", dist(p.x, p.y, b.bx, b.by), 24); test(b, "main", dist(p.x, p.y, b.x, b.y), 22);
    } else if (b.type === "spring_damper") {
      test(b, "bob", dist(p.x, p.y, b.x, b.y + b.len + (b.ext || 0)), 24); test(b, "main", dist(p.x, p.y, b.x, b.y), 22);
    } else if (b.type === "pendulum") {
      test(b, "bob", dist(p.x, p.y, b.x + Math.sin(b.th) * b.len, b.y + Math.cos(b.th) * b.len), 26);
      test(b, "main", dist(p.x, p.y, b.x, b.y), 22);
    } else if (isLink(b)) {
      if (!isBelt(b) || !b.at) test(b, "a", dist(p.x, p.y, b.x, b.y), 22);
      if (!isBelt(b) || !b.bt) test(b, "b", dist(p.x, p.y, b.ex, b.ey), 22);
      test(b, "mid", segDist(p.x, p.y, b.x, b.y, b.ex, b.ey) + 6, 20);
    } else if (b.type === "rack") {
      if (Math.abs(p.x - b.x) <= b.len / 2 + 6 && p.y >= b.y - 20 && p.y <= b.y + 12) test(b, "main", 5, 6);
    } else if (b.type === "piston") {
      test(b, "main", dist(p.x, p.y, b.x, b.y), Math.max(26, b.len / 2 + 8));
    } else if (b.type === "reservoir") {
      if (Math.abs(p.x - b.x) <= b.len / 2 + 6 && Math.abs(p.y - b.y) <= b.size / 2 + 6) test(b, "main", dist(p.x, p.y, b.x, b.y), 1e9);
    } else if (b.type === "cam") {
      test(b, "main", dist(p.x, p.y, b.x, b.y), b.size + b.ecc + 10);
    } else if (b.type === "crank") {
      test(b, "main", dist(p.x, p.y, b.x, b.y), Math.max(b.len, 16) + 12);
    } else if (b.type === "actuator") {
      var pt2 = actTip(b);
      test(b, "main", Math.min(dist(p.x, p.y, b.x, b.y), segDist(p.x, p.y, b.x, b.y, pt2.x, pt2.y)), 22);
    } else if (b.type === "slider") {
      if (Math.abs(p.x - b.x) <= b.size + 8 && Math.abs(p.y - b.y) <= 20) test(b, "main", dist(p.x, p.y, b.x, b.y), 1e9);
    } else if (b.type === "beam") {
      if (Math.abs(p.x - b.x) <= b.len / 2 + 6 && Math.abs(p.y - b.y) <= b.size / 2 + 8) test(b, "main", dist(p.x, p.y, b.x, b.y), 1e9);
    } else if (b.type === "weight") {
      if (Math.abs(p.x - b.x) <= b.size + 8 && Math.abs(p.y - b.y) <= b.size + 8) test(b, "main", dist(p.x, p.y, b.x, b.y), 1e9);
    } else {
      test(b, "main", dist(p.x, p.y, b.x, b.y), isRot(b) ? b.size + 12 : b.size + 10);
    }
  }
  return best;
}

cv.addEventListener("pointerdown", function (e) {
  var p = pt(e);
  drag = pick(p);
  if (drag) {
    sel = drag.b;
    drag.sx = p.x; drag.sy = p.y; drag.lx = p.x; drag.ly = p.y; drag.lt = performance.now(); drag.moved = false;
    try { cv.setPointerCapture(e.pointerId); } catch (err) {}
  } else { sel = null; hideProps(); }
});
cv.addEventListener("pointermove", function (e) {
  if (!drag) return;
  var p = pt(e), b = drag.b;
  if (!drag.moved) {
    if (dist(p.x, p.y, drag.sx, drag.sy) < 6) return;
    drag.moved = true;
  }
  var x = clamp(p.x, 0, W), y = clamp(p.y, 0, H - GROUND);
  if (drag.part === "bob") {
    if (b.type === "spring") { b.bx = x; b.by = y; b.bvx = 0; b.bvy = 0; }
    else if (b.type === "spring_damper") { b.ext = clamp(y - b.y - b.len, 20 - b.len, 200); b.bvy = 0; }
    else { b.th = Math.atan2(x - b.x, y - b.y); b.om = 0; }
  } else if (drag.part === "a") {
    b.at = null; b.x = x; b.y = y;
  } else if (drag.part === "b") {
    b.bt = null; b.ex = x; b.ey = y;
  } else if (drag.part === "mid") {
    if (isBelt(b) && (b.at || b.bt)) return;   // الحزام/السلسلة المربوطة لا تتحرك بالسحب (استخدم فك الربط)
    var mx = x - drag.lx, my = y - drag.ly;
    b.at = null; b.bt = null;
    b.x += mx; b.y += my; b.ex += mx; b.ey += my;
    drag.lx = x; drag.ly = y;
  } else if (b.type === "slider") {
    // سحب المنزلق ينقل السكة ونقطة الإرجاع معه
    var sdx = clamp(b.x + (x - drag.lx), 20, W - 20) - b.x;
    var sdy = clamp(b.y + (y - drag.ly), 10, H - GROUND - 10) - b.y;
    b.x += sdx; b.bx += sdx; b.ox += sdx; b.y += sdy;
    drag.lx = x; drag.ly = y;
  } else {
    var now = performance.now(), dtt = Math.max(1, now - drag.lt) / 1000;
    if (isRoll(b)) {
      b.vx = clamp((x - drag.lx) / dtt, -1500, 1500);
      b.vy = clamp((y - drag.ly) / dtt, -1500, 1500);
    }
    b.x = x; b.y = y;
    drag.lx = x; drag.ly = y; drag.lt = now;
  }
});
function endDrag() {
  if (drag) {
    var b = drag.b;
    if (b.type === "valve" && !drag.moved) b.state = !b.state;      // نقرة = فتح/غلق
    if (isLink(b) && drag.moved && (drag.part === "a" || drag.part === "b")) { tryAttach(b, drag.part); refreshLen(b); }
    if (!drag.moved || props.style.display === "block") showProps(b);
  }
  drag = null;
}
cv.addEventListener("pointerup", endDrag);
cv.addEventListener("pointercancel", function () { drag = null; });

// ---------------------------------------------------------------- حفظ / تحميل / تصدير / تراجع
var undoSnap = null;
function serialize() {
  var idx = {};
  bodies.forEach(function (b, i) { idx[b.id] = i; });
  return { v: 5, g: +(G / PX_PER_M).toFixed(2), bodies: bodies.map(function (b) {
    var o = { type: b.type, x: b.x, y: b.y, size: b.size, rpm: b.rpm, k: b.k, rest: b.rest,
              len: b.len, th: b.th, fixed: !!b.fixed,
              state: !!b.state, ecc: b.ecc, spd: b.spd, ori: b.ori, level: b.val,
              volt: b.volt, deg: b.deg, cmdV: b.cmdV, cmdW: b.cmdW, heading: b.heading,
              autonomy: b.autonomy, battery: b.battery, capacity: b.capacity, charge: b.charge,
              range: b.range, minAngle: b.minAngle, maxAngle: b.maxAngle, name: b.name, side: b.side, robotBaseIndex: undefined };
    if (b.robotBaseId !== undefined && idx[b.robotBaseId] !== undefined) { o.robotBaseIndex = idx[b.robotBaseId]; o.localX = b.localX; o.localY = b.localY; }
    if (b.type === "slider") { o.rx = b.bx; o.ro = b.ox; }
    if (b.type === "spring") { o.bobx = b.bx; o.boby = b.by; o.bvx = b.bvx; o.bvy = b.bvy; }
    if (b.type === "spring_damper") { o.damp = b.damp; o.ext = b.ext || 0; o.bvy = b.bvy; }
    if (isLink(b)) {
      o.ex = b.ex; o.ey = b.ey;
      if (b.at && idx[b.at.id] !== undefined) o.at = { i: idx[b.at.id], d: b.at.d, a: b.at.a };
      if (b.bt && idx[b.bt.id] !== undefined) o.bt = { i: idx[b.bt.id], d: b.bt.d, a: b.bt.a };
    }
    return o;
  }) };
}
function pushUndo() { try { undoSnap = JSON.stringify(serialize()); } catch (e) { undoSnap = null; } }
function loadScene(s) {
  if (!s || !s.bodies || !s.bodies.length) return false;
  var nb = [], i, it, b, o, t;
  for (i = 0; i < s.bodies.length && i < 600; i++) {
    it = s.bodies[i]; t = it ? String(it.type) : "";
    if (TYPES.indexOf(t) < 0) { nb.push(null); continue; }
    o = { size: num(it.size, 30, 8, 120), rpm: num(it.rpm, 0, -300, 300), k: num(it.k, 60, 0, 400),
          rest: num(it.rest, 90, 10, 300), len: num(it.len, 120, 20, 500), th: num(it.th, 0, -3.2, 3.2), fixed: !!it.fixed,
          state: it.state === undefined ? true : !!it.state, ecc: num(it.ecc, 12, 0, 40),
          spd: num(it.spd, 1, 0.1, 5), ori: num(it.ori, 0, 0, 1),
          volt: num(it.volt, 12, 1, 48), deg: num(it.deg, 0, -180, 180),
          cmdV: num(it.cmdV, 0, -100, 100), cmdW: num(it.cmdW, 0, -2.5, 2.5),
          heading: num(it.heading, 0, -100000, 100000), autonomy: !!it.autonomy,
          battery: num(it.battery, 100, 0, 100), capacity: num(it.capacity, 2200, 500, 20000),
          charge: num(it.charge, 100, 0, 100), range: num(it.range, 90, 20, 250),
          minAngle: num(it.minAngle, -90, -180, 0), maxAngle: num(it.maxAngle, 90, 0, 180),
          name: it.name, side: it.side };
    if (t === "reservoir") o.val = num(it.level, 0.6, 0, 1);
    b = mk(t, num(it.x, W / 2, 0, W), num(it.y, H / 2, 0, H), o);
    if (t === "slider") { b.bx = num(it.rx, b.x, 0, W); b.ox = num(it.ro, b.x, 0, W); }
    if (t === "spring") {
      b.bx = num(it.bobx, b.bx, 0, W); b.by = num(it.boby, b.by, 0, H);
      b.bvx = num(it.bvx, 0, -5000, 5000); b.bvy = num(it.bvy, 0, -5000, 5000);
    }
    if (t === "spring_damper") {
      b.damp = num(it.damp, 3, 0, 20); b.ext = num(it.ext, 0, -480, 480); b.bvy = num(it.bvy, 0, -5000, 5000);
    }
    if (isLinkT(t)) {
      b.ex = num(it.ex, b.x + b.len, 0, W); b.ey = num(it.ey, b.y, 0, H); b.eox = b.ex; b.eoy = b.ey;
    }
    if (it.robotBaseIndex !== undefined) { b._robotBaseIndex = it.robotBaseIndex; b.localX = num(it.localX,0,-1000,1000); b.localY = num(it.localY,0,-1000,1000); }
    nb.push(b);
  }
  for (i = 0; i < nb.length; i++) {
    it = s.bodies[i]; b = nb[i];
    if (!b || !isLink(b)) continue;
    if (it.at && nb[it.at.i]) b.at = { id: nb[it.at.i].id, d: num(it.at.d, 0, 0, 500), a: num(it.at.a, 0, -1e6, 1e6) };
    if (it.bt && nb[it.bt.i]) b.bt = { id: nb[it.bt.i].id, d: num(it.bt.d, 0, 0, 500), a: num(it.bt.a, 0, -1e6, 1e6) };
  }
  bodies = nb.filter(function (x) { return !!x; });
  sel = null; hideProps();
  if (isFinite(parseFloat(s.g))) { var gv = num(s.g, 9.8, 0, 20); document.getElementById("gs").value = gv; setG(gv); }
  return bodies.length > 0;
}
function slotKey() { return "mech_lab_slot_" + document.getElementById("slot").value; }
function saveScene() {
  if (!bodies.length) { showOut("لا يوجد شيء لحفظه."); return; }
  try {
    localStorage.setItem(slotKey(), JSON.stringify(serialize()));
    showOut("تم الحفظ في الخانة " + document.getElementById("slot").value + " ✔");
  } catch (e) { showOut("تعذّر الحفظ على هذا الجهاز."); }
}
function loadSaved() {
  var raw = null;
  try { raw = localStorage.getItem(slotKey()); } catch (e) { showOut("تعذّر الوصول إلى التخزين."); return; }
  if (!raw) { showOut("الخانة فارغة."); return; }
  var s = null;
  try { s = JSON.parse(raw); } catch (e2) { s = null; }
  pushUndo();
  if (loadScene(s)) showOut("تم التحميل ✔"); else showOut("بيانات الحفظ غير صالحة.");
}
function undo() {
  if (!undoSnap) { showOut("لا يوجد ما يمكن التراجع عنه."); return; }
  var s = null;
  try { s = JSON.parse(undoSnap); } catch (e) { s = null; }
  undoSnap = null;
  if (!s) return;
  if (!s.bodies || !s.bodies.length) { bodies = []; sel = null; hideProps(); }
  else loadScene(s);
  showOut("تم التراجع ✔");
}
function exportImage() {
  if (!bodies.length) { showOut("لا يوجد شيء لتصديره."); return; }
  draw();
  var oc = document.createElement("canvas");
  oc.width = cv.width; oc.height = cv.height;
  var c2 = oc.getContext("2d");
  c2.fillStyle = "#0b1220"; c2.fillRect(0, 0, oc.width, oc.height);
  c2.drawImage(cv, 0, 0);
  var url = oc.toDataURL("image/png"), name = "mech_lab_" + Date.now();
  if (window.Android && Android.saveImage) { Android.saveImage(url, name); return; }
  var a = document.createElement("a");
  a.href = url; a.download = name + ".png";
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
  showOut("تم تصدير الصورة.");
}
window.onImageSaved = function (ok, msg) {
  showOut(ok ? "تم حفظ الصورة في المعرض ✔\n" + msg : "تعذّر حفظ الصورة: " + msg);
};

// ---------------------------------------------------------------- الذكاء الاصطناعي
// المشهد بنفس صيغة التوليد (للإصلاح بالذكاء الاصطناعي)
function aiScene() {
  return bodies.map(function (b) {
    var o = { type: b.type, x: Math.round(b.x), y: Math.round(b.y) };
    if (isCircBody(b)) o.size = b.size;
    if (isMotor(b)) o.rpm = b.rpm;
    if (b.type === "dc_motor") o.volt = b.volt;
    if (b.type === "spring") { o.k = b.k; o.len = Math.round(b.rest); }
    if (b.type === "pendulum" || b.type === "rack") o.len = Math.round(b.len);
    if (isLink(b)) { o.x2 = Math.round(b.ex); o.y2 = Math.round(b.ey); }
    if (b.type === "pump" || b.type === "cam" || b.type === "crank") o.rpm = b.rpm;
    if (b.type === "pump" || b.type === "cam" || b.type === "valve" || b.type === "reservoir" ||
        b.type === "weight" || b.type === "limit_switch" || b.type === "beam" || b.type === "slider") o.size = b.size;
    if (b.type === "cam") o.ecc = b.ecc;
    if (b.type === "piston") { o.len = Math.round(b.len); o.spd = b.spd; }
    if (b.type === "crank") o.len = Math.round(b.len);
    if (b.type === "reservoir") { o.len = Math.round(b.len); o.level = b.val; }
    if (b.type === "valve") o.state = !!b.state;
    if (b.type === "actuator") { o.len = Math.round(b.len); o.minlen = Math.round(b.rest); o.deg = b.deg; o.spd = b.spd; }
    if (b.type === "slider") { o.len = Math.round(b.len); o.k = b.k; }
    if (b.type === "beam") o.len = Math.round(b.len);
    if (hasFixed(b)) o.fixed = !!b.fixed;
    return o;
  });
}
function askFix() {
  if (!bodies.length) { showOut("أضف عناصر أولاً ثم اطلب الإصلاح."); return; }
  var txt = document.getElementById("aiText").value.trim();
  var p = "أصلح التصميم الميكانيكي التالي ليعمل بشكل صحيح: تعشيق التروس بمسافة مركزين ≈ مجموع نصفي القطر + 8، " +
    "ووضع الجريدة تحت ترس (y الجريدة ≈ y الترس + نصف قطر الترس + 11)، وربط الأذرع والأحزمة والسلاسل بمراكز العناصر الدوّارة، " +
    "وتثبيت المحرك والتروس، وتجنب التداخل والخروج من اللوحة. اللوحة " + Math.round(W) + "x" + Math.round(H) + " بكسل والإحداثيات بالبكسل. " +
    "أعد JSON فقط بنفس الصيغة {\"bodies\":[...],\"note\":\"ما الذي أصلحته\"} بدون markdown. " +
    (txt ? "ملاحظات المستخدم: " + txt + ". " : "") +
    "التصميم الحالي: " + JSON.stringify({ bodies: aiScene() });
  sendAI("mech_fix", "fix_mechanical", p);
}
function setBusy(v) {
  busy = v;
  document.getElementById("btnGen").disabled = v;
  document.getElementById("btnExp").disabled = v;
  document.getElementById("btnFix").disabled = v;
  if (busyTimer) { clearTimeout(busyTimer); busyTimer = null; }
  if (v) busyTimer = setTimeout(function () { busy = false; setBusy(false); }, 80000);
}
function showOut(t) {
  hideProps();
  var o = document.getElementById("out");
  o.textContent = t; o.style.display = "block";
}
function sendAI(id, mode, prompt) {
  if (!(window.Android && Android.askAi)) { showOut("الذكاء الاصطناعي يعمل داخل التطبيق فقط."); return; }
  if (busy) return;
  setBusy(true);
  showOut("جارٍ المعالجة...");
  Android.askAi(id, mode, zxPrompt(prompt));
}
function askGenerate() {
  var txt = document.getElementById("aiText").value.trim();
  if (!txt) { showOut("اكتب وصف التصميم أولاً."); return; }
  var p = "أنت مساعد لمختبر ميكانيكي ثنائي الأبعاد. أعد JSON فقط بدون أي شرح خارجه وبدون markdown بالشكل: " +
    "{\"bodies\":[{\"type\":\"motor|dc_motor|gear|worm|bevel|flywheel|pulley|spring|ball|weight|pendulum|wheel|rod|rack|belt|chain|pump|piston|valve|reservoir|actuator|cam|crank|slider|anchor|beam|limit_switch\",\"x\":0,\"y\":0,\"size\":0,\"rpm\":0,\"k\":0,\"len\":0,\"x2\":0,\"y2\":0,\"fixed\":true}],\"note\":\"شرح قصير بالعربية\"}. " +
    "اللوحة بحجم " + Math.round(W) + "x" + Math.round(H) + " بكسل (x أفقي، y رأسي من الأعلى) وأعطِ x و y بالبكسل. " +
    "الأحجام الافتراضية (نصف القطر): المحرك 28 والترس 40 والبكرة 34 والكرة 18 والعجلة 22. لتعشيق تروس اجعل المسافة بين مركزيهما قريبة من مجموع نصفي القطرين + 8. " +
    "rpm للمحرك فقط. k ثابت النابض (20 إلى 200). len طول النابض أو البندول أو الجريدة بالبكسل. " +
    "الذراع rod يمتد من (x,y) إلى (x2,y2) وينربط طرفه تلقائياً بأي ترس أو عجلة أو بكرة أو محرك أو مسمار تثبيت anchor أو منزلق slider يقع الطرف داخله. " +
    "الحزام belt والسلسلة chain يمتدان من (x,y) إلى (x2,y2): ضع طرفيهما عند مركزي عنصرين دوّارين (بكرة/ترس/محرك) فيدور الثاني بنفس اتجاه الأول وبنسبة نصفي القطر. " +
    "الجريدة rack مركزها (x,y) وأسنانها للأعلى وتتحرك أفقياً عندما يلامسها ترس يقع فوقها (y الترس ≈ y الجريدة - 11 - نصف قطر الترس). " +
    "المضخة pump (rpm) تحرّك أي مكبس piston قريب منها (حتى 220 بكسل)، والصمام valve (state=true مفتوح أو false مغلق) إن وقع على الخط بينهما وكان مغلقاً أوقف المكبس. المكبس len طوله و spd معامل سرعته. الكامة cam (size نصف قطرها، ecc انحرافها، rpm) تدفع ذراع rod يقع طرفه فوقها أو منزلقاً بجانبها. المرفق crank (len طول الذراع، rpm) ويُربط طرف الذراع rod عند نهاية ذراعه، ويربط الطرف الآخر بمركز منزلق فيصبح مرفق-منزلق. الخزان reservoir (len العرض، size الارتفاع، level من 0 إلى 1). " +
    "المشغل الخطي actuator (x,y قاعدته، len أقصى طول، minlen أدنى طول، deg اتجاهه بالدرجات: 0 يمين و90 أسفل، spd) يتمدد ويتقلص ويدفع منزلقاً. المنزلق slider (x,y مركزه، len طول سكته الأفقية، size نصف عرضه، k ثابت إرجاع). " +
    "الترس الدودي worm (size) يحرّك ترساً مجاوراً بنسبة 1:عدد الأسنان ولا يُدار إلا من محرك. الترس المخروطي bevel يتعشق مع bevel آخر. الحدافة flywheel (size) قرص ثقيل يحتفظ بدورانه. مسمار التثبيت anchor نقطة ثابتة يُربط بها طرف ذراع. العارضة beam (len العرض، size السماكة) سطح ثابت تقف عليه الكرات والأثقال. الثقل weight (size نصف الضلع) يسقط بالجاذبية. المفتاح الحدي limit_switch (size) يحمرّ عند ملامسة أي جسم. المحرك dc_motor مثل المحرك مع volt الجهد. " +
    "fixed=true يثبّت العنصر في مكانه (الافتراضي true للمحرك والترس والبكرة والجريدة و false للكرة والعجلة والذراع والثقل). الطلب: " + txt;
  sendAI("mech_gen", "generate_mechanical", p);
}
function askExplain() {
  if (!bodies.length) { showOut("أضف عناصر أولاً ثم اطلب الشرح."); return; }
  var scene = bodies.map(function (b) {
    var o = { type: b.type, x: Math.round(b.x), y: Math.round(b.y), size: b.size, rpm: b.rpm,
              k: b.k, rest: b.rest, len: Math.round(b.len), fixed: !!b.fixed, w_rad_s: +(b.w || 0).toFixed(2) };
    if (isLink(b)) { o.x2 = Math.round(b.ex); o.y2 = Math.round(b.ey); o.attachedA = !!b.at; o.attachedB = !!b.bt; }
    if (b.type === "rack") o.vx = +(b.vx || 0).toFixed(1);
    if (b.type === "piston") { o.val = +(b.val || 0).toFixed(2); o.spd = b.spd; }
    if (b.type === "valve") o.open = !!b.state;
    if (b.type === "cam") o.ecc = b.ecc;
    if (b.type === "reservoir") o.level = b.val;
    if (b.type === "actuator") { o.extension = +(b.val || 0).toFixed(2); o.minlen = Math.round(b.rest); o.deg = b.deg; o.running = !!b.state; }
    if (b.type === "slider") { o.k = b.k; o.rail = Math.round(b.len); }
    if (b.type === "limit_switch") o.pressed = !!b.hit;
    if (b.type === "dc_motor") o.volt = b.volt;
    return o;
  });
  var p = "اشرح بإيجاز وبالعربية هذا التصميم الميكانيكي وفيزياءه (الجاذبية، الاحتكاك، قانون هوك، نسب التروس، الترس الدودي والمخروطي، الجريدة والترس، ذراع التوصيل، المرفق والمنزلق، الحدافة وعزم القصور، البندول، المضخة والمكبس والصمام الهيدروليكي، المشغل الخطي، الكامة، المفتاح الحدي) في بضع جمل. المشهد: " + JSON.stringify(scene);
  sendAI("mech_exp", "explain_mechanical", p);
}
function extractJSON(t) {
  t = String(t).replace(/```json|```/g, "");
  var a = t.indexOf("{"), b = t.lastIndexOf("}");
  if (a < 0 || b <= a) return null;
  try { return JSON.parse(t.substring(a, b + 1)); } catch (e) { return null; }
}
function fromAI(d) {
  if (!d || typeof d !== "object") return null;
  var t = String(d.type || "").toLowerCase();
  if (TYPES.indexOf(t) < 0) return null;
  var x = parseFloat(d.x), y = parseFloat(d.y);
  if (!isFinite(x) || !isFinite(y)) return null;
  if (x <= 1 && y <= 1) { x *= W; y *= H; }
  var o = {};
  if (d.size !== undefined) o.size = num(d.size, 30, 8, 120);
  if (d.rpm !== undefined) o.rpm = num(d.rpm, 30, -300, 300);
  if (d.k !== undefined) o.k = num(d.k, 60, 0, 400);
  var L = (d.rest !== undefined) ? d.rest : d.len;
  if (L !== undefined) { o.rest = num(L, 90, 30, 300); o.len = num(L, 120, 20, 400); }
  if (d.angle !== undefined) o.th = num(d.angle, 0.9, -3, 3);
  if (d.fixed !== undefined) o.fixed = (d.fixed === true || d.fixed === "true");
  if (d.ecc !== undefined) o.ecc = num(d.ecc, 12, 0, 40);
  if (d.spd !== undefined) o.spd = num(d.spd, 1, 0.1, 5);
  if (d.ori !== undefined) o.ori = num(d.ori, 0, 0, 1);
  if (d.level !== undefined) o.val = num(d.level, 0.6, 0, 1);
  if (d.deg !== undefined) o.deg = num(d.deg, 0, -180, 180);
  if (d.volt !== undefined) o.volt = num(d.volt, 12, 1, 48);
  if (d.state !== undefined) o.state = !(d.state === false || d.state === "false" || d.state === "closed");
  var b = mk(t, clamp(x, 10, W - 10), clamp(y, 10, H - GROUND - 10), o);
  if (t === "piston") b.len = clamp(b.len, 40, 200);
  if (t === "actuator") {
    b.len = num(d.len, 110, 30, 300);
    b.rest = num(d.minlen, Math.round(b.len * 0.45), 10, Math.max(10, b.len - 5));
  }
  if (isLinkT(t)) {
    var x2 = parseFloat(d.x2), y2 = parseFloat(d.y2);
    if (isFinite(x2) && isFinite(y2)) {
      if (x2 <= 1 && y2 <= 1) { x2 *= W; y2 *= H; }
      b.ex = clamp(x2, 10, W - 10); b.ey = clamp(y2, 10, H - GROUND - 10);
      b.len = clamp(dist(b.x, b.y, b.ex, b.ey), 20, 500);
      b.eox = b.ex; b.eoy = b.ey;
    }
  }
  return b;
}
window.onAiResult = function (id, ok, text) {
  setBusy(false);
  if (!ok) { showOut("خطأ: " + text); return; }
  if (id === "mech_gen" || id === "mech_fix") {
    var d = extractJSON(text);
    if (!d || !d.bodies || !d.bodies.length) { showOut("تعذّر فهم رد الذكاء الاصطناعي."); return; }
    var nb = [];
    for (var i = 0; i < d.bodies.length && i < 40; i++) { var b = fromAI(d.bodies[i]); if (b) nb.push(b); }
    if (!nb.length) { showOut("لم يتم إنشاء أي عنصر صالح."); return; }
    pushUndo();
    bodies = nb; sel = null; hideProps();
    for (var r = 0; r < bodies.length; r++) {
      if (isLink(bodies[r])) { tryAttach(bodies[r], "a"); tryAttach(bodies[r], "b"); refreshLen(bodies[r]); }
    }
    if (d.note) showOut(String(d.note)); else document.getElementById("out").style.display = "none";
  } else {
    showOut(String(text));
  }
};

// ============ التحكم الصوتي ============
var voiceListening = false;
var voiceRequestId = null;

function toggleVoice() {
  if (voiceListening) {
    if (window.Android && Android.stopVoice) Android.stopVoice();
    resetVoiceUI();
    return;
  }
  if (!(window.Android && Android.startVoice)) {
    showOut("التعرف الصوتي يعمل داخل التطبيق فقط.");
    return;
  }
  voiceRequestId = "v" + Date.now();
  voiceListening = true;
  var mic = document.getElementById("btnMic");
  mic.textContent = "🔴";
  mic.classList.add("listening");
  showOut("🎤 جارٍ الاستماع...");
  Android.startVoice(voiceRequestId);
}

function resetVoiceUI() {
  voiceListening = false;
  var mic = document.getElementById("btnMic");
  mic.textContent = "🎤";
  mic.classList.remove("listening");
}

window.onVoiceResult = function (id, ok, text) {
  if (id !== voiceRequestId) return;
  voiceRequestId = null;
  resetVoiceUI();
  if (!ok) {
    if (text === "cancelled") return;
    if (text === "permission_denied") {
      showOut("يجب السماح بإذن الميكروفون من إعدادات التطبيق.");
    } else {
      showOut("تعذر التعرف على الصوت (" + text + ").");
    }
    return;
  }
  var clean = String(text || "").trim();
  if (!clean) { showOut("لم أسمع شيئاً."); return; }
  dispatchVoice(clean);
};

function dispatchVoice(text) {
  var t = text.toLowerCase().trim();

  // النمط 🅰️ — أوامر محلية (في المختبر الميكانيكي)
  var localCommands = [
    { keys: ["امسح", "مسح", "clear"], fn: function () { clearAll(); showOut("تم المسح ✔"); } },
    { keys: ["احذف", "احذفي", "delete"], fn: function () {
        if (sel) { delSel(); showOut("تم الحذف ✔"); } else { showOut("اختر عنصراً أولاً."); }
    } },
    { keys: ["تراجع", "رجوع", "undo"], fn: function () { undo(); } },
    { keys: ["احفظ", "save"], fn: function () { saveScene(); } },
    { keys: ["حمّل", "حمل", "استرجع", "load"], fn: function () { loadSaved(); } },
    { keys: ["تشغيل", "شغل", "play", "resume"], fn: function () {
        if (paused) togglePause(); showOut("تم التشغيل ✔");
    } },
    { keys: ["ايقاف", "أوقف", "اوقف", "pause", "stop"], fn: function () {
        if (!paused) togglePause(); showOut("تم الإيقاف ✔");
    } },
    { keys: ["صورة", "لقطة", "screenshot"], fn: function () { exportImage(); } }
  ];
  for (var i = 0; i < localCommands.length; i++) {
    for (var j = 0; j < localCommands[i].keys.length; j++) {
      if (t.indexOf(localCommands[i].keys[j]) === 0) {
        localCommands[i].fn();
        return;
      }
    }
  }

  // النمط 🅲 — طلب على المشهد الحالي
  if (/^(اصلح|أصلح|صحح|صلح|fix)/.test(t)) { askFix(); return; }
  if (/^(اشرح|فسر|وضح|explain)/.test(t)) { askExplain(); return; }
  if (/^(ماذا|لماذا|كيف|what|why|how)/.test(t)) { askExplain(); return; }

  // النمط 🅱️ — توليد تصميم جديد
  var genVerbs = ["صمم", "صمّم", "ارسم", "ارسمي", "اعمل", "انشئ", "أنشئ", "سوي", "ولد", "ولّد",
                  "generate", "draw", "create", "design", "make"];
  for (var k = 0; k < genVerbs.length; k++) {
    var verb = genVerbs[k];
    if (t.indexOf(verb) === 0) {
      var rest = text.substring(verb.length).replace(/^\s*(لي|لي\s+)/, "").trim();
      if (rest) {
        document.getElementById("aiText").value = rest;
        askGenerate();
      } else {
        showOut("لم أسمع وصف التصميم بعد الأمر.");
      }
      return;
    }
  }

  // النمط 4 — غير معروف
  showOut('قلت: "' + text + '"\nلم أفهم الأمر. جرّب: "صمّم لي..." أو "أصلح" أو "اشرح" أو "امسح".');
}

resize();
bodies.push(mk("motor", W * 0.3, H * 0.45, {}));
bodies.push(mk("gear", W * 0.3 + 28 + 40 + 8, H * 0.45, {}));
requestAnimationFrame(loop);
</script>
<script>
/* ===================== زر الترجمة: العربية ⇄ English ===================== */
(function () {
  "use strict";
  var DICT = {
    "+ محرك": "+ Motor",
    "+ محرك DC": "+ DC Motor",
    "+ ترس": "+ Gear",
    "+ ترس دودي": "+ Worm",
    "+ ترس مخروطي": "+ Bevel",
    "+ حدافة": "+ Flywheel",
    "+ بكرة": "+ Pulley",
    "+ نابض": "+ Spring",
    "+ كرة": "+ Ball",
    "+ ثقل": "+ Weight",
    "+ بندول": "+ Pendulum",
    "+ عجلة": "+ Wheel",
    "+ ذراع": "+ Rod",
    "+ جريدة": "+ Rack",
    "+ حزام": "+ Belt",
    "+ سلسلة": "+ Chain",
    "+ مضخة": "+ Pump",
    "+ مكبس": "+ Piston",
    "+ صمام": "+ Valve",
    "+ خزان": "+ Reservoir",
    "+ مشغل خطي": "+ Actuator",
    "+ كامة": "+ Cam",
    "+ عمود مرفق": "+ Crank",
    "+ منزلق": "+ Slider",
    "+ مسمار تثبيت": "+ Anchor",
    "+ عارضة": "+ Beam",
    "+ مفتاح حدي": "+ Limit Switch",
    "+ قابض": "+ Gripper",
    "+ سير ناقل": "+ Conveyor",
    "+ مسمار حركة": "+ Lead Screw",
    "+ ترس تفاضلي": "+ Differential",
    "+ ممتص صدمات": "+ Shock Absorber",
    "+ توجيه": "+ Steering",
    "+ مفصل عام": "+ Universal Joint",
    "+ قابض احتكاكي": "+ Clutch",
    "+ سقاطة": "+ Ratchet",
    "+ لسان سقاطة": "+ Pawl",
    "+ آلية جنيف": "+ Geneva",
    "+ ميزان ساعة": "+ Escapement",
    "+ منظم طرد مركزي": "+ Flyball Governor",
    "+ مروحة": "+ Propeller",
    "+ توربين": "+ Turbine",
    "+ طاحونة": "+ Windmill",
    "+ مشفّر": "+ Encoder",
    "+ مقياس ضغط": "+ Pressure Gauge",
    "+ مقياس قوة": "+ Dynamometer",
    "+ محمل كروي": "+ Bearing",
    "+ بيت محمل": "+ Bearing Block",
    "+ عمود دوران": "+ Shaft",
    "+ وصلة عمود": "+ Coupling",
    "+ فرامل": "+ Brake",
    "+ قرص فرامل": "+ Disc Brake",
    "+ علبة تروس": "+ Gearbox",
    "+ ترس كوكبي": "+ Planetary Gear",
    "+ عجلة جنزير": "+ Chain Sprocket",
    "+ ترس وسيط": "+ Idler",
    "+ شداد حزام": "+ Tensioner",
    "+ بكرة شداد": "+ Belt Tensioner",
    "+ أسطوانة هيدروليكية": "+ Hydraulic Cylinder",
    "+ محرك هيدروليكي": "+ Hydraulic Motor",
    "+ مرشح زيت": "+ Filter",
    "+ مبرد زيت": "+ Oil Cooler",
    "+ مبادل حراري": "+ Heat Exchanger",
    "+ مروحة تبريد": "+ Fan",
    "+ مشعاع": "+ Radiator",
    "+ ضاغط هواء": "+ Compressor",
    "+ خزان هواء": "+ Air Tank",
    "+ منظم ضغط": "+ Regulator",
    "+ مزيت": "+ Lubricator",
    "+ مقياس تدفق": "+ Flow Meter",
    "+ مقياس حرارة": "+ Thermometer",
    "+ مخمّد نابضي": "+ Spring Damper",
    "+ نابض لوي": "+ Torsion Spring",
    "+ ثقل موازن": "+ Counterweight",
    "+ مفصلة": "+ Hinge",
    "+ سكة خطية": "+ Linear Rail",
    "+ محمل خطي": "+ Linear Bearing",
    "+ دعامة عمود": "+ Shaft Support",
    "+ مانع تسرب": "+ Mechanical Seal",
    "+ حشية": "+ Gasket",
    "+ شبكة ترشيح": "+ Filter Screen",
    "+ مخرج عادم": "+ Exhaust",
    "+ مدخل هواء": "+ Intake",
    "+ غرفة احتراق": "+ Combustion Chamber",
    "+ تابع كامة": "+ Cam Follower",
    "+ لامركزي": "+ Eccentric",
    "+ محرك اهتزاز": "+ Vibration Motor",
    "+ خلية وزن": "+ Load Cell",
    "+ ملزمة تثبيت": "+ Clamp",
    "+ منجلة": "+ Vise",
    "+ مثقاب": "+ Drill",
    "+ منشار": "+ Saw",
    "+ مخرطة": "+ Lathe",
    "+ حساس ترس": "+ Gear Sensor",
    "+ محرك سيرفو": "+ Servo Motor",
    "+ محرك خطوي": "+ Stepper Motor",
    "+ مولد كهربائي": "+ Generator",
    "+ مولد تيار متناوب": "+ Alternator",
    "+ محرك بادئ": "+ Starter Motor",
    "+ ملف لولبي": "+ Solenoid",
    "+ مغناطيس كهربائي": "+ Electromagnet",
    "+ مشغل خطي كهربائي": "+ Linear Actuator",
    "+ لولب كروي": "+ Ball Screw",
    "+ سكة تلسكوبية": "+ Telescopic Rail",
    "+ دليل خطي": "+ Guide Rail",
    "+ مشفّر خطي": "+ Linear Encoder",
    "+ حساس اقتراب": "+ Proximity Sensor",
    "+ حساس ضوئي": "+ Photo Sensor",
    "+ حساس حرارة": "+ Temperature Sensor",
    "+ منظم تدفق": "+ Flow Control",
    "+ صمام عدم رجوع": "+ Check Valve",
    "+ صمام تنفيس": "+ Relief Valve",
    "+ صمام اتجاهي": "+ Directional Valve",
    "+ مرشح هيدروليكي": "+ Hydraulic Filter",
    "+ مراكم هيدروليكي": "+ Hydraulic Accumulator",
    "+ مجمع هيدروليكي": "+ Hydraulic Manifold",
    "+ أسطوانة هوائية": "+ Pneumatic Cylinder",
    "+ صمام هوائي": "+ Pneumatic Valve",
    "+ مضخة تفريغ": "+ Vacuum Pump",
    "+ كاتم صوت": "+ Silencer",
    "+ فوهة": "+ Nozzle",
    "+ فوهة رش": "+ Spray Nozzle",
    "+ مسنن سلسلة": "+ Sprocket",
    "+ ترس وجريدة": "+ Gear Rack",
    "+ ترس حلزوني": "+ Helical Gear",
    "+ ترس داخلي": "+ Internal Gear",
    "+ عجلة احتكاك": "+ Friction Wheel",
    "+ كاليبر فرامل": "+ Brake Caliper",
    "+ وصلة قرصية": "+ Disc Coupling",
    "+ وصلة مرنة": "+ Flexible Coupling",
    "+ قابض حدافة": "+ Flywheel Clutch",
    "+ مضخة زيت": "+ Oil Pump",
    "+ مضخة ماء": "+ Water Pump",
    "+ وحدة تزييت": "+ Lubrication Unit",
    "+ مجفف ومرشح هواء": "+ Filter Dryer",
    "+ منظم هواء": "+ Pneumatic Regulator",
    "+ مفتاح ضغط": "+ Pressure Switch",
    "+ مفتاح تدفق": "+ Flow Switch",
    "+ منظم حرارة": "+ Thermostat",
    "+ ملف تبريد": "+ Cooling Coil",
    "+ مكثف": "+ Condenser",
    "+ مبخر": "+ Evaporator",
    "+ محرك احتراق": "+ Combustion Engine",
    "+ عمود مرفق المحرك": "+ Crankshaft",
    "+ عمود كامات": "+ Camshaft",
    "+ ذراع توصيل": "+ Connecting Rod",
    "+ رأس أسطوانة": "+ Cylinder Head",
    "+ حلقة مكبس": "+ Piston Ring",
    "+ حاقن وقود": "+ Fuel Injector",
    "+ مرشح هواء": "+ Air Filter",
    "+ كاتم عادم": "+ Muffler",
    "+ مجمع عادم": "+ Exhaust Manifold",
    "+ قفل تفاضلي": "+ Differential Lock",
    "+ مفصل سرعة ثابتة": "+ Cv Joint",
    "+ قضيب التواء": "+ Torsion Bar",
    "+ نابض ورقي": "+ Leaf Spring",
    "+ ممتص صدمات لولبي": "+ Coilover",
    "+ قاعدة مطاطية": "+ Rubber Mount",
    "+ عازل اهتزاز": "+ Vibration Isolator",
    "+ خطاف حمولة": "+ Load Hook",
    "+ رافعة سلسلة": "+ Chain Block",
    "+ ونش": "+ Winch",
    "+ رافعة": "+ Hoist",
    "+ رافعة مقصية": "+ Scissor Lift",
    "+ رافعة هيدروليكية": "+ Hydraulic Jack",
    "+ أسطوانة تثبيت": "+ Clamp Cylinder",
    "+ قابض خطي": "+ Linear Gripper",
    "+ منضدة دوارة": "+ Rotary Table",
    "+ منضدة تقسيم": "+ Indexing Table",
    "+ محمل منضدة دوارة": "+ Turntable Bearing",
    "+ قطعة تشغيل": "+ Workpiece",
    "+ حامل أداة": "+ Tool Holder",
    "+ قاطع تفريز": "+ Milling Cutter",
    "+ قرص تجليخ": "+ Grinding Wheel",
    "+ ظرف مثقاب": "+ Drill Chuck",
    "+ قاطع تروس": "+ Gear Hob",
    "+ شعلة لحام": "+ Welding Torch",
    "+ مغزل CNC": "+ CNC Spindle",
    "+ خزان سائل تبريد": "+ Coolant Tank",
    "+ ناقل رايش": "+ Chip Conveyor",
    "+ حاجز آلة": "+ Machine Guard",
    "+ قفل أمان": "+ Safety Interlock",
    "+ إيقاف طوارئ": "+ Emergency Stop",
    "+ لوحة تحكم": "+ Control Panel",
    "+ مسمار سداسي الرأس": "+ Hex Bolt",
    "+ مسمار ألن": "+ Socket Head Bolt",
    "+ مسمار غاطس": "+ Countersunk Screw",
    "+ مسمار تثبيت جانبي": "+ Set Screw",
    "+ مسمار كتف": "+ Shoulder Bolt",
    "+ مسمار حلقي": "+ Eye Bolt",
    "+ صامولة فراشة": "+ Wing Nut",
    "+ صامولة قفل": "+ Lock Nut",
    "+ صامولة تاجية": "+ Castle Nut",
    "+ برشام": "+ Rivet",
    "+ برشام أعمى": "+ Blind Rivet",
    "+ دبوس توجيه": "+ Dowel Pin",
    "+ دبوس مخروطي": "+ Taper Pin",
    "+ دبوس زنبركي": "+ Roll Pin",
    "+ دبوس شوكة": "+ Clevis Pin",
    "+ صفيحة معايرة": "+ Shim Plate",
    "+ صفيحة مقاومة تآكل": "+ Wear Plate",
    "+ صفيحة تقوية": "+ Gusset Plate",
    "+ دعامة تقوية": "+ Stiffener",
    "+ عمود دعم": "+ Support Column",
    "+ عارضة I": "+ I Beam",
    "+ قطاع ألمنيوم T": "+ T Slot Extrusion",
    "+ وصلة قطاعات": "+ Profile Connector",
    "+ وصلة زاوية": "+ Corner Connector",
    "+ قاعدة مانعة للاهتزاز": "+ Anti Vibration Mount",
    "+ حامل صدمات": "+ Shock Mount",
    "+ محمل تماس زاوي": "+ Angular Contact Bearing",
    "+ محمل مخروطي": "+ Tapered Roller Bearing",
    "+ محمل بكرات متصالبة": "+ Crossed Roller Bearing",
    "+ عربة سكة خطية": "+ Linear Guide Carriage",
    "+ كتلة توجيه خطية": "+ Linear Guide Block",
    "+ مبيت محمل": "+ Bearing Housing",
    "+ مبيت محمل مشطور": "+ Split Bearing Housing",
    "+ صامولة قفل محمل": "+ Bearing Locknut",
    "+ مانع تسرب زيتي": "+ Oil Seal",
    "+ مانع تسرب متاهة": "+ Labyrinth Seal",
    "+ حلقة O": "+ O Ring",
    "+ حلقة رباعية": "+ Quad Ring",
    "+ حشوة عمود": "+ Packing Gland",
    "+ حشية شفة": "+ Flange Gasket",
    "+ عمود مجوف": "+ Hollow Shaft",
    "+ عمود متدرج": "+ Stepped Shaft",
    "+ عمود لا مركزي": "+ Eccentric Shaft",
    "+ محور مسنن داخلي": "+ Splined Hub",
    "+ جلبة تثبيت مخروطية": "+ Taper Lock Bush",
    "+ مهايئ عمود": "+ Shaft Adapter",
    "+ قارنة فكّية": "+ Jaw Coupling",
    "+ قارنة شبكية": "+ Grid Coupling",
    "+ قارنة أولدهام": "+ Oldham Coupling",
    "+ قارنة منفاخية": "+ Bellows Coupling",
    "+ قارنة صفائح": "+ Disc Pack Coupling",
    "+ قارنة سلسلة": "+ Chain Coupling",
    "+ قارنة تروس": "+ Gear Coupling",
    "+ قارنة مائعة": "+ Fluid Coupling",
    "+ عمود نقل الحركة": "+ Drive Shaft",
    "+ عمود كردان": "+ Propeller Shaft",
    "+ نصف عمود": "+ Half Shaft",
    "+ قرص فرامل السيارة": "+ Brake Disc",
    "+ أسطوانة فرامل رئيسية": "+ Brake Master Cylinder",
    "+ دواسة فرامل": "+ Brake Pedal",
    "+ فرامل يد": "+ Parking Brake",
    "+ شوكة قابض": "+ Clutch Fork",
    "+ غلاف علبة تروس": "+ Gearbox Housing",
    "+ علبة تحويل الحركة": "+ Transfer Case",
    "+ علبة تخفيض": "+ Reduction Gearbox",
    "+ علبة زيادة سرعة": "+ Speed Increaser",
    "+ مخفض سيكلويدي": "+ Cycloidal Reducer",
    "+ ناقل توافقي": "+ Harmonic Drive",
    "+ ترس وسيط مستقل": "+ Idler Gear",
    "+ قطاع ترس": "+ Gear Segment",
    "+ مبيت تروس": "+ Gear Housing",
    "+ سلسلة بكرات": "+ Roller Chain",
    "+ سلسلة صفائحية": "+ Leaf Chain",
    "+ سلسلة صامتة": "+ Silent Chain",
    "+ وصلة سلسلة رئيسية": "+ Chain Master Link",
    "+ حزام V": "+ V Belt",
    "+ بكرة توقيت": "+ Timing Pulley",
    "+ بكرة حبل": "+ Rope Pulley",
    "+ بكرة رفع جانبية": "+ Snatch Block",
    "+ بكرة كابل": "+ Cable Sheave",
    "+ كاشط حزام": "+ Belt Scraper",
    "+ أسطوانة ناقل": "+ Conveyor Roller",
    "+ أسطوانة قيادة ناقل": "+ Conveyor Drive Drum",
    "+ أسطوانة نهاية ناقل": "+ Conveyor Tail Drum",
    "+ ناقل لولبي": "+ Screw Conveyor",
    "+ رافعة دلاء": "+ Bucket Elevator",
    "+ مغذي اهتزازي": "+ Vibratory Feeder",
    "+ مغذي دوار": "+ Rotary Feeder",
    "+ وحدة كرات نقل": "+ Ball Transfer Unit",
    "+ مقسم دوار": "+ Rotary Indexer",
    "+ كامة أسطوانية": "+ Barrel Cam",
    "+ كامة وجهية": "+ Face Cam",
    "+ مقعد صمام": "+ Valve Seat",
    "+ دليل صمام": "+ Valve Guide",
    "+ علبة عمود المرفق": "+ Engine Crankcase",
    "+ أنبوب سحب الزيت": "+ Oil Pickup Tube",
    "+ بنز مكبس": "+ Piston Pin",
    "+ محمل ذراع التوصيل": "+ Connecting Rod Bearing",
    "+ موازن اهتزاز المحرك": "+ Harmonic Balancer",
    "+ توربين شاحن توربيني": "+ Turbocharger Turbine",
    "+ ضاغط شاحن توربيني": "+ Turbocharger Compressor",
    "+ صمام تنفيس توربو": "+ Wastegate",
    "+ مبرد هواء الشحن": "+ Intercooler",
    "+ أنبوب عادم مرن": "+ Exhaust Flex Pipe",
    "+ قلب المشعاع": "+ Radiator Core",
    "+ خزان تمدد": "+ Expansion Tank",
    "+ مراكم مكبسي": "+ Hydraulic Piston Accumulator",
    "+ مراكم غشائي": "+ Bladder Accumulator",
    "+ كتلة دائرة هيدروليكية": "+ Hydraulic Circuit Block",
    "+ وصلة فصل هيدروليكية سريعة": "+ Hydraulic Quick Disconnect",
    "+ صمام موازنة حمل": "+ Counterbalance Valve",
    "+ صمام تثبيت حمل": "+ Load Holding Valve",
    "+ أسطوانة هيدروليكية تلسكوبية": "+ Telescopic Hydraulic Cylinder",
    "+ أسطوانة مزدوجة القضيب": "+ Double Rod Cylinder",
    "+ أسطوانة بلا قضيب": "+ Rodless Cylinder",
    "+ محرك هوائي": "+ Air Motor",
    "+ محرك هوائي بريش": "+ Vane Air Motor",
    "+ مولد تفريغ": "+ Vacuum Generator",
    "+ حامل كأس شفط": "+ Vacuum Cup Mount",
    "+ محمل هوائي": "+ Air Bearing",
    "+ محمل هيدروستاتيكي": "+ Hydrostatic Bearing",
    "+ محمل مغناطيسي": "+ Magnetic Bearing",
    "+ محمل وسادات مائلة": "+ Tilting Pad Bearing",
    "+ حلقة تشحيم محمل": "+ Bearing Oil Ring",
    "+ حلقة تأريض عمود": "+ Shaft Grounding Ring",
    "+ مجموعة قفل بلا مفتاح": "+ Keyless Locking Assembly",
    "+ قرص تثبيت انكماشي": "+ Shrink Disc",
    "+ صامولة تركيب هيدروليكية": "+ Hydraulic Mounting Nut",
    "+ شفة عمياء": "+ Blind Flange",
    "+ شفة عنق لحام": "+ Weld Neck Flange",
    "+ شفة فتحة قياس": "+ Orifice Flange",
    "+ شريحة عزل نظارية": "+ Spectacle Blind",
    "+ قارنة أخدودية": "+ Grooved Coupling",
    "+ وصلة فك أنابيب": "+ Pipe Dismantling Joint",
    "+ مشبك إصلاح أنبوب": "+ Pipe Repair Clamp",
    "+ حلقة تمدد أنابيب": "+ Expansion Loop",
    "+ علاقة زنبركية": "+ Spring Hanger",
    "+ علاقة حمل ثابت": "+ Constant Load Hanger",
    "+ مانع طرق مائي": "+ Water Hammer Arrestor",
    "+ جسر حوامل أنابيب": "+ Pipe Rack",
    "+ باب آلة": "+ Machine Door",
    "+ غطاء تلسكوبي": "+ Telescopic Guard",
    "+ صينية رايش": "+ Chip Tray",
    "+ فوهة تبريد آلة": "+ Coolant Nozzle",
    "+ إسفين تسوية آلة": "+ Machine Leveling Wedge",
    "+ مسمار أساس": "+ Foundation Bolt",
    "+ فك ظرف مخرطة": "+ Lathe Chuck Jaw",
    "+ ظرف ثلاثي الفكوك": "+ Three Jaw Chuck",
    "+ ظرف رباعي الفكوك": "+ Four Jaw Chuck",
    "+ حامل أداة مخرطة": "+ Tool Post",
    "+ كم غراب متحرك": "+ Tailstock Quill",
    "+ عمود دوران آلة تفريز": "+ Milling Spindle",
    "+ ذراع مبدل أدوات": "+ Tool Changer Arm",
    "+ مخزن أدوات CNC": "+ Tool Magazine",
    "+ منزلق ذيل حمامة": "+ Dovetail Slide",
    "+ سلسلة حمل كابلات": "+ Cable Carrier",
    "+ حلقة انزلاق": "+ Slip Ring",
    "+ محدد نهاية ميكانيكي": "+ Mechanical Limit Stop",
    "+ مصد تجاوز الحركة": "+ Overtravel Stop",
    "+ حافة أمان حساسة": "+ Safety Edge",
    "+ قاطع زيادة سرعة": "+ Overspeed Trip",
    "+ مؤقت ميكانيكي": "+ Mechanical Timer",
    "+ مفتاح حدي ببكرة": "+ Roller Limit Switch",
    "+ عارضة توزيع رفع": "+ Lifting Spreader",
    "+ حمالة سلسلة": "+ Chain Sling",
    "+ شداد لولبي": "+ Turnbuckle",
    "+ ونش يدوي": "+ Hand Winch",
    "+ رافعة كهربائية": "+ Electric Hoist",
    "+ رافعة ذراع": "+ Lever Hoist",
    "+ منصة رفع مقصية": "+ Scissor Platform",
    "+ طاولة رفع هيدروليكية": "+ Hydraulic Lift Table",
    "+ شوكة رافعة شوكية": "+ Forklift Fork",
    "+ دفة سفينة": "+ Marine Rudder",
    "+ ونش مرساة": "+ Anchor Windlass",
    "+ عمود مأخذ قدرة": "+ PTO Shaft",
    "+ سكين محراث": "+ Plow Share",
    "+ وحدة توزيع بذور": "+ Seed Drill Meter",
    "+ محرك تتبع شمسي": "+ Solar Tracker Drive",
    "+ شفرة توربين رياح": "+ Wind Turbine Blade",
    "+ فرامل كهرومغناطيسية": "+ Electromagnetic Brake",
    "+ فرامل تيارات دوامية": "+ Eddy Current Brake",
    "+ عداد مسافة ميكانيكي": "+ Mechanical Odometer",
    "+ مفتاح عزم": "+ Torque Wrench",
    "+ ساحب محمل": "+ Bearing Puller",
    "+ مكبس عمودي يدوي": "+ Arbor Press",
    "+ هيكل مكبس هيدروليكي": "+ Hydraulic Press Frame",
    "+ مجموعة قالب": "+ Die Set",
    "+ لولب بثق": "+ Extruder Screw",
    "+ أسطوانة درفلة": "+ Rolling Mill Roll",
    "+ مقوم أسلاك": "+ Wire Straightener",
    "+ منصة تدوير لحام": "+ Welding Positioner",
    "+ عدة تثبيت لحام": "+ Welding Fixture",
    "+ كتلة تثبيت معيارية": "+ Modular Fixture Block",
    "+ مسبار قياس آلة": "+ Machine Probe",
    "+ مسبار طول أداة": "+ Tool Length Probe",
    "+ قاطع تسوية": "+ Face Mill",
    "+ قاطع طرفي": "+ End Mill",
    "+ قاطع قلاوظ": "+ Thread Mill",
    "+ مقوم حجر جلخ": "+ Grinding Dresser",
    "+ عجلة منشار شريطي": "+ Bandsaw Wheel",
    "+ غطاء شفط غبار": "+ Dust Extraction Hood",
    "+ فاصل إعصاري": "+ Cyclone Separator",
    "+ ضاغط طرد مركزي": "+ Centrifugal Compressor",
    "+ ضاغط لولبي": "+ Screw Compressor",
    "+ منفاخ روتس": "+ Roots Blower",
    "+ مضخة غاطسة": "+ Submersible Pump",
    "+ خلاط ميكانيكي": "+ Mechanical Agitator",
    "+ ريشة خلاط": "+ Agitator Impeller",
    "+ لوح مكبس ترشيح": "+ Filter Press Plate",
    "+ غربال اهتزازي": "+ Vibrating Screen",
    "+ قفل هوائي دوار": "+ Rotary Airlock",
    "+ منظف حزام ناقل": "+ Conveyor Belt Cleaner",
    "+ ميزان ناقل": "+ Conveyor Scale",
    "+ عجلة صناعية": "+ Industrial Wheel",
    "+ بكرة بولي يوريثان": "+ Polyurethane Roller",
    "+ شداد هيدروليكي": "+ Hydraulic Tensioner",
    "+ قابض هوائي": "+ Pneumatic Clutch",
    "+ محدد سرعة ميكانيكي": "+ Mechanical Speed Limiter",
    "+ مفتاح حبل طوارئ": "+ Safety Rope Pull Switch",
    "+ مسدس شحم": "+ Grease Gun",
    "+ مضخة شحم آلية": "+ Automatic Grease Pump",
    "+ حساس حرارة محمل": "+ Bearing Temperature Sensor",
    "+ ساعة قياس": "+ Dial Indicator",
    "+ قدمة ورنية": "+ Vernier Caliper",
    "+ ميكرومتر": "+ Micrometer",
    "+ لوح قياس سطحي": "+ Surface Plate",
    "+ ملزمة آلة": "+ Machine Vise",
    "+ مشبك قدم": "+ Toe Clamp",
    "+ صامولة مجرى T": "+ T Slot Nut",
    "+ دبوس تحديد": "+ Locating Pin",
    "+ دعامة قابلة للضبط": "+ Adjustable Support",
    "+ طاولة لحام": "+ Welding Table",
    "+ منظم غاز": "+ Gas Regulator",
    "+ بكرة خرطوم": "+ Hose Reel",
    "+ موازن أداة": "+ Tool Balancer",
    "+ ذراع دعم مفصلية": "+ Articulated Support Arm",
    "+ رجل دعم قابلة للطي": "+ Folding Support Leg",
    "+ مفصلة احتكاكية": "+ Friction Hinge",
    "+ غالق باب": "+ Door Closer",
    "+ سكة باب منزلق": "+ Sliding Door Track",
    "+ آلية رفع نافذة": "+ Window Regulator",
    "+ آلية ضبط مقعد": "+ Seat Adjuster",
    "+ قفل مغناطيسي": "+ Magnetic Catch",
    "+ مقبض مشبك ركبة": "+ Toggle Clamp Handle",
    "+ مفتاح أنابيب": "+ Pipe Wrench",
    "+ مضاعف عزم": "+ Torque Multiplier",
    "+ سخان محمل حثي": "+ Induction Bearing Heater",
    "+ أداة محاذاة عمود": "+ Shaft Alignment Tool",
    "+ أداة محاذاة بكرات": "+ Pulley Alignment Tool",
    "+ أساس آلة": "+ Machine Foundation",
    "+ مرساة كيميائية": "+ Chemical Anchor",
    "+ مسمار تسوية": "+ Leveling Screw",
    "+ منزلق تمدد حراري": "+ Thermal Expansion Slide",
    "+ دعم نابضي لأنبوب": "+ Pipe Spring Support",
    "+ مهايئ هيدروليكي": "+ Hydraulic Adapter",
    "+ وصلة هواء سريعة": "+ Pneumatic Push In Fitting",
    "+ قارنة كاملوك": "+ Camlock Coupling",
    "+ صمام ثلاثي الاتجاه": "+ Three Way Valve",
    "+ صمام تناسبي": "+ Proportional Valve",
    "+ أسطوانة هوائية موجهة": "+ Pneumatic Guided Cylinder",
    "+ أسطوانة هوائية بلا قضيب": "+ Pneumatic Rodless Cylinder",
    "+ مرشح تفريغ": "+ Vacuum Filter",
    "+ محمل عمود انزلاقي": "+ Journal Bearing",
    "+ محمل وسادات دفع": "+ Thrust Pad Bearing",
    "+ غلاف تبريد محمل": "+ Bearing Cooling Jacket",
    "+ مفتاح قفل عمود": "+ Shaft Locking Key",
    "+ جلبة سحب": "+ Withdrawal Sleeve",
    "+ شفة ملولبة": "+ Threaded Flange",
    "+ مخفض قطر أنبوب": "+ Pipe Reducer",
    "+ علاقة أنابيب": "+ Pipe Hanger",
    "+ دعامة زلزالية أنبوب": "+ Pipe Seismic Brace",
    "+ درع عزل أنبوب": "+ Pipe Insulation Shield",
    "+ مجمع أنابيب": "+ Pipe Manifold",
    "+ رأس توزيع أنابيب": "+ Pipe Header",
    "+ كاشط مجاري آلة": "+ Machine Scraper",
    "+ حامل أداة سريع التبديل": "+ Quick Change Toolpost",
    "+ صامولة مسمار كروي": "+ Ballscrew Nut",
    "+ دافع نفاث مائي": "+ Waterjet Impeller",
    "+ وصلة جر ثلاثية": "+ Tractor Three Point Hitch",
    "+ مرش ري دوار": "+ Irrigation Sprinkler",
    "+ مقياس سرعة ميكانيكي": "+ Mechanical Tachometer",
    "+ ساحب هيدروليكي": "+ Hydraulic Pullers",
    "+ سن مكبس ثني": "+ Press Brake Punch",
    "+ قالب ثني أنابيب": "+ Tube Bender Die",
    "+ شفاط أبخرة لحام": "+ Weld Fume Extractor",
    "+ مسدس نفخ هواء": "+ Air Blow Gun",
    "+ عوامة ميكانيكية": "+ Mechanical Float",
    "+ مقياس أنبوب بوردون": "+ Bourdon Tube Gauge",
    "+ مقياس ارتفاع": "+ Height Gauge",
    "+ كتلة قياس معيارية": "+ Gauge Block",
    "+ رافعة إسناد": "+ Support Jack",
    "+ مشبك ركبة هوائي": "+ Pneumatic Toggle Clamp",
    "+ فاصل محمل": "+ Bearing Separator",
    "+ حامل محاذاة ليزر": "+ Laser Alignment Bracket",
    "+ وصلة تمدد أنبوب": "+ Pipe Expansion Joint",
    "+ وصلة دوارة هيدروليكية": "+ Hydraulic Rotary Union",
    "+ صمام منطق هوائي": "+ Pneumatic Logic Valve",
    "+ محمل هوائي رقائقي": "+ Foil Air Bearing",
    "+ جهاز قفل بلا مفتاح": "+ Keyless Locking Device",
    "+ مهايئ شفة": "+ Flange Adapter",
    "+ سرج أنبوب": "+ Pipe Saddle",
    "+ غطاء مجرى آلة": "+ Machine Way Cover",
    "+ قرص مبدل أدوات": "+ Tool Changer Carousel",
    "+ محرك طاولة دوارة": "+ Rotary Table Drive",
    "+ وحدة قدرة هيدروليكية": "+ Hydraulic Power Unit",
    "+ وحدة قدرة هوائية": "+ Pneumatic Power Unit",
    "+ فاصل طرد مركزي": "+ Centrifugal Separator",
    "+ مصرف خزان هواء": "+ Air Receiver Drain",
    "+ جسم وعاء ضغط": "+ Pressure Vessel Shell",
    "+ صمام أمان زنبركي": "+ Spring Safety Valve",
    "+ قاعدة مضخة": "+ Pump Baseplate",
    "+ حلقة تآكل مضخة": "+ Pump Wear Ring",
    "+ مبرد لاحق للضاغط": "+ Compressor Aftercooler",
    "+ مجداف خلط": "+ Mixing Paddle",
    "+ شبكة غربال": "+ Screen Mesh",
    "+ بوابة منزلقة للصومعة": "+ Silo Slide Gate",
    "+ سرير امتصاص صدمات ناقل": "+ Conveyor Impact Bed",
    "+ حامل بكرات وسيطة": "+ Idler Stand",
    "+ شداد سلسلة آلي": "+ Automatic Chain Tensioner",
    "+ منظم زيادة سرعة": "+ Overspeed Governor",
    "+ حبل إيقاف طوارئ": "+ Emergency Pull Cord",
    "+ صمام أخذ عينة زيت": "+ Oil Sampling Valve",
    "+ مفتاح مستوى ميكانيكي": "+ Mechanical Level Switch",
    "+ مقياس فرق ضغط": "+ Differential Pressure Gauge",
    "+ ميزان زنبركي": "+ Spring Scale",
    "+ ميكرومتر ارتفاع": "+ Height Micrometer",
    "+ ملزمة دوارة": "+ Rotary Vise",
    "+ دبوس ماسي": "+ Diamond Pin",
    "+ برج تثبيت": "+ Fixture Tower",
    "+ مدور لحام": "+ Welding Rotator",
    "+ مانع رجوع اللهب": "+ Flashback Arrestor",
    "+ بكرة موازنة أدوات": "+ Balancer Reel",
    "+ مفصلة عزم": "+ Torque Hinge",
    "+ بكرة باب منزلق": "+ Sliding Door Roller",
    "+ سكة مقعد": "+ Seat Rail",
    "+ قفل ربع دورة": "+ Quarter Turn Latch",
    "+ مفتاح سلسلة": "+ Chain Wrench",
    "+ سخان محمل": "+ Bearing Heater",
    "+ نابض عزل اهتزاز": "+ Vibration Isolator Spring",
    "+ مرساة تمددية": "+ Expansion Anchor",
    "+ كوع هواء": "+ Pneumatic Elbow Fitting",
    "+ قارنة فصل جاف": "+ Dry Break Coupling",
    "+ صمام رباعي الاتجاه": "+ Four Way Valve",
    "+ أسطوانة موجهة": "+ Guided Cylinder",
    "+ خزان تفريغ": "+ Vacuum Reservoir",
    "+ جلبة محول": "+ Adapter Sleeve",
    "+ شفة منزلقة": "+ Slip On Flange",
    "+ نقطة تصريف أنبوب": "+ Pipe Drain Point",
    "+ سن غراب متحرك": "+ Tailstock Center",
    "+ مسطرة قياس خطية": "+ Linear Scale",
    "+ وصلة توجيه بحرية": "+ Marine Steering Linkage",
    "+ قرص فتح تربة": "+ Agricultural Coulter",
    "+ ريشة اتجاه الرياح": "+ Wind Vane",
    "+ مقياس قوة ميكانيكي": "+ Mechanical Force Gauge",
    "+ هيكل مكبس عمودي": "+ Arbor Press Frame",
    "+ قالب سحب أسلاك": "+ Wire Drawing Die",
    "+ بكرة مدور لحام": "+ Welding Rotator Roller",
    "+ قاعدة تثبيت بالتفريغ": "+ Vacuum Workholding",
    "+ حساس كسر أداة": "+ Tool Break Sensor",
    "+ مروحة صناعية": "+ Industrial Fan",
    "+ مضخة لولبية": "+ Screw Pump",
    "+ خلاط ساكن": "+ Static Mixer",
    "+ عجلة دلاء": "+ Bucket Wheel",
    "+ قادوس ناقل": "+ Conveyor Hopper",
    "+ بكرة مطاطية": "+ Rubber Roller",
    "+ بكرة وسيطة زنبركية": "+ Spring Loaded Idler",
    "+ مفتاح ضغط ميكانيكي": "+ Mechanical Pressure Switch",
    "+ ميزان حرارة ميكانيكي": "+ Mechanical Thermometer",
    "+ مقياس خطوة قلاوظ": "+ Thread Pitch Gauge",
    "+ ملزمة معيارية": "+ Modular Vise",
    "+ كتلة V تثبيت": "+ Workholding V Block",
    "+ سن عزاقة": "+ Agricultural Tine",
    "+ كؤوس مقياس الرياح": "+ Anemometer Cup",
    "+ مأخذ قدرة ميكانيكي": "+ Mechanical Power Takeoff",
    "+ مضخة يدوية هيدروليكية": "+ Hydraulic Hand Pump",
    "+ مضخة فصوص دوارة": "+ Rotary Lobe Pump",
    "+ عمود خلاط ميكانيكي": "+ Mechanical Agitator Shaft",
    "+ بيت كيس ترشيح": "+ Filter Bag Housing",
    "+ غربال دوار": "+ Rotary Screen",
    "+ حاجز جانبي للناقل": "+ Conveyor Skirt",
    "+ بكرة ضغط": "+ Nip Roller",
    "+ قابض كهرومغناطيسي": "+ Electromagnetic Clutch",
    "+ قفل باب ميكانيكي": "+ Mechanical Door Interlock",
    "+ صمام قياس تشحيم": "+ Lubrication Metering Valve",
    "+ مقياس مستوى عوامة": "+ Float Level Gauge",
    "+ مقياس ارتفاع ورني": "+ Vernier Height Gauge",
    "+ ملزمة قابلة للضبط": "+ Adjustable Vise",
    "+ محدد موضع قطعة": "+ Fixture Locator",
    "+ عربة أسطوانة غاز": "+ Gas Cylinder Cart",
    "+ سكة أدوات علوية": "+ Overhead Tool Rail",
    "+ مفصلة بيانو": "+ Piano Hinge",
    "+ محرك رافع نافذة": "+ Window Lifter Motor",
    "+ قفل ضغط": "+ Compression Latch",
    "+ لقمة صدمات": "+ Impact Socket",
    "+ صفيحة تصحيح قدم": "+ Soft Foot Shim",
    "+ مرتكز تثبيت أنبوب": "+ Pipe Anchor Support",
    "+ كوع هيدروليكي": "+ Hydraulic Elbow",
    "+ صمام سيرفو هيدروليكي": "+ Servo Hydraulic Valve",
    "+ أسطوانة هوائية صغيرة": "+ Pneumatic Mini Cylinder",
    "+ منظم تفريغ": "+ Vacuum Regulator",
    "+ مفصل دوار هيدروليكي": "+ Hydraulic Swivel",
    "+ جلبة عبور جدار": "+ Pipe Wall Sleeve",
    "+ امتداد قاعدة آلة": "+ Machine Bed Extension",
    "+ غطاء مأخذ قدرة": "+ PTO Guard",
    "+ محور توربين رياح": "+ Wind Turbine Hub",
    "+ مقياس عزم": "+ Torque Meter",
    "+ ساحب ترس": "+ Gear Puller",
    "+ قالب كبس": "+ Stamping Die",
    "+ موسع أنابيب": "+ Tube Expander",
    "+ محدد عمق ميكانيكي": "+ Mechanical Depth Stop",
    "+ مروحة طرد مركزي": "+ Centrifugal Fan",
    "+ مضخة تجويف متقدم": "+ Progressive Cavity Pump",
    "+ عمود خلاط": "+ Agitator Shaft",
    "+ خرطوشة ترشيح": "+ Filter Cartridge",
    "+ صمام قفل هوائي دوار": "+ Rotary Airlock Valve",
    "+ محراث تحويل ناقل": "+ Conveyor Plow",
    "+ أسطوانة تغذية": "+ Feed Roll",
    "+ ثقل منظم طرد مركزي": "+ Centrifugal Governor Weight",
    "+ حامل ستارة ضوئية": "+ Safety Light Curtain Mount",
    "+ مشحم آلي": "+ Automatic Lubricator",
    "+ عمود بيان مستوى": "+ Sight Level Column",
    "+ مقياس فنتوري": "+ Venturi Meter",
    "+ مقياس خلوص": "+ Feeler Gauge",
    "+ كتلة درجات": "+ Step Block",
    "+ قاعدة عدة تثبيت": "+ Fixture Base",
    "+ بكرة خرطوم غاز": "+ Gas Hose Reel",
    "+ ساحب كابل أداة": "+ Tool Cable Retractor",
    "+ مفصلة قابلة للفك": "+ Lift Off Hinge",
    "+ ترس آلية رفع نافذة": "+ Window Regulator Gear",
    "+ مزلاج إغلاق تلقائي": "+ Slam Latch",
    "+ ذراع فك براغي": "+ Breaker Bar",
    "+ أداة تركيب محمل": "+ Bearing Mounting Tool",
    "+ دعم متغير الحمل لأنبوب": "+ Pipe Variable Support",
    "+ وصلة T هواء": "+ Pneumatic Tee Fitting",
    "+ أسطوانة مدمجة": "+ Compact Cylinder",
    "+ قاطع تفريغ": "+ Vacuum Breaker",
    "+ محمل غشاء مائع": "+ Fluid Film Bearing",
    "+ حامل بكرات أنبوب": "+ Pipe Roller Support",
    "+ مبدل أدوات آلة": "+ Machine Tool Changer",
    "+ قضيب جر جرار": "+ Tractor Drawbar",
    "+ صمام ري": "+ Irrigation Valve",
    "+ مكبس ضاغط": "+ Press Ram",
    "+ شفرة قص معادن": "+ Metal Shear Blade",
    "+ ظرف منصة لحام": "+ Welding Positioner Chuck",
    "+ ذراع مشبك تثبيت": "+ Fixture Clamp Arm",
    "+ حامل مصباح آلة": "+ Machine Work Light Mount",
    "+ مخمّد دوراني": "+ Rotary Damper",
    "+ وصلة قيادة مضخة هيدروليكية": "+ Hydraulic Pump Drive",
    "+ وحدة تجهيز هواء": "+ Pneumatic Air Prep",
    "+ علاقة زنبركية لأنبوب": "+ Pipe Spring Hanger",
    "+ حذاء دعم أنبوب": "+ Pipe Support Shoe",
    "+ حامل علبة تروس": "+ Gearbox Mount",
    "+ حامل تثبيت المحرك": "+ Engine Mount Bracket",
    "+ مضخة زيت علبة تروس": "+ Gearbox Oil Pump",
    "+ مروحة سفينة": "+ Marine Propeller",
    "+ قابض مأخذ قدرة جرار": "+ Tractor PTO Clutch",
    "+ حاضنة توربين رياح": "+ Wind Turbine Nacelle",
    "+ مكبس هيدروليكي": "+ Hydraulic Press Ram",
    "+ أسطوانة بثق": "+ Extruder Barrel",
    "+ مشبك طاولة لحام": "+ Welding Table Clamp",
    "+ موازن أداة هوائي": "+ Pneumatic Tool Balancer",
    "+ سكة نافذة منزلقة": "+ Sliding Window Track",
    "+ آلية إمالة مقعد": "+ Seat Recliner",
    "+ مزلاج تجاوز المركز": "+ Overcenter Latch",
    "+ امتداد سقاطة": "+ Ratchet Extension",
    "+ ثقل موازنة دوار": "+ Rotor Balance Weight",
    "+ مخمّد أنبوب": "+ Pipe Snubber",
    "+ وصلة جدار هيدروليكية": "+ Hydraulic Bulkhead Fitting",
    "+ مشغل دوار هوائي": "+ Pneumatic Rotary Actuator",
    "+ أسطوانة هوائية مخمدة": "+ Pneumatic Cushion Cylinder",
    "+ حوض زيت محمل": "+ Bearing Oil Bath",
    "+ جهاز قفل عمود": "+ Shaft Locking Device",
    "+ شفة وصلة حرة": "+ Lap Joint Flange",
    "+ محور ارتكاز أنبوب": "+ Pipe Trunnion",
    "+ كاسر رايش": "+ Machine Chip Breaker",
    "+ أسطوانة زراعية": "+ Agricultural Roller",
    "+ مؤشر حمل ميكانيكي": "+ Mechanical Load Indicator",
    "+ نقطة اختبار هيدروليكية": "+ Hydraulic Test Point",
    "+ علبة تروس رافعة لولبية": "+ Screw Jack Gearbox",
    "+ حامل كابل لحام": "+ Welding Cable Hanger",
    "+ مانع تسرب عمود بحري": "+ Marine Shaft Seal",
    "+ نظام قيادة موزع بذور": "+ Seed Meter Drive",
    "+ صمام يدوي هيدروليكي": "+ Hydraulic Hand Valve",
    "+ كاتم هواء": "+ Pneumatic Muffler",
    "+ غطاء نهاية محمل": "+ Bearing End Cover",
    "+ صفيحة فتحة معايرة": "+ Orifice Plate",
    "+ مرشد أنبوب": "+ Pipe Guide Support",
    "+ منفاخ حماية مجرى آلة": "+ Machine Way Bellows",
    "+ حامل أداة CNC": "+ CNC Tool Pot",
    "+ قرص محراث مسنن": "+ Agricultural Disc Harrow",
    "+ حزمة قدرة هيدروليكية": "+ Hydraulic Power Pack",
    "+ قالب مكبس ثني": "+ Press Brake Die",
    "+ حامل شعلة لحام": "+ Welding Torch Holder",
    "+ خزان هواء مضغوط": "+ Air Receiver",
    "+ صمام عوامة ميكانيكي": "+ Mechanical Float Valve",
    "+ مقياس تدفق بفتحة": "+ Flow Orifice Meter",
    "+ كتلة توازٍ": "+ Parallel Block",
    "+ منفاخ تمدد أنبوب": "+ Pipe Expansion Bellows",
    "+ وصلة دوارة": "+ Rotary Union",
    "+ محمل ضبط ريش توربين": "+ Wind Turbine Pitch Bearing",
    "+ ميزان زنبركي ميكانيكي": "+ Mechanical Spring Scale",
    "+ حامل أسطوانة هيدروليكية": "+ Hydraulic Cylinder Mount",
    "+ لوحة تثبيت آلة": "+ Machine Fixture Plate",
    "+ محمل دفع بحري": "+ Marine Thrust Bearing",
    "+ عمود قدرة زراعي": "+ Agricultural PTO Shaft",
    "+ هيكل ميكانيكي": "+ Frame",
    "+ لوحة قاعدة": "+ Base Plate",
    "+ حامل تثبيت": "+ Mounting Bracket",
    "+ زاوية تثبيت": "+ Angle Bracket",
    "+ شفة ربط": "+ Flange",
    "+ فاصل ميكانيكي": "+ Spacer",
    "+ وردة معدنية": "+ Washer",
    "+ مسمار ربط": "+ Bolt",
    "+ صامولة": "+ Nut",
    "+ قضيب ملولب": "+ Stud",
    "+ قضيب قلاوظ": "+ Threaded Rod",
    "+ مجرى مفتاح": "+ Keyway",
    "+ مفتاح عمود": "+ Shaft Key",
    "+ حلقة تثبيت": "+ Circlip",
    "+ حلقة حجز": "+ Retaining Ring",
    "+ جلبة": "+ Bushing",
    "+ محمل انزلاقي": "+ Sleeve Bearing",
    "+ محمل دفع": "+ Thrust Bearing",
    "+ بيت محمل قائم": "+ Pillow Block",
    "+ طوق عمود": "+ Shaft Collar",
    "+ عمود مسنن طولي": "+ Splined Shaft",
    "+ عمود مرن": "+ Flexible Shaft",
    "+ دليل سلسلة": "+ Chain Guide",
    "+ دليل حزام": "+ Belt Guide",
    "+ غطاء حزام": "+ Belt Guard",
    "+ غطاء تروس": "+ Gear Guard",
    "+ غطاء عمود": "+ Shaft Guard",
    "+ محدد حركة": "+ Mechanical Stop",
    "+ مصد نهاية": "+ Buffer Stop",
    "+ مفصلة زنبركية": "+ Torsion Hinge",
    "+ نابض غازي": "+ Gas Spring",
    "+ نابض شد": "+ Extension Spring",
    "+ نابض ضغط": "+ Compression Spring",
    "+ نابض قرصي": "+ Disc Spring",
    "+ نابض متموج": "+ Wave Spring",
    "+ مصد مطاطي": "+ Rubber Bumper",
    "+ قاعدة عزل اهتزاز": "+ Vibration Mount",
    "+ قدم ضبط": "+ Leveling Foot",
    "+ عجلة دوارة حرة": "+ Caster Wheel",
    "+ بكرة مسار": "+ Track Roller",
    "+ أسطوانة حرة": "+ Idler Roller",
    "+ أسطوانة توجيه": "+ Guide Roller",
    "+ محدد خطي": "+ Linear Stop",
    "+ سكة انزلاق": "+ Drawer Slide",
    "+ عمود تلسكوبي": "+ Telescopic Shaft",
    "+ غطاء منفاخ": "+ Universal Bellows",
    "+ منفاخ مرن": "+ Bellows",
    "+ كوع أنبوب": "+ Pipe Elbow",
    "+ وصلة أنبوب T": "+ Pipe Tee",
    "+ وصلة فك وتركيب": "+ Pipe Union",
    "+ خرطوم مرن": "+ Hose",
    "+ وصلة سريعة": "+ Quick Coupler",
    "+ مشبك أنبوب": "+ Pipe Clamp",
    "+ نافذة فحص": "+ Sight Glass",
    "+ حوض زيت": "+ Oil Sump",
    "+ بلف تشحيم": "+ Grease Nipple",
    "+ خط تزييت": "+ Lubrication Line",
    "+ عداد ميكانيكي": "+ Mechanical Counter",
    "+ محدد عزم": "+ Torque Limiter",
    "+ قابض حر": "+ Overrunning Clutch",
    "+ قابض طرد مركزي": "+ Centrifugal Clutch",
    "+ طبلة فرامل": "+ Brake Drum",
    "+ حذاء فرامل": "+ Brake Shoe",
    "+ شريط فرامل": "+ Brake Band",
    "+ ثقل طرد مركزي": "+ Flyweight",
    "+ ثقل موازنة": "+ Balance Weight",
    "+ مخمّد اهتزاز": "+ Vibration Damper",
    "+ مخمّد التواء": "+ Torsional Damper",
    "+ منظم بندولي": "+ Pendulum Governor",
    "+ عجلة سقاطة": "+ Ratchet Wheel",
    "+ دبوس تقسيم": "+ Index Pin",
    "+ قفل تعشيق": "+ Detent",
    "+ مشبك قلاب": "+ Toggle Clamp",
    "+ دبوس تحرير سريع": "+ Quick Release Pin",
    "+ حامل مشغل خطي": "+ Linear Actuator Mount",
    "+ خرطوم هيدروليكي": "+ Hydraulic Hose",
    "+ خرطوم هوائي": "+ Pneumatic Hose",
    "+ خزان هيدروليكي": "+ Hydraulic Reservoir",
    "+ مرشح هوائي": "+ Pneumatic Filter",
    "+ مزيت هوائي": "+ Pneumatic Lubricator",
    "+ مجفف هواء": "+ Air Dryer",
    "+ قاذف تفريغ": "+ Vacuum Ejector",
    "+ محرك مداري هيدروليكي": "+ Hydraulic Orbit Motor",
    "+ مقسم تدفق": "+ Flow Divider",
    "+ صمام تخفيض ضغط": "+ Pressure Reducing Valve",
    "+ صمام تسلسلي": "+ Sequence Valve",
    "+ صمام تحويل": "+ Shuttle Valve",
    "+ صمام إبرة": "+ Needle Valve",
    "+ صمام فراشة": "+ Butterfly Valve",
    "+ صمام كروي": "+ Ball Valve",
    "+ صمام بوابة": "+ Gate Valve",
    "+ قابض هوائي إصبعي": "+ Pneumatic Gripper",
    "+ مشغل دوار": "+ Rotary Actuator",
    "+ منزلق خطي": "+ Linear Slide",
    "+ منزلق عرضي": "+ Cross Slide",
    "+ طاولة آلة": "+ Machine Table",
    "+ عمود آلة": "+ Machine Column",
    "+ سرير مخرطة": "+ Machine Bed",
    "+ غراب متحرك": "+ Tailstock",
    "+ ظرف تثبيت": "+ Chuck",
    "+ قميط تثبيت": "+ Collet",
    "+ فك منجلة": "+ Vise Jaw",
    "+ لوح زاوية": "+ Angle Plate",
    "+ لوح تجهيز": "+ Fixture Plate",
    "+ مثقاب عمودي": "+ Drill Press",
    "+ منشار شريطي": "+ Bandsaw",
    "+ آلة تجليخ": "+ Grinder",
    "+ طاولة تفريز": "+ Milling Table",
    "+ محور CNC": "+ CNC Axis",
    "+ محرك خطي": "+ Linear Motor",
    "+ مشفّر دوار": "+ Rotary Encoder",
    "+ مصد مفتاح حدي": "+ Limit Bumper",
    "+ غطاء حماية": "+ Safety Cover",
    "+ باب حماية": "+ Guard Door",
    "+ مفتاح تعشيق أمان": "+ Interlock Switch",
    "+ وصلة قص أمان": "+ Mechanical Fuse",
    "+ مسمار قص": "+ Shear Pin",
    "+ حلقة رفع": "+ Lifting Eye",
    "+ قيد رفع": "+ Shackle",
    "+ مجموعة بكرات": "+ Pulley Block",
    "+ أسطوانة كابل": "+ Cable Drum",
    "+ حبل سلكي": "+ Wire Rope",
    "+ شداد كابل": "+ Cable Tensioner",
    "+ رافعة لولبية": "+ Screw Jack",
    "+ رافعة دودية": "+ Worm Jack",
    "+ شداد سلسلة": "+ Chain Tensioner",
    "+ وصلة جنزير": "+ Track Link",
    "+ مسنن جنزير": "+ Track Sprocket",
    "+ جنزير مطاطي": "+ Rubber Track",
    "+ صرة عجلة": "+ Wheel Hub",
    "+ محور عجلات": "+ Axle",
    "+ محور قصير": "+ Stub Axle",
    "+ مسمار محور توجيه": "+ Kingpin",
    "+ ذراع توجيه": "+ Tie Rod",
    "+ جريدة توجيه": "+ Steering Rack",
    "+ ترس توجيه": "+ Steering Pinion",
    "+ ذراع تعليق": "+ Suspension Arm",
    "+ ذراع تحكم": "+ Control Arm",
    "+ مفصل كروي": "+ Ball Joint",
    "+ محمل طرف قضيب": "+ Rod End Bearing",
    "+ جلبة مطاطية": "+ Rubber Bush",
    "+ قضيب اتزان": "+ Stabilizer Bar",
    "+ نابض تعليق": "+ Suspension Spring",
    "+ حامل ممتص صدمات": "+ Damper Mount",
    "+ حامل محرك": "+ Engine Mount",
    "+ ذراع اختيار تروس": "+ Gear Selector",
    "+ شوكة تعشيق": "+ Shift Fork",
    "+ مزامن تروس": "+ Synchromesh",
    "+ حامل تروس كوكبية": "+ Planet Carrier",
    "+ ترس شمسي": "+ Sun Gear",
    "+ ترس حلقي": "+ Ring Gear",
    "+ ترس كوكبي صغير": "+ Planet Gear",
    "+ ترس مخروطي صغير": "+ Bevel Pinion",
    "+ ترس تاجي": "+ Crown Gear",
    "+ ترس هايبود": "+ Hypoid Gear",
    "+ ترس مستقيم": "+ Spur Gear",
    "+ ترس حلزوني مزدوج": "+ Double Helical Gear",
    "+ مجموعة تروس": "+ Gear Train",
    "+ ترس قائد صغير": "+ Gear Pinion",
    "+ قرص احتكاك": "+ Friction Disc",
    "+ صفيحة قابض": "+ Clutch Plate",
    "+ صفيحة ضغط": "+ Pressure Plate",
    "+ محمل تحرير قابض": "+ Release Bearing",
    "+ محمل اتجاه واحد": "+ One Way Bearing",
    "+ محمل إبر": "+ Needle Bearing",
    "+ محمل أسطواني": "+ Roller Bearing",
    "+ محمل كروي ذاتي المحاذاة": "+ Spherical Bearing",
    "+ مانع غبار المحمل": "+ Bearing Seal",
    "+ مشفّر عمود": "+ Shaft Encoder",
    "+ حساس عزم": "+ Torque Sensor",
    "+ حساس قوة": "+ Force Sensor",
    "+ حساس اهتزاز": "+ Vibration Sensor",
    "+ حساس سرعة دوران": "+ Rpm Sensor",
    "+ مرسل ضغط": "+ Pressure Transducer",
    "+ حساس تدفق": "+ Flow Sensor",
    "+ حساس مستوى زيت": "+ Oil Level Sensor",
    "+ مسبار حرارة": "+ Temperature Probe",
    "+ ثرموستات ميكانيكي": "+ Mechanical Thermostat",
    "+ مضخة طرد مركزي": "+ Centrifugal Pump",
    "+ مضخة تروس": "+ Gear Pump",
    "+ مضخة مكبسية": "+ Piston Pump",
    "+ مضخة غشائية": "+ Diaphragm Pump",
    "+ مضخة تمعجية": "+ Peristaltic Pump",
    "+ بيت مرشح هيدروليكي": "+ Hydraulic Filter Housing",
    "+ فاصل زيت": "+ Oil Separator",
    "+ فاصل زيت وهواء": "+ Air Oil Separator",
    "+ غطاء مروحة تبريد": "+ Cooling Fan Shroud",
    "+ دافع مضخة": "+ Impeller",
    "+ غلاف حلزوني": "+ Volute Casing",
    "+ ناشر تدفق": "+ Diffuser",
    "+ دوار توربين مائي": "+ Water Turbine Runner",
    "+ مرحلة توربين بخاري": "+ Steam Turbine Stage",
    "+ ضاغط توربين غازي": "+ Gas Turbine Compressor",
    "+ أنبوب عادم": "+ Exhaust Pipe",
    "+ مجمع سحب": "+ Intake Manifold",
    "+ بوابة خانق": "+ Throttle Body",
    "+ ترس حدافة": "+ Flywheel Ring Gear",
    "+ حزام توقيت": "+ Timing Belt",
    "+ سلسلة توقيت": "+ Timing Chain",
    "+ نابض صمام": "+ Valve Spring",
    "+ ذراع هزاز": "+ Rocker Arm",
    "+ قضيب دفع": "+ Pushrod",
    "+ رافع صمام": "+ Tappet",
    "+ كتلة محرك": "+ Engine Block",
    "+ مرشح زيت محرك": "+ Oil Filter",
    "+ مضخة وقود": "+ Fuel Pump",
    "+ قميص تبريد": "+ Water Jacket",
    "+ مروحة مشعاع": "+ Radiator Fan",
    "+ صمام حراري": "+ Thermostatic Valve",
    "+ مشتت حراري": "+ Heat Sink",
    "حذف المحدد": "Delete selected",
    "مسح": "Clear",
    "إغلاق": "Close",
    "خانة 1": "Slot 1",
    "خانة 2": "Slot 2",
    "خانة 3": "Slot 3",
    "اشرح": "Explain",
    "أصلح": "Fix",
    "ارسم": "Draw",
"محرك: يدير ما يتعشق به. مع تشغيل الديناميكا يتباطأ تحت الحمل ويتوقف إذا بلغ الحمل عزم الاستعصاء.":"Motor: drives whatever meshes with it. With dynamics on, it slows under load and stalls when the load reaches the stall torque.",
"محرك DC: السرعة بلا حمل وعزم الاستعصاء يتناسبان مع الجهد (القيم المدخلة عند 12V). عزم الاستعصاء يعمل مع تشغيل الديناميكا.":"DC motor: no-load speed and stall torque scale with voltage (entered values are at 12V). Stall torque applies with dynamics on.",
"ترس: قرّبه من ترس أو محرك حتى يتعشقا؛ يدور بالاتجاه المعاكس وبنسبة نصفي القطر.":"Gear: place it against a gear or motor so they mesh; it turns the opposite way at the ratio of the radii.",
"بكرة: اربطها بحزام مع بكرة أو محرك لتدور بالاتجاه نفسه وبنسبة نصفي القطر.":"Pulley: belt it to a pulley or motor to turn the same way at the ratio of the radii.",
"جريدة مسننة: ضع ترساً فوقها ملامساً لها ليتحول الدوران إلى حركة خطية.":"Rack: place a gear on top touching it to turn rotation into linear motion.",
"فرامل: ضعها ملاصقة لعنصر دوّار ثم فعّلها من زر الخصائص. مع تشغيل الديناميكا تقاوم الدوران بما لا يتجاوز عزم الفرملة.":"Brake: place it against a rotating part and activate it from properties. With dynamics on, it resists rotation up to the brake torque.",
"روبوت تتبع خط":"Line-following robot",
"روبوت استكشاف":"Exploration robot",
"روبوت تفاضلي":"Differential-drive robot",
"قاعدة الذراع":"Arm base",
"جذع روبوت":"Robot torso",
"جسم رباعي الأرجل":"Quadruped body",
"هيكل مسيّرة":"Drone frame",
"قاعدة دلتا":"Delta base",
"مفتوح":"Open",
"مغلق":"Closed",
"خزان":"Tank",
"نصف القطر":"Radius",
"السرعة rpm":"Speed rpm",
"الحجم":"Size",
"الطول":"Length",
"الجهد V":"Voltage V",
"سرعة ابتدائية rpm":"Initial speed rpm",
"نصف الضلع":"Half side",
"السماكة":"Thickness",
"ثابت النابض k":"Spring constant k",
"الطول الطبيعي":"Rest length",
"سرعة الضخ rpm":"Pump speed rpm",
"السرعة":"Speed",
"الاتجاه (0 أفقي، 1 رأسي)":"Orientation (0 horizontal, 1 vertical)",
"العرض":"Width",
"الارتفاع":"Height",
"مستوى السائل (0-1)":"Fluid level (0-1)",
"الانحراف":"Offset",
"طول الذراع":"Arm length",
"أقصى طول":"Max length",
"أدنى طول":"Min length",
"الزاوية (0 يمين، 90 أسفل)":"Angle (0 right, 90 down)",
"طول السكة":"Rail length",
"نصف عرض الكتلة":"Block half-width",
"ثابت الإرجاع (0 = حر)":"Return constant (0 = free)",
"طول الأسطوانة":"Cylinder length",
"معامل السرعة":"Speed factor",
"الضغط المتراكم bar":"Accumulated pressure bar",
"ضغط الخزان bar":"Tank pressure bar",
"صلابة النابض k":"Spring stiffness k",
"التخميد":"Damping",
"ثابت الالتواء":"Torsion constant",
"📌 إلغاء التثبيت":"📌 Unpin",
"📌 تثبيت":"📌 Pin",
"🟢 الفرامل محررة":"🟢 Brake released",
"🔴 تفعيل الفرامل":"🔴 Apply brake",
"🟢 القابض موصول":"🟢 Clutch engaged",
"🔴 القابض مفصول":"🔴 Clutch disengaged",
"🟢 مفتوح (اضغط للإغلاق)":"🟢 Open (tap to close)",
"🔴 مغلق (اضغط للفتح)":"🔴 Closed (tap to open)",
"⏸ إيقاف المشغل":"⏸ Stop actuator",
"▶ تشغيل المشغل":"▶ Run actuator",
"القراءة الحالية:":"Current reading:",
"وحدة تدفق":"flow units",
"الحرارة التقديرية:":"Estimated temperature:",
"الضغط الحالي:":"Current pressure:",
"التدفق:":"Flow:",
"دورة/ث":"rev/s",
"سرعة المحرك الهيدروليكي:":"Hydraulic motor speed:",
"⬆ أمام":"⬆ Forward",
"⬇ خلف":"⬇ Back",
"↶ يسار":"↶ Left",
"↷ يمين":"↷ Right",
"⏹ توقف":"⏹ Stop",
"إيقاف الذاتي":"Stop autonomy",
"تشغيل تجوال ذاتي":"Start autonomous roaming",
"الدوران":"Rotation",
"شحن البطارية %":"Battery charge %",
"زاوية المفصل °":"Joint angle °",
"الحد الأدنى °":"Minimum °",
"الحد الأعلى °":"Maximum °",
"السعة mAh":"Capacity mAh",
"الشحن %":"Charge %",
"مدى الاستشعار px":"Sensing range px",
"زاوية الوصلة °":"Link angle °",
"عنصر ميكانيكي إضافي للتركيب والتوضيح البصري. يمكن تغيير موضعه وحجمه وخصائصه؛ لا تمثل وظيفته محاكاة هندسية كاملة.":"Extra mechanical element for assembly and visual illustration. Its position, size and properties can be changed; its function is not a full engineering simulation.",
"فك الربط":"Unlink",
"لا يوجد شيء لحفظه.":"Nothing to save.",
"تم الحفظ في الخانة":"Saved to slot",
"تعذّر الحفظ على هذا الجهاز.":"Could not save on this device.",
"تعذّر الوصول إلى التخزين.":"Could not access storage.",
"الخانة فارغة.":"The slot is empty.",
"تم التحميل ✔":"Loaded ✔",
"بيانات الحفظ غير صالحة.":"Invalid save data.",
"لا يوجد ما يمكن التراجع عنه.":"Nothing to undo.",
"تم التراجع ✔":"Undone ✔",
"لا يوجد شيء لتصديره.":"Nothing to export.",
"تم تصدير الصورة.":"Image exported.",
"تم حفظ الصورة في المعرض ✔":"Image saved to gallery ✔",
"تعذّر حفظ الصورة:":"Could not save the image:",
"أضف عناصر أولاً ثم اطلب الإصلاح.":"Add elements first, then ask for a fix.",
"أصلح التصميم الميكانيكي التالي ليعمل بشكل صحيح: تعشيق التروس بمسافة مركزين ≈ مجموع نصفي القطر + 8،":"Fix the following mechanical design so it works correctly: mesh the gears with a center distance ≈ sum of the two radii + 8,",
"ووضع الجريدة تحت ترس (y الجريدة ≈ y الترس + نصف قطر الترس + 11)، وربط الأذرع والأحزمة والسلاسل بمراكز العناصر الدوّارة،":"place the rack under a gear (rack y ≈ gear y + gear radius + 11), connect rods, belts and chains to the centers of rotating elements,",
"وتثبيت المحرك والتروس، وتجنب التداخل والخروج من اللوحة. اللوحة":"fix the motor and gears, and avoid overlaps and leaving the canvas. The canvas is",
"بكسل والإحداثيات بالبكسل.":"pixels and coordinates are in pixels.",
"أعد JSON فقط بنفس الصيغة {\"bodies\":[...],\"note\":\"ما الذي أصلحته\"} بدون markdown.":"Return JSON only, in the same format {\"bodies\":[...],\"note\":\"what you fixed\"}, without markdown.",
"ملاحظات المستخدم:":"User notes:",
"التصميم الحالي:":"Current design:",
"الذكاء الاصطناعي يعمل داخل التطبيق فقط.":"AI only works inside the app.",
"جارٍ المعالجة...":"Processing...",
"اكتب وصف التصميم أولاً.":"Type a design description first.",
"أنت مساعد لمختبر ميكانيكي ثنائي الأبعاد. أعد JSON فقط بدون أي شرح خارجه وبدون markdown بالشكل:":"You are an assistant for a 2D mechanical lab. Return JSON only, with no explanation outside it and no markdown, in this format:",
"{\"bodies\":[{\"type\":\"motor|dc_motor|gear|worm|bevel|flywheel|pulley|spring|ball|weight|pendulum|wheel|rod|rack|belt|chain|pump|piston|valve|reservoir|actuator|cam|crank|slider|anchor|beam|limit_switch\",\"x\":0,\"y\":0,\"size\":0,\"rpm\":0,\"k\":0,\"len\":0,\"x2\":0,\"y2\":0,\"fixed\":true}],\"note\":\"شرح قصير بالعربية\"}.":"{\"bodies\":[{\"type\":\"motor|dc_motor|gear|worm|bevel|flywheel|pulley|spring|ball|weight|pendulum|wheel|rod|rack|belt|chain|pump|piston|valve|reservoir|actuator|cam|crank|slider|anchor|beam|limit_switch\",\"x\":0,\"y\":0,\"size\":0,\"rpm\":0,\"k\":0,\"len\":0,\"x2\":0,\"y2\":0,\"fixed\":true}],\"note\":\"short explanation in English\"}.",
"اللوحة بحجم":"The canvas size is",
"بكسل (x أفقي، y رأسي من الأعلى) وأعطِ x و y بالبكسل.":"pixels (x horizontal, y vertical from the top); give x and y in pixels.",
"الأحجام الافتراضية (نصف القطر): المحرك 28 والترس 40 والبكرة 34 والكرة 18 والعجلة 22. لتعشيق تروس اجعل المسافة بين مركزيهما قريبة من مجموع نصفي القطرين + 8.":"Default sizes (radius): motor 28, gear 40, pulley 34, ball 18, wheel 22. To mesh gears, make the distance between their centers close to the sum of the radii + 8.",
"rpm للمحرك فقط. k ثابت النابض (20 إلى 200). len طول النابض أو البندول أو الجريدة بالبكسل.":"rpm is for motors only. k is the spring constant (20 to 200). len is the length of a spring, pendulum or rack in pixels.",
"الذراع rod يمتد من (x,y) إلى (x2,y2) وينربط طرفه تلقائياً بأي ترس أو عجلة أو بكرة أو محرك أو مسمار تثبيت anchor أو منزلق slider يقع الطرف داخله.":"A rod extends from (x,y) to (x2,y2); its end links automatically to any gear, wheel, pulley, motor, anchor pin or slider that contains the end.",
"الحزام belt والسلسلة chain يمتدان من (x,y) إلى (x2,y2): ضع طرفيهما عند مركزي عنصرين دوّارين (بكرة/ترس/محرك) فيدور الثاني بنفس اتجاه الأول وبنسبة نصفي القطر.":"A belt or chain extends from (x,y) to (x2,y2): put its ends at the centers of two rotating elements (pulley/gear/motor) so the second turns in the same direction as the first, at the ratio of their radii.",
"الجريدة rack مركزها (x,y) وأسنانها للأعلى وتتحرك أفقياً عندما يلامسها ترس يقع فوقها (y الترس ≈ y الجريدة - 11 - نصف قطر الترس).":"A rack is centered at (x,y) with teeth facing up and moves horizontally when a gear above it touches it (gear y ≈ rack y - 11 - gear radius).",
"المضخة pump (rpm) تحرّك أي مكبس piston قريب منها (حتى 220 بكسل)، والصمام valve (state=true مفتوح أو false مغلق) إن وقع على الخط بينهما وكان مغلقاً أوقف المكبس. المكبس len طوله و spd معامل سرعته. الكامة cam (size نصف قطرها، ecc انحرافها، rpm) تدفع ذراع rod يقع طرفه فوقها أو منزلقاً بجانبها. المرفق crank (len طول الذراع، rpm) ويُربط طرف الذراع rod عند نهاية ذراعه، ويربط الطرف الآخر بمركز منزلق فيصبح مرفق-منزلق. الخزان reservoir (len العرض، size الارتفاع، level من 0 إلى 1).":"A pump (rpm) drives any nearby piston (up to 220 pixels), and a valve (state=true open or false closed) on the line between them stops the piston when closed. A piston has len (length) and spd (speed factor). A cam (size = radius, ecc = offset, rpm) pushes a rod whose end rests on it, or a slider beside it. A crank (len = arm length, rpm): link a rod end to the tip of its arm and the other end to a slider center to make a slider-crank. A reservoir (len = width, size = height, level from 0 to 1).",
"المشغل الخطي actuator (x,y قاعدته، len أقصى طول، minlen أدنى طول، deg اتجاهه بالدرجات: 0 يمين و90 أسفل، spd) يتمدد ويتقلص ويدفع منزلقاً. المنزلق slider (x,y مركزه، len طول سكته الأفقية، size نصف عرضه، k ثابت إرجاع).":"A linear actuator (x,y = base, len = max length, minlen = min length, deg = direction in degrees: 0 right and 90 down, spd) extends and retracts and pushes a slider. A slider (x,y = center, len = horizontal rail length, size = half-width, k = return constant).",
"الترس الدودي worm (size) يحرّك ترساً مجاوراً بنسبة 1:عدد الأسنان ولا يُدار إلا من محرك. الترس المخروطي bevel يتعشق مع bevel آخر. الحدافة flywheel (size) قرص ثقيل يحتفظ بدورانه. مسمار التثبيت anchor نقطة ثابتة يُربط بها طرف ذراع. العارضة beam (len العرض، size السماكة) سطح ثابت تقف عليه الكرات والأثقال. الثقل weight (size نصف الضلع) يسقط بالجاذبية. المفتاح الحدي limit_switch (size) يحمرّ عند ملامسة أي جسم. المحرك dc_motor مثل المحرك مع volt الجهد.":"A worm (size) drives an adjacent gear at a ratio of 1:tooth count and can only be driven by a motor. A bevel gear meshes with another bevel. A flywheel (size) is a heavy disc that keeps spinning. An anchor pin is a fixed point to which a rod end is linked. A beam (len = width, size = thickness) is a fixed surface that balls and weights rest on. A weight (size = half side) falls under gravity. A limit_switch (size) turns red when any body touches it. A dc_motor is like a motor, with volt for voltage.",
"fixed=true يثبّت العنصر في مكانه (الافتراضي true للمحرك والترس والبكرة والجريدة و false للكرة والعجلة والذراع والثقل). الطلب:":"fixed=true fixes the element in place (default true for motor, gear, pulley and rack, and false for ball, wheel, rod and weight). Request:",
"أضف عناصر أولاً ثم اطلب الشرح.":"Add elements first, then ask for an explanation.",
"اشرح بإيجاز وبالعربية هذا التصميم الميكانيكي وفيزياءه (الجاذبية، الاحتكاك، قانون هوك، نسب التروس، الترس الدودي والمخروطي، الجريدة والترس، ذراع التوصيل، المرفق والمنزلق، الحدافة وعزم القصور، البندول، المضخة والمكبس والصمام الهيدروليكي، المشغل الخطي، الكامة، المفتاح الحدي) في بضع جمل. المشهد:":"Explain briefly, in English, this mechanical design and its physics (gravity, friction, Hooke's law, gear ratios, worm and bevel gears, rack and pinion, connecting rod, slider-crank, flywheel and inertia, pendulum, pump, piston and hydraulic valve, linear actuator, cam, limit switch) in a few sentences. Scene:",
"خطأ:":"Error:",
"تعذّر فهم رد الذكاء الاصطناعي.":"Could not understand the AI response.",
"لم يتم إنشاء أي عنصر صالح.":"No valid element was created.",
"التعرف الصوتي يعمل داخل التطبيق فقط.":"Voice recognition only works inside the app.",
"🎤 جارٍ الاستماع...":"🎤 Listening...",
"يجب السماح بإذن الميكروفون من إعدادات التطبيق.":"Allow microphone permission in the app settings.",
"تعذر التعرف على الصوت (":"Could not recognize speech (",
"لم أسمع شيئاً.":"I didn’t hear anything.",
"امسح":"clear",
"مسح":"Clear",
"تم المسح ✔":"Cleared ✔",
"احذف":"delete",
"احذفي":"delete",
"تم الحذف ✔":"Deleted ✔",
"اختر عنصراً أولاً.":"Select an element first.",
"تراجع":"Undo",
"رجوع":"Back",
"احفظ":"save",
"حمّل":"load",
"حمل":"load",
"استرجع":"restore",
"تشغيل":"Run",
"شغل":"run",
"تم التشغيل ✔":"Started ✔",
"ايقاف":"stop",
"أوقف":"stop",
"اوقف":"stop",
"تم الإيقاف ✔":"Stopped ✔",
"صورة":"Image",
"لقطة":"screenshot",
"صمم":"design",
"صمّم":"design",
"ارسم":"Draw",
"ارسمي":"Draw",
"اعمل":"make",
"انشئ":"create",
"أنشئ":"create",
"سوي":"make",
"ولد":"generate",
"ولّد":"generate",
"لم أسمع وصف التصميم بعد الأمر.":"I didn’t hear a design description after the command.",
"قلت: \"":"You said: \"",
"لم أفهم الأمر. جرّب: \"صمّم لي...\" أو \"أصلح\" أو \"اشرح\" أو \"امسح\".":"I didn’t understand the command. Try: \"design me...\", \"fix\", \"explain\" or \"clear\".",
"🧰 الأدوات ▼":"🧰 Tools ▼",
"🧰 الأدوات ▲":"🧰 Tools ▲",
"+ محرك":"+ Motor",
"+ محرك DC":"+ DC motor",
"+ ترس":"+ Gear",
"+ ترس دودي":"+ Worm gear",
"+ ترس مخروطي":"+ Bevel gear",
"+ حدافة":"+ Flywheel",
"+ بكرة":"+ Pulley",
"+ نابض":"+ Spring",
"+ كرة":"+ Ball",
"+ ثقل":"+ Weight",
"+ بندول":"+ Pendulum",
"+ عجلة":"+ Wheel",
"+ ذراع":"+ Rod",
"+ جريدة":"+ Rack",
"+ حزام":"+ Belt",
"+ سلسلة":"+ Chain",
"+ مضخة":"+ Pump",
"+ مكبس":"+ Piston",
"+ صمام":"+ Valve",
"+ خزان":"+ Reservoir",
"+ مشغل خطي":"+ Linear actuator",
"+ كامة":"+ Cam",
"+ عمود مرفق":"+ Crankshaft",
"+ منزلق":"+ Slider",
"حذف المحدد":"Delete selected",
"مسح":"Clear",
"💾 حفظ":"💾 Save",
"📂 تحميل":"📂 Load",
"🖼 صورة":"🖼 Image",
"↩ تراجع":"↩ Undo",
"المختبر الميكانيكي ⚙️":"Mechanical Lab ⚙️",
"+ ذراع":"+ Rod",
"+ جريدة":"+ Rack",
"حذف المحدد":"Delete selected",
"+ قابض":"+ Clutch",
"+ توجيه":"+ Steering",
"+ ميزان ساعة":"+ Escapement",
"+ طاحونة":"+ Windmill",
"+ مشفّر":"+ Encoder",
"خانة 1":"Slot 1",
"خانة 2":"Slot 2",
"خانة 3":"Slot 3",
"💾 حفظ":"💾 Save",
"📂 تحميل":"📂 Load",
"🖼 صورة":"🖼 Image",
"↩ تراجع":"↩ Undo",
"🤖 روبوت بعجلتين":"🤖 Two-wheeled robot",
"🚙 روبوت استكشاف 4×4":"🚙 4×4 exploration robot",
"🦾 ذراع صناعي 6 محاور":"🦾 6-axis industrial arm",
"ذراع SCARA":"SCARA arm",
"🐾 روبوت رباعي":"🐾 Quadruped robot",
"🧍 روبوت شبيه بالبشر":"🧍 Humanoid robot",
"🚁 مسيّرة رباعية":"🚁 Quadcopter drone",
"اتباع الخط":"Line following",
"روبوت دلتا":"Delta robot",
"+ مفصل ذكي":"+ Smart joint",
"+ عجلة قيادة":"+ Drive wheel",
"+ ليدار":"+ LiDAR",
"+ حساس مسافة":"+ Distance sensor",
"+ كاميرا":"+ Camera",
"+ وحدة IMU":"+ IMU module",
"+ متحكم":"+ Controller",
"+ سيرفو مفصلي":"+ Joint servo",
"إغلاق":"Close",
"اشرح":"Explain",
"أصلح":"Fix",
"تحدث":"Speak",
"مثال: صمم نظام تروس مع محرك وجريدة":"e.g. design a gear system with a motor and a rack",
"محرك":"Motor",
"ترس":"Gear",
"بكرة":"Pulley",
"نابض":"Spring",
"كرة":"Ball",
"بندول":"Pendulum",
"عجلة":"Wheel",
"ذراع توصيل":"Connecting rod",
"جريدة مسننة":"Toothed rack",
"حزام":"Belt",
"مضخة":"Pump",
"مكبس":"Piston",
"صمام":"Valve",
"كامة":"Cam",
"عمود مرفق":"Crankshaft",
"مشغل خطي":"Linear actuator",
"منزلق":"Slider",
"ترس دودي":"Worm gear",
"ترس مخروطي":"Bevel gear",
"حدافة":"Flywheel",
"مسمار تثبيت":"Anchor pin",
"عارضة":"Beam",
"ثقل":"Weight",
"سلسلة":"Chain",
"مفتاح حدي":"Limit switch",
"محرك DC":"DC motor",
"قابض (كلابة)":"Clutch (dog)",
"ذراع روبوت":"Robot arm",
"سير ناقل":"Conveyor belt",
"مسمار حركة":"Lead screw",
"ترس تفاضلي":"Differential gear",
"ممتص صدمات":"Shock absorber",
"نظام توجيه":"Steering system",
"مفصل عام":"Universal joint",
"قابض احتكاكي":"Friction clutch",
"سقاطة":"Ratchet",
"آلية جنيف":"Geneva drive",
"ميزان الساعة":"Escapement",
"لسان سقاطة":"Ratchet pawl",
"منظم طرد مركزي":"Centrifugal governor",
"مروحة":"Fan",
"توربين":"Turbine",
"طاحونة هوائية":"Windmill",
"مشفّر دوّار":"Rotary encoder",
"مقياس ضغط":"Pressure gauge",
"مقياس قوة":"Force gauge",
"محمل كروي":"Ball bearing",
"بيت محمل":"Bearing housing",
"عمود دوران":"Rotating shaft",
"وصلة عمود":"Shaft coupling",
"فرامل":"Brake",
"قرص فرامل":"Brake disc",
"علبة تروس":"Gearbox",
"ترس كوكبي":"Planetary gear",
"عجلة جنزير":"Track wheel",
"ترس وسيط":"Idler gear",
"شداد حزام":"Belt tensioner",
"بكرة شداد":"Tensioner pulley",
"أسطوانة هيدروليكية":"Hydraulic cylinder",
"محرك هيدروليكي":"Hydraulic motor",
"مرشح زيت":"Oil filter",
"مبرد زيت":"Oil cooler",
"مبادل حراري":"Heat exchanger",
"مروحة تبريد":"Cooling fan",
"مشعاع":"Radiator",
"ضاغط هواء":"Air compressor",
"خزان هواء":"Air tank",
"منظم ضغط":"Pressure regulator",
"مزيت":"Lubricator",
"مقياس تدفق":"Flow meter",
"مقياس حرارة":"Thermometer",
"مخمّد نابضي":"Spring damper",
"نابض لوي":"Torsion spring",
"ثقل موازن":"Counterweight",
"مفصلة":"Hinge",
"سكة خطية":"Linear rail",
"محمل خطي":"Linear bearing",
"دعامة عمود":"Shaft support",
"مانع تسرب":"Seal",
"حشية":"Gasket",
"شبكة ترشيح":"Filter mesh",
"مخرج عادم":"Exhaust outlet",
"مدخل هواء":"Air intake",
"غرفة احتراق":"Combustion chamber",
"تابع كامة":"Cam follower",
"لامركزي":"Eccentric",
"محرك اهتزاز":"Vibration motor",
"خلية وزن":"Load cell",
"ملزمة تثبيت":"Fixture clamp",
"منجلة":"Vise",
"مثقاب":"Drill",
"منشار":"Saw",
"مخرطة":"Lathe",
"حساس ترس":"Gear sensor",
"محرك سيرفو":"Servo motor",
"محرك خطوي":"Stepper motor",
"مولد كهربائي":"Electric generator",
"مولد تيار متناوب":"Alternator",
"محرك بادئ":"Starter motor",
"ملف لولبي":"Solenoid",
"مغناطيس كهربائي":"Electromagnet",
"مشغل خطي كهربائي":"Electric linear actuator",
"لولب كروي":"Ball screw",
"سكة تلسكوبية":"Telescopic rail",
"دليل خطي":"Linear guide",
"مشفّر خطي":"Linear encoder",
"حساس اقتراب":"Proximity sensor",
"حساس ضوئي":"Light sensor",
"حساس حرارة":"Temperature sensor",
"منظم تدفق":"Flow regulator",
"صمام عدم رجوع":"Check valve",
"صمام تنفيس":"Relief valve",
"صمام اتجاهي":"Directional valve",
"مرشح هيدروليكي":"Hydraulic filter",
"مراكم هيدروليكي":"Hydraulic accumulator",
"مجمع هيدروليكي":"Hydraulic manifold",
"أسطوانة هوائية":"Pneumatic cylinder",
"صمام هوائي":"Pneumatic valve",
"مضخة تفريغ":"Vacuum pump",
"كاتم صوت":"Silencer",
"فوهة":"Nozzle",
"فوهة رش":"Spray nozzle",
"مسنن سلسلة":"Sprocket",
"ترس وجريدة":"Rack and pinion",
"ترس حلزوني":"Helical gear",
"ترس داخلي":"Internal gear",
"عجلة احتكاك":"Friction wheel",
"كاليبر فرامل":"Brake caliper",
"وصلة قرصية":"Disc coupling",
"وصلة مرنة":"Flexible coupling",
"قابض حدافة":"Flywheel clutch",
"مضخة زيت":"Oil pump",
"مضخة ماء":"Water pump",
"وحدة تزييت":"Lubrication unit",
"مجفف ومرشح هواء":"Air dryer and filter",
"منظم هواء":"Air regulator",
"مفتاح ضغط":"Pressure switch",
"مفتاح تدفق":"Flow switch",
"منظم حرارة":"Thermostat regulator",
"ملف تبريد":"Cooling coil",
"مكثف":"Condenser",
"مبخر":"Evaporator",
"محرك احتراق":"Combustion engine",
"عمود كامات":"Camshaft",
"رأس أسطوانة":"Cylinder head",
"حلقة مكبس":"Piston ring",
"حاقن وقود":"Fuel injector",
"مرشح هواء":"Air cleaner",
"كاتم عادم":"Muffler",
"مجمع عادم":"Exhaust manifold",
"قفل تفاضلي":"Differential lock",
"مفصل سرعة ثابتة":"CV joint",
"قضيب التواء":"Torsion bar",
"نابض ورقي":"Leaf spring",
"ممتص صدمات لولبي":"Coilover shock",
"قاعدة مطاطية":"Rubber mount",
"عازل اهتزاز":"Vibration isolator",
"خطاف حمولة":"Load hook",
"رافعة سلسلة":"Chain hoist",
"ونش":"Winch",
"رافعة":"Crane",
"رافعة مقصية":"Scissor lift",
"رافعة هيدروليكية":"Hydraulic lift",
"أسطوانة تثبيت":"Clamping cylinder",
"معصم روبوت":"Robot wrist",
"قابض خطي":"Linear gripper",
"منضدة دوارة":"Rotary table",
"منضدة تقسيم":"Indexing table",
"محمل منضدة دوارة":"Turntable bearing",
"قطعة تشغيل":"Workpiece",
"حامل أداة":"Tool holder",
"قاطع تفريز":"Milling cutter",
"قرص تجليخ":"Grinding wheel",
"ظرف مثقاب":"Drill chuck",
"قاطع تروس":"Gear cutter",
"شعلة لحام":"Welding torch",
"مغزل CNC":"CNC spindle",
"خزان سائل تبريد":"Coolant tank",
"ناقل رايش":"Chip conveyor",
"حاجز آلة":"Machine guard",
"قفل أمان":"Safety lock",
"إيقاف طوارئ":"Emergency stop",
"لوحة تحكم":"Control panel",
"قاعدة روبوت":"Robot base",
"مفصل روبوت":"Robot joint",
"عجلة روبوت":"Robot wheel",
"حساس ليدار":"LiDAR sensor",
"حساس فوق صوتي":"Ultrasonic sensor",
"كاميرا روبوت":"Robot camera",
"وحدة قياس الحركة IMU":"IMU (inertial measurement unit)",
"بطارية روبوت":"Robot battery",
"متحكم روبوت":"Robot controller",
"مشغل محركات":"Motor driver",
"محرك سيرفو مفصلي":"Joint servo motor",
"ساق روبوت":"Robot leg",
"جنزير روبوت":"Robot track",
"وصلة ذراع":"Arm link",
"مروحة مسيّرة":"Drone propeller",
"حساس تتبع خط":"Line-following sensor",
"هيكل ميكانيكي":"Mechanical frame",
"لوحة قاعدة":"Base plate",
"حامل تثبيت":"Mounting bracket",
"زاوية تثبيت":"Mounting angle",
"شفة ربط":"Connecting flange",
"فاصل ميكانيكي":"Mechanical spacer",
"وردة معدنية":"Metal washer",
"مسمار ربط":"Bolt",
"صامولة":"Nut",
"قضيب ملولب":"Threaded rod",
"قضيب قلاوظ":"Studding rod",
"مجرى مفتاح":"Keyway",
"مفتاح عمود":"Shaft key",
"حلقة تثبيت":"Retaining ring",
"حلقة حجز":"Circlip",
"جلبة":"Bushing",
"محمل انزلاقي":"Plain bearing",
"محمل دفع":"Thrust bearing",
"بيت محمل قائم":"Pillow block housing",
"طوق عمود":"Shaft collar",
"عمود مسنن طولي":"Splined shaft",
"عمود مرن":"Flexible shaft",
"دليل سلسلة":"Chain guide",
"دليل حزام":"Belt guide",
"غطاء حزام":"Belt cover",
"غطاء تروس":"Gear cover",
"غطاء عمود":"Shaft cover",
"محدد حركة":"Motion limiter",
"مصد نهاية":"End stop",
"مفصلة زنبركية":"Spring hinge",
"نابض غازي":"Gas spring",
"نابض شد":"Tension spring",
"نابض ضغط":"Compression spring",
"نابض قرصي":"Disc spring",
"نابض متموج":"Wave spring",
"مصد مطاطي":"Rubber bumper",
"قاعدة عزل اهتزاز":"Anti-vibration base",
"قدم ضبط":"Leveling foot",
"عجلة دوارة حرة":"Free-spinning caster",
"بكرة مسار":"Track roller",
"أسطوانة حرة":"Idle roller",
"أسطوانة توجيه":"Guide roller",
"محدد خطي":"Linear stop",
"سكة انزلاق":"Slide rail",
"عمود تلسكوبي":"Telescopic shaft",
"غطاء منفاخ":"Bellows cover",
"منفاخ مرن":"Flexible bellows",
"كوع أنبوب":"Pipe elbow",
"وصلة أنبوب T":"T pipe fitting",
"وصلة فك وتركيب":"Union fitting",
"خرطوم مرن":"Flexible hose",
"وصلة سريعة":"Quick coupler",
"مشبك أنبوب":"Pipe clamp",
"نافذة فحص":"Sight window",
"حوض زيت":"Oil pan",
"بلف تشحيم":"Grease fitting",
"خط تزييت":"Lubrication line",
"عداد ميكانيكي":"Mechanical counter",
"محدد عزم":"Torque limiter",
"قابض حر":"Freewheel clutch",
"قابض طرد مركزي":"Centrifugal clutch",
"طبلة فرامل":"Brake drum",
"حذاء فرامل":"Brake shoe",
"شريط فرامل":"Band brake",
"ثقل طرد مركزي":"Centrifugal weight",
"ثقل موازنة":"Balancing weight",
"مخمّد اهتزاز":"Vibration damper",
"مخمّد التواء":"Torsional damper",
"منظم بندولي":"Pendulum governor",
"عجلة سقاطة":"Ratchet wheel",
"دبوس تقسيم":"Index pin",
"قفل تعشيق":"Interlock",
"مشبك قلاب":"Toggle clamp",
"دبوس تحرير سريع":"Quick-release pin",
"حامل مشغل خطي":"Linear actuator mount",
"خرطوم هيدروليكي":"Hydraulic hose",
"خرطوم هوائي":"Pneumatic hose",
"خزان هيدروليكي":"Hydraulic tank",
"مرشح هوائي":"Pneumatic filter",
"مزيت هوائي":"Pneumatic lubricator",
"مجفف هواء":"Compressed air dryer",
"قاذف تفريغ":"Vacuum ejector",
"محرك مداري هيدروليكي":"Hydraulic orbital motor",
"مقسم تدفق":"Flow divider",
"صمام تخفيض ضغط":"Pressure reducing valve",
"صمام تسلسلي":"Sequence valve",
"صمام تحويل":"Changeover valve",
"صمام إبرة":"Needle valve",
"صمام فراشة":"Butterfly valve",
"صمام كروي":"Ball valve",
"صمام بوابة":"Gate valve",
"قابض هوائي":"Pneumatic gripper",
"مشغل دوار":"Rotary actuator",
"منزلق خطي":"Linear slide",
"منزلق عرضي":"Cross slide",
"طاولة آلة":"Machine table",
"عمود آلة":"Machine column",
"سرير مخرطة":"Lathe bed",
"غراب متحرك":"Tailstock",
"ظرف تثبيت":"Fixing chuck",
"قميط تثبيت":"Hold-down clamp",
"فك منجلة":"Vise jaw",
"لوح زاوية":"Angle plate",
"لوح تجهيز":"Fixture plate",
"مثقاب عمودي":"Vertical drill",
"منشار شريطي":"Band saw",
"آلة تجليخ":"Grinding machine",
"طاولة تفريز":"Milling table",
"محور CNC":"CNC axis",
"محرك خطي":"Linear motor",
"مشفّر دوار":"Rotary encoder",
"مصد مفتاح حدي":"Limit switch bumper",
"غطاء حماية":"Protective cover",
"باب حماية":"Safety door",
"مفتاح تعشيق أمان":"Safety interlock switch",
"وصلة قص أمان":"Shear safety coupling",
"مسمار قص":"Shear pin",
"حلقة رفع":"Lifting eye",
"قيد رفع":"Lifting shackle",
"مجموعة بكرات":"Pulley block",
"أسطوانة كابل":"Cable drum",
"حبل سلكي":"Wire rope",
"شداد كابل":"Cable tensioner",
"رافعة لولبية":"Screw jack",
"رافعة دودية":"Worm jack",
"شداد سلسلة":"Chain tensioner",
"وصلة جنزير":"Track link",
"مسنن جنزير":"Track sprocket",
"جنزير مطاطي":"Rubber track",
"صرة عجلة":"Wheel hub",
"محور عجلات":"Wheel axle",
"محور قصير":"Stub axle",
"مسمار محور توجيه":"Kingpin",
"ذراع توجيه":"Steering arm",
"جريدة توجيه":"Steering rack",
"ترس توجيه":"Steering gear",
"ذراع تعليق":"Suspension arm",
"ذراع تحكم":"Control arm",
"مفصل كروي":"Ball joint",
"محمل طرف قضيب":"Rod end bearing",
"جلبة مطاطية":"Rubber bushing",
"قضيب اتزان":"Stabilizer bar",
"نابض تعليق":"Suspension spring",
"حامل ممتص صدمات":"Shock mount",
"حامل محرك":"Motor mount",
"ذراع اختيار تروس":"Gear selector arm",
"شوكة تعشيق":"Shift fork",
"مزامن تروس":"Gear synchronizer",
"حامل تروس كوكبية":"Planet carrier",
"ترس شمسي":"Sun gear",
"ترس حلقي":"Ring gear",
"ترس كوكبي صغير":"Small planet gear",
"ترس مخروطي صغير":"Bevel pinion",
"ترس تاجي":"Crown gear",
"ترس هايبود":"Hypoid gear",
"ترس مستقيم":"Spur gear",
"ترس حلزوني مزدوج":"Double helical gear",
"مجموعة تروس":"Gear set",
"ترس قائد صغير":"Drive pinion",
"قرص احتكاك":"Friction disc",
"صفيحة قابض":"Clutch plate",
"صفيحة ضغط":"Pressure plate",
"محمل تحرير قابض":"Clutch release bearing",
"محمل اتجاه واحد":"One-way bearing",
"محمل إبر":"Needle bearing",
"محمل أسطواني":"Roller bearing",
"محمل كروي ذاتي المحاذاة":"Self-aligning ball bearing",
"مانع غبار المحمل":"Bearing dust seal",
"مشفّر عمود":"Shaft encoder",
"حساس عزم":"Torque sensor",
"حساس قوة":"Force sensor",
"حساس اهتزاز":"Vibration sensor",
"حساس سرعة دوران":"RPM sensor",
"مرسل ضغط":"Pressure transmitter",
"حساس تدفق":"Flow sensor",
"حساس مستوى زيت":"Oil level sensor",
"مسبار حرارة":"Temperature probe",
"ثرموستات ميكانيكي":"Mechanical thermostat",
"مضخة طرد مركزي":"Centrifugal pump",
"مضخة تروس":"Gear pump",
"مضخة مكبسية":"Piston pump",
"مضخة غشائية":"Diaphragm pump",
"مضخة تمعجية":"Peristaltic pump",
"بيت مرشح هيدروليكي":"Hydraulic filter housing",
"فاصل زيت":"Oil separator",
"فاصل زيت وهواء":"Oil-air separator",
"غطاء مروحة تبريد":"Cooling fan shroud",
"دافع مضخة":"Pump impeller",
"غلاف حلزوني":"Volute casing",
"ناشر تدفق":"Flow diffuser",
"دوار توربين مائي":"Water turbine rotor",
"مرحلة توربين بخاري":"Steam turbine stage",
"ضاغط توربين غازي":"Gas turbine compressor",
"أنبوب عادم":"Exhaust pipe",
"مجمع سحب":"Intake manifold",
"بوابة خانق":"Throttle body",
"ترس حدافة":"Flywheel ring gear",
"حزام توقيت":"Timing belt",
"سلسلة توقيت":"Timing chain",
"نابض صمام":"Valve spring",
"ذراع هزاز":"Rocker arm",
"قضيب دفع":"Pushrod",
"رافع صمام":"Valve lifter",
"كتلة محرك":"Engine block",
"مرشح زيت محرك":"Engine oil filter",
"مضخة وقود":"Fuel pump",
"قميص تبريد":"Cooling jacket",
"مروحة مشعاع":"Radiator fan",
"صمام حراري":"Thermostatic valve",
"مشتت حراري":"Heat sink",
"يتحرك المكبس دورياً، وإذا وُجدت مضخة ضمن 220 بكسل يتبع سرعتها؛ صمام مغلق على الخط بينهما يوقفه. يدفع منزلقاً أفقياً بطرف قضيبه.":"The piston moves cyclically; if a pump is within 220 pixels it follows its speed, and a closed valve on the line between them stops it. It pushes a horizontal slider with its rod end.",
"اسحب طرف ذراع (rod) فوق مسمار المرفق ليتحرك معه. اربط طرفه الآخر بمركز منزلق للحصول على آلية مرفق-منزلق.":"Drag a rod end onto the crank pin so it moves with it. Link its other end to a slider center to get a slider-crank mechanism.",
"اسحب طرفي الحزام فوق بكرتين/ترسين/محرك ليدورا معاً بنفس الاتجاه.":"Drag the belt ends onto two pulleys/gears/motor so they rotate together in the same direction.",
"اسحب طرفي السلسلة فوق ترسين ليدورا معاً بنفس الاتجاه وبنسبة نصفي القطر.":"Drag the chain ends onto two gears so they rotate together in the same direction at the ratio of their radii.",
"يتحرك أفقياً على سكته. يدفعه مشغل خطي أو مكبس أو كامة، وإذا ربطت ذراعاً بمركزه ومرفق يتحرك به. ثابت الإرجاع 0 = حر.":"Moves horizontally on its rail. It is pushed by a linear actuator, piston or cam, and if you link a rod to its center with a crank it moves with it. Return constant 0 = free.",
"نقطة ثابتة: اسحب طرف ذراع (rod) فوقها ليدور الذراع حولها.":"Fixed point: drag a rod end onto it so the rod rotates around it.",
"يحرّك ترساً مجاوراً بنسبة 1 : عدد أسنانه، ولا يُدار إلا من محرك (ذاتي القفل).":"Drives an adjacent gear at a ratio of 1 : its tooth count, and can only be driven by a motor (self-locking).",
"يتعشق مع ترس مخروطي آخر لنقل الحركة بزاوية 90° (الاتجاه اصطلاحي في الرسم ثنائي الأبعاد).":"Meshes with another bevel gear to transmit motion at 90° (the direction is conventional in the 2D drawing).",
"قرص ثقيل: يتسارع ببطء ولا يتوقف فجأة عند فصل المحرك. السرعة الابتدائية تُدخل من الخاصية rpm.":"Heavy disc: accelerates slowly and does not stop suddenly when the motor is disconnected. Set the initial speed with the rpm property.",
"يحمرّ ويضيء عند ملامسة أي جسم متحرك (كرة، ثقل، منزلق، ذراع...).":"Turns red and lights up when any moving body touches it (ball, weight, slider, rod...).",
"ثقل يسقط بالجاذبية ويقف على الأرض أو العارضة أو الجريدة. ألغِ التثبيت ليسقط.":"A weight that falls under gravity and rests on the ground, a beam or a rack. Unpin it to let it fall.",
"عارضة ثابتة تقف عليها الكرات والعجلات والأثقال.":"A fixed beam that balls, wheels and weights rest on.",
"فكّان يفتحان ويغلقان. انقر عليه لفتحه/إغلاقه يدوياً، أو اتركه يعمل تلقائياً.":"Two jaws that open and close. Tap it to open/close manually, or let it run automatically.",
"ذراع بثلاثة مفاصل تتحرك بسلاسة؛ طرفها يدفع منزلقاً أو يضغط مفتاحاً حدياً.":"A three-joint arm that moves smoothly; its tip pushes a slider or presses a limit switch.",
"يسحب أي كرة أو عجلة أو ثقل فوق سطحه أفقياً بسرعة sv (سالبة = للخلف).":"Drags any ball, wheel or weight on its surface horizontally at speed sv (negative = backward).",
"يحوّل الدوران إلى حركة خطية بطيئة لصامولة تدفع المنزلق، وتعكس اتجاهها عند الحدّين.":"Converts rotation into slow linear motion of a nut that pushes the slider, reversing at both limits.",
"يدير عجلتين (wheel) موضوعتين عند طرفيه. ثبّت إحداهما لترى الأخرى تتسارع. يُدار بتعشيقه مع ترس/محرك.":"Drives two wheels placed at its ends. Pin one to see the other speed up. Drive it by meshing it with a gear/motor.",
"نابض مع أسطوانة تخميد؛ زد التخميد ليقل الاهتزاز. اسحب كرته لتجربته.":"A spring with a damping cylinder; increase damping to reduce vibration. Drag its ball to try it.",
"يدوّر العجلتين الأماميتين عند تدويره (بتعشيق محرك) أو يدوياً من حقل الزاوية.":"Turns the two front wheels when rotated (by meshing a motor) or manually from the angle field.",
"ينقل الحركة بزاوية انحناء deg مع تذبذب في السرعة مثل المفصل الحقيقي.":"Transmits motion at a bend angle deg with speed fluctuation like a real joint.",
"انقر عليه: مغلق ينقل الحركة، مفتوح يقطعها. القيم بينهما = انزلاق.":"Tap it: engaged transmits motion, disengaged cuts it. Values in between = slip.",
"يدور في اتجاه واحد فقط؛ الاتجاه يُعكس بالحقل ori.":"Rotates in one direction only; reverse the direction with the ori field.",
"لسان يمنع الترس القريب منه من الدوران بعكس عقارب الساعة (يُعكس بالحقل ori).":"A pawl that stops the nearby gear from turning counterclockwise (reversed with the ori field).",
"يحوّل دوران الدخل المستمر إلى دوران متقطع (ربع لفة لكل دورة) لما يتعشق به.":"Converts continuous input rotation into intermittent rotation (a quarter turn per revolution) for whatever it meshes with.",
"ينظّم الدوران بنبضات tik-tok؛ السرعة بالحقل spd.":"Regulates rotation with tick-tock pulses; set speed with the spd field.",
"كرتان تتباعدان بزيادة سرعة الدوران (الطرد المركزي).":"Two balls that move apart as rotation speed increases (centrifugal force).",
"تدفع الأجسام القريبة في اتجاه deg؛ تدير أيضاً التوربين والطاحونة أمامها.":"Pushes nearby bodies in the deg direction; also drives a turbine or windmill in front of it.",
"يدور بتدفق مضخة قريبة (ما لم يُغلق صمام بينهما) أو بمروحة، ويدير ما يتعشق به.":"Rotates from the flow of a nearby pump (unless a valve between them is closed) or a fan, and drives whatever it meshes with.",
"تدور بسرعة الرياح (حقل rpm) وبمروحة أمامها، وتدير ما يتعشق بها.":"Rotates with the wind speed (rpm field) and with a fan in front of it, and drives whatever it meshes with.",
"يقرأ زاوية الدوران والسرعة ويعرضهما؛ يمرّر الحركة لما يتعشق به.":"Reads and displays rotation angle and speed; passes motion to whatever it meshes with.",
"يقرأ ضغط المضخات القريبة (يهبط عند إغلاق صمام بينهما). ألغِ الوضع التلقائي لضبطه يدوياً.":"Reads the pressure of nearby pumps (drops when a valve between them is closed). Turn off auto mode to set it manually.",
"يقيس قوة السحب/الدفع بالنيوتن من استطالة نابضه. علّق ثقلاً أو ادفعه بجسم.":"Measures pull/push force in newtons from its spring extension. Hang a weight on it or push it with a body.",
"أسطوانة هيدروليكية: تتحرك عند وجود مضخة قريبة، ويتوقف الشوط عند إغلاق الصمام الموجود على مسار المضخة.":"Hydraulic cylinder: moves when a pump is nearby, and the stroke stops when the valve on the pump line is closed.",
"محرك هيدروليكي: يستمد سرعة دورانه من أقرب مضخة؛ الصمام المغلق يقطع التدفق.":"Hydraulic motor: takes its speed from the nearest pump; a closed valve cuts the flow.",
"عمود نقل حركة: يتعشق مع التروس والعناصر الدوارة القريبة وينقل السرعة الزاوية.":"Transmission shaft: meshes with nearby gears and rotating elements and transfers angular speed.",
"وصلة مرنة بين عمودين متقاربين؛ ضعها بين عناصر الدوران لتوضيح نقطة الربط.":"Flexible coupling between two close shafts; place it between rotating elements to show the connection point.",
"فرامل: انقر زر التفعيل في الخصائص لإبطاء أقرب عنصر دوار مجاور.":"Brake: tap the activate button in the properties to slow the nearest rotating element.",
"قابض: افتح/أغلق نقل الحركة من زر الخصائص؛ عند الفتح ينقطع النقل عبر القابض.":"Clutch: open/close motion transfer from the properties button; when open, transfer through the clutch is cut.",
"ضاغط هواء: يدور عند تعشيقه مع محرك، ويغذي خزان الهواء القريب بضغط متزايد.":"Air compressor: rotates when meshed with a motor and feeds the nearby air tank with increasing pressure.",
"خزان هواء: يخزن ضغط الضاغط القريب ويعرض قيمة الضغط التقريبية.":"Air tank: stores pressure from the nearby compressor and shows the approximate pressure.",
"مروحة: تدور عند نقل الحركة إليها، وتظهر سرعة دورانها في الخصائص.":"Fan: rotates when motion is transferred to it, and shows its speed in the properties.",
"نابض ومخمّد: خصائصه k للصلابة و damp للتخميد؛ يمكن سحب طرفه لاختبار الاستجابة.":"Spring and damper: k sets stiffness and damp sets damping; drag its end to test the response.",
"مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.":"Extra component that can be moved and resized in size and length from the properties panel.",
"قاعدة متحركة؛ استخدم أزرار القيادة في الخصائص أو اختر قالب روبوت كامل.":"Mobile base; use the drive buttons in the properties or pick a complete robot template.",
"مفصل دوراني قابل لتغيير زاويته وحدود حركته.":"Revolute joint with adjustable angle and motion limits.",
"عجلة قيادة للروبوت الأرضي؛ ترتبط حركتها بأوامر القاعدة.":"Drive wheel for a ground robot; its motion follows base commands.",
"حساس مسح محيطي تمثيلي لإظهار مجال الرؤية.":"Illustrative surround scanning sensor showing the field of view.",
"حساس مسافة أمامي تمثيلي.":"Illustrative front distance sensor.",
"كاميرا روبوت تمثيلية مع مجال رؤية.":"Illustrative robot camera with a field of view.",
"حساس اتجاه وتسارع تمثيلي.":"Illustrative orientation and acceleration sensor.",
"مصدر طاقة افتراضي قابل لضبط الجهد والسعة.":"Virtual power source with adjustable voltage and capacity.",
"وحدة تحكم منطقية افتراضية للروبوت.":"Virtual logic control unit for the robot.",
"درايفر للتحكم بسرعة واتجاه المحركات.":"Driver for controlling motor speed and direction.",
"سيرفو لمفاصل الأذرع والروبوتات.":"Servo for arm and robot joints.",
"وصلة/ساق قابلة للتحريك في نماذج الروبوتات متعددة الأرجل.":"Movable link/leg in multi-legged robot models.",
"مجموعة جنزير للروبوتات المجنزرة.":"Track assembly for tracked robots.",
"وصلة هيكلية ضمن الذراع الروبوتية.":"Structural link within the robot arm.",
"وحدة دفع للمسيّرة؛ تمثيل بصري وليس نموذج طيران واقعي.":"Drone thrust unit; a visual representation, not a realistic flight model.",
"حساس تتبع خط تمثيلي لروبوتات المسار.":"Illustrative line-following sensor for path robots.",
"مسمار سداسي الرأس":"Hex head bolt",
"مسمار ألن":"Allen bolt",
"مسمار غاطس":"Countersunk screw",
"مسمار كتف":"Shoulder bolt",
"مسمار حلقي":"Eye bolt",
"صامولة فراشة":"Wing nut",
"صامولة قفل":"Lock nut",
"صامولة تاجية":"Castle nut",
"برشام":"Rivet",
"برشام أعمى":"Blind rivet",
"دبوس توجيه":"Dowel pin",
"دبوس مخروطي":"Taper pin",
"دبوس زنبركي":"Spring pin",
"دبوس شوكة":"Cotter pin",
"صفيحة معايرة":"Shim plate",
"صفيحة مقاومة تآكل":"Wear plate",
"صفيحة تقوية":"Reinforcement plate",
"دعامة تقوية":"Stiffening brace",
"عمود دعم":"Support column",
"عارضة I":"I-beam",
"قطاع ألمنيوم T":"Aluminum T-profile",
"وصلة قطاعات":"Profile connector",
"وصلة زاوية":"Corner connector",
"قاعدة مانعة للاهتزاز":"Anti-vibration pad",
"حامل صدمات":"Bumper mount",
"محمل تماس زاوي":"Angular contact bearing",
"محمل مخروطي":"Tapered bearing",
"محمل بكرات متصالبة":"Crossed roller bearing",
"عربة سكة خطية":"Linear rail carriage",
"كتلة توجيه خطية":"Linear guide block",
"مبيت محمل":"Bearing housing unit",
"مبيت محمل مشطور":"Split bearing housing",
"صامولة قفل محمل":"Bearing lock nut",
"مانع تسرب زيتي":"Oil seal",
"مانع تسرب متاهة":"Labyrinth seal",
"حلقة O":"O-ring",
"حلقة رباعية":"Quad ring",
"حشوة عمود":"Shaft packing",
"حشية شفة":"Flange gasket",
"عمود مجوف":"Hollow shaft",
"عمود متدرج":"Stepped shaft",
"عمود لا مركزي":"Eccentric shaft",
"محور مسنن داخلي":"Internal splined hub",
"جلبة تثبيت مخروطية":"Tapered locking bushing",
"مهايئ عمود":"Shaft adapter",
"قارنة فكّية":"Jaw coupling",
"قارنة شبكية":"Grid coupling",
"قارنة أولدهام":"Oldham coupling",
"قارنة منفاخية":"Bellows coupling",
"قارنة صفائح":"Laminated disc coupling",
"قارنة سلسلة":"Chain coupling",
"قارنة تروس":"Gear coupling",
"قارنة مائعة":"Fluid coupling",
"عمود نقل الحركة":"Drive shaft",
"عمود كردان":"Cardan shaft",
"نصف عمود":"Half shaft",
"أسطوانة فرامل رئيسية":"Brake master cylinder",
"دواسة فرامل":"Brake pedal",
"فرامل يد":"Handbrake",
"شوكة قابض":"Clutch fork",
"غلاف علبة تروس":"Gearbox casing",
"علبة تحويل الحركة":"Transfer case",
"علبة تخفيض":"Reduction gearbox",
"علبة زيادة سرعة":"Speed-increasing gearbox",
"مخفض سيكلويدي":"Cycloidal reducer",
"ناقل توافقي":"Harmonic drive",
"قطاع ترس":"Gear sector",
"مبيت تروس":"Gear housing",
"سلسلة بكرات":"Roller chain",
"سلسلة صفائحية":"Leaf chain",
"سلسلة صامتة":"Silent chain",
"وصلة سلسلة رئيسية":"Chain master link",
"حزام V":"V-belt",
"بكرة توقيت":"Timing pulley",
"بكرة حبل":"Rope sheave",
"بكرة رفع جانبية":"Side lifting pulley",
"بكرة كابل":"Cable pulley",
"كاشط حزام":"Belt scraper",
"أسطوانة ناقل":"Conveyor roller",
"أسطوانة قيادة ناقل":"Conveyor drive roller",
"أسطوانة نهاية ناقل":"Conveyor tail roller",
"ناقل لولبي":"Screw conveyor",
"رافعة دلاء":"Bucket elevator",
"مغذي اهتزازي":"Vibratory feeder",
"مغذي دوار":"Rotary feeder",
"وحدة كرات نقل":"Ball transfer unit",
"مقسم دوار":"Rotary diverter",
"كامة أسطوانية":"Barrel cam",
"كامة وجهية":"Face cam",
"مقعد صمام":"Valve seat",
"دليل صمام":"Valve guide",
"علبة عمود المرفق":"Crankcase",
"أنبوب سحب الزيت":"Oil pickup tube",
"بنز مكبس":"Piston pin",
"محمل ذراع التوصيل":"Connecting rod bearing",
"موازن اهتزاز المحرك":"Engine vibration damper",
"توربين شاحن توربيني":"Turbocharger turbine",
"ضاغط شاحن توربيني":"Turbocharger compressor",
"صمام تنفيس توربو":"Turbo wastegate",
"مبرد هواء الشحن":"Charge air cooler",
"أنبوب عادم مرن":"Flexible exhaust pipe",
"قلب المشعاع":"Radiator core",
"خزان تمدد":"Expansion tank",
"مراكم مكبسي":"Piston accumulator",
"مراكم غشائي":"Diaphragm accumulator",
"كتلة دائرة هيدروليكية":"Hydraulic circuit block",
"وصلة فصل هيدروليكية سريعة":"Hydraulic quick release coupling",
"صمام موازنة حمل":"Counterbalance valve",
"صمام تثبيت حمل":"Load holding valve",
"أسطوانة هيدروليكية تلسكوبية":"Telescopic hydraulic cylinder",
"أسطوانة مزدوجة القضيب":"Double-rod cylinder",
"أسطوانة بلا قضيب":"Rodless cylinder",
"محرك هوائي":"Air motor",
"محرك هوائي بريش":"Vane air motor",
"مولد تفريغ":"Vacuum generator",
"حامل كأس شفط":"Suction cup holder",
"محمل هوائي":"Air bearing",
"محمل هيدروستاتيكي":"Hydrostatic bearing",
"محمل مغناطيسي":"Magnetic bearing",
"محمل وسادات مائلة":"Tilting pad bearing",
"حلقة تشحيم محمل":"Bearing oil ring",
"حلقة تأريض عمود":"Shaft grounding ring",
"مجموعة قفل بلا مفتاح":"Keyless locking assembly",
"قرص تثبيت انكماشي":"Shrink disc",
"صامولة تركيب هيدروليكية":"Hydraulic mounting nut",
"شفة عمياء":"Blind flange",
"شفة عنق لحام":"Weld neck flange",
"شفة فتحة قياس":"Orifice flange",
"شريحة عزل نظارية":"Spectacle blind",
"قارنة أخدودية":"Grooved coupling",
"وصلة فك أنابيب":"Pipe union",
"مشبك إصلاح أنبوب":"Pipe repair clamp",
"حلقة تمدد أنابيب":"Pipe expansion loop",
"علاقة زنبركية":"Spring hanger",
"علاقة حمل ثابت":"Constant load hanger",
"مانع طرق مائي":"Water hammer arrestor",
"جسر حوامل أنابيب":"Pipe support bridge",
"باب آلة":"Machine door",
"غطاء تلسكوبي":"Telescopic cover",
"صينية رايش":"Chip tray",
"فوهة تبريد آلة":"Machine coolant nozzle",
"إسفين تسوية آلة":"Machine leveling wedge",
"مسمار أساس":"Foundation bolt",
"فك ظرف مخرطة":"Lathe chuck jaw",
"ظرف ثلاثي الفكوك":"Three-jaw chuck",
"ظرف رباعي الفكوك":"Four-jaw chuck",
"حامل أداة مخرطة":"Lathe tool holder",
"كم غراب متحرك":"Tailstock quill",
"عمود دوران آلة تفريز":"Milling machine spindle",
"ذراع مبدل أدوات":"Tool changer arm",
"مخزن أدوات CNC":"CNC tool magazine",
"منزلق ذيل حمامة":"Dovetail slide",
"سلسلة حمل كابلات":"Cable carrier chain",
"حلقة انزلاق":"Slip ring",
"محدد نهاية ميكانيكي":"Mechanical end limiter",
"مصد تجاوز الحركة":"Overtravel bumper",
"حافة أمان حساسة":"Sensitive safety edge",
"قاطع زيادة سرعة":"Overspeed breaker",
"مؤقت ميكانيكي":"Mechanical timer",
"مفتاح حدي ببكرة":"Roller limit switch",
"عارضة توزيع رفع":"Lifting spreader beam",
"حمالة سلسلة":"Chain sling",
"شداد لولبي":"Turnbuckle",
"ونش يدوي":"Hand winch",
"رافعة كهربائية":"Electric hoist",
"رافعة ذراع":"Jib crane",
"منصة رفع مقصية":"Scissor lift platform",
"طاولة رفع هيدروليكية":"Hydraulic lift table",
"شوكة رافعة شوكية":"Forklift fork",
"مفصل كوع روبوت":"Robot elbow joint",
"مفصل كتف روبوت":"Robot shoulder joint",
"مفصل رسغ روبوت":"Robot wrist joint",
"مبدل أداة روبوت":"Robot tool changer",
"قابض شفط روبوت":"Robot suction gripper",
"عجلة أومني روبوت":"Robot omni wheel",
"عجلة ميكانوم":"Mecanum wheel",
"عجلات هبوط مسيرة":"Drone landing gear",
"ذراع مسيرة قابل للطي":"Folding drone arm",
"دفة سفينة":"Ship rudder",
"ونش مرساة":"Anchor winch",
"عمود مأخذ قدرة":"Power take-off shaft",
"سكين محراث":"Plow share",
"وحدة توزيع بذور":"Seed metering unit",
"محرك تتبع شمسي":"Solar tracking motor",
"شفرة توربين رياح":"Wind turbine blade",
"فرامل كهرومغناطيسية":"Electromagnetic brake",
"فرامل تيارات دوامية":"Eddy current brake",
"عداد مسافة ميكانيكي":"Mechanical odometer",
"مفتاح عزم":"Torque wrench",
"ساحب محمل":"Bearing puller",
"مكبس عمودي يدوي":"Manual arbor press",
"هيكل مكبس هيدروليكي":"Hydraulic press frame",
"مجموعة قالب":"Die set",
"لولب بثق":"Extrusion screw",
"أسطوانة درفلة":"Rolling mill roll",
"مقوم أسلاك":"Wire straightener",
"منصة تدوير لحام":"Welding turntable",
"عدة تثبيت لحام":"Welding fixture kit",
"كتلة تثبيت معيارية":"Modular clamping block",
"مسبار قياس آلة":"Machine touch probe",
"مسبار طول أداة":"Tool length probe",
"قاطع تسوية":"Face mill",
"قاطع طرفي":"End mill",
"قاطع قلاوظ":"Thread tap",
"مقوم حجر جلخ":"Grinding wheel dresser",
"عجلة منشار شريطي":"Band saw wheel",
"غطاء شفط غبار":"Dust extraction hood",
"فاصل إعصاري":"Cyclone separator",
"ضاغط طرد مركزي":"Centrifugal compressor",
"ضاغط لولبي":"Screw compressor",
"منفاخ روتس":"Roots blower",
"مضخة غاطسة":"Submersible pump",
"خلاط ميكانيكي":"Mechanical mixer",
"ريشة خلاط":"Mixer blade",
"لوح مكبس ترشيح":"Filter press plate",
"غربال اهتزازي":"Vibrating screen",
"قفل هوائي دوار":"Rotary airlock",
"منظف حزام ناقل":"Conveyor belt cleaner",
"ميزان ناقل":"Conveyor scale",
"عجلة صناعية":"Industrial caster",
"بكرة بولي يوريثان":"Polyurethane roller",
"شداد هيدروليكي":"Hydraulic tensioner",
"محدد سرعة ميكانيكي":"Mechanical speed limiter",
"مفتاح حبل طوارئ":"Emergency pull cord switch",
"مسدس شحم":"Grease gun",
"مضخة شحم آلية":"Automatic grease pump",
"حساس حرارة محمل":"Bearing temperature sensor",
"ساعة قياس":"Dial indicator",
"قدمة ورنية":"Vernier caliper",
"ميكرومتر":"Micrometer",
"لوح قياس سطحي":"Surface plate",
"ملزمة آلة":"Machine vise",
"مشبك قدم":"Foot clamp",
"صامولة مجرى T":"T-slot nut",
"دبوس تحديد":"Locating pin",
"دعامة قابلة للضبط":"Adjustable support",
"طاولة لحام":"Welding table",
"منظم غاز":"Gas regulator",
"بكرة خرطوم":"Hose reel",
"موازن أداة":"Tool balancer",
"ذراع دعم مفصلية":"Articulated support arm",
"رجل دعم قابلة للطي":"Folding support leg",
"مفصلة احتكاكية":"Friction hinge",
"غالق باب":"Door closer",
"سكة باب منزلق":"Sliding door rail",
"آلية رفع نافذة":"Window lift mechanism",
"آلية ضبط مقعد":"Seat adjustment mechanism",
"قفل مغناطيسي":"Magnetic lock",
"مقبض مشبك ركبة":"Toggle clamp handle",
"مفتاح أنابيب":"Pipe wrench",
"مضاعف عزم":"Torque multiplier",
"سخان محمل حثي":"Induction bearing heater",
"أداة محاذاة عمود":"Shaft alignment tool",
"أداة محاذاة بكرات":"Pulley alignment tool",
"أساس آلة":"Machine foundation",
"مرساة كيميائية":"Chemical anchor",
"مسمار تسوية":"Leveling bolt",
"منزلق تمدد حراري":"Thermal expansion slide",
"دعم نابضي لأنبوب":"Pipe spring support",
"مهايئ هيدروليكي":"Hydraulic adapter",
"وصلة هواء سريعة":"Quick air coupler",
"قارنة كاملوك":"Camlock coupling",
"صمام ثلاثي الاتجاه":"Three-way valve",
"صمام تناسبي":"Proportional valve",
"أسطوانة هوائية موجهة":"Guided pneumatic cylinder",
"أسطوانة هوائية بلا قضيب":"Rodless pneumatic cylinder",
"مرشح تفريغ":"Vacuum filter",
"محمل عمود انزلاقي":"Plain shaft bearing",
"محمل وسادات دفع":"Thrust pad bearing",
"غلاف تبريد محمل":"Bearing cooling jacket",
"مفتاح قفل عمود":"Shaft lock key",
"جلبة سحب":"Withdrawal sleeve",
"شفة ملولبة":"Threaded flange",
"مخفض قطر أنبوب":"Pipe reducer",
"علاقة أنابيب":"Pipe hanger",
"دعامة زلزالية أنبوب":"Pipe seismic brace",
"درع عزل أنبوب":"Pipe insulation shield",
"مجمع أنابيب":"Pipe manifold",
"رأس توزيع أنابيب":"Pipe distribution header",
"كاشط مجاري آلة":"Machine way wiper",
"حامل أداة سريع التبديل":"Quick-change tool holder",
"صامولة مسمار كروي":"Ball screw nut",
"قاعدة روبوت متنقلة":"Mobile robot base",
"سلسلة طاقة روبوت":"Robot energy chain",
"حامي مروحة مسيرة":"Drone propeller guard",
"دافع نفاث مائي":"Water jet thruster",
"وصلة جر ثلاثية":"Three-point hitch",
"مرش ري دوار":"Rotary irrigation sprinkler",
"مقياس سرعة ميكانيكي":"Mechanical tachometer",
"ساحب هيدروليكي":"Hydraulic puller",
"سن مكبس ثني":"Press brake punch",
"قالب ثني أنابيب":"Pipe bending die",
"شفاط أبخرة لحام":"Welding fume extractor",
"مسدس نفخ هواء":"Air blow gun",
"عوامة ميكانيكية":"Mechanical float",
"مقياس أنبوب بوردون":"Bourdon tube gauge",
"مقياس ارتفاع":"Height gauge",
"كتلة قياس معيارية":"Gauge block",
"رافعة إسناد":"Support jack",
"مشبك ركبة هوائي":"Pneumatic toggle clamp",
"فاصل محمل":"Bearing separator",
"حامل محاذاة ليزر":"Laser alignment mount",
"وصلة تمدد أنبوب":"Pipe expansion joint",
"وصلة دوارة هيدروليكية":"Hydraulic rotary union",
"صمام منطق هوائي":"Pneumatic logic valve",
"محمل هوائي رقائقي":"Air foil bearing",
"جهاز قفل بلا مفتاح":"Keyless locking device",
"مهايئ شفة":"Flange adapter",
"سرج أنبوب":"Pipe saddle",
"غطاء مجرى آلة":"Machine way cover",
"قرص مبدل أدوات":"Tool changer carousel",
"محرك طاولة دوارة":"Rotary table motor",
"وحدة قدرة هيدروليكية":"Hydraulic power unit",
"وحدة قدرة هوائية":"Pneumatic power unit",
"فاصل طرد مركزي":"Centrifugal separator",
"مصرف خزان هواء":"Air tank drain",
"جسم وعاء ضغط":"Pressure vessel body",
"صمام أمان زنبركي":"Spring safety valve",
"قاعدة مضخة":"Pump base",
"حلقة تآكل مضخة":"Pump wear ring",
"مبرد لاحق للضاغط":"Compressor aftercooler",
"مجداف خلط":"Mixing paddle",
"شبكة غربال":"Screen mesh",
"بوابة منزلقة للصومعة":"Silo slide gate",
"سرير امتصاص صدمات ناقل":"Conveyor impact bed",
"حامل بكرات وسيطة":"Idler roller bracket",
"شداد سلسلة آلي":"Automatic chain tensioner",
"منظم زيادة سرعة":"Overspeed governor",
"حبل إيقاف طوارئ":"Emergency stop cord",
"صمام أخذ عينة زيت":"Oil sampling valve",
"مفتاح مستوى ميكانيكي":"Mechanical level switch",
"مقياس فرق ضغط":"Differential pressure gauge",
"ميزان زنبركي":"Spring scale",
"ميكرومتر ارتفاع":"Height micrometer",
"ملزمة دوارة":"Swivel vise",
"دبوس ماسي":"Diamond pin",
"برج تثبيت":"Tombstone fixture",
"مدور لحام":"Welding rotator",
"مانع رجوع اللهب":"Flashback arrestor",
"بكرة موازنة أدوات":"Tool balancer reel",
"مفصلة عزم":"Torque hinge",
"بكرة باب منزلق":"Sliding door roller",
"سكة مقعد":"Seat rail",
"قفل ربع دورة":"Quarter-turn lock",
"مفتاح سلسلة":"Chain wrench",
"سخان محمل":"Bearing heater",
"نابض عزل اهتزاز":"Vibration isolation spring",
"مرساة تمددية":"Expansion anchor",
"كوع هواء":"Air elbow",
"قارنة فصل جاف":"Dry break coupling",
"صمام رباعي الاتجاه":"Four-way valve",
"أسطوانة موجهة":"Guided cylinder",
"خزان تفريغ":"Vacuum tank",
"جلبة محول":"Adapter bushing",
"شفة منزلقة":"Slip-on flange",
"نقطة تصريف أنبوب":"Pipe drain point",
"سن غراب متحرك":"Tailstock center",
"مسطرة قياس خطية":"Linear measuring scale",
"شفة أداة روبوت":"Robot tool flange",
"وصلة توجيه بحرية":"Marine steering joint",
"قرص فتح تربة":"Soil opener disc",
"ريشة اتجاه الرياح":"Wind vane",
"مقياس قوة ميكانيكي":"Mechanical dynamometer",
"هيكل مكبس عمودي":"Vertical press frame",
"قالب سحب أسلاك":"Wire drawing die",
"بكرة مدور لحام":"Welding rotator roller",
"قاعدة تثبيت بالتفريغ":"Vacuum fixture base",
"حساس كسر أداة":"Tool breakage sensor",
"مروحة صناعية":"Industrial fan",
"مضخة لولبية":"Screw pump",
"خلاط ساكن":"Static mixer",
"عجلة دلاء":"Bucket wheel",
"قادوس ناقل":"Conveyor hopper",
"بكرة مطاطية":"Rubber roller",
"بكرة وسيطة زنبركية":"Spring-loaded idler pulley",
"مفتاح ضغط ميكانيكي":"Mechanical pressure switch",
"ميزان حرارة ميكانيكي":"Mechanical temperature gauge",
"مقياس خطوة قلاوظ":"Thread pitch gauge",
"ملزمة معيارية":"Modular vise",
"كتلة V تثبيت":"V-block",
"قابض متوازي روبوت":"Parallel robot gripper",
"زلاجة هبوط مسيرة":"Drone landing skid",
"سن عزاقة":"Tiller tine",
"كؤوس مقياس الرياح":"Anemometer cups",
"مأخذ قدرة ميكانيكي":"Mechanical power take-off",
"مضخة يدوية هيدروليكية":"Hydraulic hand pump",
"مضخة فصوص دوارة":"Rotary lobe pump",
"عمود خلاط ميكانيكي":"Mechanical mixer shaft",
"بيت كيس ترشيح":"Bag filter housing",
"غربال دوار":"Rotary screen",
"حاجز جانبي للناقل":"Conveyor skirt board",
"بكرة ضغط":"Pinch roller",
"قابض كهرومغناطيسي":"Electromagnetic clutch",
"قفل باب ميكانيكي":"Mechanical door lock",
"صمام قياس تشحيم":"Grease metering valve",
"مقياس مستوى عوامة":"Float level gauge",
"مقياس ارتفاع ورني":"Vernier height gauge",
"ملزمة قابلة للضبط":"Adjustable vise",
"محدد موضع قطعة":"Workpiece positioner",
"عربة أسطوانة غاز":"Gas cylinder cart",
"سكة أدوات علوية":"Overhead tool rail",
"مفصلة بيانو":"Piano hinge",
"محرك رافع نافذة":"Window lift motor",
"قفل ضغط":"Compression lock",
"لقمة صدمات":"Impact bit",
"صفيحة تصحيح قدم":"Foot correction plate",
"مرتكز تثبيت أنبوب":"Pipe anchor",
"كوع هيدروليكي":"Hydraulic elbow",
"صمام سيرفو هيدروليكي":"Hydraulic servo valve",
"أسطوانة هوائية صغيرة":"Mini pneumatic cylinder",
"منظم تفريغ":"Vacuum regulator",
"مفصل دوار هيدروليكي":"Hydraulic swivel joint",
"جلبة عبور جدار":"Wall penetration sleeve",
"امتداد قاعدة آلة":"Machine base extension",
"حزمة كابلات روبوت":"Robot cable bundle",
"مفصلة ذراع مسيرة":"Drone arm hinge",
"غطاء مأخذ قدرة":"PTO cover",
"محور توربين رياح":"Wind turbine hub",
"مقياس عزم":"Torque gauge",
"ساحب ترس":"Gear puller",
"قالب كبس":"Press die",
"موسع أنابيب":"Tube expander",
"شعلة لحام روبوتية":"Robotic welding torch",
"محدد عمق ميكانيكي":"Mechanical depth stop",
"مروحة طرد مركزي":"Centrifugal fan",
"مضخة تجويف متقدم":"Progressive cavity pump",
"عمود خلاط":"Mixer shaft",
"خرطوشة ترشيح":"Filter cartridge",
"صمام قفل هوائي دوار":"Rotary airlock valve",
"محراث تحويل ناقل":"Conveyor diverter plow",
"أسطوانة تغذية":"Feed roll",
"ثقل منظم طرد مركزي":"Centrifugal governor weight",
"حامل ستارة ضوئية":"Light curtain mount",
"مشحم آلي":"Automatic lubricator",
"عمود بيان مستوى":"Level indicator column",
"مقياس فنتوري":"Venturi meter",
"مقياس خلوص":"Feeler gauge",
"كتلة درجات":"Step block",
"قاعدة عدة تثبيت":"Fixture kit base",
"بكرة خرطوم غاز":"Gas hose reel",
"ساحب كابل أداة":"Tool cable puller",
"مفصلة قابلة للفك":"Detachable hinge",
"ترس آلية رفع نافذة":"Window regulator gear",
"مزلاج إغلاق تلقائي":"Self-closing latch",
"ذراع فك براغي":"Screw extractor arm",
"أداة تركيب محمل":"Bearing installation tool",
"دعم متغير الحمل لأنبوب":"Variable load pipe support",
"وصلة T هواء":"T air fitting",
"أسطوانة مدمجة":"Compact cylinder",
"قاطع تفريغ":"Vacuum breaker",
"محمل غشاء مائع":"Fluid film bearing",
"حامل بكرات أنبوب":"Pipe roller support",
"مبدل أدوات آلة":"Machine tool changer",
"محور خطي روبوتي":"Robotic linear axis",
"حامل مثبت كاميرا":"Camera mount bracket",
"قضيب جر جرار":"Tractor drawbar",
"صمام ري":"Irrigation valve",
"مكبس ضاغط":"Compactor ram",
"شفرة قص معادن":"Metal shear blade",
"ظرف منصة لحام":"Welding platform chuck",
"ذراع مشبك تثبيت":"Clamp arm",
"حامل مصباح آلة":"Machine lamp bracket",
"مخمّد دوراني":"Rotary damper",
"وصلة قيادة مضخة هيدروليكية":"Hydraulic pump drive coupling",
"وحدة تجهيز هواء":"Air preparation unit",
"علاقة زنبركية لأنبوب":"Pipe spring hanger",
"حذاء دعم أنبوب":"Pipe support shoe",
"حامل علبة تروس":"Gearbox mount",
"حامل تثبيت المحرك":"Engine mounting bracket",
"مضخة زيت علبة تروس":"Gearbox oil pump",
"إصبع قابض روبوت":"Robot gripper finger",
"وحدة عجلة روبوت":"Robot wheel module",
"مروحة سفينة":"Ship propeller",
"قابض مأخذ قدرة جرار":"Tractor PTO clutch",
"حاضنة توربين رياح":"Wind turbine nacelle",
"مكبس هيدروليكي":"Hydraulic ram",
"أسطوانة بثق":"Extrusion cylinder",
"مشبك طاولة لحام":"Welding table clamp",
"موازن أداة هوائي":"Pneumatic tool balancer",
"سكة نافذة منزلقة":"Sliding window rail",
"آلية إمالة مقعد":"Seat tilt mechanism",
"مزلاج تجاوز المركز":"Over-center latch",
"امتداد سقاطة":"Ratchet extension",
"ثقل موازنة دوار":"Rotating balance weight",
"مخمّد أنبوب":"Pipe damper",
"وصلة جدار هيدروليكية":"Hydraulic bulkhead fitting",
"مشغل دوار هوائي":"Pneumatic rotary actuator",
"أسطوانة هوائية مخمدة":"Cushioned pneumatic cylinder",
"حوض زيت محمل":"Bearing oil sump",
"جهاز قفل عمود":"Shaft locking device",
"شفة وصلة حرة":"Companion flange",
"محور ارتكاز أنبوب":"Pipe pivot support",
"كاسر رايش":"Chip breaker",
"نظام دفع ميكانوم روبوت":"Robot mecanum drive system",
"مروحة مسيرة قابلة للطي":"Folding drone propeller",
"أسطوانة زراعية":"Agricultural roller",
"مؤشر حمل ميكانيكي":"Mechanical load indicator",
"نقطة اختبار هيدروليكية":"Hydraulic test point",
"علبة تروس رافعة لولبية":"Screw jack gearbox",
"حامل كابل لحام":"Welding cable holder",
"مانع تسرب عمود بحري":"Marine shaft seal",
"نظام قيادة موزع بذور":"Seed metering drive system",
"صمام يدوي هيدروليكي":"Hydraulic hand valve",
"كاتم هواء":"Air silencer",
"غطاء نهاية محمل":"Bearing end cap",
"صفيحة فتحة معايرة":"Calibrated orifice plate",
"مرشد أنبوب":"Pipe guide",
"منفاخ حماية مجرى آلة":"Machine way protective bellows",
"حامل أداة CNC":"CNC tool holder",
"منصة روبوت متنقلة":"Mobile robot platform",
"ساق هبوط مسيرة":"Drone landing leg",
"قرص محراث مسنن":"Toothed plow disc",
"حزمة قدرة هيدروليكية":"Hydraulic power pack",
"قالب مكبس ثني":"Press brake die",
"حامل شعلة لحام":"Welding torch holder",
"خزان هواء مضغوط":"Compressed air tank",
"صمام عوامة ميكانيكي":"Mechanical float valve",
"مقياس تدفق بفتحة":"Orifice flow meter",
"كتلة توازٍ":"Parallel block",
"منفاخ تمدد أنبوب":"Pipe expansion bellows",
"وصلة دوارة":"Swivel joint",
"حامل محرك مسيرة":"Drone motor mount",
"محمل ضبط ريش توربين":"Turbine blade pitch bearing",
"ميزان زنبركي ميكانيكي":"Mechanical spring scale",
"حامل أسطوانة هيدروليكية":"Hydraulic cylinder mount",
"لوحة تثبيت آلة":"Machine mounting plate",
"ناقل توافقي لمفصل روبوت":"Harmonic drive for robot joint",
"محمل دفع بحري":"Marine thrust bearing",
"عمود قدرة زراعي":"Agricultural PTO shaft",
"⏸ إيقاف الحركة":"⏸ Stop motion",
"▶ تشغيل الحركة":"▶ Run motion",
"⏸ إيقاف الحركة التلقائية":"⏸ Stop automatic motion",
"▶ تشغيل الحركة التلقائية":"▶ Run automatic motion",
"🔄 تلقائي (اضغط لليدوي)":"🔄 Auto (tap for manual)",
"✋ يدوي (اضغط للتلقائي)":"✋ Manual (tap for auto)",
"بطارية":"Battery"
};
  var AR_ANY = /[ء-يٱ-ۓ،؛؟]/;
  var AR_WORD = /[ء-ٟٱ-ۓ]/;
  var EN_ANY = /[A-Za-z]/;
  var EN_WORD = /[A-Za-z0-9_]/;
  var ATTRS = ["title", "placeholder", "aria-label", "aria-description", "alt", "data-tooltip", "data-title"];
  var english = /^en(?:-|$)/i.test((navigator.languages && navigator.languages[0]) || navigator.language || "");
  var index = {}, reverse = {}, reverseIndex = {}, cache = new Map();

  Object.keys(DICT).forEach(function (k) {
    var head = k.slice(0, 2);
    (index["$" + head] || (index["$" + head] = [])).push(k);
    reverse[DICT[k]] = k;
  });
  Object.keys(reverse).forEach(function (k) {
    var head = k.slice(0, 2);
    (reverseIndex["$" + head] || (reverseIndex["$" + head] = [])).push(k);
  });

  // يترجم في الاتجاهين باستخدام القاموس نفسه: العربية إلى الإنجليزية والعكس.
  // لا يغيّر النصوص غير الموجودة في القاموس ولا يلمس الشيفرة أو قيم الحقول.
  function translate(s, force, toEnglish) {
    s = String(s);
    toEnglish = toEnglish === undefined ? english : !!toEnglish;
    var source = toEnglish ? DICT : reverse;
    var targetIndex = toEnglish ? index : reverseIndex;
    var any = toEnglish ? AR_ANY : EN_ANY;
    var word = toEnglish ? AR_WORD : EN_WORD;
    if (!any.test(s)) return s;
    var key = (toEnglish ? "E" : "A") + (force ? "1" : "0") + s;
    if (cache.has(key)) return cache.get(key);
    var found = [], i, j;
    for (i = 0; i < s.length; i++) {
      var lists = [targetIndex["$" + s.substr(i, 2)], targetIndex["$" + s.charAt(i)]];
      for (var l = 0; l < 2; l++) {
        var list = lists[l];
        if (!list || (l === 1 && i === s.length - 1)) continue;
        for (j = 0; j < list.length; j++) {
          var k = list[j], end = i + k.length;
          if (!s.startsWith(k, i)) continue;
          if (word.test(k.charAt(0)) && i > 0 && word.test(s.charAt(i - 1))) continue;
          if (word.test(k.charAt(k.length - 1)) && end < s.length && word.test(s.charAt(end))) continue;
          found.push([i, k]);
        }
      }
    }
    found.sort(function (a, b) { return b[1].length - a[1].length || a[0] - b[0]; });
    var used = new Uint8Array(s.length), picked = [];
    found.forEach(function (f) {
      var from = f[0], to = from + f[1].length;
      for (var p = from; p < to; p++) if (used[p]) return;
      used.fill(1, from, to);
      picked.push(f);
    });
    var result = s;
    if (picked.length || force) {
      picked.sort(function (a, b) { return a[0] - b[0]; });
      var out = "", last = 0;
      picked.forEach(function (f) { out += s.slice(last, f[0]) + source[f[1]]; last = f[0] + f[1].length; });
      result = out + s.slice(last);
      if (toEnglish) result = result.replace(/،/g, ",").replace(/؛/g, ";").replace(/؟/g, "?").replace(/«/g, "“").replace(/»/g, "”");
    }
    if (cache.size > 12000) cache.clear();
    cache.set(key, result);
    return result;
  }

  function doText(node) {
    var rec = node.__zx, current = node.nodeValue;
    var original = rec && current === rec.t ? rec.o : current;
    var translated = translate(original, false, english);
    if (translated !== original) {
      node.__zx = { o: original, t: translated };
      if (current !== translated) node.nodeValue = translated;
    } else {
      node.__zx = null;
      if (current !== original) node.nodeValue = original;
    }
  }

  function doAttr(el, name) {
    var current = el.getAttribute(name);
    if (current === null) return;
    var store = el.__zxa || (el.__zxa = {}), rec = store[name];
    var original = rec && current === rec.t ? rec.o : current;
    var translated = translate(original, false, english);
    if (translated !== original) {
      store[name] = { o: original, t: translated };
      if (current !== translated) el.setAttribute(name, translated);
    } else {
      store[name] = null;
      if (current !== original) el.setAttribute(name, original);
    }
  }

  function walk(node) {
    if (node.nodeType === 3) {
      var p = node.parentNode;
      if (p && /^(SCRIPT|STYLE|TEXTAREA)$/i.test(p.nodeName)) return;
      if (p && p.closest && p.closest("[data-zx-skip]")) return;
      // نحافظ على قيمة الخيار الأصلية حتى لا يتغير منطق البرنامج
      if (english && p && p.nodeName === "OPTION" && !p.hasAttribute("value")) p.setAttribute("value", p.value);
      doText(node);
      return;
    }
    if (node.nodeType !== 1 || /^(SCRIPT|STYLE)$/i.test(node.nodeName) || node.hasAttribute("data-zx-skip")) return;
    ATTRS.forEach(function (a) { doAttr(node, a); });
    for (var c = node.firstChild; c; c = c.nextSibling) walk(c);
  }

  new MutationObserver(function (changes) {
    changes.forEach(function (m) {
      if (m.type === "childList") m.addedNodes.forEach(walk);
      else if (m.type === "characterData") walk(m.target);
      else if (!m.target.hasAttribute("data-zx-skip")) doAttr(m.target, m.attributeName);
    });
  }).observe(document.documentElement, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRS });

  // النصوص المرسومة على الـ canvas ونوافذ التنبيه
  if (window.CanvasRenderingContext2D) {
    ["fillText", "strokeText", "measureText"].forEach(function (fn) {
      var original = CanvasRenderingContext2D.prototype[fn];
      CanvasRenderingContext2D.prototype[fn] = function () {
        if (typeof arguments[0] === "string") arguments[0] = translate(arguments[0], false, english);
        return original.apply(this, arguments);
      };
    });
  }
  ["alert", "confirm", "prompt"].forEach(function (fn) {
    var original = window[fn];
    window[fn] = function () {
      if (typeof arguments[0] === "string") arguments[0] = translate(arguments[0], false, english);
      return original.apply(window, arguments);
    };
  });

  var style = document.createElement("style");
  style.textContent = "header{gap:5px}header h1{min-width:0;overflow:hidden;text-overflow:ellipsis}header input[type=range]{width:52px}#zx-lang{padding:6px 7px}";
  document.head.appendChild(style);

  window.zxTr = function (s) { return translate(String(s), false, english); };
  window.zxUntr = function (s) { return english ? (reverse[s] || s) : (DICT[s] || s); };
  window.zxSvg = function (svg) {
    return svg.replace(/>([^<>]+)</g, function (m, text) { return ">" + translate(text, false, english) + "<"; });
  };
  // في الوضع الإنكليزي نرسل طلب الذكاء الاصطناعي بالإنكليزية مع إبقاء ما كتبه المستخدم كما هو
  window.zxPrompt = function (prompt) {
    if (!english) return prompt;
    var typed = [], text = String(prompt);
    document.querySelectorAll("input[type=text], input:not([type]), textarea").forEach(function (el) {
      var v = el.value.trim();
      if (v.length > 1 && text.indexOf(v) >= 0) { text = text.split(v).join("\u0001" + typed.length + "\u0001"); typed.push(v); }
    });
    text = text.split("\n").map(function (line) { return translate(line, true); }).join("\n");
    text = text.replace(/\u0001(\d+)\u0001/g, function (m, n) { return typed[+n]; });
    return text + "\n\nIMPORTANT: Write all human-readable text in your reply in English.";
  };

  window.zxToggle = function () {
    english = !english;
    var root = document.documentElement;
    root.lang = english ? "en" : "ar";
    root.dir = english ? "ltr" : "rtl";
    walk(root);
    // النصوص الجاهزة داخل خانات الكتابة (النماذج السريعة)
    document.querySelectorAll("input[type=text], input:not([type]), textarea").forEach(function (el) {
      var map = english ? DICT : reverse;
      if (Object.prototype.hasOwnProperty.call(map, el.value)) el.value = map[el.value];
    });
    var button = document.getElementById("zx-lang");
    if (button) button.textContent = english ? "🌐 عربي" : "🌐 EN";
    var toolsButton = document.getElementById("btnToolsToggle");
    var toolsPanel = document.getElementById("mechTools");
    if (toolsButton) {
      var toolsOpen = !!(toolsPanel && toolsPanel.style.display !== "none");
      toolsButton.textContent = english ? (toolsOpen ? "🧰 Tools ▲" : "🧰 Tools ▼") : (toolsOpen ? "🧰 الأدوات ▲" : "🧰 الأدوات ▼");
    }
    try { if (window.Android && window.Android.setArabic) window.Android.setArabic(!english); } catch (e) {}
    window.dispatchEvent(new Event("resize"));
  };

  // قائمة الأدوات تُفتح وتُغلق من زر واحد في الشريط العلوي.
  window.toggleMechTools = function () {
    var panel = document.getElementById("mechTools");
    var button = document.getElementById("btnToolsToggle");
    if (!panel || !button) return;
    var opening = panel.style.display === "none" || getComputedStyle(panel).display === "none";
    panel.style.display = opening ? "flex" : "none";
    button.setAttribute("aria-expanded", opening ? "true" : "false");
    button.textContent = english ? (opening ? "🧰 Tools ▲" : "🧰 Tools ▼") : (opening ? "🧰 الأدوات ▲" : "🧰 الأدوات ▼");
    window.dispatchEvent(new Event("resize"));
  };

  // تطبيق لغة الهاتف تلقائياً عند فتح المختبر، مع إبقاء زر التبديل اليدوي متاحاً.
  if (english) {
    document.documentElement.lang = "en";
    document.documentElement.dir = "ltr";
    walk(document.documentElement);
    var langButton = document.getElementById("zx-lang");
    if (langButton) langButton.textContent = "🌐 عربي";
    var toolsButton = document.getElementById("btnToolsToggle");
    if (toolsButton) toolsButton.textContent = "🧰 Tools ▼";
    try { if (window.Android && window.Android.setArabic) window.Android.setArabic(false); } catch (e) {}
  } else {
    // عند فتح المختبر بالعربية، عرّب أيضاً أي نصوص إنجليزية مصدرها وحدات الورشة.
    document.documentElement.lang = "ar";
    document.documentElement.dir = "rtl";
    walk(document.documentElement);
  }
})();
</script>
<script src="mech_fix.js"></script>
<script src="mech_dynamics.js"></script>
<script src="mech_dyn_bridge.js"></script>
<script src="mech_strength.js"></script>
</body>
</html>
'''

# ==============================================================================
# 2. MechSimulatorActivity.kt
# ==============================================================================
MECH_STYLE_CSS = '''
:root{--bg:#0f172a;--panel:#1e293b;--line:#334155;--text:#e2e8f0;--accent:#38bdf8}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent;-webkit-user-select:none;user-select:none}
html,body{margin:0;width:100%;height:100%;min-height:0}
body{background:var(--bg);color:var(--text);font-family:system-ui,sans-serif;overflow:hidden;display:flex;flex-direction:column;height:100dvh;min-height:0}
header{padding:8px;background:var(--panel);border-bottom:1px solid var(--line);display:flex;gap:8px;align-items:center;flex-shrink:0}
header h1{flex:1;margin:0;font-size:15px;white-space:nowrap}
header label{font-size:12px;display:flex;align-items:center;gap:4px;direction:ltr}
header input[type=range]{width:80px}
button{background:#334155;color:#fff;border:1px solid #475569;border-radius:8px;padding:6px 12px;font-size:13px;cursor:pointer;white-space:nowrap;flex-shrink:0}
button:disabled{opacity:.5}
button.primary{background:#0284c7;border-color:#0ea5e9}
button.danger{background:#7f1d1d;border-color:#991b1b}

/* قائمة الأدوات المنسدلة: تفتح من زر الأدوات وتغلق منه،
   وتبقى محدودة الارتفاع حتى لا تسيطر على مساحة المحاكاة. */
.toolbar-container {
    display: none;
    flex-direction: column;
    flex: 0 1 auto;
    max-height: min(18vh, 150px);
    min-height: 0;
    overflow-y: auto;
    overscroll-behavior: contain;
    border: 1px solid var(--line);
    border-radius: 0 0 10px 10px;
    background: var(--panel);
}
.toolbar {
    padding: 5px;
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
    border-bottom: 1px solid var(--line);
}
.toolbar button { padding: 5px 8px; font-size: 12px; }
.toolbar:nth-child(even) { background: #172337; }
.toolbar:nth-child(odd) { background: #1b2638; }

#stage{flex:1 1 0;min-height:0;min-width:0;position:relative;background:#0b1220;overflow:hidden} /* مساحة الرسم تتمدد دون دفع بقية الواجهة خارج الشاشة */
canvas{position:absolute;inset:0;width:100%;height:100%;touch-action:none}
#out{display:none;position:absolute;left:8px;right:8px;bottom:8px;max-height:45%;overflow:auto;background:rgba(15,23,42,.94);border:1px solid var(--line);border-radius:10px;padding:10px;font-size:13px;line-height:1.6;white-space:pre-wrap;-webkit-user-select:text;user-select:text;z-index:10;}
#props{display:none;position:absolute;left:8px;right:8px;bottom:8px;background:rgba(15,23,42,.96);border:1px solid var(--accent);border-radius:10px;padding:8px 10px;z-index:10;}
#props .ph{display:flex;align-items:center;justify-content:space-between;margin-bottom:6px;font-size:14px}
#pFields{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center}
#pFields label{font-size:12px;display:flex;align-items:center;gap:6px}
#pFields input[type=number]{width:72px;padding:5px;border-radius:6px;border:1px solid #475569;background:#0b1220;color:#fff;-webkit-user-select:text;user-select:text}
#pFields input[type=checkbox]{width:18px;height:18px}

#btnToolsToggle{background:#0f766e;border-color:#14b8a6;padding:6px 9px;font-size:12px}
#mechTools{width:100%;}
#tools2 select{background:#334155;color:#fff;border:1px solid #475569;border-radius:8px;padding:6px;font-size:13px}

#ai{display:flex;gap:6px;padding:8px;background:var(--panel);border-top:1px solid var(--line);flex:0 0 auto;min-height:52px;}
#ai input{flex:1;min-width:0;padding:8px;border-radius:8px;border:1px solid #475569;background:#0b1220;color:#fff;-webkit-user-select:text;user-select:text}
#btnMic.listening{background:#ef4444;border-color:#dc2626;animation:micPulse .9s ease-in-out infinite}
@keyframes micPulse{0%,100%{transform:scale(1)}50%{transform:scale(1.15)}}
/* أزرار الأدوات العائمة: مواضع منفصلة تمنع تراكبها */
#gearOpen{left:10px!important;bottom:12px!important;z-index:45!important}
#mechProOpen{left:10px!important;bottom:68px!important;z-index:45!important}
#zx-dyn{left:10px!important;bottom:124px!important;z-index:45!important}
#mechAdvOpen{left:10px!important;bottom:180px!important;z-index:45!important}
#zx-ch-open{left:10px!important;bottom:236px!important;z-index:45!important}
#zx-str{left:10px!important;bottom:292px!important;z-index:45!important}
/* دوك الأدوات: الأزرار العائمة صارت داخل قائمة الأدوات فلا تغطي الشاشة */
#zxDock{align-items:center}
#zxDockTitle{font-size:11px;color:#94a3b8;flex:1 1 100%}
#zxDock button{position:static!important;left:auto!important;right:auto!important;top:auto!important;bottom:auto!important;z-index:auto!important;visibility:visible!important;margin:0!important;padding:6px 9px!important;font-size:12px!important;border-radius:10px!important;box-shadow:none!important;width:auto}
#zxDock #zx-str-box{position:static!important;left:auto!important;bottom:auto!important;z-index:auto!important;flex:1 1 100%;margin:0!important;visibility:visible!important}
#zx-scope{right:8px!important;bottom:12px!important;z-index:39!important;max-width:42vw;height:auto}
#zx-csv{right:12px!important;bottom:212px!important;z-index:39!important}
@media(max-height:650px){.toolbar-container{max-height:16vh}#gearOpen,#mechProOpen,#zx-dyn,#mechAdvOpen,#zx-ch-open,#zx-str{padding:7px 9px!important;font-size:11px!important}}
@media(max-width:420px){header h1{font-size:13px}header{gap:4px;padding:6px}#ai{padding:6px;gap:4px}}

'''

ROBOT_PARTS_JS = r'''
var TYPES = ["motor", "gear", "pulley", "spring", "ball", "pendulum", "wheel", "rod", "rack", "belt",
             "pump", "piston", "valve", "reservoir", "cam", "crank",
             "actuator", "slider", "worm", "bevel", "flywheel", "anchor", "beam", "weight", "chain",
             "limit_switch", "dc_motor",
             "gripper", "robot_arm", "conveyor", "lead_screw", "differential", "shock_absorber", "steering",
             "universal_joint", "clutch", "ratchet", "geneva", "escapement", "pawl", "flyball_governor",
             "propeller", "turbine", "windmill", "encoder", "pressure_gauge", "dynamometer", "bearing", "bearing_block", "shaft", "coupling", "brake", "disc_brake", "gearbox", "planetary_gear", "chain_sprocket", "idler", "tensioner", "belt_tensioner", "hydraulic_cylinder", "hydraulic_motor", "filter", "oil_cooler", "heat_exchanger", "fan", "radiator", "compressor", "air_tank", "regulator", "lubricator", "flow_meter", "thermometer", "spring_damper", "torsion_spring", "counterweight", "hinge", "linear_rail", "linear_bearing", "shaft_support", "mechanical_seal", "gasket", "filter_screen", "exhaust", "intake", "combustion_chamber", "cam_follower", "eccentric", "vibration_motor", "load_cell", "clamp", "vise", "drill", "saw", "lathe", "gear_sensor", "servo_motor", "stepper_motor", "generator", "alternator", "starter_motor", "solenoid", "electromagnet", "linear_actuator", "ball_screw", "telescopic_rail", "guide_rail", "linear_encoder", "proximity_sensor", "photo_sensor", "temperature_sensor", "flow_control", "check_valve", "relief_valve", "directional_valve", "hydraulic_filter", "hydraulic_accumulator", "hydraulic_manifold", "pneumatic_cylinder", "pneumatic_valve", "vacuum_pump", "silencer", "nozzle", "spray_nozzle", "sprocket", "gear_rack", "helical_gear", "internal_gear", "friction_wheel", "brake_caliper", "disc_coupling", "flexible_coupling", "flywheel_clutch", "oil_pump", "water_pump", "lubrication_unit", "filter_dryer", "pneumatic_regulator", "pressure_switch", "flow_switch", "thermostat", "cooling_coil", "condenser", "evaporator", "combustion_engine", "crankshaft", "camshaft", "connecting_rod", "cylinder_head", "piston_ring", "fuel_injector", "air_filter", "muffler", "exhaust_manifold", "differential_lock", "cv_joint", "torsion_bar", "leaf_spring", "coilover", "rubber_mount", "vibration_isolator", "load_hook", "chain_block", "winch", "hoist", "scissor_lift", "hydraulic_jack", "clamp_cylinder", "robot_wrist", "linear_gripper", "rotary_table", "indexing_table", "turntable_bearing", "workpiece", "tool_holder", "milling_cutter", "grinding_wheel", "drill_chuck", "gear_hob", "welding_torch", "cnc_spindle", "coolant_tank", "chip_conveyor", "machine_guard", "safety_interlock", "emergency_stop", "control_panel", "robot_base", "robot_joint", "robot_wheel", "lidar", "ultrasonic", "robot_camera", "imu", "robot_battery", "robot_controller", "motor_driver", "robot_servo", "robot_leg", "robot_track", "arm_link", "drone_rotor", "line_sensor", "frame", "base_plate", "mounting_bracket", "angle_bracket", "flange", "spacer", "washer", "bolt", "nut", "stud", "threaded_rod", "keyway", "shaft_key", "circlip", "retaining_ring", "bushing", "sleeve_bearing", "thrust_bearing", "pillow_block", "shaft_collar", "splined_shaft", "flexible_shaft", "chain_guide", "belt_guide", "belt_guard", "gear_guard", "shaft_guard", "mechanical_stop", "buffer_stop", "torsion_hinge", "gas_spring", "extension_spring", "compression_spring", "disc_spring", "wave_spring", "rubber_bumper", "vibration_mount", "leveling_foot", "caster_wheel", "track_roller", "idler_roller", "guide_roller", "linear_stop", "drawer_slide", "telescopic_shaft", "universal_bellows", "bellows", "pipe_elbow", "pipe_tee", "pipe_union", "hose", "quick_coupler", "pipe_clamp", "sight_glass", "oil_sump", "grease_nipple", "lubrication_line", "mechanical_counter", "torque_limiter", "overrunning_clutch", "centrifugal_clutch", "brake_drum", "brake_shoe", "brake_band", "flyweight", "balance_weight", "vibration_damper", "torsional_damper", "pendulum_governor", "ratchet_wheel", "index_pin", "detent", "toggle_clamp", "quick_release_pin", "linear_actuator_mount", "hydraulic_hose", "pneumatic_hose", "hydraulic_reservoir", "pneumatic_filter", "pneumatic_lubricator", "air_dryer", "vacuum_ejector", "hydraulic_orbit_motor", "flow_divider", "pressure_reducing_valve", "sequence_valve", "shuttle_valve", "needle_valve", "butterfly_valve", "ball_valve", "gate_valve", "pneumatic_gripper", "rotary_actuator", "linear_slide", "cross_slide", "machine_table", "machine_column", "machine_bed", "tailstock", "chuck", "collet", "vise_jaw", "angle_plate", "fixture_plate", "drill_press", "bandsaw", "grinder", "milling_table", "cnc_axis", "linear_motor", "rotary_encoder", "limit_bumper", "safety_cover", "guard_door", "interlock_switch", "mechanical_fuse", "shear_pin", "lifting_eye", "shackle", "pulley_block", "cable_drum", "wire_rope", "cable_tensioner", "screw_jack", "worm_jack", "chain_tensioner", "track_link", "track_sprocket", "rubber_track", "wheel_hub", "axle", "stub_axle", "kingpin", "tie_rod", "steering_rack", "steering_pinion", "suspension_arm", "control_arm", "ball_joint", "rod_end_bearing", "rubber_bush", "stabilizer_bar", "suspension_spring", "damper_mount", "engine_mount", "gear_selector", "shift_fork", "synchromesh", "planet_carrier", "sun_gear", "ring_gear", "planet_gear", "bevel_pinion", "crown_gear", "hypoid_gear", "spur_gear", "double_helical_gear", "gear_train", "gear_pinion", "friction_disc", "clutch_plate", "pressure_plate", "release_bearing", "one_way_bearing", "needle_bearing", "roller_bearing", "spherical_bearing", "bearing_seal", "shaft_encoder", "torque_sensor", "force_sensor", "vibration_sensor", "rpm_sensor", "pressure_transducer", "flow_sensor", "oil_level_sensor", "temperature_probe", "mechanical_thermostat", "centrifugal_pump", "gear_pump", "piston_pump", "diaphragm_pump", "peristaltic_pump", "hydraulic_filter_housing", "oil_separator", "air_oil_separator", "cooling_fan_shroud", "impeller", "volute_casing", "diffuser", "water_turbine_runner", "steam_turbine_stage", "gas_turbine_compressor", "exhaust_pipe", "intake_manifold", "throttle_body", "flywheel_ring_gear", "timing_belt", "timing_chain", "valve_spring", "rocker_arm", "pushrod", "tappet", "engine_block", "oil_filter", "fuel_pump", "water_jacket", "radiator_fan", "thermostatic_valve", "heat_sink", "hex_bolt", "socket_head_bolt", "countersunk_screw", "set_screw", "shoulder_bolt", "eye_bolt", "wing_nut", "lock_nut", "castle_nut", "rivet", "blind_rivet", "dowel_pin", "taper_pin", "roll_pin", "clevis_pin", "shim_plate", "wear_plate", "gusset_plate", "stiffener", "support_column", "i_beam", "t_slot_extrusion", "profile_connector", "corner_connector", "anti_vibration_mount", "shock_mount", "angular_contact_bearing", "tapered_roller_bearing", "crossed_roller_bearing", "linear_guide_carriage", "linear_guide_block", "bearing_housing", "split_bearing_housing", "bearing_locknut", "oil_seal", "labyrinth_seal", "o_ring", "quad_ring", "packing_gland", "flange_gasket", "hollow_shaft", "stepped_shaft", "eccentric_shaft", "splined_hub", "taper_lock_bush", "shaft_adapter", "jaw_coupling", "grid_coupling", "oldham_coupling", "bellows_coupling", "disc_pack_coupling", "chain_coupling", "gear_coupling", "fluid_coupling", "drive_shaft", "propeller_shaft", "half_shaft", "brake_disc", "brake_master_cylinder", "brake_pedal", "parking_brake", "clutch_fork", "gearbox_housing", "transfer_case", "reduction_gearbox", "speed_increaser", "cycloidal_reducer", "harmonic_drive", "idler_gear", "gear_segment", "gear_housing", "roller_chain", "leaf_chain", "silent_chain", "chain_master_link", "v_belt", "timing_pulley", "rope_pulley", "snatch_block", "cable_sheave", "belt_scraper", "conveyor_roller", "conveyor_drive_drum", "conveyor_tail_drum", "screw_conveyor", "bucket_elevator", "vibratory_feeder", "rotary_feeder", "ball_transfer_unit", "rotary_indexer", "barrel_cam", "face_cam", "valve_seat", "valve_guide", "engine_crankcase", "oil_pickup_tube", "piston_pin", "connecting_rod_bearing", "harmonic_balancer", "turbocharger_turbine", "turbocharger_compressor", "wastegate", "intercooler", "exhaust_flex_pipe", "radiator_core", "expansion_tank", "hydraulic_piston_accumulator", "bladder_accumulator", "hydraulic_circuit_block", "hydraulic_quick_disconnect", "counterbalance_valve", "load_holding_valve", "telescopic_hydraulic_cylinder", "double_rod_cylinder", "rodless_cylinder", "air_motor", "vane_air_motor", "vacuum_generator", "vacuum_cup_mount", "air_bearing", "hydrostatic_bearing", "magnetic_bearing", "tilting_pad_bearing", "bearing_oil_ring", "shaft_grounding_ring", "keyless_locking_assembly", "shrink_disc", "hydraulic_mounting_nut", "blind_flange", "weld_neck_flange", "orifice_flange", "spectacle_blind", "grooved_coupling", "pipe_dismantling_joint", "pipe_repair_clamp", "expansion_loop", "spring_hanger", "constant_load_hanger", "water_hammer_arrestor", "pipe_rack", "machine_door", "telescopic_guard", "chip_tray", "coolant_nozzle", "machine_leveling_wedge", "foundation_bolt", "lathe_chuck_jaw", "three_jaw_chuck", "four_jaw_chuck", "tool_post", "tailstock_quill", "milling_spindle", "tool_changer_arm", "tool_magazine", "dovetail_slide", "cable_carrier", "slip_ring", "mechanical_limit_stop", "overtravel_stop", "safety_edge", "overspeed_trip", "mechanical_timer", "roller_limit_switch", "lifting_spreader", "chain_sling", "turnbuckle", "hand_winch", "electric_hoist", "lever_hoist", "scissor_platform", "hydraulic_lift_table", "forklift_fork", "robot_elbow_joint", "robot_shoulder_joint", "robot_wrist_joint", "robot_tool_changer", "robot_vacuum_gripper", "robot_omni_wheel", "robot_mecanum_wheel", "drone_landing_gear", "drone_foldable_arm", "marine_rudder", "anchor_windlass", "pto_shaft", "plow_share", "seed_drill_meter", "solar_tracker_drive", "wind_turbine_blade", "electromagnetic_brake", "eddy_current_brake", "mechanical_odometer", "torque_wrench", "bearing_puller", "arbor_press", "hydraulic_press_frame", "die_set", "extruder_screw", "rolling_mill_roll", "wire_straightener", "welding_positioner", "welding_fixture", "modular_fixture_block", "machine_probe", "tool_length_probe", "face_mill", "end_mill", "thread_mill", "grinding_dresser", "bandsaw_wheel", "dust_extraction_hood", "cyclone_separator", "centrifugal_compressor", "screw_compressor", "roots_blower", "submersible_pump", "mechanical_agitator", "agitator_impeller", "filter_press_plate", "vibrating_screen", "rotary_airlock", "conveyor_belt_cleaner", "conveyor_scale", "industrial_wheel", "polyurethane_roller", "hydraulic_tensioner", "pneumatic_clutch", "mechanical_speed_limiter", "safety_rope_pull_switch", "grease_gun", "automatic_grease_pump", "bearing_temperature_sensor", "dial_indicator", "vernier_caliper", "micrometer", "surface_plate", "machine_vise", "toe_clamp", "t_slot_nut", "locating_pin", "adjustable_support", "welding_table", "gas_regulator", "hose_reel", "tool_balancer", "articulated_support_arm", "folding_support_leg", "friction_hinge", "door_closer", "sliding_door_track", "window_regulator", "seat_adjuster", "magnetic_catch", "toggle_clamp_handle", "pipe_wrench", "torque_multiplier", "induction_bearing_heater", "shaft_alignment_tool", "pulley_alignment_tool", "machine_foundation", "chemical_anchor", "leveling_screw", "thermal_expansion_slide", "pipe_spring_support", "hydraulic_adapter", "pneumatic_push_in_fitting", "camlock_coupling", "three_way_valve", "proportional_valve", "pneumatic_guided_cylinder", "pneumatic_rodless_cylinder", "vacuum_filter", "journal_bearing", "thrust_pad_bearing", "bearing_cooling_jacket", "shaft_locking_key", "withdrawal_sleeve", "threaded_flange", "pipe_reducer", "pipe_hanger", "pipe_seismic_brace", "pipe_insulation_shield", "pipe_manifold", "pipe_header", "machine_scraper", "quick_change_toolpost", "ballscrew_nut", "robot_mobile_base", "robot_energy_chain", "drone_propeller_guard", "waterjet_impeller", "tractor_three_point_hitch", "irrigation_sprinkler", "mechanical_tachometer", "hydraulic_pullers", "press_brake_punch", "tube_bender_die", "weld_fume_extractor", "air_blow_gun", "mechanical_float", "bourdon_tube_gauge", "height_gauge", "gauge_block", "support_jack", "pneumatic_toggle_clamp", "bearing_separator", "laser_alignment_bracket", "pipe_expansion_joint", "hydraulic_rotary_union", "pneumatic_logic_valve", "foil_air_bearing", "keyless_locking_device", "flange_adapter", "pipe_saddle", "machine_way_cover", "tool_changer_carousel", "rotary_table_drive", "hydraulic_power_unit", "pneumatic_power_unit", "centrifugal_separator", "air_receiver_drain", "pressure_vessel_shell", "spring_safety_valve", "pump_baseplate", "pump_wear_ring", "compressor_aftercooler", "mixing_paddle", "screen_mesh", "silo_slide_gate", "conveyor_impact_bed", "idler_stand", "automatic_chain_tensioner", "overspeed_governor", "emergency_pull_cord", "oil_sampling_valve", "mechanical_level_switch", "differential_pressure_gauge", "spring_scale", "height_micrometer", "rotary_vise", "diamond_pin", "fixture_tower", "welding_rotator", "flashback_arrestor", "balancer_reel", "torque_hinge", "sliding_door_roller", "seat_rail", "quarter_turn_latch", "chain_wrench", "bearing_heater", "vibration_isolator_spring", "expansion_anchor", "pneumatic_elbow_fitting", "dry_break_coupling", "four_way_valve", "guided_cylinder", "vacuum_reservoir", "adapter_sleeve", "slip_on_flange", "pipe_drain_point", "tailstock_center", "linear_scale", "robot_tool_flange", "marine_steering_linkage", "agricultural_coulter", "wind_vane", "mechanical_force_gauge", "arbor_press_frame", "wire_drawing_die", "welding_rotator_roller", "vacuum_workholding", "tool_break_sensor", "industrial_fan", "screw_pump", "static_mixer", "bucket_wheel", "conveyor_hopper", "rubber_roller", "spring_loaded_idler", "mechanical_pressure_switch", "mechanical_thermometer", "thread_pitch_gauge", "modular_vise", "workholding_v_block", "robot_parallel_gripper", "drone_landing_skid", "agricultural_tine", "anemometer_cup", "mechanical_power_takeoff", "hydraulic_hand_pump", "rotary_lobe_pump", "mechanical_agitator_shaft", "filter_bag_housing", "rotary_screen", "conveyor_skirt", "nip_roller", "electromagnetic_clutch", "mechanical_door_interlock", "lubrication_metering_valve", "float_level_gauge", "vernier_height_gauge", "adjustable_vise", "fixture_locator", "gas_cylinder_cart", "overhead_tool_rail", "piano_hinge", "window_lifter_motor", "compression_latch", "impact_socket", "soft_foot_shim", "pipe_anchor_support", "hydraulic_elbow", "servo_hydraulic_valve", "pneumatic_mini_cylinder", "vacuum_regulator", "hydraulic_swivel", "pipe_wall_sleeve", "machine_bed_extension", "robot_cable_harness", "drone_arm_hinge", "pto_guard", "wind_turbine_hub", "torque_meter", "gear_puller", "stamping_die", "tube_expander", "robot_welding_torch", "mechanical_depth_stop", "centrifugal_fan", "progressive_cavity_pump", "agitator_shaft", "filter_cartridge", "rotary_airlock_valve", "conveyor_plow", "feed_roll", "centrifugal_governor_weight", "safety_light_curtain_mount", "automatic_lubricator", "sight_level_column", "venturi_meter", "feeler_gauge", "step_block", "fixture_base", "gas_hose_reel", "tool_cable_retractor", "lift_off_hinge", "window_regulator_gear", "slam_latch", "breaker_bar", "bearing_mounting_tool", "pipe_variable_support", "pneumatic_tee_fitting", "compact_cylinder", "vacuum_breaker", "fluid_film_bearing", "pipe_roller_support", "machine_tool_changer", "robot_linear_axis", "drone_gimbal_mount", "tractor_drawbar", "irrigation_valve", "press_ram", "metal_shear_blade", "welding_positioner_chuck", "fixture_clamp_arm", "machine_work_light_mount", "rotary_damper", "hydraulic_pump_drive", "pneumatic_air_prep", "pipe_spring_hanger", "pipe_support_shoe", "gearbox_mount", "engine_mount_bracket", "gearbox_oil_pump", "robot_gripper_finger", "robot_wheel_module", "marine_propeller", "tractor_pto_clutch", "wind_turbine_nacelle", "hydraulic_press_ram", "extruder_barrel", "welding_table_clamp", "pneumatic_tool_balancer", "sliding_window_track", "seat_recliner", "overcenter_latch", "ratchet_extension", "rotor_balance_weight", "pipe_snubber", "hydraulic_bulkhead_fitting", "pneumatic_rotary_actuator", "pneumatic_cushion_cylinder", "bearing_oil_bath", "shaft_locking_device", "lap_joint_flange", "pipe_trunnion", "machine_chip_breaker", "robot_mecanum_drive", "drone_foldable_propeller", "agricultural_roller", "mechanical_load_indicator", "hydraulic_test_point", "screw_jack_gearbox", "welding_cable_hanger", "marine_shaft_seal", "seed_meter_drive", "hydraulic_hand_valve", "pneumatic_muffler", "bearing_end_cover", "orifice_plate", "pipe_guide_support", "machine_way_bellows", "cnc_tool_pot", "robot_mobile_platform", "drone_landing_leg", "agricultural_disc_harrow", "hydraulic_power_pack", "press_brake_die", "welding_torch_holder", "air_receiver", "mechanical_float_valve", "flow_orifice_meter", "parallel_block", "pipe_expansion_bellows", "rotary_union", "drone_motor_mount", "wind_turbine_pitch_bearing", "mechanical_spring_scale", "hydraulic_cylinder_mount", "machine_fixture_plate", "robot_joint_harmonic_drive", "marine_thrust_bearing", "agricultural_pto_shaft"];

var NEW_TYPES = ["pump", "piston", "valve", "reservoir", "cam", "crank",
                 "actuator", "slider", "anchor", "beam", "limit_switch",
                 "gripper", "robot_arm", "conveyor", "lead_screw", "shock_absorber", "pawl",
                 "propeller", "pressure_gauge", "dynamometer"];   // عناصر بدون زر تثبيت

var ROT_TYPES = ["motor", "dc_motor", "gear", "pulley", "worm", "bevel", "flywheel", "differential", "steering",
                 "universal_joint", "clutch", "ratchet", "geneva", "escapement", "flyball_governor",
                 "windmill", "turbine", "encoder"];

var LINK_R = 220;              // أقصى مسافة بين المضخة والمكبس ليرتبطا هيدروليكياً

var NAMES = { motor: "محرك", gear: "ترس", pulley: "بكرة", spring: "نابض", ball: "كرة",
              pendulum: "بندول", wheel: "عجلة", rod: "ذراع توصيل", rack: "جريدة مسننة", belt: "حزام",
              pump: "مضخة", piston: "مكبس", valve: "صمام", reservoir: "خزان", cam: "كامة", crank: "عمود مرفق",
              actuator: "مشغل خطي", slider: "منزلق", worm: "ترس دودي", bevel: "ترس مخروطي", flywheel: "حدافة",
              anchor: "مسمار تثبيت", beam: "عارضة", weight: "ثقل", chain: "سلسلة", limit_switch: "مفتاح حدي",
              dc_motor: "محرك DC",
              gripper: "قابض (كلابة)", robot_arm: "ذراع روبوت", conveyor: "سير ناقل", lead_screw: "مسمار حركة",
              differential: "ترس تفاضلي", shock_absorber: "ممتص صدمات", steering: "نظام توجيه",
              universal_joint: "مفصل عام", clutch: "قابض احتكاكي", ratchet: "سقاطة", geneva: "آلية جنيف",
              escapement: "ميزان الساعة", pawl: "لسان سقاطة", flyball_governor: "منظم طرد مركزي",
              propeller: "مروحة", turbine: "توربين", windmill: "طاحونة هوائية", encoder: "مشفّر دوّار",
              pressure_gauge: "مقياس ضغط", dynamometer: "مقياس قوة", bearing: "محمل كروي", bearing_block: "بيت محمل", shaft: "عمود دوران", coupling: "وصلة عمود", brake: "فرامل", disc_brake: "قرص فرامل", gearbox: "علبة تروس", planetary_gear: "ترس كوكبي", chain_sprocket: "عجلة جنزير", idler: "ترس وسيط", tensioner: "شداد حزام", belt_tensioner: "بكرة شداد", hydraulic_cylinder: "أسطوانة هيدروليكية", hydraulic_motor: "محرك هيدروليكي", filter: "مرشح زيت", oil_cooler: "مبرد زيت", heat_exchanger: "مبادل حراري", fan: "مروحة تبريد", radiator: "مشعاع", compressor: "ضاغط هواء", air_tank: "خزان هواء", regulator: "منظم ضغط", lubricator: "مزيت", flow_meter: "مقياس تدفق", thermometer: "مقياس حرارة", spring_damper: "مخمّد نابضي", torsion_spring: "نابض لوي", counterweight: "ثقل موازن", hinge: "مفصلة", linear_rail: "سكة خطية", linear_bearing: "محمل خطي", shaft_support: "دعامة عمود", mechanical_seal: "مانع تسرب", gasket: "حشية", filter_screen: "شبكة ترشيح", exhaust: "مخرج عادم", intake: "مدخل هواء", combustion_chamber: "غرفة احتراق", cam_follower: "تابع كامة", eccentric: "لامركزي", vibration_motor: "محرك اهتزاز", load_cell: "خلية وزن", clamp: "ملزمة تثبيت", vise: "منجلة", drill: "مثقاب", saw: "منشار", lathe: "مخرطة", gear_sensor: "حساس ترس", servo_motor: "محرك سيرفو", stepper_motor: "محرك خطوي", generator: "مولد كهربائي", alternator: "مولد تيار متناوب", starter_motor: "محرك بادئ", solenoid: "ملف لولبي", electromagnet: "مغناطيس كهربائي", linear_actuator: "مشغل خطي كهربائي", ball_screw: "لولب كروي", telescopic_rail: "سكة تلسكوبية", guide_rail: "دليل خطي", linear_encoder: "مشفّر خطي", proximity_sensor: "حساس اقتراب", photo_sensor: "حساس ضوئي", temperature_sensor: "حساس حرارة", flow_control: "منظم تدفق", check_valve: "صمام عدم رجوع", relief_valve: "صمام تنفيس", directional_valve: "صمام اتجاهي", hydraulic_filter: "مرشح هيدروليكي", hydraulic_accumulator: "مراكم هيدروليكي", hydraulic_manifold: "مجمع هيدروليكي", pneumatic_cylinder: "أسطوانة هوائية", pneumatic_valve: "صمام هوائي", vacuum_pump: "مضخة تفريغ", silencer: "كاتم صوت", nozzle: "فوهة", spray_nozzle: "فوهة رش", sprocket: "مسنن سلسلة", gear_rack: "ترس وجريدة", helical_gear: "ترس حلزوني", internal_gear: "ترس داخلي", friction_wheel: "عجلة احتكاك", brake_caliper: "كاليبر فرامل", disc_coupling: "وصلة قرصية", flexible_coupling: "وصلة مرنة", flywheel_clutch: "قابض حدافة", oil_pump: "مضخة زيت", water_pump: "مضخة ماء", lubrication_unit: "وحدة تزييت", filter_dryer: "مجفف ومرشح هواء", pneumatic_regulator: "منظم هواء", pressure_switch: "مفتاح ضغط", flow_switch: "مفتاح تدفق", thermostat: "منظم حرارة", cooling_coil: "ملف تبريد", condenser: "مكثف", evaporator: "مبخر", combustion_engine: "محرك احتراق", crankshaft: "عمود مرفق المحرك", camshaft: "عمود كامات", connecting_rod: "ذراع توصيل", cylinder_head: "رأس أسطوانة", piston_ring: "حلقة مكبس", fuel_injector: "حاقن وقود", air_filter: "مرشح هواء", muffler: "كاتم عادم", exhaust_manifold: "مجمع عادم", differential_lock: "قفل تفاضلي", cv_joint: "مفصل سرعة ثابتة", torsion_bar: "قضيب التواء", leaf_spring: "نابض ورقي", coilover: "ممتص صدمات لولبي", rubber_mount: "قاعدة مطاطية", vibration_isolator: "عازل اهتزاز", load_hook: "خطاف حمولة", chain_block: "رافعة سلسلة", winch: "ونش", hoist: "رافعة", scissor_lift: "رافعة مقصية", hydraulic_jack: "رافعة هيدروليكية", clamp_cylinder: "أسطوانة تثبيت", robot_wrist: "معصم روبوت", linear_gripper: "قابض خطي", rotary_table: "منضدة دوارة", indexing_table: "منضدة تقسيم", turntable_bearing: "محمل منضدة دوارة", workpiece: "قطعة تشغيل", tool_holder: "حامل أداة", milling_cutter: "قاطع تفريز", grinding_wheel: "قرص تجليخ", drill_chuck: "ظرف مثقاب", gear_hob: "قاطع تروس", welding_torch: "شعلة لحام", cnc_spindle: "مغزل CNC", coolant_tank: "خزان سائل تبريد", chip_conveyor: "ناقل رايش", machine_guard: "حاجز آلة", safety_interlock: "قفل أمان", emergency_stop: "إيقاف طوارئ", control_panel: "لوحة تحكم", robot_base: "قاعدة روبوت", robot_joint: "مفصل روبوت", robot_wheel: "عجلة روبوت", lidar: "حساس ليدار", ultrasonic: "حساس فوق صوتي", robot_camera: "كاميرا روبوت", imu: "وحدة قياس الحركة IMU", robot_battery: "بطارية روبوت", robot_controller: "متحكم روبوت", motor_driver: "مشغل محركات", robot_servo: "محرك سيرفو مفصلي", robot_leg: "ساق روبوت", robot_track: "جنزير روبوت", arm_link: "وصلة ذراع", drone_rotor: "مروحة مسيّرة", line_sensor: "حساس تتبع خط", frame: "هيكل ميكانيكي", base_plate: "لوحة قاعدة", mounting_bracket: "حامل تثبيت", angle_bracket: "زاوية تثبيت", flange: "شفة ربط", spacer: "فاصل ميكانيكي", washer: "وردة معدنية", bolt: "مسمار ربط", nut: "صامولة", stud: "قضيب ملولب", threaded_rod: "قضيب قلاوظ", keyway: "مجرى مفتاح", shaft_key: "مفتاح عمود", circlip: "حلقة تثبيت", retaining_ring: "حلقة حجز", bushing: "جلبة", sleeve_bearing: "محمل انزلاقي", thrust_bearing: "محمل دفع", pillow_block: "بيت محمل قائم", shaft_collar: "طوق عمود", splined_shaft: "عمود مسنن طولي", flexible_shaft: "عمود مرن", chain_guide: "دليل سلسلة", belt_guide: "دليل حزام", belt_guard: "غطاء حزام", gear_guard: "غطاء تروس", shaft_guard: "غطاء عمود", mechanical_stop: "محدد حركة", buffer_stop: "مصد نهاية", torsion_hinge: "مفصلة زنبركية", gas_spring: "نابض غازي", extension_spring: "نابض شد", compression_spring: "نابض ضغط", disc_spring: "نابض قرصي", wave_spring: "نابض متموج", rubber_bumper: "مصد مطاطي", vibration_mount: "قاعدة عزل اهتزاز", leveling_foot: "قدم ضبط", caster_wheel: "عجلة دوارة حرة", track_roller: "بكرة مسار", idler_roller: "أسطوانة حرة", guide_roller: "أسطوانة توجيه", linear_stop: "محدد خطي", drawer_slide: "سكة انزلاق", telescopic_shaft: "عمود تلسكوبي", universal_bellows: "غطاء منفاخ", bellows: "منفاخ مرن", pipe_elbow: "كوع أنبوب", pipe_tee: "وصلة أنبوب T", pipe_union: "وصلة فك وتركيب", hose: "خرطوم مرن", quick_coupler: "وصلة سريعة", pipe_clamp: "مشبك أنبوب", sight_glass: "نافذة فحص", oil_sump: "حوض زيت", grease_nipple: "بلف تشحيم", lubrication_line: "خط تزييت", mechanical_counter: "عداد ميكانيكي", torque_limiter: "محدد عزم", overrunning_clutch: "قابض حر", centrifugal_clutch: "قابض طرد مركزي", brake_drum: "طبلة فرامل", brake_shoe: "حذاء فرامل", brake_band: "شريط فرامل", flyweight: "ثقل طرد مركزي", balance_weight: "ثقل موازنة", vibration_damper: "مخمّد اهتزاز", torsional_damper: "مخمّد التواء", pendulum_governor: "منظم بندولي", ratchet_wheel: "عجلة سقاطة", index_pin: "دبوس تقسيم", detent: "قفل تعشيق", toggle_clamp: "مشبك قلاب", quick_release_pin: "دبوس تحرير سريع", linear_actuator_mount: "حامل مشغل خطي", hydraulic_hose: "خرطوم هيدروليكي", pneumatic_hose: "خرطوم هوائي", hydraulic_reservoir: "خزان هيدروليكي", pneumatic_filter: "مرشح هوائي", pneumatic_lubricator: "مزيت هوائي", air_dryer: "مجفف هواء", vacuum_ejector: "قاذف تفريغ", hydraulic_orbit_motor: "محرك مداري هيدروليكي", flow_divider: "مقسم تدفق", pressure_reducing_valve: "صمام تخفيض ضغط", sequence_valve: "صمام تسلسلي", shuttle_valve: "صمام تحويل", needle_valve: "صمام إبرة", butterfly_valve: "صمام فراشة", ball_valve: "صمام كروي", gate_valve: "صمام بوابة", pneumatic_gripper: "قابض هوائي إصبعي", rotary_actuator: "مشغل دوار", linear_slide: "منزلق خطي", cross_slide: "منزلق عرضي", machine_table: "طاولة آلة", machine_column: "عمود آلة", machine_bed: "سرير مخرطة", tailstock: "غراب متحرك", chuck: "ظرف تثبيت", collet: "قميط تثبيت", vise_jaw: "فك منجلة", angle_plate: "لوح زاوية", fixture_plate: "لوح تجهيز", drill_press: "مثقاب عمودي", bandsaw: "منشار شريطي", grinder: "آلة تجليخ", milling_table: "طاولة تفريز", cnc_axis: "محور CNC", linear_motor: "محرك خطي", rotary_encoder: "مشفّر دوار", limit_bumper: "مصد مفتاح حدي", safety_cover: "غطاء حماية", guard_door: "باب حماية", interlock_switch: "مفتاح تعشيق أمان", mechanical_fuse: "وصلة قص أمان", shear_pin: "مسمار قص", lifting_eye: "حلقة رفع", shackle: "قيد رفع", pulley_block: "مجموعة بكرات", cable_drum: "أسطوانة كابل", wire_rope: "حبل سلكي", cable_tensioner: "شداد كابل", screw_jack: "رافعة لولبية", worm_jack: "رافعة دودية", chain_tensioner: "شداد سلسلة", track_link: "وصلة جنزير", track_sprocket: "مسنن جنزير", rubber_track: "جنزير مطاطي", wheel_hub: "صرة عجلة", axle: "محور عجلات", stub_axle: "محور قصير", kingpin: "مسمار محور توجيه", tie_rod: "ذراع توجيه", steering_rack: "جريدة توجيه", steering_pinion: "ترس توجيه", suspension_arm: "ذراع تعليق", control_arm: "ذراع تحكم", ball_joint: "مفصل كروي", rod_end_bearing: "محمل طرف قضيب", rubber_bush: "جلبة مطاطية", stabilizer_bar: "قضيب اتزان", suspension_spring: "نابض تعليق", damper_mount: "حامل ممتص صدمات", engine_mount: "حامل محرك", gear_selector: "ذراع اختيار تروس", shift_fork: "شوكة تعشيق", synchromesh: "مزامن تروس", planet_carrier: "حامل تروس كوكبية", sun_gear: "ترس شمسي", ring_gear: "ترس حلقي", planet_gear: "ترس كوكبي صغير", bevel_pinion: "ترس مخروطي صغير", crown_gear: "ترس تاجي", hypoid_gear: "ترس هايبود", spur_gear: "ترس مستقيم", double_helical_gear: "ترس حلزوني مزدوج", gear_train: "مجموعة تروس", gear_pinion: "ترس قائد صغير", friction_disc: "قرص احتكاك", clutch_plate: "صفيحة قابض", pressure_plate: "صفيحة ضغط", release_bearing: "محمل تحرير قابض", one_way_bearing: "محمل اتجاه واحد", needle_bearing: "محمل إبر", roller_bearing: "محمل أسطواني", spherical_bearing: "محمل كروي ذاتي المحاذاة", bearing_seal: "مانع غبار المحمل", shaft_encoder: "مشفّر عمود", torque_sensor: "حساس عزم", force_sensor: "حساس قوة", vibration_sensor: "حساس اهتزاز", rpm_sensor: "حساس سرعة دوران", pressure_transducer: "مرسل ضغط", flow_sensor: "حساس تدفق", oil_level_sensor: "حساس مستوى زيت", temperature_probe: "مسبار حرارة", mechanical_thermostat: "ثرموستات ميكانيكي", centrifugal_pump: "مضخة طرد مركزي", gear_pump: "مضخة تروس", piston_pump: "مضخة مكبسية", diaphragm_pump: "مضخة غشائية", peristaltic_pump: "مضخة تمعجية", hydraulic_filter_housing: "بيت مرشح هيدروليكي", oil_separator: "فاصل زيت", air_oil_separator: "فاصل زيت وهواء", cooling_fan_shroud: "غطاء مروحة تبريد", impeller: "دافع مضخة", volute_casing: "غلاف حلزوني", diffuser: "ناشر تدفق", water_turbine_runner: "دوار توربين مائي", steam_turbine_stage: "مرحلة توربين بخاري", gas_turbine_compressor: "ضاغط توربين غازي", exhaust_pipe: "أنبوب عادم", intake_manifold: "مجمع سحب", throttle_body: "بوابة خانق", flywheel_ring_gear: "ترس حدافة", timing_belt: "حزام توقيت", timing_chain: "سلسلة توقيت", valve_spring: "نابض صمام", rocker_arm: "ذراع هزاز", pushrod: "قضيب دفع", tappet: "رافع صمام", engine_block: "كتلة محرك", oil_filter: "مرشح زيت محرك", fuel_pump: "مضخة وقود", water_jacket: "قميص تبريد", radiator_fan: "مروحة مشعاع", thermostatic_valve: "صمام حراري", heat_sink: "مشتت حراري" };

var HINTS = {
  piston: "يتحرك المكبس دورياً، وإذا وُجدت مضخة ضمن 220 بكسل يتبع سرعتها؛ صمام مغلق على الخط بينهما يوقفه. يدفع منزلقاً أفقياً بطرف قضيبه.",
  crank: "اسحب طرف ذراع (rod) فوق مسمار المرفق ليتحرك معه. اربط طرفه الآخر بمركز منزلق للحصول على آلية مرفق-منزلق.",
  belt: "اسحب طرفي الحزام فوق بكرتين/ترسين/محرك ليدورا معاً بنفس الاتجاه.",
  chain: "اسحب طرفي السلسلة فوق ترسين ليدورا معاً بنفس الاتجاه وبنسبة نصفي القطر.",
  slider: "يتحرك أفقياً على سكته. يدفعه مشغل خطي أو مكبس أو كامة، وإذا ربطت ذراعاً بمركزه ومرفق يتحرك به. ثابت الإرجاع 0 = حر.",
  anchor: "نقطة ثابتة: اسحب طرف ذراع (rod) فوقها ليدور الذراع حولها.",
  worm: "يحرّك ترساً مجاوراً بنسبة 1 : عدد أسنانه، ولا يُدار إلا من محرك (ذاتي القفل).",
  bevel: "يتعشق مع ترس مخروطي آخر لنقل الحركة بزاوية 90° (الاتجاه اصطلاحي في الرسم ثنائي الأبعاد).",
  flywheel: "قرص ثقيل: يتسارع ببطء ولا يتوقف فجأة عند فصل المحرك. السرعة الابتدائية تُدخل من الخاصية rpm.",
  limit_switch: "يحمرّ ويضيء عند ملامسة أي جسم متحرك (كرة، ثقل، منزلق، ذراع...).",
  weight: "ثقل يسقط بالجاذبية ويقف على الأرض أو العارضة أو الجريدة. ألغِ التثبيت ليسقط.",
  beam: "عارضة ثابتة تقف عليها الكرات والعجلات والأثقال.",
  gripper: "فكّان يفتحان ويغلقان. انقر عليه لفتحه/إغلاقه يدوياً، أو اتركه يعمل تلقائياً.",
  robot_arm: "ذراع بثلاثة مفاصل تتحرك بسلاسة؛ طرفها يدفع منزلقاً أو يضغط مفتاحاً حدياً.",
  conveyor: "يسحب أي كرة أو عجلة أو ثقل فوق سطحه أفقياً بسرعة sv (سالبة = للخلف).",
  lead_screw: "يحوّل الدوران إلى حركة خطية بطيئة لصامولة تدفع المنزلق، وتعكس اتجاهها عند الحدّين.",
  differential: "يدير عجلتين (wheel) موضوعتين عند طرفيه. ثبّت إحداهما لترى الأخرى تتسارع. يُدار بتعشيقه مع ترس/محرك.",
  shock_absorber: "نابض مع أسطوانة تخميد؛ زد التخميد ليقل الاهتزاز. اسحب كرته لتجربته.",
  steering: "يدوّر العجلتين الأماميتين عند تدويره (بتعشيق محرك) أو يدوياً من حقل الزاوية.",
  universal_joint: "ينقل الحركة بزاوية انحناء deg مع تذبذب في السرعة مثل المفصل الحقيقي.",
  ratchet: "يدور في اتجاه واحد فقط؛ الاتجاه يُعكس بالحقل ori.",
  pawl: "لسان يمنع الترس القريب منه من الدوران بعكس عقارب الساعة (يُعكس بالحقل ori).",
  geneva: "يحوّل دوران الدخل المستمر إلى دوران متقطع (ربع لفة لكل دورة) لما يتعشق به.",
  escapement: "ينظّم الدوران بنبضات tik-tok؛ السرعة بالحقل spd.",
  flyball_governor: "كرتان تتباعدان بزيادة سرعة الدوران (الطرد المركزي).",
  propeller: "تدفع الأجسام القريبة في اتجاه deg؛ تدير أيضاً التوربين والطاحونة أمامها.",
  turbine: "يدور بتدفق مضخة قريبة (ما لم يُغلق صمام بينهما) أو بمروحة، ويدير ما يتعشق به.",
  windmill: "تدور بسرعة الرياح (حقل rpm) وبمروحة أمامها، وتدير ما يتعشق بها.",
  encoder: "يقرأ زاوية الدوران والسرعة ويعرضهما؛ يمرّر الحركة لما يتعشق به.",
  pressure_gauge: "يقرأ ضغط المضخات القريبة (يهبط عند إغلاق صمام بينهما). ألغِ الوضع التلقائي لضبطه يدوياً.",
  dynamometer: "يقيس قوة السحب/الدفع بالنيوتن من استطالة نابضه. علّق ثقلاً أو ادفعه بجسم.",
  hydraulic_cylinder: "أسطوانة هيدروليكية: تتحرك عند وجود مضخة قريبة، ويتوقف الشوط عند إغلاق الصمام الموجود على مسار المضخة.",
  hydraulic_motor: "محرك هيدروليكي: يستمد سرعة دورانه من أقرب مضخة؛ الصمام المغلق يقطع التدفق.",
  shaft: "عمود نقل حركة: يتعشق مع التروس والعناصر الدوارة القريبة وينقل السرعة الزاوية.",
  coupling: "وصلة مرنة بين عمودين متقاربين؛ ضعها بين عناصر الدوران لتوضيح نقطة الربط.",
  brake: "فرامل: انقر زر التفعيل في الخصائص لإبطاء أقرب عنصر دوار مجاور.",
  clutch: "قابض: افتح/أغلق نقل الحركة من زر الخصائص؛ عند الفتح ينقطع النقل عبر القابض.",
  compressor: "ضاغط هواء: يدور عند تعشيقه مع محرك، ويغذي خزان الهواء القريب بضغط متزايد.",
  air_tank: "خزان هواء: يخزن ضغط الضاغط القريب ويعرض قيمة الضغط التقريبية.",
  fan: "مروحة: تدور عند نقل الحركة إليها، وتظهر سرعة دورانها في الخصائص.",
  spring_damper: "نابض ومخمّد: خصائصه k للصلابة و damp للتخميد؛ يمكن سحب طرفه لاختبار الاستجابة.",
  servo_motor: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  stepper_motor: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  generator: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  alternator: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  starter_motor: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  solenoid: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  electromagnet: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  linear_actuator: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  ball_screw: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  telescopic_rail: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  guide_rail: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  linear_encoder: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  proximity_sensor: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  photo_sensor: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  temperature_sensor: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  flow_control: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  check_valve: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  relief_valve: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  directional_valve: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  hydraulic_filter: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  hydraulic_accumulator: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  hydraulic_manifold: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  pneumatic_cylinder: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  pneumatic_valve: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  vacuum_pump: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  silencer: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  nozzle: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  spray_nozzle: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  sprocket: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  gear_rack: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  helical_gear: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  internal_gear: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  friction_wheel: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  brake_caliper: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  disc_coupling: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  flexible_coupling: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  flywheel_clutch: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  oil_pump: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  water_pump: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  lubrication_unit: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  filter_dryer: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  pneumatic_regulator: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  pressure_switch: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  flow_switch: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  thermostat: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  cooling_coil: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  condenser: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  evaporator: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  combustion_engine: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  crankshaft: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  camshaft: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  connecting_rod: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  cylinder_head: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  piston_ring: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  fuel_injector: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  air_filter: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  muffler: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  exhaust_manifold: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  differential_lock: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  cv_joint: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  torsion_bar: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  leaf_spring: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  coilover: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  rubber_mount: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  vibration_isolator: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  load_hook: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  chain_block: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  winch: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  hoist: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  scissor_lift: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  hydraulic_jack: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  clamp_cylinder: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  robot_wrist: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  linear_gripper: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  rotary_table: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  indexing_table: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  turntable_bearing: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  workpiece: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  tool_holder: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  milling_cutter: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  grinding_wheel: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  drill_chuck: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  gear_hob: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  welding_torch: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  cnc_spindle: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  coolant_tank: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  chip_conveyor: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  machine_guard: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  safety_interlock: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  emergency_stop: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.",
  control_panel: "مكوّن إضافي قابل للتحريك وتعديل الحجم والطول من لوحة الخصائص.", robot_base: "قاعدة متحركة؛ استخدم أزرار القيادة في الخصائص أو اختر قالب روبوت كامل.", robot_joint: "مفصل دوراني قابل لتغيير زاويته وحدود حركته.", robot_wheel: "عجلة قيادة للروبوت الأرضي؛ ترتبط حركتها بأوامر القاعدة.", lidar: "حساس مسح محيطي تمثيلي لإظهار مجال الرؤية.", ultrasonic: "حساس مسافة أمامي تمثيلي.", robot_camera: "كاميرا روبوت تمثيلية مع مجال رؤية.", imu: "حساس اتجاه وتسارع تمثيلي.", robot_battery: "مصدر طاقة افتراضي قابل لضبط الجهد والسعة.", robot_controller: "وحدة تحكم منطقية افتراضية للروبوت.", motor_driver: "درايفر للتحكم بسرعة واتجاه المحركات.", robot_servo: "سيرفو لمفاصل الأذرع والروبوتات.", robot_leg: "وصلة/ساق قابلة للتحريك في نماذج الروبوتات متعددة الأرجل.", robot_track: "مجموعة جنزير للروبوتات المجنزرة.", arm_link: "وصلة هيكلية ضمن الذراع الروبوتية.", drone_rotor: "وحدة دفع للمسيّرة؛ تمثيل بصري وليس نموذج طيران واقعي.", line_sensor: "حساس تتبع خط تمثيلي لروبوتات المسار.", hex_bolt: "مسمار سداسي الرأس", socket_head_bolt: "مسمار ألن", countersunk_screw: "مسمار غاطس", set_screw: "مسمار تثبيت جانبي", shoulder_bolt: "مسمار كتف", eye_bolt: "مسمار حلقي", wing_nut: "صامولة فراشة", lock_nut: "صامولة قفل", castle_nut: "صامولة تاجية", rivet: "برشام", blind_rivet: "برشام أعمى", dowel_pin: "دبوس توجيه", taper_pin: "دبوس مخروطي", roll_pin: "دبوس زنبركي", clevis_pin: "دبوس شوكة", shim_plate: "صفيحة معايرة", wear_plate: "صفيحة مقاومة تآكل", gusset_plate: "صفيحة تقوية", stiffener: "دعامة تقوية", support_column: "عمود دعم", i_beam: "عارضة I", t_slot_extrusion: "قطاع ألمنيوم T", profile_connector: "وصلة قطاعات", corner_connector: "وصلة زاوية", anti_vibration_mount: "قاعدة مانعة للاهتزاز", shock_mount: "حامل صدمات", angular_contact_bearing: "محمل تماس زاوي", tapered_roller_bearing: "محمل مخروطي", crossed_roller_bearing: "محمل بكرات متصالبة", linear_guide_carriage: "عربة سكة خطية", linear_guide_block: "كتلة توجيه خطية", bearing_housing: "مبيت محمل", split_bearing_housing: "مبيت محمل مشطور", bearing_locknut: "صامولة قفل محمل", oil_seal: "مانع تسرب زيتي", labyrinth_seal: "مانع تسرب متاهة", o_ring: "حلقة O", quad_ring: "حلقة رباعية", packing_gland: "حشوة عمود", flange_gasket: "حشية شفة", hollow_shaft: "عمود مجوف", stepped_shaft: "عمود متدرج", eccentric_shaft: "عمود لا مركزي", splined_hub: "محور مسنن داخلي", taper_lock_bush: "جلبة تثبيت مخروطية", shaft_adapter: "مهايئ عمود", jaw_coupling: "قارنة فكّية", grid_coupling: "قارنة شبكية", oldham_coupling: "قارنة أولدهام", bellows_coupling: "قارنة منفاخية", disc_pack_coupling: "قارنة صفائح", chain_coupling: "قارنة سلسلة", gear_coupling: "قارنة تروس", fluid_coupling: "قارنة مائعة", drive_shaft: "عمود نقل الحركة", propeller_shaft: "عمود كردان", half_shaft: "نصف عمود", brake_disc: "قرص فرامل السيارة", brake_master_cylinder: "أسطوانة فرامل رئيسية", brake_pedal: "دواسة فرامل", parking_brake: "فرامل يد", clutch_fork: "شوكة قابض", gearbox_housing: "غلاف علبة تروس", transfer_case: "علبة تحويل الحركة", reduction_gearbox: "علبة تخفيض", speed_increaser: "علبة زيادة سرعة", cycloidal_reducer: "مخفض سيكلويدي", harmonic_drive: "ناقل توافقي", idler_gear: "ترس وسيط مستقل", gear_segment: "قطاع ترس", gear_housing: "مبيت تروس", roller_chain: "سلسلة بكرات", leaf_chain: "سلسلة صفائحية", silent_chain: "سلسلة صامتة", chain_master_link: "وصلة سلسلة رئيسية", v_belt: "حزام V", timing_pulley: "بكرة توقيت", rope_pulley: "بكرة حبل", snatch_block: "بكرة رفع جانبية", cable_sheave: "بكرة كابل", belt_scraper: "كاشط حزام", conveyor_roller: "أسطوانة ناقل", conveyor_drive_drum: "أسطوانة قيادة ناقل", conveyor_tail_drum: "أسطوانة نهاية ناقل", screw_conveyor: "ناقل لولبي", bucket_elevator: "رافعة دلاء", vibratory_feeder: "مغذي اهتزازي", rotary_feeder: "مغذي دوار", ball_transfer_unit: "وحدة كرات نقل", rotary_indexer: "مقسم دوار", barrel_cam: "كامة أسطوانية", face_cam: "كامة وجهية", valve_seat: "مقعد صمام", valve_guide: "دليل صمام", engine_crankcase: "علبة عمود المرفق", oil_pickup_tube: "أنبوب سحب الزيت", piston_pin: "بنز مكبس", connecting_rod_bearing: "محمل ذراع التوصيل", harmonic_balancer: "موازن اهتزاز المحرك", turbocharger_turbine: "توربين شاحن توربيني", turbocharger_compressor: "ضاغط شاحن توربيني", wastegate: "صمام تنفيس توربو", intercooler: "مبرد هواء الشحن", exhaust_flex_pipe: "أنبوب عادم مرن", radiator_core: "قلب المشعاع", expansion_tank: "خزان تمدد", hydraulic_piston_accumulator: "مراكم مكبسي", bladder_accumulator: "مراكم غشائي", hydraulic_circuit_block: "كتلة دائرة هيدروليكية", hydraulic_quick_disconnect: "وصلة فصل هيدروليكية سريعة", counterbalance_valve: "صمام موازنة حمل", load_holding_valve: "صمام تثبيت حمل", telescopic_hydraulic_cylinder: "أسطوانة هيدروليكية تلسكوبية", double_rod_cylinder: "أسطوانة مزدوجة القضيب", rodless_cylinder: "أسطوانة بلا قضيب", air_motor: "محرك هوائي", vane_air_motor: "محرك هوائي بريش", vacuum_generator: "مولد تفريغ", vacuum_cup_mount: "حامل كأس شفط", air_bearing: "محمل هوائي", hydrostatic_bearing: "محمل هيدروستاتيكي", magnetic_bearing: "محمل مغناطيسي", tilting_pad_bearing: "محمل وسادات مائلة", bearing_oil_ring: "حلقة تشحيم محمل", shaft_grounding_ring: "حلقة تأريض عمود", keyless_locking_assembly: "مجموعة قفل بلا مفتاح", shrink_disc: "قرص تثبيت انكماشي", hydraulic_mounting_nut: "صامولة تركيب هيدروليكية", blind_flange: "شفة عمياء", weld_neck_flange: "شفة عنق لحام", orifice_flange: "شفة فتحة قياس", spectacle_blind: "شريحة عزل نظارية", grooved_coupling: "قارنة أخدودية", pipe_dismantling_joint: "وصلة فك أنابيب", pipe_repair_clamp: "مشبك إصلاح أنبوب", expansion_loop: "حلقة تمدد أنابيب", spring_hanger: "علاقة زنبركية", constant_load_hanger: "علاقة حمل ثابت", water_hammer_arrestor: "مانع طرق مائي", pipe_rack: "جسر حوامل أنابيب", machine_door: "باب آلة", telescopic_guard: "غطاء تلسكوبي", chip_tray: "صينية رايش", coolant_nozzle: "فوهة تبريد آلة", machine_leveling_wedge: "إسفين تسوية آلة", foundation_bolt: "مسمار أساس", lathe_chuck_jaw: "فك ظرف مخرطة", three_jaw_chuck: "ظرف ثلاثي الفكوك", four_jaw_chuck: "ظرف رباعي الفكوك", tool_post: "حامل أداة مخرطة", tailstock_quill: "كم غراب متحرك", milling_spindle: "عمود دوران آلة تفريز", tool_changer_arm: "ذراع مبدل أدوات", tool_magazine: "مخزن أدوات CNC", dovetail_slide: "منزلق ذيل حمامة", cable_carrier: "سلسلة حمل كابلات", slip_ring: "حلقة انزلاق", mechanical_limit_stop: "محدد نهاية ميكانيكي", overtravel_stop: "مصد تجاوز الحركة", safety_edge: "حافة أمان حساسة", overspeed_trip: "قاطع زيادة سرعة", mechanical_timer: "مؤقت ميكانيكي", roller_limit_switch: "مفتاح حدي ببكرة", lifting_spreader: "عارضة توزيع رفع", chain_sling: "حمالة سلسلة", turnbuckle: "شداد لولبي", hand_winch: "ونش يدوي", electric_hoist: "رافعة كهربائية", lever_hoist: "رافعة ذراع", scissor_platform: "منصة رفع مقصية", hydraulic_lift_table: "طاولة رفع هيدروليكية", forklift_fork: "شوكة رافعة شوكية", robot_elbow_joint: "مفصل كوع روبوت", robot_shoulder_joint: "مفصل كتف روبوت", robot_wrist_joint: "مفصل رسغ روبوت", robot_tool_changer: "مبدل أداة روبوت", robot_vacuum_gripper: "قابض شفط روبوت", robot_omni_wheel: "عجلة أومني روبوت", robot_mecanum_wheel: "عجلة ميكانوم", drone_landing_gear: "عجلات هبوط مسيرة", drone_foldable_arm: "ذراع مسيرة قابل للطي", marine_rudder: "دفة سفينة", anchor_windlass: "ونش مرساة", pto_shaft: "عمود مأخذ قدرة", plow_share: "سكين محراث", seed_drill_meter: "وحدة توزيع بذور", solar_tracker_drive: "محرك تتبع شمسي", wind_turbine_blade: "شفرة توربين رياح", electromagnetic_brake: "فرامل كهرومغناطيسية", eddy_current_brake: "فرامل تيارات دوامية", mechanical_odometer: "عداد مسافة ميكانيكي", torque_wrench: "مفتاح عزم", bearing_puller: "ساحب محمل", arbor_press: "مكبس عمودي يدوي", hydraulic_press_frame: "هيكل مكبس هيدروليكي", die_set: "مجموعة قالب", extruder_screw: "لولب بثق", rolling_mill_roll: "أسطوانة درفلة", wire_straightener: "مقوم أسلاك", welding_positioner: "منصة تدوير لحام", welding_fixture: "عدة تثبيت لحام", modular_fixture_block: "كتلة تثبيت معيارية", machine_probe: "مسبار قياس آلة", tool_length_probe: "مسبار طول أداة", face_mill: "قاطع تسوية", end_mill: "قاطع طرفي", thread_mill: "قاطع قلاوظ", grinding_dresser: "مقوم حجر جلخ", bandsaw_wheel: "عجلة منشار شريطي", dust_extraction_hood: "غطاء شفط غبار", cyclone_separator: "فاصل إعصاري", centrifugal_compressor: "ضاغط طرد مركزي", screw_compressor: "ضاغط لولبي", roots_blower: "منفاخ روتس", submersible_pump: "مضخة غاطسة", mechanical_agitator: "خلاط ميكانيكي", agitator_impeller: "ريشة خلاط", filter_press_plate: "لوح مكبس ترشيح", vibrating_screen: "غربال اهتزازي", rotary_airlock: "قفل هوائي دوار", conveyor_belt_cleaner: "منظف حزام ناقل", conveyor_scale: "ميزان ناقل", industrial_wheel: "عجلة صناعية", polyurethane_roller: "بكرة بولي يوريثان", hydraulic_tensioner: "شداد هيدروليكي", pneumatic_clutch: "قابض هوائي", mechanical_speed_limiter: "محدد سرعة ميكانيكي", safety_rope_pull_switch: "مفتاح حبل طوارئ", grease_gun: "مسدس شحم", automatic_grease_pump: "مضخة شحم آلية", bearing_temperature_sensor: "حساس حرارة محمل", dial_indicator: "ساعة قياس", vernier_caliper: "قدمة ورنية", micrometer: "ميكرومتر", surface_plate: "لوح قياس سطحي", machine_vise: "ملزمة آلة", toe_clamp: "مشبك قدم", t_slot_nut: "صامولة مجرى T", locating_pin: "دبوس تحديد", adjustable_support: "دعامة قابلة للضبط", welding_table: "طاولة لحام", gas_regulator: "منظم غاز", hose_reel: "بكرة خرطوم", tool_balancer: "موازن أداة", articulated_support_arm: "ذراع دعم مفصلية", folding_support_leg: "رجل دعم قابلة للطي", friction_hinge: "مفصلة احتكاكية", door_closer: "غالق باب", sliding_door_track: "سكة باب منزلق", window_regulator: "آلية رفع نافذة", seat_adjuster: "آلية ضبط مقعد", magnetic_catch: "قفل مغناطيسي", toggle_clamp_handle: "مقبض مشبك ركبة", pipe_wrench: "مفتاح أنابيب", torque_multiplier: "مضاعف عزم", induction_bearing_heater: "سخان محمل حثي", shaft_alignment_tool: "أداة محاذاة عمود", pulley_alignment_tool: "أداة محاذاة بكرات", machine_foundation: "أساس آلة", chemical_anchor: "مرساة كيميائية", leveling_screw: "مسمار تسوية", thermal_expansion_slide: "منزلق تمدد حراري", pipe_spring_support: "دعم نابضي لأنبوب", hydraulic_adapter: "مهايئ هيدروليكي", pneumatic_push_in_fitting: "وصلة هواء سريعة", camlock_coupling: "قارنة كاملوك", three_way_valve: "صمام ثلاثي الاتجاه", proportional_valve: "صمام تناسبي", pneumatic_guided_cylinder: "أسطوانة هوائية موجهة", pneumatic_rodless_cylinder: "أسطوانة هوائية بلا قضيب", vacuum_filter: "مرشح تفريغ", journal_bearing: "محمل عمود انزلاقي", thrust_pad_bearing: "محمل وسادات دفع", bearing_cooling_jacket: "غلاف تبريد محمل", shaft_locking_key: "مفتاح قفل عمود", withdrawal_sleeve: "جلبة سحب", threaded_flange: "شفة ملولبة", pipe_reducer: "مخفض قطر أنبوب", pipe_hanger: "علاقة أنابيب", pipe_seismic_brace: "دعامة زلزالية أنبوب", pipe_insulation_shield: "درع عزل أنبوب", pipe_manifold: "مجمع أنابيب", pipe_header: "رأس توزيع أنابيب", machine_scraper: "كاشط مجاري آلة", quick_change_toolpost: "حامل أداة سريع التبديل", ballscrew_nut: "صامولة مسمار كروي", robot_mobile_base: "قاعدة روبوت متنقلة", robot_energy_chain: "سلسلة طاقة روبوت", drone_propeller_guard: "حامي مروحة مسيرة", waterjet_impeller: "دافع نفاث مائي", tractor_three_point_hitch: "وصلة جر ثلاثية", irrigation_sprinkler: "مرش ري دوار", mechanical_tachometer: "مقياس سرعة ميكانيكي", hydraulic_pullers: "ساحب هيدروليكي", press_brake_punch: "سن مكبس ثني", tube_bender_die: "قالب ثني أنابيب", weld_fume_extractor: "شفاط أبخرة لحام", air_blow_gun: "مسدس نفخ هواء", mechanical_float: "عوامة ميكانيكية", bourdon_tube_gauge: "مقياس أنبوب بوردون", height_gauge: "مقياس ارتفاع", gauge_block: "كتلة قياس معيارية", support_jack: "رافعة إسناد", pneumatic_toggle_clamp: "مشبك ركبة هوائي", bearing_separator: "فاصل محمل", laser_alignment_bracket: "حامل محاذاة ليزر", pipe_expansion_joint: "وصلة تمدد أنبوب", hydraulic_rotary_union: "وصلة دوارة هيدروليكية", pneumatic_logic_valve: "صمام منطق هوائي", foil_air_bearing: "محمل هوائي رقائقي", keyless_locking_device: "جهاز قفل بلا مفتاح", flange_adapter: "مهايئ شفة", pipe_saddle: "سرج أنبوب", machine_way_cover: "غطاء مجرى آلة", tool_changer_carousel: "قرص مبدل أدوات", rotary_table_drive: "محرك طاولة دوارة", hydraulic_power_unit: "وحدة قدرة هيدروليكية", pneumatic_power_unit: "وحدة قدرة هوائية", centrifugal_separator: "فاصل طرد مركزي", air_receiver_drain: "مصرف خزان هواء", pressure_vessel_shell: "جسم وعاء ضغط", spring_safety_valve: "صمام أمان زنبركي", pump_baseplate: "قاعدة مضخة", pump_wear_ring: "حلقة تآكل مضخة", compressor_aftercooler: "مبرد لاحق للضاغط", mixing_paddle: "مجداف خلط", screen_mesh: "شبكة غربال", silo_slide_gate: "بوابة منزلقة للصومعة", conveyor_impact_bed: "سرير امتصاص صدمات ناقل", idler_stand: "حامل بكرات وسيطة", automatic_chain_tensioner: "شداد سلسلة آلي", overspeed_governor: "منظم زيادة سرعة", emergency_pull_cord: "حبل إيقاف طوارئ", oil_sampling_valve: "صمام أخذ عينة زيت", mechanical_level_switch: "مفتاح مستوى ميكانيكي", differential_pressure_gauge: "مقياس فرق ضغط", spring_scale: "ميزان زنبركي", height_micrometer: "ميكرومتر ارتفاع", rotary_vise: "ملزمة دوارة", diamond_pin: "دبوس ماسي", fixture_tower: "برج تثبيت", welding_rotator: "مدور لحام", flashback_arrestor: "مانع رجوع اللهب", balancer_reel: "بكرة موازنة أدوات", torque_hinge: "مفصلة عزم", sliding_door_roller: "بكرة باب منزلق", seat_rail: "سكة مقعد", quarter_turn_latch: "قفل ربع دورة", chain_wrench: "مفتاح سلسلة", bearing_heater: "سخان محمل", vibration_isolator_spring: "نابض عزل اهتزاز", expansion_anchor: "مرساة تمددية", pneumatic_elbow_fitting: "كوع هواء", dry_break_coupling: "قارنة فصل جاف", four_way_valve: "صمام رباعي الاتجاه", guided_cylinder: "أسطوانة موجهة", vacuum_reservoir: "خزان تفريغ", adapter_sleeve: "جلبة محول", slip_on_flange: "شفة منزلقة", pipe_drain_point: "نقطة تصريف أنبوب", tailstock_center: "سن غراب متحرك", linear_scale: "مسطرة قياس خطية", robot_tool_flange: "شفة أداة روبوت", marine_steering_linkage: "وصلة توجيه بحرية", agricultural_coulter: "قرص فتح تربة", wind_vane: "ريشة اتجاه الرياح", mechanical_force_gauge: "مقياس قوة ميكانيكي", arbor_press_frame: "هيكل مكبس عمودي", wire_drawing_die: "قالب سحب أسلاك", welding_rotator_roller: "بكرة مدور لحام", vacuum_workholding: "قاعدة تثبيت بالتفريغ", tool_break_sensor: "حساس كسر أداة", industrial_fan: "مروحة صناعية", screw_pump: "مضخة لولبية", static_mixer: "خلاط ساكن", bucket_wheel: "عجلة دلاء", conveyor_hopper: "قادوس ناقل", rubber_roller: "بكرة مطاطية", spring_loaded_idler: "بكرة وسيطة زنبركية", mechanical_pressure_switch: "مفتاح ضغط ميكانيكي", mechanical_thermometer: "ميزان حرارة ميكانيكي", thread_pitch_gauge: "مقياس خطوة قلاوظ", modular_vise: "ملزمة معيارية", workholding_v_block: "كتلة V تثبيت", robot_parallel_gripper: "قابض متوازي روبوت", drone_landing_skid: "زلاجة هبوط مسيرة", agricultural_tine: "سن عزاقة", anemometer_cup: "كؤوس مقياس الرياح", mechanical_power_takeoff: "مأخذ قدرة ميكانيكي", hydraulic_hand_pump: "مضخة يدوية هيدروليكية", rotary_lobe_pump: "مضخة فصوص دوارة", mechanical_agitator_shaft: "عمود خلاط ميكانيكي", filter_bag_housing: "بيت كيس ترشيح", rotary_screen: "غربال دوار", conveyor_skirt: "حاجز جانبي للناقل", nip_roller: "بكرة ضغط", electromagnetic_clutch: "قابض كهرومغناطيسي", mechanical_door_interlock: "قفل باب ميكانيكي", lubrication_metering_valve: "صمام قياس تشحيم", float_level_gauge: "مقياس مستوى عوامة", vernier_height_gauge: "مقياس ارتفاع ورني", adjustable_vise: "ملزمة قابلة للضبط", fixture_locator: "محدد موضع قطعة", gas_cylinder_cart: "عربة أسطوانة غاز", overhead_tool_rail: "سكة أدوات علوية", piano_hinge: "مفصلة بيانو", window_lifter_motor: "محرك رافع نافذة", compression_latch: "قفل ضغط", impact_socket: "لقمة صدمات", soft_foot_shim: "صفيحة تصحيح قدم", pipe_anchor_support: "مرتكز تثبيت أنبوب", hydraulic_elbow: "كوع هيدروليكي", servo_hydraulic_valve: "صمام سيرفو هيدروليكي", pneumatic_mini_cylinder: "أسطوانة هوائية صغيرة", vacuum_regulator: "منظم تفريغ", hydraulic_swivel: "مفصل دوار هيدروليكي", pipe_wall_sleeve: "جلبة عبور جدار", machine_bed_extension: "امتداد قاعدة آلة", robot_cable_harness: "حزمة كابلات روبوت", drone_arm_hinge: "مفصلة ذراع مسيرة", pto_guard: "غطاء مأخذ قدرة", wind_turbine_hub: "محور توربين رياح", torque_meter: "مقياس عزم", gear_puller: "ساحب ترس", stamping_die: "قالب كبس", tube_expander: "موسع أنابيب", robot_welding_torch: "شعلة لحام روبوتية", mechanical_depth_stop: "محدد عمق ميكانيكي", centrifugal_fan: "مروحة طرد مركزي", progressive_cavity_pump: "مضخة تجويف متقدم", agitator_shaft: "عمود خلاط", filter_cartridge: "خرطوشة ترشيح", rotary_airlock_valve: "صمام قفل هوائي دوار", conveyor_plow: "محراث تحويل ناقل", feed_roll: "أسطوانة تغذية", centrifugal_governor_weight: "ثقل منظم طرد مركزي", safety_light_curtain_mount: "حامل ستارة ضوئية", automatic_lubricator: "مشحم آلي", sight_level_column: "عمود بيان مستوى", venturi_meter: "مقياس فنتوري", feeler_gauge: "مقياس خلوص", step_block: "كتلة درجات", fixture_base: "قاعدة عدة تثبيت", gas_hose_reel: "بكرة خرطوم غاز", tool_cable_retractor: "ساحب كابل أداة", lift_off_hinge: "مفصلة قابلة للفك", window_regulator_gear: "ترس آلية رفع نافذة", slam_latch: "مزلاج إغلاق تلقائي", breaker_bar: "ذراع فك براغي", bearing_mounting_tool: "أداة تركيب محمل", pipe_variable_support: "دعم متغير الحمل لأنبوب", pneumatic_tee_fitting: "وصلة T هواء", compact_cylinder: "أسطوانة مدمجة", vacuum_breaker: "قاطع تفريغ", fluid_film_bearing: "محمل غشاء مائع", pipe_roller_support: "حامل بكرات أنبوب", machine_tool_changer: "مبدل أدوات آلة", robot_linear_axis: "محور خطي روبوتي", drone_gimbal_mount: "حامل مثبت كاميرا", tractor_drawbar: "قضيب جر جرار", irrigation_valve: "صمام ري", press_ram: "مكبس ضاغط", metal_shear_blade: "شفرة قص معادن", welding_positioner_chuck: "ظرف منصة لحام", fixture_clamp_arm: "ذراع مشبك تثبيت", machine_work_light_mount: "حامل مصباح آلة", rotary_damper: "مخمّد دوراني", hydraulic_pump_drive: "وصلة قيادة مضخة هيدروليكية", pneumatic_air_prep: "وحدة تجهيز هواء", pipe_spring_hanger: "علاقة زنبركية لأنبوب", pipe_support_shoe: "حذاء دعم أنبوب", gearbox_mount: "حامل علبة تروس", engine_mount_bracket: "حامل تثبيت المحرك", gearbox_oil_pump: "مضخة زيت علبة تروس", robot_gripper_finger: "إصبع قابض روبوت", robot_wheel_module: "وحدة عجلة روبوت", marine_propeller: "مروحة سفينة", tractor_pto_clutch: "قابض مأخذ قدرة جرار", wind_turbine_nacelle: "حاضنة توربين رياح", hydraulic_press_ram: "مكبس هيدروليكي", extruder_barrel: "أسطوانة بثق", welding_table_clamp: "مشبك طاولة لحام", pneumatic_tool_balancer: "موازن أداة هوائي", sliding_window_track: "سكة نافذة منزلقة", seat_recliner: "آلية إمالة مقعد", overcenter_latch: "مزلاج تجاوز المركز", ratchet_extension: "امتداد سقاطة", rotor_balance_weight: "ثقل موازنة دوار", pipe_snubber: "مخمّد أنبوب", hydraulic_bulkhead_fitting: "وصلة جدار هيدروليكية", pneumatic_rotary_actuator: "مشغل دوار هوائي", pneumatic_cushion_cylinder: "أسطوانة هوائية مخمدة", bearing_oil_bath: "حوض زيت محمل", shaft_locking_device: "جهاز قفل عمود", lap_joint_flange: "شفة وصلة حرة", pipe_trunnion: "محور ارتكاز أنبوب", machine_chip_breaker: "كاسر رايش", robot_mecanum_drive: "نظام دفع ميكانوم روبوت", drone_foldable_propeller: "مروحة مسيرة قابلة للطي", agricultural_roller: "أسطوانة زراعية", mechanical_load_indicator: "مؤشر حمل ميكانيكي", hydraulic_test_point: "نقطة اختبار هيدروليكية", screw_jack_gearbox: "علبة تروس رافعة لولبية", welding_cable_hanger: "حامل كابل لحام", marine_shaft_seal: "مانع تسرب عمود بحري", seed_meter_drive: "نظام قيادة موزع بذور", hydraulic_hand_valve: "صمام يدوي هيدروليكي", pneumatic_muffler: "كاتم هواء", bearing_end_cover: "غطاء نهاية محمل", orifice_plate: "صفيحة فتحة معايرة", pipe_guide_support: "مرشد أنبوب", machine_way_bellows: "منفاخ حماية مجرى آلة", cnc_tool_pot: "حامل أداة CNC", robot_mobile_platform: "منصة روبوت متنقلة", drone_landing_leg: "ساق هبوط مسيرة", agricultural_disc_harrow: "قرص محراث مسنن", hydraulic_power_pack: "حزمة قدرة هيدروليكية", press_brake_die: "قالب مكبس ثني", welding_torch_holder: "حامل شعلة لحام", air_receiver: "خزان هواء مضغوط", mechanical_float_valve: "صمام عوامة ميكانيكي", flow_orifice_meter: "مقياس تدفق بفتحة", parallel_block: "كتلة توازٍ", pipe_expansion_bellows: "منفاخ تمدد أنبوب", rotary_union: "وصلة دوارة", drone_motor_mount: "حامل محرك مسيرة", wind_turbine_pitch_bearing: "محمل ضبط ريش توربين", mechanical_spring_scale: "ميزان زنبركي ميكانيكي", hydraulic_cylinder_mount: "حامل أسطوانة هيدروليكية", machine_fixture_plate: "لوحة تثبيت آلة", robot_joint_harmonic_drive: "ناقل توافقي لمفصل روبوت", marine_thrust_bearing: "محمل دفع بحري", agricultural_pto_shaft: "عمود قدرة زراعي"
};

// مكونات الكتالوج الموسع: نماذج مرئية قابلة للتحريك وتعديل الأبعاد؛
// لا تُعامل كتحليل إجهاد أو محاكاة تصنيع معتمدة.
var EXTENDED_MECH_TYPES = ["frame", "base_plate", "mounting_bracket", "angle_bracket", "flange", "spacer", "washer", "bolt", "nut", "stud", "threaded_rod", "keyway", "shaft_key", "circlip", "retaining_ring", "bushing", "sleeve_bearing", "thrust_bearing", "pillow_block", "shaft_collar", "splined_shaft", "flexible_shaft", "chain_guide", "belt_guide", "belt_guard", "gear_guard", "shaft_guard", "mechanical_stop", "buffer_stop", "torsion_hinge", "gas_spring", "extension_spring", "compression_spring", "disc_spring", "wave_spring", "rubber_bumper", "vibration_mount", "leveling_foot", "caster_wheel", "track_roller", "idler_roller", "guide_roller", "linear_stop", "drawer_slide", "telescopic_shaft", "universal_bellows", "bellows", "pipe_elbow", "pipe_tee", "pipe_union", "hose", "quick_coupler", "pipe_clamp", "sight_glass", "oil_sump", "grease_nipple", "lubrication_line", "mechanical_counter", "torque_limiter", "overrunning_clutch", "centrifugal_clutch", "brake_drum", "brake_shoe", "brake_band", "flyweight", "balance_weight", "vibration_damper", "torsional_damper", "pendulum_governor", "ratchet_wheel", "index_pin", "detent", "toggle_clamp", "quick_release_pin", "linear_actuator_mount", "hydraulic_hose", "pneumatic_hose", "hydraulic_reservoir", "pneumatic_filter", "pneumatic_lubricator", "air_dryer", "vacuum_ejector", "hydraulic_orbit_motor", "flow_divider", "pressure_reducing_valve", "sequence_valve", "shuttle_valve", "needle_valve", "butterfly_valve", "ball_valve", "gate_valve", "pneumatic_gripper", "rotary_actuator", "linear_slide", "cross_slide", "machine_table", "machine_column", "machine_bed", "tailstock", "chuck", "collet", "vise_jaw", "angle_plate", "fixture_plate", "drill_press", "bandsaw", "grinder", "milling_table", "cnc_axis", "linear_motor", "rotary_encoder", "limit_bumper", "safety_cover", "guard_door", "interlock_switch", "mechanical_fuse", "shear_pin", "lifting_eye", "shackle", "pulley_block", "cable_drum", "wire_rope", "cable_tensioner", "screw_jack", "worm_jack", "chain_tensioner", "track_link", "track_sprocket", "rubber_track", "wheel_hub", "axle", "stub_axle", "kingpin", "tie_rod", "steering_rack", "steering_pinion", "suspension_arm", "control_arm", "ball_joint", "rod_end_bearing", "rubber_bush", "stabilizer_bar", "suspension_spring", "damper_mount", "engine_mount", "gear_selector", "shift_fork", "synchromesh", "planet_carrier", "sun_gear", "ring_gear", "planet_gear", "bevel_pinion", "crown_gear", "hypoid_gear", "spur_gear", "double_helical_gear", "gear_train", "gear_pinion", "friction_disc", "clutch_plate", "pressure_plate", "release_bearing", "one_way_bearing", "needle_bearing", "roller_bearing", "spherical_bearing", "bearing_seal", "shaft_encoder", "torque_sensor", "force_sensor", "vibration_sensor", "rpm_sensor", "pressure_transducer", "flow_sensor", "oil_level_sensor", "temperature_probe", "mechanical_thermostat", "centrifugal_pump", "gear_pump", "piston_pump", "diaphragm_pump", "peristaltic_pump", "hydraulic_filter_housing", "oil_separator", "air_oil_separator", "cooling_fan_shroud", "impeller", "volute_casing", "diffuser", "water_turbine_runner", "steam_turbine_stage", "gas_turbine_compressor", "exhaust_pipe", "intake_manifold", "throttle_body", "flywheel_ring_gear", "timing_belt", "timing_chain", "valve_spring", "rocker_arm", "pushrod", "tappet", "engine_block", "oil_filter", "fuel_pump", "water_jacket", "radiator_fan", "thermostatic_valve", "heat_sink", "hex_bolt", "socket_head_bolt", "countersunk_screw", "set_screw", "shoulder_bolt", "eye_bolt", "wing_nut", "lock_nut", "castle_nut", "rivet", "blind_rivet", "dowel_pin", "taper_pin", "roll_pin", "clevis_pin", "shim_plate", "wear_plate", "gusset_plate", "stiffener", "support_column", "i_beam", "t_slot_extrusion", "profile_connector", "corner_connector", "anti_vibration_mount", "shock_mount", "angular_contact_bearing", "tapered_roller_bearing", "crossed_roller_bearing", "linear_guide_carriage", "linear_guide_block", "bearing_housing", "split_bearing_housing", "bearing_locknut", "oil_seal", "labyrinth_seal", "o_ring", "quad_ring", "packing_gland", "flange_gasket", "hollow_shaft", "stepped_shaft", "eccentric_shaft", "splined_hub", "taper_lock_bush", "shaft_adapter", "jaw_coupling", "grid_coupling", "oldham_coupling", "bellows_coupling", "disc_pack_coupling", "chain_coupling", "gear_coupling", "fluid_coupling", "drive_shaft", "propeller_shaft", "half_shaft", "brake_disc", "brake_master_cylinder", "brake_pedal", "parking_brake", "clutch_fork", "gearbox_housing", "transfer_case", "reduction_gearbox", "speed_increaser", "cycloidal_reducer", "harmonic_drive", "idler_gear", "gear_segment", "gear_housing", "roller_chain", "leaf_chain", "silent_chain", "chain_master_link", "v_belt", "timing_pulley", "rope_pulley", "snatch_block", "cable_sheave", "belt_scraper", "conveyor_roller", "conveyor_drive_drum", "conveyor_tail_drum", "screw_conveyor", "bucket_elevator", "vibratory_feeder", "rotary_feeder", "ball_transfer_unit", "rotary_indexer", "barrel_cam", "face_cam", "valve_seat", "valve_guide", "engine_crankcase", "oil_pickup_tube", "piston_pin", "connecting_rod_bearing", "harmonic_balancer", "turbocharger_turbine", "turbocharger_compressor", "wastegate", "intercooler", "exhaust_flex_pipe", "radiator_core", "expansion_tank", "hydraulic_piston_accumulator", "bladder_accumulator", "hydraulic_circuit_block", "hydraulic_quick_disconnect", "counterbalance_valve", "load_holding_valve", "telescopic_hydraulic_cylinder", "double_rod_cylinder", "rodless_cylinder", "air_motor", "vane_air_motor", "vacuum_generator", "vacuum_cup_mount", "air_bearing", "hydrostatic_bearing", "magnetic_bearing", "tilting_pad_bearing", "bearing_oil_ring", "shaft_grounding_ring", "keyless_locking_assembly", "shrink_disc", "hydraulic_mounting_nut", "blind_flange", "weld_neck_flange", "orifice_flange", "spectacle_blind", "grooved_coupling", "pipe_dismantling_joint", "pipe_repair_clamp", "expansion_loop", "spring_hanger", "constant_load_hanger", "water_hammer_arrestor", "pipe_rack", "machine_door", "telescopic_guard", "chip_tray", "coolant_nozzle", "machine_leveling_wedge", "foundation_bolt", "lathe_chuck_jaw", "three_jaw_chuck", "four_jaw_chuck", "tool_post", "tailstock_quill", "milling_spindle", "tool_changer_arm", "tool_magazine", "dovetail_slide", "cable_carrier", "slip_ring", "mechanical_limit_stop", "overtravel_stop", "safety_edge", "overspeed_trip", "mechanical_timer", "roller_limit_switch", "lifting_spreader", "chain_sling", "turnbuckle", "hand_winch", "electric_hoist", "lever_hoist", "scissor_platform", "hydraulic_lift_table", "forklift_fork", "robot_elbow_joint", "robot_shoulder_joint", "robot_wrist_joint", "robot_tool_changer", "robot_vacuum_gripper", "robot_omni_wheel", "robot_mecanum_wheel", "drone_landing_gear", "drone_foldable_arm", "marine_rudder", "anchor_windlass", "pto_shaft", "plow_share", "seed_drill_meter", "solar_tracker_drive", "wind_turbine_blade", "electromagnetic_brake", "eddy_current_brake", "mechanical_odometer", "torque_wrench", "bearing_puller", "arbor_press", "hydraulic_press_frame", "die_set", "extruder_screw", "rolling_mill_roll", "wire_straightener", "welding_positioner", "welding_fixture", "modular_fixture_block", "machine_probe", "tool_length_probe", "face_mill", "end_mill", "thread_mill", "grinding_dresser", "bandsaw_wheel", "dust_extraction_hood", "cyclone_separator", "centrifugal_compressor", "screw_compressor", "roots_blower", "submersible_pump", "mechanical_agitator", "agitator_impeller", "filter_press_plate", "vibrating_screen", "rotary_airlock", "conveyor_belt_cleaner", "conveyor_scale", "industrial_wheel", "polyurethane_roller", "hydraulic_tensioner", "pneumatic_clutch", "mechanical_speed_limiter", "safety_rope_pull_switch", "grease_gun", "automatic_grease_pump", "bearing_temperature_sensor", "dial_indicator", "vernier_caliper", "micrometer", "surface_plate", "machine_vise", "toe_clamp", "t_slot_nut", "locating_pin", "adjustable_support", "welding_table", "gas_regulator", "hose_reel", "tool_balancer", "articulated_support_arm", "folding_support_leg", "friction_hinge", "door_closer", "sliding_door_track", "window_regulator", "seat_adjuster", "magnetic_catch", "toggle_clamp_handle", "pipe_wrench", "torque_multiplier", "induction_bearing_heater", "shaft_alignment_tool", "pulley_alignment_tool", "machine_foundation", "chemical_anchor", "leveling_screw", "thermal_expansion_slide", "pipe_spring_support", "hydraulic_adapter", "pneumatic_push_in_fitting", "camlock_coupling", "three_way_valve", "proportional_valve", "pneumatic_guided_cylinder", "pneumatic_rodless_cylinder", "vacuum_filter", "journal_bearing", "thrust_pad_bearing", "bearing_cooling_jacket", "shaft_locking_key", "withdrawal_sleeve", "threaded_flange", "pipe_reducer", "pipe_hanger", "pipe_seismic_brace", "pipe_insulation_shield", "pipe_manifold", "pipe_header", "machine_scraper", "quick_change_toolpost", "ballscrew_nut", "robot_mobile_base", "robot_energy_chain", "drone_propeller_guard", "waterjet_impeller", "tractor_three_point_hitch", "irrigation_sprinkler", "mechanical_tachometer", "hydraulic_pullers", "press_brake_punch", "tube_bender_die", "weld_fume_extractor", "air_blow_gun", "mechanical_float", "bourdon_tube_gauge", "height_gauge", "gauge_block", "support_jack", "pneumatic_toggle_clamp", "bearing_separator", "laser_alignment_bracket", "pipe_expansion_joint", "hydraulic_rotary_union", "pneumatic_logic_valve", "foil_air_bearing", "keyless_locking_device", "flange_adapter", "pipe_saddle", "machine_way_cover", "tool_changer_carousel", "rotary_table_drive", "hydraulic_power_unit", "pneumatic_power_unit", "centrifugal_separator", "air_receiver_drain", "pressure_vessel_shell", "spring_safety_valve", "pump_baseplate", "pump_wear_ring", "compressor_aftercooler", "mixing_paddle", "screen_mesh", "silo_slide_gate", "conveyor_impact_bed", "idler_stand", "automatic_chain_tensioner", "overspeed_governor", "emergency_pull_cord", "oil_sampling_valve", "mechanical_level_switch", "differential_pressure_gauge", "spring_scale", "height_micrometer", "rotary_vise", "diamond_pin", "fixture_tower", "welding_rotator", "flashback_arrestor", "balancer_reel", "torque_hinge", "sliding_door_roller", "seat_rail", "quarter_turn_latch", "chain_wrench", "bearing_heater", "vibration_isolator_spring", "expansion_anchor", "pneumatic_elbow_fitting", "dry_break_coupling", "four_way_valve", "guided_cylinder", "vacuum_reservoir", "adapter_sleeve", "slip_on_flange", "pipe_drain_point", "tailstock_center", "linear_scale", "robot_tool_flange", "marine_steering_linkage", "agricultural_coulter", "wind_vane", "mechanical_force_gauge", "arbor_press_frame", "wire_drawing_die", "welding_rotator_roller", "vacuum_workholding", "tool_break_sensor", "industrial_fan", "screw_pump", "static_mixer", "bucket_wheel", "conveyor_hopper", "rubber_roller", "spring_loaded_idler", "mechanical_pressure_switch", "mechanical_thermometer", "thread_pitch_gauge", "modular_vise", "workholding_v_block", "robot_parallel_gripper", "drone_landing_skid", "agricultural_tine", "anemometer_cup", "mechanical_power_takeoff", "hydraulic_hand_pump", "rotary_lobe_pump", "mechanical_agitator_shaft", "filter_bag_housing", "rotary_screen", "conveyor_skirt", "nip_roller", "electromagnetic_clutch", "mechanical_door_interlock", "lubrication_metering_valve", "float_level_gauge", "vernier_height_gauge", "adjustable_vise", "fixture_locator", "gas_cylinder_cart", "overhead_tool_rail", "piano_hinge", "window_lifter_motor", "compression_latch", "impact_socket", "soft_foot_shim", "pipe_anchor_support", "hydraulic_elbow", "servo_hydraulic_valve", "pneumatic_mini_cylinder", "vacuum_regulator", "hydraulic_swivel", "pipe_wall_sleeve", "machine_bed_extension", "robot_cable_harness", "drone_arm_hinge", "pto_guard", "wind_turbine_hub", "torque_meter", "gear_puller", "stamping_die", "tube_expander", "robot_welding_torch", "mechanical_depth_stop", "centrifugal_fan", "progressive_cavity_pump", "agitator_shaft", "filter_cartridge", "rotary_airlock_valve", "conveyor_plow", "feed_roll", "centrifugal_governor_weight", "safety_light_curtain_mount", "automatic_lubricator", "sight_level_column", "venturi_meter", "feeler_gauge", "step_block", "fixture_base", "gas_hose_reel", "tool_cable_retractor", "lift_off_hinge", "window_regulator_gear", "slam_latch", "breaker_bar", "bearing_mounting_tool", "pipe_variable_support", "pneumatic_tee_fitting", "compact_cylinder", "vacuum_breaker", "fluid_film_bearing", "pipe_roller_support", "machine_tool_changer", "robot_linear_axis", "drone_gimbal_mount", "tractor_drawbar", "irrigation_valve", "press_ram", "metal_shear_blade", "welding_positioner_chuck", "fixture_clamp_arm", "machine_work_light_mount", "rotary_damper", "hydraulic_pump_drive", "pneumatic_air_prep", "pipe_spring_hanger", "pipe_support_shoe", "gearbox_mount", "engine_mount_bracket", "gearbox_oil_pump", "robot_gripper_finger", "robot_wheel_module", "marine_propeller", "tractor_pto_clutch", "wind_turbine_nacelle", "hydraulic_press_ram", "extruder_barrel", "welding_table_clamp", "pneumatic_tool_balancer", "sliding_window_track", "seat_recliner", "overcenter_latch", "ratchet_extension", "rotor_balance_weight", "pipe_snubber", "hydraulic_bulkhead_fitting", "pneumatic_rotary_actuator", "pneumatic_cushion_cylinder", "bearing_oil_bath", "shaft_locking_device", "lap_joint_flange", "pipe_trunnion", "machine_chip_breaker", "robot_mecanum_drive", "drone_foldable_propeller", "agricultural_roller", "mechanical_load_indicator", "hydraulic_test_point", "screw_jack_gearbox", "welding_cable_hanger", "marine_shaft_seal", "seed_meter_drive", "hydraulic_hand_valve", "pneumatic_muffler", "bearing_end_cover", "orifice_plate", "pipe_guide_support", "machine_way_bellows", "cnc_tool_pot", "robot_mobile_platform", "drone_landing_leg", "agricultural_disc_harrow", "hydraulic_power_pack", "press_brake_die", "welding_torch_holder", "air_receiver", "mechanical_float_valve", "flow_orifice_meter", "parallel_block", "pipe_expansion_bellows", "rotary_union", "drone_motor_mount", "wind_turbine_pitch_bearing", "mechanical_spring_scale", "hydraulic_cylinder_mount", "machine_fixture_plate", "robot_joint_harmonic_drive", "marine_thrust_bearing", "agricultural_pto_shaft"];
var TOGGLES = {
  actuator: ["⏸ إيقاف المشغل", "▶ تشغيل المشغل"],
  robot_arm: ["⏸ إيقاف الحركة", "▶ تشغيل الحركة"],
  gripper: ["⏸ إيقاف الحركة التلقائية", "▶ تشغيل الحركة التلقائية"],
  pressure_gauge: ["🔄 تلقائي (اضغط لليدوي)", "✋ يدوي (اضغط للتلقائي)"]
};
var cv = document.getElementById("cv"), ctx = cv.getContext("2d");
var props = document.getElementById("props"), pFields = document.getElementById("pFields");

'''

ROBOT_PHYSICS_JS = r'''
/* Core mechanics: classic script shares simulator global scene state. */
function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }

function num(v, d, a, b) { v = parseFloat(v); return isFinite(v) ? clamp(v, a, b) : d; }

function isMotor(b) { return b.type === "motor" || b.type === "dc_motor" || b.type === "turbine"; }

function isDrivenRotor(b) { return ["shaft","fan","hydraulic_motor","vibration_motor","drill","lathe","compressor","chain_sprocket","idler","turbine","ratchet","geneva","encoder","lead_screw","coupling"].indexOf(b.type) >= 0; }

function isRot(b) {
  return b.type === "motor" || b.type === "dc_motor" || b.type === "gear" || b.type === "pulley" ||
         b.type === "worm" || b.type === "bevel" || b.type === "flywheel" || isDrivenRotor(b);
}

function isCircBody(b) { return b.type === "ball" || b.type === "wheel" || isRot(b); }

function isRoll(b) { return b.type === "ball" || b.type === "wheel"; }

function isBelt(b) { return b.type === "belt" || b.type === "chain"; }

function isLinkT(t) { return t === "rod" || t === "belt" || t === "chain"; }

function isLink(b) { return isLinkT(b.type); }

function beltHost(h) { return isRot(h) && h.type !== "worm"; }

function teethOf(r) { return Math.max(6, Math.round(r / 3.3)); }

function pistonLink(b) {
  var p = null, bd = LINK_R, i, o, d;
  for (i = 0; i < bodies.length; i++) {
    o = bodies[i];
    if (o.type !== "pump") continue;
    d = dist(b.x, b.y, o.x, o.y);
    if (d <= bd) { bd = d; p = o; }
  }
  if (!p) return { p: null, blocked: false };
  var blocked = false;
  for (i = 0; i < bodies.length; i++) {
    o = bodies[i];
    if (o.type === "valve" && !o.state && segDist(o.x, o.y, p.x, p.y, b.x, b.y) < o.size + 14) { blocked = true; break; }
  }
  return { p: p, blocked: blocked };
}

function camPushPt(b, kx, ky, kox, koy) {
  for (var i = 0; i < bodies.length; i++) {
    var c = bodies[i];
    if (c.type !== "cam") continue;
    var dx = b[kx] - c.x, dy = b[ky] - c.y;
    var ca = c.size + c.ecc, cb = c.size;
    if (Math.abs(dx) > ca || Math.abs(dy) > ca) continue;
    var s = Math.sin(c.angle), co = Math.cos(c.angle);
    var qa = s * s / (ca * ca) + co * co / (cb * cb);
    var qb = 2 * dx * s * co * (1 / (ca * ca) - 1 / (cb * cb));
    var qc = dx * dx * (co * co / (ca * ca) + s * s / (cb * cb)) - 1;
    var D = qb * qb - 4 * qa * qc;
    if (D < 0) continue;
    var sq = Math.sqrt(D), top = (-qb - sq) / (2 * qa), bot = (-qb + sq) / (2 * qa);
    if (dy > top && dy <= (top + bot) / 2) { b[ky] = c.y + top - 0.5; b[koy] = b[ky]; }
  }
}

function camPushSlider(s) {
  for (var i = 0; i < bodies.length; i++) {
    var c = bodies[i];
    if (c.type !== "cam") continue;
    var dy = s.y - c.y, ca = c.size + c.ecc, cb = c.size;
    if (Math.abs(dy) >= ca) continue;
    var sn = Math.sin(c.angle), co = Math.cos(c.angle);
    var A = co * co / (ca * ca) + sn * sn / (cb * cb);
    var B = 2 * dy * sn * co * (1 / (ca * ca) - 1 / (cb * cb));
    var C = dy * dy * (sn * sn / (ca * ca) + co * co / (cb * cb)) - 1;
    var D = B * B - 4 * A * C;
    if (D <= 0) continue;
    var sq = Math.sqrt(D), xl = c.x + (-B - sq) / (2 * A), xr = c.x + (-B + sq) / (2 * A);
    if (s.x >= c.x) { if (s.x - s.size < xr) { s.x = xr + s.size; s.vx = 0; } }
    else { if (s.x + s.size > xl) { s.x = xl - s.size; s.vx = 0; } }
  }
}

function dist(x1, y1, x2, y2) { var dx = x2 - x1, dy = y2 - y1; return Math.sqrt(dx * dx + dy * dy); }

function actLen(o) { return o.rest + (o.len - o.rest) * clamp(o.val, 0, 1); }

function actTip(o) {
  var a = o.deg * Math.PI / 180, L = actLen(o);
  return { x: o.x + Math.cos(a) * L, y: o.y + Math.sin(a) * L };
}

function pistonTip(o) {
  var pv = clamp(o.val, 0, 1), X = (-o.len / 2 + 6 + (o.len - 12) * pv) + o.len;
  return (o.ori >= 0.5) ? { x: o.x, y: o.y - X } : { x: o.x + X, y: o.y };
}

function meshing(a, c) { return dist(a.x, a.y, c.x, c.y) < a.size + c.size + MESH_GAP; }

function rackMesh(g, r) {
  if (!isRot(g)) return false;
  var d = (r.y - 11) - g.y;
  return Math.abs(d - g.size) < MESH_GAP && Math.abs(g.x - r.x) <= r.len / 2;
}

function transfer(a, c) {
  // قابض موضوع بين مركزي عنصرين: عند فصله يمنع انتقال الحركة بينهما.
  if (a.type !== "rack" && c.type !== "rack") {
    var mx = (a.x + c.x) / 2, my = (a.y + c.y) / 2;
    for (var ci = 0; ci < bodies.length; ci++) {
      var cl = bodies[ci];
      if (cl.type === "clutch" && !cl.state && dist(cl.x, cl.y, mx, my) < cl.size + 12) return false;
    }
  }
  if (a.type === "rack") {
    if (c.type === "rack" || !rackMesh(c, a)) return false;
    c.w = -a.vx / c.size; return true;
  }
  if (c.type === "rack") {
    if (!rackMesh(a, c)) return false;
    c.vx = -a.w * a.size; return true;
  }
  if (!meshing(a, c)) return false;
  if (c.type === "worm") {                       // الدودي ذاتي القفل: لا يُدار إلا من محرك
    if (!isMotor(a)) return false;
    c.w = -a.w * a.size / c.size; return true;
  }
  if (a.type === "worm") { c.w = -a.w / teethOf(c.size); return true; }     // نسبة 1 : عدد الأسنان
  if (a.type === "bevel" && c.type === "bevel") { c.w = a.w * a.size / c.size; return true; }   // محوران متعامدان
  c.w = -a.w * a.size / c.size; return true;
}

function circ(b) {
  if (b.type === "spring") return { o: b, x: "bx", y: "by", vx: "bvx", vy: "bvy", r: BOB_R, im: isDragging(b, "bob") ? 0 : 1 };
  return { o: b, x: "x", y: "y", vx: "vx", vy: "vy", r: b.size, im: (b.fixed || isDragging(b, "main")) ? 0 : 1 };
}

function isDragging(b, part) { return drag && drag.b === b && drag.part === part; }

function stepCircle(b, dt) {
  var roll = isRoll(b);
  var e = b.type === "wheel" ? E_WHEEL : (b.type === "ball" ? E_BALL : 0.2);
  b.vy += G * dt;
  b.vx *= (1 - 0.1 * dt);
  b.x += b.vx * dt; b.y += b.vy * dt;
  var floorY = H - GROUND - b.size;
  if (b.y > floorY) {
    var vin = Math.abs(b.vy);
    b.y = floorY; b.vy = -b.vy * e;
    if (Math.abs(b.vy) < 25) b.vy = 0;
    var N = vin + Math.abs(b.vy);                  // الدفع العمودي
    if (roll) {
      // قيد التدحرج بدون انزلاق: slip = vx - w*r ، قرص متجانس (I = m r²/2)
      var slip = b.vx - b.w * b.size;
      var J = clamp(-slip / 3, -MU * N, MU * N);
      b.vx += J; b.w += -2 * J / b.size;
      var damp = 1 - ROLL_RES * dt;                // مقاومة تدحرج تجعلها تستقر
      b.vx *= damp; b.w *= damp;
      if (Math.abs(b.vx) < 2 && Math.abs(b.w * b.size) < 2) { b.vx = 0; b.w = 0; }
    } else {
      b.vx *= (1 - 6 * dt);                        // انزلاق
    }
  }
  if (b.x - b.size < 0) { b.x = b.size; b.vx = -b.vx * e; }
  if (b.x + b.size > W) { b.x = W - b.size; b.vx = -b.vx * e; }
  beamHit(b, e, roll, dt);
  if (roll) b.angle += b.w * dt;
}

function beamHit(b, e, roll, dt) {
  for (var i = 0; i < bodies.length; i++) {
    var m = bodies[i];
    if (m.type !== "beam" && m.type !== "conveyor") continue;
    var hw = m.len / 2, hh = m.size / 2;
    var cx = clamp(b.x, m.x - hw, m.x + hw), cy = clamp(b.y, m.y - hh, m.y + hh);
    var dx = b.x - cx, dy = b.y - cy, d = Math.sqrt(dx * dx + dy * dy);
    if (d >= b.size) continue;
    var nx, ny;
    if (d < 0.001) { nx = 0; ny = -1; b.y = m.y - hh - b.size; }      // المركز داخل العارضة: ادفعها للأعلى
    else { nx = dx / d; ny = dy / d; b.x += nx * (b.size - d); b.y += ny * (b.size - d); }
    var vn = b.vx * nx + b.vy * ny;
    if (vn < 0) {
      b.vx -= (1 + e) * vn * nx; b.vy -= (1 + e) * vn * ny;
      if (ny < -0.5 && Math.abs(b.vy) < 25) b.vy = 0;
      if (ny < -0.5) {
        if (roll) {
          var N = -vn * (1 + e), slip = b.vx - b.w * b.size;
          var J = clamp(-slip / 3, -MU * N, MU * N);
          b.vx += J; b.w += -2 * J / b.size;
          var damp = 1 - ROLL_RES * dt;
          b.vx *= damp; b.w *= damp;
          if (Math.abs(b.vx) < 2 && Math.abs(b.w * b.size) < 2) { b.vx = 0; b.w = 0; }
        } else {
          b.vx *= (1 - 6 * dt);
        }
      }
    }
  }
}

function stepWeight(b, dt) {
  var s = b.size;
  if (b.fixed || isDragging(b, "main")) { b.vx = 0; b.vy = 0; return; }
  b.vy += G * dt;
  b.vx *= (1 - 4 * dt);
  b.x += b.vx * dt; b.y += b.vy * dt;
  var fy = H - GROUND - s;
  if (b.y > fy) { b.y = fy; b.vy = 0; b.vx *= (1 - 8 * dt); }
  b.x = clamp(b.x, s, W - s);
  for (var i = 0; i < bodies.length; i++) {
    var m = bodies[i], hw, hh;
    if (m === b) continue;
    if (m.type === "beam" || m.type === "conveyor") { hw = m.len / 2; hh = m.size / 2; }
    else if (m.type === "rack") { hw = m.len / 2; hh = 7; }
    else if (m.type === "weight") { hw = m.size; hh = m.size; }
    else continue;
    var ox = hw + s - Math.abs(b.x - m.x), oy = hh + s - Math.abs(b.y - m.y);
    if (ox <= 0 || oy <= 0) continue;
    if (oy < ox) {
      if (b.y < m.y) { b.y -= oy; if (b.vy > 0) b.vy = 0; }
      else { b.y += oy; if (b.vy < 0) b.vy = 0; }
    } else {
      b.x += (b.x < m.x) ? -ox : ox; b.vx = 0;
    }
  }
}

function drivenByRod(s) {
  for (var i = 0; i < bodies.length; i++) {
    var r = bodies[i];
    if (r.type === "rod" && ((r.at && r.at.id === s.id) || (r.bt && r.bt.id === s.id))) return true;
  }
  return false;
}

function pusherTips() {
  var tips = [];
  for (var i = 0; i < bodies.length; i++) {
    var o = bodies[i];
    if (o.type === "actuator") tips.push(actTip(o));
    else if (o.type === "piston" && o.ori < 0.5) tips.push(pistonTip(o));
  }
  return tips;
}

function stepSlider(b, dt) {
  var lo = b.bx - b.len / 2 + b.size, hi = b.bx + b.len / 2 - b.size;
  if (lo > hi) { lo = b.bx; hi = b.bx; }
  if (isDragging(b, "main")) { b.vx = 0; return; }
  if (drivenByRod(b)) { b.vx = 0; }
  else {
    if (b.k > 0) b.vx += -b.k * (b.x - b.ox) * dt;
    b.vx *= (1 - 4 * dt);
    b.x += b.vx * dt;
  }
  var tips = pusherTips(), i, p;
  for (i = 0; i < tips.length; i++) {
    p = tips[i];
    if (Math.abs(p.y - b.y) > 11) continue;
    if (p.x > b.x - b.size && p.x < b.x) { b.x = p.x + b.size; b.vx = 0; }
    else if (p.x >= b.x && p.x < b.x + b.size) { b.x = p.x - b.size; b.vx = 0; }
  }
  camPushSlider(b);
  b.x = clamp(b.x, lo, hi);
}

function boxHit(sx, sy, sr, mx, my, hw, hh) {
  var cx = clamp(sx, mx - hw, mx + hw), cy = clamp(sy, my - hh, my + hh);
  return dist(sx, sy, cx, cy) < sr;
}

function touches(sw, o) {
  var sx = sw.x, sy = sw.y, sr = sw.size, t = o.type, tp;
  if (isCircBody(o)) return dist(sx, sy, o.x, o.y) < o.size + sr;
  if (t === "weight") return boxHit(sx, sy, sr, o.x, o.y, o.size, o.size);
  if (t === "rack") return boxHit(sx, sy, sr, o.x, o.y - 4, o.len / 2, 11);
  if (t === "slider") return boxHit(sx, sy, sr, o.x, o.y, o.size, 11);
  if (t === "spring") return dist(sx, sy, o.bx, o.by) < BOB_R + sr;
  if (t === "pendulum") return dist(sx, sy, o.x + Math.sin(o.th) * o.len, o.y + Math.cos(o.th) * o.len) < 15 + sr;
  if (t === "rod") return segDist(sx, sy, o.x, o.y, o.ex, o.ey) < sr + 5;
  if (t === "actuator") { tp = actTip(o); return dist(sx, sy, tp.x, tp.y) < sr + 5; }
  if (t === "piston") { tp = pistonTip(o); return dist(sx, sy, tp.x, tp.y) < sr + 4; }
  if (t === "crank") return dist(sx, sy, o.x + Math.cos(o.angle) * o.len, o.y + Math.sin(o.angle) * o.len) < sr + 6;
  if (t === "cam") {
    var dx = sx - o.x, dy = sy - o.y, cs = Math.cos(o.angle), sn = Math.sin(o.angle);
    var lx = dx * cs + dy * sn, ly = -dx * sn + dy * cs;
    var ea = o.size + o.ecc + sr, eb = o.size + sr;
    return (lx * lx) / (ea * ea) + (ly * ly) / (eb * eb) < 1;
  }
  return false;
}

function findBody(id) {
  for (var i = 0; i < bodies.length; i++) { if (bodies[i].id === id) return bodies[i]; }
  return null;
}

function pinPos(b, end) {
  var at = (end === "a") ? b.at : b.bt;
  if (!at) return null;
  var h = findBody(at.id);
  if (!h) { if (end === "a") b.at = null; else b.bt = null; return null; }
  var ang = h.angle + at.a;
  var pd = (h.type === "crank") ? h.len : at.d;
  return { x: h.x + Math.cos(ang) * pd, y: h.y + Math.sin(ang) * pd };
}

function slHost(b, end) {
  var at = (end === "a") ? b.at : b.bt;
  if (!at) return null;
  var h = findBody(at.id);
  return (h && h.type === "slider") ? h : null;
}

function slideTo(s, p, L) {
  var dy = s.y - p.y;
  if (Math.abs(dy) >= L) return;
  var dx = Math.sqrt(L * L - dy * dy), x1 = p.x + dx, x2 = p.x - dx;
  var nx = (Math.abs(x1 - s.x) <= Math.abs(x2 - s.x)) ? x1 : x2;
  var lo = s.bx - s.len / 2 + s.size, hi = s.bx + s.len / 2 - s.size;
  if (lo > hi) { lo = s.bx; hi = s.bx; }
  s.x = clamp(nx, lo, hi); s.vx = 0;
}

function refreshLen(b) {
  if (b.type !== "rod" || !b.at || !b.bt) return;
  var pa = pinPos(b, "a"), pb = pinPos(b, "b");
  if (pa && pb) b.len = clamp(dist(pa.x, pa.y, pb.x, pb.y), 10, 500);
}

function stepRod(b, dt) {
  var pa = pinPos(b, "a"), pb = pinPos(b, "b");
  var sa = slHost(b, "a"), sb = slHost(b, "b"), drv = false;
  if (sb && !sa && pa) { slideTo(sb, pa, b.len); drv = true; }
  else if (sa && !sb && pb) { slideTo(sa, pb, b.len); drv = true; }
  if (drv) { pa = pinPos(b, "a"); pb = pinPos(b, "b"); }
  var dA = isDragging(b, "a") || isDragging(b, "mid"), dB = isDragging(b, "b") || isDragging(b, "mid");
  var free = b.fixed ? 0 : 1;
  var imA = (pa || dA) ? 0 : free, imB = (pb || dB) ? 0 : free;
  var g2 = G * dt * dt, vx, vy;
  if (pa) { b.ox = b.x; b.oy = b.y; b.x = pa.x; b.y = pa.y; }
  if (pb) { b.eox = b.ex; b.eoy = b.ey; b.ex = pb.x; b.ey = pb.y; }
  if (dA) { b.ox = b.x; b.oy = b.y; }
  if (dB) { b.eox = b.ex; b.eoy = b.ey; }
  if (imA) { vx = (b.x - b.ox) * 0.995; vy = (b.y - b.oy) * 0.995; b.ox = b.x; b.oy = b.y; b.x += vx; b.y += vy + g2; }
  if (imB) { vx = (b.ex - b.eox) * 0.995; vy = (b.ey - b.eoy) * 0.995; b.eox = b.ex; b.eoy = b.ey; b.ex += vx; b.ey += vy + g2; }
  if ((pa || dA) && (pb || dB)) {
    if (!drv) b.len = clamp(dist(b.x, b.y, b.ex, b.ey), 10, 500);   // طرفان مثبتان: الطول يتبع المسافة
    return;
  }
  var floorY = H - GROUND - 4;
  for (var k = 0; k < 6; k++) {
    var dx = b.ex - b.x, dy = b.ey - b.y, d = Math.sqrt(dx * dx + dy * dy) || 0.001;
    var diff = (d - b.len) / d, tot = imA + imB;
    if (!tot) break;
    b.x += dx * diff * imA / tot; b.y += dy * diff * imA / tot;
    b.ex -= dx * diff * imB / tot; b.ey -= dy * diff * imB / tot;
    if (imA) {
      if (b.y > floorY) { b.y = floorY; b.ox = b.x - (b.x - b.ox) * 0.9; b.oy = b.y; }
      b.x = clamp(b.x, 0, W);
      camPushPt(b, "x", "y", "ox", "oy");
    }
    if (imB) {
      if (b.ey > floorY) { b.ey = floorY; b.eox = b.ex - (b.ex - b.eox) * 0.9; b.eoy = b.ey; }
      b.ex = clamp(b.ex, 0, W);
      camPushPt(b, "ex", "ey", "eox", "eoy");
    }
  }
}

function stepBelt(b) {
  var pa = pinPos(b, "a"), pb = pinPos(b, "b");
  if (pa) { b.x = pa.x; b.y = pa.y; }
  if (pb) { b.ex = pb.x; b.ey = pb.y; }
}

function beltR(h) { return h.size + (h.type === "gear" ? 6 : 2); }

function setRodLen(b, v) {
  var dx = b.ex - b.x, dy = b.ey - b.y, d = Math.sqrt(dx * dx + dy * dy) || 1;
  b.len = v;
  if (!b.bt) { b.ex = b.x + dx / d * v; b.ey = b.y + dy / d * v; b.eox = b.ex; b.eoy = b.ey; }
  else if (!b.at) { b.x = b.ex - dx / d * v; b.y = b.ey - dy / d * v; b.ox = b.x; b.oy = b.y; }
}

function tryAttach(b, end) {
  var px = (end === "a") ? b.x : b.ex, py = (end === "a") ? b.y : b.ey;
  var best = null, bd = 1e9, belt = isBelt(b);
  for (var i = 0; i < bodies.length; i++) {
    var h = bodies[i];
    if (belt ? !beltHost(h) : !(isRot(h) || h.type === "wheel" || h.type === "crank" || h.type === "anchor" || h.type === "slider")) continue;
    var d, reach;
    if (h.type === "crank") { d = dist(px, py, h.x + Math.cos(h.angle) * h.len, h.y + Math.sin(h.angle) * h.len); reach = 16; }
    else { d = dist(px, py, h.x, h.y); reach = h.size + 10; }
    if (d <= reach && d < bd) { bd = d; best = h; }
  }
  if (!best) return;
  if (best.type === "crank") {                       // يُربط الذراع بمسمار المرفق
    var cat = { id: best.id, d: best.len, a: 0 };
    if (end === "a") b.at = cat; else b.bt = cat;
    return;
  }
  if (best.type === "anchor" || best.type === "slider") {   // يُربط بمركز المسمار/المنزلق
    var sat = { id: best.id, d: 0, a: 0 };
    if (end === "a") b.at = sat; else b.bt = sat;
    return;
  }
  var at = belt ? { id: best.id, d: 0, a: 0 }          // الحزام/السلسلة يُربط بمركز العنصر
                : { id: best.id, d: bd, a: Math.atan2(py - best.y, px - best.x) - best.angle };
  if (end === "a") b.at = at; else b.bt = at;
}

function brakeK(b) { return b.brk === undefined ? 1 : b.brk; }
function isSelfDriven(b) { return b.type === "pump" || b.type === "cam" || b.type === "crank"; }
// محرك DC: الخاصية rpm هي سرعته عند 12V، والسرعة تتناسب طردياً مع الجهد (دون حمل)
function motorRpm(b) { return b.type === "dc_motor" ? b.rpm * (b.volt || 12) / 12 : b.rpm; }

function step(dt) {
  var i, j, b, a, c, q = [], nodes = [];

  // 1) انتقال الحركة: المحرك → تروس/بكرات → جريدة
  for (i = 0; i < bodies.length; i++) {
    b = bodies[i];
    if (isRot(b) || b.type === "rack") { b.seen = false; nodes.push(b); }
  }
  for (i = 0; i < nodes.length; i++) {
    if (isMotor(nodes[i])) { nodes[i].seen = true; nodes[i].w = motorRpm(nodes[i]) * 2 * Math.PI / 60 * brakeK(nodes[i]); nodes[i].root = nodes[i]; q.push(nodes[i]); }
  }
  var belts = [];
  for (i = 0; i < bodies.length; i++) {
    b = bodies[i];
    if (isBelt(b) && b.at && b.bt) {
      a = findBody(b.at.id); c = findBody(b.bt.id);
      if (a && c && a !== c && isRot(a) && isRot(c)) belts.push([a, c]);
    }
  }
  while (q.length) {
    a = q.shift();
    // الحدافة: تتسارع ببطء نحو سرعة المحرك (قصور ذاتي)
    if (a.type === "flywheel") { a.fw += (a.w - a.fw) * (1 - Math.exp(-dt / 1.5)); a.w = a.fw; }
    for (j = 0; j < nodes.length; j++) {
      c = nodes[j];
      if (!c.seen && transfer(a, c)) { c.seen = true; c.root = a.root; q.push(c); }
    }
    // الحزام/السلسلة: نفس اتجاه الدوران ونسبة السرعة = نسبة نصفي القطر
    for (j = 0; j < belts.length; j++) {
      var pA = belts[j][0], pB = belts[j][1];
      if (a === pA && !pB.seen) { pB.w = a.w * a.size / pB.size; pB.root = a.root; pB.seen = true; q.push(pB); }
      else if (a === pB && !pA.seen) { pA.w = a.w * a.size / pA.size; pA.root = a.root; pA.seen = true; q.push(pA); }
    }
  }
  for (i = 0; i < nodes.length; i++) {
    b = nodes[i];
    if (b.type === "rack") {
      var dr = isDragging(b, "main");
      if (dr) { b.vx = 0; b.vy = 0; continue; }
      if (!b.seen) b.vx *= Math.pow(0.2, dt);
      b.x += b.vx * dt;
      var hw = Math.min(b.len / 2, W / 2);
      b.x = clamp(b.x, hw, W - hw);
      if (b.fixed) { b.vy = 0; }
      else {
        b.vy += G * dt; b.y += b.vy * dt;
        var fy = H - GROUND - 7;
        if (b.y > fy) { b.y = fy; b.vy = 0; }
      }
    } else {
      if (!b.seen) {
        // عنصر غير متصل يتوقف تدريجياً؛ الحدافة تحتفظ بطاقتها وتتباطأ ببطء شديد
        b.w *= Math.pow(b.type === "flywheel" ? 0.9 : 0.2, dt);
        if (b.type === "flywheel") b.fw = b.w;
      }
      b.angle += b.w * dt;
    }
  }
  // الفرامل: تبطئ العنصر المجاور، ومعه المحرك الذي يقود مجموعته (فتتباطأ المجموعة كلها).
  // نموذج مبسط: لا يحسب عزم الفرملة مقابل عزم المحرك.
  var held = [];
  for (i = 0; i < bodies.length; i++) if (bodies[i].type === "brake" && !bodies[i].state) {
    var br = bodies[i];
    for (j = 0; j < bodies.length; j++) {
      var t = bodies[j];
      if (t !== br && (isRot(t) || isSelfDriven(t)) && dist(br.x, br.y, t.x, t.y) < br.size + t.size + 18) {
        t.w *= Math.pow(0.015, dt);
        if (t.type === "flywheel") t.fw = t.w;
        held.push(isSelfDriven(t) ? t : (t.seen && t.root ? t.root : t));
      }
    }
  }
  for (i = 0; i < bodies.length; i++) {
    b = bodies[i];
    if (!isMotor(b) && !isSelfDriven(b)) continue;
    if (held.indexOf(b) >= 0) b.brk = brakeK(b) * Math.pow(0.015, dt);
    else b.brk = brakeK(b) + (1 - brakeK(b)) * (1 - Math.exp(-dt / 0.4));
  }

  // 1.45) حركيات قاعدة الروبوت التفاضلية: سرعة خطية وزاوية مع حدود مساحة المشهد.
  for (i = 0; i < bodies.length; i++) if (bodies[i].type === "robot_base") {
    b = bodies[i];
    if (b.autonomy) { b.cmdV = 24; b.cmdW = Math.sin(performance.now()/1700)*0.7; }
    var v = b.fixed ? 0 : num(b.cmdV,0,-100,100), w = b.fixed ? 0 : num(b.cmdW,0,-2.5,2.5);
    b.heading = (b.heading || 0) + w * dt;
    b.x += Math.cos(b.heading) * v * dt; b.y += Math.sin(b.heading) * v * dt;
    b.x = clamp(b.x, b.len/2+8, W-b.len/2-8); b.y = clamp(b.y, b.size+8, H-GROUND-b.size-8);
    b.vx = Math.cos(b.heading)*v; b.vy = Math.sin(b.heading)*v;
    for (j=0;j<bodies.length;j++) { var rb=bodies[j]; if (rb.robotBaseId === b.id) { var lx=rb.localX||0, ly=rb.localY||0; rb.x=b.x+lx*Math.cos(b.heading)-ly*Math.sin(b.heading); rb.y=b.y+lx*Math.sin(b.heading)+ly*Math.cos(b.heading); } }
  }
  // 1.5) المضخة والكامة والمرفق تدور مثل المحرك، والمكبس والمشغل يتحركان دورياً
  for (i = 0; i < bodies.length; i++) {
    b = bodies[i];
    if (b.type === "pump" || b.type === "cam" || b.type === "crank") {
      b.w = b.rpm * 2 * Math.PI / 60 * brakeK(b);
      b.angle += b.w * dt;
    } else if (b.type === "piston") {
      var lk = pistonLink(b);
      var rate = lk.p ? Math.abs(lk.p.rpm) / 60 * b.spd : 0.5 * b.spd;   // دورة/ث
      if (!lk.blocked) b.ph += 2 * Math.PI * rate * dt;
      b.val = 0.5 + 0.5 * Math.sin(b.ph);
    } else if (b.type === "actuator") {
      if (b.state) b.ph += 2 * Math.PI * 0.5 * b.spd * dt;
      b.val = 0.5 + 0.5 * Math.sin(b.ph);
    }
  }

  // 1.6) الدوائر الهيدروليكية والهوائية: مضخة -> صمام -> أسطوانة/محرك، وضاغط -> خزان
  for (i = 0; i < bodies.length; i++) {
    b = bodies[i];
    if (b.type === "hydraulic_cylinder" || b.type === "hydraulic_motor") {
      var hp = null, hd = LINK_R;
      for (j = 0; j < bodies.length; j++) {
        var candidate = bodies[j];
        if (candidate.type !== "pump") continue;
        var hdist = dist(b.x, b.y, candidate.x, candidate.y);
        if (hdist < hd) { hd = hdist; hp = candidate; }
      }
      var hblocked = false;
      if (hp) for (j = 0; j < bodies.length; j++) {
        var hv = bodies[j];
        if (hv.type === "valve" && !hv.state && segDist(hv.x, hv.y, hp.x, hp.y, b.x, b.y) < hv.size + 14) { hblocked = true; break; }
      }
      b.flow = hp && !hblocked ? Math.abs(hp.rpm) / 60 : 0;
      if (b.type === "hydraulic_cylinder") {
        if (b.flow > 0) b.ph += 2 * Math.PI * b.flow * (b.spd || 1) * dt;
        b.val = b.flow > 0 ? 0.5 + 0.5 * Math.sin(b.ph) : b.val;
      } else {
        b.w = b.flow * 2 * Math.PI * (b.spd || 1) * (hp && hp.rpm < 0 ? -1 : 1);
        b.angle += b.w * dt;
      }
    }
    if (b.type === "compressor") {
      var driven = Math.abs(b.w || 0) > 0.05;
      b.pressure = driven ? Math.min(10, (b.pressure || 0) + Math.abs(b.w) * 0.012 * dt) : Math.max(0, (b.pressure || 0) - 0.025 * dt);
      for (j = 0; j < bodies.length; j++) {
        var tank = bodies[j];
        if (tank.type === "air_tank" && dist(b.x, b.y, tank.x, tank.y) < LINK_R) {
          if (driven) tank.pressure = Math.min(10, (tank.pressure || 0) + Math.abs(b.w) * 0.009 * dt);
          else tank.pressure = Math.max(0, (tank.pressure || 0) - 0.003 * dt);
        }
      }
    }
    if (b.type === "air_tank") b.pressure = clamp(b.pressure || 0, 0, 10);
    if (b.type === "flow_meter") {
      var fp = null, fd = LINK_R;
      for (j = 0; j < bodies.length; j++) if (bodies[j].type === "pump") {
        var fdist = dist(b.x, b.y, bodies[j].x, bodies[j].y);
        if (fdist < fd) { fd = fdist; fp = bodies[j]; }
      }
      b.reading = fp ? Math.abs(fp.rpm) * 0.1 : 0;
    }
    if (b.type === "thermometer") {
      var hot = 20;
      for (j = 0; j < bodies.length; j++) if (["compressor","combustion_chamber","motor"].indexOf(bodies[j].type) >= 0 && dist(b.x,b.y,bodies[j].x,bodies[j].y) < 100) hot += 8;
      b.reading = hot;
    }
  }

  // 2) الأجسام الحرة
  var cs = [];
  for (i = 0; i < bodies.length; i++) {
    b = bodies[i];
    if (isCircBody(b)) {
      if (b.fixed) {
        b.vx = 0; b.vy = 0;
        if (isRoll(b)) { b.angle += b.w * dt; b.w *= Math.pow(0.5, dt); }
      } else if (!isDragging(b, "main")) {
        stepCircle(b, dt);
      }
      cs.push(circ(b));
    } else if (b.type === "spring") {
      // قانون هوك: F = -k (L - L0)  (الكتلة = 1)
      if (!isDragging(b, "bob")) {
        var dx = b.bx - b.x, dy = b.by - b.y;
        var L = Math.sqrt(dx * dx + dy * dy); if (L < 1) L = 1;
        var f = -b.k * (L - b.rest);
        b.bvx += (f * dx / L) * dt;
        b.bvy += (f * dy / L + G) * dt;
        b.bvx *= (1 - 0.6 * dt); b.bvy *= (1 - 0.6 * dt);
        b.bx += b.bvx * dt; b.by += b.bvy * dt;
        if (b.by + BOB_R > H - GROUND) { b.by = H - GROUND - BOB_R; b.bvy = -b.bvy * 0.5; }
        if (b.bx - BOB_R < 0) { b.bx = BOB_R; b.bvx = -b.bvx * 0.5; }
        if (b.bx + BOB_R > W) { b.bx = W - BOB_R; b.bvx = -b.bvx * 0.5; }
      }
      cs.push(circ(b));
    } else if (b.type === "spring_damper") {
      // كتلة = 1 معلقة رأسياً: a = g - k·x - c·v (تكامل ضمني للتخميد ليبقى مستقراً)
      if (!isDragging(b, "bob")) {
        b.bvy = ((b.bvy || 0) + (G - b.k * (b.ext || 0)) * dt) / (1 + (b.damp || 0) * dt);
        b.ext = (b.ext || 0) + b.bvy * dt;
        if (b.ext < 20 - b.len) { b.ext = 20 - b.len; b.bvy = 0; }
      }
    } else if (b.type === "pendulum") {
      if (!isDragging(b, "bob")) {
        var al = -(G / b.len) * Math.sin(b.th) - 0.15 * b.om;
        b.om += al * dt; b.th += b.om * dt;
      }
    } else if (b.type === "weight") {
      stepWeight(b, dt);
    } else if (b.type === "slider") {
      stepSlider(b, dt);
    } else if (b.type === "rod") {
      stepRod(b, dt);
    } else if (isBelt(b)) {
      stepBelt(b);
    }
  }

  // 3) تصادم الدوائر (كتل غير متساوية؛ المثبّت كتلته لانهائية)
  for (i = 0; i < cs.length; i++) {
    for (j = i + 1; j < cs.length; j++) {
      var A = cs[i], B = cs[j], oa = A.o, ob = B.o, tot = A.im + B.im;
      if (!tot) continue;
      var ddx = ob[B.x] - oa[A.x], ddy = ob[B.y] - oa[A.y];
      var d = Math.sqrt(ddx * ddx + ddy * ddy), mr = A.r + B.r;
      if (d < mr && d > 0.001) {
        var nx = ddx / d, ny = ddy / d, ov = mr - d;
        oa[A.x] -= nx * ov * A.im / tot; oa[A.y] -= ny * ov * A.im / tot;
        ob[B.x] += nx * ov * B.im / tot; ob[B.y] += ny * ov * B.im / tot;
        var rv = (ob[B.vx] - oa[A.vx]) * nx + (ob[B.vy] - oa[A.vy]) * ny;
        if (rv < 0) {
          var imp = -1.7 * rv / tot;
          oa[A.vx] -= imp * A.im * nx; oa[A.vy] -= imp * A.im * ny;
          ob[B.vx] += imp * B.im * nx; ob[B.vy] += imp * B.im * ny;
        }
      }
    }
  }

  // 4) المفاتيح الحدية: تتفعل إذا لامسها أي جسم آخر
  for (i = 0; i < bodies.length; i++) {
    b = bodies[i];
    if (b.type !== "limit_switch") continue;
    b.hit = false;
    for (j = 0; j < bodies.length; j++) {
      if (bodies[j] !== b && touches(b, bodies[j])) { b.hit = true; break; }
    }
  }
}
'''

MECH_ACTIVITY_KT = r'''package com.zevorix.assistant

import android.annotation.SuppressLint
import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import com.zevorix.assistant.speech.SpeechRecognizerManager
import android.os.Bundle
import android.webkit.JavascriptInterface
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import com.zevorix.assistant.data.LicenseManager
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.concurrent.TimeUnit

class MechSimulatorActivity : ComponentActivity() {
    private var web: WebView? = null

    private val client: OkHttpClient by lazy {
        OkHttpClient.Builder()
            .connectTimeout(30, TimeUnit.SECONDS)
            .readTimeout(70, TimeUnit.SECONDS)
            .build()
    }

    private var activeSpeech: SpeechRecognizerManager? = null
    private var pendingVoiceId: String? = null
    private var uiArabic: Boolean? = null

    private val micPermissionLauncher =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
            if (granted) beginRecognition()
            else deliverVoice(false, "permission_denied")
        }

    private var fileCallback: android.webkit.ValueCallback<Array<android.net.Uri>>? = null

    private val fileLauncher =
        registerForActivityResult(ActivityResultContracts.GetContent()) { uri ->
            fileCallback?.onReceiveValue(if (uri != null) arrayOf(uri) else null)
            fileCallback = null
        }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val wv = WebView(this)
        wv.settings.javaScriptEnabled = true
        wv.settings.domStorageEnabled = true
        wv.webViewClient = WebViewClient()
        wv.webChromeClient = object : android.webkit.WebChromeClient() {
            override fun onShowFileChooser(
                view: WebView?,
                callback: android.webkit.ValueCallback<Array<android.net.Uri>>?,
                params: FileChooserParams?
            ): Boolean {
                fileCallback?.onReceiveValue(null)
                fileCallback = callback
                return try {
                    // "*/*" لأن بعض مديري الملفات لا يعرّفون نوع ملفات json
                    fileLauncher.launch("*/*")
                    true
                } catch (e: android.content.ActivityNotFoundException) {
                    fileCallback = null
                    false
                }
            }
        }
        wv.addJavascriptInterface(Bridge(), "Android")
        web = wv
        setContentView(wv)
        wv.loadUrl("file:///android_asset/mech_sim.html")

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() { finish() }
        })
    }

    override fun onDestroy() {
        web?.removeJavascriptInterface("Android")
        web?.destroy()
        web = null
        activeSpeech?.destroy()
        activeSpeech = null
        super.onDestroy()
    }

    private fun beginRecognition() {
        val id = pendingVoiceId ?: return
        val speech = SpeechRecognizerManager(this)
        speech.listener = object : SpeechRecognizerManager.Listener {
            override fun onReady() {}
            override fun onPartial(text: String) {}
            override fun onResult(text: String) { deliverVoice(true, text) }
            override fun onError(code: Int) { deliverVoice(false, "error_$code") }
            override fun onEnd() {}
        }
        speech.start(if (uiArabic ?: ((getSharedPreferences("app_lang", MODE_PRIVATE).getString("lang", "ar") ?: "ar") == "ar")) "ar-SA" else "en-US")
        activeSpeech = speech
    }

    private fun deliverVoice(ok: Boolean, text: String) {
        val id = pendingVoiceId ?: return
        pendingVoiceId = null
        activeSpeech?.destroy()
        activeSpeech = null
        runOnUiThread {
            web?.evaluateJavascript(
                "window.onVoiceResult(${JSONObject.quote(id)}, $ok, ${JSONObject.quote(text)})",
                null
            )
        }
    }

    private fun deliver(id: String, ok: Boolean, text: String) {
        runOnUiThread {
            web?.evaluateJavascript(
                "window.onAiResult(${JSONObject.quote(id)}, $ok, ${JSONObject.quote(text)})",
                null
            )
        }
    }

    private fun deliverSaved(ok: Boolean, msg: String) {
        runOnUiThread {
            web?.evaluateJavascript("window.onImageSaved($ok, ${JSONObject.quote(msg)})", null)
        }
    }

    inner class Bridge {
        @JavascriptInterface
        fun setArabic(value: Boolean) { runOnUiThread { uiArabic = value } }

        @JavascriptInterface
        fun close() { runOnUiThread { finish() } }

        @JavascriptInterface
        fun saveImage(dataUrl: String, name: String) {
            Thread {
                try {
                    val bytes = android.util.Base64.decode(dataUrl.substringAfter("base64,"), android.util.Base64.DEFAULT)
                    val fileName = name.replace(Regex("[^A-Za-z0-9_]"), "_") + ".png"
                    val savedPath: String
                    if (android.os.Build.VERSION.SDK_INT >= 29) {
                        val values = android.content.ContentValues().apply {
                            put(android.provider.MediaStore.Images.Media.DISPLAY_NAME, fileName)
                            put(android.provider.MediaStore.Images.Media.MIME_TYPE, "image/png")
                            put(android.provider.MediaStore.Images.Media.RELATIVE_PATH, "Pictures/MechLab")
                        }
                        val uri = contentResolver.insert(android.provider.MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values)
                            ?: throw java.io.IOException("MediaStore insert failed")
                        contentResolver.openOutputStream(uri)?.use { it.write(bytes) }
                        savedPath = "Pictures/MechLab/$fileName"
                    } else {
                        val dir = getExternalFilesDir(android.os.Environment.DIRECTORY_PICTURES) ?: filesDir
                        val f = java.io.File(dir, fileName)
                        f.writeBytes(bytes)
                        savedPath = f.absolutePath
                    }
                    deliverSaved(true, savedPath)
                } catch (e: Exception) {
                    deliverSaved(false, e.message ?: "error")
                }
            }.start()
        }

        @JavascriptInterface
        fun saveJson(text: String, name: String) {
            saveDownload(text, name.replace(Regex("[^A-Za-z0-9_]"), "_") + ".json", "application/json", "window.onJsonSaved")
        }

        @JavascriptInterface
        fun saveText(text: String, name: String, mime: String) {
            // النتيجة تصل للنافذة الرئيسية، وهي تمررها إلى صفحة التروس
            saveDownload(text, name.replace(Regex("[^A-Za-z0-9_.]"), "_"), mime, "window.onToolFileSaved")
        }

        private fun saveDownload(text: String, fileName: String, mime: String, callback: String) {
            Thread {
                try {
                    val savedPath: String
                    if (android.os.Build.VERSION.SDK_INT >= 29) {
                        val values = android.content.ContentValues().apply {
                            put(android.provider.MediaStore.MediaColumns.DISPLAY_NAME, fileName)
                            put(android.provider.MediaStore.MediaColumns.MIME_TYPE, mime)
                            put(android.provider.MediaStore.MediaColumns.RELATIVE_PATH, "Download/MechLab")
                        }
                        val uri = contentResolver.insert(android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI, values)
                            ?: throw java.io.IOException("MediaStore insert failed")
                        val out = contentResolver.openOutputStream(uri) ?: throw java.io.IOException("Cannot open file")
                        out.use { it.write(text.toByteArray(Charsets.UTF_8)) }
                        savedPath = "Download/MechLab/$fileName"
                    } else {
                        val dir = getExternalFilesDir(android.os.Environment.DIRECTORY_DOWNLOADS) ?: filesDir
                        val f = java.io.File(dir, fileName)
                        f.writeText(text, Charsets.UTF_8)
                        savedPath = f.absolutePath
                    }
                    runOnUiThread { web?.evaluateJavascript("$callback(true, ${JSONObject.quote(savedPath)})", null) }
                } catch (e: Exception) {
                    val msg = e.message ?: "error"
                    runOnUiThread { web?.evaluateJavascript("$callback(false, ${JSONObject.quote(msg)})", null) }
                }
            }.start()
        }

        @JavascriptInterface
        fun startVoice(requestId: String) {
            runOnUiThread {
                if (pendingVoiceId != null) {
                    deliverVoice(false, "busy")
                    return@runOnUiThread
                }
                pendingVoiceId = requestId
                if (ContextCompat.checkSelfPermission(
                        this@MechSimulatorActivity, Manifest.permission.RECORD_AUDIO
                    ) == PackageManager.PERMISSION_GRANTED) {
                    beginRecognition()
                } else {
                    micPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
                }
            }
        }

        @JavascriptInterface
        fun stopVoice() {
            runOnUiThread {
                activeSpeech?.cancel()
                activeSpeech?.destroy()
                activeSpeech = null
                val id = pendingVoiceId ?: return@runOnUiThread
                pendingVoiceId = null
                web?.evaluateJavascript(
                    "window.onVoiceResult(${JSONObject.quote(id)}, false, \"cancelled\")",
                    null
                )
            }
        }

        @JavascriptInterface
        fun askAi(id: String, mode: String, payload: String) {
            Thread {
                try {
                    val base = BuildConfig.VIDEO_SERVER_URL.trim()
                        .replace("/api/generate-video", "")
                        .removeSuffix("/api")
                        .trimEnd('/')
                    val key = LicenseManager.getBackendKey()
                    val body = JSONObject()
                        .put("licenseKey", key)
                        .put("mode", mode)
                        .put("prompt", payload)
                        .put("cost", 1)
                    val req = Request.Builder()
                        .url("$base/api/ai/circuit")
                        .post(body.toString().toRequestBody("application/json".toMediaType()))
                        .build()
                    client.newCall(req).execute().use { r ->
                        val raw = r.body?.string() ?: "{}"
                        val json = try { JSONObject(raw) } catch (e: Exception) { null }
                        val text = json?.optString("text", "") ?: ""
                        if (r.isSuccessful && text.isNotEmpty()) {
                            deliver(id, true, text)
                        } else {
                            val err = json?.optString("error", "") ?: ""
                            deliver(id, false, if (err.isNotEmpty()) err else "HTTP ${r.code}")
                        }
                    }
                } catch (e: Exception) {
                    deliver(id, false, "Network Error")
                }
            }.start()
        }
    }
}
'''

# ==============================================================================
# 2b. ورشة الميكانيك: قطع جديدة + قوالب جاهزة  (assets/workshop.js)
#     - القطع الجديدة تُسجَّل في TYPES/NAMES/HINTS فتعمل مع الحفظ والتحميل والتراجع.
#     - القوالب تُبنى من القطع الفيزيائية الموجودة (محرك، ترس، حزام، مرفق ...).
# ==============================================================================
import json

# كل مجموعة: (المعرّف، العنوان، العنوان EN، التلميح، [ "النوع|الاسم|EN|الرمز", ... ])
WS_GROUPS = [
    ("tools", "🔨 عدة الورشة", "🔨 Workshop tools",
     "أداة ورشة للتركيب والتوضيح البصري؛ حرّكها وغيّر حجمها من الخصائص.",
     ["hammer|مطرقة|Hammer|🔨", "claw_hammer|مطرقة مخلبية|Claw hammer|🔨",
      "rubber_mallet|مطرقة مطاطية|Rubber mallet|🔨", "sledge_hammer|مطرقة ثقيلة|Sledgehammer|🔨",
      "screwdriver|مفك|Screwdriver|🪛", "phillips_screwdriver|مفك صليب|Phillips screwdriver|🪛",
      "open_end_wrench|مفتاح فتح|Open-end wrench|🔧", "ring_spanner|مفتاح رنج|Ring spanner|🔧",
      "adjustable_wrench|مفتاح إنجليزي|Adjustable wrench|🔧", "socket_set|طقم بوكسات|Socket set|🧰",
      "hex_key|مفتاح ألن|Hex key|🔧", "combination_pliers|زرادية|Pliers|🗜️",
      "locking_pliers|زرادية قفل|Locking pliers|🗜️", "wire_cutter|قاطع أسلاك|Wire cutter|✂️",
      "metal_file|مبرد|Metal file|📏", "hacksaw|منشار حديد|Hacksaw|🪚", "hand_saw|منشار يدوي|Hand saw|🪚",
      "cold_chisel|إزميل|Cold chisel|⚒️", "center_punch|مثقب تعيين|Center punch|📍",
      "scriber|إبرة تخطيط|Scriber|✏️", "try_square|زاوية قائمة|Try square|📐",
      "spirit_level|ميزان ماء|Spirit level|📏", "tape_measure|شريط قياس|Tape measure|📏",
      "workshop_bench|طاولة عمل|Workbench|🛠️", "tool_cabinet|خزانة عدة|Tool cabinet|🧰"]),
    ("measure", "📐 قياس وفحص", "📐 Measuring & inspection",
     "أداة قياس وفحص للتوضيح البصري؛ لا تُنتج قراءات حقيقية.",
     ["digital_caliper|قدمة رقمية|Digital caliper|📏", "depth_gauge|مقياس عمق|Depth gauge|📏",
      "bore_gauge|مقياس تجويف|Bore gauge|🔍", "radius_gauge|مقياس أنصاف أقطار|Radius gauge|📐",
      "protractor|منقلة زوايا|Protractor|📐", "test_indicator|مؤشر اختبار|Test indicator|⏱️",
      "digital_tachometer|مقياس سرعة دوران|Digital tachometer|⏱️", "multimeter|مقياس متعدد|Multimeter|🔌",
      "mechanic_stethoscope|سماعة ميكانيكي|Mechanic's stethoscope|🩺", "borescope|منظار فحص|Borescope|🔍",
      "thickness_gauge|مقياس سماكة|Thickness gauge|📏", "hardness_tester|جهاز اختبار صلادة|Hardness tester|🔬",
      "laser_level|ليزر تسوية|Laser level|📐", "leak_tester|كاشف تسرب|Leak tester|💧",
      "compression_tester|مقياس ضغط الاحتراق|Compression tester|⏲️", "vacuum_gauge|مقياس تفريغ|Vacuum gauge|⏲️",
      "torque_tester|جهاز اختبار عزم|Torque tester|🔩", "sound_level_meter|مقياس ضجيج|Sound level meter|🔔",
      "infrared_thermometer|ميزان حرارة بالأشعة|Infrared thermometer|🌡️", "strain_gauge|مقياس إجهاد|Strain gauge|📏",
      "roughness_tester|مقياس خشونة سطح|Surface roughness tester|🔬", "balancing_machine|جهاز موازنة|Balancing machine|⚖️"]),
    ("weld", "🔥 لحام وتشكيل", "🔥 Welding & forming",
     "معدة لحام أو تشكيل للتوضيح البصري؛ لا تمثل عملية تصنيع حقيقية.",
     ["mig_welder|لحام ميج|MIG welder|🔥", "tig_welder|لحام تيج|TIG welder|🔥", "arc_welder|لحام قوس|Arc welder|⚡",
      "spot_welder|لحام نقطي|Spot welder|⚡", "plasma_cutter|قاطع بلازما|Plasma cutter|🔥",
      "oxy_torch|شعلة أوكسي أسيتيلين|Oxy-acetylene torch|🔥", "welding_helmet|خوذة لحام|Welding helmet|🪖",
      "welding_electrode|سلك لحام|Welding electrode|⚡", "anvil|سندان|Anvil|⚒️", "forge_furnace|فرن حدادة|Forge furnace|🔥",
      "bending_brake|مكبس ثني يدوي|Bending brake|📐", "slip_roller|مدرفلة صاج|Slip roller|⚙️",
      "pipe_bender|ثني أنابيب|Pipe bender|🔧", "sheet_shear|مقص صاج|Sheet metal shear|✂️",
      "punch_machine|مكبس تثقيب|Punch machine|🔩", "swage_tool|أداة سباكة|Swage tool|⚒️",
      "weld_clamp|ملزمة لحام|Welding clamp|🗜️", "ground_clamp|مشبك أرضي|Ground clamp|⚡",
      "flux_box|علبة فلكس|Flux box|🧪", "heat_shield|درع حراري|Heat shield|🛡️",
      "brazing_torch|شعلة لحام نحاس|Brazing torch|🔥", "casting_mold|قالب سباكة|Casting mold|🧱"]),
    ("trans", "⚙️ نقل حركة إضافي", "⚙️ More motion transmission",
     "عنصر نقل حركة للتوضيح البصري؛ للمحاكاة الحقيقية استخدم الترس والحزام والسلسلة.",
     ["double_sprocket|مسنن مزدوج|Double sprocket|⚙️", "timing_gear|ترس توقيت|Timing gear|⚙️",
      "spur_pinion|بنيون|Spur pinion|⚙️", "gear_cluster|مجموعة تروس|Gear cluster|⚙️",
      "sliding_gear|ترس منزلق|Sliding gear|⚙️", "reverse_gear|ترس عكس|Reverse gear|🔄",
      "cone_pulley|بكرة مخروطية|Cone pulley|🔻", "step_pulley|بكرة متدرجة|Step pulley|⚙️",
      "variable_pulley|بكرة متغيرة|Variable pulley|⚙️", "hand_crank|يد تدوير|Hand crank|🔄",
      "handwheel|عجلة يدوية|Handwheel|☸️", "lever_arm|ذراع رافعة|Lever arm|📏",
      "bell_crank|ذراع جرس|Bell crank|📐", "rocker_arm_link|ذراع متأرجح|Rocker link|📏",
      "toggle_link|وصلة توجل|Toggle link|🔗", "pantograph_link|وصلة بانتوغراف|Pantograph linkage|🔗",
      "scotch_yoke|آلية سكوتش|Scotch yoke|🔄", "four_bar_linkage|آلية رباعية الوصلات|Four-bar linkage|🔗",
      "cardan_shaft|عمود كاردان|Cardan shaft|🔩", "ratchet_handle|مقبض سقاطة|Ratchet handle|🔧",
      "freewheel_hub|محور عجلة حرة|Freewheel hub|⚙️", "speed_governor_weight|ثقل منظم السرعة|Governor weight|⚖️",
      "worm_wheel|عجلة دودية|Worm wheel|⚙️", "rack_bar|قضيب مسنن|Rack bar|📏",
      "elliptical_gear|ترس إهليلجي|Elliptical gear|⭕", "chain_link_set|وصلات سلسلة|Chain link set|⛓️"]),
    ("fluid", "💧 هيدروليك وهواء", "💧 Hydraulics & pneumatics",
     "عنصر هيدروليكي أو هوائي للتوضيح البصري؛ للدائرة الفعلية استخدم المضخة والصمام والمكبس.",
     ["double_acting_cylinder|أسطوانة مزدوجة الفعل|Double-acting cylinder|💧",
      "single_acting_cylinder|أسطوانة أحادية الفعل|Single-acting cylinder|💧",
      "hydraulic_tank_unit|خزان زيت هيدروليكي|Hydraulic oil tank|🛢️",
      "pilot_valve|صمام قيادة|Pilot valve|🔺", "solenoid_valve|صمام سولينويد|Solenoid valve|🔺",
      "quick_exhaust_valve|صمام عادم سريع|Quick exhaust valve|🔺", "time_delay_valve|صمام تأخير|Time delay valve|⏱️",
      "pressure_line|خط ضغط|Pressure line|➖", "return_line|خط رجوع|Return line|➖",
      "hydraulic_fan_motor|محرك مروحة هيدروليكي|Hydraulic fan motor|🌀", "oil_level_gauge|مؤشر مستوى الزيت|Oil level gauge|⛽",
      "pressure_relief_cartridge|خرطوشة تنفيس|Relief cartridge|🔺", "air_cylinder_small|أسطوانة هوائية صغيرة|Small air cylinder|💨",
      "air_manifold|مجمع هواء|Air manifold|💨", "air_hose_reel|بكرة خرطوم هواء|Air hose reel|💨",
      "pneumatic_grinder|جلاخة هوائية|Pneumatic grinder|💨", "pneumatic_hammer|مطرقة هوائية|Pneumatic hammer|💨",
      "impact_wrench_air|مفتاح صدمات هوائي|Air impact wrench|💨", "hydraulic_press_small|مكبس هيدروليكي صغير|Small hydraulic press|💧",
      "hydraulic_bottle_jack|رافعة زجاجة|Bottle jack|💧", "grease_press|مكبس شحم|Grease press|💧",
      "water_separator|فاصل ماء|Water separator|💧", "check_ball_valve|صمام كرة عدم رجوع|Ball check valve|🔺"]),
    ("engine", "🚗 محركات ومركبات", "🚗 Engines & vehicles",
     "قطعة محرك أو مركبة للتوضيح البصري؛ لا تمثل محاكاة احتراق حقيقية.",
     ["single_cyl_engine|محرك أسطوانة واحدة|Single-cylinder engine|🚗", "two_stroke_engine|محرك ثنائي الأشواط|Two-stroke engine|🚗",
      "four_stroke_engine|محرك رباعي الأشواط|Four-stroke engine|🚗", "diesel_injector_pump|مضخة حقن ديزل|Diesel injection pump|⛽",
      "spark_plug|شمعة إشعال|Spark plug|⚡", "ignition_coil|ملف إشعال|Ignition coil|⚡", "carburetor|مغذي وقود|Carburetor|⛽",
      "oil_dipstick|عصا قياس الزيت|Oil dipstick|📏", "gear_lever|ذراع تروس|Gear lever|🕹️",
      "wheel_rim|إطار معدني|Wheel rim|⭕", "tyre|إطار مطاطي|Tyre|⭕", "brake_pad_set|طقم تيل فرامل|Brake pad set|🛑",
      "brake_rotor_vented|قرص فرامل مهوّى|Vented brake rotor|🛑", "radiator_hose|خرطوم مشعاع|Radiator hose|➰",
      "water_pump_auto|مضخة مياه سيارة|Car water pump|💧", "alternator_belt|سير مولد|Alternator belt|➰",
      "car_battery|بطارية سيارة|Car battery|🔋", "exhaust_tip|نهاية عادم|Exhaust tip|💨",
      "catalytic_converter|محول حفاز|Catalytic converter|💨", "shock_strut|عمود ممتص صدمات|Shock strut|🔩",
      "drive_axle|محور دفع|Drive axle|🔩", "gear_stick_boot|غطاء ذراع التروس|Gear stick boot|🕹️"]),
    ("lift", "🏗️ رفع ومناولة", "🏗️ Lifting & handling",
     "معدة رفع أو مناولة للتوضيح البصري؛ لا تمثل حسابات حمل حقيقية.",
     ["crane_hook|خطاف رافعة|Crane hook|🪝", "tower_crane|رافعة برجية|Tower crane|🏗️", "overhead_crane|رافعة علوية|Overhead crane|🏗️",
      "gantry_crane|رافعة جسرية|Gantry crane|🏗️", "jib_crane|رافعة ذراعية|Jib crane|🏗️",
      "lifting_beam|عارضة رفع|Lifting beam|📏", "magnet_lifter|رافعة مغناطيسية|Magnet lifter|🧲",
      "vacuum_lifter|رافعة تفريغ|Vacuum lifter|💨", "pallet_jack|رافعة منصات يدوية|Pallet jack|🚜",
      "pallet|منصة تحميل|Pallet|📦", "forklift_mast|صاري رافعة شوكية|Forklift mast|🚜", "hand_trolley|عربة يد|Hand trolley|🛒",
      "drum_dolly|عربة براميل|Drum dolly|🛢️", "platform_truck|عربة منصة|Platform truck|🛒",
      "trolley_wheel|عجلة عربة|Trolley wheel|⭕", "chain_sling_set|طقم أحبال رفع|Sling set|⛓️",
      "rope_hoist|رافعة حبل|Rope hoist|🪢", "lifting_lug|أذن رفع|Lifting lug|🪝", "swivel_hook|خطاف دوار|Swivel hook|🪝",
      "load_cell_shackle|حلقة قياس حمل|Load cell shackle|⚖️", "scissor_table|طاولة مقصية|Scissor table|🪜",
      "ramp_platform|منحدر تحميل|Loading ramp|🪜"]),
    ("machine", "🏭 آلات الورشة", "🏭 Workshop machines",
     "آلة ورشة للتوضيح البصري؛ لا تمثل محاكاة تشغيل حقيقية.",
     ["milling_machine|فريزة|Milling machine|🏭", "shaper_machine|مكبس نحت|Shaper machine|🏭", "planer_machine|مسوّية|Planer machine|🏭",
      "surface_grinder|مجلخة أسطح|Surface grinder|🏭", "bench_drill|مثقاب طاولة|Bench drill|🏭", "radial_drill|مثقاب شعاعي|Radial drill|🏭",
      "bandsaw_machine|منشار شريطي|Band saw machine|🪚", "power_hacksaw|منشار حديد كهربائي|Power hacksaw|🪚",
      "guillotine_shear|مقص مقصلة|Guillotine shear|✂️", "router_table|طاولة روتر|Router table|🏭", "cnc_router|راوتر CNC|CNC router|🏭",
      "laser_cutter|قاطع ليزر|Laser cutter|🔴", "printer_3d|طابعة ثلاثية الأبعاد|3D printer|🖨️",
      "injection_molder|آلة حقن بلاستيك|Injection molding machine|🏭", "sand_blaster|رمّالة|Sand blaster|💨",
      "paint_sprayer|مرذاذ دهان|Paint sprayer|🎨", "parts_washer|غسالة قطع|Parts washer|🧼",
      "ultrasonic_cleaner|منظف بالموجات فوق الصوتية|Ultrasonic cleaner|🧼", "tumbling_machine|آلة تلميع دوارة|Tumbling machine|🏭",
      "lathe_bench|مخرطة طاولة|Bench lathe|🏭", "press_machine|مكبس ورشة|Workshop press|🏭", "air_compressor_small|ضاغط ورشة صغير|Small workshop compressor|💨"]),
    ("maint", "🧰 صيانة وسلامة", "🧰 Maintenance & safety",
     "عنصر صيانة أو سلامة للتوضيح البصري.",
     ["oil_can|مزيتة|Oil can|🛢️", "grease_cartridge|خرطوشة شحم|Grease cartridge|🧴", "drain_pan|حوض تفريغ زيت|Oil drain pan|🛢️",
      "funnel_tool|قمع|Funnel|🔻", "wire_brush|فرشاة سلكية|Wire brush|🧹", "parts_tray|صينية قطع|Parts tray|🧰",
      "magnetic_tray|صينية مغناطيسية|Magnetic tray|🧲", "creeper_board|لوح تحت السيارة|Creeper|🛹", "jack_stand|حامل رفع|Jack stand|🪜",
      "wheel_chock|وتد عجلة|Wheel chock|🛑", "safety_glasses|نظارة سلامة|Safety glasses|🥽", "ear_defenders|واقي أذن|Ear defenders|🎧",
      "work_gloves|قفازات عمل|Work gloves|🧤", "hi_vis_vest|سترة عاكسة|Hi-vis vest|🦺", "fire_extinguisher|طفاية حريق|Fire extinguisher|🧯",
      "first_aid_box|صندوق إسعاف|First aid box|🩹", "spill_kit|عدة تسرب|Spill kit|🧽", "lockout_tagout|قفل وعلامة أمان|Lockout tagout|🔒",
      "warning_sign|لوحة تحذير|Warning sign|⚠️", "eye_wash_station|محطة غسل عيون|Eye wash station|💧",
      "dust_mask|كمامة غبار|Dust mask|😷", "service_lamp|مصباح صيانة|Service lamp|💡"]),
]

# القوالب: (المعرّف، الاسم، EN، الرمز، الوصف، الوصف EN)
WS_TEMPLATES = [
    ("gears3", "علبة تروس", "Gearbox", "⚙️",
     "المحرك يدير أربعة تروس بأحجام مختلفة: الصغير يدور أسرع والكبير أبطأ. غيّر سرعة المحرك أو حجم أي ترس من الخصائص.",
     "The motor drives four gears of different sizes: small ones spin faster, big ones slower. Change motor speed or any gear size from Properties."),
    ("belt", "نقل بالحزام", "Belt drive", "➰",
     "المحرك يدير بكرة صغيرة وحزام ينقل الحركة إلى بكرة أكبر فتدور أبطأ بنفس الاتجاه.",
     "The motor turns a small pulley and a belt carries the motion to a bigger pulley, which turns slower in the same direction."),
    ("chain", "نقل بالسلسلة", "Chain drive", "⛓️",
     "المحرك يدير ترساً صغيراً وسلسلة تنقل الحركة إلى ترس كبير بنسبة نصفي القطر.",
     "The motor turns a small gear and a chain carries the motion to a big gear by the ratio of the radii."),
    ("flybelt", "حدافة بحزام", "Belt-driven flywheel", "🎡",
     "حزام يوصل المحرك بحدافة ثقيلة: تتسارع ببطء ولا تتوقف فجأة عند فصل الحركة.",
     "A belt links the motor to a heavy flywheel: it speeds up slowly and does not stop suddenly."),
    ("crank", "مرفق ومنزلق", "Crank-slider", "🔄",
     "المرفق يدور وذراع التوصيل يحوّل دورانه إلى حركة خطية ذهاباً وإياباً للمنزلق.",
     "The crank turns and the connecting rod converts its rotation to back-and-forth linear motion of the slider."),
    ("boxer", "محرك مكبسين متقابلين", "Opposed two-piston engine", "↔️",
     "مرفق واحد يحرك منزلقين متقابلين في الاتجاهين، مثل محرك البوكسر.",
     "One crank moves two opposed sliders, like a boxer engine."),
    ("rack", "ترس وجريدة", "Rack and pinion", "📏",
     "المحرك يدير ترساً يتعشق مع جريدة مسننة فتتحول حركته الدورانية إلى حركة خطية.",
     "The motor turns a pinion meshed with a rack, turning rotation into linear motion."),
    ("worm", "تخفيض بترس دودي", "Worm reduction", "🐛",
     "ترس دودي يعطي تخفيضاً كبيراً للسرعة بنسبة 1 : عدد أسنان الترس، ثم ترس ثان.",
     "A worm gives a large speed reduction of 1 : the gear's tooth count, then a second gear."),
    ("bevel", "تروس مخروطية", "Bevel gears", "📐",
     "ترسان مخروطيان لنقل الحركة بزاوية 90° ثم ترس عادي.",
     "Two bevel gears transmit motion at 90°, followed by a normal gear."),
    ("branch", "تفرّع الحركة", "Motion branching", "🔀",
     "ترس مركزي يوزع حركة المحرك على ثلاثة تروس في اتجاهات مختلفة.",
     "A central gear shares the motor's motion with three gears in different directions."),
    ("clutch", "نظام قابض", "Clutch system", "🔗",
     "قابض بين ترسين: افتح خصائصه وأوقف «متصل» ليُقطع انتقال الحركة عن الترس الأخير.",
     "A clutch between two gears: open its properties and turn off the engaged state to cut the motion to the last gear."),
    ("brake", "فرملة حدافة", "Flywheel brake", "🛑",
     "محرك وحدافة ووحدة فرامل: فعّل الفرامل من خصائصها فتتباطأ الحدافة بسرعة.",
     "A motor, a flywheel and a brake: activate the brake from its properties to slow the flywheel quickly."),
    ("hydro", "دائرة هيدروليكية", "Hydraulic circuit", "💧",
     "مضخة وصمام ومكبس يدفع منزلقاً حتى يضغط مفتاحاً حدياً. أغلق الصمام من خصائصه لإيقاف الدائرة.",
     "A pump, valve and piston push a slider until it presses a limit switch. Close the valve from its properties to stop the circuit."),
    ("actuator", "مشغل خطي ومنزلق", "Linear actuator slider", "➡️",
     "مشغل خطي يدفع منزلقاً بنابض إرجاع حتى يلمس مفتاحاً حدياً.",
     "A linear actuator pushes a spring-return slider until it touches a limit switch."),
    ("cam", "كامة وتابع", "Cam and follower", "🥚",
     "كامة لامركزية تدفع منزلقاً مع نابض إرجاع فيتحرك جيئة وذهاباً مع كل دورة.",
     "An eccentric cam pushes a spring-return slider back and forth on every turn."),
]


# ---- مجموعات قطع إضافية ----
WS_GROUPS += [
    ('cutting', '✂️ أدوات قطع وتشغيل', '✂️ Cutting & machining tools',
     'أداة قطع أو تشغيل للتوضيح البصري؛ لا تمثل عملية قطع حقيقية.',
     ['twist_drill|مثقاب لولبي|Twist drill bit|🔩', 'step_drill|مثقاب مدرّج|Step drill|🔩',
      'hole_saw|منشار ثقب|Hole saw|⭕', 'reamer_tool|مقشطة ثقوب|Reamer|🔩',
      'tap_tool|قلاووظ داخلي|Thread tap|🔩', 'die_threader|قلاووظ خارجي|Threading die|⭕',
      'countersink_bit|مثقاب غاطس|Countersink bit|🔻', 'boring_bar|عمود تجويف|Boring bar|📏',
      'turning_insert|إنسرت خراطة|Turning insert|◆', 'parting_blade|شفرة قطع مخرطة|Parting blade|📏',
      'knurling_tool|أداة تحزيز|Knurling tool|⚙️', 'center_drill|مثقاب تعيين مركز|Center drill|📍',
      'router_bit|سن راوتر|Router bit|🌀', 'slitting_saw|منشار شقّ|Slitting saw|⭕',
      'broach_tool|أداة سحب داخلي|Broach|📏', 'grinding_wheel_disc|حجر جلخ|Grinding wheel|⭕',
      'cutoff_wheel|قرص قطع|Cut-off wheel|⭕', 'flap_disc|قرص تلميع شرائحي|Flap disc|⭕',
      'carbide_tip|رأس كربيد|Carbide tip|◆', 'drill_chuck_key|ظرف مثقاب|Drill chuck|🔩',
      'morse_taper_sleeve|جلبة مورس|Morse taper sleeve|🔩', 'collet_set|طقم كولت|Collet set|⭕',
      'er_tool_holder|حامل أداة ER|ER tool holder|🔩', 'boring_head|رأس تجويف|Boring head|⭕']),
    ('fasten2', '🔩 مثبتات وإكسسوارات', '🔩 Fasteners & fittings',
     'مثبّت أو إكسسوار تركيب للتوضيح البصري.',
     ['stud_bolt|مسمار ساق|Stud bolt|🔩', 'u_bolt|مسمار U|U-bolt|➰',
      'carriage_bolt|مسمار عربة|Carriage bolt|🔩', 'flange_nut|صامولة بفلانشة|Flange nut|⬡',
      'nylon_nut|صامولة نايلون|Nylon insert nut|⬡', 'cap_nut|صامولة مقببة|Cap nut|⬡',
      'spring_washer|وردة نابضة|Spring washer|⭕', 'flat_washer|وردة مسطحة|Flat washer|⭕',
      'tooth_washer|وردة مسننة|Tooth lock washer|⭕', 'circlip_ring|حلقة تثبيت|Circlip|⭕',
      'e_clip_ring|حلقة E|E-clip|⭕', 'cotter_pin|دبوس شق|Cotter pin|📌',
      'hose_clamp|مشبك خرطوم|Hose clamp|⭕', 'cable_tie|رباط كابل|Cable tie|➰',
      'self_tapping_screw|مسمار ذاتي القلاووظ|Self-tapping screw|🔩', 'wood_screw|مسمار خشب|Wood screw|🔩',
      'drywall_anchor|رولبلج|Wall plug|🔩', 'pop_rivet_nut|صامولة برشام|Rivet nut|⬡',
      'spring_pin_clip|مشبك نابض|Spring clip|📎', 'snap_hook|خطاف سريع|Snap hook|🪝',
      'eye_nut|صامولة حلقية|Eye nut|⭕', 'hex_standoff|فاصل سداسي|Hex standoff|⬡',
      'captive_screw|مسمار محتجز|Captive screw|🔩']),
    ('pipes2', '🚰 أنابيب وصمامات إضافية', '🚰 More pipes & valves',
     'وصلة أو صمام للتوضيح البصري؛ للدائرة الفعلية استخدم المضخة والصمام والمكبس.',
     ['pipe_elbow_90|كوع 90 درجة|90° elbow|➰', 'pipe_cross|وصلة صليب|Pipe cross|➕',
      'pipe_cap|سدادة أنبوب|Pipe cap|⭕', 'pipe_nipple|نبل أنبوب|Pipe nipple|📏',
      'ball_valve_manual|صمام كروي يدوي|Manual ball valve|🔺', 'globe_valve|صمام كروي الجسم|Globe valve|🔺',
      'swing_check_valve|صمام عدم رجوع مرجحي|Swing check valve|🔺', 'y_strainer|مصفاة Y|Y-strainer|🧲',
      'flange_pair|زوج شفات|Flange pair|⭕', 'flexible_hose|خرطوم مرن|Flexible hose|➰',
      'pressure_transmitter|مرسل ضغط|Pressure transmitter|⏲️', 'steam_trap|مصيدة بخار|Steam trap|♨️',
      'valve_manifold_block|كتلة صمامات|Valve manifold block|🧱',
      'pipe_clamp_clevis|مشبك أنبوب|Pipe clamp|⭕',
      'expansion_tank_small|خزان تمدد صغير|Small expansion tank|🛢️']),
    ('electric2', '⚡ كهرباء وتحكم', '⚡ Electrical & control',
     'عنصر كهربائي أو تحكم للتوضيح البصري؛ لا يُنتج إشارات حقيقية.',
     ['contactor|ملامس كهربائي|Contactor|⚡', 'relay_box|علبة ريليه|Relay box|🔌',
      'vfd_drive|محول تردد|VFD drive|📟', 'circuit_breaker|قاطع دائرة|Circuit breaker|🔌',
      'estop_button|زر طوارئ|Emergency stop|🛑', 'push_button_station|محطة أزرار|Push-button station|🔘',
      'servo_motor_ac|محرك سيرفو|Servo motor|⚙️', 'gear_motor|محرك بمخفض|Gear motor|⚙️',
      'small_transformer|محول صغير|Small transformer|🔌', 'terminal_block|مشبك أطراف|Terminal block|🔌',
      'cable_gland|مدخل كابل|Cable gland|🔌', 'junction_box|علبة توصيل|Junction box|📦',
      'power_strip|مشترك كهرباء|Power strip|🔌', 'battery_charger|شاحن بطارية|Battery charger|🔋',
      'solar_panel_small|لوح شمسي صغير|Small solar panel|☀️',
      'thermal_overload|حماية حرارية|Thermal overload|🌡️', 'plc_unit|وحدة PLC|PLC unit|📟',
      'hmi_panel|شاشة HMI|HMI panel|🖥️', 'motor_starter|بادئ محرك|Motor starter|⚡',
      'signal_tower|برج إشارة|Signal tower|🚦', 'speed_potentiometer|مقاومة متغيرة|Speed potentiometer|🎛️']),
    ('material', '🧱 خامات ومقاطع', '🧱 Stock & profiles',
     'خامة أو مقطع معدني للتوضيح البصري عند تصميم الورشة.',
     ['steel_plate|صفيحة فولاذ|Steel plate|⬛', 'round_bar|سيخ دائري|Round bar|📏',
      'square_tube|ماسورة مربعة|Square tube|⬜', 'angle_iron|زاوية حديد|Angle iron|📐',
      'channel_bar|قطاع U|Channel bar|📏', 'flat_bar|حديد مفلطح|Flat bar|📏',
      'sheet_roll|لفة صاج|Sheet roll|🧻', 'wire_coil|لفة سلك|Wire coil|➰',
      'round_pipe_stock|ماسورة دائرية|Round pipe stock|⭕', 'brass_rod|قضيب نحاس أصفر|Brass rod|📏',
      'copper_pipe|أنبوب نحاس|Copper pipe|➰', 'hex_bar|سيخ سداسي|Hex bar|⬡',
      'steel_billet|بيليت فولاذ|Steel billet|⬛', 'casting_blank|قطعة سباكة خام|Casting blank|🧱',
      'forging_blank|قطعة حدادة خام|Forging blank|⚒️', 'plywood_sheet|لوح خشب|Plywood sheet|🟫',
      'rubber_sheet|صفيحة مطاط|Rubber sheet|⬛', 'gear_blank|قرص ترس خام|Gear blank|⭕',
      'aluminum_plate|صفيحة ألمنيوم|Aluminum plate|⬜', 'stainless_tube|أنبوب ستانلس|Stainless tube|⭕']),
    ('hand2', '🪛 أدوات يدوية إضافية', '🪛 More hand tools',
     'أداة يدوية للتوضيح البصري؛ حرّكها وغيّر حجمها من الخصائص.',
     ['bolt_cutter|قاطع مسامير|Bolt cutter|✂️', 'tin_snips|مقص صفيح|Tin snips|✂️',
      'pry_bar|عتلة|Pry bar|📏', 'nail_puller|ساحب مسامير|Nail puller|🔧',
      'ball_peen_hammer|مطرقة كروية|Ball-peen hammer|🔨',
      'dead_blow_hammer|مطرقة بلا ارتداد|Dead-blow hammer|🔨',
      'torque_screwdriver|مفك عزم|Torque screwdriver|🪛', 'nut_driver|مفتاح صواميل|Nut driver|🪛',
      'torx_key|مفتاح نجمي|Torx key|🔧', 'hex_key_set|طقم مفاتيح ألن|Hex key set|🔧',
      'pipe_cutter|قاطع أنابيب|Pipe cutter|✂️', 'hand_drill|مثقاب يدوي|Hand drill|🔧',
      'rivet_gun|مسدس برشام|Rivet gun|🔫', 'caulk_gun|مسدس سيليكون|Caulk gun|🔫',
      'heat_gun|مسدس حرارة|Heat gun|🔥', 'soldering_iron|كاوية لحام|Soldering iron|🔥',
      'glue_gun|مسدس غراء|Glue gun|🔫', 'utility_knife|سكين حادة|Utility knife|🔪',
      'c_clamp|مشبك C|C-clamp|🗜️', 'bar_clamp|مشبك قضيبي|Bar clamp|🗜️',
      'spring_clamp|مشبك زنبركي|Spring clamp|🗜️', 'pickup_magnet|مغناطيس التقاط|Pickup magnet|🧲',
      'inspection_mirror|مرآة فحص|Inspection mirror|🪞', 'wrench_rack|حامل مفاتيح|Wrench rack|🧰']),
    ('power2', '🔌 عدة كهربائية محمولة', '🔌 Power tools',
     'عدة كهربائية للتوضيح البصري؛ لا تمثل تشغيلاً حقيقياً.',
     ['angle_grinder|جلاخة يدوية|Angle grinder|🔌', 'cordless_drill|دريل لاسلكي|Cordless drill|🔋',
      'impact_driver|مفك صدمات|Impact driver|🔋', 'jigsaw_tool|منشار ترددي|Jigsaw|🪚',
      'circular_saw|منشار دائري|Circular saw|🪚', 'recip_saw|منشار سيفي|Reciprocating saw|🪚',
      'orbital_sander|صنفرة مدارية|Orbital sander|🧽', 'belt_sander|صنفرة سير|Belt sander|🧽',
      'rotary_tool|أداة دوارة صغيرة|Rotary tool|🌀', 'electric_planer|مسوّاة كهربائية|Electric planer|🪚',
      'rotary_hammer|مطرقة دوارة|Rotary hammer|🔨', 'bench_grinder|مجلخة طاولة|Bench grinder|⚙️',
      'polisher_buffer|آلة تلميع|Polisher|✨', 'nail_gun|مسدس مسامير|Nail gun|🔫',
      'air_ratchet|سقاطة هوائية|Air ratchet|💨', 'electric_screwdriver|مفك كهربائي|Electric screwdriver|🪛',
      'mixer_drill|خلاط دريل|Mixer drill|🌀', 'extension_reel|بكرة وصلة كهرباء|Extension reel|🔌',
      'drill_stand|حامل مثقاب|Drill stand|🛠️', 'battery_pack_tool|بطارية عدة|Tool battery pack|🔋']),
    ('plastic', '🧪 قوالب وتشكيل ونجارة', '🧪 Molding, forming & woodwork',
     'آلة أو جزء قالب للتوضيح البصري؛ لا تمثل عملية تصنيع حقيقية.',
     ['vacuum_former|آلة تشكيل بالتفريغ|Vacuum former|🏭', 'small_extruder|بثاق صغير|Small extruder|🏭',
      'blow_molder|آلة نفخ بلاستيك|Blow molder|🏭',
      'rotational_molder|آلة تشكيل دوراني|Rotational molder|🏭',
      'hot_wire_cutter|قاطع سلك ساخن|Hot-wire cutter|🔥', 'plastic_welder|لحام بلاستيك|Plastic welder|🔥',
      'filament_spool|بكرة خيط طباعة|Filament spool|🧵', 'resin_printer|طابعة راتنج|Resin printer|🖨️',
      'mold_base|قاعدة قالب|Mold base|🧱', 'cavity_insert|إدخال تجويف|Cavity insert|⬛',
      'ejector_pin|دبوس طرد|Ejector pin|📌', 'sprue_bush|جلبة مدخل|Sprue bushing|🔩',
      'cooling_plate|لوح تبريد قالب|Cooling plate|❄️', 'mold_clamp|مشبك قالب|Mold clamp|🗜️',
      'compression_press|مكبس ضغط|Compression press|🏭', 'laminating_press|مكبس تغليف|Laminating press|🏭',
      'edge_bander|آلة لصق حواف|Edge bander|🏭', 'panel_saw|منشار ألواح|Panel saw|🪚',
      'wood_lathe|مخرطة خشب|Wood lathe|🏭', 'thickness_planer|مسوّية سماكة|Thickness planer|🏭',
      'jointer_machine|آلة تسوية حواف|Jointer|🏭', 'dust_collector|مجمع غبار|Dust collector|💨',
      'glue_press|مكبس غراء|Glue press|🗜️']),
    ('hvac', '❄️ تبريد وتكييف ومياه', '❄️ HVAC & water',
     'عنصر تبريد أو مياه للتوضيح البصري؛ لا يمثل دورة حقيقية.',
     ['scroll_compressor|ضاغط سكرول|Scroll compressor|❄️', 'condenser_coil|ملف مكثف|Condenser coil|❄️',
      'evaporator_coil|ملف مبخر|Evaporator coil|❄️', 'expansion_valve_ac|صمام تمدد|Expansion valve|🔺',
      'refrigerant_gauge|مقياس غاز تبريد|Refrigerant gauge|⏲️', 'blower_wheel|عجلة نفخ|Blower wheel|🌀',
      'air_duct|مجرى هواء|Air duct|➖', 'duct_damper|ضلفة تحكم هواء|Duct damper|🔺',
      'vfd_fan|مروحة بمحول تردد|VFD fan|🌀', 'cooling_tower_fill|حشوة برج تبريد|Cooling tower fill|🧱',
      'heat_pump_unit|مضخة حرارية|Heat pump|♨️', 'tank_float_valve|صمام عوامة خزان|Tank float valve|💧',
      'booster_pump_set|مجموعة رفع ضغط|Booster pump set|💧', 'pressure_tank|خزان ضغط|Pressure tank|🛢️',
      'water_filter_housing|بيت فلتر مياه|Water filter housing|💧',
      'ro_membrane|غشاء تناضح عكسي|RO membrane|💧', 'softener_tank|خزان تليين|Softener tank|🛢️',
      'chiller_unit|وحدة تبريد مياه|Chiller unit|❄️', 'fan_coil_unit|وحدة مروحة ملف|Fan coil unit|❄️',
      'thermostat_valve|صمام ثرموستات|Thermostatic valve|🌡️']),
    ('auto2', '🚙 قطع سيارات إضافية', '🚙 More automotive parts',
     'قطعة سيارة للتوضيح البصري؛ لا تمثل محاكاة احتراق أو قيادة حقيقية.',
     ['timing_belt_auto|سير توقيت|Timing belt|➰', 'timing_chain_set|طقم جنزير توقيت|Timing chain set|⛓️',
      'camshaft_auto|عمود كامات|Camshaft|🔩', 'crankshaft_auto|عمود مرفق سيارة|Crankshaft|🔩',
      'rocker_arm_auto|ذراع روكر|Rocker arm|📏', 'piston_ring_set|طقم شنابر|Piston ring set|⭕',
      'con_rod_auto|ذراع توصيل سيارة|Connecting rod|📏', 'oil_pump_auto|مضخة زيت محرك|Engine oil pump|🛢️',
      'air_filter_box|علبة فلتر هواء|Air filter box|💨',
      'oil_filter_spin|فلتر زيت لولبي|Spin-on oil filter|🛢️', 'clutch_disc|دسك قابض|Clutch disc|⭕',
      'auto_flywheel|حدافة سيارة|Auto flywheel|⭕', 'tie_rod_end|رأس عصا توجيه|Tie rod end|🔩',
      'coil_spring_auto|نابض ملفوف|Coil spring|➰', 'sway_bar|عمود توازن|Sway bar|📏',
      'power_steering_pump|مضخة توجيه|Power steering pump|💧', 'alternator_unit|دينامو|Alternator|⚡',
      'turbo_unit|شاحن توربيني|Turbo unit|🌀', 'lug_nut|صامولة عجلة|Lug nut|⬡',
      'thermostat_auto|ثرموستات محرك|Engine thermostat|🌡️']),
    ('storage', '📦 تخزين وتنظيم الورشة', '📦 Shop storage & layout',
     'عنصر تنظيم أو تخزين لتخطيط مساحة الورشة بصرياً.',
     ['shelf_rack|رف تخزين|Storage rack|📚', 'bin_box|صندوق قطع|Parts bin|📦',
      'drawer_unit|وحدة أدراج|Drawer unit|🗄️', 'pegboard|لوح تعليق عدة|Pegboard|🔲',
      'tool_chest_roll|عربة عدة|Rolling tool chest|🧰', 'wall_rack|حامل جداري|Wall rack|🔲',
      'steel_locker|خزانة معدنية|Steel locker|🗄️', 'parts_cabinet|خزانة قطع صغيرة|Parts cabinet|🗄️',
      'drum_rack|حامل براميل|Drum rack|🛢️', 'gas_cylinder_rack|حامل أسطوانات غاز|Gas cylinder rack|🧯',
      'flammable_cabinet|خزانة سوائل قابلة للاشتعال|Flammable cabinet|🔥',
      'work_light_stand|حامل إنارة|Work light stand|💡', 'vise_stand|قاعدة ملزمة|Vise stand|🛠️',
      'anti_fatigue_mat|سجادة مريحة|Anti-fatigue mat|🟫', 'floor_marking|خطوط أرضية|Floor marking|➖',
      'bollard_post|عمود حماية|Bollard|🚧', 'wheel_stop|مصد عجلات|Wheel stop|🚧',
      'trash_bin_shop|سلة مهملات|Waste bin|🗑️', 'bench_stool|كرسي ورشة|Shop stool|🪑']),
]

# ---- قوالب إضافية ----
WS_TEMPLATES += [
    ('speedup', 'زيادة سرعة بالتروس', 'Speed-up gear train', '⏩',
     'المحرك يدير ترساً كبيراً ثم أصغر فأصغر: كل ترس أصغر يدور أسرع من سابقه، فتتضاعف السرعة في آخر الصف.',
     'The motor turns a big gear, then smaller and smaller ones: each smaller gear spins faster, so speed multiplies at the end.'),
    ('gear_same', 'ترس وسيط (نفس الاتجاه)', 'Idler gear (same direction)', '🔁',
     'ثلاثة تروس متساوية بعد المحرك: الترس الوسيط يعكس الاتجاه مرتين فيدور الأخير بنفس اتجاه الأول وبنفس السرعة.',
     'Three equal gears after the motor: the idler flips direction twice, so the last gear turns the same way and speed as the first.'),
    ('belt2', 'حزامان بخطوتين', 'Two-stage belt drive', '➰',
     'بكرة صغيرة تدير بكرة كبيرة بحزام ثم تدير بكرة صغيرة أخرى بحزام ثانٍ: تخفيض ثم زيادة سرعة.',
     'A small pulley drives a big one by belt, which drives another small one by a second belt: reduction then speed-up.'),
    ('chain2', 'سلسلتان بخطوتين', 'Two-stage chain drive', '⛓️',
     'ترس صغير يدير ترساً كبيراً بسلسلة ثم ترساً صغيراً بسلسلة ثانية؛ تتغير السرعة بنسبة نصفي القطر في كل خطوة.',
     'A small gear drives a big one by chain, then a small one by a second chain; speed changes by the radius ratio at each stage.'),
    ('flybrake', 'حدافة بحزام مع فرامل', 'Belt flywheel with brake', '🛑',
     'محرك وحزام وحدافة ثقيلة مع وحدة فرامل: فعّل الفرامل من خصائصها وراقب كيف تتباطأ الحدافة الثقيلة.',
     'A motor, belt and heavy flywheel with a brake unit: activate the brake from its properties and watch the heavy flywheel slow down.'),
    ('twin_cam', 'كامتان بإزاحتين مختلفتين', 'Twin cams, different lift', '🥚',
     'كامتان بإزاحة لامركزية مختلفة تدفعان منزلقين: الإزاحة الأكبر تعطي شوطاً أطول للمنزلق.',
     'Two cams with different eccentricity push two sliders: more eccentricity gives the slider a longer stroke.'),
    ('twin_crank', 'مرفقان بشوطين مختلفين', 'Twin cranks, different stroke', '🔄',
     'مرفقان بطولين مختلفين يحركان منزلقين: المرفق الأطول يعطي شوطاً أكبر للمنزلق.',
     'Two cranks of different lengths move two sliders: the longer crank gives a longer stroke.'),
    ('pendulums', 'بندولات بأطوال مختلفة', 'Pendulums of different lengths', '🕰️',
     'ثلاثة بندولات بأطوال مختلفة: كلما زاد الطول زادت الفترة الزمنية للتأرجح.',
     'Three pendulums of different lengths: the longer the pendulum, the longer its swing period.'),
    ('springs', 'نوابض بثوابت مختلفة', 'Springs with different stiffness', '➰',
     'ثلاثة نوابض بثوابت مرونة مختلفة: النابض الأقسى يهتز أسرع وبسعة أقل.',
     'Three springs with different stiffness: the stiffer spring oscillates faster with a smaller swing.'),
    ('drop_test', 'اختبار سقوط الأجسام', 'Drop test', '⬇️',
     'كرات وثقل بأحجام مختلفة تسقط معاً من نفس الارتفاع؛ غيّر قيمة g من أعلى الشاشة وقارن السقوط.',
     'Balls and a weight of different sizes drop together from the same height; change g at the top and compare.'),
    ('hydro_twin', 'دائرتان هيدروليكيتان', 'Twin hydraulic circuits', '💧',
     'دائرتان متوازيتان بمضختين وصمامين ومكبسين: أغلق صمام إحداهما لإيقافها وتبقى الأخرى تعمل.',
     'Two parallel circuits with two pumps, valves and pistons: close one valve to stop that circuit while the other keeps running.'),
    ('actuator_pair', 'مشغلان خطيان متوازيان', 'Parallel linear actuators', '➡️',
     'مشغلان خطيان بطولين مختلفين يدفعان منزلقين حتى يلمسا مفتاحين حديين.',
     'Two linear actuators of different length push two sliders until they touch two limit switches.'),
    ('worm_chain', 'تخفيض دودي ثم سلسلة', 'Worm reduction then chain', '🐛',
     'ترس دودي يعطي تخفيضاً كبيراً ثم سلسلة تنقل الحركة إلى ترس آخر: تخفيض مركب من نوعين مختلفين.',
     'A worm gives a big reduction, then a chain carries the motion to another gear: a compound reduction of two kinds.'),
]


# ---- مجموعات قطع إضافية ----
WS_GROUPS += [
    ('gears2', '⚙️ تروس وأعمدة متنوعة', '⚙️ Gear & shaft varieties',
     'ترس أو عمود للتوضيح البصري؛ للمحاكاة الفعلية استخدم الترس والحزام والسلسلة.',
     ['herringbone_gear|ترس سهمي|Herringbone gear|⚙️', 'internal_ring_gear|ترس داخلي|Internal ring gear|⭕',
      'spline_shaft|عمود مجرّى|Spline shaft|📏', 'miter_gear|ترس ميتر|Miter gear|📐',
      'pin_gear|ترس دبابيس|Pin gear|⚙️', 'lantern_gear|ترس فانوسي|Lantern gear|🏮',
      'sector_gear|ترس قطاعي|Sector gear|◔', 'worm_shaft|عمود دودي|Worm shaft|🐛',
      'gear_shaft_combo|عمود بترس|Gear shaft|🔩', 'keyed_shaft|عمود بخابور|Keyed shaft|🔩',
      'crank_pin|مسمار مرفق|Crank pin|📍', 'splined_coupling|وصلة مجرّاة|Splined coupling|🔗',
      'timing_belt_pulley|بكرة سير توقيت|Timing belt pulley|⚙️',
      'multi_groove_pulley|بكرة متعددة المجاري|Multi-groove pulley|⚙️',
      'crowned_pulley|بكرة محدبة|Crowned pulley|⚙️', 'sprocket_hub|محور مسنن سلسلة|Sprocket hub|⚙️',
      'gear_rack_pair|زوج ترس وجريدة|Gear-rack pair|📏', 'bevel_pair_set|زوج مخروطي|Bevel pair set|📐',
      'gear_train_frame|إطار قطار تروس|Gear train frame|🧱']),
    ('spring2', '➰ نوابض وتخميد ومطاط', '➰ Springs, damping & rubber',
     'نابض أو عنصر تخميد للتوضيح البصري.',
     ['tension_spring|نابض شد|Extension spring|➰',
      'constant_force_spring|نابض قوة ثابتة|Constant-force spring|🧻',
      'clock_spring|نابض ساعة|Clock spring|🌀', 'leaf_spring_stack|حزمة نوابض ورقية|Leaf spring stack|➰',
      'rubber_bushing|جلبة مطاط|Rubber bushing|⭕',
      'rubber_mount_block|كتلة تثبيت مطاطية|Rubber mount block|⬛',
      'polyurethane_bumper|مصد بولي يوريثان|Polyurethane bumper|⬛', 'foam_pad|وسادة إسفنج|Foam pad|⬜',
      'air_spring|نابض هوائي|Air spring|💨', 'viscous_damper|مخمّد لزج|Viscous damper|💧',
      'tuned_mass_damper|مخمّد كتلة مضبوطة|Tuned mass damper|⚖️',
      'friction_damper|مخمّد احتكاكي|Friction damper|🛑', 'spring_plunger|مكبس نابضي|Spring plunger|📌',
      'detent_ball|كرة تثبيت|Detent ball|⚪', 'bellville_stack|رصة صحون|Belleville stack|⭕']),
    ('foundry', '🔥 سباكة ومعالجة حرارية', '🔥 Foundry & heat treatment',
     'معدة سباكة أو معالجة حرارية للتوضيح البصري؛ لا تمثل عملية حقيقية.',
     ['induction_furnace|فرن حثي|Induction furnace|🔥', 'crucible_pot|بودقة|Crucible|🏺',
      'ladle_pour|مغرفة صب|Pouring ladle|🥄', 'sand_mold_box|صندوق قالب رملي|Sand mold box|🧱',
      'core_box|صندوق قلب سباكة|Core box|🧱', 'pattern_plate|لوح نموذج|Pattern plate|⬛',
      'riser_sprue|مدخل صب|Sprue & riser|🔻', 'tempering_oven|فرن تطبيع|Tempering oven|♨️',
      'quench_tank|حوض تبريد سريع|Quench tank|💧', 'annealing_furnace|فرن تلدين|Annealing furnace|♨️',
      'carburizing_box|صندوق كربنة|Carburizing box|📦', 'hardening_fixture|عدة تصليد|Hardening fixture|🧱',
      'tongs_forge|ملقط حدادة|Forge tongs|🗜️', 'swage_block|كتلة تشكيل|Swage block|⬛',
      'power_hammer|مطرقة قدرة|Power hammer|🔨', 'drop_forge_die|قالب مطرقة سقوط|Drop forge die|⬛',
      'die_cast_machine|آلة سباكة ضغط|Die-casting machine|🏭',
      'centrifugal_caster|آلة سباكة طرد مركزي|Centrifugal caster|🏭',
      'shot_blast_cabinet|كابينة رمل|Shot blast cabinet|💨',
      'thermocouple_probe|مجس حرارة|Thermocouple probe|🌡️', 'pyrometer|مقياس حرارة عالية|Pyrometer|🌡️',
      'refractory_brick|طوب حراري|Refractory brick|🧱']),
    ('finish', '🎨 دهان وتشطيب', '🎨 Painting & finishing',
     'معدة دهان أو تشطيب للتوضيح البصري.',
     ['spray_booth|كابينة رش|Spray booth|🎨', 'powder_gun|مسدس بودرة|Powder coating gun|🔫',
      'curing_oven|فرن تجفيف|Curing oven|♨️', 'paint_mixer|خلاط دهان|Paint mixer|🌀',
      'paint_gun_hvlp|مسدس دهان HVLP|HVLP spray gun|🔫',
      'airless_sprayer|مرذاذ بدون هواء|Airless sprayer|💨', 'paint_pot|وعاء ضغط دهان|Paint pressure pot|🛢️',
      'masking_stand|حامل شريط لاصق|Masking stand|🧻', 'sanding_block|قالب صنفرة|Sanding block|🧽',
      'buffing_wheel|عجلة تلميع|Buffing wheel|⭕', 'polishing_motor|محرك تلميع|Polishing motor|⚙️',
      'degreasing_tank|حوض إزالة شحوم|Degreasing tank|🧼', 'pickling_tank|حوض تنظيف حمضي|Pickling tank|🧪',
      'electroplating_tank|حوض طلاء كهربائي|Electroplating tank|⚡',
      'anodizing_tank|حوض أنودة|Anodizing tank|⚡', 'rinse_station|محطة غسيل|Rinse station|💧',
      'drying_rack|حامل تجفيف|Drying rack|🔲', 'paint_hanger|علاقة دهان|Paint hanger|🪝',
      'touch_up_pen|قلم ترميم|Touch-up pen|🖊️',
      'thickness_coating_gauge|مقياس سماكة طلاء|Coating thickness gauge|📏']),
    ('agri2', '🚜 زراعة ومعدات ثقيلة', '🚜 Agriculture & heavy equipment',
     'معدة زراعية أو ثقيلة للتوضيح البصري؛ لا تمثل حسابات حقيقية.',
     ['tractor_body|جرار|Tractor|🚜', 'plow_unit|محراث|Plow unit|🚜', 'seed_planter|بذّارة|Seed planter|🌱',
      'combine_header|رأس حصادة|Combine header|🌾', 'baler_unit|مكبس تبن|Baler|🌾',
      'hay_rake|مشط قش|Hay rake|🌾', 'sprayer_boom|ذراع رش|Sprayer boom|💦',
      'irrigation_pump_set|مجموعة ضخ ري|Irrigation pump set|💧', 'grain_auger|لولب حبوب|Grain auger|🌀',
      'silo_unloader|مفرغ صومعة|Silo unloader|🌾', 'excavator_bucket|جاروف حفارة|Excavator bucket|🚧',
      'excavator_boom|ذراع حفارة|Excavator boom|🏗️', 'bulldozer_blade|شفرة بلدوزر|Bulldozer blade|🚧',
      'loader_bucket|جاروف لودر|Loader bucket|🚧', 'dump_bed|صندوق قلاب|Dump bed|🚚',
      'hydraulic_breaker|مطرقة هيدروليكية|Hydraulic breaker|🔨',
      'concrete_mixer_drum|طبل خلاطة خرسانة|Concrete mixer drum|🌀',
      'concrete_pump_boom|ذراع مضخة خرسانة|Concrete pump boom|🏗️',
      'road_roller_drum|أسطوانة مدحلة|Road roller drum|⭕', 'track_link_set|وصلات جنزير|Track link set|⛓️',
      'crusher_jaw|فك كسارة|Crusher jaw|🪨', 'hopper_feeder|مغذي قادوس|Hopper feeder|🔻']),
    ('marine2', '⚓ بحري وطيران', '⚓ Marine & aviation',
     'قطعة بحرية أو جوية للتوضيح البصري؛ لا تمثل محاكاة ملاحة أو طيران.',
     ['ship_propeller_blade|ريشة مروحة سفينة|Ship propeller blade|⚓', 'stern_tube|أنبوب ذيل|Stern tube|📏',
      'rudder_stock|عمود دفة|Rudder stock|📏', 'deck_winch|ونش سطح|Deck winch|⚓',
      'capstan_drum|أسطوانة كابستان|Capstan|⚓', 'bilge_pump|مضخة قاع|Bilge pump|💧',
      'ballast_valve|صمام توازن|Ballast valve|🔺',
      'sea_chest_strainer|مصفاة مدخل مياه|Sea chest strainer|🧲',
      'engine_room_gauge|مقياس غرفة محركات|Engine room gauge|⏲️',
      'davit_arm|ذراع إنزال قوارب|Davit arm|🏗️', 'mooring_bollard|حامل ربط|Mooring bollard|⚓',
      'fairlead|موجه حبل|Fairlead|⭕', 'aircraft_propeller|مروحة طائرة|Aircraft propeller|✈️',
      'landing_gear_strut|عمود هبوط طائرة|Landing gear strut|✈️',
      'flap_actuator|مشغل جنيح|Flap actuator|✈️', 'aileron_linkage|وصلة جنيح|Aileron linkage|🔗',
      'turbofan_blade|ريشة توربوفان|Turbofan blade|🌀', 'jet_nozzle|فوهة نفاثة|Jet nozzle|🚀',
      'fuel_tank_wing|خزان وقود جناح|Wing fuel tank|⛽',
      'helicopter_rotor_head|رأس دوار مروحية|Helicopter rotor head|🚁',
      'swashplate|صفيحة مائلة|Swashplate|⭕', 'pitot_tube|أنبوب بيتو|Pitot tube|📏']),
    ('testing', '🔬 اختبار مواد ومعامل', '🔬 Material testing & labs',
     'جهاز اختبار للتوضيح البصري؛ لا ينتج قراءات حقيقية.',
     ['tensile_tester|جهاز شد|Tensile tester|🔬',
      'compression_tester_mat|جهاز اختبار ضغط|Compression test machine|🔬',
      'impact_tester|جهاز صدمة شاربي|Charpy impact tester|🔨', 'fatigue_tester|جهاز كلال|Fatigue tester|🔄',
      'rockwell_tester|صلادة روكويل|Rockwell tester|🔬', 'brinell_tester|صلادة برينل|Brinell tester|🔬',
      'microscope_metal|مجهر معادن|Metallurgical microscope|🔬',
      'specimen_grinder|مجلخة عينات|Specimen grinder|⭕', 'specimen_mount|مثبّت عينات|Specimen mount|🧱',
      'extensometer|مقياس استطالة|Extensometer|📏', 'torsion_tester|جهاز اختبار لي|Torsion tester|🔄',
      'bend_tester|جهاز اختبار ثني|Bend tester|📐', 'vibration_table|طاولة اهتزاز|Vibration table|📳',
      'thermal_chamber|غرفة حرارية|Thermal chamber|🌡️',
      'salt_spray_chamber|غرفة رذاذ ملحي|Salt spray chamber|🧂',
      'ultrasonic_flaw|كاشف عيوب بالموجات|Ultrasonic flaw detector|📡',
      'magnetic_particle|كاشف جسيمات مغناطيسية|Magnetic particle tester|🧲',
      'dye_penetrant_kit|عدة سائل نافذ|Dye penetrant kit|🧪',
      'xray_cabinet|كابينة أشعة سينية|X-ray cabinet|☢️', 'load_frame|إطار تحميل|Load frame|🧱',
      'lab_balance|ميزان مختبر|Lab balance|⚖️', 'data_logger|مسجل بيانات|Data logger|📟']),
    ('lube2', '🛢️ تشحيم وسوائل', '🛢️ Lubrication & fluids',
     'عنصر تشحيم أو سوائل للتوضيح البصري.',
     ['lube_distributor|موزع تشحيم|Lube distributor|🔀', 'oil_mist_unit|وحدة رذاذ زيت|Oil mist unit|💨',
      'drip_oiler|مزيتة تنقيط|Drip oiler|💧', 'wick_oiler|مزيتة فتيل|Wick oiler|🕯️',
      'oil_bath_housing|بيت حمام زيت|Oil bath housing|🛢️', 'coolant_pump|مضخة سائل تبريد|Coolant pump|💧',
      'mist_coolant_nozzle|فوهة رذاذ تبريد|Mist coolant nozzle|💨', 'oil_skimmer|كاشط زيت|Oil skimmer|🧽',
      'filter_paper_roll|لفة ورق ترشيح|Filter paper roll|🧻', 'oil_drum_pump|مضخة براميل زيت|Drum pump|🛢️',
      'oil_dispenser_reel|موزع زيت بمقصورة|Oil dispenser reel|🛢️',
      'waste_oil_tank|خزان زيت مستعمل|Waste oil tank|🛢️', 'viscosity_cup|كأس لزوجة|Viscosity cup|🥤',
      'oil_analysis_kit|عدة تحليل زيت|Oil analysis kit|🧪',
      'flow_indicator_oil|مؤشر تدفق زيت|Oil flow indicator|💧', 'breather_cap|غطاء تهوية|Breather cap|⭕',
      'magnetic_drain_plug|سدادة تصريف مغناطيسية|Magnetic drain plug|🧲']),
    ('robot2', '🤖 روبوتات وأتمتة إضافية', '🤖 More robotics & automation',
     'عنصر أتمتة أو روبوت للتوضيح البصري؛ للمحاكاة الفعلية استخدم عناصر الروبوت الأساسية.',
     ['scara_arm|ذراع سكارا|SCARA arm|🤖', 'delta_robot|روبوت دلتا|Delta robot|🤖',
      'cartesian_gantry|روبوت ديكارتي|Cartesian gantry|🤖',
      'pick_place_head|رأس التقاط ووضع|Pick-and-place head|🤖',
      'suction_cup_set|طقم كؤوس شفط|Suction cup set|💨', 'parallel_jaw|فكّان متوازيان|Parallel jaw|🗜️',
      'soft_gripper|قابض مرن|Soft gripper|🖐️', 'force_torque_sensor|حساس قوة وعزم|Force-torque sensor|📡',
      'vision_camera|كاميرا رؤية|Vision camera|📷', 'barcode_scanner|قارئ باركود|Barcode scanner|📡',
      'rfid_reader|قارئ RFID|RFID reader|📡', 'safety_laser_scanner|ماسح ليزر أمان|Safety laser scanner|🔴',
      'agv_chassis|هيكل مركبة آلية|AGV chassis|🚗', 'palletizer_arm|ذراع تحميل منصات|Palletizer arm|🤖',
      'part_feeder_bowl|وعاء تغذية|Bowl feeder|🥣',
      'rotary_index_table|طاولة تقسيم دوارة|Rotary index table|⭕',
      'linear_module|وحدة خطية|Linear module|📏',
      'pneumatic_gripper_small|قابض هوائي صغير|Small pneumatic gripper|💨',
      'cable_chain_robot|سلسلة كابلات روبوت|Robot cable chain|⛓️',
      'robot_teach_pendant|وحدة تعليم روبوت|Teach pendant|🎛️',
      'conveyor_sorter|فارز ناقل|Conveyor sorter|🔀', 'cobot_base|قاعدة روبوت تعاوني|Cobot base|🤖']),
    ('clean2', '🧼 تنظيف وصناعة عامة', '🧼 Cleaning & general industry',
     'معدة تنظيف أو صناعة عامة للتوضيح البصري.',
     ['pressure_washer|غسالة ضغط|Pressure washer|💦', 'steam_cleaner|منظف بخار|Steam cleaner|♨️',
      'floor_scrubber|ماكينة تنظيف أرض|Floor scrubber|🧽',
      'industrial_vacuum|مكنسة صناعية|Industrial vacuum|💨', 'air_scrubber|منقي هواء|Air scrubber|💨',
      'dry_ice_blaster|منظف ثلج جاف|Dry ice blaster|❄️',
      'abrasive_blaster|آلة رمل كاشطة|Abrasive blaster|💨', 'wash_cabinet|كابينة غسيل|Wash cabinet|🧼',
      'labeling_machine|آلة لصق ملصقات|Labeling machine|🏷️',
      'strapping_tool|أداة ربط شرائط|Strapping tool|📦', 'stretch_wrapper|آلة تغليف|Stretch wrapper|📦',
      'carton_sealer|آلة إغلاق كراتين|Carton sealer|📦', 'bag_filler|آلة تعبئة أكياس|Bag filler|📦',
      'bottle_capper|آلة إغلاق قوارير|Bottle capper|🍾', 'filling_nozzle|فوهة تعبئة|Filling nozzle|💧',
      'weigh_scale_platform|ميزان منصة|Platform scale|⚖️', 'roller_table|طاولة بكرات|Roller table|⚙️',
      'turntable_pallet|قاعدة دوارة|Turntable|⭕', 'scissor_gate|بوابة مقصية|Scissor gate|🚧',
      'roll_up_door|باب رول|Roll-up door|🚪']),
]

# ---- قوالب إضافية ----
WS_TEMPLATES += [
    ('reduction3', 'تخفيض مزدوج بالتروس', 'Double gear reduction', '⏬',
     'المحرك يدير ترساً صغيراً يتعشق بكبير، ثم صغير يتعشق بكبير آخر: تخفيض السرعة يتضاعف في الخطوتين.',
     'The motor turns a small gear meshed with a big one, then a small one with another big: the reduction multiplies over the two stages.'),
    ('chain3', 'ثلاث خطوات بالسلسلة', 'Three-gear chain line', '⛓️',
     'ثلاثة تروس على خط واحد تربطها سلسلتان: كل ترس يدور بحسب نصف قطره مقارنةً بجاره.',
     'Three gears in a line linked by two chains: each turns according to its radius relative to its neighbour.'),
    ('pendulum_angles', 'بندولات بزوايا بدء مختلفة', 'Pendulums, different start angles', '🕰️',
     'ثلاثة بندولات بنفس الطول وزوايا بدء مختلفة: قارن الفترة الزمنية لكل منها.',
     'Three equal-length pendulums released from different angles: compare their periods.'),
    ('springs_rest', 'نوابض بأطوال مختلفة', 'Springs of different rest length', '➰',
     'ثلاثة نوابض بنفس الصلابة وأطوال راحة مختلفة: يظهر الفرق في موضع الاستقرار والتأرجح.',
     'Three springs of equal stiffness but different rest length: compare their equilibrium and swing.'),
    ('drop_heights', 'سقوط من ارتفاعات مختلفة', 'Drops from different heights', '⬇️',
     'كرات متماثلة تُترك من ارتفاعات مختلفة: لاحظ اختلاف زمن الوصول إلى الأرض.',
     'Identical balls released from different heights: notice the different landing times.'),
    ('crank_speed', 'مرفقان بسرعتين مختلفتين', 'Twin cranks, different speed', '🔄',
     'مرفقان بالطول نفسه وسرعتين مختلفتين يحركان منزلقين: الأسرع يكرر الشوط أكثر.',
     'Two equal cranks at different speeds move two sliders: the faster one repeats its stroke more often.'),
    ('cam_speed', 'كامتان بسرعتين مختلفتين', 'Twin cams, different speed', '🥚',
     'كامتان متماثلتان بسرعتين مختلفتين تدفعان منزلقين: قارن تردد الحركة.',
     'Two identical cams at different speeds push two sliders: compare the motion frequency.'),
    ('flywheel_twin', 'حدافتان خفيفة وثقيلة', 'Light vs heavy flywheel', '🎡',
     'محركان يديران حدافة خفيفة وأخرى ثقيلة بحزام: الثقيلة تتسارع أبطأ وتحافظ على سرعتها أكثر.',
     'Two motors drive a light and a heavy flywheel by belt: the heavy one accelerates slower and holds speed longer.'),
    ('gear_compare', 'محركان بسرعتين مختلفتين', 'Two motors, two speeds', '⚙️',
     'صفّان متماثلان من محرك وترسين بسرعتي محرك مختلفتين: قارن دوران التروس.',
     'Two identical rows of a motor and two gears with different motor speeds: compare gear rotation.'),
    ('belt_equal', 'حزام بنسبة 1:1', '1:1 belt drive', '🟰',
     'بكرتان متساويتان بحزام: تدوران بنفس السرعة وبنفس الاتجاه.',
     'Two equal pulleys with a belt: they turn at the same speed in the same direction.'),
    ('belt_speedup', 'حزام لزيادة السرعة', 'Belt speed-up', '⏩',
     'بكرة كبيرة على المحرك تدير بكرة صغيرة بحزام: تدور الصغيرة أسرع.',
     'A big pulley on the motor drives a small one by belt: the small one spins faster.'),
    ('bevel_chain', 'مخروطي ثم سلسلة', 'Bevel then chain', '📐',
     'ترسان مخروطيان ثم سلسلة تنقل الحركة إلى ترس آخر بنسبة نصفي القطر.',
     'Two bevel gears then a chain carrying the motion to another gear by the radius ratio.'),
]

WS_UI_STRINGS = [
    ("🔧 قوالب الورشة الجاهزة", "🔧 Ready-made workshop templates"),
    ("🧩 قطع الورشة (اضغط للفتح والإغلاق)", "🧩 Workshop parts (tap to open/close)"),
    ("🔧 ورشة الميكانيك", "🔧 Mechanics workshop"),
    ("🖼️ القطع الشكلية: إظهار/إخفاء", "🖼️ Visual-only parts: show/hide"),
]

WORKSHOP_JS = r'''
/* ورشة الميكانيك: قطع جديدة وقوالب جاهزة. يُحمَّل بعد robot_parts.js و robot_physics.js */
(function () {
  "use strict";
  var GROUPS = __WS_GROUPS__;
  var TPLS = __WS_TPLS__;
  window.WS_ICONS = window.WS_ICONS || {};

  GROUPS.forEach(function (g) {
    g.items.forEach(function (it) {
      if (TYPES.indexOf(it[0]) < 0) TYPES.push(it[0]);
      NAMES[it[0]] = it[1];
      WS_ICONS[it[0]] = it[3];
      if (!HINTS[it[0]]) HINTS[it[0]] = g.hint;
    });
  });

  // ------------------------------------------------------------ أدوات البناء
  function lay(designW) {
    var s = Math.max(0.45, Math.min(1, (W - 24) / designW));
    return { s: s, z: function (v) { return Math.max(8, Math.round(v * s)); } };
  }
  function P(t, x, y, o) { var b = mk(t, x, y, o || {}); bodies.push(b); return b; }

  // صف أجسام دائرية على خط أفقي؛ كل عنصر يلامس سابقه (مسافة = مجموع الأنصاف + 6) إلا إذا حُدد dx
  function seq(items, y, o) {
    var i, tot = 0, out = [], x, prev = null, it, dx;
    for (i = 0; i < items.length; i++) {
      it = items[i];
      if (i === 0) dx = 0; else dx = (it.dx !== undefined) ? it.dx : (items[i - 1].r + it.r + 6);
      tot += dx;
    }
    tot += items[0].r + items[items.length - 1].r;
    x = (W - tot) / 2 + items[0].r;
    for (i = 0; i < items.length; i++) {
      it = items[i];
      if (i > 0) x += (it.dx !== undefined) ? it.dx : (items[i - 1].r + it.r + 6);
      var oo = it.o || {}; oo.size = it.r;
      out.push(P(it.t, x, y, oo));
    }
    return out;
  }

  function link(kind, a, c) {          // حزام/سلسلة بين مركزي عنصرين دوارين
    var b = P(kind, a.x, a.y, {});
    b.ex = c.x; b.ey = c.y; b.ox = b.x; b.oy = b.y; b.eox = b.ex; b.eoy = b.ey;
    tryAttach(b, "a"); tryAttach(b, "b");
    return b;
  }

  function rod(ax, ay, bx, by, len) {
    var b = P("rod", ax, ay, { len: len });
    b.ex = bx; b.ey = by; b.ox = b.x; b.oy = b.y; b.eox = b.ex; b.eoy = b.ey;
    return b;
  }

  // ------------------------------------------------------------ القوالب
  var BUILD = {
    gears3: function (cy) {
      var L = lay(300), z = L.z;
      return seq([{ t: "motor", r: z(24) }, { t: "gear", r: z(34) }, { t: "gear", r: z(18) },
                  { t: "gear", r: z(40) }, { t: "gear", r: z(20) }], cy)[0];
    },
    belt: function (cy) {
      var L = lay(240), z = L.z;
      var r = seq([{ t: "motor", r: z(22) }, { t: "pulley", r: z(16) }, { t: "pulley", r: z(40), dx: z(125) }], cy);
      link("belt", r[1], r[2]); return r[0];
    },
    chain: function (cy) {
      var L = lay(240), z = L.z;
      var r = seq([{ t: "motor", r: z(22) }, { t: "gear", r: z(20) }, { t: "gear", r: z(44), dx: z(130) }], cy);
      link("chain", r[1], r[2]); return r[0];
    },
    flybelt: function (cy) {
      var L = lay(250), z = L.z;
      var r = seq([{ t: "motor", r: z(22) }, { t: "pulley", r: z(16) }, { t: "flywheel", r: z(40), dx: z(135) }], cy);
      link("belt", r[1], r[2]); return r[0];
    },
    crank: function (cy) {
      var L = lay(270), z = L.z, cl = z(36), rl = z(100), ss = z(12), tl = 2 * (cl + ss) + 14;
      var total = cl + rl + tl / 2 + cl, x0 = (W - total) / 2 + cl;
      var c = P("crank", x0, cy, { len: cl, size: z(10), rpm: 30 });
      var s = P("slider", x0 + rl, cy, { size: ss, len: tl, k: 0 });
      var r = rod(x0 + cl, cy, s.x, cy, rl);
      tryAttach(r, "a"); tryAttach(r, "b");
      return c;
    },
    boxer: function (cy) {
      var L = lay(330), z = L.z, cl = z(30), rl = z(90), ss = z(12), tl = 2 * (cl + ss) + 14, x0 = W / 2;
      var c = P("crank", x0, cy, { len: cl, size: z(10), rpm: 30 });
      var s1 = P("slider", x0 + rl, cy, { size: ss, len: tl, k: 0 });
      var s2 = P("slider", x0 - rl, cy, { size: ss, len: tl, k: 0 });
      var r1 = rod(x0 + cl, cy, s1.x, cy, rl), r2 = rod(x0 - cl, cy, s2.x, cy, rl);
      r1.at = { id: c.id, d: c.len, a: 0 };
      r2.at = { id: c.id, d: c.len, a: Math.PI };
      tryAttach(r1, "b"); tryAttach(r2, "b");
      return c;
    },
    rack: function (cy) {
      // المحرك فوق الترس (لا يلامس الجريدة)؛ الجريدة تبدأ من طرفها الأيسر وتتحرك يميناً أثناء التعشيق
      var L = lay(200), z = L.z, gs = z(30), ms = z(22), rl = z(150);
      var gx = W / 2, gy = cy + z(10);
      var m = P("motor", gx, gy - (ms + gs + 6), { size: ms, rpm: 12 });
      P("gear", gx, gy, { size: gs });
      P("rack", gx - rl / 2 + 10, gy + gs + 11, { len: rl });
      return m;
    },
    worm: function (cy) {
      var L = lay(240), z = L.z;
      return seq([{ t: "motor", r: z(22) }, { t: "worm", r: z(16) }, { t: "gear", r: z(40) }, { t: "gear", r: z(22) }], cy)[0];
    },
    bevel: function (cy) {
      var L = lay(250), z = L.z;
      return seq([{ t: "motor", r: z(22) }, { t: "bevel", r: z(30) }, { t: "bevel", r: z(20) }, { t: "gear", r: z(34) }], cy)[0];
    },
    branch: function (cy) {
      var L = lay(170), z = L.z, a = z(30), o = z(20), ms = z(22), x = W / 2;
      var m = P("motor", x - (ms + a + 6), cy, { size: ms, rpm: 20 });
      P("gear", x, cy, { size: a });
      P("gear", x + a + o + 6, cy, { size: o });
      P("gear", x, cy - (a + o + 6), { size: o });
      P("gear", x, cy + (a + o + 6), { size: o });
      return m;
    },
    clutch: function (cy) {
      var L = lay(260), z = L.z;
      var r = seq([{ t: "motor", r: z(22) }, { t: "gear", r: z(30) }, { t: "gear", r: z(30) }, { t: "gear", r: z(24) }], cy);
      P("clutch", (r[1].x + r[2].x) / 2, cy, { size: z(12), state: true });
      return r[0];
    },
    brake: function (cy) {
      var L = lay(190), z = L.z;
      var r = seq([{ t: "motor", r: z(22) }, { t: "flywheel", r: z(42) }], cy);
      var bs = z(14);
      P("brake", r[1].x, r[1].y - r[1].size - bs - 4, { size: bs, state: true });
      return r[0];
    },
    hydro: function (cy) {
      var L = lay(260), z = L.z, ps = z(20), pl = z(56), ss = z(14), sr = z(10), travel = pl / 2 - 6;
      var tl = 2 * (travel + ss) + 24;
      var total = z(100) + ps + pl + 2 * ss + travel + 2 * sr, x0 = (W - total) / 2 + z(100) + ps;
      var pump = P("pump", x0 - z(100), cy, { size: ps, rpm: 30 });
      P("valve", x0 - z(50), cy, { size: z(12), state: true });
      P("piston", x0, cy, { len: pl });
      var sx = x0 + pl + ss;
      P("slider", sx, cy, { size: ss, len: tl, k: 40 });
      P("limit_switch", sx + ss + travel + sr - 3, cy, { size: sr });
      return pump;
    },
    actuator: function (cy) {
      var L = lay(260), z = L.z, rest = z(40), len = z(90), ss = z(14), sr = z(10), travel = len - rest - 6;
      var tl = 2 * (travel + ss) + 24;
      var total = len + 2 * ss + 6 + travel + 2 * sr, x0 = (W - total) / 2;
      var a = P("actuator", x0, cy, { rest: rest, len: len, deg: 0 });
      var sx = x0 + rest + ss + 6;
      P("slider", sx, cy, { size: ss, len: tl, k: 40 });
      P("limit_switch", sx + ss + travel + sr - 3, cy, { size: sr });
      return a;
    },
    cam: function (cy) {
      var L = lay(200), z = L.z, cs = z(26), ec = z(12), ss = z(14), tl = 2 * (ec + ss) + 30;
      var total = cs + ec + cs + 2 * ss + tl / 2, x0 = (W - total) / 2 + cs;
      var c = P("cam", x0, cy, { size: cs, ecc: ec, rpm: 30 });
      P("slider", x0 + cs + ss + 1, cy, { size: ss, len: tl, k: 40 });
      return c;
    },

    speedup: function (cy) {
      var L = lay(320), z = L.z;
      return seq([{ t: "motor", r: z(22) }, { t: "gear", r: z(44) }, { t: "gear", r: z(24) },
                  { t: "gear", r: z(38) }, { t: "gear", r: z(16) }], cy)[0];
    },
    gear_same: function (cy) {
      var L = lay(240), z = L.z;
      return seq([{ t: "motor", r: z(22) }, { t: "gear", r: z(26) }, { t: "gear", r: z(26) }, { t: "gear", r: z(26) }], cy)[0];
    },
    belt2: function (cy) {
      var L = lay(340), z = L.z;
      var r = seq([{ t: "motor", r: z(22) }, { t: "pulley", r: z(14) }, { t: "pulley", r: z(36), dx: z(105) },
                   { t: "pulley", r: z(14), dx: z(95) }], cy);
      link("belt", r[1], r[2]); link("belt", r[2], r[3]); return r[0];
    },
    chain2: function (cy) {
      var L = lay(340), z = L.z;
      var r = seq([{ t: "motor", r: z(22) }, { t: "gear", r: z(18) }, { t: "gear", r: z(40), dx: z(110) },
                   { t: "gear", r: z(18), dx: z(100) }], cy);
      link("chain", r[1], r[2]); link("chain", r[2], r[3]); return r[0];
    },
    flybrake: function (cy) {
      var L = lay(260), z = L.z;
      var r = seq([{ t: "motor", r: z(22) }, { t: "pulley", r: z(16) }, { t: "flywheel", r: z(40), dx: z(135) }], cy);
      link("belt", r[1], r[2]);
      var bs = z(14);
      P("brake", r[2].x, r[2].y - r[2].size - bs - 4, { size: bs, state: true });
      return r[0];
    },
    twin_cam: function (cy) {
      var L = lay(210), z = L.z, cs = z(24), ss = z(13), gap = z(58), first = null;
      [{ ec: z(8), rpm: 30, y: cy - gap }, { ec: z(16), rpm: 30, y: cy + gap }].forEach(function (cfg) {
        var tl = 2 * (cfg.ec + ss) + 30, total = cs + cfg.ec + cs + 2 * ss + tl / 2, x0 = (W - total) / 2 + cs;
        var c = P("cam", x0, cfg.y, { size: cs, ecc: cfg.ec, rpm: cfg.rpm });
        P("slider", x0 + cs + ss + 1, cfg.y, { size: ss, len: tl, k: 40 });
        if (!first) first = c;
      });
      return first;
    },
    twin_crank: function (cy) {
      var L = lay(280), z = L.z, rl = z(100), ss = z(11), gap = z(52), first = null;
      [{ cl: z(24), y: cy - gap }, { cl: z(42), y: cy + gap }].forEach(function (cfg) {
        var tl = 2 * (cfg.cl + ss) + 14, total = cfg.cl + rl + tl / 2 + cfg.cl, x0 = (W - total) / 2 + cfg.cl;
        var c = P("crank", x0, cfg.y, { len: cfg.cl, size: z(9), rpm: 30 });
        var s = P("slider", x0 + rl, cfg.y, { size: ss, len: tl, k: 0 });
        var r = rod(x0 + cfg.cl, cfg.y, s.x, cfg.y, rl);
        tryAttach(r, "a"); tryAttach(r, "b");
        if (!first) first = c;
      });
      return first;
    },
    pendulums: function (cy) {
      var L = lay(300), z = L.z, gap = z(90), first = null;
      [60, 100, 150].forEach(function (len, i) {
        var p = P("pendulum", W / 2 + (i - 1) * gap, 40, { len: z(len), th: 0.7 });
        if (!first) first = p;
      });
      return first;
    },
    springs: function (cy) {
      var L = lay(300), z = L.z, gap = z(90), first = null;
      [25, 60, 130].forEach(function (k, i) {
        var s = P("spring", W / 2 + (i - 1) * gap, 40, { k: k });
        if (!first) first = s;
      });
      return first;
    },
    drop_test: function (cy) {
      var L = lay(300), z = L.z, gap = z(70), first = null;
      [{ t: "ball", s: 12 }, { t: "ball", s: 20 }, { t: "ball", s: 28 }, { t: "weight", s: 18 }].forEach(function (it, i) {
        var b = P(it.t, W / 2 + (i - 1.5) * gap, 50, { size: z(it.s) });
        if (!first) first = b;
      });
      return first;
    },
    hydro_twin: function (cy) {
      var L = lay(260), z = L.z, ps = z(18), pl = z(50), ss = z(12), sr = z(9), travel = pl / 2 - 6, gap = z(48), first = null;
      var tl = 2 * (travel + ss) + 24;
      var total = z(100) + ps + pl + 2 * ss + travel + 2 * sr, x0 = (W - total) / 2 + z(100) + ps;
      [cy - gap, cy + gap].forEach(function (yy) {
        var pump = P("pump", x0 - z(100), yy, { size: ps, rpm: 30 });
        P("valve", x0 - z(50), yy, { size: z(11), state: true });
        P("piston", x0, yy, { len: pl });
        var sx = x0 + pl + ss;
        P("slider", sx, yy, { size: ss, len: tl, k: 40 });
        P("limit_switch", sx + ss + travel + sr - 3, yy, { size: sr });
        if (!first) first = pump;
      });
      return first;
    },
    actuator_pair: function (cy) {
      var L = lay(260), z = L.z, ss = z(12), sr = z(9), gap = z(46), first = null;
      [{ rest: z(36), len: z(80), y: cy - gap }, { rest: z(44), len: z(110), y: cy + gap }].forEach(function (cfg) {
        var travel = cfg.len - cfg.rest - 6, tl = 2 * (travel + ss) + 24;
        var total = cfg.len + 2 * ss + 6 + travel + 2 * sr, x0 = (W - total) / 2;
        var a = P("actuator", x0, cfg.y, { rest: cfg.rest, len: cfg.len, deg: 0 });
        var sx = x0 + cfg.rest + ss + 6;
        P("slider", sx, cfg.y, { size: ss, len: tl, k: 40 });
        P("limit_switch", sx + ss + travel + sr - 3, cfg.y, { size: sr });
        if (!first) first = a;
      });
      return first;
    },
    worm_chain: function (cy) {
      var L = lay(360), z = L.z;
      var r = seq([{ t: "motor", r: z(20) }, { t: "worm", r: z(14) }, { t: "gear", r: z(34) },
                   { t: "gear", r: z(26), dx: z(105) }], cy);
      link("chain", r[2], r[3]); return r[0];
    },
    reduction3: function (cy) {
      var L = lay(300), z = L.z;
      return seq([{ t: "motor", r: z(20) }, { t: "gear", r: z(16) }, { t: "gear", r: z(40) },
                  { t: "gear", r: z(16) }, { t: "gear", r: z(40) }], cy)[0];
    },
    chain3: function (cy) {
      var L = lay(360), z = L.z;
      var r = seq([{ t: "motor", r: z(20) }, { t: "gear", r: z(18) }, { t: "gear", r: z(36), dx: z(105) },
                   { t: "gear", r: z(22), dx: z(100) }], cy);
      link("chain", r[1], r[2]); link("chain", r[2], r[3]); return r[0];
    },
    pendulum_angles: function (cy) {
      var L = lay(300), z = L.z, gap = z(90), first = null;
      [0.3, 0.7, 1.2].forEach(function (th, i) {
        var p = P("pendulum", W / 2 + (i - 1) * gap, 40, { len: z(110), th: th });
        if (!first) first = p;
      });
      return first;
    },
    springs_rest: function (cy) {
      var L = lay(300), z = L.z, gap = z(90), first = null;
      [60, 90, 130].forEach(function (rs, i) {
        var s = P("spring", W / 2 + (i - 1) * gap, 40, { rest: z(rs), k: 60 });
        if (!first) first = s;
      });
      return first;
    },
    drop_heights: function (cy) {
      var L = lay(300), z = L.z, gap = z(70), first = null;
      [40, 110, 180].forEach(function (yy, i) {
        var b = P("ball", W / 2 + (i - 1) * gap, yy, { size: z(16) });
        if (!first) first = b;
      });
      return first;
    },
    crank_speed: function (cy) {
      var L = lay(280), z = L.z, cl = z(32), rl = z(100), ss = z(11), gap = z(52), first = null;
      [{ rpm: 20, y: cy - gap }, { rpm: 60, y: cy + gap }].forEach(function (cfg) {
        var tl = 2 * (cl + ss) + 14, total = cl + rl + tl / 2 + cl, x0 = (W - total) / 2 + cl;
        var c = P("crank", x0, cfg.y, { len: cl, size: z(9), rpm: cfg.rpm });
        var s = P("slider", x0 + rl, cfg.y, { size: ss, len: tl, k: 0 });
        var r = rod(x0 + cl, cfg.y, s.x, cfg.y, rl);
        tryAttach(r, "a"); tryAttach(r, "b");
        if (!first) first = c;
      });
      return first;
    },
    cam_speed: function (cy) {
      var L = lay(210), z = L.z, cs = z(24), ec = z(12), ss = z(13), gap = z(58), first = null;
      [{ rpm: 15, y: cy - gap }, { rpm: 45, y: cy + gap }].forEach(function (cfg) {
        var tl = 2 * (ec + ss) + 30, total = cs + ec + cs + 2 * ss + tl / 2, x0 = (W - total) / 2 + cs;
        var c = P("cam", x0, cfg.y, { size: cs, ecc: ec, rpm: cfg.rpm });
        P("slider", x0 + cs + ss + 1, cfg.y, { size: ss, len: tl, k: 40 });
        if (!first) first = c;
      });
      return first;
    },
    flywheel_twin: function (cy) {
      var L = lay(250), z = L.z, gap = z(62), first = null;
      [{ fr: 26, y: cy - gap }, { fr: 42, y: cy + gap }].forEach(function (cfg) {
        var r = seq([{ t: "motor", r: z(20) }, { t: "pulley", r: z(14) }, { t: "flywheel", r: z(cfg.fr), dx: z(125) }], cfg.y);
        link("belt", r[1], r[2]);
        if (!first) first = r[0];
      });
      return first;
    },
    gear_compare: function (cy) {
      var L = lay(200), z = L.z, gap = z(48), first = null;
      [{ rpm: 15, y: cy - gap }, { rpm: 45, y: cy + gap }].forEach(function (cfg) {
        var r = seq([{ t: "motor", r: z(20), o: { rpm: cfg.rpm } }, { t: "gear", r: z(26) }, { t: "gear", r: z(18) }], cfg.y);
        if (!first) first = r[0];
      });
      return first;
    },
    belt_equal: function (cy) {
      var L = lay(260), z = L.z;
      var r = seq([{ t: "motor", r: z(22) }, { t: "pulley", r: z(24) }, { t: "pulley", r: z(24), dx: z(115) }], cy);
      link("belt", r[1], r[2]); return r[0];
    },
    belt_speedup: function (cy) {
      var L = lay(260), z = L.z;
      var r = seq([{ t: "motor", r: z(22) }, { t: "pulley", r: z(40) }, { t: "pulley", r: z(14), dx: z(125) }], cy);
      link("belt", r[1], r[2]); return r[0];
    },
    bevel_chain: function (cy) {
      var L = lay(360), z = L.z;
      var r = seq([{ t: "motor", r: z(20) }, { t: "bevel", r: z(26) }, { t: "bevel", r: z(18) },
                   { t: "gear", r: z(22), dx: z(100) }, { t: "gear", r: z(34), dx: z(100) }], cy);
      link("chain", r[3], r[4]); return r[0];
    },
  };

  window.addWorkshopTemplate = function (id) {
    var fn = BUILD[id];
    if (!fn) return;
    pushUndo();
    var cy = Math.max(110, Math.round(H * 0.45));
    var first = fn(cy);
    if (first) sel = first;
    var t = null;
    for (var i = 0; i < TPLS.length; i++) if (TPLS[i][0] === id) t = TPLS[i];
    if (t) showOut(t[1] + "\n" + t[4]);
  };

  // ------------------------------------------------------------ واجهة الورشة
  var host = document.querySelector(".toolbar-container");
  if (!host) return;
  function el(tag, cls, txt) { var e = document.createElement(tag); if (cls) e.className = cls; if (txt) e.textContent = txt; return e; }
  function titleRow(txt) { var b = el("b", "", txt); b.style.width = "100%"; b.style.fontSize = "13px"; return b; }

  var tplBar = el("div", "toolbar"); tplBar.id = "wsTemplates";
  tplBar.appendChild(titleRow("🔧 قوالب الورشة الجاهزة"));
  TPLS.forEach(function (t, i) {
    var b = el("button", i === 0 ? "primary" : "", t[3] + " " + t[1]);
    b.addEventListener("click", function () { addWorkshopTemplate(t[0]); });
    tplBar.appendChild(b);
  });

  var decoStyle = el("style", "", ".ws-deco::after{content:\" 🖼️\";font-size:11px;opacity:.75}" +
    "#wsParts.hide-deco .ws-deco{display:none}");
  document.head.appendChild(decoStyle);

  var toggleBar = el("div", "toolbar"); toggleBar.id = "wsToggleBar";
  var panel = el("div", ""); panel.id = "wsParts"; panel.style.display = "none";
  var tg = el("button", "primary", "🧩 قطع الورشة (اضغط للفتح والإغلاق)");
  tg.addEventListener("click", function () { panel.style.display = (panel.style.display === "none") ? "block" : "none"; });
  toggleBar.appendChild(tg);
  var td = el("button", "", "🖼️ القطع الشكلية: إظهار/إخفاء");
  td.addEventListener("click", function () { panel.classList.toggle("hide-deco"); panel.style.display = "block"; });
  toggleBar.appendChild(td);

  GROUPS.forEach(function (g) {
    var bar = el("div", "toolbar"); bar.id = "ws_" + g.id;
    bar.appendChild(titleRow(g.title));
    g.items.forEach(function (it) {
      var b = el("button", "ws-deco", "+ " + it[1]);
      b.title = "🖼️ تمثيل بصري فقط: لا يُنتج سلوكاً فيزيائياً / Visual only: no physical behavior";
      b.addEventListener("click", function () { addBody(it[0]); });
      bar.appendChild(b);
    });
    panel.appendChild(bar);
  });

  host.insertBefore(panel, host.firstChild);
  host.insertBefore(toggleBar, host.firstChild);
  host.insertBefore(tplBar, host.firstChild);
})();
'''


FIX_UI_STRINGS = [('⚙️ مولّد التروس', '⚙️ Gear generator'),
    ('السرعة عند 12V (rpm)', 'Speed at 12V (rpm)'),
    ('تم حفظ الملف ✔', 'File saved ✔'),
    ('🎨 شكل توضيحي فقط: لا يملك سلوكاً فيزيائياً في المحاكاة؛ يمكن تحريكه وتغيير حجمه وتجميعه في الرسم.', '🎨 Visual only: it has no physical behavior in the simulation; you can move, resize and assemble it in the drawing.'),
    ('سير ناقل: ينقل الكرات والعجلات والأثقال التي فوقه بسرعة الخاصية «السرعة» ويمكن عكس اتجاهه، ويعمل كسطح تقف عليه الأجسام.', 'Conveyor: carries balls, wheels and weights on top at the “Speed” property and can be reversed; it also works as a surface bodies rest on.'),
    ('سقاطة: تمرر الدوران في اتجاه واحد فقط عند تعشيقها مع ترس أو محرك، ويتوقف الاتجاه الآخر. اعكس الاتجاه من الحقل ori.', 'Ratchet: passes rotation in one direction only when meshed with a gear or motor; the other direction stops. Reverse it with the ori field.'),
    ('لسان سقاطة: يمنع الترس القريب منه من الدوران في الاتجاه المعاكس (يُعكس بالحقل ori).', 'Pawl: stops the nearby gear from turning the opposite way (reverse it with the ori field).'),
    ('آلية جنيف: تحوّل دوران الدخل المستمر إلى دوران متقطع (ربع لفة لكل دورة) للقطعة المتعشقة بها.', 'Geneva drive: converts continuous input rotation into intermittent rotation (a quarter turn per revolution) for the meshed part.'),
    ('توربين: يدور بتدفق مضخة قريبة (ما لم يُغلق صمام بينهما) أو بمروحة تدور بجانبه، ويدير ما يتعشق به.', "Turbine: spins from a nearby pump's flow (unless a valve between them is closed) or a fan beside it, and drives whatever it meshes with."),
    ('مشفّر: يمرّر الحركة لما يتعشق به ويعرض الزاوية والسرعة.', 'Encoder: passes motion to whatever it meshes with and shows angle and speed.'),
    ('مسمار حركة: يدور عند تعشيقه مع محرك أو ترس، وتتحرك صامولته على طوله ذهاباً وإياباً.', 'Lead screw: turns when meshed with a motor or gear, and its nut travels back and forth along it.'),
    ('قابض: فكّان يفتحان ويغلقان تلقائياً؛ عند إغلاقه يمسك كرة أو ثقلاً أو عجلة قريبة منه.', 'Gripper: two jaws open and close automatically; when closed it holds a nearby ball, weight or wheel.'),
    ('ذراع بثلاثة مفاصل تتحرك حركة توضيحية متكررة (لا ترتبط بقطع أخرى).', 'Three-joint arm with a repeating illustrative motion (not linked to other parts).'),
    ('الاتجاه (0 أمام، 1 عكسي)', 'Direction (0 forward, 1 reverse)'),
    ('الاتجاه (0 / 1)', 'Direction (0 / 1)'),
    ('▶ تشغيل', '▶ Run'),
    ('⏸ إيقاف', '⏸ Stop'),
    ('↪ إعادة', '↪ Redo'),
    ('⬇ تصدير JSON', '⬇ Export JSON'),
    ('⬆ استيراد JSON', '⬆ Import JSON'),
    ('لا يوجد ما يمكن إعادته.', 'Nothing to redo.'),
    ('تمت الإعادة ✔', 'Redone ✔'),
    ('تصدير المشهد (JSON)', 'Export scene (JSON)'),
    ('استيراد مشهد: الصق JSON هنا', 'Import scene: paste JSON here'),
    ('📋 نسخ', '📋 Copy'),
    ('⬇ تنزيل ملف', '⬇ Download file'),
    ('📁 فتح ملف', '📁 Open file'),
    ('تحميل', 'Load'),
    ('تم النسخ ✔', 'Copied ✔'),
    ('تعذّر النسخ، حدّد النص وانسخه يدوياً.', 'Copy failed; select the text and copy it manually.'),
    ('تعذّر التنزيل، استخدم النسخ.', 'Download failed; use copy.'),
    ('تم الاستيراد ✔', 'Imported ✔'),
    ('JSON غير صالح.', 'Invalid JSON.'),
    ('عمود مرفق المحرك', 'Engine crankshaft'),
    ('+ عمود مرفق المحرك', '+ Engine crankshaft'),
    ('مسمار تثبيت جانبي', 'Set screw (side)'),
    ('+ مسمار تثبيت جانبي', '+ Set screw (side)'),
    ('قرص فرامل السيارة', 'Car brake disc'),
    ('+ قرص فرامل السيارة', '+ Car brake disc'),
    ('ترس وسيط مستقل', 'Standalone idler gear'),
    ('+ ترس وسيط مستقل', '+ Standalone idler gear'),
    ('قابض هوائي إصبعي', 'Pneumatic finger gripper'),
    ('+ قابض هوائي إصبعي', '+ Pneumatic finger gripper')]

MECH_FIX_JS = r'''/* mech_fix.js: إصلاحات المختبر الميكانيكي (يُحمَّل في آخر الصفحة، بعد السكربت الرئيسي وسكربت الترجمة)
   1) فيزياء فعلية لقطع كانت شكلية: سير ناقل، سقاطة، لسان سقاطة، جنيف، توربين، مشفّر، مسمار حركة، قابض، ذراع روبوت
   2) وسم القطع الشكلية بصدق وإزالة التلميحات التي تصف سلوكاً غير منفّذ
   3) تراجع/إعادة متعدد المستويات (40 خطوة) يشمل الإضافة والحذف والسحب
   4) تصدير/استيراد المشهد بصيغة JSON
   5) حفظ حقول كانت تضيع (الطور، السرعة الزاوية، الضغط...) */
(function () {
  "use strict";
  var TWO_PI = Math.PI * 2;
  function has(t) { return TYPES.indexOf(t) >= 0; }

  /* ------------------------------------------------------------ 1) التلميحات */
  var VISUAL = "🎨 شكل توضيحي فقط: لا يملك سلوكاً فيزيائياً في المحاكاة؛ يمكن تحريكه وتغيير حجمه وتجميعه في الرسم.";
  var FALSE_CLAIMS = ["differential", "shock_absorber", "steering", "universal_joint", "escapement",
                      "flyball_governor", "propeller", "windmill", "pressure_gauge", "dynamometer"];
  Object.keys(HINTS).forEach(function (t) {
    var h = HINTS[t];
    if (FALSE_CLAIMS.indexOf(t) >= 0 || h === NAMES[t] || String(h).indexOf("مكوّن إضافي") === 0) HINTS[t] = VISUAL;
  });
  FALSE_CLAIMS.forEach(function (t) { HINTS[t] = VISUAL; });
  HINTS.conveyor = "سير ناقل: ينقل الكرات والعجلات والأثقال التي فوقه بسرعة الخاصية «السرعة» ويمكن عكس اتجاهه، ويعمل كسطح تقف عليه الأجسام.";
  HINTS.ratchet = "سقاطة: تمرر الدوران في اتجاه واحد فقط عند تعشيقها مع ترس أو محرك، ويتوقف الاتجاه الآخر. اعكس الاتجاه من الحقل ori.";
  HINTS.pawl = "لسان سقاطة: يمنع الترس القريب منه من الدوران في الاتجاه المعاكس (يُعكس بالحقل ori).";
  HINTS.geneva = "آلية جنيف: تحوّل دوران الدخل المستمر إلى دوران متقطع (ربع لفة لكل دورة) للقطعة المتعشقة بها.";
  HINTS.turbine = "توربين: يدور بتدفق مضخة قريبة (ما لم يُغلق صمام بينهما) أو بمروحة تدور بجانبه، ويدير ما يتعشق به.";
  HINTS.encoder = "مشفّر: يمرّر الحركة لما يتعشق به ويعرض الزاوية والسرعة.";
  HINTS.lead_screw = "مسمار حركة: يدور عند تعشيقه مع محرك أو ترس، وتتحرك صامولته على طوله ذهاباً وإياباً.";
  HINTS.gripper = "قابض: فكّان يفتحان ويغلقان تلقائياً؛ عند إغلاقه يمسك كرة أو ثقلاً أو عجلة قريبة منه.";
  HINTS.robot_arm = "ذراع بثلاثة مفاصل تتحرك حركة توضيحية متكررة (لا ترتبط بقطع أخرى).";

  /* ------------------------------------------------------------ 2) القيم الافتراضية */
  var _mk = mk;
  mk = function (type, x, y, o) {
    var b = _mk(type, x, y, o);
    var given = function (k) { return o && o[k] !== undefined; };
    if (type === "conveyor" && !given("size")) { b.size = 14; b.len = 160; }
    if (type === "lead_screw" && !given("len")) b.len = 120;
    if (type === "gripper" && !given("val")) { b.ph = Math.PI / 2; b.val = 1; }
    return b;
  };

  /* ------------------------------------------------------------ 3) نقل الحركة */
  var _transfer = transfer;
  transfer = function (a, c) {
    var ok = _transfer(a, c), i, p, sg;
    if (!ok || c.type === "rack") return ok;
    if (c.type === "ratchet") {                       // اتجاه واحد
      sg = c.ori >= 0.5 ? -1 : 1;
      if (c.w * sg < 0) c.w = 0;
    }
    if (c.type === "geneva" && a.type !== "rack") {   // ربع لفة لكل دورة دخل
      var ph = ((a.angle % TWO_PI) + TWO_PI) % TWO_PI;
      c.w = ph < Math.PI / 2 ? -a.w * (1 - Math.cos(4 * ph)) : 0;
    }
    for (i = 0; i < bodies.length; i++) {             // لسان السقاطة يمنع الاتجاه المعاكس
      p = bodies[i];
      if (p.type === "pawl" && dist(p.x, p.y, c.x, c.y) < p.size + c.size + 22) {
        sg = p.ori >= 0.5 ? -1 : 1;
        if (c.w * sg < 0) c.w = 0;
      }
    }
    return ok;
  };

  /* ------------------------------------------------------------ 4) خطوة المحاكاة */
  var _step = step;
  step = function (dt) {
    var i, j, b, o, lk, r, f, fr;
    for (i = 0; i < bodies.length; i++) {             // قبل الخطوة: سرعة التوربين من المضخة أو المروحة
      b = bodies[i];
      if (b.type !== "turbine") continue;
      lk = pistonLink(b); r = 0;
      if (lk.p && !lk.blocked) r = lk.p.rpm * 0.8 * (b.spd || 1);
      for (j = 0; j < bodies.length; j++) {
        f = bodies[j];
        if (f.type === "fan" && Math.abs(f.w) > 0.1 && dist(b.x, b.y, f.x, f.y) < 140) {
          fr = f.w * 60 / TWO_PI * 0.6 * (b.spd || 1);
          if (Math.abs(fr) > Math.abs(r)) r = fr;
        }
      }
      b.rpm = r;
    }
    _step(dt);
    for (i = 0; i < bodies.length; i++) {             // بعد الخطوة
      b = bodies[i];
      if (b.type === "conveyor") {
        var v = b.state === false ? 0 : (b.spd || 1) * 40 * (b.ori >= 0.5 ? -1 : 1);
        var top = b.y - b.size / 2;
        for (j = 0; j < bodies.length; j++) {
          o = bodies[j];
          if (o === b || o.fixed || isDragging(o, "main")) continue;
          if (Math.abs(o.x - b.x) > b.len / 2 || Math.abs(o.y + o.size - top) > 3) continue;
          if (o.type === "ball" || o.type === "wheel") {
            if (Math.abs(o.vy) < 40) { o.vx = v; o.w = v / o.size; }   // احتكاك السير عالٍ: الكرة تتبع سرعته مباشرة
          } else if (o.type === "weight") {
            o.x = clamp(o.x + v * dt, o.size, W - o.size);
          }
        }
      } else if (b.type === "gripper") {
        if (b.state !== false) b.ph += dt * 1.2 * (b.spd || 1);
        b.val = 0.5 + 0.5 * Math.sin(b.ph);
        var gx = b.x, gy = b.y + b.size * 0.6;
        if (b.val < 0.25 && !b.held) {
          for (j = 0; j < bodies.length; j++) {
            o = bodies[j];
            if ((o.type === "ball" || o.type === "wheel" || o.type === "weight") && !o.fixed && !isDragging(o, "main") &&
                dist(o.x, o.y, gx, gy) < b.size + o.size * 0.6) { b.held = o.id; break; }
          }
        } else if (b.val > 0.75) b.held = null;
        if (b.held) {
          o = findBody(b.held);
          if (!o) b.held = null;
          else { o.x += (gx - o.x) * 0.4; o.y += (gy - o.y) * 0.4; o.vx = 0; o.vy = 0; if (o.type !== "weight") o.w = 0; }
        }
      } else if (b.type === "robot_arm") {
        if (b.state !== false) b.ph += dt * 0.9;
      }
    }
  };

  /* ------------------------------------------------------------ 5) الرسم */
  function lbl(b, y) {
    ctx.fillStyle = "#e2e8f0"; ctx.font = "10px system-ui"; ctx.textAlign = "center";
    ctx.fillText(NAMES[b.type] || b.type, 0, y);
  }
  window.CUSTOM_DRAW = {
    spring_damper: function (b) {
      var end = b.y + b.len + (b.ext || 0), n = 10, i, h = end - b.y - 12;
      ctx.strokeStyle = "#94a3b8"; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(b.x - 22, b.y); ctx.lineTo(b.x + 22, b.y); ctx.stroke();
      ctx.strokeStyle = "#38bdf8"; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(b.x - 12, b.y);
      for (i = 1; i < n; i++) ctx.lineTo(b.x - 12 + (i % 2 ? -7 : 7), b.y + h * i / n);
      ctx.lineTo(b.x - 12, end - 12); ctx.stroke();
      ctx.strokeStyle = "#fbbf24"; ctx.strokeRect(b.x + 6, b.y + h * 0.4, 12, h * 0.4);
      ctx.beginPath(); ctx.moveTo(b.x + 12, b.y); ctx.lineTo(b.x + 12, b.y + h * 0.55);
      ctx.moveTo(b.x + 12, b.y + h * 0.8); ctx.lineTo(b.x + 12, end - 12); ctx.stroke();
      ctx.fillStyle = "#f87171"; ctx.fillRect(b.x - 20, end - 12, 40, 24);
    },
    conveyor: function (b) {
      var hw = b.len / 2, hh = b.size / 2, run = b.state !== false;
      var v = (b.spd || 1) * 40 * (b.ori >= 0.5 ? -1 : 1);
      ctx.translate(b.x, b.y);
      ctx.fillStyle = "#1e293b"; ctx.strokeStyle = "#94a3b8"; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.roundRect(-hw, -hh, b.len, b.size, hh); ctx.fill(); ctx.stroke();
      ctx.save();
      ctx.beginPath(); ctx.rect(-hw + hh, -hh, b.len - b.size, b.size); ctx.clip();
      ctx.strokeStyle = "#64748b"; ctx.lineWidth = 2;
      var off = run ? ((((performance.now() / 1000) * v) % 14) + 14) % 14 : 0;
      for (var x = -hw - 14 + off; x < hw; x += 14) { ctx.beginPath(); ctx.moveTo(x, -hh); ctx.lineTo(x, hh); ctx.stroke(); }
      ctx.restore();
      ctx.fillStyle = run ? "#22c55e" : "#ef4444";
      ctx.fillText(!run ? "■" : (v < 0 ? "◀" : "▶"), 0, 4);
      lbl(b, hh + 14);
    },
    ratchet: function (b) {
      var r = b.size, n = 12, st = TWO_PI / n, i;
      ctx.translate(b.x, b.y); ctx.rotate(b.angle); ctx.scale(b.ori >= 0.5 ? -1 : 1, 1);
      ctx.beginPath();
      for (i = 0; i < n; i++) {
        var a = i * st;
        if (i === 0) ctx.moveTo(Math.cos(a) * (r - 3), Math.sin(a) * (r - 3));
        ctx.lineTo(Math.cos(a + st * 0.85) * (r + 8), Math.sin(a + st * 0.85) * (r + 8));
        ctx.lineTo(Math.cos(a + st) * (r - 3), Math.sin(a + st) * (r - 3));
      }
      ctx.closePath();
      ctx.fillStyle = "rgba(251,191,36,.22)"; ctx.strokeStyle = "#fbbf24"; ctx.lineWidth = 2; ctx.fill(); ctx.stroke();
      ctx.beginPath(); ctx.arc(0, 0, 5, 0, TWO_PI); ctx.stroke();
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.translate(b.x, b.y);
      lbl(b, r + 22);
    },
    pawl: function (b) {
      var s = b.size;
      ctx.translate(b.x, b.y);
      ctx.save(); ctx.scale(b.ori >= 0.5 ? -1 : 1, 1);
      ctx.strokeStyle = "#f87171"; ctx.lineWidth = 5; ctx.lineCap = "round"; ctx.lineJoin = "round";
      ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(s * 0.9, -s * 0.5); ctx.lineTo(s * 1.1, -s * 0.15); ctx.stroke();
      ctx.restore();
      ctx.fillStyle = "#0f172a"; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(0, 0, 4, 0, TWO_PI); ctx.fill(); ctx.stroke();
      lbl(b, s + 14);
    },
    geneva: function (b) {
      var r = b.size, k;
      ctx.translate(b.x, b.y); ctx.rotate(b.angle);
      ctx.fillStyle = "rgba(167,139,250,.22)"; ctx.strokeStyle = "#a78bfa"; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.arc(0, 0, r, 0, TWO_PI); ctx.fill(); ctx.stroke();
      for (k = 0; k < 4; k++) {
        ctx.save(); ctx.rotate(k * Math.PI / 2);
        ctx.strokeStyle = "#0b1220"; ctx.lineWidth = 6; ctx.beginPath(); ctx.moveTo(0, r * 0.35); ctx.lineTo(0, r + 1); ctx.stroke();
        ctx.restore();
      }
      ctx.strokeStyle = "#a78bfa"; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(0, 0, r * 0.22, 0, TWO_PI); ctx.stroke();
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.translate(b.x, b.y);
      lbl(b, r + 14);
    },
    turbine: function (b) {
      var r = b.size, k;
      ctx.translate(b.x, b.y); ctx.rotate(b.angle);
      ctx.strokeStyle = "#38bdf8"; ctx.fillStyle = "rgba(56,189,248,.25)"; ctx.lineWidth = 2;
      for (k = 0; k < 8; k++) {
        ctx.save(); ctx.rotate(k * Math.PI / 4);
        ctx.beginPath(); ctx.moveTo(r * 0.2, 0); ctx.quadraticCurveTo(r * 0.7, -r * 0.45, r, -r * 0.1); ctx.lineTo(r * 0.55, r * 0.12); ctx.closePath();
        ctx.fill(); ctx.stroke(); ctx.restore();
      }
      ctx.beginPath(); ctx.arc(0, 0, r * 0.18, 0, TWO_PI); ctx.fillStyle = "#0f172a"; ctx.fill(); ctx.stroke();
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.translate(b.x, b.y);
      lbl(b, r + 14);
    },
    encoder: function (b) {
      var r = b.size, k, deg = ((b.angle * 180 / Math.PI) % 360 + 360) % 360, rpm = (b.w || 0) * 60 / TWO_PI;
      ctx.translate(b.x, b.y);
      ctx.save(); ctx.rotate(b.angle);
      ctx.fillStyle = "rgba(34,197,94,.18)"; ctx.strokeStyle = "#22c55e"; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.arc(0, 0, r, 0, TWO_PI); ctx.fill(); ctx.stroke();
      ctx.lineWidth = 1.5;
      for (k = 0; k < 24; k++) {
        var a = k * TWO_PI / 24;
        ctx.beginPath(); ctx.moveTo(Math.cos(a) * r * 0.78, Math.sin(a) * r * 0.78); ctx.lineTo(Math.cos(a) * r * 0.95, Math.sin(a) * r * 0.95); ctx.stroke();
      }
      ctx.strokeStyle = "#fbbf24"; ctx.lineWidth = 3; ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(r * 0.7, 0); ctx.stroke();
      ctx.restore();
      ctx.fillStyle = "#e2e8f0"; ctx.font = "10px system-ui"; ctx.textAlign = "center";
      ctx.fillText(deg.toFixed(0) + "° | " + rpm.toFixed(0) + " rpm", 0, -r - 8);
      lbl(b, r + 14);
    },
    lead_screw: function (b) {
      var L = b.len, h = Math.max(5, b.size * 0.35);
      var u = ((b.angle / (TWO_PI * 4)) % 2 + 2) % 2, t = u < 1 ? u : 2 - u;
      ctx.translate(b.x, b.y);
      ctx.fillStyle = "#334155"; ctx.fillRect(-L / 2, -h, L, h * 2);
      ctx.save(); ctx.beginPath(); ctx.rect(-L / 2, -h, L, h * 2); ctx.clip();
      ctx.strokeStyle = "#94a3b8"; ctx.lineWidth = 1.5;
      var off = ((b.angle * 2.5) % 8 + 8) % 8;
      for (var x = -L / 2 - 16 + off; x < L / 2 + 8; x += 8) { ctx.beginPath(); ctx.moveTo(x, h); ctx.lineTo(x + h, -h); ctx.stroke(); }
      ctx.restore();
      ctx.strokeStyle = "#94a3b8"; ctx.lineWidth = 2; ctx.strokeRect(-L / 2, -h, L, h * 2);
      var nx = -L / 2 + 14 + t * (L - 28);
      ctx.fillStyle = "#f59e0b"; ctx.strokeStyle = "#fde68a";
      ctx.fillRect(nx - 10, -h - 6, 20, h * 2 + 12); ctx.strokeRect(nx - 10, -h - 6, 20, h * 2 + 12);
      lbl(b, h + 22);
    },
    gripper: function (b) {
      var s = b.size, gap = s * (0.25 + 0.75 * clamp(b.val == null ? 1 : b.val, 0, 1)), sg;
      ctx.translate(b.x, b.y);
      ctx.fillStyle = "#475569"; ctx.strokeStyle = "#94a3b8"; ctx.lineWidth = 2;
      ctx.fillRect(-s * 1.3, -s * 0.45, s * 2.6, s * 0.4); ctx.strokeRect(-s * 1.3, -s * 0.45, s * 2.6, s * 0.4);
      ctx.strokeStyle = b.held ? "#22c55e" : "#fb923c"; ctx.lineWidth = 6; ctx.lineCap = "round"; ctx.lineJoin = "round";
      for (sg = -1; sg <= 1; sg += 2) {
        ctx.beginPath(); ctx.moveTo(sg * gap, -4); ctx.lineTo(sg * gap, s * 1.1); ctx.lineTo(sg * (gap - s * 0.35), s * 1.1); ctx.stroke();
      }
      lbl(b, s * 1.1 + 18);
    },
    robot_arm: function (b) {
      var l = [b.len * 0.42, b.len * 0.33, b.len * 0.25];
      var ang = [-Math.PI / 2 + 0.6 * Math.sin(b.ph), 0.9 * Math.sin(b.ph * 1.3 + 1), 0.7 * Math.sin(b.ph * 1.7 + 2)];
      var x = 0, y = 0, a = 0, i;
      ctx.translate(b.x, b.y);
      ctx.fillStyle = "#475569"; ctx.fillRect(-14, 0, 28, 8);
      ctx.strokeStyle = "#cbd5e1"; ctx.lineWidth = 7; ctx.lineCap = "round"; ctx.lineJoin = "round";
      for (i = 0; i < 3; i++) {
        a += ang[i];
        var nx = x + Math.cos(a) * l[i], ny = y + Math.sin(a) * l[i];
        ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(nx, ny); ctx.stroke();
        ctx.fillStyle = "#7c3aed"; ctx.beginPath(); ctx.arc(x, y, 5, 0, TWO_PI); ctx.fill();
        x = nx; y = ny;
      }
      ctx.fillStyle = "#fbbf24"; ctx.beginPath(); ctx.arc(x, y, 5, 0, TWO_PI); ctx.fill();
      lbl(b, 22);
    }
  };

  var _draw = draw;
  draw = function () {
    _draw();
    if (sel && sel.type === "conveyor" && bodies.indexOf(sel) >= 0) rectRing(sel.x, sel.y, sel.len / 2 + 4, sel.size / 2 + 6);
  };

  var _pick = pick;
  pick = function (p) {
    var r = _pick(p), i, c;
    if (r && r.b.type !== "conveyor") return r;
    for (i = bodies.length - 1; i >= 0; i--) {
      c = bodies[i];
      if (c.type === "conveyor" && Math.abs(p.x - c.x) <= c.len / 2 + 6 && Math.abs(p.y - c.y) <= c.size / 2 + 8) return { b: c, part: "main" };
    }
    return r;
  };

  /* ------------------------------------------------------------ 6) لوحة الخصائص */
  var _fieldsFor = fieldsFor;
  fieldsFor = function (b) {
    var f = _fieldsFor(b);
    function add(k, l, min, max, step) { if (!f.some(function (x) { return x.k === k; })) f.push({ k: k, l: l, min: min, max: max, step: step }); }
    if (b.type === "turbine") {
      f = f.filter(function (x) { return x.k !== "rpm"; });
      add("spd", "معامل السرعة", 0.1, 4, 0.1);
    }
    if (b.type === "conveyor") { add("spd", "السرعة", 0.1, 6, 0.1); add("ori", "الاتجاه (0 أمام، 1 عكسي)", 0, 1, 1); }
    if (b.type === "ratchet" || b.type === "pawl") add("ori", "الاتجاه (0 / 1)", 0, 1, 1);
    if (b.type === "gripper" || b.type === "robot_arm") add("spd", "السرعة", 0.1, 4, 0.1);
    return f;
  };

  var _showProps = showProps;
  showProps = function (b) {
    _showProps(b);
    if (["gripper", "robot_arm", "conveyor"].indexOf(b.type) < 0) return;
    var bt = document.createElement("button");
    function paint() { bt.textContent = b.state === false ? "▶ تشغيل" : "⏸ إيقاف"; bt.className = b.state === false ? "" : "primary"; }
    bt.addEventListener("click", function () { b.state = (b.state === false); paint(); });
    paint(); pFields.appendChild(bt);
  };

  /* ------------------------------------------------------------ 7) تراجع / إعادة */
  var undoStack = [], redoStack = [], MAXU = 40;
  function snap() { try { return JSON.stringify(serialize()); } catch (e) { return null; } }
  function pushSnap(s) { if (!s) return; undoStack.push(s); if (undoStack.length > MAXU) undoStack.shift(); redoStack = []; }
  function restore(s) {
    var d = null;
    try { d = JSON.parse(s); } catch (e) { d = null; }
    if (!d) return;
    if (!d.bodies || !d.bodies.length) { bodies = []; sel = null; hideProps(); } else loadScene(d);
  }
  pushUndo = function () { pushSnap(snap()); };
  undo = function () {
    if (!undoStack.length) { showOut("لا يوجد ما يمكن التراجع عنه."); return; }
    var cur = snap(); if (cur) redoStack.push(cur);
    restore(undoStack.pop()); showOut("تم التراجع ✔");
  };
  window.redo = function () {
    if (!redoStack.length) { showOut("لا يوجد ما يمكن إعادته."); return; }
    var cur = snap(); if (cur) { undoStack.push(cur); }
    restore(redoStack.pop()); showOut("تمت الإعادة ✔");
  };
  var _addBody = addBody;
  addBody = function (t) { pushUndo(); _addBody(t); };
  var _delSel = delSel;
  delSel = function () { if (sel) pushUndo(); _delSel(); };
  var dragSnap = null;
  cv.addEventListener("pointerdown", function () { dragSnap = snap(); }, true);
  cv.addEventListener("pointerup", function () {
    if (drag && drag.moved && dragSnap) pushSnap(dragSnap);
    dragSnap = null;
  }, true);

  /* ------------------------------------------------------------ 8) حقول إضافية في الحفظ */
  var EXTRA = ["ph", "fw", "pressure", "w"];
  var _serialize = serialize;
  serialize = function () {
    var s = _serialize();
    s.bodies.forEach(function (o, i) {
      var b = bodies[i];
      if (!b) return;
      EXTRA.forEach(function (k) { if (typeof b[k] === "number" && isFinite(b[k])) o[k] = +b[k].toFixed(4); });
    });
    s.v = 6;
    return s;
  };
  var _loadScene = loadScene;
  loadScene = function (s) {
    var ok = _loadScene(s);
    if (ok && s.bodies.length === bodies.length) {
      bodies.forEach(function (b, i) {
        var it = s.bodies[i];
        EXTRA.forEach(function (k) { if (it && isFinite(parseFloat(it[k]))) b[k] = parseFloat(it[k]); });
      });
    }
    return ok;
  };

  /* ------------------------------------------------------------ 9) تصدير / استيراد JSON */
  function closeModal() { var m = document.getElementById("mfModal"); if (m) m.remove(); }
  function mkBtn(txt, fn, cls) {
    var b = document.createElement("button"); b.textContent = txt; if (cls) b.className = cls;
    b.addEventListener("click", fn); return b;
  }
  function openModal(title, text, readOnly, actions) {
    closeModal();
    var m = document.createElement("div"); m.id = "mfModal";
    m.style.cssText = "position:fixed;left:0;right:0;top:0;bottom:0;z-index:60;background:rgba(2,6,23,.94);display:flex;flex-direction:column;gap:8px;padding:12px";
    var h = document.createElement("b"); h.textContent = title;
    var ta = document.createElement("textarea");
    ta.style.cssText = "flex:1;min-height:0;width:100%;direction:ltr;background:#0b1220;color:#e2e8f0;border:1px solid #475569;border-radius:8px;padding:8px;font:12px monospace;-webkit-user-select:text;user-select:text";
    ta.value = text; ta.readOnly = !!readOnly;
    var row = document.createElement("div"); row.style.cssText = "display:flex;flex-wrap:wrap;gap:6px";
    actions.forEach(function (a) { row.appendChild(mkBtn(a[0], function () { a[1](ta); }, a[2])); });
    row.appendChild(mkBtn("إغلاق", closeModal, "danger"));
    m.appendChild(h); m.appendChild(ta); m.appendChild(row); document.body.appendChild(m);
    return ta;
  }
  function copyText(ta) {
    var ok = false;
    try { ta.focus(); ta.select(); ok = document.execCommand("copy"); } catch (e) { ok = false; }
    if (!ok && navigator.clipboard) { try { navigator.clipboard.writeText(ta.value); ok = true; } catch (e2) { ok = false; } }
    showOut(ok ? "تم النسخ ✔" : "تعذّر النسخ، حدّد النص وانسخه يدوياً.");
  }
  window.onJsonSaved = function (ok, msg) {
    showOut(ok ? "تم حفظ الملف ✔\n" + msg : "تعذّر حفظ الملف: " + msg);
  };
  function downloadText(ta) {
    if (window.Android && Android.saveJson) { Android.saveJson(ta.value, "mech_scene_" + Date.now()); return; }
    try {
      var a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([ta.value], { type: "application/json" }));
      a.download = "mech_scene_" + Date.now() + ".json";
      document.body.appendChild(a); a.click(); document.body.removeChild(a);
    } catch (e) { showOut("تعذّر التنزيل، استخدم النسخ."); }
  }
  window.exportJSON = function () {
    if (!bodies.length) { showOut("لا يوجد شيء لتصديره."); return; }
    var ta = openModal("تصدير المشهد (JSON)", JSON.stringify(serialize()), true,
      [["📋 نسخ", copyText, "primary"], ["⬇ تنزيل ملف", downloadText]]);
    ta.focus(); ta.select();
  };
  window.importJSON = function () {
    openModal("استيراد مشهد: الصق JSON هنا", "", false, [
      ["تحميل", function (ta) {
        var d = null;
        try { d = JSON.parse(ta.value); } catch (e) { d = null; }
        if (!d || !d.bodies) { showOut("JSON غير صالح."); return; }
        pushUndo();
        if (loadScene(d)) { closeModal(); showOut("تم الاستيراد ✔"); } else showOut("JSON غير صالح.");
      }, "primary"],
      ["📁 فتح ملف", function (ta) {
        var inp = document.createElement("input"); inp.type = "file"; inp.accept = ".json,application/json,text/plain";
        inp.addEventListener("change", function () {
          var f = inp.files && inp.files[0]; if (!f) return;
          var rd = new FileReader(); rd.onload = function () { ta.value = String(rd.result || ""); }; rd.readAsText(f);
        });
        inp.click();
      }]
    ]);
  };

  var t2 = document.getElementById("tools2");
  if (t2) {
    t2.appendChild(mkBtn("↪ إعادة", function () { redo(); }));
    t2.appendChild(mkBtn("⬇ تصدير JSON", function () { exportJSON(); }));
    t2.appendChild(mkBtn("⬆ استيراد JSON", function () { importJSON(); }));
  }
  window.mechFix = { version: 2 };
})();
'''

# ==============================================================================
# أدوات القياس الحقيقية (measure_tools.js): قراءات من حالة المحاكاة لا قيم ثابتة
# ==============================================================================
LIVE_MEASURE_IDS = ["digital_caliper", "tape_measure", "protractor", "spirit_level",
                    "digital_tachometer", "test_indicator", "torque_tester", "laser_level"]

MEASURE_HINTS = {
    "digital_caliper": ("قدمة رقمية: تقيس بعد أقرب قطعة (قطر، طول، عدد أسنان). 1 بكسل = 1 سم. غيّر الهدف بزر 🎯.",
                        "Digital caliper: measures the nearest part (diameter, length, teeth). 1 px = 1 cm. Change target with the 🎯 button."),
    "tape_measure": ("شريط قياس: يقيس المسافة بين مركزي قطعتين (والفجوة بين حافتيهما وهل هما متعشقتان). اختر الهدفين بزر 🎯.",
                     "Tape measure: measures the distance between two parts (edge gap and whether they mesh). Pick both targets with 🎯."),
    "protractor": ("منقلة: تقيس زاوية قضيب أو بندول أو دوران قطعة، والفرق بين هدفين إن اخترت الثاني.",
                   "Protractor: measures the angle of a rod, pendulum or rotating part, and the difference between two targets if you pick a second."),
    "spirit_level": ("ميزان ماء: يقيس ميل قضيب أو عارضة عن الأفق مع فقاعة، ويعلن «مستوٍ» تحت 0.5°.",
                     "Spirit level: measures a rod or beam's tilt from horizontal with a bubble, and reports level under 0.5°."),
    "digital_tachometer": ("مقياس سرعة دوران: يعرض rpm الفعلية واتجاهها لقطعة تدور، ونسبة السرعة إلى هدف ثانٍ.",
                           "Digital tachometer: shows the actual rpm and direction of a rotating part, and the speed ratio to a second target."),
    "test_indicator": ("مؤشر اختبار: يسجل إزاحة القطعة عن نقطة الصفر ومداها خلال 6 ثوانٍ (مفيد للكامة والمنزلق). زر ⟲ يصفّر.",
                       "Test indicator: records a part's offset from its zero point and its range over 6 s (useful for cams and sliders). ⟲ re-zeroes."),
    "torque_tester": ("جهاز اختبار عزم: يقيس عزم المحرك أو الفرامل والقدرة، ويعمل فقط عند تفعيل زر 🧪 ديناميكا.",
                      "Torque tester: measures motor or brake torque and power; works only when the 🧪 Dynamics button is on."),
    "laser_level": ("ليزر تسوية: يرسم خطاً أفقياً ويقيس ارتفاع الهدف فوقه أو تحته.",
                    "Laser level: draws a horizontal line and measures the target's height above or below it."),
}
MEASURE_UI_STRINGS = [("📏 قياس حقيقي ✔", "📏 Live measuring ✔")]
for _ar, _en in MEASURE_HINTS.values():
    MEASURE_UI_STRINGS.append((_ar, _en))

MEASURE_TOOLS_JS = r'''/* measure_tools.js: أدوات قياس حقيقية للمختبر الميكانيكي (يُحمَّل بعد mech_dyn_bridge.js)
   كل قراءة تُحسب من حالة المحاكاة الحالية (المواضع والزوايا والسرعات والعزم)، لا قيم ثابتة.
   الوحدات: 100 بكسل = 1 متر، أي 1 بكسل = 1 سم.
   الأدوات: قدمة، شريط قياس، منقلة، ميزان ماء، مقياس سرعة دوران، مؤشر اختبار، اختبار عزم، ليزر تسوية.
   الهدف يُختار تلقائياً (الأقرب ضمن المدى) أو يدوياً من لوحة الخصائص (زر 🎯). */
(function () {
  "use strict";
  if (typeof bodies === "undefined" || typeof mk !== "function" || !window.CUSTOM_DRAW) return;

  var TWO_PI = Math.PI * 2, RANGE = 170, HIST_SEC = 6, simT = 0;
  var PXM = (typeof PX_PER_M !== "undefined" && PX_PER_M > 0) ? PX_PER_M : 100;
  var METERS = { digital_caliper: 1, tape_measure: 1, protractor: 1, spirit_level: 1,
                 digital_tachometer: 1, test_indicator: 1, torque_tester: 1, laser_level: 1 };
  var TWO_TGT = { tape_measure: 1, digital_tachometer: 1, protractor: 1 };
  var HINT_TEXT = __MEASURE_HINTS__;

  function L(ar, en) { return document.documentElement.lang === "en" ? en : ar; }
  function isMeter(b) { return !!METERS[b.type]; }
  function cm(px) { return px * 100 / PXM; }
  function n1(v) { return (Math.round(v * 10) / 10).toFixed(1); }
  function n2(v) { return (Math.round(v * 100) / 100).toFixed(2); }
  function nameOf(t) {
    var n = (typeof NAMES !== "undefined" && NAMES[t.type]) || t.type;
    return (typeof window.zxTr === "function") ? window.zxTr(n) : n;
  }
  function decorative(t) { return !!(window.WS_ICONS && window.WS_ICONS[t.type]); }

  function pos(t) {                       // موضع القطعة (نقطة القياس)
    if (t.type === "spring") return { x: t.bx, y: t.by };
    if (t.type === "slider") return { x: t.bx, y: t.y };
    if (isLink(t)) return { x: (t.x + t.ex) / 2, y: (t.y + t.ey) / 2 };
    return { x: t.x, y: t.y };
  }
  function spinnable(t) {
    return (typeof isRot === "function" && isRot(t)) || (typeof isMotor === "function" && isMotor(t)) ||
           t.type === "ball" || t.type === "wheel";
  }
  function circular(t) { return typeof isCircBody === "function" && isCircBody(t); }
  function lineDeg(t) {                   // اتجاه الخط عن الأفق بالدرجات في [0,180)
    var a;
    if (isLink(t)) a = Math.atan2(-(t.ey - t.y), t.ex - t.x) * 180 / Math.PI;
    else if (t.type === "beam") a = t.deg || 0;
    else return null;
    a = a % 180; if (a < 0) a += 180;
    return a;
  }

  // ------------------------------------------------------------ اختيار الهدف
  function cands(m) {
    var out = [], i, t, p, d;
    for (i = 0; i < bodies.length; i++) {
      t = bodies[i];
      if (t === m || isMeter(t) || decorative(t)) continue;
      p = pos(t); d = dist(m.x, m.y, p.x, p.y);
      if (d <= RANGE + (t.size || 0)) out.push({ b: t, d: d });
    }
    out.sort(function (a, b) { return a.d - b.d; });
    return out;
  }
  function chosen(m, key) {
    var t = m[key] != null ? findBody(m[key]) : null;
    return (t && t !== m && bodies.indexOf(t) >= 0) ? t : null;
  }
  function target(m, key, skip) {
    var t = chosen(m, key), c, i;
    if (t) return t;
    c = cands(m);
    if (m.type === "torque_tester" && key === "tgt") {      // التلقائي: أقرب محرك أو فرامل
      for (i = 0; i < c.length; i++) if ((typeof isMotor === "function" && isMotor(c[i].b)) || c[i].b.type === "brake") return c[i].b;
    }
    for (i = 0; i < c.length; i++) if (c[i].b !== skip) return c[i].b;
    return null;
  }

  // ------------------------------------------------------------ الحالة الداخلية (تنعيم، تاريخ)
  function ensureRef(m, t) {
    var p = pos(t);
    if (!m.ref || m.refId !== t.id) { m.ref = { x: p.x, y: p.y }; m.refId = t.id; m.hist = []; }
    return p;
  }
  function sample(dt) {
    var i, m, t, raw, a, p, d, h;
    for (i = 0; i < bodies.length; i++) {
      m = bodies[i];
      if (!isMeter(m)) continue;
      if (m.type === "digital_tachometer") {
        t = target(m, "tgt", null);
        if (!t || !spinnable(t)) { m.sm = undefined; continue; }
        raw = t.w * 60 / TWO_PI;
        if (m.smId !== t.id || m.sm === undefined) { m.smId = t.id; m.sm = raw; }
        else { a = 1 - Math.exp(-dt / 0.2); m.sm += (raw - m.sm) * a; }
      } else if (m.type === "test_indicator") {
        t = target(m, "tgt", null);
        if (!t) continue;
        p = ensureRef(m, t);
        d = Math.sqrt((p.x - m.ref.x) * (p.x - m.ref.x) + (p.y - m.ref.y) * (p.y - m.ref.y));
        h = m.hist; h.push({ t: simT, v: d });
        while (h.length && h[0].t < simT - HIST_SEC) h.shift();
      }
    }
  }

  // ------------------------------------------------------------ القراءات
  function read(m) {
    var r = { lines: [], t1: null, t2: null, ok: false }, t, t2 = null, p, q, d, a, a2, i, rr;
    t = target(m, "tgt", null);
    if (m.type === "tape_measure") t2 = target(m, "tgt2", t);
    else if (TWO_TGT[m.type]) t2 = chosen(m, "tgt2");
    if (m.type === "laser_level") r.laserY = m.y;
    if (!t) { r.lines.push(L("لا هدف ضمن المدى", "No target in range")); return r; }
    r.t1 = t; r.t2 = t2; r.ok = true;
    r.lines.push(nameOf(t));

    if (m.type === "digital_caliper") {
      if (isLink(t)) r.lines.push(L("الطول: ", "Length: ") + n1(cm(dist(t.x, t.y, t.ex, t.ey))) + " cm");
      else if (t.type === "beam") {
        r.lines.push(L("الطول: ", "Length: ") + n1(cm(t.len)) + " cm");
        r.lines.push(L("السماكة: ", "Thickness: ") + n1(cm(t.size)) + " cm");
      } else if (t.type === "weight") r.lines.push(L("الضلع: ", "Side: ") + n1(cm(2 * t.size)) + " cm");
      else if (circular(t)) {
        r.lines.push(L("القطر: ", "Diameter: ") + n1(cm(2 * t.size)) + " cm");
        if ((t.type === "gear" || t.type === "bevel") && typeof teethOf === "function")
          r.lines.push(L("عدد الأسنان: ", "Teeth: ") + teethOf(t.size));
      } else {
        r.lines.push(L("الحجم: ", "Size: ") + n1(cm(t.size)) + " cm");
        if (t.len) r.lines.push(L("الطول: ", "Length: ") + n1(cm(t.len)) + " cm");
      }
    } else if (m.type === "tape_measure") {
      if (!t2) { r.lines.push(L("اختر هدفاً ثانياً", "Pick a second target")); return r; }
      p = pos(t); q = pos(t2); d = dist(p.x, p.y, q.x, q.y);
      r.lines[0] = nameOf(t) + " ↔ " + nameOf(t2);
      r.lines.push(L("بين المركزين: ", "Center distance: ") + n1(cm(d)) + " cm");
      if (circular(t) && circular(t2)) {
        r.lines.push(L("بين الحافتين: ", "Edge gap: ") + n1(cm(d - t.size - t2.size)) + " cm");
        try {
          if (typeof meshing === "function")
            r.lines.push(L("التعشيق: ", "Meshing: ") + (meshing(t, t2) ? L("نعم ✔", "yes ✔") : L("لا", "no")));
        } catch (e) { /* لا شيء */ }
      }
      r.dist = d;
    } else if (m.type === "protractor") {
      a = lineDeg(t);
      if (a !== null) {
        r.lines.push(L("عن الأفق: ", "From horizontal: ") + n1(a) + "°");
        a2 = t2 ? lineDeg(t2) : null;
        if (a2 !== null) { d = Math.abs(a - a2); if (d > 90) d = 180 - d; r.lines.push(L("بين الخطين: ", "Between lines: ") + n1(d) + "°"); }
      } else if (t.type === "pendulum") {
        r.lines.push(L("الانحراف عن الشاقول: ", "From vertical: ") + n1(t.th * 180 / Math.PI) + "°");
      } else if (spinnable(t)) {
        a = (((t.angle * 180 / Math.PI) % 360) + 360) % 360;
        r.lines.push(L("زاوية الدوران: ", "Rotation angle: ") + n1(a) + "°");
        if (t2 && spinnable(t2)) {
          a2 = (((t2.angle * 180 / Math.PI) % 360) + 360) % 360;
          d = a - a2; while (d > 180) d -= 360; while (d <= -180) d += 360;
          r.lines.push(L("الفرق بين الزاويتين: ", "Angle difference: ") + n1(d) + "°");
        }
      } else r.lines.push(L("لا زاوية قابلة للقياس", "No measurable angle"));
    } else if (m.type === "spirit_level") {
      a = lineDeg(t);
      if (a === null) { r.lines.push(L("اختر قضيباً أو عارضة", "Pick a rod or beam")); return r; }
      d = a > 90 ? a - 180 : a;
      r.tilt = d;
      r.lines.push(L("الميل: ", "Tilt: ") + n1(d) + "°");
      r.lines.push(Math.abs(d) < 0.5 ? L("مستوٍ ✔", "level ✔") : L("غير مستوٍ", "not level"));
    } else if (m.type === "digital_tachometer") {
      if (!spinnable(t)) { r.lines.push(L("الهدف لا يدور", "Target does not rotate")); return r; }
      d = t.w * 60 / TWO_PI;
      a = (m.smId === t.id && m.sm !== undefined) ? m.sm : d;
      r.rpm = a;
      r.lines.push(n1(Math.abs(a)) + " rpm " + (a > 0.05 ? "↻" : (a < -0.05 ? "↺" : "")));
      r.lines.push(n2(Math.abs(t.w)) + " rad/s");
      if (t2 && spinnable(t2)) {
        a2 = t2.w * 60 / TWO_PI;
        r.lines.push(nameOf(t2) + ": " + n1(Math.abs(a2)) + " rpm");
        if (Math.abs(a2) > 0.05) {
          r.lines.push(L("النسبة: ", "Ratio: ") + n2(Math.abs(d / a2)) + " : 1" + (d * a2 < 0 ? L(" (عكسي)", " (reversed)") : ""));
        }
      }
    } else if (m.type === "test_indicator") {
      p = ensureRef(m, t);
      d = dist(p.x, p.y, m.ref.x, m.ref.y);
      r.lines.push(L("الإزاحة عن الصفر: ", "Offset from zero: ") + n1(cm(d)) + " cm");
      r.lines.push("Δx " + n1(cm(p.x - m.ref.x)) + "   Δy " + n1(cm(p.y - m.ref.y)));
      if (m.hist && m.hist.length > 1) {
        var mn = 1e9, mx = -1e9;
        for (i = 0; i < m.hist.length; i++) { mn = Math.min(mn, m.hist[i].v); mx = Math.max(mx, m.hist[i].v); }
        r.tir = mx - mn;
        r.lines.push(L("المدى خلال ", "Range over ") + HIST_SEC + L("ث: ", "s: ") + n1(cm(mx - mn)) + " cm");
      }
    } else if (m.type === "torque_tester") {
      if (!t.dynOn) { r.lines.push(L("فعّل زر 🧪 ديناميكا", "Turn on the 🧪 Dynamics button")); return r; }
      if (!((typeof isMotor === "function" && isMotor(t)) || t.type === "brake")) {
        r.lines.push(L("اختر المحرك أو الفرامل", "Pick the motor or brake")); return r;
      }
      rr = t.torque || 0;
      r.torque = rr;
      r.lines.push(L("العزم: ", "Torque: ") + n2(rr) + " N·m");
      r.lines.push(L("القدرة: ", "Power: ") + n2(Math.abs(rr * t.w)) + " W");
    } else if (m.type === "laser_level") {
      p = pos(t); d = p.y - m.y;
      r.lines.push(Math.abs(cm(d)) < 0.5 ? L("على الخط ✔", "on the line ✔")
        : n1(Math.abs(cm(d))) + " cm " + (d < 0 ? L("فوق الخط", "above the line") : L("تحت الخط", "below the line")));
    }
    return r;
  }

  // ------------------------------------------------------------ تهيئة وحقول
  HINT_TEXT && Object.keys(HINT_TEXT).forEach(function (k) { HINTS[k] = HINT_TEXT[k]; });

  var _mk = mk;
  mk = function (type, x, y, o) {
    var b = _mk(type, x, y, o);
    if (METERS[type] && !(o && o.size !== undefined)) b.size = 20;
    return b;
  };

  var _fieldsFor = fieldsFor;
  fieldsFor = function (b) {
    var f = _fieldsFor(b);
    if (isMeter(b)) f = f.filter(function (x) { return x.k !== "len"; });
    return f;
  };

  var _showProps = showProps;
  showProps = function (b) {
    _showProps(b);
    if (!isMeter(b)) return;
    function mkBtn(fn) {
      var bt = document.createElement("button");
      bt.addEventListener("click", function () { fn(); paint(); });
      return bt;
    }
    var btns = [];
    function paint() { btns.forEach(function (x) { x.bt.textContent = x.label(); }); }
    function cycle(key) {
      var c = cands(b).map(function (x) { return x.b; }), cur = chosen(b, key), i = cur ? c.indexOf(cur) : -1;
      i = c.length ? i + 1 : 0;
      b[key] = (i >= 0 && i < c.length) ? c[i].id : null;      // آخر خطوة = تلقائي
    }
    function add(label, fn) {
      var bt = mkBtn(fn); btns.push({ bt: bt, label: label }); pFields.appendChild(bt);
    }
    add(function () {
      var t = chosen(b, "tgt");
      return "🎯 " + L("الهدف: ", "Target: ") + (t ? nameOf(t) : L("تلقائي", "auto"));
    }, function () { cycle("tgt"); });
    if (TWO_TGT[b.type]) add(function () {
      var t = chosen(b, "tgt2");
      return "🎯 " + L("الهدف 2: ", "Target 2: ") + (t ? nameOf(t) : L("تلقائي", "auto"));
    }, function () { cycle("tgt2"); });
    if (b.type === "test_indicator") add(function () { return "⟲ " + L("صفّر", "Zero"); },
      function () { b.ref = null; b.hist = []; });
    paint();
  };

  // ------------------------------------------------------------ الرسم
  Object.keys(METERS).forEach(function (type) {
    CUSTOM_DRAW[type] = function (b) {
      var r = b.size, ico = (window.WS_ICONS && window.WS_ICONS[type]) || "📏";
      ctx.save();
      ctx.translate(b.x, b.y);
      ctx.fillStyle = "rgba(15,23,42,.92)"; ctx.strokeStyle = "#2dd4bf"; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.arc(0, 0, r, 0, TWO_PI); ctx.fill(); ctx.stroke();
      ctx.font = Math.round(r * 0.95) + "px system-ui"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.fillStyle = "#e2e8f0"; ctx.fillText(ico, 0, 1);
      ctx.restore();
    };
  });

  function overlay(m) {
    var r = read(m), i, w = 0, h, x, y, p, q, lh = 15;
    ctx.save();
    ctx.textBaseline = "alphabetic"; ctx.textAlign = "center";
    if (m.type === "laser_level") {
      ctx.strokeStyle = "rgba(239,68,68,.75)"; ctx.lineWidth = 1.5; ctx.setLineDash([]);
      ctx.beginPath(); ctx.moveTo(0, m.y); ctx.lineTo(W, m.y); ctx.stroke();
    }
    ctx.strokeStyle = "rgba(45,212,191,.8)"; ctx.fillStyle = "rgba(45,212,191,.9)"; ctx.lineWidth = 1.5;
    if (r.t1) {
      p = pos(r.t1);
      ctx.setLineDash([5, 4]);
      ctx.beginPath();
      if (m.type === "tape_measure" && r.t2) { q = pos(r.t2); ctx.moveTo(p.x, p.y); ctx.lineTo(q.x, q.y); }
      else { ctx.moveTo(m.x, m.y); ctx.lineTo(p.x, p.y); }
      ctx.stroke(); ctx.setLineDash([]);
      ctx.beginPath(); ctx.arc(p.x, p.y, 3.5, 0, TWO_PI); ctx.fill();
      if (m.type === "tape_measure" && r.t2) { ctx.beginPath(); ctx.arc(q.x, q.y, 3.5, 0, TWO_PI); ctx.fill(); }
    }
    ctx.font = "11px system-ui";
    for (i = 0; i < r.lines.length; i++) w = Math.max(w, ctx.measureText(r.lines[i]).width);
    w += 16; h = r.lines.length * lh + 8;
    x = Math.max(w / 2 + 4, Math.min(W - w / 2 - 4, m.x));
    y = m.y - m.size - 10 - h;
    if (y < 4) y = m.y + m.size + 22;
    ctx.fillStyle = "rgba(15,23,42,.94)"; ctx.strokeStyle = "#2dd4bf"; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.roundRect(x - w / 2, y, w, h, 7); ctx.fill(); ctx.stroke();
    ctx.fillStyle = "#e2e8f0";
    for (i = 0; i < r.lines.length; i++) ctx.fillText(r.lines[i], x, y + 5 + lh * (i + 0.8));
    if (m.type === "spirit_level" && r.tilt !== undefined) {              // فقاعة الميزان
      var bx = x, by = y + h + 9, vw = 46, off = Math.max(-1, Math.min(1, r.tilt / 10)) * (vw / 2 - 6);
      ctx.fillStyle = "rgba(15,23,42,.94)"; ctx.strokeStyle = "#2dd4bf";
      ctx.beginPath(); ctx.roundRect(bx - vw / 2, by - 6, vw, 12, 6); ctx.fill(); ctx.stroke();
      ctx.fillStyle = Math.abs(r.tilt) < 0.5 ? "#22c55e" : "#fbbf24";
      ctx.beginPath(); ctx.arc(bx + off, by, 4, 0, TWO_PI); ctx.fill();
    }
    ctx.restore();
  }

  var _draw = draw;
  draw = function () {
    _draw();
    for (var i = 0; i < bodies.length; i++) if (isMeter(bodies[i])) overlay(bodies[i]);
  };

  var _step = step;
  step = function (dt) {
    _step(dt);
    simT += dt;
    sample(dt);
  };

  // ------------------------------------------------------------ حفظ الأهداف مع المشهد
  var _serialize = serialize;
  serialize = function () {
    var s = _serialize(), idx = {}, i, b, o;
    bodies.forEach(function (x, k) { idx[x.id] = k; });
    for (i = 0; i < bodies.length && s && s.bodies && i < s.bodies.length; i++) {
      b = bodies[i]; o = s.bodies[i];
      if (!isMeter(b)) continue;
      if (b.tgt != null && idx[b.tgt] !== undefined) o.tgtI = idx[b.tgt];
      if (b.tgt2 != null && idx[b.tgt2] !== undefined) o.tgt2I = idx[b.tgt2];
    }
    return s;
  };
  var _loadScene = loadScene;
  loadScene = function (s) {
    var ok = _loadScene(s), map = [], i, k = 0, it;
    if (!ok || !s || !s.bodies) return ok;
    for (i = 0; i < s.bodies.length && i < 600; i++) {            // نفس ترشيح loadScene الأصلي
      it = s.bodies[i];
      if (it && TYPES.indexOf(String(it.type)) >= 0) { map[i] = bodies[k] || null; k++; } else map[i] = null;
    }
    for (i = 0; i < s.bodies.length && i < 600; i++) {
      it = s.bodies[i];
      if (!map[i] || !isMeter(map[i])) continue;
      if (it.tgtI != null && map[it.tgtI]) map[i].tgt = map[it.tgtI].id;
      if (it.tgt2I != null && map[it.tgt2I]) map[i].tgt2 = map[it.tgt2I].id;
    }
    return ok;
  };

  window.MeasureTools = { read: read, sample: sample, cands: cands, isMeter: isMeter };
})();
'''

MEASURE_TEST_JS = r'''// تشغيل: python3 mech_patch.py --test  (يختبر منطق measure_tools.js بقطع وهمية، دون متصفح)
const vm = require('vm'), fs = require('fs'), assert = require('assert'), path = require('path');
const SRC = fs.readFileSync(path.join(__dirname, '..', 'measure_tools.js'), 'utf8')
  .replace('__MEASURE_HINTS__', '{"digital_caliper":"h"}');
const METERS = ['digital_caliper','tape_measure','protractor','spirit_level','digital_tachometer','test_indicator','torque_tester','laser_level'];

function sandbox() {
  const sb = { console, W: 600, H: 800, PX_PER_M: 100, bodies: [], uid: 1, NAMES: {}, HINTS: {}, WS_ICONS: { hammer: '🔨' } };
  METERS.forEach(m => sb.WS_ICONS[m] = '📏');
  sb.TYPES = ['gear','ball','rod','motor','pendulum','beam','brake','hammer'].concat(METERS);
  sb.window = sb;
  sb.document = { documentElement: { lang: 'ar' }, createElement: () => ({ addEventListener() {} }) };
  sb.CUSTOM_DRAW = {};
  sb.dist = (a, b, c, d) => Math.hypot(c - a, d - b);
  sb.isLink = b => ['rod','belt','chain'].includes(b.type);
  sb.isMotor = b => b.type === 'motor' || b.type === 'dc_motor';
  sb.isRot = b => ['gear','motor','dc_motor'].includes(b.type);
  sb.isCircBody = b => b.type === 'ball' || sb.isRot(b);
  sb.findBody = id => sb.bodies.find(b => b.id === id);
  sb.meshing = (a, c) => Math.hypot(a.x - c.x, a.y - c.y) <= a.size + c.size + 8;
  sb.mk = (type, x, y, o) => Object.assign({ id: sb.uid++, type, x, y, size: 30, len: 120, w: 0, angle: 0, ex: x, ey: y, th: 0, deg: 0, bx: x, by: y }, o || {});
  sb.step = () => {}; sb.draw = () => {};
  sb.serialize = () => ({ bodies: sb.bodies.map(b => ({ type: b.type, x: b.x, y: b.y, size: b.size })) });
  sb.loadScene = s => { sb.bodies = s.bodies.filter(it => sb.TYPES.includes(it.type)).map(it => sb.mk(it.type, it.x, it.y, { size: it.size })); return sb.bodies.length > 0; };
  sb.fieldsFor = () => [{ k: 'size' }, { k: 'len' }];
  sb.showProps = () => {}; sb.pFields = { appendChild() {} };
  sb.ctx = {};
  vm.createContext(sb); vm.runInContext(SRC, sb);
  return sb;
}
const add = (sb, t, x, y, o) => { const b = sb.mk(t, x, y, o); sb.bodies.push(b); return b; };
const text = r => r.lines.join(' | ');

// قدمة: قطر الترس وعدد أسنانه، وتجاهل أدوات الورشة الشكلية
let sb = sandbox(); sb.teethOf = s => Math.round(s / 2);
add(sb, 'hammer', 300, 255, {}); add(sb, 'gear', 300, 300, { size: 40 });
let cal = add(sb, 'digital_caliper', 300, 250, {});
assert.strictEqual(cal.size, 20, 'حجم افتراضي');
let r = sb.MeasureTools.read(cal); console.log('caliper:', text(r));
assert(text(r).includes('80.0 cm') && text(r).includes('20'), text(r));
assert(!text(r).includes('hammer'));

// بعيد عن كل شيء
sb = sandbox(); add(sb, 'gear', 50, 50, {}); cal = add(sb, 'digital_caliper', 500, 700, {});
assert(text(sb.MeasureTools.read(cal)).includes('لا هدف'));

// شريط: المسافة والفجوة والتعشيق
sb = sandbox(); add(sb, 'gear', 200, 300, { size: 30 }); add(sb, 'gear', 256, 300, { size: 20 });
let tp = add(sb, 'tape_measure', 228, 360, {});
r = sb.MeasureTools.read(tp); console.log('tape:', text(r));
assert(text(r).includes('56.0 cm') && text(r).includes('6.0 cm') && text(r).includes('نعم'), text(r));
sb.bodies[1].x = 330; r = sb.MeasureTools.read(tp);
assert(text(r).includes('130.0') && text(r).includes('لا'), text(r));

// منقلة: خط 45° وبندول ودوران وفرق زاويتين
sb = sandbox(); add(sb, 'rod', 100, 100, { ex: 200, ey: 0 });
let pr = add(sb, 'protractor', 150, 120, {});
r = sb.MeasureTools.read(pr); console.log('protractor:', text(r)); assert(text(r).includes('45.0°'));
sb = sandbox(); add(sb, 'pendulum', 300, 100, { th: 0.5 }); pr = add(sb, 'protractor', 300, 150, {});
assert(text(sb.MeasureTools.read(pr)).includes('28.6°'));
sb = sandbox(); let g1 = add(sb, 'gear', 200, 300, { angle: Math.PI / 2 }), g2 = add(sb, 'gear', 280, 300, { angle: Math.PI / 6 });
pr = add(sb, 'protractor', 240, 360, {}); pr.tgt = g1.id; pr.tgt2 = g2.id;
r = sb.MeasureTools.read(pr); console.log('protractor2:', text(r)); assert(text(r).includes('60.0°'), text(r));

// ميزان ماء
sb = sandbox(); add(sb, 'beam', 300, 300, { deg: 0 }); let sl = add(sb, 'spirit_level', 300, 350, {});
r = sb.MeasureTools.read(sl); assert(r.tilt === 0 && text(r).includes('مستوٍ'));
sb.bodies[0].deg = 3; r = sb.MeasureTools.read(sl); console.log('spirit:', text(r));
assert(Math.abs(r.tilt - 3) < 1e-9 && text(r).includes('غير مستوٍ'));
sb.bodies[0].deg = 177; r = sb.MeasureTools.read(sl); assert(Math.abs(r.tilt + 3) < 1e-9);

// مقياس سرعة الدوران: rpm واتجاه ونسبة وتنعيم
sb = sandbox(); g1 = add(sb, 'gear', 200, 300, { w: 2 * Math.PI }); g2 = add(sb, 'gear', 280, 300, { w: -Math.PI });
let tc = add(sb, 'digital_tachometer', 200, 360, {}); tc.tgt = g1.id; tc.tgt2 = g2.id;
r = sb.MeasureTools.read(tc); console.log('tach:', text(r));
assert(text(r).includes('60.0 rpm') && text(r).includes('2.00 : 1') && text(r).includes('عكسي'), text(r));
g1.w = 4 * Math.PI; for (let i = 0; i < 200; i++) sb.MeasureTools.sample(0.016);
assert(Math.abs(sb.MeasureTools.read(tc).rpm - 120) < 1, 'تنعيم يتقارب');
g1.w = 0; sb.MeasureTools.sample(0.016); assert(sb.MeasureTools.read(tc).rpm > 100, 'التنعيم لا يقفز');
sb = sandbox(); let ball = add(sb, 'rod', 200, 300, {}); tc = add(sb, 'digital_tachometer', 200, 360, {});
assert(text(sb.MeasureTools.read(tc)).includes('لا يدور'));

// مؤشر اختبار: الإزاحة والمدى والتصفير
sb = sandbox(); ball = add(sb, 'ball', 300, 300, { size: 10 }); let ti = add(sb, 'test_indicator', 300, 360, {});
sb.MeasureTools.read(ti);
for (let k = 0; k < 10; k++) { ball.x = 300 + 5 * Math.sin(k); sb.step(0.1); sb.MeasureTools.sample(0.1); }
r = sb.MeasureTools.read(ti); console.log('indicator:', text(r)); assert(r.tir > 4 && r.tir < 5.1, 'TIR ' + r.tir);
ball.x = 300; ball.y = 340; r = sb.MeasureTools.read(ti); assert(text(r).includes('40.0'), text(r));
ti.ref = null; r = sb.MeasureTools.read(ti); assert(text(r).includes('0.0 cm'), text(r));

// اختبار العزم: صادق في كل حالة
sb = sandbox(); let mt = add(sb, 'motor', 200, 300, { w: 10, size: 25 }), gg = add(sb, 'gear', 270, 300, { size: 30 });
let tq = add(sb, 'torque_tester', 235, 360, {});
assert(text(sb.MeasureTools.read(tq)).includes('ديناميكا'));
mt.dynOn = true; mt.torque = 0.5; r = sb.MeasureTools.read(tq); console.log('torque:', text(r));
assert(text(r).includes('0.50 N·m') && text(r).includes('5.00 W'), text(r));
tq.tgt = gg.id; gg.dynOn = true; assert(text(sb.MeasureTools.read(tq)).includes('اختر المحرك'));

// ليزر
sb = sandbox(); ball = add(sb, 'ball', 300, 300, { size: 10 }); let lz = add(sb, 'laser_level', 100, 320, {});
lz.tgt = ball.id; r = sb.MeasureTools.read(lz); console.log('laser:', text(r));
assert(text(r).includes('20.0 cm') && text(r).includes('فوق الخط') && r.laserY === 320);
ball.y = 320; assert(text(sb.MeasureTools.read(lz)).includes('على الخط'));

// حقول الخصائص وحفظ الهدف مع المشهد
sb = sandbox(); assert(!sb.fieldsFor(sb.mk('digital_caliper', 1, 1)).some(f => f.k === 'len'));
assert(sb.fieldsFor(sb.mk('gear', 1, 1)).some(f => f.k === 'len'));
sb = sandbox(); add(sb, 'gear', 200, 300, {}); const g3 = add(sb, 'gear', 260, 300, {}); cal = add(sb, 'digital_caliper', 230, 360, {}); cal.tgt = g3.id;
const snap = JSON.parse(JSON.stringify(sb.serialize())); assert.strictEqual(snap.bodies[2].tgtI, 1);
sb.loadScene(snap); const lc = sb.bodies.find(b => b.type === 'digital_caliper');
assert.strictEqual(lc.tgt, sb.bodies[1].id, 'الهدف يعود بعد التحميل');
console.log('ALL MEASURE TESTS PASSED');
'''


def _split_live_measure_group():
    """ينقل أدوات القياس الحقيقية من مجموعتي «عدة الورشة» و«قياس وفحص» إلى مجموعة مستقلة بعد «قياس وفحص»."""
    live, groups, at = {}, [], None
    for g in WS_GROUPS:
        keep = []
        for it in g[4]:
            iid = it.split("|")[0]
            if iid in LIVE_MEASURE_IDS:
                live[iid] = it
            else:
                keep.append(it)
        groups.append((g[0], g[1], g[2], g[3], keep))
        if g[0] == "measure":
            at = len(groups)
    missing = [i for i in LIVE_MEASURE_IDS if i not in live]
    if missing or at is None:
        print("   ! أدوات القياس: لم أجد", missing or "مجموعة measure", "- تُركت المجموعات كما هي")
        return
    groups.insert(at, ("measure_live", "📏 قياس حقيقي ✔", "📏 Live measuring ✔",
                       "أداة قياس حقيقية: تقرأ حالة المحاكاة؛ اختر الهدف من لوحة الخصائص (🎯).",
                       [live[i] for i in LIVE_MEASURE_IDS]))
    WS_GROUPS[:] = groups


_split_live_measure_group()


def build_measure_js():
    hints = {k: v[0] for k, v in MEASURE_HINTS.items()}
    return MEASURE_TOOLS_JS.replace("__MEASURE_HINTS__", json.dumps(hints, ensure_ascii=False))


def build_workshop_js():
    groups = []
    for gid, title, title_en, hint, items in WS_GROUPS:
        groups.append({"id": gid, "title": title, "hint": hint,
                       "items": [it.split("|") for it in items]})
    tpls = [list(t[:5]) for t in WS_TEMPLATES]
    js = WORKSHOP_JS.replace("__WS_GROUPS__", json.dumps(groups, ensure_ascii=False))
    js = js.replace("__WS_TPLS__", json.dumps(tpls, ensure_ascii=False))
    return js


def workshop_dict_lines():
    """أسطر تُضاف إلى قاموس الترجمة (عربي ← English) في صفحة المختبر."""
    pairs = []
    for _gid, title, title_en, _hint, items in WS_GROUPS:
        pairs.append((title, title_en))
        for it in items:
            _t, ar, en, _ic = it.split("|")
            pairs.append(("+ " + ar, "+ " + en))
            pairs.append((ar, en))
    for _id, ar, en, icon, desc, desc_en in WS_TEMPLATES:
        pairs.append((icon + " " + ar, icon + " " + en))
        pairs.append((ar, en))
        pairs.append((desc, desc_en))
    pairs.extend(WS_UI_STRINGS)
    pairs.extend(FIX_UI_STRINGS)
    pairs.extend(MEASURE_UI_STRINGS)
    pairs.extend(REAL_UI_STRINGS)
    seen, lines = set(), []
    for k, v in pairs:
        if k in seen:
            continue
        seen.add(k)
        lines.append("%s:%s," % (json.dumps(k, ensure_ascii=False), json.dumps(v, ensure_ascii=False)))
    return "\n".join(lines) + "\n"


def apply_workshop_html(html):
    """يُدخل سكربت الورشة ورسم الرموز وترجمة الورشة في صفحة المختبر دون المساس بالباقي."""
    anchors = [
        ('<script src="robot_physics.js"></script>',
         '<script src="robot_physics.js"></script>\n<script src="workshop.js"></script>'),
        ('<script src="mech_dyn_bridge.js"></script>',
         '<script src="mech_dyn_bridge.js"></script>\n<script src="measure_tools.js"></script>'),
        ('<script src="measure_tools.js"></script>',
         '<script src="measure_tools.js"></script>\n<script src="mech_real.js"></script>'),
        ('var DICT = {', 'var DICT = {\n' + workshop_dict_lines()),
        ('ctx.fillText(label, 0, radius + 14);',
         'if (window.WS_ICONS && WS_ICONS[b.type]) { ctx.save(); ctx.font = Math.round(radius * 0.95) + "px system-ui"; '
         'ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText(WS_ICONS[b.type], 0, 1); ctx.restore(); }\n'
         '      ctx.fillText(label, 0, radius + 14);'),
    ]
    for old, new in anchors:
        if html.count(old) != 1:
            print("   ! الورشة: لم أجد نقطة الإدراج بشكل فريد:", old[:40])
            continue
        html = html.replace(old, new, 1)
    return html


# ==============================================================================
# 2d. حزمة القطع الحقيقية (assets/mech_real.js)
#     الهدف: تقليص الفجوة بين عدد القطع وعمقها. كل قطعة هنا تُبنى على نموذج فيزيائي موجود فعلاً
#     (ترس، نابض مخمّد، فرامل، قابض) أو على نموذج جديد (وصلة أعمدة) بمعاملات خاصة بها،
#     وتُنقل إلى مجموعة «فيزياء حقيقية ✔» مع وصف صريح لما يُحسب وما لا يُحسب.
#     مصدر الحقيقة الوحيد: REAL_PARTS. منه تُولَّد القطع والتلميحات والترجمة والاختبارات.
# ==============================================================================
REAL_BASES = ("gear", "spring_damper", "brake", "clutch", "coupling", "ring_gear", "bevel",
              "pulley", "flywheel", "worm", "ratchet", "motor")


def _rp(pid, base, ar, en, set_, hint, hint_en, real, real_en):
    return {"id": pid, "base": base, "ar": ar, "en": en, "set": set_,
            "hint": hint, "hintEn": hint_en, "real": real, "realEn": real_en}


_GEAR_REAL = ("نسبة السرعة بنصفي القطر، عكس الاتجاه، نقل العزم، الكفاءة، الخلوص",
              "speed ratio from radii, direction reversal, torque transfer, efficiency, backlash")
_SPR_REAL = ("ثابت النابض k والتخميد (damp): تذبذب كتلة معلّقة وتخميده",
             "spring rate k and damping: oscillation and decay of a hanging mass")
_BRK_REAL = ("عزم فرملة كولومب محدود (tq) يقاوم دوران القطعة المجاورة، يعمل مع تشغيل الديناميكا",
             "limited Coulomb braking torque (tq) opposing the neighbouring part; needs dynamics ON")
_CLU_REAL = ("وصل أو فصل انتقال الحركة بين القطعتين اللتين يتوسطهما",
             "connects or disconnects motion between the two parts it sits between")
_RING_REAL = ("تعشيق من الداخل: يدور البنيون داخل الحلقة بالاتجاه نفسه، نسبة السرعة r÷R، المسافة بين المركزين R−r، الكفاءة والخلوص",
              "internal mesh: the pinion turns inside the ring in the same direction, speed ratio r÷R, centre distance R−r, efficiency and backlash")
_BEV_REAL = ("محوران متعامدان: ترسان مخروطيان بنسبة نصفي القطر، الاتجاه نفسه في المسقط، الكفاءة والخلوص",
             "perpendicular shafts: two bevel gears with the radius ratio, same sense in the projection, efficiency and backlash")
_CPL_REAL = ("نقل الدوران 1:1 بالاتجاه نفسه، كفاءة eta، قصور ذاتي، بلا خلوص",
             "1:1 same-direction rotation transfer, efficiency eta, inertia, no backlash")


_PUL_REAL = ("نقل الدوران بحزام أو سلسلة: الاتجاه نفسه، نسبة السرعة بنصفي القطر، الكفاءة eta، القصور من الكتلة والمادة",
             "belt or chain drive: same direction, speed ratio from the radii, efficiency eta, inertia from mass and material")
_FLY_REAL = ("قصور ذاتي حقيقي من الكتلة (يتبع المادة والسماكة): تتسارع ببطء وتخزّن طاقة حركية",
             "real inertia from its mass (follows material and thickness): spins up slowly and stores kinetic energy")
_WRM_REAL = ("ينقل إلى ترس مجاور بنسبة 1 : عدد أسنانه، قفل ذاتي (eta ≤ 0.5): لا تعكسه العجلة",
             "drives a mating wheel at 1 : its tooth count, self-locking (eta <= 0.5): the wheel cannot back-drive it")
_WHL_REAL = ("تتعشق مع دودي بنسبة 1 : عدد أسنانها (من نصف القطر)، والقفل الذاتي يمنع عكس الحركة منها",
             "meshes with a worm at 1 : its tooth count (from the radius); self-locking stops it back-driving the worm")
_RCH_REAL = ("دوران في اتجاه واحد فقط ويُقفل في الآخر، ويُضبط الاتجاه من الخاصية ori",
             "turns in one direction only and locks in the other; the direction is set by the ori property")
_MOT_REAL = ("منحنى عزم-سرعة حقيقي: سرعة بلا حمل وعزم استعصاء، يتباطأ تحت الحمل ويتوقف عند عزم الاستعصاء (stall)",
             "real torque-speed curve: no-load speed and stall torque; slows under load and stalls at the stall torque")


def _spr_hint(first, first_en):
    return (first + " كتلة معلّقة رأسياً: اضبط k وdamp ثم اسحب الكتلة وأفلتها لترى التذبذب.",
            first_en + " A hanging mass: tune k and damp, then drag the mass and release it.")


def _cpl_hint(first, first_en):
    return (first + " ضعها بين عمودين (ترسين أو محرك وترس) ليدورا معاً بالسرعة والاتجاه نفسيهما.",
            first_en + " Place it between two shafts (gears, or motor and gear) so they turn together at the same speed and direction.")


REAL_PARTS = [
    # --- ترس (النموذج: ترس خارجي بأسنان) ---
    _rp("gear_pinion", "gear", "بنيون (ترس صغير)", "Pinion", {"size": 22, "eta": 0.98},
        "بنيون: ترس صغير يقود ترساً أكبر فيخفّض السرعة ويرفع العزم بنسبة نصفي القطر. قرّبه من محرك أو ترس ليتعشق.",
        "Pinion: a small gear driving a larger one, trading speed for torque by the radius ratio. Put it next to a motor or gear to mesh.",
        *_GEAR_REAL),
    _rp("helical_gear", "gear", "ترس مائل الأسنان", "Helical gear", {"size": 36, "eta": 0.97},
        "ترس مائل الأسنان: يُنمذَج هنا كترس عادي بكفاءة 0.97؛ الدفع المحوري وزاوية الميل غير مُنمذجين.",
        "Helical gear: modelled here as a spur gear with 0.97 efficiency; axial thrust and helix angle are not modelled.",
        *_GEAR_REAL),
    _rp("double_helical_gear", "gear", "ترس مائل مزدوج", "Double helical gear", {"size": 36, "eta": 0.97},
        "ترس مائل مزدوج: يُنمذَج كترس عادي بكفاءة 0.97؛ إلغاء الدفع المحوري في الواقع غير مُنمذج.",
        "Double helical gear: modelled as a spur gear with 0.97 efficiency; thrust cancellation is not modelled.",
        *_GEAR_REAL),
    _rp("friction_wheel", "gear", "عجلة احتكاك", "Friction wheel", {"size": 30, "eta": 0.9, "lash": 0},
        "عجلة احتكاك: تنقل الدوران بالتماس دون أسنان بكفاءة 0.90 وبلا خلوص؛ الانزلاق عند الحمل الزائد غير مُنمذج.",
        "Friction wheel: transmits rotation by contact, 0.90 efficiency, no backlash; slip under overload is not modelled.",
        *_GEAR_REAL),
    _rp("idler_gear", "gear", "ترس وسيط", "Idler gear", {"size": 28, "eta": 0.98},
        "ترس وسيط: يوضع بين ترسين فيعكس الاتجاه دون تغيير النسبة الكلية بينهما.",
        "Idler gear: sits between two gears, reversing direction without changing their overall ratio.",
        *_GEAR_REAL),
    # --- نابض ومخمّد (النموذج: كتلة معلّقة بنابض ومخمّد) ---
    _rp("coilover", "spring_damper", "نابض ممتص (كويل أوفر)", "Coilover", {"k": 120, "damp": 4, "len": 110},
        *_spr_hint("كويل أوفر: نابض مع ممتص، k=120 وتخميد متوسط.", "Coilover: spring plus damper, k=120, medium damping."), *_SPR_REAL),
    _rp("gas_spring", "spring_damper", "نابض غازي", "Gas spring", {"k": 50, "damp": 2.5, "len": 100},
        *_spr_hint("نابض غازي: ليّن مع تخميد خفيف.", "Gas spring: soft with light damping."), *_SPR_REAL),
    _rp("compression_spring", "spring_damper", "نابض ضغط", "Compression spring", {"k": 90, "damp": 0.4, "len": 100},
        *_spr_hint("نابض ضغط: تخميد ضعيف فيتذبذب طويلاً.", "Compression spring: weak damping, so it rings for a long time."), *_SPR_REAL),
    _rp("extension_spring", "spring_damper", "نابض شد", "Extension spring", {"k": 70, "damp": 0.4, "len": 100},
        *_spr_hint("نابض شد: تخميد ضعيف.", "Extension spring: weak damping."), *_SPR_REAL),
    _rp("shock_absorber", "spring_damper", "ممتص صدمات", "Shock absorber", {"k": 25, "damp": 9, "len": 100},
        *_spr_hint("ممتص صدمات: تخميد قوي فيستقر بسرعة دون تذبذب يُذكر.", "Shock absorber: heavy damping, settles quickly with little oscillation."), *_SPR_REAL),
    _rp("leaf_spring", "spring_damper", "نابض ورقي", "Leaf spring", {"k": 160, "damp": 1, "len": 90},
        *_spr_hint("نابض ورقي: صلب وتخميد قليل (احتكاك الأوراق).", "Leaf spring: stiff with little damping (leaf friction)."), *_SPR_REAL),
    _rp("disc_spring", "spring_damper", "نابض قرصي", "Disc spring", {"k": 350, "damp": 0.6, "len": 60},
        *_spr_hint("نابض قرصي: صلب جداً وقصير.", "Disc spring: very stiff and short."), *_SPR_REAL),
    _rp("anti_vibration_mount", "spring_damper", "حامل مانع للاهتزاز", "Anti-vibration mount", {"k": 80, "damp": 6, "len": 70},
        *_spr_hint("حامل مانع للاهتزاز: تخميد عالٍ يمتص الاهتزاز.", "Anti-vibration mount: high damping absorbs vibration."), *_SPR_REAL),
    # --- فرامل (النموذج: عزم كولومب محدود يقاوم القطعة المجاورة) ---
    _rp("brake_caliper", "brake", "ملقط فرامل", "Brake caliper", {"tq": 0.8},
        "ملقط فرامل: ضعه ملاصقاً لعنصر دوّار وفعّله من الخصائص؛ يقاوم الدوران بعزم محدود (tq).",
        "Brake caliper: place it against a rotating part and engage it from the properties; it resists with limited torque (tq).",
        *_BRK_REAL),
    _rp("brake_shoe", "brake", "قالب فرامل", "Brake shoe", {"tq": 0.5},
        "قالب فرامل: فرملة بعزم متوسط (tq=0.5) على العنصر الدوّار الملاصق.",
        "Brake shoe: medium-torque braking (tq=0.5) on the adjacent rotating part.",
        *_BRK_REAL),
    _rp("brake_band", "brake", "فرملة شريطية", "Band brake", {"tq": 0.4},
        "فرملة شريطية: عزم فرملة أقل (tq=0.4).",
        "Band brake: lower braking torque (tq=0.4).",
        *_BRK_REAL),
    _rp("electromagnetic_brake", "brake", "فرامل كهرومغناطيسية", "Electromagnetic brake", {"tq": 1.2},
        "فرامل كهرومغناطيسية: عزم فرملة عالٍ (tq=1.2) تُفعَّل من زر الخصائص.",
        "Electromagnetic brake: high braking torque (tq=1.2), engaged from the properties button.",
        *_BRK_REAL),
    _rp("disc_brake", "brake", "فرامل قرصية", "Disc brake", {"tq": 1.0},
        "فرامل قرصية: عزم فرملة 1.0 على العنصر الدوّار الملاصق.",
        "Disc brake: 1.0 braking torque on the adjacent rotating part.",
        *_BRK_REAL),
    # --- قابض ---
    _rp("electromagnetic_clutch", "clutch", "قابض كهرومغناطيسي", "Electromagnetic clutch", {},
        "قابض كهرومغناطيسي: ضعه بين عنصرين متعشقين؛ عند فصله من الخصائص تنقطع الحركة بينهما.",
        "Electromagnetic clutch: put it between two meshed parts; disengaging it from the properties cuts the motion between them.",
        *_CLU_REAL),
    _rp("clutch_plate", "clutch", "قابض بصفيحة احتكاك", "Friction-plate clutch", {},
        "قابض بصفيحة احتكاك: يوصل أو يقطع الحركة بين العنصرين اللذين يتوسطهما.",
        "Friction-plate clutch: connects or cuts motion between the two parts it sits between.",
        *_CLU_REAL),
    # --- وصلات أعمدة (نموذج جديد: 1:1 بالاتجاه نفسه) ---
    _rp("coupling", "coupling", "وصلة أعمدة", "Shaft coupling", {"size": 18, "eta": 0.99},
        *_cpl_hint("وصلة أعمدة: كفاءة 0.99.", "Shaft coupling: 0.99 efficiency."), *_CPL_REAL),
    _rp("flexible_coupling", "coupling", "وصلة مرنة", "Flexible coupling", {"size": 18, "eta": 0.98},
        *_cpl_hint("وصلة مرنة: كفاءة 0.98 (عدم المحاذاة غير مُنمذج).", "Flexible coupling: 0.98 efficiency (misalignment not modelled)."), *_CPL_REAL),
    _rp("gear_coupling", "coupling", "وصلة تروس", "Gear coupling", {"size": 18, "eta": 0.99},
        *_cpl_hint("وصلة تروس: كفاءة 0.99.", "Gear coupling: 0.99 efficiency."), *_CPL_REAL),
    _rp("disc_coupling", "coupling", "وصلة أقراص", "Disc coupling", {"size": 18, "eta": 0.995},
        *_cpl_hint("وصلة أقراص: كفاءة 0.995.", "Disc coupling: 0.995 efficiency."), *_CPL_REAL),
    _rp("grid_coupling", "coupling", "وصلة شبكية", "Grid coupling", {"size": 18, "eta": 0.98},
        *_cpl_hint("وصلة شبكية: كفاءة 0.98.", "Grid coupling: 0.98 efficiency."), *_CPL_REAL),
    _rp("jaw_coupling", "coupling", "وصلة فكّية", "Jaw coupling", {"size": 18, "eta": 0.98},
        *_cpl_hint("وصلة فكّية: كفاءة 0.98.", "Jaw coupling: 0.98 efficiency."), *_CPL_REAL),
    _rp("chain_coupling", "coupling", "وصلة سلسلة", "Chain coupling", {"size": 18, "eta": 0.97},
        *_cpl_hint("وصلة سلسلة: كفاءة 0.97.", "Chain coupling: 0.97 efficiency."), *_CPL_REAL),
    _rp("bellows_coupling", "coupling", "وصلة منفاخية", "Bellows coupling", {"size": 18, "eta": 0.99},
        *_cpl_hint("وصلة منفاخية: كفاءة 0.99.", "Bellows coupling: 0.99 efficiency."), *_CPL_REAL),
    # --- حزمة 2: قطع شكلية صارت على النماذج نفسها (كل وصف يذكر ما لا يُنمذَج) ---
    _rp("timing_gear", "gear", "ترس توقيت", "Timing gear", {'size': 30, 'eta': 0.98},
        "ترس توقيت: يُنمذَج كترس عادي بكفاءة 0.98؛ ضبط التوقيت بين العمودين غير مُنمذج.",
        "Timing gear: modelled as a spur gear with 0.98 efficiency; timing between the shafts is not modelled.",
        *_GEAR_REAL),
    _rp("herringbone_gear", "gear", "ترس سهمي", "Herringbone gear", {'size': 36, 'eta': 0.97},
        "ترس سهمي: يُنمذَج كترس عادي بكفاءة 0.97؛ إلغاء الدفع المحوري في الواقع غير مُنمذج.",
        "Herringbone gear: modelled as a spur gear with 0.97 efficiency; thrust cancellation is not modelled.",
        *_GEAR_REAL),
    _rp("pin_gear", "gear", "ترس دبابيس", "Pin gear", {'size': 30, 'eta': 0.92},
        "ترس دبابيس: يُنمذَج كترس عادي بكفاءة 0.92؛ شكل الدبابيس وتعشيقها غير مُنمذجين.",
        "Pin gear: modelled as a spur gear with 0.92 efficiency; the pin profile and its meshing are not modelled.",
        *_GEAR_REAL),
    _rp("lantern_gear", "gear", "ترس فانوسي", "Lantern gear", {'size': 30, 'eta': 0.92},
        "ترس فانوسي: يُنمذَج كترس عادي بكفاءة 0.92؛ شكل القضبان غير مُنمذج.",
        "Lantern gear: modelled as a spur gear with 0.92 efficiency; the rod profile is not modelled.",
        *_GEAR_REAL),
    _rp("reverse_gear", "gear", "ترس عكس", "Reverse gear", {'size': 28, 'eta': 0.98},
        "ترس عكس: يُنمذَج كترس عادي بكفاءة 0.98؛ يعكس الاتجاه كأي ترس وسيط، وعمل ناقل الحركة غير مُنمذج.",
        "Reverse gear: modelled as a spur gear with 0.98 efficiency; it reverses direction like any idler; the gearbox selector is not modelled.",
        *_GEAR_REAL),
    _rp("coil_spring_auto", "spring_damper", "نابض ملفوف", "Coil spring", {"k": 110, "damp": 0.5, "len": 100},
        *_spr_hint("نابض ملفوف: تخميد ضعيف.", "Coil spring: weak damping."), *_SPR_REAL),
    _rp("leaf_spring_stack", "spring_damper", "حزمة نوابض ورقية", "Leaf spring stack", {"k": 220, "damp": 1.5, "len": 90},
        *_spr_hint("حزمة نوابض ورقية: صلبة مع احتكاك الأوراق كتخميد خطي تقريبي.", "Leaf spring stack: stiff, leaf friction approximated as linear damping."), *_SPR_REAL),
    _rp("rubber_bushing", "spring_damper", "جلبة مطاط", "Rubber bushing", {"k": 200, "damp": 5, "len": 50},
        *_spr_hint("جلبة مطاط: صلابة عالية وتخميد داخلي.", "Rubber bushing: high stiffness with internal damping."), *_SPR_REAL),
    _rp("rubber_mount_block", "spring_damper", "كتلة تثبيت مطاطية", "Rubber mount block", {"k": 150, "damp": 7, "len": 60},
        *_spr_hint("كتلة تثبيت مطاطية: تخميد عالٍ يمتص الاهتزاز.", "Rubber mount block: high damping absorbs vibration."), *_SPR_REAL),
    _rp("polyurethane_bumper", "spring_damper", "مصد بولي يوريثان", "Polyurethane bumper", {"k": 260, "damp": 8, "len": 50},
        *_spr_hint("مصد بولي يوريثان: صلب قصير بتخميد عالٍ.", "Polyurethane bumper: stiff and short with high damping."), *_SPR_REAL),
    _rp("air_spring", "spring_damper", "نابض هوائي", "Air spring", {"k": 40, "damp": 1.5, "len": 100},
        *_spr_hint("نابض هوائي: يُنمذَج خطياً (ثابت k)، وتغيّر الصلابة مع الضغط غير مُنمذج.", "Air spring: modelled linearly (constant k); stiffness change with pressure is not modelled."), *_SPR_REAL),
    _rp("viscous_damper", "spring_damper", "مخمّد لزج", "Viscous damper", {"k": 5, "damp": 15, "len": 100},
        *_spr_hint("مخمّد لزج: نابض ليّن جداً مع تخميد قوي فيستقر دون تذبذب.", "Viscous damper: very soft spring with strong damping, settles without oscillation."), *_SPR_REAL),
    _rp("tuned_mass_damper", "spring_damper", "مخمّد كتلة مضبوطة", "Tuned mass damper", {"k": 60, "damp": 3, "len": 100},
        *_spr_hint("مخمّد كتلة مضبوطة: كتلة ونابض ومخمّد، لكن ضبط التردد على بنية رئيسية غير مُنمذج.", "Tuned mass damper: a mass, spring and damper; tuning to a host structure is not modelled."), *_SPR_REAL),
    _rp("spring_plunger", "spring_damper", "مكبس نابضي", "Spring plunger", {"k": 130, "damp": 0.5, "len": 40},
        *_spr_hint("مكبس نابضي: نابض قصير صلب نسبياً.", "Spring plunger: a short, fairly stiff spring."), *_SPR_REAL),
    _rp("shock_strut", "spring_damper", "عمود ممتص صدمات", "Shock strut", {"k": 30, "damp": 8, "len": 100},
        *_spr_hint("عمود ممتص صدمات: تخميد قوي.", "Shock strut: heavy damping."), *_SPR_REAL),
    _rp("landing_gear_strut", "spring_damper", "عمود هبوط طائرة", "Landing gear strut", {"k": 45, "damp": 10, "len": 120},
        *_spr_hint("عمود هبوط طائرة: تخميد قوي لامتصاص الارتطام؛ الضغط الهيدروليكي غير مُنمذج.", "Landing gear strut: heavy damping to absorb impact; hydraulic pressure is not modelled."), *_SPR_REAL),
    _rp("spring_washer", "spring_damper", "وردة نابضة", "Spring washer", {"k": 380, "damp": 0.4, "len": 20},
        *_spr_hint("وردة نابضة: قصيرة جداً وصلبة.", "Spring washer: very short and stiff."), *_SPR_REAL),
    _rp("brake_pad_set", "brake", "طقم تيل فرامل", "Brake pad set", {"tq": 0.7},
        "طقم تيل فرامل: ضعه ملاصقاً لعنصر دوّار وفعّله من الخصائص؛ عزم محدود tq=0.7 دون حرارة أو تآكل.", "Brake pad set: place it against a rotating part and engage it from the properties; limited torque tq=0.7, no heat or wear.",
        *_BRK_REAL),
    # --- قابض ووصلة ---
    _rp("clutch_disc", "clutch", "دسك قابض", "Clutch disc", {},
        "دسك قابض: ضعه بين عنصرين متعشقين؛ الوصل والفصل فقط، والانزلاق التدريجي غير مُنمذج.",
        "Clutch disc: put it between two meshed parts; engage or disengage only, progressive slip is not modelled.",
        *_CLU_REAL),
    _rp("splined_coupling", "coupling", "وصلة مجرّاة", "Splined coupling", {"size": 18, "eta": 0.99},
        *_cpl_hint("وصلة مجرّاة: كفاءة 0.99.", "Splined coupling: 0.99 efficiency."), *_CPL_REAL),
    # --- حزمة 3: نماذج جديدة (ترس داخلي، ميتر) ---
    _rp("internal_ring_gear", "ring_gear", "ترس داخلي", "Internal ring gear", {"size": 70, "eta": 0.97},
        "ترس داخلي: أسنانه إلى الداخل. ضع بنيوناً أصغر داخله بحيث تكون المسافة بين المركزين R−r فيدور معه بالاتجاه نفسه؛ شكل الأسنان غير مُنمذج.",
        "Internal gear: teeth face inward. Place a smaller pinion inside so the centre distance is R−r and it turns with it in the same direction; the tooth profile is not modelled.",
        *_RING_REAL),
    _rp("miter_gear", "bevel", "ترس ميتر", "Miter gear", {"size": 30, "eta": 0.97},
        "ترس ميتر: ترس مخروطي لنقل 1:1 بزاوية 90°؛ ضع اثنين متساويي القطر متلامسين. شكل الأسنان المخروطية غير مُنمذج.",
        "Miter gear: a bevel gear for 1:1 transmission at 90°; place two of equal radius in contact. The conical tooth profile is not modelled.",
        *_BEV_REAL),
    # --- حزمة 4: قطع شكلية صارت على نماذج موجودة (بكرة، حدافة، دودي، سقاطة، محرك). كل وصف يذكر ما لا يُنمذَج ---
    _rp("timing_belt_pulley", "pulley", "بكرة سير توقيت", "Timing belt pulley", {"size": 26, "eta": 0.98},
        "بكرة سير توقيت: اربطها بحزام مع بكرة أو محرك؛ النسبة بنصفي القطر بلا انزلاق، وكفاءة 0.98. أسنان السير غير مُنمذجة.",
        "Timing belt pulley: link it by belt to a pulley or motor; ratio from the radii with no slip, 0.98 efficiency. Belt teeth are not modelled.",
        *_PUL_REAL),
    _rp("multi_groove_pulley", "pulley", "بكرة متعددة المجاري", "Multi-groove pulley", {"size": 34, "eta": 0.95},
        "بكرة متعددة المجاري: تُنمذَج بنصف قطر واحد؛ تعدد الأحزمة وتوزيع الحمل بينها غير مُنمذج.",
        "Multi-groove pulley: modelled with one radius; several belts and load sharing between them are not modelled.",
        *_PUL_REAL),
    _rp("crowned_pulley", "pulley", "بكرة محدبة", "Crowned pulley", {"size": 30, "eta": 0.95},
        "بكرة محدبة: تُنمذَج كبكرة عادية؛ التحدب الذي يُبقي الحزام في المنتصف لا أثر له في الحساب.",
        "Crowned pulley: modelled as a plain pulley; the crown that keeps the belt centred has no effect on the result.",
        *_PUL_REAL),
    _rp("step_pulley", "pulley", "بكرة متدرجة", "Step pulley", {"size": 30, "eta": 0.95},
        "بكرة متدرجة: تُنمذَج بنصف قطر واحد؛ اضبطه من الخصائص، وتبديل الدرجات أثناء التشغيل غير مُنمذج.",
        "Step pulley: modelled with one radius; set it from the properties, and switching steps while running is not modelled.",
        *_PUL_REAL),
    _rp("sprocket_hub", "pulley", "محور مسنن سلسلة", "Sprocket hub", {"size": 26, "eta": 0.97},
        "محور مسنن: اربطه بسلسلة (أداة الربط نفسها) مع مسنن آخر؛ النسبة بنصفي القطر وكفاءة 0.97. تأثير المضلع (chordal) غير مُنمذج.",
        "Sprocket hub: link it by chain (the belt tool) to another sprocket; ratio from the radii, 0.97 efficiency. Chordal action is not modelled.",
        *_PUL_REAL),
    _rp("double_sprocket", "pulley", "مسنن مزدوج", "Double sprocket", {"size": 28, "eta": 0.97},
        "مسنن مزدوج: يُنمذَج بنصف قطر واحد؛ استقلال المسننين بنصفي قطرين مختلفين غير مُنمذج.",
        "Double sprocket: modelled with one radius; two independent radii on the same hub are not modelled.",
        *_PUL_REAL),
    _rp("auto_flywheel", "flywheel", "حدافة سيارة", "Automotive flywheel", {"size": 38, "mat": "cast_iron"},
        "حدافة سيارة: حديد زهر؛ قصورها من الكتلة الحقيقية. اضبط السرعة الابتدائية rpm ولاحظ بطء تسارعها. الإقلاع والقابض غير مُنمذجين.",
        "Automotive flywheel: cast iron; its inertia comes from the real mass. Set the initial rpm and watch it spin up slowly. Engine and clutch are not modelled.",
        *_FLY_REAL),
    _rp("worm_shaft", "worm", "عمود دودي", "Worm shaft", {"size": 30},
        "عمود دودي: يحرّك عجلة دودية أو ترساً مجاوراً بنسبة 1 : عدد أسنانه مع قفل ذاتي. الدفع المحوري غير مُنمذج.",
        "Worm shaft: drives a worm wheel or a neighbouring gear at 1 : its tooth count, self-locking. Axial thrust is not modelled.",
        *_WRM_REAL),
    _rp("worm_wheel", "gear", "عجلة دودية", "Worm wheel", {"size": 36},
        "عجلة دودية: قرّبها من ترس دودي ليحرّكها بنسبة 1 : عدد أسنانها ويقفلها ذاتياً. شكل الأسنان المقعّر غير مُنمذج.",
        "Worm wheel: place it next to a worm to be driven at 1 : its tooth count and self-locked. The throated tooth form is not modelled.",
        *_WHL_REAL),
    _rp("gear_shaft_combo", "gear", "عمود بترس", "Geared shaft", {"size": 24, "eta": 0.98},
        "عمود بترس: يُنمذَج كترس عادي بكفاءة 0.98؛ مرونة العمود والانحناء غير مُنمذجين.",
        "Geared shaft: modelled as a spur gear with 0.98 efficiency; shaft flexibility and bending are not modelled.",
        *_GEAR_REAL),
    _rp("sliding_gear", "gear", "ترس منزلق", "Sliding gear", {"size": 30, "eta": 0.98},
        "ترس منزلق: يُنمذَج كترس عادي بكفاءة 0.98؛ انزلاقه على العمود لتبديل السرعات غير مُنمذج (حرّكه يدوياً).",
        "Sliding gear: modelled as a spur gear with 0.98 efficiency; sliding along the shaft to shift gears is not modelled (move it by hand).",
        *_GEAR_REAL),
    _rp("freewheel_hub", "ratchet", "محور عجلة حرة", "Freewheel hub", {"size": 26},
        "محور عجلة حرة: يدور في اتجاه ويُقفل في الآخر؛ اضبط الاتجاه من ori. تعشيق الأسنان الفعلي واللسان غير مُنمذجين.",
        "Freewheel hub: turns one way and locks the other; set the direction with ori. The actual pawl engagement is not modelled.",
        *_RCH_REAL),
    _rp("gear_motor", "motor", "محرك بمخفض", "Gear motor", {"size": 30, "rpm": 15, "stall": 1.5},
        "محرك بمخفض: عمود الخرج فقط (15 rpm بلا حمل وعزم استعصاء 1.5 N·m، مقابل محرك عادي 30 rpm و0.1). خسائر المخفض الداخلية والخلوص غير مُنمذجة.",
        "Gear motor: the output shaft only (15 rpm no-load and 1.5 N·m stall, versus 30 rpm and 0.1 for a plain motor). Internal reducer losses and backlash are not modelled.",
        *_MOT_REAL),
    _rp("tension_spring", "spring_damper", "نابض شد", "Tension spring", {"k": 70, "damp": 0.4, "len": 100},
        *_spr_hint("نابض شد: تخميد ضعيف.", "Tension spring: weak damping."), *_SPR_REAL),
]

def _drop_promoted_from_decorative_groups():
    """يزيل من مجموعات الورشة الشكلية كل قطعة صارت في REAL_PARTS، فلا تظهر مرتين."""
    ids = {p["id"] for p in REAL_PARTS}
    WS_GROUPS[:] = [(g[0], g[1], g[2], g[3], [i for i in g[4] if i.split("|")[0] not in ids]) for g in WS_GROUPS]


_drop_promoted_from_decorative_groups()

REAL_MATS = ("steel", "cast_iron", "aluminum", "brass", "bronze", "copper", "titanium", "nylon")   # = MATS في mech_dyn_bridge.js
REAL_GROUP_AR = "⚙️ فيزياء حقيقية ✔"
REAL_GROUP_EN = "⚙️ Real physics ✔"
REAL_BADGE_AR = "🟢 فيزياء حقيقية"
REAL_BADGE_EN = "🟢 Real physics"
REAL_UI_STRINGS = ([(REAL_GROUP_AR, REAL_GROUP_EN)] +
                   [(p["ar"], p["en"]) for p in REAL_PARTS] +
                   [("+ " + p["ar"], "+ " + p["en"]) for p in REAL_PARTS])


def validate_real_parts():
    """يفحص جدول القطع الحقيقية. يعيد قائمة أخطاء (فارغة = سليم)."""
    errs, seen = [], set()
    for p in REAL_PARTS:
        pid = p["id"]
        if pid in seen:
            errs.append("معرّف مكرر: " + pid)
        seen.add(pid)
        if p["base"] not in REAL_BASES:
            errs.append(pid + ": نموذج أساس غير معروف " + str(p["base"]))
        for k in ("ar", "en", "hint", "hintEn", "real", "realEn"):
            if not str(p[k]).strip():
                errs.append(pid + ": الحقل فارغ " + k)
        if pid in LIVE_MEASURE_IDS:
            errs.append(pid + ": مسجّل أيضاً كأداة قياس")
        if pid in [i.split("|")[0] for g in WS_GROUPS for i in g[4]]:
            errs.append(pid + ": موجود أيضاً في مجموعات الورشة الشكلية")
        eta = p["set"].get("eta")
        if eta is not None and not (0.3 <= eta <= 1):
            errs.append(pid + ": eta خارج 0.3-1")
        tq = p["set"].get("tq")
        if tq is not None and not (0.01 <= tq <= 100):
            errs.append(pid + ": tq خارج 0.01-100")
        sz = p["set"].get("size")
        if sz is not None and not (8 <= sz <= 120):
            errs.append(pid + ": size خارج 8-120")
        rp = p["set"].get("rpm")
        if rp is not None and not (-300 <= rp <= 300):
            errs.append(pid + ": rpm خارج -300..300")
        st = p["set"].get("stall")
        if st is not None and not (0.01 <= st <= 100):
            errs.append(pid + ": stall خارج 0.01-100")
        if p["set"].get("mat") is not None and p["set"]["mat"] not in REAL_MATS:
            errs.append(pid + ": مادة غير معروفة " + str(p["set"]["mat"]))
        if p["base"] == "worm" and p["set"].get("eta", 0.45) > 0.5:
            errs.append(pid + ": الدودي يحتاج eta <= 0.5 ليقفل ذاتياً")
        if pid == "worm_wheel" and "eta" in p["set"]:
            errs.append(pid + ": لا تضع eta على العجلة الدودية (الكفاءة من الدودي)")
        if p["base"] == "spring_damper":
            if not (0 <= p["set"].get("k", 80) <= 400) or not (0 <= p["set"].get("damp", 3) <= 20):
                errs.append(pid + ": k أو damp خارج حدود الحفظ")
            if not (20 <= p["set"].get("len", 100) <= 500):
                errs.append(pid + ": len خارج حدود الحفظ")
    return errs


REAL_PACK_JS = r'''/* mech_real.js: قطع كانت شكلية صارت حقيقية (يُحمَّل بعد measure_tools.js)
   كل قطعة تُبنى على نموذج فيزيائي موجود (ترس، نابض مخمّد، فرامل، قابض) أو على «وصلة الأعمدة» الجديدة،
   بمعاملات خاصة بها (الكفاءة، ثابت النابض، عزم الفرملة...). تُحفظ باسمها (الحقل skin) وتُستعاد عند التحميل،
   والمشاهد القديمة التي حُفظت بالنوع القديم تُحوَّل تلقائياً إلى النموذج الحقيقي.
   وصلة الأعمدة: تنقل الدوران 1:1 بالاتجاه نفسه (عكس الترس)، وفي الديناميكا بكفاءة eta ومن دون خلوص.
   ما لا تفعله هذه القطع مذكور صراحة في تلميح كل قطعة. */
(function () {
  "use strict";
  if (typeof bodies === "undefined" || typeof mk !== "function" || typeof isRot !== "function") return;

  var PARTS = __REAL_PARTS__;
  var ORDER = __REAL_ORDER__;
  var TWO_PI = Math.PI * 2;

  function L(ar, en) { return document.documentElement && document.documentElement.lang === "en" ? en : ar; }
  function partOf(b) { return b && b.skin && PARTS[b.skin] && PARTS[b.skin].base === b.type ? PARTS[b.skin] : null; }

  // ------------------------------------------------------------ التسجيل
  ORDER.forEach(function (id) {
    var p = PARTS[id];
    if (TYPES.indexOf(id) < 0) TYPES.push(id);
    NAMES[id] = p.ar;
    HINTS[id] = p.hint;
  });

  // ------------------------------------------------------------ الإنشاء: النوع الجديد يصير نموذجاً حقيقياً باسمه
  var _mk = mk;
  mk = function (type, x, y, o) {
    var p = PARTS[type];
    if (!p) return _mk(type, x, y, o);
    var b = _mk(p.base, x, y, o), k;
    b.skin = type;
    for (k in p.set) {
      if (Object.prototype.hasOwnProperty.call(p.set, k) && !(o && o[k] !== undefined)) b[k] = p.set[k];
    }
    return b;
  };

  // ------------------------------------------------------------ الحفظ والتحميل
  var _serialize = serialize;
  serialize = function () {
    var s = _serialize();
    s.bodies.forEach(function (o, i) {
      var b = bodies[i];
      if (b && partOf(b)) o.skin = b.skin;
    });
    return s;
  };
  var _loadScene = loadScene;
  loadScene = function (s) {
    var ok = _loadScene(s), valid = [], i, it;
    if (ok && s && s.bodies) {
      for (i = 0; i < s.bodies.length && i < 600; i++) {
        it = s.bodies[i];
        if (it && TYPES.indexOf(String(it.type)) >= 0) valid.push(it);
      }
      if (valid.length === bodies.length) {
        bodies.forEach(function (b, j) {
          var sk = valid[j] && valid[j].skin;
          if (sk && PARTS[sk] && PARTS[sk].base === b.type) b.skin = sk;
        });
      }
    }
    return ok;
  };

  // ------------------------------------------------------------ وصلة الأعمدة: نقل 1:1 بالاتجاه نفسه
  function coupled(a, c) { return a.type === "coupling" || c.type === "coupling"; }
  function oneWay(c) {                                   // السقاطة ولسانها يعملان بعد الوصلة أيضاً
    var i, p, sg;
    if (c.type === "ratchet") { sg = c.ori >= 0.5 ? -1 : 1; if (c.w * sg < 0) c.w = 0; }
    for (i = 0; i < bodies.length; i++) {
      p = bodies[i];
      if (p.type === "pawl" && dist(p.x, p.y, c.x, c.y) < p.size + c.size + 22) {
        sg = p.ori >= 0.5 ? -1 : 1;
        if (c.w * sg < 0) c.w = 0;
      }
    }
  }
  var _transfer = transfer;
  transfer = function (a, c) {
    var ok = _transfer(a, c);
    if (ok && a.type !== "rack" && c.type !== "rack" && a.type !== "worm" && c.type !== "worm" && coupled(a, c)) {
      c.w = a.w; oneWay(c);
    }
    return ok;
  };
  if (typeof rackMesh === "function") {                  // الوصلة لا تعشّق جريدة ولا يُلفّ عليها حزام
    var _rackMesh = rackMesh;
    rackMesh = function (g, r) { return g.type !== "coupling" && _rackMesh(g, r); };
  }
  if (typeof beltHost === "function") {
    var _beltHost = beltHost;
    beltHost = function (h) { return h.type !== "coupling" && _beltHost(h); };
  }

  // ------------------------------------------------------------ ترس داخلي (حلقي): تعشيق من الداخل بالاتجاه نفسه
  if (TYPES.indexOf("ring_gear") < 0) TYPES.push("ring_gear");
  NAMES.ring_gear = "ترس داخلي";
  var MG = (typeof MESH_GAP === "number") ? MESH_GAP : 8;
  function ringPair(a, c) {                               // null: لا حلقة. pin=null: تركيب غير صالح
    var r = a.type === "ring_gear" ? a : (c.type === "ring_gear" ? c : null), o;
    if (!r) return null;
    o = r === a ? c : a;
    if (o.type === "ring_gear" || o.type === "worm" || o.type === "bevel" || o.type === "rack") return { ring: r, pin: null };
    return { ring: r, pin: o };
  }
  var _meshingRing = meshing;
  meshing = function (a, c) {
    var rp = ringPair(a, c);
    if (!rp) return _meshingRing(a, c);
    if (!rp.pin || rp.ring.size <= rp.pin.size) return false;
    return Math.abs(dist(a.x, a.y, c.x, c.y) - (rp.ring.size - rp.pin.size)) < MG;
  };
  var _isRotRing = isRot;
  isRot = function (b) { return b.type === "ring_gear" || _isRotRing(b); };
  var _transferRing = transfer;
  transfer = function (a, c) {
    var ok = _transferRing(a, c), rp;
    if (ok) { rp = ringPair(a, c); if (rp && rp.pin) c.w = -c.w; }   // داخلي: لا ينعكس الاتجاه
    return ok;
  };
  if (typeof rackMesh === "function") {
    var _rackMeshRing = rackMesh;
    rackMesh = function (g, r) { return g.type !== "ring_gear" && _rackMeshRing(g, r); };
  }
  if (typeof beltHost === "function") {
    var _beltHostRing = beltHost;
    beltHost = function (h) { return h.type !== "ring_gear" && _beltHostRing(h); };
  }

  // ------------------------------------------------------------ الرسم
  window.CUSTOM_DRAW = window.CUSTOM_DRAW || {};
  CUSTOM_DRAW.coupling = function (b) {
    var r = b.size, k, p = partOf(b), rpm = Math.abs(b.w || 0) * 60 / TWO_PI;
    ctx.translate(b.x, b.y);
    ctx.save(); ctx.rotate(b.angle);
    ctx.fillStyle = "rgba(251,191,36,.18)"; ctx.strokeStyle = "#fbbf24"; ctx.lineWidth = 2.5;
    ctx.beginPath(); ctx.arc(0, 0, r, 0, TWO_PI); ctx.fill(); ctx.stroke();
    ctx.lineWidth = 1.5;
    for (k = 0; k < 6; k++) {
      ctx.beginPath(); ctx.moveTo(Math.cos(k * Math.PI / 3) * r * 0.4, Math.sin(k * Math.PI / 3) * r * 0.4);
      ctx.lineTo(Math.cos(k * Math.PI / 3) * r * 0.92, Math.sin(k * Math.PI / 3) * r * 0.92); ctx.stroke();
    }
    ctx.beginPath(); ctx.arc(0, 0, r * 0.28, 0, TWO_PI); ctx.stroke();
    ctx.strokeStyle = "#f8fafc"; ctx.lineWidth = 2.5; ctx.beginPath(); ctx.moveTo(r * 0.5, 0); ctx.lineTo(r * 0.95, 0); ctx.stroke();
    ctx.restore();
    ctx.fillStyle = "#e2e8f0"; ctx.font = "10px system-ui"; ctx.textAlign = "center";
    ctx.fillText((p ? L(p.ar, p.en) : "") + (rpm > 0.5 ? " | " + rpm.toFixed(0) + " rpm" : ""), 0, r + 14);
  };

  CUSTOM_DRAW.ring_gear = function (b) {
    var R = b.size, ro = R * 1.16, ri = R * 0.94, n = Math.max(12, Math.round(R / 3.3)), k, a, p = partOf(b), rpm = Math.abs(b.w || 0) * 60 / TWO_PI;
    ctx.translate(b.x, b.y);
    ctx.save(); ctx.rotate(b.angle);
    ctx.fillStyle = "rgba(148,163,184,.14)"; ctx.strokeStyle = "#94a3b8"; ctx.lineWidth = 2.5;
    ctx.beginPath(); ctx.arc(0, 0, ro, 0, TWO_PI); ctx.moveTo(ri, 0); ctx.arc(0, 0, ri, 0, TWO_PI, true); ctx.fill("evenodd");
    ctx.beginPath(); ctx.arc(0, 0, ro, 0, TWO_PI); ctx.stroke();
    ctx.lineWidth = 1.5;
    for (k = 0; k < n; k++) {
      a = k * TWO_PI / n;
      ctx.beginPath(); ctx.moveTo(Math.cos(a) * ri, Math.sin(a) * ri); ctx.lineTo(Math.cos(a) * R * 0.8, Math.sin(a) * R * 0.8); ctx.stroke();
    }
    ctx.strokeStyle = "#f8fafc"; ctx.lineWidth = 2.5; ctx.beginPath(); ctx.moveTo(ri, 0); ctx.lineTo(ro, 0); ctx.stroke();
    ctx.restore();
    ctx.fillStyle = "#e2e8f0"; ctx.font = "10px system-ui"; ctx.textAlign = "center";
    ctx.fillText((p ? L(p.ar, p.en) : "") + (rpm > 0.5 ? " | " + rpm.toFixed(0) + " rpm" : ""), 0, ro + 14);
  };

  var _draw = draw;
  draw = function () {                                   // اسم القطعة تحت النموذج الأساس (الترس، النابض، الفرامل...)
    _draw();
    var i, b, p;
    ctx.save(); ctx.font = "10px system-ui"; ctx.textAlign = "center"; ctx.fillStyle = "#fbbf24";
    for (i = 0; i < bodies.length; i++) {
      b = bodies[i]; p = partOf(b);
      if (!p || b.skin === b.type) continue;
      ctx.fillText(L(p.ar, p.en), b.x, b.type === "spring_damper" ? b.y - 10 : b.y + (b.size || 24) + 26);
    }
    ctx.restore();
  };

  // ------------------------------------------------------------ لوحة الخصائص: الاسم والتلميح وشارة «ما يُحسب»
  var _showProps = showProps;
  showProps = function (b) {
    _showProps(b);
    var p = partOf(b), title, spans, h, badge;
    if (!p || typeof pFields === "undefined" || !pFields) return;
    title = document.getElementById("pTitle");
    if (title) title.textContent = L(p.ar, p.en);
    spans = pFields.querySelectorAll("span");
    h = spans && spans.length ? spans[spans.length - 1] : null;
    if (!h) { h = document.createElement("span"); h.style.fontSize = "12px"; pFields.appendChild(h); }
    h.textContent = L(p.hint, p.hintEn);
    badge = document.createElement("div");
    badge.style.cssText = "font-size:12px;color:#86efac;margin-bottom:6px";
    badge.textContent = L("🟢 فيزياء حقيقية: ", "🟢 Real physics: ") + L(p.real, p.realEn);
    pFields.insertBefore(badge, pFields.firstChild);
  };

  // ------------------------------------------------------------ الشريط: مجموعة مستقلة «فيزياء حقيقية ✔»
  function buildPalette() {
    var host = document.querySelector(".toolbar-container");
    if (!host) return;
    var all = document.querySelectorAll(".toolbar button"), byId = {}, i, m, bar, head;
    for (i = 0; i < all.length; i++) {
      m = /addBody\('([a-z_0-9]+)'\)/.exec(all[i].getAttribute("onclick") || "");
      if (m) byId[m[1]] = all[i];
    }
    bar = document.createElement("div"); bar.className = "toolbar"; bar.id = "toolsReal";
    head = document.createElement("b"); head.style.cssText = "align-self:center;white-space:nowrap;color:#86efac";
    head.textContent = L("⚙️ فيزياء حقيقية ✔", "⚙️ Real physics ✔");
    bar.appendChild(head);
    ORDER.forEach(function (id) {
      var btn = byId[id], p = PARTS[id];
      if (!btn) { btn = document.createElement("button"); btn.setAttribute("onclick", "addBody('" + id + "')"); }
      btn.textContent = "+ " + L(p.ar, p.en);
      bar.appendChild(btn);
    });
    host.insertBefore(bar, host.children && host.children.length > 1 ? host.children[1] : null);
  }
  try { buildPalette(); } catch (e) { /* الشريط اختياري؛ القطع تعمل من الكود حتى لو فشل */ }

  window.mechReal = { version: 1, parts: PARTS, order: ORDER.slice(), partOf: partOf };
})();
'''


def build_real_js():
    parts = {}
    for p in REAL_PARTS:
        parts[p["id"]] = {k: p[k] for k in ("base", "ar", "en", "set", "hint", "hintEn", "real", "realEn")}
    js = REAL_PACK_JS.replace("__REAL_PARTS__", json.dumps(parts, ensure_ascii=False))
    return js.replace("__REAL_ORDER__", json.dumps([p["id"] for p in REAL_PARTS]))


REAL_TEST_JS = r'''// تشغيل: python3 mech_patch.py --test  (يختبر mech_real.js على صفحة وهمية)
const vm = require('vm'), fs = require('fs'), assert = require('assert'), path = require('path');
const read = f => fs.readFileSync(path.join(__dirname, '..', f), 'utf8');

function el() {
  return { style: {}, children: [], attrs: {}, className: '', id: '', textContent: '',
    appendChild(c) { this.children.push(c); return c; },
    insertBefore(c, ref) { const i = ref ? this.children.indexOf(ref) : -1; if (i < 0) this.children.push(c); else this.children.splice(i, 0, c); return c; },
    get firstChild() { return this.children[0] || null; },
    setAttribute(k, v) { this.attrs[k] = v; }, getAttribute(k) { return this.attrs[k] === undefined ? null : this.attrs[k]; },
    querySelectorAll(sel) { return sel === 'span' ? this.children.filter(c => c.tag === 'span') : []; } };
}
function page() {
  const sb = { console, W: 800, H: 600, bodies: [], uid: 1 };
  sb.window = sb; sb.draws = [];
  const buttons = [];
  ['helical_gear', 'brake_caliper', 'gear'].forEach(id => { const b = el(); b.setAttribute('onclick', "addBody('" + id + "')"); b.textContent = 'old ' + id; buttons.push(b); });
  const host = el(), first = el(), second = el(); host.children = [first, second];
  const titleEl = el(), fields = el();
  sb.document = {
    documentElement: { lang: 'ar' },
    createElement: t => { const e = el(); e.tag = t; return e; },
    getElementById: id => id === 'pTitle' ? titleEl : null,
    querySelector: s => s === '.toolbar-container' ? host : null,
    querySelectorAll: s => s === '.toolbar button' ? buttons : []
  };
  sb.host = host; sb.titleEl = titleEl; sb.buttons = buttons; sb.pFields = fields;
  sb.dist = (a, b, c, d) => Math.hypot(c - a, d - b);
  sb.TYPES = ['motor', 'gear', 'brake', 'clutch', 'spring_damper', 'coupling', 'ratchet', 'pawl', 'rack', 'helical_gear'];
  sb.NAMES = {}; sb.HINTS = {}; sb.CUSTOM_DRAW = {};
  sb.ctx = { save() {}, restore() {}, fillText(t, x, y) { sb.draws.push(t); }, set font(v) {}, set textAlign(v) {}, set fillStyle(v) {} };
  sb.isRot = b => ['motor', 'gear', 'coupling', 'ratchet'].includes(b.type);
  sb.mk = (type, x, y, o) => {
    const b = Object.assign({ id: sb.uid++, type, x, y, size: 30, k: 60, len: 120, w: 0, ori: 0, rpm: 0, state: true }, o || {});
    if (type === 'spring_damper') { b.damp = 3; if (!(o && o.k !== undefined)) b.k = 80; }
    return b;
  };
  sb.meshing = (a, c) => Math.hypot(a.x - c.x, a.y - c.y) < a.size + c.size + 8;
  sb.transfer = (a, c) => { if (!sb.meshing(a, c)) return false; c.w = -a.w * a.size / c.size; return true; };
  sb.rackMesh = () => true; sb.beltHost = () => true;
  sb.showProps = () => {}; sb.draw = () => {};
  sb.serialize = () => ({ bodies: sb.bodies.map(b => ({ type: b.type, x: b.x, y: b.y, size: b.size, k: b.k })) });
  sb.loadScene = s => { sb.bodies = s.bodies.map(it => sb.mk(it.type, it.x, it.y, { size: it.size, k: it.k })); return true; };
  vm.createContext(sb);
  vm.runInContext(read('mech_real.js'), sb);
  return sb;
}
const add = (sb, t, x, y, o) => { const b = sb.mk(t, x, y, o); sb.bodies.push(b); return b; };

{ console.log('A) registration and creation');
  const sb = page(), R = sb.mechReal;
  assert(R && R.order.length >= 28, 'parts registered');
  R.order.forEach(id => {
    const p = R.parts[id], b = sb.mk(id, 100, 100);
    assert.strictEqual(b.type, p.base, id + ' is built on its base model');
    assert.strictEqual(b.skin, id);
    Object.keys(p.set).forEach(k => assert.strictEqual(b[k], p.set[k], id + ' default ' + k));
    assert(sb.TYPES.includes(id) && sb.NAMES[id] === p.ar && sb.HINTS[id] === p.hint, id + ' registered');
  });
  const given = sb.mk('helical_gear', 0, 0, { size: 50, eta: 0.5 });
  assert(given.size === 50 && given.eta === 0.5, 'explicit values are not overridden (scene loading)');
  assert.strictEqual(sb.mk('gear', 0, 0).skin, undefined, 'plain gear stays plain');
  console.log('   ', R.order.length, 'parts OK');
}

{ console.log('B) save / load keeps the part name; old saves convert');
  const sb = page();
  add(sb, 'coilover', 100, 100); add(sb, 'gear', 200, 100); add(sb, 'flexible_coupling', 300, 100);
  const s = JSON.parse(JSON.stringify(sb.serialize()));
  assert.deepStrictEqual(s.bodies.map(o => o.skin), ['coilover', undefined, 'flexible_coupling']);
  assert.deepStrictEqual(s.bodies.map(o => o.type), ['spring_damper', 'gear', 'coupling']);
  sb.bodies = []; sb.loadScene(s);
  assert.deepStrictEqual(Array.from(sb.bodies, b => b.skin), ['coilover', undefined, 'flexible_coupling']);
  const old = { bodies: [{ type: 'helical_gear', x: 10, y: 10, size: 36 }, { type: 'brake_caliper', x: 50, y: 10, size: 24 }] };
  sb.loadScene(old);
  assert.deepStrictEqual(Array.from(sb.bodies, b => b.type + ':' + b.skin), ['gear:helical_gear', 'brake:brake_caliper']);
  assert.strictEqual(sb.bodies[1].tq, 0.8, 'old brake caliper gets its torque');
}

{ console.log('C) coupling: same direction 1:1, gear: reversed');
  const sb = page();
  const m = add(sb, 'motor', 100, 100, { size: 30, w: 6 });
  const cp = add(sb, 'coupling', 100 + 30 + 18 + 4, 100, { size: 18 });
  const g = add(sb, 'gear', 100 + 30 + 18 + 4 + 18 + 30 + 4, 100, { size: 30 });
  assert(sb.transfer(m, cp) && cp.w === 6, 'coupling copies motor speed and sign');
  assert(sb.transfer(cp, g) && g.w === 6, 'gear after coupling gets the same (not reversed) speed');
  const g2 = add(sb, 'gear', 100 + 30 + 30 + 4, 300, { size: 30 }); const m2 = add(sb, 'motor', 100, 300, { size: 30, w: 6 });
  assert(sb.transfer(m2, g2) && g2.w === -6, 'plain gear pair still reverses');
  const far = add(sb, 'coupling', 700, 500, { size: 18 });
  assert(sb.transfer(m, far) === false, 'no mesh, no transfer');
}

{ console.log('D) ratchet after a coupling still blocks one direction');
  const sb = page();
  const cp = add(sb, 'coupling', 100, 100, { size: 18, w: 5 });
  const r0 = add(sb, 'ratchet', 100 + 18 + 30 + 4, 100, { size: 30, ori: 0 });
  const r1 = add(sb, 'ratchet', 100, 100 + 18 + 30 + 4, { size: 30, ori: 1 });
  sb.transfer(cp, r0); sb.transfer(cp, r1);
  assert(r0.w === 5 && r1.w === 0, 'ori=0 passes +w, ori=1 blocks it: ' + r0.w + ', ' + r1.w);
}

{ console.log('E) coupling is not a rack pinion nor a belt host');
  const sb = page();
  const cp = add(sb, 'coupling', 100, 100), g = add(sb, 'gear', 200, 100);
  assert(sb.rackMesh(cp, {}) === false && sb.rackMesh(g, {}) === true);
  assert(sb.beltHost(cp) === false && sb.beltHost(g) === true);
}

{ console.log('F) palette: group created, existing buttons moved, missing ones created');
  const sb = page(), bar = sb.host.children[1];
  assert(bar && bar.id === 'toolsReal', 'group inserted after the first toolbar');
  const ids = Array.from(bar.children.slice(1), b => /addBody\('([a-z_0-9]+)'\)/.exec(b.getAttribute('onclick'))[1]);
  assert.deepStrictEqual(ids, Array.from(sb.mechReal.order), 'one button per part, in order');
  assert(bar.children.includes(sb.buttons[0]) && bar.children.includes(sb.buttons[1]), 'existing buttons were moved, not duplicated');
  assert(!bar.children.includes(sb.buttons[2]), 'buttons of plain parts are left where they were');
  assert(bar.children[1].textContent.startsWith('+ '), 'button labelled');
}

{ console.log('G) properties panel: badge and hint');
  const sb2 = page(); sb2.showProps = b => { const s = sb2.document.createElement('span'); s.textContent = 'old'; sb2.pFields.appendChild(s); };
  vm.runInContext(read('mech_real.js'), sb2);
  const b = sb2.mk('shock_absorber', 0, 0);
  sb2.showProps(b);
  assert(sb2.titleEl.textContent === 'ممتص صدمات', 'title uses the part name');
  assert(sb2.pFields.children[0].textContent.startsWith('🟢 فيزياء حقيقية'), 'badge first');
  assert(sb2.pFields.children.some(c => c.tag === 'span' && c.textContent === sb2.mechReal.parts.shock_absorber.hint), 'hint replaced');
}

{ console.log('H) overlay label drawn for skinned parts only');
  const sb = page();
  add(sb, 'brake_band', 100, 100); add(sb, 'brake', 200, 100);
  sb.draws.length = 0; sb.draw();
  assert.deepStrictEqual(sb.draws, ['فرملة شريطية']);
}
{ console.log('H) internal gear: meshes from the inside only, same direction, ratio r/R');
  const sb = page();
  assert(sb.TYPES.includes('ring_gear') && sb.isRot({ type: 'ring_gear' }), 'ring_gear registered as a rotor');
  const pin = add(sb, 'gear', 300, 300, { size: 20, w: 6 });
  const ring = add(sb, 'ring_gear', 340, 300, { size: 60 });
  assert(sb.meshing(pin, ring) && sb.meshing(ring, pin), 'pinion inside meshes at centre distance R-r');
  assert(sb.transfer(pin, ring) && Math.abs(ring.w - 2) < 1e-12, 'ring same direction at r/R of the speed: ' + ring.w);
  const ring2 = add(sb, 'ring_gear', 340, 600, { size: 60, w: 2 }), pin2 = add(sb, 'gear', 300, 600, { size: 20 });
  assert(sb.transfer(ring2, pin2) && Math.abs(pin2.w - 6) < 1e-12, 'pinion driven by the ring turns R/r faster, same direction: ' + pin2.w);
  const outer = add(sb, 'gear', 340 + 60 + 20, 300, { size: 20 });          // خارج الحلقة: لا تعشيق
  assert(!sb.meshing(outer, ring) && !sb.transfer(outer, ring), 'a pinion outside the ring does not mesh');
  const big = add(sb, 'gear', 340, 300, { size: 60 });                      // نفس حجم الحلقة: غير صالح
  assert(!sb.meshing(big, ring), 'a gear as large as the ring cannot sit inside it');
  assert(!sb.meshing(ring, add(sb, 'ring_gear', 340, 300, { size: 40 })), 'two rings never mesh');
  assert(sb.rackMesh(ring, {}) === false && sb.beltHost(ring) === false, 'ring is not a rack pinion nor a belt host');
  const sk = sb.mk('internal_ring_gear', 100, 100);
  assert(sk.type === 'ring_gear' && sk.skin === 'internal_ring_gear' && sk.size === 70 && sk.eta === 0.97, 'skin builds the ring model');
  const mt = sb.mk('miter_gear', 100, 100);
  assert(mt.type === 'bevel' && mt.skin === 'miter_gear' && mt.eta === 0.97, 'miter is built on the bevel model');
}

console.log('ALL REAL-PACK TESTS PASSED');
'''


# ==============================================================================
# 3. تعديل MainScreen.kt و AndroidManifest.xml
#    الفكرة: نستنسخ عنصر "مختبر الإلكترونيات" الموجود فعلاً (بكل متغيراته)
#    ونستبدل الاسم والـ Activity، فلا نفترض أسماء متغيرات غير موجودة.
# ==============================================================================
ELEC_AR = "مختبر الإلكترونيات"
ELEC_EN = "Electronics Lab"
MECH_AR = "المختبر الميكانيكي"
MECH_EN = "Mechanical Lab"

DEFAULT_ACTIVITY_BLOCK = (
    '        <activity\n'
    '            android:name=".MechSimulatorActivity"\n'
    '            android:exported="false"\n'
    '            android:theme="@style/Theme.VoiceAssistant" />\n'
)


# ==============================================================================
# وحدة مولّد التروس (تُولَّد في assets/gears)
# ==============================================================================
GEAR_HTML = r'''<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>مولّد التروس</title>
<link rel="stylesheet" href="gear.css">
</head>
<body>
<header><b>⚙️ مولّد التروس</b><button id="back" type="button">✕ إغلاق</button></header>
<main>
  <section class="view">
    <canvas id="cv" aria-label="معاينة تعشيق الترسين"></canvas>
    <div class="bar">
      <button id="play" type="button">⏸ إيقاف</button>
      <button id="zoom" type="button">🔍 تكبير التعشيق</button>
    </div>
  </section>
  <div id="errors" class="msg err" role="alert" hidden></div>
  <div id="warnings" class="msg warn" hidden></div>
  <form id="form" onsubmit="return false">
    <fieldset><legend>مشترك</legend>
      <label>الموديول (mm)<input id="m" type="number" step="0.1" inputmode="decimal"></label>
      <label>زاوية الضغط<select id="alpha"><option value="20">20°</option><option value="25">25°</option><option value="14.5">14.5°</option></select></label>
      <label>الخلوص الكلي (mm)<input id="backlash" type="number" step="0.01" inputmode="decimal"></label>
      <label>عرض شق القطع (mm)<input id="kerf" type="number" step="0.01" inputmode="decimal"></label>
    </fieldset>
    <fieldset class="g1"><legend>الترس 1 (القائد)</legend>
      <label>عدد الأسنان<input id="z1" type="number" step="1" inputmode="numeric"></label>
      <label>قطر الثقب (mm)<input id="bore1" type="number" step="0.1" inputmode="decimal"></label>
    </fieldset>
    <fieldset class="g2"><legend>الترس 2 (المقود)</legend>
      <label>عدد الأسنان<input id="z2" type="number" step="1" inputmode="numeric"></label>
      <label>قطر الثقب (mm)<input id="bore2" type="number" step="0.1" inputmode="decimal"></label>
    </fieldset>
    <fieldset><legend>التشغيل (حساب مثالي دون فواقد)</legend>
      <label>سرعة القائد (rpm)<input id="rpm" type="number" step="1" inputmode="decimal"></label>
      <label>عزم القائد (N·m)<input id="torque" type="number" step="0.1" inputmode="decimal"></label>
    </fieldset>
  </form>
  <section><h2>النتائج</h2><table id="results"></table></section>
  <section class="export">
    <button id="svg" type="button" class="primary">⬇ تصدير SVG</button>
    <button id="dxf" type="button" class="primary">⬇ تصدير DXF</button>
    <p id="status" role="status"></p>
    <p class="note">المقاسات بالمليمتر. عرض الشق 0 للطباعة ثلاثية الأبعاد أو لبرنامج CAM يعوّضه بنفسه، حتى لا يُعوَّض مرتين. جذر السن مبسط دون قطع سفلي. اصنع قطعة تجريبية قبل الإنتاج.</p>
  </section>
</main>
<script src="gear_core.js"></script>
<script src="gear_ui.js"></script>
</body>
</html>
'''

GEAR_CSS = r'''*{box-sizing:border-box}
body{margin:0;background:#0b1220;color:#e2e8f0;font:14px system-ui,sans-serif}
header{display:flex;justify-content:space-between;align-items:center;padding:10px 14px;background:#1e293b;font-size:17px}
main{max-width:640px;margin:0 auto;padding:12px;display:flex;flex-direction:column;gap:12px}
button{background:#334155;color:#e2e8f0;border:1px solid #475569;border-radius:10px;padding:9px 14px;font:inherit}
button.primary{background:#0284c7;border-color:#38bdf8}
button:disabled{opacity:.45}
canvas{display:block;width:100%;height:300px;background:#020617;border:1px solid #334155;border-radius:12px}
.bar{display:flex;gap:8px;margin-top:8px}
fieldset{border:1px solid #334155;border-radius:12px;margin:0 0 10px;display:grid;grid-template-columns:1fr 1fr;gap:8px;min-width:0}
legend{padding:0 6px;font-weight:700}
.g1 legend{color:#fbbf24}.g2 legend{color:#38bdf8}
label{display:flex;flex-direction:column;gap:4px;font-size:12px;justify-content:space-between}
input,select{width:100%;background:#111c30;color:#e2e8f0;border:1px solid #475569;border-radius:8px;padding:8px;font:inherit;direction:ltr}
.msg{border-radius:10px;padding:10px;white-space:pre-line}
.err{background:#450a0a;border:1px solid #ef4444}.warn{background:#422006;border:1px solid #f59e0b}
h2{font-size:15px;margin:0 0 6px}
table{width:100%;border-collapse:collapse}
td{padding:5px 4px;border-bottom:1px solid #1e293b}
td+td{text-align:left;direction:ltr}
.export{display:flex;flex-wrap:wrap;gap:8px}
.export p{width:100%;margin:0}
.note{font-size:12px;color:#94a3b8}
'''

GEAR_CORE_JS = r'''/* gear_core.js: هندسة التروس المستقيمة الخارجية بأسنان إنفولوت. كل الأطوال بالمليمتر. لا يعتمد على الصفحة. */
(function (root) {
  "use strict";
  var PI = Math.PI;
  var LIMITS = { m: [0.3, 20], z: [8, 200], alpha: [14.5, 25], backlash: [0, 1], kerf: [0, 1], bore: [0, 500] };

  function inv(a) { return Math.tan(a) - a; }

  function dims(m, z, alphaDeg) {
    var a = alphaDeg * PI / 180, rp = m * z / 2;
    return { m: m, z: z, a: a, rp: rp, rb: rp * Math.cos(a), ra: rp + m, rf: rp - 1.25 * m };
  }

  /* نصف الزاوية التي يشغلها السن عند نصف القطر r.
     d: إزاحة تعويض شق القطع (نصف عرض الشق). المنحنى الموازي للإنفولوت هو الإنفولوت نفسه مداراً بزاوية d/rb. */
  function halfAngle(g, r, backlash, d) {
    var s = PI * g.m / 2 - backlash / 2;            // سمك السن على دائرة الخطوة (الخلوص مقسوم على الترسين)
    var base = s / (2 * g.rp) + inv(g.a);
    if (r >= g.rb) return base - inv(Math.acos(g.rb / r)) + d / g.rb;
    return base + Math.asin(Math.min(1, d / r));    // تحت دائرة الأساس: جانب شعاعي
  }

  /* محيط الترس كمضلع مغلق [[x,y],...]، ومركز السن الأول على المحور x الموجب */
  function outline(p, kerf, steps) {
    var g = dims(p.m, p.z, p.alpha), d = (kerf || 0) / 2, n = steps || 14;
    var ra = g.ra + d, rf = g.rf + d, pitch = 2 * PI / g.z, bl = p.backlash || 0;
    // الجانب المُزاح يمتد من الجذر المُزاح إلى الرأس المُزاح
    var r0 = Math.max(rf, g.rb), flank = [], i, r, t;
    if (rf < g.rb) flank.push([rf, halfAngle(g, rf, bl, d)]);
    for (i = 0; i <= n; i++) {
      t = i / n;
      r = r0 + (ra - r0) * t * t;                   // نقاط أكثف قرب دائرة الأساس
      flank.push([r, halfAngle(g, r, bl, d)]);
    }
    // لا يتجاوز نصف السن نصف الخطوة
    var maxH = pitch / 2 - 1e-4;
    flank = flank.map(function (q) { return [q[0], Math.max(0, Math.min(maxH, q[1]))]; });
    var pts = [];
    function polar(rad, ang) { pts.push([rad * Math.cos(ang), rad * Math.sin(ang)]); }
    function arc(rad, from, to, k) { for (var j = 1; j < k; j++) polar(rad, from + (to - from) * j / k); }
    for (var tooth = 0; tooth < g.z; tooth++) {
      var c = tooth * pitch, j;
      for (j = 0; j < flank.length; j++) polar(flank[j][0], c - flank[j][1]);
      var tip = flank[flank.length - 1][1];
      arc(ra, c - tip, c + tip, 5);
      for (j = flank.length - 1; j >= 0; j--) polar(flank[j][0], c + flank[j][1]);
      var foot = flank[0][1];
      arc(rf, c + foot, c + pitch - foot, 6);
    }
    return pts;
  }

  function validate(p) {
    var errors = [];
    function chk(v, key, label) {
      if (!isFinite(v) || v < LIMITS[key][0] || v > LIMITS[key][1])
        errors.push(label + " يجب أن يكون بين " + LIMITS[key][0] + " و" + LIMITS[key][1]);
    }
    chk(p.m, "m", "الموديول"); chk(p.alpha, "alpha", "زاوية الضغط");
    chk(p.backlash, "backlash", "الخلوص"); chk(p.kerf, "kerf", "عرض شق القطع");
    [1, 2].forEach(function (i) {
      var z = p["z" + i], b = p["bore" + i];
      chk(z, "z", "أسنان الترس " + i);
      if (z !== Math.round(z)) errors.push("عدد أسنان الترس " + i + " يجب أن يكون صحيحاً");
      chk(b, "bore", "ثقب الترس " + i);
      if (!errors.length && b > 0) {
        var rf = dims(p.m, z, p.alpha).rf;
        if (b / 2 > rf - p.m) errors.push("ثقب الترس " + i + " كبير: أقصى قطر " + (2 * (rf - p.m)).toFixed(2) + " mm");
        if (b <= p.kerf) errors.push("ثقب الترس " + i + " أصغر من عرض شق القطع");
      }
    });
    return errors;
  }

  function analyze(p) {
    var g1 = dims(p.m, p.z1, p.alpha), g2 = dims(p.m, p.z2, p.alpha);
    var C = g1.rp + g2.rp, line = C * Math.sin(g1.a);
    var l1 = Math.sqrt(g1.ra * g1.ra - g1.rb * g1.rb), l2 = Math.sqrt(g2.ra * g2.ra - g2.rb * g2.rb);
    var contact = (l1 + l2 - line) / (PI * p.m * Math.cos(g1.a));
    var warnings = [], zMin = 2 / Math.pow(Math.sin(g1.a), 2);
    [[1, g1], [2, g2]].forEach(function (q) {
      var i = q[0], g = q[1];
      if (g.z < zMin) warnings.push("الترس " + i + ": أقل من " + Math.ceil(zMin) + " سناً. القطع السفلي غير مرسوم، فقد تضعف دقة التعشيق.");
      if (2 * g.ra * halfAngle(g, g.ra, p.backlash, 0) < 0.25 * p.m) warnings.push("الترس " + i + ": رأس السن رفيع جداً.");
    });
    if (l1 > line + 1e-9 || l2 > line + 1e-9) warnings.push("احتمال تداخل بين رأس سن وجذر الترس المقابل. زد عدد أسنان الترس الصغير أو زاوية الضغط.");
    if (contact < 1.2) warnings.push("نسبة التلامس منخفضة (أقل من 1.2).");
    if (p.backlash === 0) warnings.push("الخلوص صفر: قد تلتصق القطع المصنوعة.");
    return { g1: g1, g2: g2, center: C, ratio: p.z2 / p.z1, contact: contact, warnings: warnings };
  }

  /* زاوية الترس الثاني المقابلة لزاوية الأول، ومركزه عند (center, 0) */
  function mate(p, th1) { return PI + PI / p.z2 - th1 * p.z1 / p.z2; }

  /* ترتيب القطعتين للتصنيع: متجاورتين دون تلامس */
  function layout(p) {
    var gap = 5, parts = [], x = gap;
    [1, 2].forEach(function (i) {
      var q = { m: p.m, z: p["z" + i], alpha: p.alpha, backlash: p.backlash };
      var R = dims(q.m, q.z, q.alpha).ra + p.kerf / 2;
      parts.push({ name: "gear" + i + "_z" + q.z, cx: x + R, R: R, pts: outline(q, p.kerf),
                   hole: p["bore" + i] > 0 ? (p["bore" + i] - p.kerf) / 2 : 0 });
      x += 2 * R + gap;
    });
    var Rm = Math.max(parts[0].R, parts[1].R);
    parts.forEach(function (o) { o.cy = Rm + gap; });
    return { parts: parts, width: x, height: 2 * Rm + 2 * gap };
  }

  function f(v) { return (Math.round(v * 10000) / 10000).toString(); }

  function toSVG(p) {
    var L = layout(p);
    var s = '<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" width="' + f(L.width) + 'mm" height="' + f(L.height) +
            'mm" viewBox="0 0 ' + f(L.width) + ' ' + f(L.height) + '">\n';
    L.parts.forEach(function (o) {
      s += '<g id="' + o.name + '" fill="none" stroke="#ff0000" stroke-width="0.1">\n<path d="M ' +
           o.pts.map(function (q) { return f(o.cx + q[0]) + " " + f(o.cy - q[1]); }).join(" L ") + ' Z"/>\n';
      if (o.hole) s += '<circle cx="' + f(o.cx) + '" cy="' + f(o.cy) + '" r="' + f(o.hole) + '"/>\n';
      s += "</g>\n";
    });
    return s + "</svg>\n";
  }

  /* DXF بصيغة R12 النصية: خطوط متعددة مغلقة ودوائر. الأرقام بالمليمتر. */
  function toDXF(p) {
    var L = layout(p), out = [];
    function w() { for (var i = 0; i < arguments.length; i += 2) out.push(String(arguments[i]), String(arguments[i + 1])); }
    w(0, "SECTION", 2, "HEADER", 9, "$ACADVER", 1, "AC1009", 0, "ENDSEC", 0, "SECTION", 2, "ENTITIES");
    L.parts.forEach(function (o) {
      var layer = o.name.toUpperCase();
      w(0, "POLYLINE", 8, layer, 66, 1, 70, 1, 10, 0, 20, 0, 30, 0);
      o.pts.forEach(function (q) { w(0, "VERTEX", 8, layer, 10, f(o.cx + q[0]), 20, f(o.cy + q[1]), 30, 0); });
      w(0, "SEQEND", 8, layer);
      if (o.hole) w(0, "CIRCLE", 8, layer, 10, f(o.cx), 20, f(o.cy), 30, 0, 40, f(o.hole));
    });
    w(0, "ENDSEC", 0, "EOF");
    return out.join("\r\n") + "\r\n";
  }

  var api = { LIMITS: LIMITS, dims: dims, halfAngle: halfAngle, outline: outline, validate: validate,
              analyze: analyze, mate: mate, layout: layout, toSVG: toSVG, toDXF: toDXF };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.GearCore = api;
})(this);
'''

GEAR_UI_JS = r'''/* gear_ui.js: واجهة مولّد التروس. الحسابات كلها في gear_core.js */
(function () {
  "use strict";
  var C = window.GearCore, KEY = "mech_gear_params";
  var DEF = { m: 2, alpha: 20, backlash: 0.1, kerf: 0, z1: 20, z2: 40, bore1: 5, bore2: 8, rpm: 60, torque: 1 };
  var IDS = Object.keys(DEF);
  function $(id) { return document.getElementById(id); }
  var cv = $("cv"), ctx = cv.getContext("2d");
  var P = null, info = null, shapes = null, th = 0, playing = true, zoomed = false, last = null;

  var saved = {};
  try { saved = JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { saved = {}; }
  IDS.forEach(function (k) { $(k).value = saved[k] !== undefined ? saved[k] : DEF[k]; });

  function read() {
    var p = {};
    IDS.forEach(function (k) { var v = $(k).value.trim(); p[k] = v === "" ? NaN : Number(v); });
    return p;
  }
  function show(id, list) { $(id).hidden = !list.length; $(id).textContent = list.join("\n"); }
  function n(v, d) { return v.toFixed(d === undefined ? 2 : d); }

  function update() {
    var p = read(), errors = C.validate(p);
    if (!isFinite(p.rpm) || Math.abs(p.rpm) > 100000) errors.push("أدخل سرعة صحيحة.");
    if (!isFinite(p.torque) || p.torque < 0 || p.torque > 1e6) errors.push("أدخل عزماً صحيحاً.");
    show("errors", errors);
    $("svg").disabled = $("dxf").disabled = errors.length > 0;
    $("status").textContent = "";
    if (errors.length) { P = null; show("warnings", []); $("results").textContent = ""; return; }
    P = p; info = C.analyze(p);
    shapes = [1, 2].map(function (i) { return C.outline({ m: p.m, z: p["z" + i], alpha: p.alpha, backlash: p.backlash }, 0, 12); });
    show("warnings", info.warnings.map(function (w) { return "⚠ " + w; }));
    var rows = [
      ["نسبة التخفيض", n(info.ratio, 3) + " : 1"],
      ["المسافة بين المحورين", n(info.center, 3) + " mm"],
      ["القطر الخارجي (1 / 2)", n(2 * info.g1.ra) + " / " + n(2 * info.g2.ra) + " mm"],
      ["قطر دائرة الخطوة (1 / 2)", n(2 * info.g1.rp) + " / " + n(2 * info.g2.rp) + " mm"],
      ["نسبة التلامس", n(info.contact)],
      ["سرعة المقود (باتجاه معاكس)", n(p.rpm / info.ratio) + " rpm"],
      ["عزم المقود", n(p.torque * info.ratio, 3) + " N·m"],
      ["القدرة المنقولة", n(p.torque * Math.abs(p.rpm) * Math.PI / 30) + " W"]
    ];
    $("results").textContent = "";
    rows.forEach(function (r) {
      var tr = $("results").insertRow();
      r.forEach(function (t) { tr.insertCell().textContent = t; });
    });
    try { localStorage.setItem(KEY, JSON.stringify(p)); } catch (e) {}
    draw();
  }

  function draw() {
    var dpr = window.devicePixelRatio || 1, W = cv.clientWidth, H = cv.clientHeight;
    if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
    if (!P) return;
    var a = info.center, r1 = info.g1.ra, r2 = info.g2.ra, s, ox, oy = H / 2;
    if (zoomed) { s = Math.min(W, H) / (P.m * 9); ox = W / 2 - info.g1.rp * s; }
    else {
      var left = -r1, right = a + r2;
      s = Math.min((W - 24) / (right - left), (H - 24) / (2 * Math.max(r1, r2)));
      ox = (W - (right + left) * s) / 2;
    }
    [[0, th, "#fbbf24", info.g1], [a, C.mate(P, th), "#38bdf8", info.g2]].forEach(function (q, i) {
      var bore = P["bore" + (i + 1)] / 2;
      ctx.save(); ctx.translate(ox + q[0] * s, oy); ctx.scale(s, -s); ctx.rotate(q[1]);
      ctx.beginPath();
      shapes[i].forEach(function (pt, j) { if (j) ctx.lineTo(pt[0], pt[1]); else ctx.moveTo(pt[0], pt[1]); });
      ctx.closePath();
      ctx.fillStyle = q[2] + "33"; ctx.fill(); ctx.strokeStyle = q[2]; ctx.lineWidth = 1.5 / s; ctx.stroke();
      if (bore > 0) { ctx.beginPath(); ctx.arc(0, 0, bore, 0, 2 * Math.PI); ctx.stroke(); }
      ctx.beginPath(); ctx.moveTo(bore, 0); ctx.lineTo(q[3].rf * 0.85, 0); ctx.stroke();
      ctx.setLineDash([4 / s, 4 / s]); ctx.lineWidth = 1 / s;
      ctx.beginPath(); ctx.arc(0, 0, q[3].rp, 0, 2 * Math.PI); ctx.stroke();
      ctx.restore();
    });
  }

  function frame(t) {
    if (P && playing && last !== null) {
      // سرعة العرض مبطأة عند التكبير لتتضح الأسنان، واتجاهها يتبع إشارة rpm
      var w = P.rpm * Math.PI / 30;
      var cap = zoomed ? 2 * Math.PI / P.z1 : 1.5;
      th = (th + Math.max(-cap, Math.min(cap, w)) * Math.min(0.05, (t - last) / 1000)) % (2 * Math.PI * P.z2);
      draw();
    }
    last = t; requestAnimationFrame(frame);
  }

  function fileName(ext) { return "gears_m" + String(P.m).replace(".", "p") + "_z" + P.z1 + "_z" + P.z2 + "." + ext; }
  window.onFileSaved = function (ok, msg) { $("status").textContent = ok ? "تم الحفظ ✔ " + msg : "تعذّر الحفظ: " + msg; };
  function save(text, name, mime) {
    var host = window.Android;
    if (host && host.saveText) { host.saveText(text, name, mime); return; }
    var url = URL.createObjectURL(new Blob([text], { type: mime })), a = document.createElement("a");
    a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
    $("status").textContent = "بدأ تنزيل " + name;
  }
  $("svg").addEventListener("click", function () { if (P) save(C.toSVG(P), fileName("svg"), "image/svg+xml"); });
  $("dxf").addEventListener("click", function () { if (P) save(C.toDXF(P), fileName("dxf"), "application/octet-stream"); });
  $("play").addEventListener("click", function () { playing = !playing; this.textContent = playing ? "⏸ إيقاف" : "▶ تشغيل"; });
  $("zoom").addEventListener("click", function () { zoomed = !zoomed; this.textContent = zoomed ? "🔍 عرض الكل" : "🔍 تكبير التعشيق"; draw(); });
  $("back").addEventListener("click", function () {
    if (window.parent !== window) window.parent.postMessage("gear:close", "*"); else history.back();
  });
  $("form").addEventListener("input", update);
  window.addEventListener("resize", draw);
  update(); requestAnimationFrame(frame);
})();
'''

GEAR_FILES = {"gear.html": GEAR_HTML, "gear.css": GEAR_CSS, "gear_core.js": GEAR_CORE_JS, "gear_ui.js": GEAR_UI_JS}


def install_gears(html):
    """يكتب ملفات مولّد التروس ويضيف زرها إلى صفحة المختبر."""
    if html.count("</body>") != 1:
        print("   ! مولّد التروس: لم أجد نقطة إدراج الزر")
        return html
    target = os.path.join(ASSETS_DIR, "gears")
    os.makedirs(target, exist_ok=True)
    for name, content in GEAR_FILES.items():
        write_file(os.path.join(target, name), content)
    print("   + assets/gears/  (مولّد التروس)")
    return html.replace("</body>", '<script src="gear_link.js"></script>\n<script src="challenges.js"></script>\n</body>')


GEAR_LINK_JS = r'''/* gear_link.js: يفتح مولّد التروس في طبقة فوق المختبر، فيبقى المشهد الحالي كما هو */
(function () {
  var frame = null, wasPaused = false;
  var btn = document.createElement("button");
  btn.type = "button"; btn.id = "gearOpen"; btn.textContent = "⚙️ مولّد التروس";
  btn.style.cssText = "position:fixed;left:10px;bottom:68px;z-index:40;background:#0284c7;color:#fff;border:1px solid #38bdf8;border-radius:20px;padding:10px 14px";
  btn.onclick = function () {
    if (frame) return;
    wasPaused = paused; if (!paused) togglePause();
    frame = document.createElement("iframe");
    frame.src = "gears/gear.html";
    frame.style.cssText = "position:fixed;left:0;top:0;width:100%;height:100%;border:0;z-index:80;background:#0b1220";
    document.body.appendChild(frame);
  };
  document.body.appendChild(btn);
  /* الأزرار العائمة تغطي لوحة الخصائص: نخفيها ما دامت اللوحة مفتوحة */
  var panel = document.getElementById("props");
  if (panel && window.MutationObserver) {
    var sync = function () {
      var open = panel.style.display === "block";
      [btn, document.getElementById("zx-dyn")].forEach(function (x) { if (x) x.style.visibility = open ? "hidden" : "visible"; });
    };
    new MutationObserver(sync).observe(panel, { attributes: true, attributeFilter: ["style"] });
    sync();
  }
  window.addEventListener("message", function (e) {
    if (!frame || e.source !== frame.contentWindow || e.data !== "gear:close") return;
    frame.remove(); frame = null;
    if (!wasPaused && paused) togglePause();
  });
  window.onToolFileSaved = function (ok, msg) {
    if (frame && frame.contentWindow.onFileSaved) frame.contentWindow.onFileSaved(ok, msg);
    else if (!frame && typeof showOut === "function") showOut(ok ? "تم حفظ الملف ✔\n" + msg : "تعذّر حفظ الملف: " + msg);
  };
})();
'''


CHALLENGES_JS = r'''/* challenges.js: تحديات تعليمية تُصحَّح آلياً (يُحمَّل في آخر الصفحة، بعد الديناميكا).
 * كل تحدٍّ يبني مشهداً صغيراً، ويسمح بتعديل قيمة واحدة فقط، ويقيس السرعة الفعلية من المحاكاة.
 * النجاح: تحقق الهدف HOLD ثانية متواصلة من زمن المحاكاة. القيم المقفلة تُفحص كل خطوة.
 * مشهد المستخدم يُحفظ بمرجعه ويعود كما هو عند الخروج.
 * وضع الأستاذ: تحدٍّ جديد من نفس العناصر، يُفحص آلياً (غير محلول في البداية وله حل) بنفس محرك المحاكاة،
 * ثم يُشارَك برمز نصي "MECH1:..." دون خادم. الرمز لا يحتوي الحلول، وكل قيمة فيه تُفحص عند الاستيراد.
 */
(function () {
  "use strict";
  if (typeof step !== "function" || !window.mechDyn) return;
  var HOLD = 2, KEY = "mechChallengesDone", GAP = 4;
  var LOCKED = ["type", "size", "rpm", "stall", "tq", "state", "mat", "thk", "eta", "lash"];

  var LIST = [
    { id: "free-motor", ar: "حرّر المحرك", en: "Free the motor",
      goalAr: "المحرك متوقف تحت حمل الفرامل. اضبط عزم الاستعصاء ليدور بسرعة 45 rpm (±2).",
      goalEn: "The motor is stalled by the brake. Set the stall torque so it turns at 45 rpm (±2).",
      motor: { size: 20, rpm: 60, stall: 0.02 }, gear: { size: 40 }, brake: { tq: 0.06 },
      edit: { part: "motor", key: "stall", min: 0.01, max: 1, step: 0.005, ar: "عزم الاستعصاء (N·m)", en: "Stall torque (N·m)" },
      watch: "motor", lo: 43, hi: 47,
      hintAr: "سرعة المحرك تحت الحمل = السرعة بلا حمل × (1 − عزم الحمل ÷ عزم الاستعصاء). عزم الحمل على المحرك يقارب 0.033 N·m.",
      hintEn: "Loaded speed = no-load speed × (1 − load torque ÷ stall torque). The load torque at the motor is about 0.033 N·m.",
      doneAr: "لتصل إلى ثلاثة أرباع السرعة بلا حمل، يجب أن يكون الحمل ربع عزم الاستعصاء.",
      doneEn: "To reach three quarters of the no-load speed, the load must be one quarter of the stall torque." },
    { id: "ratio", ar: "نسبة التخفيض", en: "Reduction ratio",
      goalAr: "المحرك يدور بنحو 60 rpm. غيّر نصف قطر الترس ليدور بسرعة 24 rpm (±1).",
      goalEn: "The motor turns at about 60 rpm. Change the gear radius so the gear turns at 24 rpm (±1).",
      motor: { size: 20, rpm: 60, stall: 1 }, gear: { size: 25 }, brake: null,
      edit: { part: "gear", key: "size", min: 20, max: 60, step: 1, ar: "نصف قطر الترس (بكسل)", en: "Gear radius (px)" },
      watch: "gear", lo: 23, hi: 25,
      hintAr: "سرعة الترس = سرعة المحرك × (نصف قطر المحرك ÷ نصف قطر الترس). نصف قطر المحرك 20.",
      hintEn: "Gear speed = motor speed × (motor radius ÷ gear radius). The motor radius is 20.",
      doneAr: "نسبة التخفيض هي نسبة نصفي القطر: ترس أكبر 2.5 مرة يدور أبطأ 2.5 مرة.",
      doneEn: "The reduction ratio is the ratio of the radii: a gear 2.5 times larger turns 2.5 times slower." },
    { id: "best-ratio", ar: "أفضل تخفيض", en: "Best reduction",
      goalAr: "محرك ضعيف وحمل ثقيل. اختر نصف قطر الترس ليدور الحمل بسرعة 16.3 rpm على الأقل.",
      goalEn: "A weak motor and a heavy load. Choose the gear radius so the load turns at 16.3 rpm or more.",
      motor: { size: 15, rpm: 120, stall: 0.05 }, gear: { size: 20 }, brake: { tq: 0.08 },
      edit: { part: "gear", key: "size", min: 20, max: 60, step: 1, ar: "نصف قطر الترس (بكسل)", en: "Gear radius (px)" },
      watch: "gear", lo: 16.3, hi: Infinity,
      hintAr: "ترس صغير: يتوقف المحرك. ترس كبير جداً: يدور الحمل ببطء. ابحث عن النقطة التي يعمل فيها المحرك قرب نصف سرعته بلا حمل.",
      hintEn: "Too small a gear stalls the motor. Too large a gear turns the load slowly. Look for the point where the motor runs near half its no-load speed.",
      doneAr: "أكبر قدرة من محرك DC تكون عند نصف السرعة بلا حمل، ونسبة النقل هي التي تضعه هناك.",
      doneEn: "A DC motor gives its maximum power at half the no-load speed, and the gear ratio is what puts it there." }
  ];

  var cur = null, parts = null, saved = null, held = 0, rpm = 0, solved = false, broken = false, memDone = {};
  var startedAt = 0, solvedAfter = 0, tries = 0, simTime = 0, hinted = false, analyzing = false, custom = null;
  var CKEY = "mechCustomChallenges", PREFIX = "MECH1:", MAX_CUSTOM = 30;
  var EDITS = {
    stall: { part: "motor", key: "stall", min: 0.01, max: 1, step: 0.005, ar: "عزم الاستعصاء (N·m)", en: "Stall torque (N·m)" },
    size:  { part: "gear", key: "size", min: 20, max: 60, step: 1, ar: "نصف قطر الترس (بكسل)", en: "Gear radius (px)" },
    tq:    { part: "brake", key: "tq", min: 0.01, max: 0.5, step: 0.005, ar: "عزم الفرملة (N·m)", en: "Brake torque (N·m)" }
  };
  /* حدود حقول الأستاذ: [الأدنى، الأقصى] */
  var LIMITS = { mSize: [10, 30], mRpm: [10, 200], mStall: [0.01, 1], gSize: [20, 60], tq: [0, 0.5], target: [0.5, 300], tol: [0.5, 50] };

  function defaults() {
    return { title: "", mSize: 20, mRpm: 60, mStall: 0.05, gSize: 40, tq: 0.06, edit: "stall", watch: "motor", mode: "band", target: 45, tol: 2, hint: "", done: "" };
  }
  /* يعيد {spec} نظيفاً أو {error}. لا يُنسخ أي حقل غير معروف. */
  function check(d) {
    if (!d || typeof d !== "object") return { error: L("بيانات غير صالحة.", "Invalid data.") };
    var o = {}, k, v;
    for (k in LIMITS) {
      v = typeof d[k] === "number" ? d[k] : parseFloat(d[k]);
      if (k === "tol" && d.mode === "min" && !isFinite(v)) v = 1;
      if (!isFinite(v) || v < LIMITS[k][0] || v > LIMITS[k][1])
        return { error: L("قيمة خارج المجال: ", "Value out of range: ") + k + " (" + LIMITS[k][0] + " – " + LIMITS[k][1] + ")" };
      o[k] = (k === "gSize" || k === "mSize") ? Math.round(v) : +v.toFixed(4);
    }
    if (!Object.prototype.hasOwnProperty.call(EDITS, d.edit) || (d.watch !== "motor" && d.watch !== "gear") || (d.mode !== "band" && d.mode !== "min"))
      return { error: L("خيار غير معروف.", "Unknown option.") };
    o.edit = d.edit; o.watch = d.watch; o.mode = d.mode;
    if (o.tq > 0 && o.tq < 0.01) return { error: L("عزم الفرملة: 0 (دون فرامل) أو 0.01 فأكثر.", "Brake torque: 0 (no brake) or at least 0.01.") };
    if (o.edit === "tq" && !(o.tq > 0)) return { error: L("لتعديل عزم الفرملة يجب أن يكون أكبر من 0.", "To edit the brake torque it must be above 0.") };
    ["title", "hint", "done"].forEach(function (t) { o[t] = String(d[t] === undefined || d[t] === null ? "" : d[t]).trim().slice(0, t === "title" ? 60 : 300); });
    if (!o.title) return { error: L("اكتب عنواناً للتحدي.", "Enter a challenge title.") };
    return { spec: o };
  }
  function hash(t) { var h = 5381; for (var i = 0; i < t.length; i++) h = ((h * 33) ^ t.charCodeAt(i)) >>> 0; return h.toString(36); }
  function fromSpec(o) {
    var e = EDITS[o.edit], goal = function (en) {
      var part = o.watch === "motor" ? (en ? "the motor" : "المحرك") : (en ? "the gear" : "الترس");
      var field = en ? e.en : e.ar;
      var aim = o.mode === "min" ? (en ? o.target + " rpm or more" : o.target + " rpm على الأقل") : o.target + " rpm (±" + o.tol + ")";
      return en ? "Change “" + field + "” so that " + part + " turns at " + aim + "." : "غيّر «" + field + "» ليدور " + part + " بسرعة " + aim + ".";
    };
    return { id: "c-" + hash(JSON.stringify(o)), custom: true, spec: o, ar: o.title, en: o.title, goalAr: goal(false), goalEn: goal(true),
      motor: { size: o.mSize, rpm: o.mRpm, stall: o.mStall }, gear: { size: o.gSize }, brake: o.tq > 0 ? { tq: o.tq } : null,
      edit: e, watch: o.watch, lo: o.mode === "min" ? o.target : o.target - o.tol, hi: o.mode === "min" ? Infinity : o.target + o.tol,
      hintAr: o.hint, hintEn: o.hint, doneAr: o.done, doneEn: o.done };
  }
  function encode(d) {
    var r = check(d);
    if (r.error) return null;
    return PREFIX + btoa(unescape(encodeURIComponent(JSON.stringify(r.spec))));
  }
  function decode(code) {
    var t = String(code || "").replace(/\s+/g, "");
    if (t.indexOf(PREFIX) !== 0 || t.length > 4000) return { error: L("الرمز يجب أن يبدأ بـ MECH1:", "The code must start with MECH1:") };
    try { return check(JSON.parse(decodeURIComponent(escape(atob(t.slice(PREFIX.length)))))); }
    catch (e) { return { error: L("الرمز تالف أو ناقص.", "The code is damaged or incomplete.") }; }
  }
  function customList() {
    if (custom) return custom;
    custom = [];
    try {
      var a = JSON.parse(window.localStorage.getItem(CKEY));
      (Array.isArray(a) ? a : []).slice(0, MAX_CUSTOM).forEach(function (d) { var r = check(d); if (!r.error) custom.push(fromSpec(r.spec)); });
    } catch (e) {}
    return custom;
  }
  function storeCustom() {
    try { window.localStorage.setItem(CKEY, JSON.stringify(customList().map(function (c) { return c.spec; }))); } catch (e) {}
  }
  function all() { return LIST.concat(customList()); }
  function addCustom(spec) {
    var c = fromSpec(spec), a = customList();
    for (var i = 0; i < a.length; i++) if (a[i].id === c.id) return { index: LIST.length + i };
    if (a.length >= MAX_CUSTOM) return { error: L("بلغت الحد الأقصى. احذف تحدياً أولاً.", "Limit reached. Delete a challenge first.") };
    a.push(c); storeCustom();
    return { index: LIST.length + a.length - 1 };
  }
  function removeCustom(id) { custom = customList().filter(function (c) { return c.id !== id; }); storeCustom(); }

  /* فحص التحدي بنفس خطوة المحاكاة الحقيقية: القيمة الأولى يجب ألا تحله، وقيمة واحدة على الأقل تحله. */
  function analyze(d, quick) {   // quick: يتوقف عند أول حل (يكفي عند الاستيراد)
    var r = check(d);
    if (r.error) return r;
    var c = fromSpec(r.spec), e = c.edit, DT = 1 / 120, SEC = 10;
    var keep = { bodies: bodies, sel: sel, cur: cur, parts: parts, held: held, rpm: rpm, solved: solved, broken: broken, simTime: simTime, dyn: window.mechDyn.enabled };
    function trial(v) {
      cur = c; build(); if (v !== null) { parts[e.part][e.key] = v; pin(); }
      for (var i = 0; i < SEC / DT && !solved && !broken; i++) step(DT);
      return solved;
    }
    var solutions = [], startSolves = false;
    analyzing = true;
    try {
      startSolves = trial(null);
      if (!startSolves) {
        var n = Math.round((e.max - e.min) / e.step);
        for (var i = 0; i <= n; i++) { var v = +(e.min + i * e.step).toFixed(3); if (trial(v)) { solutions.push(v); if (quick) break; } }
      }
    } finally {
      analyzing = false;
      window.mechDyn.set(keep.dyn);
      bodies = keep.bodies; sel = keep.sel; cur = keep.cur; parts = keep.parts; held = keep.held; rpm = keep.rpm; solved = keep.solved; broken = keep.broken; simTime = keep.simTime;
    }
    if (startSolves) return { error: L("التحدي محلول من البداية: غيّر القيمة الأولى أو الهدف.", "Already solved at the start: change the start value or the target.") };
    if (!solutions.length) return { error: L("لا توجد قيمة تحقق الهدف: غيّر الهدف أو العناصر.", "No value reaches the target: change the target or the parts.") };
    return { spec: r.spec, solutions: solutions };
  }

  function L(ar, en) { return document.documentElement && document.documentElement.lang === "en" ? en : ar; }
  function doneMap() {
    try { var s = JSON.parse(window.localStorage.getItem(KEY)); if (s && typeof s === "object") for (var k in s) memDone[k] = true; } catch (e) {}
    return memDone;
  }
  function markDone(id) {
    doneMap()[id] = true;
    try { window.localStorage.setItem(KEY, JSON.stringify(memDone)); } catch (e) {}
  }

  function make(type, o) {
    var b = mk(type, 0, 0, {});
    for (var k in o) b[k] = o[k];
    b.fixed = true; b.mat = "steel"; b.thk = 1; b.eta = 0.98; b.lash = 0.2;
    return b;
  }
  function pin() {
    var m = parts.motor, g = parts.gear, br = parts.brake;
    m.x = 60; m.y = Math.max(80, Math.min(200, H * 0.22));
    g.x = m.x + m.size + g.size + GAP; g.y = m.y;
    if (br) { br.x = g.x + g.size + 10; br.y = g.y; }   // على الجهة البعيدة حتى لا تلامس المحرك
    [m, g, br].forEach(function (b) { if (b) { b.ox = b.x; b.oy = b.y; b.vx = 0; b.vy = 0; } });
  }
  function snapshot(b) { var o = {}; LOCKED.forEach(function (k) { o[k] = b[k]; }); return o; }
  function intact() {
    var names = Object.keys(parts).filter(function (n) { return parts[n]; });
    if (bodies.length !== names.length || !window.mechDyn.enabled) return false;
    return names.every(function (n) {
      var b = parts[n];
      if (bodies.indexOf(b) < 0) return false;
      return LOCKED.every(function (k) { return (n === cur.edit.part && k === cur.edit.key) || b[k] === b._lock[k]; });
    });
  }

  function build() {
    parts = { motor: make("motor", cur.motor), gear: make("gear", cur.gear), brake: null };
    if (cur.brake) parts.brake = make("brake", { size: 20, state: false, tq: cur.brake.tq });
    bodies = [parts.motor, parts.gear].concat(parts.brake ? [parts.brake] : []);
    bodies.forEach(function (b) { b._lock = snapshot(b); });
    pin();
    sel = parts[cur.watch];
    held = 0; rpm = 0; solved = false; broken = false; simTime = 0;
    window.mechDyn.set(true);
  }
  function start(i) {
    var next = all()[i];
    if (!next) return false;
    if (cur !== next) { tries = 0; hinted = false; startedAt = Date.now(); }
    if (!saved) saved = { bodies: bodies, sel: sel, paused: paused, dyn: window.mechDyn.enabled };
    hideProps();
    cur = next; build();
    if (paused) togglePause();
    render();
    return true;
  }
  function exit() {
    if (saved) {
      bodies = saved.bodies; sel = saved.sel;
      window.mechDyn.set(saved.dyn);
      if (paused !== saved.paused) togglePause();
    }
    saved = null; cur = null; parts = null;
    render();
  }
  function setValue(v) {
    if (!cur) return false;
    var e = cur.edit;
    v = parseFloat(v);
    if (!isFinite(v)) return false;
    v = Math.max(e.min, Math.min(e.max, v));
    if (e.key === "size") v = Math.round(v);
    if (parts[e.part][e.key] !== v) tries++;
    parts[e.part][e.key] = v;
    held = 0; solved = false; simTime = 0;
    pin();
    return v;
  }
  function status() {
    if (!cur) return null;
    return { id: cur.id, value: parts[cur.edit.part][cur.edit.key], rpm: rpm, held: held, solved: solved, broken: broken, tries: tries, hinted: hinted };
  }

  var _step = step;
  step = function (dt) {
    if (cur && !broken) pin();
    _step(dt);
    if (!cur || broken) return;
    if (!intact()) { broken = true; held = 0; solved = false; return; }
    rpm = Math.abs(parts[cur.watch].w) * 60 / (2 * Math.PI);
    if (solved) return;
    simTime += dt;
    held = (rpm >= cur.lo && rpm <= cur.hi) ? held + dt : 0;
    if (held >= HOLD) { solved = true; if (!analyzing) { markDone(cur.id); solvedAfter = Math.round((Date.now() - startedAt) / 1000); } }
  };
  /* لوحة الخصائص مغلقة أثناء التحدي حتى لا تُعدَّل القيم المقفلة */
  if (typeof showProps === "function") {
    var _sp = showProps;
    showProps = function (b) { if (!cur) _sp(b); };
  }

  /* ------------------------------------------------------------ الواجهة */
  var panel = null, openBtn = null, live = null;
  function el(tag, text, css) { var e = document.createElement(tag); if (text) e.textContent = text; if (css) e.style.cssText = css; return e; }
  function button(text, fn, bg) {
    var b = el("button", text, "background:" + (bg || "#334155") + ";color:#fff;border:1px solid #64748b;border-radius:8px;padding:8px 12px");
    b.type = "button"; b.onclick = fn; return b;
  }
  var menu = false, view = "list", draft = defaults(), message = "", shareCode = "", importText = "";
  function floating(show) {
    ["zx-dyn", "gearOpen"].forEach(function (id) { var x = document.getElementById(id); if (x) x.style.display = show ? "" : "none"; });
  }
  var INPUT = "padding:6px;border-radius:6px;border:1px solid #38bdf8;background:#0b1220;color:#fff;-webkit-user-select:text;user-select:text";
  function row() { var r = el("div", "", "display:flex;flex-wrap:wrap;gap:6px"); for (var i = 0; i < arguments.length; i++) r.appendChild(arguments[i]); panel.appendChild(r); return r; }
  function say() { if (message) panel.appendChild(el("div", message, "color:#fca5a5;font-weight:bold")); }
  function go(v) { view = v; message = ""; menu = true; render(); }
  function field(key, text, kind, options) {
    var lab = el("label", text, "display:flex;gap:8px;align-items:center;justify-content:space-between"), inp;
    if (options) {
      inp = el("select", "", INPUT);
      options.forEach(function (o) { var x = el("option", o[1]); x.value = o[0]; inp.appendChild(x); });
    } else if (kind === "area") inp = el("textarea", "", INPUT + ";width:60%;min-height:44px");
    else {
      inp = el("input", "", INPUT + (kind === "text" ? ";width:60%" : ";width:90px"));
      inp.type = kind;
      if (LIMITS[key]) { inp.min = LIMITS[key][0]; inp.max = LIMITS[key][1]; inp.step = "any"; }
    }
    inp.id = "zx-f-" + key; inp.value = draft[key];
    inp.oninput = inp.onchange = function () { draft[key] = inp.value; };
    lab.appendChild(inp); panel.appendChild(lab);
  }
  function copy(ta) {
    var ok = false;
    try { ta.focus(); ta.select(); ok = document.execCommand("copy"); } catch (e) { ok = false; }
    if (!ok && window.navigator && navigator.clipboard) navigator.clipboard.writeText(ta.value).catch(function () {});
    return ok;
  }
  function renderList() {
    var done = doneMap(), items = all();
    panel.appendChild(el("b", L("🎯 التحديات (", "🎯 Challenges (") + items.filter(function (c) { return done[c.id]; }).length + "/" + items.length + ")"));
    items.forEach(function (c, i) {
      var open = button((done[c.id] ? "✅ " : (i + 1) + ". ") + L(c.ar, c.en), function () { menu = false; start(i); });
      if (!c.custom) { panel.appendChild(open); return; }
      open.style.flex = "1";
      var sure = false, del = button("🗑", function () {
        if (!sure) { sure = true; del.textContent = L("تأكيد الحذف", "Confirm delete"); return; }
        removeCustom(c.id); render();
      }, "#7f1d1d");
      row(open, button(L("🔗 مشاركة", "🔗 Share"), function () { shareCode = encode(c.spec); go("share"); }), del);
    });
    row(button(L("👩‍🏫 إنشاء تحدٍّ", "👩‍🏫 Create"), function () { go("form"); }, "#0369a1"),
        button(L("📥 استيراد", "📥 Import"), function () { importText = ""; go("import"); }, "#0369a1"),
        button(L("إغلاق", "Close"), function () { menu = false; view = "list"; message = ""; render(); }, "#7f1d1d"));
  }
  function renderForm() {
    panel.appendChild(el("b", L("👩‍🏫 تحدٍّ جديد", "👩‍🏫 New challenge")));
    field("title", L("العنوان", "Title"), "text");
    field("edit", L("ما يغيّره الطالب", "Student changes"), "", Object.keys(EDITS).map(function (k) { return [k, L(EDITS[k].ar, EDITS[k].en)]; }));
    panel.appendChild(el("div", L("القيم التالية هي قيم البداية:", "Start values:"), "color:#94a3b8"));
    field("mSize", L("نصف قطر المحرك", "Motor radius"), "number");
    field("mRpm", L("السرعة بلا حمل (rpm)", "No-load speed (rpm)"), "number");
    field("mStall", L("عزم الاستعصاء (N·m)", "Stall torque (N·m)"), "number");
    field("gSize", L("نصف قطر الترس (20 – 60)", "Gear radius (20 – 60)"), "number");
    field("tq", L("عزم الفرملة (0 = دون فرامل)", "Brake torque (0 = no brake)"), "number");
    field("watch", L("نقيس سرعة", "Measured part"), "", [["motor", L("المحرك", "Motor")], ["gear", L("الترس", "Gear")]]);
    field("mode", L("نوع الهدف", "Target type"), "", [["band", L("حول قيمة (±)", "Around a value (±)")], ["min", L("على الأقل", "At least")]]);
    field("target", L("السرعة المطلوبة (rpm)", "Target speed (rpm)"), "number");
    field("tol", L("السماحية ± (rpm)", "Tolerance ± (rpm)"), "number");
    field("hint", L("تلميح (اختياري)", "Hint (optional)"), "area");
    field("done", L("شرح بعد النجاح (اختياري)", "Explanation after success (optional)"), "area");
    say();
    var test = button(L("✔ افحص واحفظ", "✔ Check and save"), function () {
      message = L("جارٍ الفحص…", "Checking…"); render();
      window.setTimeout(function () {                 // مهلة قصيرة حتى تظهر رسالة الانتظار
        var r = analyze(draft), a = r.error ? r : addCustom(r.spec);
        if (a.error) { message = a.error; render(); return; }
        shareCode = encode(r.spec);
        var n = r.solutions;
        go("share");
        message = ""; panel.insertBefore(el("div", L("✅ صالح. الحلول المقبولة: من ", "✅ Valid. Accepted solutions: ") + n[0] + L(" إلى ", " to ") + n[n.length - 1] +
          L(" (عدد القيم الناجحة: ", " (passing values: ") + n.length + L("). لا تعرضها على الطلبة.", "). Do not show this to students."), "color:#86efac"), panel.firstChild);
      }, 60);
    }, "#15803d");
    row(test, button(L("رجوع", "Back"), function () { go("list"); }));
  }
  function codeBox(value, readOnly) {
    var ta = el("textarea", "", INPUT + ";width:100%;min-height:96px;direction:ltr;font:12px monospace;box-sizing:border-box");
    ta.id = "zx-ch-code"; ta.value = value; ta.readOnly = readOnly; panel.appendChild(ta); return ta;
  }
  function renderShare() {
    panel.appendChild(el("b", L("🔗 أرسل هذا الرمز إلى الطلبة", "🔗 Send this code to students")));
    var ta = codeBox(shareCode, true);
    var cp = button(L("📋 نسخ", "📋 Copy"), function () { cp.textContent = copy(ta) ? L("تم النسخ ✔", "Copied ✔") : L("حدّد النص وانسخه", "Select the text and copy"); }, "#15803d");
    row(cp, button(L("رجوع", "Back"), function () { go("list"); }));
  }
  function renderImport() {
    panel.appendChild(el("b", L("📥 الصق رمز التحدي", "📥 Paste the challenge code")));
    var ta = codeBox(importText, false);
    ta.oninput = function () { importText = ta.value; };
    say();
    row(button(L("ابدأ", "Start"), function () {
      importText = ta.value; message = L("جارٍ الفحص…", "Checking…"); render();
      window.setTimeout(function () {
        var r = decode(importText), a = r.error ? r : analyze(r.spec, true);     // الرمز المعدَّل يدوياً قد يصنع تحدياً بلا حل
        if (!a.error) a = addCustom(a.spec);
        if (view !== "import" || !menu) return;                                  // غادر المستخدم الشاشة
        if (a.error) { message = a.error; render(); return; }
        menu = false; view = "list"; message = ""; start(a.index);
      }, 60);
    }, "#15803d"), button(L("رجوع", "Back"), function () { go("list"); }));
  }
  function render() {
    if (!panel) return;
    panel.innerHTML = ""; live = null;
    panel.style.display = (cur || menu) ? "flex" : "none";
    panel.style.maxHeight = (!cur && view === "form") ? "calc(100vh - 16px)" : "48vh";
    openBtn.style.display = (cur || menu) ? "none" : "";
    openBtn.textContent = L("🎯 تحديات", "🎯 Challenges");
    floating(!cur);
    panel.dir = L("rtl", "ltr");
    if (!cur) {
      if (!menu) return;
      ({ list: renderList, form: renderForm, share: renderShare, "import": renderImport })[view]();
      return;
    }
    var items = all(), i = items.indexOf(cur), e = cur.edit, tip = L(cur.hintAr, cur.hintEn), hint = el("div", tip, "color:#fde68a;display:none");
    panel.appendChild(el("b", (i + 1) + ". " + L(cur.ar, cur.en)));
    panel.appendChild(el("div", L(cur.goalAr, cur.goalEn)));
    var lab = el("label", L(e.ar, e.en) + " ", "display:flex;gap:8px;align-items:center;justify-content:space-between"), inp = el("input", "", INPUT + ";width:90px");
    inp.type = "number"; inp.id = "zx-ch-input"; inp.min = e.min; inp.max = e.max; inp.step = e.step; inp.value = parts[e.part][e.key];
    inp.onchange = function () { var v = setValue(inp.value); inp.value = v === false ? parts[e.part][e.key] : v; };
    lab.appendChild(inp);
    if (e.key === "size") {
      var mm = el("span", "", "color:#94a3b8;font-size:12px;min-width:64px");
      var paintMm = function () { mm.textContent = "≈ " + Math.round(parseFloat(inp.value) * 1000 / PX_PER_M) + " mm"; };
      inp.addEventListener("input", paintMm); inp.addEventListener("change", paintMm); paintMm();
      lab.appendChild(mm);
    }
    panel.appendChild(lab);
    live = el("div", "", "min-height:38px;font-weight:bold;white-space:pre-line"); live.id = "zx-ch-live"; panel.appendChild(live);
    panel.appendChild(hint);
    var bar = row();
    if (tip) bar.appendChild(button(L("💡 تلميح", "💡 Hint"), function () { hinted = true; hint.style.display = hint.style.display === "none" ? "block" : "none"; }));
    bar.appendChild(button(L("↺ إعادة", "↺ Restart"), function () { start(i); }));
    if (i + 1 < items.length) bar.appendChild(button(L("التالي", "Next"), function () { start(i + 1); }, "#0369a1"));
    bar.appendChild(button(L("خروج", "Exit"), function () { view = "list"; message = ""; exit(); }, "#7f1d1d"));
    paintLive();
  }
  function paintLive() {
    if (!live || !cur) return;
    var text, color = "#e2e8f0", now = rpm.toFixed(1) + " rpm";
    if (broken) { text = L("⚠ تغيّر المشهد أو قيمة مقفلة. اضغط «إعادة».", "⚠ The scene or a locked value changed. Press Restart."); color = "#fca5a5"; }
    else if (solved) {
      text = "✅ " + L("أحسنت! ", "Well done! ") + L(cur.doneAr, cur.doneEn) + "\n" + L("المحاولات: ", "Attempts: ") + tries + " · " + L("الزمن: ", "Time: ") + solvedAfter + L(" ث", " s") +
        " · " + L("التلميح: ", "Hint: ") + (hinted ? L("نعم", "yes") : L("لا", "no"));
      color = "#86efac";
    }
    else if (paused) text = L("المحاكاة متوقفة: اضغط زر التشغيل أعلى الصفحة.", "Simulation paused: press the play button at the top.");
    else if (held > 0) { text = L("ضمن الهدف، اثبت… ", "On target, hold… ") + now + "  " + Math.min(100, Math.round(held / HOLD * 100)) + "%"; color = "#fde68a"; }
    else text = L("السرعة الحالية: ", "Current speed: ") + now + (rpm < cur.lo ? L(" (أبطأ من الهدف)", " (below target)") : L(" (أسرع من الهدف)", " (above target)"));
    if (live.textContent !== text) live.textContent = text;
    live.style.color = color;
  }

  if (document.body) {
    openBtn = el("button", "", "position:fixed;left:10px;bottom:164px;z-index:40;background:#b45309;color:#fff;border:1px solid #f59e0b;border-radius:20px;padding:10px 14px");
    openBtn.type = "button"; openBtn.id = "zx-ch-open"; openBtn.onclick = function () { menu = true; view = "list"; message = ""; hideProps(); render(); };
    panel = el("div", "", "position:fixed;left:8px;right:8px;top:8px;max-height:48vh;overflow:auto;z-index:50;background:rgba(15,23,42,.97);color:#e2e8f0;border:1px solid #f59e0b;border-radius:12px;padding:10px;display:none;flex-direction:column;gap:8px;font-size:13px");
    panel.id = "zx-ch-panel"; panel.setAttribute("data-zx-skip", "1");   // نصوص اللوحة (ومنها نص الأستاذ) لا يمسّها المترجم
    document.body.appendChild(openBtn); document.body.appendChild(panel);
    var props = document.getElementById("props");
    if (window.MutationObserver) {
      new MutationObserver(function () { message = ""; render(); }).observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
      if (props) new MutationObserver(function () { openBtn.style.visibility = props.style.display === "block" ? "hidden" : "visible"; })
        .observe(props, { attributes: true, attributeFilter: ["style"] });
    }
    render();
    (function tick() { paintLive(); window.requestAnimationFrame(tick); })();
  }

  window.mechChallenges = { list: LIST, start: start, set: setValue, status: status, exit: exit, hold: HOLD,
    defaults: defaults, analyze: analyze, encode: encode, decode: decode, add: addCustom, remove: removeCustom, all: all };
})();
'''

MECH_DYNAMICS_JS = r'''/* mech_dynamics.js — نواة ديناميكية للمختبر الميكانيكي (نموذج أولي)
 *
 * وحدات SI حصراً: متر، كغ، ثانية، راديان، نيوتن، نيوتن.متر.
 * المحور y للأسفل (مثل الشاشة)؛ الجاذبية تؤثر في اتجاه +y.
 * التحويل من/إلى بكسل يتم في طبقة الربط فقط: PX_PER_M = 100.
 *
 * ما يوفره:
 *  - Body: كتلة وعزم قصور حقيقيان
 *  - motor: منحنى عزم-سرعة (T = stall*drive - stall/noLoad * w)، يتباطأ بالحمل ويتوقف عند الاستعصاء
 *  - revolute / line: مفصل دوراني ومنزلق على خط، يُحلّان معاً بدفعات متتابعة (Sequential Impulse)
 *  - gear / rack: ينقلان العزم والقدرة فعلاً (لا السرعة فقط)، ويقرآن العزم المنقول
 *  - friction: قابض أو فرامل كولومب بحد عزم؛ ينزلق عند تجاوز الحد
 *  - oneway: اتجاه واحد (سقاطة، لسان سقاطة، قفل ذاتي للدودي) بقيد أحادي الجانب
 *  - gear eta/backlash: كفاءة التعشيق وخلوص الأسنان (منطقة ميتة عند عكس الحركة)
 *
 * ما لا يوفره بعد (مقصود): تصادم الأشكال العامة، التدحرج على الأرض، الحرارة.
 */
(function (root) {
  "use strict";

  var PX_PER_M = 100;

  function clamp(v, a, b) { return v < a ? a : (v > b ? b : v); }

  var inertia = {
    disk: function (m, r) { return 0.5 * m * r * r; },
    box: function (m, w, h) { return m * (w * w + h * h) / 12; },
    rod: function (m, L) { return m * L * L / 12; }
  };

  function Body(o) {
    o = o || {};
    var st = !!o.static;
    this.x = o.x || 0; this.y = o.y || 0; this.angle = o.angle || 0;
    this.vx = o.vx || 0; this.vy = o.vy || 0; this.w = o.w || 0;
    this.m = o.m || 0; this.I = o.I || 0;
    this.invM = (st || !(o.m > 0)) ? 0 : 1 / o.m;
    this.invI = (st || !(o.I > 0)) ? 0 : 1 / o.I;
    this.damping = o.damping || 0;                 // مقاومة لزجة N·m·s
    this.extTorque = o.extTorque || 0;             // عزم خارجي ثابت N·m
    this.gravityScale = o.gravityScale === undefined ? 1 : o.gravityScale;
    this.motorTorque = 0;                          // قراءة: عزم المحركات في آخر خطوة
  }
  Body.prototype.kinetic = function () {
    return 0.5 * this.m * (this.vx * this.vx + this.vy * this.vy) + 0.5 * this.I * this.w * this.w;
  };

  function World(o) {
    o = o || {};
    this.gravity = o.gravity === undefined ? 9.81 : o.gravity;
    this.iterations = o.iterations || 40;
    this.beta = o.beta === undefined ? 0.2 : o.beta;   // تصحيح الانحراف الموضعي
    this.ground = new Body({ static: true });
    this.bodies = [];
    this.constraints = [];
    this.motors = [];
    this.time = 0;
  }

  World.prototype.body = function (o) { var b = new Body(o); this.bodies.push(b); return b; };

  /* محرك: drive بين -1 و+1 (الجهد النسبي). stall عزم الاستعصاء، noLoad السرعة بلا حمل (rad/s). */
  World.prototype.motor = function (body, o) {
    var m = { body: body, stall: o.stall, noLoad: o.noLoad, drive: o.drive === undefined ? 1 : o.drive, enabled: true };
    this.motors.push(m); return m;
  };

  World.prototype.revolute = function (A, la, B, lb) {
    A = A || this.ground; B = B || this.ground;
    var self = this, rAx, rAy, rBx, rBy, kxx, kxy, kyy, det, bx, by;
    var c = {
      prepare: function (dt) {
        var ca = Math.cos(A.angle), sa = Math.sin(A.angle), cb = Math.cos(B.angle), sb = Math.sin(B.angle);
        rAx = ca * la[0] - sa * la[1]; rAy = sa * la[0] + ca * la[1];
        rBx = cb * lb[0] - sb * lb[1]; rBy = sb * lb[0] + cb * lb[1];
        kxx = A.invM + B.invM + A.invI * rAy * rAy + B.invI * rBy * rBy;
        kxy = -A.invI * rAx * rAy - B.invI * rBx * rBy;
        kyy = A.invM + B.invM + A.invI * rAx * rAx + B.invI * rBx * rBx;
        det = kxx * kyy - kxy * kxy;
        var k = self.beta / dt;
        bx = k * ((B.x + rBx) - (A.x + rAx));
        by = k * ((B.y + rBy) - (A.y + rAy));
      },
      solve: function () {
        if (det < 1e-14) return;
        var dvx = (B.vx - B.w * rBy) - (A.vx - A.w * rAy);
        var dvy = (B.vy + B.w * rBx) - (A.vy + A.w * rAx);
        var rx = -(dvx + bx), ry = -(dvy + by);
        var Px = (kyy * rx - kxy * ry) / det, Py = (-kxy * rx + kxx * ry) / det;
        A.vx -= A.invM * Px; A.vy -= A.invM * Py; A.w -= A.invI * (rAx * Py - rAy * Px);
        B.vx += B.invM * Px; B.vy += B.invM * Py; B.w += B.invI * (rBx * Py - rBy * Px);
      }
    };
    this.constraints.push(c); return c;
  };

  /* يقيّد مركز الجسم على خط في العالم (نقطة p0 واتجاه u)، ويقفل دورانه */
  World.prototype.line = function (B, p0, u) {
    var self = this, L = Math.hypot(u[0], u[1]), nx = -u[1] / L, ny = u[0] / L, ref = B.angle, kc, ka;
    var c = {
      prepare: function (dt) {
        var k = self.beta / dt;
        kc = k * ((B.x - p0[0]) * nx + (B.y - p0[1]) * ny);
        ka = k * (B.angle - ref);
      },
      solve: function () {
        if (B.invM > 0) {
          var lam = -((B.vx * nx + B.vy * ny) + kc) / B.invM;
          B.vx += B.invM * lam * nx; B.vy += B.invM * lam * ny;
        }
        if (B.invI > 0) B.w += B.invI * (-(B.w + ka) / B.invI);
      }
    };
    this.constraints.push(c); return c;
  };

  /* ترسان متعشقان: nA*wA + nB*wB = 0 (internal=true يجعل الاتجاه واحداً).
     eta: كفاءة التعشيق (0-1): الطرف المُدار يستلم eta من الدفعة والباقي يضيع حرارةً (c.lossPower بالواط).
     backlash: خلوص الأسنان بالمتر (طول قوس على الدائرة القياسية): منطقة ميتة لا تنتقل فيها الحركة؛
       الموضع النسبي theta يُحمَل بين الاستدعاءات عبر o.theta ويُقرأ بـ c.thetaNow(). */
  World.prototype.gear = function (A, B, rA, rB, o) {
    o = o || {};
    var self = this, nA = rA, nB = o.internal ? -rB : rB;
    var eta = (o.eta > 0 && o.eta < 1) ? o.eta : 1, h = o.backlash > 0 ? o.backlash / 2 : 0, th0 = o.theta || 0;
    var ref = nA * A.angle + nB * B.angle, meff, bias, accHi = 0, accLo = 0;
    var c = {
      impulse: 0, torqueA: 0, torqueB: 0, nA: nA, nB: nB, eta: eta, half: h, theta: th0, loss: 0, lossPower: 0,
      thetaNow: function () { return th0 + (nA * A.angle + nB * B.angle - ref); },
      prepare: function (dt) {
        var d = nA * nA * A.invI + nB * nB * B.invI;
        meff = d > 0 ? 1 / d : 0;
        c.theta = c.thetaNow();
        bias = h > 0 ? 0 : self.beta / dt * (c.theta - th0);
        c.impulse = 0; c.loss = 0; accHi = 0; accLo = 0; c.dt = dt;
      },
      solve: function () {
        if (h > 0) {                                   // قيدان أحاديا الجانب: v <= (h-θ)/dt و v >= (-h-θ)/dt
          var v = nA * A.w + nB * B.w, lam = -(v - (h - c.theta) / c.dt) * meff, nh = Math.min(0, accHi + lam);
          push(nh - accHi); accHi = nh;
          v = nA * A.w + nB * B.w; lam = -(v - (-h - c.theta) / c.dt) * meff;
          var nl = Math.max(0, accLo + lam);
          push(nl - accLo); accLo = nl;
        } else push(-(nA * A.w + nB * B.w + bias) * meff);
      }
    };
    function push(lam) {
      if (lam === 0) return;
      var pA = nA * lam * A.w, pB = nB * lam * B.w, sA = 1, sB = 1;
      if (eta < 1) {                                   // الطرف الذي يستلم القدرة هو المُدار: يأخذ eta فقط
        if (pA > pB) { sA = eta; c.loss += (1 - eta) * Math.max(0, pA); }
        else { sB = eta; c.loss += (1 - eta) * Math.max(0, pB); }
      }
      A.w += A.invI * nA * lam * sA; B.w += B.invI * nB * lam * sB;
      c.impulse += lam;
      c.torqueA = nA * c.impulse / c.dt; c.torqueB = nB * c.impulse * sB / c.dt;   // العزم المنقول (N·m)
      c.lossPower = c.loss / c.dt;
    }
    this.constraints.push(c); return c;
  };

  /* جريدة ترس: السرعة الخطية للجريدة على المحور u مرتبطة بدوران الترس: v + sign*r*w = 0 */
  World.prototype.rack = function (rack, pinion, r, u, sign) {
    var self = this, L = Math.hypot(u[0], u[1]), ux = u[0] / L, uy = u[1] / L, k = (sign || 1) * r;
    var ref = rack.x * ux + rack.y * uy + k * pinion.angle, meff, bias;
    var c = {
      impulse: 0, force: 0,
      prepare: function (dt) {
        var d = rack.invM + k * k * pinion.invI;
        meff = d > 0 ? 1 / d : 0;
        bias = self.beta / dt * (rack.x * ux + rack.y * uy + k * pinion.angle - ref);
        c.impulse = 0; c.dt = dt;
      },
      solve: function () {
        var lam = -((rack.vx * ux + rack.vy * uy) + k * pinion.w + bias) * meff;
        rack.vx += rack.invM * ux * lam; rack.vy += rack.invM * uy * lam;
        pinion.w += pinion.invI * k * lam;
        c.impulse += lam; c.force = c.impulse / c.dt;
      }
    };
    this.constraints.push(c); return c;
  };

  /* قابض/فرامل كولومب: يربط wA بـ wB حتى حد عزم maxTorque ثم ينزلق. B=null يعني فرامل على الأرض. */
  World.prototype.friction = function (A, B, maxTorque) {
    B = B || this.ground;
    var meff, acc = 0, lim;
    var c = {
      A: A, B: B, maxTorque: maxTorque, engaged: true, slipping: false, torque: 0,
      prepare: function (dt) {
        var d = A.invI + B.invI;
        meff = d > 0 ? 1 / d : 0;
        lim = c.engaged ? Math.max(0, c.maxTorque) * dt : 0;
        acc = 0; c.dt = dt;
      },
      solve: function () {
        if (!lim) return;
        var lam = -(A.w - B.w) * meff, old = acc;
        acc = clamp(old + lam, -lim, lim); lam = acc - old;
        A.w += A.invI * lam; B.w -= B.invI * lam;
        c.torque = acc / c.dt; c.slipping = Math.abs(acc) >= lim - 1e-12;
      }
    };
    this.constraints.push(c); return c;
  };

  /* اتجاه واحد (سقاطة/لسان سقاطة/قفل ذاتي): يسمح بالدوران فقط عندما dir*w >= 0.
     قيد أحادي الجانب بدفعة مجمّعة: لا يدفع الجسم أبداً في الاتجاه الممنوع، ويقرأ العزم المانع. */
  World.prototype.oneway = function (B, dir) {
    var d = dir < 0 ? -1 : 1, acc = 0;
    var c = {
      B: B, dir: d, engaged: false, torque: 0,
      prepare: function (dt) { acc = 0; c.dt = dt; },
      solve: function () {
        if (!(B.invI > 0)) return;
        var lam = -d * B.w / B.invI, old = acc;     // الدفعة (بإشارة الاتجاه المسموح) التي تلغي السرعة الممنوعة
        acc = Math.max(0, old + lam); lam = acc - old;
        B.w += B.invI * d * lam;
        c.torque = d * acc / c.dt; c.engaged = acc > 1e-12;
      }
    };
    this.constraints.push(c); return c;
  };

  World.prototype.step = function (dt) {
    var i, j, b, m, T0, k, cs = this.constraints;
    for (i = 0; i < this.bodies.length; i++) {
      b = this.bodies[i];
      if (b.invM > 0) b.vy += this.gravity * b.gravityScale * dt;
      // عزم المحرك والتخميد: صف ضمني داخل الحلّال (يتشارك الحل مع التروس والقيود)
      b._T0 = b.extTorque; b._k = b.damping; b._P = 0;
      for (j = 0; j < this.motors.length; j++) {
        m = this.motors[j];
        if (m.body !== b || !m.enabled) continue;
        b._T0 += m.stall * m.drive; b._k += m.stall / m.noLoad;
      }
    }
    for (i = 0; i < cs.length; i++) cs[i].prepare(dt);
    for (j = 0; j < this.iterations; j++) {
      for (i = 0; i < this.bodies.length; i++) {
        b = this.bodies[i];
        if (b.invI > 0 && (b._T0 !== 0 || b._k !== 0)) {
          var dP = -(b._P - dt * (b._T0 - b._k * b.w)) / (1 + dt * b._k * b.invI);
          b._P += dP; b.w += b.invI * dP;
        }
      }
      for (i = 0; i < cs.length; i++) cs[i].solve();
    }
    for (i = 0; i < this.bodies.length; i++) this.bodies[i].motorTorque = this.bodies[i]._P / dt;
    for (i = 0; i < this.bodies.length; i++) {
      b = this.bodies[i];
      b.x += b.vx * dt; b.y += b.vy * dt; b.angle += b.w * dt;
    }
    this.time += dt;
  };

  var api = { PX_PER_M: PX_PER_M, Body: Body, World: World, inertia: inertia };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.MechDyn = api;
})(this);
'''

MECH_DYN_BRIDGE_JS = r'''/* mech_dyn_bridge.js: يربط نواة mech_dynamics.js بمشهد المختبر الحالي (اختياري، يُفعَّل بزر "ديناميكا").
 * يُحمَّل بعد mech_fix.js. عند التفعيل يعيد حساب سرعات سلاسل الدوران (محرك ← تروس/بكرات/حدافة/أحزمة)
 * بعزم وقصور حقيقيين بدل نقل السرعة فقط: الحمل يبطّئ المحرك، الحدافة تخزّن طاقة، الفرامل تقاوم بعزم محدود.
 * يُترجم الآن: تروس، بكرات وأحزمة، حدافة، فرامل، مخروطي، دودي (مع قفل ذاتي)، جريدة، سقاطة/لسان سقاطة.
 * يبقى على النموذج القديم: جنيف فقط (السلسلة التي تحويه تُترك كاملة).
 * المجموعات الحرة (بلا محرك): كل سلسلة دوّارة تحمل طاقة حركية تبقى في النواة الديناميكية: تدور بقصورها الذاتي وتحتفظ بنسب التعشيق،
 *   ثم تتوقف باحتكاك المحامل (كولومب يتناسب مع الكتلة) وتخرج من المجموعة عند السكون؛ الفرامل تعمل عليها كذلك.
 * المواد: الخاصية mat (steel, cast_iron, aluminum, brass, bronze, copper, titanium, nylon) تحدد الكثافة، والسماكة النسبية thk.
 *   المعايرة: فولاذ بسماكة 1 يعطي نفس الكتلة السابقة (0.02 كغ لنصف قطر 30 بكسل)، والبقية نسبةً لكثافة الفولاذ 7850.
 * الكفاءة eta لكل قطعة (الافتراضي: ترس 0.98، مخروطي 0.97، حزام 0.95، دودي 0.45)؛ الحافة تأخذ الأصغر.
 *   الدودي يقفل ذاتياً فقط عندما eta <= 0.5 (شرط القفل الذاتي الفيزيائي).
 * خلوص الأسنان lash بالبكسل (الافتراضي 0.2): يُحمَل الموضع النسبي بين الإطارات فيظهر التأخر عند عكس الحركة.
 * الوحدات: 100 بكسل = 1 متر. خاصية المحرك stall (عزم الاستعصاء N·m، الافتراضي 0.1) تُعدَّل من لوحة الخصائص؛
 * في محرك DC هي القيمة عند 12V وتتناسب مع الجهد (مثل السرعة بلا حمل).
 * ويُكتب على كل قطعة مشاركة: torque (عزم المحرك أو الفرملة N·m) وdynOn.
 */
(function () {
  "use strict";
  if (typeof step !== "function" || !window.MechDyn) return;
  var MD = window.MechDyn, PXM = 100, ON = true, SUB = 2;   // مفعّلة افتراضياً؛ الزر يعيدها للنموذج القديم
  var SKIP = { geneva: 1 };   // جنيف يبقى على النموذج القديم (حركة متقطعة بالتماس)

  /* الكثافات kg/m3. الأسماء للواجهة (عربي/إنجليزي). */
  var MATS = {
    steel:      { rho: 7850, ar: "فولاذ",      en: "Steel" },
    cast_iron:  { rho: 7200, ar: "حديد زهر",   en: "Cast iron" },
    aluminum:   { rho: 2700, ar: "ألومنيوم",   en: "Aluminum" },
    brass:      { rho: 8500, ar: "نحاس أصفر",  en: "Brass" },
    bronze:     { rho: 8800, ar: "برونز",      en: "Bronze" },
    copper:     { rho: 8960, ar: "نحاس أحمر",  en: "Copper" },
    titanium:   { rho: 4500, ar: "تيتانيوم",   en: "Titanium" },
    nylon:      { rho: 1150, ar: "نايلون",     en: "Nylon" }
  };
  var RHO_REF = 7850, DEF_LASH = 0.2;
  /* مجموعات حرّة (بلا محرك): تستمر بالقصور الذاتي ثم تتوقف باحتكاك المحامل (كولومب) + تخميد لزج.
     عزم الاحتكاك يتناسب مع الكتلة (0.002 N·m لقرص كتلته 0.02 كغ)؛ وتحت W_EPS تُعدّ ساكنة. */
  var BEARING_TQ = 0.002, W_EPS = 0.005, V_EPS = 0.005;
  var ETA_DEF = { gear: 0.98, bevel: 0.97, belt: 0.95, worm: 0.45, coupling: 0.99 };
  /* المشغّلات: المحرك والتوربين، والمحرك الهيدروليكي حين يتدفق فيه سائل (سرعته بلا حمل هي ما فرضه تدفق الدورة) */
  function isDrv(b) { return isMotor(b) || (b.type === "hydraulic_motor" && b.flow > 0); }
  function driveRpm(b) { return b.type === "hydraulic_motor" ? (b.w || 0) * 60 / (2 * Math.PI) : motorRpm(b); }
  /* أحمال حقيقية على العمود: ضاغط (عزم يزداد مع الضغط، يقاوم البدء كالاحتكاك) ومروحة (سحب هوائي ~ w|w|) */
  var FAN_C = 1.4e-4, COMP_TQ0 = 0.01, COMP_TQK = 0.008;
  function loadOf(b) {
    if (b.type === "compressor") return { tq: COMP_TQ0 + COMP_TQK * Math.min(10, Math.max(0, b.pressure || 0)), drag: 0 };
    if (b.type === "fan") { var s3 = Math.pow(b.size / 30, 3); return { tq: 0, drag: FAN_C * s3 }; }
    return null;
  }
  function rho(b) { var m = MATS[b.mat]; return m ? m.rho : RHO_REF; }
  function thk(b) { return b.thk > 0 ? b.thk : 1; }
  function rad(b) { return b.size / PXM; }
  function massOf(b) { var s = b.size / 30, m = 0.02 * s * s * (rho(b) / RHO_REF) * thk(b); return b.type === "flywheel" ? m * 8 : (b.type === "ring_gear" ? m * 0.36 : m); }
  // الحلقة جوفاء (القطر الداخلي 0.8 R): كتلتها 0.36 من قرص كامل، وقصورها 0.5 m (R² + (0.8R)²)
  function inertiaOf(b) { var R = rad(b); return b.type === "ring_gear" ? 0.5 * massOf(b) * (R * R + 0.64 * R * R) : MD.inertia.disk(massOf(b), R); }
  var DEF_STALL = 0.1, DEF_STALL_HYD = 0.3, STALL_MIN = 0.01, STALL_MAX = 100;
  /* عزم الاستعصاء الفعلي: محرك DC يتناسب عزمه مع الجهد نسبةً إلى 12V */
  function stallOf(b) { return (b.stall > 0 ? b.stall : (b.type === "hydraulic_motor" ? DEF_STALL_HYD : DEF_STALL)) * (b.type === "dc_motor" ? (b.volt || 12) / 12 : 1); }
  function hasStall(b) { return b.type === "motor" || b.type === "dc_motor" || b.type === "hydraulic_motor"; }
  var DEF_TQ = 0.5, TQ_MIN = 0.01, TQ_MAX = 100;
  function brakeTq(b) { return b.tq > 0 ? b.tq : DEF_TQ; }

  function clutchBlocks(a, c) {
    var mx = (a.x + c.x) / 2, my = (a.y + c.y) / 2;
    for (var i = 0; i < bodies.length; i++) {
      var cl = bodies[i];
      if (cl.type === "clutch" && !cl.state && dist(cl.x, cl.y, mx, my) < cl.size + 12) return true;
    }
    return false;
  }

  /* مكوّنات متصلة (عناصر دوّارة + جريدة). كل حافة: {a, c, kind, nA, nB} حيث kind: gear | belt | bevel | worm | rack | coupling */
  function edgeEta(a, c, kind) {
    if (kind === "worm") {                       // كفاءة الزوج الدودي من الدودي وحده؛ eta العجلة (0.98 عند فتح خصائصها) لا ترفعه فيضيع القفل الذاتي
      var wm = a.type === "worm" ? a : c;
      return wm.eta > 0 ? wm.eta : ETA_DEF.worm;
    }
    var v = [a.eta, c.eta].filter(function (x) { return x > 0; });
    return v.length ? Math.min.apply(null, v) : ETA_DEF[kind];
  }
  function edgeLash(a, c, kind) {
    if (kind === "belt" || kind === "coupling") return 0;
    var l = Math.max(a.lash >= 0 ? a.lash : DEF_LASH, c.lash >= 0 ? c.lash : DEF_LASH);
    return l;
  }
  function mkEdge(a, c, kind, nA, nB, internal) {
    return { a: a, c: c, kind: kind, nA: nA, nB: nB, internal: internal, eta: edgeEta(a, c, kind), lash: edgeLash(a, c, kind) };
  }
  function edgeOf(a, c) {
    if ((a.type === "coupling" || c.type === "coupling") && a.type !== "worm" && c.type !== "worm")
      return mkEdge(a, c, "coupling", 1, 1, true);                                                  // وصلة: 1:1 بالاتجاه نفسه
    var w = a.type === "worm" ? a : (c.type === "worm" ? c : null);
    if (w && !(a.type === "worm" && c.type === "worm")) {
      var o = w === a ? c : a;
      if (isDrv(o)) return mkEdge(o, w, "gear", rad(o), rad(w), false);                               // محرك ← دودي
      var teeth = (typeof teethOf === "function") ? teethOf(o.size) : Math.max(6, Math.round(o.size / 3.3));
      return mkEdge(w, o, "worm", 1, teeth, false);                                                    // دودي ← ترس: 1 : عدد الأسنان
    }
    if (a.type === "ring_gear" || c.type === "ring_gear") return mkEdge(a, c, "gear", rad(a), rad(c), true);   // داخلي: الاتجاه نفسه
    if (a.type === "bevel" && c.type === "bevel") return mkEdge(a, c, "bevel", rad(a), rad(c), true);
    return mkEdge(a, c, "gear", rad(a), rad(c), false);
  }

  function components() {
    var rots = [], racks = [], i, j, a, c, edges = [], tainted = {};
    for (i = 0; i < bodies.length; i++) { if (isRot(bodies[i])) rots.push(bodies[i]); else if (bodies[i].type === "rack") racks.push(bodies[i]); }
    var mark = function (b) { tainted[b.id] = true; };
    for (i = 0; i < rots.length; i++) {
      a = rots[i];
      if (SKIP[a.type]) mark(a);
      for (j = i + 1; j < rots.length; j++) {
        c = rots[j];
        if (!meshing(a, c) || clutchBlocks(a, c)) continue;
        if (SKIP[a.type] || SKIP[c.type]) { mark(a); mark(c); continue; }
        edges.push(edgeOf(a, c));
      }
    }
    for (i = 0; i < bodies.length; i++) {
      var bt = bodies[i];
      if (isBelt(bt) && bt.at && bt.bt) {
        a = findBody(bt.at.id); c = findBody(bt.bt.id);
        if (a && c && a !== c && isRot(a) && isRot(c) && !clutchBlocks(a, c) && !SKIP[a.type] && !SKIP[c.type])
          edges.push(mkEdge(a, c, "belt", rad(a), rad(c), true));
      }
    }
    for (i = 0; i < racks.length; i++) for (j = 0; j < rots.length; j++) {
      if (rackMesh(rots[j], racks[i]) && !SKIP[rots[j].type]) edges.push({ a: rots[j], c: racks[i], kind: "rack", nA: rad(rots[j]), nB: 0, internal: false, eta: 1, lash: 0 });
    }
    var nodes = rots.concat(racks), parent = {};
    nodes.forEach(function (b) { parent[b.id] = b.id; });
    var root = function (id) { while (parent[id] !== id) id = parent[id]; return id; };
    edges.forEach(function (e) { var ra = root(e.a.id), rb = root(e.c.id); if (ra !== rb) parent[ra] = rb; });
    var groups = {};
    nodes.forEach(function (b) { var r = root(b.id); (groups[r] = groups[r] || { bodies: [], edges: [] }).bodies.push(b); });
    edges.forEach(function (e) { groups[root(e.a.id)].edges.push(e); });
    return Object.keys(groups).map(function (k) { return groups[k]; }).filter(function (g) {
      var hasMotor = false, bad = false, energy = false;
      g.bodies.forEach(function (b) {
        if (isDrv(b)) hasMotor = true;
        if (tainted[b.id]) bad = true;
        if (b.type === "rack") { if (Math.abs((b._dvx !== undefined ? b._dvx : (b.vx || 0)) / PXM) > V_EPS) energy = true; }
        else if (Math.abs(b._dw !== undefined ? b._dw : (b.w || 0)) > W_EPS) energy = true;
      });
      g.free = !hasMotor;                      // بلا محرك: تدور بما تحمله من طاقة حركية فقط
      return !bad && (hasMotor || energy);
    });
  }

  function rackMass(b) { return 0.05 * Math.max(b.len || 100, 60) / 100 * (rho(b) / RHO_REF) * thk(b); }
  function isDrag(b) { return typeof isDragging === "function" && isDragging(b, "main"); }

  /* اتجاه كل عنصر نسبةً لدفع المحرك (+1/-1) بالانتشار عبر الحواف؛ يلزم لقفل الدودي الذاتي */
  function driveSigns(g) {
    var sg = {}, q = [];
    g.bodies.forEach(function (b) {
      if (!isDrv(b)) return;
      var nl = driveRpm(b);
      if (Math.abs(nl) > 1e-6) { sg[b.id] = nl < 0 ? -1 : 1; q.push(b); }
    });
    while (q.length) {
      var x = q.shift();
      g.edges.forEach(function (e) {
        if (e.kind === "rack") return;
        var y = e.a === x ? e.c : (e.c === x ? e.a : null);
        if (y && sg[y.id] === undefined) { sg[y.id] = e.internal ? sg[x.id] : -sg[x.id]; q.push(y); }
      });
    }
    return sg;
  }

  function simulate(g, dt) {
    var w = new MD.World({ gravity: 0 }), map = {}, i, j, loads = [];
    g.bodies.forEach(function (b) {
      var d;
      if (b.type === "rack") {
        // الخطوة الأصلية تقدّمت بـ vx*dt مسبقاً: نبدأ من الموضع قبلها ونترك الحل الديناميكي يقدّمه
        d = w.body({ m: rackMass(b), I: 0, x: (b.x - (b.vx || 0) * dt) / PXM, y: 0, static: isDrag(b),
                     vx: (b._dvx !== undefined ? b._dvx : (b.vx || 0)) / PXM });
        w.line(d, [0, 0], [1, 0]);
      } else {
        d = w.body({ m: massOf(b), I: inertiaOf(b), w: b._dw !== undefined ? b._dw : b.w || 0, damping: 0.0004 });
      }
      d._src = b; map[b.id] = d;
      if (g.free && b.type !== "rack") w.friction(d, null, BEARING_TQ * massOf(b) / 0.02);
      var ld = b.type === "rack" ? null : loadOf(b);
      if (ld && ld.tq > 0) loads.push({ b: b, f: w.friction(d, null, ld.tq) });
      if (ld && ld.drag > 0) d.damping += ld.drag * Math.abs(d.w);
      if (isDrv(b)) {
        var noLoad = driveRpm(b) * 2 * Math.PI / 60;
        var stall = stallOf(b);
        if (Math.abs(noLoad) > 1e-6) w.motor(d, { stall: stall, noLoad: Math.abs(noLoad), drive: noLoad < 0 ? -1 : 1 });
      }
    });
    var sg = driveSigns(g), locks = [], gears = [];
    g.edges.forEach(function (e) {
      var A = map[e.a.id], C = map[e.c.id];
      if (e.kind === "rack") { locks.push({ rack: w.rack(C, A, e.nA, [1, 0], 1) }); return; }
      var key = e.a.id + "|" + e.c.id;
      var gc = w.gear(A, C, e.nA, e.nB, { internal: e.internal, eta: e.eta, backlash: e.lash / PXM, theta: LASH[key] || 0 });
      gears.push({ key: key, c: gc, e: e });
      if (e.kind === "worm" && e.eta <= 0.5) {       // قفل ذاتي (eta <= 50%): الحمل على الترس لا يعكس حركة الدودي
        var s = sg[e.a.id];
        if (s) w.oneway(A, s); else w.friction(A, null, 50);
      }
    });
    g.bodies.forEach(function (b) {                  // سقاطة ولسان سقاطة: دوران في اتجاه واحد
      if (b.type === "rack") return;
      var dirn = 0;
      if (b.type === "ratchet") dirn = b.ori >= 0.5 ? -1 : 1;
      bodies.forEach(function (p) {
        if (p.type === "pawl" && dist(p.x, p.y, b.x, b.y) < p.size + b.size + 22) dirn = p.ori >= 0.5 ? -1 : 1;
      });
      if (dirn) w.oneway(map[b.id], dirn);
    });
    var brakes = [];
    bodies.forEach(function (br) {
      if (br.type !== "brake" || br.state) return;
      g.bodies.forEach(function (t) {
        if (t.type === "rack") return;
        if (dist(br.x, br.y, t.x, t.y) < br.size + t.size + 18)
          brakes.push({ br: br, t: t, f: w.friction(map[t.id], null, brakeTq(br)) });
      });
    });
    var h = dt / SUB;
    for (i = 0; i < SUB; i++) w.step(h);
    var pin = 0, loss = 0;
    gears.forEach(function (x) {
      loss += x.c.lossPower; if (window.mechStrengthHook) window.mechStrengthHook(x.e, x.c);
      if (x.c.half > 0) LASH[x.key] = clamp(x.c.thetaNow(), -x.c.half, x.c.half);
    });
    g.bodies.forEach(function (b) {
      var d = map[b.id];
      if (g.free) { if (b.type === "rack") { if (Math.abs(d.vx) < V_EPS) d.vx = 0; } else if (Math.abs(d.w) < W_EPS) d.w = 0; }
      if (isDrv(b)) pin += Math.max(0, d.motorTorque * d.w);
      b.massKg = massOf(b); b.inertiaKgM2 = b.type === "rack" ? 0 : inertiaOf(b);
      if (b.type === "rack") {
        var hw = Math.min(b.len / 2, W / 2), nx = d.x * PXM;
        b.x = clamp(nx, hw, W - hw);
        b.vx = (nx !== b.x) ? 0 : d.vx * PXM; b._dvx = b.vx; b.vy = 0; b.dynOn = true;
        return;
      }
      var old = b.w || 0;
      b.angle += d.angle - old * dt;             // الأصلية أضافت old*dt؛ نستبدلها بالزاوية التي كاملها الحلّال فعلاً (أدق عند التغيّر داخل الإطار)
      b.w = d.w; b._dw = d.w; b.dynOn = true;
      b.torque = isDrv(b) ? d.motorTorque : 0;
      if (b.type === "flywheel") b.fw = d.w;
    });
    brakes.forEach(function (x) { x.br.torque = x.f.torque; x.br.dynOn = true; });
    loads.forEach(function (x) { x.b.loadTorque = Math.abs(x.f.torque); });
    STATS.push({ motorW: pin, lossW: loss, efficiency: pin > 1e-9 ? Math.max(0, 1 - loss / pin) : null });
  }
  var LASH = {}, STATS = [];

  var _prev = step, COV = { dynamic: 0, legacy: 0, visual: 0, total: 0 }, covKey = "";
  function isVisual(b) { return !!(window.WS_ICONS && window.WS_ICONS[b.type]); }
  function paintBtn() {
    var bt = document.getElementById("zx-dyn") || btn;
    if (!bt) return;
    bt.style.opacity = ON ? "1" : "0.6";
    bt.textContent = (ON ? "🧪 ديناميكا: تشغيل" : "🧪 ديناميكا: إيقاف") + (ON && COV.total ? " · " + COV.dynamic + "/" + COV.total : "");
  }
  /* يوسم كل قطعة بالنموذج الذي حرّكها فعلاً في هذه الخطوة، وينظّف حالة من غادرت المجموعة الديناميكية
     (وإلا بقيت _dw و dynOn قديمتين فتعود القطعة لاحقاً بسرعتها السابقة بدل سرعتها الحالية) */
  function tagModels(live) {
    var d = 0, l = 0, v = 0, i, b;
    for (i = 0; i < bodies.length; i++) {
      b = bodies[i];
      if (live[b.id] || (b.type === "brake" && b.dynOn)) { b.model = "dynamic"; d++; continue; }
      b._dw = undefined; b._dvx = undefined; b.dynOn = false;
      if (isVisual(b)) { b.model = "visual"; v++; } else { b.model = "legacy"; l++; }
    }
    COV = { dynamic: d, legacy: l, visual: v, total: d + l + v };
    var k = d + "/" + COV.total;
    if (k !== covKey) { covKey = k; paintBtn(); }
  }
  step = function (dt) {
    _prev(dt);
    if (!ON) return;
    var gs = components(), live = {}, i, j;
    STATS = [];
    for (i = 0; i < bodies.length; i++) if (bodies[i].type === "brake") { bodies[i].dynOn = false; bodies[i].torque = 0; }
    for (i = 0; i < gs.length; i++) {
      simulate(gs[i], dt);
      for (j = 0; j < gs[i].bodies.length; j++) live[gs[i].bodies[j].id] = true;
    }
    tagModels(live);
    sample(dt);
  };

  function clearFlags() { bodies.forEach(function (b) { b._dw = undefined; b._dvx = undefined; b.dynOn = false; b.model = undefined; }); LASH = {}; STATS = []; if (typeof HIST !== 'undefined') HIST.length = 0; if (typeof LOG !== 'undefined') LOG.length = 0; }

  window.mechDyn = {
    get enabled() { return ON; },
    set: function (v) { ON = !!v; clearFlags(); COV = { dynamic: 0, legacy: 0, visual: 0, total: 0 }; covKey = ""; paintBtn(); },
    coverage: function () { return { dynamic: COV.dynamic, legacy: COV.legacy, visual: COV.visual, total: COV.total }; },
    components: components, version: 5,
    materials: MATS, mass: massOf, inertia: inertiaOf,
    stats: function () { return STATS.slice(); }
  };

  var btn = document.createElement("button");
  btn.type = "button"; btn.id = "zx-dyn"; btn.textContent = "🧪 ديناميكا: تشغيل";
  btn.style.cssText = "position:fixed;left:10px;bottom:116px;z-index:40;background:#7c3aed;color:#fff;border:1px solid #a78bfa;border-radius:20px;padding:10px 14px;opacity:1";
  btn.onclick = function () { window.mechDyn.set(!ON); };
  document.body.appendChild(btn);

  /* ---------- لوحة الخصائص: المادة والسماكة والكفاءة والخلوص + الحفظ في JSON ---------- */
  function L(ar, en) { return document.documentElement && document.documentElement.lang === "en" ? en : ar; }
  function hasPhys(b) { return isRot(b) || b.type === "rack"; }
  function kindEta(b) { return b.type === "worm" ? ETA_DEF.worm : (b.type === "bevel" ? ETA_DEF.bevel : (b.type === "coupling" ? ETA_DEF.coupling : ETA_DEF.gear)); }
  if (typeof fieldsFor === "function") {
    var _ff = fieldsFor;
    fieldsFor = function (b) {
      var f = _ff(b);
      if (b.type === "brake") {
        if (b.tq === undefined) b.tq = DEF_TQ;
        if (!f.some(function (x) { return x.k === "tq"; }))
          f.push({ k: "tq", l: L("عزم الفرملة (N·m)", "Brake torque (N·m)"), min: TQ_MIN, max: TQ_MAX, step: 0.01 });
        return f;
      }
      if (!hasPhys(b)) return f;
      if (hasStall(b)) {
        if (b.stall === undefined) b.stall = DEF_STALL;
        var extra = { k: "stall", l: b.type === "dc_motor" ? L("عزم الاستعصاء عند 12V (N·m)", "Stall torque at 12V (N·m)") : L("عزم الاستعصاء (N·m)", "Stall torque (N·m)"),
                      min: STALL_MIN, max: STALL_MAX, step: 0.01 };
        var at = -1;
        f = f.map(function (x, i) {
          if (x.k !== "rpm") return x;
          at = i;
          return { k: x.k, min: x.min, max: x.max, step: x.step,
                   l: b.type === "dc_motor" ? L("السرعة بلا حمل عند 12V (rpm)", "No-load speed at 12V (rpm)") : L("السرعة بلا حمل (rpm)", "No-load speed (rpm)") };
        });
        f.splice(at < 0 ? f.length : at + 1, 0, extra);
      }
      function add(k, l, min, max, step) { if (!f.some(function (x) { return x.k === k; })) f.push({ k: k, l: l, min: min, max: max, step: step }); }
      if (b.thk === undefined) b.thk = 1;
      add("thk", L("السماكة النسبية (1 = قياسية)", "Relative thickness (1 = standard)"), 0.2, 5, 0.1);
      if (isRot(b)) {
        if (b.eta === undefined) b.eta = kindEta(b);
        if (b.lash === undefined) b.lash = DEF_LASH;
        add("eta", L("كفاءة التعشيق (0.3 - 1)", "Mesh efficiency (0.3 - 1)"), 0.3, 1, 0.01);
        if (b.type !== "coupling") add("lash", L("خلوص الأسنان (بكسل)", "Backlash (px)"), 0, 5, 0.1);   // الوصلة بلا أسنان
      }
      return f;
    };
  }
  if (typeof showProps === "function") {
    var _sp = showProps;
    showProps = function (b) {
      _sp(b);
      if (typeof pFields === "undefined" || !pFields) return;
      var mdl = b.model || (isVisual(b) ? "visual" : "legacy"), mi = document.createElement("div");
      mi.textContent = L("النموذج: ", "Model: ") + (mdl === "dynamic" ? L("ديناميكي حقيقي (عزم وقصور)", "Real dynamics (torque and inertia)")
        : (mdl === "visual" ? L("شكلي فقط (بلا فيزياء)", "Visual only (no physics)") : L("حركي مبسّط (النموذج القديم)", "Simplified kinematic (legacy model)")));
      mi.style.cssText = "font-size:11px;opacity:.8;margin:4px 0";
      pFields.appendChild(mi);
      if (!hasPhys(b)) return;
      var lab = document.createElement("label"), sel2 = document.createElement("select"), info = document.createElement("div");
      lab.appendChild(document.createTextNode(L("المادة", "Material")));
      Object.keys(MATS).forEach(function (k) {
        var o = document.createElement("option"); o.value = k; o.textContent = MATS[k][L("ar", "en")];
        if ((b.mat || "steel") === k) o.selected = true; sel2.appendChild(o);
      });
      function paint() {
        info.textContent = L("الكتلة ", "Mass ") + (b.type === "rack" ? rackMass(b) : massOf(b)).toFixed(3) + " kg" +
          (b.type === "rack" ? "" : L(" · القصور ", " · Inertia ") + inertiaOf(b).toExponential(2) + " kg·m²");
      }
      sel2.addEventListener("change", function () { b.mat = sel2.value; paint(); });
      lab.appendChild(sel2); pFields.appendChild(lab); pFields.appendChild(info); paint();
    };
  }
  if (typeof HINTS !== "undefined") {
    HINTS.motor = "محرك: يدير ما يتعشق به. مع تشغيل الديناميكا يتباطأ تحت الحمل ويتوقف إذا بلغ الحمل عزم الاستعصاء.";
    HINTS.dc_motor = "محرك DC: السرعة بلا حمل وعزم الاستعصاء يتناسبان مع الجهد (القيم المدخلة عند 12V). عزم الاستعصاء يعمل مع تشغيل الديناميكا.";
    HINTS.gear = "ترس: قرّبه من ترس أو محرك حتى يتعشقا؛ يدور بالاتجاه المعاكس وبنسبة نصفي القطر.";
    HINTS.pulley = "بكرة: اربطها بحزام مع بكرة أو محرك لتدور بالاتجاه نفسه وبنسبة نصفي القطر.";
    HINTS.rack = "جريدة مسننة: ضع ترساً فوقها ملامساً لها ليتحول الدوران إلى حركة خطية.";
    HINTS.brake = "فرامل: ضعها ملاصقة لعنصر دوّار ثم فعّلها من زر الخصائص. مع تشغيل الديناميكا تقاوم الدوران بما لا يتجاوز عزم الفرملة.";
  }
  var PHYS_NUM = ["thk", "eta", "lash"];
  if (typeof serialize === "function") {
    var _ser = serialize;
    serialize = function () {
      var s = _ser();
      s.bodies.forEach(function (o, i) {
        var b = bodies[i]; if (!b) return;
        if (MATS[b.mat]) o.mat = b.mat;
        PHYS_NUM.forEach(function (k) { if (typeof b[k] === "number" && isFinite(b[k])) o[k] = +b[k].toFixed(4); });
        if (hasStall(b) && b.stall > 0) o.stall = +b.stall.toFixed(4);
        if (b.type === "brake" && b.tq > 0) o.tq = +b.tq.toFixed(4);
      });
      return s;
    };
  }
  if (typeof loadScene === "function") {
    var _load = loadScene;
    loadScene = function (s) {
      var ok = _load(s);
      LASH = {};
      if (ok && s && s.bodies && s.bodies.length === bodies.length) {
        bodies.forEach(function (b, i) {
          var it = s.bodies[i]; if (!it) return;
          if (MATS[it.mat]) b.mat = it.mat;
          PHYS_NUM.forEach(function (k) { var v = parseFloat(it[k]); if (isFinite(v)) b[k] = v; });
          var st = parseFloat(it.stall);
          if (hasStall(b) && st > 0) b.stall = clamp(st, STALL_MIN, STALL_MAX);
          var tq = parseFloat(it.tq);
          if (b.type === "brake" && tq > 0) b.tq = clamp(tq, TQ_MIN, TQ_MAX);
        });
      }
      return ok;
    };
  }

  /* ---------- راسم إشارة حي: سرعة القطعة المحددة وعزم المحرك في مجموعتها (آخر 6 ثوانٍ) ---------- */
  var HIST = [], TSPAN = 6, LOG = [], LSPAN = 60, tNow = 0, lastKey = "", cvs = null, cx = null, csvBtn = null;
  function target() {
    var s = (typeof sel !== "undefined") ? sel : null;
    if (s && s.dynOn && isRot(s)) return s;   // الفرامل وغيرها لا تدور: نعرض المحرك
    for (var i = 0; i < bodies.length; i++) if (bodies[i].dynOn && isDrv(bodies[i])) return bodies[i];
    return null;
  }
  function motorOf(t) {
    if (isDrv(t)) return t;
    var gs = components();
    for (var i = 0; i < gs.length; i++) if (gs[i].bodies.indexOf(t) >= 0) for (var j = 0; j < gs[i].bodies.length; j++) if (isDrv(gs[i].bodies[j])) return gs[i].bodies[j];
    return null;
  }
  function sample(dt) {
    tNow += dt;
    var t = target();
    if (!t) { HIST.length = 0; LOG.length = 0; return; }
    var m = motorOf(t), key = t.id + "|" + (m ? m.id : "");
    if (key !== lastKey) { HIST.length = 0; LOG.length = 0; lastKey = key; }   // لا نخلط إشارات قطعتين
    var T = m ? (m.torque || 0) : 0, lim = 0, P = 0;
    if (m) { lim = (driveRpm(m) < 0 ? -1 : 1) * stallOf(m); P = T * (m.w || 0); }
    var p = { t: tNow, w: t.w || 0, T: T, lim: lim, P: P, id: t.id, motor: m ? m.id : "" };
    HIST.push(p); LOG.push(p);
    while (HIST.length && HIST[0].t < tNow - TSPAN) HIST.shift();
    while (LOG.length && LOG[0].t < tNow - LSPAN) LOG.shift();
  }
  function toCSV() {
    var t0 = LOG.length ? LOG[0].t : 0;
    return "time_s,part_id,omega_rad_s,motor_id,motor_torque_Nm,stall_torque_Nm,motor_power_W\n" + LOG.map(function (p) {
      return [(p.t - t0).toFixed(4), p.id, p.w.toFixed(5), p.motor, p.T.toFixed(6), Math.abs(p.lim).toFixed(4), p.P.toFixed(6)].join(",");
    }).join("\n") + "\n";
  }
  function saveCSV() {
    if (!LOG.length) return;
    var text = toCSV(), name = "mech_signals_" + Date.now() + ".csv";
    if (window.Android && window.Android.saveText) { window.Android.saveText(text, name, "text/csv"); return; }
    var a = document.createElement("a"), url = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
    a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }
  function trace(key, color, lo, hi, x0, y0, w, h) {
    cx.strokeStyle = color; cx.lineWidth = 1.5; cx.beginPath();
    var started = false;
    HIST.forEach(function (p) {
      var x = x0 + (p.t - (tNow - TSPAN)) / TSPAN * w, y = y0 + h - (p[key] - lo) / ((hi - lo) || 1) * h;
      if (!started) { cx.moveTo(x, y); started = true; } else cx.lineTo(x, y);
    });
    cx.stroke();
  }
  function range(key, also) {
    var lo = 0, hi = 0.001;
    HIST.forEach(function (p) {
      lo = Math.min(lo, p[key]); hi = Math.max(hi, p[key]);
      if (also) { lo = Math.min(lo, p[also]); hi = Math.max(hi, p[also]); }
    });
    var pad = (hi - lo) * 0.1; return [lo - pad, hi + pad];
  }
  /* عند فتح لوحة الخصائص يرتفع الرسم فوقها حتى لا يغطي حقولها */
  function place() {
    var pr = document.getElementById("props"), bottom = 68;
    if (pr && pr.getBoundingClientRect) {
      var r = pr.getBoundingClientRect();
      if (r.height > 0) bottom = Math.max(68, Math.min(window.innerHeight - r.top + 6, window.innerHeight - 194));
    }
    togBtn.style.setProperty("bottom", bottom + "px", "important");
    var up = bottom + 36;   // الرسم والزر CSV فوق زر الإظهار/الإخفاء
    cvs.style.setProperty("bottom", up + "px", "important");
    csvBtn.style.bottom = (up + 172) + "px";
  }
  function drawScope() {
    requestAnimationFrame(drawScope);
    if (!cvs) return;
    var avail = ON && HIST.length > 1, show = avail && scopeOpen;
    togBtn.style.display = avail ? "block" : "none";
    cvs.style.display = show ? "block" : "none";
    csvBtn.style.display = show ? "block" : "none";
    if (avail) place();
    if (!show) return;
    var Wc = cvs.width, Hc = cvs.height, t = target();
    cx.clearRect(0, 0, Wc, Hc);
    cx.fillStyle = "rgba(15,23,42,.92)"; cx.fillRect(0, 0, Wc, Hc);
    var rw = range("w"), rt = range("T", "lim"), x0 = 8, w = Wc - 16, h = (Hc - 40) / 2;
    cx.font = "11px system-ui"; cx.textAlign = "left";
    cx.fillStyle = "#38bdf8"; cx.fillText("ω (rad/s): " + (t ? t.w.toFixed(2) : "-") + "  [" + rw[0].toFixed(1) + " … " + rw[1].toFixed(1) + "]", x0, 13);
    trace("w", "#38bdf8", rw[0], rw[1], x0, 18, w, h);
    var last = HIST[HIST.length - 1], lim = Math.abs(last.lim);
    cx.fillStyle = "#fbbf24";
    cx.fillText("τ (N·m): " + last.T.toFixed(3) + (lim ? " / " + lim.toFixed(2) + "  " + L("\u2068الحمل\u2069 ", "load ") + Math.round(Math.abs(last.T) / lim * 100) + "%" : ""), x0, 24 + h + 12);
    trace("T", "#fbbf24", rt[0], rt[1], x0, 24 + h + 16, w, h);
    if (lim) { cx.setLineDash([4, 3]); trace("lim", "#f87171", rt[0], rt[1], x0, 24 + h + 16, w, h); cx.setLineDash([]); }   // حد الاستعصاء
    cx.strokeStyle = "#334155"; cx.strokeRect(x0, 18, w, h); cx.strokeRect(x0, 24 + h + 16, w, h);
    var st = STATS.filter(function (z) { return z.efficiency !== null; })[0];
    if (st) { cx.fillStyle = "#a7f3d0"; cx.fillText("η " + (st.efficiency * 100).toFixed(1) + "%   P " + st.motorW.toFixed(2) + " W   " + L("\u2068ضياع\u2069 ", "loss ") + st.lossW.toFixed(3) + " W", x0, Hc - 6); }
  }
  var scopeOpen = true, togBtn = document.createElement("button");
  try { scopeOpen = localStorage.getItem("zxScopeOpen") !== "0"; } catch (e) {}
  togBtn.type = "button"; togBtn.id = "zx-scope-toggle";
  togBtn.style.cssText = "position:fixed;right:8px;bottom:68px;z-index:42;background:#1e293b;color:#e2e8f0;border:1px solid #475569;border-radius:16px;padding:6px 12px;font-size:12px;min-height:0;display:none";
  function togLabel() { togBtn.textContent = scopeOpen ? L("📈 إخفاء الرسوم ▼", "📈 Hide graphs ▼") : L("📈 إظهار الرسوم ▲", "📈 Show graphs ▲"); }
  togBtn.onclick = function () { scopeOpen = !scopeOpen; try { localStorage.setItem("zxScopeOpen", scopeOpen ? "1" : "0"); } catch (e) {} togLabel(); };
  togLabel(); document.body.appendChild(togBtn);
  cvs = document.createElement("canvas"); cvs.width = 260; cvs.height = 190; cvs.id = "zx-scope";
  cvs.style.cssText = "position:fixed!important;right:8px!important;bottom:68px!important;top:auto!important;left:auto!important;width:260px;height:190px;max-width:none;max-height:none;z-index:40;border:1px solid #475569;border-radius:10px;display:none;pointer-events:none";
  document.body.appendChild(cvs); cx = cvs.getContext("2d"); cx.direction = "ltr"; requestAnimationFrame(drawScope);
  csvBtn = document.createElement("button");
  csvBtn.type = "button"; csvBtn.id = "zx-csv"; csvBtn.textContent = "⬇ CSV"; csvBtn.title = "تصدير آخر 60 ثانية";
  csvBtn.style.cssText = "position:fixed;right:12px;bottom:240px;z-index:41;background:#0f766e;color:#fff;border:1px solid #2dd4bf;border-radius:8px;padding:0 8px;font-size:11px;line-height:16px;min-height:0;display:none";
  csvBtn.onclick = saveCSV;
  document.body.appendChild(csvBtn);
  window.mechDyn.csv = toCSV;
  window.mechDyn.history = function () { return HIST; };
})();
'''

DYN_TEST_JS = r'''// تشغيل: node test_mech_dynamics.js
const assert = require('assert');
const { World, inertia } = require('../mech_dynamics.js');
const DT = 1 / 240;
function run(w, T, cb) { const n = Math.round(T / DT); for (let i = 0; i < n; i++) { w.step(DT); if (cb) cb(i); } }
function near(a, b, tol, label) { console.log('  ', label, a.toFixed(5), 'expected', b.toFixed(5)); assert(Math.abs(a - b) <= tol, label + ' off: ' + a + ' vs ' + b); }

// 1) بندول فيزيائي (قضيب بمفصل): الدور والطاقة
{
  console.log('1) pendulum');
  const L = 1, m = 1, g = 9.81;
  const mk = (phi0) => {
    const w = new World({ gravity: g }), s = Math.sin(phi0), c = Math.cos(phi0);
    const r = w.body({ x: -L / 2 * s, y: L / 2 * c, angle: phi0, m, I: inertia.rod(m, L) });
    w.revolute(null, [0, 0], r, [0, -L / 2]);
    return { w, r };
  };
  // الدور عند سعة صغيرة: T = 2π√(2L/3g)
  let { w, r } = mk(0.05), prev = r.angle, downs = [];
  run(w, 6, () => { if (prev > 0 && r.angle <= 0) downs.push(w.time - DT * r.angle / (r.angle - prev) * -1); prev = r.angle; });
  near(downs[1] - downs[0], 2 * Math.PI * Math.sqrt(2 * L / (3 * g)), 0.02, 'period');
  // الطاقة عند سعة كبيرة
  ({ w, r } = mk(1.0));
  const E = () => r.kinetic() - m * g * r.y;
  const E0 = E(); let maxd = 0;
  run(w, 5, () => { maxd = Math.max(maxd, Math.abs(E() - E0)); });
  console.log('   max energy drift', maxd.toFixed(5), 'of', (m * g * L).toFixed(2));
  assert(maxd < 0.02 * m * g * L);
}

// 2) محرك حر: ثابت زمني τ = I·ω0/Ts
{
  console.log('2) motor spin-up');
  const w = new World({ gravity: 0 });
  const b = w.body({ m: 1, I: 0.01 });
  w.revolute(null, [0, 0], b, [0, 0]);
  w.motor(b, { stall: 0.5, noLoad: 100 });
  run(w, 2, null);
  near(b.w, 100 * (1 - Math.exp(-1)), 1.2, 'w at t=tau');
  run(w, 10, null);
  near(b.w, 100, 0.5, 'w steady (no load)');
}

// 3) تروس: نقل العزم لا السرعة فقط (تحميل لزج على الخرج)
{
  console.log('3) gear torque transmission');
  const w = new World({ gravity: 0 }), stall = 0.1, wno = 100, cB = 0.05, rA = 0.02, rB = 0.06;
  const A = w.body({ m: 1, I: 0.002 }), B = w.body({ m: 1, I: 0.01, damping: cB });
  w.revolute(null, [0, 0], A, [0, 0]); w.revolute(null, [rA + rB, 0], B, [0, 0]);
  B.x = rA + rB;
  w.motor(A, { stall, noLoad: wno });
  const g = w.gear(A, B, rA, rB);
  run(w, 3, null);
  const wA = 9 * stall / (cB + 9 * stall / wno);
  near(Math.abs(A.w), wA, wA * 0.01, '|wA|');
  near(Math.abs(B.w), wA / 3, wA / 3 * 0.01, '|wB|');
  const tauM = stall * (1 - wA / wno);
  near(Math.abs(g.torqueB), 3 * tauM, 3 * tauM * 0.03, 'torque on B = 3 x motor');
  assert(A.w * B.w < 0, 'external gears must counter-rotate');
}

// 4) استعصاء المحرك: العزم المنعكس مقابل فرامل بحد معين
{
  console.log('4) stall vs brake');
  const build = (Tmax) => {
    const w = new World({ gravity: 0 }), rA = 0.02, rB = 0.06;
    const A = w.body({ m: 1, I: 0.002 }), B = w.body({ m: 1, I: 0.01 });
    w.revolute(null, [0, 0], A, [0, 0]); w.revolute(null, [rA + rB, 0], B, [0, 0]); B.x = rA + rB;
    w.motor(A, { stall: 0.1, noLoad: 100 });
    w.gear(A, B, rA, rB); w.friction(B, null, Tmax);
    return { w, B };
  };
  let s = build(0.4); run(s.w, 2, null);
  console.log('   reflected 0.30 < brake 0.40 -> wB', s.B.w.toFixed(5)); assert(Math.abs(s.B.w) < 0.02);
  s = build(0.2); run(s.w, 2, null);
  console.log('   reflected 0.30 > brake 0.20 -> wB', s.B.w.toFixed(3)); assert(Math.abs(s.B.w) > 0.5);
}

// 5) قابض منزلق: B يتسارع بـ Tmax/I
{
  console.log('5) slipping clutch');
  const w = new World({ gravity: 0 });
  const A = w.body({ m: 1, I: 0.01 }), B = w.body({ m: 1, I: 1 });
  w.revolute(null, [0, 0], A, [0, 0]); w.revolute(null, [0.3, 0], B, [0, 0]); B.x = 0.3;
  w.motor(A, { stall: 5, noLoad: 50 });
  const cl = w.friction(A, B, 0.2);
  run(w, 1, null);
  near(B.w, 0.2, 0.2 * 0.03, 'wB at t=1 (0.2 rad/s^2)');
  assert(cl.slipping);
  cl.engaged = false; const wb = B.w; run(w, 1, null);
  near(B.w, wb, 1e-6, 'disengaged: B coasts');
}

// 6) مرفق-منزلق: توافق مع المعادلة الحركية وثبات طول الذراع
{
  console.log('6) crank-slider');
  const w = new World({ gravity: 0 }), r = 0.05, L = 0.15;
  const crank = w.body({ m: 1, I: inertia.disk(1, r) });
  const rod = w.body({ x: r + L / 2, m: 0.5, I: inertia.rod(0.5, L) });
  const sl = w.body({ x: r + L, m: 0.5, I: 1e-3 });
  w.revolute(null, [0, 0], crank, [0, 0]);
  w.revolute(crank, [r, 0], rod, [-L / 2, 0]);
  w.revolute(rod, [L / 2, 0], sl, [0, 0]);
  w.line(sl, [0, 0], [1, 0]);
  w.motor(crank, { stall: 50, noLoad: 20 });
  let maxErr = 0, maxLen = 0;
  run(w, 3, () => {
    if (w.time < 0.5) return;
    const th = crank.angle, exp = r * Math.cos(th) + Math.sqrt(L * L - r * r * Math.sin(th) ** 2);
    maxErr = Math.max(maxErr, Math.abs(sl.x - exp));
    const ca = Math.cos(rod.angle), sa = Math.sin(rod.angle);
    const ax = rod.x - ca * L / 2, ay = rod.y - sa * L / 2, bx = rod.x + ca * L / 2, by = rod.y + sa * L / 2;
    maxLen = Math.max(maxLen, Math.hypot(bx - ax, by - ay) - L);
  });
  console.log('   crank angle', crank.angle.toFixed(1), 'rad; max slider error (m)', maxErr.toExponential(2));
  assert(crank.angle > 20 && maxErr < 2e-3 && Math.abs(sl.y) < 1e-3);
}

// 7) سلسلة تروس من 4: w_i·r_i يتناوب الإشارة
{
  console.log('7) gear train x4');
  const w = new World({ gravity: 0 }), R = [0.02, 0.05, 0.03, 0.04], G = [];
  let x = 0;
  R.forEach((r, i) => { if (i) x += R[i - 1] + r; const b = w.body({ x, m: 1, I: 0.002 * (1 + i) }); w.revolute(null, [x, 0], b, [0, 0]); G.push(b); });
  w.motor(G[0], { stall: 0.1, noLoad: 30 });
  for (let i = 0; i < 3; i++) w.gear(G[i], G[i + 1], R[i], R[i + 1]);
  run(w, 3, null);
  const s = G.map((b, i) => b.w * R[i]);
  console.log('   w*r:', s.map(v => v.toFixed(4)).join(', '));
  [1, -1, 1, -1].forEach((sg, i) => near(s[i], sg * s[0], Math.abs(s[0]) * 0.005, 'w*r gear ' + i));
}

// 8) اتجاه واحد (سقاطة): الاتجاه المسموح يدور، والممنوع يستعصي المحرك
{
  console.log('8) one-way (ratchet)');
  const build = (dir) => {
    const w = new World({ gravity: 0 });
    const b = w.body({ m: 1, I: 0.01 });
    w.revolute(null, [0, 0], b, [0, 0]);
    w.motor(b, { stall: 0.5, noLoad: 100 });          // يدفع في الاتجاه +
    const ow = w.oneway(b, dir);
    return { w, b, ow };
  };
  let s = build(+1); run(s.w, 14, null);            // τ = I·ω0/Ts = 2 s
  near(s.b.w, 100, 0.5, 'allowed direction reaches no-load speed');
  s = build(-1); run(s.w, 3, null);
  console.log('   blocked direction w', s.b.w.toFixed(6), 'holding torque', s.ow.torque.toFixed(3));
  assert(Math.abs(s.b.w) < 1e-3 && s.ow.engaged && Math.abs(s.ow.torque + 0.5) < 0.02, 'blocked: holding torque = motor stall, opposing it');
}

// 9) قفل ذاتي للدودي: الحمل على الترس لا يعكس حركة الدودي
{
  console.log('9) worm self-lock');
  const build = (lock) => {
    const w = new World({ gravity: 0 }), teeth = 20;
    const W = w.body({ m: 1, I: 0.001 }), G = w.body({ m: 1, I: 0.01, extTorque: 1.0 });   // حمل 1 N·m يحاول عكس الحركة
    w.revolute(null, [0, 0], W, [0, 0]); w.revolute(null, [0.2, 0], G, [0, 0]); G.x = 0.2;
    w.motor(W, { stall: 0.01, noLoad: 50 });          // عزم المحرك المنعكس 0.2 N·m أقل من 1 N·m
    w.gear(W, G, 1, teeth);
    if (lock) w.oneway(W, +1);
    return { w, W, G };
  };
  let s = build(false); run(s.w, 2, null);
  console.log('   free: worm w', s.W.w.toFixed(3));
  assert(s.W.w < -1, 'without lock the load back-drives the worm');
  s = build(true); run(s.w, 2, null);
  console.log('   locked: worm w', s.W.w.toFixed(5), 'wheel w', s.G.w.toFixed(5));
  assert(Math.abs(s.W.w) < 1e-3 && Math.abs(s.G.w) < 1e-4, 'with lock nothing moves backwards');
}

// 10) جريدة وترس: السرعة الخطية = r·w، والقوة على الجريدة = العزم / r
{
  console.log('10) rack and pinion under load');
  const w = new World({ gravity: 0 }), r = 0.03, F = 4;
  const P = w.body({ m: 1, I: 0.001 }), R = w.body({ m: 0.5, I: 0, extTorque: 0 });
  w.revolute(null, [0, 0], P, [0, 0]);
  w.line(R, [0, 0], [1, 0]);
  w.motor(P, { stall: 0.5, noLoad: 60 });
  const rk = w.rack(R, P, r, [1, 0], 1);
  R.vx = 0;
  // حمل خطي لزج على الجريدة بتخميد خارجي بسيط عبر قابض احتكاك على الترس
  const br = w.friction(P, null, 0.05);
  run(w, 3, null);
  console.log('   pinion w', P.w.toFixed(3), 'rack v', R.vx.toFixed(4), 'rack y', R.y.toExponential(1));
  near(Math.abs(R.vx), Math.abs(P.w) * r, 1e-3, '|v| = r|w|');
  assert(P.w * R.vx < 0, 'rack moves opposite sign convention (v + r w = 0)');
  assert(Math.abs(R.y) < 1e-4, 'rack stays on its rail');
  near(Math.abs(rk.force), Math.abs(rk.impulse / rk.dt), 1e-9, 'force reading consistent');
}

// 11) خلوص الأسنان: B لا يتحرك حتى يُستهلك الخلوص ثم يلتقط الحركة
{
  console.log('11) backlash');
  const w = new World({ gravity: 0 }), r = 0.1, lash = 0.02;      // 2 سم قوس => h = 1 سم
  const A = w.body({ m: 1, I: 0.01, w: 2 }), B = w.body({ m: 1, I: 0.01 });
  w.revolute(null, [0, 0], A, [0, 0]); w.revolute(null, [2 * r, 0], B, [0, 0]); B.x = 2 * r;
  const g = w.gear(A, B, r, r, { backlash: lash });
  run(w, 0.03, null);                                              // v = r*wA = 0.2 م/ث => 0.01 م بعد 0.05 ث
  console.log('   before contact: wB', B.w.toFixed(5), 'theta', g.thetaNow().toFixed(4));
  assert(Math.abs(B.w) < 1e-6 && Math.abs(A.w - 2) < 1e-6, 'free flight inside the dead zone');
  run(w, 0.3, null);
  console.log('   after contact: wA', A.w.toFixed(3), 'wB', B.w.toFixed(3));
  near(A.w, 1, 0.02, 'wA after impact'); near(B.w, -1, 0.02, 'wB after impact');
  assert(g.thetaNow() <= lash / 2 + 1e-4, 'theta stays within the dead zone bound');
}

// 12) كفاءة التعشيق: توازن الطاقة تحت حمل لزج: eta*P_motor = P_load، والضائع (1-eta)*P_motor
{
  console.log('12) gear efficiency');
  const eta = 0.8, stall = 0.1, wno = 100, cB = 0.05, rA = 0.02, rB = 0.06, N = rB / rA;
  const w = new World({ gravity: 0 });
  const A = w.body({ m: 1, I: 0.002 }), B = w.body({ m: 1, I: 0.01, damping: cB });
  w.revolute(null, [0, 0], A, [0, 0]); w.revolute(null, [rA + rB, 0], B, [0, 0]); B.x = rA + rB;
  w.motor(A, { stall, noLoad: wno });
  const g = w.gear(A, B, rA, rB, { eta });
  run(w, 4, null);
  const wA = eta * N * N * stall / (cB + eta * N * N * stall / wno);
  near(Math.abs(A.w), wA, wA * 0.02, '|wA| with losses');
  const Pm = A.motorTorque * A.w, Pl = cB * B.w * B.w;
  near(Pl / Pm, eta, 0.02, 'P_load / P_motor = eta');
  near(g.lossPower / Pm, 1 - eta, 0.06, 'dissipated fraction');
  // بدون حمل لا ضياع ولا تغيّر في النسبة
  const w2 = new World({ gravity: 0 });
  const A2 = w2.body({ m: 1, I: 0.002 }), B2 = w2.body({ m: 1, I: 0.01 });
  w2.revolute(null, [0, 0], A2, [0, 0]); w2.revolute(null, [rA + rB, 0], B2, [0, 0]); B2.x = rA + rB;
  w2.motor(A2, { stall, noLoad: wno }); w2.gear(A2, B2, rA, rB, { eta });
  run(w2, 8, null);
  near(Math.abs(B2.w) * N, Math.abs(A2.w), Math.abs(A2.w) * 0.01, 'ratio kept without load');
}

console.log('ALL DYNAMICS TESTS PASSED');
'''

DYN_BRIDGE_TEST_JS = r'''// تشغيل: python3 mech_patch.py --test  (يختبر mech_dyn_bridge.js على مشهد وهمي بنفس دوال الصفحة)
const vm = require('vm'), fs = require('fs'), assert = require('assert'), path = require('path');
const read = f => fs.readFileSync(path.join(__dirname, '..', f), 'utf8');
const DT = 1 / 120;

function scene() {
  const sb = { console, W: 800, H: 600, bodies: [], uid: 1, sel: null, drag: null };
  sb.window = sb; sb.requestAnimationFrame = () => {};
  const el = () => ({ style: {}, getContext: () => ({ direction: '' }), appendChild() {}, set onclick(f) {} });
  sb.document = { createElement: el, getElementById: () => null, body: { appendChild() {} } };
  sb.dist = (a, b, c, d) => Math.hypot(c - a, d - b);
  sb.clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  sb.isMotor = b => b.type === 'motor' || b.type === 'dc_motor';
  sb.isRot = b => ['motor', 'dc_motor', 'gear', 'worm', 'bevel', 'ratchet', 'geneva', 'flywheel', 'pulley', 'coupling', 'hydraulic_motor', 'compressor', 'fan'].includes(b.type);
  sb.isBelt = b => b.type === 'belt';
  sb.findBody = id => sb.bodies.find(b => b.id === id);
  sb.meshing = (a, c) => Math.hypot(a.x - c.x, a.y - c.y) < a.size + c.size + 8;
  sb.rackMesh = (g, r) => { const d = (r.y - 11) - g.y; return sb.isRot(g) && Math.abs(d - g.size) < 8 && Math.abs(g.x - r.x) <= r.len / 2; };
  sb.motorRpm = b => b.rpm;
  sb.teethOf = r => Math.max(6, Math.round(r / 3.3));
  sb.isDragging = () => false;
  sb.mk = (type, x, y, o) => Object.assign({ id: sb.uid++, type, x, y, size: 30, len: 160, w: 0, vx: 0, vy: 0, angle: 0, ori: 0, rpm: 0 }, o || {});
  // الخطوة الأصلية المبسّطة: المحرك بسرعته الاسمية، الباقي يحتفظ بسرعته، والتكامل بـ w*dt و vx*dt
  sb.step = dt => { sb.bodies.forEach(b => { if (sb.isMotor(b)) b.w = b.rpm * 2 * Math.PI / 60; if (b.type === 'hydraulic_motor') b.w = b.flow > 0 ? b.flow * 2 * Math.PI * (b.spd || 1) * (b.rev ? -1 : 1) : 0; if (sb.isRot(b)) b.angle += b.w * dt; if (b.type === 'rack') b.x += b.vx * dt; }); };
  sb.fieldsFor = () => []; sb.showProps = () => {}; sb.pFields = { appendChild() {} };
  sb.serialize = () => ({ bodies: sb.bodies.map(b => ({ type: b.type, x: b.x, y: b.y, size: b.size })) });
  sb.loadScene = s => { sb.bodies = s.bodies.map(it => sb.mk(it.type, it.x, it.y, { size: it.size })); return true; };
  vm.createContext(sb);
  vm.runInContext(read('mech_dynamics.js'), sb);
  vm.runInContext('var MechDyn = window.MechDyn;', sb);
  vm.runInContext(read('mech_dyn_bridge.js'), sb);
  return sb;
}
const add = (sb, t, x, y, o) => { const b = sb.mk(t, x, y, o); sb.bodies.push(b); return b; };
const run = (sb, sec) => { for (let i = 0; i < Math.round(sec / DT); i++) sb.step(DT); };
const near = (a, b, tol, l) => { console.log('  ', l, (+a).toFixed(4), 'expected', (+b).toFixed(4)); assert(Math.abs(a - b) <= tol, l + ' off: ' + a + ' vs ' + b); };

{ console.log('A) default state'); const sb = scene(); assert(sb.mechDyn.enabled === true && sb.mechDyn.version === 5); }

{ console.log('B) motor -> worm -> wheel (ratio 1:teeth, opposite sign)');
  const sb = scene();
  const m = add(sb, 'motor', 200, 300, { size: 30, rpm: 60 });
  const wm = add(sb, 'worm', 200 + 30 + 30 + 4, 300, { size: 30 });
  const wh = add(sb, 'gear', 200 + 64, 300 + 30 + 33 + 4, { size: 33 });
  assert(sb.mechDyn.components().length === 1 && sb.mechDyn.components()[0].bodies.length === 3);
  run(sb, 25);
  const teeth = sb.teethOf(33);
  console.log('   motor w', m.w.toFixed(3), 'worm w', wm.w.toFixed(3), 'wheel w', wh.w.toFixed(4));
  near(wm.w, -m.w, Math.abs(m.w) * 0.02, 'worm = -motor (equal radii)');
  near(wh.w, -wm.w / teeth, Math.abs(wm.w / teeth) * 0.02, 'wheel = -worm/teeth');
}

{ console.log('C) motor -> pinion -> rack');
  const sb = scene();
  const m = add(sb, 'motor', 300, 300, { size: 30, rpm: 10 });
  const rk = add(sb, 'rack', 300, 300 + 30 + 11, { len: 300 });
  assert(sb.rackMesh(m, rk));
  const x0 = rk.x; run(sb, 3);                      // قبل أن تغادر الجريدة منطقة التعشيق
  console.log('   motor w', m.w.toFixed(3), 'rack vx', rk.vx.toFixed(2), 'dx', (rk.x - x0).toFixed(1));
  near(Math.abs(rk.vx), Math.abs(m.w) * m.size, Math.abs(m.w) * m.size * 0.03, '|v| = r|w| (px/s)');
  assert(rk.x < x0 - 20 && rk.x > x0 - 150 && Math.abs(rk.vy) < 1e-9, 'rack moved along its rail only');
}

{ console.log('D) motor -> ratchet: allowed vs blocked direction');
  let sb = scene();
  let m = add(sb, 'motor', 200, 300, { size: 30, rpm: 60 });
  let r = add(sb, 'ratchet', 200 + 30 + 30 + 4, 300, { size: 30, ori: 0 });
  run(sb, 25); const allowed = r.w; console.log('   ori=0 ratchet w', allowed.toFixed(3));
  sb = scene(); m = add(sb, 'motor', 200, 300, { size: 30, rpm: 60 });
  r = add(sb, 'ratchet', 200 + 30 + 30 + 4, 300, { size: 30, ori: 1 });
  run(sb, 25); console.log('   ori=1 ratchet w', r.w.toFixed(4), 'motor w', m.w.toFixed(4));
  // المحرك يدفع الترس بإشارة سالبة (ترسان خارجيان): ori=0 يسمح w>=0 فيُمنع، وori=1 يسمح w<=0 فيدور
  assert(Math.abs(allowed) < 0.05 && Math.abs(r.w) > 5, 'one direction blocked, the other free');
}

{ console.log('E) geneva keeps the legacy model (chain excluded)');
  const sb = scene();
  add(sb, 'motor', 200, 300, { size: 30, rpm: 60 });
  add(sb, 'geneva', 200 + 30 + 30 + 4, 300, { size: 30 });
  assert(sb.mechDyn.components().length === 0, 'tainted group is not simulated');
}

{ console.log('F) plain gear train still conserves speed ratio');
  const sb = scene();
  const m = add(sb, 'motor', 200, 300, { size: 20, rpm: 60 });
  const g = add(sb, 'gear', 200 + 20 + 40 + 4, 300, { size: 40 });
  run(sb, 25);
  near(g.w, -m.w * 20 / 40, Math.abs(m.w) * 0.01, 'gear w = -motor w * 20/40');
}
{ console.log('G) materials: aluminium flywheel spins up faster, in proportion to inertia');
  // الزمن بين 70% و90% من السرعة النهائية = τ·ln3، فلا يتأثر بأول إطار (يبدأ المحرك فيه من سرعته الاسمية)
  const spin = mat => {
    const sb = scene();
    const m = add(sb, 'motor', 200, 300, { size: 30, rpm: 60 });
    const f = add(sb, 'flywheel', 200 + 30 + 30 + 4, 300, { size: 30, mat });
    run(sb, 8); const wf = Math.abs(m.w);
    const sb2 = scene(); const m2 = add(sb2, 'motor', 200, 300, { size: 30, rpm: 60 });
    add(sb2, 'flywheel', 200 + 30 + 30 + 4, 300, { size: 30, mat });
    let t = 0, t70 = null, t90 = null;
    for (let i = 0; i < 2400 && t90 === null; i++) {
      sb2.step(DT); t += DT; const v = Math.abs(m2.w);
      if (t70 === null && v >= 0.7 * wf) t70 = t; if (t90 === null && v >= 0.9 * wf) t90 = t;
    }
    return { tau: (t90 - t70) / Math.log(3), I: sb.mechDyn.inertia(f) + sb.mechDyn.inertia(m), mass: sb.mechDyn.mass(f) };
  };
  const st = spin('steel'), al = spin('aluminum');
  console.log('   steel tau', st.tau.toFixed(3), 'I', st.I.toExponential(2), ' aluminum tau', al.tau.toFixed(3), 'I', al.I.toExponential(2));
  near(al.mass / st.mass, 2700 / 7850, 1e-9, 'mass ratio = density ratio');
  near(al.tau / st.tau, al.I / st.I, 0.08 * al.I / st.I, 'time constant ratio = inertia ratio');
  const ref = scene().mk('gear', 0, 0, { size: 30 }); const sbx = scene();
  near(sbx.mechDyn.mass(ref), 0.02, 1e-12, 'steel default keeps the old calibration (0.02 kg at r=30)');
}

{ console.log('H) system efficiency under constant brake load');
  const sb = scene();
  const m = add(sb, 'motor', 200, 300, { size: 20, rpm: 60 });
  const g = add(sb, 'gear', 200 + 20 + 40 + 4, 300, { size: 40 });
  add(sb, 'brake', g.x, g.y + 60, { size: 20, state: false, tq: 0.02 });
  run(sb, 20);
  const st = sb.mechDyn.stats()[0];
  console.log('   motor W', st.motorW.toFixed(4), 'loss W', st.lossW.toFixed(5), 'eta', (st.efficiency * 100).toFixed(2) + '%');
  assert(st.motorW > 1e-4, 'motor delivers power');
  near(st.efficiency, 0.98, 0.01, 'transmission efficiency = gear eta');
}

{ console.log('I) backlash persists across frames (steady contact side)');
  const sb = scene();
  const m = add(sb, 'motor', 200, 300, { size: 30, rpm: 60, lash: 5 });
  const g = add(sb, 'gear', 200 + 30 + 30 + 4, 300, { size: 30, lash: 5 });
  run(sb, 10);
  const theta = (30 / 100) * m.angle + (30 / 100) * g.angle;      // nA*thetaA + nB*thetaB، المثالي 0
  console.log('   theta (m)', theta.toFixed(4), '(expected h = lash/2/100 = 0.025)');
  assert(theta > 0.02 && theta < 0.03, 'driven gear lags by half the backlash');
}

{ console.log('J) property fields and JSON round trip');
  const sb = scene();
  const g = add(sb, 'gear', 300, 300, { size: 30 }), wm = add(sb, 'worm', 400, 300, { size: 30 });
  const f = sb.fieldsFor(g).map(x => x.k), fw = sb.fieldsFor(wm);
  assert(['thk', 'eta', 'lash'].every(k => f.includes(k)), 'gear exposes thk/eta/lash');
  near(g.eta, 0.98, 1e-9, 'gear default eta'); near(wm.eta, 0.45, 1e-9, 'worm default eta (self-locking)');
  assert(sb.fieldsFor(add(sb, 'ball', 100, 100, {})).length === 0, 'non-mechanical parts untouched');
  g.mat = 'aluminum'; g.thk = 2; g.eta = 0.9; g.lash = 1.5; wm.mat = 'unobtainium';
  const js = JSON.parse(JSON.stringify(sb.serialize()));
  assert(js.bodies[0].mat === 'aluminum' && js.bodies[0].thk === 2 && js.bodies[0].eta === 0.9 && js.bodies[0].lash === 1.5, 'saved');
  assert(js.bodies[1].mat === undefined, 'unknown material is not saved');
  sb.loadScene(js);
  const g2 = sb.bodies[0];
  assert(g2.mat === 'aluminum' && g2.thk === 2 && g2.eta === 0.9 && g2.lash === 1.5, 'restored after load');
  js.bodies[0].mat = 'evil'; sb.loadScene(js); assert(sb.bodies[0].mat === undefined, 'invalid material rejected on load');
}
{ console.log('K) stall torque field: load behaviour, DC voltage, persistence, CSV');
  const wno = 60 * 2 * Math.PI / 60, d = 0.0004, Tb = 0.05;
  const loaded = (type, o) => {
    const sb = scene(), m = add(sb, type, 200, 300, Object.assign({ size: 30, rpm: 60 }, o));
    add(sb, 'brake', m.x, m.y + 60, { size: 20, state: false, tq: Tb });
    run(sb, 10); return { sb, m };
  };
  const exp = s => (s - Tb) / (s / wno + d);
  near(loaded('motor', { stall: 0.1 }).m.w, exp(0.1), 0.01 * wno, 'loaded speed, stall 0.1');
  near(loaded('motor', { stall: 0.5 }).m.w, exp(0.5), 0.01 * wno, 'loaded speed, stall 0.5');
  near(loaded('motor', { stall: 0.02 }).m.w, 0, 1e-3, 'load above stall torque: motor stalls');
  near(loaded('dc_motor', { stall: 0.1, volt: 24 }).m.torque, Tb, 0.002, 'dc torque under load');
  near(loaded('dc_motor', { stall: 0.1, volt: 24 }).m.w, exp(0.2), 0.01 * wno, 'dc at 24V doubles stall torque');
  const { sb, m } = loaded('motor', { stall: 0.5 });
  const f = sb.fieldsFor(m).map(x => x.k);
  assert(f.includes('stall'), 'motor exposes stall');
  assert(!sb.fieldsFor(add(sb, 'gear', 600, 100, {})).some(x => x.k === 'stall'), 'gear has no stall field');
  const rows = sb.mechDyn.csv().trim().split('\n');
  assert(rows[0].startsWith('time_s,') && rows.length > 100 && rows[rows.length - 1].split(',').length === 7, 'csv rows');
  assert(!/NaN|undefined/.test(rows.join()), 'csv clean');
  sb.bodies = [m]; const js = JSON.parse(JSON.stringify(sb.serialize()));
  assert(js.bodies[0].stall === 0.5, 'stall saved'); sb.loadScene(js); assert(sb.bodies[0].stall === 0.5, 'stall restored');
  js.bodies[0].stall = 1e9; sb.loadScene(js); assert(sb.bodies[0].stall === 100, 'stall clamped on load');
}
{ console.log('L) brake torque field');
  const wno = 60 * 2 * Math.PI / 60, d = 0.0004;
  const sb = scene(), m = add(sb, 'motor', 200, 300, { size: 30, rpm: 60, stall: 0.2 });
  const br = add(sb, 'brake', m.x, m.y + 60, { size: 20, state: false });
  assert(sb.fieldsFor(br).map(x => x.k).join() === 'tq' && br.tq === 0.5, 'brake exposes tq, default 0.5');
  run(sb, 5); near(m.w, 0, 1e-3, 'default brake holds the motor');
  br.tq = 0.05; run(sb, 10); near(m.w, (0.2 - 0.05) / (0.2 / wno + d), 0.01 * wno, 'lower brake torque: motor turns');
  sb.sel = br; run(sb, 1); const h = sb.mechDyn.history(); assert(h[h.length - 1].id === m.id && h[h.length - 1].w > 1, 'brake selected: scope shows the motor');
  br.tq = 0.07; const js = JSON.parse(JSON.stringify(sb.serialize()));
  assert(js.bodies[1].tq === 0.07, 'tq saved'); sb.loadScene(js); assert(sb.bodies[1].tq === 0.07, 'tq restored');
  js.bodies[1].tq = 1e9; sb.loadScene(js); assert(sb.bodies[1].tq === 100, 'tq clamped on load');
}
{ console.log('M) challenges: unsolved at start, solvable, locked values guarded, user scene restored');
  const make = () => {
    const sb = scene();
    sb.H = 600; sb.paused = false; sb.togglePause = () => { sb.paused = !sb.paused; }; sb.hideProps = () => {};
    sb.document.body = null; sb.document.documentElement = { lang: 'ar' };
    sb.mk = (t, x, y, o) => Object.assign({ id: sb.uid++, type: t, x, y, size: 30, len: 120, w: 0, vx: 0, vy: 0, angle: 0, ori: 0, rpm: 0, state: true }, o);
    vm.runInContext(read('challenges.js'), sb);
    return sb;
  };
  const attempt = (i, v, sec = 8) => {
    const sb = make(), C = sb.mechChallenges; C.start(i);
    if (v !== null) C.set(v);
    run(sb, sec); return C.status();
  };
  assert(make().mechChallenges.list.length === 3, 'three challenges');
  [0, 1, 2].forEach(i => { const s = attempt(i, null); console.log('   start', i + 1, s.rpm.toFixed(2), 'rpm'); assert(!s.solved && !s.broken, 'unsolved at start ' + i); });
  const range = (i, from, to, st) => {
    const ok = [];
    for (let v = from; v <= to + 1e-9; v = +(v + st).toFixed(3)) { const s = attempt(i, v, 6); assert(!s.broken, 'not broken'); if (s.solved) ok.push(v); }
    console.log('   challenge', i + 1, 'solutions', ok[0], '..', ok[ok.length - 1], '(' + ok.length + ')'); return ok;
  };
  const a = range(0, 0.05, 0.25, 0.005), b = range(1, 20, 60, 1), c = range(2, 20, 60, 1);
  assert(a.length >= 3 && a[0] > 0.1 && a[a.length - 1] < 0.17, 'ch1 solvable in a narrow band');
  assert(b.includes(50) && b.length <= 5, 'ch2 solved near radius 50');
  assert(c.length >= 5 && c[0] > 35 && c[c.length - 1] < 60, 'ch3 needs a middle ratio');
  const sb = make(), C = sb.mechChallenges, mine = sb.bodies; mine.push(sb.mk('ball', 5, 5, {}));
  C.start(0); sb.bodies[0].rpm = 80; run(sb, 4); assert(C.status().broken && !C.status().solved, 'locked no-load speed');
  C.start(0); sb.bodies.pop(); run(sb, 4); assert(C.status().broken, 'removing the brake is detected');
  C.start(0); sb.mechDyn.set(false); run(sb, 4); assert(C.status().broken, 'dynamics off is detected');
  C.start(1); assert(!C.status().broken); C.set(50); run(sb, 1); assert(!C.status().solved, 'needs a sustained hold'); run(sb, 4); assert(C.status().solved, 'held long enough');
  C.set(30); assert(!C.status().solved && C.status().held === 0, 'changing the value resets');
  assert(C.set(999) === 60 && C.set('x') === false, 'input clamped');
  C.exit(); assert(sb.bodies === mine && sb.bodies.length === 1 && C.status() === null, 'user scene restored');
}
{ console.log('N) teacher mode: check, solvability analysis, share code, import validation');
  const sb = scene(); const store = {};
  sb.H = 600; sb.paused = false; sb.togglePause = () => { sb.paused = !sb.paused; }; sb.hideProps = () => {};
  sb.document.body = null; sb.document.documentElement = { lang: 'ar' };
  sb.btoa = btoa; sb.atob = atob;
  sb.localStorage = { getItem: k => store[k] || null, setItem: (k, v) => { store[k] = String(v); } };
  sb.mk = (t, x, y, o) => Object.assign({ id: sb.uid++, type: t, x, y, size: 30, len: 120, w: 0, vx: 0, vy: 0, angle: 0, ori: 0, rpm: 0, state: true }, o);
  vm.runInContext(read('challenges.js'), sb);
  const C = sb.mechChallenges, mine = sb.bodies; mine.push(sb.mk('ball', 5, 5, {}));
  const d = Object.assign(C.defaults(), { title: 'تحدي الأستاذ', mStall: 0.02 });
  sb.mechDyn.set(false);
  const r = C.analyze(d);
  console.log('   stall solutions', r.solutions[0], '..', r.solutions[r.solutions.length - 1]);
  assert(r.solutions[0] === 0.12 && r.solutions[r.solutions.length - 1] === 0.15, 'analysis matches the built-in challenge 1');
  assert(sb.bodies === mine && mine.length === 1 && C.status() === null && sb.mechDyn.enabled === false, 'analysis leaves the user scene and mode untouched');
  assert(!store.mechChallengesDone, 'analysis does not mark progress');
  assert(C.analyze(d, true).solutions.length === 1, 'quick analysis stops at the first solution');
  assert(C.analyze(Object.assign({}, d, { mStall: 0.13 })).error, 'rejects solved-at-start');
  assert(C.analyze(Object.assign({}, d, { target: 200 })).error, 'rejects impossible target');
  const byTq = C.analyze(Object.assign({}, d, { edit: 'tq', mStall: 0.1, tq: 0.4, watch: 'motor', target: 30, tol: 3 }));
  assert(byTq.solutions.length > 0, 'brake torque challenge solvable');
  [{ title: '' }, { mRpm: 1e9 }, { gSize: 'abc' }, { edit: '__proto__' }, { watch: 'brake' }, { edit: 'tq', tq: 0 }].forEach((bad, i) =>
    assert(C.encode(Object.assign({}, d, bad)) === null, 'invalid spec ' + i));
  const code = C.encode(Object.assign({}, d, { evil: 1 }));
  const back = C.decode('  ' + code.slice(0, 20) + '\n' + code.slice(20) + '  ');
  assert(back.spec.title === 'تحدي الأستاذ' && back.spec.mStall === 0.02 && back.spec.evil === undefined, 'round trip, unknown fields dropped');
  assert(C.decode('hello').error && C.decode('MECH1:@@@').error && C.decode(code.slice(0, -12)).error, 'bad codes rejected');
  const i = C.add(back.spec).index;
  assert(i === 3 && C.add(back.spec).index === 3 && C.all().length === 4, 'added once');
  C.start(i); C.set(0.05); run(sb, 4); assert(!C.status().solved); C.set(0.13); run(sb, 6);
  assert(C.status().solved && C.status().tries === 2, 'student solves the shared challenge, attempts counted');
  assert(JSON.parse(store.mechCustomChallenges).length === 1, 'persisted');
  C.exit(); C.remove(C.all()[3].id); assert(C.all().length === 3 && JSON.parse(store.mechCustomChallenges).length === 0, 'removed');
}
{ console.log('K) coupling: same direction, 1:1, efficiency per joint');
  const sb = scene();
  const m = add(sb, 'motor', 200, 300, { size: 30, rpm: 60 });
  const cp = add(sb, 'coupling', 200 + 30 + 18 + 4, 300, { size: 18, eta: 0.99 });
  const g = add(sb, 'gear', 200 + 30 + 18 + 4 + 18 + 30 + 4, 300, { size: 30 });
  add(sb, 'brake', g.x, g.y + 60, { size: 20, state: false, tq: 0.02 });
  assert(sb.mechDyn.components().length === 1 && sb.mechDyn.components()[0].bodies.length === 3, 'one group of three');
  run(sb, 25);
  console.log('   motor w', m.w.toFixed(3), 'coupling w', cp.w.toFixed(3), 'gear w', g.w.toFixed(3));
  near(cp.w, m.w, Math.abs(m.w) * 0.01, 'coupling = motor (same sign)');
  near(g.w, cp.w, Math.abs(cp.w) * 0.01, 'gear on the far shaft turns the same way (a coupling joins shafts, it does not mesh teeth)');
  const st = sb.mechDyn.stats()[0];
  near(st.efficiency, 0.99 * 0.99, 0.01, 'efficiency = product of the two coupling joints');
  const sb2 = scene(), m2 = add(sb2, 'motor', 200, 300, { size: 30, rpm: 60 });
  const cA = add(sb2, 'coupling', 200 + 30 + 18 + 4, 300, { size: 18 });
  const cB = add(sb2, 'coupling', 200 + 30 + 18 + 4 + 18 + 18 + 4, 300, { size: 18 });
  run(sb2, 5);
  near(cB.w, m2.w, Math.abs(m2.w) * 0.01, 'two couplings in a row keep the same direction');
}

{ console.log('L) helical gear efficiency (eta 0.97) reaches the dynamics');
  const sb = scene();
  const m = add(sb, 'motor', 200, 300, { size: 20, rpm: 60 });
  const g = add(sb, 'gear', 200 + 20 + 40 + 4, 300, { size: 40, eta: 0.97 });
  add(sb, 'brake', g.x, g.y + 60, { size: 20, state: false, tq: 0.02 });
  run(sb, 20);
  near(sb.mechDyn.stats()[0].efficiency, 0.97, 0.01, 'system efficiency = skin eta');
}
{ console.log('M) internal gear in the dynamics: same direction, ratio r/R, hollow inertia');
  const sb = scene(), rot0 = sb.isRot;
  sb.isRot = b => b.type === 'ring_gear' || rot0(b);
  sb.meshing = (a, c) => { const r = a.type === 'ring_gear' ? a : (c.type === 'ring_gear' ? c : null), d = Math.hypot(a.x - c.x, a.y - c.y);
    if (!r) return d < a.size + c.size + 8; const o = r === a ? c : a; return Math.abs(d - (r.size - o.size)) < 8; };
  const m = add(sb, 'motor', 300, 300, { size: 20, rpm: 60 });
  const ring = add(sb, 'ring_gear', 340, 300, { size: 60 });
  add(sb, 'brake', ring.x, ring.y + 80, { size: 20, state: false, tq: 0.02 });
  const comp = sb.mechDyn.components();
  assert(comp.length === 1 && comp[0].edges.length === 1 && comp[0].edges[0].internal === true, 'one edge, same-direction');
  run(sb, 25);
  console.log('   motor w', m.w.toFixed(3), 'ring w', ring.w.toFixed(3));
  near(ring.w, m.w * 20 / 60, Math.abs(m.w) * 0.02, 'ring = motor * r/R (same sign)');
  const disk = sb.mk('gear', 0, 0, { size: 60 });
  near(sb.mechDyn.mass(ring) / sb.mechDyn.mass(disk), 0.36, 1e-9, 'ring mass is 0.36 of a full disk');
  near(sb.mechDyn.inertia(ring), 0.5 * sb.mechDyn.mass(ring) * (0.36 + 0.2304), 1e-12, 'ring inertia = 0.5 m (R2 + (0.8R)2), R = 0.6 m');
}
{ console.log('N) a part that leaves the dynamic group drops its dynamic state');
  const sb = scene();
  add(sb, 'motor', 200, 300, { size: 20, rpm: 60 });
  const g = add(sb, 'gear', 200 + 20 + 40 + 4, 300, { size: 40 });
  run(sb, 3);
  assert(g.dynOn === true && g._dw !== undefined && g.model === 'dynamic', 'meshed gear is dynamic: ' + g.model);
  const wOld = g.w;
  g.x += 400;                                   // يبتعد فلا يتعشق: يصير مجموعة حرة تدور بقصورها الذاتي
  sb.step(DT);
  assert(g.dynOn === true && g.model === 'dynamic', 'a detached spinner coasts in the dynamic model: ' + g.model);
  assert(Math.abs(g.w) <= Math.abs(wOld) && Math.abs(g.w) > Math.abs(wOld) * 0.95, 'speed is continuous when leaving the group: ' + wOld + ' -> ' + g.w);
  run(sb, 200);                                 // يتوقف باحتكاك المحامل فيخرج من المجموعة الديناميكية
  assert(g.w === 0, 'it comes to rest');
  sb.step(DT);
  assert(g.dynOn === false, 'dynOn cleared after leaving');
  assert(g._dw === undefined, 'stale _dw cleared');
  assert(g.model === 'legacy', 'model is legacy: ' + g.model);
  g.x -= 400;                                   // يعود ويتعشق
  sb.step(DT);
  console.log('   old w', wOld.toFixed(3), 'after rejoin (1 tick)', g.w.toFixed(4));
  assert(Math.abs(g.w) < Math.abs(wOld) * 0.5, 'rejoin starts from the current speed, not the stale one');
}

{ console.log('O) released or detached brake reports no torque');
  const sb = scene();
  add(sb, 'motor', 200, 300, { size: 30, rpm: 60 });
  const br = add(sb, 'brake', 200, 300 + 30 + 20, { size: 20, state: false, tq: 0.02 });
  run(sb, 2);
  console.log('   engaged brake torque', br.torque.toFixed(4));
  assert(br.dynOn === true && Math.abs(br.torque) > 0.01, 'engaged brake shows torque');   // الإشارة تتبع اتجاه الدوران
  br.state = true;                              // محرَّرة
  sb.step(DT);
  assert(br.dynOn === false && br.torque === 0, 'released brake: dynOn ' + br.dynOn + ' torque ' + br.torque);
}

{ console.log('P) coverage counts and model tags');
  const sb = scene();
  add(sb, 'motor', 200, 300, { size: 20, rpm: 60 });
  add(sb, 'gear', 200 + 20 + 40 + 4, 300, { size: 40 });
  const lone = add(sb, 'gear', 600, 100, { size: 30 });
  sb.WS_ICONS = { hammer: '\u{1F528}' };
  const h = add(sb, 'hammer', 700, 500);
  run(sb, 1);
  const c = sb.mechDyn.coverage();
  console.log('   coverage', JSON.stringify(c));
  assert(c.dynamic === 2 && c.legacy === 1 && c.visual === 1 && c.total === 4, 'counts: ' + JSON.stringify(c));
  assert(lone.model === 'legacy' && h.model === 'visual', 'tags: ' + lone.model + ' / ' + h.model);
  sb.mechDyn.set(false);
  const z = sb.mechDyn.coverage();
  assert(z.total === 0, 'coverage resets when dynamics is turned off');
}
const RP = JSON.parse(read('real_parts.json'));
const skin = (sb, id, x, y, o) => add(sb, RP[id].base, x, y, Object.assign({}, RP[id].set, o || {}));

{ console.log('Q) gear_motor (15 rpm, stall 1.5) keeps turning under a load that stalls a plain motor');
  const load = (sb, m) => add(sb, 'brake', m.x, m.y + m.size + 20, { size: 20, state: false, tq: 0.5 });
  let sb = scene();
  const plain = add(sb, 'motor', 200, 300, { size: 30, rpm: 15 }); load(sb, plain);
  run(sb, 20);
  near(plain.w, 0, 0.05, 'plain motor (stall 0.1) is stopped by 0.5 N.m');
  sb = scene();
  const gm = skin(sb, 'gear_motor', 200, 300); load(sb, gm);
  run(sb, 20);
  const noLoad = 15 * 2 * Math.PI / 60;
  near(gm.w, noLoad * (1 - 0.5 / 1.5), noLoad * 0.03, 'gear motor loaded speed = noLoad (1 - T/stall)');
}

{ console.log('R) auto_flywheel: cast-iron mass from the real density');
  const sb = scene();
  const steel = add(sb, 'flywheel', 200, 300, { size: 38 }), ci = skin(sb, 'auto_flywheel', 400, 300);
  near(sb.mechDyn.mass(ci) / sb.mechDyn.mass(steel), 7200 / 7850, 1e-9, 'mass ratio cast iron / steel');
  near(sb.mechDyn.inertia(ci) / sb.mechDyn.inertia(steel), 7200 / 7850, 1e-9, 'inertia ratio cast iron / steel');
}

{ console.log('S) worm_shaft + worm_wheel: ratio 1:teeth and self-locking even after the wheel panel sets eta 0.98');
  const sb = scene();
  const m = add(sb, 'motor', 200, 300, { size: 30, rpm: 60 });
  const wm = skin(sb, 'worm_shaft', 264, 300), wh = skin(sb, 'worm_wheel', 264, 300 + 30 + 36 + 4);
  assert(wh.eta === undefined, 'worm wheel preset has no eta');
  wh.eta = 0.98;                                             // ما تضعه لوحة الخصائص عند فتحها
  const gs = sb.mechDyn.components();
  assert(gs.length === 1 && gs[0].bodies.length === 3, 'one group of three');
  const we = gs[0].edges.find(e => e.kind === 'worm');
  near(we.eta, 0.45, 1e-9, 'worm edge eta stays the worm\'s own (self-locking <= 0.5)');
  run(sb, 25);
  const teeth = sb.teethOf(36);
  near(wh.w, -wm.w / teeth, Math.abs(wm.w / teeth) * 0.02, 'wheel = -worm / teeth');
  wm.eta = 0.9;                                              // المستخدم يرفع كفاءة الدودي عمداً: يزول القفل
  near(sb.mechDyn.components()[0].edges.find(e => e.kind === 'worm').eta, 0.9, 1e-9, 'an explicit worm eta is respected');
}

{ console.log('T) pulley skins: belt ratio by radii, same direction, own efficiency');
  const sb = scene();
  const m = add(sb, 'motor', 200, 300, { size: 30, rpm: 60 });
  const tp = skin(sb, 'timing_belt_pulley', 500, 300), sp = skin(sb, 'sprocket_hub', 500, 500);
  add(sb, 'belt', 0, 0, { at: { id: m.id }, bt: { id: tp.id } });
  add(sb, 'belt', 0, 0, { at: { id: m.id }, bt: { id: sp.id } });
  const gs = sb.mechDyn.components();
  assert(gs.length === 1 && gs[0].bodies.length === 3, 'one group of three');
  const etaOf = p => gs[0].edges.find(e => e.kind === 'belt' && (e.a === p || e.c === p)).eta;
  near(etaOf(tp), 0.98, 1e-9, 'timing pulley eta');
  near(etaOf(sp), 0.97, 1e-9, 'sprocket eta');
  run(sb, 25);
  near(tp.w, m.w * 30 / 26, Math.abs(m.w) * 0.02, 'timing pulley = motor * 30/26 (same sign)');
  near(sp.w, m.w * 30 / 26, Math.abs(m.w) * 0.02, 'sprocket = motor * 30/26 (same sign)');
}
{ console.log('U) free groups: no motor, kept spinning by inertia, ratio preserved, then stopped by bearing friction');
  const sb = scene();
  const m = add(sb, 'motor', 200, 300, { size: 30, rpm: 120 });
  const g1 = add(sb, 'gear', 200 + 30 + 30 + 4, 300, { size: 30 });
  const fw = add(sb, 'flywheel', 200 + 30 + 30 + 4 + 30 + 30 + 4, 300, { size: 30 });
  run(sb, 12);
  const w0 = Math.abs(fw.w); assert(w0 > 1, 'train running');
  sb.bodies.splice(sb.bodies.indexOf(m), 1);                         // نزع المحرك: تبقى الطاقة الحركية فقط
  const E = () => 0.5 * sb.mechDyn.inertia(g1) * g1.w * g1.w + 0.5 * sb.mechDyn.inertia(fw) * fw.w * fw.w;
  let prev = E(), maxUp = 0; run(sb, 1);
  assert(Math.abs(fw.w) > 0.5 * w0, 'flywheel still spinning one second after the motor is gone: ' + fw.w);
  near(g1.w / fw.w, -1, 0.03, 'meshed ratio kept while coasting (equal sizes)');
  assert(sb.mechDyn.coverage().dynamic >= 2 && fw.model === 'dynamic', 'free group is tagged dynamic');
  for (let i = 0; i < 20 * 120; i++) { sb.step(DT); const e = E(); if (e > prev + 1e-9) maxUp = Math.max(maxUp, e - prev); prev = e; }
  assert(maxUp === 0, 'energy never increases while coasting: ' + maxUp);
  run(sb, 120);
  assert(fw.w === 0 && g1.w === 0, 'bearing friction brings the group to rest: ' + fw.w + ' ' + g1.w);
  assert(fw.model !== 'dynamic', 'a resting free group leaves the dynamic set');
}

{ console.log('V) free groups: lone spinner decays smoothly (heavier wheel coasts longer), brake stops a coasting group');
  const sb = scene();
  const a = add(sb, 'gear', 300, 300, { size: 30, w: 6 }), f = add(sb, 'flywheel', 600, 300, { size: 30, w: 6 });
  run(sb, 1);
  assert(a.w > 0 && a.w < 6, 'gear loses speed gradually: ' + a.w);
  assert(f.w > a.w, 'flywheel keeps more speed than a light gear: ' + f.w + ' vs ' + a.w);
  const wf = f.w; assert(wf > 1, 'flywheel still turning before the brake: ' + wf);
  add(sb, 'brake', 600 + 30 + 10, 300, { size: 10, state: 0 });
  run(sb, 0.3);
  assert(Math.abs(f.w) < Math.abs(wf) * 0.5, 'brake slows a coasting flywheel quickly: ' + wf + ' -> ' + f.w);
  run(sb, 5);
  assert(f.w === 0, 'and stops it: ' + f.w);
}

{ console.log('W) free groups never disturb driven groups or a scene with no motion');
  const sb = scene();
  const m = add(sb, 'motor', 200, 300, { size: 30, rpm: 60 }), g = add(sb, 'gear', 264, 300, { size: 30 });
  const idle = add(sb, 'gear', 600, 300, { size: 30 });
  run(sb, 10);
  assert(idle.w === 0 && idle.model !== 'dynamic', 'an idle gear stays out of the dynamic set');
  near(g.w, -m.w, Math.abs(m.w) * 0.02, 'driven pair unchanged');
}
{ console.log('X) hydraulic motor is a real driver: no-load speed from the flow, loaded by a brake it slows, stalls at its stall torque');
  const sb = scene();
  const hm = add(sb, 'hydraulic_motor', 200, 300, { size: 30, flow: 1, spd: 1 });
  const g = add(sb, 'gear', 264, 300, { size: 30 });
  run(sb, 20);
  near(hm.w, 2 * Math.PI, 0.05 * 2 * Math.PI, 'no-load speed = flow * 2*pi');
  near(g.w, -hm.w, Math.abs(hm.w) * 0.03, 'it drives the meshed gear');
  assert(sb.mechDyn.coverage().dynamic >= 2 && g.model === 'dynamic', 'group is dynamic');
  const free = hm.w;
  add(sb, 'brake', 264, 300 + 30 + 20, { size: 20, state: 0, tq: 0.1 });         // أقل من عزم الاستعصاء 0.3
  run(sb, 20);
  assert(Math.abs(hm.w) < 0.8 * Math.abs(free) && Math.abs(hm.w) > 0.1, 'brake slows it without stalling: ' + free + ' -> ' + hm.w);
  hm.flow = 0; run(sb, 2);
  assert(sb.mechDyn.components().every(c => c.free), 'with no flow the group is free (no driver)');
  hm.flow = 1; hm.stall = 0.05;                                                   // الفرامل 0.1 > الاستعصاء 0.05: يتوقف
  run(sb, 30);
  assert(Math.abs(hm.w) < 0.05, 'stalls when the load exceeds its stall torque: ' + hm.w);
}

{ console.log('Y) compressor load grows with pressure and slows its driver; a fan drags with the square of speed');
  const sb = scene();
  const m = add(sb, 'motor', 200, 300, { size: 30, rpm: 120, stall: 0.1 });
  const c = add(sb, 'compressor', 264, 300, { size: 30, pressure: 0 });
  run(sb, 10); const w0 = Math.abs(m.w);
  c.pressure = 10; run(sb, 10); const w10 = Math.abs(m.w);
  console.log('   motor speed pressure 0 ->', w0.toFixed(3), ' pressure 10 ->', w10.toFixed(3), ' load tq', c.loadTorque.toFixed(4));
  assert(w10 < w0 * 0.9, 'high pressure slows the driver');
  near(c.loadTorque, 0.01 + 0.008 * 10, 1e-9, 'load torque = 0.01 + 0.008 * pressure');
  const sb2 = scene();
  const m2 = add(sb2, 'motor', 200, 300, { size: 30, rpm: 120, stall: 0.1 });
  const f = add(sb2, 'fan', 264, 300, { size: 30 });
  run(sb2, 10);
  const loss = 1 - Math.abs(m2.w) / (120 * 2 * Math.PI / 60);
  console.log('   fan at 120 rpm: speed drop', (loss * 100).toFixed(1) + '%');
  assert(loss > 0.05 && loss < 0.5, 'fan costs some speed but does not stall the motor');
  const sb3 = scene();
  const m3 = add(sb3, 'motor', 200, 300, { size: 30, rpm: 60, stall: 0.1 }), f3 = add(sb3, 'fan', 264, 300, { size: 30 });
  run(sb3, 10);
  const loss60 = 1 - Math.abs(m3.w) / (60 * 2 * Math.PI / 60);
  assert(loss60 < loss, 'drag grows with speed: ' + loss60.toFixed(3) + ' < ' + loss.toFixed(3));
  const sb4 = scene();                                                             // ضاغط بلا محرك: يتوقف بالاحتكاك والحمل
  const c4 = add(sb4, 'compressor', 300, 300, { size: 30, w: 8, pressure: 5 });
  run(sb4, 60);
  assert(c4.w === 0, 'a coasting compressor stops');
}
console.log('ALL BRIDGE TESTS PASSED');
'''


STRENGTH_JS = r'''/* mech_strength.js: مقاومة المواد للمختبر الميكانيكي (يُحمَّل بعد mech_dyn_bridge.js).
 * يقرأ العزم المنقول الحقيقي من نواة الديناميكا (عبر mechStrengthHook في الجسر) ويحوّله إلى إجهاد:
 *   - سن الترس: معادلة لويس  σ = Kv·Ft / (b·m·π·y)،  y = 0.154 − 0.912/z (ضغط 20°)،  Kv = (6.1+V)/6.1
 *   - العمود: التواء  τ = 16T/(π d³)،  المكافئ  σ = √3·τ  (فون ميزس)
 *   - معامل الأمان = حد الخضوع ÷ الإجهاد الأكبر.  σ ≥ حد الشد ⇒ كسر.  σ ≥ الخضوع ⇒ تشوّه دائم (يزيد خلوص الأسنان).
 *   - الكلل: السن يُحمَّل مرة كل دورة (نبضي 0→σ)؛ تصحيح جودمان + منحنى S-N (باسكوين) + قاعدة مينر للضرر التراكمي.
 *     عند بلوغ الضرر 1 تنكسر القطعة. age(h) يقدّم الزمن ساعات بنفس الأحمال.
 * الأبعاد: مقياس الرسم mmPerPx (الافتراضي 1 مم لكل بكسل، أي ترس size=30 نصف قطره 30 مم) وعرض السن faceMm×thk (10 مم).
 * قيم المواد تقريبية للتعليم وليست لتصميم حقيقي. تركيز الإجهاد تقريبي: toothKf لجذر السن (الكلل)، وshaftKts للعمود (يؤثر على المواد القصيفة فقط). لا تحميل مركّب.
 */
(function () {
  "use strict";
  if (typeof step !== "function" || !window.mechDyn) return;

  var S = { on: true, mmPerPx: 1, faceMm: 10, shaftFrac: 0.3, kf: 0.6, labels: true, toothKf: 1.5, shaftKts: 1, spanMm: 0 };
  /* MPa. sy الخضوع، su الشد الأقصى، se حد التحمّل للعيّنة المصقولة (يُضرب في kf)، brittle: يتكسّر دون خضوع. */
  var PROPS = {
    steel:     { sy: 420, su: 620, se: 300, brittle: false },
    cast_iron: { sy: 200, su: 220, se: 90,  brittle: true },
    aluminum:  { sy: 275, su: 310, se: 95,  brittle: false },
    brass:     { sy: 200, su: 400, se: 140, brittle: false },
    bronze:    { sy: 240, su: 400, se: 150, brittle: false },
    copper:    { sy: 70,  su: 220, se: 90,  brittle: false },
    titanium:  { sy: 880, su: 950, se: 480, brittle: false },
    nylon:     { sy: 70,  su: 80,  se: 25,  brittle: false }
  };
  var TOOTHED = { gear: 1, bevel: 1, ring_gear: 1, worm: 1, ratchet: 1 };
  var EVENTS = [], tSim = 0, banner = null;

  function L(ar, en) { return document.documentElement && document.documentElement.lang === "en" ? en : ar; }
  function props(b) { return PROPS[b.mat] || PROPS.steel; }
  function rMm(b) { return b.size * S.mmPerPx; }
  function toothCount(b) { return (typeof teethOf === "function") ? teethOf(b.size) : Math.max(6, Math.round(b.size / 3.3)); }

  /* ---------- جمع الأحمال: يستدعيه الجسر لكل تعشيق بعد كل خطوة ---------- */
  function load(b) { return b._ld || (b._ld = { Ft: 0, T: 0 }); }
  function addShaft(b, T) { var l = load(b); if (T > l.T) l.T = T; }
  function addTooth(b, Ft) { if (!TOOTHED[b.type]) return; var l = load(b); if (Ft > l.Ft) l.Ft = Ft; }
  window.mechStrengthHook = function (e, c) {
    if (!S.on || !e || !c || !e.a || !e.c) return;
    var Ta = Math.abs(c.torqueA || 0), Tb = Math.abs(c.torqueB || 0);
    addShaft(e.a, Ta); addShaft(e.c, Tb);
    if (e.kind === "belt" || e.kind === "coupling" || e.kind === "rack") return;
    var ra = rMm(e.a) / 1000, rc = rMm(e.c) / 1000;
    if (e.kind === "worm") { addTooth(e.c, Tb / rc); return; }   // حمل السن على عجلة الدودي (نصف القطر الفعلي لها)
    var Ft = Math.max(Ta / ra, Tb / rc);
    addTooth(e.a, Ft); addTooth(e.c, Ft);
  };

  /* ---------- الحساب ---------- */
  function lewisY(z) { return Math.min(0.17, Math.max(0.04, 0.154 - 0.912 / z)); }
  function toothStress(b, Ft) {
    var z = toothCount(b), m = 2 * rMm(b) / z, face = S.faceMm * (b.thk > 0 ? b.thk : 1);
    var V = Math.abs(b.w || 0) * rMm(b) / 1000, Kv = (6.1 + V) / 6.1;
    return Kv * Ft / (face * m * Math.PI * lewisY(z));
  }
  function shaftStress(b, T) {
    var d = Math.max(1, S.shaftFrac * 2 * rMm(b));                // مم
    return Math.sqrt(3) * 16 * (T * 1000) / (Math.PI * d * d * d);  // N·mm / mm³ = MPa
  }
  /* عدد الدورات حتى الكلل عند إجهاد جودمان المكافئ (سعة معدّلة). Infinity تحت حد التحمّل. */
  function cyclesToFail(sar, p) {
    var S1 = 0.9 * p.su, Se = Math.min(p.se * S.kf, S1 * 0.95);
    if (sar <= Se) return Infinity;
    var bexp = Math.log(Se / S1) / Math.LN10 / 3, a = S1 / Math.pow(1e3, bexp);
    return Math.max(1, Math.pow(sar / a, 1 / bexp));
  }
  function goodman(sig, p) {                                       // نبضي 0→σ: σa = σm = σ/2
    var m = sig / 2;
    return m >= p.su ? Infinity : (sig / 2) / (1 - m / p.su);
  }

  function evaluate(b, dt) {
    var ld = b._ld, p = props(b);
    var sT = ld.Ft > 0 ? toothStress(b, ld.Ft) : 0, sS = ld.T > 0 ? shaftStress(b, ld.T) : 0;
    var sTf = sT * S.toothKf;                                       // تركيز إجهاد جذر السن (للكلل، وللمواد القصيفة)
    var sig = p.brittle ? Math.max(sTf, sS * S.shaftKts) : Math.max(sT, sS), sf = sig > 0 ? p.sy / sig : Infinity;
    var rev = Math.abs(b.w || 0) / (2 * Math.PI), rate = 0, N = Infinity;
    if (sT > 0 && rev > 0) { N = cyclesToFail(goodman(sTf, p), p); rate = N === Infinity ? 0 : rev / N; }
    /* كلل العمود (اختياري: spanMm > 0): انحناء دوّار من قوة السن المحصلة، حمل مركزي M = F·L/4، مع التواء ثابت كإجهاد متوسط */
    var sBend = 0;
    if (S.spanMm > 0 && ld.Ft > 0 && rev > 0) {
      var d = Math.max(1, S.shaftFrac * 2 * rMm(b)), M = ld.Ft / Math.cos(20 * Math.PI / 180) * S.spanMm / 4;   // N·mm
      var KtB = { "1.5": 1.7, "2.2": 2.7, "3": 2.14 }[String(S.shaftKts)] || 1;
      sBend = KtB * 32 * M / (Math.PI * d * d * d);
      var sMean = S.shaftKts * sS, sar = sMean >= p.su ? Infinity : sBend / (1 - sMean / p.su);
      var Ns = cyclesToFail(sar, p), rs = Ns === Infinity ? 0 : rev / Ns;
      if (rs > rate) { rate = rs; N = Ns; }                       // الضرر يتبع الموضع الأشد حرجاً
    }
    b.dmg = (b.dmg || 0) + rate * dt;
    b.str = { bend: sBend, toothF: sTf, tooth: sT, shaft: sS, sigma: sig, sf: sf, Ft: ld.Ft, T: ld.T, rate: rate, N: N,
              lifeH: rate > 0 ? Math.max(0, 1 - b.dmg) / rate / 3600 : Infinity };
    if (sig >= p.su || (p.brittle && sig >= p.sy)) return fail(b, "fracture", sig, p.su);
    if (b.dmg >= 1) return fail(b, "fatigue", sTf, p.su);
    if (sig >= p.sy && !b.yielded) {                                  // تشوّه دائم: يتّسع خلوص الأسنان
      b.yielded = true; b.lash0 = b.lash >= 0 ? b.lash : 0.2; b.lash = b.lash0 + 1.0;
      note(b, "yield", sig, p.sy);
    }
  }
  function fail(b, kind, sig, lim) {
    b.broken = true; b.w = 0; b._dw = 0; b.dynOn = false; b.model = undefined; b.str = null;
    note(b, kind, sig, lim);
  }
  function note(b, kind, sig, lim) {
    EVENTS.push({ t: tSim, id: b.id, type: b.type, kind: kind, sigma: sig, limit: lim });
    banner = { at: Date.now(), kind: kind, id: b.id, type: b.type, sigma: sig, limit: lim };
  }

  /* ---------- ربط بالخطوة والتعشيق ---------- */
  var _prevStep = step;
  step = function (dt) {
    var i, b;
    for (i = 0; i < bodies.length; i++) bodies[i]._ld = null;
    _prevStep(dt);
    tSim += dt;
    for (i = 0; i < bodies.length; i++) {
      b = bodies[i];
      if (b.broken) { b.w = 0; b._dw = 0; b.str = null; continue; }
      if (!S.on || !b._ld) { b.str = null; continue; }
      evaluate(b, dt);
    }
  };
  if (typeof meshing === "function") {                              // القطعة المكسورة لا تنقل حركة
    var _mesh = meshing;
    meshing = function (a, c) { return !(a && a.broken) && !(c && c.broken) && _mesh(a, c); };
  }

  /* ---------- حفظ/تحميل ---------- */
  if (typeof serialize === "function") {
    var _ser = serialize;
    serialize = function () {
      var s = _ser();
      s.bodies.forEach(function (o, i) {
        var b = bodies[i]; if (!b) return;
        if (b.broken) o.broken = true;
        if (b.yielded) { o.yielded = true; if (b.lash0 >= 0) o.lash0 = +b.lash0.toFixed(4); }
        if (b.dmg > 0) o.dmg = +Math.min(b.dmg, 1).toFixed(6);
      });
      return s;
    };
  }
  if (typeof loadScene === "function") {
    var _load = loadScene;
    loadScene = function (s) {
      var ok = _load(s);
      EVENTS = []; banner = null;
      if (ok && s && s.bodies && s.bodies.length === bodies.length) {
        bodies.forEach(function (b, i) {
          var it = s.bodies[i]; if (!it) return;
          b.broken = !!it.broken; b.yielded = !!it.yielded;
          var d = parseFloat(it.dmg); b.dmg = isFinite(d) ? Math.min(1, Math.max(0, d)) : 0;
          var l0 = parseFloat(it.lash0); if (isFinite(l0)) b.lash0 = l0;
        });
      }
      return ok;
    };
  }

  /* ---------- واجهة الاستخدام ---------- */
  function repair(which) {
    var n = 0;
    bodies.forEach(function (b) {
      if (which !== undefined && which !== "all" && b.id !== which) return;
      if (b.broken || b.dmg > 0 || b.yielded) {
        if (b.yielded && b.lash0 >= 0) b.lash = b.lash0;
        b.broken = false; b.dmg = 0; b.yielded = false; b.str = null; n++;
      }
    });
    return n;
  }
  /* يقدّم العمر ساعات بالأحمال الحالية. يعيد قائمة القطع التي انكسرت بالكلل. */
  function age(hours) {
    var out = [];
    bodies.forEach(function (b) {
      if (b.broken || !b.str || !(b.str.rate > 0)) return;
      b.dmg = (b.dmg || 0) + b.str.rate * hours * 3600;
      if (b.dmg >= 1) { fail(b, "fatigue", b.str ? b.str.tooth : 0, props(b).su); out.push(b.id); }
      else b.str.lifeH = Math.max(0, 1 - b.dmg) / b.str.rate / 3600;
    });
    return out;
  }
  function weakest() {
    var w = null;
    bodies.forEach(function (b) { if (b.str && (!w || b.str.sf < w.str.sf)) w = b; });
    return w;
  }
  function fmtLife(h) { return !isFinite(h) ? L("غير محدود", "unlimited") : (h < 1 ? (h * 60).toFixed(1) + L(" د", " min") : (h < 1e4 ? h.toFixed(1) : h.toExponential(1)) + L(" س", " h")); }
  function kindText(k) { return k === "fracture" ? L("انكسر", "fractured") : (k === "fatigue" ? L("انكسر بالكلل", "failed by fatigue") : L("تشوّه دائماً", "yielded")); }

  window.mechStrength = {
    version: 1,
    get enabled() { return S.on; },
    set: function (v) { S.on = !!v; if (!S.on) bodies.forEach(function (b) { b.str = null; }); paintBtn(); },
    settings: function (o) { if (o) Object.keys(o).forEach(function (k) { if (k in S && typeof o[k] === typeof S[k]) S[k] = o[k]; }); return JSON.parse(JSON.stringify(S)); },
    stress: function (b) { return b && b.str ? b.str : null; },
    props: function (mat) { return PROPS[mat] || null; },
    events: function () { return EVENTS.slice(); },
    weakest: weakest, age: age, repair: repair
  };

  var btn = document.createElement("button");
  btn.type = "button"; btn.id = "zx-str";
  btn.style.cssText = "position:fixed;left:10px;bottom:164px;z-index:40;background:#b45309;color:#fff;border:1px solid #fbbf24;border-radius:20px;padding:10px 14px;font:600 13px system-ui;";
  function paintBtn() {
    btn.textContent = S.on ? L("🔬 إجهاد: تشغيل", "🔬 Stress: ON") : L("🔬 إجهاد: إيقاف", "🔬 Stress: OFF");
    btn.style.opacity = S.on ? "1" : "0.6";
  }
  btn.onclick = function () { window.mechStrength.set(!S.on); };
  paintBtn();
  if (document.body) document.body.appendChild(btn);

  /* ---------- لوحة صغيرة: عرض السن، تقديم العمر، إصلاح الكل ---------- */
  var box = document.createElement("div");
  box.style.cssText = "position:fixed;left:10px;bottom:212px;z-index:40;display:flex;gap:6px;align-items:center;background:rgba(15,23,42,.88);border:1px solid #fbbf24;border-radius:16px;padding:6px 10px;font:12px system-ui;color:#fde68a;";
  box.id = "zx-str-box";
  var lbl = document.createElement("span"), rng = document.createElement("input"), bAge = document.createElement("button"), bFix = document.createElement("button");
  rng.type = "range"; rng.min = "1"; rng.max = "40"; rng.step = "1"; rng.value = String(S.faceMm); rng.style.cssText = "width:70px";
  function paintLbl() { lbl.textContent = L("عرض السن ", "Face ") + S.faceMm + " mm"; }
  rng.oninput = function () { S.faceMm = parseFloat(rng.value) || 10; paintLbl(); };
  bAge.type = "button"; bAge.textContent = "⏩ +100" + L(" س", " h");
  bAge.onclick = function () { var f = age(100); if (f.length) banner = { at: Date.now(), kind: "fatigue", id: f[0], type: "", sigma: 0, limit: 0, aged: true }; };
  bFix.type = "button"; bFix.textContent = "🔧";
  bFix.onclick = function () { repair("all"); banner = null; };
  [bAge, bFix].forEach(function (x) { x.style.cssText = "background:#78350f;color:#fff;border:1px solid #fbbf24;border-radius:12px;padding:4px 8px;font:600 12px system-ui;"; });
  paintLbl();
  var kts = document.createElement("select");
  kts.style.cssText = "background:#78350f;color:#fff;border:1px solid #fbbf24;border-radius:12px;padding:4px;font:12px system-ui;max-width:130px";
  [[1, "عمود أملس", "Plain shaft"], [1.5, "كتف مدوّر", "Rounded shoulder"], [2.2, "كتف حاد", "Sharp shoulder"], [3, "مجرى خابور", "Keyseat"]].forEach(function (o) {
    var el = document.createElement("option"); el.value = String(o[0]); el.textContent = L(o[1], o[2]) + " ×" + o[0]; kts.appendChild(el);
  });
  kts.onchange = function () { S.shaftKts = parseFloat(kts.value) || 1; };
  var span = document.createElement("select");
  span.style.cssText = kts.style.cssText;
  [0, 50, 100, 200, 400].forEach(function (v) {
    var el = document.createElement("option"); el.value = String(v);
    el.textContent = v ? L("بين المحملين ", "Bearing span ") + v + " mm" : L("كلل العمود: إيقاف", "Shaft fatigue: off"); span.appendChild(el);
  });
  span.onchange = function () { S.spanMm = parseFloat(span.value) || 0; };
  box.style.flexWrap = "wrap"; box.style.maxWidth = "calc(100vw - 20px)";
  [lbl, rng, kts, span, bAge, bFix].forEach(function (x) { box.appendChild(x); });
  if (document.body) document.body.appendChild(box);

  if (typeof showProps === "function") {
    var _sp = showProps;
    showProps = function (b) {
      _sp(b);
      if (typeof pFields === "undefined" || !pFields) return;
      var p = props(b), box = document.createElement("div");
      if (!(b.mat in PROPS) && !(b.str || b.broken)) return;
      var t = L("حد الخضوع ", "Yield ") + p.sy + L(" · حد الشد ", " · Ultimate ") + p.su + " MPa";
      if (b.str) t += "\n" + L("إجهاد السن ", "Tooth ") + b.str.tooth.toFixed(1) + L(" · العمود ", " · Shaft ") + b.str.shaft.toFixed(1) + " MPa"
        + "\n" + L("معامل الأمان ", "Safety factor ") + (isFinite(b.str.sf) ? b.str.sf.toFixed(2) : "∞") + L(" · العمر ≈ ", " · Life ≈ ") + fmtLife(b.str.lifeH);
      if (b.dmg > 0) t += "\n" + L("الضرر التراكمي ", "Accumulated damage ") + (b.dmg * 100).toFixed(1) + "%";
      if (b.broken) t += "\n" + L("⛔ القطعة مكسورة", "⛔ Part is broken");
      box.textContent = t; box.style.cssText = "font-size:11px;opacity:.85;margin:4px 0;white-space:pre-line";
      pFields.appendChild(box);
      if (b.broken || b.dmg > 0 || b.yielded) {
        var rb = document.createElement("button"); rb.type = "button"; rb.textContent = L("🔧 إصلاح القطعة", "🔧 Repair part");
        rb.onclick = function () { repair(b.id); if (typeof showProps === "function") showProps(b); };
        pFields.appendChild(rb);
      }
    };
  }

  /* ---------- الرسم: حلقة لونية حول كل قطعة محمّلة + شارة آخر عطل ---------- */
  function ringColor(sf) { return sf < 1 ? "#ef4444" : (sf < 2 ? "#f97316" : (sf < 3 ? "#eab308" : "#22c55e")); }
  if (typeof draw === "function") {
    var _draw = draw;
    draw = function () {
      _draw();
      if (typeof ctx === "undefined" || !ctx) return;
      ctx.save(); ctx.textAlign = "center"; ctx.lineWidth = 3; ctx.font = "10px system-ui";
      for (var i = 0; i < bodies.length; i++) {
        var b = bodies[i], r = (b.size || 20) + 5;
        if (b.broken) {
          ctx.strokeStyle = "#ef4444"; ctx.lineWidth = 4; ctx.beginPath();
          ctx.moveTo(b.x - r * 0.7, b.y - r * 0.7); ctx.lineTo(b.x + r * 0.7, b.y + r * 0.7);
          ctx.moveTo(b.x + r * 0.7, b.y - r * 0.7); ctx.lineTo(b.x - r * 0.7, b.y + r * 0.7); ctx.stroke();
          continue;
        }
        if (!S.on || !b.str) continue;
        ctx.strokeStyle = ringColor(b.str.sf); ctx.lineWidth = 3;
        ctx.beginPath(); ctx.arc(b.x, b.y, r, 0, Math.PI * 2); ctx.stroke();
        if (S.labels && b.str.sf < 6) { ctx.fillStyle = ringColor(b.str.sf); ctx.fillText("SF " + b.str.sf.toFixed(1), b.x, b.y - r - 4); }
      }
      if (banner && Date.now() - banner.at < 6000) {
        ctx.fillStyle = "rgba(127,29,29,.92)"; ctx.fillRect(10, 10, Math.min(W - 20, 340), 28);
        ctx.fillStyle = "#fff"; ctx.font = "600 12px system-ui"; ctx.textAlign = "left";
        ctx.fillText("⚠ #" + banner.id + (banner.type ? " (" + banner.type + ")" : "") + " " + kindText(banner.kind) + (banner.limit ? ": " + banner.sigma.toFixed(0) + " / " + banner.limit + " MPa" : ""), 18, 28);
      }
      ctx.restore();
    };
  }
})();
'''

STRENGTH_TEST_JS = r'''const vm=require('vm'),fs=require('fs'),assert=require('assert'),path=require('path');
const read=f=>fs.readFileSync(path.join(__dirname,'..',f),'utf8'); const DT=1/120;
function scene(){
  const sb={console,W:800,H:600,bodies:[],uid:1,sel:null,drag:null}; sb.window=sb; sb.requestAnimationFrame=()=>{};
  const el=()=>({style:{},getContext:()=>({direction:''}),appendChild(){},set onclick(f){}});
  sb.document={createElement:el,getElementById:()=>null,body:{appendChild(){}}};
  sb.dist=(a,b,c,d)=>Math.hypot(c-a,d-b); sb.clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
  sb.isMotor=b=>b.type==='motor'||b.type==='dc_motor';
  sb.isRot=b=>['motor','dc_motor','gear','worm','bevel','ratchet','geneva','flywheel','pulley','coupling'].includes(b.type);
  sb.isBelt=b=>b.type==='belt'; sb.findBody=id=>sb.bodies.find(b=>b.id===id);
  sb.meshing=(a,c)=>Math.hypot(a.x-c.x,a.y-c.y)<a.size+c.size+8;
  sb.rackMesh=()=>false; sb.motorRpm=b=>b.rpm; sb.teethOf=r=>Math.max(6,Math.round(r/3.3)); sb.isDragging=()=>false;
  sb.mk=(type,x,y,o)=>Object.assign({id:sb.uid++,type,x,y,size:30,len:160,w:0,vx:0,vy:0,angle:0,ori:0,rpm:0},o||{});
  sb.step=dt=>{sb.bodies.forEach(b=>{if(sb.isMotor(b))b.w=b.rpm*2*Math.PI/60;if(sb.isRot(b))b.angle+=b.w*dt;});};
  sb.fieldsFor=()=>[]; sb.showProps=()=>{}; sb.pFields={appendChild(){}};
  sb.serialize=()=>({bodies:sb.bodies.map(b=>({type:b.type,x:b.x,y:b.y,size:b.size}))});
  sb.loadScene=s=>{sb.bodies=s.bodies.map(it=>sb.mk(it.type,it.x,it.y,{size:it.size}));return true;};
  sb.draw=()=>{}; 
  vm.createContext(sb);
  vm.runInContext(read('mech_dynamics.js'),sb); vm.runInContext('var MechDyn = window.MechDyn;',sb);
  vm.runInContext(read('mech_dyn_bridge.js'),sb); vm.runInContext(read('mech_strength.js'),sb);
  sb.mechStrength.settings({ toothKf: 1 });   // الاختبارات A–… على الإجهاد الاسمي؛ تركيز الإجهاد يُختبر وحده
  return sb;
}
const add=(sb,t,x,y,o)=>{const b=sb.mk(t,x,y,o);sb.bodies.push(b);return b;};
const run=(sb,sec)=>{for(let i=0;i<Math.round(sec/DT);i++)sb.step(DT);};
const near=(a,b,tol,l)=>{console.log('  ',l,(+a).toFixed(4),'expected',(+b).toFixed(4));assert(Math.abs(a-b)<=tol,l+' off: '+a+' vs '+b);};
// محرك قوي يدير ترساً محمّلاً بفرامل
function rig(mat,o){o=o||{};const sb=scene();
  const m=add(sb,'motor',200,300,{size:20,rpm:60,stall:o.stall||100});
  const g=add(sb,'gear',200+20+40+4,300,{size:40,mat:mat||'steel'});
  const br=add(sb,'brake',g.x,g.y,{size:20,state:false,tq:o.brake||20});
  return {sb,m,g,br};}


// يضبط عرض السن بحيث يبلغ إجهاد السن القيمة المطلوبة (الحمل نفسه، فالإجهاد ∝ 1/العرض). يعيد المشهد المضبوط بعد تشغيله.
function tuned(mat,target,sec,brake){ sec=sec||6; brake=brake||20; const probe=rig(mat,{brake}); probe.sb.mechStrength.settings({faceMm:1e6}); run(probe.sb,sec);
  const s1e6=probe.g.str.tooth; // عند عرض 1e6 مم الإجهاد صغير جداً لكن نسبي: σ·face ثابت
  const k=s1e6*1e6; const face=k/target; const r=rig(mat,{brake}); r.sb.mechStrength.settings({faceMm:face}); run(r.sb,sec); r.face=face; return r; }

{console.log('A) hook installed, module on'); const {sb}=rig(); assert(sb.mechStrength.enabled===true&&typeof sb.mechStrengthHook==='function');}

{console.log('B) tooth/shaft stress equal Lewis/torsion formulas from the measured load');
 const {sb,g}=rig('steel',{brake:5}); run(sb,6); const s=g.str; assert(s&&s.Ft>0);
 const z=sb.teethOf(40), m=2*40/z, y=Math.min(.17,Math.max(.04,.154-.912/z)), V=Math.abs(g.w)*40/1000, Kv=(6.1+V)/6.1;
 near(s.tooth,Kv*s.Ft/(10*m*Math.PI*y),1e-6,'sigma tooth');
 near(s.Ft,5/0.040,5/0.040*0.03,'Ft = Tbrake / R (static holding)');
 near(s.shaft,Math.sqrt(3)*16*(s.T*1000)/(Math.PI*Math.pow(.3*2*40,3)),1e-6,'sigma shaft');
}

{ const k = tuned('steel',320,6,5); const life = k.g.str.lifeH; k.sb.mechStrength.settings({ toothKf: 1.5 }); run(k.sb, 1/120);
 assert(k.g.broken || (k.g.str.lifeH < life && Math.abs(k.g.str.toothF / k.g.str.tooth - 1.5) < 1e-9), 'tooth stress concentration shortens life'); }

{ const k = tuned('steel',320,6,5); k.sb.mechStrength.settings({ toothKf: 1 }); run(k.sb, 1/120); const life = k.g.str.lifeH; assert(k.g.str.bend === 0, 'shaft fatigue off by default');
 k.sb.mechStrength.settings({ spanMm: 400, shaftKts: 3 }); run(k.sb, 1/120);
 assert(k.g.broken || (k.g.str.bend > 0 && k.g.str.lifeH <= life), 'shaft bending fatigue never lengthens life'); }

{console.log('C) stress scales 1/face; same load breaks nylon but not steel');
 const a=tuned('steel',100), b=tuned('steel',200); near(b.g.str.tooth/a.g.str.tooth,2,0.06,'sigma ratio when face halves');
 const st=tuned('steel',250); assert(!st.g.broken,'steel at 250 MPa intact'); console.log('   steel sf',st.g.str.sf.toFixed(2));
 const ny=tuned('nylon',200); assert(ny.g.broken===true,'nylon at 200 MPa (su=80) fractures'); assert(ny.sb.mechStrength.events()[0].kind==='fracture');
}

{console.log('D) a broken gear stops transmitting and leaves the live group');
 const ny=tuned('nylon',200); assert(ny.g.broken); run(ny.sb,2); assert(Math.abs(ny.g.w)<1e-9,'w=0');
 const comps=ny.sb.mechDyn.components(); assert(comps.every(c=>c.bodies.indexOf(ny.g)<0),'not simulated');
}

{console.log('E) fatigue: needs rotation; finite life above endurance, none below; age() fast-forwards');
 const r=tuned('steel',320,6,5); assert(!r.g.broken&&Math.abs(r.g.w)>1,'gear turning under load'); const L0=r.g.str.lifeH;
 console.log('   sigma',r.g.str.tooth.toFixed(0),'w',r.g.w.toFixed(2),'life h',L0.toFixed(1)); assert(L0>10&&L0<1e4,'life of a few hundred hours');
 assert(r.sb.mechStrength.age(L0*0.5).length===0&&!r.g.broken); assert(r.g.dmg>0.4&&r.g.dmg<0.6,'damage ~0.5: '+r.g.dmg);
 assert(r.sb.mechStrength.age(L0).length===1&&r.g.broken); assert(r.sb.mechStrength.events().pop().kind==='fatigue');
 const q=tuned('steel',60,6,5); assert(q.g.str.lifeH===Infinity,'infinite life under Se'); assert(q.sb.mechStrength.age(1e9).length===0&&!q.g.broken);
 const a=tuned('steel',260,6,5), b=tuned('steel',360,6,5); assert(b.g.str.lifeH<a.g.str.lifeH/10,'S-N steep: '+a.g.str.lifeH.toExponential(1)+' vs '+b.g.str.lifeH.toExponential(1));
 // حمل ساكن (ترس موقوف) لا يُجهد بالكلل رغم الإجهاد العالي
 const st=tuned('steel',320,6,20); assert(st.g.str.lifeH>1e6,'stalled gear: practically no fatigue cycles');
}

{console.log('F) yield without fracture widens backlash once; repair restores');
 const r=tuned('copper',110); near(r.g.str.tooth,110,4,'sigma'); assert(r.g.yielded&&!r.g.broken,'yielded'); assert(r.g.lash>=1,'lash '+r.g.lash);
 assert(r.sb.mechStrength.events().filter(e=>e.kind==='yield').length===1,'one yield event');
 assert(r.sb.mechStrength.repair('all')===1&&!r.g.yielded&&r.g.lash<0.5,'repaired');
}

{console.log('G) brittle cast iron breaks at yield; aluminium at the same stress does not');
 assert(tuned('cast_iron',210).g.broken===true,'cast iron 210>200 breaks'); const al=tuned('aluminum',210); assert(!al.g.broken,'aluminium 210<275'); console.log('   al sf',al.g.str.sf.toFixed(2));
}

{console.log('H) off switch'); const r=rig('nylon',{brake:20}); r.sb.mechStrength.settings({faceMm:0.01}); r.sb.mechStrength.set(false); run(r.sb,6); assert(!r.g.broken&&!r.g.str);}

{console.log('I) save/load keeps damage, yield, broken');
 const r=rig('steel',{brake:5}); r.g.dmg=0.4; r.g.yielded=true; r.g.lash0=0.2; const j=JSON.parse(JSON.stringify(r.sb.serialize()));
 assert(j.bodies[1].dmg===0.4&&j.bodies[1].yielded===true); r.g.broken=true; const j2=JSON.parse(JSON.stringify(r.sb.serialize())); assert(j2.bodies[1].broken===true);
 r.sb.loadScene(j2); const b=r.sb.bodies[1]; assert(b.broken===true&&b.dmg===0.4&&b.yielded===true);
}
{console.log('J) light load: default scale never fails and has tiny stress'); const sb=scene(); add(sb,'motor',200,300,{size:20,rpm:60,stall:0.1}); const g=add(sb,'gear',264,300,{size:40}); run(sb,20); assert(!g.broken); if(g.str) assert(g.str.sigma<1,'sigma '+g.str.sigma);}
{console.log('K) the hook never throws on odd edges'); const sb=scene(); sb.mechStrengthHook(null,null); sb.mechStrengthHook({a:{},c:{}},{}); }

{console.log('L) overlay draws rings, labels, X for broken and the banner without throwing');
 const calls=[]; const rec=n=>(...a)=>{calls.push(n)}; 
 const r=tuned('nylon',200); const sb=r.sb; // نايلون مكسور
 sb.ctx={save:rec('save'),restore:rec('restore'),beginPath:rec('bp'),arc:rec('arc'),moveTo:rec('mv'),lineTo:rec('ln'),stroke:rec('st'),fillText:rec('ft'),fillRect:rec('fr')};
 sb.draw(); assert(calls.includes('mv')&&calls.includes('ln'),'X drawn for the broken gear'); assert(calls.includes('fr'),'banner drawn');
 const ok=tuned('steel',250); const c2=[]; ok.sb.ctx={save(){},restore(){},beginPath(){c2.push('bp')},arc(){c2.push('arc')},moveTo(){},lineTo(){},stroke(){},fillText(t){c2.push('t:'+t)},fillRect(){}};
 ok.sb.draw(); assert(c2.includes('arc')&&c2.some(x=>/^t:SF /.test(x)),'ring and SF label for a loaded gear: '+c2.join());
}
console.log('ALL STRENGTH TESTS PASSED');
'''


def read_file(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def write_file(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def find_matching_paren(s, i):
    """i = فهرس '(' ، يرجع فهرس ')' المقابل مع تجاهل النصوص بين علامتي اقتباس."""
    depth = 0
    in_str = False
    j = i
    n = len(s)
    while j < n:
        c = s[j]
        if in_str:
            if c == "\\":
                j += 2
                continue
            if c == '"':
                in_str = False
        else:
            if c == '"':
                in_str = True
            elif c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    return j
        j += 1
    return -1


def patch_main_screen():
    if not os.path.isfile(MAIN_SCREEN):
        print("   ! MainScreen.kt غير موجود:", MAIN_SCREEN)
        return
    text = read_file(MAIN_SCREEN)
    if "MechSimulatorActivity" in text:
        print("   = MainScreen.kt (الزر موجود مسبقاً)")
        return

    pos = text.find(ELEC_AR)
    if pos < 0:
        pos = text.find(ELEC_EN)
    if pos < 0:
        print("   ! MainScreen.kt: لم أجد عنصر 'مختبر الإلكترونيات' - أضف الزر يدوياً")
        return

    start = text.rfind("DropdownMenuItem(", 0, pos)
    if start < 0 or pos - start > 1000:
        print("   ! MainScreen.kt: لم أجد DropdownMenuItem حول عنصر الإلكترونيات - أضف الزر يدوياً")
        return

    end = find_matching_paren(text, start + len("DropdownMenuItem"))
    if end < 0:
        print("   ! MainScreen.kt: تعذر تحديد نهاية DropdownMenuItem - أضف الزر يدوياً")
        return

    block = text[start:end + 1]
    if "CircuitSimulatorActivity" not in block:
        print("   ! MainScreen.kt: عنصر الإلكترونيات لا يفتح CircuitSimulatorActivity مباشرة - أضف الزر يدوياً")
        return

    new_block = (block.replace(ELEC_AR, MECH_AR)
                      .replace(ELEC_EN, MECH_EN)
                      .replace("CircuitSimulatorActivity", "MechSimulatorActivity"))
    new_block = re.sub(r"Icons\.(Filled|Default)\.[A-Za-z]+", "Icons.Filled.Build", new_block)

    line_start = text.rfind("\n", 0, start) + 1
    indent = re.match(r"[ \t]*", text[line_start:]).group(0)
    text = text[:end + 1] + "\n" + indent + new_block + text[end + 1:]

    if "Icons.Filled.Build" in new_block and "import androidx.compose.material.icons.filled.Build" not in text:
        m = re.search(r"^import .*$", text, re.M)
        if m:
            text = text[:m.start()] + "import androidx.compose.material.icons.filled.Build\n" + text[m.start():]

    write_file(MAIN_SCREEN, text)
    print("   + MainScreen.kt (تمت إضافة زر المختبر الميكانيكي)")


def patch_manifest():
    if not os.path.isfile(MANIFEST):
        print("   ! AndroidManifest.xml غير موجود:", MANIFEST)
        return
    text = read_file(MANIFEST)
    if "MechSimulatorActivity" in text:
        print("   = AndroidManifest.xml (النشاط مسجل مسبقاً)")
        return

    anchor = text.find("CircuitSimulatorActivity")
    if anchor >= 0:
        tag_start = text.rfind("<activity", 0, anchor)
        tag_end = text.find(">", anchor)
        if tag_start >= 0 and tag_end >= 0:
            if text[tag_end - 1] == "/":
                block_end = tag_end + 1
            else:
                close = text.find("</activity>", tag_end)
                block_end = close + len("</activity>") if close >= 0 else -1
            if block_end > 0:
                block = text[tag_start:block_end]
                new_block = block.replace("CircuitSimulatorActivity", "MechSimulatorActivity")
                line_start = text.rfind("\n", 0, tag_start) + 1
                indent = re.match(r"[ \t]*", text[line_start:]).group(0)
                text = text[:block_end] + "\n" + indent + new_block + text[block_end:]
                write_file(MANIFEST, text)
                print("   + AndroidManifest.xml (تم تسجيل النشاط)")
                return

    close_app = text.find("</application>")
    if close_app >= 0:
        text = text[:close_app] + DEFAULT_ACTIVITY_BLOCK + "    " + text[close_app:]
        write_file(MANIFEST, text)
        print("   + AndroidManifest.xml (تم تسجيل النشاط قبل </application>)")
    else:
        print("   ! AndroidManifest.xml: لم أجد </application> - سجّل النشاط يدوياً")



# ==============================================================================
# MECH ENGINEERING DESK V2: أدوات تحليل ميكانيكي مستقلة داخل الورشة
# لا تعتمد على أي ملف إلكتروني أو دائرة كهربائية.
# ==============================================================================
MECH_ADVANCED_CSS = r'''
#mechAdvOpen{position:fixed;left:10px;bottom:124px;z-index:48;background:#0f766e;color:#fff;border:1px solid #5eead4;border-radius:22px;padding:10px 14px;font-weight:700;box-shadow:0 5px 20px #0006}
#mechAdvShade{position:fixed;inset:0;z-index:110;background:#020617dd;display:none;align-items:center;justify-content:center;padding:10px;box-sizing:border-box}
#mechAdvPanel{width:min(980px,100%);height:min(92vh,900px);overflow:auto;background:#0b1220;color:#e5eefb;border:1px solid #334155;border-radius:18px;box-shadow:0 20px 70px #000a;font:14px system-ui,sans-serif;direction:rtl}
#mechAdvPanel *{box-sizing:border-box}#mechAdvHead{position:sticky;top:0;z-index:2;background:#111c30;padding:12px 15px;display:flex;align-items:center;gap:10px;border-bottom:1px solid #334155}
#mechAdvHead strong{font-size:17px;flex:1}#mechAdvClose{background:#7f1d1d;color:white;border:0;border-radius:9px;padding:8px 13px}
#mechAdvTabs{display:flex;gap:6px;overflow:auto;padding:10px;border-bottom:1px solid #26364c}
#mechAdvTabs button{white-space:nowrap;background:#17263c;color:#cbd5e1;border:1px solid #334155;border-radius:10px;padding:8px 12px}
#mechAdvTabs button.active{background:#0f766e;color:white;border-color:#5eead4}
#mechAdvBody{padding:14px}.ma-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px}
.ma-field{display:flex;flex-direction:column;gap:5px;color:#cbd5e1}.ma-field input,.ma-field select{width:100%;min-width:0;background:#111c30;color:#f8fafc;border:1px solid #475569;border-radius:8px;padding:9px;font:inherit}
.ma-actions{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0}.ma-actions button{background:#0f766e;color:white;border:0;border-radius:9px;padding:10px 15px;font-weight:700}
.ma-result{background:#111c30;border:1px solid #334155;border-radius:12px;padding:12px;margin-top:12px;line-height:1.8;overflow-wrap:anywhere}
.ma-result .big{font-size:20px;color:#5eead4;font-weight:800}.ma-result .warn{color:#fbbf24}.ma-formula{color:#94a3b8;font-size:12px;margin-top:8px}
#maVibCanvas{width:100%;height:220px;background:#07101e;border:1px solid #334155;border-radius:10px;display:block;margin-top:12px}
.ma-note{color:#94a3b8;font-size:12px;line-height:1.7;margin-top:12px}
@media(max-width:520px){#mechAdvPanel{height:96vh;border-radius:12px}#mechAdvBody{padding:10px}.ma-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.ma-field input{padding:8px}}
'''

MECH_ADVANCED_JS = r'''/* MECH ENGINEERING DESK V2 — mechanical-only calculators and vibration solver */
(function(){
 'use strict';
 if(document.getElementById('mechAdvOpen')) return;
 var tabs=[['bearing','عمر المحامل'],['shaft','الأعمدة'],['beam','العارضات'],['buckling','انبعاج الأعمدة'],['vibration','الاهتزازات'],['hydraulic','الهيدروليك'],['thermal','التمدد الحراري']];
 var active='bearing',shade,panel,body,wasPaused=true;
 function el(tag,attrs,html){var n=document.createElement(tag),k;for(k in (attrs||{}))if(Object.prototype.hasOwnProperty.call(attrs,k))n.setAttribute(k,attrs[k]);if(html!==undefined)n.innerHTML=html;return n;}
 function field(id,label,value,unit,step){return '<label class="ma-field">'+label+(unit?' ('+unit+')':'')+'<input id="ma_'+id+'" type="number" step="'+(step||'any')+'" value="'+value+'"></label>';}
 function val(id){var n=Number(document.getElementById('ma_'+id).value);return isFinite(n)?n:NaN;}
 function fmt(x,d){return isFinite(x)?x.toLocaleString('en-US',{maximumFractionDigits:d===undefined?3:d}):'—';}
 function out(html){var r=document.getElementById('maResult');if(r)r.innerHTML=html;}
 function render(){
  var h='';
  if(active==='bearing') h='<h3>حساب العمر الاسمي للمحمل (ISO 281 – نموذج أساسي)</h3><div class="ma-grid">'+field('C','السعة الديناميكية C','25','kN')+field('P','الحمل المكافئ P','5','kN')+field('n','سرعة الدوران','1500','rpm')+'<label class="ma-field">نوع المحمل<select id="ma_type"><option value="3">كرات (p = 3)</option><option value="3.333333">بكرات (p = 10/3)</option></select></label>'+field('a1','معامل الاعتمادية a₁','1','—')+'</div><div class="ma-actions"><button data-calc="bearing">احسب العمر</button></div><div class="ma-result" id="maResult">أدخل قيم المحمل والحمل.</div><p class="ma-note">الحساب يعطي العمر الأساسي L10 المعدل بعامل الاعتمادية المدخل. لا يشمل التلوث أو سوء التشحيم أو عدم المحاذاة أو الصدمات إلا إذا عُكست في الحمل المكافئ أو معاملات مناسبة.</p>';
  else if(active==='shaft') h='<h3>تحليل عمود دائري مصمت تحت الانحناء والليّ</h3><div class="ma-grid">'+field('T','عزم الليّ','120','N·m')+field('M','عزم الانحناء','80','N·m')+field('d','قطر العمود','25','mm')+field('Sy','مقاومة الخضوع','250','MPa')+field('G','معامل القص','79','GPa')+field('L','طول العمود','500','mm')+'</div><div class="ma-actions"><button data-calc="shaft">احسب الإجهاد والالتواء</button></div><div class="ma-result" id="maResult">يعرض الإجهاد المكافئ ومعامل الأمان وزاوية الالتواء.</div><p class="ma-note">يفترض مقطعاً دائرياً مصمتاً ومادة متجانسة وسلوكاً مرناً خطياً؛ لا يغطي تركيز الإجهاد عند المجاري والكتوف أو الانبعاج الجانبي.</p>';
  else if(active==='beam') h='<h3>عارضة بسيطة الارتكاز وحمل مركزي</h3><div class="ma-grid">'+field('P','الحمل المركزي','1000','N')+field('L','البحر','1000','mm')+field('E','معامل يونغ','200','GPa')+field('I','عزم المساحة الثاني I','80000','mm⁴')+field('c','بعد أبعد ليف عن المحور','10','mm')+'</div><div class="ma-actions"><button data-calc="beam">احسب الهبوط والإجهاد</button></div><div class="ma-result" id="maResult">نموذج عارضة بسيطة الارتكاز بحمل نقطي في المنتصف.</div><p class="ma-note">المعادلات: δmax = PL³/(48EI)، و Mmax = PL/4. لا تنطبق على شروط إسناد أو تحميل مختلفة.</p>';
  else if(active==='buckling') h='<h3>حمل أويلر الحرج للانبعاج</h3><div class="ma-grid">'+field('E','معامل يونغ','200','GPa')+field('I','عزم المساحة الثاني I','50000','mm⁴')+field('L','الطول غير المدعم','1200','mm')+'<label class="ma-field">معامل الطول الفعال K<select id="ma_K"><option value="1">مفصل–مفصل (1.0)</option><option value="0.5">مثبت–مثبت (0.5)</option><option value="2">مثبت–حر (2.0)</option><option value="0.699">مثبت–مفصل (0.699)</option></select></label></div><div class="ma-actions"><button data-calc="buckling">احسب الحمل الحرج</button></div><div class="ma-result" id="maResult">استخدم I حول المحور الأضعف للمقطع.</div><p class="ma-note">معادلة أويلر مناسبة للأعمدة النحيفة المرنة. لا تستخدم وحدها للأعمدة القصيرة أو المتوسطة أو عند وجود لا مركزية كبيرة.</p>';
  else if(active==='vibration') h='<h3>محاكاة اهتزاز كتلة–نابض–مخمّد (درجة حرية واحدة)</h3><div class="ma-grid">'+field('mass','الكتلة','10','kg')+field('stiff','صلابة النابض','2000','N/m')+field('damp','التخميد اللزج','35','N·s/m')+field('force','سعة القوة','20','N')+field('freq','تردد القوة','2','Hz')+field('duration','مدة المحاكاة','8','s')+'</div><div class="ma-actions"><button data-calc="vibration">شغّل المحاكاة</button></div><div class="ma-result" id="maResult">حل عددي زمني بمعادلة الحركة الخطية.</div><canvas id="maVibCanvas" width="900" height="260"></canvas><p class="ma-note">النموذج SDOF خطي: mẍ + cẋ + kx = F₀ sin(2πft). لا يمثل احتكاك كولوم أو لاخطية النابض أو عدة درجات حرية.</p>';
  else if(active==='hydraulic') h='<h3>قوة الأسطوانة الهيدروليكية</h3><div class="ma-grid">'+field('pressure','ضغط التشغيل','160','bar')+field('bore','قطر المكبس','80','mm')+field('rod','قطر القضيب','35','mm')+field('eta','الكفاءة الميكانيكية','0.9','0–1')+'</div><div class="ma-actions"><button data-calc="hydraulic">احسب قوة الدفع والسحب</button></div><div class="ma-result" id="maResult">يحسب القوة النظرية بعد معامل الكفاءة المدخل.</div><p class="ma-note">لا يشمل هبوط الضغط في الأنابيب والصمامات أو الاحتكاك المتغير أو حدود ضغط الأسطوانة الفعلية.</p>';
  else h='<h3>التمدد الحراري الخطي</h3><div class="ma-grid">'+field('alpha','معامل التمدد الخطي','12','µm/(m·°C)')+field('length','الطول الأصلي','2000','mm')+field('deltaT','فرق الحرارة','60','°C')+'</div><div class="ma-actions"><button data-calc="thermal">احسب التغير في الطول</button></div><div class="ma-result" id="maResult">يفترض تمدداً حراً منتظماً وخواصاً ثابتة.</div>';
  body.innerHTML=h;
 }
 function calculate(kind){var r,pi=Math.PI;
  if(kind==='bearing'){var C=val('C'),P=val('P'),n=val('n'),p=Number(document.getElementById('ma_type').value),a=val('a1');if(!(C>0&&P>0&&n>0&&a>0))return out('<span class="warn">تحقق من أن C وP وn وa₁ موجبة.</span>');var rev=Math.pow(C/P,p)*a,hrs=rev*1e6/(60*n);r='<div class="big">L10h = '+fmt(hrs,1)+' ساعة</div>العمر بالمليون دورة: '+fmt(rev,3)+'<div>الأس: p = '+p+'</div><div class="ma-formula">L10 = a₁(C/P)^p × 10⁶ دورة</div>';}
  else if(kind==='shaft'){var T=val('T')*1000,M=val('M')*1000,d=val('d'),Sy=val('Sy'),G=val('G')*1000,L=val('L');if(!(d>0&&Sy>0&&G>0&&L>=0))return out('<span class="warn">أدخل أبعاداً وخواص مادة موجبة.</span>');var sb=32*M/(pi*Math.pow(d,3)),st=16*T/(pi*Math.pow(d,3)),vm=Math.sqrt(sb*sb+3*st*st),fos=Sy/Math.max(vm,1e-30),J=pi*Math.pow(d,4)/32,tw=T*L/(J*G);r='<div class="big">إجهاد فون ميزس = '+fmt(vm,2)+' MPa</div>إجهاد الانحناء: '+fmt(sb,2)+' MPa<br>إجهاد القص: '+fmt(st,2)+' MPa<br>معامل الأمان ضد الخضوع: '+fmt(fos,2)+'<br>زاوية الالتواء: '+fmt(tw*180/pi,4)+'°<div class="ma-formula">σb=32M/πd³ · τ=16T/πd³ · σv=√(σb²+3τ²)</div>'+(fos<1?'<p class="warn">تحذير: الإجهاد المكافئ يتجاوز مقاومة الخضوع المدخلة.</p>':'');}
  else if(kind==='beam'){var P=val('P'),L=val('L'),E=val('E')*1000,I=val('I'),c=val('c');if(!(P>=0&&L>0&&E>0&&I>0&&c>0))return out('<span class="warn">تحقق من القيم المدخلة.</span>');var delta=P*Math.pow(L,3)/(48*E*I),moment=P*L/4,sigma=moment*c/I;r='<div class="big">الهبوط الأقصى = '+fmt(delta,4)+' mm</div>عزم الانحناء الأقصى: '+fmt(moment,2)+' N·mm<br>إجهاد الانحناء الأقصى: '+fmt(sigma,2)+' MPa<div class="ma-formula">δmax=PL³/(48EI)</div>';}
  else if(kind==='buckling'){var E2=val('E')*1000,I2=val('I'),L2=val('L'),K=Number(document.getElementById('ma_K').value);if(!(E2>0&&I2>0&&L2>0))return out('<span class="warn">تحقق من E وI وL.</span>');var cr=pi*pi*E2*I2/Math.pow(K*L2,2);r='<div class="big">Pcr = '+fmt(cr,1)+' N ('+fmt(cr/1000,3)+' kN)</div>الطول الفعال KL = '+fmt(K*L2,1)+' mm<div class="ma-formula">Pcr = π²EI/(KL)²</div>';}
  else if(kind==='hydraulic'){var pr=val('pressure'),b=val('bore'),rod=val('rod'),eta=val('eta');if(!(pr>0&&b>0&&rod>=0&&rod<b&&eta>0&&eta<=1))return out('<span class="warn">تأكد من الضغط والأقطار والكفاءة (0–1).</span>');var A1=pi*b*b/4,A2=pi*(b*b-rod*rod)/4,press=pr*0.1;r='<div class="big">قوة الدفع = '+fmt(press*A1*eta/1000,2)+' kN</div>قوة السحب = '+fmt(press*A2*eta/1000,2)+' kN<br>مساحة المكبس: '+fmt(A1,1)+' mm²<br>المساحة الحلقية: '+fmt(A2,1)+' mm²<div class="ma-formula">F = P × A × η</div>';}
  else if(kind==='thermal'){var al=val('alpha'),ll=val('length'),dt=val('deltaT');if(!(al>=0&&ll>=0&&isFinite(dt)))return out('<span class="warn">تحقق من المدخلات.</span>');var dl=al*1e-6*ll*dt;r='<div class="big">ΔL = '+fmt(dl,4)+' mm</div>الطول النهائي: '+fmt(ll+dl,4)+' mm<div class="ma-formula">ΔL = α L ΔT</div>';}
  out(r);
 }
 function simulate(){var m=val('mass'),k=val('stiff'),c=val('damp'),F=val('force'),f=val('freq'),dur=val('duration');if(!(m>0&&k>0&&c>=0&&dur>0&&dur<=30&&f>=0&&F>=0))return out('<span class="warn">تحقق من المدخلات. مدة المحاكاة بين 0 و30 ثانية.</span>');var dt=0.002,steps=Math.min(15000,Math.ceil(dur/dt)),x=0,v=0,t=0,max=0,arr=[],wn=Math.sqrt(k/m),zeta=c/(2*Math.sqrt(k*m));
  function acc(tt,xx,vv){return (F*Math.sin(2*Math.PI*f*tt)-c*vv-k*xx)/m;}
  for(var i=0;i<=steps;i++){if(i%Math.max(1,Math.floor(steps/900))===0)arr.push([t,x]);max=Math.max(max,Math.abs(x));var a1=v,b1=acc(t,x,v),a2=v+b1*dt/2,b2=acc(t+dt/2,x+a1*dt/2,v+b1*dt/2),a3=v+b2*dt/2,b3=acc(t+dt/2,x+a2*dt/2,v+b2*dt/2),a4=v+b3*dt,b4=acc(t+dt,x+a3*dt,v+b3*dt);x+=dt*(a1+2*a2+2*a3+a4)/6;v+=dt*(b1+2*b2+2*b3+b4)/6;t+=dt;if(!isFinite(x)||!isFinite(v))break;}
  var cvs=document.getElementById('maVibCanvas'),ctx=cvs.getContext('2d'),W=cvs.width,H=cvs.height;ctx.clearRect(0,0,W,H);ctx.strokeStyle='#334155';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(35,H/2);ctx.lineTo(W-10,H/2);ctx.stroke();ctx.strokeStyle='#2dd4bf';ctx.lineWidth=2;ctx.beginPath();for(var j=0;j<arr.length;j++){var px=35+(W-50)*arr[j][0]/dur,py=H/2-arr[j][1]/Math.max(max,0.000001)*(H*0.42);if(j===0)ctx.moveTo(px,py);else ctx.lineTo(px,py);}ctx.stroke();ctx.fillStyle='#cbd5e1';ctx.font='14px sans-serif';ctx.fillText('الإزاحة (m)',42,20);ctx.fillText('الزمن: '+fmt(dur,2)+' s',W-150,20);
  out('<div class="big">أقصى إزاحة = '+fmt(max*1000,3)+' mm</div>التردد الطبيعي: '+fmt(wn/(2*Math.PI),3)+' Hz<br>نسبة التخميد ζ = '+fmt(zeta,4)+' ('+(zeta<1?'تحت التخميد':(zeta===1?'تخميد حرج':'فوق التخميد'))+')<br>عدد خطوات التكامل: '+steps+'<div class="ma-formula">تكامل RK4 بخطوة زمنية 2 ms؛ الرسم يوضح الإزاحة الزمنية.</div>');
 }
 function open(){shade.style.display='flex';wasPaused=(typeof paused==='undefined')?true:!!paused;if(!wasPaused&&typeof togglePause==='function'){try{togglePause();}catch(e){}}}
 function close(){shade.style.display='none';if(!wasPaused&&typeof paused!=='undefined'&&paused&&typeof togglePause==='function'){try{togglePause();}catch(e){}}}
 var btn=el('button',{id:'mechAdvOpen',type:'button'},'🛠 التحليل الهندسي');btn.onclick=open;document.body.appendChild(btn);
 shade=el('div',{id:'mechAdvShade'});panel=el('div',{id:'mechAdvPanel'});panel.innerHTML='<div id="mechAdvHead"><strong>🛠 مكتب التحليل الميكانيكي المتقدم</strong><button id="mechAdvClose">إغلاق ✕</button></div><div id="mechAdvTabs"></div><div id="mechAdvBody"></div>';shade.appendChild(panel);document.body.appendChild(shade);body=document.getElementById('mechAdvBody');
 var tabHost=document.getElementById('mechAdvTabs');tabs.forEach(function(t){var b=el('button',{type:'button','data-tab':t[0]},t[1]);b.onclick=function(){active=t[0];drawTabs();render();};tabHost.appendChild(b);});
 function drawTabs(){var bs=tabHost.querySelectorAll('button');for(var i=0;i<bs.length;i++)bs[i].className=bs[i].getAttribute('data-tab')===active?'active':'';}
 document.getElementById('mechAdvClose').onclick=close;shade.addEventListener('click',function(e){if(e.target===shade)close();});body.addEventListener('click',function(e){var k=e.target&&e.target.getAttribute('data-calc');if(k){if(k==='vibration')simulate();else calculate(k);}});
 drawTabs();render();
 window.MechEngineeringDesk={version:2,calculate:calculate,simulate:simulate,close:close};
})();
'''

MECH_ADVANCED_TEST_JS = r'''const fs=require('fs'),vm=require('vm'),assert=require('assert');
const js=fs.readFileSync(process.argv[2],'utf8');
assert(js.indexOf('bearing')>=0&&js.indexOf('buckling')>=0&&js.indexOf('vibration')>=0);
assert(js.indexOf('Math.pow(C/P,p)')>=0);assert(js.indexOf('Math.sqrt(sb*sb+3*st*st)')>=0);
assert(js.indexOf('pi*pi*E2*I2')>=0);assert(js.indexOf('F = P × A × η')>=0);
assert(!/CircuitSimulator|SPICE|FDTD|electronics/i.test(js));
new vm.Script(js);console.log('MECH ENGINEERING DESK TESTS PASSED');
'''

def install_mech_advanced(html):
    # إضافة مكتب التحليل الميكانيكي فقط إلى واجهة المختبر.
    if html.count('</body>') != 1 or html.count('</head>') != 1:
        print('   ! مكتب التحليل الميكانيكي: تعذر تحديد موضع الإدراج')
        return html
    html=html.replace('</head>','<link rel="stylesheet" href="mech_advanced.css">\n</head>')
    html=html.replace('</body>','<script src="mech_advanced.js"></script>\n</body>')
    return html


# ==============================================================================
# MECH PRO SUITE V3 — محركات ميكانيكية متقدمة مستقلة
# ==============================================================================
MECH_PRO_CSS = r"""#mechProOpen{font-family:system-ui;box-shadow:0 5px 20px #0007}#mechProShade input{width:100%;min-width:0;padding:8px;border:1px solid #475569;border-radius:8px;background:#111c30;color:#fff;margin-top:4px}#mechProShade label{display:flex;flex-direction:column;color:#cbd5e1}#mechProShade button{cursor:pointer}"""
MECH_PRO_JS = r"""/* MECH PRO SUITE V3 — mechanical engineering only; SI units unless stated. */
(function(g){'use strict';
const PI=Math.PI, finite=(...x)=>x.every(Number.isFinite), pos=(x,n)=>{if(!Number.isFinite(x)||x<=0)throw Error((n||'القيمة')+' يجب أن تكون موجبة');return x;};
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
function solve(A,b){let n=b.length,M=A.map((r,i)=>r.slice().concat([b[i]]));for(let k=0;k<n;k++){let p=k;for(let i=k+1;i<n;i++)if(Math.abs(M[i][k])>Math.abs(M[p][k]))p=i;if(Math.abs(M[p][k])<1e-12)throw Error('النظام المفروض غير مستقر أو غير مقيد بما يكفي');[M[k],M[p]]=[M[p],M[k]];let q=M[k][k];for(let j=k;j<=n;j++)M[k][j]/=q;for(let i=0;i<n;i++)if(i!==k){q=M[i][k];for(let j=k;j<=n;j++)M[i][j]-=q*M[k][j];}}return M.map(r=>r[n]);}
function planetary({sun,ring,carrierRPM,sunRPM,ringRPM,torqueIn=1,efficiency=.97}){pos(sun,'عدد أسنان الشمس');pos(ring,'عدد أسنان الحلقة');if(ring<=sun)throw Error('عدد أسنان الحلقة يجب أن يتجاوز الشمس');let ratio=(sun+ring);let c=(sun*sunRPM+ring*ringRPM)/ratio;if(Number.isFinite(carrierRPM)&&carrierRPM!==null)c=carrierRPM;let s=(ratio*c-ring*ringRPM)/sun;let r=(ratio*c-sun*s)/ring;let power=torqueIn*2*PI*Math.abs(sunRPM)/60;return {sunRPM:s,ringRPM:r,carrierRPM:c,willisResidual:sun*(s-c)+ring*(r-c),inputPowerW:power,estimatedOutputPowerW:power*efficiency,efficiency};}
function gearStrength({Ft,module,z,width,Y=.32,allowable=180,Ko=1,Kv=1,Ks=1}){pos(Ft,'قوة السن');pos(module,'الموديول');pos(z,'عدد الأسنان');pos(width,'عرض السن');let sigma=Ft*Ko*Kv*Ks/(width*module*Y);return {bendingMPa:sigma,allowableMPa:allowable,safetyFactor:allowable/sigma,rootDiameter:module*(z-2.5),pitchDiameter:module*z,warning:sigma>allowable?'تجاوز الإجهاد المسموح وفق المدخلات':'ضمن الإجهاد المسموح وفق النموذج'};}
function beltDrive({d1,d2,center,v,mu,wrapAngle=null,tension1,tension2,powerW=null}){[d1,d2,center,v,mu,tension1,tension2].forEach((x,i)=>pos(x,['قطر1','قطر2','المسافة','السرعة','معامل الاحتكاك','شد الجانب المشدود','شد الجانب المرتخي'][i]));let a=wrapAngle===null?PI-2*Math.asin(clamp((d2-d1)/(2*center),-1,1)):wrapAngle;let ratio=tension1/tension2,cap=Math.exp(mu*a);return {wrapAngleRad:a,wrapAngleDeg:a*180/PI,tensionRatio:ratio,frictionCapacityRatio:cap,transmittedForceN:tension1-tension2,powerW:powerW===null?(tension1-tension2)*v:powerW,slipRisk:ratio>cap};}
function chainDrive({teeth1,teeth2,pitch,speedRPM,serviceFactor=1}){[teeth1,teeth2,pitch,speedRPM,serviceFactor].forEach(x=>pos(x));let d1=pitch/Math.sin(PI/teeth1),d2=pitch/Math.sin(PI/teeth2),ratio=teeth2/teeth1;return {ratio,outputRPM:speedRPM/ratio,pitchDiameter1:d1,pitchDiameter2:d2,chainSpeed:speedRPM/60*teeth1*pitch,designFactor:serviceFactor};}
function criticalSpeed({E,G,rho,L,d,nu=.3,support=1}){[E,rho,L,d,support].forEach(x=>pos(x));let A=PI*d*d/4,I=PI*d**4/64,m=rho*A*L;let omega=support* Math.sqrt(E*I/(rho*A*Math.pow(L,4)))*Math.PI*Math.PI;return {massKg:m,firstCriticalRPM:omega*60/(2*PI),rayleighApproximation:true,note:'تقدير عمود منتظم؛ يجب إدخال تأثير الأقراص والمحامل والمرونة الجيروسكوبية عند الحاجة'};}
function balanceSinglePlane({massKg,radiusM,angleDeg,correctionRadiusM}){[massKg,radiusM,correctionRadiusM].forEach(x=>pos(x));let U=massKg*radiusM,theta=angleDeg*PI/180,mc=U/correctionRadiusM;return {unbalanceKgM:U,unbalanceGramMM:U*1e6,correctionMassKg:mc,correctionAngleDeg:(angleDeg+180)%360,forceAtRPM:rpm=>U*Math.pow(2*PI*rpm/60,2)};}
function archardWear({loadN,slidingDistanceM,hardnessPa,k=1e-5}){[loadN,slidingDistanceM,hardnessPa,k].forEach(x=>pos(x));let volume=k*loadN*slidingDistanceM/hardnessPa;return {wearVolumeM3:volume,wearVolumeMM3:volume*1e9,model:'Archard',warning:'معامل k تجريبي ويجب معايرته للزوج والسطح والتشحيم'};}
function lubrication({viscosityPaS,speedMS,loadN,widthM,lengthM,roughnessAum,roughnessBum}){[viscosityPaS,speedMS,loadN,widthM,lengthM,roughnessAum,roughnessBum].forEach(x=>pos(x));let p=loadN/(widthM*lengthM),h=lengthM*Math.sqrt(0.16*viscosityPaS*speedMS*widthM/loadN),lambda=h/(Math.sqrt(roughnessAum**2+roughnessBum**2)*1e-6);return {minFilmThicknessUm:h*1e6,nominalPressurePa:p,filmParameterLambda:lambda,regime:lambda<1?'حدّي':lambda<3?'مختلط':'هيدروديناميكي/كامل تقريبياً',warning:'تقدير أعلى لسطح منزلق مائل بميل أمثل دون تسرب جانبي؛ لا يصلح لتلامس أسنان التروس أو المحامل الكروية (يلزم تحليل EHL)'};}
function pumpSystem({flowM3s,headM,rho=998,gravity=9.80665,efficiency=.75}){[flowM3s,headM,rho,efficiency].forEach(x=>pos(x));let hydraulic=rho*gravity*flowM3s*headM;return {hydraulicPowerW:hydraulic,shaftPowerW:hydraulic/efficiency,pressureRisePa:rho*gravity*headM,efficiency};}
function ehlGear({viscosityPaS,alphaPerGPa,speedMS,loadN,widthM,moduleMm,z1,z2,E1GPa,E2GPa,roughnessAum,roughnessBum}){[viscosityPaS,alphaPerGPa,speedMS,loadN,widthM,moduleMm,z1,z2,E1GPa,E2GPa,roughnessAum,roughnessBum].forEach(x=>pos(x));const a=20*PI/180,nu=0.3,r1=moduleMm*z1/2000*Math.sin(a),r2=moduleMm*z2/2000*Math.sin(a),R=r1*r2/(r1+r2),u=speedMS*Math.sin(a),Ep=2/((1-nu*nu)/(E1GPa*1e9)+(1-nu*nu)/(E2GPa*1e9)),w=loadN/(Math.cos(a)*widthM),U=viscosityPaS*u/(Ep*R),G=alphaPerGPa*1e-9*Ep,W=w/(Ep*R),h=2.65*R*Math.pow(G,0.54)*Math.pow(U,0.7)*Math.pow(W,-0.13),lambda=h/(Math.sqrt(roughnessAum**2+roughnessBum**2)*1e-6);return {minFilmThicknessUm:h*1e6,filmParameterLambda:lambda,regime:lambda<1?'حدّي':lambda<3?'مختلط':'فيلم كامل (EHL)',hertzPressureMPa:Math.sqrt(w*Ep/(2*PI*R))/1e6,equivalentRadiusMm:R*1000,entrainmentSpeedMS:u,warning:(Ep<5e10?'مادة لينة: معادلة Dowson–Higginson غير مناسبة هنا. ':'')+'تقدير عند نقطة الخطوة لترسين خارجيين عدلين، زاوية ضغط 20°، دون أثر حراري أو أحمال ديناميكية'};}
function pipeLoss({flowM3s,diameterM,lengthM,roughnessM=0.000045,rho=998,viscosityPaS=.001,minorK=0}){[flowM3s,diameterM,lengthM,rho,viscosityPaS].forEach(x=>pos(x));let area=PI*diameterM**2/4,v=flowM3s/area,Re=rho*v*diameterM/viscosityPaS,rel=roughnessM/diameterM;let f=Re<2300?64/Math.max(Re,1):0.25/Math.pow(Math.log10(rel/3.7+5.74/Math.pow(Re,.9)),2);let head=(f*lengthM/diameterM+minorK)*v*v/(2*9.80665);return {velocityMS:v,reynolds:Re,frictionFactor:f,headLossM:head,pressureLossPa:rho*9.80665*head,flowRegime:Re<2300?'صفحي':Re<4000?'انتقالي':'مضطرب'};}
function orificeFlow({pressureUpPa,pressureDownPa,temperatureK,areaM2,cd=.7,gasR=287,gamma=1.4}){[pressureUpPa,temperatureK,areaM2,cd,gasR,gamma].forEach(x=>pos(x));if(pressureDownPa<0||pressureDownPa>=pressureUpPa)throw Error('ضغط المصب يجب أن يكون أقل من ضغط المنبع');let pr=pressureDownPa/pressureUpPa,crit=Math.pow(2/(gamma+1),gamma/(gamma-1)),choked=pr<=crit,term=choked?Math.pow(2/(gamma+1),(gamma+1)/(2*(gamma-1))):Math.sqrt(2*gamma/(gamma-1)*(Math.pow(pr,2/gamma)-Math.pow(pr,(gamma+1)/gamma)));let mdot=cd*areaM2*pressureUpPa/Math.sqrt(gasR*temperatureK)*term;return {massFlowKgS:mdot,choked,criticalPressureRatio:crit,downstreamUpstreamRatio:pr};}
function fatigue({sigmaA,sigmaM,se,sut,sy,method='goodman',reliabilityFactor=1,surfaceFactor=1,sizeFactor=1}){[sigmaA,se,sut,sy,reliabilityFactor,surfaceFactor,sizeFactor].forEach(x=>pos(x));let corrected=se*reliabilityFactor*surfaceFactor*sizeFactor;let denom=method==='soderberg'?sy:method==='gerber'?sut:sut;let utilization=method==='soderberg'?sigmaA/corrected+sigmaM/sy:method==='gerber'?sigmaA/corrected+Math.pow(sigmaM/sut,2):sigmaA/corrected+sigmaM/sut;return {correctedEnduranceLimitMPa:corrected,utilization,safetyFactor:1/utilization,method,pass:utilization<=1};}
function camKinematics({liftM,baseRadiusM,omegaRadS,angleRad,kind='simpleHarmonic'}){[liftM,baseRadiusM,omegaRadS].forEach(x=>pos(x));let u=((angleRad%(2*PI))+2*PI)%(2*PI),s,v,a,j;if(kind==='simpleHarmonic'){s=liftM*(1-Math.cos(u))/2;v=liftM*omegaRadS*Math.sin(u)/2;a=liftM*omegaRadS**2*Math.cos(u)/2;j=-liftM*omegaRadS**3*Math.sin(u)/2;}else{let t=u/(2*PI);s=liftM*(10*t**3-15*t**4+6*t**5);v=liftM*(30*t**2-60*t**3+30*t**4)*omegaRadS/(2*PI);a=liftM*(60*t-180*t**2+120*t**3)*(omegaRadS/(2*PI))**2;j=liftM*(60-360*t+360*t**2)*(omegaRadS/(2*PI))**3;}return {displacementM:s,velocityMS:v,accelerationMS2:a,jerkMS3:j,radialAccelerationMS2:v*v/(baseRadiusM+s)};}
function thermalTransient({nodes,conductanceWPerK,capacityJPerK,ambientK,initialK,dt,steps,powerW=[]}){let n=nodes; if(!Number.isInteger(n)||n<1||n>100)throw Error('عدد العقد بين 1 و100');if(conductanceWPerK.length!==n*n||capacityJPerK.length!==n)throw Error('أبعاد مصفوفة الشبكة الحرارية غير صحيحة');let T=initialK.slice(),history=[T.slice()];for(let s=0;s<steps;s++){let dT=new Array(n).fill(0);for(let i=0;i<n;i++){let q=(powerW[s]&&powerW[s][i])||0;for(let j=0;j<n;j++)q+=conductanceWPerK[i*n+j]*(T[j]-T[i]);q+=(ambientK-T[i])*conductanceWPerK[i*n+i];dT[i]=q/capacityJPerK[i];}T=T.map((v,i)=>v+dt*dT[i]);if(s%Math.max(1,Math.floor(steps/300))===0)history.push(T.slice());}return {finalK:T,history,warning:'شبكة سعة مركزة؛ استقرار Euler الصريح يتطلب خطوة زمنية صغيرة'};}
function truss2D({nodes,elements,loads,constraints,E,area}){let nd=nodes.length*2,K=Array.from({length:nd},()=>Array(nd).fill(0)),F=Array(nd).fill(0);loads.forEach(l=>F[l.node*2+l.dof]+=l.value);let member=[];for(let e of elements){let [a,b]=e.nodes,dx=nodes[b][0]-nodes[a][0],dy=nodes[b][1]-nodes[a][1],L=Math.hypot(dx,dy),c=dx/L,s=dy/L,EA=E*(e.E||1)*area*(e.area||1)/L,k=[[c*c,c*s,-c*c,-c*s],[c*s,s*s,-c*s,-s*s],[-c*c,-c*s,c*c,c*s],[-c*s,-s*s,c*s,s*s]].map(row=>row.map(v=>EA*v));let ix=[2*a,2*a+1,2*b,2*b+1];for(let i=0;i<4;i++)for(let j=0;j<4;j++)K[ix[i]][ix[j]]+=k[i][j];member.push({a,b,L,c,s,EA});}let fixed=new Set(constraints.map(c=>c.node*2+c.dof)),free=Array.from({length:nd},(_,i)=>i).filter(i=>!fixed.has(i)),u=Array(nd).fill(0),uf=solve(free.map(i=>free.map(j=>K[i][j])),free.map(i=>F[i]));free.forEach((i,k)=>u[i]=uf[k]);let bars=member.map(m=>{let ext=(u[2*m.b]-u[2*m.a])*m.c+(u[2*m.b+1]-u[2*m.a+1])*m.s,force=m.EA*ext/m.L;return {nodes:[m.a,m.b],extensionM:ext,axialForceN:force,stressPa:force/(area)};});return {displacementsM:nodes.map((_,i)=>[u[2*i],u[2*i+1]]),members:bars,reactionsN:K.map((r,i)=>r.reduce((q,v,j)=>q+v*u[j],0)-F[i])};}
function beamFE({lengthM,E,I,elements,loads=[],supports=[]}){[lengthM,E,I].forEach(x=>pos(x));if(!Number.isInteger(elements)||elements<1||elements>100)throw Error('عدد عناصر العارضة بين 1 و100');let n=elements+1,nd=2*n,dx=lengthM/elements,K=Array.from({length:nd},()=>Array(nd).fill(0)),F=Array(nd).fill(0);loads.forEach(l=>F[l.node*2+(l.type==='moment'?1:0)]+=l.value);for(let e=0;e<elements;e++){let L=dx,k=E*I/L**3,ke=[[12,6*L,-12,6*L],[6*L,4*L*L,-6*L,2*L*L],[-12,-6*L,12,-6*L],[6*L,2*L*L,-6*L,4*L*L]].map(r=>r.map(v=>v*k)),ix=[2*e,2*e+1,2*e+2,2*e+3];for(let i=0;i<4;i++)for(let j=0;j<4;j++)K[ix[i]][ix[j]]+=ke[i][j];}let fixed=new Set(supports.flatMap(s=>s.dofs.map(d=>2*s.node+d))),free=Array.from({length:nd},(_,i)=>i).filter(i=>!fixed.has(i)),u=Array(nd).fill(0),v=solve(free.map(i=>free.map(j=>K[i][j])),free.map(i=>F[i]));free.forEach((i,k)=>u[i]=v[k]);return {nodes:Array.from({length:n},(_,i)=>({xM:i*dx,deflectionM:u[2*i],rotationRad:u[2*i+1]})),reactionsN:K.map((r,i)=>r.reduce((s,x,j)=>s+x*u[j],0)-F[i]).filter((x,i)=>fixed.has(i))};}
function rk4({mass,stiffness,damping,force,timestep,duration}){[mass,stiffness,timestep,duration].forEach(x=>pos(x));if(damping<0)throw Error('التخميد لا يمكن أن يكون سالباً');let steps=Math.ceil(duration/timestep);if(steps>1000000)throw Error('عدد الخطوات يتجاوز الحد الآمن');let x=0,v=0,arr=[];const f=(t,x,v)=>[v,(force(t)-damping*v-stiffness*x)/mass],add=(a,b,h)=>[a[0]+h*b[0],a[1]+h*b[1]];for(let i=0;i<=steps;i++){let t=i*timestep;if(i%Math.max(1,Math.floor(steps/1000))===0)arr.push({t,x,v});let a=f(t,x,v),b=f(t+timestep/2,...add([x,v],a,timestep/2)),c=f(t+timestep/2,...add([x,v],b,timestep/2)),d=f(t+timestep,...add([x,v],c,timestep));x+=timestep*(a[0]+2*b[0]+2*c[0]+d[0])/6;v+=timestep*(a[1]+2*b[1]+2*c[1]+d[1])/6;}return {history:arr,maxAbsDisplacement:Math.max(...arr.map(p=>Math.abs(p.x))),naturalFrequencyHz:Math.sqrt(stiffness/mass)/(2*PI),dampingRatio:damping/(2*Math.sqrt(mass*stiffness))};}
const API={version:3,planetary,gearStrength,beltDrive,chainDrive,criticalSpeed,balanceSinglePlane,archardWear,lubrication,ehlGear,pumpSystem,pipeLoss,orificeFlow,fatigue,camKinematics,thermalTransient,truss2D,beamFE,rk4,solve};
g.MechProSuite=API;if(typeof module!=='undefined'&&module.exports)module.exports=API;
// مستقل عن واجهة V2: نافذة أدوات احترافية قابلة للإغلاق ولا تعدّل حالة المحاكاة القديمة.
if(typeof document!=='undefined'&&!document.getElementById('mechProOpen')){let b=document.createElement('button');b.id='mechProOpen';b.textContent='⚙️ مختبر الميكانيك PRO';b.style.cssText='position:fixed;left:10px;bottom:78px;z-index:49;background:#4338ca;color:white;border:1px solid #a5b4fc;border-radius:22px;padding:10px 14px;font-weight:800';document.body.appendChild(b);let shade=document.createElement('div');shade.id='mechProShade';shade.style.cssText='display:none;position:fixed;inset:0;z-index:120;background:#020617eF;padding:10px;align-items:center;justify-content:center';let panel=document.createElement('div');panel.style.cssText='width:min(980px,100%);height:94vh;overflow:auto;background:#0b1220;color:#e5eefb;border:1px solid #64748b;border-radius:16px;padding:14px;direction:rtl;font:14px system-ui';panel.innerHTML='<div style="display:flex;gap:10px;align-items:center"><b style="flex:1;font-size:18px">مختبر الهندسة الميكانيكية PRO — V3</b><button id="mpGuide">الدليل الهندسي</button><button id="mpClose">إغلاق</button></div><p>محركات مستقلة: التروس الكوكبية، مقاومة أسنان التروس، السيور والسلاسل، السرعة الحرجة، الاتزان، التآكل والتشحيم، المضخات والأنابيب، تدفق الغازات، الكلل، الكامات، التحليل الحراري، FEM للجوائز والجمالونات، وحل RK4.</p><div id="mpTabs" style="display:flex;gap:6px;overflow:auto;padding:8px 0"></div><div id="mpForm"></div><div id="mpOut" style="white-space:pre-wrap;background:#17263c;padding:12px;border-radius:10px;margin-top:12px"></div><p style="color:#94a3b8">النتائج تعليمية/تصميمية أولية. يجب التحقق من المعايير المعتمدة، خواص المواد، ظروف التحميل، شروط التثبيت، وعوامل الخدمة قبل اعتماد أي تصميم حقيقي.</p>';shade.appendChild(panel);document.body.appendChild(shade);const defs=[['planetary','تروس كوكبية','sun,ring,sunRPM,ringRPM','planetary'],['gear','إجهاد سن الترس','Ft,module,z,width,Y,allowable','gearStrength'],['belt','نقل الحركة بالسيور','d1,d2,center,v,mu,tension1,tension2','beltDrive'],['chain','السلاسل','teeth1,teeth2,pitch,speedRPM','chainDrive'],['critical','السرعة الحرجة','E,G,rho,L,d','criticalSpeed'],['balance','اتزان دوار','massKg,radiusM,angleDeg,correctionRadiusM','balanceSinglePlane'],['wear','التآكل','loadN,slidingDistanceM,hardnessPa,k','archardWear'],['lube','التشحيم','viscosityPaS,speedMS,loadN,widthM,lengthM,roughnessAum,roughnessBum','lubrication'],['ehl','تشحيم التروس EHL','viscosityPaS,alphaPerGPa,speedMS,loadN,widthM,moduleMm,z1,z2,E1GPa,E2GPa,roughnessAum,roughnessBum','ehlGear'],['pump','المضخات','flowM3s,headM,rho,efficiency','pumpSystem'],['pipe','فقد الضغط','flowM3s,diameterM,lengthM,roughnessM,rho,viscosityPaS,minorK','pipeLoss'],['fatigue','الكلل','sigmaA,sigmaM,se,sut,sy','fatigue'],['cam','حركة الكامة','liftM,baseRadiusM,omegaRadS,angleRad','camKinematics'],['air','تدفق الغاز','pressureUpPa,pressureDownPa,temperatureK,areaM2,cd','orificeFlow'],['beamFE','FEM للعارضة','lengthM,E,I,elements,loadN','beamFE'],['trussFE','FEM للجمالون','E,area,loadN','truss2D'],['thermal','حرارة انتقالية','ambientK,initialK,dt,steps','thermalTransient']];let current=defs[0];const tabs=panel.querySelector('#mpTabs'),form=panel.querySelector('#mpForm'),out=panel.querySelector('#mpOut');function render(){tabs.innerHTML='';defs.forEach(d=>{let x=document.createElement('button');x.textContent=d[1];x.style.cssText='padding:8px;background:'+(d===current?'#4338ca':'#26364c')+';color:white;border:0;border-radius:8px;white-space:nowrap';x.onclick=()=>{current=d;render();};tabs.appendChild(x);});form.innerHTML='<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px">'+current[2].split(',').map(k=>'<label>'+k+'<input data-k="'+k+'" type="number" step="any" value="'+(({lube:{viscosityPaS:.03,lengthM:.05,loadN:1000,widthM:.1},ehl:{viscosityPaS:.05,alphaPerGPa:20,speedMS:5,loadN:2000,widthM:.02,moduleMm:3,z1:20,z2:40,E1GPa:210,E2GPa:210,roughnessAum:.4,roughnessBum:.4}})[current[0]]?.[k]??({sun:20,ring:80,sunRPM:1500,ringRPM:0,Ft:1000,module:2,z:30,width:20,Y:.32,allowable:180,d1:.2,d2:.4,center:1,v:8,mu:.3,tension1:500,tension2:150,teeth1:18,teeth2:54,pitch:.0127,speedRPM:900,E:210e9,G:80e9,rho:7850,L:1,d:.02,massKg:.05,radiusM:.1,angleDeg:30,correctionRadiusM:.12,loadN:100,slidingDistanceM:1000,hardnessPa:2e9,k:1e-5,viscosityPaS:.03,speedMS:2,widthM:.02,lengthM:.05,roughnessAum:.3,roughnessBum:.4,flowM3s:.002,headM:20,efficiency:.75,diameterM:.05,roughnessM:.000045,viscosityPaS:.001,minorK:2,sigmaA:120,sigmaM:60,se:180,sut:600,sy:350,liftM:.01,baseRadiusM:.03,omegaRadS:100,angleRad:1,pressureUpPa:500000,pressureDownPa:100000,temperatureK:300,areaM2:.00001,cd:.7,lengthM:1,I:1e-6,elements:10,loadN:1000,ambientK:293.15,initialK:333.15,dt:.1,steps:1000}[k]??1))+'"></label>').join('')+'</div><button id="mpCalc" style="margin-top:12px;padding:10px;background:#4338ca;color:white;border:0;border-radius:8px">احسب</button>';form.querySelector('#mpCalc').onclick=()=>{try{let a={};form.querySelectorAll('input').forEach(i=>a[i.dataset.k]=Number(i.value));if(current[0]==='planetary')a.efficiency=.97;let result;if(current[0]==='beamFE'){result=API.beamFE({lengthM:a.lengthM,E:a.E,I:a.I,elements:Math.max(2,Math.round(a.elements/2)*2),loads:[{node:Math.round(a.elements/2),type:'force',value:-a.loadN}],supports:[{node:0,dofs:[0]},{node:Math.max(2,Math.round(a.elements/2)*2),dofs:[0]}]});}else if(current[0]==='trussFE'){result=API.truss2D({nodes:[[0,0],[1,0],[.5,.8]],elements:[{nodes:[0,1]},{nodes:[0,2]},{nodes:[1,2]}],loads:[{node:2,dof:1,value:-a.loadN}],constraints:[{node:0,dof:0},{node:0,dof:1},{node:1,dof:1}],E:a.E,area:a.area});}else if(current[0]==='thermal'){result=API.thermalTransient({nodes:1,conductanceWPerK:[1],capacityJPerK:[1000],ambientK:a.ambientK,initialK:[a.initialK],dt:a.dt,steps:Math.min(100000,Math.round(a.steps))});}else result=API[current[3]](a);out.textContent=JSON.stringify(result,(k,v)=>typeof v==='function'?'[function rpm]':v,2);}catch(e){out.textContent='خطأ في المدخلات: '+e.message;}};}render();panel.querySelector('#mpGuide').onclick=async()=>{try{let q=prompt('اكتب كلمة بحث في الدليل الهندسي (مثلاً: المحامل، التروس، FEM):');if(!q)return;let data=await fetch('mech_pro_reference.json').then(r=>{if(!r.ok)throw Error('تعذر تحميل الدليل');return r.json();});let hits=data.cards.filter(c=>(c.domain+' '+c.topic+' '+c.principle+' '+c.checks).toLowerCase().includes(q.toLowerCase())).slice(0,12);out.textContent=hits.length?hits.map(c=>c.id+' — '+c.domain+'\n'+c.topic+'\n'+c.principle+'\n'+c.workflow+'\n'+c.checks).join('\n\n---\n\n'):'لا توجد نتائج مطابقة.';}catch(e){out.textContent='الدليل غير متاح: '+e.message;}};b.onclick=()=>shade.style.display='flex';panel.querySelector('#mpClose').onclick=()=>shade.style.display='none';shade.addEventListener('click',e=>{if(e.target===shade)shade.style.display='none';});}
})(typeof window!=='undefined'?window:globalThis);
"""
MECH_PRO_REFERENCE_JSON = r'''{"version":3,"language":"ar","units":"SI","cards":[{"id":"MECH-01","domain":"تصميم الأعمدة","topic":"الانحناء والليّ والإجهاد المركب","principle":"σb=Mc/I؛ τ=Tr/J؛ σVM=√(σb²+3τ²)","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على الانحناء والليّ والإجهاد المركب ولا تستبدل مواصفة المشروع.","checks":"تحقق من الأقطار المتدرجة ومجاري المفاتيح والكتوف وتركيز الإجهاد قبل اعتماد معامل الأمان. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-02","domain":"المحامل","topic":"عمر المحمل والتحميل المكافئ","principle":"L10=(C/P)^p مليون دورة؛ L10h=10⁶L10/(60n)","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على عمر المحمل والتحميل المكافئ ولا تستبدل مواصفة المشروع.","checks":"افصل بين الحمل الشعاعي والمحوري، وراجع حدود السرعة والتشحيم والتلوث وعدم المحاذاة. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-03","domain":"التروس","topic":"هندسة التعشيق ونقل القدرة","principle":"i=z₂/z₁؛ d=mz؛ Ft=2T/d","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على هندسة التعشيق ونقل القدرة ولا تستبدل مواصفة المشروع.","checks":"راجع نسبة التماس والخلوص والتداخل وجودة التصنيع والتزييت، ولا تستخدم معامل لويس منفرداً كتصديق معياري. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-04","domain":"التروس الكوكبية","topic":"معادلة ويليس والحركة النسبية","principle":"Ns(ωs−ωc)+Nr(ωr−ωc)=0","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على معادلة ويليس والحركة النسبية ولا تستبدل مواصفة المشروع.","checks":"حدد العضو المثبت والمدخل والخرج صراحة؛ تحقق من توافق عدد الأسنان وترتيب الكواكب وتوزيع الحمل. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-05","domain":"السيور","topic":"الاحتكاك والشد والقدرة","principle":"T₁/T₂≤e^(μθ)؛ P=(T₁−T₂)v","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على الاحتكاك والشد والقدرة ولا تستبدل مواصفة المشروع.","checks":"راعِ زاوية الالتفاف والشد الابتدائي والانزلاق والحرارة وعمر الحزام. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-06","domain":"السلاسل","topic":"سرعة السلسلة وقوى النقل","principle":"v=p z n/60؛ i=z₂/z₁","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على سرعة السلسلة وقوى النقل ولا تستبدل مواصفة المشروع.","checks":"راعِ عدد الأسنان الأدنى والتشحيم والاستطالة والاهتزازات الديناميكية وتوافق الخطوة. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-07","domain":"الكلل","topic":"Goodman وSoderberg وMiner","principle":"σa/Se+σm/Sut≤1؛ D=Σni/Ni","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على Goodman وSoderberg وMiner ولا تستبدل مواصفة المشروع.","checks":"استخدم منحنى S-N للمادة وحالة السطح والحجم والاعتمادية والبيئة؛ لا تستنتج عمرًا من مقاومة الشد وحدها. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-08","domain":"الاهتزازات","topic":"درجة حرية واحدة ورنين","principle":"ωn=√(k/m)؛ ζ=c/(2√km)","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على درجة حرية واحدة ورنين ولا تستبدل مواصفة المشروع.","checks":"افحص الإثارة القسرية والتخميد والانتقالية واللاخطية وتعدد درجات الحرية. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-09","domain":"الدوارات","topic":"السرعة الحرجة والاتزان","principle":"ω≈√(k/m)؛ U=me؛ F=Uω²","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على السرعة الحرجة والاتزان ولا تستبدل مواصفة المشروع.","checks":"الدوار المرن يحتاج نموذجاً متعدد الأقراص والمحامل والتأثير الجيروسكوبي وبيانات قياس طور. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-10","domain":"التشحيم","topic":"نظام التزييت ومعامل الفيلم","principle":"λ=hmin/√(Rq1²+Rq2²)","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على نظام التزييت ومعامل الفيلم ولا تستبدل مواصفة المشروع.","checks":"استخدم منحنيات اللزوجة-الحرارة وحل رينولدز عند التصميم الدقيق؛ قيمة λ التقريبية مؤشر فقط. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-11","domain":"التآكل","topic":"قانون أرتشارد","principle":"V=kWL/H","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على قانون أرتشارد ولا تستبدل مواصفة المشروع.","checks":"معامل التآكل تجريبي ويتغير مع المادة والسطح والملوثات والتشحيم ودرجة الحرارة. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-12","domain":"الهيدروليك","topic":"قوة الأسطوانة والقدرة","principle":"F=pAη؛ P=pQ/η","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على قوة الأسطوانة والقدرة ولا تستبدل مواصفة المشروع.","checks":"تحقق من ضغط الصدمة وصمام الأمان وانبعاج القضيب وسرعة المكبس وفقد الضغط. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-13","domain":"الأنابيب","topic":"دارسي-وايسباخ","principle":"hf=f(L/D)v²/(2g)+ΣK v²/(2g)","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على دارسي-وايسباخ ولا تستبدل مواصفة المشروع.","checks":"اختيار معامل الاحتكاك يتطلب رقم رينولدز والخشونة النسبية؛ لا تهمل الفواقد الموضعية. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-14","domain":"المضخات","topic":"نقطة تشغيل المضخة","principle":"Ph=ρgQH؛ Pshaft=Ph/η","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على نقطة تشغيل المضخة ولا تستبدل مواصفة المشروع.","checks":"تقاطع منحنى المضخة مع منحنى النظام يحدد نقطة التشغيل؛ راجع NPSH والتجويف. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-15","domain":"الهواء المضغوط","topic":"تدفق الفوهات والاختناق","principle":"ṁ≈Cd A p₀/√(RT₀)·Φ(p₂/p₀)","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على تدفق الفوهات والاختناق ولا تستبدل مواصفة المشروع.","checks":"تحقق من نسبة الضغط الحرجة وخواص الغاز والتبريد والرطوبة وفواقد الشبكة. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-16","domain":"انتقال الحرارة","topic":"شبكات السعة والمقاومة","principle":"Q=UAΔT؛ dT/dt=Q/C","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على شبكات السعة والمقاومة ولا تستبدل مواصفة المشروع.","checks":"النموذج المجمع صالح عندما يكون Biot صغيراً؛ استخدم توصيل متعدد الأبعاد عند الحاجة. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-17","domain":"التمدد الحراري","topic":"التمدد والإجهاد المقيد","principle":"ΔL=αLΔT؛ σ≈EαΔT عند القيد الكامل","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على التمدد والإجهاد المقيد ولا تستبدل مواصفة المشروع.","checks":"القيود الجزئية والفجوات والاحتكاك تجعل الإجهاد الفعلي مختلفاً عن القيد المثالي. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-18","domain":"الجوائز","topic":"القص والانحناء والهبوط","principle":"EI y''''=q(x)؛ δPL³/(48EI)","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على القص والانحناء والهبوط ولا تستبدل مواصفة المشروع.","checks":"حدد نوع الإسناد والتحميل ومقطع الجائز قبل اختيار المعادلة؛ راجع القص والهبوط معاً. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-19","domain":"العناصر المحددة","topic":"FEM للجمالونات والجوائز","principle":"K u=F؛ ε=B u؛ σ=D ε","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على FEM للجمالونات والجوائز ولا تستبدل مواصفة المشروع.","checks":"تحقق من الوحدات وشروط الحدود وتقارب الشبكة والتوازن وردود الأفعال. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-20","domain":"الانبعاج","topic":"أويلر والأعمدة الواقعية","principle":"Pcr=π²EI/(KL)²","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على أويلر والأعمدة الواقعية ولا تستبدل مواصفة المشروع.","checks":"أويلر للأعمدة النحيفة المرنة؛ الأعمدة المتوسطة تحتاج منحنيات تصميم ومعاملات لا مثالية. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-21","domain":"الكامات","topic":"الإزاحة والسرعة والتسارع والجرْك","principle":"v=ω ds/dθ؛ a=ω² d²s/dθ²","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على الإزاحة والسرعة والتسارع والجرْك ولا تستبدل مواصفة المشروع.","checks":"افحص استمرارية التسارع والجرْك وضغط التماس وزاوية الضغط وقوة النابض. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-22","domain":"الوصلات","topic":"المسامير والمفاتيح واللحام","principle":"τ=F/A؛ σbearing=F/(td)","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على المسامير والمفاتيح واللحام ولا تستبدل مواصفة المشروع.","checks":"راجع التحميل المتكرر والقص والشد المشترك والانزلاق والتعب وجودة الوصلة. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-23","domain":"الفرامل والقوابض","topic":"الطاقة الحرارية والعزم","principle":"T≈μWr؛ E=½J(ω₁²−ω₂²)","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على الطاقة الحرارية والعزم ولا تستبدل مواصفة المشروع.","checks":"راجع طاقة التوقف ومعدل التكرار ودرجة الحرارة والضغط السطحي وحدود المادة. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."},{"id":"MECH-24","domain":"الروبوتات","topic":"حركيات وديناميكيات المفاصل","principle":"τ=M(q)q¨+C(q,q˙)q˙+g(q)","workflow":"1) حدد نظام الإحداثيات واتفاق الإشارة. 2) أدخل القيم بوحدات SI. 3) ارسم مخطط الجسم الحر أو مخطط الطاقة. 4) احسب الحالة الساكنة ثم الديناميكية عند وجودها. 5) استخرج الإجهاد أو الإزاحة أو القدرة المطلوبة. 6) اختبر حساسية النتيجة لتغير الحمل والخواص بنسبة ±10%. 7) قارن الناتج بحدود المادة والتصميم المعتمدة. هذه البطاقة تركز على حركيات وديناميكيات المفاصل ولا تستبدل مواصفة المشروع.","checks":"تحقق من حدود المفاصل ومناطق العمل والقصور الذاتي والتصادم والصلابة. افحص أيضاً اتساق الأبعاد، واتزان القوى والعزوم، وإشارة الناتج، وحدود النموذج، وتقارب الحساب العددي.","engineering_note":"بيانات هذه البطاقة تعليمية وإجرائية. لا تحتوي قيم خواص مواد مفترضة ولا تمنح اعتماداً معيارياً تلقائياً."}]}'''

MECH_LINK_JS = r'''/* mech_link.js: يربط حاسبات مكتب التحليل (mech_advanced.js) ومختبر PRO (mech_pro.js) بالقطع الحية في المشهد.
 * في أعلى كل حاسبة مدعومة شريط: اختر قطعة ← «املأ الحقول» فتُعبَّأ المدخلات من حالة المحاكاة الحالية ثم تُجرى الحسبة.
 * المصدر: b.str (mech_strength.js: Ft وT والإجهاد ومعامل الأمان) + سرعة القطعة وكتلتها ومادتها + قوة الحزام/السلسلة (من تعشيق الجسر).
 * افتراضات صريحة (تُذكر للمستخدم): الحمل الشعاعي على المحمل = القوة المحصلة للسن (Ft/cos20°) موزعة بالتساوي على محملين؛
 *   عزم الانحناء M = F·L/4 (حمل مركزي على عمود بسيط الارتكاز طوله L)؛ شدّ الجانب المرتخي = 1.25 × الحد الأدنى لعدم الانزلاق (أويلر).
 * الوحدات تطابق كل حاسبة: المكتب (مم، ميغاباسكال، kN)، وPRO (متر، نيوتن، ميغاباسكال، وmm للسن).
 */
(function () {
  "use strict";
  if (window.mechLink) return;
  var ALPHA = 20 * Math.PI / 180, SLIP_MARGIN = 1.25;
  var E_GPA = { steel: 210, cast_iron: 100, aluminum: 70, brass: 100, bronze: 105, copper: 117, titanium: 114, nylon: 2.7 };
  var ADV_KINDS = { bearing: 1, shaft: 1, vibration: 1 };
  var PRO_KINDS = { gear: 1, belt: 1, chain: 1, critical: 1, balance: 1, fatigue: 1, wear: 1, lube: 1, ehl: 1 };

  function L(ar, en) { return document && document.documentElement && document.documentElement.lang === "en" ? en : ar; }
  function cfg() { var s = window.mechStrength; return s ? s.settings() : { mmPerPx: 1, faceMm: 10, shaftFrac: 0.3, kf: 0.6 }; }
  function propsOf(mat) { var s = window.mechStrength; return (s && (s.props(mat) || s.props("steel"))) || { sy: 420, su: 620, se: 300 }; }
  function rhoOf(mat) { var m = window.mechDyn && window.mechDyn.materials; return m && m[mat] ? m[mat].rho : 7850; }
  function teeth(b) { return (typeof teethOf === "function") ? teethOf(b.size) : Math.max(6, Math.round(b.size / 3.3)); }
  function lewisY(z) { return Math.min(0.17, Math.max(0.04, 0.154 - 0.912 / z)); }
  function pos(x) { return isFinite(x) && x > 0; }

  /* ---------- قوة الحزام/السلسلة: تُلتقط من تعشيق الجسر (لكل بكرة) ---------- */
  var prevHook = window.mechStrengthHook;
  window.mechStrengthHook = function (e, c) {
    if (prevHook) prevHook(e, c);
    if (!e || !c || !e.a || !e.c) return;
    if (e.kind === "gear" && e.a.type !== "ring_gear" && e.c.type !== "ring_gear") { e.a._mate = e.a._mate || e.c; e.c._mate = e.c._mate || e.a; return; }
    if (e.kind !== "belt") return;
    var r = (e.a.size * cfg().mmPerPx) / 1000;
    if (!(r > 0)) return;
    var F = Math.abs(c.torqueA || 0) / r;
    e.a._beltF = F; e.a._beltPeer = e.c; e.c._beltF = F; e.c._beltPeer = e.a;
  };
  if (typeof step === "function") {
    var prevStep = step;
    step = function (dt) {
      for (var i = 0; i < bodies.length; i++) { bodies[i]._beltF = 0; bodies[i]._beltPeer = null; bodies[i]._mate = null; }
      prevStep(dt);
    };
  }

  /* ---------- لقطة حيّة لقطعة ---------- */
  function snapshot(b) {
    if (!b) return null;
    var c = cfg(), p = propsOf(b.mat), st = b.str || null, w = b.w || 0;
    var rMm = (b.size || 0) * c.mmPerPx, z = teeth(b);
    var s = {
      id: b.id, type: b.type, mat: b.mat || "steel", w: w, rpm: Math.abs(w) * 60 / (2 * Math.PI),
      rMm: rMm, teeth: z, moduleMm: 2 * rMm / z, faceMm: c.faceMm * (b.thk > 0 ? b.thk : 1),
      shaftMm: Math.max(1, c.shaftFrac * 2 * rMm), massKg: b.massKg || 0,
      T: st ? st.T : Math.abs(b.torque || 0), Ft: st ? st.Ft : 0,
      sigmaTooth: st ? st.tooth : 0, sigmaShaft: st ? st.shaft : 0, sf: st ? st.sf : Infinity, lifeH: st ? st.lifeH : Infinity,
      sy: p.sy, su: p.su, se: p.se * c.kf, rho: rhoOf(b.mat), E: (E_GPA[b.mat] || 210) * 1e9,
      v: Math.abs(w) * rMm / 1000, belt: null,
      sigmaToothF: st ? st.toothF || st.tooth : 0, mate: b._mate ? { id: b._mate.id, teeth: teeth(b._mate), E: (E_GPA[b._mate.mat] || 210) * 1e9 } : null
    };
    s.F = s.Ft / Math.cos(ALPHA);
    var q = b._beltPeer;
    if (b._beltF > 0 && q) {
      var d1 = 2 * rMm / 1000, d2 = 2 * q.size * c.mmPerPx / 1000;
      var cen = Math.hypot(q.x - b.x, q.y - b.y) * c.mmPerPx / 1000;
      s.belt = { Fnet: b._beltF, d1: d1, d2: d2, center: cen, teeth1: z, teeth2: teeth(q), peerRpm: Math.abs(q.w || 0) * 60 / (2 * Math.PI) };
    }
    return s;
  }
  function loaded(s) { return !!(s && (s.Ft > 0 || s.T > 0 || s.belt)); }
  function candidates() {
    var out = [];
    for (var i = 0; i < bodies.length; i++) { var b = bodies[i]; if (b.str || b._beltF > 0 || (b.dynOn && Math.abs(b.w || 0) > 1e-3)) out.push(b); }
    return out;
  }

  /* ---------- قيم الحقول (دالة نقية: تُختبر دون صفحة) ----------
     tool: "adv" | "pro"،  kind: نوع الحاسبة،  ctx: {L بالمم للمكتب، mu للحزام} */
  function beltTensions(s, mu) {
    var bl = s.belt; if (!bl) return null;
    var wrap = Math.PI - 2 * Math.asin(Math.max(-1, Math.min(1, (bl.d2 - bl.d1) / (2 * Math.max(bl.center, 1e-9)))));
    var t2 = SLIP_MARGIN * bl.Fnet / (Math.exp(mu * wrap) - 1);
    return { t1: t2 + bl.Fnet, t2: t2 };
  }
  function shaftLoad(s, mu) { if (s.F > 0) return s.F; var t = beltTensions(s, mu); return t ? t.t1 + t.t2 : 0; }
  function values(tool, kind, s, ctx) {
    var v = {}; ctx = ctx || {};
    if (!s) return v;
    var mu = pos(ctx.mu) ? ctx.mu : 0.3;
    function put(k, x, allowZero) { if (isFinite(x) && (x > 0 || (allowZero && x >= 0))) v[k] = x; }
    if (tool === "adv") {
      if (kind === "bearing") { put("n", s.rpm); put("P", shaftLoad(s, mu) / 2000); }
      else if (kind === "shaft") {
        var T = s.T > 0 ? s.T : (s.belt ? s.belt.Fnet * s.rMm / 1000 : 0), Lm = pos(ctx.L) ? ctx.L : 500;
        put("T", T, true); put("M", shaftLoad(s, mu) * Lm / 4 / 1000, true); put("d", s.shaftMm); put("Sy", s.sy);
      } else if (kind === "vibration") put("mass", s.massKg);
    } else if (tool === "pro") {
      if (kind === "gear") {
        put("Ft", s.Ft); put("module", s.moduleMm); put("z", s.teeth); put("width", s.faceMm);
        put("Y", Math.PI * lewisY(s.teeth)); put("allowable", s.sy);           // Y = π·y (Lewis): يطابق σ في mech_strength بلا Kv
      } else if (kind === "belt") {
        if (s.belt) {
          var t = beltTensions(s, mu);
          put("d1", s.belt.d1); put("d2", s.belt.d2); put("center", s.belt.center); put("v", s.v);
          put("tension1", t.t1); put("tension2", t.t2);
        }
      } else if (kind === "chain") {
        if (s.belt) { put("teeth1", s.belt.teeth1); put("teeth2", s.belt.teeth2); put("speedRPM", s.rpm); }
      } else if (kind === "critical") { put("E", s.E); put("rho", s.rho); put("d", s.shaftMm / 1000); }
      else if (kind === "balance") put("massKg", s.massKg);
      else if (kind === "fatigue") {
        var sg = s.sigmaTooth > 0 ? s.sigmaToothF || s.sigmaTooth : s.sigmaShaft;
        if (sg > 0) { put("sigmaA", sg / 2); put("sigmaM", sg / 2, true); put("se", s.se); put("sut", s.su); put("sy", s.sy); }
      } else if (kind === "wear") put("loadN", s.Ft);
      else if (kind === "ehl") { put("speedMS", s.v); put("loadN", s.Ft); put("widthM", s.faceMm / 1000); put("moduleMm", s.moduleMm); put("z1", s.teeth); put("E1GPa", s.E / 1e9); if (s.mate) { put("z2", s.mate.teeth); put("E2GPa", s.mate.E / 1e9); } }
      else if (kind === "lube") { put("speedMS", s.v); put("loadN", s.Ft); put("widthM", s.faceMm / 1000); }
    }
    return v;
  }
  function summary(s) {
    if (!s) return "";
    var a = [s.type + " #" + s.id, s.rpm.toFixed(1) + " rpm"];
    if (s.T > 0) a.push("T " + s.T.toFixed(3) + " N·m");
    if (s.Ft > 0) a.push("Ft " + s.Ft.toFixed(1) + " N");
    if (s.sigmaTooth > 0 || s.sigmaShaft > 0) a.push("σ " + Math.max(s.sigmaTooth, s.sigmaShaft).toFixed(1) + " MPa");
    if (isFinite(s.sf)) a.push("SF " + s.sf.toFixed(2));
    if (s.belt) a.push(L("حزام ", "belt ") + s.belt.Fnet.toFixed(1) + " N");
    return a.join(" · ");
  }

  /* ---------- واجهة: شريط اختيار القطعة في أعلى الحاسبة ---------- */
  var chosen = null;
  function find(id) { for (var i = 0; i < bodies.length; i++) if (String(bodies[i].id) === String(id)) return bodies[i]; return null; }
  function advKind(host) { var b = host.querySelector("[data-calc]"); return b ? b.getAttribute("data-calc") : ""; }
  function proKind(host) {
    function has(k) { return !!host.querySelector('[data-k="' + k + '"]'); }
    if (has("Ft")) return "gear"; if (has("d1")) return "belt"; if (has("teeth1")) return "chain";
    if (has("rho") && has("G")) return "critical"; if (has("massKg") && has("angleDeg")) return "balance";
    if (has("alphaPerGPa")) return "ehl"; if (has("sigmaA")) return "fatigue"; if (has("hardnessPa")) return "wear"; if (has("roughnessAum")) return "lube";
    return "";
  }
  function fieldOf(tool, host, k) { return tool === "adv" ? document.getElementById("ma_" + k) : host.querySelector('[data-k="' + k + '"]'); }
  function num(x) { return Number(Number(x).toPrecision(5)); }

  function inject(tool, host) {
    if (!host || (host.firstChild && host.firstChild.className === "zx-link")) return;
    var kind = tool === "adv" ? advKind(host) : proKind(host);
    if (!(tool === "adv" ? ADV_KINDS[kind] : PRO_KINDS[kind])) return;
    var wrap = document.createElement("div"), sel = document.createElement("select"), btn = document.createElement("button"), info = document.createElement("div"), head = document.createElement("b");
    wrap.className = "zx-link"; wrap.setAttribute("data-zx-skip", "1");
    wrap.style.cssText = "display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:0 0 10px;padding:8px;border:1px solid #14b8a6;border-radius:10px;background:#0f2a2e;color:#99f6e4;font:12px system-ui";
    head.textContent = L("🔗 من المشهد", "🔗 From the scene");
    sel.style.cssText = "flex:1 1 140px;min-width:0;padding:6px;border-radius:8px;background:#0b1220;color:#fff;border:1px solid #475569";
    btn.type = "button"; btn.textContent = L("⬇️ املأ الحقول", "⬇️ Fill fields");
    btn.style.cssText = "padding:6px 10px;border-radius:8px;background:#0f766e;color:#fff;border:1px solid #2dd4bf";
    info.style.cssText = "flex:1 1 100%;opacity:.9;white-space:pre-line";
    function refill() {
      var list = candidates(), keep = chosen, pick = null, i;
      sel.innerHTML = "";
      if (!list.length) { var o0 = document.createElement("option"); o0.value = ""; o0.textContent = L("لا قطع محمّلة (شغّل المحاكاة)", "No loaded parts (run the simulation)"); sel.appendChild(o0); info.textContent = ""; return; }
      for (i = 0; i < list.length; i++) {
        var o = document.createElement("option"), sn = snapshot(list[i]);
        o.value = String(list[i].id); o.textContent = "#" + list[i].id + " " + list[i].type + " · " + sn.rpm.toFixed(0) + " rpm";
        sel.appendChild(o);
        if (keep !== null && String(list[i].id) === String(keep)) pick = list[i];
      }
      if (!pick && typeof window.sel !== "undefined" && window.sel && list.indexOf(window.sel) >= 0) pick = window.sel;
      if (!pick) pick = list[0];
      sel.value = String(pick.id); chosen = pick.id; info.textContent = summary(snapshot(pick));
    }
    sel.onchange = function () { chosen = sel.value; var b = find(chosen); info.textContent = summary(snapshot(b)); };
    sel.onfocus = refill;
    btn.onclick = function () {
      var b = find(sel.value), s = snapshot(b);
      if (!b || !loaded(s)) { info.textContent = L("لا بيانات حمل لهذه القطعة: شغّل المحاكاة بوجود محرك ثم أعد المحاولة.", "No load data for this part: run the simulation with a motor, then retry."); return; }
      var ctx = {}, lf = fieldOf(tool, host, "L"), mf = fieldOf(tool, host, "mu");
      if (tool === "adv" && kind === "shaft" && lf) ctx.L = Number(lf.value);
      if (mf) ctx.mu = Number(mf.value);
      var vals = values(tool, kind, s, ctx), keys = Object.keys(vals), n = 0, notes = [];
      keys.forEach(function (k) { var f = fieldOf(tool, host, k); if (f) { f.value = String(num(vals[k])); n++; } });
      if (!n) { info.textContent = L("هذه القطعة لا تعطي قيماً لهذه الحاسبة (مثلاً الحزام يلزمه بكرتان متصلتان).", "This part gives no values for this calculator (a belt needs two connected pulleys)."); return; }
      if (tool === "adv" && kind === "bearing") notes.push(L("P = القوة المحصلة للسن ÷ 2 (محملان)", "P = resultant tooth force / 2 (two bearings)"));
      if (tool === "adv" && kind === "shaft") notes.push(L("M = F·L/4 (حمل مركزي، بحر L)", "M = F·L/4 (central load, span L)"));
      if (tool === "pro" && kind === "belt") notes.push(L("شد الجانب المرتخي = 1.25 × حد عدم الانزلاق", "slack-side tension = 1.25 × no-slip minimum"));
      info.textContent = summary(s) + "\n" + L("عُبّئ ", "Filled ") + n + L(" حقل. ", " fields. ") + notes.join(" · ");
      var go = tool === "adv" ? host.querySelector("[data-calc]") : document.getElementById("mpCalc");
      if (go && go.click) go.click();
    };
    wrap.appendChild(head); wrap.appendChild(sel); wrap.appendChild(btn); wrap.appendChild(info);
    host.insertBefore(wrap, host.firstChild);
    refill();
  }

  window.mechLink = { snapshot: snapshot, candidates: candidates, values: values, summary: summary, version: 1 };

  function watch(tool, id) {
    var host = document.getElementById(id);
    if (!host) return false;
    inject(tool, host);
    if (window.MutationObserver) new MutationObserver(function () { inject(tool, host); }).observe(host, { childList: true });
    return true;
  }
  function start() {
    var a = watch("adv", "mechAdvBody"), p = watch("pro", "mpForm");
    if (!(a && p)) setTimeout(function () { if (!a) watch("adv", "mechAdvBody"); if (!p) watch("pro", "mpForm"); }, 800);
  }
  if (typeof document !== "undefined" && document.readyState === "loading") document.addEventListener("DOMContentLoaded", start, { once: true });
  else if (typeof document !== "undefined") start();
})();
'''


MECH_DESIGN_JS = r'''/* mech_design.js: أداة تصميم ميكانيكي (معالج تصميم + مكتبة معايير ومواد + تقرير BOM + رسم DXF بالأبعاد)
 * تسلسل المعالج: قدرة وسرعة ونسبة ← موديول وعدد أسنان (انحناء لويس + تماس هرتز) ← أعمدة (DE-Goodman) ← محامل L10 ← خوابير.
 * الوحدات: مم، نيوتن، ميغاباسكال، كيلوواط، دورة/دقيقة. النتائج للتصميم الأولي والتعليم، وليست اعتماداً معيارياً (ISO 6336 / AGMA).
 * قيم المحامل والمواد "نموذجية" من كتالوجات وجداول شائعة: تحقق منها مع المصنّع قبل أي تصنيع. */
(function (root) {
  "use strict";
  var PI = Math.PI;

  /* ---------- المكتبة ---------- */
  var STD_MODULES = [0.5, 0.6, 0.8, 1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 12, 16, 20];       // ISO 54 السلسلة الأولى
  var STD_DIAMETERS = [10, 12, 15, 17, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 90, 100, 110, 120];
  var STD_KEY_LENGTHS = [6, 8, 10, 12, 14, 16, 18, 20, 22, 25, 28, 32, 36, 40, 45, 50, 56, 63, 70, 80, 90, 100, 110, 125, 140, 160, 180, 200];
  // سمك الخابور b×h حسب قطر العمود (DIN 6885 الشكل A): [أكبر قطر، b، h]
  var KEYS = [[8, 2, 2], [10, 3, 3], [12, 4, 4], [17, 5, 5], [22, 6, 6], [30, 8, 7], [38, 10, 8], [44, 12, 8], [50, 14, 9], [58, 16, 10], [65, 18, 11], [75, 20, 12], [85, 22, 14], [95, 25, 14], [110, 28, 16], [130, 32, 18]];
  // المواد (قيم نموذجية): sy,su,se' للعمود؛ sFlim,sHlim للتروس؛ E,nu,rho
  var MATERIALS = {
    c45:       { name: "C45 (فولاذ 1045) محسَّن",  sy: 490, su: 700,  E: 206000, nu: 0.30, rho: 7850, sFlim: 290, sHlim: 660 },
    "42crmo4": { name: "42CrMo4 (4140) محسَّن",     sy: 750, su: 1000, E: 210000, nu: 0.30, rho: 7850, sFlim: 380, sHlim: 780 },
    "16mncr5": { name: "16MnCr5 مُكربَن",           sy: 590, su: 800,  E: 210000, nu: 0.30, rho: 7850, sFlim: 430, sHlim: 1500 },
    gg25:      { name: "حديد زهر GG25",            sy: 165, su: 250,  E: 100000, nu: 0.26, rho: 7200, sFlim: 90,  sHlim: 380 },
    cusn12:    { name: "برونز CuSn12",              sy: 140, su: 270,  E: 98000,  nu: 0.34, rho: 8700, sFlim: 90,  sHlim: 250 },
    al6061:    { name: "ألومنيوم 6061-T6",          sy: 276, su: 310,  E: 69000,  nu: 0.33, rho: 2700, sFlim: 70,  sHlim: 200 },
    ss304:     { name: "فولاذ لا يصدأ 304",         sy: 215, su: 505,  E: 193000, nu: 0.29, rho: 8000, sFlim: 150, sHlim: 400 },
    pa66:      { name: "نايلون PA66",               sy: 60,  su: 80,   E: 2800,   nu: 0.39, rho: 1140, sFlim: 30,  sHlim: 60 }
  };
  // محامل كروية أخدودية عميقة: [الرمز، d، D، B، C kN، C0 kN] (قيم نموذجية)
  var BEARINGS = [
    ["6200", 10, 30, 9, 5.07, 2.36], ["6300", 10, 35, 11, 8.1, 3.4],
    ["6201", 12, 32, 10, 6.89, 3.1], ["6301", 12, 37, 12, 10.1, 4.15],
    ["6202", 15, 35, 11, 8.06, 3.75], ["6302", 15, 42, 13, 11.9, 5.4],
    ["6203", 17, 40, 12, 9.95, 4.75], ["6303", 17, 47, 14, 14.3, 6.55],
    ["6204", 20, 47, 14, 13.5, 6.55], ["6304", 20, 52, 15, 16.8, 7.8],
    ["6205", 25, 52, 15, 14.8, 7.8], ["6305", 25, 62, 17, 23.4, 11.6],
    ["6206", 30, 62, 16, 20.3, 11.2], ["6306", 30, 72, 19, 29.6, 16.3],
    ["6207", 35, 72, 17, 27.0, 15.3], ["6307", 35, 80, 21, 35.1, 19.0],
    ["6208", 40, 80, 18, 32.5, 19.0], ["6308", 40, 90, 23, 42.3, 24.0],
    ["6209", 45, 85, 19, 35.1, 21.6], ["6309", 45, 100, 25, 55.3, 31.5],
    ["6210", 50, 90, 20, 37.1, 23.2], ["6310", 50, 110, 27, 61.8, 38.0],
    ["6211", 55, 100, 21, 43.6, 29.0], ["6212", 60, 110, 22, 55.3, 36.0], ["6213", 65, 120, 23, 58.5, 40.5]
  ].map(function (r) { return { id: r[0], d: r[1], D: r[2], B: r[3], C: r[4], C0: r[5] }; });

  function clamp(x, a, b) { return Math.max(a, Math.min(b, x)); }
  function r2(x, n) { var k = Math.pow(10, n === undefined ? 2 : n); return Math.round(x * k) / k; }
  function firstGE(list, x) { for (var i = 0; i < list.length; i++) if (list[i] >= x - 1e-9) return list[i]; return null; }
  function lewisY(z) { return clamp(0.154 - 0.912 / z, 0.04, 0.17); }
  function keyFor(d) { for (var i = 0; i < KEYS.length; i++) if (d <= KEYS[i][0]) return { b: KEYS[i][1], h: KEYS[i][2] }; return null; }

  /* ---------- الترسان: موديول وعدد أسنان ---------- */
  function gearPair(inp) {
    var m1 = MATERIALS[inp.gearMat] || MATERIALS.c45, m2 = MATERIALS[inp.gearMat2 || inp.gearMat] || m1;
    var alpha = 20 * PI / 180, T1 = 9549.3 * inp.P / inp.n1 * 1000;               // N·mm
    var betaDeg = Math.abs(inp.beta || 0), beta = betaDeg * PI / 180, cb = Math.cos(beta);   // زاوية الحلزون (0 = مستقيم)
    var alphaT = Math.atan(Math.tan(alpha) / cb), betaB = Math.atan(Math.tan(beta) * Math.cos(alphaT));
    var z1 = Math.round(inp.z1), z2 = Math.round(z1 * inp.ratio), u = z2 / z1;
    var ZE = Math.sqrt(1 / (PI * ((1 - m1.nu * m1.nu) / m1.E + (1 - m2.nu * m2.nu) / m2.E)));
    var ZH = Math.sqrt(2 * Math.cos(betaB) / (Math.sin(alphaT) * Math.cos(alphaT))), Zb = Math.sqrt(cb);
    var best = null, fits = false;
    for (var i = 0; i < STD_MODULES.length; i++) {
      var m = STD_MODULES[i], mt = m / cb, d1 = mt * z1, d2 = mt * z2, b = Math.ceil(inp.psi * m);
      var v = PI * d1 * inp.n1 / 60000, Kv = (6.1 + v) / 6.1, Ft = 2 * T1 / d1, KK = inp.Ka * Kv;
      var eb = Math.min(1, b * Math.sin(beta) / (PI * m)), Yb = Math.max(1 - eb * betaDeg / 120, 0.75);   // تراكب محوري وعامل الحلزون
      var sF1 = KK * Ft / (b * m * lewisY(z1 / (cb * cb * cb))) * Yb, sF2 = KK * Ft / (b * m * lewisY(z2 / (cb * cb * cb))) * Yb;
      var sH = ZE * ZH * Zb * Math.sqrt(KK * Ft * (u + 1) / (b * d1 * u));
      var res = { m: m, mt: mt, beta: betaDeg, alphaT: alphaT, epsB: eb, Fr: Ft * Math.tan(alpha) / cb, Fa: Ft * Math.tan(beta),
        z1: z1, z2: z2, u: u, b: b, d1: d1, d2: d2, v: v, Kv: Kv, Ft: Ft, T1: T1 / 1000,
        sF1: sF1, sF2: sF2, sH: sH, sfF1: m1.sFlim / sF1, sfF2: m2.sFlim / sF2, sfH: Math.min(m1.sHlim, m2.sHlim) / sH, ZE: ZE, ZH: ZH };
      best = res;
      if (Math.min(res.sfF1, res.sfF2) >= inp.sfF && res.sfH >= inp.sfH) { fits = true; break; }
    }
    best.ok = fits; best.alpha = 20;
    best.a = best.mt * (z1 + z2) / 2;
    best.da1 = best.d1 + 2 * best.m; best.da2 = best.d2 + 2 * best.m;
    best.df1 = best.d1 - 2.5 * best.m; best.df2 = best.d2 - 2.5 * best.m;
    var rb1 = best.d1 / 2 * Math.cos(alphaT), rb2 = best.d2 / 2 * Math.cos(alphaT);
    best.epsA = (Math.sqrt(Math.pow(best.da1 / 2, 2) - rb1 * rb1) + Math.sqrt(Math.pow(best.da2 / 2, 2) - rb2 * rb2) - best.a * Math.sin(alphaT)) / (PI * best.mt * Math.cos(alphaT));
    best.contact = best.epsA + best.epsB;
    best.n2 = inp.n1 / best.u; best.eta = 0.98; best.T2 = best.T1 * best.u * best.eta;
    best.warn = [];
    if (z1 / (cb * cb * cb) < 17) best.warn.push("عدد الأسنان الافتراضي (z1/cos³β) أقل من 17: خطر قطع سفلي (undercut) لزاوية ضغط 20°");
    if (betaDeg > 30) best.warn.push("زاوية الحلزون أكبر من 30°: الحمل المحوري كبير جداً");
    if (u > 6) best.warn.push("النسبة أكبر من 6: الأفضل مرحلتان (نسبة كل مرحلة ≈ " + r2(Math.sqrt(u), 2) + ") لتقليل حجم الترس الكبير");
    if (best.epsA < 1.2) best.warn.push("نسبة التماس المستعرضة أقل من 1.2");
    if (best.b / best.d1 > 1.2) best.warn.push("عرض السن كبير نسبة إلى القطر (b/d1 > 1.2): زد عدد الأسنان أو قلّل psi");
    if (!fits) best.warn.push("لا يوجد موديول قياسي يحقق معاملات الأمان المطلوبة: زد psi أو غيّر المادة أو قلّل القدرة");
    return best;
  }

  /* ---------- العمود (DE-Goodman: انحناء دوراني متعاكس + ليّ ثابت) ---------- */
  function shaftDesign(o) {
    var mt = MATERIALS[o.mat] || MATERIALS.c45, su = mt.su, M = o.M !== undefined ? o.M : o.F * o.L / 4, T = o.T;          // N·mm
    var ka = 4.51 * Math.pow(su, -0.265), ke = 0.814, d = 30, Se = 0;
    for (var it = 0; it < 30; it++) {
      var kb = d <= 51 ? 1.24 * Math.pow(Math.max(d, 2.79), -0.107) : 1.51 * Math.pow(d, -0.157);
      Se = ka * kb * ke * 0.5 * Math.min(su, 1400);
      var nd = Math.cbrt((16 * o.sf / PI) * (2 * o.Kf * M / Se + Math.sqrt(3) * o.Kf * T / su));
      if (Math.abs(nd - d) < 1e-4) { d = nd; break; } d = nd;
    }
    var dStd = firstGE(STD_DIAMETERS, Math.max(d, o.dMin || 0)) || Math.ceil(Math.max(d, o.dMin || 0) / 5) * 5;
    var kb2 = dStd <= 51 ? 1.24 * Math.pow(dStd, -0.107) : 1.51 * Math.pow(dStd, -0.157), Se2 = ka * kb2 * ke * 0.5 * Math.min(su, 1400);
    var nAct = 1 / ((16 / (PI * Math.pow(dStd, 3))) * (2 * o.Kf * M / Se2 + Math.sqrt(3) * o.Kf * T / su));
    var sb = 32 * o.Kf * M / (PI * Math.pow(dStd, 3)), tt = 16 * T / (PI * Math.pow(dStd, 3));
    var vm = Math.sqrt(sb * sb + 3 * tt * tt);
    var out = { dCalc: d, d: dStd, M: M / 1000, T: T / 1000, Se: Se2, sfFatigue: nAct, vonMises: vm, sfYield: mt.sy / vm, mat: o.mat };
    // الانحناء والسرعة الحرجة (حمل مركزي على عمود بسيط الارتكاز، بدون تدرّج أقطار)
    if (o.Fdef && o.L) {
      var I = PI * Math.pow(dStd, 4) / 64, EI = mt.E * I;
      out.defl = o.Fdef * Math.pow(o.L, 3) / (48 * EI); out.deflLim = o.L / 3000;
      out.slope = o.Fdef * o.L * o.L / (16 * EI); out.slopeLim = 0.001;
      var mSh = mt.rho * PI / 4 * dStd * dStd * o.L * 1e-9, k = 48 * EI / Math.pow(o.L, 3) * 1000;     // N/m
      out.nCrit = 60 / (2 * PI) * Math.sqrt(k / ((o.mGear || 0) + 0.49 * mSh));
      out.critRatio = o.n / out.nCrit;
      out.stiffOk = out.defl <= out.deflLim && out.slope <= out.slopeLim && out.critRatio <= 0.7;
    }
    return out;
  }

  /* ---------- المحمل (L10 للمحامل الكروية: p = 3) ---------- */
  var EY = [[0.172, 0.19, 2.30], [0.345, 0.22, 1.99], [0.689, 0.26, 1.71], [1.03, 0.28, 1.55], [1.38, 0.30, 1.45], [2.07, 0.34, 1.31], [3.45, 0.38, 1.15], [5.17, 0.42, 1.04], [6.89, 0.44, 1.00]];
  function eqLoad(Fr, Fa, C0kN) {                                   // حمل مكافئ لمحمل كروي أخدودي (f0 = 13)
    if (!(Fa > 0)) return { P: Fr, X: 1, Y: 0 };
    var q = 13 * Fa / (C0kN * 1000), row = EY[EY.length - 1];
    for (var i = 0; i < EY.length; i++) if (q <= EY[i][0]) { row = EY[i]; break; }
    if (Fa / Fr <= row[1]) return { P: Fr, X: 1, Y: 0 };
    return { P: 0.56 * Fr + row[2] * Fa, X: 0.56, Y: row[2] };
  }
  function bearingSelect(o) {
    var Fa = o.Fa || 0, list = BEARINGS.filter(function (b) { return b.d >= o.dMin; }).sort(function (a, b) { return a.d - b.d || a.C - b.C; });
    var pick = null, last = null, f = Math.pow(o.L10h * 60 * o.n / 1e6, 1 / 3);
    for (var i = 0; i < list.length; i++) {
      var b = list[i], q = eqLoad(o.Fr, Fa, b.C0), P = o.Ka * q.P, need = P * f / 1000, P0 = Math.max(o.Fr, 0.6 * o.Fr + 0.5 * Fa);
      last = { P: P, Creq: need };
      if (b.C >= need && b.C0 * 1000 / P0 >= 1.5) { pick = { b: b, P: P, Creq: need, P0: P0, q: q }; break; }
    }
    if (!pick) return { ok: false, P: last ? last.P : o.Ka * o.Fr, Creq: last ? last.Creq : 0, note: "لا يوجد محمل كاف في المكتبة: استخدم محملاً أكبر أو أسطوانياً/كروياً أو محملاً مخروطياً للحمل المحوري" };
    var b2 = pick.b;
    return { ok: true, id: b2.id, d: b2.d, D: b2.D, B: b2.B, C: b2.C, C0: b2.C0, P: pick.P, Creq: pick.Creq, Fa: Fa, X: pick.q.X, Y: pick.q.Y,
      L10h: 1e6 / (60 * o.n) * Math.pow(b2.C * 1000 / pick.P, 3), s0: b2.C0 * 1000 / pick.P0 };
  }

  /* ---------- الخابور ---------- */
  function keyDesign(o) {
    var k = keyFor(o.d); if (!k) return { ok: false };
    var T = o.T, pAll = o.pAll, tauAll = 0.577 * o.syKey / 1.5;
    var lp = 4 * T / (o.d * k.h * pAll), ls = 2 * T / (o.d * k.b * tauAll), need = Math.max(lp, ls);
    var l = firstGE(STD_KEY_LENGTHS, need);
    return { ok: !!l && l <= 1.5 * o.d, b: k.b, h: k.h, l: l, lReq: need, lp: lp, ls: ls, twoKeys: !l || l > 1.5 * o.d };
  }

  /* ---------- المعالج الكامل ---------- */
  function wizard(inp) {
    var i = {
      P: inp.P, n1: inp.n1, ratio: inp.ratio, z1: inp.z1, beta: inp.beta || 0, psi: inp.psi, Ka: inp.Ka, sfF: inp.sfF, sfH: inp.sfH,
      gearMat: inp.gearMat, shaftMat: inp.shaftMat, L10h: inp.L10h, span: inp.span, Kf: inp.Kf, sfShaft: inp.sfShaft, pAll: inp.pAll || 100
    };
    var g = gearPair(i), F = Math.sqrt(g.Ft * g.Ft + g.Fr * g.Fr), rho = (MATERIALS[i.gearMat] || MATERIALS.c45).rho;
    function shaft(T, d) {
      var Mh = g.Ft * i.span / 4, Mv = g.Fr * i.span / 4 + g.Fa * d / 4, M = i.Ka * Math.sqrt(Mh * Mh + Mv * Mv);
      return { M: M, mGear: rho * PI / 4 * d * d * g.b * 1e-9 };
    }
    var q1 = shaft(g.T1, g.d1), q2 = shaft(g.T2, g.d2);
    var s1 = shaftDesign({ mat: i.shaftMat, M: q1.M, F: F, Fdef: F, L: i.span, T: g.T1 * 1000, sf: i.sfShaft, Kf: i.Kf, n: i.n1, mGear: q1.mGear });
    var s2 = shaftDesign({ mat: i.shaftMat, M: q2.M, F: F, Fdef: F, L: i.span, T: g.T2 * 1000, sf: i.sfShaft, Kf: i.Kf, n: g.n2, mGear: q2.mGear });
    var b1 = bearingSelect({ Fr: F / 2, Fa: g.Fa, Ka: i.Ka, n: i.n1, L10h: i.L10h, dMin: s1.d });
    var b2 = bearingSelect({ Fr: F / 2, Fa: g.Fa, Ka: i.Ka, n: g.n2, L10h: i.L10h, dMin: s2.d });
    var syKey = 340;
    var k1 = keyDesign({ d: s1.d, T: g.T1 * 1000, pAll: i.pAll, syKey: syKey });
    var k2 = keyDesign({ d: s2.d, T: g.T2 * 1000, pAll: i.pAll, syKey: syKey });
    var res = { input: i, gear: g, warns: g.warn, F: F, shaft1: s1, shaft2: s2, bearing1: b1, bearing2: b2, key1: k1, key2: k2 };
    res.bom = makeBom(res);
    return res;
  }

  function makeBom(r) {
    var g = r.gear, i = r.input, rows = [], mat = (MATERIALS[i.gearMat] || {}).name, smat = (MATERIALS[i.shaftMat] || {}).name;
    rows.push(["ترس صغير (Pinion)", (g.beta ? "mn=" + g.m + " β=" + g.beta + "°" : "m=" + g.m) + " z=" + g.z1 + " b=" + g.b + " mm، ثقب Ø" + r.shaft1.d, mat, 1]);
    rows.push(["ترس كبير (Gear)", (g.beta ? "mn=" + g.m + " β=" + (-g.beta) + "° (عكس الحلزون)" : "m=" + g.m) + " z=" + g.z2 + " b=" + g.b + " mm، ثقب Ø" + r.shaft2.d, mat, 1]);
    rows.push(["عمود الدخل", "Ø" + r.shaft1.d + " mm، المسافة بين المحملين " + i.span + " mm", smat, 1]);
    rows.push(["عمود الخرج", "Ø" + r.shaft2.d + " mm، المسافة بين المحملين " + i.span + " mm", smat, 1]);
    [r.bearing1, r.bearing2].forEach(function (b, k) {
      rows.push(["محمل " + (k ? "الخرج" : "الدخل"), b.ok ? (b.id + " (" + b.d + "×" + b.D + "×" + b.B + ")") : "غير متوفر في المكتبة", "—", 2]);
    });
    [r.key1, r.key2].forEach(function (k, n) {
      rows.push(["خابور " + (n ? "الخرج" : "الدخل"), k.ok || k.l ? ("DIN 6885-A " + k.b + "×" + k.h + "×" + k.l) : "—", "C45", k.twoKeys ? 2 : 1]);
    });
    if (typeof bodies !== "undefined" && bodies && bodies.length) {
      var cnt = {}; bodies.forEach(function (b) { cnt[b.type] = (cnt[b.type] || 0) + 1; });
      Object.keys(cnt).forEach(function (t) { rows.push(["قطعة من المشهد: " + t, "من لوحة المحاكاة", "—", cnt[t]]); });
    }
    return rows;
  }

  /* ---------- عمود بعدة أحمال: غلاف أسوأ الحالات للعزم وردود الأفعال + الصلابة + السرعة الحرجة ---------- */
  var GRAV = 9.81;
  function defl1(x, a, L) {                                        // y(x) لحمل وحدة عند a على عارضة بسيطة الارتكاز (بالنسبة إلى 1/EI)
    var b = L - a;
    if (x <= a) return b * x * (L * L - b * b - x * x) / (6 * L);
    var xr = L - x;
    return a * xr * (L * L - a * a - xr * xr) / (6 * L);
  }
  function planeSolve(L, items) {                                  // items: {x, P (للأسفل), C (عزم عكس عقارب الساعة)}
    var sP = 0, sPx = 0, sC = 0, k;
    for (k = 0; k < items.length; k++) { sP += items[k].P; sPx += items[k].P * items[k].x; sC += items[k].C; }
    var RB = (sPx - sC) / L, RA = sP - RB;
    function M(x, incl) {
      var m = RA * x;
      for (var q = 0; q < items.length; q++) if (items[q].x < x - 1e-9 || (incl && items[q].x <= x + 1e-9)) m -= items[q].P * (x - items[q].x) + items[q].C;
      return m;
    }
    return { RA: RA, RB: RB, M: M };
  }
  function envelope(L, loads) {                                    // يمسح كل تراكيب الاتجاهات ويأخذ الأسوأ
    var n = loads.length, best = { M: 0, R: 0 }, nc = Math.pow(2, 2 * (n - 1)) * Math.pow(2, n);
    for (var c = 0; c < nc; c++) {
      var bits = c, h = [], v = [];
      for (var i = 0; i < n; i++) {
        var sT = 1, sR = 1;
        if (i > 0) { sT = (bits & 1) ? -1 : 1; bits >>= 1; sR = (bits & 1) ? -1 : 1; bits >>= 1; }
        var sC = (bits & 1) ? -1 : 1; bits >>= 1;
        h.push({ x: loads[i].x, P: sT * loads[i].Ft, C: 0 });
        v.push({ x: loads[i].x, P: sR * loads[i].Fr, C: sC * loads[i].Fa * loads[i].d / 2 });
      }
      var H = planeSolve(L, h), V = planeSolve(L, v), pts = [];
      for (i = 0; i < n; i++) { pts.push([loads[i].x, false]); pts.push([loads[i].x, true]); }
      pts.forEach(function (p) { var m = Math.hypot(H.M(p[0], p[1]), V.M(p[0], p[1])); if (m > best.M) best.M = m; });
      best.R = Math.max(best.R, Math.hypot(H.RA, V.RA), Math.hypot(H.RB, V.RB));
    }
    return best;
  }
  function stiffness(mat, d, L, loads, n) {
    var mt = MATERIALS[mat] || MATERIALS.c45, EI = mt.E * PI * Math.pow(d, 4) / 64, i, x, y, ymax = 0, tA = 0, tB = 0;
    for (var s = 0; s <= 60; s++) {
      x = L * s / 60; y = 0;
      for (i = 0; i < loads.length; i++) y += Math.hypot(loads[i].Ft, loads[i].Fr) * defl1(x, loads[i].x, L) / EI;
      ymax = Math.max(ymax, y);
    }
    loads.forEach(function (l) { var F = Math.hypot(l.Ft, l.Fr), b = L - l.x; tA += F * b * (L * L - b * b) / (6 * L * EI); tB += F * l.x * (L * L - l.x * l.x) / (6 * L * EI); });
    var masses = loads.map(function (l) { return { x: l.x, m: l.rho * PI / 4 * l.d * l.d * l.b * 1e-9 }; });
    masses.push({ x: L / 2, m: 0.49 * mt.rho * PI / 4 * d * d * L * 1e-9 });
    var num = 0, den = 0;
    masses.forEach(function (a) {
      var yy = 0; masses.forEach(function (b) { yy += b.m * GRAV * defl1(a.x, b.x, L) / EI; });
      yy *= 1e-3; num += a.m * yy; den += a.m * yy * yy;
    });
    var nCrit = 60 / (2 * PI) * Math.sqrt(GRAV * num / den);
    var out = { defl: ymax, deflLim: L / 3000, slope: Math.max(tA, tB), slopeLim: 0.001, nCrit: nCrit, critRatio: n / nCrit };
    out.stiffOk = out.defl <= out.deflLim && out.slope <= out.slopeLim && out.critRatio <= 0.7;
    return out;
  }
  function shaftModel(o) {                                         // o: mat, L, T (N·mm), sf, Kf, Ka, n, loads
    var env = envelope(o.L, o.loads), M = o.Ka * env.M;
    var s = shaftDesign({ mat: o.mat, M: M, T: o.T, sf: o.sf, Kf: o.Kf, F: 0, L: o.L }), d = s.d, st = stiffness(o.mat, d, o.L, o.loads, o.n);
    while (!st.stiffOk && d < 120) { d = firstGE(STD_DIAMETERS, d + 0.5) || d + 10; st = stiffness(o.mat, d, o.L, o.loads, o.n); }
    var fin = shaftDesign({ mat: o.mat, M: M, T: o.T, sf: o.sf, Kf: o.Kf, F: 0, L: o.L, dMin: d });
    for (var k in st) fin[k] = st[k];
    fin.Rmax = env.R; fin.governedByStiffness = fin.d > s.d; fin.L = o.L;
    return fin;
  }

  /* ---------- علبة تروس بمرحلتين (ثلاثة أعمدة) ---------- */
  function wizard2(inp) {
    var i = { P: inp.P, n1: inp.n1, ratio: inp.ratio, z1: inp.z1, z1b: inp.z1b || inp.z1, beta: inp.beta || 0, psi: inp.psi, Ka: inp.Ka, sfF: inp.sfF, sfH: inp.sfH,
      gearMat: inp.gearMat, shaftMat: inp.shaftMat, L10h: inp.L10h, span: inp.span, Kf: inp.Kf, sfShaft: inp.sfShaft, pAll: inp.pAll || 100 };
    var i2 = Math.sqrt(i.ratio / 1.25), i1 = i.ratio / i2;                          // المرحلة الأولى أكبر قليلاً (توازن حجم الترسين الكبيرين)
    var g1 = gearPair({ P: i.P, n1: i.n1, ratio: i1, z1: i.z1, beta: i.beta, psi: i.psi, Ka: i.Ka, sfF: i.sfF, sfH: i.sfH, gearMat: i.gearMat });
    var g2 = gearPair({ P: i.P * 0.98, n1: i.n1 / g1.u, ratio: i2, z1: i.z1b, beta: i.beta, psi: i.psi, Ka: i.Ka, sfF: i.sfF, sfH: i.sfH, gearMat: i.gearMat });
    var rho = (MATERIALS[i.gearMat] || MATERIALS.c45).rho, Lm = Math.max(i.span, Math.ceil(g1.b + g2.b + 60));
    function ld(x, g, d) { return { x: x, Ft: g.Ft, Fr: g.Fr, Fa: g.Fa, d: d, b: g.b, rho: rho }; }
    var base = { mat: i.shaftMat, sf: i.sfShaft, Kf: i.Kf, Ka: i.Ka };
    var sIn = shaftModel(Object.assign({}, base, { L: i.span, T: g1.T1 * 1000, n: i.n1, loads: [ld(i.span / 2, g1, g1.d1)] }));
    var sMid = shaftModel(Object.assign({}, base, { L: Lm, T: g1.T2 * 1000, n: g1.n2, loads: [ld(Lm / 3, g1, g1.d2), ld(2 * Lm / 3, g2, g2.d1)] }));
    var sOut = shaftModel(Object.assign({}, base, { L: i.span, T: g2.T2 * 1000, n: g2.n2, loads: [ld(i.span / 2, g2, g2.d2)] }));
    function brg(s, n, Fa) { return bearingSelect({ Fr: s.Rmax, Fa: Fa, Ka: i.Ka, n: n, L10h: i.L10h, dMin: s.d }); }
    var bIn = brg(sIn, i.n1, g1.Fa), bMid = brg(sMid, g1.n2, Math.abs(g1.Fa - g2.Fa)), bOut = brg(sOut, g2.n2, g2.Fa);
    var syKey = 340;
    function key(s, T) { return keyDesign({ d: s.d, T: T * 1000, pAll: i.pAll, syKey: syKey }); }
    var r = { twoStage: true, input: i, g1: g1, g2: g2, shafts: [sIn, sMid, sOut], bearings: [bIn, bMid, bOut],
      keys: [key(sIn, g1.T1), key(sMid, g1.T2), key(sMid, g1.T2), key(sOut, g2.T2)], Lmid: Lm };
    r.overall = { ratio: g1.u * g2.u, n2: g2.n2, T2: g2.T2, eta: g1.eta * g2.eta };
    r.warns = [];
    g1.warn.forEach(function (w) { r.warns.push("المرحلة 1: " + w); }); g2.warn.forEach(function (w) { r.warns.push("المرحلة 2: " + w); });
    if (Math.abs(r.overall.ratio / i.ratio - 1) > 0.05) r.warns.push("النسبة الفعلية " + r2(r.overall.ratio, 2) + " تبعد أكثر من 5% عن المطلوبة: عدّل عدد الأسنان");
    if (Lm > i.span) r.warns.push("العمود الوسيط أطول من المسافة المدخلة (" + Lm + " mm) ليتسع للترسين");
    r.shafts.forEach(function (s, k) { if (s.governedByStiffness) r.warns.push("قطر " + ["عمود الدخل", "العمود الوسيط", "عمود الخرج"][k] + " رُفع بسبب الصلابة (هبوط/ميل/سرعة حرجة)"); });
    r.warns.push("افتراض: اتجاه القوى على العمود الوسيط مجهول فأُخذ أسوأ تركيب؛ الحمل المحوري الصافي يفترض حلزونين متعاكسين (Fa1 − Fa2)");
    r.bom = makeBom2(r);
    return r;
  }
  function makeBom2(r) {
    var i = r.input, g1 = r.g1, g2 = r.g2, mat = (MATERIALS[i.gearMat] || {}).name, smat = (MATERIALS[i.shaftMat] || {}).name, rows = [], sh = r.shafts;
    function gd(g, z, bore, hand) { return (g.beta ? "mn=" + g.m + " β=" + hand + g.beta + "°" : "m=" + g.m) + " z=" + z + " b=" + g.b + " mm، ثقب Ø" + bore; }
    rows.push(["بنيون المرحلة 1", gd(g1, g1.z1, sh[0].d, ""), mat, 1]);
    rows.push(["ترس المرحلة 1", gd(g1, g1.z2, sh[1].d, "-"), mat, 1]);
    rows.push(["بنيون المرحلة 2", gd(g2, g2.z1, sh[1].d, ""), mat, 1]);
    rows.push(["ترس المرحلة 2", gd(g2, g2.z2, sh[2].d, "-"), mat, 1]);
    ["عمود الدخل", "العمود الوسيط", "عمود الخرج"].forEach(function (n, k) { rows.push([n, "Ø" + sh[k].d + " mm، المسافة بين المحملين " + r2(sh[k].L, 0) + " mm", smat, 1]); });
    ["الدخل", "الوسيط", "الخرج"].forEach(function (n, k) { var b = r.bearings[k]; rows.push(["محمل " + n, b.ok ? b.id + " (" + b.d + "×" + b.D + "×" + b.B + ")" : "غير متوفر في المكتبة", "—", 2]); });
    ["الدخل", "الوسيط (ترس 1)", "الوسيط (بنيون 2)", "الخرج"].forEach(function (n, k) { var q = r.keys[k]; rows.push(["خابور " + n, q.l ? "DIN 6885-A " + q.b + "×" + q.h + "×" + q.l : "—", "C45", q.twoKeys ? 2 : 1]); });
    if (typeof bodies !== "undefined" && bodies && bodies.length) {
      var cnt = {}; bodies.forEach(function (b) { cnt[b.type] = (cnt[b.type] || 0) + 1; });
      Object.keys(cnt).forEach(function (t) { rows.push(["قطعة من المشهد: " + t, "من لوحة المحاكاة", "—", cnt[t]]); });
    }
    return rows;
  }
  function toRows2(r) {
    var rows = [["القسم", "المعامل", "القيمة", "الوحدة"]], i = r.input, o = r.overall;
    function add(sec, name, v, u) { rows.push([sec, name, typeof v === "number" ? r2(v, 3) : v, u || ""]); }
    add("المدخلات", "القدرة", i.P, "kW"); add("المدخلات", "سرعة الدخل", i.n1, "rpm"); add("المدخلات", "النسبة المطلوبة", i.ratio, ""); add("المدخلات", "عامل الخدمة Ka", i.Ka, "");
    add("الإجمالي", "النسبة الفعلية", o.ratio, ""); add("الإجمالي", "سرعة الخرج", o.n2, "rpm"); add("الإجمالي", "عزم الخرج", o.T2, "N·m"); add("الإجمالي", "الكفاءة (0.98 لكل مرحلة)", o.eta, "");
    [r.g1, r.g2].forEach(function (g, k) {
      var n = "المرحلة " + (k + 1);
      add(n, g.beta ? "الموديول العمودي mn" : "الموديول", g.m, "mm"); if (g.beta) { add(n, "β / Fa", g.beta + "° / " + r2(g.Fa, 0) + " N", ""); }
      add(n, "z1 / z2 / b", g.z1 + " / " + g.z2 + " / " + g.b, "mm"); add(n, "النسبة", g.u, ""); add(n, "المسافة بين المركزين", g.a, "mm");
      add(n, "Ft / v", r2(g.Ft, 0) + " N / " + r2(g.v, 2) + " m/s", ""); add(n, "أمان الانحناء (أصغر)", Math.min(g.sfF1, g.sfF2), ""); add(n, "أمان التماس", g.sfH, "");
    });
    ["عمود الدخل", "العمود الوسيط", "عمود الخرج"].forEach(function (n, k) {
      var s = r.shafts[k], b = r.bearings[k];
      add(n, "القطر القياسي", s.d, "mm"); add(n, "معامل أمان الكلل / الخضوع", r2(s.sfFatigue, 2) + " / " + r2(s.sfYield, 2), "");
      add(n, "الهبوط الأقصى / الحد", r2(s.defl, 4) + " / " + r2(s.deflLim, 4), "mm"); add(n, "السرعة الحرجة", Math.round(s.nCrit), "rpm"); add(n, "رد الفعل الأقصى", s.Rmax, "N");
      if (b.ok) { add(n, "المحمل", b.id, ""); add(n, "العمر L10h", b.L10h, "h"); } else add(n, "المحمل", b.note, "");
    });
    return rows;
  }

  /* ---------- التقارير ---------- */
  function csvCell(x) { x = String(x); return /[",\n]/.test(x) ? '"' + x.replace(/"/g, '""') + '"' : x; }
  function toRows(r) {
    if (r.twoStage) return toRows2(r);
    var g = r.gear, rows = [["القسم", "المعامل", "القيمة", "الوحدة"]];
    function add(sec, name, v, u) { rows.push([sec, name, typeof v === "number" ? r2(v, 3) : v, u || ""]); }
    var i = r.input;
    add("المدخلات", "القدرة", i.P, "kW"); add("المدخلات", "سرعة الدخل", i.n1, "rpm"); add("المدخلات", "النسبة المطلوبة", i.ratio, ""); add("المدخلات", "عامل الخدمة Ka", i.Ka, "");
    add("الترسان", g.beta ? "الموديول العمودي mn (ISO 54)" : "الموديول (ISO 54)", g.m, "mm"); if (g.beta) { add("الترسان", "زاوية الحلزون β", g.beta, "deg"); add("الترسان", "القوة المحورية Fa", g.Fa, "N"); } add("الترسان", "z1 / z2", g.z1 + " / " + g.z2, ""); add("الترسان", "النسبة الفعلية", g.u, ""); add("الترسان", "عرض السن b", g.b, "mm");
    add("الترسان", "d1 / d2 (الخطوة)", r2(g.d1, 2) + " / " + r2(g.d2, 2), "mm"); add("الترسان", "da1 / da2 (الرأس)", r2(g.da1, 2) + " / " + r2(g.da2, 2), "mm");
    add("الترسان", "المسافة بين المركزين", g.a, "mm"); add("الترسان", "نسبة التماس (مستعرضة / كلية)", r2(g.epsA, 2) + " / " + r2(g.contact, 2), ""); add("الترسان", "السرعة الخطية", g.v, "m/s");
    add("الترسان", "القوة المماسية Ft", g.Ft, "N"); add("الترسان", "إجهاد الانحناء σF1 / σF2", r2(g.sF1, 1) + " / " + r2(g.sF2, 1), "MPa"); add("الترسان", "إجهاد التماس σH", g.sH, "MPa");
    add("الترسان", "معامل أمان الانحناء (أصغر)", Math.min(g.sfF1, g.sfF2), ""); add("الترسان", "معامل أمان التماس", g.sfH, "");
    add("الخرج", "سرعة الخرج", g.n2, "rpm"); add("الخرج", "عزم الدخل T1", g.T1, "N·m"); add("الخرج", "عزم الخرج T2", g.T2, "N·m");
    [r.shaft1, r.shaft2].forEach(function (s, k) {
      var n = k ? "عمود الخرج" : "عمود الدخل";
      add(n, "القطر المحسوب", s.dCalc, "mm"); add(n, "القطر القياسي", s.d, "mm");
      if (s.defl !== undefined) { add(n, "الهبوط في الوسط / الحد", r2(s.defl, 4) + " / " + r2(s.deflLim, 4), "mm"); add(n, "ميل المحمل / الحد", r2(s.slope, 5) + " / " + s.slopeLim, "rad"); add(n, "السرعة الحرجة الأولى", Math.round(s.nCrit), "rpm"); add(n, "نسبة السرعة إلى الحرجة", s.critRatio, ""); } add(n, "عزم الانحناء", s.M, "N·m"); add(n, "معامل أمان الكلل", s.sfFatigue, ""); add(n, "معامل أمان الخضوع", s.sfYield, "");
    });
    [r.bearing1, r.bearing2].forEach(function (b, k) {
      var n = k ? "محمل الخرج" : "محمل الدخل";
      add(n, "الحمل المكافئ P", b.P, "N"); add(n, "السعة المطلوبة C", b.Creq, "kN");
      if (b.ok) { add(n, "المحمل المختار", b.id, ""); if (b.Fa) add(n, "الحمل المحوري Fa (X / Y)", r2(b.Fa, 1) + " (" + b.X + " / " + b.Y + ")", "N"); add(n, "C / C0", b.C + " / " + b.C0, "kN"); add(n, "العمر L10h", b.L10h, "h"); } else add(n, "النتيجة", b.note, "");
    });
    [r.key1, r.key2].forEach(function (kk, k) {
      var n = k ? "خابور الخرج" : "خابور الدخل";
      if (kk.b) { add(n, "b×h", kk.b + "×" + kk.h, "mm"); add(n, "الطول المطلوب", kk.lReq, "mm"); add(n, "الطول القياسي", kk.l || "أكبر من القياسي", "mm"); }
    });
    return rows;
  }
  function toCSV(r) {
    var out = "\ufeff" + toRows(r).map(function (x) { return x.map(csvCell).join(","); }).join("\n");
    out += "\n\nBOM\nالبند,الوصف,المادة,الكمية\n" + r.bom.map(function (x) { return x.map(csvCell).join(","); }).join("\n") + "\n";
    return out;
  }
  function esc(s) { return String(s).replace(/[&<>]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]; }); }
  function toHTML(r) {
    var rows = toRows(r), h = '<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><title>تقرير تصميم ميكانيكي</title>' +
      '<style>body{font:14px system-ui,sans-serif;margin:24px;color:#111}table{border-collapse:collapse;width:100%;margin:10px 0}td,th{border:1px solid #999;padding:5px 8px;text-align:right}th{background:#e5e7eb}h1{font-size:20px}h2{font-size:16px;margin-top:22px}.n{color:#b45309;font-size:12px}@media print{body{margin:8mm}}</style></head><body>';
    h += "<h1>تقرير تصميم ميكانيكي أولي</h1><p class=n>تصميم أولي تعليمي بصيغة لويس/هرتز وDE-Goodman وL10. ليس اعتماداً وفق ISO 6336 أو AGMA. قيم المحامل والمواد نموذجية فتحقق منها مع المصنّع قبل التصنيع.</p>";
    var sec = "";
    rows.slice(1).forEach(function (x) {
      if (x[0] !== sec) { if (sec) h += "</table>"; sec = x[0]; h += "<h2>" + esc(sec) + "</h2><table><tr><th>المعامل</th><th>القيمة</th><th>الوحدة</th></tr>"; }
      h += "<tr><td>" + esc(x[1]) + "</td><td>" + esc(x[2]) + "</td><td>" + esc(x[3]) + "</td></tr>";
    });
    h += "</table><h2>قائمة القطع BOM</h2><table><tr><th>البند</th><th>الوصف</th><th>المادة</th><th>الكمية</th></tr>";
    r.bom.forEach(function (x) { h += "<tr>" + x.map(function (c) { return "<td>" + esc(c) + "</td>"; }).join("") + "</tr>"; });
    if ((r.warns || []).length) h += "</table><h2>تحذيرات</h2><ul>" + r.warns.map(function (w) { return "<li>" + esc(w) + "</li>"; }).join("") + "</ul>";
    else h += "</table>";
    return h + "</body></html>";
  }

  /* ---------- رسم DXF بالأبعاد (الترسان، منظر أمامي) ---------- */
  function toDXF(r, G) {
    if (r.twoStage) return toDXF2(r, G);
    G = G || root.GearCore; if (!G) return null;
    var g = r.gear, p = { m: g.mt, z1: g.z1, z2: g.z2, alpha: 20, backlash: 0.04 * g.m, kerf: 0, bore1: r.shaft1.d, bore2: r.shaft2.d };
    var C = g.a, o = [];
    function n(x) { return (Math.round(x * 1000) / 1000).toString(); }
    function line(l, a, b, c, d) { o.push("0", "LINE", "8", l, "10", n(a), "20", n(b), "30", "0", "11", n(c), "21", n(d), "31", "0"); }
    function circle(l, x, y, rad) { o.push("0", "CIRCLE", "8", l, "10", n(x), "20", n(y), "30", "0", "40", n(rad)); }
    function text(l, x, y, h, s) { o.push("0", "TEXT", "8", l, "10", n(x), "20", n(y), "30", "0", "40", n(h), "1", s); }
    function poly(l, pts) { o.push("0", "POLYLINE", "8", l, "66", "1", "70", "1"); pts.forEach(function (q) { o.push("0", "VERTEX", "8", l, "10", n(q[0]), "20", n(q[1]), "30", "0"); }); o.push("0", "SEQEND", "8", l); }
    var aT = g.alphaT * 180 / PI;
    var P1 = G.outline({ m: p.m, z: p.z1, alpha: aT, backlash: p.backlash }, 0, 14);
    var th = G.mate({ m: p.m, z1: p.z1, z2: p.z2 }, 0), cs = Math.cos(th), sn = Math.sin(th);
    var P2 = G.outline({ m: p.m, z: p.z2, alpha: aT, backlash: p.backlash }, 0, 14).map(function (q) { return [C + q[0] * cs - q[1] * sn, q[0] * sn + q[1] * cs]; });
    poly("GEAR1", P1); poly("GEAR2", P2);
    circle("PITCH", 0, 0, g.d1 / 2); circle("PITCH", C, 0, g.d2 / 2); circle("BORE", 0, 0, r.shaft1.d / 2); circle("BORE", C, 0, r.shaft2.d / 2);
    var ext = g.da1 / 2 * 0.3;
    line("CENTER", -g.da1 / 2 - ext, 0, C + g.da2 / 2 + ext, 0); line("CENTER", 0, -g.da1 / 2 - ext, 0, g.da1 / 2 + ext); line("CENTER", C, -g.da2 / 2 - ext, C, g.da2 / 2 + ext);
    var th2 = Math.max(g.da1, g.da2) / 2, ty = Math.max(2.5, g.m * 1.2);
    function dimH(x1, x2, y, ref, label) {                         // بُعد أفقي: خطا امتداد + خط بُعد + نص
      var s = y >= ref ? 1 : -1; line("DIM", x1, ref, x1, y + s * ty * 0.5); line("DIM", x2, ref, x2, y + s * ty * 0.5); line("DIM", x1, y, x2, y);
      line("DIM", x1, y, x1 + 2 * ty * 0.5, y + ty * 0.3); line("DIM", x2, y, x2 - 2 * ty * 0.5, y + ty * 0.3);
      text("DIM", (x1 + x2) / 2 - label.length * ty * 0.3, y + ty * 0.4, ty, label);
    }
    dimH(0, C, -th2 - 3 * ty, -g.da1 / 2, "a = " + n(C) + " mm");
    dimH(-g.da1 / 2, g.da1 / 2, th2 + 3 * ty, g.da1 / 2, "da1 = " + n(g.da1));
    dimH(C - g.da2 / 2, C + g.da2 / 2, th2 + 6 * ty, g.da2 / 2, "da2 = " + n(g.da2));
    text("DIM", -g.da1 / 2, -th2 - 7 * ty, ty, "d1 = " + n(g.d1) + "  d2 = " + n(g.d2) + "  (pitch)");
    text("NOTE", -g.da1 / 2, -th2 - 10 * ty, ty, "mn=" + g.m + (g.beta ? "  beta=" + n(g.beta) + " (transverse view)" : "") + "  z1=" + g.z1 + "  z2=" + g.z2 + "  alpha_n=20  b=" + g.b + " mm  bore1=" + r.shaft1.d + "  bore2=" + r.shaft2.d);
    var layers = [["GEAR1", 5], ["GEAR2", 3], ["PITCH", 1], ["BORE", 7], ["CENTER", 1], ["DIM", 2], ["NOTE", 7]];
    var head = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "0", "ENDSEC",
      "0", "SECTION", "2", "TABLES", "0", "TABLE", "2", "LTYPE", "70", "1", "0", "LTYPE", "2", "CONTINUOUS", "70", "0", "3", "Solid line", "72", "65", "73", "0", "40", "0.0", "0", "ENDTAB",
      "0", "TABLE", "2", "LAYER", "70", String(layers.length)];
    layers.forEach(function (L) { head.push("0", "LAYER", "2", L[0], "70", "0", "62", String(L[1]), "6", "CONTINUOUS"); });
    head.push("0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES");
    return head.concat(o, ["0", "ENDSEC", "0", "EOF"]).join("\n") + "\n";
  }

  function toDXF2(r, G) {
    G = G || root.GearCore; if (!G) return null;
    var g1 = r.g1, g2 = r.g2, sh = r.shafts, o = [], phi = PI / 3;
    function n(x) { return (Math.round(x * 1000) / 1000).toString(); }
    function line(l, a, b, c, d) { o.push("0", "LINE", "8", l, "10", n(a), "20", n(b), "30", "0", "11", n(c), "21", n(d), "31", "0"); }
    function circle(l, x, y, rad) { o.push("0", "CIRCLE", "8", l, "10", n(x), "20", n(y), "30", "0", "40", n(rad)); }
    function text(l, x, y, h, s) { o.push("0", "TEXT", "8", l, "10", n(x), "20", n(y), "30", "0", "40", n(h), "1", s); }
    function poly(l, pts) { o.push("0", "POLYLINE", "8", l, "66", "1", "70", "1"); pts.forEach(function (q) { o.push("0", "VERTEX", "8", l, "10", n(q[0]), "20", n(q[1]), "30", "0"); }); o.push("0", "SEQEND", "8", l); }
    function place(g, z, cx, cy, rot) {
      var P = G.outline({ m: g.mt, z: z, alpha: g.alphaT * 180 / PI, backlash: 0.04 * g.mt }, 0, 14), c = Math.cos(rot), s = Math.sin(rot);
      return P.map(function (q) { return [cx + q[0] * c - q[1] * s, cy + q[0] * s + q[1] * c]; });
    }
    function rotG(g) { return G.mate({ m: g.mt, z1: g.z1, z2: g.z2 }, 0); }
    var C1 = g1.a, C2 = g2.a, x3 = C1 + C2 * Math.cos(phi), y3 = C2 * Math.sin(phi);
    poly("GEAR1", place(g1, g1.z1, 0, 0, 0)); poly("GEAR2", place(g1, g1.z2, C1, 0, rotG(g1)));
    poly("GEAR1", place(g2, g2.z1, C1, 0, phi)); poly("GEAR2", place(g2, g2.z2, x3, y3, rotG(g2) + phi));
    var cen = [[0, 0, g1.d1, sh[0].d], [C1, 0, g1.d2, sh[1].d], [C1, 0, g2.d1, sh[1].d], [x3, y3, g2.d2, sh[2].d]];
    cen.forEach(function (c) { circle("PITCH", c[0], c[1], c[2] / 2); circle("BORE", c[0], c[1], c[3] / 2); });
    [[0, 0, g1.da1], [C1, 0, g1.da2], [x3, y3, g2.da2]].forEach(function (c) { var e = c[2] / 2 * 1.15; line("CENTER", c[0] - e, c[1], c[0] + e, c[1]); line("CENTER", c[0], c[1] - e, c[0], c[1] + e); });
    var ty = Math.max(2.5, Math.min(g1.m, g2.m) * 1.4), yb = -g1.da1 / 2 - 3 * ty;
    line("DIM", 0, -g1.da1 / 2, 0, yb - ty * 0.5); line("DIM", C1, -g1.da2 / 2, C1, yb - ty * 0.5); line("DIM", 0, yb, C1, yb);
    text("DIM", C1 / 2 - 5 * ty, yb + ty * 0.4, ty, "a1 = " + n(C1) + " mm");
    text("DIM", C1 + C2 * 0.5 * Math.cos(phi) + ty, C2 * 0.5 * Math.sin(phi), ty, "a2 = " + n(C2) + " mm (60 deg)");
    var y0 = yb - 4 * ty;
    text("NOTE", 0, y0, ty, "Stage1: mn=" + g1.m + " z=" + g1.z1 + "/" + g1.z2 + " b=" + g1.b + " d=" + n(g1.d1) + "/" + n(g1.d2) + (g1.beta ? " beta=" + n(g1.beta) : ""));
    text("NOTE", 0, y0 - 2 * ty, ty, "Stage2: mn=" + g2.m + " z=" + g2.z1 + "/" + g2.z2 + " b=" + g2.b + " d=" + n(g2.d1) + "/" + n(g2.d2) + (g2.beta ? " beta=" + n(g2.beta) : ""));
    text("NOTE", 0, y0 - 4 * ty, ty, "Shafts: in " + sh[0].d + "  mid " + sh[1].d + "  out " + sh[2].d + "  (front view, centers in a 60 deg layout)");
    var layers = [["GEAR1", 5], ["GEAR2", 3], ["PITCH", 1], ["BORE", 7], ["CENTER", 1], ["DIM", 2], ["NOTE", 7]];
    var head = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "0", "ENDSEC",
      "0", "SECTION", "2", "TABLES", "0", "TABLE", "2", "LTYPE", "70", "1", "0", "LTYPE", "2", "CONTINUOUS", "70", "0", "3", "Solid line", "72", "65", "73", "0", "40", "0.0", "0", "ENDTAB",
      "0", "TABLE", "2", "LAYER", "70", String(layers.length)];
    layers.forEach(function (L) { head.push("0", "LAYER", "2", L[0], "70", "0", "62", String(L[1]), "6", "CONTINUOUS"); });
    head.push("0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES");
    return head.concat(o, ["0", "ENDSEC", "0", "EOF"]).join("\n") + "\n";
  }
  function design(inp) {
    var two = inp.stages === 2 || (inp.stages !== 1 && inp.ratio > 6);
    return two ? wizard2(inp) : wizard(inp);
  }

  var api = { design: design, wizard2: wizard2, shaftModel: shaftModel, envelope: envelope, stiffness: stiffness, MATERIALS: MATERIALS, BEARINGS: BEARINGS, STD_MODULES: STD_MODULES, STD_DIAMETERS: STD_DIAMETERS, KEYS: KEYS,
    gearPair: gearPair, shaftDesign: shaftDesign, bearingSelect: bearingSelect, keyDesign: keyDesign, wizard: wizard,
    toCSV: toCSV, toHTML: toHTML, toDXF: toDXF, toRows: toRows };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }
  root.MechDesign = api;

  /* ================= الواجهة ================= */
  if (typeof document === "undefined") return;
  function L(ar, en) { return document.documentElement && document.documentElement.lang === "en" ? en : ar; }
  var DEF = { P: 1.5, n1: 1450, ratio: 3, z1: 20, z1b: 20, stages: 0, beta: 0, psi: 10, Ka: 1.25, sfF: 1.5, sfH: 1.2, gearMat: "c45", shaftMat: "c45", L10h: 10000, span: 120, Kf: 1.7, sfShaft: 1.5, pAll: 100 };
  var FIELDS = [["P", "القدرة (kW)", "Power (kW)"], ["n1", "سرعة الدخل (rpm)", "Input speed (rpm)"], ["ratio", "النسبة", "Ratio"], ["z1", "أسنان الترس الصغير", "Pinion teeth"], ["z1b", "أسنان بنيون المرحلة 2", "Stage-2 pinion teeth"], ["beta", "زاوية الحلزون β (0 = مستقيم)", "Helix angle β (0 = spur)"],
    ["psi", "عرض السن / الموديول", "Face width / module"], ["Ka", "عامل الخدمة", "Service factor"], ["sfF", "أمان الانحناء", "Bending SF"], ["sfH", "أمان التماس", "Contact SF"],
    ["L10h", "عمر المحمل (h)", "Bearing life (h)"], ["span", "المسافة بين المحملين (mm)", "Bearing span (mm)"], ["Kf", "تركّز الإجهاد Kf", "Stress conc. Kf"], ["sfShaft", "أمان العمود", "Shaft SF"]];
  var state = JSON.parse(JSON.stringify(DEF)), last = null, tab = "wiz", panel, body;
  try { var sv = JSON.parse(localStorage.getItem("zxDesignIn") || "null"); if (sv) for (var k in sv) if (k in DEF) state[k] = sv[k]; } catch (e) {}

  function save(text, name, mime) {
    if (root.Android && root.Android.saveText) { root.Android.saveText(text, name, mime); msg(L("تم طلب الحفظ في Download/MechLab: ", "Saving to Download/MechLab: ") + name); return; }
    var url = URL.createObjectURL(new Blob([text], { type: mime })), a = document.createElement("a");
    a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove(); setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
    msg(L("بدأ التنزيل: ", "Download started: ") + name);
  }
  function msg(t) { var s = panel && panel.querySelector("#mdMsg"); if (s) s.textContent = t; }
  function matOptions(sel) { return Object.keys(MATERIALS).map(function (k) { return '<option value="' + k + '"' + (k === sel ? " selected" : "") + ">" + MATERIALS[k].name + "</option>"; }).join(""); }
  function tbl(head, rows) { return '<div class="mdScroll"><table><tr>' + head.map(function (h) { return "<th>" + h + "</th>"; }).join("") + "</tr>" + rows.map(function (r) { return "<tr>" + r.map(function (c) { return "<td>" + c + "</td>"; }).join("") + "</tr>"; }).join("") + "</table></div>"; }
  function badge(ok) { return ok ? '<b style="color:#4ade80">✔</b>' : '<b style="color:#f87171">✘</b>'; }

  function viewWizard() {
    var h = '<div class="mdGrid">' + FIELDS.map(function (f) { return "<label>" + L(f[1], f[2]) + '<input data-k="' + f[0] + '" type="number" step="any" value="' + state[f[0]] + '"></label>'; }).join("") +
      "<label>" + L("عدد المراحل", "Stages") + '<select data-k="stages"><option value="0"' + (state.stages === 0 ? " selected" : "") + ">" + L("تلقائي (مرحلتان إذا النسبة > 6)", "Auto (2 if ratio > 6)") + '</option><option value="1"' + (state.stages === 1 ? " selected" : "") + ">1</option><option value=\"2\"" + (state.stages === 2 ? " selected" : "") + ">2</option></select></label>" +
      "<label>" + L("مادة الترسين", "Gear material") + '<select data-k="gearMat">' + matOptions(state.gearMat) + "</select></label>" +
      "<label>" + L("مادة العمود", "Shaft material") + '<select data-k="shaftMat">' + matOptions(state.shaftMat) + "</select></label></div>" +
      '<div class="mdRow"><button id="mdRun" class="pri">' + L("احسب التصميم", "Run design") + "</button></div>";
    if (!last) return h + '<p class="mdNote">' + L("أدخل البيانات ثم اضغط «احسب التصميم».", "Enter data, then run.") + "</p>";
    if (last.twoStage) return h + result2(last);
    var r = last, g = r.gear;
    h += "<h3>" + L("الترسان", "Gears") + " " + badge(g.ok) + "</h3>" + tbl([L("المعامل", "Item"), L("القيمة", "Value")], [
      [g.beta ? "mn / z1 / z2 / b" : "m / z1 / z2 / b", g.m + " / " + g.z1 + " / " + g.z2 + " / " + g.b + " mm" + (g.beta ? " (β " + g.beta + "°, Fa " + r2(g.Fa, 0) + " N)" : "")], [L("النسبة الفعلية", "Actual ratio"), r2(g.u, 3) + " → n2 = " + r2(g.n2, 1) + " rpm"],
      [L("المسافة بين المركزين", "Center distance"), r2(g.a, 2) + " mm"], ["d1 / d2", r2(g.d1, 1) + " / " + r2(g.d2, 1) + " mm"], [L("نسبة التماس", "Contact ratio"), r2(g.contact, 2)],
      ["Ft / v", r2(g.Ft, 0) + " N / " + r2(g.v, 2) + " m/s"], [L("أمان الانحناء", "Bending SF"), r2(Math.min(g.sfF1, g.sfF2), 2)], [L("أمان التماس", "Contact SF"), r2(g.sfH, 2)],
      [L("عزم الدخل / الخرج", "T in / out"), r2(g.T1, 2) + " / " + r2(g.T2, 2) + " N·m"]]);
    [r.shaft1, r.shaft2].forEach(function (s, k) {
      var b = k ? r.bearing2 : r.bearing1, kk = k ? r.key2 : r.key1;
      h += "<h3>" + (k ? L("عمود الخرج", "Output shaft") : L("عمود الدخل", "Input shaft")) + " " + badge(s.sfFatigue >= r.input.sfShaft * 0.99 && s.sfYield >= 1.2) + "</h3>" + tbl([L("المعامل", "Item"), L("القيمة", "Value")], [
        [L("القطر", "Diameter"), "Ø" + s.d + " mm (" + L("محسوب", "calc") + " " + r2(s.dCalc, 1) + ")"], [L("أمان الكلل / الخضوع", "Fatigue / yield SF"), r2(s.sfFatigue, 2) + " / " + r2(s.sfYield, 2)],
        [L("المحمل", "Bearing"), b.ok ? b.id + " — L10h " + Math.round(b.L10h) + " h" : b.note], [L("الانحناء / السرعة الحرجة", "Deflection / critical speed"), s.defl === undefined ? "—" : badge(s.stiffOk) + " " + r2(s.defl, 3) + " mm (≤ " + r2(s.deflLim, 3) + ") · " + L("حرجة ", "crit ") + Math.round(s.nCrit) + " rpm"],
        [L("الخابور", "Key"), kk.b ? kk.b + "×" + kk.h + "×" + (kk.l || "?") + (kk.twoKeys ? L(" (فكّر بخابورين)", " (consider 2 keys)") : "") : "—"]]);
    });
    if (g.warn.length) h += '<div class="mdWarn">⚠ ' + g.warn.join("<br>⚠ ") + "</div>";
    h += '<div class="mdRow"><button id="mdCsv">CSV</button><button id="mdHtml">' + L("تقرير HTML/PDF", "Report HTML/PDF") + '</button><button id="mdDxf">DXF</button></div>' +
      '<p class="mdNote">' + L("لحفظ PDF: افتح تقرير HTML من مجلد Download/MechLab واطبعه كـ PDF.", "For PDF: open the HTML report and print it to PDF.") + "</p>";
    return h;
  }
  function result2(r) {
    var o = r.overall, h = "<h3>" + L("علبة بمرحلتين", "Two-stage gearbox") + "</h3>" + tbl([L("المعامل", "Item"), L("القيمة", "Value")], [
      [L("النسبة الفعلية", "Actual ratio"), r2(o.ratio, 3) + " (" + L("المطلوبة", "target") + " " + r.input.ratio + ")"], [L("سرعة / عزم الخرج", "Output speed / torque"), r2(o.n2, 1) + " rpm / " + r2(o.T2, 1) + " N·m"], [L("الكفاءة", "Efficiency"), r2(o.eta * 100, 1) + "%"]]);
    [r.g1, r.g2].forEach(function (g, k) {
      h += "<h3>" + L("المرحلة ", "Stage ") + (k + 1) + " " + badge(g.ok) + "</h3>" + tbl([L("المعامل", "Item"), L("القيمة", "Value")], [
        [g.beta ? "mn / z1 / z2 / b" : "m / z1 / z2 / b", g.m + " / " + g.z1 + " / " + g.z2 + " / " + g.b + " mm" + (g.beta ? " (β " + g.beta + "°)" : "")], [L("النسبة", "Ratio"), r2(g.u, 3)],
        [L("المسافة بين المركزين", "Center distance"), r2(g.a, 2) + " mm"], ["Ft / v", r2(g.Ft, 0) + " N / " + r2(g.v, 2) + " m/s"],
        [L("أمان الانحناء / التماس", "Bending / contact SF"), r2(Math.min(g.sfF1, g.sfF2), 2) + " / " + r2(g.sfH, 2)]]);
    });
    var names = [L("عمود الدخل", "Input shaft"), L("العمود الوسيط", "Intermediate shaft"), L("عمود الخرج", "Output shaft")];
    r.shafts.forEach(function (s, k) {
      var b = r.bearings[k];
      h += "<h3>" + names[k] + " " + badge(s.sfFatigue >= r.input.sfShaft * 0.99 && s.sfYield >= 1.2 && s.stiffOk) + "</h3>" + tbl([L("المعامل", "Item"), L("القيمة", "Value")], [
        [L("القطر", "Diameter"), "Ø" + s.d + " mm" + (s.governedByStiffness ? L(" (الصلابة)", " (stiffness)") : "")], [L("أمان الكلل / الخضوع", "Fatigue / yield SF"), r2(s.sfFatigue, 2) + " / " + r2(s.sfYield, 2)],
        [L("الهبوط / الحد", "Deflection / limit"), r2(s.defl, 3) + " / " + r2(s.deflLim, 3) + " mm"], [L("السرعة الحرجة", "Critical speed"), Math.round(s.nCrit) + " rpm"],
        [L("المحمل", "Bearing"), b.ok ? b.id + " — L10h " + Math.round(b.L10h) + " h" : b.note]]);
    });
    if (r.warns.length) h += '<div class="mdWarn">⚠ ' + r.warns.join("<br>⚠ ") + "</div>";
    return h + '<div class="mdRow"><button id="mdCsv">CSV</button><button id="mdHtml">' + L("تقرير HTML/PDF", "Report HTML/PDF") + '</button><button id="mdDxf">DXF</button></div>';
  }
  function viewLib() {
    var h = "<h3>" + L("المواد", "Materials") + "</h3>" + tbl([L("المادة", "Material"), "Sy", "Su", "E GPa", "σFlim", "σHlim"],
      Object.keys(MATERIALS).map(function (k) { var m = MATERIALS[k]; return [m.name, m.sy, m.su, r2(m.E / 1000, 1), m.sFlim, m.sHlim]; }));
    h += "<h3>" + L("الموديولات القياسية (ISO 54)", "Standard modules (ISO 54)") + "</h3><p>" + STD_MODULES.join(" · ") + "</p>";
    h += "<h3>" + L("المحامل (6200 و6300)", "Bearings (62/63 series)") + "</h3>" + tbl([L("الرمز", "Code"), "d", "D", "B", "C kN", "C0 kN"], BEARINGS.map(function (b) { return [b.id, b.d, b.D, b.B, b.C, b.C0]; }));
    h += "<h3>" + L("الخوابير (DIN 6885-A)", "Keys (DIN 6885-A)") + "</h3>" + tbl([L("حتى قطر", "Up to Ø"), "b", "h"], KEYS.map(function (k) { return [k[0], k[1], k[2]]; }));
    return h + '<p class="mdNote">' + L("قيم نموذجية من جداول شائعة؛ تحقق من كتالوج المصنّع والمواصفة المعتمدة.", "Typical catalog values; verify with the manufacturer and standards.") + "</p>";
  }
  function view() {
    body.innerHTML = tab === "wiz" ? viewWizard() : viewLib();
    panel.querySelectorAll(".mdTab").forEach(function (b) { b.classList.toggle("on", b.dataset.t === tab); });
    var run = body.querySelector("#mdRun");
    if (run) run.onclick = function () {
      body.querySelectorAll("[data-k]").forEach(function (e) { state[e.dataset.k] = e.tagName === "SELECT" ? (isNaN(Number(e.value)) ? e.value : Number(e.value)) : Number(e.value); });
      try { localStorage.setItem("zxDesignIn", JSON.stringify(state)); } catch (e) {}
      try { last = design(state); } catch (e) { last = null; msg(L("خطأ في المدخلات: ", "Input error: ") + e.message); return; }
      view();
    };
    var c = body.querySelector("#mdCsv"), hh = body.querySelector("#mdHtml"), d = body.querySelector("#mdDxf");
    if (c) c.onclick = function () { save(toCSV(last), "design_report.csv", "text/csv"); };
    if (hh) hh.onclick = function () { save(toHTML(last), "design_report.html", "text/html"); };
    if (d) d.onclick = function () { var t = toDXF(last); if (!t) { msg(L("مكتبة التروس غير محمّلة", "Gear library not loaded")); return; } save(t, "gear_pair.dxf", "application/octet-stream"); };
  }
  function build() {
    var css = document.createElement("style");
    css.textContent = "#mdPanel{position:fixed;inset:0;z-index:130;background:#0b1220;color:#e5eefb;display:none;flex-direction:column;font:14px system-ui,sans-serif}#mdPanel.open{display:flex}" +
      "#mdHead{display:flex;gap:8px;align-items:center;padding:10px;border-bottom:1px solid #334155}#mdHead b{flex:1}#mdPanel button{background:#26364c;color:#fff;border:1px solid #475569;border-radius:10px;padding:8px 12px}" +
      "#mdPanel button.pri,#mdPanel .mdTab.on{background:#4338ca;border-color:#a5b4fc}#mdBody{flex:1;overflow:auto;padding:10px}.mdGrid{display:grid;grid-template-columns:repeat(2,1fr);gap:8px}.mdGrid label{display:flex;flex-direction:column;font-size:12px;color:#94a3b8;gap:3px}" +
      "#mdPanel input,#mdPanel select{background:#0f172a;color:#e5eefb;border:1px solid #475569;border-radius:8px;padding:7px;font-size:14px}.mdRow{display:flex;gap:8px;margin:12px 0;flex-wrap:wrap}.mdScroll{overflow-x:auto}" +
      "#mdPanel table{border-collapse:collapse;width:100%;font-size:13px}#mdPanel td,#mdPanel th{border:1px solid #334155;padding:5px 7px;text-align:start}#mdPanel th{background:#17263c}#mdPanel h3{margin:14px 0 6px;font-size:15px}" +
      ".mdNote{color:#94a3b8;font-size:12px}.mdWarn{background:#422006;border:1px solid #f59e0b;border-radius:10px;padding:8px;margin-top:10px;font-size:13px}#mdMsg{padding:6px 10px;font-size:12px;color:#86efac;min-height:18px}";
    document.head.appendChild(css);
    panel = document.createElement("div"); panel.id = "mdPanel"; panel.setAttribute("data-zx-skip", "1");
    panel.innerHTML = '<div id="mdHead"><b>🛠 ' + L("مصمم النقل الميكانيكي", "Drive designer") + '</b><button class="mdTab" data-t="wiz">' + L("المعالج", "Wizard") + '</button><button class="mdTab" data-t="lib">' + L("المكتبة", "Library") + '</button><button id="mdClose">✕</button></div><div id="mdBody"></div><div id="mdMsg"></div>';
    document.body.appendChild(panel); body = panel.querySelector("#mdBody");
    panel.querySelectorAll(".mdTab").forEach(function (b) { b.onclick = function () { tab = b.dataset.t; view(); }; });
    panel.querySelector("#mdClose").onclick = function () { panel.classList.remove("open"); };
    var open = document.createElement("button"); open.id = "zx-design-open"; open.type = "button"; open.setAttribute("data-zx-skip", "1");
    open.textContent = "🛠 " + L("مصمم النقل", "Drive designer");
    open.style.cssText = "position:fixed;left:10px;bottom:292px;z-index:45;background:#0e7490;color:#fff;border:1px solid #67e8f9;border-radius:20px;padding:10px 14px";
    open.onclick = function () { panel.classList.add("open"); view(); };
    document.body.appendChild(open);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", build, { once: true }); else build();
})(typeof window !== "undefined" ? window : this);
'''

MECH_DESIGN_TEST_JS = r'''// تشغيل: python3 mech_patch.py --test  (يختبر mech_design.js: المعالج، المكتبة، BOM، CSV، HTML، DXF)
const assert = require('assert'), path = require('path');
const D = require(path.join(__dirname, '..', 'mech_design.js')), G = require(path.join(__dirname, '..', 'gears', 'gear_core.js'));
const near = (a, b, t, m) => assert(Math.abs(a - b) <= t, m + ': ' + a + ' vs ' + b);
const inp = { P: 1.5, n1: 1450, ratio: 3, z1: 20, psi: 10, Ka: 1.25, sfF: 1.5, sfH: 1.2, gearMat: 'c45', shaftMat: 'c45', L10h: 10000, span: 120, Kf: 1.7, sfShaft: 1.5 };
const r = D.wizard(inp), g = r.gear;
console.log('A) gear pair');
near(g.T1, 9549.3 * 1.5 / 1450, 1e-6, 'T1 = 9549 P/n');
near(g.Ft, 2 * g.T1 * 1000 / g.d1, 1e-6, 'Ft = 2T/d');
assert(D.STD_MODULES.indexOf(g.m) >= 0, 'standard module'); assert(g.z2 === 60 && g.ok, 'z2 and pass');
assert(Math.min(g.sfF1, g.sfF2) >= 1.5 && g.sfH >= 1.2, 'safety factors met');
near(g.a, g.m * 80 / 2, 1e-9, 'center distance'); assert(g.contact > 1.4 && g.contact < 2, 'contact ratio');
assert(D.gearPair({ ...inp, P: 5000 }).ok === false, 'huge power: flagged not ok');
assert(D.gearPair({ ...inp, z1: 12 }).warn.some(w => /17/.test(w)), 'undercut warning');
console.log('B) shafts, bearings, keys');
assert(D.STD_DIAMETERS.indexOf(r.shaft1.d) >= 0 && r.shaft1.d >= r.shaft1.dCalc, 'standard diameter >= calc');
assert(r.shaft1.sfFatigue >= 1.5 - 1e-6 && r.shaft2.d >= r.shaft1.d, 'fatigue SF met, output shaft larger');
assert(D.shaftDesign({ mat: 'c45', F: 2000, L: 150, T: 50000, sf: 2, Kf: 1.7 }).d > r.shaft1.d, 'bigger load: bigger shaft');
assert(r.bearing1.ok && r.bearing1.d >= r.shaft1.d && r.bearing1.L10h >= 10000, 'bearing meets life');
assert(D.bearingSelect({ Fr: 1e7, Ka: 1, n: 1000, L10h: 10000, dMin: 20 }).ok === false, 'impossible load: not found');
assert(r.key1.b === 5 && r.key1.l >= r.key1.lReq, 'key 5x5 for d15');
console.log('C) exports');
assert(r.bom.length >= 8, 'BOM rows');
const csv = D.toCSV(r); assert(csv.indexOf('BOM') > 0 && !/NaN|undefined/.test(csv), 'csv clean');
const html = D.toHTML(r); assert(/<table>/.test(html) && !/NaN|undefined/.test(html), 'html clean');
const dxf = D.toDXF(r, G); assert(dxf.startsWith('0\nSECTION') && /ENDSEC\n0\nEOF\n$/.test(dxf) && dxf.indexOf('POLYLINE') > 0 && dxf.indexOf('a = ') > 0, 'dxf structure');
assert(!/NaN|undefined/.test(dxf), 'dxf clean');
const nums = dxf.split('\n'); let seq = 0; nums.forEach((l, i) => { if (l === 'POLYLINE') seq++; if (l === 'SEQEND') seq--; }); assert(seq === 0, 'polylines closed with SEQEND');
console.log('D) helical gears, axial load, stiffness');
const h = D.wizard({ ...inp, beta: 15 }), gh = h.gear;
near(gh.Fa, gh.Ft * Math.tan(15 * Math.PI / 180), 1e-6, 'Fa = Ft tan(beta)');
near(gh.Fr, gh.Ft * Math.tan(20 * Math.PI / 180) / Math.cos(15 * Math.PI / 180), 1e-6, 'Fr = Ft tan(an)/cos(beta)');
near(gh.d1, gh.m * gh.z1 / Math.cos(15 * Math.PI / 180), 1e-6, 'd = mn z / cos(beta)');
assert(gh.contact > g.contact, 'helical: total contact ratio larger');
assert(h.bearing1.ok && h.bearing1.Fa > 0 && h.bearing1.Y >= 0, 'axial load reaches the bearing');
assert(D.bearingSelect({ Fr: 400, Fa: 300, Ka: 1, n: 1450, L10h: 10000, dMin: 15 }).P > 400, 'axial load raises equivalent load');
near(D.bearingSelect({ Fr: 400, Fa: 0, Ka: 1, n: 1450, L10h: 10000, dMin: 15 }).P, 400, 1e-9, 'no axial: P = Fr');
assert(r.shaft1.defl > 0 && r.shaft1.nCrit > 1450 && r.shaft1.critRatio < 0.7, 'critical speed above operating speed');
const sl = D.shaftDesign({ mat: 'c45', M: 1e4, T: 1e4, sf: 1.5, Kf: 1.7, Fdef: 1000, L: 800, n: 1450, mGear: 5 });
assert(sl.stiffOk === false, 'slender long shaft is flagged for stiffness');
assert(D.gearPair({ ...inp, ratio: 8 }).warn.some(w => /مرحلتان/.test(w)), 'ratio > 6: two-stage hint');
const dxfH = D.toDXF(h, G); assert(dxfH.indexOf('beta=') > 0 && !/NaN|undefined/.test(dxfH), 'helical dxf (transverse view)');
console.log('E) two-stage gearbox');
const w2 = D.design({ ...inp, P: 7.5, ratio: 12 }), a1 = w2.g1, a2 = w2.g2;
assert(w2.twoStage && D.design({ ...inp, ratio: 4 }).twoStage !== true && D.design({ ...inp, ratio: 4, stages: 2 }).twoStage === true, 'auto: two stages only above ratio 6 (or when forced)');
near(w2.overall.ratio, a1.u * a2.u, 1e-9, 'overall ratio = u1 u2'); assert(Math.abs(w2.overall.ratio / 12 - 1) < 0.05, 'ratio within 5%');
near(a2.T1, a1.T2, 1e-6, 'stage-2 input torque = stage-1 output torque'); near(w2.overall.T2, a1.T1 * w2.overall.ratio * 0.98 * 0.98, 1e-6 * w2.overall.T2, 'output torque');
assert(a1.ok && a2.ok && a1.u > a2.u, 'both stages pass; stage 1 slightly larger');
assert(w2.shafts.length === 3 && w2.shafts.every(s => D.STD_DIAMETERS.indexOf(s.d) >= 0 && s.sfFatigue >= 1.5 - 1e-6), 'three shafts, standard dia, fatigue SF met');
assert(w2.bearings.every(b => b.ok && b.d >= w2.shafts[w2.bearings.indexOf(b)].d), 'three bearings fit shafts');
assert(w2.shafts[1].Rmax > w2.shafts[0].Rmax * 0.5, 'intermediate shaft carries two gears');
assert(w2.keys.length === 4 && w2.bom.length >= 14, 'keys and BOM');
// الغلاف: حمل واحد في الوسط = F·L/4 وبدون تراكيب سيئة
const L0 = 120, one = D.envelope(L0, [{ x: 60, Ft: 1000, Fr: 364, Fa: 0, d: 50 }]);
near(one.M, Math.hypot(1000, 364) * L0 / 4, 1e-6, 'single central load: M = F L / 4'); near(one.R, Math.hypot(1000, 364) / 2, 1e-6, 'reaction = F/2');
const two = D.envelope(L0, [{ x: 40, Ft: 1000, Fr: 0, Fa: 0, d: 50 }, { x: 80, Ft: 1000, Fr: 0, Fa: 0, d: 50 }]);
near(two.M, 1000 * 40, 1e-6, 'two equal loads at L/3 and 2L/3: M = F L/3'); near(two.R, 1000, 1e-6, 'reaction = F (same-direction combo)');
const st = D.stiffness('c45', 30, 200, [{ x: 100, Ft: 800, Fr: 0, Fa: 0, d: 40, b: 20, rho: 7850 }], 1000);
near(st.defl, 800 * Math.pow(200, 3) / (48 * 206000 * Math.PI * Math.pow(30, 4) / 64), st.defl * 0.01, 'midspan deflection = F L^3 / 48 E I');
const rows = D.toRows(w2); assert(rows.length > 40, 'two-stage report rows');
const c2 = D.toCSV(w2), h2 = D.toHTML(w2); assert(!/NaN|undefined/.test(c2 + h2), 'two-stage csv/html clean');
const d2 = D.toDXF(w2, G); assert(d2 && !/NaN|undefined/.test(d2) && d2.indexOf('a2 = ') > 0 && (d2.match(/\nPOLYLINE/g) || []).length === 4, 'two-stage dxf: four gear outlines');
let sq = 0; d2.split('\n').forEach(l => { if (l === 'POLYLINE') sq++; if (l === 'SEQEND') sq--; }); assert(sq === 0, 'dxf polylines closed');
const wh = D.design({ ...inp, P: 7.5, ratio: 12, beta: 15 }); assert(wh.twoStage && wh.bearings[1].Fa >= 0 && wh.g1.Fa > 0, 'helical two-stage');
console.log('ALL DESIGN TESTS PASSED');
'''

MECH_DOCK_JS = r'''/* mech_dock.js: يجمع أزرار الأدوات العائمة داخل قائمة 🧰 الأدوات (يُحمَّل آخر سكربت) */
(function () {
  var IDS = ["zx-design-open", "zx-dyn", "zx-str", "zx-str-box", "zx-ch-open", "mechAdvOpen", "mechProOpen", "gearOpen"];
  var dock = null, title = null;
  function L(ar, en) { return document.documentElement && document.documentElement.lang === "en" ? en : ar; }
  function paint() { if (title) title.textContent = L("⚡ أدوات متقدمة", "⚡ Advanced tools"); }
  function ensure() {
    if (dock && dock.parentNode) return dock;
    var host = document.getElementById("mechTools");
    if (!host) return null;
    dock = document.createElement("div");
    dock.className = "toolbar"; dock.id = "zxDock"; dock.setAttribute("data-zx-skip", "1");
    title = document.createElement("span"); title.id = "zxDockTitle";
    dock.appendChild(title); paint();
    host.insertBefore(dock, host.firstChild);
    return dock;
  }
  function adopt() {
    var d = ensure(); if (!d) return;
    IDS.forEach(function (id) {
      var el = document.getElementById(id);
      if (el && el.parentNode !== d) d.appendChild(el);
    });
  }
  function start() {
    adopt();
    if (window.MutationObserver) {
      new MutationObserver(adopt).observe(document.body, { childList: true });
      new MutationObserver(paint).observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
    }
    setTimeout(adopt, 500); setTimeout(adopt, 2000);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start, { once: true });
  else start();
})();
'''


def install_mech_pro(html):
    if html.count('</body>') != 1 or html.count('</head>') != 1:
        print('   ! تعذر تثبيت مختبر PRO: مواضع HTML غير قياسية')
        return html
    html = html.replace('</head>', '<link rel="stylesheet" href="mech_pro.css">\n</head>')
    ui_guard = "<script>(function(){function install(){var props=document.getElementById('props');if(!props)return;var ids=['zx-scope','zx-csv','zx-scope-toggle'];function sync(){var open=getComputedStyle(props).display!=='none';ids.forEach(function(id){var el=document.getElementById(id);if(el)el.style.setProperty('visibility',open?'hidden':'visible','important');});}if(window.MutationObserver)new MutationObserver(sync).observe(props,{attributes:true,attributeFilter:['style','class']});window.addEventListener('resize',sync,{passive:true});sync();}if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install,{once:true});else install();})();</script>"
    html = html.replace('</body>', '<script src="mech_pro.js"></script>\n' + ui_guard + '\n<script src="mech_link.js"></script>\n<script src="gears/gear_core.js"></script>\n<script src="mech_design.js"></script>\n<script src="mech_dock.js"></script>\n</body>')
    return html


def main():
    print(">> MECH LAB MODULAR applied: split HTML, CSS, robot catalog and physics engine")
    os.makedirs(ASSETS_DIR, exist_ok=True)
    os.makedirs(PKG_DIR, exist_ok=True)
    mech_html = install_gears(apply_workshop_html(MECH_HTML))
    mech_html = install_mech_advanced(mech_html)
    mech_html = install_mech_pro(mech_html)
    write_file(MECH_HTML_PATH, mech_html)
    write_file(os.path.join(ASSETS_DIR, "mech_advanced.js"), MECH_ADVANCED_JS)
    write_file(os.path.join(ASSETS_DIR, "mech_advanced.css"), MECH_ADVANCED_CSS)
    write_file(os.path.join(ASSETS_DIR, "mech_pro.js"), MECH_PRO_JS)
    write_file(os.path.join(ASSETS_DIR, "mech_pro.css"), MECH_PRO_CSS)
    write_file(os.path.join(ASSETS_DIR, "mech_dock.js"), MECH_DOCK_JS)
    write_file(os.path.join(ASSETS_DIR, "mech_design.js"), MECH_DESIGN_JS)
    print("   + assets/mech_design.js  (مصمم النقل: معالج تروس/أعمدة/محامل/خوابير، مكتبة معايير ومواد، تقرير CSV/HTML وBOM، رسم DXF بالأبعاد)")
    write_file(os.path.join(ASSETS_DIR, "mech_link.js"), MECH_LINK_JS)
    print("   + assets/mech_link.js  (ربط حاسبات المكتب وPRO بالقطع الحية في المشهد)")
    print("   + assets/mech_dock.js  (الأزرار العائمة داخل قائمة الأدوات)")
    write_file(os.path.join(ASSETS_DIR, "mech_pro_reference.json"), MECH_PRO_REFERENCE_JSON)
    print("   + assets/mech_advanced.js + mech_advanced.css (مكتب التحليل V2)")
    print("   + assets/mech_pro.js + mech_pro.css + mech_pro_reference.json (مختبر PRO: FEM، تروس كوكبية، دوارات، تآكل، تشحيم، موائع، كلل، كامات)")
    write_file(os.path.join(ASSETS_DIR, "gear_link.js"), GEAR_LINK_JS)
    write_file(os.path.join(ASSETS_DIR, "challenges.js"), CHALLENGES_JS)
    write_file(os.path.join(ASSETS_DIR, "workshop.js"), build_workshop_js())
    write_file(os.path.join(ASSETS_DIR, "robot_parts.js"), ROBOT_PARTS_JS)
    write_file(os.path.join(ASSETS_DIR, "mech_fix.js"), MECH_FIX_JS)
    write_file(os.path.join(ASSETS_DIR, "robot_physics.js"), ROBOT_PHYSICS_JS)
    write_file(os.path.join(ASSETS_DIR, "mech_dynamics.js"), MECH_DYNAMICS_JS)
    write_file(os.path.join(ASSETS_DIR, "mech_dyn_bridge.js"), MECH_DYN_BRIDGE_JS)
    write_file(os.path.join(ASSETS_DIR, "mech_strength.js"), STRENGTH_JS)
    write_file(os.path.join(ASSETS_DIR, "measure_tools.js"), build_measure_js())
    errs = validate_real_parts()
    if errs:
        print("   ! حزمة القطع الحقيقية: أخطاء، لم تُكتب:", "; ".join(errs))
    else:
        write_file(os.path.join(ASSETS_DIR, "mech_real.js"), build_real_js())
    write_file(os.path.join(ASSETS_DIR, "mech_style.css"), MECH_STYLE_CSS)
    write_file(MECH_ACTIVITY_PATH, MECH_ACTIVITY_KT)
    print("   + assets/mech_sim.html")
    print("   + assets/robot_parts.js")
    print("   + assets/mech_fix.js  (إصلاحات: فيزياء جديدة، تراجع/إعادة، JSON)")
    print("   + assets/robot_physics.js")
    print("   + assets/challenges.js  (🎯 تحديات تُصحَّح آلياً ووضع الأستاذ)")
    print("   + assets/mech_dynamics.js  (نواة العزم والقصور: محرك، تروس، قابض، فرامل)")
    print("   + assets/mech_strength.js  (مقاومة المواد: إجهاد السن والعمود، معامل الأمان، كسر، كلل، تقديم العمر)")
    print("   + assets/mech_dyn_bridge.js  (زر 🧪 ديناميكا لتفعيلها على المشهد)")
    print("   + assets/measure_tools.js  (8 أدوات قياس حقيقية: قدمة، شريط، منقلة، ميزان ماء، سرعة دوران، مؤشر اختبار، عزم، ليزر)")
    print("   + assets/mech_real.js  (%d قطعة صارت حقيقية: ترس، نابض مخمّد، فرامل، قابض، وصلات أعمدة)" % len(REAL_PARTS))
    print("   + assets/workshop.js  (ورشة الميكانيك: %d قطعة جديدة و%d قالب)" % (sum(len(g[4]) for g in WS_GROUPS), len(WS_TEMPLATES)))
    print("   + assets/mech_style.css")
    print("   + MechSimulatorActivity.kt")
    patch_main_screen()
    patch_manifest()


# ==============================================================================
# اختبارات هندسة التروس (تحتاج Node.js):  python3 mech_patch.py --test
# ==============================================================================
GEAR_TEST_JS = r'''// تشغيل: python3 mech_patch.py --test
const G = require('../gears/gear_core.js'), assert = require('assert');
const base = {m:2,z1:20,z2:40,alpha:20,backlash:0.1,kerf:0,bore1:5,bore2:8};

function segX(a,b,c,d){const o=(p,q,r)=>(q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0]);
  return o(a,b,c)*o(a,b,d)<-1e-12 && o(c,d,a)*o(c,d,b)<-1e-12;}
function inside(pt,poly){let r=false;for(let i=0,j=poly.length-1;i<poly.length;j=i++){const a=poly[i],b=poly[j];
  if((a[1]>pt[1])!==(b[1]>pt[1]) && pt[0]<(b[0]-a[0])*(pt[1]-a[1])/(b[1]-a[1])+a[0]) r=!r;}return r;}
function place(poly,th,cx){const c=Math.cos(th),s=Math.sin(th);return poly.map(q=>[cx+q[0]*c-q[1]*s,q[0]*s+q[1]*c]);}
// عدد المواضع (خلال خطوة سن كاملة) التي يتداخل فيها المضلعان
function collisions(p,phaseError=0,N=120){
  const C=G.analyze(p).center, A=G.outline({...p,z:p.z1},0,40), B=G.outline({...p,z:p.z2},0,40);
  const near=(P,cx,R)=>P.map((q,i)=>[q,P[(i+1)%P.length]]).filter(e=>Math.hypot(e[0][0]-cx,e[0][1])<R);
  let bad=0;
  for(let k=0;k<N;k++){const th=2*Math.PI/p.z1*k/N;
    const a=place(A,th,0), b=place(B,G.mate(p,th)+phaseError,C);
    const ea=near(a,C,G.dims(p.m,p.z2,p.alpha).ra+p.m), eb=near(b,0,G.dims(p.m,p.z1,p.alpha).ra+p.m);
    if(ea.some(x=>eb.some(y=>segX(x[0],x[1],y[0],y[1]))) || ea.some(x=>inside(x[0],b)) || eb.some(y=>inside(y[0],a))) bad++;}
  return bad;
}
function selfX(P){let n=0;for(let i=0;i<P.length;i++)for(let j=i+2;j<P.length;j++){if(i===0&&j===P.length-1)continue;
  if(segX(P[i],P[(i+1)%P.length],P[j],P[(j+1)%P.length]))n++;}return n;}

// أبعاد قياسية
let d=G.dims(2,20,20); assert.strictEqual(d.rp,20); assert.strictEqual(d.ra,22); assert.strictEqual(d.rf,17.5);
assert(Math.abs(d.rb-18.7939)<1e-3);
let r=G.analyze(base); assert.strictEqual(r.center,60); assert.strictEqual(r.ratio,2);
assert(Math.abs(r.contact-1.64)<0.02,'contact '+r.contact);
// سمك السن على دائرة الخطوة = πm/2 − الخلوص/2
assert(Math.abs(2*20*G.halfAngle(d,20,0.1,0)-(Math.PI-0.05))<1e-9);
// تعويض الشق يزيد السمك بمقدار k/cos(a) تقريباً على دائرة الخطوة
const grow=2*20*(G.halfAngle(d,20,0.1,0.1)-G.halfAngle(d,20,0.1,0));
assert(Math.abs(grow-0.2/Math.cos(20*Math.PI/180))<1e-3);
// التعشيق دون تداخل لعدة أزواج
const pairs=[[20,40],[18,18],[20,21],[25,100],[17,60],[40,20],[32,13+7]];
for(const [z1,z2] of pairs) for(const alpha of [20,25]){
  const p={...base,z1,z2,alpha}; const n=collisions(p); console.log('mesh',z1,z2,alpha,'collisions',n); assert.strictEqual(n,0);
}
for(const m of [0.5,1,5]){const n=collisions({...base,m,backlash:0.05*m}); console.log('module',m,n); assert.strictEqual(n,0);}
console.log('14.5deg 40/60', collisions({...base,z1:40,z2:60,alpha:14.5}));
// الاختبار نفسه يجب أن يكتشف خطأ طور مقصوداً
assert(collisions(base,Math.PI/base.z2)>0);
// لا يتقاطع المحيط مع نفسه، مع تعويض الشق ودونه
let sx=0,cases=0;
for(const z of [8,12,17,20,41,42,60,150]) for(const alpha of [14.5,20,25]) for(const kerf of [0,0.2,0.5]){
  cases++; const n=selfX(G.outline({m:2,z,alpha,backlash:0.1},kerf)); if(n){sx++;console.log('self-intersect',z,alpha,kerf,n);} }
console.log('outline cases',cases,'bad',sx); assert.strictEqual(sx,0);
assert(G.validate(base).length===0);
assert(G.validate({...base,z1:5}).length>0); assert(G.validate({...base,bore1:100}).length>0); assert(G.validate({...base,m:NaN}).length>0);
assert(G.analyze({...base,z1:10}).warnings.length>0);
assert(!/NaN|undefined|Infinity/.test(G.toSVG(base)+G.toDXF(base)));

// تعويض الشق: المسافة العمودية من كل نقطة مُزاحة إلى المحيط الأصلي ≈ نصف عرض الشق
function distTo(P,q){let m=1e9;for(let i=0;i<P.length;i++){const a=P[i],b=P[(i+1)%P.length],dx=b[0]-a[0],dy=b[1]-a[1],l=dx*dx+dy*dy;
  const t=l?Math.max(0,Math.min(1,((q[0]-a[0])*dx+(q[1]-a[1])*dy)/l)):0;m=Math.min(m,Math.hypot(q[0]-a[0]-t*dx,q[1]-a[1]-t*dy));}return m;}
for(const z of [18,30,41,80]){const p={m:2,z,alpha:20,backlash:0.1},A=G.outline(p,0,200),B=G.outline(p,0.2,40);
  const ds=B.map(q=>distTo(A,q)),mx=Math.max(...ds),mn=Math.min(...ds);console.log('kerf offset z',z,mn.toFixed(4),mx.toFixed(4));
  // أدنى مسافة = نصف الشق. عند الزوايا الحادة تزيد هندسياً، ولا تتجاوز نصف الشق × √2
  assert(mn>0.099 && mx<0.1415);}
console.log('ALL TESTS PASSED');
'''


MECH_PRO_TEST_JS = "const assert=require('assert');const M=require(process.argv[2]);\nassert(Math.abs(M.planetary({sun:20,ring:80,sunRPM:1500,ringRPM:0}).sunRPM-1500)<1e-9);\nassert(M.gearStrength({Ft:1000,module:2,z:30,width:20}).safetyFactor>0);\nassert(M.beltDrive({d1:.2,d2:.4,center:1,v:8,mu:.3,tension1:500,tension2:150}).transmittedForceN===350);\nassert(M.chainDrive({teeth1:18,teeth2:54,pitch:.0127,speedRPM:900}).ratio===3);\nassert(M.balanceSinglePlane({massKg:.1,radiusM:.2,angleDeg:0,correctionRadiusM:.1}).correctionMassKg-.2<1e-12);\n{const e=M.ehlGear({viscosityPaS:.05,alphaPerGPa:20,speedMS:5,loadN:2000,widthM:.02,moduleMm:3,z1:20,z2:40,E1GPa:210,E2GPa:210,roughnessAum:.4,roughnessBum:.4});assert(Math.abs(e.minFilmThicknessUm-0.39)<0.02,'EHL '+e.minFilmThicknessUm);}\n{const x=M.lubrication({viscosityPaS:0.05,speedMS:2,loadN:1000,widthM:0.1,lengthM:0.05,roughnessAum:0.8,roughnessBum:0.6});assert(Math.abs(x.minFilmThicknessUm-0.05*Math.sqrt(0.16*0.05*2*0.1/1000)*1e6)<1e-9);assert(Math.abs(x.filmParameterLambda-x.minFilmThicknessUm)<1e-9);}\nassert(M.archardWear({loadN:100,slidingDistanceM:100,hardnessPa:1e9}).wearVolumeMM3>0);\nassert(M.pipeLoss({flowM3s:.001,diameterM:.03,lengthM:10}).headLossM>0);\nassert(M.pumpSystem({flowM3s:.001,headM:10}).shaftPowerW>0);\nassert(M.orificeFlow({pressureUpPa:500000,pressureDownPa:100000,temperatureK:300,areaM2:1e-5}).massFlowKgS>0);\nassert(M.fatigue({sigmaA:50,sigmaM:20,se:200,sut:600,sy:350}).safetyFactor>0);\nassert(M.camKinematics({liftM:.01,baseRadiusM:.03,omegaRadS:10,angleRad:1}).accelerationMS2!==undefined);\nassert(M.criticalSpeed({E:210e9,G:80e9,rho:7850,L:1,d:.02}).firstCriticalRPM>0);\nlet b=M.beamFE({lengthM:1,E:200e9,I:1e-6,elements:4,loads:[{node:2,type:'force',value:-1000}],supports:[{node:0,dofs:[0,1]},{node:4,dofs:[0]}]});assert(b.nodes.length===5);\nlet t=M.truss2D({nodes:[[0,0],[1,0],[.5,1]],elements:[{nodes:[0,1]},{nodes:[0,2]},{nodes:[1,2]}],loads:[{node:2,dof:1,value:-100}],constraints:[{node:0,dof:0},{node:0,dof:1},{node:1,dof:1}],E:200e9,area:.0001});assert(t.members.length===3);\nlet r=M.rk4({mass:1,stiffness:100,damping:1,force:t=>Math.sin(t),timestep:.001,duration:1});assert(r.history.length>10);\nconsole.log('MECH PRO SUITE V3 TESTS PASSED');"

MECH_LINK_TEST_JS = r'''// تشغيل: python3 mech_patch.py --test  (يختبر mech_link.js: لقطة القطعة وقيم حقول المكتب وPRO)
const vm = require('vm'), fs = require('fs'), assert = require('assert'), path = require('path');
const read = f => fs.readFileSync(path.join(__dirname, '..', f), 'utf8');
const PRO = require(path.join(__dirname, '..', 'mech_pro.js'));
const near = (a, b, tol, l) => { console.log('  ', l, (+a).toFixed(4), 'expected', (+b).toFixed(4)); assert(Math.abs(a - b) <= tol, l + ': ' + a + ' vs ' + b); };

function scene() {
  const sb = { console, bodies: [], teethOf: r => Math.max(6, Math.round(r / 3.3)), setTimeout: () => 0 };
  sb.window = sb;
  sb.document = { documentElement: { lang: 'ar' }, readyState: 'complete', createElement: () => ({ style: {}, setAttribute() {}, appendChild() {} }), getElementById: () => null };
  sb.step = () => {};
  sb.mechStrength = { settings: () => ({ mmPerPx: 1, faceMm: 10, shaftFrac: 0.3, kf: 0.6 }), weakest: () => null,
    props: m => ({ steel: { sy: 420, su: 620, se: 300 }, aluminum: { sy: 275, su: 310, se: 95 } })[m] || null };
  sb.mechDyn = { materials: { steel: { rho: 7850 }, aluminum: { rho: 2700 } } };
  sb.mechStrengthHook = () => {};
  vm.createContext(sb);
  vm.runInContext(read('mech_link.js'), sb);
  return sb;
}
const lewisY = z => Math.min(0.17, Math.max(0.04, 0.154 - 0.912 / z));

{ console.log('A) snapshot of a loaded gear: units and derived geometry');
  const sb = scene();
  const g = { id: 7, type: 'gear', mat: 'steel', size: 40, x: 0, y: 0, w: 2 * Math.PI, massKg: 0.05, thk: 1,
              str: { Ft: 500, T: 20, tooth: 0, shaft: 0, sf: 3, lifeH: Infinity } };
  sb.bodies.push(g);
  const s = sb.mechLink.snapshot(g);
  near(s.rpm, 60, 1e-9, 'rpm from rad/s');
  near(s.teeth, sb.teethOf(40), 0, 'teeth');
  near(s.moduleMm, 2 * 40 / s.teeth, 1e-9, 'module = 2R/z (mm)');
  near(s.shaftMm, 0.3 * 80, 1e-9, 'shaft diameter mm');
  near(s.F, 500 / Math.cos(20 * Math.PI / 180), 1e-9, 'resultant tooth force');
  assert(sb.mechLink.candidates().length === 1, 'loaded gear is a candidate');
}

{ console.log('B) PRO gear calculator reproduces the strength-module tooth stress');
  const sb = scene();
  const g = { id: 1, type: 'gear', mat: 'steel', size: 40, x: 0, y: 0, w: 0, massKg: 0.05, thk: 1, str: { Ft: 300, T: 5, tooth: 0, shaft: 0, sf: 2, lifeH: Infinity } };
  const s = sb.mechLink.snapshot(g), v = sb.mechLink.values('pro', 'gear', s);
  const r = PRO.gearStrength({ Ft: v.Ft, module: v.module, z: v.z, width: v.width, Y: v.Y, allowable: v.allowable });
  const sig = 300 / (s.faceMm * s.moduleMm * Math.PI * lewisY(s.teeth));          // معادلة لويس في mech_strength عند V=0 (Kv=1)
  near(r.bendingMPa, sig, sig * 1e-9, 'PRO bending stress = Lewis stress of the scene');
  near(r.safetyFactor, 420 / sig, 1e-6, 'safety factor vs yield');
}

{ console.log('C) bearing and shaft tabs of the desk: n, P, T, M, d, Sy');
  const sb = scene();
  const g = { id: 2, type: 'gear', mat: 'steel', size: 30, x: 0, y: 0, w: 4 * Math.PI, massKg: 0.02, str: { Ft: 400, T: 12, tooth: 0, shaft: 0, sf: 2, lifeH: 5 } };
  const s = sb.mechLink.snapshot(g), F = 400 / Math.cos(20 * Math.PI / 180);
  let v = sb.mechLink.values('adv', 'bearing', s);
  near(v.n, 120, 1e-9, 'n rpm'); near(v.P, F / 2000, 1e-9, 'P kN = F/2');
  v = sb.mechLink.values('adv', 'shaft', s, { L: 200 });
  near(v.T, 12, 1e-9, 'T'); near(v.M, F * 200 / 4 / 1000, 1e-9, 'M = F L / 4 in N·m'); near(v.d, 0.3 * 60, 1e-9, 'd'); near(v.Sy, 420, 1e-9, 'Sy');
  near(sb.mechLink.values('adv', 'vibration', s).mass, 0.02, 1e-12, 'mass');
}

{ console.log('D) belt: force captured from the bridge hook, tensions satisfy the capstan margin and the PRO calculator');
  const sb = scene();
  const A = { id: 1, type: 'pulley', mat: 'steel', size: 30, x: 0, y: 0, w: 6, massKg: 0.02 };
  const C = { id: 2, type: 'pulley', mat: 'steel', size: 30, x: 200, y: 0, w: -6, massKg: 0.02 };
  sb.bodies.push(A, C);
  sb.mechStrengthHook({ kind: 'belt', a: A, c: C }, { torqueA: 0.15, torqueB: -0.15 });
  near(A._beltF, 0.15 / 0.03, 1e-9, 'belt net force = T / r');
  const s = sb.mechLink.snapshot(A);
  assert(s.belt && Math.abs(s.belt.center - 0.2) < 1e-9, 'center distance in m');
  const v = sb.mechLink.values('pro', 'belt', s, { mu: 0.3 });
  near(v.tension1 - v.tension2, 5, 1e-9, 'T1 - T2 = net force');
  near(v.tension1 / v.tension2, 1 + 5 / v.tension2, 1e-9, 'ratio consistent');
  const cap = Math.exp(0.3 * Math.PI), minT2 = 5 / (cap - 1);
  near(v.tension2 / minT2, 1.25, 1e-9, 'slack side = 1.25 x no-slip minimum');
  const r = PRO.beltDrive({ d1: v.d1, d2: v.d2, center: v.center, v: v.v, mu: 0.3, tension1: v.tension1, tension2: v.tension2 });
  assert(r.slipRisk === false, 'no slip at the 25% margin');
  near(r.transmittedForceN, 5, 1e-9, 'PRO transmitted force = scene net force');
  const ch = sb.mechLink.values('pro', 'chain', s);
  assert(ch.teeth1 > 0 && ch.teeth2 > 0 && ch.speedRPM > 0, 'chain tab gets teeth and rpm');
  assert(Object.keys(sb.mechLink.values('pro', 'belt', sb.mechLink.snapshot({ id: 9, type: 'gear', size: 30, x: 0, y: 0, w: 1 }))).length === 0, 'a part with no belt fills nothing');
}

{ console.log('E) fatigue, critical speed, lubrication: materials and loads from the scene');
  const sb = scene();
  const g = { id: 3, type: 'gear', mat: 'aluminum', size: 30, x: 0, y: 0, w: 10, massKg: 0.01, thk: 2, str: { Ft: 100, T: 3, tooth: 80, shaft: 10, sf: 3.4, lifeH: 1e5 } };
  const s = sb.mechLink.snapshot(g);
  let v = sb.mechLink.values('pro', 'fatigue', s);
  near(v.sigmaA, 40, 1e-9, 'sigmaA = tooth/2 (pulsating)'); near(v.sigmaM, 40, 1e-9, 'sigmaM'); near(v.se, 95 * 0.6, 1e-9, 'se = se0 * kf'); near(v.sut, 310, 1e-9, 'sut'); near(v.sy, 275, 1e-9, 'sy');
  const r = PRO.fatigue({ sigmaA: v.sigmaA, sigmaM: v.sigmaM, se: v.se, sut: v.sut, sy: v.sy });
  assert(isFinite(r.safetyFactor), 'PRO fatigue runs on the filled values');
  v = sb.mechLink.values('pro', 'critical', s);
  near(v.E, 70e9, 1, 'E aluminium'); near(v.rho, 2700, 1e-9, 'rho aluminium'); near(v.d, 0.018, 1e-9, 'd in m');
  assert(PRO.criticalSpeed({ E: v.E, G: 26e9, rho: v.rho, L: 0.3, d: v.d }).firstCriticalRPM > 0, 'critical speed runs');
  v = sb.mechLink.values('pro', 'lube', s);
  near(v.widthM, 0.02, 1e-9, 'face width m (thk 2)'); near(v.loadN, 100, 1e-9, 'load N'); near(v.speedMS, 10 * 0.03, 1e-9, 'pitch-line speed');
}

{ { const sb = scene();
  const a = { id: 1, type: 'gear', mat: 'steel', size: 30, x: 0, y: 0, w: 5 }, c = { id: 2, type: 'gear', mat: 'aluminum', size: 60, x: 90, y: 0, w: -2.5 };
  sb.mechStrengthHook({ kind: 'gear', a: a, c: c }, { torqueA: 1, torqueB: -2 });
  const v = sb.mechLink.values('pro', 'ehl', sb.mechLink.snapshot(a));
  assert(v.z2 > v.z1 && v.E2GPa === 70, 'mate gear fills z2 and E2'); }
console.log('F) no data: nothing is filled and nothing throws');
  const sb = scene();
  const g = { id: 4, type: 'gear', size: 30, x: 0, y: 0, w: 0 };
  const s = sb.mechLink.snapshot(g);
  ['bearing', 'shaft', 'vibration'].forEach(k => assert.doesNotThrow(() => sb.mechLink.values('adv', k, s)));
  ['gear', 'belt', 'chain', 'critical', 'balance', 'fatigue', 'wear', 'lube', 'ehl'].forEach(k => assert.doesNotThrow(() => sb.mechLink.values('pro', k, s)));
  assert(Object.keys(sb.mechLink.values('pro', 'gear', s)).indexOf('Ft') < 0, 'no tooth load: Ft not filled');
  assert(sb.mechLink.candidates().length === 0 && sb.mechLink.summary(null) === '', 'no candidates, empty summary');
}
console.log('ALL LINK TESTS PASSED');
'''


def run_tests():
    """يشغّل الاختبارات في مجلد مؤقت دون المساس بالمشروع. يعيد 0 عند النجاح."""
    if not shutil.which("node"):
        print("تعذّر تشغيل الاختبارات: Node.js غير مثبت.")
        return 2
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "gears"))
        os.makedirs(os.path.join(tmp, "tests"))
        write_file(os.path.join(tmp, "gears", "gear_core.js"), GEAR_CORE_JS)
        test_path = os.path.join(tmp, "tests", "test_gears.js")
        write_file(test_path, GEAR_TEST_JS)
        rc = subprocess.call(["node", test_path])
        write_file(os.path.join(tmp, "measure_tools.js"), build_measure_js())
        mt_path = os.path.join(tmp, "tests", "test_measure.js")
        write_file(mt_path, MEASURE_TEST_JS)
        rc = rc or subprocess.call(["node", mt_path])
        errs = validate_real_parts()
        if errs:
            print("حزمة القطع الحقيقية:", errs)
            return 1
        write_file(os.path.join(tmp, "mech_real.js"), build_real_js())
        rl_path = os.path.join(tmp, "tests", "test_real.js")
        write_file(rl_path, REAL_TEST_JS)
        rc = rc or subprocess.call(["node", rl_path])
        write_file(os.path.join(tmp, "mech_dynamics.js"), MECH_DYNAMICS_JS)
        dyn_path = os.path.join(tmp, "tests", "test_dynamics.js")
        write_file(dyn_path, DYN_TEST_JS)
        rc = rc or subprocess.call(["node", dyn_path])
        write_file(os.path.join(tmp, "mech_dyn_bridge.js"), MECH_DYN_BRIDGE_JS)
        write_file(os.path.join(tmp, "real_parts.json"), json.dumps({p["id"]: {"base": p["base"], "set": p["set"]} for p in REAL_PARTS}))
        br_path = os.path.join(tmp, "tests", "test_bridge.js")
        write_file(br_path, DYN_BRIDGE_TEST_JS)
        write_file(os.path.join(tmp, "challenges.js"), CHALLENGES_JS)
        rc = rc or subprocess.call(["node", br_path])
        write_file(os.path.join(tmp, "mech_strength.js"), STRENGTH_JS)
        st_path = os.path.join(tmp, "tests", "test_strength.js")
        write_file(st_path, STRENGTH_TEST_JS)
        rc = rc or subprocess.call(["node", st_path])
        write_file(os.path.join(tmp, "mech_pro.js"), MECH_PRO_JS)
        write_file(os.path.join(tmp, "mech_link.js"), MECH_LINK_JS)
        lk_path = os.path.join(tmp, "tests", "test_link.js")
        write_file(lk_path, MECH_LINK_TEST_JS)
        rc = rc or subprocess.call(["node", lk_path])
        write_file(os.path.join(tmp, "mech_design.js"), MECH_DESIGN_JS)
        ds_path = os.path.join(tmp, "tests", "test_design.js")
        write_file(ds_path, MECH_DESIGN_TEST_JS)
        rc = rc or subprocess.call(["node", ds_path])
        adv_path = os.path.join(tmp, "mech_advanced.js")
        write_file(adv_path, MECH_ADVANCED_JS)
        test_adv = os.path.join(tmp, "tests", "test_advanced.js")
        write_file(test_adv, MECH_ADVANCED_TEST_JS)
        return rc or subprocess.call(["node", test_adv, adv_path])


if __name__ == '__main__' and '--pro-test' in sys.argv:
    import tempfile
    with tempfile.TemporaryDirectory() as _t:
        _js=os.path.join(_t,'mech_pro.js'); _test=os.path.join(_t,'test.js')
        open(_js,'w',encoding='utf-8').write(MECH_PRO_JS)
        open(_test,'w',encoding='utf-8').write(MECH_PRO_TEST_JS)
        raise SystemExit(subprocess.call(['node',_test,_js]))

if __name__ == "__main__":
    if "--test" in sys.argv[1:]:
        sys.exit(run_tests())
    main()
