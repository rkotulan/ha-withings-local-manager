// SPDX-License-Identifier: MIT
#include "../esphome/components/body_smart/session.h"
#include "../esphome/components/body_smart/retry.h"
#include "../esphome/components/body_smart/transport.h"
#include "../esphome/components/withings_manager/control.h"
#include "../esphome/components/body_smart/target.h"
#include "../esphome/components/body_smart/radio.h"
#include "../esphome/components/withings_manager/history.h"
#include "../esphome/components/withings_manager/diagnostics.h"
#ifdef WLM_TEST_ARDUINOJSON
#include "../esphome/components/withings_manager/roster_check.h"
#endif
#include <cassert>
#include <cstdio>
#include <fstream>
#include <iterator>
using namespace esphome::body_smart;
using esphome::withings_manager::Transaction;
const std::string mac = "C2:00:00:00:00:01";
const std::string screen = "01050c001a05160012000000420000000100000000000000000b0101000000";
Buffer identity(uint8_t factory = 0) {
  Buffer b, info{0, 1, 0, 16, 1, 'X', 17};
  info.insert(info.end(), mac.begin(), mac.end());
  info.insert(info.end(), {0, 0, 0, 0, 1, 0, 0, 0, 0, 2, 0, 0, 5, 31, 0, 0, 0, 0});
  field(b, 257, info);
  field(b, 300, {factory});
  return b;
}
Buffer meta(uint8_t id, uint8_t count = 1, bool prefix = true) {
  Buffer b{0, 0, 0, 1, count};
  if (prefix) b.push_back(3);
  b.insert(b.end(), {0, 0, 0, id, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0x65, 0, 0, 1});
  return b;
}
Buffer measurements() {
  Buffer b;
  field(b, 278, meta(101));
  field(b, 279, {0, 0, 0x1c, 0x52, 0, 1, 255, 254});
  field(b, 279, {0, 0, 6, 164, 0, 226, 0, 0});
  field(b, 279, {0, 0, 0, 47, 0, 170, 255, 255});
  field(b, 278, meta(101, 1, false));
  field(b, 279, {0, 0, 0, 64, 0, 11, 0, 0});
  field(b, 278, meta(202, 2));
  field(b, 279, {0, 0, 0, 88, 0, 1, 0, 0});
  return b;
}
struct Harness {
  Transaction job;
  Session s;
  unsigned published = 0;
  Harness(bool pairing = false, bool provision = false, const std::string& key = "") {
    s.begin(mac, pairing, false, provision, key);
  }
  Buffer take(uint16_t command) {
    Buffer b;
    b.swap(s.outgoing);
    assert(b.size() >= 5 && word(b.data() + 1) == command && word(b.data() + 3) == b.size() - 5);
    s.advance(job);
    return Buffer(b.begin() + 5, b.end());
  }
  bool rx(uint16_t cmd, const Buffer& data = {}) {
    return s.receive(
        cmd, data, job, 4,
        [](auto, auto, Buffer& reply, Buffer& expected) {
          expected.assign(20, 7);
          reply = {1};
          return true;
        },
        [this](const Batch& batch) {
          ++published;
          return batch.latest(101, 0) != nullptr;
        });
  }
  void probe(uint8_t value = 7) {
    take(257);
    Buffer challenge{17};
    challenge.insert(challenge.end(), mac.begin(), mac.end());
    challenge.push_back(16);
    challenge.resize(35);
    Buffer b;
    field(b, 290, challenge);
    assert(rx(296, b));
    take(296);
    auto info = identity();
    Buffer signature(21, value);
    signature[0] = 20;
    field(info, 291, signature);
    assert(rx(257, info) == (value == 7));
  }
  void start_list() {
    probe();
    take(273);
    assert(rx(273, {1, 24, 0, 2, 0, 2}));
    assert(take(271) == Buffer({1, 20, 0, 2, 0, 0}));
    assert(rx(271, {1, 21, 0, 7, 0, 3, 0, 0, 0, 1, 0}));
    assert(take(271) == Buffer({1, 20, 0, 2, 1, 0}));
  }
  void fetch() {
    start_list();
    assert(rx(271, measurements()));
    assert(!published);
    assert(rx(271, {1, 0, 0, 0}));
    assert(published == 1);
  }
};
void transport_checks() {
  uint8_t uuid[] = {1,0,0,0,0,0xc2,0x10,0x00,0x48,0x54,0x49,0x57,0x20,0,0,0};
  std::string id;
  assert(candidate(uuid,false,true,"",id) && id==mac);
  assert(candidate(uuid,false,false,mac,id));
  assert(!candidate(uuid,false,false,"",id));
  assert(!candidate(uuid,true,true,mac,id));
  uuid[0]=2;
  assert(!candidate(uuid,false,true,mac,id));
  uuid[0]=uuid[5]=0;
  assert(!candidate(uuid,false,true,"",id));
  assert(!candidate(uuid,true,false,mac,id));
  assert(candidate(uuid,true,true,mac,id) && id==mac);
  uuid[9]=0;
  assert(!candidate(uuid,true,true,mac,id));
  esphome::withings_manager::Control control;
  Session s;
  s.begin(mac,true);
  assert(permitted(s,control,true));
  s.step=Session::Step::SETUP;
  s.outgoing=message(275);
  assert(!permitted(s,control,true));
  control.allow_pairing=true;
  assert(!permitted(s,control,true));
  assert(s.device.parse(identity(),mac));
  assert(permitted(s,control,true) && !permitted(s,control,false));
  s.outgoing=message(999);
  assert(!permitted(s,control,true));
  Harness h;
  assert(h.job.queue(std::string(32,'b'),screen,0));
  h.fetch();
  control.job=h.job;
  assert(!permitted(h.s,control,false));
  control.allow_screens=true;
  assert(permitted(h.s,control,false) && !permitted(h.s,control,true));
  h.s.outgoing.back()^=1;
  assert(!permitted(h.s,control,false));
  std::puts("PASS M11 scale identity, pairing and final packet permissions");
}
void provisioning_checks() {
  esphome::withings_manager::Control control;
  control.allow_pairing = true;
  const std::string key(32, 'k');
  Harness h(true, true, key);
  // The hello is the unchanged 257 frame and is permitted.
  assert(permitted(h.s, control, true));
  h.take(257);
  // A factory identity drives the 308 secret write, not the pairing probe.
  assert(h.rx(257, identity(1)) && h.s.step == Session::Step::PROVISION);
  Buffer write = h.s.outgoing;
  assert(write.size() == 42 && word(write.data() + 1) == 308 && word(write.data() + 5) == 310 &&
         word(write.data() + 7) == 33 && write[9] == 32);
  for (int i = 0; i < 32; ++i) assert(write[10 + i] == 'k');
  assert(permitted(h.s, control, true));
  h.take(308);
  // Completion reuses setup (275) and leave (272).
  assert(h.rx(308) && h.s.step == Session::Step::SETUP && permitted(h.s, control, true));
  h.take(275);
  assert(h.rx(275) && h.s.paired && h.s.step == Session::Step::LEAVE);
  h.take(272);
  assert(h.rx(272) && h.s.step == Session::Step::FINISHED);
  // An installed scale is refused in provisioning mode: no 308 is emitted.
  Harness installed(true, true, key);
  installed.take(257);
  assert(!installed.rx(257, identity(0)) && installed.s.outgoing.empty());
  // The 308 frame needs the pairing permission even inside a provisioning session.
  Harness gated(true, true, key);
  gated.take(257);
  assert(gated.rx(257, identity(1)) && gated.s.step == Session::Step::PROVISION);
  control.allow_pairing = false;
  assert(!permitted(gated.s, control, true));
  std::puts("PASS own-key provisioning write, gated frame and setup completion");
}
void check_inspection(uint16_t command, const Buffer& reply, const std::string& result) {
  esphome::withings_manager::Control control;
  control.inspect_at(mac);
  const auto frame = message(command, reply);
  for (size_t split = 0; split <= frame.size(); ++split) {
    Harness h;
    h.s.begin(mac, true, true);
    assert(permitted(h.s, control, true) && !permitted(h.s, control, false));
    h.take(257);
    Stream stream;
    auto visit = [&](uint16_t cmd, const Buffer& b) { return h.rx(cmd, b); };
    assert(stream.feed(frame.data(), split, visit));
    assert(stream.feed(frame.data() + split, frame.size() - split, visit));
    assert(h.s.step == Session::Step::FINISHED && h.s.inspection_result == result);
    assert(h.s.outgoing.empty() && h.s.expected.empty() && !h.published && !h.s.paired && !h.s.authenticated);
    assert(!h.rx(273, {1, 24, 0, 2, 0, 1}) && h.s.outgoing.empty());
  }
}
void inspection_tests() {
  // Synthetic compact identifier as seen in the local serializer replay.
  auto compact = identity(1);
  compact.erase(compact.begin()+11, compact.begin()+28);
  const std::string id = "c20000000001";
  compact.insert(compact.begin()+11, id.begin(), id.end());
  compact[10] = 12;
  compact[3] -= 5;
  field(compact, 291, {1, 0});
  check_inspection(257, compact, "factory");
  Identity normal;
  assert(!normal.parse(compact, mac));
  compact[22] = '2';
  check_inspection(257, compact, "unknown_state");
  check_inspection(257, identity(), "installed");
  check_inspection(257, identity(1), "factory");
  check_inspection(257, identity(2), "unknown_state");
  check_inspection(296, {}, "association_required");
  check_inspection(256, {}, "unknown_state");
  auto b = identity();
  b.resize(b.size() - 5);
  check_inspection(257, b, "unknown_state");
  field(b, 300, {0});
  field(b, 300, {1});
  check_inspection(257, b, "unknown_state");
  b = identity();
  b[11] = 'D';
  check_inspection(257, b, "unknown_state");
  b = identity();
  b[b.size()-10] = 0;
  check_inspection(257, b, "unsupported_fw");
  b = identity();
  b.pop_back();
  check_inspection(257, b, "unknown_state");
  // The final send filter remains closed even with contradictory permissions.
  esphome::withings_manager::Control control;
  control.inspect_at(mac);
  control.allow_pairing = control.allow_settings = true;
  Session s;
  s.begin(mac, true, true);
  assert(s.device.parse(identity(), mac));
  s.step = Session::Step::SETUP;
  for (auto cmd : {257, 296, 271, 272, 273, 275, 277, 269, 1292}) {
    s.outgoing = message(cmd);
    assert(!permitted(s, control, true));
  }
  std::puts("PASS M12 inspection-only protocol and transmit guard");
}
void notification_reconnect() {
  ConnectionDelay delay;
  assert(delay.ready(0, false, 0) && !delay.begin());
  delay.close(7600, true);
  assert(!delay.ready(9099, true, 0));
  assert(delay.ready(9100, true, 0));
  // An unrelated advertisement cannot consume the fast retry.
  assert(delay.ready(9300, true, 0) && delay.begin());
  assert(!delay.ready(9301, true, 9300));
  delay.close(11000, true);
  assert(!delay.ready(12500, true, 9300));
  assert(!delay.ready(26000, true, 9300));
  assert(delay.ready(27300, true, 9300) && !delay.begin());

  // A later wake has a fresh budget. The exception expires if the scale sleeps.
  delay.close(29000, true);
  assert(delay.ready(30500, true, 27300));
  assert(!delay.ready(44000, true, 27300));
  assert(delay.ready(45300, true, 27300) && !delay.begin());
  delay.close(60000, false);
  assert(!delay.ready(74999, true, 45300));
  assert(delay.ready(75000, true, 45300) && !delay.begin());

  delay.close(UINT32_MAX - 499, true);
  assert(!delay.ready(999, true, UINT32_MAX - 999));
  assert(delay.ready(1000, true, UINT32_MAX - 999) && delay.begin());
  delay.close(2000, false);
  assert(!delay.ready(3500, true, 1000));
  assert(delay.ready(19000, true, 1000) && !delay.begin());
  std::puts("PASS notification reconnect, expiry, cooldown and clock wrap");
}
void reliability() {
  notification_reconnect();
  Retry timer;
  assert(timer.ready(0));
  assert(timer.rejected(UINT32_MAX - 499));
  assert(!timer.ready(499) && timer.pending);
  assert(timer.ready(500) && !timer.pending);
  assert(timer.rejected(500));
  assert(!timer.ready(1499) && timer.ready(1500));
  assert(!timer.rejected(1500) && !timer.pending);

  const Buffer reason{1, 24, 0, 2, 0, 2}, end{1, 0, 0, 0};
  Buffer extended;
  field(extended, 4000, {3});
  extended.insert(extended.end(), reason.begin(), reason.end());
  Harness extra;
  extra.probe();
  extra.take(273);
  assert(extra.rx(273, extended));
  extra.take(271);
  field(extended, 280, {0, 2});
  Harness duplicate;
  duplicate.probe();
  duplicate.take(273);
  assert(!duplicate.rx(273, extended));

  const Buffer busy{1, 16, 0, 6, 1, 15, 255, 255, 255, 254};
  assert(!extra.rx(256, busy) && !extra.published && extra.s.outgoing.empty());
  assert(std::string(extra.s.failure) == "scale busy");
  Harness refused;
  refused.start_list();
  assert(!refused.rx(256, busy) && !refused.s.repeated && refused.s.outgoing.empty());
  assert(!refused.rx(271, measurements()) && !refused.published);
  for (const Buffer& error : std::vector<Buffer>{{1, 16, 0, 6, 1, 13, 255, 255, 255, 254},
                                                 {1, 16, 0, 6, 1, 15, 255, 255, 255, 253},
                                                 {1, 16, 0, 6}}) {
    Harness h;
    h.start_list();
    assert(!h.rx(256, error) && !h.s.repeated && h.s.outgoing.empty());
  }
  Harness late;
  late.start_list();
  assert(late.rx(271, measurements()));
  assert(std::string(late.s.timeout_reason()) == "list terminator timeout");
  assert(!late.rx(256, busy) && !late.s.repeated && !late.published);
  Harness announced;
  announced.start_list();
  assert(announced.rx(271, {1, 20, 0, 2, 1, 0}));
  assert(!announced.rx(256, busy) && !announced.s.repeated);
  Harness zero;
  zero.probe();
  zero.take(273);
  assert(zero.rx(273, reason));
  zero.take(271);
  assert(zero.rx(271, {1, 21, 0, 7, 0, 0, 0, 0, 0, 0, 0}));
  zero.take(277);
  assert(!zero.published && !zero.s.repeated);

  Buffer short_list;
  field(short_list, 278, meta(101));
  field(short_list, 279, {0, 0, 0, 64, 0, 1, 0, 0});
  field(short_list, 256, {});
  Harness recovered;
  recovered.start_list();
  assert(recovered.rx(271, short_list) && !recovered.published);
  assert(recovered.s.batch.rows.empty() && !recovered.s.batch.groups);
  assert(recovered.take(271) == Buffer({1, 20, 0, 2, 1, 0}));
  assert(recovered.rx(271, {1, 20, 0, 2, 1, 0}));
  assert(recovered.rx(271, measurements()) && recovered.s.batch.groups == 3);
  assert(recovered.rx(271, end) && recovered.published == 1);
  recovered.take(277);

  Harness missing;
  assert(missing.job.queue(std::string(32, 'a'), screen, 0));
  missing.start_list();
  assert(missing.rx(271, end));
  missing.take(271);
  assert(!missing.rx(271, short_list) && !missing.published);
  assert(!missing.job.sending() && missing.s.outgoing.empty());
  for (const Buffer& bad : std::vector<Buffer>{{1, 20, 0, 2, 1, 1}, {1, 20, 0, 2, 0, 0}, {1, 21, 0, 0}}) {
    Harness h;
    h.start_list();
    assert(!h.rx(271, bad) && !h.s.repeated && !h.published);
  }
  Harness settings;
  assert(settings.job.queue(std::string(32, 'f'), screen, 0));
  settings.fetch();
  settings.take(1292);
  assert(!settings.rx(256, busy) && !settings.s.repeated && settings.s.outgoing.empty());
  settings.job.dropped();
  assert(settings.job.status == "uncertain");
  Harness rejected;
  assert(rejected.job.queue(std::string(32, 'f'), screen, 0, false, true));
  rejected.fetch();
  rejected.take(1292);
  assert(!rejected.rx(256, busy));
  rejected.job.dropped();
  assert(rejected.job.status == "refused");
}
// Optional local replay reads an encoded plan from stdin and has no BLE adapter.
// Only report counts. Never include a household capture in a test fixture.
void replay() {
  char line[12292]{};
  assert(std::fgets(line, sizeof(line), stdin));
  std::string plan(line, std::strcspn(line, "\r\n"));
  Harness h;
#ifdef WLM_TEST_ARDUINOJSON
  using namespace esphome::withings_manager;
  h.job.check_profiles = check_roster;
  const std::string valid = R"({"status":0,"body":{"sp":{"users":[{"id":42,"sn":"AB"}]}}}\0)";
  assert(check_roster(valid, {42}, 1));
  assert(!check_roster(valid, {41}, 1));
  assert(!check_roster(valid, {42, 43}, 2));
  assert(!check_roster(R"({"status":0,"body":{"sp":{"users":[{"id":42,"sn":"AB"},{"id":43,"sn":"AB"}]}}}\0)", {42, 43}, 2));
  assert(!check_roster(valid.substr(0, valid.size() - 2), {42}, 1));
  assert(!check_roster("{}\\0", {42}, 1));
  // Replay the real HA payload through the scoped second-scale API.
  Control primary, secondary;
  primary.set_access("test");
  primary.allow_settings = true;
  primary.attach_second(secondary);
  secondary.job.check_profiles = check_roster;
  secondary.bind_target = [](const std::string&, const std::string&){ return true; };
  const std::string addr="02:00:00:00:00:02", internal="02:00:00:00:00:B2";
  const auto route = "2/" + addr + "/" + internal + "/";
  const auto verb = plan.compare(0,6,"01010d") == 0 ? "profiles" : "screens";
  auto dispatch = [&](std::string op, std::string id="", std::string data="") {
    return primary.dispatch(0, "test", route + op, id, data);
  };
  assert(dispatch("bind_target",addr,internal)=="ok");
  const std::string ticket(32,'d');
  assert(dispatch(verb,ticket,"|"+plan)=="rejected");
  assert(dispatch("manage")=="ok");
  assert(dispatch(verb,ticket,"|"+plan).find("queued")!=std::string::npos);
  assert(secondary.job.busy() && !primary.job.busy());
  h.job = std::move(secondary.job);
#else
  assert(h.job.queue(std::string(32, 'c'), plan, 0));
#endif
  h.fetch();
  unsigned users = 0, screens = 0;
  while (h.job.sending()) {
    auto cmd = h.job.packet().cmd;
    assert(cmd == 269 || cmd == 1292);
    if (cmd == 269)
      users++;
    else
      screens++;
    h.take(cmd);
    if (h.s.outgoing.empty()) assert(h.rx(cmd));
  }
  assert(h.job.status == "ack");
  h.take(277);
#ifdef WLM_TEST_ARDUINOJSON
  if (users) {
    Harness first;
    first.job.check_profiles = check_roster;
    assert(first.job.queue_profiles(std::string(32, 'f'), plan, 0));
    first.fetch();
    for (unsigned i = 0; i < users; ++i) first.take(269);
    assert(first.rx(269) && first.job.status == "profiles_received");
    for (unsigned i = 0; i < screens; ++i) first.take(1292);
    first.job.dropped();
    assert(first.job.status == "screens_retry");
    Harness second;
    second.job = std::move(first.job);
    second.fetch();
    for (unsigned i = 0; i < screens; ++i) second.take(1292);
    assert(second.rx(1292) && second.job.status == "ack");
    second.take(277);
  }
#endif
  if (!users) {
    // Drop the connection after sending the last fragment, before its ACK.
    // The next session must send every packet again, in the same order.
    Harness interrupted;
    assert(interrupted.job.queue(std::string(32, 'b'), plan, 0, false, true));
    interrupted.fetch();
    std::vector<Buffer> original;
    while (!interrupted.s.outgoing.empty()) original.push_back(interrupted.take(1292));
    assert(original.size() == screens);
    interrupted.job.dropped();
    assert(interrupted.job.status == "retry");
    Harness resumed;
    resumed.job = std::move(interrupted.job);
    resumed.fetch();
    for (const auto& packet : original) assert(resumed.take(1292) == packet);
    assert(resumed.rx(1292, {1, 0, 0, 0}));
    resumed.job.dropped();
    assert(resumed.job.status == "ack");
  }
  std::printf("PASS simulated ACKs for %u user packets and %u screen packets\n", users, screens);
}
void test_history() {
  using esphome::withings_manager::History;
  History q;
  struct User { uint32_t id, skip; std::array<bool, 11> metrics{}; };
  {
    esphome::withings_manager::Control control;
    control.enable_history();
    control.enable_managed_members();
    control.set_access("test");
    control.device_info = [](){ return std::string("pending||"); };
    assert(!control.accepts_readings());
    assert(control.dispatch(0,"test","info","","") == "1|0.16.0|WBS13|1|pending||managed");
    assert(control.dispatch(0,"test","history_members","","000000651") == "ok");
    assert(control.accepts_readings());
    auto detect = [&]() {return control.dispatch(0,"test","discover_users","","1700000000");};
    assert(detect() == "[]");
    Batch mixed;
    mixed.done = true;
    mixed.rows.emplace_back(101,1700000001).values[0] = 62;
    mixed.rows.emplace_back(102,1700000002).values[5] = 75;
    mixed.rows.emplace_back(103,1700000003).values[0] = 70;
    assert(control.history.collect(mixed, std::vector<User>{}));
    assert(detect() == "[[103,1700000003,70]]" && control.history.size() == 1);
    assert(control.dispatch(0,"test","discover_ack","",detect()) == "ok");
    assert(control.dispatch(0,"test","history_members","","000000651000000670") == "ok");
    mixed.rows.back().values[1] = 9;
    assert(control.history.collect(mixed, std::vector<User>{}));
    assert(detect() == "[]" && control.history.size() == 2);
    assert(control.history.page().find("[103,1700000003,70,null,") != std::string::npos);
    std::puts("PASS M32 managed members, passive user, standalone pulse, confirmation and replay");
    esphome::withings_manager::PublishedMetrics cursor;
    Reading r(101, 1700000100);
    r.values[0] = 70.3f;
    std::vector<size_t> emitted;
    auto publish = [&](size_t i, float){emitted.push_back(i);};
    assert(cursor.update(r,true,publish) && emitted.size() == 11);
    emitted.clear();
    r.values[0] = NAN;
    r.values[5] = 77;
    assert(!cursor.update(r,true,publish) && emitted == std::vector<size_t>{5});
    r.values[5] = 78;
    r.values[1] = 14;
    r.values[0] = 71;
    assert(!cursor.update(r,true,publish) && emitted.size() == 1);
    r.values[0] = 70.300003f;
    assert(!cursor.update(r,true,publish) && emitted.back() == 1 && emitted.size() == 2);
    assert(!cursor.update(r,true,publish) && emitted.size() == 2);
    std::puts("PASS M31 managed member guard and static sensor corrections");
  }
  {
    Batch pulse;
    Buffer data;
    field(data, 278, meta(101));
    field(data, 279, {0, 0, 0, 70, 0, 1, 0, 0});
    field(data, 279, {0, 0, 0, 0, 0, 11, 0, 0});
    assert(pulse.accept(data) && std::isnan(pulse.rows[0].values[5]));
    data.clear();
    field(data, 279, {0, 0, 0, 77, 0, 11, 0, 0});
    field(data, 256, {});
    assert(pulse.accept(data) && pulse.done && pulse.rows[0].values[5] == 77);
  }
  {
    esphome::withings_manager::Control c;
    c.enable_history();
    c.set_access("test");
    const std::string ticket(32, 'f');
    uint32_t now = UINT32_MAX-16000;
    auto call = [&](const std::string& op, const std::string& arg="") {
      return c.dispatch(now,"test",op,ticket,arg);
    };
    assert(call("learn_start","1700000000")=="rejected");
    assert(call("discover_users","1700000000")=="rejected");
    c.enable_learning();
    c.device_info=[](){return "02:00:00:00:00:01||";};
    assert(call("info")=="1|0.16.0|WBS13|1|02:00:00:00:00:01||learn");
    assert(!c.accepts_readings());
    assert(call("learn_start","1700000000")=="rejected");
    assert(call("learn_start","17000000000")=="waiting");
    assert(c.accepts_readings());
    assert(call("learn_start","1700000000")=="busy");
    assert(c.dispatch(now,"test","learn_read","wrong","")=="rejected");
    auto sample = [&](uint32_t uid, uint32_t at) {
      Batch b;
      b.done=true;
      auto& row=b.rows.emplace_back(uid,at);
      row.values[0]=61.25;
      row.values[1]=10;
      assert(c.history.collect(b,std::vector<User>{}));
    };
    sample(1,1700000000);
    assert(call("learn_read")=="waiting");
    sample(1,1700000001);
    assert(call("learn_read").find("[[1,1700000001,61.25,null,")==0);
    sample(0,1700000001);
    assert(call("learn_read")=="guest" && call("history")=="[]");
    assert(call("learn_stop")=="stopped");
    assert(call("learn_start","17000000001")=="waiting");
    sample(123,1700000002);
    sample(123,1700000002);
    assert(call("learn_read").find("[[123,1700000002,61.25,10,")==0 && call("history")=="[]");
    sample(124,1700000003);
    assert(call("learn_read")=="multiple");
    now+=300000;
    assert(call("learn_read")=="expired");
    assert(!c.accepts_readings());
    assert(call("discover_users","4294967296")=="rejected");
    assert(call("discover_users","1700000000")=="[]" && c.accepts_readings());
    sample(0,1700000001);
    sample(UINT32_MAX,1700000001);
    sample(125,1699999999);
    sample(126,1700000004);
    sample(126,1700000002);
    sample(126,1700000002);
    auto page = call("discover_users","1700000000");
    assert(page=="[[126,1700000002,61.25]]" && call("history")=="[]");
    sample(127,1700000003);
    assert(call("discover_ack",page)=="stale");
    page = call("discover_users","1700000000");
    assert(page=="[[126,1700000002,61.25],[127,1700000003,61.25]]");
    assert(call("discover_ack",page)=="ok");
    assert(call("learn_start","17000000001")=="waiting");
    sample(123,1700000002);
    assert(call("history_members","0000007b0")=="ok");
    assert(call("learn_read")=="expired");
    assert(c.accepts_readings());
    assert(call("learn_start","17000000000")=="waiting");
    sample(123,1700000004);
    assert(call("learn_read")=="known");
    assert(call("discover_users","1700000000")=="[]");
    assert(call("history").find("[[123,1700000004,61.25,null,")==0);
    c.allow_settings=true;
    assert(call("queue",screen)=="rejected");
    std::puts("PASS M13 first sample, guest, ambiguity, timeout, dynamic routing and write guard");
  }
  {
    esphome::withings_manager::Control c;
    c.set_access("test");
    c.enable_history();
    c.enable_learning();
    auto call = [&](const std::string& op, const std::string& arg="") {
      return c.dispatch(1,"test",op,"",arg);
    };
    assert(call("manage")=="rejected" && call("rights")=="rejected");
    c.enable_takeover();
    assert(call("manage")=="rejected" && call("rights")=="profiles");
    assert(call("history_members","0000007b1")=="ok");
    assert(call("manage","unexpected")=="rejected" && !c.allow_settings);
    assert(c.dispatch(1,"bad","manage","","")=="denied");
    assert(call("manage")=="ok" && c.allow_settings && call("manage")=="ok");
    assert(call("status_v4").find("|profiles")!=std::string::npos);
    assert(call("learn_start","17000000001")=="rejected");
    std::puts("PASS M38 explicit opt-in, routing and activation");
  }
  std::vector<User> users{{101, 1700000010}, {202, 0}};
  Batch b;
  for (unsigned i = 0; i < 12; ++i) {
    auto& r = b.rows.emplace_back(101, 1700000000 + i);
    r.values[0] = 72.5f;
    r.values[5] = 78;
  }
  b.rows.emplace_back(202, 1700000000).values[0] = 72.5f;
  b.rows.emplace_back(303, 1700000000).values[0] = 99;
  assert(!q.collect(b, users) && q.page() == "[]");
  b.done = true;
  assert(q.collect(b, users) && q.collect(b, users));
  auto first = q.page();
  assert(first.find("72.5,null") != std::string::npos && first.find(",78") == std::string::npos);
  assert(first.find("1700000005") != std::string::npos && first.find("1700000006") == std::string::npos);
  assert(!q.acknowledge("[]") && q.page() == first && q.acknowledge(first));
  auto second = q.page();
  assert(second.find("1700000010") == std::string::npos && second.find("303,") == std::string::npos);
  assert(second.find("202,1700000000") != std::string::npos && !q.acknowledge(first));
  assert(q.acknowledge(second) && q.page() == "[]");
  for (unsigned i = 0; i < History::CAPACITY; ++i) assert(q.add(101, 1700000000 + i, b.rows[0].values));
  assert(!q.add(101, 1800000000, b.rows[0].values));
  std::puts("PASS history pages, equal weights, lost ACK, mask, skip, unmapped member and queue bound");
  struct Disk : History::Storage {
    History::Bytes bytes;
    bool fail = false;
    unsigned writes = 0;
    bool read(History::Bytes& dest) override {
      dest = bytes;
      return !fail;
    }
    bool write(const History::Bytes& data) override {
      if (fail) return false;
      ++writes;
      bytes = data;
      return true;
    }
  } disk;
  {
    Disk flash;
    History queue;
    const std::vector<User> none;
    assert(queue.set_members("000000651000000ca0"));
    queue.restore(flash, none);
    Batch batch;
    batch.done = true;
    for (auto id : {101, 202, 0}) batch.rows.emplace_back(id, 1700000100).values[0] = 70;
    assert(queue.collect(batch, none) && flash.writes == 1);
    for (auto& r : batch.rows) r.values[5] = 77;
    batch.done = false;
    assert(!queue.collect(batch, none) && flash.writes == 1);
    batch.done = true;
    assert(queue.collect(batch, none) && queue.collect(batch, none) && flash.writes == 2);
    auto offered = queue.page();
    assert(offered.find(",77,") != std::string::npos && offered.find(",77,") == offered.rfind(",77,"));
    auto& adult = batch.rows[0];
    adult.values[5] = 88;
    adult.values[1] = 13;
    adult.values[0] = 71;
    assert(queue.collect(batch, none) && flash.writes == 2);  // conflicting weight
    adult.values[0] = NAN;
    assert(queue.collect(batch, none) && flash.writes == 3 && queue.page() == offered);
    History restarted;
    assert(restarted.set_members("000000651000000ca0"));
    restarted.restore(flash, none);
    assert(restarted.page().find(",70,13,") != std::string::npos && !restarted.acknowledge(offered));
    assert(queue.acknowledge(offered) && queue.size() == 1);
    auto enriched = queue.page();
    assert(enriched.find(",70,13,") != std::string::npos && enriched.find(",77,") != std::string::npos);
    assert(!queue.acknowledge(offered) && queue.acknowledge(enriched) && flash.bytes.empty());
    batch.rows.erase(batch.rows.begin()+1, batch.rows.end());
    assert(queue.conflicts() == 1);
    assert(queue.collect(batch, none) && queue.size() == 1);
    auto pulse = queue.page();
    assert(pulse.find(",null,null,null,null,null,88,") != std::string::npos);
    assert(flash.bytes[3] == '2');
    History replay;
    assert(replay.set_members("000000651000000ca0"));
    replay.restore(flash, none);
    assert(replay.page() == pulse);
    batch.rows[0].values[0] = 70;
    batch.rows[0].values[5] = NAN;
    assert(replay.collect(batch, none) && replay.page() == pulse && flash.bytes[3] == '1');
    assert(replay.acknowledge(pulse) && replay.size() == 1);
    assert(replay.page().find(",70,13,null,null,null,88,") != std::string::npos);
    assert(queue.acknowledge(pulse) && queue.size() == 0);
    batch.rows[0].values[0] = NAN;
    assert(queue.collect(batch, none) && !queue.size());  // no arbitrary orphan metric
    batch.rows[0].values[5] = 88;
    std::puts("PASS M31 pulse-only flash replay and weight arriving during ACK");
    History::Values weight;
    weight.fill(NAN);
    weight[0] = 70;
    for (unsigned i = 0; i < History::CAPACITY; ++i) assert(queue.add(101, 1700000100+i, weight));
    offered = queue.page();
    batch.rows[0].values[0] = 70;
    assert(queue.collect(batch, none) && queue.size() == History::CAPACITY);
    assert(queue.acknowledge(offered) && queue.size() == History::CAPACITY - History::PAGE + 1);
    assert(queue.page().find(",88,") != std::string::npos);
    std::puts("PASS M30 late metrics, frozen ACK, permissions, flash replay and full queue");
  }
  History source;
  source.restore(disk, users);
  assert(source.restored() == 0 && std::string(source.protection()) == "flash");
  assert(source.collect(b, users) && source.collect(b, users));
  assert(source.size() == 12 && disk.writes == 1);
  assert(source.acknowledge(source.page()) && disk.writes == 1);
  // Power lost after page one: replay is deliberate, HA has already committed it.
  History reboot;
  reboot.restore(disk, users);
  assert(reboot.restored() == 12 && reboot.page() == first);
  assert(reboot.acknowledge(first) && reboot.page() == second);
  assert(reboot.acknowledge(second) && disk.bytes.empty() && disk.writes == 2);
  History empty;
  empty.restore(disk, users);
  assert(empty.size() == 0 && empty.restored() == 0);
  disk.fail = true;
  assert(empty.collect(b, users));
  assert(empty.page() == first && std::string(empty.protection()) == "error");
  disk.fail = false;
  assert(empty.collect(b, users) && std::string(empty.protection()) == "flash");
  users.pop_back();
  History changed;
  changed.restore(disk, users);
  assert(changed.size() == 0 && std::string(changed.protection()) == "error");
  disk.bytes.pop_back();
  History truncated;
  truncated.restore(disk, users);
  assert(truncated.size() == 0 && std::string(truncated.protection()) == "error");
  std::puts("PASS M8 checkpoint, reboot, replay after partial ACK, clear, flash failure and roster isolation");
  Disk members, saved;
  History dynamic;
  dynamic.load_members(members);
  dynamic.restore(saved, users);
  assert(!dynamic.set_members("000000000") && !dynamic.set_members("0000012f10000012f0"));
  assert(dynamic.set_members("0000012f1000001300"));
  Batch extra;
  extra.done = true;
  for (auto id : {0, 101, 303, 304, 305}) {
    auto& r = extra.rows.emplace_back(id, 1700000015);
    r.values[0] = 51;
    r.values[1] = 10;
  }
  assert(dynamic.collect(extra, users) && dynamic.size() == 3);
  assert(!dynamic.set_members("000001300"));
  History recovered;
  recovered.load_members(members);
  recovered.restore(saved, users);
  auto output = recovered.page();
  assert(recovered.restored() == 3 && output == dynamic.page());
  assert(output.find("[0,1700000015,51,null") != std::string::npos);
  assert(output.find("[303,1700000015,51,10") != std::string::npos);
  assert(output.find("[304,1700000015,51,null") != std::string::npos);
  assert(recovered.acknowledge(output) && recovered.set_members("000001300"));
  std::puts("PASS M9 dynamic members, guest, masks, reboot and safe roster change");
}
// Emit a full queue with a power cycle after the first page for HA Core.
void replay_history() {
  using esphome::withings_manager::History;
  using esphome::withings_manager::TransferStats;
  struct Disk : History::Storage {
    History::Bytes bytes;
    bool read(History::Bytes& dest) override { dest = bytes; return true; }
    bool write(const History::Bytes& data) override { bytes = data; return true; }
  } disk;
  struct Member { uint32_t id, skip; std::array<bool, 11> metrics{}; };
  std::vector<Member> users{{123, 0}};
  users[0].metrics.fill(true);
  Batch b;
  b.done = true;
  for (unsigned i = 0; i < History::CAPACITY; ++i) {
    auto& row = b.rows.emplace_back(123, 1700000000 + i);
    row.values[0] = 72.5f;
    row.values[5] = 75;
  }
  History before, after;
  b.rows[0].values[5] = NAN;
  b.rows.back().values[5] = NAN;
  before.restore(disk, users);
  assert(before.collect(b, users) && disk.bytes.size() == History::MAX_BYTES);
  const auto page = before.page();
  std::puts(page.c_str());
  assert(before.acknowledge(page));
  after.restore(disk, users);
  assert(after.restored() == 256 && after.page() == page);
  // The missing pulse arrives after HA has read a full queue's first page.
  b.rows[0].values[5] = 75;
  assert(after.collect(b, users) && after.page() == page);
  std::puts(TransferStats{}.report(0, after, true).c_str());
  while (after.size()) {
    const auto current = after.page();
    std::puts(current.c_str());
    assert(after.acknowledge(current));
  }
  Batch late;
  late.done = true;
  late.rows.emplace_back(123, 1700000255).values[5] = 75;
  assert(after.collect(late, users) && after.size() == 1);
  std::puts(after.page().c_str());
  assert(after.acknowledge(after.page()));
  assert(disk.bytes.empty());
}

