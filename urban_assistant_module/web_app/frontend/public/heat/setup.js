(()=>{const E=HeatExperience,SC=HeatScenarioCore,$=s=>document.querySelector(s),prior=E.draft();let selected=prior?.type&&E.type(prior.type)?prior.type:E.types[0].id;let paramValues={...(prior?.parameters||{})};
function localized(v){return typeof v==='object'&&v?(v[E.lang]||''):(v||'');}

/* Three tiers, each visually separated so none compete for attention, per
   the audit's "visually separate operational interventions from
   research-stage options" instruction (and, 2026-10-29, a new middle tier):
     operational    -- validated against reference/independent checks.
     exploratory    -- connected and runnable, but the brief's own evidence
                       bar is lower (e.g. reflective pavement: a statistically-
                       validated but remotely-sensed, non-measured area layer).
                       Never silently grouped with the validated tier.
     researchStage  -- not connected; see unavailableReason.
   Order within each group follows the catalogue's own order (data.js), not
   availability, so existing relative positions are preserved. */
function groupedTypes(){
 const operational=E.types.filter(i=>E.hasModel(i.id)&&!i.exploratory);
 const exploratory=E.types.filter(i=>E.hasModel(i.id)&&i.exploratory);
 const researchStage=E.types.filter(i=>!E.hasModel(i.id));
 return {operational,exploratory,researchStage};
}
function typeOptionHtml(i){
 const connected=E.hasModel(i.id);
 const badgeClass=!connected?'unavailable':i.exploratory?'exploratory':'operational';
 const badgeText=!connected?E.t('modelPending'):i.exploratory?E.t('modelExploratory'):E.t('modelConnected');
 const extraClass=!connected?'research-stage':i.exploratory?'exploratory-stage':'';
 return `<label class="type-option ${extraClass}"><input type="radio" name="type" value="${E.esc(i.id)}" ${i.id===selected?'checked':''}><span class="type-icon"><svg viewBox="0 0 32 36" aria-hidden="true">${E.icons[i.icon]||E.icons.custom}</svg></span><span><strong>${E.esc(i.name[E.lang]||i.id)}</strong><small>${E.esc(i.hint?.[E.lang]||'')}</small><span class="availability ${badgeClass}"><i></i>${E.esc(badgeText)}</span></span></label>`;
}
function render(){
 const opts=$('#typeOptions');
 const {operational,exploratory,researchStage}=groupedTypes();
 let html=`<div class="type-group">${operational.map(typeOptionHtml).join('')}</div>`;
 if(exploratory.length)html+=`<p class="type-group-divider">${E.esc(E.t('exploratoryDivider'))}</p><div class="type-group type-group-exploratory">${exploratory.map(typeOptionHtml).join('')}</div>`;
 if(researchStage.length)html+=`<p class="type-group-divider">${E.esc(E.t('researchStageDivider'))}</p><div class="type-group type-group-research">${researchStage.map(typeOptionHtml).join('')}</div>`;
 opts.innerHTML=html;
 opts.querySelectorAll('input').forEach(i=>i.onchange=()=>{selected=i.value;paramValues={};renderParams();renderSelection();});
 renderParams();renderSelection();
 $('#scenarioName').placeholder=E.lang==='ar'?'مثال: تدخل في منطقة الجامعة':'e.g. University district intervention';
 $('#scenarioNotes').placeholder=E.lang==='ar'?'ما الذي تريد تغييره في هذه المنطقة؟':'What would you like to change in this area?';
}
function renderSelection(){
 const type=E.type(selected),connected=E.hasModel(selected);
 $('#selectedType').textContent=type.name[E.lang];
 const badgeClass=!connected?'unavailable':type.exploratory?'exploratory':'operational';
 $('#selectionState').textContent=!connected?E.t('modelPending'):type.exploratory?E.t('modelExploratory'):E.t('modelConnected');
 $('#selectionState').className='availability '+badgeClass;
 if(!connected){
  const reason=localized(type.unavailableReason)||E.t('selectionPending');
  $('#selectionHelp').innerHTML=`<span class="unavailable-reason">${E.esc(reason)}</span> <a href="/api/docs/SCENARIO_FEASIBILITY.md" target="_blank" rel="noopener">${E.esc(E.t('learnMore'))}</a>`;
 }else if(type.exploratory){
  const reason=localized(type.exploratoryReason)||'';
  $('#selectionHelp').innerHTML=`<span class="exploratory-reason">${E.esc(reason)}</span> <a href="/api/docs/SCENARIO_FEASIBILITY.md" target="_blank" rel="noopener">${E.esc(E.t('learnMore'))}</a>`;
 }else{
  $('#selectionHelp').innerHTML=E.esc(E.t('selectionConnected'));
 }
}

function fieldHtml(p){
 const type=p.type||'number';
 const note=p.help?`<small class="field-note">${E.esc(localized(p.help))}</small>`:'';
 const label=`<label for="parameter-${E.esc(p.key)}">${E.esc(p.label[E.lang])} ${E.esc(localized(p.unit))}</label>`;
 if(type==='checkbox'){
  const checked=(paramValues[p.key]??p.default??false)?'checked':'';
  return `<div class="field field-checkbox"><label for="parameter-${E.esc(p.key)}"><input id="parameter-${E.esc(p.key)}" data-param="${E.esc(p.key)}" data-ptype="checkbox" type="checkbox" ${checked}> ${E.esc(p.label[E.lang])}</label>${note}</div>`;
 }
 if(type==='select'){
  const cur=paramValues[p.key]??p.default??(p.options[0]&&p.options[0].value);
  const opts=(p.options||[]).map(o=>`<option value="${E.esc(o.value)}" ${o.value===cur?'selected':''}>${E.esc(o.label[E.lang]||o.value)}</option>`).join('');
  return `<div class="field">${label}<select id="parameter-${E.esc(p.key)}" data-param="${E.esc(p.key)}" data-ptype="select">${opts}</select>${note}</div>`;
 }
 if(type==='percent-required'){
  const val=paramValues[p.key];
  return `<div class="field field-percent-required"><label for="parameter-${E.esc(p.key)}">${E.esc(p.label[E.lang])} ${E.esc(localized(p.unit))}</label>`
   +`<div class="percent-required-row"><input id="parameter-${E.esc(p.key)}" data-param="${E.esc(p.key)}" data-ptype="number" type="number" min="${E.esc(p.min??0)}" max="${E.esc(p.max??100)}" step="${E.esc(p.step||'any')}" value="${E.esc(val??'')}" required placeholder="${E.lang==='ar'?'مطلوب — لا قيمة افتراضية':'Required -- no default'}">`
   +`<button type="button" class="fill-full-btn" data-fill-full="${E.esc(p.key)}">${E.esc(localized(p.fullOptionLabel)||'100%')}</button></div>${note}</div>`;
 }
 return `<div class="field"><label for="parameter-${E.esc(p.key)}">${E.esc(p.label[E.lang])} ${E.esc(localized(p.unit))}</label><input id="parameter-${E.esc(p.key)}" data-param="${E.esc(p.key)}" data-ptype="number" type="number" ${p.min!=null?`min="${E.esc(p.min)}"`:''} ${p.max!=null?`max="${E.esc(p.max)}"`:''} step="${E.esc(p.step||'any')}" value="${E.esc(paramValues[p.key]??p.default??'')}" required>${note}</div>`;
}

/* ---- Custom (combined) scenario: two explicit component panels ----
   Each panel is a single switch (enable_tree / enable_roof) that governs
   whether its own fields are interactive AND whether they can block
   submission -- a disabled panel's inputs get the `disabled` attribute,
   which (a) visually greys them out, (b) excludes them from native
   `required`/range constraint validation entirely, and (c) still lets
   collect() read their last-typed `.value` via JS (disabled only blocks
   native form submission, not JS property reads) -- this is what lets a
   user uncheck a component, re-check it, and find their number still there,
   per the audit's "preserve the user's entered value when toggling a
   component off/on" instruction, while guaranteeing a disabled component's
   stale value can never reach a submitted run (buildCustomRequestParameters
   zeroes it again regardless, independent of this UI-level disabling). */
function componentPanelHtml(kind,enabled,fieldsHtml,summary){
 // The toggle itself is ALSO a [data-param] (enable_tree/enable_roof) so
 // collect()'s single generic DOM scan picks it up like every other field --
 // without this, collect() never saw enable_tree/enable_roof at all
 // (reproduced live: checking a component and filling its value still
 // raised "enable at least one component", since the saved `parameters`
 // object silently never contained the flag collect() itself was checking).
 return `<fieldset class="component-panel ${enabled?'':'component-disabled'}" data-component="${kind}">
  <label class="component-toggle-row"><span class="component-switch"><input type="checkbox" data-component-toggle="${kind}" data-param="enable_${kind}" data-ptype="checkbox" ${enabled?'checked':''}><i></i></span><span class="component-toggle-label"><strong>${E.esc(E.t('custom'+(kind==='tree'?'Tree':'Roof')+'ComponentLabel'))}</strong><small>${E.esc(summary)}</small></span></label>
  <div class="component-fields">${fieldsHtml}</div>
 </fieldset>`;
}
function renderCustomParams(){
 const defs=E.type('custom').parameters;
 const byKey=Object.fromEntries(defs.map(d=>[d.key,d]));
 const enableTree=!!paramValues.enable_tree,enableRoof=!!paramValues.enable_roof;
 const treeFields=fieldHtml(byKey.tree_increase_pp);
 const roofFields=[fieldHtml(byKey.roof_reflectance_pp),fieldHtml(byKey.treated_fraction_pct),fieldHtml(byKey.data_mode),fieldHtml(byKey.prioritize_hottest_20pct)].join('');
 const treeSummary=enableTree?(Number.isFinite(Number(paramValues.tree_increase_pp))&&paramValues.tree_increase_pp!==''?`+${paramValues.tree_increase_pp} ${E.t('ppUnit')}`:E.t('customAwaitingValue')):E.t('customComponentDisabled');
 const roofSummary=enableRoof?(Number.isFinite(Number(paramValues.roof_reflectance_pp))&&paramValues.roof_reflectance_pp!==''?`+${paramValues.roof_reflectance_pp} ${E.t('ppUnit')}`:E.t('customAwaitingValue')):E.t('customComponentDisabled');
 $('#parameterFields').innerHTML=`<fieldset class="component-panels-wrap"><legend>${E.t('params')}</legend>
  ${componentPanelHtml('tree',enableTree,treeFields,treeSummary)}
  ${componentPanelHtml('roof',enableRoof,roofFields,roofSummary)}
  <p class="field-note component-summary-note">${E.esc(E.t('customPreRunSummaryHint'))}</p>
 </fieldset>`;
 applyComponentDisabling();
 $('#parameterFields').querySelectorAll('[data-component-toggle]').forEach(cb=>cb.onchange=()=>{
  paramValues[cb.dataset.componentToggle==='tree'?'enable_tree':'enable_roof']=cb.checked;
  applyComponentDisabling();
  updateComponentSummaries();
 });
 $('#parameterFields').querySelectorAll('[data-param]').forEach(i=>i.addEventListener('input',()=>{
  const t=i.dataset.ptype;
  paramValues[i.dataset.param]=t==='checkbox'?i.checked:i.value;
  updateComponentSummaries();
 }));
 $('#parameterFields').querySelectorAll('[data-fill-full]').forEach(btn=>btn.onclick=()=>{const key=btn.dataset.fillFull;const inp=$('#parameter-'+CSS.escape(key));if(inp){inp.value=100;paramValues[key]=100;updateComponentSummaries();}});
}
function applyComponentDisabling(){
 const panel=$('#parameterFields');if(!panel)return;
 panel.querySelectorAll('.component-panel').forEach(p=>{
  const kind=p.dataset.component;
  const enabled=!!paramValues[kind==='tree'?'enable_tree':'enable_roof'];
  p.classList.toggle('component-disabled',!enabled);
  p.querySelectorAll('.component-fields [data-param]').forEach(inp=>{inp.disabled=!enabled;});
  p.querySelectorAll('.component-fields .fill-full-btn').forEach(btn=>{btn.disabled=!enabled;});
 });
}
function updateComponentSummaries(){
 const panel=$('#parameterFields');if(!panel)return;
 const treeEl=panel.querySelector('[data-component="tree"] .component-toggle-label small');
 const roofEl=panel.querySelector('[data-component="roof"] .component-toggle-label small');
 const enableTree=!!paramValues.enable_tree,enableRoof=!!paramValues.enable_roof;
 if(treeEl)treeEl.textContent=enableTree?(Number.isFinite(Number(paramValues.tree_increase_pp))&&paramValues.tree_increase_pp!==''?`+${paramValues.tree_increase_pp} ${E.t('ppUnit')}`:E.t('customAwaitingValue')):E.t('customComponentDisabled');
 if(roofEl)roofEl.textContent=enableRoof?(Number.isFinite(Number(paramValues.roof_reflectance_pp))&&paramValues.roof_reflectance_pp!==''?`+${paramValues.roof_reflectance_pp} ${E.t('ppUnit')}`:E.t('customAwaitingValue')):E.t('customComponentDisabled');
}

function unavailableParamsHtml(){
 const type=E.type(selected);
 const reason=localized(type.unavailableReason)||'';
 return `<div class="unavailable-notice"><p class="unavailable-notice-title">${E.esc(E.t('unavailableNoticeTitle'))}</p><p>${E.esc(reason)}</p><a href="/api/docs/SCENARIO_FEASIBILITY.md" target="_blank" rel="noopener">${E.esc(E.t('learnMore'))}</a></div>`;
}

function exploratoryNoticeHtml(type){
 const reason=localized(type.exploratoryReason)||'';
 return `<div class="exploratory-notice"><p class="exploratory-notice-title">${E.esc(E.t('exploratoryNoticeTitle'))}</p><p>${E.esc(reason)}</p><a href="/api/docs/SCENARIO_FEASIBILITY.md" target="_blank" rel="noopener">${E.esc(E.t('learnMore'))}</a></div>`;
}
function renderParams(){
 if(!E.hasModel(selected)){$('#parameterFields').innerHTML=unavailableParamsHtml();return;}
 if(selected==='custom'){renderCustomParams();return;}
 const type=E.type(selected);
 const defs=type?.parameters||[];
 const notice=type?.exploratory?exploratoryNoticeHtml(type):'';
 $('#parameterFields').innerHTML=notice+(defs.length?`<fieldset><legend>${E.t('params')}</legend>${defs.map(fieldHtml).join('')}</fieldset>`:'');
 $('#parameterFields').querySelectorAll('[data-fill-full]').forEach(btn=>btn.onclick=()=>{const key=btn.dataset.fillFull;const inp=$('#parameter-'+CSS.escape(key));if(inp){inp.value=100;paramValues[key]=100;}});
}

if(prior){$('#scenarioName').value=prior.name||'';$('#scenarioNotes').value=prior.notes||'';}

function collect(){
 if(!E.hasModel(selected)){$('#formError').textContent=E.t('unavailableCannotSubmit');return null;}
 if(!$('#scenarioForm').reportValidity())return null;
 const name=$('#scenarioName').value.trim();
 if(!name){$('#formError').textContent=E.t('invalidForm');$('#scenarioName').focus();return null;}
 $('#formError').textContent='';
 const parameters={};
 $('#parameterFields').querySelectorAll('[data-param]').forEach(i=>{
  const t=i.dataset.ptype;
  if(t==='checkbox')parameters[i.dataset.param]=i.checked;
  else if(t==='select')parameters[i.dataset.param]=i.value;
  else parameters[i.dataset.param]=i.value===''?'':Number(i.value);
 });
 if(selected==='custom'){
  // enable_tree/enable_roof are PERSISTED (never deleted) so the panels restore
  // correctly on refresh/language switch/return-from-map -- see
  // scenario-core.js buildCustomRequestParameters for where they are instead
  // stripped and components zeroed, exactly once, at the point a real API
  // request is actually built (never here).
  const problems=SC.validateCustomParamsClient(parameters);
  if(problems.length){
   const p=problems[0];
   if(p.code==='needsOneComponent'){$('#formError').textContent=E.t('customNeedsOneComponent');}
   else if(p.field==='tree_increase_pp'){$('#formError').textContent=E.t('customTreeValueRequired');}
   else if(p.field==='roof_reflectance_pp'){$('#formError').textContent=E.t('customRoofValueRequired');}
   else if(p.field==='treated_fraction_pct'){$('#formError').textContent=E.t('customTreatedFractionRequired');}
   else{$('#formError').textContent=E.t('invalidForm');}
   return null;
  }
 }
 const scope=prior?.scope==='area'?'area':'all';
 const plan={name,type:selected,scope,notes:$('#scenarioNotes').value.trim(),parameters,bounds:scope==='area'?(prior?.bounds||null):null};
 E.save(plan);
 return plan;
}
$('#scenarioForm').onsubmit=e=>{e.preventDefault();if(collect())location.href='simulate.html';};
$('#downloadSetup').onclick=()=>{const plan=collect();if(plan)HeatDownloads.plan(plan);};
document.addEventListener('heat-language',()=>{$('#parameterFields').querySelectorAll('[data-param]').forEach(i=>{const t=i.dataset.ptype;paramValues[i.dataset.param]=t==='checkbox'?i.checked:i.value;});render();});
render();
})();
