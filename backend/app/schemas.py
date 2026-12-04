from typing import Literal, Optional
from pydantic import BaseModel

class QueryRequest(BaseModel):
    query: str
    language: Literal["en", "hi", "mr"] = "en"

class Warning(BaseModel):
    source: str
    text: str
    issued_at: Optional[str] = None

class Evidence(BaseModel):
    source: str
    timestamp: str
    freshness: Literal["fresh", "stale", "fixture"]
    coverage: Optional[str] = None
    confidence: Optional[float] = None

class FinalResponse(BaseModel):
    answer: str
    language: str = "en"
    warnings: list[Warning] = []
    risk: Optional[dict] = None
    map_layers: list[dict] = []
    evidence: list[Evidence] = []
    caveats: list[str] = []

class Intent(BaseModel):
    kind: Literal["conditions", "risk", "pfz", "route", "unknown"]
    location_name: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    time_utc: Optional[str] = None      # ISO-8601, UTC
    missing: list[str] = []             # what we could not extract