import json
import sqlite3
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
from pathlib import Path
from test_domain import Store
from server import AppServer

class ServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'db.sqlite3')
        self.server=AppServer(('127.0.0.1',0),self.s)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.url='http://127.0.0.1:'+str(self.server.server_port)
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join();self.tmp.cleanup()
    def get(self,path):return urllib.request.urlopen(self.url+path)
    def test_serves_app_state_and_backups(self):
        with self.get('/') as r:
            self.assertIn(b'lang="es"',r.read());self.assertIn("script-src 'self'",r.headers['Content-Security-Policy'])
        with self.get('/api/state') as r:
            x=json.load(r);self.assertEqual(x['total_assigned_cents'],3672);self.assertEqual(len(x['documents']),4)
        with self.get('/api/backup.sqlite3') as r:raw=r.read()
        p=Path(self.tmp.name)/'restore.sqlite3';p.write_bytes(raw)
        with sqlite3.connect(str(p)) as c:self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok');self.assertEqual(c.execute('SELECT count(*) FROM sales').fetchone()[0],2)
        with self.get('/api/export/data.json') as r:json.load(r)
        with self.get('/api/export/movements.csv') as r:self.assertIn('text/csv',r.headers['Content-Type'])
    def test_post_idempotent_and_origin_protection(self):
        body=json.dumps({'id':'harina','min_stock':'10'}).encode()
        headers={'Content-Type':'application/json','Idempotency-Key':'repeat'}
        req=urllib.request.Request(self.url+'/api/ingredient/minimum',body,headers)
        with urllib.request.urlopen(req) as r:first=json.load(r)
        with urllib.request.urlopen(req) as r:self.assertEqual(json.load(r),first)
        with self.s.session() as c:self.assertEqual(c.execute("SELECT count(*) FROM audit WHERE action='minimum'").fetchone()[0],1)
        req=urllib.request.Request(self.url+'/api/ingredient/minimum',body,dict(headers,Origin='https://unrelated.example'))
        with self.assertRaises(urllib.error.HTTPError) as err:urllib.request.urlopen(req)
        self.assertEqual(err.exception.code,403)
    def test_file_paths_restricted(self):
        for path in ('/documents/../almacen/domain.py','/receipts/../clave_movil.txt','/datos/almacen.sqlite3'):
            with self.assertRaises(urllib.error.HTTPError) as err:self.get(path)
            self.assertEqual(err.exception.code,404)

if __name__=='__main__':unittest.main()
