from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .routers import auth, dashboard, documents, jobs

app = FastAPI(title="Logistics SaaS API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins.split(","),
    allow_credentials=True,  # needed for the refresh cookie
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"],
)
for module in (auth, jobs, dashboard, documents):
    app.include_router(module.router)


@app.get("/health")
def health():
    return {"status": "ok"}
