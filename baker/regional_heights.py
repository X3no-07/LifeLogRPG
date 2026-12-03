"""Illustrative missing heights for downloaded maps; no geocoding or new datasets."""
import math

from .building_style import footprint_area


def illustrative_height(feature):
    """Return an art estimate in metres only when the actual building use warrants it.

    Calibrations are visual profiles, not inferred surveyed heights or floor
    counts. Footprint only modulates a profile chosen from explicit OSM tags.
    Keep unknown buildings on the renderer's existing low-rise fallback.
    """
    tags = feature.get("tags") or {}
    use = str(tags.get("building:use") or tags.get("building") or
              feature.get("building") or feature.get("class") or "").strip().lower()
    amenity = str(tags.get("amenity") or "").strip().lower()
    leisure = str(tags.get("leisure") or "").strip().lower()
    area = footprint_area(feature.get("nodes") or [])
    if not math.isfinite(area) or area < 100:
        return None
    # Wide warehouses and detached buildings are often single-level; do not
    # accidentally turn these into campus-sized blocks based on area alone.
    if use in {"garage", "garages", "shed", "hut", "house", "detached",
               "terrace", "bungalow", "industrial", "warehouse", "hangar",
               "factory", "manufacture", "roof", "carport", "service"}:
        return None
    if use in {"apartments", "dormitory"} or amenity == "student_accommodation":
        baseline, anchor, growth, lower, upper = 15, 700, 3.2, 9, 22
    elif use in {"university", "college"} or amenity in {"university", "college", "library"}:
        baseline, anchor, growth, lower, upper = 14, 450, 3.1, 8, 24
    elif use in {"school", "hospital"} or amenity in {"school", "hospital"}:
        baseline, anchor, growth, lower, upper = 12, 450, 2.4, 7, 21
    elif use in {"sports_hall", "stadium", "sports_centre"} or leisure in {"sports_hall", "stadium", "sports_centre"}:
        baseline, anchor, growth, lower, upper = 10, 650, 2.0, 7, 16
    elif use in {"retail", "commercial", "supermarket"} or amenity in {"restaurant", "food_court", "canteen"}:
        baseline, anchor, growth, lower, upper = 9, 550, 1.9, 5, 15
    else:
        return None
    return round(max(lower, min(upper, baseline + growth * math.log2(area / anchor))))
