"""Prepare the small, reproducible MICrONS structure + function experiment.

The selected cells share mouse 17797, session 8, scan 5 and field 8. All cell
identities are from the static manual co-registration v943 table. Fluorescence
comes from the DANDI 000402 NWB file; no synthetic activity is generated.
"""
from pathlib import Path
import base64
import hashlib
import json
import os
import pandas as pd
import numpy as np
import requests
import h5py
from httpfile import HTTPFile
from chunk_reader import ChunkCachingFile

CACHE = Path(os.environ.get('MICRONS_CACHE', str(Path(os.environ.get('TMPDIR', '/tmp')) / 'microns-cache'))).resolve()
if not CACHE.is_dir():
    raise SystemExit('Set MICRONS_CACHE to the directory containing the documented source caches.')
DEFAULT_SITE = Path(__file__).resolve().parent.parent / 'microns_site'
if not DEFAULT_SITE.is_dir():
    DEFAULT_SITE = Path(__file__).resolve().parent.parent.parent / 'docs' / 'experiments' / 'microns-structure-function'
SITE = Path(os.environ.get('MICRONS_SITE', str(DEFAULT_SITE))).resolve()
OUT = SITE / 'data'
OUT.mkdir(parents=True, exist_ok=True)
RAW = CACHE / 'microns_selected'
URL = (CACHE / 'nwb85.url').read_text().strip()
ROOTS = {
    588983: 864691135572530981,
    267272: 864691136175901190,
    531202: 864691136991166101,
    560217: 864691136089194039,
}
COLORS = ['#ffc96b', '#65d9d0', '#ff8da1', '#ac9bff']

def read_static_table(name):
    local = CACHE / f'{name}.csv.gz'
    header = CACHE / f'{name}_header.csv'
    if not local.exists():
        r = requests.get(f'https://storage.googleapis.com/mat_dbs/public/minnie65_phase3_v1/v943/{name}.csv.gz', timeout=180)
        r.raise_for_status()
        local.write_bytes(r.content)
    if not header.exists():
        r = requests.get(f'https://storage.googleapis.com/mat_dbs/public/minnie65_phase3_v1/v943/{name}_header.csv', timeout=60)
        r.raise_for_status()
        header.write_bytes(r.content)
    cols = pd.read_csv(header, header=None)[0].tolist()
    return pd.read_csv(local, compression='gzip', header=None, names=cols)

print('Reading manual matches and proofreading status...', flush=True)
coreg = read_static_table('coreg943')
proof = read_static_table('proof943')
scan_units = pd.read_pickle(str(CACHE / 'ScanUnit.pkl'))
selected = coreg[(coreg.session == 8) & (coreg.scan_idx == 5) & (coreg.field == 8) & coreg.target_id.isin(ROOTS)].copy()
assert len(selected) == 4
assert selected.target_id.is_unique
assert selected.pt_root_id.is_unique
assert set(zip(selected.target_id, selected.pt_root_id)) == set(ROOTS.items())
selected = selected.merge(proof[['pt_root_id', 'status_dendrite', 'status_axon']], on='pt_root_id', validate='one_to_one')
assert (selected.status_dendrite == 'extended').all()
assert (selected.status_axon == 'extended').all()
selected = selected.merge(scan_units[['session', 'scan_idx', 'unit_id', 'mask_id', 'um_x', 'um_y', 'um_z', 'px_x', 'px_y', 'ms_delay']], on=['session', 'scan_idx', 'unit_id'], validate='one_to_one')
assert len(selected) == 4
selected = selected.sort_values('target_id').reset_index(drop=True)

print('Downloading exact v1300 SWCs and checking their hashes...', flush=True)
manifest = []
for nucleus, root in ROOTS.items():
    source = f'https://storage.googleapis.com/microns-static-links/skel/swc/proofread/{root}.swc'
    path = RAW / 'skeletons' / f'{root}.swc'
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        r = requests.get(source, timeout=90)
        r.raise_for_status()
        path.write_bytes(r.content)
    text = path.read_text()
    lines = [x.split() for x in text.splitlines() if x.strip() and not x.startswith('#')]
    rows = np.array([[float(v) for v in x[:7]] for x in lines])
    ids = {int(x[0]) for x in rows}
    parents = {int(x[0]): int(x[6]) for x in rows}
    assert all(p == -1 or p in ids for p in parents.values())
    assert sum(p == -1 for p in parents.values()) == 1
    row = selected[selected.pt_root_id == root].iloc[0]
    soma = rows[rows[:, 6] == -1][0]
    assert int(soma[1]) == 1
    coreg_um = np.array([row.pt_position_x, row.pt_position_y, row.pt_position_z]) * np.array([.004, .004, .04])
    assert np.allclose(soma[2:5], coreg_um, atol=1e-6)
    manifest.append({'source': source, 'root_id': root, 'bytes': len(path.read_bytes()), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})

