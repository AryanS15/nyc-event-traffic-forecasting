"""Cache official public NYC geographic reference data with provenance."""
import hashlib
import json
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data_set/nyc_map_reference'
DATASETS = {'permit_areas': 'c5vm-g2dk', 'park_properties': 'enfh-gkve', 'traffic_links': 'i4gi-tjb9', 'athletic_facilities': 'qnem-b8re'}


def fetch(url):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'NYC-event-traffic-research/1.0'}), timeout=45) as response:
                return response.read()
        except Exception:
            if attempt == 2:
                raise
            time.sleep(1 + attempt)


def download(item):
    name, dataset = item
    records = []
    target = OUT / f'{name}.json'
    manifest_path = OUT / 'manifest.json'
    if target.exists() and manifest_path.exists():
        for entry in json.loads(manifest_path.read_text()).get('datasets', []):
            if entry['name'] == name and entry.get('combined_sha256') == hashlib.sha256(target.read_bytes()).hexdigest():
                return entry
    if name == 'traffic_links' and not target.exists() and (OUT / 'traffic_links_page_000000.json').exists():
        # This official row sample contains all 125 project links. Retain source
        # timestamps; downstream recovery verifies IDs/names and historical prefixes.
        rows = json.loads((OUT / 'traffic_links_page_000000.json').read_text())
        unique = {json.dumps({k:r.get(k) for k in ('link_id','encoded_poly_line','encoded_poly_line_lvls')},sort_keys=True):r for r in rows}
        target.write_text(json.dumps(list(unique.values()), separators=(',', ':')))
    if target.exists() and (OUT / f'{name}_schema.json').exists():
        pages = sorted(OUT.glob(f'{name}_page_*.json'))
        for page_path in pages:
            offset = int(page_path.stem.rsplit('_', 1)[1])
            url = f'https://data.cityofnewyork.us/resource/{dataset}.json?' + urllib.parse.urlencode({'$limit': 2000, '$offset': offset, '$order': ':id'})
            records.append({'url': url, 'file': page_path.name, 'sha256': hashlib.sha256(page_path.read_bytes()).hexdigest(), 'rows': len(json.loads(page_path.read_text()))})
        return {'name': name, 'dataset_id': dataset, 'rows': len(json.loads(target.read_text())),
                'source': f'https://data.cityofnewyork.us/d/{dataset}', 'requests': records,
                'combined_file': target.name, 'combined_sha256': hashlib.sha256(target.read_bytes()).hexdigest(), 'cache_reused': True}
    meta_url = f'https://data.cityofnewyork.us/api/views/{dataset}.json'
    metadata = fetch(meta_url)
    (OUT / f'{name}_schema.json').write_bytes(metadata)
    records.append({'url': meta_url, 'file': f'{name}_schema.json', 'sha256': hashlib.sha256(metadata).hexdigest()})
    rows = []
    for offset in range(0, 100000, 2000):
        params = {'$limit': 2000, '$offset': offset, '$order': ':id'}
        if name == 'traffic_links':
            # A recent sample supplies repeated references to each monitored link.
            # Avoid DISTINCT over the source's multi-year traffic observation table.
            params = {'$limit': 1000}
        query = urllib.parse.urlencode(params)
        url = f'https://data.cityofnewyork.us/resource/{dataset}.json?{query}'
        payload = fetch(url)
        filename = f'{name}_page_{offset:06d}.json'
        (OUT / filename).write_bytes(payload)
        page = json.loads(payload)
        if not isinstance(page, list):
            raise ValueError(f'Invalid source response: {name}')
        records.append({'url': url, 'file': filename, 'sha256': hashlib.sha256(payload).hexdigest(), 'rows': len(page)})
        rows.extend(page)
        if name == 'traffic_links' or len(page) < 2000:
            break
    else:
        raise ValueError(f'{name}: pagination exceeded expected size')
    target.write_text(json.dumps(rows, separators=(',', ':')))
    print(f'{name}: {len(rows):,} rows', flush=True)
    return {'name': name, 'dataset_id': dataset, 'rows': len(rows),
            'source': f'https://data.cityofnewyork.us/d/{dataset}', 'requests': records,
            'combined_file': target.name, 'combined_sha256': hashlib.sha256(target.read_bytes()).hexdigest(),
            'source_rows_updated_epoch': json.loads(metadata).get('rowsUpdatedAt')}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    results = []
    failures = []
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = [(name,executor.submit(download,(name,ident))) for name,ident in DATASETS.items()]
        for name,future in futures:
            try:
                results.append(future.result())
            except Exception as error:
                failures.append({'dataset': name, 'error': str(error)})
                print(f'{name}: download failed: {error}',flush=True)
    (OUT / 'manifest.json').write_text(json.dumps({'retrieved_at_utc': datetime.now(timezone.utc).isoformat(), 'datasets': results, 'failures': failures}, indent=2) + '\n')


if __name__ == '__main__':
    main()
