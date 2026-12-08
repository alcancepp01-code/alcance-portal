import base64, http.client, os, re, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from urllib.parse import urlencode
from http.server import ThreadingHTTPServer
import threading
import app
class Portal(unittest.TestCase):
 def test_jornada(self):
  with tempfile.TemporaryDirectory() as tmp:
   app.DB=str(Path(tmp)/'test.sqlite');os.environ['ALCANCE_ADMIN_PASSWORD']='Teste-apenas-2026!';os.environ['ALCANCE_WHATSAPP']='5511999990000';app.init()
   server=ThreadingHTTPServer(('127.0.0.1',0),app.H); thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
   try:
    def req(path, data=None, cookie=''):
     h=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5); h.request('GET' if data is None else 'POST',path,urlencode(data) if data is not None else None,{'Cookie':cookie,'Content-Type':'application/x-www-form-urlencoded'});r=h.getresponse();out=(r.status,r.read(),dict(r.getheaders()));h.close();return out
    def login(email):
     s,_,hdr=req('/action',dict(act='login',email=email,pw='Teste-apenas-2026!'));self.assertEqual(s,303);return hdr['Set-Cookie'].split(';')[0]
    def act(cookie, action, expected=303, **fields):
     page=req('/portal',cookie=cookie)[1];csrf=re.search(rb'name="csrf" value="([^"]+)',page)[1].decode();s,b,_=req('/action',dict(act=action,csrf=csrf,**fields),cookie);self.assertEqual(s,expected,b[:500])
    self.assertIn(b'wa.me/5511999990000',req('/')[1]); self.assertEqual(req('/file/1')[0],403)
    admin=login('admin@alcance.local'); self.assertEqual(req('/action',dict(act='client',name='Sem CSRF'),admin)[0],403)
    for n in range(1,3):
     act(admin,'client',name=f'Empresa {n}');act(admin,'user',email=f'cliente{n}@test.local',pw='Teste-apenas-2026!',role='cliente',client=n)
    act(admin,'user',email='compras@test.local',pw='Teste-apenas-2026!',role='compras');buyer=login('compras@test.local');act(buyer,'client',expected=400,name='Sem permissão')
    act(admin,'deal',client=1,name='Convenção Aurora',kind='Corporativo',source='WhatsApp',owner='Comercial',next='Retornar',due='2026-12-31')
    act(admin,'deal_edit',expected=400,id=1,stage=3,owner='Comercial',next='Retornar',due='2026-12-31')
    act(admin,'deal_edit',id=1,stage=3,owner='Comercial',next='Retornar',due='2026-12-31',brief='Evento em janeiro',scope='Transmissão',offer='v1',valid='2027-01-10',amount=250000)
    document=b'%PDF-1.4\nDocumento de teste'; pdf=base64.b64encode(document).decode()
    act(admin,'win',id=1,doc=pdf);act(admin,'win',expected=400,id=1,doc=pdf)
    one=login('cliente1@test.local');two=login('cliente2@test.local')
    self.assertIn(b'class="client"',req('/portal',cookie=one)[1]); self.assertNotIn(b'Aurora',req('/portal',cookie=two)[1]);self.assertEqual(req('/project/1',cookie=two)[0],404);self.assertEqual(req('/file/1',cookie=two)[0],404);self.assertEqual(req('/file/1',cookie=one)[1],document)
    act(two,'item_add',expected=400,id=1,type='Pedido',title='Sem acesso');act(one,'item_add',id=1,type='Pedido',title='Câmera adicional');act(one,'item_add',id=1,type='Pedido',title='Microfone adicional');act(buyer,'convert',expected=400,id=2);act(buyer,'quote',id=2,amount=40000);act(two,'decision',expected=400,id=2,status='Aprovado');act(one,'decision',id=2,status='Aprovado');act(buyer,'convert',id=2);act(buyer,'convert',expected=400,id=2)
    act(admin,'item_add',id=1,type='Parcela',title='Sinal',amount=100000);act(admin,'item_add',id=1,type='Entrega',title='Seleção inicial',doc=pdf);act(one,'delivery',id=6,status='Ajuste solicitado',note='Revisar seleção');act(admin,'phase',id=1,phase=3,milestone='Aprovar fotos');body=req('/project/1',cookie=one)[1];self.assertIn(b'Aprovar fotos',body);self.assertIn('Microfone adicional'.encode(),body);self.assertIn(b'Ajuste solicitado',body)
   finally:server.shutdown();server.server_close()
if __name__=='__main__': unittest.main()
