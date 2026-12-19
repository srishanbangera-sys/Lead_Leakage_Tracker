const $ = id => document.getElementById(id)
const dialog = document.querySelector('dialog')
const esc = v => String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const date = s => s ? new Date(s).toLocaleString('en-IN',{timeZone:'Asia/Kolkata',day:'numeric',month:'short',hour:'numeric',minute:'2-digit'}) : 'Never'
const options = values => values.map(v=>`<option>${esc(v)}</option>`).join('')
let data, page='Overview', timer, revision=0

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
function metrics(){
  const late=group('Overdue'), closed=group('Closed')
  const notes=[`${data.leads.length-closed.length} active opportunities`,`${late.filter(l=>!l.last_contacted_at).length} never contacted`,`Within ${data.hours} hours`,`${closed.filter(l=>l.status==='Won').length} won · ${closed.filter(l=>l.status==='Lost').length} lost`]
  return '<div class="grid">'+['','Overdue','On track','Closed'].map((r,i)=>`<button class="stat card" data-filter="${r}">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round"><path d="${icons[i]}"/></svg>
    ${r||'Total leads'}<b>${group(r).length}</b><em>${notes[i]}</em></button>`).join('')+'</div>'
}
function render(){
  document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('active',b.dataset.page===page))
  $('connection').textContent=['IST',data.sheet?'Google Sheets configured':'CSV import',data.channel==='SMTP'?'SMTP configured':data.messages.some(m=>m.channel==='SMTP')?'Local inbox + email history':'Local inbox'].join(' · ')
  $('heading').textContent=({Overview:'Follow-up overview',Leads:'All leads',Reports:'Leakage report',Reminders:'Reminder history'})[page]
  $('settings').textContent=`Follow-up window · ${data.hours} hours ⚙`
  $('panel').hidden=['Reports','Reminders'].includes(page)
  $('summary').innerHTML=page==='Overview'?metrics():page==='Reports'?reports():page==='Reminders'?inbox():''
  $('tabletitle').textContent=page==='Overview'?'Lead queue':'Lead directory'
  if(!$('panel').hidden)rows()
}
function duration(s){
  const m=Math.max(0,Math.floor((Date.now()-Date.parse(s))/60000))
  return m>=1440?`${Math.floor(m/1440)}d ${Math.floor(m/60)%24}h`:m>=60?`${Math.floor(m/60)}h ${m%60}m`:`${m}m`
}
function rows(){
  const visible=group($('result').value).filter(l=>(!$('owner').value||l.owner===$('owner').value)&&
    (l.lead_name+' '+l.lead_id).toLowerCase().includes($('search').value.trim().toLowerCase()))
  $('rows').innerHTML=visible.length?`<table><thead><tr><th>Lead</th><th>Owner</th><th>Last contact</th><th>Follow-up</th><th>Deadline</th><th>Action</th></tr></thead><tbody>${visible.map(l=>{
    const late=l.result==='Overdue', index=data.leads.indexOf(l)
    return `<tr><td><div class="flex"><span class="avatar">${esc(l.lead_name.split(/\s+/).slice(0,2).map(w=>w[0]).join('').toUpperCase())}</span>
    <button data-index="${index}">${esc(l.lead_name)}<p>${esc(l.lead_id)} · ${l.status}</p></button></div></td>
    <td>${esc(l.owner)}</td><td>${date(l.last_contacted_at)}</td><td><span class="tag ${l.result}">${l.result}</span></td>
    <td>${late?`<span class="red">${duration(l.due_at)} late</span>`:l.due_at?date(l.due_at):'—'}</td>
    <td><button class="link" data-index="${index}">Review →</button></td></tr>`
  }).join('')}</tbody></table>`:'<div class="pad">No matching leads. Try changing the filters.</div>'
}
for(const id of ['search','owner','result'])$(id).oninput=rows
function reports(){
  const active=data.leads.filter(l=>l.result!=='Closed')
  return `<section class="card"><div class="bar"><h2>Overdue by owner</h2><a class="btn" href="/report">Export overdue CSV</a></div>
  <p class="pad">${group('Overdue').length} of ${active.length} active leads missed the ${data.hours}-hour window. Won and lost leads are excluded.</p>
  ${owners().map((owner,i)=>{
    const leads=active.filter(l=>l.owner===owner), late=group('Overdue',leads), fresh=late.filter(l=>!l.last_contacted_at).length
    return `<div class="pad"><div class="flex"><h2>${esc(owner)}</h2><button class="link" data-owner="${i}">${late.length} / ${leads.length} overdue →</button></div>
    <div class="track"><div style="width:${100*late.length/(leads.length||1)}%"></div></div>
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
  return `<section class="card"><div class="bar"><h2>Delivery history</h2><button id="scan">Check now</button></div>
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
