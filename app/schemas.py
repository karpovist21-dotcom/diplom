from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field


class HighlightBase(BaseModel):
    page: int
    text: str
    annotation_ref: Optional[str] = None
    note: Optional[str] = ''


class HighlightCreate(HighlightBase):
    pass


class HighlightUpdate(BaseModel):
    text: Optional[str] = None
    note: Optional[str] = None


class HighlightOut(HighlightBase):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class BookBase(BaseModel):
    title: str = Field(..., min_length=1)
    author: str = Field(..., min_length=1)
    genre: Optional[str] = 'Без жанра'
    status: Optional[str] = 'planned'
    year: Optional[int] = None
    rating: Optional[float] = 0
    review: Optional[str] = ''


class BookCreate(BookBase):
    pass


class BookUpdate(BaseModel):
    title: Optional[str] = None
    author: Optional[str] = None
    genre: Optional[str] = None
    status: Optional[str] = None
    year: Optional[int] = None
    rating: Optional[float] = None
    review: Optional[str] = None


class BookOut(BookBase):
    id: int
    cover_path: Optional[str] = None
    pdf_path: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    highlights: List[HighlightOut] = []

    class Config:
        from_attributes = True
