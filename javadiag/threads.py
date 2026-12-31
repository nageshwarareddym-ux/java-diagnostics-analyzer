"""Traditional HotSpot jstack / Thread.print (-l) dump analysis."""
from collections import Counter,defaultdict
import re

MAX_THREADS=20000
MAX_FRAMES=20
MAX_TEXT=32*1024*1024
HEADER=re.compile(r'^"((?:[^"\\]|\\.)*)"\s+(.*)$')
STATE=re.compile(r'^\s*java\.lang\.Thread\.State:\s+([A-Z_]+)')
FRAME=re.compile(r'^\s*at\s+(.+?)\s*$')
LOCK=re.compile(r'^\s*-\s+(locked|waiting to lock|waiting to re-lock in wait\(\)|waiting on|parking to wait for)\s+<(0x[\da-fA-F]+)>\s*(?:\((.*?)\))?')
OWNABLE=re.compile(r'^\s*-\s+<(0x[\da-fA-F]+)>\s*(?:\((.*?)\))?')
DEADLOCK_START=re.compile(r'^Found (?:one|\d+) Java-level deadlocks?:',re.I)
DEADLOCK_COUNT=re.compile(r'^Found\s+(\d+|one)\s+deadlocks?\.?\s*$',re.I)
STATES=("RUNNABLE","BLOCKED","WAITING","TIMED_WAITING","NEW","TERMINATED","UNKNOWN")


def method(frame):
    return frame.split("(",1)[0].strip()


def category(t):
    frames=" ".join(t["frames"]).lower()
    if any(x in frames for x in ("java.net.","sun.nio.ch.socket","socketdispatcher","ssl","netty","org.xnio")):
        return "Network / I/O"
    if any(x in frames for x in ("jdbc","org.postgresql","oracle.jdbc","com.mysql","org.jboss.jca","hikari")):
        return "Database / datasource"
    if t["state"]=="BLOCKED": return "Monitor contention"
    if t["state"] in ("WAITING","TIMED_WAITING") and any(x in frames for x in ("threadpoolexecutor.gettask","forkjoinpool","linkedblockingqueue.take","synchronousqueue","scheduledthreadpoolexecutor")):
        return "Executor idle / queued"
    if t["state"] in ("WAITING","TIMED_WAITING"): return "Waiting / parked"
    if t["state"]=="RUNNABLE": return "Runnable (CPU or I/O)"
    return "Other / unknown"


