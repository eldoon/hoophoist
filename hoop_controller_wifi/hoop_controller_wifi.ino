/*
 * HoopHoist Gen 2 — Wemos D1 Mini (ESP8266) Wi-Fi + Captive Portal Controller
 * Matches pcb/gen2_d1mini_esp8266:
 *   CC1101: SCK=D5(14), MISO=D6(12), MOSI=D7(13), CSN=D8(15), GDO0=D0(16)
 *   Buttons (momentary to GND, INPUT_PULLUP):
 *     UP=D2(4), DOWN=D3(0), STOP=D4(2)
 *   NOTE: D4 is tied to the onboard active-LOW LED; NEVER set D4 as OUTPUT!
 *
 * Defaults:
 *   SoftAP SSID: HoopHoist (initial setup key "hoophoist" — change in Wi-Fi Settings) -> SoftAP gateway
 *   Captive portal auto-opens on iOS/Android.
 *   JSON API for Home Assistant / scripts:
 *     GET  /api/status
 *     POST /api/cmd   (form: cmd=UP|DOWN|STOP|CH&ch=1..9&dur=1..900)
 *     POST /api/wifi  (form: sta_ssid=...&sta_pass=...&ap_pass=...)
 */
#include <Arduino.h>
#include <SPI.h>
#include <EEPROM.h>
#include <ESP8266WiFi.h>
#include <ESP8266WebServer.h>
#include <DNSServer.h>

// ============================================================================
// PIN DEFINITIONS (Matched to pcb/gen2_d1mini_esp8266)
// ============================================================================
#define CC1101_SCK   14  // D5 (HSPI SCK)
#define CC1101_MISO  12  // D6 (HSPI MISO)
#define CC1101_MOSI  13  // D7 (HSPI MOSI)
#define CC1101_CSN   15  // D8 (boot-LOW safe)
#define CC1101_GDO0  16  // D0 (TX OOK Modulation Pin)

#define BTN_UP_PIN    4  // D2 -> GND = UP
#define BTN_DOWN_PIN  0  // D3 -> GND = DOWN
#define BTN_STOP_PIN  2  // D4 -> GND = STOP / cycle channel when idle (INPUT_PULLUP ONLY!)

// Optional external status LED pin (D1 / GPIO 5 is free on Gen 2 D1 Mini PCB)
#define STATUS_LED    5  // D1

// ============================================================================
// GOAL TENDER RF CONFIGURATION (316.50 MHz HT6026)
// ============================================================================
#define RF_FREQ_MHZ       316.50f
#define HT_SHORT_HIGH_US  622
#define HT_SHORT_LOW_US   4070
#define HT_LONG_HIGH_US   4140
#define HT_LONG_LOW_US    550
#define HT_SYNC_LOW_US    28660

#define MAX_DURATION_SEC  900
#define DEFAULT_DUR_SEC   300

const char* HT_ADDR_BITS = "000000000000";
const char* CHANNEL_BITS[9] = {
  "1111", "1110", "1100",
  "1011", "1010", "1000",
  "0011", "0010", "0000"
};
const char* DIR_UP_BITS   = "11";
const char* DIR_DOWN_BITS = "10";

// ============================================================================
// CC1101 LOW-LEVEL SPI DRIVER
// ============================================================================
#define CC1101_SRES     0x30
#define CC1101_STX      0x35
#define CC1101_SIDLE    0x36
#define CC1101_PATABLE  0x7E
#define CC1101_VERSION  0xF1

void cc1101WaitMiso() {
  uint32_t start = micros();
  while (digitalRead(CC1101_MISO) == HIGH && (micros() - start) < 50000) {
    yield();
  }
}

void cc1101Strobe(uint8_t cmd) {
  digitalWrite(CC1101_CSN, LOW);
  cc1101WaitMiso();
  SPI.transfer(cmd);
  digitalWrite(CC1101_CSN, HIGH);
}

void cc1101WriteReg(uint8_t reg, uint8_t val) {
  digitalWrite(CC1101_CSN, LOW);
  cc1101WaitMiso();
  SPI.transfer(reg);
  SPI.transfer(val);
  digitalWrite(CC1101_CSN, HIGH);
}

