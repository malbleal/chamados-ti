"""Aplicação FastAPI principal do PWA de Chamados de TI."""
import html
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.routers import (
    acesso_ip,
    admin,
    autenticacao,
    chamados,
    notificacoes,
    prevencao,
    unidades,
)
from app.servicos.acesso_ip import ip_permitido, registrar_bloqueio

app = FastAPI(
    title="PWA de Chamados de TI",
    version="0.1.0",
    description="Chamados de TI com matrícula como identificador, sem e-mail corporativo.",
)

# Liberado só para origens de desenvolvimento. Quando o PWA for servido
# pelo próprio FastAPI (Etapa 7), essa lista pode ser restringida.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "http://localhost:5500",
        "http://127.0.0.1:5500",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

MSG_BLOQUEIO = (
    "Acesso não autorizado para este endereço de rede. Procure a equipe de TI."
)

_PAGINA_BLOQUEIO = """<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Acesso não autorizado</title>
<style>body{font-family:system-ui,sans-serif;background:#1621AD;color:#fff;display:flex;min-height:100vh;align-items:center;justify-content:center;margin:0;padding:24px;text-align:center}main{max-width:420px}h1{font-size:1.4rem}p{opacity:.9}</style>
</head><body><main><h1>Acesso não autorizado</h1>
<p>Este endereço de rede (<strong>__IP__</strong>) não está liberado para usar o sistema. Procure a equipe de TI.</p>
</main></body></html>"""


# Declarado depois do CORS, portanto roda ANTES dele (camada mais externa):
# IP não liberado é barrado antes de qualquer rota ou arquivo estático.
@app.middleware("http")
async def controle_de_ip(request: Request, call_next):
    cliente = request.client.host if request.client else None
    if cliente:
        servidor = request.scope.get("server")
        servidor_ip = servidor[0] if servidor else None
        liberado = await run_in_threadpool(ip_permitido, cliente, servidor_ip)
        if not liberado:
            registrar_bloqueio(cliente)
            if "text/html" in request.headers.get("accept", ""):
                pagina = _PAGINA_BLOQUEIO.replace("__IP__", html.escape(cliente))
                return HTMLResponse(pagina, status_code=403)
            return JSONResponse({"detail": MSG_BLOQUEIO}, status_code=403)
    return await call_next(request)


app.include_router(autenticacao.router)
app.include_router(chamados.router)
app.include_router(admin.router)
app.include_router(acesso_ip.router)
app.include_router(unidades.router)
app.include_router(prevencao.router)
app.include_router(notificacoes.router)

# Etapa 6.5 — serve os arquivos do PWA (HTML/CSS/JS) pelo próprio FastAPI.
# BASE_DIR amarra o caminho à raiz do projeto, independente de onde o
# uvicorn for executado.
BASE_DIR = Path(__file__).resolve().parent
app.mount("/static", StaticFiles(directory=BASE_DIR / "app" / "static"), name="static")


@app.get("/", include_in_schema=False)
def raiz() -> RedirectResponse:
    """Quem abre a raiz (localhost:8000 ou IP:8000) cai direto no login."""
    return RedirectResponse(url="/static/index.html")