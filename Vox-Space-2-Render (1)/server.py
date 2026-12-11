#!/usr/bin/env python3
import argparse, base64, binascii, hmac, json, mimetypes, os, re, secrets, threading, time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
ROOT=Path(__file__).parent/'static'
LOCK=threading.RLock()
INVITE=os.getenv('VOX_INVITE') or secrets.token_urlsafe(18)
ADMIN=os.getenv('VOX_ADMIN') or secrets.token_urlsafe(24)
USERS={}; MEDIA={}; CHANNELS=['ogólny','gaming','off-topic','memes']; VOICES=['Rozmowy','Gaming']
MESSAGES=defaultdict(lambda:deque(maxlen=150)); REPORTS=deque(maxlen=100); BANNED=set()
COLORS=['#a99bff','#55d6b7','#f7bd78','#f49bbf','#83bcff']
EMOJI=['👍','❤️','😂','🔥','🎉','👀']; STATUSES=['Dostępny','Zaraz wracam','Nie przeszkadzać']
MAX_MEDIA=1500000

def same(a,b): return isinstance(a,str) and hmac.compare_digest(a.encode(),b.encode())
def online(u): return time.time()-u['seen']<35

def public(uid,u):
 return dict(id=uid,name=u['name'],color=u['color'],voice=u['voice'] if online(u) else None,muted=u['muted'],status=u['status'],avatar=u['avatar'],online=online(u),admin=u['admin'])
def blocked(a,b): return b in USERS[a]['blocks'] or a in USERS[b]['blocks']
def valid_media(mime,d):
 return {'image/png':lambda:d.startswith(b'\x89PNG\r\n\x1a\n'),'image/jpeg':lambda:d.startswith(b'\xff\xd8\xff'),'image/gif':lambda:d[:6] in (b'GIF87a',b'GIF89a'),'image/webp':lambda:d[:4]==b'RIFF' and d[8:12]==b'WEBP','video/mp4':lambda:d[4:8]==b'ftyp','video/webm':lambda:d[:4]==b'\x1aE\xdf\xa3'}.get(mime,lambda:False)()

