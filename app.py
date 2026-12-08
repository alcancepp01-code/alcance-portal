import os,sqlite3,secrets,hashlib,hmac,time,re,base64
from pathlib import Path
from html import escape
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import parse_qs,urlsplit
from http.cookies import SimpleCookie
ROOT=Path(__file__).resolve().parent
DB=os.getenv('ALCANCE_DB',str(ROOT/'alcance.sqlite3'))
SECURE=os.getenv('SECURE_COOKIE')=='1'
ROUTE={'Comercial':'com','Administrativa':'adm','Financeira':'fin','Parceiros / Fornecedores':'parc'}
STAGES=['Interesse recebido','Briefing em andamento','Escopo alinhado','Proposta em avaliação','Aprovação em andamento']
ICON={}
PHASES=['Pré-produção','Evento','Pós-produção','Entrega e aprovação','Encerrado']
TYPES=['Contrato','Pedido','Compra','Parcela','Entrega']
METHODS=['Pix','Transferência','Boleto','Cartão de crédito','Cartão de débito','Dinheiro','Cheque','Parcelado no cartão']
PAYSTATUS=['Pendente','Pago','Parcial','Atrasado','Cancelado']
STATUS={'Contrato':['Pendente','Assinado'],'Pedido':['Recebido','Em análise','Aguardando aprovação','Aprovado','Recusado','Convertido'],'Compra':['Confirmada','Recebida','Cancelada'],'Parcela':['Pendente','Paga','Cancelada'],'Entrega':['Disponível','Ajuste solicitado','Aprovada']}
ROLES=['admin','comercial','administrativo','compras','financeiro','cliente']
AREAS={'Comercial':('com',['Funil','Metas','Propostas']),
 'Administrativa':('adm',['Projetos','Agenda','Equipe','Entregas']),
 'Compras':('compras',['Pedidos','Fornecedores']),
 'Financeira':('fin',['A receber','A pagar','Fluxo de caixa','Margem']),
 'Parceiros / Fornecedores':('parc',['Cadastro','Contatos','Notas e histórico'])}
ACCESS={'Contrato':{'comercial'},'Pedido':{'financeiro','administrativo'},'Compra':{'financeiro'},'Parcela':{'financeiro'},'Entrega':{'administrativo'}}
def db():
 c=sqlite3.connect(DB,timeout=10); c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON'); return c
def password(p,s=None):
 s=s or secrets.token_hex(16);return s+':'+hashlib.scrypt(p.encode(),salt=bytes.fromhex(s),n=2**14,r=8,p=1).hex()
def init():
 with db() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS clients(id INTEGER PRIMARY KEY,name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,email TEXT UNIQUE NOT NULL,pw TEXT NOT NULL,role TEXT NOT NULL,client INTEGER REFERENCES clients,themedark INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,uid INTEGER REFERENCES users,csrf TEXT,expires INTEGER);