print('Fetching the required NWB fluorescence chunk-columns...', flush=True)
rf = HTTPFile(URL, chunk_size=1024)
f = h5py.File(rf, 'r')
assert f['general/subject/subject_id'][()].decode() == '17797'
assert f['general/session_id'][()].decode() == '8-scan-5'
seg = f['processing/ophys/ImageSegmentation/PlaneSegmentation8']
series = f['processing/ophys/Fluorescence/RoiResponseSeries8']
assert series['data'].shape == (40000, 845)
assert series['data'].attrs['unit'] == 'n.a.'
assert seg['imaging_plane/indicator'][()].decode() == 'GCaMP6'
for _, row in selected.iterrows():
    idx = int(row.mask_id) - 1
    assert int(seg['id'][idx]) == int(row.mask_id)
    assert seg['mask_type'][idx].decode() == 'soma'
    assert int(series['rois'][idx]) == idx
# Data are stored as 625 frames x 27 ROI columns, gzip-compressed. Read both
# chunk-columns (486..512 and 513..539) covering masks 491, 513, and 523.
# Cache both ROI chunk-columns without materializing the 70 GB file. This
# method takes ~10 MB compressed and populates h5py's chunk cache.
print('Caching the two fluorescence ROI chunk-columns...', flush=True)
ds = series['data']
for start in range(0, ds.shape[0], ds.chunks[0]):
    for col in (486, 513):
        info = ds.id.get_chunk_info_by_coord((start, col))
        p = CACHE / 'microns_chunks' / f'{info.byte_offset}_{info.size}.bin'
        key = (info.byte_offset, info.byte_offset + info.size)
        if p.exists() and key not in rf._cache:
            rf._cache[key] = p.read_bytes()
            rf._order.append(key)
# HDF5 may touch the last chunk-column in this 54-ROI slice, so cache its
# complete range separately before the read.
for start in range(0, ds.shape[0], ds.chunks[0]):
    info = ds.id.get_chunk_info_by_coord((start, 513))
    p = CACHE / 'microns_metadata_cache' / f'{info.byte_offset}_{info.size}.bin'
    if not p.exists():
        r = requests.get(URL, headers={'Range': f'bytes={info.byte_offset}-{info.byte_offset+info.size-1}'}, timeout=90)
        r.raise_for_status()
        p.write_bytes(r.content)
    key = (info.byte_offset, info.byte_offset + info.size)
    rf._cache[key] = p.read_bytes()
    rf._order.append(key)
block = ds[:, 486:540].astype(np.float64)
timestamps = rf.fetch_chunks('processing/ophys/Fluorescence/RoiResponseSeries8/timestamps').astype(np.float64)
assert timestamps.shape == (40000,)
assert np.isfinite(timestamps).all()
assert np.all(np.diff(timestamps) > 0)
mask_data = {
    40: None,
    491: block[:, 491 - 1 - 486],
    513: block[:, 513 - 1 - 486],
    523: block[:, 523 - 1 - 486],
}
# Mask 40 is in an earlier chunk-column. h5py reads only its needed chunks.
mask_data[40] = series['data'][:, 39].astype(np.float64)
for mask, trace in mask_data.items():
    assert trace.shape == (40000,)
    assert np.isfinite(trace).all()

# Extract the scan's full stimulus epoch tables, but no copyrighted movie frames.
stimuli = []
for name in ['Clip', 'Monet2', 'Trippy']:
    p = f'intervals/{name}'
    keys = list(f[p].keys())
    cols = {}
    for k in keys:
        v = f[p][k][:]
        if v.dtype.kind == 'S' or v.dtype == object:
            v = np.array([x.decode() if isinstance(x, bytes) else str(x) for x in v])
        cols[k] = v.tolist()
    for i, start in enumerate(cols['start_time']):
        entry = {k: cols[k][i] for k in keys}
        entry['type'] = name
        stimuli.append(entry)
stimuli.sort(key=lambda x: x['start_time'])
for stim in stimuli:
    assert stim['start_time'] < stim['stop_time']

