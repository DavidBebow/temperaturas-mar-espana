import json,re,datetime as dt,hashlib
R='/home/claude/repo/'
L=lambda p:json.load(open(R+p,encoding='utf-8'))
M,X=L('docs/polen/madrid.json'),L('docs/polen/index.json')
P=L('docs/polen/prevision/madrid.json')
TT={z['tipo']:z for z in M['tipos']}
tipo=lambda k:L(f'docs/polen/madrid/tipo/{k}.json')
MES='enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split()
def fe(s,a=False):
    d=dt.date.fromisoformat(s[:10]);return f"{d.day} de {MES[d.month-1]}"+(f" de {d.year}" if a else '')
def n(v,dec=0):
    s=f"{v:,.{dec}f}".replace(',','·').replace('.',',').replace('·','.')
    return s[:-2] if s.endswith(',0') and dec else s
COL={'sin polen':'#c9c9cf','bajo':'#1f9d55','moderado':'#f2b705','alto':'#cb181d',None:'#c9c9cf'}
TXT={'sin polen':'#1d1d1f','bajo':'#fff','moderado':'#1d1d1f','alto':'#fff',None:'#1d1d1f'}
css=open('/home/claude/repo/scripts/polen/boceto/css.txt').read().replace('</style>','')
usa=lambda h:h
CSS=css+'''.cgem-pv{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-top:14px}.cgem-azul .cgem-pv{flex:1;margin-bottom:10px}.cgem-pv>div{border-radius:18px;background:#004a96;padding:16px 6px;justify-content:center;text-align:center;display:flex;flex-direction:column;gap:8px;align-items:center}.cgem-pv b{font-size:14px}.cgem-ni{display:inline-block;padding:5px 12px;border-radius:999px;font-size:14px;font-weight:700;line-height:1.3}.cgem-cal{width:100%;border-collapse:separate;border-spacing:0 6px;margin:0;border:0;font-size:14px}.cgem-cal th,.cgem-cal td{border:0!important;padding:0!important;background:none!important;font-weight:500;color:#3a3a3f}.cgem-cal th:first-child{text-align:left;width:150px;font-weight:600;color:#1d1d1f}.cgem-cal thead th{font-size:13px;text-align:center}.cgem-cal td>i{display:block;height:26px;border-radius:7px;margin:0 2px}.cgem-gr{width:100%;height:auto;display:block;margin-top:10px}.cgem-gr text{font-family:"DM Sans",system-ui,sans-serif;fill:#3a3a3f}.cgem-tab{width:100%;border-collapse:collapse;margin:0;border:0;font-size:15px}.cgem-tab th,.cgem-tab td{border:0!important;border-bottom:1px solid #e6e6eb!important;background:none!important;padding:11px 8px!important;text-align:left;color:#1d1d1f}.cgem-tab th{font-size:13px;color:#3a3a3f}.cgem-bo{background:#ffe7dd;border-radius:16px;padding:14px 20px;font-size:15px;line-height:1.5;color:#1d1d1f;margin-bottom:24px}.cgem-of{display:flex;flex-wrap:wrap;gap:8px}.cgem-of span{padding:8px 14px;border-radius:999px;background:#f2f2f4;font-size:14px;color:#1d1d1f}.cgem .s4{grid-column:span 4}.cgem .s8{grid-column:span 8}@media(max-width:900px){.cgem .s4,.cgem .s8{grid-column:span 12}}.cgem-cal{table-layout:fixed}.cgem-c>.cgem-ni{align-self:flex-start}.cgem-tab td{white-space:nowrap}.cgem-tab td:first-child{white-space:normal}.cgem-grf{overflow-x:auto}.cgem-grf svg{min-width:640px}.cgem p.cgem-fu{margin-top:32px}.cgem .cgem-ac{margin-top:18px}.cgem-m+.x{margin:0}.cgem .cgem-sec+.cgem-m{margin-top:22px}@media(max-width:560px){.cgem-pv{grid-template-columns:repeat(2,minmax(0,1fr))}.cgem-cal th:first-child{width:92px;font-size:13px}.cgem-cal td>i{margin:0 1px;border-radius:4px}.cgem-cal thead th{font-size:13px}.cgem-tab{font-size:14px}.cgem-tab th,.cgem-tab td{padding:9px 4px!important}}</style>'''
ni=lambda x,t=None:f'<span class="cgem-ni" style="background:{COL[x]};color:{TXT[x]}">{t or (x[0].upper()+x[1:] if x else "Sin escala")}</span>'
def pag(cu):
    h='<!-- wp:html -->'+CSS+'<div class="cgem cgem-o"><div class="cgem-w">'+cu+'</div></div><!-- /wp:html -->'
    return re.sub(r'>\s*\n\s*<','><',h)
