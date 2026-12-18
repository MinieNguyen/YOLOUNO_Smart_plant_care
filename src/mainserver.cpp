#include "mainserver.h"
#include <WiFi.h>
#include <WebServer.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>

#include "credential.h"
#include "global.h"
#include "pump_control.h"
#include <ArduinoJson.h>
#include <PubSubClient.h>

// MQTT client được khai báo trong main.cpp
extern PubSubClient client;
extern bool pumpAutoMode;
extern bool pumpState;

// alarm_status order: AI, SOIL, TEMP, HUM
extern bool alarm_status[4];
extern SemaphoreHandle_t alarmMutex;

//static bool webWateringActive = false;
//static unsigned long webPumpStopAt = 0;
//volatile bool webAutoMode = false;

WebServer server(80);

unsigned long connect_start_ms = 0;
bool connecting = false;

String mainPage(){
  return R"rawliteral(
<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Smart Plant Care</title>

<style>
:root {
  color-scheme: dark;
  --bg: #151F2B;
  --surface: #202C3A;
  --surface-2: #263545;
  --surface-3: #2D3D4F;
  --text: #E6EDF3;
  --muted: #9AAABD;
  --border: #344557;
  --green: #00A88F;
  --green-dark: #00C5A5;
  --temperature: #F05B62;
  --humidity: #4D8DFF;
  --soil: #8BC34A;
  --danger-bg: #492B35;
  --danger-text: #FF8A91;
}
* { box-sizing: border-box; }

body {
  margin: 0;
  font-family: "Segoe UI", Arial, sans-serif;
  background: var(--bg);
  color: var(--text);
}
header {
  background: var(--surface);
  padding: 18px 4%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  border-bottom: 1px solid var(--border);
  box-shadow: 0 5px 18px #00000035;
}
.brand { display:flex; align-items:center; gap:12px; }
.logo {
  font-size:30px; background:var(--surface-3);
  padding:9px; border:1px solid var(--border); border-radius:12px;
}
h1 { font-size:21px; margin:0; color:var(--text); }
.subtitle { color:var(--muted); font-size:12px; margin-top:5px; }
.network {
  background:#123D3A; color:#5BE0C5; padding:9px 14px;
  border:1px solid #17675D; border-radius:20px;
  font-size:12px; font-weight:bold;
}
main { max-width:1440px; margin:auto; padding:24px 3%; }
.welcome { margin-bottom:20px; }
.welcome h2 { margin:0 0 6px; font-size:24px; color:var(--text); }
.welcome p { color:var(--muted); margin:0; font-size:13px; }
.section-title { font-size:16px; margin:24px 0 12px; color:#D8E3ED; }
.sensor-grid {
  display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:14px;
}
.card {
  background:var(--surface); color:var(--text);
  border:1px solid var(--border); border-radius:12px;
  padding:20px; box-shadow:0 8px 22px #00000030;
}
.sensor-card {
  display:flex; align-items:center; justify-content:space-between;
  min-height:112px; gap:12px;
}
.sensor-name { font-size:16px; font-weight:700; }
.sensor-note { color:var(--muted); font-size:12px; margin-top:7px; }
.sensor-icon { font-size:30px; margin-right:12px; }
.sensor-value {
  font-size:clamp(25px,3vw,36px); font-weight:700;
  white-space:nowrap; color:var(--text);
}
.sensor-card:nth-child(1) .sensor-value { color:var(--temperature); }
.sensor-card:nth-child(2) .sensor-value { color:var(--humidity); }
.sensor-card:nth-child(3) .sensor-value { color:var(--soil); }
.unit { font-size:17px; }
.predict-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 14px;
}

.predict-card {
    background: var(--surface-2);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 18px 20px;
    min-height: 115px;
}

.predict-label {
    color: var(--muted);
    font-size: 13px;
    margin-bottom: 12px;
}

.predict-value {
    font-size: clamp(24px, 2.5vw, 32px);
    font-weight: 700;
}

.predict-temp { color: var(--temperature); }
.predict-hum  { color: var(--humidity); }
.predict-soil { color: var(--soil); }

.predict-status {
    color: var(--muted);
    font-size: 12px;
    margin-top: 8px;
}

@media(max-width:900px) {
    .predict-grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
}

@media(max-width:600px) {
    .predict-grid {
        grid-template-columns: 1fr;
    }
}
.chart-card { padding:20px; }
.chart-header {
  display:flex; justify-content:space-between; align-items:center;
  gap:10px; flex-wrap:wrap;
}
.chart-header h3 { margin:0; font-size:16px; color:var(--text); }
select {
  border:1px solid var(--border); border-radius:8px; padding:9px 12px;
  background:var(--surface-2); color:var(--text);
}
#sensorChart { width:100%; height:300px; display:block; margin-top:12px; }
.chart-legend { display:flex; gap:18px; flex-wrap:wrap; margin-top:10px; color:var(--muted); font-size:12px; }
.legend-dot { display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:6px; }
.legend-bar { border-radius:2px; }
.alarm-grid { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:14px; }
.alarm-card { background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:18px; min-height:105px; }
.alarm-title { color:var(--muted); font-size:13px; margin-bottom:12px; }
.alarm-value { font-size:21px; font-weight:700; }
.alarm-normal { color:#00C5A5; }
.alarm-active { color:#FF8A91; }
@media(max-width:900px){ .alarm-grid{grid-template-columns:repeat(2,minmax(0,1fr));} }
@media(max-width:480px){ .alarm-grid{grid-template-columns:1fr;} }
.control-card {
  display:flex; align-items:center; justify-content:space-between;
  gap:15px; flex-wrap:wrap;
}
.control-title { font-size:17px; font-weight:bold; }
.control-description { color:var(--muted); font-size:12px; margin-top:7px; }
.mode-buttons,.pump-buttons { display:flex; gap:9px; flex-wrap:wrap; }
button {
  border:1px solid transparent; border-radius:8px; padding:12px 19px;
  cursor:pointer; font-size:13px; font-weight:bold; transition:background .2s,border .2s;
}
button:disabled { opacity:.45; cursor:not-allowed; }
.btn-active { background:var(--green); color:#071F1D; }
.btn-active:hover { background:#16C6AA; }
.btn-idle { background:var(--surface-3); color:var(--text); border-color:var(--border); }
.btn-idle:hover { background:#354A5F; }
.btn-danger { background:var(--danger-bg); color:var(--danger-text); border-color:#70404A; }
.pump-status {
  margin-top:15px; padding:13px; background:var(--surface-2);
  border:1px solid var(--border); border-radius:8px; font-size:14px;
}
.info-row {
  display:flex; justify-content:space-between; padding:13px 0;
  border-bottom:1px solid var(--border); font-size:13px;
}
.info-row:last-child { border-bottom:0; }
.settings-btn {
  width:100%; margin-top:15px; background:#123D3A;
  color:#5BE0C5; border:1px solid #17675D;
}
footer { text-align:center; color:var(--muted); font-size:11px; padding:20px; }
@media(max-width:900px) {
  main { padding:20px 3%; }
  .sensor-grid { grid-template-columns:repeat(2,minmax(0,1fr)); }
}
@media(max-width:600px) {
  .sensor-grid { grid-template-columns:1fr; }
  header { padding:14px 4%; }
  h1 { font-size:17px; }
  .sensor-value { font-size:29px; }
  .control-card { align-items:flex-start; }
}
/* ===== Status Cards ===== */
.status-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 14px;
    margin-top: 14px;
}

.status-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 20px;
    box-shadow: 0 8px 22px #00000030;
    min-height: 125px;
}

.status-title {
    color: var(--muted);
    font-size: 13px;
    margin-bottom: 12px;
}

.status-value {
    font-size: 22px;
    font-weight: 700;
}

.status-note {
    color: var(--muted);
    font-size: 12px;
    margin-top: 8px;
}

.status-on {
    color: #00C5A5;
}

.status-off {
    color: #FF8A91;
}

@media(max-width:600px) {
    .status-grid {
        grid-template-columns: 1fr;
    }
}
</style>
</head>

<body>

<header>
  <div class="brand">
    <div class="logo">🌱</div>
    <div>
      <h1>Smart Plant Care</h1>
      <div class="subtitle">Plant Monitoring & Watering System</div>
    </div>
  </div>
  <div class="network" id="headerNetworkStatus">Đang kết nối...</div>
</header>

<main>
  <div class="welcome">
    <h2>Plant Dashboard</h2>
    <p>Giám sát môi trường và điều khiển tưới cây</p>
  </div>

  <h3 class="section-title">🌿 Sensor Monitor</h3>
  <div class="sensor-grid">
    <div class="card sensor-card">
      <div>
        <div class="sensor-name">🌡️ Temperature</div>
        <div class="sensor-note">Nhiệt độ không khí</div>
      </div>
      <div class="sensor-value">
        <span id="temp">--</span><span class="unit"> °C</span>
      </div>
    </div>

    <div class="card sensor-card">
      <div>
        <div class="sensor-name">💧 Humidity</div>
        <div class="sensor-note">Độ ẩm không khí</div>
      </div>
      <div class="sensor-value">
        <span id="hum">--</span><span class="unit"> %</span>
      </div>
    </div>

    <div class="card sensor-card">
      <div>
        <div class="sensor-name">🌿 Soil Moisture</div>
        <div class="sensor-note">Độ ẩm đất</div>
      </div>
      <div class="sensor-value">
        <span id="soil">--</span><span class="unit"> %</span>
      </div>
    </div>
  </div>


<h3 class="section-title">🧠 TinyML Prediction</h3>

<div class="predict-grid">

  <div class="predict-card">
    <div class="predict-label">
      🌡️ Temperature Prediction
    </div>
    <div class="predict-value predict-temp">
      <span id="predTemp">--</span> °C
    </div>
    <div class="predict-status" id="predTempStatus">
      Waiting for prediction...
    </div>
  </div>

  <div class="predict-card">
    <div class="predict-label">
      💧 Humidity Prediction
    </div>
    <div class="predict-value predict-hum">
      <span id="predHum">--</span> %
    </div>
    <div class="predict-status" id="predHumStatus">
      Waiting for prediction...
    </div>
  </div>

  <div class="predict-card">
    <div class="predict-label">
      🌿 Soil Moisture Prediction
    </div>
    <div class="predict-value predict-soil">
      <span id="predSoil">--</span> %
    </div>
    <div class="predict-status" id="predSoilStatus">
      Waiting for prediction...
    </div>
  </div>

</div>

  <h3 class="section-title">📊 Sensor History</h3>
  <div class="card chart-card">
    <div class="chart-header">
      <h3>Lịch sử dữ liệu cảm biến</h3>

    </div>
    <canvas id="sensorChart"></canvas>
    <div class="chart-legend">
      <span><i class="legend-dot legend-bar" style="background:#4D8DFF"></i>Độ ẩm không khí (%) – cột</span>
      <span><i class="legend-dot legend-bar" style="background:#8BC34A"></i>Độ ẩm đất (%) – cột</span>
      <span><i class="legend-dot" style="background:#F05B62"></i>Nhiệt độ (°C) – đường</span>
    </div>
    <div class="sensor-note">Ba chỉ số hiển thị đồng thời; lưu tối đa 30 mẫu trong phiên truy cập hiện tại.</div>
  </div>

  <h3 class="section-title">🚿 Pump Control</h3>
  <div class="card">
      <div class="control-card">
          <div>
              <div class="control-title">Watering Mode</div>
              <div class="control-description">
                  Chọn chế độ vận hành máy bơm
              </div>
          </div>

          <div class="mode-buttons">
              <button id="autoBtn"
                      class="btn-active"
                      onclick="setMode('AUTO')">
                  🤖 AUTO
              </button>

              <button id="manualBtn"
                      class="btn-idle"
                      onclick="setMode('MANUAL')">
                  ✋ MANUAL
              </button>
          </div>
      </div>

      <div class="pump-buttons" style="margin-top:20px">
          <button id="wateringBtn" class="btn-active" onclick="setPump()">
              💧 WATERING
          </button>
      </div>

      <div class="sensor-note" id="controlNote">
          Chế độ AUTO: máy bơm được điều khiển tự động.
      </div>
  </div>

  <h3 class="section-title">🚨 Alarm Monitor</h3>
  <div class="alarm-grid">
    <div class="alarm-card"><div class="alarm-title">🧠 AI Alarm</div><div class="alarm-value alarm-normal" id="alarmAI">Normal</div></div>
    <div class="alarm-card"><div class="alarm-title">🌿 Soil Alarm</div><div class="alarm-value alarm-normal" id="alarmSoil">Normal</div></div>
    <div class="alarm-card"><div class="alarm-title">🌡️ Temperature Alarm</div><div class="alarm-value alarm-normal" id="alarmTemp">Normal</div></div>
    <div class="alarm-card"><div class="alarm-title">💧 Humidity Alarm</div><div class="alarm-value alarm-normal" id="alarmHum">Normal</div></div>
  </div>

  <h3 class="section-title">📡 System Status</h3>

  <div class="status-grid">

      <div class="status-card">
          <div class="status-title">🚿 Pump State</div>
          <div class="status-value" id="pumpStatus">OFF</div>
          <div class="status-note" id="pumpNote">
              Pump is currently stopped
          </div>
      </div>

      <div class="status-card">
          <div class="status-title">⚙️ Control Mode</div>
          <div class="status-value" id="modeStatus">AUTO</div>
          <div class="status-note">Operating mode</div>
      </div>

      <div class="status-card">
          <div class="status-title">📶 Wi-Fi Mode</div>
          <div class="status-value" id="wifiMode">--</div>
          <div class="status-note">Network operating mode</div>
      </div>

      <div class="status-card">
          <div class="status-title">🌐 Wi-Fi Connection</div>
          <div class="status-value" id="wifiConnection">--</div>
          <div class="status-note" id="networkStatus">
              Waiting for connection
          </div>
      </div>

      <div class="status-card">
          <div class="status-title">🕒 Data Status</div>
          <div class="status-value status-on" id="dataStatus">
              Waiting
          </div>
          <div class="status-note" id="lastUpdate">
              No data received
          </div>
      </div>

  </div>
</main>

<footer>Smart Plant Care · ESP32-S3 Local Webserver</footer>

<script>

let historyData = [];
let currentMode = 'AUTO';
let isUpdating = false;
let modePending = false;
let pumpPending = false;
let requestedMode = 'AUTO';

async function refreshData() {
    if (isUpdating) return;
    isUpdating = true;

    try {
        const response = await fetch('/sensors', {
            method: 'GET',
            cache: 'no-store'
        });

        if (!response.ok) {
            throw new Error('HTTP ' + response.status);
        }

        const d = await response.json();

        document.getElementById('temp').innerText =
            Number(d.temp).toFixed(1);

        document.getElementById('hum').innerText =
            Number(d.hum).toFixed(1);

        document.getElementById('soil').innerText =
            Number(d.soil_percent).toFixed(1);

        // TinyML Prediction
        if (d.prediction_ready === true) {
            document.getElementById('predTemp').innerText =
                Number(d.predicted_temperature).toFixed(1);

            document.getElementById('predHum').innerText =
                Number(d.predicted_humidity).toFixed(1);

            document.getElementById('predSoil').innerText =
                Number(d.predicted_soil_percent).toFixed(1);

            document.getElementById('predTempStatus').innerText =
                'Prediction ready';

            document.getElementById('predHumStatus').innerText =
                'Prediction ready';

            document.getElementById('predSoilStatus').innerText =
                'Prediction ready';
        } else {
            document.getElementById('predTemp').innerText = '--';
            document.getElementById('predHum').innerText = '--';
            document.getElementById('predSoil').innerText = '--';

            document.getElementById('predTempStatus').innerText =
                'Waiting for TinyML';

            document.getElementById('predHumStatus').innerText =
                'Waiting for TinyML';

            document.getElementById('predSoilStatus').innerText =
                'Waiting for TinyML';
        }

        // Pump state
        const pump = d.pump || 'OFF';
        const pumpElement = document.getElementById('pumpStatus');

        pumpElement.innerText = pump;
        pumpElement.className =
            'status-value ' + (pump === 'ON' ? 'status-on' : 'status-off');

        const remaining = Math.ceil(Number(d.watering_remaining_ms || 0) / 1000);
        document.getElementById('pumpNote').innerText = pump === 'ON'
            ? (remaining > 0 ? 'Watering · tự tắt sau ' + remaining + ' giây' : 'Pump is running')
            : 'Pump is stopped';
        setAlarmCard('alarmAI', d.alarm_ai);
        setAlarmCard('alarmSoil', d.alarm_soil);
        setAlarmCard('alarmTemp', d.alarm_temp);
        setAlarmCard('alarmHum', d.alarm_hum);
        const wateringBtn = document.getElementById('wateringBtn');
        wateringBtn.dataset.running = pump === 'ON' ? 'true' : 'false';
        wateringBtn.disabled = currentMode === 'AUTO' || pump === 'ON';
        wateringBtn.innerText = pump === 'ON' && remaining > 0
            ? '💧 WATERING (' + remaining + 's)' : '💧 WATERING';

        if (d.control_mode === 'AUTO' || d.control_mode === 'MANUAL') {
            currentMode = d.control_mode;
        }

        document.getElementById('modeStatus').innerText = currentMode;

        // Gateway đã xác nhận đúng mode yêu cầu thì kết thúc trạng thái chờ.
        if (modePending && currentMode === requestedMode) {
            modePending = false;
            document.getElementById('controlNote').innerText =
                'Đã xác nhận chế độ ' + currentMode;
        }

        if (pump === 'ON') {
            pumpPending = false;
        }

        updateModeUI();
        updateModeUI();

        // Wi-Fi
        document.getElementById('wifiMode').innerText = d.mode || '--';

        document.getElementById('wifiConnection').innerText =
            d.wifi || 'Disconnected';

        document.getElementById('headerNetworkStatus').innerText =
            d.wifi === 'Connected' ? '● ONLINE' : '● OFFLINE';

        document.getElementById('headerNetworkStatus').className =
            'status-note ' +
            (d.wifi === 'Connected' ? 'status-on' : 'status-off');

        // Data status
        document.getElementById('dataStatus').innerText = 'ONLINE';

        document.getElementById('lastUpdate').innerText =
            'Last update: ' + new Date().toLocaleTimeString('vi-VN');

        // Sensor history
        historyData.push({
            time: new Date().toLocaleTimeString('vi-VN'),
            temp: Number(d.temp),
            hum: Number(d.hum),
            soil: Number(d.soil_percent)
        });

        if (historyData.length > 30) historyData.shift();

        drawChart();

    } catch (error) {
        console.error('[Dashboard]', error);

        document.getElementById('dataStatus').innerText = 'OFFLINE';
        document.getElementById('lastUpdate').innerText =
            'Cannot receive sensor data';
    } finally {
        isUpdating = false;
    }
}

function updateModeUI() {
    const isAuto = currentMode === 'AUTO';

    document.getElementById('autoBtn').className =
        isAuto ? 'btn-active' : 'btn-idle';

    document.getElementById('manualBtn').className =
        isAuto ? 'btn-idle' : 'btn-active';

    const wateringBtn = document.getElementById('wateringBtn');
    const pumpIsRunning = wateringBtn.dataset.running === 'true';

    // Khóa nút khi AUTO, đang chờ đổi mode,
    // đang chờ lệnh bơm hoặc bơm đã chạy.
    wateringBtn.disabled =
        isAuto || modePending || pumpPending || pumpIsRunning;

    if (modePending) {
        document.getElementById('controlNote').innerText =
            'Đang chờ Gateway xác nhận chế độ ' + requestedMode;
    } else {
        document.getElementById('controlNote').innerText = isAuto
            ? 'Chế độ AUTO: máy bơm được điều khiển tự động.'
            : 'Chế độ MANUAL: nhấn WATERING để tưới trong 5 giây.';
    }
}

async function setMode(mode) {
    if (modePending) return;

    requestedMode = mode;
    modePending = true;
    updateModeUI();

    document.getElementById('controlNote').innerText =
        'Đang gửi yêu cầu ' + mode + ' đến Gateway...';

    try {
        const response = await fetch(
            '/mode?mode=' + encodeURIComponent(mode),
            { method: 'GET', cache: 'no-store' }
        );

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || 'Mode error');
        }

        document.getElementById('controlNote').innerText =
            'Đã gửi yêu cầu ' + mode + '. Đang chờ xác nhận MQTT...';

        // Poll để đợi ESP32 nhận mode/status từ Gateway.
        let attempts = 0;

        const checkMode = setInterval(async () => {
            attempts++;
            await refreshData();

            if (!modePending || attempts >= 10) {
                clearInterval(checkMode);

                if (modePending) {
                    modePending = false;
                    updateModeUI();
                    document.getElementById('controlNote').innerText =
                        'Chưa nhận được xác nhận từ Gateway. Hãy kiểm tra MQTT.';
                }
            }
        }, 500);

    } catch (error) {
        console.error('[MODE ERROR]', error);
        modePending = false;
        updateModeUI();
        alert('Không thể gửi yêu cầu đổi chế độ: ' + error.message);
    }
}

async function setPump() {
    if (currentMode !== 'MANUAL' || modePending || pumpPending) {
        return;
    }

    const wateringBtn = document.getElementById('wateringBtn');

    wateringBtn.disabled = true;
    pumpPending = true;
    updateModeUI();

    try {
        const response = await fetch('/pump?state=ON', {
            method: 'GET',
            cache: 'no-store'
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || 'Pump error');
        }

        document.getElementById('pumpNote').innerText =
            'Đã gửi yêu cầu. Đang chờ Gateway và ESP32 xác nhận...';

        wateringBtn.innerText = '💧 WAITING...';

        setTimeout(refreshData, 500);

    } catch (error) {
        console.error('[WATERING ERROR]', error);

        pumpPending = false;
        wateringBtn.disabled = false;
        wateringBtn.innerText = '💧 WATERING';

        updateModeUI();
        alert('Không thể gửi lệnh tưới: ' + error.message);
    }
    let attempts = 0;

    const checkPump = setInterval(async () => {
        attempts++;
        await refreshData();

        if (!pumpPending || attempts >= 10) {
            clearInterval(checkPump);

            if (pumpPending) {
                pumpPending = false;
                updateModeUI();

                document.getElementById('pumpNote').innerText =
                    'Chưa nhận được xác nhận bơm. Kiểm tra Gateway/ESP32.';
            }
        }
    }, 500);
}

function setAlarmCard(id, isAlarm) {
    const element = document.getElementById(id);
    const active = isAlarm === true;
    element.innerText = active ? 'Alarm' : 'Normal';
    element.className = 'alarm-value ' + (active ? 'alarm-active' : 'alarm-normal');
}

function drawChart() {
  const canvas = document.getElementById('sensorChart');
  const rect = canvas.getBoundingClientRect();
  if (!rect.width) return;
  const ratio = window.devicePixelRatio || 1;
  const h = 300, w = rect.width;
  canvas.width = Math.floor(w * ratio);
  canvas.height = Math.floor(h * ratio);
  const ctx = canvas.getContext('2d');
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);

  const left = 42, right = 42, top = 18, bottom = 34;
  const plotW = w - left - right, plotH = h - top - bottom;
  ctx.clearRect(0, 0, w, h);
  ctx.font = '11px Arial';
  ctx.lineWidth = 1;
  ctx.strokeStyle = '#344557';
  ctx.fillStyle = '#9AAABD';

  // Trục trái: độ ẩm 0–100%; trục phải: nhiệt độ 0–50°C.
  for (let i = 0; i <= 5; i++) {
    const y = top + plotH * i / 5;
    ctx.beginPath(); ctx.moveTo(left, y); ctx.lineTo(w - right, y); ctx.stroke();
    ctx.fillText(String(100 - i * 20), 5, y + 4);
    ctx.fillText(String(50 - i * 10), w - right + 8, y + 4);
  }
  ctx.fillStyle = '#9AAABD';
  ctx.fillText('Độ ẩm (%)', left, 11);
  ctx.fillText('Nhiệt độ (°C)', w - 105, 11);
  if (!historyData.length || plotW <= 0) return;

  const count = historyData.length;
  const slot = plotW / count;
  const barW = Math.max(2, Math.min(18, slot * 0.30));

  // Hai chuỗi độ ẩm được vẽ bằng cột ghép.
  historyData.forEach((item, i) => {
    const center = left + slot * (i + 0.5);
    const hum = Math.max(0, Math.min(100, Number(item.hum) || 0));
    const soil = Math.max(0, Math.min(100, Number(item.soil) || 0));
    const humH = plotH * hum / 100;
    const soilH = plotH * soil / 100;
    ctx.fillStyle = '#4D8DFF';
    ctx.fillRect(center - barW - 1, top + plotH - humH, barW, humH);
    ctx.fillStyle = '#8BC34A';
    ctx.fillRect(center + 1, top + plotH - soilH, barW, soilH);
  });

  // Nhiệt độ vẽ dạng đường trên trục phải (0–50°C).
  ctx.strokeStyle = '#F05B62';
  ctx.lineWidth = 2.5;
  ctx.beginPath();
  historyData.forEach((item, i) => {
    const x = left + slot * (i + 0.5);
    const temp = Math.max(0, Math.min(50, Number(item.temp) || 0));
    const y = top + plotH * (1 - temp / 50);
    if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  });
  ctx.stroke();
  historyData.forEach((item, i) => {
    const x = left + slot * (i + 0.5);
    const temp = Math.max(0, Math.min(50, Number(item.temp) || 0));
    const y = top + plotH * (1 - temp / 50);
    ctx.fillStyle = '#F05B62';
    ctx.beginPath(); ctx.arc(x, y, 3, 0, Math.PI * 2); ctx.fill();
  });

  const step = Math.max(1, Math.ceil(count / 6));
  ctx.fillStyle = '#9AAABD';
  for (let i = 0; i < count; i += step) {
    const x = left + slot * (i + 0.5);
    ctx.fillText(historyData[i].time, Math.max(left, x - 20), h - 10);
  }
}
window.addEventListener('resize', drawChart);
refreshData();
setInterval(refreshData, 3000);

</script>
</body>
</html>
)rawliteral";
}

