// SPDX-License-Identifier: MIT
#pragma once
#include <array>
#include <cstdint>
#include <string>
#include <vector>
#include <utility>

namespace esphome::withings_manager {
using Bytes = std::vector<uint8_t>;
using MemberIds = std::array<uint32_t, 8>;
using ProfileCheck = bool (*)(const std::string&, const MemberIds&, size_t);
inline uint16_t u16(const uint8_t* p) { return (uint16_t(p[0]) << 8) | p[1]; }
struct Packet {
  uint16_t cmd;
  Bytes body;
};

// Only the two settings commands are allowed. Each group ends exactly once.
inline bool decode(const std::string& hex, std::vector<Packet>& out, bool profiles = true,
                   ProfileCheck check = nullptr) {
  if (hex.empty() || hex.size() > 12288 || hex.size() % 2) return false;
  Bytes b;
  b.reserve(hex.size() / 2);
  unsigned v = 0;
  for (size_t i = 0; i < hex.size(); ++i) {
    const char c = hex[i];
    if (c >= '0' && c <= '9')
      v = v * 16 + c - '0';
    else if (c >= 'a' && c <= 'f')
      v = v * 16 + 10 + c - 'a';
    else
      return false;
    if (i % 2) {
      b.push_back(v);
      v = 0;
    }
  }
  std::vector<Packet> result;
  MemberIds members{};
  std::string roster;
  std::array<uint32_t, 8> selected{};
  size_t member_count = 0;
  bool end = false;
  unsigned previous = 0, items = 0;
  for (size_t i = 0; i < b.size();) {
    if (i + 5 > b.size() || b[i] != 1) return false;
    unsigned cmd = u16(&b[i + 1]), n = u16(&b[i + 3]);
    i += 5;
    if ((cmd != 1292 && !(profiles && cmd == 269)) || n < 4 || n > 187 || i + n > b.size()) return false;
    if (previous && (end ? !(previous == 269 && cmd == 1292) : cmd != previous)) return false;
    if (end) items = 0;
    previous = cmd;
    end = false;
    const auto stop = i + n;
    result.push_back({uint16_t(cmd), Bytes(b.begin() + i, b.begin() + stop)});
    while (i < stop) {
      if (i + 4 > stop) return false;
      unsigned t = u16(&b[i]), len = u16(&b[i + 2]);
      i += 4;
      if (i + len > stop) return false;
      if (t == 256) {
        if (len || i != stop || !items) return false;
        end = true;
      } else if (cmd == 269) {
        if (t != 274 || len < 2 || len > 65 || b[i] != len - 1 || ++items > 64) return false;
        if (check) roster.append(reinterpret_cast<const char*>(&b[i + 1]), len - 1);
      } else {
        if (t != 1302 || len != 18 || ++items > 40) return false;
        unsigned screen = u16(&b[i + 2]);
        if (u16(&b[i]) || b[i + 17] != 1 ||
            !((screen == 66 && b[i + 16] == 11) || (screen == 116 && b[i + 16] == 1) ||
              (screen == 54 && b[i + 16] == 16) || (screen == 302 && b[i + 16] == 22) ||
              (screen == 118 && b[i + 16] == 3)))
          return false;
        const uint32_t user = (uint32_t(u16(&b[i + 4])) << 16) | u16(&b[i + 6]);
        if (!user || user == UINT32_MAX) return false;
        for (size_t j = 8; j < 16; ++j)
          if (b[i + j]) return false;
        size_t slot = 0;
        while (slot < member_count && members[slot] != user) ++slot;
        if (slot == member_count) {
          if (screen != 66 || member_count == members.size()) return false;
          members[member_count++] = user;
        }
        const uint32_t bit = uint32_t(1) << b[i + 16];
        if (selected[slot] & bit) return false;
        selected[slot] |= bit;
      }
      i += len;
    }
  }
  if (!end || previous != 1292) return false;
  if (check && result.front().cmd == 269 && !check(roster, members, member_count)) return false;
  out = std::move(result);
  return true;
}

class Transaction {
 public:
  std::string ticket, status = "idle";
  ProfileCheck check_profiles = nullptr;
  bool waiting() const {
    return status == "queued" || status == "retry" || status == "profiles_queued" ||
           status == "screens_retry";
  }
  bool busy() const { return waiting() || sending(); }
  void tick(uint32_t now) {
    if (!waiting()) return;
    // Tick runs once a second. Count across millis() wrap for long waits.
    elapsed_ += uint32_t(now - last_tick_);
    last_tick_ = now;
    if (!persistent_ && !roster_ && elapsed_ >= 180000) finish("expired");
  }
  bool queue(const std::string& id, const std::string& payload, uint32_t now, bool profiles = true,
             bool persistent = false) {
    tick(now);
    if ((busy() && !(persistent && persistent_ && waiting())) ||
        id.size() != 32 || id.find_first_not_of("0123456789abcdef") != std::string::npos ||
        id == ticket || !decode(payload, frames_, profiles && !persistent, check_profiles))
      return false;
    ticket = id;
    status = "queued";
    persistent_ = persistent;
    roster_ = false;
    screens_at_ = 0;
    last_tick_ = now;
    elapsed_ = 0;
    pos_ = 0;
    return true;
  }
  // A reviewed roster is never replaceable in flight. Validate the complete
  // pair of groups before accepting it, including matching user IDs in order.
  bool queue_profiles(const std::string& id, const std::string& payload, uint32_t now) {
    if (!check_profiles || payload.compare(0, 6, "01010d") || !queue(id, payload, now)) return false;
    roster_ = true;
    status = "profiles_queued";
    return true;
  }
  // Both the scale and the host use UTC seconds. Require an actual new
  // weigh-in after confirmation, even when the device returns its full history.
  bool fresh(uint32_t measured, int64_t utc_now, uint32_t now) const {
    if (!waiting() || utc_now < 1600000000 || measured > utc_now) return false;
    const uint64_t elapsed = elapsed_ + uint32_t(now - last_tick_);
    return (persistent_ || roster_ || elapsed < 180000) && utc_now - measured < int64_t(elapsed / 1000);
  }
  void cancel(const std::string& id) {
    if (waiting() && id == ticket)
      finish(screens_at_ ? "partial" : status == "retry" ? "stopped" : "cancelled");
  }
  bool start(uint32_t now, bool supported, bool known_user) {
    tick(now);
    if (!waiting() || ((persistent_ || roster_) && supported && !known_user)) return false;
    if (!supported || !known_user) {
      finish(screens_at_ ? "partial" : "mismatch");
      return false;
    }
    status = screens_at_ ? "profiles_received" : "sending";
    return true;
  }
  bool sending() const { return status == "sending" || status == "profiles_received"; }
  const Packet& packet() const { return frames_[pos_]; }
  bool more_chunks() const {
    return sending() && pos_ + 1 < frames_.size() && packet().cmd == frames_[pos_ + 1].cmd;
  }
  bool advance_chunk() {
    if (!more_chunks()) return false;
    ++pos_;
    return true;
  }
  bool acknowledge(uint16_t cmd, const Bytes& payload) {
    if (!sending()) return false;
    if (more_chunks() || packet().cmd != cmd || (!payload.empty() && payload != Bytes{1, 0, 0, 0})) {
      finish(screens_at_ ? "partial" : "uncertain");
      return false;
    }
    if (++pos_ == frames_.size()) {
      finish("ack");
    } else if (roster_ && cmd == 269) {
      screens_at_ = pos_;
      status = "profiles_received";
    }
    return true;
  }
  void dropped() {
    if (!sending()) return;
    if (!persistent_ && !screens_at_) return finish("uncertain");
    // Replay the complete screen list only after a new mapped reading.
    pos_ = screens_at_;
    status = screens_at_ ? "screens_retry" : "retry";
    elapsed_ = 0;
  }
  void refused() {
    if (sending()) finish(screens_at_ ? "partial" : persistent_ ? "refused" : "uncertain");
  }

 private:
  void finish(const char* state) {
    status = state;
    frames_.clear();
    pos_ = 0;
  }
  std::vector<Packet> frames_;
  size_t pos_ = 0, screens_at_ = 0;
  uint32_t last_tick_ = 0;
  uint64_t elapsed_ = 0;
  bool persistent_ = false, roster_ = false;
};
}  // namespace esphome::withings_manager
