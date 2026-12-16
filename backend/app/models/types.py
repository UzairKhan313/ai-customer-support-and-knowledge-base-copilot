from enum import StrEnum

from sqlalchemy import Enum


def str_enum(enum_class: type[StrEnum]) -> Enum:
    """Store a StrEnum as VARCHAR(20) with its lowercase value, not a Postgres ENUM type
    (adding a value later is then a code change, not a migration)."""
    return Enum(
        enum_class,
        native_enum=False,
        length=20,
        values_callable=lambda enum: [member.value for member in enum],
    )
