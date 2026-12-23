// One timed path for XYZ, the four-location IBLT and spatially coupled IBLT.
#include "key_table.hpp"
#define main standalone_xyz_main
#include "../XYZ-Sketch-optimized/src/xyz_gf230_engine.cpp"
#undef main

namespace matched {
using figure2::ThreadCpuSeconds;
struct Config {
    bool xyz;
    uint32_t resource,degree,windows;
    double alpha;
    uint64_t seed,limit;
};

struct XYZ {
    XYZSketch data;
    explicit XYZ(const Config& c) {
        configured_k=c.degree;
        configured_ell=6;
        configured_mode="circular";
        tool::init(96);
        tool::Pinit(96);
        Configure(c.resource,c.alpha,c.windows);
        data.init();
    }
    explicit XYZ(XYZSketch&& x):data(std::move(x)){}
    size_t size() const{return data.B.size();}
    void update(const Keys& keys){Update(data,keys);}
    Bytes pack(uint64_t& bits) const {
        bits=CellBits()*size();
        return PackSketch(data);
    }
    static XYZ parse(const Config& c,const Bytes& bytes){
        return XYZ(ParseSketch(bytes,c.resource));
    }
    XYZ subtract(const XYZ& b) const {return XYZ(data-b.data);}
    void start(uint64_t seed){SeedDecoder(seed);}
    bool visit(uint32_t i,DecodeWork& work,Queue& q,Keys& a,Keys& b){
        auto candidate=data.PureCellVerify(i);
        if(candidate.index()==0) return true;
        const auto& out=std::get<1>(candidate);
        if(!work.charge(out.first.size(),out.second.size())) return false;
        auto push=[&](int j){q.push(j);};
        for(auto x:out.first){data.ExtractTo(x,0,push);a.push_back(x);}
        for(auto x:out.second){data.ExtractTo(x,1,push);b.push_back(x);}
        return true;
    }
    bool empty() const {
        for(const auto& e:data.B) if(e.c || !(e.p==plv({1}))) return false;
        return true;
    }
    Bytes canonical() const {return PackSketch(data);}
};
struct IBLT {
    Table data;
    explicit IBLT(const Config& c):data(c.resource,c.degree,c.windows,c.seed){}
    explicit IBLT(Table&& t):data(std::move(t)){}
    size_t size() const{return data.size;}
    void update(const Keys& keys){data.update(keys);}
    Bytes pack(uint64_t& bits) const {return data.pack(bits);}
    static IBLT parse(const Config& c,const Bytes& bytes){
        IBLT t(c);
        t.data.parse(bytes);
        return t;
    }
    IBLT subtract(const IBLT& b) const{return IBLT(data.subtract(b.data));}
    void start(uint64_t){}
    bool visit(uint32_t i,DecodeWork& work,Queue& q,Keys& a,Keys& b) {
        const auto entry=data.cells[i];
        if(entry.count!=1 && entry.count!=-1)return true;
        const Prepared h(entry.key);
        if(h.hash(11)!=entry.check) return true;
        auto indices=data.locations(entry.key,h);
        if(std::find(indices.begin(),indices.end(),i)==indices.end())return true;
        if(!work.charge(1,0)) return false;
        (entry.count==1?a:b).push_back(entry.key);
        for(auto j:indices){
            data.cells[j].apply(-entry.count,entry.key,entry.check);
            q.push(j);
        }
        return true;
    }
    bool empty() const {
        for(auto& e:data.cells) if(!e.empty())return false;
        return true;
    }
    Bytes canonical() const {return data.canonical();}
};

template<class Sketch>
bool peel(Sketch& residual,uint64_t seed,DecodeWork& work,Keys& a,Keys& b) {
    residual.start(seed);
    Queue q(residual.size());
    while(q.count) {
        if(!work.next_step() || !residual.visit(q.pop(),work,q,a,b))return false;
    }
    return residual.empty();
}

// Take consecutive timestamps, so that all allocation inside a phase is charged.
// Initial table construction is separate. All audit work follows the final stamp.
template<class Sketch>
void measure(const figure2::Dataset& input,const Config& c,const std::string& name) {
    figure2::EngineResult r;
    r.algorithm=name;
    auto t0=ThreadCpuSeconds();
    Sketch alice(c),bob(c);
    auto t1=ThreadCpuSeconds();
    alice.update(input.alice);
    auto t2=ThreadCpuSeconds();
    bob.update(input.bob);
    auto t3=ThreadCpuSeconds();
    auto bytes=alice.pack(r.logical_state_bits);
    auto t4=ThreadCpuSeconds();
    auto copy=bytes;
    auto t5=ThreadCpuSeconds();
    auto received=Sketch::parse(c,copy);
    auto t6=ThreadCpuSeconds();
    auto residual=received.subtract(bob);
    auto t7=ThreadCpuSeconds();
    Keys a,b;
    DecodeWork work(residual.size(),c.degree,c.limit);
    bool ok=peel(residual,c.seed,work,a,b);
    auto t8=ThreadCpuSeconds();
    bool valid=ok && figure2::CanonicalizeDirected(a,b);
    auto t9=ThreadCpuSeconds();
    r.update_alice_cpu=t2-t1;
    r.update_bob_cpu=t3-t2;
    r.sender_cpu=t4-t3;
    r.transfer_cpu=t5-t4;
    r.receiver_cpu=t9-t5;
    r.success=valid && figure2::CompareGroundTruthAfterTimer(a,b,input,true);
    r.failure=r.success?"success":(!ok?"decode_failed":(valid?"wrong_output":"invalid"));
    if(!ok){a.clear();b.clear();}
    r.alice_output_sha256=figure2::VectorSha256(a);
    r.bob_output_sha256=figure2::VectorSha256(b);
    r.residual_sha256=figure2::Sha256(received.subtract(bob).canonical());
    r.payload_sha256=figure2::Sha256(bytes);
    r.state_bits=r.total_payload_bits=8*bytes.size();
    figure2::ValidatePackedState(bytes,r.logical_state_bits);
    if(received.canonical()!=alice.canonical())throw std::runtime_error("roundtrip differs");
    figure2::PrintResult(r);
    std::cerr << std::setprecision(17)
        << "{\"setup\":" << t1-t0 << ",\"parse\":" << t6-t5 << ",\"subtract\":" << t7-t6
        << ",\"peel\":" << t8-t7 << ",\"normalize\":" << t9-t8 << ",\"cells\":" << residual.size()
        << ",\"limit\":" << c.limit << ",\"steps\":" << work.steps << ",\"items\":" << work.items
        << ",\"stop\":\"" << work.stop << "\"}\n";
}
}

