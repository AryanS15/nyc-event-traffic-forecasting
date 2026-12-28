"""Fetch public NYC supporting data; preserves raw responses and hashes."""
import hashlib,json,urllib.request
from pathlib import Path
P=Path(__file__).resolve().parent
sources={'permit_areas.json':'https://data.cityofnewyork.us/resource/c5vm-g2dk.json?$limit=50000',
 'road_geometry.json':'https://data.cityofnewyork.us/resource/i4gi-tjb9.json?$select=link_id,encoded_poly_line,link_name,borough&$limit=500',
 'traffic_metadata.json':'https://data.cityofnewyork.us/api/views/i4gi-tjb9.json',
 'parks.json':'https://data.cityofnewyork.us/resource/enfh-gkve.json?$limit=5000'}
manifest=[]
for name,url in sources.items():
    path=P/name
    if not path.exists():
        with urllib.request.urlopen(url,timeout=120) as response:payload=response.read()
        json.loads(payload)
        path.write_bytes(payload)
    payload=path.read_bytes();json.loads(payload)
    manifest.append(dict(file=name,url=url,bytes=len(payload),sha256=hashlib.sha256(payload).hexdigest()))
(P/'source_manifest.json').write_text(json.dumps(manifest,indent=2))
