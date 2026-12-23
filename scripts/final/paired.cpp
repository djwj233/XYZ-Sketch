// Use both released decoders. Difference-only inputs estimate recovery only.
#define main archived_entry
#include "../../algorithms/XYZ-Sketch-optimized/src/xyz_gf230_engine.cpp"
#undef main
#include "../../algorithms/baselines/iblt-compact/iblt.h"
#include "../stable_random.hpp"

std::string recover(const figure2::Dataset& input, int budget,int degree,int windows,uint64_t seed){
    auto create=[&](){
        if(windows) return std::make_unique<IBLT>(budget,degree,windows,seed);
        return std::make_unique<IBLT>(budget,0);
    };
    auto alice=create(),bob=create(),rx=create();
    for(auto x:input.alice)alice->insert(x,{});
    for(auto x:input.bob)bob->insert(x,{});
    rx->deserialize_compact(alice->serialize_compact());
    auto residual=*rx-*bob;
    std::set<std::pair<uint64_t,std::vector<uint8_t>>> pos,neg;
    if(!residual.listEntries(pos,neg))return "decode_failed";
    std::vector<uint32_t> a,b;
    for(const auto& e:pos)a.push_back(e.first);
    for(const auto& e:neg)b.push_back(e.first);
    return figure2::ExactDirected(a,b,input)?"success":"wrong_output";
}

int main(int argc,char** argv){
    if(argc!=10)return 2;
    int d=std::stoi(argv[1]),na=std::stoi(argv[2]),m=std::stoi(argv[3]),windows=std::stoi(argv[4]);
    double a=std::stod(argv[5]);
    int budget=std::stoi(argv[6]),sc=std::stoi(argv[7]),degree=std::stoi(argv[8]),length=std::stoi(argv[9]);
    configured_k=2; configured_ell=6; configured_mode="circular";
    uint64_t seed,decoder; uint32_t salt;
    while(std::cin>>seed>>decoder>>salt){
        std::mt19937_64 gen(seed);
        std::unordered_set<uint32_t> unique;
        unique.reserve(d*2);
        figure2::Dataset x{}; x.d=d; x.full=false;
        while(int(unique.size())<d){
            auto key=uint32_t(xyz_inputs::UniformInclusive(gen,998244351)+1);
            if(unique.insert(key).second)(int(unique.size())<=na?x.alice:x.bob).push_back(key);
        }
        x.alice_only=x.alice; x.bob_only=x.bob;
        std::sort(x.alice_only.begin(),x.alice_only.end());
        std::sort(x.bob_only.begin(),x.bob_only.end());
        Hashing::placement_salt=salt;
        auto xyz=[&](int cells){
            auto r=Run(x,cells,a,windows,decoder);
            if(r.total_payload_bits!=184ULL*cells)throw std::runtime_error("invalid length");
            return r.failure;
        };
        std::cout<<xyz(m);
        if(!salt){
            std::cout<<','<<recover(x,budget,4,0,0)<<','<<recover(x,sc,degree,length,decoder);
            if(d==300 && na==150)std::cout<<','<<xyz(64)<<','<<recover(x,462,degree,length,decoder);
        }
        std::cout<<std::endl;
    }
}
