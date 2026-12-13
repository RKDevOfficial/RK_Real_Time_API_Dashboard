import asyncio
import httpx
import pytest
from fastapi.testclient import TestClient
from core.monitor import validate_url, probe
from core.store import Store
from app import create_app

@pytest.mark.parametrize('url',['ftp://example.com','https://user:pw@example.com','http://','http://example.com:99999','http://example.com/#frag','http://exa mple.com'])
def test_invalid_url(url):
    with pytest.raises(ValueError): validate_url(url)

@pytest.mark.parametrize('url',['https://example.com/health','http://127.0.0.1:5017/demo/healthy'])
def test_valid_url(url): assert validate_url(url)==url

@pytest.mark.parametrize('code,ok',[(200,True),(204,True),(301,False),(404,False),(503,False)])
def test_probe(code,ok):
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req:httpx.Response(code))) as client:
            r=await probe(client,'https://example.com'); assert r['ok']==ok; assert r['status_code']==code; assert r['latency_ms']>=0
    asyncio.run(run())

def test_probe_failure():
    def fail(req): raise httpx.ConnectError('unreachable',request=req)
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(fail)) as client:
            r=await probe(client,'https://example.com'); assert not r['ok']; assert r['status_code'] is None
    asyncio.run(run())

def test_store(tmp_path):
    s=Store(tmp_path/'data.db'); ident=s.add('API','https://example.com')
    assert s.snapshot()[0]['uptime'] is None
    s.record(ident,dict(status_code=200,latency_ms=12,ok=True,error=''))
    s.record(ident,dict(status_code=503,latency_ms=20,ok=False,error='HTTP 503'))
    e=Store(tmp_path/'data.db').snapshot()[0]; assert e['uptime']==50; assert e['avg_ms']==12; assert len(e['history'])==2
    assert s.toggle(ident,False); assert not s.endpoints()[0]['enabled']; assert len(s.export())==2
    assert s.delete(ident); assert s.export()==[]

@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path/'db.sqlite',background=False,transport=httpx.MockTransport(lambda req:httpx.Response(200)))) as c: yield c

def test_home(client): assert 'API Observatory' in client.get('/').text

def test_flow(client):
    r=client.post('/api/endpoints',json={'name':'Test API','url':'https://example.com'}); assert r.status_code==201; ident=r.json()['id']
    assert client.post('/api/check').status_code==200
    e=client.get('/api/endpoints').json()[0]; assert e['latest']['ok']; assert e['samples']==1
    assert client.patch(f'/api/endpoints/{ident}',json={'enabled':False}).status_code==200
    client.post('/api/check'); assert client.get('/api/endpoints').json()[0]['samples']==1
    assert 'Test API' in client.get('/api/export').text
    assert client.delete(f'/api/endpoints/{ident}').status_code==200; assert client.get('/api/endpoints').json()==[]

def test_invalid_input(client): assert client.post('/api/endpoints',json={'name':'Test','url':'file:///etc/passwd'}).status_code==400

def test_origin(client): assert client.post('/api/check',headers={'origin':'https://evil.example'}).status_code==403

def test_ws(client):
    with client.websocket_connect('/ws') as ws: assert ws.receive_json()==[]

def test_demos(client):
    assert client.get('/demo/healthy').status_code==200
    assert client.get('/demo/slow').status_code==200
    assert client.get('/demo/error').status_code==503

def test_export_formula(client):
    client.post('/api/endpoints',json={'name':'=2+2','url':'https://example.com'}); client.post('/api/check'); assert "'=2+2" in client.get('/api/export').text
