from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth import user_payload
from app.core.database import get_db
from app.core.security import current_user
from app.models import StudentProfile, User

router = APIRouter(prefix="/api/students", tags=["students"])


class ProfileIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    hostel: str | None = Field(default=None, max_length=80)
    department: str | None = Field(default=None, max_length=80)
    year_of_study: int | None = Field(default=None, ge=1, le=6)


@router.get("/me")
def get_profile(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"user": user_payload(user, db)}


@router.put("/me")
def update_profile(body: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    profile = db.scalar(select(StudentProfile).where(StudentProfile.user_id == user.id))
    if profile is None:
        profile = StudentProfile(user_id=user.id)
        db.add(profile)
    user.full_name = body.full_name.strip()
    profile.hostel = (body.hostel or "").strip() or None
    profile.department = (body.department or "").strip() or None
    profile.year_of_study = body.year_of_study
    db.commit()
    return {"user": user_payload(user, db)}
