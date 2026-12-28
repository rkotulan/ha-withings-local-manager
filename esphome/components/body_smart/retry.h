// SPDX-License-Identifier: MIT
#pragma once
#include <cstdint>

namespace esphome::body_smart {
// A descriptor failure happens before the first scale request. Allow one
// fresh connection while the scale is still advertising after disconnect.
class ConnectionDelay {
  uint32_t closed_ = 0;
  bool cooling_ = false, quick_ = false, retrying_ = false;

 public:
  void close(uint32_t now, bool notify_error) {
    closed_ = now;
    cooling_ = true;
    quick_ = notify_error && !retrying_;
  }
  void tick(uint32_t now) {
    if (cooling_ && now - closed_ >= 15000) cooling_ = quick_ = false;
  }
  bool ready(uint32_t now, bool seen, uint32_t last_sighting) {
    tick(now);
    if (quick_) return now - closed_ >= 1500;
    return !cooling_ && (!seen || now - last_sighting >= 18000);
  }
  // Consume the exception only after matching the scale and checking its bond.
  bool begin() {
    retrying_ = quick_;
    cooling_ = quick_ = false;
    return retrying_;
  }
};

// One timer for the serialized GATT queue. Local rejections share a budget
// across the entire connection. They never extend the connection deadline.
class Retry {
  uint32_t since_ = 0;
  uint8_t rejected_ = 0;

 public:
  bool pending = false;
  void defer(uint32_t now) {
    since_ = now;
    pending = true;
  }
  bool rejected(uint32_t now) {
    if (rejected_ >= 2 || pending) return false;
    ++rejected_;
    defer(now);
    return true;
  }
  bool ready(uint32_t now) {
    if (pending && uint32_t(now - since_) < 1000) return false;
    pending = false;
    return true;
  }
};
}  // namespace esphome::body_smart
