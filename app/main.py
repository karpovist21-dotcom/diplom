from pathlib import Path
from uuid import uuid4
import csv

from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import HTMLResponse, FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from .database import Base, engine, get_db
from .models import Book, Highlight
from .schemas import BookOut, HighlightOut
from .pdf_processor import extract_highlights_from_pdf

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / 'static'
UPLOADS_DIR = STATIC_DIR / 'uploads'
COVERS_DIR = UPLOADS_DIR / 'covers'
PDFS_DIR = UPLOADS_DIR / 'pdfs'
COVERS_DIR.mkdir(parents=True, exist_ok=True)
PDFS_DIR.mkdir(parents=True, exist_ok=True)

Base.metadata.create_all(bind=engine)

app = FastAPI(title='Личная библиотека')
app.mount('/static', StaticFiles(directory=STATIC_DIR), name='static')


@app.get('/', response_class=HTMLResponse)
def root():
    return (BASE_DIR / 'templates' / 'index.html').read_text(encoding='utf-8')


@app.get('/api/books', response_model=list[BookOut])
def list_books(
    sort_by: str = 'created_at',
    order: str = 'desc',
    status: str | None = None,
    query: str | None = None,
    db: Session = Depends(get_db)
):
    q = db.query(Book)
    if status:
        q = q.filter(Book.status == status)
    if query:
        like = f'%{query}%'
        q = q.filter((Book.title.ilike(like)) | (Book.author.ilike(like)) | (Book.genre.ilike(like)))

    sortable = {
        'title': Book.title,
        'author': Book.author,
        'rating': Book.rating,
        'year': Book.year,
        'created_at': Book.created_at,
        'updated_at': Book.updated_at,
    }
    column = sortable.get(sort_by, Book.created_at)
    q = q.order_by(column.asc() if order == 'asc' else column.desc())
    return q.all()


@app.post('/api/books', response_model=BookOut)
async def create_book(
    title: str = Form(...),
    author: str = Form(...),
    genre: str = Form('Без жанра'),
    status: str = Form('planned'),
    year: int | None = Form(None),
    rating: float = Form(0),
    review: str = Form(''),
    cover: UploadFile | None = File(None),
    pdf: UploadFile | None = File(None),
    db: Session = Depends(get_db)
):
    cover_path = None
    pdf_path = None

    if cover and cover.filename:
        ext = Path(cover.filename).suffix.lower() or '.jpg'
        filename = f'{uuid4().hex}{ext}'
        content = await cover.read()
        (COVERS_DIR / filename).write_bytes(content)
        cover_path = f'/static/uploads/covers/{filename}'

    if pdf and pdf.filename:
        ext = Path(pdf.filename).suffix.lower()
        if ext != '.pdf':
            raise HTTPException(status_code=400, detail='Можно загрузить только PDF')
        filename = f'{uuid4().hex}.pdf'
        pdf_bytes = await pdf.read()
        (PDFS_DIR / filename).write_bytes(pdf_bytes)
        pdf_path = f'/static/uploads/pdfs/{filename}'
    else:
        pdf_bytes = None

    book = Book(
        title=title,
        author=author,
        genre=genre,
        status=status,
        year=year,
        rating=rating,
        review=review,
        cover_path=cover_path,
        pdf_path=pdf_path,
    )
    db.add(book)
    db.commit()
    db.refresh(book)

    if pdf_bytes:
        highlights = extract_highlights_from_pdf(pdf_bytes)
        for item in highlights:
            db.add(Highlight(book_id=book.id, **item))
        db.commit()
        db.refresh(book)

    return book


@app.put('/api/books/{book_id}', response_model=BookOut)
def update_book(book_id: int, payload: dict, db: Session = Depends(get_db)):
    book = db.query(Book).filter(Book.id == book_id).first()
    if not book:
        raise HTTPException(status_code=404, detail='Книга не найдена')
    for key, value in payload.items():
        if hasattr(book, key) and value is not None:
            setattr(book, key, value)
    db.commit()
    db.refresh(book)
    return book


@app.delete('/api/books/{book_id}')
def delete_book(book_id: int, db: Session = Depends(get_db)):
    book = db.query(Book).filter(Book.id == book_id).first()
    if not book:
        raise HTTPException(status_code=404, detail='Книга не найдена')
    db.delete(book)
    db.commit()
    return {'ok': True}


@app.get('/api/books/{book_id}/highlights', response_model=list[HighlightOut])
def get_highlights(book_id: int, db: Session = Depends(get_db)):
    book = db.query(Book).filter(Book.id == book_id).first()
    if not book:
        raise HTTPException(status_code=404, detail='Книга не найдена')
    return db.query(Highlight).filter(Highlight.book_id == book_id).order_by(Highlight.page.asc()).all()


@app.put('/api/highlights/{highlight_id}', response_model=HighlightOut)
def update_highlight(highlight_id: int, payload: dict, db: Session = Depends(get_db)):
    highlight = db.query(Highlight).filter(Highlight.id == highlight_id).first()
    if not highlight:
        raise HTTPException(status_code=404, detail='Выделение не найдено')
    if 'text' in payload and payload['text'] is not None:
        highlight.text = payload['text']
    if 'note' in payload and payload['note'] is not None:
        highlight.note = payload['note']
    db.commit()
    db.refresh(highlight)
    return highlight


@app.get('/api/report')
def download_report(db: Session = Depends(get_db)):
    report_path = BASE_DIR / 'library_report.csv'
    books = db.query(Book).order_by(Book.title.asc()).all()
    with report_path.open('w', newline='', encoding='utf-8-sig') as f:
        writer = csv.writer(f)
        writer.writerow(['ID', 'Название', 'Автор', 'Жанр', 'Статус', 'Год', 'Оценка', 'Отзыв', 'Количество выделений'])
        for book in books:
            writer.writerow([
                book.id, book.title, book.author, book.genre, book.status, book.year or '',
                book.rating, book.review, len(book.highlights)
            ])
    return FileResponse(report_path, filename='library_report.csv', media_type='text/csv')


@app.get('/api/stats')
def get_stats(db: Session = Depends(get_db)):
    books = db.query(Book).all()
    total = len(books)
    reading = sum(1 for b in books if b.status == 'reading')
    finished = sum(1 for b in books if b.status == 'finished')
    avg_rating = round(sum(b.rating or 0 for b in books) / total, 1) if total else 0
    highlights = db.query(Highlight).count()
    return {
        'total_books': total,
        'reading_now': reading,
        'finished': finished,
        'avg_rating': avg_rating,
        'total_highlights': highlights,
    }
