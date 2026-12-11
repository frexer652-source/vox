#!/usr/bin/env python3
import argparse, base64, gzip, hashlib, hmac, json, mimetypes, os, re, secrets, sqlite3, threading, time
from collections import defaultdict, deque
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
ROOT=Path(__file__).parent/'static'
LOCK=threading.RLock()
INVITE=os.getenv('VOX_INVITE') or secrets.token_urlsafe(18)
ADMIN=os.getenv('VOX_ADMIN') or secrets.token_urlsafe(24)
DB_URL=os.getenv('DATABASE_URL',''); DB_FILE=os.getenv('VOX_DB_FILE',str(Path(__file__).parent/'vox-state.sqlite3'))
COLORS=['#a99bff','#55d6b7','#f7bd78','#f49bbf','#83bcff']
EMOJI=['👍','❤️','😂','🔥','🎉','👀']; STATUSES=['Dostępny','Zaraz wracam','Nie przeszkadzać']
MAX_MEDIA=1500000; MAX_TOTAL=8000000; MAX_MESSAGES=150; MAX_SPACES=8; MAX_USERS=100
USERS={}; MEDIA={}; SPACES={'main':{'name':'Vox Space','owner':None,'invite':None,'members':[],'roles':{},'channels':['ogólny','gaming','off-topic','memes'],'voices':['Rozmowy','Gaming'],'messages':{},'reports':[],'bans':[]}}
LIVE={}; AUDIO=defaultdict(lambda:deque(maxlen=32)); SEQ=0
DB=None

def same(a,b): return isinstance(a,str) and isinstance(b,str) and hmac.compare_digest(a.encode(),b.encode())
def digest(s): return hashlib.sha256(s.encode()).hexdigest() if isinstance(s,str) else ''
def new_id(): return secrets.token_urlsafe(12)
def db_connect():
 if DB_URL:
  import psycopg
  return psycopg.connect(DB_URL,connect_timeout=10,autocommit=True)
 return sqlite3.connect(DB_FILE,check_same_thread=False)
def init_db():
 global DB,USERS,MEDIA,SPACES
 DB=db_connect(); DB.execute('CREATE TABLE IF NOT EXISTS vox3_state (id INTEGER PRIMARY KEY, payload BYTEA NOT NULL)')
 if not DB_URL: DB.commit()
 row=DB.execute('SELECT payload FROM vox3_state WHERE id=1').fetchone()
 if row:
  obj=json.loads(gzip.decompress(bytes(row[0]))); USERS=obj['users']; MEDIA=obj['media']; SPACES=obj['spaces']
  print('Odtworzono stan Vox 3',flush=True)
 print('Zapis: '+('zewnętrzny PostgreSQL' if DB_URL else 'lokalny SQLite (nietrwały na Render Free)'),flush=True)
def save():
 global DB
 payload=gzip.compress(json.dumps({'users':USERS,'media':MEDIA,'spaces':SPACES},ensure_ascii=False,separators=(',',':')).encode(),compresslevel=3)
 sql='INSERT INTO vox3_state(id,payload) VALUES(1,'+('%s' if DB_URL else '?')+') ON CONFLICT(id) DO UPDATE SET payload=excluded.payload'
 try:
  DB.execute(sql,(payload,))
  if not DB_URL: DB.commit()
 except Exception:
  try: DB.close()
  except Exception: pass
  DB=db_connect(); DB.execute(sql,(payload,))
  if not DB_URL: DB.commit()
def live(uid): return LIVE.setdefault(uid,{'seen':0,'room':None,'space':'main','muted':False,'sharing':False,'signals':deque(maxlen=256),'last':0,'audio_last':0,'voice_id':None})
def online(uid): return time.time()-live(uid)['seen']<25
def clear_voice(uid):
 l=live(uid); l.update(room=None,muted=False,sharing=False,voice_id=None); l['signals'].clear()
 for q in AUDIO.values():
  for item in list(q):
   if item['from']==uid: q.remove(item)
def room_of(uid):
 l=live(uid); return (l['space'],l['room']) if online(uid) and l['room'] else None
