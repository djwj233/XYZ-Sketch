// Build with -I pointing to an extracted experiment artifact root.
#define main published_engine_main
#include "algorithms/XYZ-Sketch-optimized/src/xyz_gf230_engine.cpp"
#undef main
int main(int argc,char**argv){
 if(argc!=2) return 2;
 auto x=figure2::ReadDataset(argv[1]);
 const auto delta=[](const auto& a,const auto& b){
    vector<uint32_t> out;
    set_difference(a.begin(),a.end(),b.begin(),b.end(),back_inserter(out));
    return out;
 };
 {
  auto a=x.alice,b=x.bob;
  sort(a.begin(),a.end());sort(b.begin(),b.end());
  if(adjacent_find(a.begin(),a.end())!=a.end() || adjacent_find(b.begin(),b.end())!=b.end() ||
      delta(a,b)!=x.alice_only || delta(b,a)!=x.bob_only) return 3;
 }
 const bool full=x.d==100000;
 if(!full){ x.alice=x.alice_only; x.bob=x.bob_only; x.full=false; }
 int cells,windows; double alpha; uint64_t seed;
 while(cin>>configured_mode>>cells>>windows>>alpha>>seed){
   DecodeWork audit(cells,2,x.d);
   auto r=Run(x,cells,alpha,windows,seed,x.d,&audit);
   cout<<r.failure<<","<<r.total_payload_bits<<","<<r.residual_sha256<<","<<r.alice_output_sha256<<","<<r.bob_output_sha256<<","<<r.payload_sha256<<","<<audit.items<<","<<audit.steps<<","<<audit.stop<<"\n";
 }
}
