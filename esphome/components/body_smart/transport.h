// SPDX-License-Identifier: MIT
#pragma once
#include "session.h"
#include <cstring>
#include <cstdio>

namespace esphome::body_smart {
// ESP-IDF delivers 128-bit service UUIDs least significant byte first.
// The zero identity is only valid for an explicitly requested pairing.
inline bool candidate(const uint8_t* v, bool pairing, bool configured_peer,
                      const std::string& expected, std::string& identity) {
  static constexpr uint8_t prefix[] = {0x10,0x00,0x48,0x54,0x49,0x57,0x20,0x00,0x00,0x00};
  if (std::memcmp(v+6, prefix, sizeof(prefix))) return false;
  const bool setup = !(v[0]|v[1]|v[2]|v[3]|v[4]|v[5]);
  if (pairing != setup) return false;
  if (setup) {
    identity = expected;
    return configured_peer;
  }
  char address[18];
  std::snprintf(address, sizeof(address), "%02X:%02X:%02X:%02X:%02X:%02X",
                v[5], v[4], v[3], v[2], v[1], v[0]);
  if (expected.empty() ? !configured_peer : expected != address) return false;
  identity = address;
  return true;
}

// Last check before fragmenting a frame. A queued write must be the exact
// current packet and must still be permitted by the installed firmware.
template<class Control>
bool permitted(const Session& session, Control& manager, bool pairing) {
  const Buffer& b = session.outgoing;
  if (b.size() < 5 || b[0] != 1 || word(b.data()+3) != b.size()-5) return false;
  const auto cmd = word(b.data()+1);
  if (manager.inspection_only() || session.inspecting) {
    if (!manager.inspection_only() || !session.inspecting || !pairing || !session.pairing ||
        session.step != Session::Step::PROBE || cmd != 257) return false;
  }
  switch (cmd) {
    case 257: return b == Buffer{1,1,1,0,16,1,42,0,6,1,1,0,0,0,1,9,40,0,2,0,34};
    case 296: return b.size()==69 && word(b.data()+5)==291 && word(b.data()+7)==21 && b[9]==20 &&
                    word(b.data()+30)==290 && word(b.data()+32)==35 && b[34]==17 && b[52]==16;
    case 271: return !pairing && b.size()==11 && word(b.data()+5)==276 && word(b.data()+7)==2 && b[9]<=1 && b[10]==0;
    case 272: case 273: case 277: return b.size()==5;
    case 275: return manager.allow_pairing && session.step==Session::Step::SETUP &&
                     session.device.matched && session.device.firmware==ScaleModel::tested_firmware && b.size()==5 &&
                     ((pairing && session.pairing && session.device.installed) ||
                      (session.provisioning && session.device.uninstalled));
    // Own-key provisioning: write the stored key to a factory unit in its setup
    // window. Hard-gated to provisioning sessions, a factory scale and one exact
    // frame (field 310 = [32][key]); never on an installed scale.
    case 308: return session.provisioning && manager.allow_pairing &&
                     session.step==Session::Step::PROVISION && session.device.uninstalled &&
                     session.device.matched && session.device.firmware==ScaleModel::tested_firmware &&
                     b.size()==42 && word(b.data()+5)==310 && word(b.data()+7)==33 && b[9]==32;
    case 269: case 1292: {
      if (pairing || !session.authenticated || session.step!=Session::Step::WRITE ||
          !manager.job.sending()) return false;
      const auto& packet = manager.job.packet();
      return (manager.allow_settings || (manager.allow_screens && cmd==1292)) &&
             b==message(packet.cmd, packet.body);
    }
    default: return false;
  }
}
}  // namespace esphome::body_smart
