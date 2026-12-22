from test_sessions import login
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import appliance
import monitor
import radio
from scripts import updater


class Settings(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root/'local.json'
        self.path.write_bytes(Path('presets.json').read_bytes())
        self.m = self.start()
        self.rf = [monitor.receiver(r) for r in self.m.rows]

    def start(self):
        return monitor.Monitor(json.loads(self.path.read_text()),lambda t: None,True,self.path)

    def test_gain_and_restore(self):
        self.assertEqual(self.rf[0]['agc'],False)
        self.assertIn('14.4',radio.command(self.m.rows[0]))
        self.rf[0].update(agc=True,ppm=-5,name='Estação 1',mhz=96.75)
        self.assertEqual(self.m.receivers(self.rf),[1])
        args=radio.command(self.m.rows[0])
        self.assertEqual(args[args.index('-g')+1],'0')
        self.assertEqual(args[args.index('-p')+1],'-5')
        self.assertIn('96494000',args)
        self.rf[0]['gain']=28.0
        self.assertEqual(self.m.receivers(self.rf),[])
        limits=[dict(limits=p['limits'].copy(),delays=p['delays']) for p in self.m.rows]
        limits[0]['limits']['rds']=-57
        self.m.save(limits)
        self.assertEqual(json.loads(self.path.read_text())[0]['name'],'Classic Pan')
        again=self.start()
        self.assertEqual(again.rows,self.m.rows)
        self.rf[0].update(agc=False)
        self.assertEqual(again.receivers(self.rf),[1])
        self.assertIn('28.0',radio.command(again.rows[0]))
        self.assertEqual(again.channels[1].generation,0)
        self.assertEqual(again.channels[0].p['limits']['rds'],-57)

    def test_invalid(self):
        for k,v in [('name',' '),('name','A\nB'),('gain',0),('gain',13.7),('agc',1),
                    ('ppm',-101),('mhz',108.1),('mhz',89.555),('mhz',float('nan')),
                    ('window',True),('window',4),('device','0')]:
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):
                self.m.receivers([self.rf[0],dict(self.rf[1],**{k:v})])
        self.assertFalse(self.m.rf_path.exists())

    def test_discard_previous_frequency(self):
        calls=[]
        def stream(p, audio):
            calls.append(p['mhz'])
            if len(calls)>1:
                raise KeyboardInterrupt()
            self.rf[0]['mhz']=98.1
            self.m.receivers(self.rf)
            yield {}  # Esta leitura pertence à frequência anterior.
        with patch.object(radio,'stream',stream),self.assertRaises(KeyboardInterrupt):
            monitor.worker(self.m,0)
        self.assertEqual(calls,[88.3,98.1])
        self.assertIsNone(self.m.channels[0].m)

    def test_rds(self):
        c=self.m.channels[0]
        def feed(p,n=1):
            for _ in range(n):
                c.update(dict(rf=-24,audio=-9,pilot=-23,clip=0,rds_power=p,rds=radio.db(p)))
        feed(.0002,4)
        feed(-.00005)
        self.assertEqual(c.m['rds_raw'],-120)
        self.assertGreater(c.m['rds'],-44)
        self.assertEqual(c.below['rds'],0)
        feed(-.00005,39)
        self.assertNotIn('rds',c.active)
        feed(-.00005,3)
        self.assertIn('rds',c.active)
        feed(.0002,12)
        self.assertFalse(c.active)
        self.rf[0]['window']=.25
        self.assertEqual(self.m.receivers(self.rf),[])
        feed(-.00005)
        self.assertEqual(c.m['rds'],c.m['rds_raw'])
        self.assertEqual(c.below['rds'],.25)

    def server(self,display=False):
        self.m.bot=monitor.Bot(self.root)
        panel=monitor.handler(self.m,'' if display else 'senha',appliance.Appliance('eth0',8443),display)
        server=monitor.ThreadingHTTPServer(('127.0.0.1',0),panel)
        threading.Thread(target=server.serve_forever,args=(.02,),daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        access = {} if display else login(server.server_address,'senha')
        def fetch(path,body=None,status=200,auth=True,header=True):
            c=http.client.HTTPConnection(*server.server_address,timeout=3)
            headers={}
            if auth:
                headers.update(access)
            if header:
                headers['X-FM-Panel']='1'
            c.request('GET' if body is None else 'POST',path,json.dumps(body) if body is not None else None,headers)
            res=c.getresponse()
            data=res.read()
            c.close()
            self.assertEqual(res.status,status,path)
            return data
        return fetch

    def test_network_only(self):
        get=self.server()
        local=self.server(True)
        for path in ('/configuracoes','/atualizacoes','/settings','/updates'):
            get(path,auth=False,status=303 if path in monitor.WEB_PAGES else 401)
            local(path,status=404)
            get(path)
        for path in ('/receivers','/telegram','/telegram/test','/update/check'):
            get(path,{},header=False,status=403)
            local(path,{},status=403)
        self.rf[1]['gain']=25.4
        self.assertEqual(json.loads(get('/receivers',self.rf)),dict(retuned=[2]))
        self.assertEqual(json.loads(get('/settings'))['rows'][1]['gain'],25.4)

    @patch('monitor.tg_api')
    def test_telegram(self,api):
        get=self.server()
        secret='1234567:'+'X'*35
        cfg=dict(token=secret,owner='321',chat='-10012345',enabled=True)
        get('/telegram/test',{},status=400)
        for invalid in [dict(cfg,owner='0'),dict(cfg,chat='123'),dict(cfg,token='x')]:
            get('/telegram',invalid,status=400)
        api.assert_not_called()
        self.assertNotIn(secret.encode(),get('/telegram',cfg))
        self.assertEqual([a.args[1] for a in api.call_args_list],['getMe','getChat'])
        get('/telegram',dict(cfg,token=''))
        for path in ('/state','/settings','/configuracoes','/atualizacoes'):
            self.assertNotIn(secret.encode(),get(path))
        get('/telegram/test',{})
        self.assertEqual(api.call_args.kwargs['chat_id'],-10012345)
        self.assertEqual(api.call_args.args,(secret,'sendMessage'))
        self.assertEqual((self.root/'telegram.json').stat().st_mode & 0o777,0o600)
        api.side_effect=ValueError(secret)
        self.assertNotIn(secret.encode(),get('/telegram',dict(cfg,chat=''),status=400))
        self.assertEqual(monitor.Bot(self.root).config,dict(cfg,daily_enabled=False,daily_time='08:00'))
        scheduled = dict(cfg,token='',daily_enabled=True,daily_time='17:45')
        get('/telegram',dict(scheduled,daily_time='18:64'),status=400)
        # O destino permanece validado. O agendamento funciona mesmo com a API fora.
        api.reset_mock()
        result=json.loads(get('/telegram',scheduled))
        api.assert_not_called()
        self.assertTrue(result['daily_enabled'])
        self.assertEqual(result['daily_time'],'17:45')
        self.assertNotIn('token',result)
        self.assertTrue(json.loads(get('/settings'))['bot']['daily_enabled'])
        get('/telegram',dict(cfg,enabled=False,token=''))
        get('/telegram/test',{},status=400)

    def test_updates(self):
        (self.root/'current').mkdir()
        (self.root/'current/VERSION').write_text('0.3.0-alpha.3')
        meta=dict(tag_name='v0.3.0',body='Notas',published_at='2026-12-21T10:00:00Z',
                  assets=[dict(id=i,state='uploaded',name='monitor-rf-v0.3.0.tar.gz'+s)
                          for i,s in enumerate(['','.sha256'])])
        with patch.object(updater,'github',return_value=meta),patch.object(updater,'APP',self.root), \
                patch.object(appliance,'STATUS',self.root/'update.json'):
            for _ in range(21):
                updater.run('check')
            data=json.loads(self.server()('/updates'))
            self.assertTrue(data['available'])
            self.assertEqual(data['notes'],'Notas')
            self.assertEqual(len(data['history']),20)
            self.assertNotIn('updates',json.loads(self.server()('/state'))['box'])
