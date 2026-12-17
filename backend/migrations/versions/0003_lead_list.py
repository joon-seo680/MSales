"""리드 목록을 Salesforce 처럼: 국가·소유자 읽지 않음 칸, 사용자별 최근 조회 표

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-16 17:30:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('sales_leads', schema=None) as batch_op:
        batch_op.add_column(sa.Column('country', sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column('is_unread', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.create_table('sales_recent_views',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('entity', sa.String(length=20), nullable=False),
    sa.Column('entity_id', sa.Integer(), nullable=False),
    sa.Column('viewed_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'entity', 'entity_id', name='uq_sales_recent_view')
    )


def downgrade() -> None:
    op.drop_table('sales_recent_views')
    with op.batch_alter_table('sales_leads', schema=None) as batch_op:
        batch_op.drop_column('is_unread')
        batch_op.drop_column('country')
