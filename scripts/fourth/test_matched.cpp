#define MATCHED_TEST
#include "../../algorithms/matched/runner.cpp"
#include "../../algorithms/baselines/iblt-compact/iblt.h"
#include <random>

static void check(bool ok){if(!ok)throw std::runtime_error("matched regression");}
static void invalid(matched::Table table,const matched::Bytes& wire){
    try{table.parse(wire);}catch(const std::runtime_error&){return;}
    throw std::runtime_error("malformed wire accepted");
}
int main(){
    std::mt19937_64 random(4223);
    for(unsigned j=0;j<250;j++){
        unsigned n=100+random()%1200, zc=j%2?1+random()%(n-1):0, deg=zc?3+random()%5:4;
        uint64_t salt=random();
        matched::Table fast(n,deg,zc,salt);
        auto slow=zc?std::make_unique<IBLT>(n,deg,zc,salt):std::make_unique<IBLT>(n,0);
        matched::Keys keys{1,998244352,998244353,(1u<<30)-1};
        for(int i=0;i<400;i++)keys.push_back(1+random()%((1u<<30)-1));
        for(auto x:keys){
            auto idx=fast.locations(x,matched::Prepared(x));
            std::vector<size_t> sorted(idx.begin(),idx.end());
            std::sort(sorted.begin(),sorted.end());
            check(sorted==slow->placement(x));
            slow->insert(x,{});
        }
        fast.update(keys);
        uint64_t lhs,rhs;
        auto wire=fast.pack(lhs);
        check(wire==slow->serialize_compact(&rhs) && lhs==rhs);
        auto b=fast;
        b.parse(wire);
        check(b.canonical()==slow->serialize_canonical());
        b=fast.subtract(b);
        for(auto& cell:b.cells)check(cell.empty());
        auto corrupted=wire;
        corrupted.pop_back();
        invalid(b,corrupted);
        corrupted=wire;
        corrupted.push_back(0);
        invalid(b,corrupted);
        if(lhs%8){wire.back()|=1;invalid(b,wire);}
        matched::Config cfg{false,n,deg,zc,0,salt,1};
        for(int sign:{1,-1}){
            matched::IBLT a(cfg),other(cfg);
            (sign==1?a:other).update({998244353});
            auto residual=a.subtract(other);
            auto copy=residual;
            matched::Keys pos,neg;
            DecodeWork w(residual.size(),deg,1);
            check(matched::peel(residual,salt,w,pos,neg));
            check((sign==1?pos:neg)==matched::Keys{998244353} && (sign==1?neg:pos).empty());
            DecodeWork bound(copy.size(),deg,0);
            check(!matched::peel(copy,salt,bound,pos,neg) && std::string(bound.stop)!="none");
        }
        matched::IBLT dirty(cfg);
        dirty.data.cells.back().check=1;
        DecodeWork w(dirty.size(),deg,1);
        matched::Keys pos,neg;
        check(!matched::peel(dirty,salt,w,pos,neg));
    }
    std::cout<<"250 wire, placement, padding, work and residual comparisons passed\n";
}
