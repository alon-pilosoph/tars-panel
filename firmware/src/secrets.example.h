// Copy to secrets.h (never committed), and fill in. An ESP32 has 2.4 GHz Wi-Fi only.
#pragma once
#define WIFI_SSID "your 2.4 GHz network"
#define WIFI_PASSWORD "its password"
// Any long random string (openssl rand -base64 32). Whoever sends frames needs the same one, as TARS_PANEL_KEY.
#define PANEL_KEY "..."
// Another: updates over Wi-Fi need it.
#define OTA_PASSWORD "..."