String settingsPage(){
  return R"rawliteral(
  <!DOCTYPE html>
  <html lang="vi">
  <head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Wi-Fi Settings</title>
    <style>
      :root {
        color-scheme: dark;
        --bg: #151F2B;
        --surface: #202C3A;
        --surface-2: #263545;
        --text: #E6EDF3;
        --muted: #9AAABD;
        --border: #344557;
        --green: #00A88F;
      }
      * { box-sizing: border-box; }
      body {
        font-family: "Segoe UI", Arial, sans-serif;
        background: var(--bg);
        color: var(--text);
        text-align: center;
        margin: 0;
        min-height: 100vh;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        padding: 24px 0;
      }
      .logo {
        width: 220px;
        height: 90px;
        border-radius: 16px;
        box-shadow: 0 8px 22px #00000045;
        margin-bottom: 25px;
        background: var(--surface);
        border: 1px solid var(--border);
        object-fit: contain;
        padding: 10px 15px;
      }
      .container {
        background: var(--surface);
        padding: 35px 30px;
        border: 1px solid var(--border);
        border-radius: 16px;
        box-shadow: 0 10px 28px #00000045;
        width: 90%;
        max-width: 420px;
        color: var(--text);
      }
      h1 { font-size: 1.6em; margin-bottom: 24px; }
      input[type=text], input[type=password] {
        width: 100%;
        padding: 13px;
        border: 1px solid var(--border);
        border-radius: 9px;
        font-size: 1em;
        margin-bottom: 15px;
        outline: none;
        background: var(--surface-2);
        color: var(--text);
      }

      input::placeholder { color: var(--muted); }
      input:focus { border-color: var(--green); box-shadow: 0 0 0 2px #00A88F25; }
      button {
        margin-top: 10px;
        background: var(--green);
        color: #071F1D;
        font-weight: bold;
        border: 1px solid transparent;
        border-radius: 9px;
        padding: 12px 20px;
        cursor: pointer;
        transition: all .2s;
        font-size: 1em;
      }
      button:hover { background: #16C6AA; }
      #back {
        background: var(--surface-2);
        color: var(--text);
        border: 1px solid var(--border);
        margin-left: 5px;
      }

      #back:hover { background: #354A5F; }
      #msg { margin-top: 15px; font-weight: 500; color: #5BE0C5; }
      @media(max-width:480px) {
        .container { padding: 28px 20px; }
        .logo { width: 190px; }
      }
    </style>
  </head>

  <body>
    <div class="container">
      <h1>⚙️ Cấu hình Wi-Fi</h1>
      <form id="wifiForm">
        <input name="ssid" id="ssid" type="text" placeholder="Tên Wi-Fi (SSID)" required><br>
        <input name="password" id="pass" type="password" placeholder="Mật khẩu (bỏ trống nếu không có)"><br><br>
        <button type="submit">Kết nối</button>
        <button type="button" id="back" onclick="window.location='/'">Quay lại</button>
      </form>
      <div id="msg"></div>
    </div>

    <script>
      document.getElementById('wifiForm').onsubmit = function(e){
        e.preventDefault();
        let ssid = document.getElementById('ssid').value;
        let pass = document.getElementById('pass').value;
        fetch('/connect?ssid='+encodeURIComponent(ssid)+'&pass='+encodeURIComponent(pass))
          .then(r=>r.text())
          .then(msg=>{
            document.getElementById('msg').innerText = msg;
          });
      };
    </script>
  </body>
  </html>
  )rawliteral";
}

