"""Salesforce 이관 기록 표 (main 의 kyw 0012 와 같은 칸)

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-15 21:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('salesforce_imports',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('sf_object', sa.String(length=40), nullable=False),
    sa.Column('sf_id', sa.String(length=18), nullable=False),
    sa.Column('erp_table', sa.String(length=40), nullable=True),
    sa.Column('erp_id', sa.Integer(), nullable=True),
    sa.Column('result', sa.String(length=10), nullable=False),
    sa.Column('reason', sa.String(length=300), nullable=True),
    sa.Column('sf_owner_name', sa.String(length=100), nullable=True),
    sa.Column('raw', sa.Text(), nullable=True),
    sa.Column('imported_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('salesforce_imports', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_salesforce_imports_sf_object'), ['sf_object'], unique=False)
        batch_op.create_index(batch_op.f('ix_salesforce_imports_sf_id'), ['sf_id'], unique=True)
        batch_op.create_index(batch_op.f('ix_salesforce_imports_result'), ['result'], unique=False)


def downgrade() -> None:
    op.drop_table('salesforce_imports')