uint8_t cc1101ReadStatusReg(uint8_t reg) {
  digitalWrite(CC1101_CSN, LOW);
  cc1101WaitMiso();
  SPI.transfer(reg);
  uint8_t val = SPI.transfer(0x00);
  digitalWrite(CC1101_CSN, HIGH);
  return val;
}

void cc1101InitOOK(float freqMHz) {
  digitalWrite(CC1101_CSN, LOW);
  delayMicroseconds(10);
  digitalWrite(CC1101_CSN, HIGH);
  delayMicroseconds(40);
  cc1101Strobe(CC1101_SRES);
  delay(2);

  cc1101WriteReg(0x00, 0x2E);
  cc1101WriteReg(0x02, 0x2E);
  cc1101WriteReg(0x08, 0x32);

  uint32_t freqReg = (uint32_t)((freqMHz * 65536.0) / 26.0 + 0.5);
  cc1101WriteReg(0x0D, (freqReg >> 16) & 0xFF);
  cc1101WriteReg(0x0E, (freqReg >> 8) & 0xFF);
  cc1101WriteReg(0x0F, freqReg & 0xFF);

  cc1101WriteReg(0x12, 0x30);
  cc1101WriteReg(0x18, 0x18);
  cc1101WriteReg(0x22, 0x11);

  // TI SmartRF Studio 300-348 MHz VCO calibration registers
  cc1101WriteReg(0x23, 0xE9);
  cc1101WriteReg(0x24, 0x2A);
  cc1101WriteReg(0x25, 0x00);
  cc1101WriteReg(0x26, 0x1F);
  cc1101WriteReg(0x2C, 0x81);
  cc1101WriteReg(0x2D, 0x35);
  cc1101WriteReg(0x2E, 0x09);

  uint8_t paTable[8] = {0x00, 0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00};
  digitalWrite(CC1101_CSN, LOW);
  cc1101WaitMiso();
  SPI.transfer(CC1101_PATABLE);
  for (int i = 0; i < 8; i++) SPI.transfer(paTable[i]);
  digitalWrite(CC1101_CSN, HIGH);
}

// ============================================================================
// PERSISTENT CONFIG (EEPROM)
// ============================================================================
struct Config {
  uint32_t magic;
  uint8_t  channel;
  uint16_t upSec;
  uint16_t downSec;
  char     apPass[32];
  char     staSsid[33];
  char     staPass[65];
};
static const uint32_t CFG_MAGIC = 0x484F4F50UL; // "HOOP"
Config cfg;

void loadConfig() {
  EEPROM.begin(sizeof(Config) + 16);
  EEPROM.get(0, cfg);
  if (cfg.magic != CFG_MAGIC || cfg.channel < 1 || cfg.channel > 9) {
    memset(&cfg, 0, sizeof(cfg));
    cfg.magic = CFG_MAGIC;
    cfg.channel = 1;
    cfg.upSec = DEFAULT_DUR_SEC;
    cfg.downSec = DEFAULT_DUR_SEC;
    strncpy(cfg.apPass, "hoophoist", sizeof(cfg.apPass) - 1);
    EEPROM.put(0, cfg);
    EEPROM.commit();
  }
}

void saveConfig() {
  cfg.magic = CFG_MAGIC;
  EEPROM.put(0, cfg);
  EEPROM.commit();
}

// ============================================================================
// CONTROLLER STATE
// ============================================================================
enum HoopState : uint8_t { STATE_IDLE = 0, STATE_MOVING_UP = 1, STATE_MOVING_DOWN = 2 };

HoopState currentState = STATE_IDLE;
uint32_t  stateStartMs = 0;
uint32_t  activeDurMs  = 0;
uint32_t  lastBtnMs    = 0;
uint8_t   cc1101Ver    = 0;
char      activeFrame[19] = "000000000000111111";

ESP8266WebServer server(80);
DNSServer dnsServer;
const IPAddress AP_IP(192, 168, 4, 1);

