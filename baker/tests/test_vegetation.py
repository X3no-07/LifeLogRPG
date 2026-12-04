import pytest

pytest.importorskip("shapely")
from shapely.geometry import Polygon, box, Point

from baker.vegetation import reconcile

B=(0,0,10,10)

def area(x,y,w,h,kind):
    return {"kind":kind,"nodes":list(box(x,y,w,h).exterior.coords)}

def shape(r):
    return Polygon(r["nodes"],r.get("holes",[]))


def test_broad_scoped_wood_does_not_overdraw_satellite_canopy():
    broad=area(-10,-10,20,20,"wood")
    tree=area(0,0,2,2,"forest")
    a,m,s=reconcile([broad],[broad],[tree],B,satellite_available=True)
    assert not a and not m and len(s)==1 and shape(s[0]).area==4


def test_unavailable_satellite_keeps_broad_wood_sparse_and_clipped():
    rows,_,_=reconcile([area(-10,-10,20,20,"wood")],[],[],B)
    assert len(rows)==1 and rows[0]["kind"]=="meadow" and shape(rows[0]).bounds==B


def test_small_surveyed_wood_remains_forest_when_satellite_enabled():
    rows,_,_=reconcile([area(1,1,3,3,"forest")],[],[],B,satellite_available=True)
    assert len(rows)==1 and rows[0]["kind"]=="forest"


def test_construction_excludes_both_mapped_and_satellite_trees_and_keeps_holes():
    wooded=area(0,0,10,10,"forest")
    paved=area(3,3,7,7,"construction")
    g,m,s=reconcile([wooded],[paved],[wooded],B,satellite_available=True)
    assert m==[paved] and shape(g[0]).area==84 and shape(s[0]).area==84
    assert len(s[0]["holes"])==1 and not shape(g[0]).covers(Point(5,5))


def test_campus_and_residential_areas_do_not_erase_known_greenery():
    gt=area(1,1,3,3,"forest")
    _,m,s=reconcile([],[area(0,0,5,5,"campus"),area(0,0,4,4,"housing")],[gt],B,satellite_available=True)
    assert len(m)==2 and shape(s[0]).area==4