# Treadmill is a directly measured covariate, useful for context without treating
# locomotion as a causal explanation of fluorescence.
treadmill = f['acquisition/treadmill_velocity']
treadmill_t = rf.fetch_chunks('acquisition/treadmill_velocity/timestamps').astype(np.float64)
treadmill_raw = rf.fetch_chunks('acquisition/treadmill_velocity/data').astype(np.float64)
treadmill_v = treadmill_raw * float(treadmill['data'].attrs['conversion']) + float(treadmill['data'].attrs['offset'])
assert np.isfinite(treadmill_t).all()
assert np.isfinite(treadmill_v).all()
# The 40,000-frame sampling interval is near-uniform, but we keep the true
# timestamps and interpolate at render time rather than assuming a nominal rate.
cells = []
for i, (_, row) in enumerate(selected.iterrows()):
    root = int(row.pt_root_id)
    swc = (RAW / 'skeletons' / f'{root}.swc').read_text()
    lines = [x.split() for x in swc.splitlines() if x.strip() and not x.startswith('#')]
    rows = np.array([[float(v) for v in x[:7]] for x in lines])
    trace = mask_data[int(row.mask_id)]
    cells.append({
        'id': f'cell-{i + 1}',
        'color': COLORS[i],
        'nucleusId': int(row.target_id),
        'rootId': str(root),
        'unitId': int(row.unit_id),
        'maskId': int(row.mask_id),
        'session': 8,
        'scan': 5,
        'field': 8,
        'swc': swc,
        'nodes': int(len(rows)),
        'somaUm': [float(x) for x in rows[rows[:, 6] == -1][0, 2:5]],
        'coRegistrationScore': float(row.score),
        'coRegistrationResidual': float(row.residual),
        'proofreading': {'dendrite': row.status_dendrite, 'axon': row.status_axon},
        'imagingPositionUm': {'x': int(row.um_x), 'y': int(row.um_y), 'z': int(row.um_z)},
        'scanDelayMs': int(row.ms_delay),
        'fluorescence': [round(float(x), 6) for x in trace],
        'sourceMaskType': seg['mask_type'][int(row.mask_id) - 1].decode(),
    })

meta = {
    'title': 'The same cells, in structure and function',
    'subjectId': '17797',
    'session': 8,
    'scan': 5,
    'field': 8,
    'acquired': f['session_start_time'][()].decode(),
    'indicator': seg['imaging_plane/indicator'][()].decode(),
    'nwbId': f['identifier'][()].decode(),
    'fluorescenceUnit': series['data'].attrs['unit'],
    'fluorescenceDescription': series.attrs['description'],
    'fluorescenceSemantics': 'Processed fluorescence as archived in DANDI NWB; not spike counts, not a calcium concentration, and not inferred spikes.',
    'durationSeconds': float(timestamps[-1] - timestamps[0]),
    'sampleCount': len(timestamps),
    'medianSamplingHz': float(1 / np.median(np.diff(timestamps))),
    'timestamps': [round(float(x), 6) for x in timestamps],
    'stimuli': stimuli,
    'treadmill': {'timestamps': [round(float(x), 6) for x in treadmill_t], 'velocity': [round(float(x), 6) for x in treadmill_v], 'unit': treadmill['data'].attrs.get('unit', 'unknown')},
}
(OUT / 'dataset.json').write_text(json.dumps({'meta': meta, 'cells': cells}, separators=(',', ':')))
print('Wrote dataset.json', (OUT / 'dataset.json').stat().st_size, 'bytes', flush=True)
print('Network MB during NWB read:', rf.bytes_read / 1e6, flush=True)
provenance = {
    'dandiset': {'id': '000402', 'version': '0.230307.2132', 'doi': '10.48324/dandi.000402/0.230307.2132', 'assetId': '436f762f-924a-4a30-9a92-156532a03d21', 'path': 'sub-17797/sub-17797_ses-8-scan-5_behavior+image+ophys.nwb', 'bytes': 70562111370, 'url': URL, 'license': 'CC BY 4.0', 'access': 'HTTP byte-range reads of metadata, stimulus epochs, treadmill, and selected ROI fluorescence; the 70 GB file was not downloaded.'},
    'coRegistration': {'table': 'coregistration_manual_v4 (materialization 943, static release)', 'url': 'https://storage.googleapis.com/mat_dbs/public/minnie65_phase3_v1/v943/coregistration_manual_v4_merged.csv.gz', 'note': 'Static release file is named coreg943. Exact 8/5/field-8 rows are retained in cells.json metadata.'},
    'proofreading': {'table': 'proofreading_status_public_release (materialization 943)', 'url': 'https://storage.googleapis.com/mat_dbs/public/minnie65_phase3_v1/v943/proofreading_status_public_release_merged.csv.gz'},
    'functionalUnitMapping': {'source': 'https://raw.githubusercontent.com/dandi/example-notebooks/master/000402/MICrONS/coregistration/ScanUnit.pkl', 'note': 'DANDI NWB identifies ROIs by field-specific mask_id; this table maps DataJoint unit_id to mask_id. Fluorescence column index = mask_id - 1 after verifying the table id and rois arrays.'},
    'skeletons': manifest,
    'coordinateCheck': 'SWC coordinates are micrometres. Manual match x/y/z are 4 nm/4 nm/40 nm voxel indices; conversion gives an exact match to each SWC root (soma).',
    'licenseNote': 'Functional DANDI archive declares CC BY 4.0. Static MICrONS anatomy is attributed to the MICrONS Consortium / Allen Institute and linked to its official source; verify redistribution terms for static EM derivatives before final public deployment.',
}
(OUT / 'source_manifest.json').write_text(json.dumps(provenance, indent=2))
print('Done.', flush=True)