void buildFrameBits(uint8_t ch, bool isUp) {
  if (ch < 1 || ch > 9) ch = 1;
  snprintf(activeFrame, sizeof(activeFrame), "%s%s%s",
           HT_ADDR_BITS, CHANNEL_BITS[ch - 1], isUp ? DIR_UP_BITS : DIR_DOWN_BITS);
}

void sendHT6026Frame() {
  for (int i = 0; i < 18; i++) {
    bool isOne = (activeFrame[i] == '1');
    digitalWrite(CC1101_GDO0, HIGH);
    delayMicroseconds(isOne ? HT_LONG_HIGH_US : HT_SHORT_HIGH_US);
    digitalWrite(CC1101_GDO0, LOW);

    if (i == 17) {
      delay(28);
      delayMicroseconds(HT_SYNC_LOW_US - 28000);
    } else {
      delayMicroseconds(isOne ? HT_LONG_LOW_US : HT_SHORT_LOW_US);
    }
    yield(); // Keep ESP8266 Wi-Fi + WDT responsive
  }
}

void stopTransmission(const char* reason) {
  if (currentState != STATE_IDLE) {
    Serial.printf("[STOP] %s\n", reason);
  }
  currentState = STATE_IDLE;
  cc1101Strobe(CC1101_SIDLE);
  digitalWrite(CC1101_GDO0, LOW);
  digitalWrite(STATUS_LED, LOW);
}

void startTransmission(uint8_t dirIdx, uint32_t durSec, const char* source) {
  HoopState dir = (HoopState)dirIdx;
  if (durSec < 1) durSec = DEFAULT_DUR_SEC;
  if (durSec > MAX_DURATION_SEC) durSec = MAX_DURATION_SEC;
  buildFrameBits(cfg.channel, dir == STATE_MOVING_UP);
  currentState = dir;
  stateStartMs = millis();
  activeDurMs  = durSec * 1000UL;
  cc1101Strobe(CC1101_STX);
  digitalWrite(STATUS_LED, HIGH);
  Serial.printf("[TX] %s CH%u %lus (%s)\n", dir == STATE_MOVING_UP ? "UP" : "DOWN",
                cfg.channel, (unsigned long)durSec, source);
}

