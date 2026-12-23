"""Build only the requested frozen implementation; no network downloads."""
from pathlib import Path
import subprocess, os, sys, argparse, json, hashlib, tempfile
from common import ROOT,go,save,verify_sources,sha
A=ROOT/'algorithms';B=ROOT/'results/build'
def build(name):
 verify_sources();B.mkdir(parents=True,exist_ok=True)
 # Historical capacity-10 jobs use the same updated engine. An old cached
 # executable in an existing checkout cannot be used for revised timings.
 if name=='xyz-ell10':name='xyz'
 target=B/({'xyz':'xyz-rev10','dataset':'dataset-portable-v1','prime-threshold':'prime-threshold-portable-v1'}.get(name,name))
 cmd=['g++','-O3','-DNDEBUG','-std=gnu++17','-w'];src=[];inc=[];libs=['-lcrypto'];ref=A/'baselines/reference';paper=A/'baselines/paper'
 if name=='matched':
  p=A/'matched';src=[p/'runner.cpp'];cmd+=['-mpclmul','-DXYZ_TABLE_SQUARES','-DXYZ_DYNAMIC_RECON']
 elif name=='xyz':
  p=A/'XYZ-Sketch-optimized/src';src=[p/'xyz_gf230_engine.cpp'];cmd+=['-mpclmul','-DXYZ_TABLE_SQUARES','-DXYZ_DYNAMIC_RECON']
 elif name=='prime-threshold':src=[ROOT/'scripts/threshold_engine.cpp'];inc=[A/'XYZ-Sketch-unoptimized']
 elif name=='ideal-cell':src=[A/'simulators/ideal_cell.cpp'];libs+=['-pthread']
 elif name in ['rateless','rateless-fixed','paper-rateless']:
  p=A/'baselines'/('rateless' if name=='rateless' else 'reference/riblt' if name=='rateless-fixed' else 'paper/riblt')
  files=['main-v2.go','representative-v2.go'] if name=='rateless' else ['main.go']+(['provenance.go'] if (p/'provenance.go').exists() else [])
  cmd=[go(),'build','-o',str(target)]+files
  return compile_cached(cmd,target,p,dict(os.environ,GOPROXY='off'))
 elif name in ('iblt-compact','iblt-compact-original','iblt-compact-only','iblt-output-control'):
  if name=='iblt-output-control':cmd+=['-DIBLT_COMPACT_ONLY','-DIBLT_OUTPUT_CONTROL']
  if name=='iblt-compact-only':cmd+=['-DIBLT_COMPACT_ONLY']
  if name=='iblt-compact-original':cmd+=['-DIBLT_REPEATED_CHECKSUM']
  p=A/'baselines/iblt-compact';src=[p/x for x in ['engine.cpp','iblt.cpp','compact_count.cpp','murmurhash3.cpp']]
 elif name.startswith('fingerprint-'):
  p=A/'baselines'/name;src=[p/x for x in ['engine.cpp','iblt.cpp','murmurhash3.cpp']]
 elif name in ('sc-32','sc-16','sc-12','sc-8'):
  p=A/'baselines/iblt-compact'
  cmd+=['-DIBLT_SC_BITS='+name.split('-')[1]]
  src=[ROOT/'scripts/third/width.cpp']+[p/x for x in ['iblt.cpp','compact_count.cpp','murmurhash3.cpp']]
 elif name=='retry-check':
  src=[ROOT/'scripts/third/retry.cpp']
  cmd+=['-mpclmul','-DXYZ_TABLE_SQUARES','-DXYZ_DYNAMIC_RECON']
 elif name=='paired-recovery':
  p=A/'baselines/iblt-compact'
  src=[ROOT/'scripts/final/paired.cpp']+[p/x for x in ['iblt.cpp','compact_count.cpp','murmurhash3.cpp']]
  cmd+=['-mpclmul','-DXYZ_TABLE_SQUARES','-DXYZ_DYNAMIC_RECON','-DXYZ_PLACEMENT_EXPERIMENT']
 elif name=='dataset':src=[ROOT/'scripts/dataset_engine.cpp']
 else:
  ispaper=name.startswith('paper-');p=paper if ispaper else ref;n=name.removeprefix('paper-') if hasattr(str,'removeprefix') else (name[6:] if ispaper else name)
  names={'xyz':'xyz_engine.cpp','xyz-prime':'xyz_engine.cpp','iblt':'external_iblt_engine.cpp','iblt-sc':'sc_engine.cpp','minisketch':'minisketch_engine.cpp','cpisync':'cpisync_engine.cpp'}
  if n not in names:raise ValueError('Unknown build target '+name)
  src=[p/names[n]];inc=[p]
  if n in ['xyz','xyz-prime']:inc+=[A/'XYZ-Sketch-unoptimized']
  if n in ['iblt','iblt-sc']:src += [p/'iblt.cpp',p/'murmurhash3.cpp']
  if (p/'provenance.cpp').exists():src +=[p/'provenance.cpp']
  if n=='minisketch':
   dep=A/'dependencies/minisketch';inc +=[dep/'include']
   src+=[dep/'src/minisketch.cpp']+[dep/'src/fields'/(backend+'_'+str(i)+suffix+'.cpp') for backend in ['generic','clmul'] for i,suffix in [(1,'byte'),(2,'bytes'),(3,'bytes'),(4,'bytes'),(5,'bytes'),(6,'bytes'),(7,'bytes'),(8,'bytes')]]
   cmd+=['-mpclmul','-DHAVE_CLMUL','-DHAVE_CLZ']+['-DDISABLE_FIELD_'+str(i) for i in range(2,65) if i!=30]
  if n=='cpisync':
   dep=A/'dependencies/cpisync';inc +=[dep/'include'];cmd[3]='-std=gnu++11';cmd+=['-DDEFAULT_LOGLEVEL=TEST']
   src +=[dep/'src'/x for x in ['CommString.cpp','Communicant.cpp','CPISync.cpp','DataObject.cpp','Logger.cpp','SyncMethod.cpp','UID.cpp','IBLT.cpp','StrataEst.cpp']];libs+=['-lntl','-lgmp','-pthread']
 cmd += [str(p) for p in src]+['-I'+str(p) for p in inc]+libs+['-o',str(target)]
 return compile_cached(cmd,target)

def compile_cached(cmd,target,cwd=None,env=None):
 # Hash the validated source manifest, compiler version and flags. Check the
 # executable itself as well. An absent, old or partial receipt is a miss.
 version=subprocess.check_output([cmd[0],'version' if cwd else '--version'],text=True).splitlines()[0]
 fingerprint=hashlib.sha256(json.dumps([cmd,version,sha(ROOT/'results/source-manifest.json')]).encode()).hexdigest()
 receipt=target.with_name(target.name+'.json')
 if target.exists() and receipt.is_file():
  try:
   meta=json.loads(receipt.read_text())
   if meta.get('fingerprint')==fingerprint and meta.get('binary_sha256')==sha(target):return target
  except (ValueError,OSError):
   pass
 with tempfile.TemporaryDirectory(dir=B) as tmp:
  path=Path(tmp)/target.name
  subprocess.run([str(path) if x==str(target) else x for x in cmd],cwd=cwd,env=env,check=True)
  record=Path(tmp)/receipt.name
  save(record,{'command':cmd,'compiler':version,'fingerprint':fingerprint,'binary_sha256':sha(path)})
  path.replace(target)
  record.replace(receipt)
 return target
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('targets',nargs='*',default=['xyz']);args=p.parse_args()
 for n in args.targets:print(build(n))
