from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.feedback import FeedbackRating


class FeedbackCreate(BaseModel):
    rating: FeedbackRating
    comment: str | None = Field(default=None, max_length=1000)

    @field_validator("comment", mode="before")
    @classmethod
    def blank_comment_is_none(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @model_validator(mode="after")
    def comment_only_for_thumbs_down(self) -> "FeedbackCreate":
        # Thumbs up needs no explanation: a comment left from an earlier 👎 is dropped
        if self.rating == FeedbackRating.UP:
            self.comment = None
        return self


class FeedbackRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    rating: FeedbackRating
    comment: str | None
    updated_at: datetime
