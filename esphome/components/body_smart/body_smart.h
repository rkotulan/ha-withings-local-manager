// SPDX-License-Identifier: MIT
#pragma once
#include "session.h"
#include "retry.h"
#include "esphome/components/ble_client/ble_client.h"
#include "esphome/components/sensor/sensor.h"
#include "esphome/components/text_sensor/text_sensor.h"
#include "esphome/components/withings_manager/withings_manager.h"

namespace esphome::body_smart {
class BodySmart : public Component, public ble_client::BLEClientNode, public esp32_ble_tracker::ESPBTDeviceListener {
 public:
  void configure(withings_manager::Manager* manager, const std::string& key, bool allow_pairing,
                 bool allow_screens, bool allow_settings, const std::string& identity) {
    manager_ = manager;
    manager_->allow_pairing = allow_pairing;
    manager_->allow_screens = allow_screens;
    manager_->allow_settings = allow_settings;
    expected_ = identity;
    key_ = key;
  }
#ifdef USE_WLM_KEY_STORE
  void enable_key_update(const std::string& wrapping) { wrapping_ = wrapping; }
#endif
  void enable_inspection() { inspect_only_ = true; }
  void add_user(uint32_t id, uint32_t skip) { users_.push_back({id, skip}); }
  void set_clock(size_t i, text_sensor::TextSensor* s) { users_[i].clock = s; }
  void set_metric(size_t i, size_t k, sensor::Sensor* s) { users_[i].metrics[k] = s; }
  void set_status(text_sensor::TextSensor* s) { status_ = s; }
  void setup() override;
  void loop() override;
  bool parse_device(const esp32_ble_tracker::ESPBTDevice& device) override;
  void gap_event_handler(esp_gap_ble_cb_event_t event, esp_ble_gap_cb_param_t* p) override;
  void gattc_event_handler(esp_gattc_cb_event_t event, esp_gatt_if_t iface,
                           esp_ble_gattc_cb_param_t* p) override;

 protected:
  virtual void on_frame_(uint16_t, const Buffer&, bool) {}
  virtual void on_sighting_(int) {}
  virtual bool ready_() const { return true; }
  virtual void restore_();
  uint64_t configured_address_ = 0;
  std::string expected_, configured_mac_;
  bool inspect_only_ = false;
  uint32_t last_sighting_ = 0;
  bool seen_ = false, paused_ = false;
  struct User {
    uint32_t id, skip;
    uint32_t last = 0;
    text_sensor::TextSensor* clock = nullptr;
    std::array<sensor::Sensor*, METRICS.size()> metrics{};
  };
  std::vector<User> users_;
  text_sensor::TextSensor* status_ = nullptr;
  withings_manager::Manager* manager_ = nullptr;
  std::string key_, identity_;
#ifdef USE_WLM_KEY_STORE
  std::string wrapping_;
  const char* key_source_ = "missing";
#endif
  bool writing_ = false;
  Session session_;
  Retry retry_;
  Stream stream_;
  ConnectionDelay connection_delay_;
  uint32_t started_ = 0, pair_time_ = 0;
  bool open_ = false, secure_ = false, subscribed_ = false, started_protocol_ = false, request_ = false,
       pin_wait_ = false;
  uint16_t handle_ = 0, descriptor_ = 0;
  size_t chunk_ = 20, sent_ = 0;
  Buffer tx_, early_;
  virtual bool publish_(const Batch& batch);
  bool proof_(const uint8_t* mac, const uint8_t* nonce, Buffer& reply, Buffer& expected);
  virtual void state_(const char* state);
  void close_(const char* state, bool disconnect = true);
  void pump_();
  bool input_(const uint8_t* p, size_t n);
};
}  // namespace esphome::body_smart
