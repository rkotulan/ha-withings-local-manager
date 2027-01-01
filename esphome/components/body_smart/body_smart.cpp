// SPDX-License-Identifier: MIT
#include "body_smart.h"
#ifdef USE_WLM_KEY_STORE
#include "key_store.h"
#endif
#include "transport.h"
#include "target.h"
#include "esphome/core/log.h"
#include <ctime>
#include <esp_random.h>
#include <mbedtls/sha1.h>

namespace esphome::body_smart {
void BodySmart::state_(const char* state) {
  if (status_) status_->publish_state(state);
  if (on_status) on_status(state);
}
bool BodySmart::pause_for(uint32_t duration_ms) {
  if (open_ || request_ || manager_->awaiting_target || manager_->job.busy() ||
      parent()->state() != esp32_ble_tracker::ClientState::IDLE) return false;
  pause_started_ = millis();
  pause_duration_ = duration_ms;
  paused_ = duration_ms != 0;
  parent()->set_auto_connect(false);
  state_(paused_ ? "paused" : "idle");
  return true;
}
void BodySmart::restore_() {
  if (manager_->persist_history) {
    manager_->history.load_members(manager_->member_store);
    manager_->history.restore(manager_->history_store, users_);
  }
}

static int bond_state(const uint8_t* addr);

void BodySmart::load_key_() {
#ifdef USE_WLM_KEY_STORE
  if (!inspect_only_ && !wrapping_.empty()) {
    key_source_ = KeyStore(configured_mac_, expected_, wrapping_).load(key_);
    manager_->key_status = [this]() { return std::string(key_source_); };
    manager_->save_key = [this](const std::string& mac, const std::string& data) -> std::string {
      if (mac != configured_mac_) return "rejected";
      if (request_ || open_ || paused_ || parent()->state() != esp32_ble_tracker::ClientState::IDLE)
        return "busy";
      const auto result = KeyStore(configured_mac_, expected_, wrapping_).save(data, key_);
      if (std::strcmp(result, "stored") == 0) {
        key_source_ = result;
        state_("idle");
      }
      return result;
    };
  }
#endif
}

void BodySmart::setup() {
  parent()->set_auto_connect(false);
  setup_session_();
  if (!managed_address_ || !manager_->history_enabled) return;
  manager_->reset_second = [this]() {
    if (parent()->state() != esp32_ble_tracker::ClientState::IDLE ||
        request_ || open_ || second_->request_ || second_->open_) return false;
    parent()->set_auto_connect(false);
    parent()->set_address(configured_address_);
    radio_ = Radio{};
    second_.reset();
    second_control_.reset();
    setup_second_();
    return true;
  };
  setup_second_();
}

void BodySmart::setup_second_() {
  second_control_ = std::make_unique<withings_manager::ScaleControl>();
  manager_->attach_second(*second_control_);
  second_control_->job.check_profiles = withings_manager::check_roster;
  second_control_->allow_pairing = manager_->allow_pairing;
  second_control_->persist_history = manager_->persist_history;
  second_ = std::make_unique<BodySmart>();
  second_->primary_ = this;
  second_->manager_ = second_control_.get();
  second_->managed_address_ = true;
  second_->set_ble_client_parent(parent());
#ifdef USE_WLM_KEY_STORE
  second_->wrapping_ = wrapping_;
#endif
  second_->setup_session_();
}

void BodySmart::setup_session_() {
  if (managed_address_) {
    if (!primary_) parent()->set_address(0);
    manager_->awaiting_target = true;
    manager_->bind_target = [this](const std::string& mac, const std::string& identity) {
      if (configured_address_) return mac == configured_mac_ && identity == expected_;
      uint64_t ble = 0, internal = 0;
      if (!target_mac(mac, ble) || (!identity.empty() && !target_mac(identity, internal)) ||
          request_ || open_ || parent()->state() != esp32_ble_tracker::ClientState::IDLE) return false;
      if (primary_) {
        if (primary_->expected_.empty() || !internal || primary_->request_ ||
            mac == primary_->configured_mac_ || identity == primary_->expected_ ||
            mac == primary_->expected_ || identity == primary_->configured_mac_) return false;
        manager_->history_store.for_secondary(identity);
        manager_->member_store.for_secondary(identity);
      }
      configured_address_ = ble;
      configured_mac_ = mac;
      expected_ = identity;
      if (!primary_) parent()->set_address(ble);
      load_key_();
      restore_();
      state_(key_.empty() ? "key required" : "idle");
      return true;
    };
  } else {
    configured_address_ = parent()->get_address();
    configured_mac_ = parent()->address_str();
    if (inspect_only_) manager_->inspect_at(configured_mac_);
    load_key_();
    restore_();
  }
  manager_->bond_state = [this] {
    uint8_t peer[6];
    const uint64_t address = configured_address_;
    for (int i = 0; i < 6; ++i) peer[5-i] = uint8_t(address >> (8*i));
    return bond_state(peer);
  };
  manager_->device_info = [this] {
    std::string info = (manager_->awaiting_target ? "pending" : configured_mac_) + "|" + expected_ + "|";
    for (const auto& member : users_) {
      if (info.back() != '|') info += ',';
      info += std::to_string(member.id);
    }
    return info;
  };
  manager_->pair = [this] {
    auto* other = primary_ ? primary_ : second_.get();
    if ((other && (other->request_ || other->open_)) ||
        (!inspect_only_ && key_.empty()) || !ready_() || paused_ || open_ || parent()->state() != esp32_ble_tracker::ClientState::IDLE) {
      manager_->paired(false);
      return;
    }
    request_ = true;
    pair_time_ = millis();
    connection_delay_ = ConnectionDelay{};
    seen_ = false;
    parent()->set_auto_connect(false);
    state_("waiting for scale");
  };
  manager_->abort_pair = [this] {
    if (!request_) return;
    if (open_) {
      close_("pairing stopped");
    } else {
      request_ = false;
      state_("idle");
    }
  };
  // Own-key provisioning reuses the pairing radio path (setup advertisement,
  // per-ESP bond) but writes the already-stored key to a factory unit. The key
  // is minted and backed up in HA, then delivered through key_save, so it must
  // already be present here; the proxy never mints it.
  manager_->provision = [this] {
    auto* other = primary_ ? primary_ : second_.get();
    if (!provision_enabled_ || (other && (other->request_ || other->open_)) || key_.empty() ||
        !ready_() || paused_ || open_ || parent()->state() != esp32_ble_tracker::ClientState::IDLE) {
      manager_->paired(false);
      return;
    }
    provision_ = true;
    request_ = true;
    pair_time_ = millis();
    connection_delay_ = ConnectionDelay{};
    seen_ = false;
    parent()->set_auto_connect(false);
    state_("waiting for scale");
  };
  state_(manager_->awaiting_target ? "waiting for HA" :
         !inspect_only_ && key_.empty() ? "key required" : "idle");
}

static int bond_state(const uint8_t* addr) {
  int count = esp_ble_get_bond_device_num();
  if (count < 0 || count > 64) return -1;
  if (!count) return 0;
  std::vector<esp_ble_bond_dev_t> peers(count);
  if (esp_ble_get_bond_device_list(&count, peers.data()) != ESP_OK) return -1;
  for (int i = 0; i < count; ++i)
    if (!std::memcmp(peers[i].bd_addr, addr, 6)) return 1;
  return 0;
}

bool BodySmart::parse_device(const esp32_ble_tracker::ESPBTDevice& device) {
  const uint32_t now = millis();
  if (!inspect_only_ && manager_->discovery.listening(now)) {
    for (const auto& service : device.get_service_uuids()) {
      const auto raw = service.get_uuid();
      std::string identity;
      if (raw.len == 16 && candidate(raw.uuid.uuid128, false, true, "", identity))
        manager_->discovery.observe(now, device.address_uint64(), identity, device.get_rssi());
    }
  }
  if (manager_->awaiting_target || paused_) return false;
  // The tracker dispatches listeners before clients. Enable this client for
  // exactly one matching advertisement, including after a cancelled attempt.
  if (parent()->state() == esp32_ble_tracker::ClientState::IDLE)
    parent()->set_auto_connect(false);
  if (second_ && !second_->manager_->awaiting_target) {
    if (device.address_uint64() == second_->configured_address_)
      return !request_ && second_->try_device_(device, now);
    if (second_->request_ || device.address_uint64() != configured_address_) return false;
  }
  return try_device_(device, now);
}

bool BodySmart::try_device_(const esp32_ble_tracker::ESPBTDevice& device, uint32_t now) {
  if (!inspect_only_ && key_.empty()) return false;
  if (!request_ && (inspect_only_ || !manager_->accepts_readings())) return false;
  if (!ready_() || paused_ || open_ || !connection_delay_.ready(now, seen_, last_sighting_)) return false;
  for (const auto& service : device.get_service_uuids()) {
    const auto raw = service.get_uuid();
    if (raw.len != 16 || !candidate(raw.uuid.uuid128, request_,
            device.address_uint64()==configured_address_, expected_, identity_)) continue;
    if (!request_ && bond_state(device.address()) != 1) return false;
    auto& radio = primary_ ? primary_->radio_ : radio_;
    if (!radio.claim(primary_ ? 1 : 0, now,
                     parent()->state() != esp32_ble_tracker::ClientState::IDLE, request_))
      return false;
    if (!request_) {
      manager_->transfers.begin(now, device.get_rssi());
      if (connection_delay_.begin()) {
        manager_->transfers.retry();
        ESP_LOGI("body_smart", "Reconnecting after notification descriptor failure");
      }
    }
    last_sighting_ = now;
    seen_ = true;
    rssi_ = device.get_rssi();
    on_sighting_(rssi_);
    parent()->set_address(device.address_uint64());
    parent()->set_auto_connect(true);
    state_("connecting");
    return true;
  }
  return false;
}

void BodySmart::close_(const char* state, bool disconnect) {
  if (!open_) return;
  if (on_sync && !request_ && std::strcmp(state, "complete") == 0 && session_.batch.done)
    on_sync(session_.device.firmware, session_.stored_count, rssi_);
  manager_->transfers.finish(millis(), state);
  ESP_LOGD("body_smart", "%s, elapsed=%lu ms secure=%d subscribed=%d groups=%u/%u repeated=%d", state,
           static_cast<unsigned long>(millis() - started_), secure_, subscribed_,
           unsigned(session_.batch.groups), unsigned(session_.stored_count), session_.repeated);
  open_ = false;
  manager_->job.dropped();
  if (request_) {
    const auto* result = inspect_only_ && std::strcmp(state, "complete") == 0
                             ? session_.inspection_result : nullptr;
    manager_->paired(session_.paired, result);
    if (result) state = result;
  }
  connection_delay_.close(millis(), !request_ && !subscribed_ && std::strcmp(state, "notify error") == 0);
  request_ = false;
  provision_ = false;
  pin_wait_ = false;
  manager_->clear_pin();
  parent()->set_auto_connect(false);
  if (disconnect) parent()->disconnect();
  session_ = Session{};
  retry_ = Retry{};
  stream_.clear();
  early_.clear();
  tx_.clear();
  state_(state);
}

void BodySmart::loop() {
  uint32_t now = millis();
  if (second_) second_->loop();
  if (paused_ && now - pause_started_ >= pause_duration_) {
    paused_ = false;
    state_("idle");
  }
  connection_delay_.tick(now);
  if (!open_ && seen_ && now-last_sighting_ >= 34000 &&
      parent()->state()==esp32_ble_tracker::ClientState::IDLE) {
    manager_->transfers.finish(now, "connection lost");
    seen_ = false;
  }
  if (request_ && now - pair_time_ >= 89000) {
    if (open_)
      close_("pairing timeout");
    else {
      request_ = false;
      manager_->paired(false);
      state_("pairing timeout");
    }
  }
  if (!open_) return;
  if (now - started_ >= (request_ ? 70000u : 30000u)) {
    close_(!secure_       ? "security timeout"
           : !subscribed_ ? "subscription timeout"
           : writing_     ? "write callback timeout"
                          : session_.timeout_reason());
    return;
  }
  if (retry_.pending) pump_();
  if (pin_wait_ && manager_->pin() >= 0) {
    int value = manager_->pin();
    pin_wait_ = false;
    manager_->clear_pin();
    if (esp_ble_passkey_reply(parent()->get_remote_bda(), true, value) != ESP_OK) close_("passkey error");
  }
}

void BodySmart::gap_event_handler(esp_gap_ble_cb_event_t event, esp_ble_gap_cb_param_t* p) {
  if (second_ && radio_.active == 1) return second_->gap_event_handler(event, p);
  if (!open_) return;
  if (event == ESP_GAP_BLE_READ_RSSI_COMPLETE_EVT && p->read_rssi_cmpl.status == ESP_BT_STATUS_SUCCESS &&
      parent()->check_addr(p->read_rssi_cmpl.remote_addr))
    manager_->transfers.signal_dbm(p->read_rssi_cmpl.rssi);
  if (event == ESP_GAP_BLE_PASSKEY_REQ_EVT && parent()->check_addr(p->ble_security.ble_req.bd_addr)) {
    if (!request_ || !manager_->request_pin()) {
      close_("pairing required");
      return;
    }
    pin_wait_ = true;
    state_("waiting for PIN");
  }
  if (event == ESP_GAP_BLE_AUTH_CMPL_EVT && parent()->check_addr(p->ble_security.auth_cmpl.bd_addr)) {
    if (!p->ble_security.auth_cmpl.success) {
      close_("BLE authentication failed");
      return;
    }
    secure_ = true;
    manager_->transfers.progress("subscribe", 0, 0);
    if (!request_) esp_ble_gap_read_rssi(parent()->get_remote_bda());
    pump_();
  }
}

void BodySmart::gattc_event_handler(esp_gattc_cb_event_t event, esp_gatt_if_t iface, esp_ble_gattc_cb_param_t* p) {
  if (second_ && radio_.active == 1) return second_->gattc_event_handler(event, iface, p);
  using esp32_ble_tracker::ESPBTUUID;
  if (event == ESP_GATTC_OPEN_EVT) {
    parent()->set_auto_connect(false);
    if ((inspect_only_ && !request_) || (!inspect_only_ && key_.empty())) {
      parent()->disconnect();
      return;
    }
    if (!request_) manager_->transfers.begin(millis());
    if (p->open.status != ESP_GATT_OK && p->open.status != ESP_GATT_ALREADY_OPEN) {
      manager_->transfers.finish(millis(), "connection lost");
      return;
    }
    manager_->transfers.progress("security", 0, 0);
    started_ = millis();
    open_ = true;
    writing_ = false;
    secure_ = subscribed_ = started_protocol_ = pin_wait_ = false;
    handle_ = descriptor_ = 0;
    chunk_ = 20;
    sent_ = 0;
    state_("connecting");
    // Never initiate a new bond during an unattended weigh-in.
    if (!request_ && bond_state(parent()->get_remote_bda()) != 1) {
      close_("pairing required");
      return;
    }
    if (parent()->pair() != ESP_OK) close_("encryption error");
    return;
  }
  if (!open_) return;
  switch (event) {
    case ESP_GATTC_CFG_MTU_EVT:
      if (p->cfg_mtu.status == ESP_GATT_OK && p->cfg_mtu.mtu >= 23)
        chunk_ = std::min<size_t>(182, p->cfg_mtu.mtu - 3);
      break;
    case ESP_GATTC_SEARCH_CMPL_EVT: {
      if (p->search_cmpl.status != ESP_GATT_OK) {
        close_("discovery failed");
        return;
      }
      auto* channel =
          parent()->get_characteristic(ESPBTUUID::from_raw("00000020-5749-5448-0010-000000000000"),
                                       ESPBTUUID::from_raw("00000024-5749-5448-0010-000000000000"));
      auto* descriptor = channel ? parent()->get_config_descriptor(channel->handle) : nullptr;
      if (!descriptor) {
        close_("WBS13 service missing");
        return;
      }
      handle_ = channel->handle;
      descriptor_ = descriptor->handle;
      pump_();
      break;
    }
    case ESP_GATTC_REG_FOR_NOTIFY_EVT:
      if (p->reg_for_notify.handle != handle_) return;
      if (p->reg_for_notify.status != ESP_GATT_OK) {
        close_("subscribe failed");
        return;
      }
      node_state = esp32_ble_tracker::ClientState::ESTABLISHED;
      if (primary_) primary_->node_state = node_state;
      break;
    case ESP_GATTC_WRITE_DESCR_EVT:
      if (!descriptor_ || p->write.handle != descriptor_ || subscribed_) return;
      if (p->write.status != ESP_GATT_OK) {
        ESP_LOGW("body_smart", "Notification descriptor write failed (GATT status %u)",
                 unsigned(p->write.status));
        close_("notify error");
        return;
      }
      subscribed_ = true;
      pump_();
      break;
    case ESP_GATTC_WRITE_CHAR_EVT: {
      if (p->write.handle != handle_ || tx_.empty() || !writing_) return;
      writing_ = false;
      if (p->write.status != ESP_GATT_OK) {
        close_("write failed");
        return;
      }
      if (sent_ == tx_.size()) {
        tx_.clear();
        sent_ = 0;
        session_.advance(manager_->job);
        if (!early_.empty()) {
          Buffer held;
          held.swap(early_);
          if (!input_(held.data(), held.size())) {
            close_(session_.failure ? session_.failure : "invalid early response");
            return;
          }
        }
      }
      pump_();
      break;
    }
    case ESP_GATTC_NOTIFY_EVT:
      if (p->notify.handle != handle_ || !started_protocol_ || !subscribed_ || !secure_) return;
      if (retry_.pending || (!tx_.empty() && (!writing_ || sent_ != tx_.size()))) {
        close_("response before request");
        return;
      }
      if (!tx_.empty()) {
        // The final notification can race the GATT write completion event.
        if (early_.size() + p->notify.value_len > 4101) {
          close_("response too long");
          return;
        }
        early_.insert(early_.end(), p->notify.value, p->notify.value + p->notify.value_len);
      } else if (!input_(p->notify.value, p->notify.value_len)) {
        close_(session_.failure ? session_.failure : "invalid response");
        return;
      } else
        pump_();
      break;
    case ESP_GATTC_CLOSE_EVT:
    case ESP_GATTC_DISCONNECT_EVT:
      close_(session_.step == Session::Step::LEAVE ? "complete" : "disconnected", false);
      break;
    default:
      break;
  }
}

void BodySmart::pump_() {
  if (!open_ || !secure_ || !handle_ || writing_) return;
  const uint32_t now = millis();
  if (now - started_ >= (request_ ? 70000u : 30000u) || !retry_.ready(now)) return;
  if (!started_protocol_) {
    const auto result = parent()->register_for_notify(handle_);
    if (result == ESP_OK)
      started_protocol_ = true;
    else if (!request_ && result == ESP_FAIL && retry_.rejected(now)) {
      manager_->transfers.retry();
      state_("retrying subscription");
    } else
      close_("registration failed");
    return;
  }
  if (!subscribed_) return;
  if (session_.step == Session::Step::FINISHED) {
    close_("complete");
    return;
  }
  if (session_.address.empty()) {
    session_.begin(identity_.empty() ? parent()->address_str() : identity_, request_, inspect_only_,
                   provision_, provision_ ? key_ : std::string());
    manager_->transfers.progress("identify", 0, 0);
    state_("identifying scale");
  }
  if (tx_.empty()) {
    if (session_.outgoing.empty()) return;
    if (!permitted(session_, *manager_, request_)) {
      close_("blocked write");
      return;
    }
    tx_.swap(session_.outgoing);
  }
  size_t n = std::min(chunk_, tx_.size() - sent_);
  if (!n) {
    close_("empty transport fragment");
    return;
  }
  const auto result =
      esp_ble_gattc_write_char(parent()->get_gattc_if(), parent()->get_conn_id(), handle_, n,
                               tx_.data() + sent_, ESP_GATT_WRITE_TYPE_RSP, ESP_GATT_AUTH_REQ_NONE);
  if (result != ESP_OK) {
    // ESP-IDF 5.5.6 returns ESP_FAIL for congestion / queue rejection.
    // Never replay a submitted fragment or retry an asynchronous error.
    if (result == ESP_FAIL && sent_ == 0 && session_.reading() && word(tx_.data() + 1) == 271 &&
        retry_.rejected(now)) {
      manager_->transfers.retry();
      state_("retrying read submission");
      return;
    }
    close_("transport error");
    return;
  }
  sent_ += n;
  writing_ = true;
}

bool BodySmart::input_(const uint8_t* p, size_t n) {
  return stream_.feed(p, n, [this](uint16_t cmd, const Buffer& data) {
    const bool repeated = session_.repeated;
    const bool count = session_.step==Session::Step::COUNT;
    const bool accepted = session_.receive(
        cmd, data, manager_->job, millis(),
        [this](const uint8_t* mac, const uint8_t* nonce, Buffer& reply, Buffer& expected) {
          return proof_(mac, nonce, reply, expected);
        },
        [this](const Batch& batch) { return publish_(batch); });
    if (accepted) {
      if (cmd == 257 && session_.device.matched &&
          (session_.step == Session::Step::REASON || session_.step == Session::Step::PROVISION)) {
        const auto& device = session_.device;
        manager_->observed_scale(device.firmware, device.installed, device.uninstalled);
      }
      on_frame_(cmd, data, count);
      const auto step = session_.step;
      const char* phase = step == Session::Step::COUNT ? "count" :
                          step == Session::Step::READ ? "read" :
                          step == Session::Step::WRITE ? "settings" :
                          step == Session::Step::SYNC || step == Session::Step::LEAVE ||
                          step == Session::Step::FINISHED ? "sync" : "identify";
      manager_->transfers.progress(phase, session_.batch.groups, session_.stored_count);
    }
    if (accepted && !repeated && session_.repeated) {
      manager_->transfers.retry();
      retry_.defer(millis());
      state_("retrying measurement read");
    }
    return accepted;
  });
}

// Standard mutual proof for the configured, already-associated device.
// The existing association key never leaves the ESP32.
bool BodySmart::proof_(const uint8_t* mac, const uint8_t* nonce, Buffer& reply, Buffer& expected) {
  auto compute = [&](const uint8_t* challenge, uint8_t* out) {
    mbedtls_sha1_context context;
    mbedtls_sha1_init(&context);
    bool ok =
        mbedtls_sha1_starts(&context) == 0 && mbedtls_sha1_update(&context, challenge, 16) == 0 &&
        mbedtls_sha1_update(&context, mac, 17) == 0 &&
        mbedtls_sha1_update(&context, reinterpret_cast<const uint8_t*>(key_.data()), key_.size()) == 0 &&
        mbedtls_sha1_finish(&context, out) == 0;
    mbedtls_sha1_free(&context);
    return ok;
  };
  Buffer answer(21), ours(35);
  answer[0] = 20;
  ours[0] = 17;
  std::copy_n(mac, 17, ours.begin() + 1);
  ours[18] = 16;
  esp_fill_random(ours.data() + 19, 16);
  expected.resize(20);
  if (!compute(nonce, answer.data() + 1) || !compute(ours.data() + 19, expected.data())) return false;
  field(reply, 291, answer);
  field(reply, 290, ours);
  return true;
}

bool BodySmart::publish_(const Batch& batch) {
  if (manager_->history_enabled && !manager_->history.collect(batch, users_))
    return session_.fail("history queue full");
  bool matched = false, fresh = false;
  const auto utc_now = std::time(nullptr);
  const uint32_t now = millis();
  fresh = manager_->history.fresh_dynamic(batch, manager_->job, users_, utc_now, now);
  matched = fresh;
  const Reading* latest = nullptr;
  // HA-routed members do not have a static sensor array.
  if (on_latest && manager_->history.managed()) {
    for (const auto& row : batch.rows)
      if (row.user && row.has_weight() && manager_->history.active(row.user) &&
          row.time > latest_time_ && (!latest || row.time > latest->time) &&
          std::none_of(users_.begin(), users_.end(), [&](const auto& u) { return u.id == row.user; }))
        latest = &row;
  }
  for (auto& user : users_) {
    if (!manager_->history.active(user.id)) continue;
    const auto* reading = batch.latest(user.id, user.skip);
    if (!reading || reading->time < user.published.time) {
      for (const auto& row : batch.rows)
        if (row.user == user.id && row.time == user.published.time) reading = &row;
    }
    if (!reading) continue;
    matched = true;
    if (!user.published.update(*reading, manager_->history.details(user.id),
        [&](size_t i, float value) {
          if (user.metrics[i]) user.metrics[i]->publish_state(value);
        })) continue;
    if (!latest || reading->time > latest->time) latest = reading;
    fresh |= manager_->job.fresh(reading->time, utc_now, now);
    if (user.clock) {
      std::time_t seconds = reading->time;
      std::tm utc{};
      char text[24];
      if (gmtime_r(&seconds, &utc) && std::strftime(text, sizeof(text), "%Y-%m-%dT%H:%M:%SZ", &utc))
        user.clock->publish_state(text);
    }
  }
  if (latest && on_latest && latest->time > latest_time_) {
    latest_time_ = latest->time;
    on_latest(*latest, manager_->history.details(latest->user));
  }
  state_(matched ? "measurements received" : "no known measurements");
  return fresh;
}
}  // namespace esphome::body_smart