def analyze(text):
    if not isinstance(text,str): raise ValueError("Thread dump must be text.")
    if len(text.encode("utf-8",errors="replace"))>MAX_TEXT: raise ValueError("Thread dump exceeds the 32 MiB limit.")
    if text.count("Full thread dump")>1: raise ValueError("Multiple dump snapshots detected; analyze one capture at a time.")
    threads=[]; current=None; ownable=False; reported=None; in_summary=False; ids=set()
    for line in text.splitlines():
        if DEADLOCK_START.match(line.strip()):
            if reported is None: reported=1
            in_summary=True
            continue
        count=DEADLOCK_COUNT.match(line.strip())
        if count:
            reported=1 if count.group(1).lower()=="one" else int(count.group(1))
            in_summary=True
            continue
        if in_summary: continue
        h=HEADER.match(line)
        if h and re.search(r'\b(?:tid=|nid=|prio=|os_prio=)|^#\d+\b',h.group(2)):
            if len(threads)>=MAX_THREADS: raise ValueError("Thread count exceeds the 20,000-thread limit.")
            identity=re.search(r'\btid=(0x[\da-fA-F]+)',h.group(2))
            if identity:
                ident=identity.group(1).lower()
                if ident in ids: raise ValueError("Repeated thread ID detected; supply one snapshot.")
                ids.add(ident)
            current={"id":len(threads)+1,"name":h.group(1)[:500],"state":"UNKNOWN","frames":[],
                     "held":set(),"monitor_wait":set(),"park_wait":set(),"released":set()}
            threads.append(current);ownable=False
            continue
        if not current: continue
        if line.strip().startswith("Locked ownable synchronizers:"):
            ownable=True;continue
        s=STATE.match(line)
        if s:
            current["state"]=s.group(1) if s.group(1) in STATES else "UNKNOWN";continue
        f=FRAME.match(line)
        if f and len(current["frames"])<MAX_FRAMES:
            current["frames"].append(method(f.group(1))[:600])
        lock=LOCK.match(line)
        if lock:
            action,addr=lock.group(1),lock.group(2).lower()
            if action=="locked": current["held"].add(addr)
            elif action in ("waiting on","waiting to re-lock in wait()"):
                current["released"].add(addr)
                if action=="waiting to re-lock in wait()": current["monitor_wait"].add(addr)
            elif action=="waiting to lock": current["monitor_wait"].add(addr)
            elif action=="parking to wait for": current["park_wait"].add(addr)
        elif ownable:
            m=OWNABLE.match(line)
            if m:current["held"].add(m.group(1).lower())
    if not threads: raise ValueError("No traditional HotSpot thread blocks found. Use a jstack or jcmd Thread.print -l text dump (one snapshot).")
    owners=defaultdict(set)
    for t in threads:
        t["held"]-=t["released"]
        for addr in t["held"]:owners[addr].add(t["id"])
    edges=defaultdict(set);blocked_by=Counter();contended=Counter();ambiguous=0
    for t in threads:
        for addr in t["monitor_wait"]|t["park_wait"]:
            if len(owners.get(addr,()))>1: ambiguous+=1;continue
            # A parked thread is only associated with a wait-for edge if an explicit unique owner is present.
            for holder in owners.get(addr,()):
                if holder==t["id"]:continue
                edges[t["id"]].add(holder);blocked_by[holder]+=1;contended[addr]+=1
    # Iterative SCC (Kosaraju) avoids recursion failure on large thread dumps.
    order=[];seen=set();reverse=defaultdict(set)
    for a,bs in edges.items():
        for b in bs:reverse[b].add(a)
    for t in threads:
        node=t["id"]
        if node in seen:continue
        seen.add(node);stack=[(node,iter(edges.get(node,())))]
        while stack:
            a,it=stack[-1]
            try:b=next(it)
            except StopIteration:order.append(a);stack.pop();continue
            if b not in seen:seen.add(b);stack.append((b,iter(edges.get(b,()))))
    seen.clear();cycles=[]
    for node in reversed(order):
        if node in seen:continue
        part=[];stack=[node];seen.add(node)
        while stack:
            a=stack.pop();part.append(a)
            for b in reverse.get(a,()):
                if b not in seen:seen.add(b);stack.append(b)
        if len(part)>1:cycles.append(sorted(part))
    groups=defaultdict(list)
    output=[];by_id={t["id"]:t for t in threads}
    for t in threads:
        cat=category(t)
        signature=(t["state"],tuple(t["frames"][:5]))
        if signature[1]:groups[signature].append(t["id"])
        output.append({"id":t["id"],"name":t["name"],"state":t["state"],"category":cat,
                       "frames":t["frames"],"holds":len(t["held"]),"waits_for":[{"id":n,"name":by_id[n]["name"]} for n in sorted(edges.get(t["id"],()))],
                       "waiting_threads":blocked_by[t["id"]]})
    repeated=[{"state":k[0],"frames":list(k[1]),"count":len(v),"sample_threads":[by_id[i]["name"] for i in v[:5]]} for k,v in groups.items() if len(v)>1]
    repeated.sort(key=lambda item:(-item["count"],item["state"],item["frames"]))
    states=dict(Counter(t["state"] for t in output))
    warnings=["A single snapshot cannot establish CPU use, thread starvation duration, or a memory leak. RUNNABLE can include native I/O.",
              "Inferred wait-for cycles are candidates, not a JVM deadlock verdict. Unowned and ambiguous locks are not linked."]
    if ambiguous:warnings.append(f"{ambiguous} ambiguous ownership observations were omitted.")
    if states.get("UNKNOWN"):warnings.append("Threads without an explicit Java state are counted as UNKNOWN.")
    return {"kind":"threads","summary":{"threads":len(output),"states":states,"reported_deadlocks":reported,
                                       "candidate_cycles":len(cycles),"contended_locks":len(contended),"stack_groups":len(repeated)},
            "cycles":[[{"id":i,"name":by_id[i]["name"]} for i in part] for part in cycles[:100]],
            "categories":dict(Counter(t["category"] for t in output)),
            "owners":[{"id":i,"name":by_id[i]["name"],"waiting_observations":n} for i,n in blocked_by.most_common(100)],
            "groups":repeated[:100],"threads":output,"warnings":warnings}