// ============================================================================
// MOBILE-FIRST CAPTIVE PORTAL WEB UI (PROGMEM)
// ============================================================================
const char INDEX_HTML[] PROGMEM = R"HTML(
<!doctype html><html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>HoopHoist Wi-Fi</title>
<style>
  :root{color-scheme:dark;font-family:system-ui,-apple-system,sans-serif;}
  *{box-sizing:border-box;}
  body{margin:0;background:#0a101d;color:#f1f5f9;display:flex;justify-content:center;padding:16px;}
  .card{width:100%;max-width:420px;background:#131c2e;border:1px solid rgba(255,255,255,.09);border-radius:16px;padding:18px;}
  h1{margin:0 0 4px;font-size:20px;letter-spacing:.02em;}
  .sub{font-size:12px;color:#94a3b8;margin-bottom:14px;}
  .status{background:#0b1120;border:1px solid rgba(255,255,255,.08);border-radius:12px;padding:12px 14px;margin-bottom:14px;display:flex;justify-content:space-between;align-items:center;gap:10px;}
  .badge{font-size:12px;font-weight:700;padding:5px 11px;border-radius:999px;background:#334155;white-space:nowrap;}
  .badge.up{background:#1d4ed8;}.badge.down{background:#15803d;}.badge.off{background:#7f1d1d;color:#fecaca;}
  .banner{display:none;background:rgba(239,68,68,.14);border:1px solid rgba(239,68,68,.4);border-radius:10px;padding:10px 12px;margin-bottom:12px;font-size:13px;color:#fecaca;align-items:center;justify-content:space-between;gap:8px;}
  .banner.show{display:flex;}
  .retry{background:#dc2626;padding:6px 10px;font-size:12px;border-radius:8px;}
  .row{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;}
  button{border:none;border-radius:10px;padding:14px 10px;font-size:15px;font-weight:700;color:#fff;cursor:pointer;transition:transform .08s,opacity .15s;}
  button:active:not(:disabled){transform:scale(.98);}
  button:disabled{opacity:.45;cursor:not-allowed;}
  button:focus-visible,input:focus-visible,summary:focus-visible{outline:2px solid #60a5fa;outline-offset:2px;}
  .up{background:#2563eb;}.down{background:#16a34a;}.stop{background:#dc2626;width:100%;margin-bottom:14px;padding:16px;}
  .chs{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:8px 0 14px;}
  .ch{padding:11px 6px;font-size:14px;background:#1b273e;border:1px solid rgba(255,255,255,.08);border-radius:10px;min-height:44px;}
  .ch.active{background:#f59e0b;color:#0f172a;border-color:#f59e0b;}
  .chips{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0 8px;}
  .chip{flex:1;min-width:54px;padding:8px 6px;font-size:12px;background:#1b273e;color:#cbd5e1;border:1px solid rgba(255,255,255,.1);border-radius:999px;}
  .chip.active{background:rgba(59,130,246,.22);color:#93c5fd;border-color:#3b82f6;}
  label{display:block;font-size:12px;color:#cbd5e1;margin:8px 0 4px;}
  input{width:100%;background:#0b1120;border:1px solid #475569;border-radius:8px;padding:10px;color:#f8fafc;font-size:14px;}
  .save{background:#334155;width:100%;margin-top:10px;padding:11px;}
  details{margin-top:14px;border-top:1px solid rgba(255,255,255,.08);padding-top:10px;}
  summary{cursor:pointer;font-size:13px;color:#94a3b8;padding:4px 0;}
  .msg{font-size:12px;margin-top:8px;min-height:18px;color:#93c5fd;}
  .msg.err{color:#f87171;}
</style></head><body><div class="card">
  <h1>HoopHoist</h1>
  <div class="sub">ESP8266 Wi-Fi Controller &bull; 316.50 MHz &bull; <span id="rf">Connecting...</span></div>
  <div id="errBanner" class="banner"><span>Controller unreachable</span><button class="retry" onclick="poll()">Retry</button></div>
  <div class="status"><div><div style="font-size:11px;color:#94a3b8">STATUS</div><div id="rem" style="font-size:22px;font-weight:700;font-variant-numeric:tabular-nums">Loading...</div></div><div id="badge" class="badge">SYNC</div></div>
  <div class="row">
    <button id="bUp" class="up" onclick="sendCmd('UP')">&#9650; RAISE</button>
    <button id="bDn" class="down" onclick="sendCmd('DOWN')">&#9660; LOWER</button>
  </div>
  <button id="bStp" class="stop" onclick="sendCmd('STOP')">&#9632; EMERGENCY STOP</button>
  <label>Hoop Channel</label><div class="chs" id="chs"></div>
  <label for="dur">Run Duration (seconds, 1-900)</label>
  <div class="chips" id="chips">
    <button type="button" class="chip" data-s="5" onclick="setDur(5)">5s</button>
    <button type="button" class="chip" data-s="60" onclick="setDur(60)">1m</button>
    <button type="button" class="chip" data-s="180" onclick="setDur(180)">3m</button>
    <button type="button" class="chip active" data-s="300" onclick="setDur(300)">5m</button>
    <button type="button" class="chip" data-s="360" onclick="setDur(360)">6m</button>
  </div>
  <input id="dur" type="number" min="1" max="900" value="300" oninput="syncChips()">
  <div id="msg" class="msg" role="status" aria-live="polite"></div>
  <details><summary>Wi-Fi / Hotspot Settings</summary>
    <label for="ssid">Join Existing Wi-Fi SSID (optional)</label><input id="ssid" placeholder="Gym or Home Wi-Fi">
    <label for="spass">Existing Wi-Fi Password</label><input id="spass" type="password" placeholder="Leave blank for open">
    <label for="apass">Hotspot Password (min 8 chars)</label><input id="apass" type="password" placeholder="Leave blank to keep current">
    <button id="bSave" class="save" onclick="saveWifi()">Save &amp; Reboot</button>
  </details>
</div><script>
let curCh=1,busy=false;
const chWrap=document.getElementById('chs'),msgEl=document.getElementById('msg');
for(let i=1;i<=9;i++){const b=document.createElement('button');b.type='button';b.className='ch';b.textContent='Hoop '+i;b.onclick=()=>setCh(i);chWrap.appendChild(b);}
function renderCh(){[...chWrap.children].forEach((b,idx)=>b.classList.toggle('active',idx+1===curCh));}
function syncChips(){const v=Number(document.getElementById('dur').value);document.querySelectorAll('.chip').forEach(c=>c.classList.toggle('active',Number(c.dataset.s)===v));}
function setDur(s){document.getElementById('dur').value=s;syncChips();}
function showMsg(t,isErr){msgEl.textContent=t;msgEl.className='msg'+(isErr?' err':'');}
function setBusy(v){busy=v;['bUp','bDn','bStp','bSave'].forEach(id=>{const el=document.getElementById(id);if(el)el.disabled=v;});}
async function poll(){try{const r=await fetch('/api/status');if(!r.ok)throw new Error('HTTP '+r.status);const d=await r.json();
  document.getElementById('errBanner').classList.remove('show');
  curCh=d.ch;renderCh();
  document.getElementById('rf').textContent=d.ver==='0x14'?'Radio OK (0x14)':'Radio '+d.ver;
  const b=document.getElementById('badge'),rem=document.getElementById('rem');
  b.className='badge '+(d.state===1?'up':d.state===2?'down':'');
  b.textContent=d.state===1?'MOVING UP':d.state===2?'MOVING DOWN':'IDLE';
  rem.textContent=d.state===0?'Hoop '+d.ch+' Ready':d.rem+'s left';
}catch(e){document.getElementById('errBanner').classList.add('show');document.getElementById('badge').className='badge off';document.getElementById('badge').textContent='OFFLINE';}}
async function sendCmd(c){if(busy&&c!=='STOP')return;const dur=parseInt(document.getElementById('dur').value,10);
  if((c==='UP'||c==='DOWN')&&(isNaN(dur)||dur<1||dur>900)){showMsg('Duration must be between 1 and 900 seconds.',true);return;}
  setBusy(true);showMsg('');try{const f=new URLSearchParams({cmd:c,ch:curCh,dur:isNaN(dur)?300:dur});
  const r=await fetch('/api/cmd',{method:'POST',body:f});const t=await r.text();
  if(!r.ok)showMsg(t||'Command failed',true);else showMsg(c==='STOP'?'Emergency STOP sent':c==='CH'?'Channel set to Hoop '+curCh:c+' started ('+dur+'s)',false);
  await poll();}catch(e){showMsg('Could not reach controller. Tap Retry.',true);}finally{setBusy(false);}}
async function setCh(c){curCh=c;renderCh();await sendCmd('CH');}
async function saveWifi(){const ap=document.getElementById('apass').value;
  if(ap.length>0&&ap.length<8){showMsg('Hotspot password must be at least 8 characters.',true);return;}
  if(!confirm('Save Wi-Fi settings and reboot HoopHoist now?'))return;
  setBusy(true);try{const f=new URLSearchParams({sta_ssid:document.getElementById('ssid').value,sta_pass:document.getElementById('spass').value,ap_pass:ap});
  const r=await fetch('/api/wifi',{method:'POST',body:f});showMsg(await r.text(),!r.ok);}catch(e){showMsg('Save failed — check connection.',true);}finally{setBusy(false);}}
poll();setInterval(poll,1500);
</script></body></html>
)HTML";

void handleStatus() {
  uint32_t rem = 0;
  if (currentState != STATE_IDLE) {
    uint32_t el = millis() - stateStartMs;
    if (el < activeDurMs) rem = (activeDurMs - el + 999) / 1000;
  }
  char buf[192];
  snprintf(buf, sizeof(buf),
           "{\"state\":%u,\"ch\":%u,\"rem\":%lu,\"up\":%u,\"down\":%u,\"ver\":\"0x%02X\",\"ip\":\"%s\"}",
           (unsigned)currentState, cfg.channel, (unsigned long)rem,
           cfg.upSec, cfg.downSec, cc1101Ver,
           (WiFi.status() == WL_CONNECTED ? WiFi.localIP() : WiFi.softAPIP()).toString().c_str());
  server.send(200, "application/json", buf);
}

void handleCmd() {
  String cmd = server.arg("cmd"); cmd.toUpperCase();
  int newCh = (int)cfg.channel;
  bool chChanged = false;
  if (server.hasArg("ch")) {
    int ch = server.arg("ch").toInt();
    if (ch < 1 || ch > 9) {
      server.send(400, "text/plain", "Channel must be 1-9");
      return;
    }
    if (ch != newCh) {
      newCh = ch;
      chChanged = true;
    }
  }
  bool cfgChanged = chChanged;
  if (cmd == "UP" || cmd == "DOWN") {
    int dur = server.hasArg("dur") ? server.arg("dur").toInt()
                                   : (cmd == "UP" ? (int)cfg.upSec : (int)cfg.downSec);
    if (dur < 1 || dur > MAX_DURATION_SEC) {
      server.send(400, "text/plain", "Duration must be 1-900 seconds");
      return;
    }
    if (chChanged) cfg.channel = (uint8_t)newCh;
    if (cmd == "UP") {
      if (cfg.upSec != (uint16_t)dur) {
        cfg.upSec = (uint16_t)dur;
        cfgChanged = true;
      }
      if (cfgChanged) saveConfig();
      startTransmission((uint8_t)STATE_MOVING_UP, cfg.upSec, "WEB");
    } else {
      if (cfg.downSec != (uint16_t)dur) {
        cfg.downSec = (uint16_t)dur;
        cfgChanged = true;
      }
      if (cfgChanged) saveConfig();
      startTransmission((uint8_t)STATE_MOVING_DOWN, cfg.downSec, "WEB");
    }
    server.send(200, "text/plain", "OK");
  } else if (cmd == "STOP") {
    if (chChanged) cfg.channel = (uint8_t)newCh;
    if (cfgChanged) saveConfig();
    stopTransmission("WEB");
    server.send(200, "text/plain", "OK");
  } else if (cmd == "CH") {
    if (chChanged) cfg.channel = (uint8_t)newCh;
    if (cfgChanged) saveConfig();
    server.send(200, "text/plain", "OK");
  } else {
    server.send(400, "text/plain", "Invalid command");
  }
}

void handleWifi() {
  if (server.hasArg("ap_pass")) {
    String ap = server.arg("ap_pass");
    if (ap.length() > 0 && ap.length() < 8) {
      server.send(400, "text/plain", "Hotspot password must be at least 8 characters");
      return;
    }
    if (ap.length() >= 8) {
      strncpy(cfg.apPass, ap.c_str(), sizeof(cfg.apPass) - 1);
      cfg.apPass[sizeof(cfg.apPass) - 1] = '\0';
    }
  }
  if (server.hasArg("sta_ssid")) {
    strncpy(cfg.staSsid, server.arg("sta_ssid").c_str(), sizeof(cfg.staSsid) - 1);
    cfg.staSsid[sizeof(cfg.staSsid) - 1] = '\0';
  }
  if (server.hasArg("sta_pass")) {
    strncpy(cfg.staPass, server.arg("sta_pass").c_str(), sizeof(cfg.staPass) - 1);
    cfg.staPass[sizeof(cfg.staPass) - 1] = '\0';
  }
  saveConfig();
  server.send(200, "text/plain", "Saved — rebooting...");
  delay(400);
  ESP.restart();
}

void checkPhysicalButtons() {
  if (millis() - lastBtnMs < 250) return;
  if (digitalRead(BTN_STOP_PIN) == LOW) {
    lastBtnMs = millis();
    if (currentState != STATE_IDLE) {
      stopTransmission("BTN_STOP");
    } else {
      cfg.channel = (cfg.channel % 9) + 1;
      saveConfig();
      Serial.printf("[BTN] Channel -> %u\n", cfg.channel);
    }
  } else if (digitalRead(BTN_UP_PIN) == LOW) {
    lastBtnMs = millis();
    startTransmission((uint8_t)STATE_MOVING_UP, cfg.upSec, "BTN_UP");
  } else if (digitalRead(BTN_DOWN_PIN) == LOW) {
    lastBtnMs = millis();
    startTransmission((uint8_t)STATE_MOVING_DOWN, cfg.downSec, "BTN_DOWN");
  }
}

void setup() {
  Serial.begin(115200);
  delay(200);
  loadConfig();

  pinMode(CC1101_CSN, OUTPUT);
  digitalWrite(CC1101_CSN, HIGH);
  pinMode(CC1101_GDO0, OUTPUT);
  digitalWrite(CC1101_GDO0, LOW);
  pinMode(STATUS_LED, OUTPUT);
  digitalWrite(STATUS_LED, LOW);

  // Strictly INPUT_PULLUP (D4 shares onboard LED — never set OUTPUT!)
  pinMode(BTN_UP_PIN, INPUT_PULLUP);
  pinMode(BTN_DOWN_PIN, INPUT_PULLUP);
  pinMode(BTN_STOP_PIN, INPUT_PULLUP);

  SPI.begin();
  cc1101InitOOK(RF_FREQ_MHZ);
  cc1101Ver = cc1101ReadStatusReg(CC1101_VERSION);

  // Wi-Fi AP + optional STA
  WiFi.mode(strlen(cfg.staSsid) > 0 ? WIFI_AP_STA : WIFI_AP);
  WiFi.softAPConfig(AP_IP, AP_IP, IPAddress(255, 255, 255, 0));
  WiFi.softAP("HoopHoist", strlen(cfg.apPass) >= 8 ? cfg.apPass : "hoophoist");

  if (strlen(cfg.staSsid) > 0) {
    Serial.printf("[WIFI] Connecting to %s ...\n", cfg.staSsid);
    WiFi.begin(cfg.staSsid, cfg.staPass);
    uint32_t t0 = millis();
    while (WiFi.status() != WL_CONNECTED && millis() - t0 < 8000) {
      delay(200);
      yield();
    }
  }

  dnsServer.start(53, "*", AP_IP);
  server.on("/", HTTP_GET, []() { server.send_P(200, "text/html", INDEX_HTML); });
  server.on("/api/status", HTTP_GET, handleStatus);
  server.on("/api/cmd", HTTP_POST, handleCmd);
  server.on("/api/wifi", HTTP_POST, handleWifi);
  server.onNotFound([]() {
    server.sendHeader("Location", String("http://") + WiFi.softAPIP().toString() + "/", true);
    server.send(302, "text/plain", "");
  });
  server.begin();

  Serial.println("\n=======================================================");
  Serial.println("   HOOPHOIST WI-FI CONTROLLER (D1 Mini / 316.50 MHz)   ");
  Serial.println("=======================================================");
  Serial.printf("  CC1101 Status : VERSION 0x%02X (316.50 MHz)\n", cc1101Ver);
  Serial.printf("  SoftAP        : HoopHoist (http://%s)\n", WiFi.softAPIP().toString().c_str());
  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("  Station IP    : http://%s\n", WiFi.localIP().toString().c_str());
  }
  Serial.printf("  Active Channel: %u | UP: %us | DOWN: %us\n", cfg.channel, cfg.upSec, cfg.downSec);
  Serial.println("=======================================================\n");
}

void loop() {
  dnsServer.processNextRequest();
  server.handleClient();
  checkPhysicalButtons();

  if (currentState != STATE_IDLE) {
    if (millis() - stateStartMs >= activeDurMs) {
      stopTransmission("TIMER");
    } else {
      sendHT6026Frame();
    }
  } else {
    delay(5);
  }
}
