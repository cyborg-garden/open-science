"""Package the exact served MICrONS app as one offline, self-contained HTML file.

Only the network fetch of the immutable compact dataset is replaced by an
embedded global. The renderer, controls, geometry and chart code are identical.
"""
from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('/opt/data/neuroviz/microns_site')
OUT = Path('/opt/data/neuroviz-microns-mobile.html')
entry = (ROOT / 'app.js').read_text()
assert entry.count('fetch(') == 1, 'Refuse to package unreviewed network assets'
entry = entry.replace(
    "const response = await fetch('data/dataset.json');\n    if (!response.ok) throw new Error(`Dataset request failed: HTTP ${response.status}`);\n    DATA = unpackDataset(await response.json());",
    "if (!window.__MICRONS_DATA__) throw new Error('Embedded dataset missing');\n    DATA = unpackDataset(window.__MICRONS_DATA__);"
)
assert 'fetch(' not in entry
build = Path('/opt/data/neuroviz/microns_tools/build.sh')
subprocess.run(['bash', str(build)], check=True)
source_dir = Path('/var/tmp/neuroviz-microns-offline-build')
source_dir.mkdir(exist_ok=True)
(source_dir / 'app.js').write_text(entry)
(source_dir / 'swc-loader.js').write_text((ROOT / 'swc-loader.js').read_text())
(source_dir / 'packed-data.js').write_text((ROOT / 'packed-data.js').read_text())
env = '/var/tmp/neuroviz-browser'
subprocess.run([
    f'{env}/node_modules/.bin/esbuild', str(source_dir / 'app.js'),
    '--bundle', '--format=iife', '--platform=browser', '--target=es2020',
    f'--outfile={source_dir}/bundle.js',
    f'--alias:three={env}/node_modules/three/build/three.module.js',
    f'--alias:three/addons={env}/node_modules/three/examples/jsm'
], check=True)
bundle = (source_dir / 'bundle.js').read_text()
data = json.loads((ROOT / 'data/dataset.json').read_text())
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
html = html.replace('</body>', '<script>window.__MICRONS_DATA__=' + js_json(data) + ';</script>\n<script>\n' + bundle.replace('</script', '<\\/script') + '\n</script>\n</body>')
OUT.write_text(html)
print(json.dumps({'output': str(OUT), 'bytes': OUT.stat().st_size, 'sha256': hashlib.sha256(OUT.read_bytes()).hexdigest(), 'embedded_dataset_sha256': hashlib.sha256((ROOT / 'data/dataset.json').read_bytes()).hexdigest(), 'network_fetches_in_entry': entry.count('fetch(')}, indent=2))
