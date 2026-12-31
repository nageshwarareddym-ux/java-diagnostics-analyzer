"""Streaming, bounded HotSpot HPROF class/payload census; no object graph or values."""
from collections import defaultdict
import struct
import re

MAX_HEAP=8*1024**3
MAX_META_BYTES=64*1024**2
MAX_METADATA=500000
MAX_CLASSES=200000
MAX_ROWS=5000
PRIMITIVES={4:("boolean",1),5:("char",2),6:("float",4),7:("double",8),8:("byte",1),9:("short",2),10:("int",4),11:("long",8)}
DESCRIPTORS={"Z":"boolean","C":"char","F":"float","D":"double","B":"byte","S":"short","I":"int","J":"long"}


def class_name(raw):
    raw=raw.replace("/",".")
    dimension=len(raw)-len(raw.lstrip("["))
    if dimension:
        base=raw[dimension:]
        base=base[1:-1] if base.startswith("L") and base.endswith(";") else DESCRIPTORS.get(base,base)
        raw=base+"[]"*dimension
    # Keep display and report metadata bounded, remove controls.
    return "".join(c if c.isprintable() else "?" for c in raw)[:500]


class Reader:
    def __init__(self,stream,size):
        if not 0<size<=MAX_HEAP:raise ValueError("HPROF size must be between 1 byte and 8 GiB.")
        self.stream=stream;self.size=size;self.offset=0;self.limit=size;self.id_size=0
    def read(self,n):
        if n<0 or self.offset+n>self.limit:raise ValueError(f"Truncated or invalid HPROF structure at byte {self.offset}.")
        data=self.stream.read(n)
        if len(data)!=n:raise ValueError(f"Truncated HPROF at byte {self.offset}.")
        self.offset+=n;return data
    def skip(self,n):
        if n<0 or self.offset+n>self.limit:raise ValueError(f"Invalid HPROF record size at byte {self.offset}.")
        # Never load instance or array payload values into application-level objects.
        while n:
            step=min(n,1024*1024);self.read(step);n-=step
    def u1(self):return self.read(1)[0]
    def u2(self):return int.from_bytes(self.read(2),"big")
    def u4(self):return int.from_bytes(self.read(4),"big")
    def ident(self):return int.from_bytes(self.read(self.id_size),"big")
    def value_size(self,typ):
        if typ==2:return self.id_size
        if typ in PRIMITIVES:return PRIMITIVES[typ][1]
        raise ValueError(f"Unsupported HPROF value type {typ} at byte {self.offset}.")
    def header(self):
        out=bytearray()
        for _ in range(64):
            c=self.u1()
            if c==0:break
            out.append(c)
        else:raise ValueError("Invalid HPROF header.")
        try:h=out.decode("ascii")
        except UnicodeError:raise ValueError("Not a supported binary HotSpot HPROF file.") from None
        if h not in ("JAVA PROFILE 1.0.1","JAVA PROFILE 1.0.2","JAVA PROFILE 1.0.3"):
            raise ValueError("Not a supported binary HotSpot HPROF file.")
        self.id_size=self.u4()
        if self.id_size not in (4,8):raise ValueError("Only 4-byte and 8-byte HPROF IDs are supported.")
        self.skip(8);return h


