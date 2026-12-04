"""Turn explicit diary stays, speech and activities into replay notes/holds."""
import math
import re
from collections import Counter, defaultdict

QUOTES = re.compile(r'“([^”\r\n]+)”|‘([^’\r\n]+)’|「([^」\r\n]+)」|『([^』\r\n]+)』|"([^"\r\n]+)"|＂([^＂\r\n]+)＂')
SPEAK = re.compile(r"(?:说(?:道|了(?:一句|声)?)?|问(?:道|了(?:一句|声)?)?|回答(?:道)?|喊(?:道|了(?:一句|声)?)?|提醒(?:道)?|讲(?:道|了(?:一句|声)?)?|告诉(?:我|他|她|大家)?)\s*[，,:：]?\s*$")
# Named NPCs require an explicit speaker marker or a short 小/老 name.
NPC_SPEAKER = re.compile(r"(?:^|[。！？；，、]\s*)(?:【(?P<label>[^【】\s]{1,12})】|(?P<short>[小老][\u3400-\u9fff]{1,2}))\s*(?:说(?:道)?|问(?:道)?|回答(?:道)?|提醒(?:道)?)\s*[，,:：]?\s*$")
# A narrowly recognized, affirmative diary activity is not a routing
# command. Limit the match to its clause so a following real trip survives.
MEAL = re.compile(
    r"(?:(?<=^)|(?<=[。！？；;!?，,\n]))\s*(?:(?:随后|然后|接着|我|还|又|后来)\s*)*"
    r"(?P<text>(?:吃了|喝了|尝了)[^。！？；;!?，,\n]{1,120}?)"
    r"(?=\s*(?:[。！？；;!?，,\n]|$|(?:随后|然后|接着|接下来|后来|再)(?:去|到|从|步行|骑|坐|乘|开车|打车)))"
)
NUM = r"(?:[0-9]{1,4}(?:\.[0-9]{1,2})?|[零〇一二两三四五六七八九十百千]+)"
UNIT = r"(?:个?小时|钟头|分钟|秒钟?|刻钟)"
PART = rf"(?:{NUM}个半(?:小时|钟头)|半\s*{UNIT}|{NUM}\s*{UNIT}(?:半)?)"
DURATION = re.compile(rf"(?:停留|待|呆|停|休息|坐|等|逛|留)了?\s*(?P<duration>(?:{PART}\s*){{1,3}}|一会儿|一会)")
PARTS = re.compile(rf"(半|{NUM})\s*({UNIT})(半)?")
VALUES = dict(zip("零〇一二两三四五六七八九", (0,0,1,2,2,3,4,5,6,7,8,9)))
SCALE = {"十":10,"百":100,"千":1000}
MAX_EVENTS = 14

def mask_quotes(text):
    # An utterance mentioning a place or the word "公交" is not a route instruction.
    return QUOTES.sub(lambda m: " "*len(m[0]), text)

def route_text(text):
    """Mask non-route diary clauses without changing route offsets or speech."""
    masked=mask_quotes(text)
    return MEAL.sub(lambda m:" "*len(m[0]),masked)


def _numeric(s):
    if s=="半": return .5
    if s[0].isascii(): return float(s)
    if all(c in VALUES for c in s):
        return float("".join(str(VALUES[c]) for c in s))
    total=current=0
    for symbol in s:
        if symbol in VALUES:
            current=VALUES[symbol]
        elif symbol in SCALE:
            total+=(current if current else 1)*SCALE[symbol]
            current=0
    return total+current

def _stay_seconds(phrase):
    if phrase in {"一会儿","一会"}:
        return 20.0,True
    phrase=re.sub(rf"({NUM})个半(小时|钟头)",r"\1\2半",phrase)
    units={"个小时":3600,"小时":3600,"钟头":3600,"分钟":60,"秒":1,"秒钟":1,"刻钟":900}
    s=sum((_numeric(n)+(.5 if half else 0))*units[u] for n,u,half in PARTS.findall(phrase))
    return s,False

def _anchors(masked,names):
    # Use the longest confirmed name at a character location. For a stop
    # repeated in the confirmed route, bind textual mentions in order.
    locations=defaultdict(list)
    counts=Counter(names)
    ordered=sorted(counts,key=lambda n:(-len(n),n))
    if not ordered:return []
    matcher=re.compile("|".join(re.escape(n) for n in ordered))
    for m in matcher.finditer(masked):
        locations[m[0]].append((m.start(),m.end()))
    ids=defaultdict(list)
    for i,n in enumerate(names):ids[n].append(i)
    output=[]
    for n,spans in locations.items():
        keys=ids[n]
        if len(spans)>len(keys) and len(keys)>1:
            continue # repeated name and extra mentions cannot be pinned safely
        if len(keys)==1:
            # A location can be mentioned again without being another stop.
            output.extend((start,end,keys[0]) for start,end in spans)
        else:
            output.extend((start,end,i) for (start,end),i in zip(spans,keys))
    return sorted(output)

