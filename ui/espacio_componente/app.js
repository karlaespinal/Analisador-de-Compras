export default function(component) {
  const { data, setStateValue, parentElement } = component;
  const root = parentElement;
  const views = new Map();
  let destroyed = false;
  const cargar = (src) => new Promise((resolve, reject) => {
    const s = document.createElement('script'); s.src = src; s.onload = resolve; s.onerror = reject;
    document.head.append(s);
  });
  const vegaReady = cargar('/app/static/vendor/vega/vega.min.js')
    .then(() => cargar('/app/static/vendor/vega-lite/vega-lite.min.js'))
    .then(() => cargar('/app/static/vendor/vega-embed/vega-embed.min.js'));
  const lienzo = root.querySelector('#lienzo');
  const state = structuredClone(data.space);
  const undo = [], redo = [];
  let seleccionado = new Set(), page = state.pagina_actual || 0, gesture = false;
  const paginaWidgets = () => (state.paginas[page]?.widgets || []).map(w => {
    const preparado=(data.widgets||[]).find(x=>x.id===w.id);
    return new Proxy(w,{get(target,key){return preparado&&key in preparado?preparado[key]:target[key];},set(target,key,value){target[key]=value;if(preparado)preparado[key]=value;return true;}});
  });
  const push = () => { undo.push(JSON.stringify(state)); if (undo.length > 60) undo.shift(); redo.length = 0; };
  const commit = () => { if (gesture) { gesture = false; setTimeout(() => setStateValue('space', JSON.parse(JSON.stringify(state))), 650); } };
  const draw = () => {
    for(const view of views.values()) { try { view.finalize(); } catch(_) {} }
    views.clear();
    const p = state.paginas[page];
    root.querySelector('#nombre').textContent = state.nombre;
    lienzo.style.background = state.fondo;
    lienzo.style.color = data.canvas_text || '#0F172A';
    lienzo.style.height = `${(data.canvas_size||[1200,675])[1]}px`;
    lienzo.replaceChildren();
    root.querySelector('#paginas').replaceChildren(...state.paginas.map((p,i)=>{const b=document.createElement('button');b.className='pagina '+(i===page?'activa':'');b.textContent=p.nombre;b.onclick=()=>{page=i;state.pagina_actual=i;draw();};return b;}));
    for(const w of paginaWidgets()){
      const el=document.createElement('section'); el.className='widget'+(seleccionado.has(w.id)?' seleccionado':'');
      Object.assign(el.style,{left:w.x+'px',top:w.y+'px',width:w.w+'px',height:w.h+'px',zIndex:String(w.z||1),background:w.fondo||'#fff',color:w.texto_color||'#172033'});
      const head=document.createElement('div');head.className='cabecera';head.textContent=w.titulo||w.grafico||w.tipo;
      const body=document.createElement('div');body.className='contenido';
      if(w.tipo==='kpi'){const v=document.createElement('div');v.className='kpi';v.textContent=w.valor??'—';body.append(v);}
      else if(w.tipo==='texto'){const t=document.createElement('div');t.textContent=w.texto||'';body.append(t);}
      else if(w.tipo==='grafico' && w.chart){
        const chart=document.createElement('div');chart.style.cssText='width:100%;height:100%;';body.append(chart);
        vegaReady.then(()=>{if(destroyed||!chart.isConnected)return;return window.vegaEmbed(chart,w.chart,{actions:false,renderer:'canvas'}).then(({view})=>{const ro=new ResizeObserver(()=>view.resize().runAsync());ro.observe(chart);views.set(w.id,{finalize:()=>{ro.disconnect();view.finalize();}});});}).catch(()=>{chart.textContent='No se pudo dibujar este gráfico';});
      } else if(w.tipo==='tabla'){
        const table=document.createElement('table');const rows=w.filas_datos||[];
        if(rows.length){const cols=Object.keys(rows[0]);const tr=document.createElement('tr');for(const c of cols){const th=document.createElement('th');th.textContent=c;tr.append(th);}table.append(tr);for(const row of rows){const rr=document.createElement('tr');for(const c of cols){const td=document.createElement('td');td.textContent=String(row[c]??'');rr.append(td);}table.append(rr);}}
        else body.textContent=w.aviso||'No hay filas para mostrar';body.append(table);
      } else {body.textContent=w.aviso||w.texto||w.titulo||'';}
      el.append(head,body);
      if(!w.locked){
        head.onpointerdown=e=>{if(e.button!==0)return;e.preventDefault();push();gesture=true;const sx=e.clientX,sy=e.clientY,x=w.x,y=w.y;head.setPointerCapture(e.pointerId);head.onpointermove=ev=>{const step=snap?20:1;w.x=Math.max(0,Math.round((x+ev.clientX-sx)/step)*step);w.y=Math.max(0,Math.round((y+ev.clientY-sy)/step)*step);el.style.left=w.x+'px';el.style.top=w.y+'px';};head.onpointerup=()=>{head.onpointermove=null;commit();};};
        for(const dir of ['nw','n','ne','e','se','s','sw','w']){const h=document.createElement('span');h.className='handle '+dir;el.append(h);h.onpointerdown=e=>{e.preventDefault();e.stopPropagation();push();gesture=true;const sx=e.clientX,sy=e.clientY,x=w.x,y=w.y,ww=w.w,hh=w.h;h.setPointerCapture(e.pointerId);h.onpointermove=ev=>{const dx=ev.clientX-sx,dy=ev.clientY-sy;if(dir.includes('e'))w.w=Math.max(100,ww+dx);if(dir.includes('s'))w.h=Math.max(70,hh+dy);if(dir.includes('w')){w.w=Math.max(100,ww-dx);w.x=Math.max(0,x+dx);}if(dir.includes('n')){w.h=Math.max(70,hh-dy);w.y=Math.max(0,y+dy);}el.style.left=w.x+'px';el.style.top=w.y+'px';el.style.width=w.w+'px';el.style.height=w.h+'px';};h.onpointerup=()=>{h.onpointermove=null;commit();};};}
      }
      el.ondblclick=()=>{const fs=root.querySelector('.presentacion');fs.hidden=false;fs.querySelector('.diapositiva').replaceChildren(el.cloneNode(true));};
      el.onclick=e=>{if(e.shiftKey){seleccionado.add(w.id);draw();}else {seleccionado=new Set([w.id]);draw();}};
      lienzo.append(el);
    }
  };
  draw();
  let snap=false,zoom=100;
  root.querySelector('#grilla').onclick=()=>{snap=!snap;root.querySelector('#grilla').textContent=`Snap: ${snap?'sí':'no'}`;};
  const fondoInput=root.querySelector('#color_fondo');let fondoAnterior=state.fondo;
  fondoInput.value=/^#[0-9a-fA-F]{6}$/.test(state.fondo)?state.fondo:'#F5F6FA';
  fondoInput.onfocus=()=>{fondoAnterior=state.fondo;};
  fondoInput.oninput=e=>{state.fondo=e.target.value;lienzo.style.background=state.fondo;lienzo.style.color=(parseInt(state.fondo.slice(1),16)>0x888888?'#0F172A':'#FFFFFF');};
  fondoInput.onchange=()=>{undo.push(JSON.stringify({...state,fondo:fondoAnterior}));if(undo.length>60)undo.shift();redo.length=0;gesture=true;commit();};
  const zoomSet=d=>{zoom=Math.max(50,Math.min(150,zoom+d));lienzo.style.transform=`scale(${zoom/100})`;root.querySelector('#zoom').textContent=zoom+'%';};
  root.querySelector('#zoom_mas').onclick=()=>zoomSet(10);root.querySelector('#zoom_menos').onclick=()=>zoomSet(-10);
  const selected=()=>state.paginas[page].widgets.filter(w=>seleccionado.has(w.id));
  root.querySelector('#eliminar').onclick=()=>{push();const ids=new Set(selected().map(w=>w.id));state.paginas[page].widgets=state.paginas[page].widgets.filter(w=>!ids.has(w.id));seleccionado.clear();draw();setStateValue('space',state);};
  root.querySelector('#duplicar').onclick=()=>{const copy=selected().map(w=>({...w,id:'w-'+crypto.randomUUID(),x:w.x+24,y:w.y+24,z:(w.z||1)+1,locked:false}));if(copy.length){push();state.paginas[page].widgets.push(...copy);seleccionado=new Set(copy.map(w=>w.id));draw();setStateValue('space',state);}};
  root.querySelector('#bloquear').onclick=()=>{const ws=selected();if(ws.length){push();const lock=!ws.every(w=>w.locked);ws.forEach(w=>w.locked=lock);root.querySelector('#bloquear').textContent=lock?'Desbloquear':'Bloquear';draw();setStateValue('space',state);}};
  root.querySelector('#frente').onclick=()=>{const ws=selected();if(ws.length){push();let z=Math.max(0,...state.paginas[page].widgets.map(w=>w.z||0))+1;ws.forEach(w=>w.z=z++);draw();setStateValue('space',state);}};
  const pres=root.querySelector('.presentacion'); let fs=false;
  const go=async()=>{pres.hidden=false;try{await root.host.requestFullscreen();fs=true;}catch(_){fs=false;}renderSlide();};
  const renderSlide=()=>{const target=pres.querySelector('.diapositiva'),height=(data.canvas_size||[1200,675])[1],ratio=1200/height;target.replaceChildren();target.style.aspectRatio=`1200 / ${height}`;target.style.width=`min(96vw,${96*ratio}vh)`;target.style.background=state.fondo;target.style.color=data.canvas_text||'#0F172A';for(const w of paginaWidgets()){const n=document.createElement('div');n.className='widget';Object.assign(n.style,{left:(w.x/1200*100)+'%',top:(w.y/height*100)+'%',width:(w.w/1200*100)+'%',height:(w.h/height*100)+'%',background:w.fondo||'#fff',color:w.texto_color||'#172033'});const h=document.createElement('div');h.className='cabecera';h.textContent=w.titulo||w.grafico||'';const b=document.createElement('div');b.className=w.tipo==='kpi'?'kpi':'contenido';if(w.tipo==='grafico'&&w.chart){b.style.cssText='height:calc(100% - 28px)';const chart=document.createElement('div');chart.style.cssText='width:100%;height:100%';b.append(chart);vegaReady.then(()=>{if(!destroyed&&chart.isConnected)window.vegaEmbed(chart,w.chart,{actions:false,renderer:'canvas'});}).catch(()=>chart.textContent='No se pudo dibujar el gráfico');}else b.textContent=w.valor??w.texto??w.aviso??'';n.append(h,b);target.append(n);}pres.querySelector('.contador').textContent=`${page+1} / ${state.paginas.length}`;};
  root.querySelector('#presentar').onclick=go;
  const nav=d=>{page=(page+d+state.paginas.length)%state.paginas.length;state.pagina_actual=page;renderSlide();draw();};
  pres.querySelector('.anterior').onclick=()=>nav(-1);pres.querySelector('.siguiente').onclick=()=>nav(1);
  pres.querySelector('.salir').onclick=()=>{pres.hidden=true;if(document.fullscreenElement)document.exitFullscreen();};
  const key=e=>{if(e.key==='Escape'){pres.hidden=true;if(document.fullscreenElement)document.exitFullscreen();}if(!pres.hidden&&e.key==='ArrowRight')nav(1);if(!pres.hidden&&e.key==='ArrowLeft')nav(-1);if(e.key==='F5'){e.preventDefault();go();}if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'&&undo.length){redo.push(JSON.stringify(state));Object.assign(state,JSON.parse(undo.pop()));page=state.pagina_actual||0;draw();setStateValue('space',state);}if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='y'&&redo.length){undo.push(JSON.stringify(state));Object.assign(state,JSON.parse(redo.pop()));page=state.pagina_actual||0;draw();setStateValue('space',state);}};
  document.addEventListener('keydown',key);
  return ()=>{destroyed=true;document.removeEventListener('keydown',key);for(const view of views.values()){try{view.finalize();}catch(_){}}views.clear();if(document.fullscreenElement)document.exitFullscreen();};
}