void two_scales() {
  using esphome::withings_manager::Control;
  using esphome::withings_manager::History;
  Control a,b;
  a.set_access("test");
  a.enable_history();
  a.attach_second(b);
  const std::string ble="02:00:00:00:00:02", identity="02:00:00:00:00:B2";
  const auto route="2/"+ble+"/"+identity+"/";
  auto call=[&](std::string verb, std::string ticket="", std::string arg="") {
    return a.dispatch(9,"test",verb,ticket,arg);
  };
  a.awaiting_target=true;
  assert(call(route+"info")=="rejected");
  a.awaiting_target=false;
  assert(call("slots")=="2");
  b.bind_target=[&](const std::string& m, const std::string& i){return m==ble && i==identity;};
  assert(call(route+"pair")=="rejected");
  assert(call(route+"bind_target",ble,ble)=="rejected");
  assert(call(route+"bind_target",ble,identity)=="ok");
  assert(call(route+"manage")=="rejected");
  a.allow_settings=true;
  assert(call(route+"rights")=="profiles" && !b.allow_settings);
  assert(call(route+"screens",std::string(32,'d'),"|"+screen)=="rejected");
  assert(call(route+"screens","ticket","|x")=="rejected");
  assert(call(route+"profiles","ticket","|x")=="rejected");
  assert(call(route+"history_members","","000000651")=="ok");
  assert(!a.history.managed() && b.history.managed());
  struct Disk : History::Storage {
    History::Bytes bytes;
    bool read(History::Bytes& dest) override { dest = bytes; return true; }
    bool write(const History::Bytes& data) override { bytes = data; return true; }
  } disk_a, disk_b, routes;
  struct Member { uint32_t id, skip; std::array<bool, 11> metrics{}; };
  std::vector<Member> members{{101, 0}}, learned;
  a.history.restore(disk_a, members);
  b.history.load_members(routes);
  assert(call(route+"history_members","","000000650")=="ok");
  b.history.restore(disk_b, learned);
  b.allow_pairing = true;
  b.pair = [] {};
  b.abort_pair = [] {};
  assert(call(route+"pair").find("|pairing")!=std::string::npos);
  assert(b.request_pin());
  assert(call("pin","","123456")=="no_pin");
  assert(call(route+"pin","","123456").find("|verifying")!=std::string::npos);
  assert(b.pin()==123456 && a.pin()==-1);
  b.paired(true);
  History::Values values{};
  values.fill(NAN);
  values[0]=65;
  assert(a.history.add(101,1798560000,values));
  values[0]=70;
  assert(b.history.add(101,1798560000,values));
  bool reset=false;
  a.reset_second=[&](){reset=true;return true;};
  assert(call(route+"unlink")=="busy" && !reset);
  a.history.checkpoint();
  b.history.checkpoint();
  auto first=call("history"), second=call(route+"history");
  assert(first!=second);
  History recovered_a, recovered_b;
  recovered_a.restore(disk_a,members);
  recovered_b.load_members(routes);
  recovered_b.restore(disk_b,learned);
  assert(recovered_a.page()==first && recovered_b.page()==second);
  assert(call(route+"history_ack","",first)=="stale");
  assert(call("2/"+ble+"/"+ble+"/history_ack","",second)=="rejected");
  assert(call(route+"history_ack","",second)=="ok");
  assert(a.history.size()==1 && b.history.size()==0);
  assert(disk_b.bytes.empty() && !disk_a.bytes.empty());
  assert(call(route+"manage")=="ok");
  assert(call(route+"screens",std::string(32,'d'),"|"+screen).find("|queued|")!=std::string::npos);
  assert(call(route+"unlink")=="busy" && !reset && !a.job.busy());
  assert(call(route+"manage")=="ok");
  call(route+"cancel",std::string(32,'d'));
  assert(call(route+"unlink")=="ok" && reset && a.history.size()==1);
  assert(call(route+"manage")=="rejected");
  assert(call("history_ack","",first)=="ok");
  Radio radio;
  assert(radio.claim(0,100,false,false));
  assert(!radio.claim(1,200,true,false) && radio.active==0);
  assert(!radio.claim(0,500,false,false));
  assert(radio.claim(1,700,false,false) && radio.active==1);
  assert(!radio.claim(0,800,true,false));
  assert(radio.claim(1,9000,false,false));
  std::puts("PASS M28 two targets, independent queues, address guards and radio priority");
}