// ========== Handlers ==========
static bool queueWebCmd(const char* topic, const char* payload) {
    WebCmd cmd = {};
    strlcpy(cmd.topic, topic, sizeof(cmd.topic));
    strlcpy(cmd.payload, payload, sizeof(cmd.payload));
    return xQueueSend(webCmdQueue, &cmd, 0) == pdTRUE;
}

bool publishWebMode(const char* mode) {
    char payload[32];
    snprintf(payload, sizeof(payload), "{\"mode\":\"%s\"}", mode);
    return queueWebCmd("plant/pump/mode/cmd", payload);
}

bool publishWebPump(bool state) {
    return queueWebCmd("plant/pump/web_cmd",
                       state ? "{\"pump\":true}" : "{\"pump\":false}");
}

void handleRoot() { server.send(200, "text/html", mainPage()); }

void handleMode() {
    String mode = server.arg("mode");
    Serial.printf("[WEB] Mode request: %s\n", mode.c_str());
    if (mode != "AUTO" && mode != "MANUAL") {
        server.send(400, "application/json", "{\"error\":\"Invalid mode\"}");
        return;
    }
    if (!mqttReady) {
        server.send(503, "application/json", "{\"error\":\"MQTT disconnected\"}");
        return;
    }
    if (!publishWebMode(mode.c_str())) {
        server.send(503, "application/json", "{\"error\":\"Cannot publish mode request\"}");
        return;
    }
    Serial.printf("[WEB] Waiting for Gateway confirmation. Current mode: %s\n", pumpAutoMode ? "AUTO" : "MANUAL");
    server.send(202, "application/json", "{\"accepted\":true,\"message\":\"Waiting for Gateway\"}");
}

