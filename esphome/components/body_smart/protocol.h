// SPDX-License-Identifier: MIT
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>
#include "../withings_manager/models.h"

namespace esphome::body_smart {
using Buffer = std::vector<uint8_t>;
inline uint16_t word(const uint8_t* p) { return (uint16_t(p[0]) << 8) | p[1]; }
inline uint32_t number(const uint8_t* p) { return (uint32_t(word(p)) << 16) | word(p + 2); }
inline void put(Buffer& b, uint16_t n) {
  b.push_back(n >> 8);
  b.push_back(n);
}
inline void field(Buffer& b, uint16_t id, const Buffer& value) {
  put(b, id);
  put(b, value.size());
  b.insert(b.end(), value.begin(), value.end());
}
inline Buffer message(uint16_t command, const Buffer& data = {}) {
  Buffer bytes{1};
  put(bytes, command);
  put(bytes, data.size());
  bytes.insert(bytes.end(), data.begin(), data.end());
  return bytes;
}

// One notification can contain the tail of a frame and the head of the next.
class Stream {
  Buffer bytes_;

 public:
  void clear() { bytes_.clear(); }
  template <typename Receiver>
  bool feed(const uint8_t* p, size_t size, Receiver receive) {
    while (size--) {
      bytes_.push_back(*p++);
      if (bytes_.front() != 1) return false;
      if (bytes_.size() < 5) continue;
      const size_t length = word(bytes_.data() + 3);
      if (length > 4096) return false;
      if (bytes_.size() == 5 + length) {
        const auto command = word(bytes_.data() + 1);
        Buffer body(bytes_.begin() + 5, bytes_.end());
        clear();
        if (!receive(command, body)) return false;
      }
    }
    return true;
  }
};

template <typename Visit>
bool fields(const Buffer& data, Visit visit) {
  for (size_t pos = 0; pos < data.size();) {
    if (data.size() - pos < 4) return false;
    const auto tag = word(data.data() + pos), len = word(data.data() + pos + 2);
    pos += 4;
    if (data.size() - pos < len || !visit(tag, data.data() + pos, len)) return false;
    pos += len;
  }
  return true;
}

inline bool same_address(const uint8_t* p, const std::string& mac) {
  if (mac.size() != 17) return false;
  for (size_t i = 0; i < 17; i++) {
    uint8_t c = p[i];
    if (c >= 'a' && c <= 'f') c -= 32;
    if (c != mac[i]) return false;
  }
  return true;
}

struct Identity {
  bool matched = false, installed = false, uninstalled = false;
  uint32_t firmware = 0;
  bool parse(const Buffer& body, const std::string& address, bool inspection = false) {
    *this = Identity{};
    bool factory = false;
    return fields(body,
                  [&](uint16_t tag, const uint8_t* p, size_t n) {
                    if (inspection && (tag == 256 || tag == 272)) return false;
                    if (tag == 300) {
                      if (factory || n != 1) return false;
                      factory = true;
                      installed = p[0] == 0;
                      uninstalled = p[0] == 1;
                    }
                    if (tag != 257) return true;
                    if (matched || n < 5) return false;
                    size_t offset = 4;
                    // Length-prefixed device name, address, opaque string and manufacturer ID.
                    for (int i = 0; i < 4; i++) {
                      if (i == 3) offset += 4;
                      if (offset >= n) return false;
                      const auto size = p[offset++];
                      if (size > n - offset) return false;
                      if (i == 1) {
                        if (inspection && size == 12 && address.size() == 17) {
                          // A compact identifier must match all six configured octets.
                          for (size_t j = 0; j < 12; ++j) {
                            auto c = p[offset + j];
                            if (c >= 'a' && c <= 'f') c -= 32;
                            if (c != address[j + j / 2]) return false;
                          }
                        } else if (size != 17 || !same_address(p + offset, address)) return false;
                      }
                      offset += size;
                    }
                    if (n - offset != 12) return false;
                    firmware = number(p + offset + 4);
                    matched = true;
                    return true;
                  }) &&
           matched;
  }
};

using ScaleModel = withings_manager::WBS13;
inline constexpr auto METRICS = ScaleModel::metrics;
struct Reading {
  uint32_t user, time;
  std::array<float, METRICS.size()> values;
  Reading(uint32_t user, uint32_t time) : user(user), time(time) { values.fill(NAN); }
  bool has_weight() const { return std::isfinite(values[0]) && values[0] > 0 && values[0] <= 200; }
};

// Collect the complete list before publishing. Never infer identity from weight.
class Batch {
  int current_ = -1;
  bool have_action_ = false;

 public:
  bool done = false;
  bool started = false;
  // Count wire groups before merging metrics or filtering unknown users.
  uint16_t groups = 0;
  std::vector<Reading> rows;
  bool accept(const Buffer& body) {
    if (done || body.empty()) return false;
    started = true;
    return fields(body, [&](uint16_t tag, const uint8_t* p, size_t n) {
      if (done) return false;
      if (tag == 256) {
        done = true;
        return n == 0;
      }
      if (tag == 276) {
        if (have_action_ || n != 2 || p[0] != 1 || p[1] != 0) return false;
        have_action_ = true;
      } else if (tag == 277 || tag == 272) {
        return false;  // Neither status nor a command error can satisfy GETALL.
      } else if (tag == 278) {
        // WBS13 records have three fixed ID slots, sometimes with a count prefix.
        if (n != 22 && n != 23) return false;
        if (n == 23 && p[5] != 3) return false;
        current_ = -1;
        if (++groups > 256) return false;
        if (p[4] > 1) return true;
        const uint32_t user = p[4] == 0 ? 0u : number(p + n - 17), time = number(p + n - 4);
        if ((p[4] && !user) || user == UINT32_MAX || time < 946684800) return true;
        for (size_t i = 0; i < rows.size(); i++) {
          if (rows[i].user == user && rows[i].time == time) {
            current_ = i;
            return true;
          }
        }
        if (rows.size() >= 256) return false;
        current_ = rows.size();
        rows.emplace_back(user, time);
      } else if (tag == 279) {
        if (!groups || n != 8) return false;
        if (current_ < 0) return true;
        auto i = std::find(METRICS.begin(), METRICS.end(), word(p + 4));
        if (i == METRICS.end()) return true;
        int exponent = static_cast<int16_t>(word(p + 6));
        if (exponent < -6 || exponent > 6) return false;
        const float value = static_cast<int32_t>(number(p)) * std::pow(10.0f, float(exponent));
        if (!std::isfinite(value) || value < 0) return false;
        if (*i == METRICS[5] && value == 0) return true;  // No usable pulse.
        auto& slot = rows[current_].values[i - METRICS.begin()];
        if (std::isfinite(slot) && slot != value) return false;
        slot = value;
      }
      return true;
    });
  }
  const Reading* latest(uint32_t id, uint32_t skip) const {
    const Reading* found = nullptr;
    if (done)
      for (const auto& row : rows)
        if (row.user == id && row.time != skip && row.has_weight() && (!found || found->time < row.time))
          found = &row;
    return found;
  }
};
}  // namespace esphome::body_smart