CREATE TABLE IF NOT EXISTS deals(id INTEGER PRIMARY KEY,client INTEGER REFERENCES clients,name TEXT,kind TEXT,source TEXT,stage INTEGER DEFAULT 0,result TEXT DEFAULT 'Aberta',owner TEXT,next TEXT,due TEXT,brief TEXT DEFAULT '',scope TEXT DEFAULT '',offer TEXT DEFAULT '',amount INTEGER DEFAULT 0,valid TEXT DEFAULT '',approval TEXT DEFAULT '',loss TEXT DEFAULT '',contract BLOB);
CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY,deal INTEGER UNIQUE REFERENCES deals,phase INTEGER DEFAULT 0,milestone TEXT DEFAULT 'Planejar briefing de produção');
CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY,project INTEGER REFERENCES projects,type TEXT,title TEXT,status TEXT,cents INTEGER DEFAULT 0,doc BLOB,parent INTEGER UNIQUE REFERENCES items);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,project INTEGER REFERENCES projects,deal INTEGER REFERENCES deals,actor TEXT,message TEXT,public INTEGER DEFAULT 0,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS attempts(ip TEXT,t INTEGER);
CREATE TABLE IF NOT EXISTS receivables(id INTEGER PRIMARY KEY,project INTEGER,client INTEGER,desc TEXT,due TEXT,cents INTEGER,method TEXT,status TEXT DEFAULT 'Pendente',doc BLOB,note TEXT);
CREATE TABLE IF NOT EXISTS payables(id INTEGER PRIMARY KEY,desc TEXT,supplier TEXT,due TEXT,cents INTEGER,category TEXT,status TEXT DEFAULT 'Pendente',project INTEGER,doc BLOB);
CREATE TABLE IF NOT EXISTS invoices(id INTEGER PRIMARY KEY,project INTEGER,client INTEGER,number TEXT,issued TEXT,cents INTEGER,status TEXT DEFAULT 'Emitida',note TEXT);
CREATE TABLE IF NOT EXISTS cashflow(id INTEGER PRIMARY KEY,day TEXT,desc TEXT,kind TEXT,cents INTEGER,ref TEXT);
CREATE TABLE IF NOT EXISTS goals(id INTEGER PRIMARY KEY,month TEXT UNIQUE,owner TEXT,cents INTEGER);
CREATE TABLE IF NOT EXISTS proposals(id INTEGER PRIMARY KEY,deal INTEGER,client INTEGER,version TEXT,cents INTEGER,valid TEXT,status TEXT DEFAULT 'Rascunho',note TEXT);
CREATE TABLE IF NOT EXISTS suppliers(id INTEGER PRIMARY KEY,name TEXT,contact TEXT,note TEXT);
CREATE TABLE IF NOT EXISTS team(id INTEGER PRIMARY KEY,name TEXT,role TEXT,contact TEXT,day TEXT);
CREATE TABLE IF NOT EXISTS agenda(id INTEGER PRIMARY KEY,project INTEGER,day TEXT,place TEXT,crew TEXT,note TEXT);''')
  if not c.execute('SELECT 1 FROM users LIMIT 1').fetchone():
   p=os.getenv('ALCANCE_ADMIN_PASSWORD',''); e=os.getenv('ALCANCE_ADMIN_EMAIL','admin@alcance.local').lower()
   if len(p)<12: raise SystemExit('Configure ALCANCE_ADMIN_PASSWORD com pelo menos 12 caracteres.')
   c.execute('INSERT INTO users(email,pw,role) VALUES(?,?,?)',(e,password(p),'admin'))
def esc(s):return escape(str(s if s is not None else ''),quote=True)
def money(n):return 'R$ '+format(n/100,',.2f').translate(str.maketrans(',.','.,'))
def select(k,opts,current=None):return '<select name="'+k+'">'+''.join(f'<option value="{esc(v)}" {"selected" if str(v)==str(current) else ""}>{esc(t)}</option>' for v,t in opts)+'</select>'
def inp(k,label,v='',typ='text',req=False):return f'<label>{esc(label)}<input type="{typ}" name="{k}" value="{esc(v)}" maxlength="300" {"required" if req else ""}></label>'
def pdf(k='doc'):return f'<label>PDF (opcional, até 4 MB)<input type="file" accept="application/pdf" data-pdf="{k}"><input type="hidden" name="{k}"></label>'
CSS='''*{box-sizing:border-box}body{margin:0;background:#0b0c17;color:#f0f2ff;font:16px/1.5 system-ui}body.client:not([data-theme="dark"]){background:#fff;color:#19253b}
html[data-theme="light"]{--bg:#f6f7fb;--card:#ffffff;--line:#dde3ef;--ink:#16203a;--soft:#5b6580;--accent:#1f49b0}
body[data-theme="light"],html[data-theme="light"] body{background:#f6f7fb;color:#16203a}
html[data-theme="light"] .card,html[data-theme="light"] details{background:#fff;border-color:#dde3ef;box-shadow:0 4px 18px #1b2a4d0d}
html[data-theme="light"] p,html[data-theme="light"] small{color:#5b6580}
html[data-theme="light"] input,html[data-theme="light"] select{background:#fff;color:#16203a;border-color:#bcc7dd}
html[data-theme="light"] header{border-color:#dde3ef}
html[data-theme="light"] nav.tabs a{border-color:#c3cee4}
html[data-theme="light"] a{color:#1f49b0}
html[data-theme="light"] button,html[data-theme="light"] .chip{background:#1f49b0;color:#fff;border-color:#1f49b0}
html[data-theme="light"] .btn-ghost{background:transparent;color:#1f49b0}header{border-bottom:1px solid #77778555}header div,main{max-width:1180px;margin:auto;padding:20px}header div{display:flex;align-items:center;gap:18px;flex-wrap:wrap}header strong{letter-spacing:.13em;margin-right:auto}a{color:#63f9df}body.client a{color:#214baf}h1{font-size:clamp(32px,5vw,58px);letter-spacing:-.055em;margin:8px 0}h2,h3{margin:4px 0 12px}p{margin:8px 0 15px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:14px;margin:15px 0}.card,details{background:#17172b;border:1px solid #494469;border-radius:14px;padding:17px;margin-bottom:10px}.client .card,.client details{background:#f7f9ff;border-color:#dbe4f3}form{display:flex;gap:10px;flex-wrap:wrap;align-items:end;margin:12px 0}label{display:grid;gap:4px;max-width:100%}input,select,button{max-width:100%;font:inherit;padding:8px;border-radius:7px;border:1px solid #8588a2;background:#111226;color:white}.client input,.client select{background:white;color:#19253b}button{cursor:pointer;background:#67fce5;color:#10202c;font-weight:700}.client button{background:#2449a8;color:white}.chip{display:inline-block;padding:4px 10px;border-radius:20px;border:1px solid #8588a2}nav{display:flex;gap:12px;flex-wrap:wrap}.line{border-top:1px solid #77778555;padding:10px 0}summary{cursor:pointer;font-weight:bold}.error{border:1px solid #dc7979;padding:10px}.compact{margin:0}small{opacity:.84}'''
JS="""for(const f of document.querySelectorAll('form')){f.addEventListener('submit',async e=>{const list=[...f.querySelectorAll('[data-pdf]')].filter(x=>x.files.length);if(!list.length||f.dataset.ready)return;e.preventDefault();try{for(const x of list){if(x.files[0].size>4194304)throw Error('PDF acima de 4 MB.');f.elements[x.dataset.pdf].value=(await new Promise((ok,no)=>{const r=new FileReader();r.onload=()=>ok(r.result);r.onerror=no;r.readAsDataURL(x.files[0])})).split(',')[1]}f.dataset.ready='1';f.requestSubmit()}catch(err){alert(err.message||'Não foi possível ler o PDF.')}})}"""
class Invalid(Exception):pass
class H(BaseHTTPRequestHandler):
 def setup(self):super().setup();self.connection.settimeout(15)
 def respond(self,body,code=200,content='text/html; charset=utf-8',headers=()):
  if isinstance(body,str):body=body.encode()
  self.send_response(code);self.send_header('Content-Type',content);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','same-origin');self.send_header('Content-Security-Policy',"default-src 'none'; img-src data: 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
  for k,v in headers:self.send_header(k,v)
  self.end_headers();self.wfile.write(body)
 def redirect(self,path,cookie=''):
  self.respond('',303,headers=[('Location',path)]+([('Set-Cookie',cookie)] if cookie else []))
 def cookie(self,v):return 'alcance='+v+'; Path=/; HttpOnly; SameSite=Lax'+('; Secure' if SECURE else '')+('; Max-Age=0' if not v else '')
 def auth(self,c):
  co=SimpleCookie();co.load(self.headers.get('Cookie',''));t=co.get('alcance');self.token=t.value if t else '';self.u=c.execute('SELECT u.*,s.csrf FROM sessions s JOIN users u ON u.id=s.uid WHERE s.token=? AND s.expires>?',(self.token,int(time.time()))).fetchone();self.role=self.u['role'] if self.u else ''
 def page(self,title,body,code=200):
  theme='Tema: claro' if self.u and not self.u['themedark'] else 'Tema: escuro'
  nav='<a href="/">Site</a>'+self.form('theme','<button class="btn-ghost">Tema: '+theme+'</button>',compact=True)
  if self.u:nav+='<a href="/portal">Início do portal</a>'+self.form('logout','<button>Sair</button>',compact=True)
  self.respond(f'<!doctype html><html lang="pt-BR" data-theme="{"light" if self.u and not self.u["themedark"] else "dark"}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)} | Alcance</title><style>{CSS}</style><body class="{"client" if not self.u or self.role=="cliente" else "staff"}" data-theme="{"light" if self.u and not self.u["themedark"] else "dark"}"><header><div><strong>ALCANCE / PORTAL</strong>{nav}</div></header><main>{body}</main><script>{JS}</script></body></html>',code)
 def form(self,act,body,extra=None,compact=False):
  vals={'act':act,**(extra or {})};
  if self.u:vals['csrf']=self.u['csrf']
  return '<form method="post" action="/action" '+('class="compact"' if compact else '')+'>'+''.join(f'<input type="hidden" name="{k}" value="{esc(v)}">' for k,v in vals.items())+body+'</form>'
 def row(self,c,q,args):
  r=c.execute(q,args).fetchone()
  if not r:raise Invalid('Registro indisponível.')
  return r
 def project(self,c,i):
  r=self.row(c,'SELECT p.*,d.client,d.name,d.scope,d.amount FROM projects p JOIN deals d ON d.id=p.deal WHERE p.id=?',(i,))
  if self.role=='cliente' and r['client']!=self.u['client']:raise Invalid('Registro indisponível.')
  return r
 def permitted(self,*roles):
  if self.role not in roles and self.role!='admin':raise Invalid('Ação não autorizada.')
 def audit(self,c,msg,p=None,d=None,pub=0):c.execute('INSERT INTO audit(project,deal,actor,message,public) VALUES(?,?,?,?,?)',(p,d,self.u['email'],msg,pub))
 def do_GET(self):
  path=urlsplit(self.path).path
  with db() as c:
   self.auth(c)
   try:
    if path=='/':
     s=(ROOT/'site.html').read_text();s=s.replace('<a href="#portfolio">Portfólio</a></nav>','<a href="#portfolio">Portfólio</a><a href="/portal"><strong>Portal Alcance</strong></a></nav>');s=s.replace('</main>','<section><div class="wrap"><a class="btn" href="/portal">Acessar portal Alcance ↗</a></div></section></main>'); n=os.getenv('ALCANCE_WHATSAPP','');
     if re.fullmatch(r'[1-9][0-9]{9,14}',n):s=s.replace('</body>',f'<a class="btn" style="position:fixed;right:16px;bottom:16px;z-index:9" href="https://wa.me/{n}?text=Ol%C3%A1%2C%20Alcance%21%20Gostaria%20de%20um%20or%C3%A7amento." target="_blank" rel="noopener noreferrer">WhatsApp ↗</a></body>')
     return self.respond(s)
    if not self.u:
     if path in ('/portal','/login'):return self.page('Entrar','<h1>Entre no portal</h1><p>Acesse com a conta fornecida pela Alcance.</p>'+self.form('login',inp('email','E-mail',typ='email',req=True)+inp('pw','Senha',typ='password',req=True)+'<button>Entrar</button>'))
     return self.page('Acesso restrito','<p><a href="/portal">Entre para continuar.</a></p>',403)
    if path=='/portal':
     from urllib.parse import parse_qs as _pq
     sec=_pq(urlsplit(self.path).query).get('sec',[''])[0]
     q=_pq(urlsplit(self.path).query); self.tab=q.get('tab',[''])[0]
     if sec=='fin':return self.finance(c,q.get('tab',['receber'])[0])
     if sec in ('com','adm','compras','parc'):return self.area(c,sec)
     if self.role=='cliente':return self.home(c)
     return self.dispatch(c)
    m=re.fullmatch(r'/(project|deal|file)/(\d+)',path)
    if m:
     k,i=m.group(1),int(m.group(2));
     if k=='project':return self.show_project(c,self.project(c,i))
     if k=='deal':self.permitted('comercial');return self.show_deal(c,self.row(c,'SELECT * FROM deals WHERE id=?',(i,)))
     doc=self.row(c,'SELECT * FROM items WHERE id=? AND doc IS NOT NULL',(i,));self.project(c,doc['project']);return self.respond(doc['doc'],content='application/pdf',headers=[('Content-Disposition',f'attachment; filename="alcance-{i}.pdf"')])
    return self.page('Indisponível','<p>Página indisponível.</p>',404)
   except Invalid as e:return self.page('Indisponível',f'<p>{esc(e)}</p>',404)


 def area(self,c,sec=''):
  self.permitted('comercial','administrativo','compras','financeiro')
  tabs={'compras':[('pedidos','Pedidos'),('fornecedores','Fornecedores')],
        'parc':[('cadastro','Cadastro'),('contatos','Contatos'),('historico','Notas e histórico')],
        'com':[('funil','Funil'),('metas','Metas'),('propostas','Propostas')],
        'adm':[('projetos','Projetos'),('agenda','Agenda'),('equipe','Equipe')]}
  key={'com':'Comercial','adm':'Administrativa','compras':'Compras','parc':'Parceiros / Fornecedores'}[sec]
  b='<h1>'+key+'</h1><nav class="tabs">'+''.join(f'<a href="/portal?sec={sec}&tab={k}">{v}</a>' for k,v in tabs[sec])+'</nav>'
  tab=self.tab
  if sec=='com':
   if tab=='funil':
    deals=c.execute('SELECT * FROM deals ORDER BY id DESC').fetchall();opened=[d for d in deals if d['result']=='Aberta']
    b+='<div class="grid">'+''.join(f'<article class="card stage"><h3>{s}</h3>'+''.join(f'<div class="line"><a href="/deal/{d["id"]}">{esc(d["name"])}</a><br><small>{esc(d["owner"])} · {esc(d["due"])}</small></div>' for d in opened if d['stage']==i)+'</article>' for i,s in enumerate(STAGES))+'</div>'
   elif tab=='metas':
    g=c.execute('SELECT * FROM goals ORDER BY month DESC').fetchall()
    b+='<table><tr><th>Mês</th><th>Responsável</th><th>Meta</th><th>Vendido</th><th>Atingido</th></tr>'
    for x in g:
     won=c.execute("SELECT coalesce(sum(amount),0) v FROM deals WHERE result='Ganha' AND substr(due,1,7)=?",(x['month'],)).fetchone()['v']
     b+=f'<tr><td>{esc(x["month"])}</td><td>{esc(x["owner"])}</td><td>{money(x["cents"])}</td><td>{money(won)}</td><td>{won/x["cents"]:.0%}</td></tr>' if x['cents'] else ''
    b+='</table>'+self.form('goal',inp('month','Mês (AAAA-MM)',time.strftime('%Y-%m'),req=True)+inp('owner','Responsável')+inp('cents','Meta em centavos',typ='number',req=True)+'<button>Definir meta</button>')
   else:
    pr=c.execute('SELECT p.*,d.name deal_name FROM proposals p LEFT JOIN deals d ON d.id=p.deal ORDER BY p.id DESC').fetchall()
    b+=''.join(f'<div class="line"><strong>#{x["id"]} {esc(x["version"])}</strong> · {esc(x["deal_name"] or "")} · {money(x["cents"])} · válida até {esc(x["valid"])} · <strong>{esc(x["status"])}</strong>'+self.form('prop_status',select('status',[(v,v) for v in ['Rascunho','Enviada','Aceita','Recusada']],x['status'])+'<button>Atualizar</button>',{'id':x['id']})+'</div>' for x in pr)
    b+='<details><summary>Nova proposta</summary>'+self.form('proposal',inp('deal','Oportunidade (número)',typ='number')+inp('version','Versão/referência',req=True)+inp('cents','Valor em centavos',typ='number',req=True)+inp('valid','Validade',typ='date')+'<button>Criar</button>')+'</details>'
  elif sec=='parc':
   sp=c.execute('SELECT * FROM suppliers ORDER BY name').fetchall()
   if tab=='contatos':
    b+=''.join(f'<div class="line"><strong>{esc(x["name"])}</strong> · {esc(x["contact"])}</div>' for x in sp) or '<p>Nenhum contato cadastrado.</p>'
   elif tab=='historico':
    hist=c.execute('SELECT s.name,x.desc,x.due,x.cents,x.status FROM payables x JOIN suppliers s ON s.name=x.supplier ORDER BY x.due DESC').fetchall()
    b+=''.join(f'<div class="line"><strong>{esc(x["name"])}</strong> · {esc(x["desc"])} · {money(x["cents"])} · vence {esc(x["due"])} · {esc(x["status"])}</div>' for x in hist) or '<p>Sem lançamentos para fornecedores.</p>'
   else:
    b+=''.join(f'<div class="line"><strong>{esc(x["name"])}</strong><br><small>{esc(x["contact"])} — {esc(x["note"])}</small></div>' for x in sp) or '<p>Nenhum parceiro cadastrado.</p>'
    b+='<details><summary>Cadastrar parceiro ou fornecedor</summary>'+self.form('supplier',inp('name','Nome',req=True)+inp('contact','Contato')+inp('note','Observação')+'<button>Cadastrar</button>')+'</details>'
  elif sec=='compras':
   if tab=='fornecedores':
    sp=c.execute('SELECT * FROM suppliers ORDER BY name').fetchall()
    b+=''.join(f'<div class="line"><strong>{esc(x["name"])}</strong> · {esc(x["contact"])}<br><small>{esc(x["note"])}</small></div>' for x in sp) or '<p>Nenhum fornecedor cadastrado.</p>'
    b+='<details><summary>Cadastrar fornecedor</summary>'+self.form('supplier',inp('name','Nome',req=True)+inp('contact','Contato')+inp('note','Observação')+'<button>Cadastrar</button>')+'</details>'
   else:
    pe=c.execute('SELECT i.*,d.name FROM items i JOIN projects p ON p.id=i.project JOIN deals d ON d.id=p.deal WHERE i.type IN ("Pedido","Compra") ORDER BY i.id DESC').fetchall()
    b+=''.join(f'<div class="line"><strong>#{x["id"]} {esc(x["type"])}</strong> · {esc(x["title"])} · {esc(x["name"])}<br><strong>{esc(x["status"])}</strong>'+(f' · {money(x["cents"])}' if x["cents"] else '')+'</div>' for x in pe) or '<p>Sem pedidos registrados.</p>'
  elif sec=='adm':
   if tab=='projetos':
    rr=c.execute('SELECT p.*,d.name FROM projects p JOIN deals d ON d.id=p.deal ORDER BY p.id DESC').fetchall()
    b+='<div class="grid">'+''.join(f'<article class="card stage"><span class="chip">{PHASES[r["phase"]]}</span><h3><a href="/project/{r["id"]}">{esc(r["name"])}</a></h3><p>{esc(r["milestone"])}</p></article>' for r in rr)+'</div>'
   elif tab=='agenda':
    ag=c.execute('SELECT a.*,d.name FROM agenda a LEFT JOIN projects p ON p.id=a.project LEFT JOIN deals d ON d.id=p.deal ORDER BY a.day').fetchall()
    b+=''.join(f'<div class="line"><strong>{esc(a["day"])}</strong> · {esc(a["name"] or "sem projeto")} · {esc(a["place"])}<br><small>Equipe: {esc(a["crew"])} — {esc(a["note"])}</small></div>' for a in ag) or '<p>Sem eventos agendados.</p>'
    b+='<details><summary>Agendar</summary>'+self.form('agenda',inp('project','Projeto (número)',typ='number')+inp('day','Data',typ='date',req=True)+inp('place','Local')+inp('crew','Equipe')+inp('note','Observação')+'<button>Agendar</button>')+'</details>'
   else:
    tm=c.execute('SELECT * FROM team ORDER BY name').fetchall()
    b+=''.join(f'<div class="line"><strong>{esc(t["name"])}</strong> · {esc(t["role"])} · {esc(t["contact"])}</div>' for t in tm) or '<p>Nenhum colaborador cadastrado.</p>'
    b+='<details><summary>Cadastrar colaborador</summary>'+self.form('team',inp('name','Nome',req=True)+inp('role','Função')+inp('contact','Contato')+'<button>Cadastrar</button>')+'</details>'
  self.page(key,b)
 def finance(self,c,sec='receber'):
  self.permitted('financeiro')
  today=time.strftime('%Y-%m-%d')
  rec=c.execute('SELECT r.*,d.name project_name FROM receivables r LEFT JOIN projects p ON p.id=r.project LEFT JOIN deals d ON d.id=p.deal ORDER BY r.due').fetchall()
  pay=c.execute('SELECT * FROM payables ORDER BY due').fetchall()
  inv=c.execute('SELECT i.*,d.name project_name FROM invoices i LEFT JOIN projects p ON p.id=i.project LEFT JOIN deals d ON d.id=p.deal ORDER BY i.id DESC').fetchall()
  late=[r for r in rec if r['status'] in ('Pendente','Parcial','Atrasado') and r['due'] and r['due']<today]
  open_r=sum(r['cents'] for r in rec if r['status'] in ('Pendente','Parcial','Atrasado'));open_p=sum(x['cents'] for x in pay if x['status']=='Pendente')
  tabs=[("receber","A receber"),("pagar","A pagar"),("fluxo","Fluxo de caixa"),("margem","Margem e notas")]
  b='<h1>Financeira</h1><nav class="tabs">'+''.join(f'<a href="/portal?sec=fin&tab={k}">{v}</a>' for k,v in tabs)+'</nav>'
  b+=('<div class="grid">'
      f'<div class="card stat"><div><strong>{money(open_r)}</strong><small>a receber</small></div></div>'
      f'<div class="card stat"><div><strong>{money(open_p)}</strong><small>a pagar</small></div></div>'
      f'<div class="card stat"><div><strong>{len(late)}</strong><small>parcelas em atraso</small></div></div>'
      f'<div class="card stat"><div><strong>{money(open_r-open_p)}</strong><small>saldo projetado</small></div></div></div>')
  if sec=='receber':
   b+='<h2>Contas a receber</h2>'+''.join(f'<div class="line"><strong>#{r["id"]} {esc(r["desc"])}</strong> · {esc(r["project_name"] or "sem projeto")}<br>Vence {esc(r["due"])} · {money(r["cents"])} · {esc(r["method"])} · <strong>{esc(r["status"])}</strong>'+(f'<br><small>{esc(r["note"])}</small>' if r["note"] else '')+self.form('fin_receivable','<button>Alterar status</button>',{'id':r['id']})+self.form('fin_paid','<button>Marcar como pago</button>',{'id':r['id']})+'</div>' for r in rec)
   b+='<details><summary>Nova parcela</summary>'+self.form('fin_new_receivable',
     inp('desc','Descrição',req=True)+inp('due','Vencimento',typ='date',req=True)+inp('cents','Valor em centavos',typ='number',req=True)
     +select('method',[(m,m) for m in METHODS])+inp('project','Projeto (opcional, número)',typ='number')+'<button>Lançar</button>')+'</details>'
  elif sec=='pagar':
   b+='<h2>Contas a pagar</h2>'+''.join(f'<div class="line"><strong>#{x["id"]} {esc(x["desc"])}</strong> · {esc(x["supplier"] or "sem fornecedor")}<br>Vence {esc(x["due"])} · {money(x["cents"])} · {esc(x["category"])} · <strong>{esc(x["status"])}</strong>'+self.form('fin_payable','<button>Marcar como pago</button>',{'id':x['id']})+'</div>' for x in pay)
   b+='<details><summary>Nova despesa</summary>'+self.form('fin_new_payable',
     inp('desc','Descrição',req=True)+inp('supplier','Fornecedor')+inp('due','Vencimento',typ='date',req=True)+inp('cents','Valor em centavos',typ='number',req=True)+inp('category','Categoria')+'<button>Lançar</button>')+'</details>'
  elif sec=='compras':
   pe=c.execute('SELECT i.*,d.name FROM items i JOIN projects p ON p.id=i.project JOIN deals d ON d.id=p.deal WHERE i.type IN ("Pedido","Compra") ORDER BY i.id DESC').fetchall()
   b+='<h2>Compras e pedidos</h2>'+''.join(f'<div class="line"><strong>#{x["id"]} {esc(x["type"])}</strong> · {esc(x["title"])} · {esc(x["name"])}<br><strong>{esc(x["status"])}</strong>'+(f' · {money(x["cents"])}' if x["cents"] else '')+'</div>' for x in pe) or '<p>Sem pedidos registrados.</p>'
   b+='<p><small>Pedidos criados no projeto pelo cliente ou pela equipe. A aprovação do cliente e a conversão em compra acontecem na página do projeto.</small></p>'
  elif sec=='fluxo':
   rows=c.execute("SELECT substr(due,1,7) m,sum(cents) v FROM receivables WHERE status!='Cancelado' GROUP BY m ORDER BY m").fetchall()
   rows2=c.execute("SELECT substr(due,1,7) m,sum(cents) v FROM payables WHERE status!='Cancelado' GROUP BY m ORDER BY m").fetchall()
   d={r['m']:r['v'] for r in rows};d2={r['m']:r['v'] for r in rows2}
   b+='<h2>Fluxo de caixa por mês</h2><table><tr><th>Mês</th><th>Entradas</th><th>Saídas</th><th>Saldo</th></tr>'
   for m in sorted(set(d)|set(d2)):b+=f'<tr><td>{esc(m)}</td><td>{money(d.get(m,0))}</td><td>{money(d2.get(m,0))}</td><td>{money(d.get(m,0)-d2.get(m,0))}</td></tr>'
   b+='</table>'
  else:
   b+='<h2>Margem por evento</h2><table><tr><th>Evento</th><th>Contrato</th><th>Despesas</th><th>Margem</th></tr>'
   for pj in c.execute('SELECT p.id,d.name,d.amount FROM projects p JOIN deals d ON d.id=p.deal ORDER BY p.id DESC').fetchall():
    spent=c.execute('SELECT coalesce(sum(cents),0) v FROM payables WHERE project=?',(pj['id'],)).fetchone()['v']
    marg=pj['amount']-spent;b+=f'<tr><td>{esc(pj["name"])}</td><td>{money(pj["amount"])}</td><td>{money(spent)}</td><td>{money(marg)}</td></tr>'
   b+='</table><h2>Notas fiscais (emissão pelo sistema do GOV)</h2>'
   b+=''.join(f'<div class="line">NF #{esc(i["number"] or i["id"])} · {esc(i["project_name"] or "")} · {money(i["cents"])} · {esc(i["status"])} · emitida {esc(i["issued"] or "")}</div>' for i in inv) or '<p>Nenhuma nota registrada.</p>'
   b+='<details><summary>Registrar nota emitida (emitida no sistema do GOV)</summary>'+self.form('fin_invoice',inp('number','Número da nota',req=True)+inp('project','Projeto (número)',typ='number')+inp('cents','Valor em centavos',typ='number',req=True)+inp('issued','Data de emissão',typ='date')+'<p><small>A emissão é feita no sistema do GOV. Aqui você registra o número e o valor para o controle.</small></p><button>Registrar</button>')+'</details>'
  self.page('Financeira',b)
 def dispatch(self,c):
  b='<h1>Central Alcance</h1>'
  if self.role=='cliente':return self.home(c)
  b+='<div class="grid">'
  for nome,(rota,mods) in AREAS.items():
   link='<a class="textlink" href="/portal?sec=%s">Abrir área ↗</a>'%rota
   b+='<article class="card stage"><h3>'+esc(nome)+'</h3><p>'+esc(" · ".join(mods))+'</p>'+link+'</article>'
  b+='</div>'
  self.page('Central Alcance',b)
 def home(self,c,embed=False):
  client=self.role=='cliente';b='<h1>'+('Meus projetos' if client else 'Central Alcance')+'</h1>'
  if not client and self.role in ('admin','comercial'):
   deals=c.execute('SELECT * FROM deals ORDER BY id DESC').fetchall(); opened=[d for d in deals if d['result']=='Aberta'];won=[d for d in deals if d['result']=='Ganha']; lost=[d for d in deals if d['result']=='Perdida']; rate=f'{len(won)/(len(won)+len(lost)):.0%}' if won or lost else '—'; overdue=sum(bool(d['due']) and d['due']<time.strftime('%Y-%m-%d') for d in opened)
   b+=f'<div class="grid"><div class="card stat">📈<div><strong>{len(opened)}</strong><small>oportunidades abertas</small></div></div><div class="card stat">⏰<div><strong>{overdue}</strong><small>retornos atrasados</small></div></div><div class="card stat">🏆<div><strong>{rate}</strong><small>de ganho entre encerradas</small></div></div><div class="card stat">💰<div><strong>{money(sum(d["amount"] for d in won))}</strong><small>em vendas</small></div></div></div><h2>Funil comercial</h2><div class="grid">'
   for i,s in enumerate(STAGES):b+='<article class="card stage"><h3>'+s+'</h3>'+''.join(f'<div class="line"><a href="/deal/{d["id"]})">{esc(d["name"])}</a><br><small>{esc(d["owner"])} · {esc(d["next"])} · {esc(d["due"])}</small></div>' for d in opened if d['stage']==i)+'</article>'
   b+='</div><details><summary>Negociações encerradas</summary>'+''.join(f'<p><a href="/deal/{d["id"]}">{esc(d["name"])}</a> · {esc(d["result"])} {esc(d["loss"])}</p>' for d in won+lost)+'</details>'
   clients=c.execute('SELECT * FROM clients ORDER BY name').fetchall(); opt=[('', 'Selecione')]+[(r['id'],r['name']) for r in clients]
   b+='<details><summary>Cadastrar cliente e oportunidade</summary>'+self.form('client',inp('name','Nome do cliente ou empresa',req=True)+'<button>Cadastrar cliente</button>')+self.form('deal',select('client',opt)+inp('name','Nome do evento',req=True)+select('kind',[('Social','Social'),('Corporativo','Corporativo')])+inp('source','Origem',req=True)+inp('owner','Responsável',req=True)+inp('next','Próxima ação',req=True)+inp('due','Data do retorno',typ='date',req=True)+'<button>Criar oportunidade</button>')+'</details>'
   if self.role=='admin':b+='<details><summary>Criar acesso para equipe ou cliente</summary>'+self.form('user',inp('email','E-mail',typ='email',req=True)+inp('pw','Senha inicial (12+ caracteres)',typ='password',req=True)+select('role',[(x,x) for x in ROLES])+select('client',opt)+'<button>Criar conta</button>')+'</details>'
  b+='<h2>Projetos</h2><div class="grid">';sql='SELECT p.*,d.name FROM projects p JOIN deals d ON d.id=p.deal'; rr=c.execute(sql+(' WHERE d.client=?' if client else '')+' ORDER BY p.id DESC',(self.u['client'],) if client else ()).fetchall()
  b+=''.join(f'<article class="card stage"><span class="chip">{PHASES[r["phase"]]}</span><h3><a href="/project/{r["id"]}">{esc(r["name"])}</a></h3><p>Próximo marco: {esc(r["milestone"])}</p></article>' for r in rr) or '<p>Nenhum projeto disponível.</p>'
  if embed:return b+'</div>'
  self.page('Início',b+'</div>')
 def show_deal(self,c,d):
  i=d['id']; p=c.execute('SELECT id FROM projects WHERE deal=?',(i,)).fetchone(); b=f'<h1>{esc(d["name"])}</h1><p>{esc(d["kind"])} · {esc(d["source"])} · {esc(d["result"])}</p>'
  if p:b+=f'<a href="/project/{p[0]}">Abrir projeto vinculado ↗</a>'
  if d['result']=='Aberta':
   fields=[('owner','Responsável'),('next','Próxima ação'),('due','Data do retorno'),('brief','Briefing: data, local e necessidade'),('scope','Escopo e entregáveis'),('offer','Versão/referência da proposta'),('valid','Validade da proposta'),('approval','Aprovador, pendência e prazo')]
   b+=self.form('deal_edit',select('stage',enumerate(STAGES),d['stage'])+''.join(inp(k,l,d[k],'date' if k in ('due','valid') else 'text',k in ('owner','next','due')) for k,l in fields)+inp('amount','Valor em centavos',d['amount'],'number')+'<button>Salvar negociação</button>',{'id':i})
   b+='<div class="grid"><div class="card"><h2>Registrar venda ganha</h2><p>Anexe o contrato já assinado. O projeto é criado sem recadastro.</p>'+self.form('win',pdf()+'<button>Registrar venda e criar projeto</button>',{'id':i})+'</div><div class="card"><h2>Registrar perda</h2>'+self.form('lose',inp('loss','Motivo da perda',req=True)+'<button>Encerrar como perdida</button>',{'id':i})+'</div></div>'
  b+='<h2>Histórico comercial</h2>'+self.timeline(c,'deal',i);self.page(d['name'],b)
 def timeline(self,c,kind,i):
  rs=c.execute('SELECT * FROM audit WHERE '+kind+'=?'+(' AND public=1' if self.role=='cliente' else '')+' ORDER BY id DESC LIMIT 100',(i,)).fetchall();return ''.join(f'<p class="line"><small>{esc(r["created"])} UTC</small> · {esc(r["message"])}'+('' if self.role=='cliente' else ' · '+esc(r['actor']))+'</p>' for r in rs) or '<p>Sem movimentações.</p>'
 def show_project(self,c,p):
  i=p['id']; client=self.role=='cliente'; b=f'<h1>{esc(p["name"])}</h1><span class="chip">{PHASES[p["phase"]]}</span><p><strong>Próximo marco:</strong> {esc(p["milestone"])}</p><p>{esc(p["scope"])}</p><nav class="tabs">'+''.join(f'<a href="#m{j}">{t}</a>' for j,t in enumerate(TYPES))+'<a href="#history">🕘 Histórico</a></nav>'
  if self.role in ('admin','administrativo'):b+=self.form('phase',select('phase',enumerate(PHASES),p['phase'])+inp('milestone','Próximo marco visível ao cliente',p['milestone'],req=True)+'<button>Atualizar produção</button>',{'id':i})
  items=c.execute('SELECT * FROM items WHERE project=? ORDER BY id DESC',(i,)).fetchall();b+='<div class="grid">'
  for j,t in enumerate(TYPES):
   allow=self.role=='admin' or self.role in ACCESS[t];b+=f'<section class="card" id="m{j}"><h2>{t}</h2>'
   for x in (x for x in items if x['type']==t):
    xid=x['id']; b+=f'<div class="line"><strong>#{xid} · {esc(x["title"])}</strong><br>{esc(x["status"])}'+(f' · {money(x["cents"])}' if x['cents'] else '')
    if x['doc'] is not None:b+=f'<br><a href="/file/{xid}">Baixar PDF</a>'
    if allow and t!='Pedido':b+=self.form('item_status',select('status',[(s,s) for s in STATUS[t]],x['status'])+'<button>Atualizar</button>',{'id':xid})
    if t=='Pedido':
     if allow and x['status'] in ('Recebido','Em análise'):b+=self.form('quote',inp('amount','Valor em centavos',x['cents'],'number')+'<button>Enviar para aprovação</button>',{'id':xid})
     if client and x['status']=='Aguardando aprovação':b+=self.form('decision',select('status',[('Aprovado','Aprovar'),('Recusado','Recusar')])+'<button>Confirmar decisão</button>',{'id':xid})
     if (self.role in ('admin','financeiro')) and x['status']=='Aprovado':b+=self.form('convert','<button>Gerar compra</button>',{'id':xid})
    if t=='Entrega' and client and x['status']=='Disponível':b+=self.form('delivery',select('status',[('Aprovada','Aprovar'),('Ajuste solicitado','Pedir ajuste')])+inp('note','Observação')+'<button>Enviar resposta</button>',{'id':xid})
    b+='</div>'
   if (allow and t not in ('Contrato','Compra')) or (client and t=='Pedido'):
    fields=inp('title','O que você precisa?' if t=='Pedido' else 'Descrição',req=True)
    if t=='Parcela':fields+=inp('amount','Valor em centavos',typ='number',req=True)
    if t!='Pedido':fields+=pdf()
    b+=self.form('item_add',fields+'<button>'+('Solicitar compra' if t=='Pedido' else 'Adicionar')+'</button>',{'id':i,'type':t})
   b+='</section>'
  self.page(p['name'],b+'</div><section id="history"><h2>Histórico do projeto</h2>'+self.timeline(c,'project',i)+'</section>')
 def do_POST(self):
  if urlsplit(self.path).path!='/action':return self.respond('',404)
  with db() as c:
   self.auth(c)
   try:
    n=int(self.headers.get('Content-Length','0'))
    if not 0<n<=6500000:raise Invalid('Tamanho de requisição inválido.')
    f={k:v[0] for k,v in parse_qs(self.rfile.read(n).decode(),keep_blank_values=True,max_num_fields=30).items()}
    a=f.get('act'); c.execute('BEGIN IMMEDIATE')
    def text(k,required=False):
     v=f.get(k,'').strip()
     if len(v)>300 or (required and not v):raise Invalid('Revise os campos obrigatórios.')
     return v
    def num(k,default=0):
     v=int(f.get(k) or default)
     if not 0<=v<=10000000000:raise Invalid('Número inválido.')
     return v
    def document(required=False):
     b=base64.b64decode(f.get('doc',''),validate=True)
     if not b and not required:return None
     if not b.startswith(b'%PDF-') or len(b)>4194304:raise Invalid('Anexe um PDF válido de até 4 MB.')
     return b
    if a=='login':
     ip=self.client_address[0];now=int(time.time());c.execute('DELETE FROM attempts WHERE t<?',(now-300,))
     if c.execute('SELECT count(*) FROM attempts WHERE ip=?',(ip,)).fetchone()[0]>=15:raise Invalid('Muitas tentativas. Tente novamente mais tarde.')
     u=c.execute('SELECT * FROM users WHERE email=?',(text('email').lower(),)).fetchone(); stored=u['pw'] if u else '0'*32+':'+'0'*128
     if not hmac.compare_digest(password(text('pw'),stored.split(':')[0]),stored) or not u:
      c.execute('INSERT INTO attempts VALUES(?,?)',(ip,now));c.commit();raise Invalid('E-mail ou senha inválidos.')
     c.execute('DELETE FROM sessions WHERE expires<=? OR token=?',(now,self.token)); token=secrets.token_urlsafe(32);c.execute('INSERT INTO sessions VALUES(?,?,?,?)',(token,u['id'],secrets.token_urlsafe(32),now+28800));c.commit();return self.redirect('/portal',self.cookie(token))
    if not self.u or not hmac.compare_digest(f.get('csrf',''),self.u['csrf']):return self.respond('Acesso restrito.',403,'text/plain; charset=utf-8')
    dest='/portal';i=num('id')
    if a=='theme':
     c.execute('UPDATE users SET themedark=? WHERE id=?',(0 if self.u['themedark'] else 1,self.u['id']));dest=urlsplit(self.headers.get('Referer','/portal')).path or '/portal'
    elif a=='logout':
     c.execute('DELETE FROM sessions WHERE token=?',(self.token,));c.commit();return self.redirect('/portal',self.cookie(''))
    if a=='client':
     self.permitted('comercial');c.execute('INSERT INTO clients(name) VALUES(?)',(text('name',True),))
    elif a=='user':
     self.permitted(); role=text('role');pw=text('pw',True);email=text('email',True).lower();cl=num('client') if role=='cliente' else None
     if role not in ROLES or len(pw)<12 or '@' not in email or (role=='cliente' and not cl):raise Invalid('Revise os dados de acesso.')
     c.execute('INSERT INTO users(email,pw,role,client) VALUES(?,?,?,?)',(email,password(pw),role,cl))
    elif a=='deal':
     self.permitted('comercial');kind=text('kind');cl=num('client')
     if not cl or kind not in ['Social','Corporativo']:raise Invalid('Selecione cliente e categoria.')
     cur=c.execute('INSERT INTO deals(client,name,kind,source,owner,next,due) VALUES(?,?,?,?,?,?,?)',(cl,text('name',True),kind,text('source',True),text('owner',True),text('next',True),text('due',True)));i=cur.lastrowid;self.audit(c,'Oportunidade criada.',d=i);dest=f'/deal/{i}'
    elif a in ('deal_edit','win','lose'):
     self.permitted('comercial');d=self.row(c,'SELECT * FROM deals WHERE id=?',(i,));dest=f'/deal/{i}'
     if d['result']!='Aberta':raise Invalid('Negociação encerrada.')
     if a=='deal_edit':
      stage=num('stage');keys=['owner','next','due','brief','scope','offer','valid','approval'];vals=[text(k,j<3) for j,k in enumerate(keys)];amount=num('amount')
      if stage>=len(STAGES) or any(not vals[j] for j in range(3,min(8,3+[0,1,2,4,5][stage]))) or (stage>=3 and not amount):raise Invalid('Preencha os dados exigidos para a etapa.')
      c.execute('UPDATE deals SET stage=?,owner=?,next=?,due=?,brief=?,scope=?,offer=?,valid=?,approval=?,amount=? WHERE id=?',(stage,*vals,amount,i));self.audit(c,'Negociação atualizada: '+STAGES[stage],d=i)
     elif a=='lose':c.execute("UPDATE deals SET result='Perdida',loss=? WHERE id=?",(text('loss',True),i));self.audit(c,'Perda registrada.',d=i)
     else:
      if d['stage']<3:raise Invalid('Registre primeiro a proposta em avaliação.')
      doc=document(True);c.execute("UPDATE deals SET result='Ganha' WHERE id=?",(i,));p=c.execute('INSERT INTO projects(deal) VALUES(?)',(i,)).lastrowid;c.execute("INSERT INTO items(project,type,title,status,doc) VALUES(?,'Contrato','Contrato principal','Assinado',?)",(p,doc));self.audit(c,'Venda ganha e projeto criado.',p=p,d=i,pub=1);dest=f'/project/{p}'
    elif a in ('phase','item_add'):
     p=self.project(c,i);dest=f'/project/{i}'
     if a=='phase':
      self.permitted('administrativo');phase=num('phase')
      if phase>=len(PHASES):raise Invalid('Fase inválida.')
      c.execute('UPDATE projects SET phase=?,milestone=? WHERE id=?',(phase,text('milestone',True),i));self.audit(c,'Produção: '+PHASES[phase],p=i,pub=1)
     else:
      t=text('type'); allowed={'Pedido','Parcela','Entrega'}
      if t not in allowed:raise Invalid('Categoria inválida.')
      self.permitted(*(ACCESS[t]|({'cliente'} if t=='Pedido' else set())));title=text('title',True)
      j=c.execute('INSERT INTO items(project,type,title,status,cents,doc) VALUES(?,?,?,?,?,?)',(i,t,title,STATUS[t][0],num('amount') if t=='Parcela' else 0,document() if t!='Pedido' else None)).lastrowid;self.audit(c,f'{t} #{j} registrado.',p=i,pub=1)
    elif a in ('item_status','quote','decision','convert','delivery'):
     x=self.row(c,'SELECT * FROM items WHERE id=?',(i,));p=x['project'];self.project(c,p);dest=f'/project/{p}';t=x['type'];s=text('status')
     if a=='item_status':
      self.permitted(*ACCESS[t]);
      if t=='Pedido' or s not in STATUS[t]:raise Invalid('Status inválido.')
     elif a=='quote':
      self.permitted(*ACCESS['Pedido']);
      if t!='Pedido' or x['status'] not in ('Recebido','Em análise'):raise Invalid('Pedido indisponível para análise.')
      s='Aguardando aprovação';c.execute('UPDATE items SET cents=? WHERE id=?',(num('amount'),i))
     elif a=='decision':
      if self.role!='cliente' or t!='Pedido' or x['status']!='Aguardando aprovação' or s not in ('Aprovado','Recusado'):raise Invalid('Decisão indisponível.')
     elif a=='convert':
      self.permitted('financeiro');
      if t!='Pedido' or x['status']!='Aprovado':raise Invalid('A compra exige aprovação prévia.')
      s='Convertido';j=c.execute("INSERT INTO items(project,type,title,status,cents,parent) VALUES(?,'Compra',?,'Confirmada',?,?)",(p,x['title'],x['cents'],i)).lastrowid;self.audit(c,f'Compra #{j} vinculada ao pedido #{i}.',p=p,pub=1)
     else:
      if self.role!='cliente' or t!='Entrega' or x['status']!='Disponível' or s not in ('Aprovada','Ajuste solicitado'):raise Invalid('Resposta indisponível.')
      note=text('note',s=='Ajuste solicitado');
      if note:self.audit(c,f'Entrega #{i}: {note}',p=p,pub=1)
     c.execute('UPDATE items SET status=? WHERE id=?',(s,i));self.audit(c,f'{t} #{i}: {s}.',p=p,pub=1)
    else:raise Invalid('Ação indisponível.')
    c.commit();return self.redirect(dest)
   except (Invalid,ValueError,sqlite3.IntegrityError) as e:
    c.rollback();return self.page('Revise a solicitação',f'<h1>Não foi possível concluir</h1><p>{esc(e) if isinstance(e,Invalid) else "Revise os dados: algum valor é inválido ou já existe."}</p><p><a href="/portal">Voltar ao portal</a></p>',400)
if __name__=='__main__':
 init();host=os.getenv('HOST','0.0.0.0');port=int(os.getenv('PORT','8080'))
 class Server(ThreadingHTTPServer):
  allow_reuse_address=True
  def handle_error(self,request,client_address):pass
  def log_message(self,*a):pass
 print(f'Alcance em http://{host}:{port}',flush=True);Server((host,port),H).serve_forever()
