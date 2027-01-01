// SPDX-License-Identifier: MIT
#pragma once
#include "history.h"
#include <ctime>

namespace esphome::withings_manager {
// A single connection may have several GATT submissions, read retries and
// disconnect callbacks. Only the first terminal event closes the attempt.
class TransferStats {
 public:
  void begin(uint32_t now, int signal = 0) {
    if (active_) return;
    active_ = true;
    phase_ = "connecting";
    started_ = now;
    last_seen_ = epoch();
    rssi_ = 0;
    signal_dbm(signal);
    groups_ = expected_ = duration_ = 0;
  }
  void signal_dbm(int value) {
    if (active_ && value < 0 && value >= -127) rssi_ = value;
  }
  void progress(const char* phase, unsigned groups, unsigned expected) {
    if (!active_) return;
    phase_ = phase;
    groups_ = groups;
    expected_ = expected;
  }
  void retry() { if (active_) ++retries_; }
  void finish(uint32_t now, const char* result) {
    if (!active_) return;
    active_ = false;
    duration_ = now - started_;
    if (std::strcmp(result, "complete") == 0) {
      ++success_;
      phase_ = "complete";
      last_success_ = epoch();
    } else {
      ++failed_;
      // Only categories cross the diagnostic interface, no arbitrary strings.
      error_ = classify(result);
      error_phase_ = phase_;
      last_failure_ = epoch();
      phase_ = "failed";
    }
  }
  std::string report(uint32_t now, const History& history, bool enabled) const {
    char out[512];
    std::snprintf(out, sizeof(out),
        R"({"phase":"%s","ok":%u,"failed":%u,"retries":%u,"rssi":%d,"seen":%u,"success":%u,"failure":%u,)"
        R"("error":"%s","error_phase":"%s","groups":%u,"expected":%u,"ms":%u,"queued":%u,"capacity":%u,)"
        R"("restored":%u,"storage":"%s","conflicts":%u})",
        phase_, success_, failed_, retries_, rssi_, last_seen_, last_success_, last_failure_,
        error_, error_phase_, groups_, expected_, unsigned(active_ ? now - started_ : duration_),
        unsigned(history.size()), unsigned(History::CAPACITY), unsigned(history.restored()),
        enabled ? history.protection() : "off", unsigned(history.conflicts()));
    return out;
  }

 private:
  static unsigned epoch() {
    auto t = std::time(nullptr);
    return t >= 1600000000 ? unsigned(t) : 0;
  }
  static const char* classify(const char* reason) {
    if (std::strstr(reason, "timeout")) return "timeout";
    if (std::strstr(reason, "queue full")) return "full";
    if (std::strstr(reason, "incomplete")) return "incomplete";
    if (std::strstr(reason, "busy")) return "busy";
    if (std::strstr(reason, "pairing") || std::strstr(reason, "authentication") ||
        std::strstr(reason, "encryption")) return "security";
    if (std::strstr(reason, "connect")) return "link";
    return "protocol";
  }
  bool active_ = false;
  const char *phase_ = "idle", *error_ = "none", *error_phase_ = "idle";
  unsigned success_ = 0, failed_ = 0, retries_ = 0, groups_ = 0, expected_ = 0;
  unsigned last_seen_ = 0, last_success_ = 0, last_failure_ = 0;
  int rssi_ = 0;
  uint32_t started_ = 0, duration_ = 0;
};
}  // namespace esphome::withings_manager
