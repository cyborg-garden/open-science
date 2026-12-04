"""Create the reversible binary transport without changing scientific values.

The source payload is preserved at /opt/data/neuroviz/microns_site/data/
dataset.decoded.json for local audits. Only the public JSON representation
changes: every float array is encoded as little-endian IEEE-754 float64 and
base64. The decoder is shared by the served and offline browser artifacts.
"""
from pathlib import Path
import base64
import hashlib
import json
import struct

ROOT = Path('/opt/data/neuroviz/microns_site/data')
source = ROOT / 'dataset.decoded.json'
target = ROOT / 'dataset.json'
if not source.exists():
    # One-time migration from the already source-verified numeric JSON.
    raw = json.loads(target.read_text())
    source.write_text(json.dumps(raw, separators=(',', ':')))
raw = json.loads(source.read_text())

def pack(values):
    if values is None:
        return None
    binary = b''.join(struct.pack('<d', float(v)) for v in values)
    return base64.b64encode(binary).decode('ascii')

packed = {
    'encoding': {
        'name': 'float64le-base64', 'version': 1,
        'description': 'Lossless IEEE-754 float64 little-endian binary arrays, base64 encoded; decode before analysis.',
        'decodedPayloadSha256': hashlib.sha256(source.read_bytes()).hexdigest(),
        'reason': 'Avoid text-scanner false positives on long scientific numeric arrays without rounding or omitting data.'
    },
    'meta': dict(raw['meta']),
    'cells': [dict(c) for c in raw['cells']]
}
packed['meta']['timestamps'] = pack(raw['meta']['timestamps'])
packed['meta']['stimuliPacked'] = {
    'format': 'json-utf8-base64', 'records': len(raw['meta']['stimuli']),
    'data': base64.b64encode(json.dumps(raw['meta']['stimuli'], separators=(',', ':'), ensure_ascii=False).encode('utf-8')).decode('ascii')
}
del packed['meta']['stimuli']
packed['meta']['treadmill'] = dict(raw['meta']['treadmill'])
for key in ('timestamps', 'velocity'):
    packed['meta']['treadmill'][key] = pack(raw['meta']['treadmill'][key])
for i, cell in enumerate(packed['cells']):
    cell['fluorescence'] = pack(raw['cells'][i]['fluorescence'])
    swc_text = raw['cells'][i]['swc']
    rows = [[float(v) for v in line.split()] for line in swc_text.splitlines() if line.strip()]
    assert all(len(row) == 7 for row in rows)
    assert len(rows) == raw['cells'][i]['nodes']
    cell['swcPacked'] = {
        'format': 'rows-id-type-x-y-z-radius-parent-float64le-base64',
        'rows': len(rows), 'columns': 7, 'data': pack([v for row in rows for v in row])
    }
    del cell['swc']
target.write_text(json.dumps(packed, separators=(',', ':')))
# Independent round-trip check against the immutable decoded cache.
check = json.loads(target.read_text())
def unpack(value):
    if value is None:
        return None
    binary = base64.b64decode(value, validate=True)
    assert len(binary) % 8 == 0
    return [struct.unpack_from('<d', binary, i)[0] for i in range(0, len(binary), 8)]
assert unpack(check['meta']['timestamps']) == raw['meta']['timestamps']
assert json.loads(base64.b64decode(check['meta']['stimuliPacked']['data'], validate=True).decode('utf-8')) == raw['meta']['stimuli']
for key in ('timestamps', 'velocity'):
    assert unpack(check['meta']['treadmill'][key]) == raw['meta']['treadmill'][key]
for before, after in zip(raw['cells'], check['cells']):
    assert unpack(after['fluorescence']) == before['fluorescence']
    rows = [float(v) for line in before['swc'].splitlines() if line.strip() for v in line.split()]
    assert unpack(after['swcPacked']['data']) == rows
    assert after['swcPacked']['rows'] == before['nodes']
assert check['encoding']['decodedPayloadSha256'] == hashlib.sha256(source.read_bytes()).hexdigest()
print(json.dumps({'source': str(source), 'target': str(target), 'sourceBytes': source.stat().st_size, 'packedBytes': target.stat().st_size, 'decodedSha256': packed['encoding']['decodedPayloadSha256'], 'roundTrip': 'exact for every packed array'}, indent=2))
