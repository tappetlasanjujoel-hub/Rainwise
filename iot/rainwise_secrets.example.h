#pragma once

// Copy this file to rainwise_secrets.h and fill in deployment-specific values.
// Never commit the filled-in file.
#define RAINWISE_WIFI_SSID "replace-me"
#define RAINWISE_WIFI_PASSWORD "replace-me"
#define RAINWISE_HOST "rainwise.example.com"
#define RAINWISE_DEVICE_TOKEN "replace-me"
#define RAINWISE_DEVICE_ID "roof-tank-01"
#define RAINWISE_TANK_HEIGHT_CM 180.0f
#define RAINWISE_TANK_CAPACITY_LITERS 1000.0f

static const char RAINWISE_ROOT_CA[] PROGMEM = R"EOF(
-----BEGIN CERTIFICATE-----
Replace this block with the root CA certificate for your HTTPS endpoint.
-----END CERTIFICATE-----
)EOF";
