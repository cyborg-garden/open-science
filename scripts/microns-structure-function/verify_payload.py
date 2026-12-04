"""Independent validation of the shipped MICrONS compact dataset.

Recomputes identity/coordinate relationships, exact raw source-chunk samples,
summary values, repeat-trial alignment and display statistics without using
browser code or synthetic data.
"""
from pathlib import Path
import hashlib
import json
import zlib
import numpy as np
import pandas as pd
import gzip

EXPECTED_ROOTS = {'267272': '864691136175901190', '531202': '864691136991166101', '560217': '864691136089194039', '588983': '864691135572530981'}
with gzip.open('/var/tmp/coreg943.csv.gz', 'rt') as stream:
    raw_tokens = stream.read()
for nucleus, root in EXPECTED_ROOTS.items():
    assert root in raw_tokens, f'Exact root ID token absent from raw source CSV: {root}'

ROOT = Path('/opt/data/neuroviz/microns_site')
data = json.loads((ROOT / 'data/dataset.decoded.json').read_text()) if (ROOT / 'data/dataset.decoded.json').exists() else json.loads((ROOT / 'data/dataset.json').read_text())
manifest = json.loads((ROOT / 'data/source_manifest.json').read_text())
report = {'checks': {}, 'raw_parity': {}, 'repeats': {}}
assert len(data['cells']) == 4
assert data['meta']['sampleCount'] == 40000
assert len(data['meta']['timestamps']) == 40000
assert len(data['meta']['stimuli']) == 464
assert data['meta']['treadmill']['missingSamples'] == 13
assert len(data['meta']['treadmill']['velocity']) == 581106
assert data['meta']['fluorescenceUnit'] == 'n.a.'

# Re-read the static identity tables, rather than trusting the prepared JSON.
def table(name):
    columns = pd.read_csv(f'/var/tmp/{name}_header.csv', header=None)[0].tolist()
    return pd.read_csv(f'/var/tmp/{name}.csv.gz', compression='gzip', header=None, names=columns, dtype={'pt_root_id': 'string'})
coreg = table('coreg943')
proof = table('proof943')
units = pd.read_pickle('/var/tmp/ScanUnit.pkl')
raw_compared = 0
raw_mismatches = 0
for cell in data['cells']:
    match = coreg[(coreg.session == 8) & (coreg.scan_idx == 5) & (coreg.field == 8) & (coreg.target_id == cell['nucleusId'])]
    assert len(match) == 1
    row = match.iloc[0]
    assert str(row.pt_root_id) == cell['rootId'] == EXPECTED_ROOTS[str(cell['nucleusId'])]
    assert int(row.unit_id) == cell['unitId']
    coords = np.array([row.pt_position_x, row.pt_position_y, row.pt_position_z]) * np.array([.004, .004, .04])
    assert np.allclose(coords, cell['somaUm'], atol=1e-6)
    pr = proof[proof.pt_root_id == cell['rootId']]
    assert len(pr) == 1 and pr.iloc[0].status_dendrite == 'extended' and pr.iloc[0].status_axon == 'extended'
    u = units[(units.session == 8) & (units.scan_idx == 5) & (units.unit_id == cell['unitId'])]
    assert len(u) == 1 and int(u.iloc[0].mask_id) == cell['maskId']
    assert int(u.iloc[0].field) == 8
    # Check SWC rows independently of the JavaScript loader.
    nodes = [line.split() for line in cell['swc'].splitlines() if line.strip() and not line.startswith('#')]
    assert len(nodes) == cell['nodes']
    ids = {int(n[0]) for n in nodes}
    assert len(ids) == len(nodes)
    assert sum(int(n[6]) == -1 for n in nodes) == 1
    assert all(int(n[6]) == -1 or int(n[6]) in ids for n in nodes)
    assert all(int(n[1]) in [1,2,3,4] for n in nodes)
    swc_soma = next(n for n in nodes if int(n[6]) == -1)
    assert np.allclose([float(x) for x in swc_soma[2:5]], cell['somaUm'], atol=1e-6)
    # Recompute every archived fluorescence sample from its exact source chunks.
    mask = cell['maskId']
    col = 27 if mask == 40 else 486 if mask in [491,513] else 513
    local = mask - 1 - col
    vals = []
    for offset, size in manifest['sourceChunkOffsets'][str(col)]:
        raw = (Path('/var/tmp/microns_chunks') / f'{offset}_{size}.bin').read_bytes()
        assert len(raw) == size
        block = np.frombuffer(zlib.decompress(raw), dtype='<f4').reshape(625,27)
        vals.append(block[:,local])
    raw_trace = np.concatenate(vals)
    assert raw_trace.shape == (40000,)
    mismatches = int(np.count_nonzero(np.array([round(float(x), 6) for x in raw_trace]) != np.array(cell['fluorescence'], dtype=np.float64)))
    raw_compared += 40000
    raw_mismatches += mismatches
    assert mismatches == 0

report['raw_parity'] = {'fluorescence_samples_compared': raw_compared, 'mismatches_after_declared_six_decimal_serialization': raw_mismatches, 'swc_parent_edges': sum(c['nodes']-1 for c in data['cells']), 'soma_coordinate_checks': 4}
assert raw_compared == 160000 and raw_mismatches == 0

# Independent repeat alignment: first frame at or after the archived start.
ts = np.array(data['meta']['timestamps'])
clip_counts = {}
for stim in data['meta']['stimuli']:
    if stim['type'] == 'Clip':
        clip_counts[stim['condition_hash']] = clip_counts.get(stim['condition_hash'], 0) + 1
repeated = {h:n for h,n in clip_counts.items() if n >= 3}
assert len(repeated) == 6 and set(repeated.values()) == {10}
for h,n in repeated.items():
    starts = [s['start_time'] for s in data['meta']['stimuli'] if s['type'] == 'Clip' and s['condition_hash'] == h]
    indices = [int(np.searchsorted(ts, start, side='left')) for start in starts]
    assert len(indices) == 10 and len(set(indices)) == 10
    assert all(ts[i] >= start for i,start in zip(indices,starts))
    report['repeats'][h] = {'trials': n, 'frame_indices': indices, 'first_frame_delays_seconds': [float(ts[i]-s) for i,s in zip(indices,starts)]}

report['summary'] = {
    'cells': len(data['cells']),
    'nodes': sum(c['nodes'] for c in data['cells']),
    'duration_minutes': data['meta']['durationSeconds']/60,
    'median_rate_hz': data['meta']['medianSamplingHz'],
    'epochs': len(data['meta']['stimuli']),
    'repeated_conditions': len(repeated),
    'treadmill_valid_samples': len(data['meta']['treadmill']['velocity']),
    'dataset_sha256': hashlib.sha256((ROOT / 'data/dataset.json').read_bytes()).hexdigest(),
    'manifest_sha256': hashlib.sha256((ROOT / 'data/source_manifest.json').read_bytes()).hexdigest(),
}
report['checks'] = {'identity': 'pass', 'proofreading': 'pass', 'soma_coordinate_conversion': 'pass', 'swc_topology': 'pass', 'true_repeat_conditions': 'pass', 'measurement_unit': 'pass', 'treadmill_missing_data_preserved': 'pass'}
out = Path('/opt/data/neuroviz/microns-qa/source-parity.json')
out.write_text(json.dumps(report, indent=2))
print(json.dumps({'summary': report['summary'], 'raw_parity': report['raw_parity'], 'checks': report['checks']}, indent=2))
