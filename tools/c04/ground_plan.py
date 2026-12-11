#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""C04 planar arrangement diagnostic. No elevation fitting or game admission.

Input: C03 zone-feature inventory or hash-bound D0 DBGT reference GPKG.
All coordinates are metric EN in EPSG:7791. No source feature is preferred
when classifications overlap; every cell retains all covering source IDs.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

import shapely
from shapely.affinity import translate
from shapely.geometry import Polygon, box, mapping
from shapely.ops import polygonize
from shapely.strtree import STRtree

DBGT = '48f7bf0874ef823738408dc17cbcc8c8d5552a093744ac1e27b5ac6063ba850e'
CLASSES = {'AC_VEI':'road', 'AC_PED':'pedestrian', 'UN_VOL':'building_base'}
MAX_FEATURES = 4096
MAX_CELLS = 50000
MAX_COORDS = 300000
MAX_INPUT = 32*1024*1024

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def polygon_parts(g):
    if g.geom_type == 'Polygon':
        return [g] if not g.is_empty else []
    if g.geom_type in ('MultiPolygon','GeometryCollection'):
        return [p for q in g.geoms for p in polygon_parts(q)]
    return []

def read_inventory(path):
    if path.stat().st_size > MAX_INPUT:
        raise ValueError('inventory byte budget')
    raw = path.read_bytes()
    m = json.loads(raw)
    if (m.get('source_member_sha256') != DBGT or m.get('zone_id') != 'colle-aperto-01'
            or m.get('production_admitted') is not False
            or m.get('feature_inventory_scope') != 'all_valid_selected_polygons'):
        raise ValueError('unexpected inventory identity')
    rows = []
    omitted = []
    for r in m['features']:
        layer = r['layer']
        if layer not in CLASSES:
            continue
        key = f'{layer}:{r["fid"]}'
        if layer == 'UN_VOL' and r.get('portion_semantics') != 'ground_supported':
            omitted.append({'id':key,'reason':'not established ground-supported portion'})
            continue
        parts = []
        for poly in r['original_polygon_rings_east_north_z']:
            rings = [[(x,y) for x,y,z in ring] for ring in poly]
            parts.append(Polygon(rings[0],rings[1:]))
        if not parts or any(not p.is_valid for p in parts):
            raise ValueError('invalid source polygons '+key)
        rows.append((key,CLASSES[layer],shapely.union_all(parts)))
    return rows, {'source_kind':'archived_zone_inventory','source_sha256':digest(raw),
                  'source_member_sha256':DBGT,'omitted_non_ground':omitted,
                  'inventory_complete_for_all_source_features':False}

def read_reference(path):
    from osgeo import ogr,osr
    receipt=path.parent/'reference.json'
    if receipt.stat().st_size>MAX_INPUT or path.stat().st_size>256*1024*1024:
        raise ValueError('reference byte budget')
    m=json.loads(receipt.read_bytes())
    with path.open('rb') as f: sha=hashlib.file_digest(f,'sha256').hexdigest()
    if (path.name!='dbgt-reference.gpkg' or m.get('scope')!='c04_d0_discovery_only'
            or m.get('dbgt_member_sha256')!=DBGT or m.get('production_admitted') is not False
            or m.get('outputs',{}).get(path.name,{}).get('sha256')!=sha):
        raise ValueError('reference receipt identity')
    ds = ogr.Open(str(path),0)
    if ds is None:
        raise ValueError('reference open failed')
    target = osr.SpatialReference(); target.ImportFromEPSG(7791)
    target.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    rows = []; omitted = []
    for name,kind in CLASSES.items():
        layer = ds.GetLayerByName('dbgt_'+name)
        if layer is None or layer.GetSpatialRef() is None:
            raise ValueError('missing reference layer '+name)
        s = layer.GetSpatialRef(); s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        if not s.IsSame(target):raise ValueError('unexpected CRS')
        for f in layer:
            key = f'{name}:{f.GetField("source_fid")}'
            attrs = json.loads(f.GetField('attributes_json'))
            if name == 'UN_VOL' and str(attrs.get('UN_VOL_POR')) != '01':
                omitted.append({'id':key,'reason':'not established ground-supported portion'})
                continue
            raw = bytes(f.GetGeometryRef().ExportToIsoWkb())
            # The export is a derived source, not the original source member.
            g = shapely.force_2d(shapely.from_wkb(raw))
            if not g.is_valid or g.geom_type not in ('Polygon','MultiPolygon'):
                raise ValueError('invalid reference polygon '+key)
            rows.append((key,kind,g))
            if len(rows)>MAX_FEATURES:raise ValueError('feature budget')
    ds=None
    return rows, {'source_kind':'derived_dbgt_reference','source_sha256':sha,
                  'source_member_sha256':DBGT,'omitted_non_ground':omitted,
                  'inventory_complete_for_all_source_features':False}

