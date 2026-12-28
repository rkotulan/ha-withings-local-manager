// SPDX-License-Identifier: MIT
// Build with Mbed TLS 3.x, -Itests/key_store and mbedcrypto.
// Read a synthetic wrap key and two HA-generated test records from stdin.
#include "../../esphome/components/body_smart/key_store.h"
#include <cassert>
#include <iostream>

using esphome::body_smart::KeyStore;
int main() {
  std::string wrapping, first, second, active;
  std::cin >> wrapping >> first >> second;
  assert(wrapping.size() == 64 && first.size() == 120 && second.size() == 120);
  const std::string mac = "02:00:00:00:00:01";
  KeyStore store(mac, "", wrapping);
  assert(std::string(store.load(active)) == "missing");
  active.assign(32, 'F');
  assert(std::string(store.load(active)) == "firmware");
  assert(std::string(store.save(first, active)) == "stored");
  assert(active == std::string(32,'Z') && flash.size() == 1);
  auto original = flash;
  fail_write = true;
  assert(std::string(store.save(second, active)) == "storage_error");
  fail_write = false;
  assert(flash == original && active == std::string(32,'Z'));
  assert(std::string(store.save(second, active)) == "stored");
  assert(active == std::string(32,'T'));
  std::string after_boot;
  assert(std::string(KeyStore(mac,"",wrapping).load(after_boot)) == "stored");
  assert(after_boot == active);
  after_boot.clear();
  assert(std::string(KeyStore(mac,"02:00:00:00:00:02",wrapping).load(after_boot)) == "storage_error");
  assert(after_boot.empty());
  assert(std::string(KeyStore("02:00:00:00:00:02","",wrapping).load(after_boot)) == "missing");
  flash.begin()->second.resize(16);
  assert(std::string(store.load(after_boot)) == "storage_error" && after_boot.empty());
  std::cout << "PASS M23 storage, readback, failed write, replacement, reboot and identity binding\n";
}
