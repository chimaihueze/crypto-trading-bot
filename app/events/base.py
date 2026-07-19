from datetime import timezone, datetime

from pydantic import BaseModel, Field


class Event(BaseModel):
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))