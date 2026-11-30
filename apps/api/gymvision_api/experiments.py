"""Expose versioned synthetic experiment records from the repository."""
import json

from fastapi import APIRouter

from .database import ROOT

router = APIRouter(prefix="/api/v1")
RECORDS = ROOT / "docs/experiments/step09"


@router.get("/experiments")
def experiments():
    return [json.loads(path.read_text(encoding="utf8")) for path in sorted(RECORDS.glob("*.json"))]
