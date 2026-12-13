const tg=window.Telegram?.WebApp; tg?.ready(); tg?.expand();
const initData=tg?.initData||"";
let state=null, tab="garage";
const $=id=>document.getElementById(id);
function toast(t){const el=$("toast");el.textContent=t;el.classList.add("show");setTimeout(()=>el.classList.remove("show"),2600)}
async function api(path,method="GET",body){const r=await fetch(path,{method,headers:{"Content-Type":"application/json","X-Telegram-Init-Data":initData},body:body?JSON.stringify(body):undefined});let d={};try{d=await r.json()}catch{}if(!r.ok)throw Error(d.detail||"Ошибка запроса");return d}
function updateStats(){const p=state.player;$("level").textContent=p.level;$("coins").textContent=p.coins+" 🪙";$("xp").textContent=`${p.xp} / ${state.xp_needed} XP`;$("xpbar").style.width=Math.min(100,p.xp/state.xp_needed*100)+"%"}
async function refresh(){state=await api("/api/state");updateStats();render()}
function rarityClass(r){return r.includes("Радужный")?"🌈":r}
function render(){
 document.querySelectorAll(".nav").forEach(b=>b.classList.toggle("active",b.dataset.tab===tab));
 const c=$("content");
 if(tab==="garage"){
  c.innerHTML=`<h3 class="section-title">🚘 Мой гараж <span class="muted">(${state.plate_count})</span></h3>`+
  (state.plates.length?state.plates.map(p=>`<div class="card"><div><strong>${p.plate}</strong><div class="muted">${p.rarity} · сила коллекции ${p.power}</div><div class="muted">ID ${p.id}</div></div>${state.player.level>=5?`<button class="smallbtn" onclick="sellPlate(${p.id})">Продать</button>`:`<span class="chip">${rarityClass(p.rarity)}</span>`}</div>`).join(""):`<div class="empty">Гараж пока пуст.<br>Получи первый номер кнопкой выше!</div>`)+
  (state.player.level<5?`<div class="muted" style="text-align:center;margin-top:12px">Выставлять номера на рынок можно с 5 уровня.</div>`:`<div class="muted" style="text-align:center;margin-top:12px">Нажми «Продать» у номера, чтобы выставить его на рынок.</div>`);
 }else if(tab==="market"){
  if(state.player.level<5){c.innerHTML=`<div class="empty">🔒 Рынок откроется на 5 уровне.<br>Собирай номера и получай опыт!</div>`;return}
  c.innerHTML=`<h3 class="section-title">🏪 Рынок игроков</h3><div class="muted">Выставление номеров доступно из гаража после достижения 5 уровня.</div><div id="marketitems" class="empty">Загружаем объявления…</div>`;
  api("/api/market").then(d=>{const el=$("marketitems");if(!el)return;el.className="";el.innerHTML=d.items.length?d.items.map(x=>`<div class="card"><div><strong>${x.plate}</strong><div class="muted">${x.rarity} · продавец: ${escapeHtml(x.first_name)}</div><div class="muted">${x.price} 🪙</div></div><button class="smallbtn" onclick="buy(${x.id})">Купить</button></div>`).join(""):`<div class="empty">Пока нет объявлений.</div>`}).catch(e=>toast(e.message));
 }else if(tab==="daily"){
  c.innerHTML=`<div class="hero"><div class="eyebrow">ЕЖЕДНЕВНЫЙ БОНУС</div><h2>🎁 +100 монет</h2><p>Забирай награду раз в 24 часа. Также получишь +10 опыта.</p><br><button class="primary" onclick="claimDaily()">ЗАБРАТЬ НАГРАДУ</button></div>`;
 }else if(tab==="top"){
  c.innerHTML=`<h3 class="section-title">🏆 Лучшие игроки</h3><div class="empty">Загружаем рейтинг…</div>`;
  api("/api/top").then(d=>{const el=$("content");el.innerHTML=`<h3 class="section-title">🏆 Лучшие игроки</h3>`+(d.items.length?d.items.map((x,i)=>`<div class="card"><div><strong>${i+1}. ${escapeHtml(x.first_name)}</strong><div class="muted">Уровень ${x.level} · номеров ${x.count}</div></div><span class="chip">#${i+1}</span></div>`).join(""):`<div class="empty">Пока нет игроков.</div>`)}).catch(e=>toast(e.message));
 }
}
function escapeHtml(s){return String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
async function doRoll(){const b=$("roll");b.disabled=true;try{const d=await api("/api/roll","POST");$("lastplate").textContent=d.plate;$("lastrarity").textContent=d.rarity.toUpperCase();toast(`Выпал ${d.rarity}! +20 опыта`);await refresh()}catch(e){toast(e.message)}finally{b.disabled=false}}
async function claimDaily(){try{await api("/api/daily","POST");toast("Награда получена: +100 монет и +10 опыта!");await refresh()}catch(e){toast(e.message)}}
async function buy(id){try{const d=await api("/api/buy","POST",{listing_id:id});toast(`Куплен номер ${d.plate}`);await refresh();tab="market";render()}catch(e){toast(e.message)}}
$("roll").addEventListener("click",doRoll);
document.querySelectorAll(".nav").forEach(b=>b.addEventListener("click",()=>{tab=b.dataset.tab;render()}));
refresh().catch(e=>{toast(e.message);$("content").innerHTML='<div class="empty">Открой игру кнопкой в Telegram-боте. Для проверки через браузер нужен настоящий Telegram Web App.</div>'});

async function sellPlate(id){const raw=prompt("За сколько монет выставить номер?");if(raw===null)return;const price=Number(raw);if(!Number.isInteger(price)||price<1||price>1000000000){toast("Укажи целую цену от 1 до 1 000 000 000.");return}try{await api("/api/sell","POST",{plate_id:id,price});toast("Номер выставлен на рынок!");await refresh()}catch(e){toast(e.message)}}
