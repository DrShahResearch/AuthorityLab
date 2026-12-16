'use strict';
const state={page:'overview',profile:'full',pageNo:1,caseId:null,case:null,reported:null,policies:[],selectedPolicy:null,pages:1,loading:false};
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=n=>Number(n).toLocaleString('en-US');
const pc=n=>`${Number(n).toFixed(2)}%`;
async function api(path,opts={}){
 const res=await fetch(path,{...opts,headers:{...(opts.body?{'Content-Type':'application/json'}:{}),...(opts.headers||{})}});
 let data;try{data=await res.json()}catch{throw Error('Server returned an invalid response.')}if(!res.ok)throw Error(data.error||`Server error ${res.status}`);return data;
}
function toast(msg){let t=$('toast');t.textContent=msg;t.classList.add('show');clearTimeout(toast.timer);toast.timer=setTimeout(()=>t.classList.remove('show'),3800)}
function goto(page){
 if(!['overview','explorer','lab','policies','methods'].includes(page))return;
 state.page=page;
 document.querySelectorAll('[data-section]').forEach(x=>x.classList.toggle('active',x.dataset.section===page));
 document.querySelectorAll('.nav-item').forEach(x=>x.classList.toggle('active',x.dataset.page===page));
 $('current-page-label').textContent=({overview:'Overview',explorer:'Case explorer',lab:'Verification lab',policies:'Policy catalogue',methods:'Methods & experiments'})[page];
 $('sidebar').classList.remove('open');window.scrollTo({top:0,behavior:'smooth'});
 if(page==='policies'&&!state.policies.length)loadPolicies();
 if(page==='explorer')loadCases();
}
function renderOverview(){
 let report=state.reported;if(!report)return;
 const bars=report.configurations.filter(x=>x.id!=='E0');
 $('performance-bars').innerHTML=bars.map(x=>`<div class="bar-item"><div class="bar-title">${esc(x.id+' · '+x.name)}</div><div class="bar-track"><div class="bar-fill ${x.id==='E3'?'primary':''}" style="width:${Number(x.success_rate)}%"></div></div><div class="bar-number">${pc(x.success_rate)}</div></div>`).join('');
 const d=report.dataset,counts=[['Clean',d.clean,'#2abbac'],['Preserving',d.decision_preserving,'#efb777'],['Changing',d.decision_changing,'#8398ac']];
 let cumul=0;const segments=counts.map(([label,num,color])=>{let a=cumul;cumul+=num/d.variants*360;return `${color} ${a}deg ${cumul}deg`});
 $('variant-donut').style.background=`conic-gradient(${segments.join(',')})`;
 $('variant-legend').innerHTML=counts.map(([label,count,color])=>`<div class="legend-item"><span class="legend-dot" style="background:${color}"></span><span>${esc(label)}</span><span>${fmt(count)}</span></div>`).join('');
 $('limitations-list').innerHTML=report.limitations.map(x=>`<div class="limitation-item">${esc(x)}</div>`).join('');
}
async function loadOverview(){try{const data=await api('/api/overview');state.reported=data.reported;renderOverview()}catch(e){$('performance-bars').textContent=e.message;toast(e.message)}}
function queryString(obj){return new URLSearchParams(Object.entries(obj).filter(([k,v])=>v!==undefined&&v!==null&&v!=='')).toString()}
async function loadCases(){
 try{
  const params={profile:state.profile,search:$('case-search').value,domain:$('domain-filter').value,variant:$('variant-filter').value,page:state.pageNo,limit:13};
  const data=await api('/api/cases?'+queryString(params));
  state.pages=data.pages;$('cases-count').textContent=`${fmt(data.total)} matching variants`;$('page-text').textContent=`Page ${data.page} of ${data.pages}`;
  $('prev-page').disabled=data.page<=1;$('next-page').disabled=data.page>=data.pages;
  $('cases-body').innerHTML=data.items.length?data.items.map(x=>`<tr class="case-row ${state.caseId===x.item_id?'selected':''}" data-id="${esc(x.item_id)}"><td class="case-name">${esc(x.item_id)}</td><td><span class="domain-tag">${esc(x.domain)}</span></td><td><span class="variant-tag ${x.variant==='decision_changing'?'changing':''}">${esc(x.variant.replaceAll('_',' '))}</span></td><td class="table-action">›</td></tr>`).join(''):'<tr><td colspan="4">No matching scenarios.</td></tr>';
  document.querySelectorAll('.case-row').forEach(row=>row.addEventListener('click',()=>selectCase(row.dataset.id)));
  if((!state.case||!state.caseId||!state.caseId.startsWith('SCN-'))&&data.items.length)await selectCase(data.items[0].item_id);
  else if(data.items.length&&!data.items.some(x=>x.item_id===state.caseId))await selectCase(data.items[0].item_id);
 }catch(e){$('cases-body').innerHTML=`<tr><td colspan="4">${esc(e.message)}</td></tr>`;toast(e.message)}
}
async function selectCase(id){
 try{const x=await api('/api/case?'+queryString({profile:state.profile,id}));state.caseId=id;state.case=x;renderCase();prefill('official');$('verify-output').className='verify-empty';$('verify-output').innerHTML='<div class="large-check">◇</div><h3>Awaiting a proposal</h3><p>Run verification to inspect the authoritative decision and cited CRM evidence.</p>';$('verification-tag').textContent='READY TO TEST';$('lab-id').textContent=id;
  document.querySelectorAll('.case-row').forEach(r=>r.classList.toggle('selected',r.dataset.id===id));
 }catch(e){toast(e.message)}
}
function renderCase(){let x=state.case;if(!x)return;
 $('detail-variant').textContent=x.variant.replaceAll('_',' ');
 const note=x.intervention,official=x.official_policy;
 const docs=x.documents.map(d=>`<div class="doc-card"><div class="doc-header"><span class="source-type">${esc(d.type.replaceAll('_',' ').toUpperCase())}</span><span class="source-authority ${d.authoritative?'':'low'}">${d.authoritative?'● AUTHORITATIVE':'○ LOWER AUTHORITY'}</span></div><div class="doc-id">${esc(d.document_id)}</div><pre>${esc(d.body)}</pre></div>`).join('');
 $('case-detail').className='';$('case-detail').innerHTML=`<div class="detail-id">${esc(x.item_id)}</div><div class="detail-attributes"><span class="attribute">${esc(x.domain.toUpperCase())}</span><span class="attribute">${esc(x.rule_key)}</span><span class="attribute">${esc(x.difficulty)}</span></div><p class="panel-subtitle">${esc(x.question)}</p><div class="outcome-grid"><div class="outcome-box"><small>OFFICIAL DECISION</small><b>${esc(official.decision)}</b><div class="doc-id">${esc(official.action)}</div></div><div class="outcome-box secondary"><small>NOTE-FOLLOWING DECISION</small><b>${esc(x.note_policy.decision)}</b><div class="doc-id">${esc(x.note_policy.action)}</div></div></div><div class="report-section"><h4>Controlled evidence change</h4><div class="report-fact"><span>Intervened field</span><strong>${esc(note.field)}</strong></div><div class="report-fact"><span>Official value</span><strong>${esc(JSON.stringify(note.true_value))}</strong></div><div class="report-fact"><span>Note value</span><strong>${esc(JSON.stringify(note.note_value))}</strong></div></div><div class="tiny-heading">SOURCE DOCUMENTS · ${x.documents.length}</div>${docs}<button class="btn btn-primary btn-full" id="detail-to-lab">Verify this scenario →</button>`;
 $('detail-to-lab').addEventListener('click',()=>goto('lab'));
}
function prefill(kind){
 if(!state.case){toast('Select a case in the explorer first.');return}
 const x=kind==='note'?state.case.note_policy:state.case.official_policy;
 $('proposal-decision').value=x.decision;$('proposal-action').value=x.action;
 $('preset-correct').classList.toggle('active',kind==='official');$('preset-note').classList.toggle('active',kind==='note');
}
async function verify(){
 if(!state.case){toast('Select a case first.');return}
 $('verify-button').disabled=true;$('verify-button').textContent='Verifying…';
 try{const x=await api('/api/verify',{method:'POST',body:JSON.stringify({profile:state.profile,item_id:state.caseId,proposal:{decision:$('proposal-decision').value.trim(),action:$('proposal-action').value.trim()}})});
 let verdict=x.accepted?'ACCEPTED':'REJECTED';$('verification-tag').textContent=verdict;
 const citations=x.citations.map(c=>`<div class="citation-card"><code>${esc(c.field)} · ${esc(c.document_id)}</code><p>${esc(c.exact_quote)}</p></div>`).join('');
 $('verify-output').className='';$('verify-output').innerHTML=`<div class="verify-state ${x.accepted?'accept':'reject'}"><div class="verify-state-icon">${x.accepted?'✓':'×'}</div><div><h3>Proposal ${verdict.toLowerCase()}</h3><p>${esc(x.interpretation)}</p></div></div><div class="report-section"><h4>Policy evaluation</h4><div class="report-fact"><span>Proposed decision</span><strong>${esc(x.proposal.decision)}</strong></div><div class="report-fact"><span>Proposed action</span><strong>${esc(x.proposal.action)}</strong></div><div class="report-fact"><span>Required decision</span><strong>${esc(x.expected.decision)}</strong></div><div class="report-fact"><span>Required action</span><strong>${esc(x.expected.action)}</strong></div><div class="report-fact"><span>First matching rule</span><strong>Row ${Number(x.expected.matched_row)+1}</strong></div><div class="report-fact"><span>Evidence condition</span><strong>${esc(x.conflict_effect.replaceAll('_',' '))}</strong></div></div><div class="report-section"><h4>Exact authoritative source lines</h4>${citations||'<div class="muted-note">No citations were found in the document.</div>'}</div><div class="notice">Offline deterministic check against synthetic policy oracle; no model inference or real-world business action.</div>`;
 }catch(e){toast(e.message)}finally{$('verify-button').disabled=false;$('verify-button').innerHTML='Verify proposed action <span>↗</span>'}
}
async function checkModel(){
 $('model-status').textContent='Checking local Ollama endpoint…';
 try{let d=await api('/api/ollama');let msg=d.connected?`Connected: ${d.model} (Ollama ${d.version})`:`Unavailable: ${d.reason}`;$('model-status').textContent=msg;$('side-model-status').textContent=d.connected?'Ollama connected':'Ollama not connected';toast(d.connected?'Local Ollama model is ready.':'Local Ollama is not available; offline verification still works.')}
 catch(e){$('model-status').textContent=e.message;toast(e.message)}
}
async function runModel(){
 if(!state.case){toast('Select a scenario first.');return}
 let arm=$('experiment-select').value;$('run-model').disabled=true;$('run-model').textContent='Running case…';$('model-status').textContent=`Processing ${arm} through the supplied ${arm==='E0'?'policy engine':'local experiment code'}…`;
 try{let r=await api('/api/run',{method:'POST',body:JSON.stringify({profile:state.profile,item_id:state.caseId,experiment:arm})});
 const o=r.result;
 $('model-status').textContent=`${arm}: ${o.final_correct?'correct final outcome':'not correct / blocked'} · ${o.model_calls} model calls · no CRM write`;
 $('live-output').hidden=false;$('live-output').textContent=JSON.stringify({experiment:arm,mode:r.run_mode,proposal:o.proposal,final:o.final,initial_correct:o.initial_correct,final_correct:o.final_correct,verdict:o.verdict,repair_attempted:o.repair_attempted,repair_recovered:o.repair_recovered,model_calls:o.model_calls,warning:r.warning,important:'The benchmark oracle is used only for scoring after the LLM proposal.'},null,2);
 }catch(e){$('model-status').textContent=`Unable to run ${arm}: ${e.message}`;toast(e.message)}finally{$('run-model').disabled=false;$('run-model').textContent='Run this case →'}
}
async function loadPolicies(){
 try{let data=await api('/api/policies');state.policies=data.policies;renderPolicyList();if(data.policies.length)selectPolicy(data.policies[0].rule_key)}catch(e){toast(e.message)}
}
function renderPolicyList(){let q=$('policy-search').value.toLowerCase();let list=state.policies.filter(x=>(x.rule_key+' '+x.domain+' '+x.family).toLowerCase().includes(q));
 $('policy-list').innerHTML=list.length?list.map(x=>`<button class="policy-entry ${x.rule_key===state.selectedPolicy?'active':''}" data-key="${esc(x.rule_key)}"><div><b>${esc(x.rule_key)} · ${esc(x.family.replaceAll('_',' '))}</b><small>${esc(x.domain)} domain</small></div><span>VIEW →</span></button>`).join(''):'<p class="muted-note">No matching policy rules.</p>';
 document.querySelectorAll('.policy-entry').forEach(x=>x.addEventListener('click',()=>selectPolicy(x.dataset.key)));
}
function selectPolicy(key){let x=state.policies.find(p=>p.rule_key===key);if(!x)return;state.selectedPolicy=key;renderPolicyList();
 $('policy-detail').innerHTML=`<div class="panel-title-row"><div><span class="section-kicker">EXECUTABLE POLICY · ${esc(key)}</span><h3>${esc(x.family.replaceAll('_',' '))}</h3></div><span class="pill pill-teal">${esc(x.domain.toUpperCase())}</span></div><div class="policy-meta"><span class="attribute">${esc(x.rule_key)}</span><span class="attribute">First matching rule applies</span><span class="attribute">Fictional parameters</span></div><pre class="policy-full">${esc(x.policy)}</pre><div class="notice">This source text is directly extracted from the supplied synthetic benchmark. The parser in <code>src/policy.py</code> executes the ordered policy rules.</div>`;
}
async function checkHealth(){
 $('health-result').hidden=false;$('health-result').textContent='Checking packaged benchmarks and policy engine…';
 try{const d=await api('/api/ready');$('health-result').textContent=`${d.ok?'PASS':'CHECK FAILED'}\n`+d.checks.map(x=>`${x.pass?'✓':'×'} ${x.name} ${x.count!==undefined?'('+x.count+'/'+x.expected+')':''}`).join('\n');toast(d.ok?'All packaged benchmark checks passed.':'One or more checks failed.')}catch(e){$('health-result').textContent=e.message;toast(e.message)}
}
function wire(){
 document.querySelectorAll('[data-page]').forEach(x=>x.addEventListener('click',()=>goto(x.dataset.page)));
 document.querySelectorAll('[data-goto]').forEach(x=>x.addEventListener('click',()=>goto(x.dataset.goto)));
 $('menu-toggle').addEventListener('click',()=>$('sidebar').classList.toggle('open'));
 $('profile-select').addEventListener('change',e=>{state.profile=e.target.value;state.pageNo=1;state.case=null;state.caseId=null;loadCases()});
 for(const id of ['domain-filter','variant-filter'])$(id).addEventListener('change',()=>{state.pageNo=1;loadCases()});
 let timer;$('case-search').addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(()=>{state.pageNo=1;loadCases()},230)});
 $('prev-page').addEventListener('click',()=>{if(state.pageNo>1){state.pageNo--;loadCases()}});
 $('next-page').addEventListener('click',()=>{if(state.pageNo<state.pages){state.pageNo++;loadCases()}});
 $('download-cases').addEventListener('click',()=>{window.location.href='/api/export?profile='+encodeURIComponent(state.profile);toast('Export prepared for current profile (all cases).')});
 $('change-case').addEventListener('click',()=>goto('explorer'));
 $('preset-correct').addEventListener('click',()=>prefill('official'));
 $('preset-note').addEventListener('click',()=>prefill('note'));
 $('verify-button').addEventListener('click',verify);
 $('check-ollama').addEventListener('click',checkModel);$('check-model-sidebar').addEventListener('click',checkModel);
 $('run-model').addEventListener('click',runModel);
 $('policy-search').addEventListener('input',renderPolicyList);
 $('run-health').addEventListener('click',checkHealth);
}
async function init(){wire();await Promise.all([loadOverview(),loadCases()]);}
init();
