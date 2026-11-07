<!DOCTYPE html>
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
  <button id="btnClose" onclick="if(window.Android&&Android.close){Android.close();}else{history.back();}">✕</button>
</header>
<div id="tools">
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
  <button class="
