"""Read only intersecting cells of public ESA WorldCover 2021 COGs.

This intentionally supports the published 8-bit, tiled, deflate-compressed
product only. Other TIFF layouts or a server ignoring Range fail closed.
"""
import math
import re
import struct
import time
import urllib.error
import urllib.request
import zlib

BASE = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
PRODUCT = "ESA WorldCover 2021 v200"
STEP = 1 / 12000
TILE_SIDE = 36000
MAX_TRANSFER = 6 * 1024 * 1024
MAX_CELLS = 380_000
CLASSES = {10:"forest", 20:"scrub", 30:"meadow", 80:"lake", 90:"wetland"}


def _ranges(url, start, n, timeout):
    from .download_regions import AGENT
    end=start+n-1
    req=urllib.request.Request(url,headers={"User-Agent":AGENT,"Range":f"bytes={start}-{end}",
                                            "Accept-Encoding":"identity"})
    with urllib.request.urlopen(req,timeout=timeout) as response:
        content_range=response.headers.get("Content-Range","")
        if response.status!=206 or not re.fullmatch(rf"bytes {start}-{end}/[0-9]+",content_range):
            raise ValueError("WorldCover 未返回预期的分段数据。")
        raw=response.read(n+1)
    if len(raw)!=n:
        raise ValueError("WorldCover 分段数据不完整。")
    return raw


class _Budget:
    def __init__(self,fetch):
        self.fetch=fetch
        self.deadline=time.monotonic()+35
        self.total=0
        self.calls=0

    def get(self,url,start,n):
        for attempt in range(2):
            self.total+=n
            self.calls+=1
            remaining=self.deadline-time.monotonic()
            if min(start,n-1)<0 or self.total>MAX_TRANSFER or self.calls>32 or remaining<=0:
                raise ValueError("WorldCover 超出单次下载限制。")
            try:
                return self.fetch(url,start,n,min(12,remaining))
            except urllib.error.HTTPError as error:
                if attempt or error.code not in (502,503,504): raise
            except OSError:
                if attempt: raise


def _layout(head, lon, lat):
    if head[:4]!=b"II*\x00":
        raise ValueError("未识别的 WorldCover TIFF 格式。")
    off,=struct.unpack_from("<I",head,4)
    count,=struct.unpack_from("<H",head,off)
    if count>120 or off+2+12*count>len(head):raise ValueError("WorldCover 元数据异常。")
    fields={}
    for i in range(count):
        tag,kind,num=struct.unpack_from("<HHI",head,off+2+12*i)
        val=head[off+10+12*i:off+14+12*i]
        fields[tag]=(kind,num,val)
    def field(tag,want):
        kind,num,val=fields[tag]
        fmt,size={3:("H",2),4:("I",4),12:("d",8)}[kind]
        if num!=want:raise ValueError("WorldCover 标签长度错误。")
        if size*num<=4:return struct.unpack_from("<"+fmt*num,val)
        start,=struct.unpack("<I",val)
        if start+size*num>len(head):raise ValueError("WorldCover 标签位于下载范围外。")
        return struct.unpack_from("<"+fmt*num,head,start)
    expected={256:TILE_SIDE,257:TILE_SIDE,258:8,259:8,277:1,317:1,322:1024,323:1024}
    if any(field(t,1)[0]!=v for t,v in expected.items()):
        raise ValueError("WorldCover 数据布局已变更。")
    scale=field(33550,3); tie=field(33922,6)
    if (not math.isclose(scale[0],STEP,abs_tol=1e-12) or not math.isclose(scale[1],STEP,abs_tol=1e-12) or
            tie[:2]!=(0.,0.) or abs(tie[3]-lon)>STEP/10 or abs(tie[4]-(lat+3))>STEP/10):
        raise ValueError("WorldCover 格网与预期经纬度不符。")
    wide=math.ceil(TILE_SIDE/1024)
    return wide,field(324,wide*wide),field(325,wide*wide)


