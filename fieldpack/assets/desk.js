(() => {
"use strict";
const model=JSON.parse(document.getElementById("inventory").textContent);
const $=id=>document.getElementById(id);
function el(tag,txt,cls){const n=document.createElement(tag);if(txt!==undefined)n.textContent=txt;if(cls)n.className=cls;return n;}
const all=model.lessons, resources=model.resources, initial=new Set(model.selected||[]), selected=new Set(initial), fmt="fieldpack-selection/1";
const rmap=new Map(resources.map(r=>[r.id,r]));
const filesByPath=new Map();
for(const r of resources)for(const f of r.files||[]){
  if(!filesByPath.has(f))filesByPath.set(f,[]);
  filesByPath.get(f).push(r);
}
const choices=new Map(), modeButtons=["included","omitted","blocked"];
let mode="included", serial=0;
const sealed=model.view==="pack";
if(sealed){
  $("title").textContent="Inside the sealed pack.";
  $("title").nextElementSibling.textContent="This delivered inventory contains only the lessons and files that travelled.";
  $("index-title").textContent="Delivered itinerary";
  $("sheet-title").textContent="Sealed packing sheet";
}
$("source").textContent=model.source_sha256;
const lessons=$("lessons");
lessons.append(el("p",model.course||"Untitled cartridge","course-name"));
let prev=null;
for(const lesson of all){
  const trail=(lesson.path||[]).join(" / ");
  if(trail && trail!==prev)lessons.append(el("p",trail,"chapter"));
  prev=trail;
  const label=el("label",undefined,"lesson");const box=el("input");box.type="checkbox";box.value=lesson.id;
  const wrap=el("span");wrap.append(el("b",lesson.title||lesson.id));
  if(lesson.issues.length)wrap.append(el("small","Review blockers"));
  label.append(box,wrap);lessons.append(label);choices.set(lesson.id,box);
  box.addEventListener("change",()=>{if(box.checked)selected.add(lesson.id);else selected.delete(lesson.id);update();});
}
if(!all.length)lessons.append(el("p","No selectable lessons in this inventory.","empty"));
function snapshot(){
  const picked=all.filter(l=>selected.has(l.id)),owners=new Map(), paths=new Map(), issues=[];
  for(const l of picked){
    for(const id of new Set(l.closure)){if(!owners.has(id))owners.set(id,[]);owners.get(id).push(l);}
    for(const p of new Set(l.files)){if(!paths.has(p))paths.set(p,[]);paths.get(p).push(l);}
    if(l.issues.length)issues.push(l);
  }
  return {picked,owners,paths,issues};
}
function entry(container,title,badge,lines){
  const node=el("details",undefined,"entry"),sum=el("summary");
  sum.append(el("span",title));if(badge)sum.append(el("span",badge,"badge"));
  const body=el("div",undefined,"entry-body");
  const populate=()=>{if(node.open&&!body.hasChildNodes()){for(const line of (typeof lines==="function"?lines():lines))body.append(el("p",line));}};
  node.addEventListener("toggle",populate);
  node.append(sum,body);container.append(node);
}
function reasons(path, owners, picked){
  const rows=["Needed by: "+owners.map(l=>l.title||l.id).join(" · ")];
  const assigned=filesByPath.get(path)||[];
  if(assigned.length)rows.push("Declared by: "+assigned.map(r=>r.id).join(", "));
  const closure=new Set(picked.flatMap(l=>l.closure));
  const links=new Set();
  for(const id of closure){
    const r=rmap.get(id);if(!r)continue;
    if((r.dependencies||[]).some(d=>assigned.some(a=>a.id===d)))links.add("Manifest dependency from "+id);
    for(const ref of r.references||[]){
      if(ref.to===path)links.add("Local reference: "+ref.from+" → "+ref.to);
    }
  }
  rows.push(...links);return rows;
}
function routeStat(label,value){const s=el("div",undefined,"station");s.append(el("strong",String(value)),el("span",label));return s;}
function flow(data){
  const {picked,paths}=data,target=$("flow"),delta=$("delta");target.replaceChildren();delta.replaceChildren();
  const route=el("div",undefined,"dependency"),stops=el("div",undefined,"stops"),art=el("div",undefined,"asset");
  let key=null;
  for(const [p,ls] of paths)if(key===null||ls.length>paths.get(key).length)key=p;
  if(model.sample_plate&&paths.has("shared/transect.png"))key="shared/transect.png";
  const needed=key===null?[]:paths.get(key);
  stops.append(el("strong","Lesson stops","routetitle"));
  if(!needed.length)stops.append(el("span","No stops selected","stop"));
  for(const l of needed.slice(0,3))stops.append(el("span",l.title||l.id,"stop"));
  if(needed.length>3)stops.append(el("span","+"+(needed.length-3)+" more","stop"));
  const link=el("div",undefined,"flowlink");link.setAttribute("aria-hidden","true");link.append(el("i"));
  art.append(el("strong",needed.length>1?"Shared payload · carried once":key?"Required payload":"No payload","routetitle"));
  if(key!==null){
    if(key==="shared/transect.png"&&model.sample_plate){
      const img=el("img");img.alt="Project example: the original three-station transect observation plate.";img.src=model.sample_plate;art.append(img);
    }
    const button=el("button",key,"trace");button.title="Trace this file in the manifest";
    button.addEventListener("click",()=>{
      mode="included";panel(snapshot());
      const row=Array.from($("panel").querySelectorAll(".entry")).find(n=>n.querySelector("summary > span")?.textContent===key);
      if(row){row.open=true;row.querySelector("summary").focus();}
    });art.append(button);
  }else art.append(el("span","Select a lesson to see its route.","noasset"));
  route.append(stops,link,art);target.append(route);
  const a=el("div"),b=el("div"),rest=el("div");
  const counts=(n,f)=>n+" lesson"+(n===1?"":"s")+" / "+f+" file"+(f===1?"":"s");
  a.append(el("b",sealed?"Sealed inventory":"Source inventory"),el("span",counts(all.length,filesByPath.size)));
  b.append(el("b","In the selection"),el("span",counts(picked.length,paths.size)));
  const n=Array.from(filesByPath.keys()).filter(p=>!paths.has(p)).length;
  rest.append(el("b","Left behind"),el("span",counts(all.length-picked.length,n)));
  delta.append(a,b,rest);
}
function panel(data){
  const {picked,paths,owners,issues}=data, target=$("panel");target.replaceChildren();
  modeButtons.forEach(id=>$(id).setAttribute("aria-pressed",String(mode===id)));
  const sorted=x=>Array.from(x).sort();
  if(mode==="included"){
    target.append(el("h3","File manifest"),el("p","Open a path to see why it travels. Shared files are carried once.","help"));
    for(const p of sorted(paths.keys())){const need=paths.get(p);entry(target,p,need.length>1?"Shared · "+need.length+" lessons":"1 lesson",()=>reasons(p,need,picked));}
    if(!paths.size)target.append(el("p","Choose a lesson in the itinerary to trace its files.","empty"));
    if(owners.size){
      const rs=el("details",undefined,"entry"),sum=el("summary","Resource closure ("+owners.size+")"),b=el("div",undefined,"entry-body");
      for(const id of sorted(owners.keys())){const r=rmap.get(id);b.append(el("p",id+" · needed by "+owners.get(id).map(x=>x.title||x.id).join(", ")+((r?.dependencies||[]).length?" · depends on "+r.dependencies.join(", "):"")));}
      rs.append(sum,b);target.append(rs);
    }
  }else if(mode==="omitted"){
    target.append(el("h3","Outside the selection"),el("p","Compared with the inventory in this desk. Nothing here will be copied for this selection.","help"));
    const remain=sorted(filesByPath.keys()).filter(p=>!paths.has(p));
    for(const p of remain){const rs=filesByPath.get(p);entry(target,p,"Not included",["Outside the chosen lessons’ file closure.","Declared by: "+rs.map(r=>r.id).join(", ")]);}
    const notCarried=resources.filter(r=>!owners.has(r.id));
    if(notCarried.length){
      const list=notCarried.map(r=>r.id+" · "+(r.type||"resource"));
      entry(target,"Resources left behind ("+notCarried.length+")","Not included",list);
    }
    if(!remain.length&&!notCarried.length)target.append(el("p","No additional resources in this inventory. A sealed pack only lists its own contents.","empty"));
  }else{
    target.append(el("h3","Pack blockers"),el("p","Only issues recorded for selected lessons are shown. The CLI rechecks the source when it builds.","help"));
    if(!issues.length)target.append(el("p",picked.length?"No recorded blockers for these lessons.":"Choose a lesson before exporting a selection.","empty"));
    for(const l of issues){const line=el("div",undefined,"issue"),ul=el("ul");line.append(el("strong",l.title||l.id));for(const i of l.issues)ul.append(el("li",i));line.append(ul);target.append(line);}
  }
}
function update(){
  for(const [id,box] of choices)box.checked=selected.has(id);
  const s=snapshot(),n=s.picked.length, bad=s.issues.length;
  $("stamp").textContent=bad?"Needs repair":n?"Ready to export":"Not selected";$("stamp").classList.toggle("warn",!!bad);
  $("live").textContent=bad?bad+" selected lesson"+(bad===1?" has":"s have")+" blockers. See Blockers before export.":n?n+" of "+all.length+" lessons selected. Files follow their dependencies.":"Nothing selected. Choose your first lesson.";
  $("route").replaceChildren(routeStat("Selected lessons",n),routeStat("Resources",s.owners.size),routeStat("Payload files",s.paths.size));
  flow(s);
  $("save").disabled=!n||!!bad;$("clear").disabled=!n;
  $("restore").disabled=all.every(l=>initial.has(l.id)===selected.has(l.id));panel(s);
}
function replace(ids){selected.clear();for(const id of ids)selected.add(id);update();}
$("clear").addEventListener("click",()=>replace([]));$("restore").addEventListener("click",()=>replace(initial));
modeButtons.forEach(id=>$(id).addEventListener("click",()=>{mode=id;panel(snapshot());}));
const dialog=$("dialog"),body=$("dialogbody");
function open(title){serial++;$("dialogtitle").textContent=title;body.replaceChildren();dialog.showModal();}
dialog.addEventListener("close",()=>serial++);$("close").addEventListener("click",()=>dialog.close());
function selection(){return {format:fmt,source_sha256:model.source_sha256,items:all.filter(l=>selected.has(l.id)).map(l=>l.id)};}
$("save").addEventListener("click",()=>{
  if($("save").disabled)return;open("Export selection");const obj=selection(), json=JSON.stringify(obj,null,2)+"\n";
  body.append(el("p","This handoff contains the source fingerprint and "+obj.items.length+" lesson IDs. Keep the original cartridge for the build."));
  const details=el("details");details.append(el("summary","Inspect JSON"),el("pre",json));body.append(details);
  const download=el("button","Download selection JSON","primary");
  download.addEventListener("click",()=>{const url=URL.createObjectURL(new Blob([json],{type:"application/json"}));const a=el("a");a.href=url;a.download="selection.json";body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);});
  body.append(el("p","From the unpacked release, replace course.imscc with your source:"),el("pre","python cartridge-fieldpack.pyz pack course.imscc selection.json --out my-fieldpack\npython cartridge-fieldpack.pyz verify course.imscc my-fieldpack"),download);
});
$("load").addEventListener("click",()=>{
  open("Import selection");body.append(el("p","Import a JSON made for this exact source. The current draft stays unchanged until you apply it."));
  const label=el("label","Selection JSON file"),file=el("input");file.type="file";file.accept=".json,application/json";file.id="jsonfile";label.htmlFor=file.id;
  const msg=el("p","Choose a file to inspect.","message");msg.setAttribute("role","status");
  const apply=el("button","Apply imported selection","primary");apply.disabled=true;let pending=null,version=0;
  file.addEventListener("change",async()=>{
    const token=serial,v=++version;pending=null;apply.disabled=true;msg.className="message";const f=file.files[0];if(!f)return;
    try{
      if(f.size>1024*1024)throw Error("Selection exceeds the 1 MiB limit.");
      let obj;try{obj=JSON.parse(await f.text())}catch{throw Error("Not valid JSON. Choose a selection exported by Fieldpack.")}
      if(token!==serial||v!==version)return;
      if(!obj||Array.isArray(obj)||obj.format!==fmt||Object.keys(obj).sort().join("|")!=="format|items|source_sha256")throw Error("Unknown selection format.");
      if(obj.source_sha256!==model.source_sha256)throw Error("Source fingerprint does not match. Open the matching source or choose a new selection.");
      if(!Array.isArray(obj.items)||!obj.items.length||new Set(obj.items).size!==obj.items.length||!obj.items.every(id=>typeof id==="string"&&choices.has(id)))throw Error("Lesson IDs are empty, duplicated, or not present in this desk.");
      pending=obj.items;apply.disabled=false;msg.textContent=pending.length+" matching lesson"+(pending.length===1?"":"s")+". Ready to apply.";
    }catch(e){if(token===serial&&v===version){msg.className="message error";msg.textContent=e.message;}}
  });
  apply.addEventListener("click",()=>{if(!pending)return;replace(pending);dialog.close();});
  body.append(label,el("br"),file,msg,apply);
});
update();
})();
