"""Resolve map and satellite vegetation without treating broad site outlines as canopy."""


def reconcile(green, mapped, satellite, bounds, *, satellite_available=False):
    from shapely import make_valid, union_all
    from shapely.errors import ShapelyError
    from shapely.geometry import Polygon, box

    clip=box(*bounds)
    wooded={"forest","wood"}
    soft=wooded | {"park","garden","scrub","grassland","meadow","lawn","grass","wetland"}
    # Only confirmed hard surfaces. A whole university or housing estate can contain real gardens.
    hard={"construction","parking","plaza","court","court_green","pitch","athletics"}
    def geometry(f):
        try:
            p=Polygon(f["nodes"],f.get("holes",[]))
            return p if p.is_valid else make_valid(p)
        except (KeyError,TypeError,ValueError,ShapelyError):
            return None
    paved=union_all([g.intersection(clip) for f in mapped if f["kind"] in hard
                     and (g:=geometry(f)) is not None and g.intersects(clip)])
    def parts(g):
        if g.geom_type=="Polygon":
            if not g.is_empty: yield g
        elif hasattr(g,"geoms"):
            for part in g.geoms: yield from parts(part)
    def rings(p):
        return [list(t) for t in p.coords]
    def cook(rows, is_satellite=False):
        result=[]
        for f in rows:
            kind=f.get("kind")
            if kind not in soft:
                result.append(f)
                continue
            g=geometry(f)
            if g is None or g.area<=0: continue
            if not is_satellite and kind in wooded and g.area>clip.area*1.5:
                # A broad scenic/woodland outline is not a survey of its local tree cover.
                # With complete land-cover data keep only independently mapped patches.
                if satellite_available:
                    continue
                kind="meadow"
            clipped=g.intersection(clip)
            if not paved.is_empty: clipped=clipped.difference(paved)
            for poly in parts(clipped):
                holes=[rings(h) for h in poly.interiors]
                row={**f,"kind":kind,"nodes":rings(poly.exterior),"holes":holes}
                # Green and surface consumers both honor the same holes.
                result.append(row)
        return result
    return cook(green),cook(mapped),cook(satellite,is_satellite=True)
