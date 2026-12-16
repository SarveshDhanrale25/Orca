from typing import Literal, Optional
from pydantic import BaseModel


class QueryRequest(BaseModel):
    query: str
    language: Literal["en", "hi", "mr"] = "en"


class Warning(BaseModel):
    source: str                       # issuer, e.g. "IMD" or "INCOIS"
    text: str                         # headline
    severity: Optional[str] = None    # advisory | watch | warning | severe_warning
    issued_at: Optional[str] = None   # ISO-8601 IST (+05:30)


class Evidence(BaseModel):
    """UI view of A's rich evidence object (see contracts/schemas/evidence.schema.json).
    Built by response_assembler.to_ui_evidence(); never filled by hand."""
    evidence_id: Optional[str] = None
    source: str
    timestamp: str                    # the time the data describes (valid_at), IST
    freshness: Literal["fresh", "aging", "stale", "unknown"]
    is_fixture: bool = False          # True = demo fixture, not live data
    coverage: Optional[str] = None
    confidence: Optional[Literal["low", "medium", "high"]] = None
    reason: Optional[str] = None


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
    time_ist: Optional[str] = None      # ISO-8601 with +05:30, never naive, never Z
    missing: list[str] = []             # what we could not extract
    # Route queries have a second point; single-place intents leave these None.
    origin_name: Optional[str] = None
    origin_lat: Optional[float] = None
    origin_lon: Optional[float] = None
    destination_name: Optional[str] = None
    destination_lat: Optional[float] = None
    destination_lon: Optional[float] = None
