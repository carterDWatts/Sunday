'use strict';

// key, label, stored unit, display multiplier, minimum chart span
const scanMetrics = [
 ['lean_mass_lb','Lean mass','lb',1,20], ['total_mass_lb','Total mass','lb',1,20],
 ['fat_mass_lb','Fat mass','lb',1,10], ['body_fat_fraction','Body fat','%',100,10],
 ['bone_mass_lb','Bone mass','lb',1,5], ['visceral_fat_lb','Visceral fat','lb',1,5],
 ['bmd_g_cm2','Bone density','g/cm²',1,0.2], ['visceral_volume_cm3','Visceral volume','cm³',1,100],
 ['tissue_mass_lb','Tissue mass','lb',1,10], ['tissue_fat_pct','Tissue fat','%',1,10],
 ['bmc_g','Bone mineral content','g',1,50], ['area_cm2','Bone area','cm²',1,25],
 ['age_sex_z_percentile','Bone density · age matched','pctile',1,20],
 ['peak_sex_t_percentile','Bone density · peak reference','pctile',1,20],
 ['android_gynoid_ratio','Android / gynoid ratio','',1,0.2],
 ['creatine_g_day','Creatine','g/day',1,2], ['t_score','T-score','',1,2], ['z_score','Z-score','',1,2]
];
const scanRegionNames = {total:'Whole body',arms:'Arms',left_arm:'Left arm',right_arm:'Right arm',
 legs:'Legs',left_leg:'Left leg',right_leg:'Right leg',limbs:'Arms & legs',trunk:'Torso',android:'Android',
 gynoid:'Gynoid',vat:'Visceral region',percentiles:'Percentile ranks',indices:'Lean mass indices',
 rmr:'Resting metabolism',intake:'Scan intake'};
const scanPercentileNames = {bone_density_g_cm2:'Bone density',limb_lmi_kg_m2:'Limb lean mass index',
 total_lmi_kg_m2:'Total lean mass index',total_body_fat_pct:'Body fat',vat_mass_kg:'Visceral fat mass'};
