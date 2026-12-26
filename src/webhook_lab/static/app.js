const $ = (s) => document.querySelector(s);
let items = [], selected = null;
let replayTargets = [], replayTarget = "";
function replayOptions() {
  if (!replayTargets.length) return '<option value="">No local targets configured</option>';
  return replayTargets.map(target => '<option value="' + esc(target) + '">' + esc(target) + '</option>').join("");
}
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
function showDetail(i){if(!i)return;const s=status(i);$("#detail").innerHTML=`<div class="detail-head"><strong>Request details</strong><span class="tag ${s==='failure'?'failure':s==='event'?'sample':''}">${s==='success'?'SUCCESS':s==='failure'?'FAILED':esc(label(i))}</span></div><div class="detail-meta"><div><span class="meta-label">RECEIVED</span><span class="meta-value">${new Date(i.received_at).toLocaleString()}</span></div><div><span class="meta-label">METHOD · SOURCE</span><span class="meta-value">${esc(i.method)} · ${esc(label(i))}</span></div><div><span class="meta-label">BODY SIZE</span><span class="meta-value">${i.payload_bytes} bytes</span></div><div><span class="meta-label">SOURCE ADDRESS</span><span class="meta-value">${esc(i.remote_addr||"unknown")}</span></div></div><div class="json-wrap"><div class="json-title"><span>JSON PAYLOAD</span><button class="button button-quiet copy" style="height:25px;padding:0 8px;font-size:9px">Copy JSON</button></div><pre class="json">${esc(JSON.stringify(i.payload,null,2))}</pre></div><div class="replay-row"><select aria-label="Configured local replay target">${replayOptions()}</select><button class="button button-outline replay">↗ Replay</button></div>`;
  $(".copy").onclick=async()=>{await navigator.clipboard.writeText(JSON.stringify(i.payload,null,2));toast("Payload copied")};const targetSelect = $(".replay-row select");
  targetSelect.value = replayTarget;
  targetSelect.onchange = () => { replayTarget = targetSelect.value; };
  $(".replay").disabled = !replayTargets.length;
  $(".replay").onclick=()=>doReplay(i.id,targetSelect.value);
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

async function loadConfigStatus(){try{const s=await api("/api/config");
  replayTargets = String(s.replay_targets || "").split(",").map(t => t.trim()).filter(Boolean);
  if (!replayTargets.includes(replayTarget)) replayTarget = replayTargets[0] || "";
  if (items.length) render();
  $("#config-status").textContent=`Sandbox credentials: ${s.sandbox_credentials_configured?"ready":"missing"} · Sandbox callback: ${s.sandbox_callback_configured?"ready":"missing"} · Live callback token: ${s.live_callback_configured?"ready":"missing"}.`;}catch(e){$("#config-status").textContent=e.message}}
const configForm=$("#config-form");
if(configForm)configForm.addEventListener("submit",async(event)=>{event.preventDefault();const values=Object.fromEntries(new FormData(configForm));const key=values.settings_key;delete values.settings_key;try{const result=await fetch("/api/config",{method:"PUT",headers:{"Content-Type":"application/json","X-Webhook-Lab-Settings-Key":key},body:JSON.stringify(values)});const body=await result.json();if(!result.ok)throw new Error(body.detail||"Could not save settings");toast("Settings saved");configForm.reset();loadConfigStatus()}catch(e){toast(e.message)}});
loadConfigStatus();


let tunnelSettingsKey = "";
function getTunnelKey() {
  if (!tunnelSettingsKey) tunnelSettingsKey = prompt("Enter the settings key printed in the app terminal:") || "";
  return tunnelSettingsKey;
}
async function tunnelAction(path, body) {
  const key = getTunnelKey();
  if (!key) throw new Error("Settings key required.");
  try {
    return await api(path, {method:"POST", headers:{"Content-Type":"application/json", "X-Webhook-Lab-Settings-Key":key},
      ...(body ? {body:JSON.stringify(body)} : {})});
  } catch (error) { tunnelSettingsKey = ""; throw error; }
}
let tunnelPending = false;
async function loadTunnelStatus() {
  try {
    const s = await api("/api/tunnel/status");
    const out = $("#tunnel-status");
    tunnelPending = Boolean(s.pending);
    const running = s.active || s.pending;
    out.textContent = s.active ? `Active for ${s.scope} on local port ${s.listener_port}: ${s.base_url}` :
      s.pending ? `Waiting for public DNS and routing. Keeping the tunnel open: ${s.base_url}${s.verification_error ? " · " + s.verification_error : ""}` :
      (s.available ? "Tunnel stopped." : "cloudflared is missing. See the README for installation.");
    $("#tunnel-start").disabled = running || !s.available;
    $("#tunnel-stop").disabled = !running;
    $("#tunnel-copy").disabled = !s.active;
    $("#tunnel-scope").disabled = running;
    $("#tunnel-port").disabled = running;
    if (running) $("#tunnel-port").value = s.listener_port;
    if (running) $("#tunnel-scope").value = s.scope;
  } catch (error) { $("#tunnel-status").textContent = error.message; }
}
$("#tunnel-start").onclick = async () => {
  const scope = $("#tunnel-scope").value;
  const portInput = $("#tunnel-port");
  if (!portInput.reportValidity()) return;
  const port = Number(portInput.value);
  const warning = scope === "live" ? "Live callback data will pass through Cloudflare. Quick Tunnels are for testing and are not suitable for production. " : "";
  if (!confirm(warning + "Start a temporary public HTTPS tunnel for " + scope + " callbacks?")) return;
  $("#tunnel-status").textContent = "Starting tunnel…";
  try { await tunnelAction("/api/tunnel/start", {scope, port}); toast("Tunnel started. Checking public connection."); await loadTunnelStatus(); }
  catch (error) { $("#tunnel-status").textContent = error.message; }
};
$("#tunnel-stop").onclick = async () => {
  try { await tunnelAction("/api/tunnel/stop"); toast("Tunnel stopped"); await loadTunnelStatus(); }
  catch (error) { toast(error.message); }
};
$("#tunnel-copy").onclick = async () => {
  try {
    const result = await tunnelAction("/api/tunnel/callback-url", {scope:$("#tunnel-scope").value});
    await navigator.clipboard.writeText(result.url); toast("Callback URL copied");
  } catch (error) { toast(error.message); }
};
loadTunnelStatus();
setInterval(() => { if (tunnelPending) loadTunnelStatus(); }, 3000);

for (const field of ["sandbox_callback_token", "live_callback_token"]) {
  const input = document.querySelector(`#config-form [name="${field}"]`);
  if (!input) continue;
  const button = document.createElement("button");
  button.type = "button";
  button.className = "button button-outline";
  button.textContent = "Generate token";
  button.addEventListener("click", () => {
    const bytes = crypto.getRandomValues(new Uint8Array(32));
    input.value = Array.from(bytes, b => b.toString(16).padStart(2, "0")).join("");
    toast("Token generated. Save settings to use it.");
  });
  input.insertAdjacentElement("afterend", button);
}
