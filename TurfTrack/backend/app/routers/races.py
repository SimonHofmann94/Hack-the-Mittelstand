import os
import random
import shutil
import uuid
import ffmpeg
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, schemas
from app.auth import get_current_user, require_admin
from app.config import settings

router = APIRouter(prefix="/api/races", tags=["races"])

class RaceUpdate(BaseModel):
    title: str | None = None
    description: str | None = None

def generate_thumbnail(video_path: str) -> str | None:
    try:
        thumbnail_filename = f"{uuid.uuid4()}.jpg"
        thumbnail_path = os.path.join(settings.MEDIA_DIR, "thumbnails", thumbnail_filename)
        os.makedirs(os.path.join(settings.MEDIA_DIR, "thumbnails"), exist_ok=True)
        (
            ffmpeg
            .input(video_path, ss=1)
            .output(thumbnail_path, vframes=1, format="image2")
            .overwrite_output()
            .run(quiet=True)
        )
        return thumbnail_path
    except Exception:
        return None

@router.post("/", response_model=schemas.RaceOut)
def upload_race(
    title: str = Form(...),
    file: UploadFile = File(...),
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not file.filename or not file.filename.endswith(".mp4"):
        raise HTTPException(status_code=400, detail="Only .mp4 files are allowed")

    os.makedirs(settings.MEDIA_DIR, exist_ok=True)
    video_filename = file.filename
    video_path = os.path.join(settings.MEDIA_DIR, video_filename)

    with open(video_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    thumbnail_path = generate_thumbnail(video_path)

    race = models.Race(
        title=title,
        video_path=video_path,
        thumbnail_path=thumbnail_path,
    )
    db.add(race)
    db.commit()
    db.refresh(race)
    return race

@router.get("/", response_model=list[schemas.RaceOut])
def list_races(db: Session = Depends(get_db)):
    races = db.query(models.Race).filter(models.Race.is_hidden == False).order_by(models.Race.created_at.desc()).all()
    return races

@router.get("/admin", response_model=list[schemas.RaceOut])
def list_races_admin(db: Session = Depends(get_db), admin: models.User = Depends(require_admin)):
    races = db.query(models.Race).order_by(models.Race.created_at.desc()).all()
    return races

@router.get("/{race_id}", response_model=schemas.RaceOut)
def get_race(race_id: int, db: Session = Depends(get_db)):
    race = db.query(models.Race).filter(models.Race.id == race_id, models.Race.is_hidden == False).first()
    if not race:
        raise HTTPException(status_code=404, detail="Race not found")
    return race

@router.put("/{race_id}", response_model=schemas.RaceOut)
def update_race(race_id: int, data: RaceUpdate, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    race = db.query(models.Race).filter(models.Race.id == race_id).first()
    if not race:
        raise HTTPException(status_code=404, detail="Race not found")
    if data.title is not None:
        race.title = data.title
    if data.description is not None:
        race.description = data.description
    db.commit()
    db.refresh(race)
    return race

@router.post("/{race_id}/like", response_model=schemas.RaceOut)
def like_race(race_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    race = db.query(models.Race).filter(models.Race.id == race_id, models.Race.is_hidden == False).first()
    if not race:
        raise HTTPException(status_code=404, detail="Race not found")
    race.like_count += 1
    db.commit()
    db.refresh(race)
    return race

@router.post("/{race_id}/stump", response_model=schemas.RaceOut)
def call_stump(race_id: int, db: Session = Depends(get_db), admin: models.User = Depends(require_admin)):
    race = db.query(models.Race).filter(models.Race.id == race_id).first()
    if not race:
        raise HTTPException(status_code=404, detail="Race not found")

    summary_dir = os.path.join(settings.MEDIA_DIR, "summary_videos")
    if os.path.isdir(summary_dir):
        mp4_files = [f for f in os.listdir(summary_dir) if f.endswith(".mp4")]
        if mp4_files:
            chosen = random.choice(mp4_files)
            race.summary_path = os.path.join(summary_dir, chosen)

    race.is_stumped = True
    db.commit()
    db.refresh(race)
    return race

@router.delete("/{race_id}")
def soft_delete_race(race_id: int, db: Session = Depends(get_db), admin: models.User = Depends(require_admin)):
    race = db.query(models.Race).filter(models.Race.id == race_id).first()
    if not race:
        raise HTTPException(status_code=404, detail="Race not found")
    race.is_hidden = True
    db.commit()
    return {"message": "Race hidden"}