def member(uid,sid): return uid in USERS and sid in SPACES and (sid=='main' or uid in SPACES[sid]['members']) and uid not in SPACES[sid]['bans']
def admin(uid,sid): return member(uid,sid) and (USERS[uid]['admin'] if sid=='main' else SPACES[sid]['owner']==uid)
def blocked(a,b): return b in USERS[a]['blocks'] or a in USERS[b]['blocks']
def public(uid,sid):
 u=USERS[uid]; l=live(uid); active=online(uid); role=SPACES[sid]['roles'].get(uid)
 return dict(id=uid,name=u['name'],color=u['color'],avatar=u['avatar'],status=u['status'],online=active,admin=admin(uid,sid),role=role,voice=l['room'] if active and l['space']==sid else None,muted=l['muted'],sharing=l['sharing'] if active and l['space']==sid else False,voiceId=l['voice_id'] if active and l['space']==sid else None)
def visible(uid,sid): return [{'id':i,'name':s['name'],'admin':admin(uid,i)} for i,s in SPACES.items() if member(uid,i)]
def valid_media(mime,d):
 return {'image/png':lambda:d.startswith(b'\x89PNG\r\n\x1a\n'),'image/jpeg':lambda:d.startswith(b'\xff\xd8\xff'),'image/gif':lambda:d[:6] in (b'GIF87a',b'GIF89a'),'image/webp':lambda:d[:4]==b'RIFF' and d[8:12]==b'WEBP','video/mp4':lambda:d[4:8]==b'ftyp','video/webm':lambda:d[:4]==b'\x1aE\xdf\xa3','application/pdf':lambda:d.startswith(b'%PDF-'),'text/plain':lambda:b'\x00' not in d and bool(d.decode('utf-8'))}.get(mime,lambda:False)()
def media_key(item): return item['url'].split('/')[-1] if item else None
def gc_media():
 keep={media_key(u['avatar']) for u in USERS.values()}
 for s in SPACES.values():
  for items in s['messages'].values():
   for m in items: keep.add(media_key(m.get('attachment')))
 for k in list(MEDIA):
  if k not in keep: del MEDIA[k]
def store_media(uid,sid,b,avatar=False):
 mime=b.get('mime'); d=base64.b64decode(b.get('data',''),validate=True)
 allowed=('image/png','image/jpeg','image/gif','image/webp','video/mp4','video/webm') if avatar else ('image/png','image/jpeg','image/gif','image/webp','application/pdf','text/plain')
 if mime not in allowed or not 0<len(d)<=MAX_MEDIA or not valid_media(mime,d): raise ValueError('Nieobsługiwany plik lub limit 1,5 MB')
 if sum(x['size'] for x in MEDIA.values())+len(d)>MAX_TOTAL: raise ValueError('Magazyn pełny (8 MB). Usuń stare pliki lub profilowe.')
 k=secrets.token_urlsafe(24); name=re.sub(r'[^\w. -]','_',str(b.get('filename','plik')))[:80] or 'plik'
 MEDIA[k]=dict(mime=mime,data=base64.b64encode(d).decode(),size=len(d),owner=uid,space=sid,avatar=avatar,name=name)
 return dict(url='/media/'+k,kind='video' if mime.startswith('video/') else 'image' if mime.startswith('image/') else 'file',name=name,size=len(d))
def auth(uid,token): return uid in USERS and bool(USERS[uid].get('token')) and same(digest(token),USERS[uid]['token'])
def ice_servers():
 result=[{'urls':'stun:stun.l.google.com:19302'}]
 if all(os.getenv(k) for k in ('TURN_URL','TURN_USERNAME','TURN_CREDENTIAL')): result.append({'urls':os.environ['TURN_URL'].split(','),'username':os.environ['TURN_USERNAME'],'credential':os.environ['TURN_CREDENTIAL']})
 return result