def events_for_stops(text,names):
    masked=mask_quotes(text)
    anchors=_anchors(route_text(text),names)
    found=[]
    hold=[]
    for m in DURATION.finditer(masked):
        secs,est=_stay_seconds(m["duration"].strip())
        if re.match(r"\s*(?:车|公交|巴士|地铁|高铁|飞机|出租车)",masked[m.end():]):
            continue # e.g. 坐了30分钟地铁 is transit duration, not a stop
        if not 0<secs<=86400 or re.search(r"(?:没|未|不|没有|没有在|没在|计划|打算|想要)\s*$",masked[max(0,m.start()-6):m.start()]):
            continue
        e={"kind":"stay","seconds":secs}
        if est:e["estimated"]=True
        hold.append((m.start(),e))
    for m in MEAL.finditer(masked):
        start,end=m.span("text")
        note=text[start:end].strip()
        if note:
            # Playback reading-time budget, not a claimed meal duration.
            hold.append((start,{"kind":"activity","text":note,
                                "seconds":max(2.0,min(6.0,len(note)/5.0))}))
    prior_quote_end=0
    for m in QUOTES.finditer(text):
        prefix=masked[max(prior_quote_end,m.start()-35):m.start()].lstrip()
        prior_quote_end=m.end()
        if not SPEAK.search(prefix):
            continue
        named=NPC_SPEAKER.search(prefix)
        speaker=(named["label"] or named["short"]) if named else ""
        content=next((g for g in m.groups() if g is not None),"")
        if content.strip():
            event={"kind":"speech","text":content,"seconds":max(2.0,min(12.0,len(content)/5.0))}
            if speaker not in ("","我","Me","me"):
                event["speaker"]=speaker
            hold.append((m.start(),event))
    for start,e in sorted(hold,key=lambda a:a[0]):
        prior=next((a for a in reversed(anchors) if a[1]<=start),None)
        if prior is None:continue # no recognized stop to attach this event
        found.append({**e,"stop_index":prior[2],"stop":names[prior[2]]})
    if len(found)>MAX_EVENTS:
        raise ValueError(f"单份日记最多回放 {MAX_EVENTS} 个停留、记录或对话，请拆成几段")
    return found

def event_min(event):
    if event["kind"]=="stay":
        return .55
    return min(4.0,1.4+len(event["text"])/36.0)

def apportion(duration,weights,minima):
    """Proportional timing with small readability floors, preserving total."""
    if len(weights)!=len(minima) or not weights:return []
    floor=sum(minima)
    scale=min(1.0,duration*.72/floor) if floor else 1.0
    slack=duration-floor*scale
    denom=sum(weights)
    result=[m*scale+slack*(w/denom if denom else 1/len(weights)) for w,m in zip(weights,minima)]
    result[-1]+=duration-sum(result)
    return result

def render_event(event,t0,t1):
    e={k:event[k] for k in ("kind","stop","text","seconds","estimated","room","speaker") if k in event}
    if event["kind"] in {"speech","activity"}: e.pop("seconds",None)
    e.update(t0=t0,t1=t1)
    return e

def map_timeline(waypoints, stops, events, duration, *, speed=1.25, locked=False):
    """Return waypoint index/time pairs, duplicating the stop position at holds."""
    if not events:return None
    assigned=defaultdict(list)
    for e in events:
        stop=stops[e["stop_index"]]
        idx=next(i for i,p in enumerate(waypoints) if p["osm_node"]==stop["route_node"] and abs(p["m"]-stop["arrival_m"])<.01)
        assigned[idx].append(e)
    distance=waypoints[-1]["m"]
    if locked:
        hold_times=[e["play_seconds"] for _idx,es in sorted(assigned.items()) for e in es]
        move=duration-sum(hold_times)
    else:
        ordered=[e for _idx,es in sorted(assigned.items()) for e in es]
        movement=distance/speed
        move,*hold_times=apportion(duration,[movement,*[e["seconds"] for e in ordered]], [min(duration*.35,1.0),*[event_min(e) for e in ordered]])
    if distance and not (move>0 and math.isfinite(move)):
        raise ValueError("停留时间超出本段回放时长")
    plays=iter(hold_times)
    pauses=0.0
    points=[]
    intervals=[]
    for i,p in enumerate(waypoints):
        t=(p["m"]/distance*move if distance else 0.0)+pauses
        points.append((i,t))
        for e in assigned.get(i,()):
            hold=next(plays)
            end=t+hold
            intervals.append(render_event(e,t,end))
            points.append((i,end))
            pauses+=hold
            t=end
    points[-1]=(points[-1][0],duration)
    if intervals[-1]["t1"]>duration or points[-1][0]==points[-2][0]:
        intervals[-1]["t1"]=duration
    return points,intervals
