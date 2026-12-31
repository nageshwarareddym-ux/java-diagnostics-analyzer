"use strict";
const $=id=>document.getElementById(id);
const e=(t,c,s)=>{const n=document.createElement(t);if(c)n.className=c;if(s!==undefined)n.textContent=String(s);return n;};
const fmt=n=>new Intl.NumberFormat("en").format(n);
const bytes=n=>{if(n<1024)return fmt(n)+" B";let v=n,u=0;const units=["B","KiB","MiB","GiB","TiB"];while(v>=1024&&u<units.length-1){v/=1024;u++;}return v.toFixed(v<10?1:0)+" "+units[u];};
const state={tab:"threads",result:null,name:"",page:0,busy:false};
const pageSize=30;
function notice(s,error=false){$("notice").textContent=s;$("notice").hidden=!s;$("notice").classList.toggle("error",error);}
function lock(v){state.busy=v;for(const id of ["demo","clear","analyze","file","kind","tab-threads","tab-heap"])$(id).disabled=v; if(!v)$("clear").disabled=!state.result;}
function reset(){state.result=null;state.name="";state.page=0;$("results").hidden=true;$("clear").disabled=true;$("search").value="";$("file").value="";notice("");}
function setTab(tab){if(state.busy||tab===state.tab)return;state.tab=tab;reset();const t=tab==="threads";
 for(const [id,yes] of [["tab-threads",t],["tab-heap",!t]]){$(id).classList.toggle("active",yes);$(id).setAttribute("aria-pressed",String(yes));}
 $("crumb").textContent=t?"Thread dumps":"Heap analysis";$("page-title").textContent=t?"Thread dump analysis":"Heap dump analysis";
 $("page-description").textContent=t?"Inspect JVM thread states, stack patterns, lock owners, and possible deadlocks.":"Find the largest recorded class and array groups in an HPROF or class histogram.";
 $("upload-title").textContent=t?"Analyze a thread dump":"Analyze a heap diagnostic";$("kind-label").hidden=t;updateHelp();}
function kind(){return state.tab==="threads"?"threads":$("kind").value;}
function updateHelp(){const k=kind();$("file-help").textContent=k==="threads"?"Traditional HotSpot jstack or jcmd Thread.print -l text · up to 32 MiB.":k==="hprof"?"Uncompressed binary HotSpot HPROF · up to 2 GiB in the browser (8 GiB CLI).":"jcmd GC.class_histogram or jmap -histo text · up to 32 MiB.";}
async function get(url,opts){const response=await fetch(url,opts);let data;try{data=await response.json();}catch{throw Error("Unexpected local analyzer response.");}if(!response.ok)throw Error(data.error||"Analysis failed.");return data;}
function stat(label,value,detail,cls){const box=e("article","stat");box.append(e("span","",label),e("strong",cls,value),e("small","",detail));$("stats").append(box);}
function bar(name,value,max,label,cls=""){const box=e("div","bar-row "+cls),p=e("progress");p.max=Math.max(1,max);p.value=value;p.setAttribute("aria-label",name);box.append(e("span","",name),p,e("strong","",label));$("distribution").append(box);}
function finding(title,desc,cls=""){const box=e("div","finding");box.append(e("strong",cls,title),e("p","",desc));$("findings").append(box);}
function badge(value){return e("span","badge "+value.toLowerCase(),value);}
function empty(root,count,msg){const tr=e("tr"),td=e("td","empty",msg);td.colSpan=count;tr.append(td);root.append(tr);}
function setupFilters(values,label){$("filter").replaceChildren();const all=e("option","","All "+label);all.value="";$("filter").append(all);for(const v of values){const opt=e("option","",v);opt.value=v;$("filter").append(opt);} }
function show(data,name){state.result=data;state.name=name;state.page=0;$("results").hidden=false;$("clear").disabled=false;$("search").value="";
 $("source").textContent=(data.synthetic?"Synthetic example · ":"")+name+(data.kind==="heap"?" · "+data.metric:"");
 for(const id of ["stats","distribution","findings","groups","warnings"])$(id).replaceChildren();
 if(data.kind==="threads"){renderThreads(data);}else{renderHeap(data);}
 for(const w of data.warnings)$("warnings").append(e("li","",w));
 renderTable();}
