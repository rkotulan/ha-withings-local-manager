// SPDX-License-Identifier: MIT
#pragma once
#include <array>
#include <cstdint>

namespace esphome::withings_manager {
// A model is selected by its protocol driver, never guessed from a BLE name.
// The metric positions are the shared HA ledger schema. Codes are model-specific.
struct WBS13 {
  static constexpr const char* code = "WBS13";
  static constexpr uint32_t tested_firmware = 1311;
  static constexpr std::array<uint16_t, 11> metrics = {1, 8, 76, 77, 88, 11, 170, 226, 227, 6, 5};
};
}  // namespace esphome::withings_manager
