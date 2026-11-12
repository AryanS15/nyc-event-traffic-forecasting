"""Join event permit-area identifiers to official NYC permit-area geometry."""
import json
from pathlib import Path
import pandas as pd
P = Path(__file__).resolve().parent
areas = json.loads((P/'permit_areas.json').read_text())
lookup = {}
for area in areas:
    key = area.get('cemsid')
    if key and area.get('multipolygon'):
        lookup.setdefault(key, []).append(area)
events = pd.read_csv(next(P.parent.glob('nyc_permitted_events*.csv')),dtype={'cemsid':str})
rows = []
for i,r in events.iterrows():
    ids = [x.strip() for x in str(r.cemsid).split(',') if x.strip()]
    matches = [lookup[x][0] for x in ids if x in lookup and len(lookup[x]) == 1]
    rows.append({'source_row':i,'event_id':r.event_id,'permit_area_ids':'|'.join(x['cemsid'] for x in matches),
        'requested_area_count':len(ids),'matched_area_count':len(matches),
        'all_areas_matched':bool(ids) and len(matches)==len(ids)})
d = pd.DataFrame(rows)
d.to_csv(P/'event_area_matches.csv',index=False)
summary = {'event_rows':len(d),'fully_matched_rows':int(d.all_areas_matched.sum()),
 'partly_matched_rows':int((d.matched_area_count.gt(0)&~d.all_areas_matched).sum()),
 'source':'https://data.cityofnewyork.us/resource/c5vm-g2dk.json',
 'limitation':'Current permit-area geometries; historical geometry stability unverified. Multi-area events require union geometry, not arbitrary first-area selection.'}
(P/'event_area_match_summary.json').write_text(json.dumps(summary,indent=2))
print(summary)
