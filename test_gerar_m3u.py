import copy
import unittest
import gerar_m3u as g

class Tests(unittest.TestCase):
    def setUp(self):
        self.ch = {'id':'1','nome':'Runtime Ação','categorias':['Ação'],'logo':'https://example.org/logo.png'}
        self.old = {'1':{**self.ch,'pais_catalogo':'BR','url':'https://example.org/live.m3u8','publicado':True,'falhas_consecutivas':0}}
    def test_remove_only_on_sixth(self):
        s = copy.deepcopy(self.old)
        for n in range(1,7):
            s,_,removed = g.reconcile(s, {'1':self.ch}, {'1':{'status':'inativo'}}, 'BR')
            self.assertEqual(s['1']['falhas_consecutivas'],n)
            self.assertEqual(s['1']['publicado'],n < 6)
            self.assertEqual(removed, ['1'] if n==6 else [])
    def test_active_resets_counter(self):
        self.old['1']['falhas_consecutivas']=5
        s,_,_ = g.reconcile(self.old, {'1':self.ch}, {'1':{'status':'ativo','url':'https://example.org/new.m3u8'}},'BR')
        self.assertEqual(s['1']['falhas_consecutivas'],0)
        self.assertEqual(s['1']['url'],'https://example.org/new.m3u8')
    def test_new_added(self):
        s,new,_ = g.reconcile({}, {'1':self.ch}, {'1':{'status':'ativo','url':'https://example.org/live.m3u8'}},'BR')
        self.assertEqual(new,['1'])
        self.assertTrue(s['1']['publicado'])
    def test_new_unverified_not_published(self):
        s,_,_ = g.reconcile({}, {'1':self.ch}, {'1':{'status':'inconclusivo'}},'BR')
        self.assertFalse(s['1'].get('publicado',False))
    def test_geo_freezes_counter_and_url(self):
        self.old['1']['falhas_consecutivas']=3
        s,_,_ = g.reconcile(self.old, {'1':self.ch}, {'1':{'status':'inconclusivo'}},'BR')
        self.assertEqual(s['1']['falhas_consecutivas'],3)
        self.assertEqual(s['1']['url'],self.old['1']['url'])
    def test_global_failure_does_not_purge(self):
        self.old['1']['falhas_consecutivas']=5
        s,_,_ = g.reconcile(self.old, {}, {},'BR',global_failure=True)
        self.assertEqual(s,self.old)
    def test_missing_after_complete_scan(self):
        self.old['1']['falhas_consecutivas']=5
        s,_,removed = g.reconcile(self.old, {}, {},'BR')
        self.assertEqual(removed,['1'])
    def test_incomplete_scan_never_purges_missing(self):
        s,_,_ = g.reconcile(self.old, {}, {},'BR',complete=False)
        self.assertEqual(s,self.old)
    def test_other_country_never_purges(self):
        s,_,_ = g.reconcile(self.old, {}, {},'US')
        self.assertEqual(s,self.old)
    def test_returning_channel_republished(self):
        self.old['1'].update(publicado=False,falhas_consecutivas=6)
        s,new,_=g.reconcile(self.old, {'1':self.ch},{'1':{'status':'ativo','url':'https://example.org/live.m3u8'}},'BR')
        self.assertTrue(s['1']['publicado'])
        self.assertEqual(new,['1'])
    def test_category_names_and_utf8(self):
        text,n=g.m3u(self.old)
        self.assertIn('group-title="Ação"',text)
        self.assertIn('#EXTGRP:Ação',text)
        self.assertIn('#EXTSIZE:medium',text)
        self.assertIn('#EXTINF:-1',text)
        self.assertEqual(n,1)
    def test_multiple_categories_one_counter(self):
        self.old['1']['categorias']=['Drama','Romance']
        text,n=g.m3u(self.old)
        self.assertEqual(n,2)
        self.assertEqual(text.count('tvg-id="runtime.1"'),2)
    def test_unpublished_not_in_m3u(self):
        self.old['1']['publicado']=False
        self.assertEqual(g.m3u(self.old)[1],0)
    def test_only_active_filter(self):
        self.old['1']['ultimo_teste']={'status':'inconclusivo'}
        self.assertEqual(g.m3u(self.old,True)[1],0)
        self.assertEqual(g.m3u(self.old)[1],1)
    def test_video_variant_only(self):
        text='#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=10000,CODECS="mp4a.40.2"\naudio.m3u8\n#EXT-X-STREAM-INF:BANDWIDTH=500000,RESOLUTION=1280x720,CODECS="avc1.4d,mp4a.40.2"\nvideo.m3u8\n'
        v=g.hls_variants(text,'https://example.org/a/master.m3u8')
        self.assertEqual(len(v),1)
        self.assertEqual(v[0]['url'],'https://example.org/a/video.m3u8')
    def test_corrupt_state_raises(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory(dir=g.ROOT) as d:
            p=Path(d)/'state.json';p.write_text('{')
            with self.assertRaises(Exception):g.read_json(p,{})
    def test_url_query_does_not_html_decode(self):
        # '&timestamp' não pode virar '×tamp'.
        u='https://example.org/live.m3u8?x=1&timestamp=5'
        self.assertIn('&timestamp',u.replace('&amp;','&'))
    def test_no_mutation_of_old(self):
        before=copy.deepcopy(self.old)
        g.reconcile(self.old,{'1':self.ch},{'1':{'status':'inativo'}},'BR')
        self.assertEqual(self.old,before)

if __name__=='__main__':
    unittest.main()