def partition(rows,bounds,grid=0.):
    if (len(bounds)!=4 or not all(math.isfinite(x) for x in bounds) or
            not 0<bounds[2]-bounds[0]<=1000 or not 0<bounds[3]-bounds[1]<=1000):
        raise ValueError('bounded metric domain required')
    if grid not in (0.,.001):raise ValueError('only exact and 1 mm diagnostic precision')
    if len(rows)>MAX_FEATURES or len({r[0] for r in rows})!=len(rows):
        raise ValueError('source ID budget or duplicate')
    e,n=bounds[0],bounds[1]
    domain=box(0,0,bounds[2]-e,bounds[3]-n)
    if grid:
        snapped=shapely.set_precision(domain,grid)
        if not snapped.equals(domain):raise ValueError('domain not aligned to precision grid')
        domain=snapped
    clipped=[];changes=[];coord_count=0
    for key,kind,g in rows:
        if kind not in CLASSES.values() or not g.is_valid:
            raise ValueError('invalid source '+key)
        original=translate(g,-e,-n).intersection(domain)
        p=shapely.union_all(polygon_parts(original))
        if p.is_empty:continue
        q=shapely.set_precision(p,grid) if grid else p
        if grid:
            changes.append({'id':key,'area_change_m2':q.area-p.area,
                            'symmetric_difference_m2':p.symmetric_difference(q).area,
                            'collapsed':q.is_empty})
        if q.is_empty:continue
        coord_count+=shapely.get_num_coordinates(q)
        if coord_count>MAX_COORDS:raise ValueError('source coordinate budget')
        clipped.append((key,kind,q))
    if not clipped:raise ValueError('no source footprints')
    shapes=[r[2] for r in clipped]; tree=STRtree(shapes)
    lines=shapely.union_all([domain.boundary]+[g.boundary for g in shapes],grid_size=grid or None)
    if shapely.get_num_coordinates(lines)>MAX_COORDS*4:raise ValueError('noded linework budget')
    cells=[];counts=Counter();areas=Counter();conflicts=[]
    for cell in polygonize(lines):
        if not domain.covers(cell.representative_point()):continue
        if not cell.is_valid or cell.area<=0:raise ValueError('invalid arrangement cell')
        p=cell.representative_point()
        hits=sorted((clipped[int(i)][0],clipped[int(i)][1]) for i in tree.query(p) if shapes[int(i)].covers(p))
        label=hits[0][1] if len(hits)==1 else 'unclassified' if not hits else 'conflict'
        counts[label]+=1;areas[label]+=cell.area
        cells.append((cell,label,hits))
        if len(hits)>1:conflicts.append({'area_m2':cell.area,'sources':[k for k,_ in hits]})
        if len(cells)>MAX_CELLS:raise ValueError('cell budget')
    union=shapely.union_all([c[0] for c in cells])
    missing=domain.difference(union).area; outside=union.difference(domain).area
    overlap=max(0.,math.fsum(c[0].area for c in cells)-union.area)
    if max(missing,outside,overlap)>1e-6:
        raise ValueError('arrangement does not partition domain')
    by_source={key:[] for key,_,_ in clipped}
    for cell,_,hits in cells:
        for key,_ in hits:by_source[key].append(cell)
    residuals={key:float(g.symmetric_difference(shapely.union_all(by_source[key])).area)
               for key,_,g in clipped}
    # Fixed-precision noding may round intersections. Report changes rather
    # than claiming exact preservation.
    if not grid and max(residuals.values(),default=0)>1e-6:
        raise ValueError('source classification does not reproduce original footprints')
    report={'scope':'c04_planar_subdivision_diagnostic','bounds_epsg7791':list(bounds),
            'origin_east_north':[e,n],'precision_grid_m':grid,'source_features':len(clipped),
            'cell_count':len(cells),'domain_area_m2':domain.area,'area_by_class_m2':dict(areas),
            'cell_count_by_class':dict(counts),'missing_area_m2':missing,'outside_area_m2':outside,
            'overlap_area_m2':overlap,'conflicts':sorted(conflicts,key=lambda x:-x['area_m2']),
            'tiny_cells_below_1e_6_m2':sum(c[0].area<1e-6 for c in cells),
            'tiny_cell_area_m2':math.fsum(c[0].area for c in cells if c[0].area<1e-6),
            'max_source_partition_residual_m2':max(residuals.values(),default=0.),
            'source_partition_residual_m2':residuals,'source_precision_changes':changes,
            'sum_source_precision_symmetric_difference_m2':math.fsum(c['symmetric_difference_m2'] for c in changes),
            'unclassified_means_terrain_verified':False,'height_model_qualified':False,
            'geographic_accuracy_verified':False,'production_admitted':False}
    return cells,report

def write(path,value):
    with path.open('x',encoding='utf-8') as f:
        json.dump(value,f,sort_keys=True,indent=2,allow_nan=False);f.write('\n')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument('--inventory',type=Path);group.add_argument('--reference',type=Path)
    p.add_argument('--bounds',type=float,nargs=4,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    rows,identity=read_inventory(a.inventory) if a.inventory else read_reference(a.reference)
    a.output.mkdir(parents=True,exist_ok=False)
    for grid,name in ((0.,'exact'),(.001,'1mm')):
        cells,r=partition(rows,a.bounds,grid)
        r.update(identity)
        write(a.output/(name+'.json'),r)
        features=[]
        for i,(g,label,hits) in enumerate(cells):
            features.append({'type':'Feature','properties':{'id':i,'class':label,'area_m2':g.area,
                             'source_ids':';'.join(k for k,_ in hits)},
                             'geometry':mapping(translate(g,*r['origin_east_north']))})
        write(a.output/(name+'.geojson'),{'type':'FeatureCollection',
              'crs':{'type':'name','properties':{'name':'EPSG:7791'}},'features':features})
        print(json.dumps({k:r[k] for k in ('precision_grid_m','source_features','cell_count','area_by_class_m2',
              'missing_area_m2','overlap_area_m2','max_source_partition_residual_m2',
              'sum_source_precision_symmetric_difference_m2','production_admitted')},sort_keys=True))

if __name__=='__main__':main()
