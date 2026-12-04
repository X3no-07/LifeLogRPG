extends RefCounted
## Local replay history. Existing bake folders are the index; it stores no
## duplicate diary text or paths supplied by the replay metadata.

const ROOT := "user://bakes"
const FILE_LIMIT := 2 * 1024 * 1024
const IMAGE_LIMIT := 8 * 1024 * 1024
const MAX_RESULTS := 100
const MAX_SCAN := 500
const MODES := ["walking","bicycling","driving","bus","subway","train"]
const PNG_MAGIC := "89504e470d0a1a0a"

static func _read_object(path: String) -> Dictionary:
    var f:=FileAccess.open(path,FileAccess.READ)
    if f==null or f.get_length()<=0 or f.get_length()>FILE_LIMIT: return {}
    var data: Variant=JSON.parse_string(f.get_as_text())
    return data if data is Dictionary else {}

static func _is_local(folder: String,name: String) -> bool:
    var d:=DirAccess.open(folder)
    return d!=null and not d.is_link(name)

static func _number(value: Variant) -> bool:
    return (value is float or value is int) and is_finite(float(value))

static func _name(value: Variant) -> bool:
    return value is String and not value.strip_edges().is_empty() and value.length()<=200

static func _safe_label(label: String) -> String:
    return label.replace("\r"," ").replace("\n"," ").replace("\t"," ").strip_edges()

static func _valid_events(data: Dictionary,duration:float) -> bool:
    var events: Variant=data.get("events",[])
    if not events is Array or events.size()>128: return false
    for e in events:
        if not e is Dictionary or e.get("kind") not in ["stay","speech","activity"] or not _name(e.get("stop")): return false
        if not _number(e.get("t0")) or not _number(e.get("t1")): return false
        if float(e["t0"])<0 or float(e["t1"])<=float(e["t0"]) or float(e["t1"])>duration+.001: return false
        if e["kind"] in ["speech","activity"] and (not e.get("text") is String or e["text"].length()>600): return false
        if e.has("room") and e["room"]!="wanda_lobby":return false
    return true

static func _png_valid(folder:String,name:String,full:bool,expected:Vector2i) -> bool:
    if not _is_local(folder,name): return false
    var f:=FileAccess.open(folder.path_join(name),FileAccess.READ)
    if f==null or f.get_length()<24 or f.get_length()>IMAGE_LIMIT: return false
    var header:=f.get_buffer(24)
    if header.slice(0,8).hex_encode()!=PNG_MAGIC or header.slice(12,16).get_string_from_ascii()!="IHDR": return false
    var w:=(int(header[16])<<24)|(int(header[17])<<16)|(int(header[18])<<8)|int(header[19])
    var h:=(int(header[20])<<24)|(int(header[21])<<16)|(int(header[22])<<8)|int(header[23])
    if Vector2i(w,h)!=expected: return false
    if not full: return true
    f.seek(0)
    var image:=Image.new()
    return image.load_png_from_buffer(f.get_buffer(f.get_length()))==OK and image.get_width()==w and image.get_height()==h

