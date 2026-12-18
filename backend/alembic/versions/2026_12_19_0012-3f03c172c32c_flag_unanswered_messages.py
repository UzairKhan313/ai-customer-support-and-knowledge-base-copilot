"""flag unanswered messages

Revision ID: 3f03c172c32c
Revises: 375e0f8502e9
Create Date: 2026-12-19 00:12:41.104203

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "3f03c172c32c"
down_revision: str | Sequence[str] | None = "375e0f8502e9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Same values as app.core.config / app.rag.prompts at the time of this migration
# (a migration must not change if the app's settings change later)
MIN_RELEVANCE = 0.1
NO_ANSWER = "I don't know based on the available documents"


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column("is_unanswered", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "messages",
        sa.Column(
            "unanswered_reason",
            sa.Enum(
                "no_answer",
                "low_confidence",
                "thumbs_down",
                name="unansweredreason",
                native_enum=False,
                length=20,
            ),
            nullable=True,
        ),
    )

    # Existing answers: flag them from what we already know, so the analytics (M51)
    # aren't empty for older chats. Same order of priority as the app (M50).
    op.execute(
        sa.text(
            """
            UPDATE messages SET is_unanswered = true, unanswered_reason = 'no_answer'
            WHERE role = 'assistant' AND position(lower(:no_answer) in lower(content)) > 0
            """
        ).bindparams(no_answer=NO_ANSWER)
    )
    op.execute(
        sa.text(
            """
            UPDATE messages m SET is_unanswered = true, unanswered_reason = 'low_confidence'
            FROM retrieval_logs l
            WHERE l.message_id = m.id AND NOT m.is_unanswered
              AND (l.config ->> 'use_rerank')::boolean
              AND jsonb_array_length(l.results) > 0
              AND (l.results -> 0 ->> 'score')::float < :min_relevance
            """
        ).bindparams(min_relevance=MIN_RELEVANCE)
    )
    op.execute(
        """
        UPDATE messages m SET is_unanswered = true, unanswered_reason = 'thumbs_down'
        FROM feedback f
        WHERE f.message_id = m.id AND f.rating = 'down' AND NOT m.is_unanswered
        """
    )


def downgrade() -> None:
    op.drop_column("messages", "unanswered_reason")
    op.drop_column("messages", "is_unanswered")
