// SPDX-License-Identifier: MIT
#pragma once
#include "transaction.h"
#include "history.h"
#include "diagnostics.h"
#include <functional>

namespace esphome::withings_manager {
// Only history and the explicit enrollment sample carry readings.
class Control {
 public:
  Transaction job;
  History history;
  TransferStats transfers;
  bool history_enabled = false;
  void enable_history() { history_enabled = true; }
  void enable_learning() { learning_ = true; }
  bool accepts_readings() const { return !learning_ || history.sampling() || history.managed(); }
  bool allow_settings = false, allow_screens = false, allow_pairing = false;
  std::function<void()> pair, abort_pair;
  std::function<std::string()> device_info, key_status;
  std::function<std::string(const std::string&, const std::string&)> save_key;
  // A read-only snapshot. Never initiate pairing, BLE traffic or settings writes.
  std::function<int()> bond_state;
  void observed_scale(uint32_t firmware, bool installed, bool factory) {
    firmware_ = firmware;
    installation_ = installed ? "installed" : factory ? "factory" : "unknown";
  }
  void inspect_at(const std::string& address) { inspection_address_ = address; }
  bool inspection_only() const { return !inspection_address_.empty(); }
  void set_access(const std::string& value) { access_ = value; }
  void tick(uint32_t now) {
    job.tick(now);
    history.expire_sample(now);
    if (pairing_ && uint32_t(now - started_) >= 90000) stop_("pair_failed");
  }
  bool request_pin() {
    if (!pairing_ || waiting_ || submitted_) return false;
    waiting_ = true;
    return true;
  }
  int pin() const { return pin_; }
  void clear_pin() {
    pin_ = -1;
    waiting_ = false;
  }
  void paired(bool success, const char* inspection = nullptr) {
    if (!pairing_) return;
    clear_pin();
    pair_state_ = inspection_only() ? (inspection ? inspection : "pair_failed")
                                    : (success ? "paired" : "pair_failed");
    pairing_ = false;
  }
  std::string dispatch(uint32_t now, const std::string& access, std::string op, const std::string& id,
                       const std::string& arg) {
    if (access_.empty() || access != access_) return "denied";
    if (inspection_only()) {
      // Separate verbs prevent a diagnostic request from ever starting normal pairing.
      if (id != inspection_address_) return "rejected";
      if (op == "inspect_start") op = "pair";
      else if (op == "inspect_pin") op = "pin";
      else if (op == "inspect_stop") op = "stop_pair";
      else if (op == "inspect_status") op = "status";
      else return "rejected";
    }
    if (op == "key_status") return key_status ? key_status() : "disabled";
    if (op == "key_save") {
      if (!save_key || id.size() != 17 || arg.size() != 120) return "rejected";
      if (pairing_ || job.busy() || history.sampling()) return "busy";
      return save_key(id, arg);
    }
    if (op == "scale_status" && bond_state) {
      const auto bond = bond_state();
      return std::string("1|") + (bond < 0 ? "unknown" : bond ? "saved" : "missing") +
             "|" + std::to_string(firmware_) + "|" + installation_ + "|" + (waiting_ ? "pin" : pair_state_);
    }
    if (op == "info" && device_info)
      return std::string("1|0.15.0|WBS13|") + (history_enabled ? "1|" : "0|") + device_info() +
             (learning_ ? "learn" : "");
    if (learning_ && (op == "queue" || op == "profiles" || op == "screens")) return "rejected";
    if (learning_ && history_enabled && op.compare(0, 6, "learn_") == 0) {
      tick(now);
      if (pairing_ || job.busy()) return "busy";
      return history.learn(now, op, id, arg);
    }
    if (op == "diagnostics") return transfers.report(now, history, history_enabled);
    if (history_enabled && op == "history_members") {
      if (!history.set_members(arg)) return "invalid";
      if (learning_) history.release_confirmed();
      return "ok";
    }
    if (history_enabled && op == "history") return history.page();
    if (history_enabled && op == "history_ack") return history.acknowledge(arg) ? "ok" : "stale";
    tick(now);
    const bool can_pair = (inspection_only() || allow_pairing) && pair && abort_pair;
    if (op == "queue") {
      if (!(allow_settings || allow_screens) || pairing_ || !job.queue(id, arg, now, allow_settings))
        return "rejected";
    } else if (op == "profiles") {
      if (!allow_settings || pairing_ || arg.find('|') != job.ticket.size() ||
          arg.compare(0, job.ticket.size(), job.ticket) ||
          !job.queue_profiles(id, arg.substr(job.ticket.size() + 1), now))
        return "rejected";
    } else if (op == "screens") {
      // Compare and replace only the job HA observed. A delayed request
      // cannot overwrite a more recent confirmation, even after an ACK.
      if (!(allow_screens || allow_settings) || pairing_ ||
          arg.find('|') != job.ticket.size() || arg.compare(0, job.ticket.size(), job.ticket) ||
          !job.queue(id, arg.substr(job.ticket.size() + 1), now, false, true))
        return "rejected";
    } else if (op == "cancel")
      job.cancel(id);
    else if (op == "pair") {
      if (!can_pair) return "rejected";
      if (job.busy() || pairing_ || history.sampling()) return "busy";
      pairing_ = true;
      submitted_ = false;
      started_ = now;
      pair_state_ = "pairing";
      clear_pin();
      pair();
    } else if (op == "stop_pair") {
      if (!pairing_ || submitted_) return "rejected";
      stop_("pair_cancelled");
    } else if (op == "pin") {
      if (!pairing_ || !waiting_ || submitted_ || arg.size() != 6) return "no_pin";
      int n = 0;
      for (char c : arg) {
        if (c < '0' || c > '9') return "no_pin";
        n = n * 10 + c - '0';
      }
      pin_ = n;
      waiting_ = false;
      submitted_ = true;
      pair_state_ = "verifying";
    } else if (op != "status" && op != "status_v2" && op != "status_v3" && op != "status_v4")
      return "rejected";
    auto reply = job.ticket + "|" + job.status + "|" + (waiting_ ? "pin" : pair_state_);
    if (op == "status_v2" || op == "status_v3" || op == "status_v4") {
      reply += can_pair ? "|1" : "|0";
      reply += allow_settings ? "|profiles" : allow_screens ? "|screens" : "|none";
    }
    return reply;
  }

 private:
  void stop_(const char* reason) {
    pairing_ = false;
    clear_pin();
    pair_state_ = reason;
    if (abort_pair) abort_pair();
  }
  std::string access_, pair_state_ = "idle";
  uint32_t firmware_ = 0;
  const char* installation_ = "unknown";
  std::string inspection_address_;
  bool learning_ = false;
  int pin_ = -1;
  bool waiting_ = false, pairing_ = false, submitted_ = false;
  uint32_t started_ = 0;
};
}  // namespace esphome::withings_manager
