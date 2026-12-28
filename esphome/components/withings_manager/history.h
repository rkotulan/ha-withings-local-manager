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
          std::memcmp(bytes.data(), "WLM1", 4) || (bytes.size()-4) % sizeof(Row)) return;
      std::deque<Row> saved;
      for (size_t i = 4; i < bytes.size(); i += sizeof(Row)) {
        Row row;
        std::memcpy(&row, bytes.data() + i, sizeof(row));
        if (row.time < 946684800 || !(row.values[0] > 0 && row.values[0] <= 200)) return;
        for (auto v : row.values)
          if (!std::isnan(v) && !(v >= 0 && v < 1e17f)) return;
        const auto u = std::find_if(users.begin(), users.end(),
                                    [&](const auto& member) { return member.id == row.user; });
        const int mode = access(row.user);
        if (u == users.end() && mode < 0) return;
        if (u != users.end() && u->skip == row.time) continue;
        for (size_t k = 1; k < row.values.size(); ++k)
          if (mode == 0 || (u != users.end() && !u->metrics[k])) row.values[k] = NAN;
        saved.push_back(row);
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
    if (!storage_) return;
    Bytes bytes;
    if (!rows_.empty()) {
      bytes.resize(4 + size() * sizeof(Row));
      std::memcpy(bytes.data(), "WLM1", 4);
      size_t pos = 4;
      for (const auto& row : rows_) {
        std::memcpy(bytes.data() + pos, &row, sizeof(row));
        pos += sizeof(row);
      }
    }
    fault_ = !storage_->write(bytes);
  }

  bool add(uint32_t user, uint32_t time, const Values& values) {
    if ((!user && !managed()) || user == UINT32_MAX || time < 946684800 ||
        !(values[0] > 0 && values[0] <= 200)) return false;
    for (const auto& r : rows_)
      if (r.user == user && r.time == time) return true;
    if (rows_.size() == CAPACITY) return false;
    rows_.push_back({user, time, values});
    return true;
  }

  template <class Batch, class Users> bool collect(const Batch& batch, const Users& users) {
    if (!batch.done) return false;
    const auto before = size();
    for (const auto& row : batch.rows) {
      if (!row.has_weight()) continue;
      auto u = std::find_if(users.begin(), users.end(), [&](const auto& item){return item.id == row.user;});
      const int mode = access(row.user);
      if (!token_.empty() && row.time > since_ && row.time <= since_ + 300) {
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
      if (mode < 0 && (managed() || u == users.end())) continue;
      auto values = row.values;
      for (size_t i = 1; i < values.size(); ++i)
        if (mode == 0 || (u != users.end() && !u->metrics[i])) values[i] = NAN;
      if (!add(row.user, row.time, values)) {
        if (size() != before) checkpoint();
        return false;
      }
    }
    if (size() != before || fault_) checkpoint();
    return true;
  }

  // Freeze the page length so appending rows cannot invalidate a pending ACK.
  std::string page() {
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
      rows_.pop_front();
      --offered_;
    }
    if (rows_.empty()) checkpoint();
    return true;
  }
 private:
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
