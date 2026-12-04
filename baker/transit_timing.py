"""Short, visual transfer animations, separate from real route and stop timing."""

SHORT = frozenset({"bus", "subway"})


def _is_loading(stage):
    return stage["kind"] == "transit" and stage["mode"] in SHORT


def _pose(hit):
    name, (_, _, osm, (lon, lat), _) = hit
    return {
        "kind": "map", "mode": "walking", "hold": True, "buffer": False,
        "meters": 0, "start": name, "end": name, "timing_distance": 1.0,
        "plan": {
            "stops": [{"name": name, "route_node": osm, "arrival_m": 0.0}],
            "waypoints": [{"osm_node": osm, "lon": lon, "lat": lat, "m": 0.0}],
            "total_m": 0.0,
        },
    }


def schedule(legs, hits, duration, events, allocate):
    """Keep actual bus/subway matching and use one playback second per curtain."""
    fixed = sum(_is_loading(stage) for stage in legs)
    if not fixed:
        return legs, duration, allocate(legs, duration, events)
    if fixed == len(legs):
        # Transit-only diaries still show the two corresponding offline maps.
        legs = [_pose(hits[0]), *legs, _pose(hits[-1])]
        duration = min(duration, max(5., fixed + 2.))
    ordinary = [stage for stage in legs if not _is_loading(stage)]
    # Retain visible map playback even if many changes were packed into 5 s.
    duration = max(duration, fixed + max(1., .20 * len(ordinary)))
    # Holds without user events have their own real still shot, not an invented event.
    elapsed = iter(allocate(ordinary, duration - fixed, events))
    return legs, duration, [1. if _is_loading(stage) else next(elapsed) for stage in legs]
