# MICrONS: same cells, structure + function

Interactive page: `docs/experiments/microns-structure-function/`
Canonical URL after merge: https://cyborg.garden/open-science/experiments/microns-structure-function/

## Scope

Four manually co-registered, proofread MICrONS neurons from mouse 17797,
session 8 / scan 5 / field 8. The browser contains their real static SWC
reconstructions, 40,000 archived soma-ROI fluorescence samples per cell,
true timestamps, 464 stimulus epochs, and signed treadmill velocity.
Fluorescence is **before spike extraction**, not a spike train, voltage trace,
or inferred calcium concentration. Soma fluorescence modulates display
brightness; it is not a measurement along the reconstructed branches.

## Primary sources

- MICrONS Consortium (2025), *Functional connectomics spanning multiple areas
  of mouse visual cortex*, Nature 640:435–447.
  https://doi.org/10.1038/s41586-025-08790-w
- Bae, Baptiste, Bodor et al., MICrONS Two Photon Functional Imaging,
  DANDI:000402 v0.230307.2132. CC BY 4.0.
  https://doi.org/10.48324/dandi.000402/0.230307.2132
- DANDI asset `436f762f-924a-4a30-9a92-156532a03d21`:
  `sub-17797/sub-17797_ses-8-scan-5_behavior+image+ophys.nwb`.
- MICrONS static v943 `coregistration_manual_v4` and
  `proofreading_status_public_release` tables; v1300 proofread SWC files.
- Official DANDI MICrONS co-registration notebook and its `ScanUnit.pkl`
  mapping; v8 processed functional-data specification.

Exact asset URLs, hashes, ROI mappings and byte offsets are in the page's
`data/source_manifest.json`. Both primary citations were checked with
`matilde_verify_bibliography` in the build session: verified, metadata match,
no retraction indication. Data and anatomy are CC BY 4.0.

## Retrieval design

Do **not** download the full 70.56 GB NWB on a shared workstation. The pipeline
uses a sparse local HDF5 metadata snapshot and exact compressed-chunk byte
ranges to obtain only the four selected fluorescence arrays and small
metadata tables. Keep the transient cache on local container disk, not on a
shared file-synchronization volume; choose it with `MICRONS_CACHE`.

`cache_chunks.py` found the source data shape `(40000, 845)`, chunk shape
`(625, 27)`, dtype `float32`; 128 required chunks total 7.98 MB compressed.
HDF5 chunk compression is zlib, not a gzip wrapper.

NWB mask IDs are one-based. Table rows and fluorescence columns are
zero-based. Every selected ROI is checked against the NWB element IDs,
ROI-reference indices, and `mask_type == "soma"`. EM root IDs exceed exact
float64 integer precision and must always be read as strings.

## Rebuild (local research environment)

These are the **recorded research-environment scripts**, not a one-command
fresh-clone downloader. Set `MICRONS_CACHE` to a local directory containing
the selected source chunks, sparse NWB metadata, static v943 tables, official
`ScanUnit.pkl`, and SWCs. The expected cache filenames are documented by the
scripts. The compact published payload and manifest let reviewers audit the
result without reacquiring the remote NWB. A fresh acquisition run must first
fetch those sources at the exact URLs/versions in the manifest and create
`nwb85.url` in that cache containing the DANDI asset's content URL. Do not
substitute a newer NWB, materialization, or co-registration table silently.

The original acquisition cache is intentionally not committed. To reproduce,
create a uv environment on local disk with `h5py`, `numpy`, `pandas`,
`requests`, and `dandi`, then follow the source URLs in `source_manifest.json`
and the constants in the retrieval scripts. `MICRONS_SITE` optionally selects
the page directory; it defaults to the repo's published experiment directory.
`MICRONS_QA_OUT` selects a local QA output directory. Browser tests require
Playwright (`PLAYWRIGHT_MODULE` may name its module entry point), and bundling
requires `NEUROVIZ_BUNDLE_ENV` to name a directory containing `node_modules`
with esbuild and Three.js.

1. `cache_chunks.py` — discover/cache exact HDF5 chunk ranges.
2. `snapshot_file.py` — sparse NWB metadata snapshot.
3. `finish_data.py` — build `data/dataset.json` and source manifest.
4. `verify_payload.py` — independent source parity and identity checks.
5. `build.sh` — bundle the vendored Three.js source with esbuild.
6. `package_mobile.py` — build the separate offline HTML artifact.

The historical `prepare_data.py`, `extract_cached.py`, `httpfile.py`, and
`chunk_reader.py` are retained as alternative extraction paths, not required
for the compact published artifact. They document the failed/optimized paths
and must not be presented as the only route used.

## QA

- `verify_payload.py`: exact raw-source fluorescence round trip after the
  declared six-decimal serialization; literal root IDs; proofreading;  coordinate conversion; SWC topology; repeat-trial alignment; treadmill
  missing-data preservation.
- `qa_exhaustive.mjs`: desktop 1440×1000 and mobile 390×844; all four cells,
  actual soma raycast, geometry filters, all playback speeds/windows,
  scrub/play, brightness transform, spin/zoom/scale, details panels, and
  **6 conditions × 4 cells × 10 trials** with independently recomputed means
  and descriptive correlations. Console errors and horizontal overflow must
  be zero.
- `qa_offline.mjs`: network blocked; same four complete traces and embedded
  data structural equality; desktop/mobile interaction checks.

- Repeated-clip correlations include each trial in its own displayed average.
They are descriptive and **not** MICrONS Oracle reliability scores.

## Payload transport and review

`dataset.json` keeps the small public metadata and array manifest readable.
`dataset.arrays.zip` stores the numeric arrays and stimulus table as lossless
little-endian IEEE-754 float64 binary buffers and a versioned UTF-8 stimulus
record. The container and every array have SHA-256 hashes; `zip-reader.js`
reads bounded in-memory ZIP entries, and `packed-data.js` checks those hashes,
dimensions, and value domains before validation or rendering. This transport
change does not normalize, round, or omit scientific data. The binary asset is
also substantially smaller than a base64 JSON representation and is scanned as
binary rather than sent as an enormous prose prompt to the semantic reviewer.

`pack_payload.py` preserves the decoded source as `data/dataset.decoded.json`
locally for independent source-parity checks; that decoded cache is not a
second public dataset. It verifies every numeric array and all 464 stimulus
records exactly, and records the decoded source and binary-container SHA-256
values. The independent browser and offline checks compare the decoded values,
not just the fact that a page loads.

The page contains only public mouse neuroimaging data and public dataset
identifiers. It contains no human-subject data, credentials, private contact
information, or unpublished collaborator details.

## Review gate

This addition was prepared through an isolated PR based on current
`origin/main`; it does not replace the earlier fMOST prototype. Jules's
2026-12-04 science-dashboard instruction allows Matilde to self-publish the
science dashboard after source, interaction, privacy, and provenance checks.
Any substantive follow-up to prose, figures, or methods still uses the repo's
review lane.
