// SPDX-License-Identifier: MIT
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <deque>
#include <string>
#include <vector>

namespace esphome::withings_manager {
// 0.05 g covers float32 and JSON roundoff without merging a 1 g difference.
inline bool same_weight(float a, float b) { return std::fabs(a - b) <= 0.00005f; }

// For optional static ESP sensors. Replays publish only previously absent fields.
struct PublishedMetrics {
  uint32_t time = 0;
  float weight = NAN;
  uint16_t seen = 0;
  template<class Row, class Publish>
  bool update(const Row& row, bool details, Publish publish) {
    const bool fresh = row.time > time && row.has_weight();
    if (fresh) {
      time = row.time;
      weight = row.values[0];
      seen = 0;
    } else if (!time || row.time != time ||
               (!std::isnan(row.values[0]) && !same_weight(row.values[0], weight))) return false;
    for (size_t i = 0; i < row.values.size(); ++i) {
      float value = !i || details ? row.values[i] : NAN;
      const auto bit = 1u << i;
      if (!fresh && ((seen & bit) || !std::isfinite(value))) continue;
      if (std::isfinite(value)) seen |= bit;
      publish(i, value);
    }
    return fresh;
  }
};

// Measurements have a separate delivery queue. Nothing here can start a BLE
// transaction, alter a profile or reset the scale's synchronization state.
class History {
  struct Row { uint32_t user, time; std::array<float, 11> values; };
 public:
  using Values = std::array<float, 11>;
  static constexpr size_t CAPACITY = 256;
  static constexpr size_t PAGE = 6;
  static constexpr size_t MAX_BYTES = 4 + CAPACITY * sizeof(Row);
  using Bytes = std::vector<uint8_t>;
  struct Storage {
    virtual bool read(Bytes& data) = 0;
    virtual bool write(const Bytes& data) = 0;
    virtual ~Storage() = default;
  };
  size_t size() const { return rows_.size(); }
  size_t restored() const { return restored_; }
  uint32_t conflicts() const { return conflicts_; }
  static constexpr size_t PULSE = 5;
  // HA sends only confirmed device IDs. Each block contains 8 hex digits
  // and a weight-only (0) or configured composition (1) flag.
  bool set_members(const std::string& value) {
    if (value.empty() || value.size() > 72 || value.size() % 9) return false;
    std::vector<Member> parsed;
    for (size_t i = 0; i < value.size(); i += 9) {
      uint32_t id = 0;
      for (size_t j = i; j < i + 8; ++j) {
        const char ch = value[j];
        if (ch >= '0' && ch <= '9') id = (id << 4) + (ch - '0');
        else if (ch >= 'a' && ch <= 'f') id = (id << 4) + (ch - 'a' + 10);
        else return false;
      }
      if (!id || id == UINT32_MAX || (value[i+8] != '0' && value[i+8] != '1')) return false;
      for (const auto& member : parsed) if (member.id == id) return false;
      parsed.push_back({id, value[i+8] == '1'});
    }
    if (value == roster_) return true;
    // Keep the IDs needed to recover an outstanding NVS snapshot.
    if (routes_ && (!rows_.empty() || fault_)) return false;
    if (routes_ && !routes_->write(Bytes(value.begin(), value.end()))) return false;
    for (auto& member : parsed)
      for (const auto& prev : members_)
        if (member.id == prev.id) member.last = prev.last;
    members_.swap(parsed);
    roster_ = value;
    return true;
  }
  void load_members(Storage& routes) {
    Bytes bytes;
    if (routes.read(bytes) && !bytes.empty() && bytes.size() <= 72)
      set_members(std::string(bytes.begin(), bytes.end()));
    routes_ = &routes;
  }
  bool managed() const { return !members_.empty(); }
  bool sampling() const { return !token_.empty(); }
  bool discovering() const { return discover_since_ != 0; }
  bool has_candidates() const { return !candidates_.empty(); }
  // Enabled only by a compatible HA manager. Keep one weight per unknown ID
  // outside the normal queue and flash. An ACK covers the exact reviewed page.
  std::string discover(const std::string& since) {
    if (since.size() != 10 || since.find_first_not_of("0123456789") != std::string::npos)
      return "rejected";
    uint64_t epoch = 0;
    for (char c : since) epoch = epoch * 10 + (c - '0');
    if (epoch < 1000000000 || epoch >= UINT32_MAX) return "rejected";
    if (epoch != discover_since_) candidates_.clear();
    discover_since_ = uint32_t(epoch);
    return candidate_page_();
  }
  bool acknowledge_candidates(const std::string& page) {
    if (candidates_.empty() || page != candidate_page_()) return false;
    candidates_.clear();
    return true;
  }
  // One explicitly requested, volatile sample. Never put unconfirmed IDs
  // into the normal history queue or infer a person from weight.
  void expire_sample(uint32_t now) {
    if (!token_.empty() && uint32_t(now - started_) >= 300000) clear_sample();
  }
  std::string learn(uint32_t now, const std::string& op, const std::string& token,
                    const std::string& arg) {
    expire_sample(now);
    if (token.size() != 32 || token.find_first_not_of("0123456789abcdef") != std::string::npos)
      return "rejected";
    if (op == "learn_start") {
      if (!token_.empty()) return "busy";
      if (arg.size() != 11 || (arg.back() != '0' && arg.back() != '1') ||
          arg.find_first_not_of("0123456789") != std::string::npos)
        return "rejected";
      uint64_t epoch = 0;
      for (size_t i = 0; i < 10; ++i) epoch = epoch * 10 + (arg[i] - '0');
      if (epoch < 1000000000 || epoch > UINT32_MAX - 300) return "rejected";
      sample_details_ = arg.back() == '1';
      since_ = uint32_t(epoch);
      started_ = now;
      token_ = token;
      return "waiting";
    }
    if (token != token_) return "expired";
    if (op == "learn_stop") {
      clear_sample();
      return "stopped";
    }
    if (op != "learn_read") return "rejected";
    if (!sample_error_.empty()) return sample_error_;
    return sample_.user ? "[" + serialize(sample_) + "]" : "waiting";
  }
  void release_confirmed() {
    if (sample_.user && access(sample_.user) >= 0) clear_sample();
  }
  void clear_sample() {
    token_.clear();
    sample_ = Row{};
    sample_error_.clear();
  }
  bool active(uint32_t id) const { return !managed() || access(id) >= 0; }
  bool details(uint32_t id) const { return !managed() || access(id) == 1; }
  template<class Batch, class Job, class Users>
  bool fresh_dynamic(const Batch& batch, Job& job, const Users& users, int64_t epoch, uint32_t now) {
    bool fresh = false;
    for (auto& m : members_) {
      if (std::any_of(users.begin(), users.end(), [&](const auto& u){return u.id == m.id;})) continue;
      const auto* row = batch.latest(m.id, 0);
      if (row && row->time > m.last) {
        m.last = row->time;
        fresh |= job.fresh(m.last, epoch, now);
      }
    }
    return fresh;
  }
  const char* protection() const {
    return fault_ ? "error" : storage_ ? "flash" : "ram";
  }
  // A snapshot belongs to the configured members only. Do not overwrite
  // an unreadable snapshot or expose measurements from an old assignment.
  template <class Users> void restore(Storage& storage, const Users& users) {
    static_assert(sizeof(Row) == 52);
    Bytes bytes;
    fault_ = true;
    if (!storage.read(bytes)) return;
    if (!bytes.empty()) {
      if (bytes.size() > MAX_BYTES || bytes.size() < 4 ||
          (std::memcmp(bytes.data(), "WLM1", 4) && std::memcmp(bytes.data(), "WLM2", 4)) ||
          (bytes.size()-4) % sizeof(Row)) return;
      std::deque<Row> saved;
      for (size_t i = 4; i < bytes.size(); i += sizeof(Row)) {
        Row row;
        std::memcpy(&row, bytes.data() + i, sizeof(row));
        if (row.time < 946684800 || row.user == UINT32_MAX) return;
        const bool pulse_only = std::isnan(row.values[0]);
        if (pulse_only) {
          if (bytes[3] != '2' || !row.user || !(row.values[PULSE] > 0)) return;
          for (size_t k = 1; k < row.values.size(); ++k)
            if (k != PULSE && !std::isnan(row.values[k])) return;
        } else if (!(row.values[0] > 0 && row.values[0] <= 200)) return;
        for (auto v : row.values)
          if (!std::isnan(v) && !(v >= 0 && v < 1e17f)) return;
        const auto u = std::find_if(users.begin(), users.end(),
                                    [&](const auto& member) { return member.id == row.user; });
        const int mode = access(row.user);
        if (u == users.end() && mode < 0) return;
        if (u != users.end() && u->skip == row.time) continue;
        for (size_t k = 1; k < row.values.size(); ++k)
          if (mode == 0 || (u != users.end() && !u->metrics[k])) row.values[k] = NAN;
        if (!pulse_only || std::isfinite(row.values[PULSE])) saved.push_back(row);
      }
      rows_.swap(saved);
      restored_ = size();
    }
    storage_ = &storage;
    fault_ = false;
  }
  // Write once per batch. A restart during paging may replay previously
  // acknowledged rows. HA merges them by member and original second.
  void checkpoint() {
    dirty_ = false;
    if (!storage_) return;
    Bytes bytes;
    if (!rows_.empty()) {
      bytes.resize(4 + size() * sizeof(Row));
      std::memcpy(bytes.data(), "WLM1", 4);
      size_t pos = 4;
      for (const auto& row : rows_) {
        if (std::isnan(row.values[0])) bytes[3] = '2';
        std::memcpy(bytes.data() + pos, &row, sizeof(row));
        pos += sizeof(row);
      }
    }
    fault_ = !storage_->write(bytes);
  }

