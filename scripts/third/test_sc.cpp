#include "sample.hpp"
#include "../../algorithms/baselines/iblt-compact/iblt.h"
#include <cassert>
#include <iostream>

using Entries = std::set<std::pair<uint64_t,std::vector<uint8_t>>>;

int main() {
    using namespace figure2;
    assert(ValidKey(1) && ValidKey(998244353) && ValidKey((1U<<30)-1));
    assert(!ValidKey(0) && !ValidKey(1U<<30));
    std::vector<uint32_t> x{1}, y{1}, z{1,1};
    assert(!CanonicalizeDirected(x,y) && !CanonicalizeDirected(x,z));
    for (unsigned seed=1;seed<=100;++seed) {
        const int d=seed%2 ? 100 : 0;
        auto data=sample_pairs(d,seed);
        IBLT a(261,5,4,seed), b(a), received(a);
        for (auto key : data.alice) a.insert(key,{});
        for (auto key : data.bob) b.insert(key,{});
        uint64_t bits;
        auto wire=a.serialize_compact(&bits);
        ValidatePackedState(wire,bits);
        received.deserialize_compact(wire);
        assert(a.serialize_canonical()==received.serialize_canonical());
        auto residual=received-b;
        for (bool queue : {false,true}) {
            Entries p,n;
            IBLT::Work w;
            bool ok=residual.listEntries(p,n,queue,d,&w);
            assert(ok && !w.stopped && w.peeled==d);
            assert(w.queue_bytes==(queue?261*5:0));
            assert(w.visits>=261 && (!queue || w.visits<=261+5*d));
            std::vector<uint32_t> u,v;
            for (auto& kv:p) u.push_back(kv.first);
            for (auto& kv:n) v.push_back(kv.first);
            assert(ExactDirected(u,v,data));
            if (d) {
                p.clear(); n.clear();
                assert(!residual.listEntries(p,n,queue,d-1,&w));
                assert(w.stopped && w.peeled==d-1 && p.size()+n.size()==d-1);
            }
        }
    }
    // A single-cell bottleneck: neither schedule may accept an unpeelable table.
    IBLT tiny(2,3,1,123);
    for (int i=1;i<=200;++i) tiny.insert(i,{});
    for (bool queue : {false,true}) {
        Entries p,n;
        IBLT::Work work;
        assert(!tiny.listEntries(p,n,queue,200,&work));
        assert(work.visits==2 && !work.stopped);
    }
    IBLT standard(70,0);
    assert(standard.compact_bits()==32);
    std::cout << "SC controls passed for " << IBLT::sc_bits << " bits\n";
}
