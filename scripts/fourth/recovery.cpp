// Difference-only validation through exactly the same wire format and peeling loop.
#define MATCHED_TEST
#include "../../algorithms/matched/runner.cpp"
#include "../third/sample.hpp"

template<class Sketch>
std::string recover(const figure2::Dataset& x,const matched::Config& c) {
    Sketch a(c),b(c);
    a.update(x.alice);
    b.update(x.bob);
    uint64_t bits=0;
    auto message=a.pack(bits);
    auto copy=Sketch::parse(c,message);
    if(copy.canonical()!=a.canonical())throw std::runtime_error("roundtrip");
    auto r=copy.subtract(b);
    matched::Keys pos,neg;
    DecodeWork w(r.size(),c.degree,c.limit);
    bool ok=matched::peel(r,c.seed,w,pos,neg);
    if(std::string(w.stop)!="none")throw std::runtime_error("work limit");
    if(!ok)return "decode_failed";
    if(!figure2::CanonicalizeDirected(pos,neg) || pos!=x.alice_only || neg!=x.bob_only)
        throw std::runtime_error("incorrect recovery");
    return "success";
}
int main(){
    uint32_t d,i;
    uint64_t input,decoder;
    while(std::cin>>d>>i>>input>>decoder){
        auto x=sample_pairs(d,input);
        std::cout<<d<<','<<i;
        for(int j=0;j<3;j++){
            matched::Config c{j==0,0,0,0,0,decoder,d};
            if(!(std::cin>>c.resource>>c.degree>>c.windows>>c.alpha))return 2;
            auto status=j==0?recover<matched::XYZ>(x,c):recover<matched::IBLT>(x,c);
            std::cout<<','<<status;
        }
        std::cout<<'\n';
    }
}