def analyze(stream,size):
    r=Reader(stream,size);version=r.header()
    strings={};loads={};classes=set();counts=defaultdict(lambda:[0,0])
    metadata=0;root_count=0;heap_mode=None;heap_end=False;objects=0
    def add(kind,key,n):
        nonlocal objects
        item=(kind,key)
        if item not in counts and len(counts)>=MAX_CLASSES:raise ValueError("HPROF distinct class limit exceeded.")
        counts[item][0]+=1;counts[item][1]+=n;objects+=1
    def class_dump():
        cid=r.ident();classes.add(cid)
        if len(classes)>MAX_CLASSES:raise ValueError("HPROF class definition limit exceeded.")
        r.skip(4+6*r.id_size+4)
        for _ in range(r.u2()):
            r.skip(2);r.skip(r.value_size(r.u1()))
        for _ in range(r.u2()):
            r.skip(r.id_size);r.skip(r.value_size(r.u1()))
        for _ in range(r.u2()):
            r.skip(r.id_size);r.value_size(r.u1())
    def segment():
        nonlocal root_count
        while r.offset<r.limit:
            tag=r.u1()
            if tag==0x20:class_dump()
            elif tag==0x21:
                r.skip(r.id_size+4);cid=r.ident();n=r.u4();r.skip(n);add("Instance",cid,n)
            elif tag==0x22:
                r.skip(r.id_size+4);length=r.u4();cid=r.ident();n=length*r.id_size;r.skip(n);add("Object array",cid,n)
            elif tag==0x23:
                r.skip(r.id_size+4);length=r.u4();typ=r.u1()
                if typ not in PRIMITIVES:raise ValueError("Unsupported primitive-array HPROF type.")
                name,nbytes=PRIMITIVES[typ];n=length*nbytes;r.skip(n);add("Primitive array",name+"[]",n)
            elif tag in (0xFF,0x05,0x07,0x89,0x8A,0x8B,0x8C,0x8D,0x90):
                r.skip(r.id_size);root_count+=1
            elif tag==0x01:r.skip(2*r.id_size);root_count+=1
            elif tag in (0x02,0x03,0x08,0x8E):r.skip(r.id_size+8);root_count+=1
            elif tag in (0x04,0x06):r.skip(r.id_size+4);root_count+=1
            else:raise ValueError(f"Unsupported HPROF heap subrecord 0x{tag:02x} at byte {r.offset-1}. No partial results returned.")
    while r.offset<r.size:
        r.limit=r.size;tag=r.u1();r.skip(4);length=r.u4();end=r.offset+length
        if end>r.size:raise ValueError("Truncated HPROF top-level record.")
        r.limit=end
        if tag==0x01:
            sid=r.ident();n=end-r.offset
            if n>65536 or metadata+n>MAX_META_BYTES or (sid not in strings and len(strings)>=MAX_METADATA):
                raise ValueError("HPROF symbol metadata limit exceeded.")
            if sid in strings:raise ValueError("Duplicate HPROF string identifier.")
            strings[sid]=r.read(n);metadata+=n
        elif tag==0x02:
            r.skip(4);cid=r.ident();r.skip(4);sid=r.ident()
            if cid not in loads and len(loads)>=MAX_METADATA:raise ValueError("HPROF class mapping limit exceeded.")
            if cid in loads and loads[cid]!=sid:raise ValueError("Conflicting HPROF class mapping.")
            loads[cid]=sid
        elif tag in (0x0C,0x1C):
            if heap_end or (heap_mode=="single") or (heap_mode=="segmented" and tag==0x0C):
                raise ValueError("Multiple or inconsistent heap snapshots; supply one dump.")
            heap_mode="single" if tag==0x0C else "segmented";segment()
        elif tag==0x2C:
            if heap_mode!="segmented" or heap_end or length!=0:raise ValueError("Unexpected HPROF heap end record.")
            heap_end=True
        else:r.skip(length)
        if r.offset!=end:raise ValueError(f"Invalid HPROF record length at byte {r.offset}.")
    if heap_mode is None:raise ValueError("No heap dump records in this HPROF file.")
    if heap_mode=="segmented" and not heap_end:raise ValueError("Segmented HPROF is missing its end record.")
    grouped=defaultdict(lambda:[0,0,0]);unresolved=0
    for (kind,key),(count,n) in counts.items():
        if kind=="Primitive array":name=key
        else:
            symbol=strings.get(loads.get(key))
            if symbol is None:unresolved+=count;name="<unresolved class>"
            else:name=class_name(symbol.decode("utf-8",errors="replace"))
        row=grouped[(kind,name)];row[0]+=count;row[1]+=n;row[2]+=1
    rows=[{"name":name,"kind":kind,"count":v[0],"bytes":v[1],"definitions":v[2]} for (kind,name),v in grouped.items()]
    rows.sort(key=lambda a:(-a["bytes"],-a["count"],a["name"]))
    warnings=["HPROF counts are recorded instances and arrays, not allocations over time. Bytes are serialized field/element payload, NOT actual shallow or retained heap size.",
              "Object headers, padding, class/static metadata, native memory and retained-size/dominator analysis are excluded. Large classes alone do not prove a leak.",
              "Names are aggregated across loaders when identical; raw field/array values and object IDs are not returned."]
    if unresolved:warnings.append(f"{unresolved:,} records have unresolved class names.")
    if len(rows)>MAX_ROWS:warnings.append(f"Showing the top {MAX_ROWS:,} of {len(rows):,} class/kind groups by payload bytes.")
    return {"kind":"heap","source":"hprof","metric":"Serialized payload bytes",
            "summary":{"objects":objects,"bytes":sum(x["bytes"] for x in rows),"class_groups":len(rows),"class_definitions":len(classes),"roots":root_count,
                       "id_size":r.id_size,"format":version,"unresolved_objects":unresolved,"file_bytes":size},
            "rows":rows[:MAX_ROWS],"warnings":warnings}


HIST_LINE=re.compile(r"^\s*(\d+):\s+(\d+)\s+(\d+)\s+(.+?)\s*$")
TOTAL=re.compile(r"^\s*Total\s+(\d+)\s+(\d+)\s*$",re.I)


def histogram(text):
    if not isinstance(text,str) or len(text.encode("utf-8",errors="replace"))>32*1024**2:raise ValueError("Histogram exceeds 32 MiB text limit.")
    rows=[];seen=set();total=None
    for line in text.splitlines():
        m=HIST_LINE.match(line)
        if m:
            index,n,b=int(m[1]),int(m[2]),int(m[3])
            if index in seen or total is not None:raise ValueError("Multiple or malformed histogram snapshots; supply one capture.")
            if len(rows)>=MAX_CLASSES:raise ValueError("Histogram class limit exceeded.")
            seen.add(index);rows.append({"name":class_name(m[4].split()[0]),"kind":"Class histogram","count":n,"bytes":b,"definitions":1})
        else:
            t=TOTAL.match(line)
            if t:
                if total is not None:raise ValueError("Multiple histogram totals.")
                total=(int(t[1]),int(t[2]))
    if not rows:raise ValueError("No Java class histogram rows found. Use jcmd GC.class_histogram or jmap -histo text.")
    n=sum(x["count"] for x in rows);b=sum(x["bytes"] for x in rows)
    if total is not None and total!=(n,b):raise ValueError("Histogram total does not match parsed rows; the capture may be incomplete.")
    rows.sort(key=lambda a:(-a["bytes"],-a["count"],a["name"]))
    warnings=["Bytes are JVM-reported class histogram bytes, not retained sizes. A single histogram cannot prove a memory leak.",
              "No object references, paths to GC roots, or field values are analyzed."]
    if total is None:warnings.append("No Total line was found; completeness cannot be confirmed.")
    if len(rows)>MAX_ROWS:warnings.append(f"Showing the top {MAX_ROWS:,} of {len(rows):,} entries by reported bytes.")
    return {"kind":"heap","source":"histogram","metric":"JVM-reported histogram bytes",
            "summary":{"objects":n,"bytes":b,"class_groups":len(rows),"total_verified":total is not None},"rows":rows[:MAX_ROWS],"warnings":warnings}