  bool add(uint32_t user, uint32_t time, const Values& values) {
    if ((!user && !managed()) || user == UINT32_MAX || time < 946684800 ||
        !(values[0] > 0 && values[0] <= 200)) return false;
    if (complete_existing_(user, time, values)) return true;
    if (rows_.size() == CAPACITY) return false;
    rows_.push_back({user, time, values});
    dirty_ = true;
    return true;
  }

  template <class Batch, class Users> bool collect(const Batch& batch, const Users& users) {
    if (!batch.done) return false;
    bool accepted = true;
    for (const auto& row : batch.rows) {
      auto u = std::find_if(users.begin(), users.end(), [&](const auto& item){return item.id == row.user;});
      const int mode = access(row.user);
      if (row.has_weight() && !token_.empty() && row.time > since_ && row.time <= since_ + 300) {
        if (!row.user || row.user == UINT32_MAX) sample_error_ = "guest";
        else if (mode >= 0) sample_error_ = "known";
        else if (sample_.user && (sample_.user != row.user || sample_.time != row.time))
          sample_error_ = "multiple";
        else {
          sample_ = Row{row.user, row.time, row.values};
          if (!sample_details_) std::fill(sample_.values.begin()+1, sample_.values.end(), NAN);
        }
      }
      if (u != users.end() && u->skip == row.time) continue;
      if (discovering() && !sampling() && mode < 0 && u == users.end() &&
          row.user && row.user != UINT32_MAX && row.time >= discover_since_ &&
          row.has_weight() && row.values[0] > 0 && row.values[0] <= 200) {
        auto found = std::find_if(candidates_.begin(), candidates_.end(),
                                  [&](const auto& c) { return c.id == row.user; });
        if (found == candidates_.end()) {
          if (candidates_.size() < 8) candidates_.push_back({row.user, row.time, row.values[0]});
        } else if (row.time < found->at) {
          *found = {row.user, row.time, row.values[0]};
        }
      }
      if (mode < 0 && (managed() || u == users.end())) continue;
      auto values = row.values;
      for (size_t i = 1; i < values.size(); ++i)
        if (mode == 0 || (u != users.end() && !u->metrics[i])) values[i] = NAN;
      if (!row.has_weight()) {
        // HA may already have ACKed the weight, or the weight may arrive later.
        // Only a standalone pulse may cross the API without an existing weight.
        if (!std::isnan(values[0]) || !row.user || row.user == UINT32_MAX || row.time < 946684800)
          continue;
        if (complete_existing_(row.user, row.time, values)) continue;
        if (!(values[PULSE] > 0 && std::isfinite(values[PULSE]))) continue;
        if (rows_.size() == CAPACITY) {
          accepted = false;
          continue;
        }
        Values pulse;
        pulse.fill(NAN);
        pulse[PULSE] = values[PULSE];
        rows_.push_back({row.user, row.time, pulse});
        dirty_ = true;
      } else if (!add(row.user, row.time, values)) {
        // Even when full, later rows may still complete an existing entry.
        accepted = false;
      }
    }
    if (dirty_ || fault_) checkpoint();
    return accepted;
  }

