import os
from datetime import datetime, timedelta
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import JSON
import uuid


class Base(DeclarativeBase):
    pass


db = SQLAlchemy(model_class=Base)


class Client(db.Model):
    __tablename__ = 'clients'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = db.Column(db.String(255), nullable=False)
    rules = db.Column(JSON, default=list)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)
    
    statements = db.relationship('BankStatement', backref='client', lazy=True, cascade='all, delete-orphan')
    query_links = db.relationship('QueryLink', backref='client', lazy=True, cascade='all, delete-orphan')


class BankStatement(db.Model):
    __tablename__ = 'bank_statements'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    client_id = db.Column(db.String(36), db.ForeignKey('clients.id'), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    upload_date = db.Column(db.DateTime, default=datetime.utcnow)
    raw_data = db.Column(db.Text)
    file_type = db.Column(db.String(50))
    status = db.Column(db.String(50), default='processed')
    bank_name = db.Column(db.String(255))
    
    transactions = db.relationship('Transaction', backref='statement', lazy=True, cascade='all, delete-orphan')


class Transaction(db.Model):
    __tablename__ = 'transactions'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    statement_id = db.Column(db.String(36), db.ForeignKey('bank_statements.id'), nullable=False)
    date = db.Column(db.String(20), nullable=False)
    original_description = db.Column(db.Text, nullable=False)
    clean_description = db.Column(db.Text)
    amount = db.Column(db.Float, nullable=False)
    balance = db.Column(db.Float)
    currency = db.Column(db.String(10), default='USD')
    category_code = db.Column(db.String(10), nullable=False)
    sub_ledger_code = db.Column(db.String(20), nullable=True)
    confidence = db.Column(db.Float, default=0.0)
    source = db.Column(db.String(50), default='AI_PREDICTION')
    reasoning = db.Column(db.Text)
    is_duplicate = db.Column(db.Boolean, default=False)
    quality_issues = db.Column(JSON, default=list)
    math_variance = db.Column(db.Float)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    @property
    def is_suspense(self):
        return self.category_code == '9999' or self.confidence < 80


class QueryLink(db.Model):
    __tablename__ = 'query_links'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    token = db.Column(db.String(64), unique=True, nullable=False, default=lambda: uuid.uuid4().hex)
    client_id = db.Column(db.String(36), db.ForeignKey('clients.id'), nullable=False)
    transaction_ids = db.Column(JSON, default=list)
    generated_questions = db.Column(JSON, default=list)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime, default=lambda: datetime.utcnow() + timedelta(days=7))
    email_sent_to = db.Column(db.String(255))
    status = db.Column(db.String(50), default='pending')
    is_disabled = db.Column(db.Boolean, default=False)
    
    pending_reviews = db.relationship('PendingReview', backref='query_link', lazy=True, cascade='all, delete-orphan')
    
    @property
    def is_expired(self):
        return datetime.utcnow() > self.expires_at or self.is_disabled


class PendingReview(db.Model):
    __tablename__ = 'pending_reviews'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    query_link_id = db.Column(db.String(36), db.ForeignKey('query_links.id'), nullable=False)
    cluster_key = db.Column(db.String(255))
    transaction_ids = db.Column(JSON, default=list)
    client_category = db.Column(db.String(255))
    client_notes = db.Column(db.Text)
    is_personal = db.Column(db.Boolean, default=False)
    ai_suggested_code = db.Column(db.String(10))
    ai_reasoning = db.Column(db.Text)
    status = db.Column(db.String(50), default='pending')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    reviewed_at = db.Column(db.DateTime)
    
    attachments = db.relationship('Attachment', backref='pending_review', lazy=True, cascade='all, delete-orphan')


class Attachment(db.Model):
    __tablename__ = 'attachments'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    pending_review_id = db.Column(db.String(36), db.ForeignKey('pending_reviews.id'), nullable=True)
    transaction_id = db.Column(db.String(36), nullable=False)
    query_link_token = db.Column(db.String(64), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    file_type = db.Column(db.String(100))
    file_size = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class ChartOfAccount(db.Model):
    __tablename__ = 'chart_of_accounts'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    client_id = db.Column(db.String(36), db.ForeignKey('clients.id'), nullable=False)
    code = db.Column(db.String(20), nullable=False)
    name = db.Column(db.String(255), nullable=False)
    parent_code = db.Column(db.String(20), nullable=True)
    account_type = db.Column(db.String(50), default='asset')
    is_subledger = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    client = db.relationship('Client', backref=db.backref('chart_of_accounts', lazy=True, cascade='all, delete-orphan'))
    
    __table_args__ = (
        db.UniqueConstraint('client_id', 'code', name='unique_client_account_code'),
    )
