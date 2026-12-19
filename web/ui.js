const $ = id => document.getElementById(id)
const dialog = document.querySelector('dialog')
const esc = v => String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const date = s => s ? new Date(s).toLocaleString('en-IN',{timeZone:'Asia/Kolkata',day:'numeric',month:'short',hour:'numeric',minute:'2-digit'}) : 'Never'
const options = values => values.map(v=>`<option>${esc(v)}</option>`).join('')
let data, page='Overview', timer, revision=0
let overviewAnimated=false, prevCounts=null, lastRenderedPage=''

async function request(path, body) {
  const response = await fetch(path,body===undefined?{}:{
    method:'POST',headers:{'X-Tracker':'1','Content-Type':body instanceof File?'text/csv':'application/json'},
    body:body instanceof File?body:JSON.stringify(body)
  })
  const value = await response.json()
  if(!response.ok) throw Error(typeof value.detail==='string'?value.detail:'Check your entries and try again.')
  return value
}
function toast(message){
  $('toast').textContent=message
  $('toast').hidden=false
  clearTimeout(timer)
  timer=setTimeout(()=>$('toast').hidden=true,3800)
}
async function refresh(){
  const id=++revision
  try{
    const next=await request('/state')
    if(id!==revision)return
    data=next
    for(const id of ['add','import','settings'])$(id).disabled=false
    $('error').textContent=data.error
    const owner=$('owner').value
    $('owner').innerHTML='<option value="">All owners</option>'+options(owners())
    $('owner').value=owners().includes(owner)?owner:''
    render()
  }catch(e){$('error').textContent='Could not refresh. Check the server connection. '+e.message}
}
const owners=()=>[...new Set(data.leads.map(l=>l.owner))].sort()
const group=(result,items=data.leads)=>items.filter(l=>!result||l.result===result)
function go(target,filter='',owner=''){
  if(!data)return
  page=target
  if(typeof location!=='undefined')history.replaceState(null,'','#'+target.toLowerCase())
  $('result').value=filter
  $('search').value=''
  $('owner').value=owner
  render()
}
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>go(b.dataset.page))
const icons=['M4 20v-3a4 4 0 014-4h5a4 4 0 014 4v3 M10 3a4 4 0 100 8 4 4 0 100-8 M17 4q6 3 0 6 M19 13q3 1 3 6',
'M12 3L2 21H22Z M12 9v5 M12 17v1','M21 12a9 9 0 11-18 0 9 9 0 1118 0 M12 6v6l4 2','M21 12a9 9 0 11-18 0 9 9 0 1118 0 M8 12l3 3 6-6']
const tagIcon={
  Overdue:'<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>',
  'On track':'<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="20 6 9 17 4 12"/></svg>',
  Closed:'<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="5" rx="1"/><path d="M4 9v10a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1V9"/></svg>'
}
function metrics(){
  const late=group('Overdue'), onTrack=group('On track'), closed=group('Closed')
  const counts=['','Overdue','On track','Closed'].map(r=>group(r).length)
  const notes=[`${data.leads.length-closed.length} active opportunities`,`${late.filter(l=>!l.last_contacted_at).length} never contacted`,`Within ${data.hours} hours`,`${closed.filter(l=>l.status==='Won').length} won · ${closed.filter(l=>l.status==='Lost').length} lost`]
  const enterCls=overviewAnimated?'':' stat-enter'
  const barCls=overviewAnimated?'':' bar-grow'
  const total=Math.max(1,data.leads.length)
  const cards='<div class="grid">'+['','Overdue','On track','Closed'].map((r,i)=>`<button class="stat card${enterCls}" style="--d:${i*65}ms" data-filter="${r}">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round" aria-hidden="true"><path d="${icons[i]}"/></svg>
    ${r||'Total leads'}<b>${counts[i]}</b><em>${notes[i]}</em></button>`).join('')+'</div>'
  const strip=`<div class="health-strip" aria-label="Pipeline distribution">
    <div class="health-track" role="img" aria-label="Overdue ${late.length}, On track ${onTrack.length}, Closed ${closed.length}">
      ${late.length?`<div class="health-seg health-seg--overdue${barCls}" style="flex:${late.length} 0 0%"></div>`:''}
      ${onTrack.length?`<div class="health-seg health-seg--ontrack${barCls}" style="flex:${onTrack.length} 0 0%"></div>`:''}
      ${closed.length?`<div class="health-seg health-seg--closed${barCls}" style="flex:${closed.length} 0 0%"></div>`:''}
    </div>
    <div class="health-legend">
      <span><i class="dot-swatch dot-swatch--overdue" aria-hidden="true"></i>Overdue: <strong>${late.length}</strong> (${Math.round(100*late.length/total)}%)</span>
      <span><i class="dot-swatch dot-swatch--ontrack" aria-hidden="true"></i>On track: <strong>${onTrack.length}</strong> (${Math.round(100*onTrack.length/total)}%)</span>
      <span><i class="dot-swatch dot-swatch--closed" aria-hidden="true"></i>Closed: <strong>${closed.length}</strong> (${Math.round(100*closed.length/total)}%)</span>
    </div>
  </div>`
  return cards+strip
}
function applyCountUps(){
  if(page!=='Overview')return
  const bs=[...document.querySelectorAll('#summary .stat b')]
  const nextCounts=bs.map(b=>Number(b.textContent))
  if(window.RelayMotion){
    bs.forEach((b,i)=>{
      const to=nextCounts[i]
      if(!overviewAnimated){
        window.RelayMotion.animateCount(b,0,to,580)
      }else if(prevCounts&&prevCounts[i]!==to){
        window.RelayMotion.animateCount(b,prevCounts[i],to,460)
      }
    })
  }
  overviewAnimated=true
  prevCounts=nextCounts
}
function render(){
  document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('active',b.dataset.page===page))
  $('connection').textContent=['IST',data.sheet?'Google Sheets configured':'CSV import',data.channel==='SMTP'?'SMTP configured':data.messages.some(m=>m.channel==='SMTP')?'Local inbox + email history':'Local inbox'].join(' · ')
  const badge=$('workspaceBadge')
  if(badge)badge.innerHTML=`<i aria-hidden="true"></i> ${data.sheet?'GOOGLE SHEETS CONNECTED':'SAMPLE WORKSPACE'}`
  $('heading').textContent=({Overview:'Follow-up overview',Leads:'All leads',Reports:'Leakage report',Reminders:'Reminder history'})[page]
  $('settings').textContent=`Follow-up window · ${data.hours} hours ⚙`
  $('panel').hidden=['Reports','Reminders'].includes(page)
  const switched=lastRenderedPage!==page
  lastRenderedPage=page
  $('summary').innerHTML=page==='Overview'?metrics():page==='Reports'?reports(switched):page==='Reminders'?inbox():''
  if(page==='Overview')applyCountUps()
  $('tabletitle').textContent=page==='Overview'?'Lead queue':'Lead directory'
  if(!$('panel').hidden){
    rows()
    if(switched){
      $('panel').classList.remove('panel-fade')
      void $('panel').offsetWidth
      $('panel').classList.add('panel-fade')
    }
  }
}
function duration(s){
  const m=Math.max(0,Math.floor((Date.now()-Date.parse(s))/60000))
  return m>=1440?`${Math.floor(m/1440)}d ${Math.floor(m/60)%24}h`:m>=60?`${Math.floor(m/60)}h ${m%60}m`:`${m}m`
}
function sevClass(s){
  const h=(Date.now()-Date.parse(s))/3600000
  return h>=72?'sev-crit':h>=24?'sev-high':'sev-warn'
}
function rows(){
  const visible=group($('result').value).filter(l=>(!$('owner').value||l.owner===$('owner').value)&&
    (l.lead_name+' '+l.lead_id).toLowerCase().includes($('search').value.trim().toLowerCase()))
  const qc=$('queueCount')
  if(qc)qc.textContent=`${visible.length} of ${data.leads.length}`
  $('rows').innerHTML=visible.length?`<div class="table-scroll"><table><thead><tr><th>Lead</th><th>Owner</th><th>Last contact</th><th>Follow-up</th><th>Deadline</th><th>Action</th></tr></thead><tbody>${visible.map(l=>{
    const late=l.result==='Overdue', index=data.leads.indexOf(l)
    const ownerHtml=l.owner==='Unassigned'?`<span class="owner-unassigned">Unassigned</span>`:esc(l.owner)
    const deadlineHtml=late?`<span class="red sev-pill ${sevClass(l.due_at)}">${duration(l.due_at)} late</span>`:l.due_at?date(l.due_at):'—'
    return `<tr><td><div class="flex"><span class="avatar" aria-hidden="true">${esc(l.lead_name.split(/\s+/).slice(0,2).map(w=>w[0]).join('').toUpperCase())}</span>
    <button type="button" data-index="${index}">${esc(l.lead_name)}<p>${esc(l.lead_id)} · ${l.status}</p></button></div></td>
    <td>${ownerHtml}</td><td>${date(l.last_contacted_at)}</td><td><span class="tag ${l.result}">${tagIcon[l.result]||''}${l.result}</span></td>
    <td>${deadlineHtml}</td>
    <td><button type="button" class="link" data-index="${index}">Review →</button></td></tr>`
  }).join('')}</tbody></table></div>`:'<div class="pad">No matching leads. Try changing the filters.</div>'
}
for(const id of ['search','owner','result'])$(id).oninput=rows
function reports(animate){
  const active=data.leads.filter(l=>l.result!=='Closed')
  const barCls=animate?' class="bar-grow"':''
  return `<section class="card${animate?' panel-fade':''}"><div class="bar"><h2>Overdue by owner</h2><a class="btn" href="/report">Export overdue CSV</a></div>
  <p class="pad">${group('Overdue').length} of ${active.length} active leads missed the ${data.hours}-hour window. Won and lost leads are excluded.</p>
  ${owners().map((owner,i)=>{
    const leads=active.filter(l=>l.owner===owner), late=group('Overdue',leads), fresh=late.filter(l=>!l.last_contacted_at).length
    return `<div class="pad"><div class="flex"><h2>${esc(owner)}</h2><button type="button" class="link" data-owner="${i}">${late.length} / ${leads.length} overdue →</button></div>
    <div class="track"><div${barCls} style="width:${100*late.length/(leads.length||1)}%"></div></div>
    <p>${fresh} missed first contacts · ${late.length-fresh} missed follow-ups</p>
    ${late.length?`<a href="/report?owner=${encodeURIComponent(owner)}" class="link">Download CSV</a>`:''}</div>`
  }).join('')}</section>`
}
function inbox(){
  // Both workers record the same deadline with different channel prefixes.
  const groups=new Map()
  for(const m of data.messages){
    const key=m.event.slice(m.channel.length+1)
    if(!groups.has(key))groups.set(key,[])
    groups.get(key).push(m)
  }
  const smtp=data.channel==='SMTP'
  const description=smtp?'Check now submits new reminders by email.':
    'Check now updates the local inbox. If the separate Gmail worker is running, it checks new deadlines automatically.'
  const items=[...groups.values()].map(copies=>{
    const first=copies[0]
    const channels=copies.map(m=>`<span>${m.channel==='SMTP'?'Email accepted by SMTP':'Local inbox'} · ${date(m.sent)}</span>`).join('')
    return `<article class="pad"><div class="receipts">${channels}</div><h2>${esc(first.subject)}</h2><p>${esc(first.body)}</p></article>`
  })
  return `<section class="card"><div class="bar"><h2>Delivery history</h2><button type="button" id="scan">Check now</button></div>
    <p class="pad">Checks every 30 seconds. ${description} Latest 200 deliveries grouped by deadline.</p>
    ${items.join('')||'<div class="pad">No reminders yet.</div>'}</section>`
}
document.onclick=async e=>{
  const b=e.target.closest('button')
  if(!b||!data)return
  const d=b.dataset
  if('filter' in d)go('Leads',d.filter)
  if('owner' in d)go('Leads','Overdue',owners()[d.owner])
  if('index' in d)edit(data.leads[d.index])
  if(b.id==='pull'){
    if($('submit').disabled)return
    $('submit').disabled=true;$('search').disabled=true
    b.disabled=true
    try{
      const r=await request('/sheet',{})
      go('Leads')
      await refresh()
      dialog.close()
      toast(r.added+' added · '+r.skipped+' existing IDs skipped')
    }catch(err){$('warning').textContent=err.message}
    finally{b.disabled=false;$('submit').disabled=false;$('search').disabled=false}
  }
  if(b.id==='scan'){
    b.disabled=true
    try{const r=await request('/scan',{});toast(r.error||`${r.count} new reminders`);await refresh()}
    catch(err){toast(err.message)}finally{b.disabled=false}
  }
}
$('close').onclick=()=>{if(!$('submit').disabled)dialog.close()}
dialog.oncancel=e=>{if($('submit').disabled)e.preventDefault()}
function modal(title,fields,label,save){
  if(!data||dialog.open)return
  $('modalTitle').textContent=title
  $('fields').innerHTML=fields
  $('submit').textContent=label
  $('warning').textContent=''
  dialog.showModal()
  dialog.querySelector('form').onsubmit=async e=>{
    e.preventDefault()
    if($('submit').disabled)return
    $('submit').disabled=true;$('search').disabled=true
    try{
      const message=await save(Object.fromEntries(new FormData(e.target)))
      await refresh()
      dialog.close()
      toast(message)
    }catch(err){$('warning').textContent=err.message}
    finally{$('submit').disabled=false;$('search').disabled=false}
  }
}
const ownerField=(v='')=>`<label>Owner<input name="owner" list="team" maxlength="60" placeholder="Unassigned" value="${esc(v)}"></label><datalist id="team">${options(owners())}</datalist>`
$('add').onclick=()=>modal('Add a lead',`<p>Use fictional details only.</p><label>Business name<input name="name" required maxlength="100"></label>${ownerField()}
<label>Hours since enquiry<input type="number" name="age" value="0" min="0" max="87600" required></label><p>Enter ${data.hours+1} to test an overdue enquiry.</p>`,'Add lead',async f=>{
  await request('/leads',f);go('Leads');return 'Lead added'
})
function edit(l){
  modal(l.lead_name,`<p>${esc(l.lead_id)} · ${l.status} · ${l.reason}</p><p>Created ${date(l.created_at)} IST</p><p>Due: ${l.due_at?date(l.due_at)+' IST':'—'}</p>
    ${ownerField(l.owner)}<label>Next action<select name="action"><option value="Keep">Keep status</option>${l.result==='Closed'?'<option>Reopen</option>':'<option value="Contacted">Log contact now</option><option>Won</option><option>Lost</option>'}</select></label>`,'Save changes',async f=>{
    await request('/update',{...f,id:l.lead_id,version:[l.status,l.last_contacted_at||'',l.owner].join('|')})
    return 'Lead updated'
  })
}
$('settings').onclick=()=>modal('Follow-up window',`<p>Applies to all open leads from creation or last contact. Changing deadlines can trigger new reminders.</p><label>Elapsed hours<input type="number" min="1" max="720" name="hours" value="${data.hours}" required></label>`,'Apply window',async f=>{
  await request('/settings?hours='+f.hours,{});return 'Follow-up window updated'
})
$('import').onclick=()=>modal('Import leads',`<p>In Google Sheets choose File → Download → CSV. Use fictional data with unique IDs. Existing IDs will be skipped.</p>${data.sheet?'<button type="button" id="pull">Import from Google Sheets</button>':''}<label>CSV file<input name="csv" type="file" accept=".csv" required></label><p>Use lead_id, lead_name, owner, status, created_at, last_contacted_at. Include a timezone in timestamps.</p>`,'Import CSV',async f=>{
  const r=await request('/import',f.csv);go('Leads');return `${r.added} added · ${r.skipped} existing IDs skipped`
})
function openSection(){
  page=['Overview','Leads','Reminders','Reports'].find(name=>'#'+name.toLowerCase()===location.hash)||'Overview'
  if(data)go(page)
}
if(typeof location!=='undefined'){
  openSection()
  window.addEventListener('hashchange',openSection)
}
refresh()
setInterval(()=>{if(!dialog.open&&!document.hidden&&!document.activeElement.matches('select,tbody button:focus-visible'))refresh()},15000)
