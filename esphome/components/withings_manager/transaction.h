#pragma once
#include <cstdint>
#include <string>
#include <vector>
#include <utility>

namespace esphome::withings_manager {
using Bytes = std::vector<uint8_t>;
inline uint16_t u16(const uint8_t *p) {return (uint16_t(p[0])<<8)|p[1];}
struct Packet {uint16_t cmd; Bytes body;};

// Only the two settings commands are allowed. Each group ends exactly once.
inline bool decode(const std::string &hex, std::vector<Packet> &out) {
  if (hex.empty() || hex.size()>12288 || hex.size()%2) return false;
  Bytes b;
  b.reserve(hex.size()/2);
  unsigned v=0;
  for (size_t i=0;i<hex.size();++i) {
    const char c=hex[i];
    if (c>='0'&&c<='9') v=v*16+c-'0';
    else if(c>='a'&&c<='f') v=v*16+10+c-'a';
    else return false;
    if(i%2){b.push_back(v);v=0;}
  }
  std::vector<Packet> result;
  bool end=false;
  unsigned previous=0, items=0;
  for(size_t i=0;i<b.size();) {
    if(i+5>b.size() || b[i]!=1) return false;
    unsigned cmd=u16(&b[i+1]), n=u16(&b[i+3]);i+=5;
    if ((cmd!=269 && cmd!=1292) || n<4 || n>187 || i+n>b.size()) return false;
    if(previous && (end ? !(previous==269 && cmd==1292) : cmd!=previous))return false;
    if(end)items=0;
    previous=cmd;end=false;
    const auto stop=i+n;
    result.push_back({uint16_t(cmd),Bytes(b.begin()+i,b.begin()+stop)});
    while(i<stop) {
      if(i+4>stop)return false;
      unsigned t=u16(&b[i]),len=u16(&b[i+2]);i+=4;
      if(i+len>stop)return false;
      if(t==256){
        if(len || i!=stop || !items)return false;
        end=true;
      }else if(cmd==269){
        if(t!=274 || len<2 || len>65 || b[i]!=len-1 || ++items>64)return false;
      }else{
        if(t!=1302 || len!=18 || ++items>40)return false;
        unsigned screen=u16(&b[i+2]);
        if(u16(&b[i]) || b[i+17]!=1 || !((screen==66 && b[i+16]==11) ||
           (screen==116 && b[i+16]==1) || (screen==54 && b[i+16]==16) ||
           (screen==302 && b[i+16]==22) || (screen==118 && b[i+16]==3)))return false;
      }
      i+=len;
    }
  }
  if(!end || previous!=1292)return false;
  out=std::move(result);
  return true;
}

class Transaction {
 public:
  std::string ticket, status="idle";
  bool busy() const { return status=="queued" || status=="sending"; }
  void tick(uint32_t now) {
    if(status=="queued" && uint32_t(now-queued_at_)>=180000) finish("expired");
  }
  bool queue(const std::string &id,const std::string &payload,uint32_t now) {
    tick(now);
    if(busy() || id.size()!=32 || id==ticket || !decode(payload,frames_))return false;
    ticket=id;status="queued";queued_at_=now;pos_=0;return true;
  }
  void cancel(const std::string &id) {
    if(status=="queued" && id==ticket)finish("cancelled");
  }
  bool start(uint32_t now,bool supported,bool known_user) {
    tick(now);
    if(status!="queued")return false;
    if(!supported || !known_user){finish("mismatch");return false;}
    status="sending";return true;
  }
  bool sending() const {return status=="sending";}
  const Packet &packet() const {return frames_[pos_];}
  bool more_chunks() const {
    return sending() && pos_+1<frames_.size() && packet().cmd==frames_[pos_+1].cmd;
  }
  bool advance_chunk() {
    if(!more_chunks())return false;
    ++pos_;return true;
  }
  bool acknowledge(uint16_t cmd,const Bytes &payload) {
    if(!sending())return false;
    if(more_chunks() || packet().cmd!=cmd || (!payload.empty() && payload!=Bytes{1,0,0,0})){
      finish("uncertain");return false;
    }
    if(++pos_==frames_.size())finish("ack");
    return true;
  }
  void dropped(){if(sending())finish("uncertain");}
 private:
  void finish(const char *state){status=state;frames_.clear();pos_=0;}
  std::vector<Packet> frames_;
  size_t pos_=0;
  uint32_t queued_at_=0;
};
}  // namespace esphome::withings_manager
