from sqlalchemy import select
from sqlalchemy.orm import Session
from decimal import Decimal
from datetime import date
from .models import Transaction

POINTS = ["Притыцкого", "Росляки", "Липнишки"]

def dashboard_data(db: Session, year: int, month: int):
    start = date(year, month, 1)
    end = date(year + (month == 12), 1 if month == 12 else month + 1, 1)
    rows = db.scalars(select(Transaction).where(
        Transaction.operation_date >= start,
        Transaction.operation_date < end
    )).all()
    result = []
    totals = {"income": Decimal("0"), "expense": Decimal("0")}
    for point in POINTS:
        subset = [x for x in rows if x.point == point]
        income = sum((x.amount for x in subset if x.direction == "income"), Decimal("0"))
        expense = sum((x.amount for x in subset if x.direction == "expense"), Decimal("0"))
        net = income - expense
        totals["income"] += income
        totals["expense"] += expense
        result.append({
            "point": point, "income": float(income), "expense": float(expense),
            "net": float(net), "margin": float(net / income * 100) if income else 0,
            "transactions": len(subset)
        })
    return {
        "period": f"{year:04d}-{month:02d}", "income": float(totals["income"]),
        "expense": float(totals["expense"]), "net": float(totals["income"] - totals["expense"]),
        "points": result, "demo_or_live": "live"
    }
