// SPDX-License-Identifier: MIT
#pragma once
#include <array>
#include <string>
#include <mbedtls/gcm.h>
#include <mbedtls/platform_util.h>
#include <nvs.h>

namespace esphome::body_smart {
// One atomic NVS blob per configured Bluetooth address. The record is already
// sealed by HA. No API command reads it back, even in encrypted form.
class KeyStore {
  using Record = std::array<uint8_t, 60>;
  std::string slot_{"k"}, aad_;
  const std::string& wrapping_;

  template<size_t N> static bool decode_(const std::string& text, std::array<uint8_t, N>& out) {
    if (text.size() != 2 * N) return false;
    for (size_t i = 0; i < text.size(); ++i) {
      const auto c = text[i];
      if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
      const int digit = c <= '9' ? c - '0' : c - 'a' + 10;
      out[i/2] = i % 2 ? out[i/2] | digit : digit << 4;
    }
    return true;
  }
  bool open_(const Record& data, std::string& out) const {
    std::array<uint8_t, 32> kek{}, plain{};
    mbedtls_gcm_context ctx;
    mbedtls_gcm_init(&ctx);
    bool ok = decode_(wrapping_, kek) &&
        mbedtls_gcm_setkey(&ctx, MBEDTLS_CIPHER_ID_AES, kek.data(), 256) == 0 &&
        mbedtls_gcm_auth_decrypt(&ctx, 32, data.data(), 12,
            reinterpret_cast<const uint8_t*>(aad_.data()), aad_.size(),
            data.data()+44, 16, data.data()+12, plain.data()) == 0;
    for (auto c : plain) if (c < 33 || c > 126) ok = false;
    if (ok) out.assign(reinterpret_cast<const char*>(plain.data()), plain.size());
    mbedtls_gcm_free(&ctx);
    mbedtls_platform_zeroize(kek.data(), kek.size());
    mbedtls_platform_zeroize(plain.data(), plain.size());
    return ok;
  }
  static int read_(nvs_handle_t handle, const char* slot, Record& data) {
    size_t size = data.size();
    auto rc = nvs_get_blob(handle, slot, data.data(), &size);
    if (rc == ESP_ERR_NVS_NOT_FOUND) return 0;
    return rc == ESP_OK && size == data.size() ? 1 : -1;
  }

 public:
  KeyStore(const std::string& address, const std::string& identity, const std::string& wrapping)
      : aad_("wlm/v1|" + address + "|" + identity), wrapping_(wrapping) {
    for (char c : address) if (c != ':') slot_ += c;
  }
  const char* load(std::string& active) const {
    const char* fallback = active.empty() ? "missing" : "firmware";
    nvs_handle_t handle;
    auto rc = nvs_open("wlm_keys", NVS_READONLY, &handle);
    if (rc == ESP_ERR_NVS_NOT_FOUND) return fallback;
    if (rc != ESP_OK) return "storage_error";
    Record data{};
    int result = read_(handle, slot_.c_str(), data);
    nvs_close(handle);
    if (result == 0) return fallback;
    return result == 1 && open_(data, active) ? "stored" : "storage_error";
  }
  const char* save(const std::string& payload, std::string& active) const {
    Record data{}, check{};
    std::string next;
    if (!decode_(payload, data) || !open_(data, next)) return "rejected";
    nvs_handle_t handle;
    bool ok = nvs_open("wlm_keys", NVS_READWRITE, &handle) == ESP_OK;
    if (ok) {
      ok = nvs_set_blob(handle, slot_.c_str(), data.data(), data.size()) == ESP_OK &&
           nvs_commit(handle) == ESP_OK && read_(handle, slot_.c_str(), check) == 1 &&
           check == data;
      nvs_close(handle);
    }
    if (ok) active.assign(next);
    mbedtls_platform_zeroize(next.data(), next.size());
    return ok ? "stored" : "storage_error";
  }
};
}  // namespace esphome::body_smart
