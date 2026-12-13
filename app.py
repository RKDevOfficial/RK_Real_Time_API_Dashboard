"""RK Real-Time API Dashboard: local single-operator web application."""
import asyncio
import csv
import io
import os
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from urllib.parse import urlsplit
import httpx
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware
from core.store import Store
from core.monitor import Monitor, validate_url

ROOT=Path(__file__).resolve().parent

def create_app(db_path=None, background=True, transport=None):
    if db_path is None:
        folder=ROOT/'data'; folder.mkdir(exist_ok=True); db_path=folder/'monitor.sqlite3'
    store=Store(db_path)
    @asynccontextmanager
    async def lifespan(app):
        async with httpx.AsyncClient(timeout=5, trust_env=False, transport=transport, headers={'User-Agent':'RK-API-Monitor/1.0'}) as client:
            app.state.monitor=Monitor(store,client)
            task=asyncio.create_task(app.state.monitor.run()) if background else None
            try: yield
            finally:
                if task:
                    task.cancel()
                    with suppress(asyncio.CancelledError): await task
    app=FastAPI(title='RK Real-Time API Dashboard', lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=['127.0.0.1','localhost','testserver'])
    app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')

    def same_origin(origin,host):
        return not origin or (urlsplit(origin).scheme in ('http','https') and urlsplit(origin).netloc==host)

    @app.middleware('http')
    async def protect(request:Request,call_next):
        if request.method not in ('GET','HEAD','OPTIONS') and not same_origin(request.headers.get('origin'),request.headers.get('host')):
            return Response('Cross-origin mutation denied',status_code=403)
        return await call_next(request)

    class Endpoint(BaseModel):
        name:str=Field(min_length=1,max_length=80)
        url:str=Field(min_length=1,max_length=2048)
    class Toggle(BaseModel):
        enabled:bool

    @app.get('/',include_in_schema=False)
    async def home(): return FileResponse(ROOT/'static'/'index.html')

    @app.get('/api/endpoints')
    async def endpoints(): return await asyncio.to_thread(store.snapshot)

    @app.post('/api/endpoints',status_code=201)
    async def add(payload:Endpoint):
        try:
            if not payload.name.strip(): raise ValueError('Name cannot be blank.')
            ident=await asyncio.to_thread(store.add,payload.name.strip(),validate_url(payload.url))
        except ValueError as exc: raise HTTPException(400,str(exc)) from exc
        return {'id':ident}

    @app.patch('/api/endpoints/{ident}')
    async def toggle(ident:int,payload:Toggle):
        if not await asyncio.to_thread(store.toggle,ident,payload.enabled): raise HTTPException(404,'Endpoint not found')
        return {'ok':True}

    @app.delete('/api/endpoints/{ident}')
    async def delete(ident:int):
        if not await asyncio.to_thread(store.delete,ident): raise HTTPException(404,'Endpoint not found')
        return {'ok':True}

    @app.post('/api/check')
    async def check():
        await app.state.monitor.check_all()
        return {'ok':True}

    @app.get('/api/export')
    async def export():
        rows=await asyncio.to_thread(store.export)
        out=io.StringIO(); fields=['name','url','checked_at','status_code','latency_ms','ok','error']
        writer=csv.DictWriter(out,fieldnames=fields); writer.writeheader()
        for row in rows:
            # Protect spreadsheets against formula injection from operator-entered names.
            for k in ('name','url','error'):
                if row[k].lstrip().startswith(('=','+','-','@')): row[k]="'"+row[k]
            writer.writerow(row)
        return Response(out.getvalue(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="rk-api-history.csv"'})

    @app.websocket('/ws')
    async def socket(ws:WebSocket):
        if not same_origin(ws.headers.get('origin'),ws.headers.get('host')):
            await ws.close(code=1008); return
        await ws.accept()
        try:
            while True:
                await ws.send_json(await asyncio.to_thread(store.snapshot))
                # Receive disconnects promptly, otherwise publish a fresh snapshot every 2 seconds.
                try: await asyncio.wait_for(ws.receive_text(),timeout=2)
                except asyncio.TimeoutError: pass
        except WebSocketDisconnect: pass

    @app.get('/demo/healthy')
    async def healthy(): return {'status':'healthy'}
    @app.get('/demo/slow')
    async def slow(): await asyncio.sleep(.65); return {'status':'healthy','demo':'slow'}
    @app.get('/demo/error')
    async def demo_error(): raise HTTPException(503,'Simulated outage')
    return app

if __name__=='__main__':
    import uvicorn
    uvicorn.run(create_app(),host='127.0.0.1',port=5017)
