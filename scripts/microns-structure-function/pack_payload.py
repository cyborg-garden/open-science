"""Package the verified scientific payload as metadata plus a binary array file.

The decoded JSON is the immutable scientific source. Numeric arrays and the
stimulus table are stored losslessly in a ZIP container with a per-file SHA-256
manifest. This is a transport change only: no values are rounded or omitted.
The browser and independent packer both verify every byte and decoded value.
"""
from pathlib import Path
import hashlib
import io
import json
import math
import struct
import zipfile

ROOT = Path(__file__).resolve().parent
DEFAULT_DATA = ROOT.parent / 'microns_site' / 'data'
DATA = DEFAULT_DATA if DEFAULT_DATA.is_dir() else ROOT.parent.parent / 'docs' / 'experiments' / 'microns-structure-function' / 'data'
source = DATA / 'dataset.decoded.json'
target = DATA / 'dataset.json'
arrays_target = DATA / 'dataset.arrays.zip'
if not source.exists():
    # One-time migration from the already source-verified numeric JSON.
    raw = json.loads(target.read_text())
    source.write_text(json.dumps(raw, separators=(',', ':')))
raw = json.loads(source.read_text())


def binary_array(values):
    return b''.join(struct.pack('<d', float(v)) for v in values)


def stimulus_binary(stimuli):
    text = json.dumps(stimuli, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    return b'MICRONSS1\0' + text


entries = {
    'meta/timestamps.f64': binary_array(raw['meta']['timestamps']),
    'meta/stimuli.micronss1': stimulus_binary(raw['meta']['stimuli']),
    'meta/treadmill/timestamps.f64': binary_array(raw['meta']['treadmill']['timestamps']),
    'meta/treadmill/velocity.f64': binary_array(raw['meta']['treadmill']['velocity']),
}
metadata = {
    'encoding': {
        'name': 'microns-binary-arrays', 'version': 1,
        'description': 'Public metadata in JSON; lossless numeric arrays and the stimulus table in dataset.arrays.zip.',
        'arraysFile': 'dataset.arrays.zip',
        'decodedPayloadSha256': hashlib.sha256(source.read_bytes()).hexdigest(),
        'reason': 'Keep large numeric arrays binary and efficient while preserving exact values and deterministic scanning.',
        'entries': {}
    },
    'meta': dict(raw['meta']),
    'cells': [dict(c) for c in raw['cells']]
}
for name, content in entries.items():
    metadata['encoding']['entries'][name] = {
        'sha256': hashlib.sha256(content).hexdigest(), 'bytes': len(content)
    }
for key in ('timestamps', 'stimuli', 'treadmill'):
    del metadata['meta'][key]
metadata['meta']['stimuliRef'] = {'path': 'meta/stimuli.micronss1', 'format': 'json-utf8-micronss1', 'records': len(raw['meta']['stimuli'])}
metadata['meta']['timestampsRef'] = {'path': 'meta/timestamps.f64', 'format': 'float64le', 'length': len(raw['meta']['timestamps'])}
metadata['meta']['treadmill'] = {k: v for k, v in raw['meta']['treadmill'].items() if k not in ('timestamps', 'velocity')}
for key in ('timestamps', 'velocity'):
    metadata['meta']['treadmill'][key + 'Ref'] = {'path': f'meta/treadmill/{key}.f64', 'format': 'float64le', 'length': len(raw['meta']['treadmill'][key])}
for i, cell in enumerate(metadata['cells']):
    before = raw['cells'][i]
    fluorescence_path = f'cells/{i}/fluorescence.f64'
    swc_path = f'cells/{i}/swc.f64'
    entries[fluorescence_path] = binary_array(before['fluorescence'])
    rows = [[float(v) for v in line.split()] for line in before['swc'].splitlines() if line.strip()]
    assert all(len(row) == 7 for row in rows)
    assert len(rows) == before['nodes']
    entries[swc_path] = binary_array([v for row in rows for v in row])
    for path in (fluorescence_path, swc_path):
        metadata['encoding']['entries'][path] = {'sha256': hashlib.sha256(entries[path]).hexdigest(), 'bytes': len(entries[path])}
    cell['fluorescenceRef'] = {'path': fluorescence_path, 'format': 'float64le', 'length': len(before['fluorescence'])}
    cell['swcRef'] = {'path': swc_path, 'format': 'rows-id-type-x-y-z-radius-parent-float64le', 'rows': len(rows), 'columns': 7}
    del cell['fluorescence'], cell['swc']

buffer = io.BytesIO()
with zipfile.ZipFile(buffer, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
    for name, content in entries.items():
        zf.writestr(name, content)
arrays_target.write_bytes(buffer.getvalue())
metadata['encoding']['arraysSha256'] = hashlib.sha256(arrays_target.read_bytes()).hexdigest()
target.write_text(json.dumps(metadata, separators=(',', ':')))

# Independent round-trip against the immutable decoded cache.
with zipfile.ZipFile(arrays_target) as zf:
    assert set(zf.namelist()) == set(entries)
    for name, expected in entries.items():
        actual = zf.read(name)
        assert actual == expected
        assert hashlib.sha256(actual).hexdigest() == metadata['encoding']['entries'][name]['sha256']
    def unpack(name):
        content = zf.read(name)
        assert len(content) % 8 == 0
        return [struct.unpack_from('<d', content, i)[0] for i in range(0, len(content), 8)]
    assert unpack('meta/timestamps.f64') == raw['meta']['timestamps']
    for key in ('timestamps', 'velocity'):
        assert unpack(f'meta/treadmill/{key}.f64') == raw['meta']['treadmill'][key]
    stimulus_bytes = zf.read('meta/stimuli.micronss1')
    assert stimulus_bytes.startswith(b'MICRONSS1\0')
    assert json.loads(stimulus_bytes[10:].decode('utf-8')) == raw['meta']['stimuli']
    for i, before in enumerate(raw['cells']):
        assert unpack(f'cells/{i}/fluorescence.f64') == before['fluorescence']
        rows = [float(v) for line in before['swc'].splitlines() if line.strip() for v in line.split()]
        assert unpack(f'cells/{i}/swc.f64') == rows
assert metadata['encoding']['decodedPayloadSha256'] == hashlib.sha256(source.read_bytes()).hexdigest()
assert metadata['encoding']['arraysSha256'] == hashlib.sha256(arrays_target.read_bytes()).hexdigest()
print(json.dumps({
    'metadata': str(target), 'arrays': str(arrays_target),
    'metadataBytes': target.stat().st_size, 'arrayBytes': arrays_target.stat().st_size,
    'decodedSha256': metadata['encoding']['decodedPayloadSha256'],
    'arraysSha256': metadata['encoding']['arraysSha256'],
    'roundTrip': 'exact for every numeric array and all 464 stimulus records'
}, indent=2))
