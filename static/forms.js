"use strict";
// Progressive enhancement: keep the original inputs as canonical form values.
const normalize=value=>value.toLocaleLowerCase("de").normalize("NFD").replace(/[\u0300-\u036f]/g,"");
const controls=[];
const closeOthers=current=>controls.forEach(c=>{if(c!==current)c.close();});
function enhance(input,source,strict=false){
  const wrapper=document.createElement("div");
  wrapper.className="combo";
  input.before(wrapper);
  wrapper.append(input);
  const menu=document.createElement("div");
  menu.className="combo-menu";menu.id="combo-menu-"+controls.length;
  menu.setAttribute("role","listbox");menu.hidden=true;
  const toggle=document.createElement("button");
  toggle.type="button";toggle.className="combo-toggle";toggle.textContent="⌄";
  toggle.setAttribute("aria-label","Vorschläge anzeigen");toggle.tabIndex=-1;
  wrapper.append(toggle,menu);
  input.setAttribute("role","combobox");input.setAttribute("aria-autocomplete","list");
  input.setAttribute("aria-controls",menu.id);input.setAttribute("aria-expanded","false");
  input.setAttribute("autocomplete","off");
  let active=-1,items=[],committed=input.value;
  function close(){
    menu.hidden=true;input.setAttribute("aria-expanded","false");
    input.removeAttribute("aria-activedescendant");active=-1;
  }
  function choose(item){
    input.value=item.label;committed=item.label;
    if(strict){source.value=item.value;source.dispatchEvent(new Event("change",{bubbles:true}));}
    else {input.dispatchEvent(new Event("change",{bubbles:true}));input.dispatchEvent(new Event("input",{bubbles:true}));}
    close();input.focus();close();
  }
  function options(){
    return strict?Array.from(source.options).filter(o=>!o.disabled).map(o=>({label:o.textContent.trim(),value:o.value})):
      Array.from(source.options,o=>({label:o.value,value:o.value,hint:o.dataset.hint||""}));
  }
  function draw(all=false){
    closeOthers(control);
    const needle=all?"":normalize(input.value.trim());
    const matches=options().filter(o=>needle.split(/\s+/).every(t=>normalize(o.label).includes(t)));
    items=matches.slice(0,80);
    const value=input.value.trim();
    if(!strict&&value&&!options().some(o=>normalize(o.label)===normalize(value)))items.unshift({label:value,value,custom:true});
    menu.replaceChildren();active=-1;input.removeAttribute("aria-activedescendant");
    for(const [i,item] of items.entries()){
      const option=document.createElement("div");option.className="combo-option";option.id=menu.id+"-"+i;
      option.setAttribute("role","option");option.setAttribute("aria-selected","false");
      option.textContent=item.custom?"＋ Eigene Eingabe: "+item.label:item.label;
      if(item.hint){const hint=document.createElement("small");hint.className="combo-source-hint";hint.textContent=item.hint;option.append(hint);}
      option.addEventListener("pointerdown",e=>e.preventDefault());
      option.addEventListener("click",()=>choose(item));menu.append(option);
    }
    if(!items.length||matches.length>80){
      const info=document.createElement("div");info.className="combo-info";
      info.textContent=items.length?"Weitere Treffer: Suche eingrenzen.":strict?"Keine Treffer.":"Keine Vorschläge – eigene Eingabe möglich.";
      menu.append(info);
    }
    menu.hidden=false;input.setAttribute("aria-expanded","true");
  }
  function setActive(index){
    if(!items.length)return;
    active=(index+items.length)%items.length;
    const nodes=menu.querySelectorAll(".combo-option");
    nodes.forEach((n,i)=>n.setAttribute("aria-selected",String(i===active)));
    input.setAttribute("aria-activedescendant",nodes[active].id);
    nodes[active].scrollIntoView({block:"nearest"});
  }
  function restore(){
    if(strict)input.value=source.selectedOptions[0]?.textContent.trim()||committed;
    close();
  }
  const control={close:restore,refresh:()=>{if(!menu.hidden)draw();}};
  controls.push(control);
  input.addEventListener("focus",()=>draw(true));
  input.addEventListener("input",()=>draw());
  input.addEventListener("keydown",event=>{
    if(event.key==="ArrowDown"||event.key==="ArrowUp"){
      event.preventDefault();
      if(menu.hidden)draw(true);
      setActive(active<0?(event.key==="ArrowDown"?0:items.length-1):active+(event.key==="ArrowDown"?1:-1));
    }else if(event.key==="Enter"&&!menu.hidden){
      if(active>=0){event.preventDefault();choose(items[active]);}
      else if(strict){event.preventDefault();if(items.length===1)choose(items[0]);else restore();}
      else{event.preventDefault();close();}
    }else if(event.key==="Escape"){event.preventDefault();restore();}
    else if(event.key==="Tab")restore();
  });
  input.addEventListener("blur",()=>restore());
  toggle.addEventListener("pointerdown",event=>event.preventDefault());
  toggle.addEventListener("click",()=>{if(!menu.hidden)restore();else{input.focus();draw(true);}});
  document.addEventListener("pointerdown",event=>{if(!wrapper.contains(event.target))restore();});
  if(strict){
    source.addEventListener("change",()=>{input.value=source.selectedOptions[0]?.textContent.trim()||"";committed=input.value;});
  }
  return control;
}
const suggestionControls=new Map();
document.querySelectorAll("input[list]").forEach(input=>{
  const list=document.getElementById(input.getAttribute("list"));
  if(!list)return;
  input.removeAttribute("list");
  suggestionControls.set(input.id,enhance(input,list));
});
document.querySelectorAll("select").forEach(select=>{
  if(select.multiple||select.size>1)return;
  const input=document.createElement("input");
  input.type="text";input.value=select.selectedOptions[0]?.textContent.trim()||"";
  input.id=(select.id||"select-"+controls.length)+"-search";
  const label=select.closest("label");
  if(label)label.htmlFor=input.id;
  select.before(input);select.hidden=true;
  enhance(input,select,true);
});
const suggestionRoot=document.getElementById("pet-suggestions");
if(suggestionRoot){
  const breeds=JSON.parse(suggestionRoot.dataset.breeds);
  const species=document.getElementById("field-species");
  const list=document.getElementById("list-breed");
  const refresh=()=>{
    const key=Object.keys(breeds).find(k=>normalize(k)===normalize(species.value.trim()));
    list.replaceChildren(...(key?breeds[key]:[]).map(value=>{const o=document.createElement("option");o.value=value;return o;}));
    suggestionControls.get("field-breed")?.refresh();
  };
  species.addEventListener("input",refresh);
  refresh();
}
const med=document.getElementById("med-fields");
const kind=document.querySelector('[name="kind"]');
if(med&&kind){
  const dateLabel=document.getElementById("record-date-label");
  const ordinary=document.getElementById("ordinary-reminder");
  const extra=document.getElementById("med-reminder");
  const content=document.getElementById("reminder-content");
  const help=document.getElementById("reminder-help");
  const refresh=()=>{
    const medication=kind.value==="med";
    med.hidden=!medication;
    if(dateLabel)dateLabel.textContent=medication?"Datum / Behandlungsbeginn *":kind.value==="vaccine"?"Impfdatum *":"Datum *";
    document.querySelectorAll("[data-record-kinds]").forEach(section=>{
      section.hidden=!section.dataset.recordKinds.split(" ").includes(kind.value)&&section.dataset.keep!=="yes";
    });
    if(content&&ordinary&&extra){
      ordinary.hidden=medication;extra.hidden=!medication;
      (medication?document.getElementById("med-reminder-placeholder"):document.getElementById("ordinary-reminder-placeholder")).append(content);
      help.textContent=medication?"Nur für einen zusätzlichen Termin, etwa eine Nachkontrolle. Die Einnahmeerinnerungen entstehen aus dem Medikamentenplan.":"Bei Impfungen wird ohne separates Erinnerungsdatum das Gültigkeitsende übernommen. Bei zukünftigen Terminen das Termindatum.";
    }
  };
  kind.addEventListener("change",refresh);
  refresh();
  const add=document.getElementById("add-clock");
  add.addEventListener("click",()=>{
    const next=med.querySelector(".clock-field[hidden]");
    if(next){next.hidden=false;next.querySelector("input").focus();}
    if(!med.querySelector(".clock-field[hidden]"))add.hidden=true;
  });
  if(!med.querySelector(".clock-field[hidden]"))add.hidden=true;
}

