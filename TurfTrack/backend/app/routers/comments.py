from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, schemas
from app.auth import get_current_user

router = APIRouter(prefix="/api/races", tags=["comments"])

@router.get("/{race_id}/comments", response_model=list[schemas.CommentOut])
def get_comments(race_id: int, db: Session = Depends(get_db)):
    race = db.query(models.Race).filter(models.Race.id == race_id, models.Race.is_hidden == False).first()
    if not race:
        raise HTTPException(status_code=404, detail="Race not found")
    comments = db.query(models.Comment).filter(models.Comment.race_id == race_id).order_by(models.Comment.timestamp.asc()).all()
    result = []
    for c in comments:
        result.append(schemas.CommentOut(
            id=c.id,
            race_id=c.race_id,
            user_id=c.user_id,
            username=c.user.username,
            text=c.text,
            timestamp=c.timestamp,
        ))
    return result

@router.post("/{race_id}/comments", response_model=schemas.CommentOut)
def add_comment(
    race_id: int,
    comment_data: schemas.CommentCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    race = db.query(models.Race).filter(models.Race.id == race_id, models.Race.is_hidden == False).first()
    if not race:
        raise HTTPException(status_code=404, detail="Race not found")
    comment = models.Comment(
        race_id=race_id,
        user_id=current_user.id,
        text=comment_data.text,
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return schemas.CommentOut(
        id=comment.id,
        race_id=comment.race_id,
        user_id=comment.user_id,
        username=current_user.username,
        text=comment.text,
        timestamp=comment.timestamp,
    )
