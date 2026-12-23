#define main xyz_standalone
#include "../../algorithms/XYZ-Sketch-optimized/src/xyz_gf230_engine.cpp"
#undef main
#include "sample.hpp"

int main(int argc,char** argv) {
    if (argc!=2) return 2;
    const int d=std::stoi(argv[1]);
    struct Config {
        std::string label,mode;
        int k,ell,m,z;
        double a;
    };
    std::vector<Config> configs;
    Config c;
    while (std::cin >> c.label && c.label!="END") {
        if (!(std::cin >> c.mode >> c.k >> c.ell >> c.m >> c.z >> c.a)) return 2;
        configs.push_back(c);
    }
    uint64_t id,keys,decoder;
    while (std::cin >> id >> keys >> decoder) {
        auto x=sample_pairs(d,keys);
        for (auto& q : configs) {
            configured_k=q.k;
            configured_ell=q.ell;
            configured_mode=q.mode;
            for (int j=0;j<=1;++j) {
                int m=q.m<<j;
                DecodeWork w(m,q.k,d);
                auto r=Run(x,m,q.a,q.z,decoder,d,&w);
                if (r.total_payload_bits%8) throw std::runtime_error("fractional bytes");
                std::cout << d << ',' << id << ',' << keys << ',' << decoder << ',' << q.label << ','
                    << j << ',' << r.failure << ',' << r.total_payload_bits/8 << ','
                    << w.steps << ',' << w.items << ',' << w.stop << '\n';
                if (r.failure!="decode_failed") break;
            }
        }
    }
}