static func _valid_iso(data:Dictionary,folder:String,full:bool,hold:bool=false) -> bool:
    if not _name(data.get("city")) or data["city"].length()>24 or not _number(data.get("duration")): return false
    var duration:=float(data["duration"])
    # Multimodal stage durations can be shorter than the diary input minimum.
    if duration<=0 or duration>120.01 or not _valid_events(data,duration): return false
    if not _number(data.get("meters")): return false
    var meters:=float(data["meters"])
    if (hold and meters!=0) or (not hold and meters<=0): return false
    var points:Variant=data.get("points")
    var stops:Variant=data.get("stops")
    if not points is Array or points.size()<2 or points.size()>30000: return false
    if not stops is Array or stops.size()<(1 if hold else 2) or stops.size()>10: return false
    var a:float=-1.0
    for p in points:
        if not p is Array or p.size()<3 or not _number(p[0]) or not _number(p[1]) or not _number(p[2]): return false
        var t:=float(p[2])
        if t<a-.000001 or t<0 or t>duration+.001: return false
        if hold and (p[0]!=points[0][0] or p[1]!=points[0][1]): return false
        a=t
    for s in stops:
        if not s is Array or s.size()<3 or not _name(s[0]) or not _number(s[1]) or not _number(s[2]): return false
    var expected:=Vector2i(800,489)
    if data.get("art_source") in ["tinyworlds-westlake-original","tinyworlds-regional-original","tinyworlds-downloaded-original"]:
        if data.get("art_source")=="tinyworlds-westlake-original" and data["city"]!="杭州": return false
        if data.get("w")!=1440 or data.get("h")!=880: return false
        expected=Vector2i(1440,880)
    return _png_valid(folder,"iso-ground.png",full,expected) and _png_valid(folder,"iso-front.png",full,expected)

static func _valid_travel(data:Dictionary,folder:String,full:bool) -> bool:
    if not _name(data.get("city")) or data["city"].length()>24 or not _number(data.get("duration")): return false
    var duration:=float(data["duration"])
    if duration<5 or duration>120 or not _valid_events(data,duration): return false
    var legs: Variant=data.get("legs")
    if not legs is Array or legs.is_empty() or legs.size()>20: return false
    var a:=0.0
    for i in range(legs.size()):
        var l:Variant=legs[i]
        if not l is Dictionary or not _name(l.get("start")) or not _name(l.get("end")): return false
        var loading: bool=l.get("kind")=="loading" and l.get("mode")=="cross_region"
        if (not loading and l.get("mode") not in MODES) or not _number(l.get("t0")) or not _number(l.get("t1")): return false
        if absf(float(l["t0"])-a)>.001 or float(l["t1"])<=a or float(l["t1"])>duration+.001: return false
        if l.get("kind")=="map":
            var scene_folder:=str(i)
            if l.get("scene")!=scene_folder+"/iso.json" or not _is_local(folder,scene_folder): return false
            var sub:=folder.path_join(scene_folder)
            if not _is_local(sub,"iso.json"): return false
            var map:=_read_object(sub.path_join("iso.json"))
            if not _valid_iso(map,sub,full,l.get("hold",false)==true) or absf(float(map["duration"])-(float(l["t1"])-a))>.001: return false
        elif loading:
            if i==0 or i+1==legs.size() or l.has("scene") or l.has("meters") or l.has("line"): return false
            if l.get("visual_mode") not in ["generic","bus","subway","train","hsr","airplane"]: return false
        elif l.get("kind")!="transit" or not _name(l.get("line")):
            return false
        a=float(l["t1"])
    return absf(a-duration)<=.001

static func _job_valid(job: String) -> bool:
    var bits:=job.split("-")
    if bits.size()!=3 or bits[0].length()!=10 or not bits[0].is_valid_int(): return false
    if bits[1].is_empty() or bits[1].length()>20 or not bits[1].is_valid_int(): return false
    if bits[2].length()!=8: return false
    for c in bits[2]:
        if not "0123456789abcdef".contains(c): return false
    return job.begins_with("1") or job.begins_with("2")

static func inspect(job:String,full:bool=false) -> Dictionary:
    if not _is_local("user://","bakes"): return {}
    return inspect_in(ROOT,job,full)

