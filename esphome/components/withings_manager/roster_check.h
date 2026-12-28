// SPDX-License-Identifier: MIT
#pragma once
#include "transaction.h"
#include <ArduinoJson.h>

namespace esphome::withings_manager {
// The profile document ends with two literal bytes, backslash and zero.
// The weight rows, one per user, establish the order for the screen group.
inline bool check_roster(const std::string& raw, const MemberIds& members, size_t count) {
  if (!count || count > members.size() || raw.size() < 4 || raw.size() > 4096 ||
      raw.compare(raw.size() - 2, 2, "\\0") != 0 || raw.find('\0') != std::string::npos)
    return false;
  JsonDocument doc;
  if (deserializeJson(doc, raw.data(), raw.size() - 2) || doc.overflowed()) return false;
  JsonObjectConst root = doc.as<JsonObjectConst>();
  auto body = root["body"].as<JsonObjectConst>();
  auto settings = body["sp"].as<JsonObjectConst>();
  auto users = settings["users"].as<JsonArrayConst>();
  if (root.size() != 2 || !root["status"].is<int>() || root["status"].as<int>() != 0 || body.size() != 1 ||
      settings.size() != 1 || users.size() != count)
    return false;
  size_t i = 0;
  std::array<std::string, 8> names{};
  for (JsonObjectConst row : users) {
    if (!row["id"].is<uint32_t>() || row["id"].as<uint32_t>() != members[i++] || !row["sn"].is<const char*>())
      return false;
    auto initials = row["sn"].as<JsonString>();
    if (!initials.size() || initials.size() > 3) return false;
    std::string name(initials.c_str(), initials.size());
    if (name.find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") != std::string::npos) return false;
    for (size_t j = 0; j + 1 < i; ++j)
      if (names[j] == name) return false;
    names[i - 1] = name;
  }
  return true;
}
}  // namespace esphome::withings_manager
