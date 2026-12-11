"""fact_report -- a reader's report that a species page states something wrong

Revision ID: 0032_fact_report
Revises: 0031_site_override
Create Date: 2026-12-11

One concern: `fact_report`, what "Report a fact" records instead of an email
(app/routers/fact_reports.py). A report is never a Claim and no catalog code
reads this table. `user_id` and `species_id` are indexed, with no database
foreign key, as on the land tables (PLAN.md D3); account deletion removes a
user's reports by hand (auth.delete_me).

Additive: a new table, nothing existing is touched. Downgrade drops it, and
with it every report not yet read.
"""
from typing import Sequence, Union

import sqlalchemy as sa
import sqlmodel
from alembic import op


revision: str = "0032_fact_report"
down_revision: Union[str, Sequence[str], None] = "0031_site_override"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "fact_report",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("species_id", sa.Integer(), nullable=False),
        sa.Column("scientific_name", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("field", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("harm_capable", sa.Boolean(), nullable=False),
        sa.Column("shown_value", sa.JSON(), nullable=True),
        sa.Column("claimed_value", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("note", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=False), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_fact_report_user_id"), "fact_report",
                    ["user_id"], unique=False)
    op.create_index(op.f("ix_fact_report_species_id"), "fact_report",
                    ["species_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_fact_report_species_id"), table_name="fact_report")
    op.drop_index(op.f("ix_fact_report_user_id"), table_name="fact_report")
    op.drop_table("fact_report")
