"""Shafaf schema: reference data, public companies, contributions without user ids, reviews and
interviews, moderation and takedowns, employer accounts, aggregate cells and benchmark reports.

Every table with a ``tenant_id`` gets ENABLE/FORCE ROW LEVEL SECURITY (handbook §6.6). Tables that
hold individual data also get the RESTRICTIVE ``no_stats`` policy, and ``contributor_links`` the
``link_only`` one (see ``rls.py``): the public statistics path can read ``aggregate_cells`` and the
directory, and nothing individual, as a rule of the database rather than of the code.

Revision ID: 0001
Revises:
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from shafaf_api.migrations.rls import disable_rls, enable_link_only, enable_rls
revision: str = '0001'
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PUBLIC_TABLES = ("companies", "company_summaries", "company_daily_stats", "aggregate_cells")
INDIVIDUAL_TABLES = (
    "salary_submissions",
    "unlock_grants",
    "submission_verifications",
    "reviews",
    "review_revisions",
    "interview_experiences",
    "review_votes",
    "moderation_jobs",
    "moderation_cases",
    "content_reports",
    "appeals",
    "takedown_requests",
    "employer_accounts",
    "claim_requests",
    "org_settings",
    "user_settings",
    "benchmark_reports",
    "report_jobs",
)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_table('advertised_salaries',
    sa.Column('job_ref', sa.String(length=100), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('role_id', sa.String(length=40), nullable=True),
    sa.Column('location', sa.String(length=60), nullable=True),
    sa.Column('company_ref', sa.String(length=80), nullable=True),
    sa.Column('min_amount', sa.BigInteger(), nullable=True),
    sa.Column('max_amount', sa.BigInteger(), nullable=True),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('pay_period', sa.String(length=10), nullable=False),
    sa.Column('net_or_gross', sa.String(length=5), nullable=True),
    sa.Column('posted_month', sa.String(length=7), nullable=False),
    sa.Column('dedupe_key', sa.String(length=64), nullable=False),
    sa.Column('counted', sa.Boolean(), nullable=False),
    sa.Column('extraction_confidence', sa.Numeric(precision=3, scale=2), nullable=False),
    sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('expires_on', sa.Date(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('job_ref')
    )
    op.create_index(op.f('ix_advertised_salaries_dedupe_key'), 'advertised_salaries', ['dedupe_key'], unique=False)
    op.create_index(op.f('ix_advertised_salaries_role_id'), 'advertised_salaries', ['role_id'], unique=False)
    op.create_table('aggregate_cells',
    sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
    sa.Column('cell_key', sa.String(length=200), nullable=False),
    sa.Column('data_version', sa.String(length=40), nullable=False),
    sa.Column('series', sa.String(length=10), nullable=False),
    sa.Column('basis', sa.String(length=8), nullable=False),
    sa.Column('pay', sa.String(length=6), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('level', sa.String(length=10), nullable=False),
    sa.Column('role_id', sa.String(length=40), nullable=False),
    sa.Column('location', sa.String(length=60), nullable=False),
    sa.Column('experience_band', sa.String(length=8), nullable=False),
    sa.Column('company_id', sa.String(length=40), nullable=True),
    sa.Column('industry', sa.String(length=40), nullable=True),
    sa.Column('size_band', sa.String(length=12), nullable=True),
    sa.Column('dimensions', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('p25', sa.BigInteger(), nullable=True),
    sa.Column('p50', sa.BigInteger(), nullable=False),
    sa.Column('p75', sa.BigInteger(), nullable=True),
    sa.Column('n_bucket', sa.String(length=10), nullable=False),
    sa.Column('companies_bucket', sa.String(length=10), nullable=True),
    sa.Column('confidence', sa.String(length=8), nullable=False),
    sa.Column('cpi_base_month', sa.String(length=7), nullable=True),
    sa.Column('trend', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('histogram', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('published_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('last_changed_version', sa.String(length=40), nullable=True),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_aggregate_cells_cell_key'), 'aggregate_cells', ['cell_key'], unique=False)
    op.create_index(op.f('ix_aggregate_cells_company_id'), 'aggregate_cells', ['company_id'], unique=False)
    op.create_index(op.f('ix_aggregate_cells_data_version'), 'aggregate_cells', ['data_version'], unique=False)
    op.create_index(op.f('ix_aggregate_cells_tenant_id'), 'aggregate_cells', ['tenant_id'], unique=False)
    op.create_index('ix_cell_lookup', 'aggregate_cells', ['role_id', 'location', 'experience_band', 'basis', 'pay'], unique=False)
    op.create_index('uq_cell', 'aggregate_cells', ['cell_key', 'data_version', 'series', 'basis', 'pay'], unique=True)
    op.create_table('aggregate_versions',
    sa.Column('version', sa.String(length=40), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('cell_count', sa.Integer(), nullable=False),
    sa.Column('cpi_base_month', sa.String(length=7), nullable=True),
    sa.Column('published_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('reason', sa.String(length=20), nullable=False),
    sa.Column('note', sa.String(length=300), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('version')
    )
    op.create_table('appeals',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('case_id', sa.String(length=40), nullable=False),
    sa.Column('appellant_hash', sa.String(length=40), nullable=False),
    sa.Column('appellant_kind', sa.String(length=10), nullable=False),
    sa.Column('explanation', sa.Text(), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('decided_by', sa.String(length=60), nullable=True),
    sa.Column('decision_case_id', sa.String(length=40), nullable=True),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_appeals_case_id'), 'appeals', ['case_id'], unique=False)
    op.create_index(op.f('ix_appeals_tenant_id'), 'appeals', ['tenant_id'], unique=False)
    op.create_table('audit_records',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('action', sa.String(length=80), nullable=False),
    sa.Column('actor', sa.String(length=80), nullable=False),
    sa.Column('subject', sa.String(length=160), nullable=False),
    sa.Column('meta', sa.JSON(), nullable=False),
    sa.Column('org_id', sa.String(length=40), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('forwarded_at', sa.DateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_audit_records_action'), 'audit_records', ['action'], unique=False)
    op.create_table('benchmark_reports',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('org_id', sa.String(length=40), nullable=False),
    sa.Column('buyer_user_id', sa.String(length=40), nullable=False),
    sa.Column('employer_account_id', sa.String(length=40), nullable=True),
    sa.Column('buyer_name', sa.String(length=200), nullable=False),
    sa.Column('spec', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('data_version', sa.String(length=40), nullable=False),
    sa.Column('status', sa.String(length=18), nullable=False),
    sa.Column('file_key', sa.String(length=80), nullable=True),
    sa.Column('content', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('amount_irr', sa.BigInteger(), nullable=False),
    sa.Column('invoice_ref', sa.String(length=80), nullable=True),
    sa.Column('paid_via', sa.String(length=14), nullable=True),
    sa.Column('ready_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('online_expires_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('error_code', sa.String(length=40), nullable=True),
    sa.Column('parent_report_id', sa.String(length=40), nullable=True),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_benchmark_reports_invoice_ref'), 'benchmark_reports', ['invoice_ref'], unique=False)
    op.create_index(op.f('ix_benchmark_reports_org_id'), 'benchmark_reports', ['org_id'], unique=False)
    op.create_index(op.f('ix_benchmark_reports_tenant_id'), 'benchmark_reports', ['tenant_id'], unique=False)
    op.create_table('claim_requests',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('company_id', sa.String(length=40), nullable=False),
    sa.Column('org_id', sa.String(length=40), nullable=False),
    sa.Column('requested_by', sa.String(length=40), nullable=False),
    sa.Column('method', sa.String(length=14), nullable=False),
    sa.Column('email_domain', sa.String(length=160), nullable=True),
    sa.Column('otp_id', sa.String(length=60), nullable=True),
    sa.Column('evidence_refs', sa.ARRAY(sa.String()), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('needs', sa.String(length=40), nullable=True),
    sa.Column('decided_by', sa.String(length=60), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_claim_requests_company_id'), 'claim_requests', ['company_id'], unique=False)
    op.create_index(op.f('ix_claim_requests_org_id'), 'claim_requests', ['org_id'], unique=False)
    op.create_index(op.f('ix_claim_requests_tenant_id'), 'claim_requests', ['tenant_id'], unique=False)
    op.create_index('uq_claim_approved', 'claim_requests', ['company_id'], unique=True, postgresql_where="status = 'approved'")
    op.create_table('companies',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('slug', sa.String(length=120), nullable=False),
    sa.Column('name_fa', sa.String(length=200), nullable=False),
    sa.Column('name_en', sa.String(length=200), nullable=True),
    sa.Column('aliases', sa.ARRAY(sa.String()), nullable=False),
    sa.Column('website_domain', sa.String(length=160), nullable=True),
    sa.Column('extra_domains', sa.ARRAY(sa.String()), nullable=False),
    sa.Column('industry', sa.String(length=40), nullable=True),
    sa.Column('size_band', sa.String(length=12), nullable=True),
    sa.Column('cities', sa.ARRAY(sa.String()), nullable=False),
    sa.Column('logo_url', sa.Text(), nullable=True),
    sa.Column('core_company_id', sa.String(length=60), nullable=True),
    sa.Column('claim_status', sa.String(length=12), nullable=False),
    sa.Column('managed_by_org_id', sa.String(length=40), nullable=True),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('merged_into', sa.String(length=40), nullable=True),
    sa.Column('rating_cache', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('search_text', sa.Text(), nullable=False),
    sa.Column('core_synced_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('core_event_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('version', sa.Integer(), server_default='1', nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('slug')
    )
    op.create_index(op.f('ix_companies_core_company_id'), 'companies', ['core_company_id'], unique=False)
    op.create_index(op.f('ix_companies_industry'), 'companies', ['industry'], unique=False)
    op.create_index(op.f('ix_companies_managed_by_org_id'), 'companies', ['managed_by_org_id'], unique=False)
    op.create_index('ix_companies_search', 'companies', ['search_text'], unique=False, postgresql_using='gin', postgresql_ops={'search_text': 'gin_trgm_ops'})
    op.create_index(op.f('ix_companies_tenant_id'), 'companies', ['tenant_id'], unique=False)
    op.create_index(op.f('ix_companies_website_domain'), 'companies', ['website_domain'], unique=False)
    op.create_table('company_daily_stats',
    sa.Column('company_id', sa.String(length=40), nullable=False),
    sa.Column('day', sa.DateTime(timezone=True), nullable=False),
    sa.Column('views', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.PrimaryKeyConstraint('company_id', 'day')
    )
    op.create_index(op.f('ix_company_daily_stats_tenant_id'), 'company_daily_stats', ['tenant_id'], unique=False)
    op.create_table('company_suggestions',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('name_fa', sa.String(length=200), nullable=False),
    sa.Column('name_en', sa.String(length=200), nullable=True),
    sa.Column('city', sa.String(length=80), nullable=True),
    sa.Column('website', sa.String(length=300), nullable=True),
    sa.Column('suggested_by_hash', sa.String(length=40), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('company_id', sa.String(length=40), nullable=True),
    sa.Column('decided_by', sa.String(length=60), nullable=True),
    sa.Column('pending_review_ids', sa.ARRAY(sa.String()), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('company_summaries',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('company_id', sa.String(length=40), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('review_count', sa.Integer(), nullable=False),
    sa.Column('pros', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('cons', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('method', sa.String(length=10), nullable=False),
    sa.Column('prompt_version', sa.String(length=60), nullable=True),
    sa.Column('generated_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('error_reports', sa.Integer(), nullable=False),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_company_summaries_company_id'), 'company_summaries', ['company_id'], unique=False)
    op.create_index(op.f('ix_company_summaries_tenant_id'), 'company_summaries', ['tenant_id'], unique=False)
    op.create_table('content_reports',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('target_type', sa.String(length=10), nullable=False),
    sa.Column('target_id', sa.String(length=40), nullable=False),
    sa.Column('reporter_hash', sa.String(length=40), nullable=True),
    sa.Column('reporter_kind', sa.String(length=10), nullable=False),
    sa.Column('reporter_org_id', sa.String(length=40), nullable=True),
    sa.Column('company_id', sa.String(length=40), nullable=True),
    sa.Column('reason', sa.String(length=24), nullable=False),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('case_id', sa.String(length=40), nullable=True),
    sa.Column('outcome', sa.String(length=40), nullable=True),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_content_reports_reporter_hash'), 'content_reports', ['reporter_hash'], unique=False)
    op.create_index(op.f('ix_content_reports_target_id'), 'content_reports', ['target_id'], unique=False)
    op.create_index(op.f('ix_content_reports_tenant_id'), 'content_reports', ['tenant_id'], unique=False)
    op.create_index('uq_report_once', 'content_reports', ['target_type', 'target_id', 'reporter_hash'], unique=True)
    op.create_table('contributor_links',
    sa.Column('contributor_hash', sa.String(length=40), nullable=False),
    sa.Column('purpose', sa.String(length=12), nullable=False),
    sa.Column('user_id_enc', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.PrimaryKeyConstraint('contributor_hash')
    )
    op.create_index(op.f('ix_contributor_links_tenant_id'), 'contributor_links', ['tenant_id'], unique=False)
    op.create_table('dsr_log',
    sa.Column('dsr_id', sa.String(length=60), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('summary', sa.JSON(), nullable=False),
    sa.Column('completed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('dsr_id')
    )
    op.create_table('employer_accounts',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('company_id', sa.String(length=40), nullable=False),
    sa.Column('org_id', sa.String(length=40), nullable=False),
    sa.Column('user_id', sa.String(length=40), nullable=False),
    sa.Column('role', sa.String(length=8), nullable=False),
    sa.Column('verification_method', sa.String(length=14), nullable=False),
    sa.Column('verified_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('plan', sa.String(length=40), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_employer_accounts_company_id'), 'employer_accounts', ['company_id'], unique=False)
    op.create_index(op.f('ix_employer_accounts_org_id'), 'employer_accounts', ['org_id'], unique=False)
    op.create_index(op.f('ix_employer_accounts_tenant_id'), 'employer_accounts', ['tenant_id'], unique=False)
    op.create_index(op.f('ix_employer_accounts_user_id'), 'employer_accounts', ['user_id'], unique=False)
    op.create_index('uq_employer_member', 'employer_accounts', ['company_id', 'org_id', 'user_id'], unique=True)
    op.create_table('employer_responses',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('target_type', sa.String(length=10), nullable=False),
    sa.Column('target_id', sa.String(length=40), nullable=False),
    sa.Column('company_id', sa.String(length=40), nullable=False),
    sa.Column('org_id', sa.String(length=40), nullable=False),
    sa.Column('employer_account_id', sa.String(length=40), nullable=False),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('signature', sa.String(length=120), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('responded_to_version', sa.Integer(), nullable=False),
    sa.Column('edited', sa.Boolean(), nullable=False),
    sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('review_removed', sa.Boolean(), nullable=False),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('version', sa.Integer(), server_default='1', nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_employer_responses_company_id'), 'employer_responses', ['company_id'], unique=False)
    op.create_index(op.f('ix_employer_responses_org_id'), 'employer_responses', ['org_id'], unique=False)
    op.create_index(op.f('ix_employer_responses_target_id'), 'employer_responses', ['target_id'], unique=False)
    op.create_index(op.f('ix_employer_responses_tenant_id'), 'employer_responses', ['tenant_id'], unique=False)
    op.create_index('uq_response_target', 'employer_responses', ['target_type', 'target_id'], unique=True, postgresql_where="status <> 'deleted'")
    op.create_table('fx_rates',
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('pair', sa.String(length=8), nullable=False),
    sa.Column('kind', sa.String(length=12), nullable=False),
    sa.Column('rate', sa.Numeric(precision=18, scale=4), nullable=False),
    sa.Column('source', sa.String(length=120), nullable=False),
    sa.Column('retrieved_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('day', 'pair', 'kind')
    )
    op.create_table('interview_experiences',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('role_id', sa.String(length=40), nullable=True),
    sa.Column('stages', sa.ARRAY(sa.String()), nullable=False),
    sa.Column('duration_band', sa.String(length=12), nullable=False),
    sa.Column('difficulty', sa.SmallInteger(), nullable=False),
    sa.Column('outcome', sa.String(length=12), nullable=False),
    sa.Column('questions', sa.ARRAY(sa.Text()), nullable=False),
    sa.Column('salary_discussed_at_stage', sa.String(length=20), nullable=True),
    sa.Column('experience_rating', sa.SmallInteger(), nullable=True),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('company_id', sa.String(length=40), nullable=False),
    sa.Column('contributor_hash', sa.String(length=40), nullable=False),
    sa.Column('verification', sa.String(length=12), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('status_reason', sa.String(length=80), nullable=True),
    sa.Column('publish_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('published_year', sa.Integer(), nullable=True),
    sa.Column('published_season', sa.SmallInteger(), nullable=True),
    sa.Column('edited_season', sa.String(length=20), nullable=True),
    sa.Column('solicited', sa.Boolean(), nullable=False),
    sa.Column('helpful_count', sa.Integer(), nullable=False),
    sa.Column('policy_version', sa.String(length=20), nullable=True),
    sa.Column('search_text', sa.Text(), nullable=False),
    sa.Column('pending_revision', sa.Boolean(), nullable=False),
    sa.Column('net_hash', sa.String(length=40), nullable=True),
    sa.Column('device_hash', sa.String(length=40), nullable=True),
    sa.Column('signals_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('version', sa.Integer(), server_default='1', nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_interview_experiences_company_id'), 'interview_experiences', ['company_id'], unique=False)
    op.create_index(op.f('ix_interview_experiences_contributor_hash'), 'interview_experiences', ['contributor_hash'], unique=False)
    op.create_index(op.f('ix_interview_experiences_tenant_id'), 'interview_experiences', ['tenant_id'], unique=False)
    op.create_index('ix_interviews_company_status', 'interview_experiences', ['company_id', 'status', 'publish_at'], unique=False)
    op.create_table('moderation_cases',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('target_type', sa.String(length=12), nullable=False),
    sa.Column('target_id', sa.String(length=40), nullable=False),
    sa.Column('queue', sa.String(length=10), nullable=False),
    sa.Column('signals', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('risk_level', sa.String(length=8), nullable=False),
    sa.Column('risk_rank', sa.SmallInteger(), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('decision', sa.String(length=16), nullable=True),
    sa.Column('reason_code', sa.String(length=40), nullable=True),
    sa.Column('policy_version', sa.String(length=20), nullable=True),
    sa.Column('decided_by', sa.String(length=60), nullable=True),
    sa.Column('second_decider', sa.String(length=60), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('claimed_by', sa.String(length=60), nullable=True),
    sa.Column('claimed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('appeal_of', sa.String(length=40), nullable=True),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('masked_spans', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_cases_queue', 'moderation_cases', ['status', 'risk_rank', 'created_at'], unique=False)
    op.create_index(op.f('ix_moderation_cases_target_id'), 'moderation_cases', ['target_id'], unique=False)
    op.create_index(op.f('ix_moderation_cases_tenant_id'), 'moderation_cases', ['tenant_id'], unique=False)
    op.create_table('moderation_jobs',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('target_type', sa.String(length=12), nullable=False),
    sa.Column('target_id', sa.String(length=40), nullable=False),
    sa.Column('kind', sa.String(length=10), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('priority', sa.SmallInteger(), nullable=False),
    sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True),
    sa.Column('attempt', sa.Integer(), nullable=False),
    sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_moderation_jobs_target_id'), 'moderation_jobs', ['target_id'], unique=False)
    op.create_index(op.f('ix_moderation_jobs_tenant_id'), 'moderation_jobs', ['tenant_id'], unique=False)
    op.create_index('ix_modjobs_queued', 'moderation_jobs', ['priority', 'created_at'], unique=False, postgresql_where="status = 'queued'")
    op.create_table('ops_approvals',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('action', sa.String(length=40), nullable=False),
    sa.Column('subject', sa.String(length=160), nullable=False),
    sa.Column('requested_by', sa.String(length=60), nullable=False),
    sa.Column('reason', sa.String(length=500), nullable=False),
    sa.Column('approved_by', sa.String(length=60), nullable=True),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_ops_approvals_action'), 'ops_approvals', ['action'], unique=False)
    op.create_index(op.f('ix_ops_approvals_subject'), 'ops_approvals', ['subject'], unique=False)
    op.create_table('org_settings',
    sa.Column('org_id', sa.String(length=40), nullable=False),
    sa.Column('notify_new_review', sa.String(length=8), nullable=False),
    sa.Column('weekly_digest', sa.Boolean(), nullable=False),
    sa.Column('response_signature', sa.String(length=120), nullable=True),
    sa.Column('report_defaults', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('plan', sa.String(length=40), nullable=False),
    sa.Column('entitlements', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('entitlements_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('org_id')
    )
    op.create_index(op.f('ix_org_settings_tenant_id'), 'org_settings', ['tenant_id'], unique=False)
    op.create_table('outbox_events',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('topic', sa.String(length=80), nullable=False),
    sa.Column('key', sa.String(length=160), nullable=False),
    sa.Column('payload', sa.LargeBinary(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_outbox_events_published_at'), 'outbox_events', ['published_at'], unique=False)
    op.create_index(op.f('ix_outbox_events_topic'), 'outbox_events', ['topic'], unique=False)
    op.create_table('payroll_rulesets',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('year', sa.Integer(), nullable=False),
    sa.Column('version', sa.String(length=20), nullable=False),
    sa.Column('pack_version', sa.String(length=20), nullable=True),
    sa.Column('effective_from', sa.Date(), nullable=False),
    sa.Column('body', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('source_ref', sa.String(length=300), nullable=False),
    sa.Column('reviewed', sa.Boolean(), nullable=False),
    sa.Column('is_seed', sa.Boolean(), nullable=False),
    sa.Column('synced_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_payroll_rulesets_year'), 'payroll_rulesets', ['year'], unique=False)
    op.create_table('price_index',
    sa.Column('month', sa.String(length=7), nullable=False),
    sa.Column('value', sa.Numeric(precision=14, scale=4), nullable=False),
    sa.Column('source', sa.String(length=200), nullable=False),
    sa.Column('entered_by', sa.String(length=60), nullable=False),
    sa.Column('approved_by', sa.String(length=60), nullable=True),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('month')
    )
    op.create_table('processed_events',
    sa.Column('id', sa.String(length=80), nullable=False),
    sa.Column('consumer', sa.String(length=40), nullable=False),
    sa.Column('processed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', 'consumer')
    )
    op.create_table('rate_counters',
    sa.Column('key', sa.String(length=160), nullable=False),
    sa.Column('window_start', sa.DateTime(timezone=True), nullable=False),
    sa.Column('count', sa.Integer(), nullable=False),
    sa.Column('data', sa.JSON(), nullable=False),
    sa.PrimaryKeyConstraint('key', 'window_start')
    )
    op.create_table('report_jobs',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('report_id', sa.String(length=40), nullable=False),
    sa.Column('data_version', sa.String(length=40), nullable=False),
    sa.Column('attempt', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('error_code', sa.String(length=40), nullable=True),
    sa.Column('run_after', sa.DateTime(timezone=True), nullable=True),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_report_jobs_queued', 'report_jobs', ['run_after'], unique=False, postgresql_where="status = 'queued'")
    op.create_index(op.f('ix_report_jobs_report_id'), 'report_jobs', ['report_id'], unique=False)
    op.create_index(op.f('ix_report_jobs_tenant_id'), 'report_jobs', ['tenant_id'], unique=False)
    op.create_index('uq_report_job', 'report_jobs', ['report_id', 'data_version'], unique=True)
    op.create_table('review_revisions',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('target_type', sa.String(length=10), nullable=False),
    sa.Column('target_id', sa.String(length=40), nullable=False),
    sa.Column('body', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_review_revisions_target_id'), 'review_revisions', ['target_id'], unique=False)
    op.create_index(op.f('ix_review_revisions_tenant_id'), 'review_revisions', ['tenant_id'], unique=False)
    op.create_table('review_votes',
    sa.Column('target_type', sa.String(length=10), nullable=False),
    sa.Column('target_id', sa.String(length=40), nullable=False),
    sa.Column('voter_hash', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.PrimaryKeyConstraint('target_type', 'target_id', 'voter_hash')
    )
    op.create_index(op.f('ix_review_votes_tenant_id'), 'review_votes', ['tenant_id'], unique=False)
    op.create_table('reviews',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('employment_status', sa.String(length=10), nullable=False),
    sa.Column('role_family', sa.String(length=40), nullable=True),
    sa.Column('tenure_band', sa.String(length=10), nullable=True),
    sa.Column('ratings', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('pros', sa.Text(), nullable=False),
    sa.Column('cons', sa.Text(), nullable=False),
    sa.Column('advice', sa.Text(), nullable=True),
    sa.Column('company_id', sa.String(length=40), nullable=False),
    sa.Column('contributor_hash', sa.String(length=40), nullable=False),
    sa.Column('verification', sa.String(length=12), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('status_reason', sa.String(length=80), nullable=True),
    sa.Column('publish_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('published_year', sa.Integer(), nullable=True),
    sa.Column('published_season', sa.SmallInteger(), nullable=True),
    sa.Column('edited_season', sa.String(length=20), nullable=True),
    sa.Column('solicited', sa.Boolean(), nullable=False),
    sa.Column('helpful_count', sa.Integer(), nullable=False),
    sa.Column('policy_version', sa.String(length=20), nullable=True),
    sa.Column('search_text', sa.Text(), nullable=False),
    sa.Column('pending_revision', sa.Boolean(), nullable=False),
    sa.Column('net_hash', sa.String(length=40), nullable=True),
    sa.Column('device_hash', sa.String(length=40), nullable=True),
    sa.Column('signals_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('version', sa.Integer(), server_default='1', nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_reviews_company_id'), 'reviews', ['company_id'], unique=False)
    op.create_index('ix_reviews_company_status', 'reviews', ['company_id', 'status', 'publish_at'], unique=False)
    op.create_index(op.f('ix_reviews_contributor_hash'), 'reviews', ['contributor_hash'], unique=False)
    op.create_index('ix_reviews_due', 'reviews', ['publish_at'], unique=False, postgresql_where="status = 'scheduled'")
    op.create_index(op.f('ix_reviews_tenant_id'), 'reviews', ['tenant_id'], unique=False)
    op.create_table('role_refs',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('slug', sa.String(length=80), nullable=False),
    sa.Column('title_fa', sa.String(length=160), nullable=False),
    sa.Column('title_en', sa.String(length=160), nullable=False),
    sa.Column('family', sa.String(length=40), nullable=False),
    sa.Column('isco_code', sa.String(length=8), nullable=True),
    sa.Column('aliases', sa.ARRAY(sa.String()), nullable=False),
    sa.Column('search_keys', sa.ARRAY(sa.String()), nullable=False),
    sa.Column('taxonomy_version', sa.String(length=20), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('slug')
    )
    op.create_index(op.f('ix_role_refs_family'), 'role_refs', ['family'], unique=False)
    op.create_table('role_suggestions',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('suggested_by_hash', sa.String(length=40), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('salary_submissions',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('contributor_hash', sa.String(length=40), nullable=False),
    sa.Column('role_id', sa.String(length=40), nullable=False),
    sa.Column('company_id', sa.String(length=40), nullable=True),
    sa.Column('location', sa.String(length=60), nullable=False),
    sa.Column('experience_band', sa.String(length=8), nullable=False),
    sa.Column('employment_type', sa.String(length=12), nullable=False),
    sa.Column('entered_pay_period', sa.String(length=10), nullable=False),
    sa.Column('entered_unit', sa.String(length=8), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('base_net', sa.BigInteger(), nullable=True),
    sa.Column('base_gross', sa.BigInteger(), nullable=True),
    sa.Column('bonus_annual', sa.BigInteger(), nullable=True),
    sa.Column('benefits', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('pay_delay', sa.String(length=10), nullable=True),
    sa.Column('period', sa.String(length=7), nullable=False),
    sa.Column('verification', sa.String(length=12), nullable=False),
    sa.Column('email_domain', sa.String(length=160), nullable=True),
    sa.Column('status', sa.String(length=14), nullable=False),
    sa.Column('status_reason', sa.String(length=80), nullable=True),
    sa.Column('rules_version', sa.String(length=20), nullable=True),
    sa.Column('submitted_on', sa.Date(), nullable=False),
    sa.Column('withdrawn_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('net_hash', sa.String(length=40), nullable=True),
    sa.Column('device_hash', sa.String(length=40), nullable=True),
    sa.Column('signals_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('version', sa.Integer(), server_default='1', nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_salary_hash_company', 'salary_submissions', ['contributor_hash', 'company_id'], unique=False)
    op.create_index('ix_salary_status', 'salary_submissions', ['status', 'created_at'], unique=False)
    op.create_index(op.f('ix_salary_submissions_company_id'), 'salary_submissions', ['company_id'], unique=False)
    op.create_index(op.f('ix_salary_submissions_contributor_hash'), 'salary_submissions', ['contributor_hash'], unique=False)
    op.create_index(op.f('ix_salary_submissions_role_id'), 'salary_submissions', ['role_id'], unique=False)
    op.create_index(op.f('ix_salary_submissions_tenant_id'), 'salary_submissions', ['tenant_id'], unique=False)
    op.create_table('submission_verifications',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('submission_id', sa.String(length=40), nullable=False),
    sa.Column('contributor_hash', sa.String(length=40), nullable=False),
    sa.Column('method', sa.String(length=10), nullable=False),
    sa.Column('email_domain', sa.String(length=160), nullable=True),
    sa.Column('otp_id', sa.String(length=60), nullable=True),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('result', sa.String(length=10), nullable=False),
    sa.Column('mismatch_fields', sa.ARRAY(sa.String()), nullable=False),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_submission_verifications_contributor_hash'), 'submission_verifications', ['contributor_hash'], unique=False)
    op.create_index(op.f('ix_submission_verifications_submission_id'), 'submission_verifications', ['submission_id'], unique=False)
    op.create_index(op.f('ix_submission_verifications_tenant_id'), 'submission_verifications', ['tenant_id'], unique=False)
    op.create_table('takedown_requests',
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('target_type', sa.String(length=10), nullable=False),
    sa.Column('target_id', sa.String(length=40), nullable=False),
    sa.Column('requester_type', sa.String(length=10), nullable=False),
    sa.Column('requester_name_enc', sa.Text(), nullable=True),
    sa.Column('requester_contact_enc', sa.Text(), nullable=True),
    sa.Column('requester_org_id', sa.String(length=40), nullable=True),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('legal_basis', sa.Text(), nullable=False),
    sa.Column('evidence_refs', sa.ARRAY(sa.String()), nullable=False),
    sa.Column('state', sa.String(length=16), nullable=False),
    sa.Column('interim_action', sa.String(length=16), nullable=True),
    sa.Column('decision', sa.String(length=14), nullable=False),
    sa.Column('reason_code', sa.String(length=40), nullable=True),
    sa.Column('decision_text', sa.Text(), nullable=True),
    sa.Column('first_moderator', sa.String(length=60), nullable=True),
    sa.Column('decided_by', sa.String(length=60), nullable=True),
    sa.Column('acknowledged_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('author_notified_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('author_deadline', sa.DateTime(timezone=True), nullable=True),
    sa.Column('author_response', sa.Text(), nullable=True),
    sa.Column('sla_ack_due_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('sla_due_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('appeal_deadline', sa.DateTime(timezone=True), nullable=True),
    sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('history', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_takedown_requests_target_id'), 'takedown_requests', ['target_id'], unique=False)
    op.create_index(op.f('ix_takedown_requests_tenant_id'), 'takedown_requests', ['tenant_id'], unique=False)
    op.create_table('unlock_grants',
    sa.Column('contributor_hash', sa.String(length=40), nullable=False),
    sa.Column('unlock_until', sa.DateTime(timezone=True), nullable=False),
    sa.Column('source', sa.String(length=12), nullable=False),
    sa.Column('first_job_year', sa.Integer(), nullable=True),
    sa.Column('basis', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('reminder_sent_for', sa.DateTime(timezone=True), nullable=True),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('contributor_hash')
    )
    op.create_index(op.f('ix_unlock_grants_tenant_id'), 'unlock_grants', ['tenant_id'], unique=False)
    op.create_table('user_settings',
    sa.Column('user_id', sa.String(length=40), nullable=False),
    sa.Column('language', sa.String(length=2), nullable=False),
    sa.Column('display_basis', sa.String(length=8), nullable=False),
    sa.Column('display_pay', sa.String(length=6), nullable=False),
    sa.Column('display_unit', sa.String(length=6), nullable=False),
    sa.Column('low_data_mode', sa.String(length=6), nullable=False),
    sa.Column('notify', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('user_id')
    )
    op.create_index(op.f('ix_user_settings_tenant_id'), 'user_settings', ['tenant_id'], unique=False)
    op.create_table('company_redirects',
    sa.Column('old_slug', sa.String(length=120), nullable=False),
    sa.Column('company_id', sa.String(length=40), nullable=False),
    sa.Column('reason', sa.String(length=10), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['companies.id'], ),
    sa.PrimaryKeyConstraint('old_slug')
    )

    for table in PUBLIC_TABLES:
        enable_rls(table)
    for table in INDIVIDUAL_TABLES:
        enable_rls(table, individual=True)
    enable_rls("employer_responses", individual=True, public_read="status = 'published'")
    enable_link_only("contributor_links")
    for table in ("company_suggestions", "role_suggestions"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY allow_all ON {table} USING (true) WITH CHECK (true)")
        op.execute(
            f"CREATE POLICY no_stats ON {table} AS RESTRICTIVE "
            "USING (coalesce(current_setting('app.scope', true), '') <> 'stats')"
        )


def downgrade() -> None:
    for table in (*PUBLIC_TABLES, *INDIVIDUAL_TABLES, 'employer_responses', 'contributor_links'):
        disable_rls(table)
    op.drop_table('company_redirects')
    op.drop_index(op.f('ix_user_settings_tenant_id'), table_name='user_settings')
    op.drop_table('user_settings')
    op.drop_index(op.f('ix_unlock_grants_tenant_id'), table_name='unlock_grants')
    op.drop_table('unlock_grants')
    op.drop_index(op.f('ix_takedown_requests_tenant_id'), table_name='takedown_requests')
    op.drop_index(op.f('ix_takedown_requests_target_id'), table_name='takedown_requests')
    op.drop_table('takedown_requests')
    op.drop_index(op.f('ix_submission_verifications_tenant_id'), table_name='submission_verifications')
    op.drop_index(op.f('ix_submission_verifications_submission_id'), table_name='submission_verifications')
    op.drop_index(op.f('ix_submission_verifications_contributor_hash'), table_name='submission_verifications')
    op.drop_table('submission_verifications')
    op.drop_index(op.f('ix_salary_submissions_tenant_id'), table_name='salary_submissions')
    op.drop_index(op.f('ix_salary_submissions_role_id'), table_name='salary_submissions')
    op.drop_index(op.f('ix_salary_submissions_contributor_hash'), table_name='salary_submissions')
    op.drop_index(op.f('ix_salary_submissions_company_id'), table_name='salary_submissions')
    op.drop_index('ix_salary_status', table_name='salary_submissions')
    op.drop_index('ix_salary_hash_company', table_name='salary_submissions')
    op.drop_table('salary_submissions')
    op.drop_table('role_suggestions')
    op.drop_index(op.f('ix_role_refs_family'), table_name='role_refs')
    op.drop_table('role_refs')
    op.drop_index(op.f('ix_reviews_tenant_id'), table_name='reviews')
    op.drop_index('ix_reviews_due', table_name='reviews', postgresql_where="status = 'scheduled'")
    op.drop_index(op.f('ix_reviews_contributor_hash'), table_name='reviews')
    op.drop_index('ix_reviews_company_status', table_name='reviews')
    op.drop_index(op.f('ix_reviews_company_id'), table_name='reviews')
    op.drop_table('reviews')
    op.drop_index(op.f('ix_review_votes_tenant_id'), table_name='review_votes')
    op.drop_table('review_votes')
    op.drop_index(op.f('ix_review_revisions_tenant_id'), table_name='review_revisions')
    op.drop_index(op.f('ix_review_revisions_target_id'), table_name='review_revisions')
    op.drop_table('review_revisions')
    op.drop_index('uq_report_job', table_name='report_jobs')
    op.drop_index(op.f('ix_report_jobs_tenant_id'), table_name='report_jobs')
    op.drop_index(op.f('ix_report_jobs_report_id'), table_name='report_jobs')
    op.drop_index('ix_report_jobs_queued', table_name='report_jobs', postgresql_where="status = 'queued'")
    op.drop_table('report_jobs')
    op.drop_table('rate_counters')
    op.drop_table('processed_events')
    op.drop_table('price_index')
    op.drop_index(op.f('ix_payroll_rulesets_year'), table_name='payroll_rulesets')
    op.drop_table('payroll_rulesets')
    op.drop_index(op.f('ix_outbox_events_topic'), table_name='outbox_events')
    op.drop_index(op.f('ix_outbox_events_published_at'), table_name='outbox_events')
    op.drop_table('outbox_events')
    op.drop_index(op.f('ix_org_settings_tenant_id'), table_name='org_settings')
    op.drop_table('org_settings')
    op.drop_index(op.f('ix_ops_approvals_subject'), table_name='ops_approvals')
    op.drop_index(op.f('ix_ops_approvals_action'), table_name='ops_approvals')
    op.drop_table('ops_approvals')
    op.drop_index('ix_modjobs_queued', table_name='moderation_jobs', postgresql_where="status = 'queued'")
    op.drop_index(op.f('ix_moderation_jobs_tenant_id'), table_name='moderation_jobs')
    op.drop_index(op.f('ix_moderation_jobs_target_id'), table_name='moderation_jobs')
    op.drop_table('moderation_jobs')
    op.drop_index(op.f('ix_moderation_cases_tenant_id'), table_name='moderation_cases')
    op.drop_index(op.f('ix_moderation_cases_target_id'), table_name='moderation_cases')
    op.drop_index('ix_cases_queue', table_name='moderation_cases')
    op.drop_table('moderation_cases')
    op.drop_index('ix_interviews_company_status', table_name='interview_experiences')
    op.drop_index(op.f('ix_interview_experiences_tenant_id'), table_name='interview_experiences')
    op.drop_index(op.f('ix_interview_experiences_contributor_hash'), table_name='interview_experiences')
    op.drop_index(op.f('ix_interview_experiences_company_id'), table_name='interview_experiences')
    op.drop_table('interview_experiences')
    op.drop_table('fx_rates')
    op.drop_index('uq_response_target', table_name='employer_responses', postgresql_where="status <> 'deleted'")
    op.drop_index(op.f('ix_employer_responses_tenant_id'), table_name='employer_responses')
    op.drop_index(op.f('ix_employer_responses_target_id'), table_name='employer_responses')
    op.drop_index(op.f('ix_employer_responses_org_id'), table_name='employer_responses')
    op.drop_index(op.f('ix_employer_responses_company_id'), table_name='employer_responses')
    op.drop_table('employer_responses')
    op.drop_index('uq_employer_member', table_name='employer_accounts')
    op.drop_index(op.f('ix_employer_accounts_user_id'), table_name='employer_accounts')
    op.drop_index(op.f('ix_employer_accounts_tenant_id'), table_name='employer_accounts')
    op.drop_index(op.f('ix_employer_accounts_org_id'), table_name='employer_accounts')
    op.drop_index(op.f('ix_employer_accounts_company_id'), table_name='employer_accounts')
    op.drop_table('employer_accounts')
    op.drop_table('dsr_log')
    op.drop_index(op.f('ix_contributor_links_tenant_id'), table_name='contributor_links')
    op.drop_table('contributor_links')
    op.drop_index('uq_report_once', table_name='content_reports')
    op.drop_index(op.f('ix_content_reports_tenant_id'), table_name='content_reports')
    op.drop_index(op.f('ix_content_reports_target_id'), table_name='content_reports')
    op.drop_index(op.f('ix_content_reports_reporter_hash'), table_name='content_reports')
    op.drop_table('content_reports')
    op.drop_index(op.f('ix_company_summaries_tenant_id'), table_name='company_summaries')
    op.drop_index(op.f('ix_company_summaries_company_id'), table_name='company_summaries')
    op.drop_table('company_summaries')
    op.drop_table('company_suggestions')
    op.drop_index(op.f('ix_company_daily_stats_tenant_id'), table_name='company_daily_stats')
    op.drop_table('company_daily_stats')
    op.drop_index(op.f('ix_companies_website_domain'), table_name='companies')
    op.drop_index(op.f('ix_companies_tenant_id'), table_name='companies')
    op.drop_index('ix_companies_search', table_name='companies', postgresql_using='gin', postgresql_ops={'search_text': 'gin_trgm_ops'})
    op.drop_index(op.f('ix_companies_managed_by_org_id'), table_name='companies')
    op.drop_index(op.f('ix_companies_industry'), table_name='companies')
    op.drop_index(op.f('ix_companies_core_company_id'), table_name='companies')
    op.drop_table('companies')
    op.drop_index('uq_claim_approved', table_name='claim_requests', postgresql_where="status = 'approved'")
    op.drop_index(op.f('ix_claim_requests_tenant_id'), table_name='claim_requests')
    op.drop_index(op.f('ix_claim_requests_org_id'), table_name='claim_requests')
    op.drop_index(op.f('ix_claim_requests_company_id'), table_name='claim_requests')
    op.drop_table('claim_requests')
    op.drop_index(op.f('ix_benchmark_reports_tenant_id'), table_name='benchmark_reports')
    op.drop_index(op.f('ix_benchmark_reports_org_id'), table_name='benchmark_reports')
    op.drop_index(op.f('ix_benchmark_reports_invoice_ref'), table_name='benchmark_reports')
    op.drop_table('benchmark_reports')
    op.drop_index(op.f('ix_audit_records_action'), table_name='audit_records')
    op.drop_table('audit_records')
    op.drop_index(op.f('ix_appeals_tenant_id'), table_name='appeals')
    op.drop_index(op.f('ix_appeals_case_id'), table_name='appeals')
    op.drop_table('appeals')
    op.drop_table('aggregate_versions')
    op.drop_index('uq_cell', table_name='aggregate_cells')
    op.drop_index('ix_cell_lookup', table_name='aggregate_cells')
    op.drop_index(op.f('ix_aggregate_cells_tenant_id'), table_name='aggregate_cells')
    op.drop_index(op.f('ix_aggregate_cells_data_version'), table_name='aggregate_cells')
    op.drop_index(op.f('ix_aggregate_cells_company_id'), table_name='aggregate_cells')
    op.drop_index(op.f('ix_aggregate_cells_cell_key'), table_name='aggregate_cells')
    op.drop_table('aggregate_cells')
    op.drop_index(op.f('ix_advertised_salaries_role_id'), table_name='advertised_salaries')
    op.drop_index(op.f('ix_advertised_salaries_dedupe_key'), table_name='advertised_salaries')
    op.drop_table('advertised_salaries')
