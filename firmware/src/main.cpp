// A HUB75 LED panel over Wi-Fi: it's sent whole frames, and shows them. It draws nothing of its own, and starts dark,
// after a power cut too. On a board with buttons, held Up while it powers up it shows a test card instead (colour bars,
// ramps, a white frame round the edge, and a dot bottom right, red until it's on Wi-Fi, then green), so the wiring can
// be checked before any Wi-Fi.
//
// The board and the panel's size are set in platformio.ini. The protocol is in docs/protocol.md; in short, on TCP port
// 8790 the panel says "tars-panel 1 <nonce>", is answered "auth <HMAC-SHA256(key, nonce) in hex>", and says "ok".
// Then, a line each:
//   frame        followed by width x height x 3 bytes: rows from the top, RGB. "shown", or "failed <why>"
//   clear        all off: "cleared"
//   state        how bright it is now: "state <0-255>", 0 when the buttons turned it off
//   keep         what it shows is still wanted: "kept"
//
// It goes dark by itself an hour after it was last sent a frame or a keep, so nothing stays lit for good when whatever
// was driving it is gone.
//
// Brightness is the board's Up and Down buttons, a step a press, held to keep going; the lowest step is off. The last
// lit step is kept across restarts, and a frame that comes while it's off lights it at that step again: off is for now.
// The top step is capped (MAX_BRIGHTNESS), so one USB-C supply (5 V, 3 A) can power board and panel: full white at full
// brightness draws more than that.
#include <Arduino.h>
#include <ArduinoOTA.h>
#include <ESP32-HUB75-MatrixPanel-I2S-DMA.h>
#include <ESPmDNS.h>
#include <Preferences.h>
#include <WiFi.h>
#include <mbedtls/md.h>

#include "secrets.h"

static const uint16_t PORT = 8790;
// What platformio.ini can set.
#ifndef PANEL_WIDTH
#define PANEL_WIDTH 64  // one panel's
#endif
#ifndef PANEL_HEIGHT
#define PANEL_HEIGHT 64
#endif
#ifndef PANEL_CHAIN
#define PANEL_CHAIN 1  // panels wired one after another, side by side
#endif
#ifndef MAX_BRIGHTNESS
#define MAX_BRIGHTNESS 160
#endif
#ifndef PANEL_KEY
#define PANEL_KEY TARS_KEY  // what secrets.h called it before
#endif

static const int W = PANEL_WIDTH * PANEL_CHAIN, H = PANEL_HEIGHT;
static const size_t FRAME = W * H * 3;
static const uint8_t LEVELS[] = {0, 8, 16, 28, 40, 60, 85, 120, MAX_BRIGHTNESS};
static const int NLEVELS = sizeof(LEVELS), START_LEVEL = 4;  // 40: right indoors
static const uint32_t REPEAT_MS = 300;
static const uint32_t WATCH_MS = 60UL * 60 * 1000;  // dark by itself this long after the last frame or keep

// R1, G1, B1, R2, G2, B2, A, B, C, D, E, LAT, OE, CLK.
#ifndef PANEL_PINS
#error "platformio.ini doesn't say which pins the panel is on (PANEL_PINS)"
#endif
static const HUB75_I2S_CFG::i2s_pins PINS = {PANEL_PINS};

static MatrixPanel_I2S_DMA *panel = nullptr;
static uint8_t frame[FRAME];
static WiFiServer server(PORT);
static WiFiClient client;
static bool authed = false, shown_any = false;
static String nonce, line;
static Preferences saved;
static int level = START_LEVEL;
static bool lit = false;    // showing a frame, which the watch darkens when nobody's there any more
static uint32_t heard = 0;  // when the last frame or keep came

static String hex(const uint8_t *data, size_t len) {
  static const char *digits = "0123456789abcdef";
  String s;
  s.reserve(len * 2);
  for (size_t i = 0; i < len; i++) {
    s += digits[data[i] >> 4];
    s += digits[data[i] & 15];
  }
  return s;
}

