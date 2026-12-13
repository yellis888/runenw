const tg=window.Telegram?.WebApp; tg?.ready(); tg?.expand();
const initData=tg?.initData||""; let state=null,tab="garage";
const $=id=>document.getElementById(id);
function toast(t){const el=$("toast");el.textContent=t;el.classList.add("show");setTimeout(()=>el.classList.remove("show"),2600)}
async function api(path,method="GET",body){const r=await fetch(path,{method,headers:{"Content-Type":"application/json","X-Telegram-Init-Data":initData},body:body?JSON.stringify(body):undefined});let d={};try{d=await r.json()}catch{}if(!r.ok)throw Error(d.detail||"Ошибка запроса");return d}
function money(n){return Number(n||0).toLocaleString("ru-RU")+" ₽"}
function updateStats(){const p=state.player;$("level").textContent=p.level;$("coins").textContent=money(p.coins);$("xp").textContent=`${p.xp} / ${state.xp_needed} XP`;$("xpbar").style.width=Math.min(100,p.xp/state.xp_needed*100)+"%";$("roll").innerHTML=`Крутить <small>${money(state.roll_cost)}</small>`}
async function refresh(){state=await api("/api/state");updateStats();render()}
function escapeHtml(s){return String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
function render(){
 document.querySelectorAll(".nav").forEach(b=>b.classList.toggle("active",b.dataset.tab===tab));
 const c=$("content");
 if(tab==="garage"){
  c.innerHTML=`<h3 class="section-title">🚘 Мой гараж <span class="muted">(${state.plate_count})</span></h3>`+
  (state.plates.length?state.plates.map(p=>`<div class="card"><div><strong>${escapeHtml(p.plate)}</strong><div class="muted">${escapeHtml(p.rarity)} · сила ${p.power} · оценка ${money(p.value)}</div>${p.equipped_slot?`<div class="muted">Талисман №${p.equipped_slot}</div>`:""}</div><div class="actions">${p.rarity.includes("Легендарный")||p.rarity.includes("Мифический")||p.rarity.includes("Радужный")?`<button class="smallbtn" onclick="equip(${p.id})">Установить</button>`:""}${["Эпический","Легендарный","Мифический","Радужный"].some(x=>p.rarity.includes(x))?`<button class="smallbtn" onclick="charm(${p.id})">Талисман</button>`:""}<button class="smallbtn" onclick="sellGov(${p.id})">Государству</button>${state.player.level>=5?`<button class="smallbtn" onclick="sellPlate(${p.id})">На рынок</button>`:""}</div></div>`).join(""):`<div class="empty">Гараж пока пуст. Получи первый номер!</div>`)+
  `<div class="muted" style="text-align:center;margin-top:12px">Продажа государству — мгновенно по оценочной стоимости. Рынок доступен с 5 уровня.</div>`;
 }else if(tab==="market"){
  if(state.player.level<5){c.innerHTML=`<div class="empty">🔒 Рынок откроется на 5 уровне.</div>`;return}
  c.innerHTML=`<h3 class="section-title">🏪 Рынок игроков</h3><div id="marketitems" class="empty">Загружаем…</div>`;
  api("/api/market").then(d=>{$("marketitems").innerHTML=d.items.length?d.items.map(x=>`<div class="card"><div><strong>${escapeHtml(x.plate)}</strong><div class="muted">${escapeHtml(x.rarity)} · ${escapeHtml(x.first_name)}</div><div class="muted">${money(x.price)}</div></div><button class="smallbtn" onclick="buy(${x.id})">Купить</button></div>`).join(""):`<div class="empty">Пока нет объявлений.</div>`}).catch(e=>toast(e.message));
 }else if(tab==="daily"){
  const wait=state.player.last_daily&&Date.now()/1000-state.player.last_daily<86400;
  c.innerHTML=`<div class="hero"><div class="eyebrow">ЕЖЕДНЕВНАЯ НАГРАДА</div><h2>🎁 +${money(state.daily_reward)}</h2><p>Раз в 24 часа · +10 опыта</p><button class="primary" onclick="claimDaily()">ЗАБРАТЬ НАГРАДУ</button></div>`;
 }else if(tab==="top"){
  c.innerHTML=`<h3 class="section-title">🏆 Рейтинг по активам</h3><div class="empty">Загружаем…</div>`;
  api("/api/top").then(d=>{$("content").innerHTML=`<h3 class="section-title">🏆 Рейтинг: деньги + коллекция</h3>`+d.items.map((x,i)=>`<div class="card"><div><strong>${i+1}. ${escapeHtml(x.first_name)}</strong><div class="muted">Уровень ${x.level} · номеров ${x.count}</div></div><span class="chip">${money(x.assets)}</span></div>`).join("")}).catch(e=>toast(e.message));
 }else if(tab==="profile"){
  c.innerHTML=`<h3 class="section-title">👤 Профиль</h3><div class="card"><div><strong>Уровень ${state.player.level}</strong><div class="muted">Опыт ${state.player.xp} / ${state.xp_needed}</div></div><span class="chip">${money(state.player.coins)}</span></div><div class="card"><div><strong>Установленный номер</strong><div class="muted">${state.equipped||"Не установлен"}</div></div></div><div class="muted">Для установки доступны легендарные, мифические и радужные номера. До 3 талисманов — эпические и выше.</div>`;
 }
}
async function doRoll(){const b=$("roll");b.disabled=true;try{const d=await api("/api/roll","POST");$("lastplate").textContent=d.plate;$("lastrarity").textContent=d.rarity.toUpperCase();$("lastprice").textContent=money(d.value);toast(`Выпал ${d.rarity}! Стоимость ${money(d.value)} · +20 XP`);await refresh()}catch(e){toast(e.message)}finally{b.disabled=false}}
async function claimDaily(){try{const d=await api("/api/daily","POST");toast(`Получено ${money(d.reward)} и +10 опыта!`);await refresh()}catch(e){toast(e.message)}}
async function buy(id){try{const d=await api("/api/buy","POST",{listing_id:id});toast(`Куплен номер ${d.plate}`);await refresh();tab="market";render()}catch(e){toast(e.message)}}
async function sellPlate(id){const raw=prompt("Цена выставления в рублях:");if(raw===null)return;const price=Number(raw);if(!Number.isInteger(price)||price<1){toast("Укажи целую цену больше нуля.");return}try{await api("/api/sell","POST",{plate_id:id,price});toast("Номер выставлен на рынок!");await refresh()}catch(e){toast(e.message)}}
async function sellGov(id){if(!confirm("Продать номер государству по оценочной стоимости?"))return;try{const d=await api("/api/sell-government","POST",{plate_id:id});toast(`Продано за ${money(d.earned)}`);await refresh()}catch(e){toast(e.message)}}
async function equip(id){try{await api("/api/equip","POST",{plate_id:id});toast("Номер установлен в профиль!");await refresh()}catch(e){toast(e.message)}}
async function charm(id){const slot=Number(prompt("Слот талисмана (1, 2 или 3):","1"));if(![1,2,3].includes(slot))return;try{await api("/api/charm","POST",{plate_id:id,slot});toast(`Номер установлен талисманом №${slot}`);await refresh()}catch(e){toast(e.message)}}
$("roll").addEventListener("click",doRoll);
document.querySelectorAll(".nav").forEach(b=>b.addEventListener("click",()=>{tab=b.dataset.tab;render()}));
refresh().catch(e=>{toast(e.message);$("content").innerHTML='<div class="empty">Открой игру через Telegram-бота.</div>'});