def cab(h1,sp,frase,nav,bo):
    return f'''<div class="cgem-bo"><b>Boceto, sin publicar.</b> {bo}</div><header class="cgem-cab"><div class="cgem-vivo"><span></span>Última medición: {fe(M['fecha_dato'],1)}</div><h1 class="cgem-h1 n" style="max-width:20ch"><span>{sp}</span>{h1}</h1><p class="cgem-entr">{frase}</p><nav class="cgem-nav" aria-label="En esta página">{"".join(f'<a href="#{a}">{t}</a>' for a,t in nav)}</nav></header>'''
sec=lambda i,t,s='':f'<h2 class="cgem-sec" id="{i}">{t}</h2>'+(f'<p class="cgem-sub">{s}</p>' if s else '')
dom=TT[M['domina']]; u=dom['ultimo']; nc=u['captadores']; art={'cipres':'ciprés y arizónica'}.get(dom['tipo'],dom['nombre'].lower())
granos=lambda v:f"{n(v,1)} {'grano' if v==1 else 'granos'}"
ESC=[k for k in X['escala']['tipos'] if X['escala']['tipos'][k]['alto_por_encima_de']]
cero=[TT[k] for k in ESC if TT[k]['ultimo']['granos_m3']==0]
de=lambda c:'un solo captador' if c==1 else f'{c} captadores'
pc=P['tipos']['cipres']; hayp=pc['estado']=='ok'
DS='lunes martes miércoles jueves viernes sábado domingo'.split()
def prev(k):
    z=P['tipos'][k]
    if z['estado']!='ok': return f'<p class="cgem-d">Hoy no hay previsión: {z["estado"].split(": ")[-1]}.</p>'
    d=''.join(f'<div><b>{DS[dt.date.fromisoformat(x["dia"]).weekday()].capitalize()} {int(x["dia"][8:])}</b>{ni(x["nivel"])}</div>' for x in z['dias'])
    return f'<div class="cgem-pv">{d}</div>'
a=pc['dias'][1] if hayp and len(pc['dias'])>1 else None
acierto=(f'Experimental. En las temporadas 2024, 2025 y 2026 avisó un día antes de {a["detecta"][0]} de cada 100 días de nivel alto, y se cumplieron {a["acierta"][0]} de cada 100 avisos. Con 35 días altos, el margen es ancho: entre {a["detecta"][1]} y {a["detecta"][2]} días avisados.' if a else '')
# calendario: mediana diaria de cada mes
def cal():
    f=''
    for k in ESC:
        t=tipo(k); c=t['costumbre_dia_del_anio']; e=X['escala']['tipos'][k]; tr=''
        for m in range(12):
            i0=(dt.date(2025,m+1,1)-dt.date(2025,1,1)).days; i1=(dt.date(2025,m+2,1) if m<11 else dt.date(2026,1,1))-dt.date(2025,1,1)
            v=[x for x in c[i0:i1.days] if x]
            med=max(x[1] for x in v); q3=max(x[2] for x in v)
            g=3 if med>e['alto_por_encima_de'] else 2 if med>=e['moderado_desde'] else 1 if q3>=1 else 0
            tr+=f'<td><i style="background:{["#ececf0","#a9d9bd","#f2b705","#cb181d"][g]}" title="{MES[m]}: {["casi nada","bajo","moderado","alto"][g]}"></i></td>'
        f+=f'<tr><th scope="row">{t["nombre"]}</th>{tr}</tr>'
    return '<table class="cgem-cal"><thead><tr><th></th>'+''.join(f'<th scope="col">{x}</th>' for x in 'EFMAMJJASOND')+f'</tr></thead><tbody>{f}</tbody></table><div class="cgem-ley" style="color:#3a3a3f"><span><i style="background:#ececf0;height:12px"></i>Casi nada</span><span><i style="background:#a9d9bd;height:12px"></i>Bajo</span><span><i style="background:#f2b705;height:12px"></i>Moderado</span><span><i style="background:#cb181d;height:12px"></i>Alto</span></div>'
