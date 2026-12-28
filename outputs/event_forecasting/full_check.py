"""Full traffic scan and conservative official park-name coverage check."""
import json
from pathlib import Path
import pandas as pd

P = Path(__file__).resolve().parent
R = P.parent
stats = []
for f in sorted((R / 'raw_data').glob('*.csv')):
    d = pd.read_csv(f, usecols=['speed','travel_time','data_as_of','link_id'])
    t = pd.to_datetime(d.data_as_of, errors='coerce')
    s = pd.to_numeric(d.speed, errors='coerce')
    stats.append(dict(file=f.name, rows=len(d), roads=d.link_id.nunique(),
        first=str(t.min()), last=str(t.max()), invalid_timestamp=int(t.isna().sum()),
        zero_zero=int(((s == 0)&(d.travel_time == 0)).sum()),
        negative=int((s < 0).sum()), missing_speed=int(s.isna().sum()),
        duplicate_road_timestamp=int(d.duplicated(['link_id','data_as_of']).sum())))
pd.DataFrame(stats).to_csv(P / 'traffic_full_quality.csv', index=False)
events = pd.read_csv(next(R.glob('nyc_permitted_events*.csv')))
parks = json.loads((P / 'parks.json').read_text())
names = {}
for p in parks:
    for field in ['name311','signname']:
        name = p.get(field, '').strip().casefold()
        if name: names.setdefault(name, set()).add(p.get('gispropnum'))
venue = events.event_location.fillna('').str.split(':').str[0].str.strip().str.casefold()
coverage = pd.DataFrame({'location':events.event_location, 'parent_name':venue})
coverage['official_park_ids'] = venue.map(lambda x: '|'.join(sorted(str(v) for v in names.get(x,set()))))
coverage['parent_name_matched'] = coverage.official_park_ids.ne('')
coverage.groupby(['location','parent_name','official_park_ids','parent_name_matched'],dropna=False).size().reset_index(name='rows').to_csv(P/'venue_parent_coverage.csv',index=False)
summary = {'traffic_rows':sum(x['rows'] for x in stats),
    'empty_daily_files':sum(x['rows']==0 for x in stats),
    'event_rows_with_exact_parent_park_name':int(coverage.parent_name_matched.sum()),
    'note':'Parent park matches are NOT verified event coordinates. No centroid substitution.'}
(P/'full_check.json').write_text(json.dumps(summary,indent=2))
print(summary)