const primaryMode=document.getElementById("med-mode");
const primaryPlan=document.getElementById("primary-plan");
if(primaryMode&&primaryPlan){
  const refresh=()=>{primaryPlan.hidden=primaryMode.value!=="plan";};
  primaryMode.addEventListener("change",refresh);
  refresh();
}
const extraRoot=document.getElementById("extra-med-fields");
if(extraRoot){
  const cards=Array.from(extraRoot.querySelectorAll("[data-extra-med]"));
  const addMed=document.getElementById("add-med");
  const parentDate=document.querySelector('input[name="day"]');
  const addState=()=>{addMed.hidden=!cards.some(card=>card.hidden);};
  function clearCard(card){
    const type=card.querySelector("[data-entry-kind]");
    if(type){
      card.querySelectorAll("[data-visit-entry]").forEach(section=>section.hidden=false);
      type.disabled=false;
      type.value="vaccine";
      type.dispatchEvent(new Event("change"));
    }
    card.querySelectorAll("input[name],textarea").forEach(input=>{
      if(input.name!=="extra_key")input.value="";
    });
    const mode=card.querySelector("[data-extra-mode]");
    mode.value="given";mode.dispatchEvent(new Event("change",{bubbles:true}));
    const clocks=Array.from(card.querySelectorAll(".clock-field"));
    clocks.forEach((label,i)=>{label.hidden=i>=3;});
    card.querySelector("[data-extra-clock]").hidden=false;
  }
  for(const card of cards){
    const mode=card.querySelector("[data-extra-mode]");
    const type=card.querySelector("[data-entry-kind]");
    if(type){
      const updateFields=()=>{
        const category=type.disabled?"med":type.value;
        card.querySelectorAll("[data-types]").forEach(group=>{
          group.hidden=!group.dataset.types.split(" ").includes(category);
          group.querySelectorAll("input,select").forEach(field=>field.disabled=group.hidden);
        });
        card.querySelector("[data-day-label]").textContent=category==="med"?"Datum / Behandlungsbeginn":
          ["vaccine","worm","parasite"].includes(category)?"Verabreicht am":"Datum";
      };
      type.addEventListener("change",updateFields);
      updateFields();
    }
    const plan=card.querySelector("[data-extra-plan]");
    const more=card.querySelector("[data-extra-clock]");
    const refresh=()=>{plan.hidden=mode.value!=="plan";};
    mode.addEventListener("change",refresh);refresh();
    more.hidden=!card.querySelector(".clock-field[hidden]");
    more.addEventListener("click",()=>{
      const next=card.querySelector(".clock-field[hidden]");
      if(next){next.hidden=false;next.querySelector("input").focus();}
      more.hidden=!card.querySelector(".clock-field[hidden]");
    });
    card.querySelector("[data-remove-med]").addEventListener("click",()=>{
      const id=card.querySelector('input[name$="_id"]').value;
      if(id&&!window.confirm("Dieses Medikament beim Speichern aus dem Eintrag entfernen? Auch seine Gabe-Häkchen werden gelöscht."))return;
      clearCard(card);card.hidden=true;card.disabled=true;addState();
      addMed.focus();
    });
  }
  addMed.addEventListener("click",()=>{
    const card=cards.find(c=>c.hidden);
    if(!card)return;
    clearCard(card);card.querySelector("[data-extra-day]").value=parentDate?.value||"";
    card.hidden=false;card.disabled=false;addState();
    card.querySelector('[data-visit-entry] input[role="combobox"],input[name$="_product"]').focus();
  });
  addState();
}

