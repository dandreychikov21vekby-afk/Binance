import os, csv, io
from datetime import date
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import select
from .db import Base, engine, get_db
from .models import Transaction
from .schemas import TransactionIn, TransactionOut
from .analytics import dashboard_data, POINTS

Base.metadata.create_all(bind=engine)
app = FastAPI(title="BUSINESS CONTROL AI API", version="0.1.0")
origins = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])

@app.get("/health")
def health():
    return {"status": "ok", "service": "business-control-ai-api", "version": "0.1.0"}

@app.get("/api/points")
def points():
    return {"points": POINTS}

@app.get("/api/dashboard")
def dashboard(year: int | None = None, month: int | None = None, db: Session = Depends(get_db)):
    today = date.today()
    year = year or today.year
    month = month or today.month
    if month < 1 or month > 12:
        raise HTTPException(400, "month must be between 1 and 12")
    return dashboard_data(db, year, month)

@app.get("/api/transactions", response_model=list[TransactionOut])
def list_transactions(limit: int = 100, db: Session = Depends(get_db)):
    limit = max(1, min(limit, 500))
    return db.scalars(select(Transaction).order_by(Transaction.operation_date.desc(), Transaction.id.desc()).limit(limit)).all()

@app.post("/api/transactions", response_model=TransactionOut, status_code=201)
def create_transaction(payload: TransactionIn, db: Session = Depends(get_db)):
    if payload.point not in POINTS:
        raise HTTPException(400, "Unknown point")
    row = Transaction(**payload.model_dump())
    db.add(row); db.commit(); db.refresh(row)
    return row

@app.post("/api/import/csv")
async def import_csv(file: UploadFile = File(...), db: Session = Depends(get_db)):
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(400, "Upload CSV file")
    raw = (await file.read()).decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(raw))
    required = {"operation_date","point","category","direction","amount"}
    if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
        raise HTTPException(400, f"CSV must contain columns: {', '.join(sorted(required))}")
    imported = 0
    for line_no, item in enumerate(reader, start=2):
        try:
            op_date = date.fromisoformat(item["operation_date"])
            payment_date = date.fromisoformat(item["payment_date"]) if item.get("payment_date") else None
            point = item["point"].strip()
            direction = item["direction"].strip()
            amount = float(item["amount"])
            if point not in POINTS or direction not in ("income","expense") or amount <= 0:
                raise ValueError("invalid point/direction/amount")
            db.add(Transaction(operation_date=op_date, payment_date=payment_date, point=point,
                               category=item["category"].strip(), direction=direction, amount=amount,
                               description=item.get("description"), source="csv"))
            imported += 1
        except Exception as exc:
            db.rollback()
            raise HTTPException(400, f"CSV row {line_no}: {exc}")
    db.commit()
    return {"imported": imported, "status": "ok"}

@app.get("/api/ai/insights")
def ai_insights(db: Session = Depends(get_db)):
    data = dashboard_data(db, date.today().year, date.today().month)
    if not any(p["transactions"] for p in data["points"]):
        return {"mode": "baseline", "items": [
            {"severity":"info","title":"Данных пока нет","detail":"Загрузите отчёт или добавьте операции — после этого появятся расчёты и выводы."}
        ]}
    items = []
    for p in data["points"]:
        if p["net"] < 0:
            items.append({"severity":"warning","title":f'{p["point"]}: отрицательный результат',
                          "detail":"Расходы за выбранный период превышают учтённые доходы. Проверьте полноту начислений и расходов."})
        elif p["income"] == 0 and p["expense"] > 0:
            items.append({"severity":"warning","title":f'{p["point"]}: расходы без дохода',
                          "detail":"Есть расходы, но нет зарегистрированных доходов за период."})
    if not items:
        items.append({"severity":"success","title":"Критичных отклонений не найдено",
                      "detail":"Это предварительная проверка введённых данных, а не полноценный прогноз."})
    return {"mode":"rules", "items":items}
