// SPDX-License-Identifier: MIT
#pragma once
#include <cstdint>

namespace esphome::body_smart {
// The tracker owns connection setup. Give a waiting peer priority on its next
// advertisement, but don't try to connect using a stale advertisement.
struct Radio {
  int active = 0;
  int waiting = -1;
  uint32_t last = 0;
  bool claim(int peer, uint32_t now, bool busy, bool pairing) {
    if (waiting >= 0 && uint32_t(now - last) >= 8000) waiting = -1;
    if (busy) {
      if (peer != active) {
        waiting = peer;
        last = now;
      }
      return false;
    }
    if (!pairing && waiting >= 0 && waiting != peer) return false;
    active = peer;
    waiting = -1;
    return true;
  }
};
}  // namespace esphome::body_smart