const pairedSections = [['left_arm','right_arm'],['left_leg','right_leg']];
const defaultScanCharts=['total/lean_mass_lb','total/total_mass_lb','total/fat_mass_lb','total/body_fat_fraction'];
const bodySections=['trunk',...pairedSections.flat()];
const sectionMetrics=scanMetrics.filter(([key])=>['lean_mass_lb','fat_mass_lb','body_fat_fraction'].includes(key));
const sectionChartIds=new Set(bodySections.flatMap(section=>sectionMetrics.map(([key])=>section+'/'+key)));
let comparisonScanId = null, comparisonMetric = 'lean_mass_lb';
function scanLabel(key) {
 return scanRegionNames[scanRegion(key)] || scanPercentileNames[key] || String(key).replace(/[_-]/g,' ').replace(/^./,c=>c.toUpperCase());
}
function scanRegion(key) {
 return ({torso:'trunk',l_arm:'left_arm',r_arm:'right_arm',l_leg:'left_leg',r_leg:'right_leg'})[key] || key;
}
function scanMass(lb, kg) {
 return Number.isFinite(lb) ? lb : Number.isFinite(kg) ? kg*2.2046226218488 : null;
}
function scanMeasurements(scan) {
 const groups = new Map(), mcp = scan.dxa?.mcp || {}, api = scan.dxa?.api || {};
 function add(group, spec, value) {
  if (!spec || !Number.isFinite(value)) return;
  if (!groups.has(group)) groups.set(group,new Map());
  groups.get(group).set(spec[0],{spec,value});
 }
 function known(group,key,value) { add(group,scanMetrics.find(m=>m[0]===key),value); }
 function regionData(key, value) {
  if (!value || typeof value !== 'object') return;
  const region=scanRegion(key);
  for (const field of ['lean_mass','fat_mass','total_mass','bone_mass','tissue_mass'])
   known(region,field+'_lb',scanMass(value[field]?.lb,value[field]?.kg ?? value[field+'_kg']));
  if (Number.isFinite(value.region_fat_pct)) known(region,'body_fat_fraction',value.region_fat_pct/100);
  known(region,'tissue_fat_pct',value.tissue_fat_pct);
  known(region,'bmd_g_cm2',value.bmd_g_cm2 ?? value.bone_mineral_density);
  known(region,'area_cm2',value.area_cm2 ?? value.bone_area_cm2);
  known(region,'bmc_g',value.bmc_g ?? value.bone_mineral_content_g);
  known(region,'age_sex_z_percentile',value.age_sex_z_percentile);
  known(region,'peak_sex_t_percentile',value.peak_sex_t_percentile);
  known(region,'t_score',value.t_score);known(region,'z_score',value.z_score);
 }
 const report = scan.dxa?.report_measurements || {};
 Object.entries(report.bone_density || {}).forEach(([k,v])=>regionData(k,v));
 known('total','android_gynoid_ratio',report.android_gynoid_ratio);
 add('rmr',['report_rmr','Report estimate','cal/day',1,200],report.rmr_kcal_day);
 for (const section of [api.composition,api['bone-density']]) {
  regionData('total',section?.total);
  Object.entries(section?.regions || {}).forEach(([k,v])=>regionData(k,v));
 }
 for (const section of [mcp.composition,mcp.bone_density])
  Object.entries(section || {}).forEach(([k,v])=>regionData(k,v));
 known('total','android_gynoid_ratio',mcp.composition?.android_gynoid_ratio ?? api.composition?.android_gynoid_ratio);
 known('total','visceral_fat_lb',scanMass(mcp.visceral_fat?.vat_mass?.lb,mcp.visceral_fat?.vat_mass?.kg ?? api['visceral-fat']?.vat_mass_kg));
 known('total','visceral_volume_cm3',mcp.visceral_fat?.vat_volume?.cm3 ?? api['visceral-fat']?.vat_volume_cm3);
 // A corrected summary takes precedence for whole-body charts only.
 scanMetrics.forEach(spec=>add('total',spec,scan[spec[0]]));
 for (const source of [mcp.percentiles,api.percentiles]) {
  for (const [key,result] of Object.entries(source?.metrics || {})) {
   if (!result) continue;
   add('percentiles',[key,scanLabel(key),'pctile',1,20],result.percentile);
   if (key.endsWith('_lmi_kg_m2')) add('indices',[key,scanLabel(key),'kg/m²',1,2],result.value);
  }
 }
 for (const item of api.rmr?.estimates || []) {
  if (item?.formula) add('rmr',[item.formula,item.formula,'cal/day',1,200],item.kcal_per_day);
 }
 const intake=api['scan-info']?.patient_intake;
 if (intake) {
  add('intake',['height_cm','Height',metricUnits()?'cm':'in',metricUnits()?1:1/2.54,metricUnits()?10:4],intake.height_cm);
  add('intake',['weight_lb','Intake weight','lb',1,20],scanMass(null,intake.weight_kg));
 }
 return groups;
}
function scanDisplay(spec,value) {
 const mass=spec[2]==='lb';
 return {value:mass?weightValue(value):value*spec[3],unit:mass?weightUnit():spec[2]};
}
function scanValueText(value,unit) {
 const n=unit==='g/cm²'?value.toLocaleString(undefined,{maximumFractionDigits:3}):unit==='cal/day'?foodNumber(value,'calories'):num(value);
 return n+(unit==='%'?'%':unit?' '+unit:'');
}
function scanGroups(measurements) {
 const groups=new Set(measurements.flatMap(m=>[...m.keys()]));
 return [...new Set([...Object.keys(scanRegionNames),...groups])].filter(k=>groups.has(k));
}
function sectionMetricLabel([,label,unit]) {return label+(unit==='%'?' %':'')}
function regionalComparison(rows) {
 const regions = groups => scanGroups([groups]).filter(key=>!['total','percentiles','rmr','indices','intake'].includes(key));
 const candidates = rows.filter(r=>regions(r.groups).length>1)
  .sort((a,b)=>b.scan.day.localeCompare(a.scan.day)||(b.scan.time_text||'').localeCompare(a.scan.time_text||''));
 if (!candidates.length) return '';
 const row=candidates.find(r=>r.scan.id===comparisonScanId) || candidates[0];
 const regionKeys=regions(row.groups);
 const measures=scanMetrics.filter(([key])=>regionKeys.filter(r=>row.groups.get(r).has(key)).length>1);
 if (!measures.length) return '';
 const spec=measures.find(([key])=>key===comparisonMetric) || measures[0];
 const values=regionKeys.filter(k=>row.groups.get(k).has(spec[0])).map(k=>{
  const reading=scanDisplay(spec,row.groups.get(k).get(spec[0]).value);
  return {region:k,...reading};
 });
 const numbers=values.map(v=>v.value), min=Math.min(0,...numbers),span=Math.max(0,...numbers)-min || 1;
 const position=value=>100*(value-min)/span;
 const dateText=s=>new Date(s.day+'T12:00:00').toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric'})+(s.time_text?' · '+s.time_text:'');
 return `<details class="body-regions"><summary>By section</summary><header><select aria-label="Section measurement" data-compare-metric>${measures.map(metric=>`<option value="${E(metric[0])}" ${metric===spec?'selected':''}>${E(sectionMetricLabel(metric))}</option>`).join('')}</select>
 ${candidates.length>1?`<select aria-label="Scan to compare sections" data-compare-scan>${candidates.map(r=>`<option value="${E(r.scan.id)}" ${r===row?'selected':''}>${E(dateText(r.scan))}</option>`).join('')}</select>`:`<span>${E(dateText(row.scan))}</span>`}</header>
 <ul>${values.map(v=>`<li><button type="button" data-scan-region="${E(v.region)}" data-region-metric="${E(spec[0])}" aria-label="${E(scanLabel(v.region)+', '+scanValueText(v.value,v.unit)+', view trends')}"><span>${E(scanLabel(v.region))}</span><span>${E(scanValueText(v.value,v.unit))}</span><svg aria-hidden="true" height="3"><rect width="100%" height="3" rx="1.5" fill="var(--line)"/><rect x="${Math.min(position(0),position(v.value))}%" width="${100*Math.abs(v.value)/span}%" height="3" rx="1.5" fill="var(--chart-accent)"/></svg></button></li>`).join('')}</ul></details>`;
}
function scanChartCatalogue() {
 const rows=data.scans.map(scan=>({scan,groups:scanMeasurements(scan)}))
  .sort((a,b)=>a.scan.day.localeCompare(b.scan.day)||(a.scan.time_text||'').localeCompare(b.scan.time_text||''));
 const charts=new Map(),sectionDates=[];
 rows.forEach(({scan,groups})=>{
  const date=scanDate(scan),slot=sectionDates.length;
  if (bodySections.some(section=>sectionMetrics.some(([key])=>groups.get(section)?.has(key)))) sectionDates.push(date);
  for (const [group,metrics] of groups) for (const [key,{spec,value}] of metrics) {
   const id=group+'/'+key;
   if (!charts.has(id)) {
    const layout={title:group==='total'?spec[1]:scanLabel(group)+' · '+spec[1]};
    if (sectionChartIds.has(id)) {
     layout.title=scanLabel(group)+' '+sectionMetricLabel(spec).toLowerCase();
     layout.dates=sectionDates;
    }
    charts.set(id,{id,group,spec,points:[],layout});
   }
   const chart=charts.get(id);
   chart.points.push(chart.layout.dates?{...date,slot,value}:{...date,value});
  }
 });
 // Matched axes keep left and right comparable even when only one side is pinned.
 for (const pair of pairedSections) {
  for (const spec of sectionMetrics) {
   const sides=pair.map(side=>charts.get(side+'/'+spec[0])).filter(Boolean);
   if (!sides.length) continue;
   const values=sides.flatMap(chart=>chart.points.map(p=>scanDisplay(spec,p.value).value));
   const span=spec[2]==='lb'?weightValue(pair[0]==='left_arm'?4:10):spec[4];
   const scale=scanChartScale(values,spec[0],span);
   for (const chart of sides) chart.layout.scale=scale;
  }
 }
 return {charts,rows};
}
function scanChartPreferenceKey(){return 'sunday-body-charts:'+data.account.id}
function chosenScanCharts(charts) {
 const saved=readLocalJSON(scanChartPreferenceKey());
 if (Array.isArray(saved)) return new Set(saved.filter(id=>typeof id==='string').map(id=>id.replace(/^torso\//,'trunk/')));
 const defaults=defaultScanCharts.filter(id=>charts.has(id));
 return new Set(defaults.length?defaults:[...charts.keys()].slice(0,1));
}
function drawScanChart(chart) {return scanMetricChart(chart.spec,chart.points,chart.layout)}
function scanChartsView() {
 if (!data.scans.length) return '';
 const {charts,rows}=scanChartCatalogue();
 if (!charts.size) return '';
 const selected=[...chosenScanCharts(charts)].filter(id=>charts.has(id));
 return `<div class="body-measurements"><section class="body-trends"><header class="scan-toolbar"><h2>Scan trends</h2>
 <button type="button" class="text-btn" data-edit-charts>Edit charts</button>
 <button type="button" class="text-btn scan-jump" data-scan-jump>Scan records ↓</button></header>
 <div class="scan-chart-grid">${selected.map(id=>drawScanChart(charts.get(id))).join('')}</div></section>
 ${regionalComparison(rows)}</div>`;
}
function editScanCharts() {
 const {charts,rows}=scanChartCatalogue(), selected=chosenScanCharts(charts), account=data.account.id;
 const other=[...charts.values()].filter(chart=>!defaultScanCharts.includes(chart.id)&&!sectionChartIds.has(chart.id));
 const groups=scanGroups(rows.map(r=>r.groups)).filter(group=>other.some(chart=>chart.group===group));
 function checkbox(chart,label='') {
  return `<input type="checkbox" value="${E(chart.id)}" ${selected.has(chart.id)?'checked':''} ${label?'aria-label="'+E(label)+'"':''}>`;
 }
 function options(items) {
  return items.map(chart=>`<label>${checkbox(chart)}<span>${E(chart.spec[1])}</span></label>`).join('');
 }
 const whole=defaultScanCharts.map(id=>charts.get(id)).filter(Boolean);
 const sections=bodySections.filter(section=>sectionMetrics.some(([key])=>charts.has(section+'/'+key)));
 function sectionRow(section) {
  const cells=sectionMetrics.map(([key])=>{
   const chart=charts.get(section+'/'+key);
   return chart?`<td><label>${checkbox(chart,chart.layout.title)}</label></td>`:'<td aria-label="Unavailable">–</td>';
  });
  return `<tr><th scope="row">${E(scanLabel(section))}</th>${cells.join('')}</tr>`;
 }
 const dialog=$('#modal');
 dialog.classList.remove('navigation-drawer','template-sheet');
 setDialogContent(dialog,`<div class="scan-editor"><header><button type="button" class="text-btn" data-action="close">Cancel</button>
 <h2 id="modal-title" tabindex="-1" autofocus>Edit charts</h2><button type="button" class="text-btn" data-save-charts>Done</button></header>
 <div class="scan-editor-options">
 ${whole.length?`<fieldset><legend>Whole body</legend><div class="scan-choices">${options(whole)}</div></fieldset>`:''}
 ${sections.length?`<table class="scan-sections" aria-label="Sections">
 <thead><tr><th scope="col">Sections</th>${sectionMetrics.map(spec=>`<th scope="col">${E(sectionMetricLabel(spec))}</th>`).join('')}</tr></thead>
 <tbody>${sections.map(sectionRow).join('')}</tbody></table>`:''}
 ${groups.length?`<details><summary>More measurements</summary><select aria-label="Measurement group">${groups.map(group=>`<option value="${E(group)}">${E(scanLabel(group))}</option>`).join('')}</select>
 <div class="scan-choices extra-scan-choices"></div></details>`:''}</div></div>`);
 const editor=dialog.querySelector('.scan-editor'),groupPicker=editor.querySelector('select');
 if (groupPicker) {
  const fill=()=>{editor.querySelector('.extra-scan-choices').innerHTML=options(other.filter(chart=>chart.group===groupPicker.value));};
  groupPicker.onchange=fill;fill();
 }
 editor.addEventListener('change',event=>{
  if (event.target.type!=='checkbox') return;
  if (event.target.checked) selected.add(event.target.value);else selected.delete(event.target.value);
 });
 editor.querySelector('[data-save-charts]').onclick=()=>{
  if (data?.account?.id!==account) {closeDialog(dialog);return;}
  try {localStorage.setItem(scanChartPreferenceKey(),JSON.stringify([...selected]));}
  catch {toast('Chart selection could not be saved.',true);return;}
  closeDialog(dialog);updateScanCharts();
  $('[data-edit-charts]')?.focus({preventScroll:true});
 };
 showDialog(dialog);
}
function scanDate(scan) {return {day:scan.day,time_text:scan.time_text || ''};}
function scanChartScale(values,key,span) {
 const spec=scanMetrics.find(m=>m[0]===key),lo=Math.min(...values),hi=Math.max(...values);
 const minimum=span ?? (spec?.[2]==='lb'?weightValue(spec[4]):spec?.[4] ?? 10);
 const padding=Math.max((minimum-(hi-lo))/2,(hi-lo)*0.15);
 const rough=Math.max(minimum,hi-lo+padding*2)/3;
 const power=10**Math.floor(Math.log10(rough)),step=[1,2,2.5,5,10].map(n=>n*power).find(n=>n>=rough);
 const lower=Math.floor((lo-padding)/step)*step,min=lo>=0?Math.max(0,lower):lower;
 return {min,max:Math.max(min+Math.ceil(minimum/step)*step,Math.ceil((hi+padding)/step)*step),step};
}
function scanPointText(p) {
 const date=new Date(p.day+'T12:00:00').toLocaleDateString('en-US',{weekday:'short',month:'short',day:'numeric',year:'numeric'});
 return [date,p.time,scanValueText(p.value,p.unit)].filter(Boolean).join(' · ');
}
function scanReadout(p) {
 const shortDate=new Date(p.day+'T12:00:00').toLocaleDateString('en-US',{month:'short',day:'numeric'});
 return `<span aria-hidden="true">${E(scanValueText(p.value,p.unit))}</span><small aria-hidden="true">${E(shortDate)}</small><span class="scan-access-date">${E(scanPointText(p))}</span>`;
}
function scanMetricChart(spec, sourceRows, layout={}) {
 const key=spec[0],label=layout.title || spec[1];
 const rows=(sourceRows || data.scans.filter(s=>Number.isFinite(s[key])).map(s=>({...scanDate(s),value:s[key]})))
  .slice().sort((a,b)=>a.day.localeCompare(b.day)||a.time_text.localeCompare(b.time_text));
 if (!rows.length) return `<section class="scan-chart"><h2>${E(label)}</h2><p class="muted">No measurements yet.</p></section>`;
 const values=rows.map(s=>scanDisplay(spec,s.value).value),unit=scanDisplay(spec,0).unit;
 const {min,max}=layout.scale || scanChartScale(values,key,spec[2]==='lb'?weightValue(spec[4]):spec[4]);
 const W=208,H=82,L=36,R=7,T=8,B=17;
 const y=v=>T+(max-v)/(max-min)*(H-T-B);
 const timeline=layout.dates || rows;
 const x=slot=>L+(timeline.length===1?0.5:slot/(timeline.length-1))*(W-L-R);
 const points=rows.map((r,i)=>({day:r.day,time:r.time_text,value:values[i],unit,
  x:x(r.slot??i),y:y(values[i])}));
 const segments=[];
 points.forEach((p,i)=>{
  const gap=i===0 || (layout.dates && rows[i].slot!==rows[i-1].slot+1);
  if (gap) segments.push([]);
  segments.at(-1).push(p.x+','+p.y);
 });
 const grid=[min,(min+max)/2,max].map(v=>`<line x1="${L}" x2="${W-R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/><text x="${L-5}" y="${y(v)+3}" text-anchor="end">${num(v)}</text>`).join('');
 const dates=[...new Set([0,timeline.length-1])].map(i=>`<text x="${x(i)}" y="${H-1}" text-anchor="${timeline.length===1?'middle':i?'end':'start'}">${E(timeline[i].day.slice(5).replace('-','/'))}</text>`).join('');
 const latest=points.at(-1);
 return `<section class="scan-chart"><h2>${E(label)}</h2><output class="scan-readout" aria-live="polite">${scanReadout(latest)}</output><svg data-chart="scan" data-points="${E(JSON.stringify(points))}" tabindex="0" viewBox="0 0 ${W} ${H}" role="img" aria-label="${E(layout.description || label)} by scan date. ${E(scanPointText(latest))}">${grid}${segments.map(segment=>`<polyline fill="none" stroke="var(--chart-accent)" stroke-width="2" points="${segment.join(' ')}"/>`).join('')}${points.map(p=>`<circle cx="${p.x}" cy="${p.y}" r="3.5" fill="var(--chart-accent)"><title>${E(scanPointText(p))}</title></circle>`).join('')}${dates}</svg></section>`;
}
function scanPairs(entries) {
 return `<dl class="body-values">${entries.map(([label,value])=>`<div><dt>${E(label)}</dt><dd>${E(value)}</dd></div>`).join('')}</dl>`;
}
function scanSourceTree(value) {
 if (value==null || typeof value!=='object') return E(value ?? '—');
 const entries=Object.entries(value), scalars=[], children=[];
 for (const [key,v] of entries) {
  const sourceNames={bone_density_g_cm2:'Bone density (g/cm²)',limb_lmi_kg_m2:'Limb lean mass index (kg/m²)',
   total_lmi_kg_m2:'Total lean mass index (kg/m²)',vat_mass_kg:'Visceral fat mass (kg)',total_body_fat_pct:'Body fat (%)'};
  const label=Array.isArray(value)?String(Number(key)+1):sourceNames[key] || scanLabel(key);
  if (v && typeof v==='object') children.push(`<details class="scan-source-branch"><summary>${E(label)}</summary>${scanSourceTree(v)}</details>`);
  else scalars.push([label,v ?? '—']);
 }
 return (scalars.length?scanPairs(scalars):'')+children.join('');
}
function scanRecordContent(scan) {
 const groups=scanMeasurements(scan);
 const groupValues=g=>scanPairs([...groups.get(g).values()].map(({spec,value})=>{
  const display=scanDisplay(spec,value);return [spec[1],scanValueText(display.value,display.unit)];
 }));
 const others=scanGroups([groups]).filter(g=>g!=='total');
 const notes=[['Notes',scan.notes],['Creatine changes',scan.creatine_changes],['Food / hydration',scan.food_hydration],['Recent exercise',scan.recent_exercise]].filter(([,v])=>v);
 const api=scan.dxa?.api || {}, mcp=scan.dxa?.mcp || {};
 const percentiles=api.percentiles || mcp.percentiles;
 const sources=[['BodySpec measurements',mcp],['BodySpec API measurements',api]].filter(([,v])=>Object.keys(v).length);
 return `${(scan.dxa?.reports || []).filter(r=>r.page_count>0).map(r=>`<button type="button" class="body-report-link" data-scan-pdf="${E(r.attachment_id)}" data-scan-id="${E(scan.id)}">Original report <span>${r.page_count} pages ›</span></button>`).join('')}
 ${groups.has('total')?groupValues('total'):''}
 ${others.map(g=>`<details class="scan-record-group"><summary>${E(scanLabel(g))}</summary>${groupValues(g)}</details>`).join('')}
 ${percentiles?.params || percentiles?.metrics?`<details class="scan-record-group"><summary>Percentile references</summary>${scanSourceTree({comparison_group:percentiles.params,measurements:percentiles.metrics})}</details>`:''}
 ${api['scan-info']?`<details class="scan-record-group"><summary>Scan information</summary>${scanSourceTree(api['scan-info'])}</details>`:''}
 ${notes.length?scanPairs(notes):''}
 ${sources.length?`<details class="scan-record-group"><summary>Source data</summary>${sources.map(([title,source])=>`<details class="scan-source-branch"><summary>${E(title)}</summary>${scanSourceTree(source)}</details>`).join('')}</details>`:''}`;
}
function bodyScansView() {
 const scans=[...data.scans].sort((a,b)=>b.day.localeCompare(a.day)||(b.time_text||'').localeCompare(a.time_text||''));
 function record(scan) {
  const date=new Date(scan.day+'T12:00:00').toLocaleDateString('en-US',{weekday:'short',month:'short',day:'numeric',year:'numeric'});
  const context=[scan.location,scan.time_text].filter(Boolean).join(' · ');
  return `<details class="body-scan" data-record-id="${E(scan.id)}"><summary aria-label="${E(['Scan on '+date,context].filter(Boolean).join(', '))}"><span><strong>${E(date)}</strong><small>${E(context)}</small></span><span aria-hidden="true">+</span></summary><div class="scan-content"></div></details>`;
 }
 return scans.length?`<section class="body-scans" id="scan-records"><h2>Scan records</h2>${scans.map(record).join('')}</section>`:'<p class="muted">No body scans recorded.</p>';
}
function showScanReport(button) {
 const scan=data.scans.find(s=>s.id===button.dataset.scanId);
 const report=scan?.dxa?.reports.find(r=>r.attachment_id===button.dataset.scanPdf);
 if (!report) return;
 const dialog=$('#modal');
 modal('Original report',`<div class="scan-report-view"><div class="report-page-tools">
 <button type="button" class="text-btn" data-report-prev aria-label="Previous page">‹</button><output aria-live="polite"></output><button type="button" class="text-btn" data-report-next aria-label="Next page">›</button>
 <button type="button" class="text-btn report-zoom" aria-pressed="false">Zoom in</button></div>
 <div class="report-page-image"><img alt=""></div><p class="muted report-error" role="status" hidden>Page unavailable. Reopen the report to retry.</p></div>`);
 const host=dialog.querySelector('.scan-report-view'),image=host.querySelector('img');
 const prev=host.querySelector('[data-report-prev]'),next=host.querySelector('[data-report-next]'),zoom=host.querySelector('.report-zoom');
 let page=1;
 function display() {
  host.querySelector('output').textContent=page+' / '+report.page_count;
  prev.disabled=page===1;next.disabled=page===report.page_count;
  image.alt='Scan report, page '+page;image.hidden=false;host.querySelector('.report-error').hidden=true;
  image.src='/api/chat/attachment?id='+encodeURIComponent(report.attachment_id)+'&page='+page;
  image.parentElement.scrollTo(0,0);
 }
 image.onerror=()=>{image.hidden=true;host.querySelector('.report-error').hidden=false;};
 prev.onclick=()=>{if(page>1){page--;display();}};
 next.onclick=()=>{if(page<report.page_count){page++;display();}};
 zoom.onclick=()=>{const enlarged=host.classList.toggle('enlarged');zoom.setAttribute('aria-pressed',String(enlarged));zoom.textContent=enlarged?'Zoom out':'Zoom in';};
 display();
}
document.addEventListener('toggle',event=>{
 const record=event.target;
 if (!record.matches('details[data-record-id]') || !record.open) return;
 const content=record.querySelector('.scan-content'),scan=data.scans.find(s=>s.id===record.dataset.recordId);
 if (scan && !content.hasChildNodes()) content.innerHTML=scanRecordContent(scan);
},true);
function updateScanCharts() {
 const container=$('.body-measurements');
 if (!container) return;
 const expanded=container.querySelector('.body-regions')?.open;
 withStableScroll(()=>{
  container.outerHTML=scanChartsView();
  if (expanded && $('.body-regions')) $('.body-regions').open=true;
 });
}
document.addEventListener('change',event=>{
 if (event.target.matches('[data-compare-metric]')) {comparisonMetric=event.target.value;updateScanCharts();$('[data-compare-metric]')?.focus({preventScroll:true});}
 if (event.target.matches('[data-compare-scan]')) {comparisonScanId=event.target.value;updateScanCharts();$('[data-compare-scan]')?.focus({preventScroll:true});}
});
document.addEventListener('click',event=>{
 if (event.target.closest('[data-edit-charts]')) {editScanCharts();return;}
 const pdf=event.target.closest('[data-scan-pdf]');
 if (pdf) {showScanReport(pdf);return;}
 if (event.target.closest('[data-scan-jump]')) {$('#scan-records')?.scrollIntoView({block:'start'});return;}
 const region=event.target.closest('[data-scan-region]');
 if (region) {
  const chart=scanChartCatalogue().charts.get(region.dataset.scanRegion+'/'+region.dataset.regionMetric);
  if (chart) modal(scanLabel(chart.group),`<div class="body-trends scan-preview">${scanMetricChart(chart.spec,chart.points,{...chart.layout,title:chart.spec[1],description:chart.layout.title})}</div>`);
 }
});
