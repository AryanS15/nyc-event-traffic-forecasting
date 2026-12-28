"""Resolve event areas from official NYC maps and recover encoded road geometries.

Exact CEMS joins first, then unique property/athletic-field joins. Park-wide
fallbacks are explicitly approximate. Never invent street-closure coordinates.
"""
import csv
import gzip
import hashlib
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAPS = ROOT / 'data_set/nyc_map_reference'
OUT = ROOT / 'outputs/cbma/geocoding'
BOROUGH = {'B': 'Brooklyn', 'M': 'Manhattan', 'Q': 'Queens', 'X': 'Bronx', 'R': 'Staten Island'}


def norm(value):
    value = unicodedata.normalize('NFKD', str(value)).encode('ascii', 'ignore').decode().lower().replace('&','and')
    return re.sub(r'[^a-z0-9]', '', value)


def inside_ring(point, ring):
    x,y = point
    inside = False
    for a,b in zip(ring,ring[1:]+ring[:1]):
        if (a[1]>y)!=(b[1]>y) and x < (b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]:
            inside = not inside
    return inside


def inside_polygon(point, polygon):
    return inside_ring(point,polygon[0]) and not any(inside_ring(point,hole) for hole in polygon[1:])


def representative(geometry):
    polygons = geometry['coordinates'] if geometry['type']=='MultiPolygon' else [geometry['coordinates']]
    def area(ring):
        return abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(ring,ring[1:]+ring[:1])))
    polygons = sorted(polygons,key=lambda p:area(p[0]),reverse=True)
    for polygon in polygons:
        ring = polygon[0]
        # Use a scanline strictly between vertex latitudes, then select an interior interval.
        ys = sorted(set(p[1] for p in ring))
        if len(ys)<2:
            continue
        mid = (ys[0]+ys[-1])/2
        intervals = sorted(((a+b)/2 for a,b in zip(ys,ys[1:])),key=lambda y:abs(y-mid))
        for y in intervals:
            xs = []
            for boundary in polygon:
                for a,b in zip(boundary,boundary[1:]+boundary[:1]):
                    if (a[1]>y)!=(b[1]>y):
                        xs.append(a[0]+(b[0]-a[0])*(y-a[1])/(b[1]-a[1]))
            xs.sort()
            candidates = sorted(((b-a,(a+b)/2,y) for a,b in zip(xs,xs[1:])),reverse=True)
            for _,x,y in candidates:
                if inside_polygon((x,y),polygon):
                    return [x,y]
    raise ValueError('No interior representative point')


def decode_polyline(value):
    index=lat=lon=0
    points=[]
    while index<len(value):
        deltas=[]
        for _ in range(2):
            result=shift=0
            while True:
                if index>=len(value) or shift>35:
                    raise ValueError('Invalid encoded polyline')
                b=ord(value[index])-63
                index+=1
                if not 0<=b<=63:
                    raise ValueError('Invalid encoded character')
                result|=(b&31)<<shift
                shift+=5
                if b<32:
                    break
            deltas.append(~(result>>1) if result&1 else result>>1)
        lat+=deltas[0];lon+=deltas[1]
        points.append([lon/1e5,lat/1e5])
    return points


def meters(a,b):
    return math.hypot((a[0]-b[0])*111320*math.cos(math.radians((a[1]+b[1])/2)),(a[1]-b[1])*111320)


