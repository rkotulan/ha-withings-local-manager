// SPDX-License-Identifier: MIT
#pragma once
#include "protocol.h"
#include "../withings_manager/transaction.h"

namespace esphome::body_smart {
// A single in-flight request. The transport must serialize writes, including
// the final fragment of a group, before dispatching its response.
class Session {
 public:
  enum class Step { PROBE, PROOF, PROVISION, REASON, COUNT, READ, WRITE, SYNC, SETUP, LEAVE, FINISHED };
  Step step = Step::PROBE;
  Batch batch;
  Identity device;
  bool authenticated = false;
  uint16_t stored_count = 0;
  bool paired = false;
  Buffer outgoing;
  Buffer expected;
  bool pairing = false;
  bool provisioning = false;
  std::string provision_key;
  bool inspecting = false;
  const char* inspection_result = nullptr;
  std::string address;
  const char* failure = nullptr;
  bool repeated = false;
  bool reading() const { return authenticated && !pairing && (step == Step::COUNT || step == Step::READ); }
  bool fail(const char* reason) {
    failure = reason;
    return false;
  }
  const char* timeout_reason() const {
    if (step == Step::COUNT) return "status timeout";
    if (step == Step::READ) return batch.started ? "list terminator timeout" : "list timeout";
    return "response timeout";
  }

  void begin(const std::string& peer, bool pairing_requested, bool inspect_only = false,
             bool provision = false, const std::string& key = "") {
    *this = Session{};
    pairing = pairing_requested;
    provisioning = provision;
    provision_key = key;
    inspecting = inspect_only;
    address = peer;
    Buffer data;
    field(data, 298, {1, 1, 0, 0, 0, 1});
    field(data, 2344, {0, 34});
    outgoing = message(257, data);
  }
  void send_setting(const withings_manager::Transaction& job) {
    step = Step::WRITE;
    const auto& packet = job.packet();
    outgoing = message(packet.cmd, packet.body);
  }
  void advance(withings_manager::Transaction& job) {
    if (step == Step::WRITE && job.advance_chunk()) send_setting(job);
  }
  static bool ok(const Buffer& data) { return data.empty() || data == Buffer{1, 0, 0, 0}; }
  void finish_sync() {
    step = Step::SYNC;
    outgoing = message(277);
  }
  void read(uint8_t action) {
    Buffer b;
    field(b, 276, {action, 0});
    step = action ? Step::READ : Step::COUNT;
    outgoing = message(271, b);
  }

  bool command_error(const Buffer& data) {
    if (data.size() != 10 || word(data.data()) != 272 || word(data.data() + 2) != 6)
      return fail("invalid command error");
    if (!reading() || word(data.data() + 4) != 271) return fail("command error");
    switch (number(data.data() + 6)) {
      case uint32_t(-2):
        return fail(batch.started ? "busy during list" : "scale busy");
      case uint32_t(-3):
        return fail("read unsupported");
      case uint32_t(-8):
      case uint32_t(-9):
        return fail("read arguments rejected");
      default:
        return fail("read error");
    }
  }

