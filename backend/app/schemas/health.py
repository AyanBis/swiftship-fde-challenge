"""Health check response schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str
    environment: str
    timestamp: datetime


class DatabaseHealthResponse(BaseModel):
    status: Literal["ok", "unconfigured", "error"]
    database: Literal["connected", "unconfigured", "unreachable"]
    pool_mode: str
    detail: str
    timestamp: datetime
