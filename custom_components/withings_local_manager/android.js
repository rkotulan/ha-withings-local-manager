// Android BTSnoop reader. Dedicated local worker, no network or persistent storage.
"use strict";
const MAX_LOG = 64 * 1024 * 1024;
const MAX_ZIP = 512 * 1024 * 1024;
const ascii = new TextDecoder("utf-8", {fatal: true});
const be = (b, i) => b[i] * 256 + b[i + 1];
const le = (b, i) => b[i] + b[i + 1] * 256;
const long = (b, i) => be(b, i) * 65536 + be(b, i + 2);
const little = (b, i) => le(b, i) + le(b, i + 2) * 65536;
const check = (v, code = "capture_invalid") => { if (!v) throw Error(code); };
const slice = async (file, start, end) => {
  check(start >= 0 && end <= file.size && start <= end);
  return new Uint8Array(await file.slice(start, end).arrayBuffer());
};

// Read just the central directory and the Bluetooth logs, even in a large bugreport.
async function entries(file) {
  check(file.size <= MAX_ZIP, "capture_size");
  const tail = await slice(file, Math.max(0, file.size - 65557), file.size);
  let p = tail.length - 22;
  while (p >= 0 && (little(tail,p) !== 0x06054b50 || p+22+le(tail,p+20) !== tail.length)) p--;
  check(p >= 0 && !little(tail,p+4) && le(tail,p+8) === le(tail,p+10));
  const size = little(tail,p+12), start = little(tail,p+16);
  check(size <= 16*1024*1024 && start+size === file.size-tail.length+p, "capture_size");
  const dir = await slice(file,start,start+size), logs = [];
  let i = 0;
  for (let k=0; k<le(tail,p+10); k++) {
    check(i+46 <= size && little(dir,i) === 0x02014b50);
    const end = i+46+le(dir,i+28);
    check(end <= size);
    const name = new TextDecoder().decode(dir.subarray(i+46,end));
    if (/(?:^|\/)btsnoop_hci\.log(?:\.last)?$/i.test(name)) {
      const length = little(dir,i+24), packed = little(dir,i+20);
      if (length) {
        check(length <= MAX_LOG && packed <= MAX_LOG+65536 && logs.length < 2, "capture_size");
        check(!(le(dir,i+8)&1) && [0,8].includes(le(dir,i+10)));
        logs.push({length, packed, crc:little(dir,i+16), pos:little(dir,i+42),
                   method:le(dir,i+10), end:start, name});
      }
    }
    i = end+le(dir,i+30)+le(dir,i+32);
  }
  check(i === size);
  check(logs.length, "capture_missing");
  return logs;
}

async function unpack(file, entry) {
  const {pos, length, packed, method} = entry;
  const header = await slice(file,pos,pos+30);
  check(little(header,0) === 0x04034b50 && le(header,8) === method && !(le(header,6)&1));
  const end = pos+30+le(header,26), start = end+le(header,28);
  check(start+packed <= entry.end && ascii.decode(await slice(file,pos+30,end)) === entry.name);
  let stream = file.slice(start,start+packed).stream();
  if (method === 8) {
    try { stream = stream.pipeThrough(new DecompressionStream("deflate-raw")); }
    catch { throw Error("capture_zip"); }
  }
  const bytes = new Uint8Array(length), reader = stream.getReader();
  let at = 0;
  while (true) {
    const {value, done} = await reader.read();
    if (done) break;
    if (at+value.length > length) { await reader.cancel(); throw Error("capture_size"); }
    bytes.set(value,at);
    at += value.length;
  }
  const table = Uint32Array.from({length:256}, (_, n) => {
    for (let bit=0; bit<8; bit++) n = (n>>>1) ^ ((n&1) ? 0xedb88320 : 0);
    return n;
  });
  let crc = -1;
  for (const byte of bytes) crc = (crc>>>8) ^ table[(crc^byte)&255];
  check(at === length && (~crc>>>0) === entry.crc);
  return bytes;
}

function fields(data, visit) {
  for (let i=0; i<data.length;) {
    check(i+4 <= data.length);
    const type = be(data,i), n = be(data,i+2);
    i += 4;
    check(i+n <= data.length);
    visit(type,data.subarray(i,i+n),i+n === data.length);
    i += n;
  }
}

