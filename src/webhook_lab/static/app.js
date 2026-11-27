const $ = (s) => document.querySelector(s);
let items = [], selected = null;
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[c]));
function toast(message){const el=$("#toast");el.textContent=message;el.classList.add("show");setTimeout(()=>el.classList.remove("show"),2500)}
async function api(url, options={}){const r=await fetch(url,{headers:{"Content-Type":"application/json",...(options.headers||{})},...options});const data=await r.json().catch(()=>({detail:"Unexpected response"}));if(!r.ok)throw new Error(data.detail||"Request failed");return data}
function status(item){if(item.source==="daraja"||item.source.startsWith("daraja:"))return "unverified";const code=item.payload?.Body?.stkCallback?.ResultCode;return code===0?"success":(Number.isFinite(code)?"failure":"event")}
function label(item){return item.source.startsWith("sample:")?item.source.split(":")[1].toUpperCase():item.source.toUpperCase()}
function render(){
  $("#stat-total").textContent=items.length;$("#nav-count").textContent=items.length;
  $("#stat-last").textContent=items[0]?new Date(items[0].received_at).toLocaleString([], {month:"short",day:"numeric",hour:"2-digit",minute:"2-digit"}):"—";
  const list=$("#events");if(!items.length){list.innerHTML='<div class="empty"><div class="empty-icon">↙</div><strong>Nothing in the inbox yet</strong><p>Send a sample callback or POST JSON to <code>/hooks/daraja</code> to get started.</p><button class="button button-primary" id="empty-sample">＋ Send sample callback</button></div>';$("#empty-sample").onclick=()=>makeSample();$("#detail").innerHTML='<div class="detail-empty"><div class="detail-glyph">{ }</div><strong>Select an event to inspect</strong><span>Full payload and request details show here.</span></div>';selected=null;return}
  list.innerHTML=items.map(i=>{const s=status(i);return `<div class="event ${selected===i.id?'selected':''}" data-id="${i.id}"><div class="event-title">${esc(i.payload?.Body?.stkCallback?.CheckoutRequestID||`Callback #${i.id}`)}</div><div class="event-time">${new Date(i.received_at).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"})}</div><div class="event-foot"><span class="tag ${s==='failure'?'failure':s==='event'?'sample':''}">${s==='success'?'SUCCESS':s==='failure'?'FAILED':esc(label(i))}</span><span class="event-sub">${esc(label(i))}</span></div><div class="event-time">${i.replay_count?`↗ ${i.replay_count} replay${i.replay_count>1?'s':''}`:''}</div></div>`}).join("");
  list.querySelectorAll(".event").forEach(el=>el.onclick=()=>{selected=Number(el.dataset.id);render();showDetail(items.find(i=>i.id===selected))});
  if(!selected){selected=items[0].id;render();showDetail(items[0])}else if(items.some(i=>i.id===selected))showDetail(items.find(i=>i.id===selected));
}
function showDetail(i){if(!i)return;const s=status(i);$("#detail").innerHTML=`<div class="detail-head"><strong>Request details</strong><span class="tag ${s==='failure'?'failure':s==='event'?'sample':''}">${s==='success'?'SUCCESS':s==='failure'?'FAILED':esc(label(i))}</span></div><div class="detail-meta"><div><span class="meta-label">RECEIVED</span><span class="meta-value">${new Date(i.received_at).toLocaleString()}</span></div><div><span class="meta-label">METHOD · SOURCE</span><span class="meta-value">${esc(i.method)} · ${esc(label(i))}</span></div><div><span class="meta-label">BODY SIZE</span><span class="meta-value">${i.payload_bytes} bytes</span></div><div><span class="meta-label">SOURCE ADDRESS</span><span class="meta-value">${esc(i.remote_addr||"unknown")}</span></div></div><div class="json-wrap"><div class="json-title"><span>JSON PAYLOAD</span><button class="button button-quiet copy" style="height:25px;padding:0 8px;font-size:9px">Copy JSON</button></div><pre class="json">${esc(JSON.stringify(i.payload,null,2))}</pre></div><div class="replay-row"><select aria-label="Configured local replay target"><option value="http://127.0.0.1:9000/hooks/test">Local test receiver · 127.0.0.1:9000</option></select><button class="button button-outline replay">↗ Replay</button></div>`;
  $(".copy").onclick=async()=>{await navigator.clipboard.writeText(JSON.stringify(i.payload,null,2));toast("Payload copied")};$(".replay").onclick=()=>doReplay(i.id,$(".replay-row select").value);
}
async function load(){try{items=await api("/api/callbacks");render()}catch(e){toast(e.message)}}
async function makeSample(){const kind=confirm("Create a simulated success sample? Choose Cancel for a simulated failure.")?"success":"failure";try{const item=await api("/api/samples",{method:"POST",body:JSON.stringify({kind})});toast("Simulated callback added");selected=item.id;await load()}catch(e){toast(e.message)}}
async function doReplay(id,target){if(!confirm("Replay this captured payload to the configured local test receiver? No payment will be made."))return;try{const result=await api(`/api/callbacks/${id}/replay`,{method:"POST",body:JSON.stringify({target})});toast(`Local receiver replied ${result.status_code}`);await load()}catch(e){toast(e.message)}}
$("#sample").onclick=makeSample;$("#refresh").onclick=load;$("#clear").onclick=async()=>{if(!items.length||!confirm("Clear all locally stored callback history?"))return;try{await api("/api/callbacks",{method:"DELETE"});toast("History cleared");await load()}catch(e){toast(e.message)}};load();

const stkForm = $("#stk-form");
if (stkForm) stkForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(stkForm));
  data.amount = Number(data.amount);
  const output = $("#stk-result");
  output.textContent = "Sending request to Daraja sandbox…";
  try {
    const response = await api("/api/daraja/sandbox/stk-push", {method:"POST", body:JSON.stringify(data)});
    const result = response.result || {};
    output.textContent = `${result.ResponseDescription || result.CustomerMessage || "Sandbox request submitted."} ${result.CheckoutRequestID ? `CheckoutRequestID: ${result.CheckoutRequestID}` : ""}`;
    toast("Sandbox STK request submitted");
  } catch (error) { output.textContent = error.message; }
});

async function loadConfigStatus(){try{const s=await api("/api/config");$("#config-status").textContent=`Sandbox credentials: ${s.sandbox_credentials_configured?"ready":"missing"} · Sandbox callback: ${s.sandbox_callback_configured?"ready":"missing"} · Live callback token: ${s.live_callback_configured?"ready":"missing"}.`;}catch(e){$("#config-status").textContent=e.message}}
const configForm=$("#config-form");
if(configForm)configForm.addEventListener("submit",async(event)=>{event.preventDefault();const values=Object.fromEntries(new FormData(configForm));const key=values.settings_key;delete values.settings_key;try{const result=await fetch("/api/config",{method:"PUT",headers:{"Content-Type":"application/json","X-Webhook-Lab-Settings-Key":key},body:JSON.stringify(values)});const body=await result.json();if(!result.ok)throw new Error(body.detail||"Could not save settings");toast("Settings saved");configForm.reset();loadConfigStatus()}catch(e){toast(e.message)}});
loadConfigStatus();
