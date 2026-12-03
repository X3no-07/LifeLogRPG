"""Pixel-art building faces. All geometry uses the existing projected footprint."""
from math import hypot

def tone(color,k):
    return tuple(max(0,min(255,round(int(color[i:i+2],16)*k))) for i in (1,3,5))+(255,)

PALETTES=[
    ('#b9755b','#bd9c78','#876959'),
    ('#72878c','#b9b9a0','#7e8b87'),
    ('#8e685e','#c6a689','#8e7369'),
    ('#938c78','#c6bb9b','#8d8578'),
    ('#687d75','#b1b193','#798578'),
    ('#b8997a','#d0b592','#a28a77'),
]

def point(a,b,t):
    return (round(a[0]+(b[0]-a[0])*t),round(a[1]+(b[1]-a[1])*t))

TYPE_PALETTES={
 'mall':('#68777b','#c9a66e','#9a795d'),
 'tower':('#9faeac','#769aa3','#4b697b'),
 'industrial':('#798980','#b5b09a','#8b8b79'),
 'wide':('#919989','#aba891','#7e867c'),
 'civic':('#6f837d','#d2bea0','#9d9c87'),
 'sacred':('#7f6053','#d0b592','#9d8574'),
 'shop':('#8d7969','#bf9a71','#9c796a'),
}

def wall_strip(fd,a,b,left,right,bottom,top,color):
    l,r=point(a,b,left),point(a,b,right)
    fd.polygon([(l[0],l[1]-bottom),(r[0],r[1]-bottom),
                (r[0],r[1]-top),(l[0],l[1]-top)],fill=color)