void handlePump() {
    String state = server.arg("state");
    Serial.printf("[WEB] Pump request: %s | Current mode: %s\n",
        state.c_str(),
        pumpAutoMode ? "AUTO" : "MANUAL"
    );

    if (!mqttReady) {
        server.send(503, "application/json", "{\"error\":\"MQTT disconnected\"}");
        return;
    }

    // Chặn điều khiển thủ công khi AUTO.
    if (pumpAutoMode) {
        Serial.println("[WEB] REJECTED: AUTO mode");
        server.send(403, "application/json", "{\"error\":\"Pump control disabled in AUTO mode\"}");
        return;
    }
    if (state != "ON" && state != "OFF") {
        server.send(400, "application/json", "{\"error\":\"Invalid pump state\"}");
        return;
    }

    bool requestedState = (state == "ON");
    if (!publishWebPump(requestedState)) {
        server.send(503, "application/json", "{\"error\":\"Cannot publish pump request\"}");
        return;
    }

    server.send(202, "application/json", "{\"accepted\":true,\"message\":\"Waiting for pump ACK\"}");
}

void handleSensors(){
    String mode = WiFi.getMode() == WIFI_AP ? "AP" : "STA";
    String wifi = isWifiConnected ? "Connected" : "Disconnected";
    bool alarmCopy[4] = {false, false, false, false};
    if (alarmMutex != nullptr &&
        xSemaphoreTake(alarmMutex, pdMS_TO_TICKS(50)) == pdTRUE) {
        for (int i = 0; i < 4; ++i) alarmCopy[i] = alarm_status[i];
        xSemaphoreGive(alarmMutex);
    } else if (alarmMutex == nullptr) {
        for (int i = 0; i < 4; ++i) alarmCopy[i] = alarm_status[i];
    }
    String json = "{";
    json += "\"alarm_ai\":" + String(alarmCopy[0] ? "true" : "false") + ",";
    json += "\"alarm_soil\":" + String(alarmCopy[1] ? "true" : "false") + ",";
    json += "\"alarm_temp\":" + String(alarmCopy[2] ? "true" : "false") + ",";
    json += "\"alarm_hum\":" + String(alarmCopy[3] ? "true" : "false") + ",";
    json += "\"watering_remaining_ms\":0,";
    json += "\"temp\":" + String(glob_temperature, 1) + ",";
    json += "\"hum\":" + String(glob_humidity, 1) + ",";
    json += "\"soil_raw\":" + String(glob_soil_raw) + ",";
    json += "\"soil_percent\":" + String(glob_soil_percent, 1) + ",";
    json += "\"predicted_temperature\":" +
            String(glob_predicted_temperature, 1) + ",";
    json += "\"predicted_humidity\":" +
            String(glob_predicted_humidity, 1) + ",";
    json += "\"predicted_soil_raw\":" +
            String(glob_predicted_soil_raw, 1) + ",";
    json += "\"predicted_soil_percent\":" +
            String(glob_predicted_soil_percent, 1) + ",";
    json += "\"prediction_ready\":" +
            String(glob_prediction_ready ? "true" : "false") + ",";
    json += "\"pump\":\"";
    json += pumpState ? "ON" : "OFF";
    json += "\",";

    json += "\"control_mode\":\"";
    json += pumpAutoMode ? "AUTO" : "MANUAL";
    json += "\",";

    json += "\"mode\":\"" + mode + "\",";
    json += "\"wifi\":\"" + wifi + "\"";
    json += "}";
    server.send(200, "application/json", json);
    Serial.printf(
    "[WEB SENSOR] mode=%s | pump=%s\n",
    pumpAutoMode ? "AUTO" : "MANUAL",
    pumpState ? "ON" : "OFF"
);
}

