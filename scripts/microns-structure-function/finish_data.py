"""Finish compact MICrONS payload after the exact ROI traces have been extracted."""
from pathlib import Path
import hashlib
import json
import os
import time
import numpy as np
import pandas as pd
import requests
import h5py
from sparse_httpfile import SparseHTTPFile

CACHE = Path(os.environ.get('MICRONS_CACHE', str(Path(os.environ.get('TMPDIR', '/tmp')) / 'microns-cache'))).resolve()
if not CACHE.is_dir():
    raise SystemExit('Set MICRONS_CACHE to the directory containing the documented source caches.')
DEFAULT_SITE = Path(__file__).resolve().parent.parent / 'microns_site'
if not DEFAULT_SITE.is_dir():
    DEFAULT_SITE = Path(__file__).resolve().parent.parent.parent / 'docs' / 'experiments' / 'microns-structure-function'
SITE = Path(os.environ.get('MICRONS_SITE', str(DEFAULT_SITE))).resolve()
OUT=SITE / 'data';OUT.mkdir(parents=True,exist_ok=True)
URL=(CACHE / 'nwb85.url').read_text().strip()
rf=SparseHTTPFile(URL,70562111370,head_path=str(CACHE / 'microns_head.bin'),tail_path=str(CACHE / 'microns_tail.bin'),tail_start=70553652762,verbose=True)
f=h5py.File(rf,'r')
assert f['general/subject/subject_id'][()].decode()=='17797'
assert f['general/session_id'][()].decode()=='8-scan-5'
assert f['identifier'][()].decode()=='149d6c59-0f24-446a-89a6-404e33ca7530'
seg=f['processing/ophys/ImageSegmentation/PlaneSegmentation8'];series=f['processing/ophys/Fluorescence/RoiResponseSeries8']
assert series['data'].attrs['unit']=='n.a.' and seg['imaging_plane/indicator'][()].decode()=='GCaMP6'

ROOTS={588983:864691135572530981,267272:864691136175901190,531202:864691136991166101,560217:864691136089194039}
COLORS=['#ffc96b','#65d9d0','#ff8da1','#ac9bff']
def table(name):
    cols=pd.read_csv(str(CACHE / f'{name}_header.csv'),header=None)[0].tolist()
    return pd.read_csv(str(CACHE / f'{name}.csv.gz'),compression='gzip',header=None,names=cols,dtype={'pt_root_id':'string'})
coreg=table('coreg943');proof=table('proof943');units=pd.read_pickle(str(CACHE / 'ScanUnit.pkl'))
sel=coreg[(coreg.session==8)&(coreg.scan_idx==5)&(coreg.field==8)&coreg.target_id.isin(ROOTS)].copy()
assert len(sel)==4 and sel.target_id.is_unique and sel.pt_root_id.is_unique
assert set(zip(sel.target_id,sel.pt_root_id))==set(ROOTS.items())
sel=sel.merge(proof[['pt_root_id','status_dendrite','status_axon']],on='pt_root_id',validate='one_to_one')
assert (sel.status_dendrite=='extended').all() and (sel.status_axon=='extended').all()
sel=sel.merge(units[['session','scan_idx','unit_id','mask_id','um_x','um_y','um_z','px_x','px_y','ms_delay']],on=['session','scan_idx','unit_id'],validate='one_to_one')
sel=sel.sort_values('target_id').reset_index(drop=True)
offsets=json.loads(CACHE / 'microns_selected' / 'chunk_offsets.json'.read_text())
traces={}
for mask,col in [(40,27),(491,486),(513,486),(523,513)]:
    import zlib
    roi=mask-1;local=roi-col;assert 0<=local<27
    values=[]
    for offset,size in offsets[str(col)]:
        p=CACHE / 'microns_chunks'/f'{offset}_{size}.bin'
        if not p.exists():
            r=requests.get(URL,headers={'Range':f'bytes={offset}-{offset+size-1}'},timeout=120);r.raise_for_status();assert len(r.content)==size;p.write_bytes(r.content)
        block=np.frombuffer(zlib.decompress(p.read_bytes()),dtype='<f4').reshape(625,27)
        values.append(block[:,local].astype(np.float64))
    traces[mask]=np.concatenate(values)
    assert traces[mask].shape==(40000,) and np.isfinite(traces[mask]).all()
