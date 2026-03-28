"""Add agent audit tables

Revision ID: 006_add_agent_tables
Revises: 5fc1cc05d5d0
Create Date: 2024-01-15 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '006_add_agent_tables'
down_revision = '5fc1cc05d5d0'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # create agent_tasks table
    op.create_table(
        'agent_tasks',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('project_id', sa.String(36), sa.ForeignKey('projects.id', ondelete='CASCADE'), nullable=False),
        
        # Basic information about the task
        sa.Column('name', sa.String(255), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('task_type', sa.String(50), default='agent_audit'),
        
        # Task configuration
        sa.Column('audit_scope', sa.JSON(), nullable=True),
        sa.Column('target_vulnerabilities', sa.JSON(), nullable=True),
        sa.Column('verification_level', sa.String(50), default='sandbox'),
        
        # branch information
        sa.Column('branch_name', sa.String(255), nullable=True),
        
        # exclude pattern
        sa.Column('exclude_patterns', sa.JSON(), nullable=True),
        
        # file range
        sa.Column('target_files', sa.JSON(), nullable=True),
        
        # LLM Configuration
        sa.Column('llm_config', sa.JSON(), nullable=True),
        
        # Agent Configuration
        sa.Column('agent_config', sa.JSON(), nullable=True),
        sa.Column('max_iterations', sa.Integer(), default=50),
        sa.Column('token_budget', sa.Integer(), default=100000),
        sa.Column('timeout_seconds', sa.Integer(), default=1800),
        
        # Status
        sa.Column('status', sa.String(20), default='pending'),
        sa.Column('current_phase', sa.String(50), nullable=True),
        sa.Column('current_step', sa.String(255), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        
        # progress statistics
        sa.Column('total_files', sa.Integer(), default=0),
        sa.Column('indexed_files', sa.Integer(), default=0),
        sa.Column('analyzed_files', sa.Integer(), default=0),
        sa.Column('total_chunks', sa.Integer(), default=0),
        
        # Agent statistics
        sa.Column('total_iterations', sa.Integer(), default=0),
        sa.Column('tool_calls_count', sa.Integer(), default=0),
        sa.Column('tokens_used', sa.Integer(), default=0),
        
        # Discover statistics
        sa.Column('findings_count', sa.Integer(), default=0),
        sa.Column('verified_count', sa.Integer(), default=0),
        sa.Column('false_positive_count', sa.Integer(), default=0),
        
        # Severity Statistics
        sa.Column('critical_count', sa.Integer(), default=0),
        sa.Column('high_count', sa.Integer(), default=0),
        sa.Column('medium_count', sa.Integer(), default=0),
        sa.Column('low_count', sa.Integer(), default=0),
        
        # quality score
        sa.Column('quality_score', sa.Float(), default=0.0),
        sa.Column('security_score', sa.Float(), default=0.0),
        
        # audit plan
        sa.Column('audit_plan', sa.JSON(), nullable=True),
        
        # Timestamp
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), onupdate=sa.func.now()),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        
        # Creator
        sa.Column('created_by', sa.String(36), sa.ForeignKey('users.id'), nullable=False),
    )
    
    # create agent_tasks Index
    op.create_index('ix_agent_tasks_project_id', 'agent_tasks', ['project_id'])
    op.create_index('ix_agent_tasks_status', 'agent_tasks', ['status'])
    op.create_index('ix_agent_tasks_created_by', 'agent_tasks', ['created_by'])
    op.create_index('ix_agent_tasks_created_at', 'agent_tasks', ['created_at'])
    
    # create agent_events table
    op.create_table(
        'agent_events',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('task_id', sa.String(36), sa.ForeignKey('agent_tasks.id', ondelete='CASCADE'), nullable=False),
        
        # event information
        sa.Column('event_type', sa.String(50), nullable=False),
        sa.Column('phase', sa.String(50), nullable=True),
        
        # Event content
        sa.Column('message', sa.Text(), nullable=True),
        
        # Tool call related
        sa.Column('tool_name', sa.String(100), nullable=True),
        sa.Column('tool_input', sa.JSON(), nullable=True),
        sa.Column('tool_output', sa.JSON(), nullable=True),
        sa.Column('tool_duration_ms', sa.Integer(), nullable=True),
        
        # Related findings
        sa.Column('finding_id', sa.String(36), nullable=True),
        
        # Token consume
        sa.Column('tokens_used', sa.Integer(), default=0),
        
        # Metadata
        sa.Column('event_metadata', sa.JSON(), nullable=True),
        
        # serial number
        sa.Column('sequence', sa.Integer(), default=0),
        
        # Timestamp
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    
    # create agent_events Index
    op.create_index('ix_agent_events_task_id', 'agent_events', ['task_id'])
    op.create_index('ix_agent_events_event_type', 'agent_events', ['event_type'])
    op.create_index('ix_agent_events_sequence', 'agent_events', ['sequence'])
    op.create_index('ix_agent_events_created_at', 'agent_events', ['created_at'])
    
    # create agent_findings table
    op.create_table(
        'agent_findings',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('task_id', sa.String(36), sa.ForeignKey('agent_tasks.id', ondelete='CASCADE'), nullable=False),
        
        # Vulnerability basic information
        sa.Column('vulnerability_type', sa.String(100), nullable=False),
        sa.Column('severity', sa.String(20), nullable=False),
        sa.Column('title', sa.String(500), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        
        # location information
        sa.Column('file_path', sa.String(500), nullable=True),
        sa.Column('line_start', sa.Integer(), nullable=True),
        sa.Column('line_end', sa.Integer(), nullable=True),
        sa.Column('column_start', sa.Integer(), nullable=True),
        sa.Column('column_end', sa.Integer(), nullable=True),
        sa.Column('function_name', sa.String(255), nullable=True),
        sa.Column('class_name', sa.String(255), nullable=True),
        
        # code snippet
        sa.Column('code_snippet', sa.Text(), nullable=True),
        sa.Column('code_context', sa.Text(), nullable=True),
        
        # data flow information
        sa.Column('source', sa.Text(), nullable=True),
        sa.Column('sink', sa.Text(), nullable=True),
        sa.Column('dataflow_path', sa.JSON(), nullable=True),
        
        # Verification information
        sa.Column('status', sa.String(30), default='new'),
        sa.Column('is_verified', sa.Boolean(), default=False),
        sa.Column('verification_method', sa.Text(), nullable=True),
        sa.Column('verification_result', sa.JSON(), nullable=True),
        sa.Column('verified_at', sa.DateTime(timezone=True), nullable=True),
        
        # PoC
        sa.Column('has_poc', sa.Boolean(), default=False),
        sa.Column('poc_code', sa.Text(), nullable=True),
        sa.Column('poc_description', sa.Text(), nullable=True),
        sa.Column('poc_steps', sa.JSON(), nullable=True),
        
        # Repair suggestions
        sa.Column('suggestion', sa.Text(), nullable=True),
        sa.Column('fix_code', sa.Text(), nullable=True),
        sa.Column('fix_description', sa.Text(), nullable=True),
        sa.Column('references', sa.JSON(), nullable=True),
        
        # AI explain
        sa.Column('ai_explanation', sa.Text(), nullable=True),
        sa.Column('ai_confidence', sa.Float(), nullable=True),
        
        # XAI
        sa.Column('xai_what', sa.Text(), nullable=True),
        sa.Column('xai_why', sa.Text(), nullable=True),
        sa.Column('xai_how', sa.Text(), nullable=True),
        sa.Column('xai_impact', sa.Text(), nullable=True),
        
        # Association rules
        sa.Column('matched_rule_code', sa.String(100), nullable=True),
        sa.Column('matched_pattern', sa.Text(), nullable=True),
        
        # CVSS Rating
        sa.Column('cvss_score', sa.Float(), nullable=True),
        sa.Column('cvss_vector', sa.String(100), nullable=True),
        
        # Metadata
        sa.Column('finding_metadata', sa.JSON(), nullable=True),
        sa.Column('tags', sa.JSON(), nullable=True),
        
        # Deduplication identification
        sa.Column('fingerprint', sa.String(64), nullable=True),
        
        # Timestamp
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), onupdate=sa.func.now()),
    )
    
    # create agent_findings Index
    op.create_index('ix_agent_findings_task_id', 'agent_findings', ['task_id'])
    op.create_index('ix_agent_findings_vulnerability_type', 'agent_findings', ['vulnerability_type'])
    op.create_index('ix_agent_findings_severity', 'agent_findings', ['severity'])
    op.create_index('ix_agent_findings_file_path', 'agent_findings', ['file_path'])
    op.create_index('ix_agent_findings_status', 'agent_findings', ['status'])
    op.create_index('ix_agent_findings_fingerprint', 'agent_findings', ['fingerprint'])


def downgrade() -> None:
    # Drop indexes and tables
    op.drop_index('ix_agent_findings_fingerprint', 'agent_findings')
    op.drop_index('ix_agent_findings_status', 'agent_findings')
    op.drop_index('ix_agent_findings_file_path', 'agent_findings')
    op.drop_index('ix_agent_findings_severity', 'agent_findings')
    op.drop_index('ix_agent_findings_vulnerability_type', 'agent_findings')
    op.drop_index('ix_agent_findings_task_id', 'agent_findings')
    op.drop_table('agent_findings')
    
    op.drop_index('ix_agent_events_created_at', 'agent_events')
    op.drop_index('ix_agent_events_sequence', 'agent_events')
    op.drop_index('ix_agent_events_event_type', 'agent_events')
    op.drop_index('ix_agent_events_task_id', 'agent_events')
    op.drop_table('agent_events')
    
    op.drop_index('ix_agent_tasks_created_at', 'agent_tasks')
    op.drop_index('ix_agent_tasks_created_by', 'agent_tasks')
    op.drop_index('ix_agent_tasks_status', 'agent_tasks')
    op.drop_index('ix_agent_tasks_project_id', 'agent_tasks')
    op.drop_table('agent_tasks')

