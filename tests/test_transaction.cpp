#include "../esphome/components/withings_manager/transaction.h"
#include <cassert>
#include <cstdio>
using namespace esphome::withings_manager;
int main() {
  const std::string ticket(32,'a');
  const std::string screen = "01050c001a05160012000000420000000100000000000000000b0101000000";
  const std::string users = "01010d000601120002017b01010d000a01120002017d01000000";
  Transaction t;
  assert(!t.queue(ticket,users,1));
  assert(!t.queue(ticket,screen+screen,1));
  assert(!t.queue(ticket,"0101130000"+screen,1));
  for (size_t i=0;i<screen.size();i++)assert(!t.queue(ticket,screen.substr(0,i),0));
  assert(t.queue(ticket,screen,0xfffffff0u));
  t.tick(180001);
  assert(t.status=="expired" && !t.start(180002,true,true));
  assert(!t.queue(ticket,screen,0));
  for(int variant=0;variant<7;++variant){
    Transaction q;
    assert(q.queue(ticket,users+screen,1));
    assert(!q.queue(std::string(32,'b'),screen,1));
    if(variant==0){q.cancel(ticket);assert(!q.busy());continue;}
    if(variant==1){assert(!q.start(2,false,true));continue;}
    if(variant==2){assert(!q.start(2,true,false));continue;}
    assert(q.start(2,true,true));
    assert(q.packet().cmd==269 && q.more_chunks());
    if(variant==3){assert(!q.acknowledge(269,{}));assert(q.status=="uncertain");continue;}
    assert(q.advance_chunk() && !q.more_chunks());
    assert(q.acknowledge(269,{}));
    assert(q.sending() && q.packet().cmd==1292);
    if(variant==4){q.dropped();assert(q.status=="uncertain");continue;}
    if(variant==5){assert(!q.acknowledge(256,{}));assert(q.status=="uncertain");continue;}
    assert(q.acknowledge(1292,{}));
    assert(q.status=="ack" && !q.busy());
  }
  std::puts("PASS transaction shape, expiry, cancellation, binding, two ACKs, partial failure and disconnect");
}