def comp(k,tit):
    z=TT[k];t=z['temporada'];b=z['misma_fecha_antes'];dm=n(b['dias_alto_mediana'],1)
    return f'<div class="cgem-c s4"><p class="cgem-t">{tit}</p><p class="cgem-v cgem-g">{t["dias_alto"]}<span> días altos</span></p><p class="cgem-l">Lo normal son {dm}</p><p class="cgem-d">Hasta el {fe(z["ultimo"]["fecha"])}. Mediana de {b["temporadas"]} años, desde {b["desde"]}. El día de más polen fue el {fe(t["pico_fecha"])}: {n(t["pico"])} granos por m³.</p></div>'
def graf(k):
    t=tipo(k); s={d:v for d,v in t['serie'] if d[:4]=='2026'}; c=t['costumbre_dia_del_anio']; W,H,B=1100,330,290; import math
    a0,a1=60,212; x=lambda i:50+(i-a0)*(W-70)/(a1-a0); y=lambda v:B-(B-20)*math.log1p(v)/math.log1p(320)
    ix=range(a0,a1)
    ban='M'+'L'.join(f'{x(i):.0f},{y(c[i][2]):.0f}' for i in ix)+'L'+'L'.join(f'{x(i):.0f},{y(c[i][0]):.0f}' for i in reversed(ix))+'Z'
    ln='';pen=0
    for i in ix:
        v=s.get(str(dt.date(2026,1,1)+dt.timedelta(i)))
        if v is None: pen=0;continue
        ln+=f'{"L" if pen else "M"}{x(i):.0f},{y(v):.0f}';pen=1
    o=f'<svg class="cgem-gr" viewBox="0 0 {W} {H}" role="img" aria-label="Gramíneas en Madrid de marzo a julio de 2026 frente a lo habitual"><path d="{ban}" fill="#cfe3f7"/><line x1="50" x2="{W-20}" y1="{y(50):.0f}" y2="{y(50):.0f}" stroke="#cb181d" stroke-dasharray="6 5"/><path d="{ln}" fill="none" stroke="#1d1d1f" stroke-width="2.5" stroke-linejoin="round"/>'
    for v in (0,10,50,100,300): o+=f'<text x="42" y="{y(v)+5:.0f}" font-size="15" text-anchor="end">{v}</text>'
    for m in range(3,8): o+=f'<text x="{x((dt.date(2026,m,15)-dt.date(2026,1,1)).days):.0f}" y="{H-12}" font-size="15" text-anchor="middle">{MES[m-1]}</text>'
    return o+'</svg><div class="cgem-ley" style="color:#3a3a3f"><span><i style="background:#1d1d1f"></i>2026</span><span><i style="background:#cfe3f7;height:12px"></i>Lo habitual (la mitad central de los días, 2010-2025)</span><span><i style="background:#cb181d"></i>Nivel alto: más de 50</span></div>'
