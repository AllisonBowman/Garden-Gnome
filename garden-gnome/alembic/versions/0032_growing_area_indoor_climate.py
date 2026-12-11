"""growing area indoor climate -- how an indoor space is heated and kept

Revision ID: 0032_growing_area_indoor_climate
Revises: 0031_site_override
Create Date: 2026-12-11

`temp_exposure = indoor` has meant "climate-controlled; stable ambient
temperature" since 0005, and nothing more. Winter is when that stops being
true enough: a heated room's air is far drier than the plants in it would
choose, a night setback is a real night, and a garage that keeps a fig
dormant is "indoors" too. These columns let the owner say how the space is
kept, so the server can estimate its temperature and winter humidity
(services/indoor_climate.py) instead of assuming them.

  indoor_setting         living_space | cool_room | dormant_storage
  indoor_use             year_round | winter_only (outdoor plants wintering)
  heat_source            forced_air, radiator, ... unheated
  day_temp_f             the thermostat by day, as the owner set it
  night_temp_f           and at night
  humidifier             True / False; NULL means never asked
  humidifier_target_pct  its setting, when it has one
  window_facing          north | east | south | west | none

Every column is nullable with no default, the same rule as 0018: a
thermostat nobody set is not 70°F, and an estimate built on a guessed one
would read as a fact about somebody's house.

Downgrade drops them, losing what the owner typed.
"""
from typing import Sequence, Union

import sqlalchemy as sa
import sqlmodel
from alembic import op


revision: str = "0032_growing_area_indoor_climate"
down_revision: Union[str, Sequence[str], None] = "0031_site_override"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TEXT_COLUMNS = ("indoor_setting", "indoor_use", "heat_source", "window_facing")
INT_COLUMNS = ("day_temp_f", "night_temp_f", "humidifier_target_pct")


def upgrade() -> None:
    with op.batch_alter_table("growingarea", schema=None) as batch_op:
        for name in TEXT_COLUMNS:
            batch_op.add_column(sa.Column(
                name, sqlmodel.sql.sqltypes.AutoString(), nullable=True))
        for name in INT_COLUMNS:
            batch_op.add_column(sa.Column(name, sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("humidifier", sa.Boolean(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("growingarea", schema=None) as batch_op:
        batch_op.drop_column("humidifier")
        for name in reversed(INT_COLUMNS):
            batch_op.drop_column(name)
        for name in reversed(TEXT_COLUMNS):
            batch_op.drop_column(name)
