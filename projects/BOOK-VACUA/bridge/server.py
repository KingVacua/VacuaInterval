"""Authenticated, read-only MCP endpoint for a deployed BOOK-VACUA snapshot."""
import json,os,re
from pathlib import Path
from contextlib import asynccontextmanager
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Mount,Route
from bridge_core import Guard,context,Denied,readiness,snapshot_digest,key_hashes
from context_routing import find_context,validate_routing_packet as validate_packet
from live_head import check as live_head_check
from mcp.server.fastmcp.exceptions import ToolError
packet_path=Path(__file__).with_name('context_snapshot.json')
if packet_path.is_symlink() or packet_path.stat().st_size>4194304:raise RuntimeError('Unsafe snapshot file')
packet=validate_packet(json.loads(packet_path.read_text(encoding='utf-8')))
host=os.environ.get('RENDER_EXTERNAL_HOSTNAME',os.environ.get('BRIDGE_HOST','localhost'))
if not re.fullmatch('[a-z0-9.-]+',host):raise RuntimeError('Invalid public host')
mcp=FastMCP('BOOK-VACUA Bridge',stateless_http=True,json_response=True,transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=True,allowed_hosts=[host,host+':443','localhost:*','127.0.0.1:*'],allowed_origins=['https://'+host,'https://www.perplexity.ai','https://perplexity.ai','https://enterprise.perplexity.ai']))
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False))
def get_project_manifest()->dict:
    """List authorized source metadata at the deployed commit; content is not yet loaded."""
    return {'project_id':'BOOK-VACUA','repository':packet['repository'],'snapshot_commit':packet['commit'],'snapshot_sha256':snapshot_digest(packet),'source_count':len(packet['records']),'freshness':packet['freshness'],'sources':[{'path':p,'blob_sha':r['blob_sha'],'projection':r['projection'],'content_loaded':False} for p,r in sorted(packet['records'].items())],'warning':'Deployment may lag GitHub main. No live HEAD check or automatic canon approval.'}
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False))
def get_project_context(path:str,offset:int=0,limit:int=8000)->dict:
    """Read a bounded authorized source selection. Follow next_offset before claiming full coverage."""
    return context(packet,path,offset,limit)
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False))
def get_connection_status()->dict:
    """Report this bridge's actual read-only scope; do not infer complete synchronization."""
    return {'project_id':'BOOK-VACUA','snapshot_commit':packet['commit'],'github_writes_enabled':False,'automatic_chat_capture':False,'webhook_inbox_deployed':False,'live_head_verified':False,'source_delivery':'ON_TOOL_CALL','git_refresh':'ON_RENDER_DEPLOY','canonical_authority':'UNCHANGED'}
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False))
def find_project_context(query:str,category:str='all',offset:int=0,limit:int=5)->dict:
    """Discover authorized snapshot sources; excerpts are partial, not full source delivery."""
    try:
        return find_context(packet,query,category,offset,limit)
    except Denied as exc:
        raise ToolError(str(exc)) from None
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=True))
def get_live_head()->dict:
    """Compare the deployed snapshot commit with GitHub main. Reports UNVERIFIED if the check cannot complete; never changes anything."""
    return live_head_check(packet['commit'],packet['repository'])
inner=mcp.streamable_http_app()
@asynccontextmanager
async def lifespan(app):
    async with mcp.session_manager.run():yield
async def health(request):
    return JSONResponse({'status':'up','mcp_configured':key_hashes(os.environ.get('MCP_API_KEY_SHA256','')) is not None})
async def ready(request):
    ok,checks=readiness(packet);return JSONResponse({'status':'ready' if ok else 'not_ready','checks':checks},status_code=200 if ok else 503,headers={'Cache-Control':'no-store'})
app=Starlette(routes=[Route('/healthz',health),Route('/readyz',ready),Mount('/',app=Guard(inner))],lifespan=lifespan)
