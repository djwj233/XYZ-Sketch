// Convert two sorted, deduplicated trie-index sets into an F2DS pair.
// Longer prefixes use a separate exact message shared by all three methods.
#include "../../algorithms/XYZ-Sketch-optimized/harness/common.hpp"
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <utility>
using namespace figure2;
using Keys = std::vector<uint64_t>;
using Bytes = std::vector<unsigned char>;
constexpr uint64_t LongStart = 1ULL<<29;

Keys read_keys(const char* path) {
    std::ifstream f(path, std::ios::binary);
    if (!f) throw std::runtime_error("cannot read snapshot");
    Bytes b((std::istreambuf_iterator<char>(f)), {});
    size_t p = 0;
    Keys v;
    while (p < b.size()) {
        auto x = ReadU64(b,p);
        if (!x || x >= (1ULL<<33) || (!v.empty() && x<=v.back()))
            throw std::runtime_error("keys must be valid, sorted and unique");
        v.push_back(x);
    }
    return v;
}

template<class T> std::vector<T> difference(const std::vector<T>& a, const std::vector<T>& b) {
    std::vector<T> v;
    std::set_difference(a.begin(),a.end(),b.begin(),b.end(),std::back_inserter(v));
    return v;
}

void split_keys(const Keys& keys, std::vector<uint32_t>& short_keys, Keys& tail) {
    auto cut = std::lower_bound(keys.begin(),keys.end(),LongStart);
    short_keys.assign(keys.begin(),cut);
    tail.assign(cut,keys.end());
}

Bytes pack(const Keys& v) {
    Bytes wire;
    if (v.size()>UINT32_MAX) throw std::runtime_error("too many keys");
    wire.reserve(4+5*v.size());
    AppendU32(wire,v.size());
    for (auto x:v) {
        wire.push_back(static_cast<unsigned char>(x>>32));
        AppendU32(wire,static_cast<uint32_t>(x));
    }
    return wire;
}

Keys unpack(const Bytes& wire) {
    size_t pos=0;
    auto count=ReadU32(wire,pos);
    if (wire.size()!=4+5ULL*count) throw std::runtime_error("bad tail length");
    Keys v;
    v.reserve(count);
    for (unsigned i=0;i<count;++i) {
        uint64_t high=wire[pos++];
        auto x=(high<<32)|ReadU32(wire,pos);
        if (high>1 || x<LongStart || (!v.empty() && x<=v.back())) throw std::runtime_error("bad key");
        v.push_back(x);
    }
    return v;
}

int main(int argc,char** argv) {
    if (argc!=4) throw std::invalid_argument("prefix_pair newer.keys older.keys output.bin");
    const auto newer=read_keys(argv[1]), older=read_keys(argv[2]);
    Dataset pair{};
    pair.full=true;
    Keys u,v;
    double start=ThreadCpuSeconds();
    split_keys(newer,pair.alice,u);
    split_keys(older,pair.bob,v);
    double partition=ThreadCpuSeconds()-start;
    start=ThreadCpuSeconds();
    const auto wire=pack(u);
    Bytes copy=wire;
    const auto recovered=unpack(copy);
    const auto u_only=difference(recovered,v), v_only=difference(v,recovered);
    double tail_decode=ThreadCpuSeconds()-start;
    pair.alice_only=difference(pair.alice,pair.bob);
    pair.bob_only=difference(pair.bob,pair.alice);
    Keys add(pair.alice_only.begin(),pair.alice_only.end()), remove(pair.bob_only.begin(),pair.bob_only.end());
    add.insert(add.end(),u_only.begin(),u_only.end());
    remove.insert(remove.end(),v_only.begin(),v_only.end());
    if (recovered!=u || add!=difference(newer,older) || remove!=difference(older,newer))
        throw std::runtime_error("prefix reconciliation mismatch");
    pair.d=pair.alice_only.size()+pair.bob_only.size();
    pair.hashes={VectorSha256(pair.alice),VectorSha256(pair.bob),
                 VectorSha256(pair.alice_only),VectorSha256(pair.bob_only)};
    WriteDataset(argv[3],pair);
    std::cout << std::setprecision(16) << "{\"n_new\":"<<newer.size()<<",\"n_old\":"<<older.size()
        <<",\"added\":"<<add.size()<<",\"removed\":"<<remove.size()<<",\"short_d\":"<<pair.d
        <<",\"d\":"<<add.size()+remove.size()<<",\"tail_bytes\":"<<wire.size()
        <<",\"partition_s\":"<<partition<<",\"tail_decode_s\":"<<tail_decode
        <<",\"tail_sha256\":\""<<Sha256(wire)<<"\"}\n";
}