static bool authentic(const String &nonce, const String &answer) {
  uint8_t mac[32];
  mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), (const uint8_t *)PANEL_KEY, strlen(PANEL_KEY),
                  (const uint8_t *)nonce.c_str(), nonce.length(), mac);
  String expected = hex(mac, sizeof(mac));
  if (answer.length() != expected.length()) return false;
  uint8_t diff = 0;
  for (size_t i = 0; i < expected.length(); i++) diff |= answer[i] ^ expected[i];
  return diff == 0;
}

static void answer(const String &s) { client.print(s + "\n"); }

static void test_card() {
  static const uint8_t bars[8][3] = {{255, 255, 255}, {255, 255, 0}, {0, 255, 255}, {0, 255, 0},
                                     {255, 0, 255},   {255, 0, 0},   {0, 0, 255},   {0, 0, 0}};
  panel->clearScreen();
  for (int i = 0; i < 8; i++) panel->fillRect(i * W / 8, 0, W / 8, H / 2, panel->color565(bars[i][0], bars[i][1], bars[i][2]));
  const int band = H / 16;
  for (int x = 0; x < W; x++) {
    uint8_t v = x * 255 / (W - 1);
    panel->drawFastVLine(x, H / 2 + band / 2, band * 3, panel->color565(v, v, v));
    panel->drawFastVLine(x, H - band * 4, band, panel->color565(v, 0, 0));
    panel->drawFastVLine(x, H - band * 3, band, panel->color565(0, v, 0));
    panel->drawFastVLine(x, H - band * 2, band, panel->color565(0, 0, v));
  }
  panel->drawRect(0, 0, W, H, panel->color565(255, 255, 255));
  panel->flipDMABuffer();
}

static void wifi_dot() {  // bottom right, on the test card only: red, no Wi-Fi; green, on it
  static uint32_t last = 0;
  if (shown_any || millis() - last < 500) return;
  last = millis();
  bool on = WiFi.status() == WL_CONNECTED;
  static bool was = false;
  if (on != was) Serial.printf("wifi: %s %s\n", on ? "on" : "off", WiFi.localIP().toString().c_str());
  was = on;
  for (int b = 0; b < 2; b++) {  // both buffers, so a flip doesn't lose it
    panel->fillRect(W - 4, H - 4, 3, 3, on ? panel->color565(0, 255, 0) : panel->color565(255, 0, 0));
    panel->flipDMABuffer();
  }
}

static void show_frame() {
  client.setTimeout(3000);
  size_t got = client.readBytes(frame, FRAME);
  if (got != FRAME) {
    answer("failed short frame " + String(got));
    return;
  }
  for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++) {
      const uint8_t *p = frame + (y * W + x) * 3;
      panel->drawPixelRGB888(x, y, p[0], p[1], p[2]);
    }
  panel->flipDMABuffer();
  shown_any = true;
  lit = true;
  heard = millis();
  if (level == 0) {  // turned off with the buttons: a new picture is asked for to be seen
    level = constrain((int)saved.getUChar("level", START_LEVEL), 1, NLEVELS - 1);
    panel->setBrightness8(LEVELS[level]);
  }
  answer("shown");
}

static void dark() {
  for (int b = 0; b < 2; b++) {
    panel->clearScreen();
    panel->flipDMABuffer();
  }
  shown_any = true;
  lit = false;
}

static void watch() {
  if (lit && millis() - heard > WATCH_MS) {
    dark();
    Serial.println("watch: an hour without a word, dark");
  }
}

static void handle(const String &cmd) {
  if (!authed) {
    authed = cmd.startsWith("auth ") && authentic(nonce, cmd.substring(5));
    if (authed) {
      answer("ok");
    } else {
      answer("failed auth");
      client.stop();
    }
    return;
  }
  if (cmd == "frame") {
    show_frame();
  } else if (cmd == "clear") {
    dark();
    answer("cleared");
  } else if (cmd == "keep") {
    heard = millis();
    answer("kept");
  } else if (cmd == "state") {
    answer("state " + String(LEVELS[level]));
  } else {
    answer("failed unknown " + cmd);
  }
}

