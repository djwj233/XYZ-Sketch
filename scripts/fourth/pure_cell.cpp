// Return 1 if a valid three-element cell fails verification or recovery.
#include "XYZSketch.h"

int main() {
    tool::init(64);
    tool::Pinit(64);
    l = d = 3;
    const std::vector<int> roots{1, 559537994, 559537995};
    if (FieldMultiply(roots[1], roots[2]) != 1 || (roots[1]^roots[2]) != 1) return 2;
    // In GF(2^30) the product of the three linear factors is Z^3 + 1.
    const auto product = PolynomialFromRoots(roots);
    if (!(product == plv({1,0,0,1}))) return 2;
    bool passed = true;
    for (int mode = 0; mode < 2; ++mode) {
        k = mode ? 2 : 3;
        M = mode ? 8 : 2;
        Hashing::SetHashMode(mode ? Hashing::CIRCULAR : Hashing::NAIVE);
        Hashing::SetCircularA(mode ? 0.7829340825141562 : 0.);
        Hashing::SetDedupHashes(true);
        Hashing::HashingInit(mode ? 1 : 0);
        for (int sign : {1,-1}) {
            const auto empty = Encode({});
            const auto nonempty = Encode(roots);
            auto alice = sign == 1 ? nonempty : empty;
            auto residual = to_sketch(alice.to_bitstring()) - (sign == 1 ? empty : nonempty);
            auto correct = [&](const auto& pair) {
                return (sign == 1 ? pair.first : pair.second) == roots &&
                       (sign == 1 ? pair.second : pair.first).empty();
            };
            int full = 0, verified = 0;
            for (int i=0; i<M; ++i) {
                if (residual[i].c != (sign == 1 ? 3 : 4)) continue;
                if (!(residual[i].p == plv({1}))) return 2;
                ++full;
                const auto candidate = residual.PureCellVerify(i);
                if (candidate.index() == 1 && correct(std::get<1>(candidate))) ++verified;
            }
            const auto out = residual.DecodeBounded(d);
            const bool recovered = out.index() == 0 && correct(std::get<0>(out));
            std::cout << "k=" << k << " M=" << M << " z=" << mode << " m=" << sign*3
                      << " verified=" << verified << "/" << full << " recovered=" << recovered << '\n';
            if (!full || verified != full || !recovered) passed = false;
        }
    }
    return passed ? 0 : 1;
}