def escala():
    f=''
    for k in ESC:
        e=X['escala']['tipos'][k]; f+=f'<tr><td>{e["nombre"]}</td><td>1 a {e["moderado_desde"]-1}</td><td>{e["moderado_desde"]} a {e["alto_por_encima_de"]}</td><td>&gt; {e["alto_por_encima_de"]}</td></tr>'
    return f'<table class="cgem-tab"><thead><tr><th>Tipo</th><th>Bajo</th><th>Moderado</th><th>Alto</th></tr></thead><tbody>{f}</tbody></table>'
faq=lambda q:'<div class="cgem-ac">'+''.join(f'<details><summary><h3>{a}</h3></summary><div class="cgem-apc"><p>{b}</p></div></details>' for a,b in q)+'</div>'
FU=f'<p class="cgem-fu">Mediciones: Red Palinocam, Comunidad de Madrid (CC BY 4.0). Tiempo previsto: ECMWF (CC BY 4.0). Tiempo medido: AEMET. Esta página informa del polen en el aire y no sustituye al consejo de un alergólogo.</p>'
ESCT=sec('escala','Cómo se lee la escala','Granos de polen por metro cúbico de aire, en la media de un día. Cada planta tiene su escala, porque no todas dan síntomas con la misma cantidad.')+f'<div class="cgem-c s12">{escala()}<p class="cgem-d" style="margin-top:12px">Umbrales de la Red Española de Aerobiología. Los de gramíneas y ortigas son los que usa el Comité de Aerobiología de la SEAIC.</p></div>'
retr=M['dias_de_retraso']
# ---------- MADRID
frase=f'El último recuento, del {fe(u["fecha"])}, da nivel <b>{u["nivel"]}</b> de {art}: {granos(u["granos_m3"])} por metro cúbico. '
frase+=('Los otros diez tipos con escala están a cero.' if len(cero)==len(ESC)-1 else f'{len(cero)} de los {len(ESC)} tipos con escala están a cero.')
if hayp:
    nv=[x['nivel'] for x in pc['dias']]; frase+=f' Para los próximos días esperamos ciprés en nivel {nv[0] if len(set(nv))==1 else " y ".join(dict.fromkeys(nv))}.'
C=sorted(M['captadores'],key=lambda c:(c['fecha_dato']),reverse=True)
def cap(c):
    v,l,f=c['tipos']['cipres']
    return f'<tr><td><b>{c["nombre"]}</b></td><td>{ni(l)}</td><td>{n(v,1)}</td><td>{int(f[8:])} {MES[int(f[5:7])-1][:3]}</td></tr>'