class Handler(BaseHTTPRequestHandler):
 def setup(self): super().setup(); self.connection.settimeout(12); self.cookie=None
 def log_message(self,*args): pass
 def send_data(self,status,typ,data,disposition=None):
  self.send_response(status); self.send_header('Content-Type',typ); self.send_header('Content-Length',str(len(data))); self.send_header('Cache-Control','no-store')
  self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('X-Frame-Options','DENY')
  self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob:; media-src 'self' blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
  self.send_header('Permissions-Policy','camera=(), microphone=(self), display-capture=(self), geolocation=()')
  if self.cookie: self.send_header('Set-Cookie',self.cookie)
  if disposition: self.send_header('Content-Disposition',disposition)
  self.end_headers(); self.wfile.write(data)
 def set_cookie(self,uid,token): self.cookie=f'vox3={uid}.{token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=2592000'+('; Secure' if os.getenv('PORT') else '')
 def reply(self,obj,status=200): self.send_data(status,'application/json; charset=utf-8',json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode())
 def error(self,msg,status=400): return self.reply({'error':msg},status)
 def do_GET(self):
  p=urlparse(self.path).path
  if p=='/health': return self.reply({'ok':True})
  if p.startswith('/media/'):
   try:
    c=SimpleCookie(self.headers.get('Cookie','')); uid,token=c['vox3'].value.split('.',1)
    with LOCK:
     item=MEDIA.get(p[7:]); allowed=auth(uid,token) and item and item['owner'] in USERS and not blocked(uid,item['owner']) and (member(uid,item['space']) if not item['avatar'] else any(member(uid,sid) and member(item['owner'],sid) for sid in SPACES))
     if not allowed: return self.error('Brak pliku',404)
     d=base64.b64decode(item['data']); mime=item['mime']; disposition=None if item['avatar'] or mime.startswith('image/') else 'attachment'
    return self.send_data(200,mime,d,disposition)
   except (ValueError,KeyError): return self.error('Brak pliku',404)
  if p not in ('/','/style.css','/app.js','/voice-worklet.js'): return self.error('Nie znaleziono',404)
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
   except (TypeError,ValueError,KeyError,AttributeError) as e: return self.error(str(e) if isinstance(e,ValueError) and len(str(e))<140 else 'Nieprawidłowe dane')
   except (BrokenPipeError,ConnectionResetError): return
   except Exception as e:
    print('Błąd serwera:',type(e).__name__,flush=True); return self.error('Błąd zapisu lub serwera. Spróbuj ponownie.',503)
 def action(self,p,b):
  global SEQ
  now=time.time()
  if p=='/api/join':
   if not same(b.get('invite'),INVITE): return self.error('Nieprawidłowy kod zaproszenia',403)
   name=str(b.get('name','')).strip()[:28]
   if not name or len(USERS)>=MAX_USERS: return self.error('Podaj nick (limit 100 profili)')
   if any(x['name'].casefold()==name.casefold() and x.get('token') for x in USERS.values()): return self.error('Nick zajęty. Wybierz inny.',409)
   uid=new_id(); token=secrets.token_urlsafe(32); USERS[uid]=dict(name=name,token=digest(token),color=COLORS[len(USERS)%len(COLORS)],status=STATUSES[0],avatar=None,blocks=[],admin=same(b.get('admin'),ADMIN))
   live(uid)['seen']=now; save(); self.set_cookie(uid,token); return self.reply(dict(id=uid,token=token,invite=INVITE))
  uid=b.get('id'); token=b.get('token'); u=USERS.get(uid)
  if not auth(uid,token): return self.error('Sesja wygasła. Dołącz ponownie.',401)
  l=live(uid); self.set_cookie(uid,token)
  if not online(uid): clear_voice(uid)
  l['seen']=now
  sid=b.get('space','main')
  if not member(uid,sid): return self.error('Brak dostępu do serwera',403)
  s=SPACES[sid]; ch=b.get('channel'); isadmin=admin(uid,sid)
  if p=='/api/poll':
   signals=list(l['signals']); l['signals'].clear(); msgs=[]
   for m in s['messages'].get(ch,[]) if ch in s['channels'] else []:
    if m['author'] not in USERS or blocked(uid,m['author']): continue
    profile=public(m['author'],sid)
    msgs.append({**m,'name':profile['name'],'color':profile['color'],'avatar':profile['avatar'],'role':profile['role'],'reactions':{e:{'count':len(ids),'mine':uid in ids} for e,ids in m['reactions'].items() if ids}})
   return self.reply(dict(spaces=visible(uid,sid),spaceName=s['name'],spaceInvite=(INVITE if sid=='main' else s['invite']) if isadmin else None,members=[public(i,sid) for i in USERS if member(i,sid) and not blocked(uid,i)],channels=s['channels'],voices=s['voices'],messages=msgs,signals=[x for x in signals if x['space']==sid and x['from'] in USERS and not blocked(uid,x['from'])],blocks=[{'id':i,'name':USERS[i]['name']} for i in u['blocks'] if i in USERS],me=public(uid,sid),reports=s['reports'] if isadmin else [],iceServers=ice_servers(),persistent=bool(DB_URL)))
  if p=='/api/space_create':
   name=str(b.get('name','')).strip()[:30]
   if not name or len(SPACES)>=MAX_SPACES: return self.error('Podaj nazwę (limit 8 serwerów)')
   target=new_id(); SPACES[target]=dict(name=name,owner=uid,invite=secrets.token_urlsafe(18),members=[uid],roles={},channels=['ogólny'],voices=['Rozmowy'],messages={},reports=[],bans=[]); save(); return self.reply({'id':target})
  if p=='/api/space_join':
   target=next((i for i,x in SPACES.items() if i!='main' and same(b.get('invite'),x['invite'])),None)
   if not target or uid in SPACES[target]['bans']: return self.error('Nieprawidłowe zaproszenie lub brak dostępu',403)
   if uid not in SPACES[target]['members']: SPACES[target]['members'].append(uid); save()
   return self.reply({'id':target})
  if p=='/api/space_rotate':
   if not isadmin or sid=='main': return self.error('Brak uprawnień',403)
   s['invite']=secrets.token_urlsafe(18)
  elif p=='/api/role':
   target=b.get('target'); name=str(b.get('name','')).strip()[:22]; color=b.get('color')
   if not isadmin or not member(target,sid): return self.error('Brak uprawnień',403)
   if not name: s['roles'].pop(target,None)
   elif isinstance(color,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',color): s['roles'][target]={'name':name,'color':color}
   else: return self.error('Nieprawidłowy kolor')
  elif p=='/api/kick':
   target=b.get('target')
   if not isadmin or not member(target,sid) or target==uid or admin(target,sid): return self.error('Brak uprawnień',403)
   s['bans'].append(target); clear_voice(target)
   if sid!='main' and target in s['members']: s['members'].remove(target)
  elif p=='/api/profile':
   name=str(b.get('name','')).strip()[:28]; status=b.get('status')
   if not name or status not in STATUSES or any(i!=uid and x.get('token') and x['name'].casefold()==name.casefold() for i,x in USERS.items()): return self.error('Nick zajęty lub nieprawidłowy')
   u['name']=name; u['status']=status
  elif p=='/api/avatar':
   u['avatar']=None if b.get('remove') is True else store_media(uid,sid,b,True); gc_media()
  elif p=='/api/message':
   msg=str(b.get('text','')).strip(); file=b.get('file')
   if ch not in s['channels'] or len(msg)>2000 or (not msg and not file): return self.error('Napisz wiadomość lub dodaj plik')
   if now-l['last']<.45: return self.error('Zwolnij wysyłanie',429)
   l['last']=now; items=s['messages'].setdefault(ch,[]); ref=next((x for x in items if x['id']==b.get('reply') and not blocked(uid,x['author'])),None)
   attachment=store_media(uid,sid,file) if isinstance(file,dict) else None
   items.append(dict(id=new_id(),author=uid,text=msg,time=int(now*1000),edited=False,reply=ref['id'] if ref else None,reactions={},attachment=attachment)); del items[:-MAX_MESSAGES]; gc_media()
  elif p in ('/api/edit','/api/delete','/api/react','/api/report'):
   mid=b.get('message'); items=s['messages'].get(ch,[]) if ch in s['channels'] else []; m=next((x for x in items if x['id']==mid),None)
   if not m or blocked(uid,m['author']): return self.error('Nie ma tej wiadomości',404)
   if p=='/api/edit':
    if m['author']!=uid: return self.error('Tylko autor może edytować',403)
    txt=str(b.get('text','')).strip()
    if len(txt)>2000 or (not txt and not m.get('attachment')): return self.error('Wiadomość: 1–2000 znaków')
    m['text']=txt; m['edited']=True
   elif p=='/api/delete':
    if m['author']!=uid and not isadmin: return self.error('Brak uprawnień',403)
    items.remove(m); gc_media()
   elif p=='/api/react':
    e=b.get('emoji')
    if e not in EMOJI: return self.error('Nieznana reakcja')
    ids=m['reactions'].setdefault(e,[])
    if uid in ids: ids.remove(uid)
    else: ids.append(uid)
   else:
    if m['author']==uid or any(r['reporter']==uid and r['message']==mid for r in s['reports']): return self.error('Nie można zgłosić lub już zgłoszono')
    s['reports'].append(dict(id=new_id(),reporter=uid,author=m['author'],name=USERS[m['author']]['name'],message=mid,channel=ch,text=m['text'],reason=str(b.get('reason',''))[:160])); del s['reports'][:-100]
  elif p=='/api/block':
   target=b.get('target')
   if target not in USERS or target==uid: return self.error('Nieznany użytkownik')
   if b.get('remove'): u['blocks']=[x for x in u['blocks'] if x!=target]
   elif target not in u['blocks']: u['blocks'].append(target)
  elif p=='/api/moderate':
   if not isadmin: return self.error('Brak uprawnień',403)
   r=next((r for r in s['reports'] if r['id']==b.get('report')),None)
   if not r: return self.error('Brak zgłoszenia')
   if b.get('delete'): s['messages'][r['channel']]=[m for m in s['messages'].get(r['channel'],[]) if m['id']!=r['message']]; gc_media()
   s['reports'].remove(r)
  elif p=='/api/channel':
   if not isadmin: return self.error('Tylko administrator',403)
   name=str(b.get('name','')).strip().lower().replace(' ','-'); kind='voices' if b.get('kind')=='voice' else 'channels'
   if not re.fullmatch(r'[\w-]{2,24}',name) or name in s[kind] or len(s[kind])>=12: return self.error('Nieprawidłowa nazwa lub limit kanałów')
   s[kind].append(name)
  elif p=='/api/voice':
   room=b.get('room')
   if room is not None and room not in s['voices']: return self.error('Nieznany kanał')
   if room!=l['room'] or sid!=l['space']:
    if room and sum(room_of(i)==(sid,room) for i in USERS)>=6: return self.error('Kanał pełny (6 osób)')
    clear_voice(uid); l['room']=room; l['space']=sid; l['voice_id']=new_id() if room else None
   l['muted']=bool(b.get('muted')) if room else False; l['sharing']=bool(b.get('sharing')) if room else False
   return self.reply({'ok':True,'voiceId':l['voice_id']})
  elif p=='/api/signal':
   target=b.get('to'); peer=LIVE.get(target); sig=b.get('signal')
   if not (peer and uid!=target and member(target,sid) and not blocked(uid,target) and room_of(uid) and room_of(uid)==room_of(target) and l['space']==sid and isinstance(sig,dict) and len(json.dumps(sig))<30000 and b.get('peerVoiceId')==peer['voice_id'] and b.get('voiceId')==l['voice_id']): return self.error('Rozmówca zmienił kanał',409)
   peer['signals'].append(dict(**{'from':uid},space=sid,room=l['room'],voiceId=l['voice_id'],toVoiceId=peer['voice_id'],signal=sig)); return self.reply({'ok':True})
  elif p=='/api/audio':
   if not room_of(uid) or l['space']!=sid or b.get('voiceId')!=l['voice_id']: return self.error('Nie jesteś na głosowym',409)
   key=(sid,l['room']); queue=AUDIO[key]
   while queue and now-queue[0]['time']>2: queue.popleft()
   frames=b.get('frames',[])
   if not isinstance(frames,list) or len(frames)>3: return self.error('Za dużo ramek')
   if frames and now-l['audio_last']>=.11 and not l['muted']:
    l['audio_last']=now
    for data in frames:
     raw=base64.b64decode(data,validate=True)
     if len(raw)!=6400: return self.error('Nieprawidłowa ramka audio')
     SEQ+=1; queue.append({'from':uid,'seq':SEQ,'time':now,'data':data})
   after=b.get('after',0)
   if not isinstance(after,int): after=0
   out=[x for x in queue if x['seq']>after and x['from']!=uid and member(x['from'],sid) and not blocked(uid,x['from']) and room_of(x['from'])==key]
   return self.reply({'frames':out[-18:],'cursor':SEQ})
  elif p=='/api/leave': clear_voice(uid); l['seen']=0; return self.reply({'ok':True})
  elif p=='/api/logout': clear_voice(uid); l['seen']=0; u['token']=None; self.cookie='vox3=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0'
  else: return self.error('Nie znaleziono',404)
  save(); return self.reply({'ok':True})

def purge_audio():
 while True:
  time.sleep(2)
  with LOCK:
   now=time.time()
   for key,q in list(AUDIO.items()):
    while q and now-q[0]['time']>2: q.popleft()
    if not q: AUDIO.pop(key,None)

if __name__=='__main__':
 p=argparse.ArgumentParser(); p.add_argument('--host',default='0.0.0.0' if os.getenv('PORT') else '127.0.0.1'); p.add_argument('--port',type=int,default=int(os.getenv('PORT','8765'))); a=p.parse_args(); init_db()
 print(f'Vox 3: port {a.port}',flush=True)
 if not os.getenv('PORT'): print(f'http://localhost:{a.port}\nZaproszenie: {INVITE}\nKlucz administratora: {ADMIN}',flush=True)
 threading.Thread(target=purge_audio,daemon=True).start()
 ThreadingHTTPServer((a.host,a.port),Handler).serve_forever()