/* Portable backup controls: fetch permits an accurate completion/error state. */
document.querySelectorAll("form[data-backup]").forEach(form=>{
  const status=document.getElementById("backup-result");
  const button=form.querySelector('button[type="submit"]');
  const caption=button?.querySelector("[data-backup-label]");
  const original=caption?.textContent||"";
  form.addEventListener("submit",async event=>{
    event.preventDefault();
    if(!form.reportValidity()||!button)return;
    const exporting=form.dataset.backup==="export";
    button.disabled=true;
    button.setAttribute("aria-busy","true");
    caption.textContent=exporting?"ZIP wird erstellt …":"Backup wird geprüft und importiert …";
    status.hidden=false;
    status.className="backup-result";
    status.textContent=exporting?"Die Sicherung wird vorbereitet.":"Die Datei wird geprüft. Vorhandene Daten bleiben bei Fehlern erhalten.";
    try{
      const response=await fetch(form.action,{
        method:"POST",body:new FormData(form),credentials:"same-origin",
        headers:{"Accept":"application/json"},cache:"no-store"
      });
      if(!response.ok){
        const data=await response.json().catch(()=>null);
        throw new Error(data?.error||"Serverfehler (HTTP "+response.status+").");
      }
      if(exporting){
        const filename=/filename\*?=(?:UTF-8''|")?([^";]+)/i.exec(response.headers.get("Content-Disposition")||"")?.[1]||
            "petdiary-backup.zip";
        const blob=await response.blob();
        const url=URL.createObjectURL(blob);
        const download=document.createElement("a");
        download.href=url;download.download=decodeURIComponent(filename.replace(/^"|"$/g,""));
        document.body.append(download);download.click();download.remove();
        window.setTimeout(()=>URL.revokeObjectURL(url),60000);
        status.textContent="✅ Sicherung erfolgreich erstellt und der Download gestartet. Bitte Datei sicher aufbewahren.";
      } else {
        const data=await response.json();
        const info=data.imported||{};
        status.textContent="✅ Import erfolgreich: "+info.pets+" Tiere, "+info.records+" Akteneinträge, "+
          info.attachments+" Anhänge, "+info.costs+" Kosteneinträge und "+info.pet_photos+" Profilbilder. Interne Sicherheitskopie: "+
          data.safety_backup+". Die neue Akte ist sofort verfügbar.";
        form.reset();
      }
      status.classList.add("backup-success");
    }catch(error){
      status.classList.add("backup-error");
      status.textContent="❌ "+(error?.message||"Unbekannter Fehler");
    }finally{
      caption.textContent=original;
      button.disabled=false;
      button.removeAttribute("aria-busy");
    }
  });
});

/* Multi-select cost links; filtering never discards selected items of the current pet. */
(function(){
  const picker=document.getElementById("cost-record-picker");
  if(!picker)return;
  const pet=picker.closest("form").querySelector('select[name="pet_id"]');
  const search=document.getElementById("cost-record-search");
  const count=document.getElementById("cost-record-count");
  const options=Array.from(picker.querySelectorAll(".cost-record-option"));
  function refresh(){
    const needle=search.value.trim().toLocaleLowerCase("de");
    let selected=0,visible=0;
    for(const option of options){
      const checkbox=option.querySelector("input");
      const belongs=option.dataset.pet===pet.value;
      checkbox.disabled=!belongs;
      option.hidden=!belongs||(!checkbox.checked&&!option.textContent.toLocaleLowerCase("de").includes(needle));
      if(belongs&&checkbox.checked)selected++;
      if(!option.hidden)visible++;
    }
    count.textContent=selected+" ausgewählt"+(visible?"":" · Keine passenden Akteneinträge");
  }
  pet.addEventListener("change",()=>{search.value="";refresh();});
  search.addEventListener("input",refresh);
  picker.addEventListener("change",refresh);
  refresh();
})();
