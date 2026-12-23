// Return 1 if a valid two-element cell fails verification or recovery.
#include "XYZSketch.h"

int main() {
    tool::init(1024);
    tool::Pinit(1024);
    k = l = d = 2;
    M = 4;
    Hashing::SetHashMode(Hashing::CIRCULAR);
    Hashing::SetCircularA(0.817172580537089);
    Hashing::SetDedupHashes(true);
    Hashing::HashingInit(1);
    const std::vector<int> roots{86583718, 911660635};
    if (!(PolynomialFromRoots(roots) == plv({1,0,1}))) return 2;

    auto a = Encode(roots), b = Encode({});
    for(int sign : {1,-1}) {
    auto residual = sign==1 ? to_sketch(a.to_bitstring()) - b : to_sketch(b.to_bitstring()) - a;
    auto correct=[&](const auto& pair) {
        return (sign==1?pair.first:pair.second)==roots && (sign==1?pair.second:pair.first).empty();
    };
    int full = 0, valid = 0;
    for(int i=0; i<M; ++i) {
        if (residual[i].c == 0) continue;
        if (residual[i].c != (sign==1?2:3) || !(residual[i].p == plv({1}))) return 2;
        ++full;
        const auto cell = residual.PureCellVerify(i);
        if (cell.index()==1 && correct(std::get<1>(cell))) ++valid;
    }
    const auto answer = residual.Decode();
    const bool exact = answer.index()==0 && correct(std::get<0>(answer));
    std::cout << "k=" << k << " verified=" << valid << "/" << full << " recovered=" << exact << '\n';
    if(!full || !exact || valid!=full)return 1;
    }
    return 0;
}
