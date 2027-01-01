#include "../esphome/components/withings_manager/control.h"
#include <cassert>
#include <cstdio>
using namespace esphome::withings_manager;
int main() {
  const std::string ticket(32, 'a');
  const std::string screen = "01050c001a05160012000000420000000100000000000000000b0101000000";
  const std::string users = "01010d000601120002017b01010d000a01120002017d01000000";
  Control control;
  const std::string access(64, 'c');
  unsigned starts = 0, stops = 0;
  uint32_t now = 0xfffffff0;
  control.set_access(access);
  control.pair = [&]() { ++starts; };
  control.abort_pair = [&]() { ++stops; };
  auto call = [&](const std::string& op, const std::string& arg = "") {
    return control.dispatch(now, access, op, ticket, arg);
  };
  assert(control.dispatch(now, "bad", "pair", "", "") == "denied");
  {
    const std::string address = "02:00:00:00:00:01";
    Control lab;
    lab.set_access(access);
    lab.inspect_at(address);
    int probes = 0;
    lab.pair = [&] { ++probes; };
    lab.abort_pair = [] {};
    auto inspect = [&](const std::string& op, const std::string& arg = "") {
      return lab.dispatch(now, access, op, address, arg);
    };
    assert(control.dispatch(now, access, "inspect_start", address, "") == "rejected");
    for (auto op : {"info", "scale_status", "pair", "queue", "profiles", "screens", "history", "pin", "status_v4", "key_save", "key_status"})
      assert(inspect(op) == "rejected");
    assert(lab.dispatch(now, access, "inspect_start", "wrong", "") == "rejected");
    assert(lab.dispatch(now, "bad", "inspect_start", address, "") == "denied");
    assert(probes == 0 && inspect("inspect_start") == "|idle|pairing");
    assert(inspect("inspect_start") == "busy" && lab.request_pin());
    assert(inspect("inspect_status") == "|idle|pin");
    assert(inspect("inspect_pin", "001234") == "|idle|verifying");
    assert(lab.pin() == 1234);
    lab.paired(false, "factory");
    assert(lab.pin() < 0 && inspect("inspect_status") == "|idle|factory");
    assert(inspect("inspect_start") == "|idle|pairing");
    assert(inspect("inspect_stop") == "|idle|pair_cancelled");
    assert(inspect("inspect_start") == "|idle|pairing");
    lab.tick(now + 90000);
    assert(inspect("inspect_status") == "|idle|pair_failed" && probes == 3);
  }
  {
    const std::string mac = "02:00:00:00:00:01", blob(120, '1');
    assert(call("key_status") == "disabled");
    assert(control.dispatch(now, access, "key_save", mac, blob) == "rejected");
    unsigned saves = 0;
    control.key_status = []() { return "missing"; };
    control.save_key = [&](const std::string& id, const std::string& arg) {
      assert(id == mac && arg == blob);
      ++saves;
      return "stored";
    };
    assert(control.dispatch(now, "bad", "key_save", mac, blob) == "denied");
    assert(control.dispatch(now, access, "key_save", mac, "short") == "rejected");
    assert(control.dispatch(now, access, "key_save", mac, blob) == "stored");
    control.job.status = "profiles_queued";
    assert(control.dispatch(now, access, "key_save", mac, blob) == "busy");
    control.job.status = "idle";
    assert(saves == 1 && !starts);
    control.save_key = nullptr;
    control.key_status = nullptr;
  }
  assert(call("status_v2") == "|idle|idle|0|none");
  control.device_info=[](){return "02:00:00:00:00:01||123";};
  assert(control.dispatch(now,"bad","info","","")=="denied");
  assert(call("info")=="1|0.16.0|WBS13|0|02:00:00:00:00:01||123");
  assert(control.dispatch(now,"bad","scale_status","","")=="denied");
  assert(call("scale_status")=="rejected");
  control.bond_state=[]() { return -1; };
  assert(call("scale_status")=="1|unknown|0|unknown|idle");
  control.bond_state=[]() { return 0; };
  assert(call("scale_status")=="1|missing|0|unknown|idle");
  control.bond_state=[]() { return 1; };
  control.observed_scale(1311,true,false);
  assert(call("scale_status")=="1|saved|1311|installed|idle" && !starts);
  control.observed_scale(1311,false,true);
  assert(call("scale_status")=="1|saved|1311|factory|idle" && !starts);
  assert(call("history") == "rejected");
  assert(call("history_members", "000000010") == "rejected");
  control.enable_history();
  assert(control.dispatch(now, "bad", "history_members", "", "000000010") == "denied");
  assert(call("history_members","000000010") == "ok" && !starts);
  assert(control.dispatch(now, "bad", "diagnostics", "", "") == "denied");
  auto& stats = control.transfers;
  stats.begin(now, -80);
  stats.begin(now + 3);
  stats.progress("read", 4, 8);
  stats.retry();
  stats.finish(now + 27, "list timeout");
  stats.finish(now + 29, "disconnected");
  auto info = call("diagnostics");
  assert(info.find(R"("failed":1,"retries":1,"rssi":-80)") != std::string::npos);
  assert(info.find(R"("error":"timeout","error_phase":"read","groups":4,"expected":8,"ms":27)") != std::string::npos);
  stats.begin(now + 99, -70);
  stats.progress("sync", 8, 8);
  stats.finish(now + 999, "complete");
  info = call("diagnostics");
  assert(info.find(R"("phase":"complete","ok":1,"failed":1,"retries":1,"rssi":-70)") != std::string::npos);
  assert(info.find(access) == std::string::npos && info.find(ticket) == std::string::npos);
  std::puts("PASS M8 transfer diagnostics, wraparound, retry and double disconnect");
  assert(control.dispatch(now, "bad", "history", "", "") == "denied");
  assert(call("history") == "[]" && call("history_ack", "[]") == "stale");
  assert(call("queue", screen) == "rejected" && call("pair") == "rejected" && !starts);
  assert(!control.request_pin() && call("pin", "000012") == "no_pin");
  control.allow_pairing = true;
  control.allow_screens = true;
  assert(call("status_v2") == "|idle|idle|1|screens");
  assert(call("pair") == "|idle|pairing" && starts == 1);
  assert(call("pair") == "busy" && call("queue", screen) == "rejected");
  assert(control.request_pin() && call("status") == "|idle|pin");
  assert(call("pin", "1000a2") == "no_pin" && control.pin() < 0);
  assert(call("stop_pair") == "|idle|pair_cancelled" && stops == 1);
  assert(!control.request_pin() && call("pin", "123456") == "no_pin");
  assert(call("pair") == "|idle|pairing" && control.request_pin());
  now += 90000;
  assert(call("pin", "000000") == "no_pin" && stops == 2 && control.pin() < 0);
  assert(call("status") == "|idle|pair_failed");
  assert(call("pair") == "|idle|pairing" && control.request_pin());
  assert(call("pin", "001230") == "|idle|verifying" && control.pin() == 1230);
  assert(call("pin", "654321") == "no_pin" && control.pin() == 1230);
  assert(call("stop_pair") == "rejected");
  control.clear_pin();
  assert(!control.request_pin());
  control.paired(true);
  assert(call("status") == "|idle|paired" && control.pin() < 0);
  assert(call("queue", users + screen) == "rejected");
  assert(call("queue", screen) == ticket + "|queued|paired" && call("pair") == "busy");
  assert(call("cancel") == ticket + "|cancelled|paired");
  control.allow_settings = true;
  assert(control.dispatch(now, access, "queue", std::string(32, 'b'), users + screen) ==
         std::string(32, 'b') + "|queued|paired");
  assert(control.job.fresh(1700000010, 1700000020, now + 20000));
  assert(!control.job.fresh(1700000000, 1700000020, now + 20000));
  assert(!control.job.fresh(1700000010, 1700000009, now + 20000));
  assert(!control.job.fresh(0, 0, now + 20000));
  assert(!control.job.fresh(1700000010, 1700000020, now + 180000));
  assert(control.job.start(now + 20000, true, true));
  assert(control.job.advance_chunk() && control.job.acknowledge(269, {}));
  assert(control.job.acknowledge(1292, {}));
  assert(control.job.status == "ack");
  std::puts("PASS permissions, pairing, cancellation, single-use PIN, timeout and fresh measurements");
  {
    // Own-key provisioning verb: inert until the node is built for it, refused
    // on a known-installed scale, and advertised as a capability token.
    Control prov;
    prov.set_access(access);
    unsigned provisions = 0, aborts = 0;
    prov.abort_pair = [&] { ++aborts; };
    assert(prov.dispatch(now, access, "provision", "", "") == "rejected");  // capability off
    prov.enable_provisioning();
    assert(prov.dispatch(now, access, "provision", "", "") == "rejected");  // no lambda
    prov.provision = [&] { ++provisions; };
    assert(prov.dispatch(now, "bad", "provision", "", "") == "denied");
    prov.observed_scale(1311, true, false);
    assert(prov.dispatch(now, access, "provision", "", "") == "rejected" && provisions == 0);
    prov.observed_scale(1311, false, true);
    assert(prov.dispatch(now, access, "provision", "", "") == "|idle|pairing" && provisions == 1);
    assert(prov.dispatch(now, access, "provision", "", "") == "busy");
    assert(prov.dispatch(now, access, "stop_pair", "", "") == "|idle|pair_cancelled" && aborts == 1);
    prov.device_info = [] { return "02:00:00:00:00:01||101"; };
    assert(prov.dispatch(now, access, "info", "", "") == "1|0.16.0|WBS13|0|02:00:00:00:00:01||101|provision");
    std::puts("PASS own-key provisioning verb gating and capability token");
  }
  Control screens;
  screens.set_access(access);
  const std::string replacement(32, 'd');
  auto submit = [&](const std::string& id, const std::string& prior, const std::string& body) {
    return screens.dispatch(now, access, "screens", id, prior + "|" + body);
  };
  assert(submit(ticket, "", screen) == "rejected");
  screens.allow_settings = true;
  assert(submit(ticket, "", users + screen) == "rejected");
  screens.allow_settings = false;
  screens.allow_screens = true;
  assert(screens.dispatch(now, access, "status_v3", "", "") == "|idle|idle|0|screens");
  assert(submit(ticket, "", screen) == ticket + "|queued|idle");
  now += 3600000;
  screens.tick(now);
  auto& job = screens.job;
  assert(!job.start(now, true, false) && job.waiting());
  assert(job.fresh(1700003500, 1700003600, now));
  assert(!job.fresh(1700000000, 1700003600, now));
  assert(submit(replacement, "", screen) == "rejected");
  assert(submit(replacement, ticket, users + screen) == "rejected");
  assert(job.ticket == ticket && job.start(now, true, true));
  assert(submit(replacement, ticket, screen) == "rejected");
  job.dropped();
  assert(job.status == "retry" && !job.fresh(1700003500, 1700003601, now + 1000));
  assert(submit(replacement, ticket, screen) == replacement + "|queued|idle");
  job.cancel(ticket);
  assert(job.start(now, true, true));
  job.dropped();
  now += 86400000;
  assert(job.fresh(1700090000, 1700090001, now) && job.start(now, true, true));
  assert(job.acknowledge(1292, {1, 0, 0, 0}));
  job.dropped();
  assert(job.status == "ack" && !job.start(now, true, true));
  assert(submit(ticket, replacement, screen) == ticket + "|queued|idle");
  assert(job.start(now, true, true));
  job.refused();
  job.dropped();
  assert(job.status == "refused" && !job.busy());
  assert(submit(replacement, ticket, screen) == replacement + "|queued|idle");
  assert(job.start(now, true, true));
  job.dropped();
  job.cancel(replacement);
  assert(job.status == "stopped" && !job.busy());
  std::puts("PASS screen queue, long wait, replacement, dropped ACK, explicit refusal and stop");
  Control profiles;
  profiles.set_access(access);
  const auto roster = users + screen;
  auto submit_profiles = [&]() {
    return profiles.dispatch(now, access, "profiles", ticket, "|" + roster);
  };
  profiles.allow_screens = true;
  assert(submit_profiles() == "rejected");
  profiles.allow_settings = true;
  assert(submit_profiles() == "rejected");  // Never run without a roster validator.
  profiles.job.check_profiles = [](const std::string& raw, const MemberIds& ids, size_t count) {
    return raw == "{}" && ids[0] == 1 && count == 1;
  };
  assert(profiles.dispatch(now, access, "status_v4", "", "") == "|idle|idle|0|profiles");
  assert(profiles.dispatch(now, access, "profiles", ticket, "|" + screen) == "rejected");
  assert(profiles.dispatch(now, access, "profiles", ticket, replacement + "|" + roster) == "rejected");
  assert(submit_profiles() == ticket + "|profiles_queued|idle");
  assert(profiles.dispatch(now, access, "screens", replacement, ticket + "|" + screen) == "rejected");
  now += 3600000;
  profiles.tick(now);
  assert(profiles.job.fresh(1700003500, 1700003600, now));
  assert(!profiles.job.start(now, true, false) && profiles.job.waiting());
  Transaction cancelled = profiles.job;
  cancelled.cancel(ticket);
  assert(cancelled.status == "cancelled");
  assert(profiles.job.start(now, true, true));
  Transaction lost = profiles.job;
  lost.dropped();
  assert(lost.status == "uncertain" && !lost.busy());
  assert(profiles.job.advance_chunk() && profiles.job.acknowledge(269, {}));
  assert(profiles.job.status == "profiles_received" && profiles.job.packet().cmd == 1292);
  profiles.job.dropped();
  assert(profiles.job.status == "screens_retry");
  Transaction stopped = profiles.job;
  stopped.cancel(ticket);
  assert(stopped.status == "partial" && !stopped.busy());
  assert(profiles.job.start(now + 60000, true, true) && profiles.job.packet().cmd == 1292);
  assert(profiles.job.acknowledge(1292, {}) && profiles.job.status == "ack");
  std::puts("PASS M6 guarded roster, two stages, cancel and screen-only retry");
  Transaction t;
  assert(!t.queue(std::string(32, '|'), screen, 0));
  auto zero = screen;
  zero.replace(26, 8, "00000000");
  assert(!t.queue(ticket, zero, 0));
  auto heart = screen;
  heart.replace(18, 8, "00000076");
  heart.replace(50, 2, "03");
  assert(!t.queue(ticket, heart, 0));
  auto duplicate = screen.substr(0, screen.size() - 8);
  duplicate.replace(6, 4, "0016");
  assert(!t.queue(ticket, duplicate + screen, 0));
  assert(!t.queue(ticket, users, 1));
  assert(!t.queue(ticket, screen + screen, 1));
  assert(!t.queue(ticket, "0101130000" + screen, 1));
  for (size_t i = 0; i < screen.size(); i++) assert(!t.queue(ticket, screen.substr(0, i), 0));
  assert(t.queue(ticket, screen, 0xfffffff0u));
  t.tick(180001);
  assert(t.status == "expired" && !t.start(180002, true, true));
  assert(!t.queue(ticket, screen, 0));
  for (int variant = 0; variant < 7; ++variant) {
    Transaction q;
    assert(q.queue(ticket, users + screen, 1));
    assert(!q.queue(std::string(32, 'b'), screen, 1));
    if (variant == 0) {
      q.cancel(ticket);
      assert(!q.busy());
      continue;
    }
    if (variant == 1) {
      assert(!q.start(2, false, true));
      continue;
    }
    if (variant == 2) {
      assert(!q.start(2, true, false));
      continue;
    }
    assert(q.start(2, true, true));
    assert(q.packet().cmd == 269 && q.more_chunks());
    if (variant == 3) {
      assert(!q.acknowledge(269, {}));
      assert(q.status == "uncertain");
      continue;
    }
    assert(q.advance_chunk() && !q.more_chunks());
    assert(q.acknowledge(269, {}));
    assert(q.sending() && q.packet().cmd == 1292);
    if (variant == 4) {
      q.dropped();
      assert(q.status == "uncertain");
      continue;
    }
    if (variant == 5) {
      assert(!q.acknowledge(256, {}));
      assert(q.status == "uncertain");
      continue;
    }
    assert(q.acknowledge(1292, {}));
    assert(q.status == "ack" && !q.busy());
  }
  std::puts(
      "PASS transaction shape, expiry, cancellation, binding, two ACKs, partial failure and disconnect");
}
