"""anytime schedules (a channel with no set time)

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-19 03:45:00

"""
from typing import Sequence, Union

from alembic import op

revision: str = '0007'
down_revision: Union[str, Sequence[str], None] = '0006'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('schedules', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_schedules_kind_valid'), type_='check')
        batch_op.create_check_constraint('kind_valid', "kind IN ('nightly', 'weekly', 'continuous', 'anytime')")


def downgrade() -> None:
    op.execute("UPDATE schedules SET kind = 'nightly' WHERE kind = 'anytime'")
    with op.batch_alter_table('schedules', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_schedules_kind_valid'), type_='check')
        batch_op.create_check_constraint('kind_valid', "kind IN ('nightly', 'weekly', 'continuous')")
