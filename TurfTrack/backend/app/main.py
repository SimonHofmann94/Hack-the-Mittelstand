from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import os
from app.database import Base, engine, SessionLocal
from app.routers import auth, races, comments
from app.routers.auth import init_admin
from app.config import settings

Base.metadata.create_all(bind=engine)

app = FastAPI(title="WETT STAR API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs(settings.MEDIA_DIR, exist_ok=True)
os.makedirs(os.path.join(settings.MEDIA_DIR, "thumbnails"), exist_ok=True)
os.makedirs(os.path.join(settings.MEDIA_DIR, "summary_videos"), exist_ok=True)

app.mount("/media", StaticFiles(directory=settings.MEDIA_DIR), name="media")

@app.on_event("startup")
def startup():
    db = SessionLocal()
    init_admin(db)
    db.close()

app.include_router(auth.router)
app.include_router(races.router)
app.include_router(comments.router)

@app.get("/")
def root():
    return {"message": "WETT STAR API is running"}
