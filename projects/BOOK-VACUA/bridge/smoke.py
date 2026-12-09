"""Loopback MCP initialize/list/read probe with a disposable test-only bearer key."""
import asyncio,hashlib,os,secrets,socket,subprocess,sys,time
from pathlib import Path
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
async def probe(url,key):
    async with streamablehttp_client(url,headers={'Authorization':'Bearer '+key}) as (read,write,_):
        async with ClientSession(read,write) as session:
            await session.initialize();tools=await session.list_tools()
            if {t.name for t in tools.tools}!={'get_project_manifest','get_project_context','get_connection_status','find_project_context','get_live_head'}:raise RuntimeError('Unexpected tool surface')
            result=await session.call_tool('get_project_manifest',{})
            if result.isError:raise RuntimeError('Manifest call failed')
            result=await session.call_tool('get_project_context',{'path':'projects/BOOK-VACUA/WORKING-BIBLE.md','offset':0,'limit':100})
            if result.isError:raise RuntimeError('Context call failed')
            result=await session.call_tool('find_project_context',{'query':'WORKING-BIBLE','category':'working_bible','limit':1})
            if result.isError:raise RuntimeError('Discovery call failed')
            import json
            payload=json.loads(next(c.text for c in result.content if c.type=='text'))
            if not payload['matches'] or payload['content_complete'] is not False:raise RuntimeError('Invalid discovery result')
def main():
    here=Path(__file__).resolve().parent
    key=secrets.token_urlsafe(32);env={**os.environ,'MCP_API_KEY_SHA256':hashlib.sha256(key.encode()).hexdigest()}
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    process=subprocess.Popen([sys.executable,'-m','uvicorn','server:app','--app-dir',str(here),'--host','127.0.0.1','--port',str(port),'--no-access-log'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    base='http://127.0.0.1:'+str(port)
    try:
        with httpx.Client(timeout=2,trust_env=False) as client:
            for _ in range(50):
                if process.poll() is not None:raise RuntimeError('MCP process exited')
                try:
                    if client.get(base+'/healthz').status_code==200:break
                except httpx.HTTPError:pass
                time.sleep(0.2)
            else:raise RuntimeError('MCP startup timeout')
            ready=client.get(base+'/readyz')
            if ready.status_code!=200 or ready.json()['status']!='ready':raise RuntimeError('Readiness not reported ready')
            if client.post(base+'/mcp',json={}).status_code!=401:raise RuntimeError('Unauthenticated MCP not denied')
        asyncio.run(asyncio.wait_for(probe(base+'/mcp',key),timeout=30))
    finally:
        process.terminate()
        try:process.wait(timeout=5)
        except subprocess.TimeoutExpired:process.kill();process.wait()
    print('Loopback MCP protocol smoke passed; no deployed service is asserted.')
if __name__=='__main__':main()
