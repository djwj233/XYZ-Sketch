#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <limits>
#include <numeric>
#include <stdexcept>
#include <vector>

// Key-only specialization of the two compact IBLTs. The 32-bit checksum,
// little-endian 64-bit key hashing and block-count wire format are unchanged.
namespace matched {
using Bytes = std::vector<uint8_t>;
using Keys = std::vector<uint32_t>;

struct Queue {
    Keys cells;
    Bytes present;
    size_t head=0, tail=0, count;
    explicit Queue(size_t n):cells(n),present(n,1),count(n) {
        std::iota(cells.begin(),cells.end(),0u);
    }
    uint32_t pop() {
        uint32_t i=cells[head];
        if (++head==cells.size()) head=0;
        present[i]=0;
        --count;
        return i;
    }
    void push(uint32_t i) {
        if (present[i]) return;
        cells[tail]=i;
        if (++tail==cells.size()) tail=0;
        present[i]=1;
        ++count;
    }
};

// Emit/read the original big-endian fields, buffering the last partial byte.
struct Writer {
    Bytes bytes;
    uint64_t buf=0;
    unsigned have=0;
    void put(uint32_t v,unsigned bits) {
        buf=(buf<<bits)|v;
        have+=bits;
        while(have>=8) { have-=8; bytes.push_back(uint8_t(buf>>have)); }
    }
    Bytes finish(uint64_t& bits) {
        bits=8*bytes.size()+have;
        if(have) bytes.push_back(uint8_t(buf<<(8-have)));
        return std::move(bytes);
    }
};
struct Reader {
    const Bytes& bytes;
    uint64_t buf=0;
    size_t pos=0;
    unsigned have=0;
    uint32_t get(unsigned bits) {
        while(have<bits) {
            if(pos>=bytes.size()) throw std::runtime_error("truncated compact wire");
            buf=(buf<<8)|bytes[pos++];
            have+=8;
        }
        have-=bits;
        return uint32_t((buf>>have)&((uint64_t(1)<<bits)-1));
    }
    void finish() const {
        if(pos!=bytes.size() || (buf&((1u<<have)-1))) throw std::runtime_error("bad compact padding");
    }
};
struct Cell {
    int32_t count=0;
    uint32_t key=0,check=0;
    bool empty() const {return !count && !key && !check;}
    void apply(int sign,uint32_t x,uint32_t hash) {
        count+=sign;
        key^=x;
        check^=hash;
    }
};
struct Prepared {
    uint32_t mixed;
    static uint32_t rot(uint32_t x,int n) {return (x<<n)|(x>>(32-n));}
    explicit Prepared(uint32_t x):mixed(rot(x*0xcc9e2d51u,15)*0x1b873593u){}
    uint32_t hash(uint32_t seed) const {
        // Murmur3 x86_32 over the key and a zero high word.
        uint32_t h=rot(seed^mixed,13)*5u+0xe6546b64u;
        h=(rot(h,13)*5u+0xe6546b64u)^8u;
        h=(h^(h>>16))*0x85ebca6bu;
        h=(h^(h>>13))*0xc2b2ae35u;
        return h^(h>>16);
    }
};
inline uint64_t next(uint64_t& s) {
    uint64_t x=(s+=UINT64_C(0x9e3779b97f4a7c15));
    x=(x^(x>>30))*UINT64_C(0xbf58476d1ce4e5b9);
    x=(x^(x>>27))*UINT64_C(0x94d049bb133111eb);
    return x^(x>>31);
}
struct Locations {
    uint32_t idx[7];
    unsigned n=0;
    void add(uint32_t x) {
        for(unsigned j=0;j<n;++j) if(idx[j]==x) return;
        idx[n++]=x;
    }
    const uint32_t* begin() const{return idx;}
    const uint32_t* end() const{return idx+n;}
};
// Exact reciprocal division for fixed table parameters, with one correction.
struct Divisor {
    uint64_t d,mul;
    explicit Divisor(uint64_t n):d(n),mul(n>1?uint64_t((__uint128_t(1)<<64)/n):0) {}
    uint64_t quotient(uint64_t x) const {
        if(d==1) return x;
        uint64_t q=(__uint128_t(x)*mul)>>64;
        return q+(x-q*d>=d);
    }
    uint64_t remainder(uint64_t x) const {return x-d*quotient(x);}
};
struct Table {
    uint32_t size,degree,z;
    uint64_t seed,span,threshold;
    Divisor bucket,anchor_span;
    std::vector<Cell> cells;
    Table(uint32_t resource,uint32_t k,uint32_t windows,uint64_t salt):
        size(windows?resource:((resource+resource/2+3)/4)*4),degree(k),z(windows),
        seed(salt),span(uint64_t(z)<<32),threshold(span?(-span)%span:0),
        bucket(z?z+1:size/4),anchor_span(span),cells(size) {
        if (!size || z>=size || (z?(degree<3 || degree>7):degree!=4))
            throw std::invalid_argument("invalid compact IBLT configuration");
    }
    Locations locations(uint32_t x,const Prepared& h) const {
        Locations p;
        if (!z) {
            const uint32_t width=size/4;
            for(unsigned i=0;i<4;++i) p.idx[i]=i*width+bucket.remainder(h.hash(i));
            p.n=4;
        } else {
            uint64_t state=seed^(UINT64_C(0xd6efeb86659fd93)*x);
            uint64_t r;
            do {r=next(state);} while(r<threshold);
            const uint64_t anchor=anchor_span.remainder(r);
            for(unsigned j=0;j<degree;++j) {
                uint64_t t=anchor+uint32_t(next(state));
                // Drop the fractional part before integer division. This is
                // floor(t * M / ((z + 1) * 2^32)) exactly.
                uint64_t product=uint64_t((__uint128_t(t)*size)>>32);
                p.add(uint32_t(bucket.quotient(product)));
            }
        }
        return p;
    }
    void update(const Keys& keys) {
        for(uint32_t x:keys) {
            Prepared h(x);
            const uint32_t check=h.hash(11);
            for(auto j:locations(x,h)) cells[j].apply(1,x,check);
        }
    }
    Bytes pack(uint64_t& bits) const {
        Writer w;
        w.bytes.reserve(size_t(size)*10);
        for(const auto& e:cells) {
            if(e.key>=1u<<30) throw std::runtime_error("bad XOR key");
            w.put(e.key,30);
            w.put(e.check,32);
        }
        for(size_t i=0;i<size;i+=128) {
            auto hi=cells[i].count,lo=hi;
            const size_t last=std::min(i+128,cells.size());
            for(size_t j=i+1;j<last;++j) {
                lo=std::min(lo,cells[j].count);
                hi=std::max(hi,cells[j].count);
            }
            uint32_t span=uint32_t(hi)-uint32_t(lo);
            unsigned width=span?32-__builtin_clz(span):0;
            w.put(uint32_t(lo),32);
            w.put(width,6);
            for(size_t j=i;j<last;++j) w.put(uint32_t(cells[j].count)-uint32_t(lo),width);
        }
        return w.finish(bits);
    }
    void parse(const Bytes& wire) {
        Reader r{wire};
        for(auto& e:cells){e.key=r.get(30);e.check=r.get(32);}
        for(size_t i=0;i<size;i+=128) {
            int64_t lo=r.get(32);
            if(lo>INT32_MAX) lo-=int64_t(1)<<32;
            unsigned width=r.get(6);
            if(width>32) throw std::runtime_error("bad count width");
            for(size_t j=i;j<std::min(i+128,cells.size());++j) {
                int64_t v=lo+r.get(width);
                if(v>INT32_MAX) throw std::runtime_error("count overflow");
                cells[j].count=int32_t(v);
            }
        }
        r.finish();
    }
    Table subtract(const Table& other) const {
        if(size!=other.size || degree!=other.degree || z!=other.z || seed!=other.seed)
            throw std::invalid_argument("unmatched tables");
        Table out=*this;
        for(size_t i=0;i<size;++i) {
            auto& b=other.cells[i];
            auto& a=out.cells[i];
            int64_t diff=int64_t(a.count)-b.count;
            if(diff<INT32_MIN || diff>INT32_MAX)throw std::runtime_error("count overflow");
            a.count=int32_t(diff);
            a.key^=b.key;
            a.check^=b.check;
        }
        return out;
    }
    Bytes canonical() const {
        Writer w;
        uint64_t bits;
        for(auto& e:cells) {
            if (e.count<-(1<<24) || e.count>=(1<<24)) throw std::runtime_error("canonical count overflow");
            w.put(uint32_t(e.count)&0x1ffffffu,25);w.put(e.key,30);w.put(e.check,32);
        }
        return w.finish(bits);
    }
};
}