function identity(data) {
  let source;
  fields(data, (tag,v) => {
    if (tag !== 257) return;
    let pos = 4, address;
    for (let k=0; k<4; k++) {
      if (k===3) pos += 4;
      const end = pos+1+v[pos];
      check(end <= v.length);
      if (k===1) address = ascii.decode(v.subarray(pos+1,end)).replaceAll(":","").toUpperCase();
      pos = end;
    }
    check(!source && pos+12 === v.length && /^[A-F0-9]{12}$/.test(address));
    source = {identity:address.match(/../g).join(":"), firmware:long(v,pos+4)};
  });
  return source;
}

function users(parts) {
  let json = ascii.decode(parts);
  if (json.endsWith("\\0")) json = json.slice(0,-2);
  else if (json.endsWith("\0")) json = json.slice(0,-1);
  const doc = JSON.parse(json), rows = doc?.body?.sp?.users;
  check((doc.status === undefined || doc.status === 0) && Array.isArray(rows) && rows.length && rows.length <= 8);
  const result = new Map();
  for (const {id,fn,sn,bd,sx,ht,wt} of rows) {
    check(Number.isSafeInteger(id) && id > 0 && id < 0xffffffff && !result.has(id));
    check(typeof fn === "string" && fn.trim() && fn.length <= 40 && /^[A-Z0-9]{1,3}$/.test(sn) && typeof sn === "string");
    check(Number.isSafeInteger(bd) && [0,1].includes(sx) &&
          Number.isFinite(ht) && ht > 0 && ht <= 3 && Number.isFinite(wt) && wt > 0 && wt <= 200);
    // Never pass through unknown session fields, even in an error message.
    result.set(id, {id, fn:fn.trim(), sn, bd, sx, ht, wt, screens:[]});
  }
  return result;
}

const screenTypes = new Map([["66/11","weight"],["116/1","fat_mass"],
  ["54/16","muscle_mass"],["302/22","visceral_fat"],["118/3","heart_rate"]]);
function screen(rows, v) {
  check(v.length === 18 && !long(v,8) && !long(v,12) && v[17] === 1);
  const list = rows.get(long(v,4))?.screens;
  const kind = screenTypes.get(long(v,0)+"/"+v[16]);
  check(list && kind && !list.includes(kind) && (list.length || kind === "weight"), "capture_screen");
  list.push(kind);
}

// Stages 0/1: profile fragments / ACK. 2/3: screen fragments / ACK.
// Keep each connection and ATT characteristic independent.
function frame(s, rx, cmd, data, at, reports) {
  if (cmd === 257) {
    s.txn = null;
    s.source = rx ? identity(data) : null;
    return;
  }
  if (s.txn && (at < s.txn.at || at-s.txn.at > 120000)) s.txn = null;
  if (cmd !== 269 && cmd !== 1292) return;
  if (!rx && cmd === 269 && s.txn?.stage !== 0) {
    s.txn = {at, stage:0, chunks:[], length:0};
  }
  const t = s.txn;
  if (!t) return;
  check(cmd === (t.stage < 2 ? 269 : 1292) && rx === !!(t.stage%2));
  if (rx) {
    check(!data.length || (data.length === 4 && long(data,0) === 0x01000000));
    if (t.stage === 1) { t.stage = 2; return; }
    check([...t.rows.values()].every(p => p.screens.length > 0));
    reports.push({at:t.at, identity:s.source?.identity || "", firmware:s.source?.firmware || 0,
                  users:[...t.rows.values()]});
    s.txn = null;
    return;
  }
  fields(data, (tag,v,last) => {
    if (tag === 256) {
      check(last && v.length === 0);
      if (cmd === 269) {
        const joined = new Uint8Array(t.length);
        let offset = 0;
        for (const c of t.chunks) { joined.set(c,offset); offset += c.length; }
        t.rows = users(joined);
        t.chunks = [];
      }
      t.stage++;
    } else if (cmd === 269) {
      check(tag === 274 && v.length > 1 && v[0] === v.length-1);
      t.length += v[0];
      check(t.length <= 65536 && t.chunks.length < 2048);
      t.chunks.push(v.subarray(1));
    } else {
      check(tag === 1302);
      screen(t.rows, v);
    }
  });
}

