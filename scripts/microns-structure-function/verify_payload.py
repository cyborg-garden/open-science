"""Independent validation of the shipped MICrONS compact dataset.

Recomputes identity/coordinate relationships, exact raw source-chunk samples,
summary values, repeat-trial alignment and display statistics without using
browser code or synthetic data.
"""
from pathlib import Path
import hashlib
import json
import os
import zlib
import zipfile
import numpy as np
import pandas as pd
import gzip

CACHE = Path(os.environ.get('MICRONS_CACHE', str(Path(os.environ.get('TMPDIR', '/tmp')) / 'microns-cache'))).resolve()
if not CACHE.is_dir():
    raise SystemExit('Set MICRONS_CACHE to the directory containing the documented source caches.')
EXPECTED_ROOTS = {'267272': '864691136175901190', '531202': '864691136991166101', '560217': '864691136089194039', '588983': '864691135572530981'}
with gzip.open(str(CACHE / 'coreg943.csv.gz'), 'rt') as stream:
    raw_tokens = stream.read()
for nucleus, root in EXPECTED_ROOTS.items():
    assert root in raw_tokens, f'Exact root ID token absent from raw source CSV: {root}'

ROOT = Path(os.environ.get('MICRONS_SITE', str(Path(__file__).resolve().parent.parent / 'microns_site'))).resolve()
metadata = json.loads((ROOT / 'data/dataset.json').read_text())
manifest = json.loads((ROOT / 'data/source_manifest.json').read_text())
report = {'checks': {}, 'raw_parity': {}, 'repeats': {}}


def decode_shipped(meta):
    """Decode the public transport independently of browser and packer code."""
    spec = meta['encoding']
    assert spec['name'] == 'microns-binary-arrays' and spec['version'] == 1
    array_bytes = (ROOT / 'data/dataset.arrays.zip').read_bytes()
    assert hashlib.sha256(array_bytes).hexdigest() == spec['arraysSha256']
    with zipfile.ZipFile(ROOT / 'data/dataset.arrays.zip') as archive:
        assert archive.testzip() is None
        assert set(archive.namelist()) == set(spec['entries'])
        def content(ref):
            raw = archive.read(ref['path'])
            entry = spec['entries'][ref['path']]
            assert len(raw) == entry['bytes']
            assert hashlib.sha256(raw).hexdigest() == entry['sha256']
            return raw
        def numeric(ref):
            assert ref['format'] == 'float64le'
            raw = content(ref)
            assert len(raw) == ref['length'] * 8
            return np.frombuffer(raw, dtype='<f8').tolist()
        stimulus_ref = meta['meta']['stimuliRef']
        stimulus_raw = content(stimulus_ref)
        assert stimulus_raw.startswith(b'MICRONSS1\0')
        stimuli = json.loads(stimulus_raw[10:].decode('utf-8'))
        assert len(stimuli) == stimulus_ref['records']
        cells = []
        for raw_cell in meta['cells']:
            cell = {k: v for k, v in raw_cell.items() if k not in ('fluorescenceRef', 'swcRef')}
            cell['fluorescence'] = numeric(raw_cell['fluorescenceRef'])
            swc_ref = raw_cell['swcRef']
            assert swc_ref['format'] == 'rows-id-type-x-y-z-radius-parent-float64le' and swc_ref['columns'] == 7
            raw = content(swc_ref)
            assert len(raw) == swc_ref['rows'] * 7 * 8 == cell['nodes'] * 7 * 8
            rows = np.frombuffer(raw, dtype='<f8').reshape(-1, 7)
            cell['swc'] = '\n'.join(' '.join(str(int(v)) if i in (0, 1, 6) else str(float(v)) for i, v in enumerate(row)) for row in rows)
            cells.append(cell)
        treadmill = {k: v for k, v in meta['meta']['treadmill'].items() if not k.endswith('Ref')}
        treadmill['timestamps'] = numeric(meta['meta']['treadmill']['timestampsRef'])
        treadmill['velocity'] = numeric(meta['meta']['treadmill']['velocityRef'])
        decoded_meta = {k: v for k, v in meta['meta'].items() if k not in ('timestampsRef', 'stimuliRef', 'treadmill')}
        decoded_meta['timestamps'] = numeric(meta['meta']['timestampsRef'])
        decoded_meta['stimuli'] = stimuli
        decoded_meta['treadmill'] = treadmill
        return {'meta': decoded_meta, 'cells': cells}


data = decode_shipped(metadata)
decoded_source = ROOT / 'data/dataset.decoded.json'
if decoded_source.exists():
    source = json.loads(decoded_source.read_text())
    assert hashlib.sha256(decoded_source.read_bytes()).hexdigest() == metadata['encoding']['decodedPayloadSha256']
    # Numeric comparison avoids treating SWC formatting as a scientific change.
    assert data['meta']['stimuli'] == source['meta']['stimuli']
    for section in ('timestamps',):
        assert data['meta'][section] == source['meta'][section]
    for key in ('timestamps', 'velocity'):
        assert data['meta']['treadmill'][key] == source['meta']['treadmill'][key]
    for decoded, original in zip(data['cells'], source['cells']):
        assert decoded['fluorescence'] == original['fluorescence']
        decoded_rows = np.array([[float(v) for v in line.split()] for line in decoded['swc'].splitlines()])
        source_rows = np.array([[float(v) for v in line.split()] for line in original['swc'].splitlines()])
        assert np.array_equal(decoded_rows, source_rows)
    report['decodedSourceComparison'] = 'exact numeric arrays, stimulus records, and SWC rows'
report['transportChecks'] = 'container hash, per-entry hashes, dimensions, ZIP CRCs, and independent decode passed'
assert len(data['cells']) == 4
assert data['meta']['sampleCount'] == 40000
assert len(data['meta']['timestamps']) == 40000
assert len(data['meta']['stimuli']) == 464
assert data['meta']['treadmill']['missingSamples'] == 13
assert len(data['meta']['treadmill']['velocity']) == 581106
assert data['meta']['fluorescenceUnit'] == 'n.a.'

# Re-read the static identity tables, rather than trusting the prepared JSON.
def table(name):
    columns = pd.read_csv(str(CACHE / f'{name}_header.csv'), header=None)[0].tolist()
    return pd.read_csv(str(CACHE / f'{name}.csv.gz'), compression='gzip', header=None, names=columns, dtype={'pt_root_id': 'string'})
coreg = table('coreg943')
proof = table('proof943')
units = pd.read_pickle(str(CACHE / 'ScanUnit.pkl'))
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
        raw = (CACHE / 'microns_chunks' / f'{offset}_{size}.bin').read_bytes()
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
out = Path(os.environ.get('MICRONS_QA_OUT', str(ROOT.parent / 'microns-qa'))) / 'source-parity.json'
out.write_text(json.dumps(report, indent=2))
print(json.dumps({'summary': report['summary'], 'raw_parity': report['raw_parity'], 'checks': report['checks']}, indent=2))