bar=f'<div class="cgem-pv" style="grid-template-columns:repeat(3,minmax(0,1fr))">'+''.join(f'<div style="background:{COL[l] if l==u["nivel"] else "#3a3a3f"};color:{TXT[l] if l==u["nivel"] else "#d2d2d7"};padding:12px 6px"><b>{l.capitalize()}</b></div>' for l in ('bajo','moderado','alto'))+'</div>'
con=[TT[k] for k in TT if TT[k]['ultimo']['granos_m3']>0]; sin=[TT[k] for k in TT if TT[k]['ultimo']['granos_m3']==0]
mad=cab('Polen en Madrid hoy','Niveles por tipo y previsión',frase,[('prevision','Previsión'),('tipos','Tipos'),('captadores','Captadores'),('ano','El año 2026'),('calendario','Calendario'),('escala','La escala')],'Datos reales del 31 de diciembre de 2026. La tabla de la escala está pendiente de que la confirme la red española. Los enlaces a tipos y captadores se activan con las páginas definitivas.')
mad+=f'''<div class="cgem-m"><div class="cgem-c cgem-negro s7"><p class="cgem-t">Lo que más hay en el aire</p><p class="cgem-v cgem-g">{dom["nombre"]}</p><p class="cgem-l">Nivel {u["nivel"]}: {granos(u["granos_m3"])} por m³</p>{bar}<p class="cgem-d cgem-pie">Medido el {fe(u["fecha"])} con {de(nc)} de los tres que hay en la ciudad{" (Barrio de Salamanca)" if nc==1 else ""}. El recuento se hace a mano, al microscopio, y se publica con varios días de retraso.</p></div><div class="cgem-c cgem-azul s5" id="prevision"><p class="cgem-t">Previsión de ciprés</p>{prev("cipres")}<p class="cgem-d cgem-pie">{acierto}</p></div></div>'''
mad+=sec('tipos','Tipo a tipo',f'Los {len(TT)} tipos de polen que cuenta la red, con su última medición.')
mad+='<div class="cgem-m">'+''.join(f'<div class="cgem-c s4"><p class="cgem-t">{z["nombre"]}</p><p class="cgem-v cgem-md">{n(z["ultimo"]["granos_m3"],1)}<span> granos/m³</span></p>{ni(z["ultimo"]["nivel"]) .replace("<span ","<span style=align-self:flex-start ",0)}<p class="cgem-d">{fe(z["ultimo"]["fecha"]).capitalize()}</p></div>' for z in con)+f'<div class="cgem-c {"s8" if len(con)==1 else "s12"}" {"style=grid-column:span_8".replace("_"," ") if 0 else ""}><p class="cgem-t">A cero ese día</p><div class="cgem-of" style="margin-top:6px">'+''.join(f'<span>{z["nombre"]}</span>' for z in sin)+'</div><p class="cgem-d cgem-pie">Es lo normal a finales de diciembre. Las gramíneas y el olivo vuelven en primavera.</p></div></div>'
mad+=sec('captadores','Captador a captador','Ciprés en los diez captadores de la Comunidad de Madrid. Cada uno publica a su ritmo: mira la fecha. Granos por m³ de aire.')+f'<div class="cgem-c s12"><table class="cgem-tab"><thead><tr><th>Captador</th><th>Nivel</th><th>Granos</th><th>Medido</th></tr></thead><tbody>{"".join(cap(c) for c in C)}</tbody></table></div>'
mad+=sec('ano','Cómo ha sido 2026 en Madrid','Días de nivel alto en la ciudad, frente a lo normal a estas alturas del año.')+'<div class="cgem-m">'+comp('gramineas','Gramíneas')+comp('platano','Plátano de sombra')+comp('olivo','Olivo')+f'<div class="cgem-c s12"><p class="cgem-t">Gramíneas, día a día</p><div class="cgem-grf">{graf("gramineas")}</div><p class="cgem-d">Granos por m³, media de los captadores de la ciudad. La escala vertical se comprime hacia arriba para que se vean los días bajos.</p></div></div>'
mad+=sec('calendario','Qué polen toca cada mes','El nivel habitual en Madrid en el momento fuerte de cada mes, según las mediciones de 2010 a 2025.')+f'<div class="cgem-c s12">{cal()}</div>'
mad+=ESCT
g=[x for x in L('archivo/polen/prueba_prevision.json')['pruebas'] if x['retraso_medicion']==3 and x['dias_vista']==1]
NM={'cipres':'Ciprés','platano':'Plátano de sombra','gramineas':'Gramíneas'}
mad+=sec('acierto','Cuánto acierta la previsión','Es un cálculo nuestro: junta la última medición, el calendario de Madrid y el tiempo previsto. Lo probamos en 2024, 2025 y 2026 sin que conociera esos años.')+'<div class="cgem-c s12"><table class="cgem-tab"><thead><tr><th>Un día antes</th><th>De 100 días altos, avisa de</th><th>De 100 avisos, se cumplen</th><th>Días altos</th></tr></thead><tbody>'+''.join(f'<tr><td>{NM[x["tipo"]]}</td><td><b>{x["prevision"]["detecta"][0]}</b><br>(entre {x["prevision"]["detecta"][1]} y {x["prevision"]["detecta"][2]})</td><td><b>{x["prevision"]["acierta"][0]}</b><br>(entre {x["prevision"]["acierta"][1]} y {x["prevision"]["acierta"][2]})</td><td>{x["prevision"]["altos"]}</td></tr>' for x in g)+'</tbody></table><p class="cgem-d" style="margin-top:12px">No damos previsión de olivo ni de ortigas: en las pruebas no acierta lo suficiente.</p></div>'
mad+=sec('preguntas','Preguntas frecuentes')+faq([('¿Por qué el último dato no es de hoy?','Porque el polen se cuenta al microscopio. Cada captador recoge aire durante 24 horas, un técnico cuenta los granos y la red publica el resultado días después. Por eso ponemos la fecha en cada cifra.'),('¿Qué polen hay en Madrid en invierno?','Sobre todo el de ciprés y arizónica, que aparece en otoño y suele tener su momento fuerte en febrero. También el aliso, en enero y febrero.'),('¿Cuándo empieza el polen de gramíneas en Madrid?','Lo habitual es que suba en abril y que mayo sea el mes más fuerte. Baja en junio y en julio queda poco.'),('¿De dónde salen los datos?','De la Red Palinocam de la Comunidad de Madrid, que tiene diez captadores, tres de ellos en la ciudad. La cifra de Madrid es la media de los que tienen dato ese día.')])+FU
# ---------- HUB
CY={'avila','burgos','leon','palencia','salamanca','segovia','soria','valladolid','zamora'}; MED=CY|{'alava','guipuzcoa','zaragoza','madrid'}
svg=open('/home/claude/repo/scripts/polen/boceto/esp.svg').read(); svg=re.sub(r'<g class="tx".*?</g>','',svg,flags=re.S).replace('Mapa de España: agua embalsada por provincia','Mapa de España: de dónde sale el dato de polen de cada provincia')
svg=re.sub(r'<a href="/embalses-(?:de-)?([^/]+)/"><path d="([^"]+)"[^>]*></path></a>',lambda m:f'<path d="{m[2]}" fill="{COL[u["nivel"]] if m[1]=="madrid" else "#0058b0" if m[1] in MED else "#cfe3f7"}"><title>{m[1].replace("-"," ").title()}</title></path>',svg)
sp=re.findall(r'<path class="s" d="([^"]+)"',svg)
def xy(d):
    q=[(float(a),float(b)) for a,b in re.findall(r'(-?[\d.]+),(-?[\d.]+)',d)];return sum(a for a,_ in q)/len(q),sum(b for _,b in q)/len(q)