int main(int argc, char** argv) {
    if (argc==1) two_scales();
    {
      uint64_t address = 0;
      assert(target_mac("02:00:00:00:00:AF",address) && address==0x0200000000AFULL);
      for (const char* bad : {"", "00:00:00:00:00:00","FF:FF:FF:FF:FF:FF",
                              "02:00:00:00:00:AX", "02-00:00:00:00:AF"})
        assert(!target_mac(bad,address));
      esphome::withings_manager::Control control;
      control.set_access("test");
      control.awaiting_target = true;
      assert(control.dispatch(0,"bad","nearby","start","")=="denied");
      auto& scan = control.discovery;
      assert(!scan.listening(0));
      const uint32_t start = UINT32_MAX-400;
      assert(control.dispatch(start,"test","nearby","start","")=="1|ok");
      scan.observe(start,0x0200000000AFULL,"02:00:00:00:00:01",-75);
      scan.observe(start+500,0x0200000000AFULL,"02:00:00:00:00:01",-63);
      scan.observe(start+500,0x0200000000BEULL,"02:00:00:00:00:02",-55);
      assert(control.dispatch(start+1500,"test","nearby","","")==
             "1|ok|02:00:00:00:00:AF,02:00:00:00:00:01,-63,1|02:00:00:00:00:BE,02:00:00:00:00:02,-55,1");
      assert(control.awaiting_target);
      for (int i=1; i<=7; ++i) scan.observe(start+2000,i,"02:00:00:00:00:02",-65);
      assert(scan.snapshot(start+2000,false).find("1|full|")==0);
      assert(scan.snapshot(start+65000,false)=="1|ok" && !scan.listening(start+65000));
      // A late observation must survive the end of the scan, including
      // when the clock wraps. Do not collect any new rows after expiry.
      esphome::withings_manager::Discovery late;
      late.snapshot(start, true);
      late.observe(start+59000,0x0200000000AFULL,"02:00:00:00:00:01",-55);
      assert(!late.listening(start+65000));
      late.observe(start+66000,0x0200000000BEULL,"02:00:00:00:00:02",-40);
      assert(late.snapshot(start+70000,false)==
             "1|ok|02:00:00:00:00:AF,02:00:00:00:00:01,-55,11");
      assert(late.snapshot(start+124000,false)=="1|ok");
      control.device_info = [] { return "pending||12"; };
      control.bind_target = [](const std::string& a, const std::string& b) {
        return a=="02:00:00:00:00:AF" && b=="02:00:00:00:00:BE";
      };
      assert(control.dispatch(0,"test","info","","").find("|pending||12")!=std::string::npos);
      assert(control.dispatch(0,"test","pair","","")=="rejected");
      assert(control.dispatch(0,"test","history_members","","")=="rejected");
      assert(control.dispatch(0,"bad","bind_target","","")=="denied");
      assert(control.dispatch(0,"test","bind_target","bad","")=="rejected");
      assert(control.awaiting_target);
      assert(control.dispatch(0,"test","bind_target","02:00:00:00:00:AF","02:00:00:00:00:BE")=="ok");
      assert(!control.awaiting_target);
    }
  if (argc == 3 && std::string(argv[1]) == "--learn") {
    // Exercise the real manager wire format with a synthetic complete batch.
    esphome::withings_manager::Control control;
    control.set_access("test");
    control.enable_history();
    control.enable_learning();
    const std::string token(32, 'f'), payload(argv[2]);
    assert(control.dispatch(0,"test","learn_start",token,payload)=="waiting");
    Batch batch;
    auto& row=batch.rows.emplace_back(123, uint32_t(std::stoul(payload.substr(0,10)))+1);
    row.values[0]=61.25;
    row.values[1]=10;
    batch.done=true;
    struct User { uint32_t id, skip; std::array<bool, 11> metrics{}; };
    assert(control.history.collect(batch,std::vector<User>{}));
    std::puts(control.dispatch(2000,"test","learn_read",token,"").c_str());
    return 0;
  }
  if (argc == 4 && std::string(argv[1]) == "--inspection") {
    std::ifstream input(argv[2], std::ios::binary);
    assert(input.good());
    Buffer data(std::istreambuf_iterator<char>(input), {});
    assert(!data.empty() && data.size() < 4096);
    check_inspection(257, data, argv[3]);
    std::puts("PASS offline inspection replay");
    return 0;
  }
  if (argc == 2 && std::string(argv[1]) == "--history") {
    replay_history();
    return 0;
  }
  test_history();
  transport_checks();
  provisioning_checks();
  inspection_tests();
  reliability();
  const Buffer status{1, 21, 0, 7, 0, 3, 0, 0, 0, 1, 0};
  const Buffer action{1, 20, 0, 2, 0, 0};
  for (int position = 0; position < 2; ++position) {
    Buffer response = status;
    response.insert(position ? response.end() : response.begin(), action.begin(), action.end());
    assert(response.size() == 17);
    Harness count;
    count.s.step = Session::Step::COUNT;
    count.s.outgoing.clear();
    assert(count.rx(271, response));
    assert(count.s.stored_count == 3 && !count.published);
    assert(count.take(271) == Buffer({1, 20, 0, 2, 1, 0}));
    for (const Buffer& extra : std::vector<Buffer>{status, action, {1, 21}, {1, 0, 0, 0}}) {
      Harness bad;
      bad.s.step = Session::Step::COUNT;
      bad.s.outgoing.clear();
      auto duplicate = response;
      duplicate.insert(duplicate.end(), extra.begin(), extra.end());
      assert(!bad.rx(271, duplicate));
      assert(bad.s.outgoing.empty() && !bad.published);
    }
    response[position ? 16 : 5] = 255;
    Harness refused;
    refused.s.step = Session::Step::COUNT;
    refused.s.outgoing.clear();
    assert(!refused.rx(271, response));
  }
  if (argc == 2 && std::string(argv[1]) == "--replay") replay();
  Buffer b = measurements();
  for (size_t split = 0; split <= b.size() + 5; split++) {
    Stream stream;
    auto bytes = message(271, b);
    auto end = message(271, {1, 0, 0, 0});
    bytes.insert(bytes.end(), end.begin(), end.end());
    Batch batch;
    auto accept = [&](uint16_t cmd, const Buffer& data) { return cmd == 271 && batch.accept(data); };
    assert(stream.feed(bytes.data(), split, accept));
    assert(batch.latest(101, 0) == nullptr);
    assert(stream.feed(bytes.data() + split, bytes.size() - split, accept));
    auto r = batch.latest(101, 0);
    assert(r && std::abs(r->values[0] - 72.5) < 0.001 && r->values[5] == 64 && r->values[7] == 1700);
    assert(std::abs(r->values[6] - 4.7) < 0.001 && std::isnan(r->values[2]));
    assert(!batch.latest(101, r->time) && !batch.latest(202, 0));
  }
  for (const Buffer& invalid : std::vector<Buffer>{
           {1, 22, 0, 22, 0}, {1, 23, 0, 8, 0, 0, 0, 0, 0, 1, 0, 0}, {1, 0, 0, 0, 1, 0, 0, 0}}) {
    Batch batch;
    assert(!batch.accept(invalid));
  }
  Harness wrong;
  wrong.probe(9);
  assert(!wrong.s.authenticated && wrong.s.outgoing.empty());
  Harness direct;
  direct.take(257);
  assert(!direct.rx(257, identity()));
  Harness other(true);
  other.take(257);
  auto wrong_address = identity();
  wrong_address[11] = 'A';
  assert(!other.rx(257, wrong_address));
  Harness unsupported(true);
  unsupported.take(257);
  auto wrong_firmware = identity();
  wrong_firmware[wrong_firmware.size() - 10] = 0;
  assert(!unsupported.rx(257, wrong_firmware));
  Harness incomplete(true);
  incomplete.take(257);
  auto no_factory = identity();
  no_factory.resize(no_factory.size() - 5);
  assert(!incomplete.rx(257, no_factory));
  Harness fresh(true);
  fresh.take(257);
  assert(!fresh.rx(257, identity(1)));
  Harness pair(true);
  pair.take(257);
  assert(pair.rx(257, identity()));
  pair.take(273);
  assert(pair.rx(273, {1, 24, 0, 2, 0, 1}));
  pair.take(275);
  assert(pair.rx(275) && pair.s.paired);
  pair.take(272);
  Harness normal;
  normal.fetch();
  normal.take(277);
  assert(normal.rx(277));
  normal.take(272);
  assert(normal.rx(272));
  Harness empty;
  assert(empty.job.queue(std::string(32, 'e'), screen, 0));
  empty.probe();
  empty.take(273);
  assert(empty.rx(273, {1, 24, 0, 2, 0, 2}));
  empty.take(271);
  assert(empty.rx(271, {1, 21, 0, 7, 0, 1, 0, 0, 0, 1, 0}));
  empty.take(271);
  Buffer unknown;
  field(unknown, 278, meta(202, 2));
  field(unknown, 279, {0, 0, 0, 64, 0, 1, 0, 0});
  assert(empty.rx(271, unknown));
  assert(empty.rx(271, {1, 0, 0, 0}));
  assert(empty.job.status == "mismatch");
  empty.take(277);
  Harness write;
  assert(write.job.queue(std::string(32, 'd'), screen, 0));
  write.fetch();
  write.take(1292);
  assert(write.rx(1292));
  assert(write.job.status == "ack");
  write.take(277);
  Harness partial;
  const std::string settings = "01010d000601120002017b01010d000a01120002017d01000000" + screen;
  assert(partial.job.queue(std::string(32, 'b'), settings, 0));
  partial.fetch();
  partial.take(269);
  partial.take(269);
  assert(partial.rx(269));
  partial.take(1292);
  partial.job.dropped();
  assert(partial.job.status == "uncertain");
  std::puts(
      "PASS Body Smart retries, error handling, stream, profiles, pairing guard, sync, settings and "
      "interruption");
}
