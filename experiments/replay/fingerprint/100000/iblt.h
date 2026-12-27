#ifndef IBLT_H
#define IBLT_H

#include <inttypes.h>
#include <set>
#include <vector>

//
// Invertible Bloom Lookup Table implementation
// References:
//
// "What's the Difference? Efficient Set Reconciliation
// without Prior Context" by Eppstein, Goodrich, Uyeda and
// Varghese
//
// "Invertible Bloom Lookup Tables" by Goodrich and
// Mitzenmacher
//

class IBLT
{
public:
    IBLT(size_t _expectedNumEntries, size_t _ValueSize);
    IBLT(const IBLT& other);
    IBLT& operator=(const IBLT& other) = default;
    // Exact cell count; standard terminated spatial coupling, no wire header.
    IBLT(size_t cells, size_t degree, size_t couplingLength, uint64_t seed);
    std::vector<size_t> placement(uint64_t key) const;
    bool same_configuration(const IBLT& other) const;
    bool standard_sc() const { return standardSC; }
    size_t degree() const { return scK; }
    size_t coupling_length() const { return scZ; }
    uint64_t placement_seed() const { return scSeed; }
    virtual ~IBLT();

    void insert(uint64_t k, const std::vector<uint8_t> v);
    void erase(uint64_t k, const std::vector<uint8_t> v);

    // Returns true if a result is definitely found or not
    // found. If not found, result will be empty.
    // Returns false if overloaded and we don't know whether or
    // not k is in the table.
    bool get(uint64_t k, std::vector<uint8_t>& result) const;

    // Fingerprint experiment: changing bits keeps placement and counts fixed.
    void set_fingerprint_bits(unsigned bits);
    struct DecodeStats {
        uint64_t peels=0, inspections=0, remaining_cells=0;
        uint64_t max_peels=0, max_inspections=0;
        bool limit_hit=false;
    };

    // Adds entries to the given sets:
    //  positive is all entries that were inserted
    //  negative is all entreis that were erased but never added (or
    //   if the IBLT = A-B, all entries in B that are not in A)
    // Returns true if all entries could be decoded, false otherwise.
    bool listEntries(std::set<std::pair<uint64_t,std::vector<uint8_t> > >& positive,
        std::set<std::pair<uint64_t,std::vector<uint8_t> > >& negative, DecodeStats* stats=nullptr, bool verifyLocation=false) const;


    // Subtract two IBLTs
    IBLT operator-(const IBLT& other) const;

    // Read-only/wire interfaces used by the experiment wrapper. They do not
    // change hashing, updates, subtraction, purity checks, or peeling.
    size_t cell_count() const;
    std::vector<uint8_t> serialize_canonical() const;
    void deserialize_canonical(const std::vector<uint8_t>& bytes);

    // For debugging:
    std::string DumpTable() const;

private:
    void _insert(int plusOrMinus, uint64_t k, const std::vector<uint8_t> v);

    unsigned fingerprintBits=32;
    uint32_t fingerprintMask=UINT32_MAX;
    bool standardSC = false;
    size_t scK = 4, scZ = 0;
    uint64_t scSeed = 0;
    bool member(uint64_t key, size_t cell) const;
    size_t valueSize;

    class HashTableEntry
    {
    public:
        int32_t count;
        uint64_t keySum;
        uint32_t keyCheck;
        std::vector<uint8_t> valueSum;

        bool isPure(uint32_t mask=UINT32_MAX) const;
        bool empty() const;
        void addValue(const std::vector<uint8_t> v);
    };

    std::vector<HashTableEntry> hashTable;
};

#endif /* IBLT_H */