function renderThreads(d){const s=d.summary;$("groups-panel").hidden=false;
 stat("Threads",fmt(s.threads),"Recognized thread records");
 stat("Blocked",fmt(s.states.BLOCKED||0),"Java BLOCKED state",s.states.BLOCKED?"red":"");
 stat("JVM-reported deadlocks",s.reported_deadlocks===null?"Not reported":fmt(s.reported_deadlocks),"Explicit dump summary",s.reported_deadlocks?"red":"");
 stat("Candidate lock cycles",fmt(s.candidate_cycles),"Inferred wait-for graph",s.candidate_cycles?"amber":"");
 $("distribution-title").textContent="Thread states";$("distribution-help").textContent="Count by explicit JVM state";
 for(const [name,n] of Object.entries(s.states).sort((a,b)=>b[1]-a[1]))bar(name,n,s.threads,fmt(n),name==="BLOCKED"?"blocked":name.includes("WAITING")?"waiting":"");
 $("findings-title").textContent="Lock findings";$("findings-help").textContent="Reported deadlocks and inferred ownership relationships";
 if(s.reported_deadlocks!==null&&s.reported_deadlocks>0)finding("JVM reported "+s.reported_deadlocks+" deadlock(s)","The dump contains an explicit deadlock summary.","red");
 else finding("No positive JVM deadlock report","Absence of a summary is not proof that deadlocks are absent.");
 if(d.cycles.length){for(const [i,cycle] of d.cycles.slice(0,5).entries())finding("Candidate cycle "+(i+1),cycle.map(t=>t.name).join(" · ")+" — verify against JVM evidence.","amber");}
 else finding("No inferred lock cycles","No cycle was found among uniquely identified ownership edges.");
 if(d.owners.length){const a=d.owners[0];finding("Most waiting observations: "+a.name,fmt(a.waiting_observations)+" wait-for observation(s) associated with this owner.");}
 const g=$("groups");for(const item of d.groups.slice(0,25)){const tr=e("tr"),td=e("td"),frame=e("td");td.append(badge(item.state));frame.append(e("span","frame",item.frames.join(" → ")),e("small","",item.sample_threads.join(", ")));tr.append(td,e("td","",fmt(item.count)),frame);g.append(tr);}
 if(!g.children.length)empty(g,3,"No repeated stack signatures found.");
 $("inventory-title").textContent="Thread inventory";$("inventory-help").textContent="Search states, thread names, and retained method frames. Top 20 frames per thread.";
 $("search").placeholder="Filter names or methods";setupFilters(Object.keys(s.states).sort(),"states");
 tableHead(["Thread","State","Category","Locks / owner","Stack"]);
}
function renderHeap(d){const s=d.summary;$("groups-panel").hidden=true;
 stat(d.source==="hprof"?"Recorded objects":"Reported instances",fmt(s.objects),d.source==="hprof"?"Instances and arrays":"JVM histogram count");
 stat(d.source==="hprof"?"Payload bytes":"Histogram bytes",bytes(s.bytes),fmt(s.bytes)+" bytes");
 stat("Class groups",fmt(s.class_groups),d.source==="hprof"?"Class / array kind groups":"Histogram rows");
 stat(d.source==="hprof"?"Unresolved objects":"Total line",d.source==="hprof"?fmt(s.unresolved_objects):s.total_verified?"Verified":"Missing",d.source==="hprof"?"Missing class mapping":"Compared with row totals");
 $("distribution-title").textContent="Top class groups";$("distribution-help").textContent=d.metric+" · top 10 entries";
 const max=d.rows[0]?.bytes||0;for(const x of d.rows.slice(0,10))bar(x.name,x.bytes,max,bytes(x.bytes));
 $("findings-title").textContent="Heap interpretation";$("findings-help").textContent="Census, not retained-size or leak detection";
 const top=d.rows[0];if(top)finding("Largest recorded group: "+top.name,fmt(top.count)+" object(s) · "+bytes(top.bytes)+" · "+(s.bytes?((top.bytes/s.bytes)*100).toFixed(1):"0.0")+"% of the reported metric.");
 finding(d.source==="hprof"?"Serialized payload values only":"JVM-reported histogram measurements",d.source==="hprof"?"The count and bytes exclude object headers, padding and retained sizes. Raw object contents are discarded.":"Reported bytes are not retained heap or proof of memory leakage.");
 if(s.file_bytes)finding("File details",bytes(s.file_bytes)+" · "+s.format+" · "+s.id_size+"-byte identifiers");
 $("inventory-title").textContent="Class inventory";$("inventory-help").textContent="Top entries by "+d.metric.toLowerCase()+". A class name may aggregate multiple class loaders.";
 $("search").placeholder="Filter class names";setupFilters([...new Set(d.rows.map(x=>x.kind))].sort(),"kinds");tableHead(["Class / array","Kind","Objects","Bytes","Share"]);
}
function tableHead(labels){const tr=e("tr");for(const l of labels)tr.append(e("th","",l));$("table-head").replaceChildren(tr);}
function renderTable(){const d=state.result;if(!d)return;
 const q=$("search").value.toLowerCase().trim(),f=$("filter").value;
 const list=d.kind==="threads"?d.threads.filter(x=>(!f||x.state===f)&&(!q||(x.name+" "+x.frames.join(" ")+" "+x.category).toLowerCase().includes(q))):d.rows.filter(x=>(!f||x.kind===f)&&(!q||x.name.toLowerCase().includes(q)));
 const pages=Math.max(1,Math.ceil(list.length/pageSize));state.page=Math.min(state.page,pages-1);
 const start=state.page*pageSize,rows=list.slice(start,start+pageSize),root=$("table-body");root.replaceChildren();
 if(!rows.length)empty(root,5,"No matching results.");
 for(const x of rows){
   const tr=e("tr");
   if(d.kind==="threads"){const name=e("td"),status=e("td"),lockInfo=e("td"),stack=e("td");name.append(e("strong","",x.name),e("small","","Thread #"+x.id));status.append(badge(x.state));lockInfo.append(e("span","",fmt(x.holds)+" held · "+fmt(x.waits_for.length)+" owner(s)"));if(x.waits_for.length)lockInfo.append(e("small","","Waiting for "+x.waits_for.map(v=>v.name).join(", ")));if(x.frames.length){stack.append(e("span","frame",x.frames[0]));if(x.frames.length>1){const details=e("details","thread-details"),ul=e("ul");details.append(e("summary","","Show "+x.frames.length+" method frames"));for(const f of x.frames)ul.append(e("li","frame",f));details.append(ul);stack.append(details);}}else stack.textContent="No Java stack frame";
   tr.append(name,status,e("td","",x.category),lockInfo,stack);
   }else{const name=e("td");name.append(e("strong","",x.name));tr.append(name,e("td","",x.kind),e("td","",fmt(x.count)),e("td","",fmt(x.bytes)),e("td","",d.summary.bytes?(100*x.bytes/d.summary.bytes).toFixed(2)+"%":"—"));}
   root.append(tr);
 }
 $("page-info").textContent=list.length?fmt(start+1)+"–"+fmt(Math.min(start+pageSize,list.length))+" of "+fmt(list.length):"0 results";$("prev").disabled=state.page===0;$("next").disabled=state.page>=pages-1;
}
function csvCell(v){let s=String(v??"");if(/^[=+\-@]/.test(s.trimStart())||/^[\t\r\n]/.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"';}
function csv(d){const rows=d.kind==="threads"?[["thread_id","name","state","category","held_locks","waits_for","waiting_observations","frames"],...d.threads.map(x=>[x.id,x.name,x.state,x.category,x.holds,x.waits_for.map(v=>v.name).join("; "),x.waiting_threads,x.frames.join(" | ")])]:[["class","kind","count","bytes","byte_metric","definitions"],...d.rows.map(x=>[x.name,x.kind,x.count,x.bytes,d.metric,x.definitions])];return rows.map(r=>r.map(csvCell).join(",")).join("\r\n")+"\r\n";}
function download(format){if(!state.result)return;const data=format==="json"?JSON.stringify(state.result,null,2):csv(state.result);const url=URL.createObjectURL(new Blob([data],{type:format==="json"?"application/json":"text/csv;charset=utf-8"}));const a=e("a");a.href=url;a.download="java-diagnostics-"+state.tab+"."+format;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}
$("tab-threads").addEventListener("click",()=>setTab("threads"));$("tab-heap").addEventListener("click",()=>setTab("heap"));$("kind").addEventListener("change",()=>{$("file").value="";updateHelp();});
$("clear").addEventListener("click",reset);
$("form").addEventListener("submit",async ev=>{ev.preventDefault();if(state.busy)return;const file=$("file").files[0],k=kind();if(!file)return;
 const max=k==="hprof"?2*1024**3:32*1024**2;if(!file.size||file.size>max){notice("File is empty or exceeds the browser limit.",true);return;}
 lock(true);state.result=null;$("results").hidden=true;notice("Analyzing the selected file locally. Large heap dumps may take a few minutes…");$("analyze").textContent="Analyzing…";
 try{const data=await get("/api/analyze/"+k,{method:"POST",headers:{"Content-Type":"application/octet-stream","X-Java-Diagnostics":"1"},body:file});show(data,file.name);notice("Analysis completed. The raw file was not saved by the analyzer.");}catch(err){notice(err.message,true);}finally{lock(false);$("analyze").textContent="Analyze file";}
});
$("demo").addEventListener("click",async()=>{if(state.busy)return;lock(true);try{const k=state.tab==="threads"?"threads":"histogram";const data=await get("/api/demo/"+k);show(data,k==="threads"?"Sample thread dump":"Sample class histogram");notice("Synthetic example loaded. No real JVM information is included.");}catch(err){notice(err.message,true);}finally{lock(false);}});
for(const id of ["search","filter"])$(id).addEventListener(id==="search"?"input":"change",()=>{state.page=0;renderTable();});
$("prev").addEventListener("click",()=>{state.page--;renderTable();});$("next").addEventListener("click",()=>{state.page++;renderTable();});
$("json").addEventListener("click",()=>download("json"));$("csv").addEventListener("click",()=>download("csv"));
updateHelp();
