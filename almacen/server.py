#!/usr/bin/env python3
"""Interfaz local sin dependencias externas. Ejecutar con Python 3.9 o posterior."""
import argparse
import base64
import io
import json
import mimetypes
import os
import secrets
import socket
import sqlite3
import sys
import tempfile
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote
from domain import Store, ValidationError, jd, ident

ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parent
STATIC=ROOT/'static'

class AppServer(ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=True
    def __init__(self,address,store):
        self.store=store
        token_path=store.path.parent/'clave_movil.txt'
        if not token_path.exists():
            fd=os.open(str(token_path),os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,'w') as f:f.write(secrets.token_urlsafe(24))
        self.mobile_token=token_path.read_text().strip()
        super().__init__(address,Handler)

class Handler(BaseHTTPRequestHandler):
    server_version='PanDeJamon/1.0'
    def local(self):
        return self.client_address[0] in ('127.0.0.1','::1')

    def authorized(self):
        return self.local() or secrets.compare_digest(self.headers.get('Authorization',''),'Bearer '+self.server.mobile_token)

    def send(self,data,status=200,ctype='application/json; charset=utf-8',filename=None):
        if isinstance(data,(dict,list)):data=jd(data).encode()
        if isinstance(data,str):data=data.encode()
        self.send_response(status)
        self.send_header('Content-Type',ctype)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if filename:self.send_header('Content-Disposition','attachment; filename="'+filename+'"')
        self.end_headers()
        try:self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError):pass

    def error(self,message,status=400):
        self.send({'error':message},status)

    def safe_host(self):
        hostname=self.headers.get('Host','').split(':')[0]
        allowed={'localhost','127.0.0.1',socket.gethostname(),socket.gethostname()+'.local'}
        try:allowed.update(socket.gethostbyname_ex(socket.gethostname())[2])
        except OSError:pass
        try:
            s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.connect(('192.0.2.1',1));allowed.add(s.getsockname()[0]);s.close()
        except OSError:pass
        return hostname in allowed

    def document_list(self):
        docs=[]
        for p in sorted(PROJECT.iterdir()):
            if p.is_file() and p.suffix.lower() in ('.docx','.jpeg','.jpg','.png','.pdf'):
                docs.append({'name':p.name,'url':'/documents/'+p.name,'image':p.suffix.lower() in ('.jpeg','.jpg','.png')})
        return docs

    def do_GET(self):
        if not self.safe_host():return self.error('Host no permitido.',403)
        parsed=urlparse(self.path);path=unquote(parsed.path)
        if path.startswith(('/api/','/documents/','/receipts/')) and not self.authorized():return self.error('Introduce la clave móvil del ordenador.',401)
        try:
            if path=='/api/state':
                state=self.server.store.state();state['documents']=self.document_list();state['local_access']=self.local();return self.send(state)
            if path=='/api/plan':
                args={k:v[0] for k,v in parse_qs(parsed.query).items()};args['include_safety']=args.get('include_safety')=='1'
                with self.server.store.session() as c:return self.send(self.server.store.plan(c,args))
            if path=='/api/export/movements.csv':return self.send(self.server.store.csv_export(),ctype='text/csv; charset=utf-8',filename='movimientos_pan_de_jamon.csv')
            if path=='/api/export/data.json':return self.send(self.server.store.state(),filename='registro_pan_de_jamon.json')
            if path=='/api/backup.sqlite3':
                # SQLite's backup API produces a consistent database including WAL commits.
                fd,tmp=tempfile.mkstemp(suffix='.sqlite3');os.close(fd)
                try:
                    with self.server.store.session() as src:
                        dst=sqlite3.connect(tmp);src.backup(dst);dst.close()
                    return self.send(Path(tmp).read_bytes(),ctype='application/vnd.sqlite3',filename='almacen_pan_de_jamon.sqlite3')
                finally:os.unlink(tmp)
            if path=='/api/mobile-key':
                if not self.local():return self.error('La clave solo se consulta desde el ordenador.',403)
                return self.send({'key':self.server.mobile_token})
            if path.startswith('/documents/'):
                filename=path[len('/documents/'):]
                if '/' in filename or filename not in {d['name'] for d in self.document_list()}:return self.error('Documento no encontrado.',404)
                p=PROJECT/filename;return self.send(p.read_bytes(),ctype=mimetypes.guess_type(str(p))[0] or 'application/octet-stream')
            if path.startswith('/receipts/'):
                filename=path[len('/receipts/'):]
                if '/' in filename or not filename.startswith('REC-'):return self.error('Adjunto no válido.',404)
                p=self.server.store.path.parent/'comprobantes'/filename
                if not p.is_file():return self.error('Comprobante no encontrado.',404)
                return self.send(p.read_bytes(),ctype=mimetypes.guess_type(str(p))[0] or 'application/octet-stream')
            if path not in ('/','/index.html','/app.js','/styles.css'):return self.error('Página no encontrada.',404)
            p=STATIC/('index.html' if path=='/' else path[1:])
            return self.send(p.read_bytes(),ctype=mimetypes.guess_type(str(p))[0] or 'text/plain')
        except ValidationError as e:self.error(str(e))
        except (KeyError,ValueError,TypeError):self.error('Parámetros no válidos.')
        except Exception:
            traceback.print_exc();self.error('No se ha podido leer el registro. Los datos guardados se conservan.',500)

    def do_POST(self):
        if not self.safe_host() or not self.authorized():return self.error('Acceso no autorizado.',401)
        origin=self.headers.get('Origin')
        if origin and origin not in ('http://'+self.headers.get('Host',''),'https://'+self.headers.get('Host','')):return self.error('Origen no permitido.',403)
        if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.error('Se requiere JSON.',415)
        try:
            length=int(self.headers.get('Content-Length','0'))
            if length<=0 or length>8*1024*1024:return self.error('Formulario o archivo demasiado grande.',413)
            data=json.loads(self.rfile.read(length),parse_float=str)
            if not isinstance(data,dict):return self.error('Formulario no válido.')
            action=urlparse(self.path).path.removeprefix('/api/') if sys.version_info>=(3,9) else urlparse(self.path).path[5:]
            if action=='attachment':
                return self.upload_receipt(data)
            result=self.server.store.dispatch(action,data,self.headers.get('Idempotency-Key'))
            self.send({'ok':True,'result':result})
        except ValidationError as e:self.error(str(e),409)
        except (ValueError,TypeError,KeyError,sqlite3.IntegrityError) as e:self.error('Datos no válidos o registro duplicado: '+str(e),400)
        except Exception:
            traceback.print_exc();self.error('La operación no se ha guardado. Se ha deshecho la transacción; puedes reintentar sin duplicarla.',500)

    def upload_receipt(self,data):
        suffix=Path(data.get('filename','')).suffix.lower()
        if suffix not in ('.jpg','.jpeg','.png','.pdf'):raise ValidationError('Usa imagen JPG/PNG o PDF de hasta 5 MB.')
        raw=base64.b64decode(data.get('base64',''),validate=True)
        if len(raw)>5*1024*1024:raise ValidationError('El comprobante supera 5 MB.')
        valid=(suffix=='.pdf' and raw.startswith(b'%PDF-')) or (suffix in ('.jpg','.jpeg') and raw.startswith(b'\xff\xd8')) or (suffix=='.png' and raw.startswith(b'\x89PNG\r\n\x1a\n'))
        if not valid:raise ValidationError('El contenido no coincide con el tipo del comprobante.')
        directory=self.server.store.path.parent/'comprobantes';directory.mkdir(exist_ok=True)
        name=ident('REC-')+suffix;p=directory/name
        with self.server.store.tx() as c:
            old=self.server.store.get(c,'purchases',data['purchase_id'])
            p.write_bytes(raw)
            try:
                c.execute('UPDATE purchases SET attachment=? WHERE id=?',('/receipts/'+name,old['id']))
                self.server.store.audit(c,'purchase',old['id'],'attachment',{'attachment':old['attachment']},{'attachment':name},'Comprobante añadido; los adjuntos anteriores se conservan en disco.')
            except Exception:
                p.unlink();raise
        return self.send({'ok':True,'result':{'attachment':'/receipts/'+name}})

    def log_message(self,fmt,*args):
        # Do not include authorization headers or form contents in logs.
        sys.stderr.write('%s %s\n'%(self.log_date_time_string(),fmt%args))

def main():
    parser=argparse.ArgumentParser(description='Almacén y mediciones de pan de jamón')
    parser.add_argument('--port',type=int,default=8765)
    parser.add_argument('--lan',action='store_true',help='Permite móvil en red local; requiere la clave móvil del ordenador')
    parser.add_argument('--db',type=Path,default=PROJECT/'datos'/'almacen.sqlite3')
    args=parser.parse_args()
    store=Store(args.db)
    try:server=AppServer(('0.0.0.0' if args.lan else '127.0.0.1',args.port),store)
    except OSError as error:
        if error.errno not in (48,98):
            print('No se ha podido iniciar el servidor local: '+str(error));return 1
        print('El puerto está ocupado. Si el almacén ya está abierto usa http://127.0.0.1:%s; también puedes iniciar con --port 8766.'%args.port);return 1
    print('Pan de jamón listo en http://127.0.0.1:%s'%args.port,flush=True)
    print('Base de datos local: '+str(args.db),flush=True)
    if args.lan:print('Acceso móvil habilitado. Consulta la clave desde Copias y acceso en el ordenador.',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
    return 0

if __name__=='__main__':sys.exit(main())