for d in sp:
    x,y=xy(d); c='#e6e6eb' if x<260 and y>500 else '#0058b0' if y<120 and x<520 else '#cfe3f7'
    print('sin embalses',round(x),round(y),c); svg=svg.replace(f'<path class="s" d="{d}"',f'<path fill="{c}" d="{d}"')
hub=cab('Polen en España hoy','Niveles por ciudad y previsión',f'En Madrid, el último recuento ({fe(u["fecha"])}) da nivel <b>{u["nivel"]}</b> de {art}. A finales de diciembre es el ciprés el que manda: las gramíneas y el olivo no vuelven hasta la primavera.',[('mapa','El mapa'),('calendario','Calendario'),('ano','El año 2026'),('escala','La escala'),('preguntas','Preguntas')],'De momento solo Madrid tiene datos conectados. Antes de publicar entran las otras 13 ciudades con medición y, después, las que salen de un modelo.')
hub+=f'''<div class="cgem-m"><div class="cgem-c cgem-negro s7"><p class="cgem-t">Madrid</p><p class="cgem-v cgem-g">{dom["nombre"]}</p><p class="cgem-l">Nivel {u["nivel"]}: {granos(u["granos_m3"])} por m³</p>{bar}<p class="cgem-d cgem-pie">Medido el {fe(u["fecha"])}.</p><a class="cgem-bt" style="margin-top:14px" href="/?page_id=MADID&amp;preview=true">Ver el polen en Madrid</a></div><div class="cgem-c cgem-azul s5"><p class="cgem-t">Los próximos días en Madrid</p>{prev("cipres")}<p class="cgem-d cgem-pie">Ciprés. Previsión experimental: su acierto está en la página de Madrid.</p></div></div>'''
hub+=sec('mapa','Dónde se mide y dónde se calcula','En 14 ciudades hay un captador con datos abiertos. En otras 36 solo podemos ofrecer un modelo, y lo decimos.')+f'''<div class="cgem-c s12"><div class="cgem-mapa2">{svg}<div class="cgem-ley2"><span><i style="background:{COL[u["nivel"]]}"></i><span><b>Madrid: nivel {u["nivel"]}</b><em>Medido el {fe(u["fecha"])}</em></span></span><span><i style="background:#0058b0"></i><span><b>Con medición abierta</b><em>Zaragoza, Bilbao, San Sebastián, Vitoria y las nueve capitales de Castilla y León</em></span></span><span><i style="background:#cfe3f7"></i><span><b>Solo modelo</b><em>El programa europeo Copernicus, sin captador que lo confirme. Ceuta y Melilla están aquí</em></span></span><span><i style="background:#e6e6eb"></i><span><b>Sin dato</b><em>Canarias queda fuera del modelo europeo</em></span></span></div></div></div>'''
hub+=sec('calendario','Qué polen toca cada mes','Calendario de Madrid, con las mediciones de 2010 a 2025. En el sur la primavera se adelanta y en el norte se retrasa.'.replace(' En el sur la primavera se adelanta y en el norte se retrasa.',''))+f'<div class="cgem-c s12">{cal()}</div>'
hub+=sec('ano','2026 en Madrid, en días de nivel alto')+'<div class="cgem-m">'+comp('gramineas','Gramíneas')+comp('platano','Plátano de sombra')+comp('olivo','Olivo')+'</div>'
hub+=ESCT+sec('preguntas','Preguntas frecuentes')+faq([('¿Qué diferencia hay entre medir y calcular?','Un captador aspira aire y un técnico cuenta los granos: eso es una medición. Un modelo calcula cuánto polen debería haber según la vegetación y el tiempo. En Madrid lo hemos comparado y el modelo europeo se queda muy corto: no señaló ninguno de los días de nivel alto de gramíneas de 2025 y 2026.'),('¿Qué hago si tengo síntomas?','Consulta a tu médico o a un alergólogo. Aquí contamos cuánto polen hay en el aire, no qué tratamiento seguir.'),('¿Por qué faltan Canarias?','Porque el modelo europeo no llega hasta las islas y no hemos encontrado mediciones abiertas y al día.')]).replace('¿Por qué faltan Canarias?','¿Por qué no está Canarias?')+FU
def poda(h):
    m=re.search(r'<style>(.*?)</style>',h,re.S); body=h[m.end():]; cl=set(' '.join(re.findall(r'class="([^"]+)"',body)).split())
    def ok(sel): return all(c in cl for c in re.findall(r'\.([a-zA-Z][\w-]*)',sel))
    def reg(t):
        o='';i=0
        while i<len(t):
            j=t.find('{',i)
            if j<0:break
            s=t[i:j];d=1;k=j+1
            while d: d+= (t[k]=='{')-(t[k]=='}');k+=1
            b=t[j+1:k-1]
            if s.strip().startswith('@'):
                r=reg(b); o+=f'{s}{{{r}}}' if r else ''
            else:
                q=[x for x in s.split(',') if ok(x)]
                if q:o+=','.join(q)+'{'+b+'}'
            i=k
        return o
    return h[:m.start()]+'<style>'+reg(m[1])+'</style>'+body
for nom,h in(('madrid',mad),('hub',hub)):
    t=poda(pag(h)).replace('MADID',__import__('sys').argv[1] if len(__import__('sys').argv)>1 else '0'); open(f'/home/claude/polen-{nom}.html','w').write(t); print(nom,len(t.encode()),hashlib.sha256(t.encode()).hexdigest())
print(frase)