// ========== WiFi ==========
void setupServer() {
    server.on("/", HTTP_GET, handleRoot);
    server.on("/sensors", HTTP_GET, handleSensors);
    server.on("/pump", HTTP_GET, handlePump);
    server.on("/mode", HTTP_GET, handleMode);

    server.begin();
    Serial.println("[SERVER] WebServer started!");
}

void connectToWiFi() {
    WiFi.mode(WIFI_STA);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    Serial.println("[STA] Connecting to WiFi...");
}

// ========== Main task ==========
void main_server_task(void *pvParameters) {
    Serial.println("[SERVER] Starting WebServer...");
    WiFi.mode(WIFI_STA);
    connectToWiFi();

    bool serverStarted = false;

    while (true) {
        // Kiểm tra WiFi
        if (WiFi.status() == WL_CONNECTED) {
            if (!isWifiConnected) {
                isWifiConnected = true;
                Serial.println("[WIFI] Connected!");
                Serial.print("[WIFI] IP: ");
                Serial.println(WiFi.localIP());
            }

            // Chỉ khởi động WebServer một lần
            if (!serverStarted) {
                setupServer();
                serverStarted = true;
                Serial.println("[SERVER] WebServer started!");
                Serial.print("[SERVER] Open: http://");
                Serial.println(WiFi.localIP());
            }
            // Xử lý HTTP request
            server.handleClient();
        } else {
            if (isWifiConnected) {
                Serial.println("[WIFI] Disconnected!");
            }
            isWifiConnected = false;

            // Thử kết nối lại WiFi
            static unsigned long lastReconnect = 0;

            if (millis() - lastReconnect >= 10000) {
                lastReconnect = millis();

                Serial.println("[WIFI] Reconnecting...");
                WiFi.reconnect();
            }
        }

        pump_update();
        pumpState = pump_get_state();
        vTaskDelay(pdMS_TO_TICKS(20));
    }
}