def _window(budget, lon, lat, bounds):
    w,s,e,n=bounds
    west,north=lon,lat+3
    left=max(0,math.floor((w-west)/STEP+1e-8)); right=min(TILE_SIDE,math.ceil((e-west)/STEP-1e-8))
    top=max(0,math.floor((north-n)/STEP+1e-8)); bot=min(TILE_SIDE,math.ceil((north-s)/STEP-1e-8))
    if not 0<(right-left)*(bot-top)<=MAX_CELLS:raise ValueError("WorldCover 图幅窗口不合法。")
    url=f"{BASE}ESA_WorldCover_10m_2021_v200_N{lat:02d}E{lon:03d}_Map.tif"
    wide,offsets,sizes=_layout(budget.get(url,0,65536),lon,lat)
    rows=[bytearray(right-left) for _ in range(bot-top)]
    for iy in range(top//1024,(bot-1)//1024+1):
        for ix in range(left//1024,(right-1)//1024+1):
            i=iy*wide+ix
            if not 0<sizes[i]<=1_048_576:raise ValueError("WorldCover 压缩块大小异常。")
            raw=budget.get(url,offsets[i],sizes[i])
            z=zlib.decompressobj()
            raster=z.decompress(raw,1024*1024+1)
            if len(raster)!=1024*1024 or not z.eof:raise ValueError("WorldCover 压缩块损坏。")
            xa=max(left,ix*1024); xb=min(right,(ix+1)*1024)
            for y in range(max(top,iy*1024),min(bot,(iy+1)*1024)):
                src=(y-iy*1024)*1024+xa-ix*1024
                rows[y-top][xa-left:xb-left]=raster[src:src+xb-xa]
    return west+left*STEP,north-top*STEP,rows


def _rectangles(w,n,rows,bounds):
    # Merge runs vertically and ignore lone uncertain 10 m vegetation cells.
    active={}; rect=[]
    for y,row in enumerate(rows+[b""]):
        runs=set(); x=0
        while x<len(row):
            a=x; c=row[x]; x+=1
            while x<len(row) and row[x]==c:x+=1
            if c in CLASSES:runs.add((a,x,c))
        for key in sorted(active.keys()-runs):
            x0,x1,c=key; y0=active.pop(key)
            if (x1-x0)*(y-y0)<2:continue
            a=max(bounds[0],w+x0*STEP); b=max(bounds[1],n-y*STEP)
            z=min(bounds[2],w+x1*STEP); d=min(bounds[3],n-y0*STEP)
            if a<z and b<d:
                rect.append({"kind":CLASSES[c],"nodes":[[a,b],[z,b],[z,d],[a,d],[a,b]]})
        for key in sorted(runs-active.keys()):active[key]=y
    return rect


def fetch_landcover(bounds, fetch=_ranges):
    w,s,e,n=bounds
    if (not all(type(x) in (int,float) and math.isfinite(x) for x in bounds) or
            not (73<=w<e<=136 and 16<=s<n<=55) or (e-w)*(n-s)/(STEP*STEP)>MAX_CELLS):
        raise ValueError("WorldCover 地区超出单次范围。")
    budget=_Budget(fetch)
    surfaces=[]; missing=0
    for lon in range(3*math.floor(w/3),3*math.ceil(e/3),3):
        for lat in range(3*math.floor(s/3),3*math.ceil(n/3),3):
            try: wx,wy,rows=_window(budget,lon,lat,bounds)
            except (OSError,ValueError,KeyError,struct.error,zlib.error):
                missing+=1
                continue
            surfaces.extend(_rectangles(wx,wy,rows,bounds))
    if missing:
        # Do not silently claim that the entire region has a satellite layer.
        raise ValueError("WorldCover 区域图层未完整下载。")
    if len(surfaces)>6000:
        surfaces=sorted(surfaces,key=lambda p:(p["nodes"][2][0]-p["nodes"][0][0])*
                        (p["nodes"][2][1]-p["nodes"][0][1]),reverse=True)[:6000]
    return {"version":1,"profile":"regional-art","sources":[PRODUCT],"surfaces":surfaces,"download_bytes":budget.total}