#ifndef MATCHED_TEST
int main(int argc,char** argv){
    try {
        if(argc!=9)throw std::invalid_argument("usage: matched input method resource k z a seed limit|auto");
        std::string method=argv[2];
        auto data=figure2::ReadDataset(argv[1]);
        auto number=[](const char* s){
            auto v=std::stoull(s);
            if(v>100000000)throw std::invalid_argument("resource out of range");
            return uint32_t(v);
        };
        matched::Config c{method=="xyz",number(argv[3]),number(argv[4]),number(argv[5]),std::stod(argv[6]),
                          std::stoull(argv[7]),0};
        if(!c.resource || c.windows>=c.resource || (c.xyz && (c.degree!=2 || !c.windows || !(c.alpha>0 && c.alpha<1)))
            || (method=="iblt_sc" && !c.windows) || (method=="external_iblt" && c.windows))
            throw std::invalid_argument("invalid profile");
        uint64_t cells=c.windows?c.resource:((c.resource+c.resource/2+3)/4)*4;
        c.limit=std::string(argv[8])=="auto" ? cells*(c.xyz?6:1) : std::stoull(argv[8]);
        if(c.xyz) matched::measure<matched::XYZ>(data,c,method);
        else if(method=="iblt_sc" || method=="external_iblt") matched::measure<matched::IBLT>(data,c,method);
        else throw std::invalid_argument("bad method");
        return 0;
    } catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
}
#endif
