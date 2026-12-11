from contextlib import redirect_stdout
from http.client import HTTPConnection
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from reeljoin.terminal import main
from reeljoin.terminal.http import endpoint, server
from fixtures import reel, save


class TestTerminal(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.db=self.root/'state.sqlite3'

    def cli(self,verb,body,code=0):
        output=io.StringIO()
        with redirect_stdout(output):
            result=main(['--db',str(self.db),verb,body if isinstance(body,str) else json.dumps(body)])
        self.assertEqual(result,code)
        return json.loads(output.getvalue())

    def test_cli_payload_dispatches_real_source(self):
        path=save(self.root/'source.json',reel())
        expected=self.cli('preview','@'+path)
        self.assertEqual(expected['route'],list('AABBBB'))
        self.assertEqual(expected['review']['total'],1)
        self.assertEqual(self.cli('inspect','@'+path)['length'],6)
        self.assertFalse(self.db.exists())

    def test_request_errors_are_structured(self):
        self.assertIn('record',self.cli('preview',[],code=1)['error'])
        self.assertIn('duplicate',self.cli('begin','{"reader":"a","reader":"b"}',code=1)['error'])
        self.assertIn('reader',self.cli('deliver',{'token':'t1'},code=1)['error'])
        self.assertIn('absent',self.cli('status',{'reader':'absent'},code=1)['error'])
        self.assertEqual(self.cli('inventory',{})['readers'],[])

    def test_routes_work_for_production_actions(self):
        paths=self.cli('routes',{})
        self.assertIn('/healthz',paths['GET'])
        self.assertIn('/download',paths['GET'])
        self.assertIn('/adopt',paths['POST'])
        self.assertIn('/preview',paths['POST'])
        self.assertIn('/source-events',paths['GET'])
        self.assertTrue(set(paths['GET']).isdisjoint(set(paths['POST'])))

    def test_endpoint_rejects_ambiguous_parameters(self):
        self.assertEqual(endpoint('/history?after=2&limit=3&reader=0'),('history',{'after':2,'limit':3,'reader':'0'}))
        with self.assertRaisesRegex(ValueError,'repeated'):
            endpoint('/history?reader=r&reader=v')
        with self.assertRaisesRegex(ValueError,'named'):
            endpoint('/reel/history')
        with self.assertRaises(ValueError):
            endpoint('/ledger?after=nan')

    def test_http_reads_receipts_created_through_cli(self):
        with server(self.db,'127.0.0.1',0) as desk:
            thread=Thread(target=desk.serve_forever,kwargs={'poll_interval':0.005},daemon=True)
            thread.start()
            peer=HTTPConnection('127.0.0.1',desk.server_port,timeout=2)

            def request(method, path, fields=None):
                peer.request(method,path,body=json.dumps(fields).encode() if fields is not None else None)
                response=peer.getresponse()
                return response.status,json.loads(response.read())

            try:
                self.assertEqual(request('GET','/healthz')[1]['status'],'ok')
                self.assertEqual(request('POST','/publish',reel())[0],200)
                self.cli('begin',{'clip':'matinee','revision':'scan-one','reader':'live'})
                delivery=request('POST','/deliver',{'reader':'live','token':'client'})[1]
                self.assertEqual(self.cli('receipt',{'reader':'live','token':'client'}),delivery)
                self.assertEqual(request('GET','/download?reader=live&token=client')[1]['material']['source_edition'],'scan-one')
                self.assertEqual(request('GET','/download?reader=live&token=absent')[0],404)
                self.assertEqual(request('POST','/adopt',[])[0],400)
                self.assertEqual(request('GET','/adopt')[0],404)
            finally:
                peer.close()
                desk.shutdown()
                thread.join(timeout=2)

    def test_cli_score_extraction_keeps_ordinal(self):
        self.assertEqual(self.cli('range-cost',{'reel':reel(),'start':3,'end':5})['route'],list('BBB'))
        result=self.cli('source-sample',{'reel':reel(),'frames':[6,1]})
        self.assertEqual([row['frame'] for row in result['frames']],[6,1])
        self.assertEqual(self.cli('evaluate',{'reel':reel(),'route':list('AABBBB')})['total'],1)
        self.assertFalse(self.db.exists())
