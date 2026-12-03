#!/usr/bin/env bash
# usage: setup-core.sh <core id> <fqbn>
# Installs one board core + the libraries, then does a warm-up compile so the core objects get cached.
set -uo pipefail
CORE="${1:?core}"; FQBN="${2:?fqbn}"
URLS="https://espressif.github.io/arduino-esp32/package_esp32_index.json,https://arduino.esp8266.com/stable/package_esp8266com_index.json,https://github.com/stm32duino/BoardManagerFiles/raw/main/package_stmicroelectronics_index.json,https://github.com/earlephilhower/arduino-pico/releases/download/global/package_rp2040_index.json"

case "$CORE" in
  esp32:esp32)               SPEC="esp32:esp32@3.1.1" ;;
  arduino:avr)               SPEC="arduino:avr@1.8.6" ;;
  esp8266:esp8266)           SPEC="esp8266:esp8266@3.1.2" ;;
  STMicroelectronics:stm32)  SPEC="STMicroelectronics:stm32" ;;
  rp2040:rp2040)             SPEC="rp2040:rp2040" ;;
  *) echo "unsupported core: $CORE"; exit 1 ;;
esac

arduino-cli config init --overwrite >/dev/null 2>&1 || true
arduino-cli core update-index --additional-urls "$URLS" || exit 1
arduino-cli core install "$SPEC" --additional-urls "$URLS" || exit 1

for lib in "ArduinoJson" "PubSubClient" "Adafruit NeoPixel" "DHT sensor library" "Adafruit Unified Sensor" \
           "Adafruit BusIO" "Adafruit GFX Library" "Adafruit SSD1306" "OneWire" "DallasTemperature" \
           "LiquidCrystal I2C" "ESP32Servo"; do
  arduino-cli lib install "$lib" || echo "WARNING: could not install library: $lib"
done

# warm-up compile (failure is tolerated)
mkdir -p /tmp/warm/sketch
printf 'void setup() {}\nvoid loop() {}\n' > /tmp/warm/sketch/sketch.ino
arduino-cli compile --no-color --fqbn "$FQBN" --warnings none \
  --build-path /tmp/warm/build --output-dir /tmp/warm/out /tmp/warm/sketch >/dev/null 2>&1 \
  && echo "warm-up OK: $FQBN" || echo "warm-up skipped: $FQBN"
rm -rf /tmp/warm
