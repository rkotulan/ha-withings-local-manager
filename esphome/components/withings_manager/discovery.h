// SPDX-License-Identifier: MIT
#pragma once
#include <array>
#include <cstdint>
#include <string>

namespace esphome::withings_manager {
// A radio can see multiple scales. Observations never change the active peer,
// load a key or touch any scale's queue. Multiple readers share one window.
class Discovery {
 public:
  bool listening(uint32_t now) {
    if (active_ && uint32_t(now - started_) >= 65000) {
      active_ = false;
      // An overflow may have hidden a conflicting identity. Discard the
      // incomplete set instead of making it selectable after the scan.
      if (full_) {
        full_ = false;
        count_ = 0;
        entries_ = {};
      }
    }
    // Stop listening on schedule, but let each observation expire by its
    // own age so a late candidate can still be confirmed in the panel.
    for (size_t i = 0; i < count_;) {
      if (uint32_t(now - entries_[i].last) < 65000) {
        ++i;
        continue;
      }
      entries_[i] = entries_[--count_];
      entries_[count_] = {};
    }
    return active_;
  }

  void observe(uint32_t now, uint64_t address, const std::string& identity, int rssi) {
    if (!listening(now) || !address || address >= 0xFFFFFFFFFFFFULL ||
        identity.size() != 17 || rssi < -127 || rssi > 20) return;
    for (size_t i = 0; i < count_; ++i) {
      auto& row = entries_[i];
      if (row.address == address && row.identity == identity) {
        row.last = now;
        row.rssi = rssi;
        return;
      }
    }
    if (count_ == entries_.size()) {
      full_ = true;
      return;
    }
    entries_[count_++] = {address, identity, now, rssi};
  }

  std::string snapshot(uint32_t now, bool start) {
    listening(now);
    if (start) {
      active_ = true;
      started_ = now;
    }
    std::string result = full_ ? "1|full" : "1|ok";
    for (size_t i = 0; i < count_; ++i) {
      const auto& row = entries_[i];
      const uint32_t elapsed = now - row.last;
      if (elapsed >= 65000) continue;
      constexpr char hex[] = "0123456789ABCDEF";
      result += '|';
      for (int shift = 40; shift >= 0; shift -= 8) {
        if (shift != 40) result += ':';
        result += hex[(row.address >> (shift + 4)) & 15];
        result += hex[(row.address >> shift) & 15];
      }
      result += "," + row.identity + "," +
                std::to_string(row.rssi) + "," + std::to_string(elapsed / 1000);
    }
    return result;
  }

 private:
  struct Seen {
    uint64_t address;
    std::string identity;
    uint32_t last;
    int rssi;
  };
  std::array<Seen, 8> entries_{};
  size_t count_ = 0;
  uint32_t started_ = 0;
  bool active_ = false, full_ = false;
};
}  // namespace esphome::withings_manager