#ifdef BUTTON_UP
static void buttons() {
  static uint32_t next = 0;
  bool up = digitalRead(BUTTON_UP) == LOW, down = digitalRead(BUTTON_DOWN) == LOW;
  if (!up && !down) {
    next = 0;
    return;
  }
  if (millis() < next) return;
  next = millis() + (next ? REPEAT_MS : 400);  // the first step at once, then a pause before repeating
  int was = level;
  level = constrain(level + (up ? 1 : -1), 0, NLEVELS - 1);
  if (level == was) return;
  panel->setBrightness8(LEVELS[level]);
  if (level > 0) saved.putUChar("level", level);
}
#endif

void setup() {
  Serial.begin(115200);
  HUB75_I2S_CFG cfg(PANEL_WIDTH, PANEL_HEIGHT, PANEL_CHAIN, PINS);
  cfg.clkphase = false;
  cfg.double_buff = true;
  // The library's defaults (10 MHz, at least 60 Hz) land near 70 Hz, a faint flicker seen from across the room on a
  // still picture. 20 MHz and at least 120 Hz land near 130 Hz; what it costs is the darkest shades, which the
  // library's brightness curve already leaves unused.
  cfg.i2sspeed = HUB75_I2S_CFG::HZ_20M;
  cfg.min_refresh_rate = 120;
#ifdef PANEL_DRIVER
  cfg.driver = HUB75_I2S_CFG::PANEL_DRIVER;  // panels whose driver chips need setting up first (FM6126A, ICN2038S)
#endif
  panel = new MatrixPanel_I2S_DMA(cfg);
  if (!panel->begin()) Serial.println("panel: begin failed (memory?)");
  saved.begin("panel");
  level = constrain((int)saved.getUChar("level", START_LEVEL), 1, NLEVELS - 1);
  panel->setBrightness8(LEVELS[level]);
  bool testing = false;
#ifdef BUTTON_UP
  pinMode(BUTTON_UP, INPUT_PULLUP);
  pinMode(BUTTON_DOWN, INPUT_PULLUP);
  testing = digitalRead(BUTTON_UP) == LOW;  // held at power-up
#endif
#ifdef TEST_CARD
  testing = true;  // a board without buttons: build it once like this to check the wiring
#endif
  if (testing) {
    test_card();
    test_card();  // into the other buffer too
#ifdef BUTTON_UP
    while (digitalRead(BUTTON_UP) == LOW) delay(10);  // let go first: holding it isn't a press for brighter
#endif
  } else {
    shown_any = true;  // nothing to show, and no Wi-Fi dot either
    for (int b = 0; b < 2; b++) {
      panel->clearScreen();
      panel->flipDMABuffer();
    }
  }

  WiFi.setHostname(NAME);
  WiFi.setAutoReconnect(true);
  WiFi.setSleep(false);  // with power save on, it dropped off the network: ARP went unanswered
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  MDNS.begin(NAME);
  ArduinoOTA.setHostname(NAME);
  ArduinoOTA.setPassword(OTA_PASSWORD);
  ArduinoOTA.begin();
  server.begin();
}

void loop() {
  ArduinoOTA.handle();
  wifi_dot();
#ifdef BUTTON_UP
  buttons();
#endif
  watch();
  if (client && !client.connected()) client.stop();
  if (!client) {
    client = server.accept();
    if (client) {
      authed = false;
      line = "";
      uint8_t raw[16];
      esp_fill_random(raw, sizeof(raw));
      nonce = hex(raw, sizeof(raw));
      answer("tars-panel 1 " + nonce);
    }
  }
  while (client && client.available()) {
    char c = client.read();
    if (c == '\n') {
      line.trim();
      String cmd = line;
      line = "";
      handle(cmd);
    } else if (line.length() < 200) {
      line += c;
    }
  }
  delay(2);
}