  // Keep the exact payload stable until HA confirms its durable write.
  std::string page() {
    if (!frozen_.empty()) return frozen_;
    if (!offered_) offered_ = std::min(PAGE, rows_.size());
    std::string out = "[";
    for (size_t i = 0; i < offered_; ++i) {
      if (i) out += ',';
      out += serialize(rows_[i]);
    }
    return out + "]";
  }
  bool acknowledge(const std::string& received) {
    if (!offered_ || received != page()) return false;
    while (offered_) {
      --offered_;
      if (!changed_[offered_]) rows_.erase(rows_.begin() + offered_);
    }
    changed_.fill(false);
    frozen_.clear();
    if (rows_.empty()) checkpoint();
    return true;
  }
 private:
  struct Candidate { uint32_t id, at; float kg; };
  std::vector<Candidate> candidates_;
  uint32_t discover_since_ = 0;
  std::string candidate_page_() const {
    std::string out = "[";
    for (const auto& c : candidates_) {
      char weight[32];
      std::snprintf(weight, sizeof(weight), "%.8g", double(c.kg));
      if (out.size() > 1) out += ',';
      out += "[" + std::to_string(c.id) + "," + std::to_string(c.at) + "," + weight + "]";
    }
    return out + "]";
  }
  void changing_(size_t n) {
    if (n < offered_) {
      if (frozen_.empty()) frozen_ = page();
      changed_[n] = true;
    }
    dirty_ = true;
  }
  uint32_t conflicts_ = 0;
  bool complete_existing_(uint32_t user, uint32_t time, const Values& incoming) {
    for (size_t n = 0; n < rows_.size(); ++n) {
      auto& row = rows_[n];
      if (row.user != user || row.time != time) continue;
      if (std::isnan(row.values[0])) {
        if (!std::isfinite(incoming[0])) return true;
        changing_(n);
        row.values[0] = incoming[0];
      } else if (std::isfinite(incoming[0]) && !same_weight(row.values[0], incoming[0])) {
        ++conflicts_;
        return true;
      }
      for (size_t k = 1; k < incoming.size(); ++k) {
        const bool pulse = k == PULSE;
        if (!std::isnan(row.values[k]) && !(pulse && row.values[k] == 0)) continue;
        if (!std::isfinite(incoming[k]) || incoming[k] < 0 || (pulse && incoming[k] == 0)) continue;
        // Snapshot only on a race with an outstanding page. Flash always
        // gets the newest row, even if power is lost before the old ACK.
        changing_(n);
        row.values[k] = incoming[k];
      }
      return true;
    }
    return false;
  }
  bool dirty_ = false;
  std::array<bool, PAGE> changed_{};
  std::string frozen_;
  Row sample_{};
  bool sample_details_ = false;
  std::string token_, sample_error_;
  uint32_t started_ = 0, since_ = 0;
  static std::string serialize(const Row& r) {
    std::string out = "[" + std::to_string(r.user) + "," + std::to_string(r.time);
    char field[32];
    for (const float v : r.values) {
      if (std::isfinite(v)) {
        std::snprintf(field, sizeof(field), ",%.8g", double(v));
        out += field;
      } else out += ",null";
    }
    return out + "]";
  }
  struct Member { uint32_t id; bool details; uint32_t last = 0; };
  std::vector<Member> members_;
  std::string roster_;
  Storage* routes_ = nullptr;
  int access(uint32_t id) const {
    if (!id && managed()) return 0;
    for (const auto& m : members_) if (m.id == id) return m.details ? 1 : 0;
    return -1;
  }
  Storage* storage_ = nullptr;
  bool fault_ = false;
  size_t restored_ = 0;
  std::deque<Row> rows_;
  size_t offered_ = 0;
};
}  // namespace esphome::withings_manager
