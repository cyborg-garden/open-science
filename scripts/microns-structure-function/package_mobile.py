"""Package the exact served MICrONS app as one offline, self-contained HTML file.

The two network assets (readable metadata and binary arrays) are embedded.
Renderer, controls, geometry, decoding, and chart code remain identical.
"""
from pathlib import Path
import base64
import hashlib
import json
import os
import subprocess

TOOLS = Path(__file__).resolve().parent
DEFAULT_SITE = TOOLS.parent / 'microns_site'
ROOT = Path(os.environ.get('MICRONS_SITE', str(DEFAULT_SITE if DEFAULT_SITE.is_dir() else TOOLS.parent.parent / 'docs' / 'experiments' / 'microns-structure-function'))).resolve()
OUT = Path(os.environ.get('MICRONS_OFFLINE_OUT', str(TOOLS.parent / 'neuroviz-microns-mobile.html'))).resolve()
entry = (ROOT / 'app.js').read_text()
assert entry.count('fetch(') == 2, 'Refuse to package unreviewed network assets'
entry = entry.replace(
    "const [response, arrayResponse] = await Promise.all([fetch('data/dataset.json'), fetch('data/dataset.arrays.zip')]);\n    if (!response.ok || !arrayResponse.ok) throw new Error(`Dataset request failed: metadata HTTP ${response.status}, arrays HTTP ${arrayResponse.status}`);\n    const raw = await response.json();\n    raw.binaryEntries = await readZipEntries(await arrayResponse.arrayBuffer());\n    DATA = await unpackDataset(raw);",
    "if (!window.__MICRONS_DATA__ || !window.__MICRONS_ARRAYS_BASE64__) throw new Error('Embedded dataset missing');\n    const raw = window.__MICRONS_DATA__;\n    const packed = atob(window.__MICRONS_ARRAYS_BASE64__);\n    const arrayBytes = Uint8Array.from(packed, ch => ch.charCodeAt(0));\n    raw.binaryEntries = await readZipEntries(arrayBytes.buffer);\n    DATA = await unpackDataset(raw);"
)
assert 'fetch(' not in entry
subprocess.run(['bash', str(TOOLS / 'build.sh')], check=True)
source_dir = Path(os.environ.get('MICRONS_OFFLINE_BUILD', str(ROOT.parent / 'microns-offline-build'))).resolve()
source_dir.mkdir(exist_ok=True)
(source_dir / 'app.js').write_text(entry)
for name in ('swc-loader.js', 'packed-data.js', 'zip-reader.js'):
    (source_dir / name).write_text((ROOT / name).read_text())
env = os.environ.get('NEUROVIZ_BUNDLE_ENV', str(Path(os.environ.get('TMPDIR', '/tmp')) / 'neuroviz-browser'))
subprocess.run([
    f'{env}/node_modules/.bin/esbuild', str(source_dir / 'app.js'),
    '--bundle', '--format=iife', '--platform=browser', '--target=es2020',
    f'--outfile={source_dir}/bundle.js', '--source-root=neuroviz',
    f'--alias:three={env}/node_modules/three/build/three.module.js',
    f'--alias:three/addons={env}/node_modules/three/examples/jsm'
], check=True)
bundle = (source_dir / 'bundle.js').read_text()
data = json.loads((ROOT / 'data/dataset.json').read_text())
array_bytes = (ROOT / 'data/dataset.arrays.zip').read_bytes()
manifest = json.loads((ROOT / 'data/source_manifest.json').read_text())
def js_json(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')
html = (ROOT / 'index.html').read_text()
html = html.replace('<script src="app.bundle.js"></script>', '')
html = html.replace('href="../"', 'href="https://cyborg.garden/open-science/"')
html = html.replace('href="data/source_manifest.json"', 'href="#embedded-provenance"')
html = html.replace('href="data/dataset.json"', 'href="#embedded-data"')
html = html.replace('data/dataset.json and data/source_manifest.json', 'the embedded dataset and provenance manifest')
html = html.replace('href="https://github.com/cyborg-garden/open-science/tree/main/scripts/microns-structure-function"', 'href="https://github.com/cyborg-garden/open-science"')
html = html.replace('</main>', '''<details id="embedded-data"><summary>Embedded offline dataset</summary><div class="details-body"><p>This file embeds the complete compact dataset: four SWC reconstructions, 40,000 archived fluorescence samples per cell, true timestamps, 464 stimulus epochs, and valid treadmill samples. It is the same payload as the served experiment, not a reduced demo.</p></div></details>
<details id="embedded-provenance"><summary>Embedded provenance manifest</summary><div class="details-body"><pre style="white-space:pre-wrap;overflow-wrap:anywhere;font-size:11px">''' + json.dumps(manifest, indent=2).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;') + '''</pre></div></details>
</main>''')
html = html.replace('</body>', '<script>window.__MICRONS_DATA__=' + js_json(data) + ';window.__MICRONS_ARRAYS_BASE64__=' + json.dumps(base64.b64encode(array_bytes).decode('ascii')) + ';</script>\n<script>\n' + bundle.replace('</script', '<\\/script') + '\n</script>\n</body>')
OUT.write_text(html)
print(json.dumps({
    'output': str(OUT), 'bytes': OUT.stat().st_size,
    'sha256': hashlib.sha256(OUT.read_bytes()).hexdigest(),
    'embedded_metadata_sha256': hashlib.sha256((ROOT / 'data/dataset.json').read_bytes()).hexdigest(),
    'embedded_arrays_sha256': hashlib.sha256(array_bytes).hexdigest(),
    'network_fetches_in_entry': entry.count('fetch(')
}, indent=2))