function parseSnoop(raw) {
  const dv = new DataView(raw.buffer, raw.byteOffset, raw.byteLength);
  check(ascii.decode(raw.subarray(0,8)) === "btsnoop\0" && long(raw,8) === 1 && long(raw,12) === 1002);
  const channels = new Map(), pending = new Map(), reports = [];
  let problem = "capture_incomplete";
  function reset(conn) {
    for (const [k,s] of channels) if (s.conn === conn) channels.delete(k);
    pending.delete(conn*2);
    pending.delete(conn*2+1);
  }
  function att(conn,rx,b,at) {
    if (b.length < 4 || !(rx ? [27,29] : [18,82]).includes(b[0])) return;
    const key = conn*65536 + le(b,1), dir = rx ? "rx" : "tx";
    let s = channels.get(key), bytes = b.subarray(3);
    if (!s) {
      if (bytes[0] !== 1 || channels.size >= 256) return;
      s = {conn};
      channels.set(key,s);
    }
    if (s[dir]) {
      const buf = new Uint8Array(s[dir].length+bytes.length);
      buf.set(s[dir]); buf.set(bytes,s[dir].length);
      bytes = buf;
      s[dir] = null;
    }
    try {
      while (bytes.length) {
        check(bytes[0] === 1);
        const length = be(bytes,3)+5;
        if (bytes.length < 5 || bytes.length < length) {
          check(bytes.length < 5 || length <= 8197);
          s[dir] = bytes.slice();
          break;
        }
        check(length <= 8197);
        frame(s, rx, be(bytes,1), bytes.subarray(5,length), at, reports);
        bytes = bytes.subarray(length);
      }
    } catch (e) {
      if (e.message === "capture_screen") problem = e.message;
      // Discard the partial transaction, never forget a known source because
      // an unrelated frame was malformed on this same ATT channel.
      if (s.source) channels.set(key, {conn, source:s.source});
      else channels.delete(key);
    }
  }
  function acl(rx,b,at) {
    if (b.length < 4) return;
    const h = le(b,0), conn = h&4095, key = conn*2+Number(rx);
    if (b.length !== le(b,2)+4) return reset(conn);
    const a = b.subarray(4);
    if (((h>>12)&3) !== 1) {
      if (pending.has(key)) reset(conn);
      if (a.length < 4 || le(a,2) !== 4) return;
      if (le(a,0) > 1024 || le(a,0) < a.length-4) return reset(conn);
      pending.set(key, {body:new Uint8Array(le(a,0)), at:0});
    }
    const p = pending.get(key);
    if (!p) return;
    const part = ((h>>12)&3) === 1 ? a : a.subarray(4);
    if (p.at+part.length > p.body.length) return reset(conn);
    p.body.set(part,p.at);
    p.at += part.length;
    if (p.at === p.body.length) {
      pending.delete(key);
      att(conn,rx,p.body,at);
    }
  }
  for (let i=16; i<raw.length;) {
    check(i+24 <= raw.length);
    const n = long(raw,i+4), h4 = raw[i+24];
    check(n >= 1 && i+24+n <= raw.length);
    const at = Number((dv.getBigUint64(i+16)-0x00dcddb30f2f8000n)/1000n);
    const b = raw.subarray(i+25,i+24+n);
    if (h4 === 4 && b.length >= 5 && b[0] === 5) reset(le(b,3)&4095);
    if (h4 === 4 && b.length >= 6 && b[0] === 62 && [1,10].includes(b[2]) && b[3] === 0)
      reset(le(b,4)&4095);
    if (h4 === 2) {
      if (long(raw,i) !== n) { if (b.length >= 2) reset(le(b,0)&4095); }
      else acl(Boolean(long(raw,i+8)&1),b,at);
    }
    check(reports.length <= 64, "capture_size");
    i += 24+n;
  }
  return {reports,problem};
}

async function readCapture(file) {
  check(file?.size > 16);
  const zip = little(await slice(file,0,4),0) === 0x04034b50;
  if (!zip) check(file.size <= MAX_LOG, "capture_size");
  const list = zip ? await entries(file) : [null];
  const reports = [];
  let problem = "capture_incomplete";
  for (const entry of list) {
    const raw = entry ? await unpack(file,entry) : await slice(file,0,file.size);
    try {
      const parsed = parseSnoop(raw);
      reports.push(...parsed.reports);
      if (parsed.problem === "capture_screen") problem = parsed.problem;
    } finally { raw.fill(0); }
  }
  check(reports.length, problem);
  return reports.sort((a,b) => b.at-a.at);
}

self.onmessage = async ({data}) => {
  try { self.postMessage({reports:await readCapture(data)}); }
  catch (e) {
    const allowed = ["capture_missing","capture_incomplete","capture_size","capture_screen","capture_zip"];
    self.postMessage({error:allowed.includes(e.message) ? e.message : "capture_invalid"});
  }
};
