"""Turns the repo's .env into wifi_secrets.h. Called by main/CMakeLists.txt."""
import sys

KEYS = ("WIFI_AP_SSID", "WIFI_AP_PASSWORD", "WIFI_STA_SSID", "WIFI_STA_PASSWORD")

values = {}
with open(sys.argv[1], encoding="utf-8-sig") as env_file:
    for line in env_file:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value

lines = ["#pragma once", "// Generated from .env. Do not edit or commit."]
for key in KEYS:
    if not values.get(key):
        sys.exit("%s is not set in .env" % key)
    lines.append('#define %s "%s"' % (key, values[key].replace("\\", "\\\\").replace('"', '\\"')))

with open(sys.argv[2], "w", encoding="utf-8") as header:
    header.write("\n".join(lines) + "\n")