  template <typename Proof, typename Publish>
  bool receive(uint16_t cmd, const Buffer& data, withings_manager::Transaction& job, uint32_t now,
               Proof proof, Publish publish) {
    if (failure || !outgoing.empty()) return false;
    if (inspecting) {
      if (!pairing || step != Step::PROBE) return fail("unexpected inspection frame");
      if (cmd == 257 && device.parse(data, address, true)) {
        inspection_result = device.firmware != ScaleModel::tested_firmware ? "unsupported_fw" :
                            device.installed ? "installed" :
                            device.uninstalled ? "factory" : "unknown_state";
      } else {
        inspection_result = cmd == 296 ? "association_required" : "unknown_state";
      }
      step = Step::FINISHED;
      return true;
    }
    if (cmd == 256) {
      if (step == Step::WRITE) job.refused();
      return command_error(data);
    }
    if (cmd == (277 | 0x4000) && authenticated && ok(data) && step != Step::WRITE) {
      outgoing = message(277);
      return true;
    }
    switch (step) {
      case Step::PROBE:
        if (provisioning) {
          // Factory/unactivated unit in its open setup window: write the
          // already-stored key with WPP_CMD_ACCOUNT_SECRET_SET (308). No 296
          // proof is exchanged inside the window. Never on an installed scale.
          if (cmd != 257 || !device.parse(data, address) ||
              device.firmware != ScaleModel::tested_firmware || !device.uninstalled ||
              provision_key.size() != 32)
            return false;
          Buffer value;
          value.push_back(32);
          value.insert(value.end(), provision_key.begin(), provision_key.end());
          Buffer body;
          field(body, 310, value);
          outgoing = message(308, body);
          step = Step::PROVISION;
          return true;
        }
        if (cmd == 296 && !pairing) {
          if (data.size() != 39 || word(data.data()) != 290 || word(data.data() + 2) != 35 || data[4] != 17 ||
              data[22] != 16 || !same_address(data.data() + 5, address))
            return false;
          Buffer answer;
          if (!proof(data.data() + 5, data.data() + 23, answer, expected) || expected.size() != 20)
            return false;
          outgoing = message(296, answer);
          step = Step::PROOF;
          return true;
        }
        if (!pairing || cmd != 257 || !device.parse(data, address) || device.firmware != ScaleModel::tested_firmware ||
            !device.installed)
          return false;
        step = Step::REASON;
        outgoing = message(273);
        return true;
      case Step::PROOF: {
        if (cmd != 257 || !device.parse(data, address)) return false;
        bool verified = false;
        if (!fields(data,
                    [&](uint16_t tag, const uint8_t* p, size_t n) {
                      if (tag != 291) return true;
                      if (verified || n != 21 || p[0] != 20) return false;
                      unsigned diff = 0;
                      for (size_t i = 0; i < 20; i++) diff |= unsigned(expected[i] ^ p[i + 1]);
                      verified = diff == 0;
                      return verified;
                    }) ||
            !verified)
          return false;
        authenticated = true;
        step = Step::REASON;
        outgoing = message(273);
        return true;
      }
      case Step::PROVISION:
        // Best-guess completion pending factory hardware (protocol.md open
        // questions): treat the 308 acknowledgement like pairing and drive the
        // same setup completion (275) and leave (272).
        if (cmd != 308 || !ok(data)) return false;
        step = Step::SETUP;
        outgoing = message(275);
        return true;
      case Step::REASON: {
        bool found = false;
        uint16_t reason = 0;
        if (cmd != 273 ||
            !fields(data,
                    [&](uint16_t tag, const uint8_t* p, size_t n) {
                      if (tag != 280) return tag != 256 && tag != 272;
                      if (found || n != 2) return false;
                      found = true;
                      reason = word(p);
                      return true;
                    }) ||
            !found)
          return fail("invalid connection reason");
        if (pairing && reason == 1 && device.installed && device.firmware == ScaleModel::tested_firmware) {
          step = Step::SETUP;
          outgoing = message(275);
          return true;
        }
        if (reason != 2 || !authenticated) return false;
        read(0);
        return true;
      }
      case Step::COUNT: {
        // A status response can include a separate action result. Check the
        // individual fields instead of assuming a fixed notification length.
        bool have_status = false, have_action = false;
        uint16_t count = 0;
        if (cmd != 271) return fail("unexpected status command");
        if (!fields(data,
                    [&](uint16_t tag, const uint8_t* p, size_t n) {
                      if (tag == 276) {
                        if (have_action || n != 2 || p[0] != 0 || p[1] != 0) return false;
                        have_action = true;
                      } else if (tag == 277) {
                        if (have_status || n < 7) return false;
                        have_status = true;
                        count = word(p);
                      } else if (tag == 256 || tag == 272 || tag == 278 || tag == 279) {
                        return false;
                      }
                      return true;
                    }) ||
            !have_status || count > 256)
          return fail("invalid storage status");
        stored_count = count;
        if (count)
          read(1);
        else
          finish_sync();
        return true;
      }
      case Step::READ:
        if (cmd != 271) return fail("unexpected list command");
        if (!batch.accept(data)) return fail("invalid measurement list");
        if (batch.done) {
          // A valid terminator separates the two requests. Never replay a
          // timed-out request while its response could still be arriving.
          if (batch.groups < stored_count) {
            if (!reading() || repeated) return fail("incomplete measurement list");
            repeated = true;
            batch = Batch{};
            read(1);
            return true;
          }
          const bool matched = publish(batch);
          if (failure) return false;
          if (job.start(now, authenticated && device.installed && device.firmware == ScaleModel::tested_firmware, matched))
            send_setting(job);
          else
            finish_sync();
        }
        return true;
      case Step::WRITE:
        if (!job.acknowledge(cmd, data)) return false;
        if (job.sending())
          send_setting(job);
        else
          finish_sync();
        return true;
      case Step::SETUP:
        if (cmd != 275 || !ok(data)) return false;
        paired = true;
        step = Step::LEAVE;
        outgoing = message(272);
        return true;
      case Step::SYNC:
        if (cmd != 277 || !ok(data)) return false;
        step = Step::LEAVE;
        outgoing = message(272);
        return true;
      case Step::LEAVE:
        if (cmd != 272 || !ok(data)) return false;
        step = Step::FINISHED;
        return true;
      default:
        return false;
    }
  }
};
}  // namespace esphome::body_smart
