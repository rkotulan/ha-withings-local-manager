// SPDX-License-Identifier: MIT
#pragma once
#include <cstdint>
#include <string>

namespace esphome::body_smart {
// The manager sends canonical uppercase addresses. A zero BLE client is inert.
inline bool target_mac(const std::string& value, uint64_t& address) {
  if (value.size() != 17) return false;
  uint64_t result = 0;
  for (size_t i = 0; i < value.size(); ++i) {
    const char c = value[i];
    if (i % 3 == 2) {
      if (c != ':') return false;
    } else if (c >= '0' && c <= '9') result = result * 16 + (c - '0');
    else if (c >= 'A' && c <= 'F') result = result * 16 + (c - 'A' + 10);
    else return false;
  }
  if (!result || result == 0xFFFFFFFFFFFFULL) return false;
  address = result;
  return true;
}
}  // namespace esphome::body_smart
