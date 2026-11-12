"""Verify coordinate artifacts, write coverage report and create a self-contained map."""
import csv
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

from geocode_nyc_events import inside_polygon, meters

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs/cbma/geocoding'


def main():
    summary=json.loads((OUT/'summary.json').read_text());counts=summary['counts']
    features=json.loads((OUT/'event_area_geometries.geojson').read_text())['features']
    geo={f['id']:f for f in features}
    for feature in features:
        p=feature['properties'];point=[p['representative_longitude'],p['representative_latitude']]
        geometry=feature['geometry'];polygons=geometry['coordinates'] if geometry['type']=='MultiPolygon' else [geometry['coordinates']]
        assert any(inside_polygon(point,polygon) for polygon in polygons),feature['id']
    events_file=next((ROOT/'data_set/NYC_Permitted_Events_Historical_2026-11-12').glob('*.csv'))
    with events_file.open(encoding='utf-8-sig',newline='') as handle:
        events=list(csv.DictReader(handle))
    records=set();specific=set();approximate=set();complete=set();pairs=set();methods=Counter();examples={}
    with gzip.open(OUT/'event_location_matches.csv.gz','rt') as handle:
        for row in csv.DictReader(handle):
            index=int(row['source_row_number']);source=events[index-2]
            assert source['event_id']==row['event_id']
            feature=geo[row['geometry_id']];props=feature['properties']
            assert source['event_borough'].strip()==props['borough']
            point=[float(row['longitude']),float(row['latitude'])]
            assert meters(point,[props['representative_longitude'],props['representative_latitude']])<0.001
            pair=index,row['geometry_id'];assert pair not in pairs;pairs.add(pair)
            records.add(index);methods[row['match_method']]+=1
            if row['match_precision']=='park_wide_approximation':approximate.add(index)
            else:specific.add(index)
            if row['all_cems_ids_resolved']=='True':complete.add(index)
            if row['match_method']=='exact_cems_id':
                assert str(props['cemsid']) in [x.strip() for x in source['cemsid'].split(',') if x.strip()]
            examples.setdefault(row['geometry_id'],source['event_location'])
    assert len(records)==counts['records_with_any_coordinates']
    assert len(specific)==counts['records_with_specific_area_match']
    assert len(approximate)==counts['records_with_park_wide_approximation']
    assert len(complete)==counts['records_all_cems_ids_resolved']
    assert len(pairs)==counts['record_geometry_associations']
    manifest=json.loads((ROOT/'data_set/nyc_map_reference/manifest.json').read_text())
    for dataset in manifest['datasets']:
        path=ROOT/'data_set/nyc_map_reference'/dataset['combined_file']
        assert hashlib.sha256(path.read_bytes()).hexdigest()==dataset['combined_sha256']
    roads=json.loads((OUT/'road_links_recovered.geojson').read_text())['features']
    assert len(roads)==counts['road_links_recovered']
    assert len({f['id'] for f in roads})==len(roads)
    for f in roads:
        assert f['properties']['prefix_max_error_m']<=20
        assert f['properties']['vertices']==len(f['geometry']['coordinates'])
    verification={'status':'passed','polygon_representative_points_verified_inside':len(features),
        'event_geometry_associations_verified':len(pairs),'records_with_coordinates_verified':len(records),
        'borough_and_exact_cems_joins_verified':True,'source_combined_checksums_verified':True,
        'unique_recovered_road_links_verified':len(roads),'association_counts_by_method':dict(methods)}
    (OUT/'verification.json').write_text(json.dumps(verification,indent=2)+'\n')
    payload={'points':[[f['properties']['representative_longitude'],f['properties']['representative_latitude'],
        f['properties']['source_kind'],examples.get(f['id'],f['properties']['name']),
        f['id'],f['properties']['borough']] for f in features],
        'roads':[{'points':f['geometry']['coordinates'],'name':f['properties']['link_name']} for f in roads]}
    template='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NYC event coordinate review</title><style>*{box-sizing:border-box}body{margin:0;background:#f0f3f5;color:#162f3b;font:15px system-ui,sans-serif}main{max-width:1200px;margin:auto;padding:24px}h1{font-size:26px;margin:0 0 8px}p{line-height:1.5}section{background:white;border:1px solid #ccd6dc;border-radius:12px;overflow:hidden}nav{padding:14px;display:flex;gap:12px;flex-wrap:wrap;align-items:center}input,select,button{font:inherit;padding:8px;border:1px solid #a6b9c4;border-radius:6px;background:white}input{min-width:250px}canvas{width:100%;height:650px;display:block;background:#f8fafb;touch-action:none;cursor:grab}#info{padding:14px;min-height:68px;border-top:1px solid #d5dfe5}small{display:block;color:#46606d;line-height:1.5}.legend{display:flex;gap:20px;flex-wrap:wrap;font-size:13px;padding:0 14px 12px}.teal{color:#008576}.orange{color:#bf6e15}.blue{color:#276dc0}</style>
