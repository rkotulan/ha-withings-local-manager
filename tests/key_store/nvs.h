// In-memory NVS test double. Used only by the host KeyStore test.
#pragma once
#include <cstdint>
#include <cstring>
#include <map>
#include <vector>

using nvs_handle_t = int;
constexpr int NVS_READONLY = 0, NVS_READWRITE = 1, ESP_OK = 0, ESP_ERR_NVS_NOT_FOUND = 1;
inline std::map<std::string,std::vector<uint8_t>> flash;
inline bool fail_write = false;
inline int nvs_open(const char* ns, int mode, nvs_handle_t* h) {
  if (std::strcmp(ns, "wlm_keys")) return -1;
  *h = mode;
  return ESP_OK;
}
inline void nvs_close(nvs_handle_t) {}
inline int nvs_get_blob(nvs_handle_t, const char* key, void* data, size_t* size) {
  const auto it = flash.find(key);
  if (it == flash.end()) return ESP_ERR_NVS_NOT_FOUND;
  if (it->second.size() > *size) return -1;
  *size = it->second.size();
  std::memcpy(data, it->second.data(), *size);
  return ESP_OK;
}
inline int nvs_set_blob(nvs_handle_t h, const char* key, const uint8_t* data, size_t size) {
  if (h != NVS_READWRITE || fail_write) return -1;
  flash[key].assign(data, data + size);
  return ESP_OK;
}
inline int nvs_commit(nvs_handle_t) { return ESP_OK; }