class Handler(BaseHTTPRequestHandler):
 def setup(self):
  super().setup(); self.connection.settimeout(15)
 def log_message(self,*args): pass
 def send_data(self,status,typ,data,cache='no-store'):
  self.send_response(status); self.send_header('Content-Type',typ); self.send_header('Content-Length',str(len(data))); self.send_header('Cache-Control',cache)
  self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('X-Frame-Options','DENY')
  self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob:; media-src 'self' blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
  self.send_header('Permissions-Policy','camera=(), microphone=(self), geolocation=()'); self.end_headers(); self.wfile.write(data)
 def reply(self,obj,status=200): self.send_data(status,'application/json; charset=utf-8',json.dumps(obj,ensure_ascii=False).encode())
 def error(self,msg,status=400): return self.reply({'error':msg},status)
 def do_GET(self):
  p=urlparse(self.path).path
  if p=='/health': return self.reply({'ok':True})
  if p.startswith('/media/'):
   with LOCK: item=MEDIA.get(p[7:])
   if not item: return self.error('Brak pliku',404)
   return self.send_data(200,item[0],item[1],'private, max-age=3600')
  if p not in ('/','/style.css','/app.js'): return self.error('Nie znaleziono',404)
  f=ROOT/('index.html' if p=='/' else p[1:]); return self.send_data(200,(mimetypes.guess_type(f)[0] or 'text/plain')+'; charset=utf-8',f.read_bytes())
 def do_POST(self):
  try:
   n=int(self.headers.get('Content-Length','0'))
   if not 0<n<=2100000: return self.error('Za duże żądanie',413)
   if self.headers.get('Content-Type','').split(';')[0]!='application/json': return self.error('Nieprawidłowy format',415)
   b=json.loads(self.rfile.read(n)); assert isinstance(b,dict)
  except (ValueError,UnicodeError,AssertionError): return self.error('Nieprawidłowe dane')
  with LOCK:
   try: return self.action(urlparse(self.path).path,b)
   except (TypeError,ValueError,KeyError,AttributeError): return self.error('Nieprawidłowe dane')
 def action(self,p,b):
  now=time.time()
  for x in USERS.values():
   if not online(x): x['voice']=None; x['signals'].clear()
  if p=='/api/join':
   if not same(b.get('invite'),INVITE): return self.error('Nieprawidłowy kod zaproszenia',403)
   name=str(b.get('name','')).strip()[:28]
   if not name or len(USERS)>=30: return self.error('Podaj nick (limit 30 sesji na uruchomienie)')
   if name.casefold() in BANNED: return self.error('Dostęp zablokowany',403)
   if any(x['name'].casefold()==name.casefold() for x in USERS.values()): return self.error('Nick zajęty. Wybierz inny.',409)
   uid=secrets.token_urlsafe(12); token=secrets.token_urlsafe(32)
   USERS[uid]=dict(name=name,token=token,seen=now,color=COLORS[len(USERS)%len(COLORS)],voice=None,muted=False,signals=deque(maxlen=200),last=0,status=STATUSES[0],avatar=None,blocks=set(),admin=same(b.get('admin'),ADMIN))
   return self.reply(dict(id=uid,token=token,invite=INVITE))
  uid=b.get('id'); u=USERS.get(uid)
  if not u or not same(b.get('token'),u['token']): return self.error('Sesja wygasła. Dołącz ponownie.',401)
  u['seen']=now
  if p=='/api/poll':
   ch=b.get('channel'); signals=list(u['signals']); u['signals'].clear()
   msgs=[]
   for m in MESSAGES[ch] if ch in CHANNELS else []:
    author=USERS.get(m['author']);
    if m['author'] in u['blocks']: continue
    profile=public(m['author'],author) if author else m['profile']
    msgs.append({**m,'name':profile['name'],'color':profile['color'],'avatar':profile['avatar'],'reactions':{e:{'count':len(ids),'mine':uid in ids} for e,ids in m['reactions'].items() if ids}})
   return self.reply(dict(members=[public(i,x) for i,x in USERS.items() if not blocked(uid,i)],channels=CHANNELS,voices=VOICES,messages=msgs,signals=[s for s in signals if s['from'] in USERS and not blocked(uid,s['from'])],blocks=[{'id':i,'name':USERS[i]['name']} for i in u['blocks'] if i in USERS],me=public(uid,u),reports=list(REPORTS) if u['admin'] else []))
  if p=='/api/profile':
   name=str(b.get('name','')).strip()[:28]; status=b.get('status')
   if not name or status not in STATUSES or name.casefold() in BANNED or any(i!=uid and x['name'].casefold()==name.casefold() for i,x in USERS.items()): return self.error('Nick zajęty lub nieprawidłowe ustawienia')
   u['name']=name; u['status']=status
  elif p=='/api/avatar':
   if b.get('remove') is True: new=None
   else:
    mime=b.get('mime'); d=base64.b64decode(b.get('data',''),validate=True)
    if not 0<len(d)<=MAX_MEDIA or not valid_media(mime,d): return self.error('Nieobsługiwany plik lub limit 1,5 MB')
    key=secrets.token_urlsafe(24); MEDIA[key]=(mime,d); new={'url':'/media/'+key,'kind':'video' if mime.startswith('video/') else 'image'}
   if u['avatar']: MEDIA.pop(u['avatar']['url'][7:],None)
   u['avatar']=new
  elif p=='/api/message':
   ch=b.get('channel'); msg=str(b.get('text','')).strip()
   if ch not in CHANNELS or not 1<=len(msg)<=2000: return self.error('Wiadomość: 1–2000 znaków')
   if now-u['last']<.45: return self.error('Zwolnij wysyłanie',429)
   u['last']=now; reply=b.get('reply'); ref=next((x for x in MESSAGES[ch] if x['id']==reply and x['author'] not in u['blocks']),None)
   MESSAGES[ch].append(dict(id=secrets.token_hex(12),author=uid,profile=public(uid,u),text=msg,time=int(now*1000),edited=False,reply=ref['id'] if ref else None,reactions={}))
  elif p in ('/api/edit','/api/delete','/api/react','/api/report'):
   ch=b.get('channel'); mid=b.get('message'); m=next((x for x in MESSAGES[ch] if x['id']==mid),None) if ch in CHANNELS else None
   if not m or m['author'] in u['blocks']: return self.error('Nie ma tej wiadomości',404)
   if p=='/api/edit':
    if m['author']!=uid: return self.error('Tylko autor może edytować',403)
    txt=str(b.get('text','')).strip()
    if not 1<=len(txt)<=2000: return self.error('Wiadomość: 1–2000 znaków')
    m['text']=txt; m['edited']=True
   elif p=='/api/delete':
    if m['author']!=uid and not u['admin']: return self.error('Brak uprawnień',403)
    MESSAGES[ch].remove(m)
   elif p=='/api/react':
    e=b.get('emoji')
    if e not in EMOJI: return self.error('Nieznana reakcja')
    ids=m['reactions'].setdefault(e,[])
    if uid in ids: ids.remove(uid)
    else: ids.append(uid)
   else:
    if m['author']==uid: return self.error('Nie można zgłosić własnej wiadomości')
    if any(r['reporter']==uid and r['message']==mid for r in REPORTS): return self.error('Już zgłoszono')
    REPORTS.append(dict(id=secrets.token_hex(8),reporter=uid,author=m['author'],name=USERS.get(m['author'],{}).get('name','?'),message=mid,channel=ch,text=m['text'],reason=str(b.get('reason',''))[:160]))
  elif p=='/api/block':
   target=b.get('target')
   if target not in USERS or target==uid: return self.error('Nieznany użytkownik')
   if b.get('remove'): u['blocks'].discard(target)
   else: u['blocks'].add(target)
  elif p=='/api/moderate':
   if not u['admin']: return self.error('Brak uprawnień',403)
   r=next((r for r in REPORTS if r['id']==b.get('report')),None)
   if not r: return self.error('Brak zgłoszenia')
   if b.get('delete'):
    for m in list(MESSAGES[r['channel']]):
     if m['id']==r['message']: MESSAGES[r['channel']].remove(m)
   REPORTS.remove(r)
  elif p=='/api/channel':
   if not u['admin']: return self.error('Tylko administrator',403)
   name=str(b.get('name','')).strip().lower().replace(' ','-')
   if not re.fullmatch(r'[\w-]{2,24}',name) or name in CHANNELS or len(CHANNELS)>=12: return self.error('Nieprawidłowa nazwa lub limit kanałów')
   CHANNELS.append(name)
  elif p=='/api/voice':
   room=b.get('room')
   if room is not None and room not in VOICES: return self.error('Nieznany kanał')
   if room!=u['voice']:
    if room and sum(x['voice']==room for x in USERS.values())>=8: return self.error('Kanał pełny')
    u['voice']=room; u['signals'].clear()
   u['muted']=bool(b.get('muted')) if room else False
  elif p=='/api/signal':
   target=b.get('to'); peer=USERS.get(target); s=b.get('signal')
   if peer and uid!=target and not blocked(uid,target) and u['voice'] and peer['voice']==u['voice'] and isinstance(s,dict) and len(json.dumps(s))<30000: peer['signals'].append(dict(**{'from':uid},room=u['voice'],signal=s))
  elif p=='/api/leave': u['voice']=None; u['seen']=0; u['signals'].clear()
  elif p=='/api/logout':
   snapshot=public(uid,u); snapshot['avatar']=None; snapshot['voice']=None; snapshot['online']=False
   for items in MESSAGES.values():
    for m in items:
     if m['author']==uid: m['profile']=snapshot
   if u['avatar']: MEDIA.pop(u['avatar']['url'][7:],None)
   del USERS[uid]
   for other in USERS.values(): other['blocks'].discard(uid)
  else: return self.error('Nie znaleziono',404)
  return self.reply({'ok':True})

if __name__=='__main__':
 p=argparse.ArgumentParser(); p.add_argument('--host',default='0.0.0.0' if os.getenv('PORT') else '127.0.0.1'); p.add_argument('--port',type=int,default=int(os.getenv('PORT','8765'))); a=p.parse_args()
 print(f'Vox: port {a.port}',flush=True)
 if not os.getenv('PORT'): print(f'http://localhost:{a.port}\nZaproszenie: {INVITE}\nKlucz administratora: {ADMIN}',flush=True)
 ThreadingHTTPServer((a.host,a.port),Handler).serve_forever()
