from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class UserCreate(BaseModel):
    username: str
    password: str

class UserOut(BaseModel):
    id: int
    username: str
    is_admin: bool
    created_at: datetime

    class Config:
        from_attributes = True

class Token(BaseModel):
    access_token: str
    token_type: str

class RaceCreate(BaseModel):
    title: str

class RaceOut(BaseModel):
    id: int
    title: str
    description: Optional[str] = None
    video_path: str
    thumbnail_path: Optional[str] = None
    summary_path: Optional[str] = None
    is_stumped: bool
    is_hidden: bool
    like_count: int
    created_at: datetime

    class Config:
        from_attributes = True

class CommentCreate(BaseModel):
    text: str

class CommentOut(BaseModel):
    id: int
    race_id: int
    user_id: int
    username: str
    text: str
    timestamp: datetime

    class Config:
        from_attributes = True