def art(fd, pts, height, seed, kind):
    xy=pts[:-1] if pts[0]==pts[-1] else list(pts)
    if len(xy)<3: return
    roof,wall,shade=TYPE_PALETTES.get(kind,PALETTES[seed%len(PALETTES)])
    area=sum(x*v-u*y for (x,y),(u,v) in zip(xy,xy[1:]+xy[:1]))
    # Use roof slopes only on compact four-corner outlines. The ridge stays at the
    # original total height; eaves are lowered, not the building raised.
    edges0=list(zip(xy,xy[1:]+xy[:1]))
    lengths=[hypot(a[0]-b[0],a[1]-b[1]) for a,b in edges0]
    eaves=height
    gabled=(kind in {"house","sacred","generic"} and len(xy)==4 and 8<=height<=32 and 49<=abs(area)<=1150
            and 5<=min(lengths) and max(lengths)<=59 and (kind!="generic" or seed%4==0)
            and all(abs((xy[(i+1)%4][0]-xy[i][0])+(xy[(i+3)%4][0]-xy[(i+2)%4][0]))<=3 and
                    abs((xy[(i+1)%4][1]-xy[i][1])+(xy[(i+3)%4][1]-xy[(i+2)%4][1]))<=3 for i in (0,1)))
    if gabled:
        if lengths[0]+lengths[2]<lengths[1]+lengths[3]:
            xy=xy[1:]+xy[:1]
        eaves=height-min(6,max(3,round(min(lengths)*.25)))
    raised=[(x,y-eaves) for x,y in xy]
    edges=list(zip(xy,xy[1:]+xy[:1]))
    back=sorted(range(len(xy)),key=lambda i:max(edges[i][0][1],edges[i][1][1]))
    visible=[i for i in back if (edges[i][1][0]-edges[i][0][0])*area<0]
    main=max(visible,key=lambda i:abs(edges[i][1][0]-edges[i][0][0]),default=-1)
    for i in back:
        (x,y),(u,v)=edges[i]
        if (u-x)*area>=0 and area: continue
        c=wall if (v-y)*(u-x)>=0 else shade
        top=raised[i]; tip=raised[(i+1)%len(xy)]
        fd.polygon([(x,y),(u,v),tip,top],fill=c)
        fd.line(((x,y),(u,v)),fill=tone(c,.71))
        fd.line((top,(x,y)),fill=tone(c,.84))
        if abs(u-x)>=7 and eaves>=5:
            a,b=(x,y),(u,v)
            if kind in {"mall","shop"}:
                band=max(2,min(5,eaves//3))
                wall_strip(fd,a,b,0,1,2,band+1,'#657574')
                if kind=="mall":
                    fd.line((top,tip),fill='#f1d199',width=2)
                    if i==main:
                        wall_strip(fd,a,b,.29,.71,0,max(3,eaves-2),'#455c64')
                        wall_strip(fd,a,b,.24,.76,max(3,eaves-4),max(4,eaves-2),'#b8553e')
                        for t in (.4,.5,.6):
                            l=point(a,b,t)
                            fd.line((l,(l[0],l[1]-max(2,eaves-5))),fill='#a9bbb1')
                continue
            if kind in {"industrial","wide"}:
                if eaves>=8:
                    wall_strip(fd,a,b,.08,.92,eaves-5,eaves-3,tone(c,.79))
                if kind=="industrial" and i==main:
                    wall_strip(fd,a,b,.34,.66,0,min(eaves-1,8),'#536362')
                continue
            if kind=="tower":
                for j in range(4,eaves-1,4):
                    wall_strip(fd,a,b,.07,.93,j-1,j,'#b3c8bc' if j%12==0 else '#476b7c')
                fd.line((top,tip),fill='#cfddd3')
                continue
            if kind=="civic":
                for t in (.22,.38,.62,.78):
                    p=point(a,b,t)
                    fd.line((p,(p[0],p[1]-eaves+2)),fill=tone(c,.78))
                if i==main:
                    wall_strip(fd,a,b,.42,.58,0,min(eaves-1,6),'#635b54')
                continue
        stride=6 if eaves>15 else 5
        cols=max(0,(abs(u-x)-3)//6)
        for row,j in enumerate(range(4,eaves-2,stride)):
            for col in range(cols):
                px,py=point((x,y),(u,v),(col+1)/(cols+1))
                py-=j
                if abs(u-x)<8: continue
                fd.rectangle((px-1,py-1,px+1,py+1),fill='#3d5156' if (seed+row*7+col*3)%11 else '#dcb477')
                fd.point((px-1,py-1),fill='#8ea49b')
                fd.line((px-1,py+2,px+1,py+2),fill=tone(c,1.19))
                if kind=='apartments' and col%2==0 and abs(u-x)>=14:
                    fd.line((px-2,py+2,px+2,py+2),fill=tone(c,1.22))
                    fd.point((px+2,py+3),fill=tone(c,.72))
    if gabled:
        a,b,c,d=raised
        drop=height-eaves
        p,q=point(a,d,.5),point(b,c,.5)
        p=(p[0],p[1]-drop);q=(q[0],q[1]-drop)
        facets=[([a,d,p],tone(wall,.87)),([b,c,q],tone(shade,.94)),
                ([a,b,q,p],tone(roof,1.13)),([d,c,q,p],tone(roof,.84))]
        for poly,col in sorted(facets,key=lambda z:sum(y for x,y in z[0])/len(z[0])):
            fd.polygon(poly,fill=col)
        fd.line((p,q),fill=tone(roof,1.31))
        fd.line((d,c),fill=tone(roof,.65))
        for k in range(1,8):
            t=k/8
            m=point(p,q,t); n=point(d,c,t)
            if hypot(m[0]-n[0],m[1]-n[1])>3:
                fd.line((point(m,n,.2),point(m,n,.79)),fill=tone(roof,.77))
    else:
        fd.polygon(raised,fill=roof,outline=tone(roof,.71))
        for i in range(len(xy)):
            a,b=raised[i],raised[(i+1)%len(xy)]
            if (b[0]-a[0])*area>0 and hypot(a[0]-b[0],a[1]-b[1])>=4:
                fd.line((a,b),fill=tone(roof,1.23))
        if kind=='mall':
            cx,cy=(round(sum(t)/len(raised)) for t in zip(*raised))
            inset=[point((cx,cy),p,.84) for p in raised]
            fd.line(inset+inset[:1],fill=tone(roof,.82),width=1)
        # Tiny roof accents follow the existing roof plane.
        if len(xy)==4 and abs(area)>500 and min(lengths)>=12:
            center=tuple(round(sum(t)/len(raised)) for t in zip(*raised))
            for t in (.26,.57,.80):
                p=point(raised[seed%4],center,t)
                fd.line((p[0],p[1],p[0]+1,p[1]),fill=tone(roof,.76))
