"""One process serves the REST API, the MCP server (/mcp) and the built React app."""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from . import config, mcp_server, orders
from .api import router
from .seed import seed

mcp_app = mcp_server.build_app()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    seed()
    simulator = asyncio.create_task(orders.run_simulator())
    async with mcp_server.mcp.session_manager.run():
        yield
    simulator.cancel()


app = FastAPI(title="Twiggy", lifespan=lifespan)
app.include_router(router)


@app.get("/health")
def health():
    return {"ok": True}


app.router.routes.extend(mcp_app.routes)  # adds /mcp
if config.STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=config.STATIC_DIR, html=True), name="web")
