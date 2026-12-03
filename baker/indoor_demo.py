"""Explicit entry trigger for the one supported schematic indoor preview."""
import re

from .diary_events import mask_quotes

WANDA = "济宁太白路万达广场"
ROOM = "wanda_lobby"
ENTRY = re.compile(r"(?:[，,、，。\s]|^)(?:然后|接着|随后)?\s*(?:走进|进入|进了|进)\s*(?:了\s*)?(?:商场)?大厅(?=[，,、。\s]|$)")
DEPART = re.compile(r"(?:出门|走出|离开|出来)(?:后|之后)?")


def mark_wanda_lobby(events, text, city, stops):
    if city != "济宁" or stops.count(WANDA) != 1:
        return events
    slot = stops.index(WANDA)
    # An indoor stay needs affirmative entry at this confirmed stop and an
    # existing explicit duration. Do not infer that any visit was indoors.
    masked = mask_quotes(text)
    anchor = masked.find(WANDA)
    if anchor < 0:
        return events
    end = min((masked.find(n, anchor+len(WANDA)) for n in stops[slot+1:] if n and n in masked[anchor+len(WANDA):]), default=len(masked))
    tail = masked[anchor+len(WANDA):end]
    entry = ENTRY.search(tail)
    if not entry or DEPART.search(tail[:entry.start()]):
        return events
    first_stay = next((i for i,e in enumerate(events) if e["stop_index"] == slot and e["kind"] == "stay"), None)
    if first_stay is None or not re.match(r"^[\s，,、]*(?:在里面|在大厅|在里面的大厅|在大厅里|在那里)?[\s，,]*(?:停留|待|呆|休息|坐|等)",tail[entry.end():]):
        return events
    inside_text = DEPART.split(tail[entry.end():],1)[0]
    result=[dict(e) for e in events]
    result[first_stay]["room"]=ROOM
    for e in result[first_stay+1:]:
        if e["stop_index"] != slot or e["kind"] != "speech" or e.get("text") not in text[anchor:anchor+len(WANDA)+entry.end()+len(inside_text)]:
            break
        e["room"]=ROOM
    return result
