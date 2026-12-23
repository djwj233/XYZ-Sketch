#include "sample.hpp"
#include "../../algorithms/baselines/iblt-compact/iblt.h"

void check(const figure2::Dataset& x, uint64_t trial, uint64_t seed) {
    IBLT a(112000,5,24,seed), b(a), received(a);
    for (auto k : x.alice) a.insert(k,{});
    for (auto k : x.bob) b.insert(k,{});
    uint64_t logical;
    const auto msg = a.serialize_compact(&logical);
    figure2::ValidatePackedState(msg,logical);
    received.deserialize_compact(msg);
    if (received.serialize_canonical()!=a.serialize_canonical())
        throw std::runtime_error("IBLT compact round trip");
    const auto residual = received-b;
    for (bool queue : {false,true}) {
        // The sensitivity analysis changes width alone on the scan path.
        if (queue && IBLT::sc_bits!=32) continue;
        std::set<std::pair<uint64_t,std::vector<uint8_t>>> p,n;
        IBLT::Work work;
        bool decoded = residual.listEntries(p,n,queue,10ULL*x.d,&work);
        std::vector<uint32_t> u,v,overlap;
        for (const auto& kv : p) u.push_back(kv.first);
        for (const auto& kv : n) v.push_back(kv.first);
        bool canonical = figure2::CanonicalizeDirected(u,v);
        std::set_intersection(u.begin(),u.end(),v.begin(),v.end(),std::back_inserter(overlap));
        const char* result = work.stopped ? "work_stop" : !decoded ? "decode_failed" :
            !canonical ? "invalid" : u!=x.alice_only || v!=x.bob_only ? "wrong" : "success";
        std::cout << trial << ',' << IBLT::sc_bits << ',' << (queue?"queue":"scan") << ','
            << result << ',' << msg.size() << ',' << work.visits << ',' << work.peeled << ','
            << figure2::Sha256(msg) << ',' << figure2::VectorSha256(u) << ','
            << figure2::VectorSha256(v) << ',' << overlap.size() << ',' << logical << '\n';
    }
}

int main(int argc, char** argv) {
    if (argc==4) {
        check(figure2::ReadDataset(argv[1]),std::stoull(argv[2]),std::stoull(argv[3]));
        return 0;
    }
    if (argc!=1) return 2;
    uint64_t trial,keys,decoder;
    while (std::cin >> trial >> keys >> decoder)
        check(sample_pairs(100000,keys),trial,decoder);
    return 0;
}