static func inspect_in(base:String,job:String,full:bool=false) -> Dictionary:
    if not _job_valid(job) or not _is_local(base,job): return {}
    var job_dir:=base.path_join(job)
    if not _is_local(job_dir,"output") or not _is_local(job_dir,"result.json"): return {}
    var result:=_read_object(job_dir.path_join("result.json"))
    if result.get("ok")!=true or not result.get("log_path") is String: return {}
    # The serialized absolute worker path may belong to a previous installation.
    # Use only the fixed filename, reconstruct all paths from the app root.
    var name:String=result["log_path"].replace("\\","/").get_file()
    if name not in ["iso.json","travel.json"]: return {}
    var output:=job_dir.path_join("output")
    if not _is_local(output,name): return {}
    var path:=output.path_join(name)
    var data:=_read_object(path)
    var from: String
    var to: String
    if name=="travel.json":
        if not _valid_travel(data,output,full): return {}
        from=data["legs"][0]["start"]
        to=data["legs"][-1]["end"]
    else:
        if not _valid_iso(data,output,full): return {}
        from=data["stops"][0][0]
        to=data["stops"][-1][0]
    var stamp:=int(job.get_slice("-",0))
    var offset_min:=int(Time.get_time_zone_from_system().get("bias",0))
    var localized:=Time.get_datetime_string_from_unix_time(stamp+offset_min*60,true).substr(0,16)
    return {"id":job,"path":ProjectSettings.globalize_path(path).replace("\\","/"),
        "date":localized,"city":data["city"],"route":_safe_label(from)+" → "+_safe_label(to),"duration":data["duration"]}

## Reversible local removal. Metadata never supplies a path to rename.
static func remove(job:String) -> bool:
    const ARCHIVE := "user://replay-trash"
    if not _job_valid(job) or inspect(job).is_empty() or not _is_local(ROOT,job):
        return false
    if not _is_local("user://","replay-trash"):
        return false
    if not DirAccess.dir_exists_absolute(ARCHIVE) and DirAccess.make_dir_absolute(ARCHIVE)!=OK:
        return false
    var name:=job
    if not _is_local(ARCHIVE,name) or FileAccess.file_exists(ARCHIVE.path_join(name)) or DirAccess.dir_exists_absolute(ARCHIVE.path_join(name)):
        name="%s-%d-%d" % [job,OS.get_process_id(),Time.get_ticks_usec()]
    var dest:=ARCHIVE.path_join(name)
    if not _is_local(ARCHIVE,name) or FileAccess.file_exists(dest) or DirAccess.dir_exists_absolute(dest):
        return false
    return DirAccess.rename_absolute(ROOT.path_join(job),dest)==OK

static func _newest_first(a:String,b:String) -> bool:
    var at:=int(a.get_slice("-",0))
    var bt:=int(b.get_slice("-",0))
    if at!=bt: return at>bt
    var am:=int(a.get_slice("-",1))
    var bm:=int(b.get_slice("-",1))
    return am>bm if am!=bm else a>b

static func scan() -> Dictionary:
    if not _is_local("user://","bakes"): return {"entries":[],"damaged":0,"limited":false}
    var root_dir:=DirAccess.open(ROOT)
    if root_dir==null: return {"entries":[],"damaged":0,"limited":false}
    var jobs:Array[String]=[]
    for job in root_dir.get_directories():
        if _job_valid(job): jobs.append(job)
    jobs.sort_custom(_newest_first)
    var entries:Array[Dictionary]=[]
    var damaged:=0
    var scanned:=0
    for job in jobs:
        if not _job_valid(job) or not _is_local(ROOT,job): continue
        var job_dir:=ROOT.path_join(job)
        if not _is_local(job_dir,"result.json"): continue
        var summary:=_read_object(job_dir.path_join("result.json"))
        # Preview, pin and search jobs are not replays. A partial bake was
        # never published to the history even if some output files exist.
        if summary.get("ok")!=true or not summary.has("log_path"): continue
        scanned+=1
        var entry:=inspect(job)
        if entry.is_empty():
            damaged+=1
        else:
            entries.append(entry)
        if entries.size()>=MAX_RESULTS or scanned>=MAX_SCAN: break
    return {"entries":entries,"damaged":damaged,"limited":entries.size()>=MAX_RESULTS or scanned>=MAX_SCAN}
