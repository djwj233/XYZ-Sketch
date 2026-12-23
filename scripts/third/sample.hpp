#pragma once
#include "../../algorithms/common30.hpp"
#include "../stable_random.hpp"
#include <random>
#include <unordered_set>

// Match the historical balanced sampler. This bound is not the protocol key limit.
inline figure2::Dataset sample_pairs(uint32_t d, uint64_t seed) {
    std::mt19937_64 rng(seed);
    std::unordered_set<uint32_t> keys;
    keys.reserve(2*d);
    figure2::Dataset data;
    data.d = d;
    while (keys.size() < d) {
        auto key = uint32_t(xyz_inputs::UniformInclusive(rng,998244351)+1);
        if (keys.insert(key).second)
            (keys.size()<=d/2 ? data.alice : data.bob).push_back(key);
    }
    data.alice_only = data.alice;
    data.bob_only = data.bob;
    std::sort(data.alice_only.begin(), data.alice_only.end());
    std::sort(data.bob_only.begin(), data.bob_only.end());
    return data;
}
