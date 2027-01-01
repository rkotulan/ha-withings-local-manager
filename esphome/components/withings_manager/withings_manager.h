// SPDX-License-Identifier: MIT
#pragma once
#include "esphome/core/component.h"
#include "esphome/core/hal.h"
#include "control.h"
#include "history_store.h"
#include "roster_check.h"

namespace esphome::withings_manager {
class ScaleControl : public Control {
 public:
  HistoryStore history_store;
  HistoryStore member_store{"members"};
  bool persist_history = false;
  void enable_persistence() { persist_history = true; }
};

class Manager : public Component, public ScaleControl {
 public:
  void setup() override {
    job.check_profiles = check_roster;
    this->set_interval(1000, [this]() { tick(millis()); });
  }
  std::string call(const std::string& access, const std::string& op, const std::string& id,
                   const std::string& arg) {
    return dispatch(millis(), access, op, id, arg);
  }
};
}  // namespace esphome::withings_manager
