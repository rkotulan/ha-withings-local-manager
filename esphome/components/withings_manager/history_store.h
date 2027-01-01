// SPDX-License-Identifier: MIT
#pragma once
#include "history.h"
#include <nvs.h>

namespace esphome::withings_manager {
// ESP-IDF NVS is initialized by ESPHome. No partition changes, erase or
// reinitialization on errors. Only the pending and members keys are touched.
class HistoryStore final : public History::Storage {
  const char* key_;
  std::string ns_{"wlm_history"};
 public:
  void for_secondary(const std::string& identity) {
    ns_ = "s";
    for (char c : identity) if (c != ':') ns_ += c;
  }
  explicit HistoryStore(const char* key = "pending") : key_(key) {}
  bool read(History::Bytes& data) override {
    nvs_handle_t handle;
    if (nvs_open(ns_.c_str(), NVS_READWRITE, &handle) != ESP_OK) return false;
    size_t size = 0;
    auto rc = nvs_get_blob(handle, key_, nullptr, &size);
    if (rc == ESP_OK && size && size <= History::MAX_BYTES) {
      data.resize(size);
      rc = nvs_get_blob(handle, key_, data.data(), &size);
    } else if (rc == ESP_OK) {
      rc = ESP_FAIL;
    } else if (rc == ESP_ERR_NVS_NOT_FOUND) {
      rc = ESP_OK;
    }
    nvs_close(handle);
    return rc == ESP_OK;
  }
  bool write(const History::Bytes& data) override {
    nvs_handle_t handle;
    if (nvs_open(ns_.c_str(), NVS_READWRITE, &handle) != ESP_OK) return false;
    auto rc = data.empty() ? nvs_erase_key(handle, key_)
                           : nvs_set_blob(handle, key_, data.data(), data.size());
    if (rc == ESP_ERR_NVS_NOT_FOUND && data.empty()) rc = ESP_OK;
    if (rc == ESP_OK) rc = nvs_commit(handle);
    nvs_close(handle);
    return rc == ESP_OK;
  }
};
}  // namespace esphome::withings_manager