def write_csv(path,rows,fields):
    with path.open('w',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=fields);writer.writeheader();writer.writerows(rows)


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    features={}; cems=defaultdict(set); parks=defaultdict(set); athletic=defaultdict(set)
    rejected_features=[]
    def add_feature(kind,row):
        geometry=row.get('multipolygon')
        if not geometry:
            return None
        ident=str(row.get('system') or row.get('objectid') or row.get('gisobjid') or row.get('gispropnum'))
        key=kind+':'+ident
        if key in features:
            # Multiple polygons with the same system ID must not overwrite one another.
            if features[key]['geometry']!=geometry:
                key+=':'+hashlib.sha256(json.dumps(geometry,sort_keys=True).encode()).hexdigest()[:12]
            else:
                return key
        try:
            point=representative(geometry)
        except (ValueError,KeyError,IndexError):
            rejected_features.append(key);return None
        polygons=geometry['coordinates'] if geometry['type']=='MultiPolygon' else [geometry['coordinates']]
        if not all(-75<x<-72 and 40<y<42 for polygon in polygons for ring in polygon for x,y,*_ in ring):
            rejected_features.append(key);return None
        radius=max(meters(point,p) for polygon in polygons for ring in polygon for p in ring)
        features[key]={'type':'Feature','id':key,'geometry':geometry,'properties':{
            'geometry_id':key,'source_kind':kind,'source_id':ident,'cemsid':row.get('cemsid',''),
            'name':row.get('name') or row.get('signname') or row.get('system',''),
            'property_name':row.get('propertyname') or row.get('name311') or '',
            'gispropnum':row.get('gispropnum',''),'borough':BOROUGH.get(row.get('borough'),row.get('borough','')),
            'representative_longitude':point[0],'representative_latitude':point[1],
            'representative_point_max_boundary_distance_m':round(radius,2)}}
        return key
    for row in json.loads((MAPS/'permit_areas.json').read_text()):
        key=add_feature('permit_area',row)
        if key and row.get('cemsid'):
            cems[str(row['cemsid'])].add(key)
    for row in json.loads((MAPS/'park_properties.json').read_text()):
        if row.get('retired') is True:
            continue
        key=add_feature('park_property',row)
        if key:
            for field in ('signname','name311'):
                if row.get(field):
                    parks[(BOROUGH.get(row.get('borough')),norm(row[field]))].add(key)
    for row in json.loads((MAPS/'athletic_facilities.json').read_text()):
        if row.get('featurestatus','Active').lower()!='active':
            continue
        key=add_feature('athletic_facility',row)
        if key:
            system=row.get('system','').split('-')
            kind=norm(system[-2]) if len(system)>2 else ''
            number=row.get('field_number','').strip()
            if number.isdigit():
                athletic[(row.get('gispropnum',''),kind,int(number))].add(key)
    event_path=next((ROOT/'data_set/NYC_Permitted_Events_Historical_2026-11-12').glob('*.csv'))
    with event_path.open(encoding='utf-8-sig',newline='') as handle:
        events=list(csv.DictReader(handle))
    stats=Counter();location_rows={}; unresolved=[];used=set();resolution_cache={}
    match_fields=['source_row_number','event_id','occurrence_id','location_key','geometry_id','latitude','longitude','match_method','match_precision','confidence','all_cems_ids_resolved','source_dataset_url']
    dataset_urls={'permit_area':'https://data.cityofnewyork.us/d/c5vm-g2dk','park_property':'https://data.cityofnewyork.us/d/enfh-gkve','athletic_facility':'https://data.cityofnewyork.us/d/qnem-b8re'}
    with gzip.open(OUT/'event_location_matches.csv.gz','wt',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=match_fields);writer.writeheader()
        for index,row in enumerate(events,2):
            borough=row['event_borough'].strip();text=row['event_location'].strip()
            cache_key=(borough,text,row['cemsid'])
            if cache_key not in resolution_cache:
                ids=re.findall(r'\d+',row['cemsid']);matches={}; reasons=[]
                for ident in ids:
                    candidates={k for k in cems.get(ident,set()) if features[k]['properties']['borough']==borough}
                    if candidates:
                        for key in candidates:
                            matches[key]=('exact_cems_id','permit_area_polygon')
                    else:
                        reasons.append('unmatched_cems_id:'+ident)
                all_cems=bool(ids) and not reasons
                if not all_cems:
                    parts=re.findall(r'(?:^|,)\s*([^,:]+):\s*([^,]*)',text)
                    if not parts and ':' not in text and ',' not in text:
                        parts=[(text,'')]
                    for park_name,detail in parts:
                        park_keys=parks.get((borough,norm(park_name)),set())
                        # A unique named property is required; aliases never become fuzzy guesses.
                        if len(park_keys)!=1:
                            continue
                        park_key=next(iter(park_keys));prop=features[park_key]['properties']['gispropnum']
                        facility=re.fullmatch(r'\s*([A-Za-z /]+)[- ]+(\d+)\s*',detail)
                        specific=set()
                        if facility:
                            kind=norm(facility[1]);number=int(facility[2])
                            specific=athletic.get((prop,kind,number),set())
                        if len(specific)==1:
                            key=next(iter(specific));matches.setdefault(key,('unique_park_sport_field_number','athletic_facility_polygon'))
                        elif not matches:
                            matches[park_key]=('exact_park_name_and_borough','park_wide_approximation')
                resolution_cache[cache_key]=(matches,all_cems,reasons)
            matches,all_cems,reasons=resolution_cache[cache_key]
            stats['source_records']+=1
            stats['records_with_any_coordinates']+=bool(matches)
            stats['records_all_cems_ids_resolved']+=all_cems
            stats['records_with_specific_area_match']+=any(precision!='park_wide_approximation' for method,precision in matches.values())
            stats['records_with_park_wide_approximation']+=any(precision=='park_wide_approximation' for method,precision in matches.values())
            location_key=hashlib.sha256((borough+'|'+text).encode()).hexdigest()[:24]
            occurrence=hashlib.sha256((row['event_id']+'|'+row['start_date_time']+'|'+row['end_date_time']).encode()).hexdigest()[:24]
            for key,(method,precision) in matches.items():
                used.add(key);props=features[key]['properties']
                entry={'source_row_number':index,'event_id':row['event_id'],'occurrence_id':occurrence,
                    'location_key':location_key,'geometry_id':key,'latitude':props['representative_latitude'],
                    'longitude':props['representative_longitude'],'match_method':method,'match_precision':precision,
                    'confidence':{'exact_cems_id':'high_identifier_match','unique_park_sport_field_number':'medium_structured_match','exact_park_name_and_borough':'approximate_property_only'}[method],
                    'all_cems_ids_resolved':all_cems,'source_dataset_url':dataset_urls[props['source_kind']]}
                writer.writerow(entry);stats['record_geometry_associations']+=1
                location_rows[(location_key,key)]={k:v for k,v in entry.items() if k not in ('source_row_number','event_id','occurrence_id','all_cems_ids_resolved')}
                location_rows[(location_key,key)].update(event_borough=borough,event_location=text,
                    representative_point_max_boundary_distance_m=props['representative_point_max_boundary_distance_m'])
            if not matches or not all_cems:
                unresolved.append({'source_row_number':index,'event_id':row['event_id'],'location_key':location_key,
                    'event_borough':borough,'event_location':text,'cemsid':row['cemsid'],
                    'status':'unresolved' if not matches else 'partial_or_approximate',
                    'reason':';'.join(reasons) or 'no_exact_cems_match; text requires verified street/venue resolution'})
    write_csv(OUT/'location_coordinates.csv',location_rows.values(),
        ['location_key','geometry_id','latitude','longitude','match_method','match_precision','confidence','source_dataset_url','event_borough','event_location','representative_point_max_boundary_distance_m'])
    write_csv(OUT/'unresolved_or_partial_events.csv',unresolved,
        ['source_row_number','event_id','location_key','event_borough','event_location','cemsid','status','reason'])
    (OUT/'event_area_geometries.geojson').write_text(json.dumps({'type':'FeatureCollection','features':[features[key] for key in sorted(used)]},separators=(',',':')))
    with (ROOT/'outputs/cbma/raw_preparation/road_geometry_candidates.csv').open() as handle:
        local={row['link_id']:row for row in csv.DictReader(handle)}
    candidates=defaultdict(list)
    for row in json.loads((MAPS/'traffic_links.json').read_text()):
        if row.get('link_id') in local:
            candidates[row['link_id']].append(row)
    road_features=[];road_audit=[]
    for road,old in sorted(local.items()):
        prefix=[]
        for point in old['link_points'].split():
            try:
                lat,lon=map(float,point.split(','));prefix.append([lon,lat])
            except ValueError:
                break
            if len(prefix)==3:
                break
        valid={}
        for row in candidates.get(road,[]):
            if norm(row.get('link_name',''))!=norm(old['link_name']):
                continue
            encoded=row.get('encoded_poly_line','')
            variants=[(encoded,'as_supplied')]
            for candidate,label in [(encoded.replace('\\\\','\\'),'unescape_doubled_backslash'),
                                    (re.sub(r'\\+\|','|',encoded),'remove_transport_escape_before_pipe')]:
                if candidate not in {v for v,_ in variants}:
                    variants.append((candidate,label))
            for variant,label in variants:
                try:
                    points=decode_polyline(variant)
                except ValueError:
                    continue
                if len(points)<2 or not all(-75<x<-72 and 40<y<42 for x,y in points):
                    continue
                error=max((meters(a,b) for a,b in zip(prefix,points[:len(prefix)])),default=1e9)
                levels=row.get('encoded_poly_line_lvls','')
                if len(points)<len(prefix) or error>20 or (levels and len(levels)!=len(points)):
                    continue
                valid[json.dumps(points)]=(points,row,label,error)
        status='recovered' if len(valid)==1 else ('ambiguous_geometry_versions' if valid else 'unresolved')
        audit={'link_id':road,'link_name':old['link_name'],'status':status,'valid_geometry_versions':len(valid)}
        if len(valid)==1:
            points,row,label,error=next(iter(valid.values()))
            props={'link_id':road,'link_name':old['link_name'],'borough':old['borough'],
                'source_url':'https://data.cityofnewyork.us/d/i4gi-tjb9','source_observation_time':row.get('data_as_of',''),
                'decode_variant':label,'prefix_max_error_m':round(error,3),'vertices':len(points),
                'validation':'same_link_id_and_name; first_three_historical_vertices_within_20m; encoded_level_count_matches',
                'historical_geometry_caveat':'reference polyline matches historical prefix; full historical shape not independently certified'}
            road_features.append({'type':'Feature','id':road,'properties':props,'geometry':{'type':'LineString','coordinates':points}})
            audit.update(vertices=len(points),prefix_max_error_m=round(error,3),source_observation_time=row.get('data_as_of',''))
        road_audit.append(audit)
    (OUT/'road_links_recovered.geojson').write_text(json.dumps({'type':'FeatureCollection','features':road_features},separators=(',',':')))
    write_csv(OUT/'road_geometry_recovery.csv',road_audit,['link_id','link_name','status','valid_geometry_versions','vertices','prefix_max_error_m','source_observation_time'])
    stats['distinct_location_strings_with_coordinates']=len({key for key,_ in location_rows})
    stats['distinct_mapped_geometry_features']=len(used)
    stats['road_links_recovered']=len(road_features)
    stats['road_links_total']=len(local)
    stats['rejected_map_features']=len(rejected_features)
    report={'status':'official_map_geocoding_complete_with_flagged_unresolved_locations','counts':dict(stats),
        'sources':dataset_urls,'road_source':'https://data.cityofnewyork.us/d/i4gi-tjb9',
        'assumptions':['Coordinates are representative interior points of official polygons, not measured event entrance coordinates.',
            'Use full polygons for spatial distances; park-wide representatives are not precise sub-venue locations.',
            'CEMS IDs are matched with borough checks. Athletic matches require a unique park/sport/field-number combination.',
            'Multiple matched polygons remain separate associations; do not duplicate road-time training targets.',
            'All CEMS IDs resolved is stronger than any-coordinate coverage. Partial matches retain unresolved IDs.',
            'Current official park geometry is a reference snapshot; it does not certify historical boundaries or schedule publication.',
            'No name-only street centroids, fuzzy matches or inferred parade routes were inserted.'],
        'unresolved_map_features':rejected_features}
    (OUT/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report['counts']),flush=True)


if __name__=='__main__':
    main()
