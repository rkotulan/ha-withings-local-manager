#pragma once
#include "esphome/core/component.h"
#include "esphome/core/hal.h"
#include "transaction.h"
#include <functional>
namespace esphome::withings_manager {
class Manager : public Component {
 public:
  Transaction job;
  std::function<void()> pair;
  void set_access(const std::string &v){access_=v;}
  void setup() override {
    this->set_interval(1000,[this](){
      job.tick(millis());
      if(pairing_ && uint32_t(millis()-started_)>90000)paired(false);
    });
  }
  void request_pin(){pin_=-1;waiting_=true;}
  int pin() const {return pin_;}
  void clear_pin(){pin_=-1;waiting_=false;}
  void paired(bool success){
    clear_pin();
    if(pairing_) pair_state_=success?"paired":"pair_failed";
    pairing_=false;
  }
  std::string call(const std::string &access,const std::string &op,const std::string &id,const std::string &arg) {
    if(access_.empty() || access!=access_)return "denied";
    job.tick(millis());
    if(op=="queue"){
      if(pairing_ || waiting_ || !job.queue(id,arg,millis()))return "rejected";
    }else if(op=="cancel") job.cancel(id);
    else if(op=="pair"){
      if(!pair || job.busy() || pairing_ || waiting_)return "busy";
      pairing_=true;started_=millis();pair_state_="pairing";pair();
    }else if(op=="pin"){
      if(!waiting_ || arg.size()!=6)return "no_pin";
      int n=0;
      for(char c:arg){if(c<'0'||c>'9')return "no_pin"; n=n*10+c-'0';}
      pin_=n;
    }else if(op!="status")return "rejected";
    return job.ticket+"|"+job.status+"|"+(waiting_?"pin":pair_state_);
  }
 private:
  std::string access_,pair_state_="idle";
  int pin_=-1;
  bool waiting_=false,pairing_=false;
  uint32_t started_=0;
};
}  // namespace esphome::withings_manager