for cell_mask in [40,491,513,523]:
    idx=cell_mask-1
    assert int(seg['id'][idx])==cell_mask
    assert seg['mask_type'][idx].decode()=='soma'
    assert int(series['rois'][idx])==idx
print('Identity, soma classification, and ROI references verified for all four cells.',flush=True)

cells=[];skel_manifest=[]
for i,(_,row) in enumerate(sel.iterrows()):
    nucleus=int(row.target_id);root=str(row.pt_root_id);source=f'https://storage.googleapis.com/microns-static-links/skel/swc/proofread/{root}.swc'
    path=CACHE / 'microns_selected' / 'skeletons'/f'{root}.swc'
    if not path.exists():
        r=requests.get(source,timeout=90);r.raise_for_status();path.write_bytes(r.content)
    text=path.read_text();lines=[x.split() for x in text.splitlines() if x.strip() and not x.startswith('#')]
    swc=np.array([[float(x) for x in r[:7]] for r in lines]);soma=swc[swc[:,6]==-1][0]
    coreg_um=np.array([row.pt_position_x,row.pt_position_y,row.pt_position_z])*np.array([.004,.004,.04])
    assert np.allclose(soma[2:5],coreg_um,atol=1e-6) and int(soma[1])==1
    assert sum(swc[:,6]==-1)==1 and all(int(p)==-1 or int(p) in set(swc[:,0]) for p in swc[:,6])
    skel_manifest.append({'source':source,'root_id':root,'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    cells.append({'id':f'cell-{i+1}','color':COLORS[i],'nucleusId':nucleus,'rootId':str(root),'unitId':int(row.unit_id),'maskId':int(row.mask_id),'field':8,'swc':text,'nodes':len(swc),'somaUm':soma[2:5].tolist(),'coRegistrationScore':float(row.score),'coRegistrationResidualUm':float(row.residual),'proofreading':{'dendrite':row.status_dendrite,'axon':row.status_axon},'imagingPositionUm':{'x':int(row.um_x),'y':int(row.um_y),'z':int(row.um_z)},'scanDelayMs':int(row.ms_delay),'sourceMaskType':'soma','fluorescence':[round(float(x),6) for x in traces[int(row.mask_id)]]})
print('SWC identity and topology verified for all four cells.',flush=True)

timestamps=series['timestamps'][:].astype(np.float64)
assert timestamps.shape==(40000,) and np.isfinite(timestamps).all() and np.all(np.diff(timestamps)>0)
stimuli=[]
for name in ['Clip','Monet2','Trippy']:
    p=f'intervals/{name}';cols={}
    for k in f[p].keys():
        v=f[p][k][:]
        if v.dtype.kind=='S' or v.dtype==object:v=np.array([x.decode() if isinstance(x,bytes) else str(x) for x in v])
        cols[k]=v.tolist()
    for i,start in enumerate(cols['start_time']):
        stim={k:cols[k][i] for k in cols};stim['type']=name;stimuli.append(stim)
stimuli.sort(key=lambda x:x['start_time'])
for s in stimuli:assert s['start_time']<s['stop_time']
print('Stimulus epochs:',len(stimuli),flush=True)
treadmill=f['acquisition/treadmill_velocity'];treadmill_t=treadmill['timestamps'][:].astype(np.float64);treadmill_raw=treadmill['data'][:].astype(np.float64)
treadmill_v=treadmill_raw*float(treadmill['data'].attrs['conversion'])+float(treadmill['data'].attrs['offset'])
assert np.isfinite(treadmill_raw).sum()==581106 and np.isnan(treadmill_raw).sum()==13
assert np.array_equal(np.isnan(treadmill_t),np.isnan(treadmill_raw))
missing=np.flatnonzero(~np.isfinite(treadmill_t))
assert np.array_equal(missing,np.arange(347270,347283))
valid=np.isfinite(treadmill_t)&np.isfinite(treadmill_v)
assert valid.sum()==581106 and np.all(np.diff(treadmill_t[valid])>0)
treadmill_t=treadmill_t[valid];treadmill_v=treadmill_v[valid]
meta={'title':'The same cells, in structure and function','subjectId':'17797','session':8,'scan':5,'field':8,'acquired':f['session_start_time'][()].decode(),'indicator':seg['imaging_plane/indicator'][()].decode(),'nwbId':f['identifier'][()].decode(),'fluorescenceUnit':series['data'].attrs['unit'],'fluorescenceDescription':series.attrs['description'],'fluorescenceSemantics':'Archived fluorescence per segmentation mask, before spike extraction; not spike counts, not inferred spikes, and not a calcium concentration. NWB unit is n.a.','durationSeconds':float(timestamps[-1]-timestamps[0]),'sampleCount':len(timestamps),'medianSamplingHz':float(1/np.median(np.diff(timestamps))),'timestamps':[round(float(x),6) for x in timestamps],'stimuli':stimuli,'treadmill':{'timestamps':[round(float(x),6) for x in treadmill_t],'velocity':[round(float(x),6) for x in treadmill_v],'unit':treadmill['data'].attrs['unit'],'missingSamples':13,'missingSampleIndices':missing.tolist(),'missingSampleTreatment':'13 paired timestamp/value NaNs omitted; no zeros or imputed values substituted. 581,106 finite samples retained.'}}
(OUT/'dataset.json').write_text(json.dumps({'meta':meta,'cells':cells},separators=(',',':')))
print('dataset bytes', (OUT/'dataset.json').stat().st_size,flush=True)
provenance={'dandiset':{'id':'000402','version':'0.230307.2132','doi':'10.48324/dandi.000402/0.230307.2132','assetId':'436f762f-924a-4a30-9a92-156532a03d21','path':'sub-17797/sub-17797_ses-8-scan-5_behavior+image+ophys.nwb','bytes':70562111370,'sha256':'ce7b2301268e0678631336483c2cad3a715454d0cf9a82230b0e6269f75f65fb','url':URL,'license':'CC BY 4.0','access':'Selective HTTP byte-range reads. Full 70.56 GB NWB was not downloaded.'},'functionalSpecification':{'url':'https://bossdb-open-data.s3.amazonaws.com/iarpa_microns/minnie/functional_data/two_photon_processed_data_and_metadata/database_v8/two_photon_processed_data_and_metadata_technical_documentation_v8.pdf','fluorescence':'Section 1.22: fluorescence traces per segmentation mask, before spike extraction.','maskIndex':'NWB mask IDs are one-based; table rows/ROI references are zero-based, explicitly checked for every selected cell.'},'coRegistration':{'table':'coregistration_manual_v4 (materialization 943, static release)','url':'https://storage.googleapis.com/mat_dbs/public/minnie65_phase3_v1/v943/coregistration_manual_v4_merged.csv.gz','note':'Manual matches for session 8 / scan 5 / field 8. Cell 560217 also has a match in session 7 / scan 5; only 8/5 is used here so all four traces share a timeline.'},'proofreading':{'table':'proofreading_status_public_release (materialization 943)','url':'https://storage.googleapis.com/mat_dbs/public/minnie65_phase3_v1/v943/proofreading_status_public_release_merged.csv.gz'},'functionalUnitMapping':{'source':'https://raw.githubusercontent.com/dandi/example-notebooks/master/000402/MICrONS/coregistration/ScanUnit.pkl','note':'Maps DataJoint unit_id to field-specific mask_id. ROI data-column index = mask_id - 1; asserted using the NWB id and rois arrays.'},'skeletons':skel_manifest,'coordinateCheck':'Manual match positions are 4,4,40 nm voxel indices. Conversion to micrometres exactly matches each static v1300 SWC root (soma).','sourceChunkOffsets':offsets,'anatomyLicense':{'collection':'MICrONS Mouse V1 Layer 2/3 Electron Microscopy','url':'https://knowledge.brain-map.org/data/F5BNR82CNKHZ0UXBGDC/9e0a1e27-6b44-4b14-8b1a-1d5e2a7b3c15','license':'CC BY 4.0'}}
(OUT/'source_manifest.json').write_text(json.dumps(provenance,indent=2))
print('Done; additional remote bytes',rf.bytes_read,'requests',rf.request_count,flush=True)