<main><h1>NYC event coordinate review</h1><p>Official NYC park and permit-area locations, athletic fields and recovered monitored-road polylines.</p><section><nav><input id="search" aria-label="Search locations" placeholder="Search park, location or borough"><select id="filter" aria-label="Filter geometry type"><option value="">All mapped areas</option value="permit_area">Permit areas</option><option value="athletic_facility">Athletic fields</option><option value="park_property">Park-wide approximations</option></select><button id="reset">Reset view</button></nav><div class="legend"><span class="teal">● Specific area / field</span><span class="orange">● Park-wide representative</span><span class="blue">━ Monitored road reference</span></div><canvas id="map" aria-label="Interactive NYC coordinate plot. Drag to pan and scroll to zoom."></canvas><div id="info">Hover over a marker to inspect its location and source geometry ID.</div></section><p><small>This is a coordinate plot with road context, not a street basemap. Markers are interior representative points of polygons; they are not measured event entrances. Use full polygons for distance calculations. Park-wide points have lower location precision. Unresolved locations are excluded. Drag to pan, scroll to zoom; no external services or map tiles are loaded.</small></p></main>
<script>const DATA=__DATA__;const canvas=document.getElementById('map'),ctx=canvas.getContext('2d'),info=document.getElementById('info');const search=document.getElementById('search'),filter=document.getElementById('filter');let scale=1,ox=0,oy=0,drag=null,width=0,height=650;const cos=Math.cos(40.7*Math.PI/180);const project=p=>[p[0]*cos,-p[1]];let shown=[];function screen(p){const q=project(p);return[q[0]*scale+ox,q[1]*scale+oy]}function fit(){const points=DATA.points.map(p=>project(p));let xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);const xmin=Math.min(...xs),xmax=Math.max(...xs),ymin=Math.min(...ys),ymax=Math.max(...ys);scale=Math.min((width-70)/(xmax-xmin),(height-70)/(ymax-ymin));ox=width/2-(xmin+xmax)*scale/2;oy=height/2-(ymin+ymax)*scale/2;draw()}function draw(){ctx.clearRect(0,0,width,height);ctx.strokeStyle='#e1e8ec';ctx.fillStyle='#607887';ctx.font='11px system-ui';for(let lon=-74.4;lon<-73.5;lon+=0.1){let x=screen([lon,40.7])[0];ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,height);ctx.stroke();ctx.fillText(lon.toFixed(1)+'°',x+3,height-8)}for(let lat=40.4;lat<41.1;lat+=0.1){let y=screen([-74,lat])[1];ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(width,y);ctx.stroke();ctx.fillText(lat.toFixed(1)+'°',5,y-4)}ctx.strokeStyle='#276dc0';ctx.lineWidth=1.4;for(const road of DATA.roads){ctx.beginPath();road.points.forEach((p,i)=>{let[x,y]=screen(p);i?ctx.lineTo(x,y):ctx.moveTo(x,y)});ctx.stroke()}const term=search.value.toLowerCase();shown=DATA.points.filter(p=>(!filter.value||p[2]===filter.value)&&(!term||p.slice(3).join(' ').toLowerCase().includes(term)));for(const p of shown){const[x,y]=screen(p);if(x<0||x>width||y<0||y>height)continue;ctx.fillStyle=p[2]==='park_property'?'#bf6e15':'#008576';ctx.globalAlpha=.73;ctx.beginPath();ctx.arc(x,y,term?4.4:2.7,0,Math.PI*2);ctx.fill()}ctx.globalAlpha=1}function resize(){width=canvas.clientWidth;let ratio=window.devicePixelRatio||1;canvas.width=width*ratio;canvas.height=height*ratio;ctx.setTransform(ratio,0,0,ratio,0,0);fit()}canvas.addEventListener('wheel',e=>{e.preventDefault();const r=canvas.getBoundingClientRect(),x=e.clientX-r.left,y=e.clientY-r.top,f=Math.exp(-e.deltaY*.001);ox=x-(x-ox)*f;oy=y-(y-oy)*f;scale*=f;draw()},{passive:false});canvas.addEventListener('pointerdown',e=>{drag=[e.clientX,e.clientY,ox,oy];canvas.setPointerCapture(e.pointerId)});canvas.addEventListener('pointerup',()=>drag=null);canvas.addEventListener('pointermove',e=>{if(drag){ox=drag[2]+e.clientX-drag[0];oy=drag[3]+e.clientY-drag[1];draw();return}const r=canvas.getBoundingClientRect(),x=e.clientX-r.left,y=e.clientY-r.top;let best=null,d=81;for(const p of shown){let[a,b]=screen(p),dist=(a-x)**2+(b-y)**2;if(dist<d){d=dist;best=p}}if(best)info.textContent=best[3]+' · '+best[5]+' · '+best[1].toFixed(6)+', '+best[0].toFixed(6)+' · '+best[4]});search.addEventListener('input',draw);filter.addEventListener('change',draw);document.getElementById('reset').onclick=()=>{search.value='';filter.value='';fit()};window.addEventListener('resize',resize);resize();</script></html>'''
    (OUT/'coordinate_review.html').write_text(template.replace('__DATA__',json.dumps(payload,separators=(',',':')).replace('<','\\u003c')))
    total=counts['source_records'];unmatched=total-counts['records_with_any_coordinates']
    lines=['# NYC map-based event coordinates','',
        f'Coordinates were assigned to **{counts["records_with_any_coordinates"]:,} of {total:,} event records ({counts["records_with_any_coordinates"]/total:.1%})**, covering {counts["distinct_location_strings_with_coordinates"]:,} distinct borough/location strings. {unmatched:,} records have no reliable match.', '',
        f'- {counts["records_with_specific_area_match"]:,} records have at least one specific permit-area or uniquely matched athletic-facility polygon.',
        f'- {counts["records_with_park_wide_approximation"]:,} records include a park-wide approximation. These counts can overlap for multi-location records.',
        f'- {counts["records_all_cems_ids_resolved"]:,} records have every supplied CEMS ID resolved by an exact ID and borough match.',
        f'- {counts["road_links_recovered"]} of {counts["road_links_total"]} road links have a recovered encoded polyline passing the strict source-ID/name, vertex-prefix and encoded-level checks.', '',
        '## Files', '',
        '- [Coordinate review map](coordinate_review.html): self-contained, searchable and zoomable; no map tiles or external services required.',
        '- [Location coordinates](location_coordinates.csv): latitude/longitude, polygon ID, source URL, match method, confidence and spatial precision. Multiple rows per location are preserved.',
        '- `event_location_matches.csv.gz`: associations keyed by source CSV row, event ID and occurrence ID. Join on source row number/occurrence ID, not event ID alone.',
        '- `event_area_geometries.geojson`: matched full polygons. Prefer these to representative points when measuring proximity to roads.',
        '- `road_links_recovered.geojson` and `road_geometry_recovery.csv`: validated reference polylines and unresolved road flags.',
        '- `unresolved_or_partial_events.csv`: no-match, partially matched and approximate records for review. Approximate is not the same as unresolved.',
        '- `verification.json`: passed polygon-inside, borough, ID, uniqueness, source-checksum and coordinate consistency checks.', '',
        '## Sources and matching', '',
        '1. NYC Parks Permit Areas: https://data.cityofnewyork.us/d/c5vm-g2dk — direct CEMS ID plus borough joins.',
        '2. NYC Parks Properties: https://data.cityofnewyork.us/d/enfh-gkve — unique normalized park-name and borough matches.',
        '3. Athletic Facilities: https://data.cityofnewyork.us/d/qnem-b8re — unique matched park-property ID, sport and field-number combinations.',
        '4. DOT Traffic Speeds: https://data.cityofnewyork.us/d/i4gi-tjb9 — encoded polylines, checked against project IDs/names and the first three historical vertices.',
        'The cached public source responses and SHA-256 provenance are in data_set/nyc_map_reference. Source polygons are reference snapshots, not proof of historical boundary or entrance positions.', '',
        '## Interpretation', '', *['- '+item for item in summary['assumptions']],
        '- Polygon-derived interior points are not independently surveyed geocodes. The boundary-distance field describes spatial extent, not statistical positional accuracy.',
        '- Some road encodings include escaped transport characters. Deterministic decoding alternatives are accepted only when bounds, vertex count and historical-prefix checks pass; the selected variant is recorded.',
        '- Unresolved roads include malformed encoded geometry and conflicts with historical coordinates. No endpoints were invented or silently repaired.',
        '- This step does not resolve reversed event times, zero-speed semantics or whether historical event details were available before forecasts. Those remain separate preparation assumptions.', '',
        '## Reproduce', '', '```sh','python3 scripts/fetch_nyc_map_sources.py',
        'python3 scripts/geocode_nyc_events.py','python3 scripts/verify_and_publish_geocoding.py','```','',
        'The first command requires network access unless all cached sources and their matching manifest are present. All scripts use Python’s standard library. Original project inputs remain unchanged.','']
    (OUT/'README.md').write_text('\n'.join(lines))
    config_path=ROOT/'cbma_config.json';config=json.loads(config_path.read_text())
    config.update(status='map_geocoding_available_with_precision_flags; model_preparation_pending',
        geocoding_summary='outputs/cbma/geocoding/summary.json',event_location_matches='outputs/cbma/geocoding/event_location_matches.csv.gz',
        event_geometries='outputs/cbma/geocoding/event_area_geometries.geojson',road_geometries='outputs/cbma/geocoding/road_links_recovered.geojson')
    config_path.write_text(json.dumps(config,indent=2)+'\n')
    (ROOT/'outputs/cbma/report.md').write_text('# CBMA preparation status\n\nTraffic history and historical events have been processed. Map-based coordinates and validated reference road polylines are available with precision and unresolved-location flags.\n\n- [Map-based coordinates and review map](geocoding/README.md)\n- [Traffic preparation](raw_preparation/README.md)\n- [Event timing audit](event_preparation/README.md)\n\nFinal spatial matching, event scope, time-quality policies and chronological splits remain pending. No fitted CBMA model or test metrics are reported.\n')
    print(json.dumps(verification))


if __name__=='__main__':main()
