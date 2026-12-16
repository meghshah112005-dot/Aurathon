import os
import base64
import uuid
from datetime import datetime, timedelta
from werkzeug.utils import secure_filename
from flask import Flask, render_template, request, jsonify, redirect, url_for, flash, send_from_directory
from sqlalchemy.orm.attributes import flag_modified
from models import db, Client, BankStatement, Transaction, QueryLink, PendingReview, Attachment, ChartOfAccount
from services.gemini_service import (
    process_document, apply_rules, suggest_category_from_response, 
    generate_client_questions, CHART_OF_ACCOUNTS, CONFIDENCE_THRESHOLD, get_category_name,
    SUSPENSE_CODE
)
from services.email_service import send_query_link_email
from services.ai_review_service import classify_client_response, clear_client_embeddings_cache

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or "autoledger-secret-key"
# Falls back to a local SQLite file when no PostgreSQL URL is provided (e.g. quick previews).
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL") or "sqlite:///" + os.path.join(os.path.dirname(os.path.abspath(__file__)), "autoledger.db")
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    "pool_recycle": 300,
    "pool_pre_ping": True,
}
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024

UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'pdf', 'doc', 'docx'}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

db.init_app(app)

with app.app_context():
    db.create_all()


@app.context_processor
def inject_globals():
    return {
        'chart_of_accounts': CHART_OF_ACCOUNTS,
        'get_category_name': get_category_name,
        'confidence_threshold': CONFIDENCE_THRESHOLD
    }


def get_account_type_from_code(code):
    """Determine account type based on code prefix"""
    code_int = int(code.split('.')[0]) if '.' in code else int(code)
    if 1000 <= code_int < 2000:
        return 'asset'
    elif 2000 <= code_int < 3000:
        return 'liability'
    elif 3000 <= code_int < 4000:
        return 'equity'
    elif 4000 <= code_int < 5000:
        return 'income'
    elif 5000 <= code_int < 6000:
        return 'cogs'
    elif 6000 <= code_int < 7000:
        return 'expense'
    else:
        return 'other'


def seed_default_chart_of_accounts(client_id):
    """Create default chart of accounts for a new client"""
    for account in CHART_OF_ACCOUNTS:
        existing = ChartOfAccount.query.filter_by(client_id=client_id, code=account['code']).first()
        if not existing:
            coa = ChartOfAccount(
                client_id=client_id,
                code=account['code'],
                name=account['name'],
                parent_code=None,
                account_type=get_account_type_from_code(account['code']),
                is_subledger=False
            )
            db.session.add(coa)
    db.session.commit()


def get_next_subledger_code(client_id, parent_code):
    """Generate the next sequential subledger code for a parent account"""
    existing = ChartOfAccount.query.filter_by(
        client_id=client_id, 
        parent_code=parent_code,
        is_subledger=True
    ).all()
    
    if not existing:
        return f"{parent_code}.001"
    
    max_suffix = 0
    for acc in existing:
        if '.' in acc.code:
            try:
                suffix = int(acc.code.split('.')[-1])
                max_suffix = max(max_suffix, suffix)
            except ValueError:
                pass
    
    return f"{parent_code}.{str(max_suffix + 1).zfill(3)}"


def get_client_chart_of_accounts(client_id):
    """Get all accounts for a client (defaults + custom), sorted by code"""
    accounts = ChartOfAccount.query.filter_by(client_id=client_id).order_by(ChartOfAccount.code).all()
    return [{'code': a.code, 'name': a.name, 'parent_code': a.parent_code, 'is_subledger': a.is_subledger} for a in accounts]


@app.route('/')
def index():
    clients = Client.query.filter_by(is_active=True).order_by(Client.created_at.desc()).all()
    return render_template('index.html', clients=clients, active_tab='dashboard')


@app.route('/client/new', methods=['POST'])
def create_client():
    name = request.form.get('name', '').strip()
    if not name:
        flash('Client name is required', 'error')
        return redirect(url_for('index'))
    
    client = Client(name=name, rules=[])
    db.session.add(client)
    db.session.commit()
    
    seed_default_chart_of_accounts(client.id)
    
    flash(f'Client "{name}" created successfully', 'success')
    return redirect(url_for('client_dashboard', client_id=client.id))


@app.route('/client/<client_id>')
def client_dashboard(client_id):
    client = Client.query.get_or_404(client_id)
    statements = BankStatement.query.filter_by(client_id=client_id).order_by(BankStatement.upload_date.desc()).all()
    
    total_transactions = Transaction.query.join(BankStatement).filter(BankStatement.client_id == client_id).count()
    suspense_count = Transaction.query.join(BankStatement).filter(
        BankStatement.client_id == client_id,
        Transaction.category_code == SUSPENSE_CODE
    ).count()
    
    return render_template('client_dashboard.html', 
                         client=client, 
                         statements=statements,
                         total_transactions=total_transactions,
                         suspense_count=suspense_count,
                         active_tab='dashboard')


@app.route('/client/<client_id>/upload', methods=['POST'])
def upload_statement(client_id):
    client = Client.query.get_or_404(client_id)
    
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    file_content = file.read()
    file_base64 = base64.b64encode(file_content).decode('utf-8')
    mime_type = file.content_type
    password = request.form.get('password')
    
    client_subledgers = ChartOfAccount.query.filter_by(
        client_id=client_id,
        is_subledger=True
    ).all()
    client_accounts = [{'code': s.code, 'name': s.name} for s in client_subledgers]
    
    try:
        result = process_document(file_base64, mime_type, password=password, client_accounts=client_accounts)
        
        if result.get('password_required'):
            return jsonify({'error': 'PDF is password protected', 'password_required': True}), 400
        
        transactions_data = result.get('transactions', [])
        transactions_data = apply_rules(transactions_data, client.rules)
        
        statement = BankStatement(
            client_id=client_id,
            filename=file.filename,
            file_type=mime_type,
            raw_data=file_base64[:1000],
            bank_name=result.get('bankName', '')
        )
        db.session.add(statement)
        db.session.flush()
        
        for txn_data in transactions_data:
            category_code = txn_data.get('categoryCode', SUSPENSE_CODE)
            sub_ledger_code = txn_data.get('subLedgerCode')
            
            if sub_ledger_code and '.' in sub_ledger_code:
                parent_code = sub_ledger_code.split('.')[0]
                category_code = parent_code
            
            txn = Transaction(
                statement_id=statement.id,
                date=txn_data.get('date', ''),
                original_description=txn_data.get('originalDescription', ''),
                clean_description=txn_data.get('cleanDescription', ''),
                amount=txn_data.get('amount', 0),
                balance=txn_data.get('balance'),
                category_code=category_code,
                sub_ledger_code=sub_ledger_code if sub_ledger_code else None,
                confidence=txn_data.get('confidence', 0),
                source=txn_data.get('source', 'AI_PREDICTION')
            )
            db.session.add(txn)
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'statement_id': statement.id,
            'transaction_count': len(transactions_data),
            'redirect': url_for('transactions', client_id=client_id)
        })
        
    except Exception as e:
        db.session.rollback()
        error_msg = str(e).lower()
        if 'password' in error_msg or 'encrypted' in error_msg:
            return jsonify({'error': 'PDF is password protected', 'password_required': True}), 400
        return jsonify({'error': str(e)}), 500


@app.route('/client/<client_id>/transactions')
@app.route('/client/<client_id>/statement/<statement_id>/transactions')
def transactions(client_id, statement_id=None):
    client = Client.query.get_or_404(client_id)
    statements = BankStatement.query.filter_by(client_id=client_id).order_by(BankStatement.upload_date.desc()).all()
    
    selected_statement = None
    if statement_id:
        selected_statement = BankStatement.query.filter_by(id=statement_id, client_id=client_id).first_or_404()
        txns = Transaction.query.filter_by(statement_id=statement_id).order_by(Transaction.date.asc()).all()
    else:
        txns = Transaction.query.join(BankStatement).filter(
            BankStatement.client_id == client_id
        ).order_by(Transaction.date.asc()).all()
    
    MONTH_NAMES = ['', 'January', 'February', 'March', 'April', 'May', 'June',
                   'July', 'August', 'September', 'October', 'November', 'December']
    
    months = {}
    for txn in txns:
        try:
            month_key = txn.date[:7] if txn.date else 'Unknown'
        except:
            month_key = 'Unknown'
        if month_key not in months:
            try:
                year, month = month_key.split('-')
                month_name = f"{MONTH_NAMES[int(month)]} {year}"
            except:
                month_name = month_key
            months[month_key] = {
                'transactions': [],
                'total_dr': 0,
                'total_cr': 0,
                'opening_balance': None,
                'closing_balance': None,
                'display_name': month_name,
                'sort_key': month_key
            }
        months[month_key]['transactions'].append(txn)
        if txn.amount < 0:
            months[month_key]['total_dr'] += abs(txn.amount)
        else:
            months[month_key]['total_cr'] += txn.amount
        if months[month_key]['opening_balance'] is None and txn.balance is not None:
            prev_balance = txn.balance - txn.amount if txn.balance else None
            months[month_key]['opening_balance'] = prev_balance
        if txn.balance is not None:
            months[month_key]['closing_balance'] = txn.balance
    
    sorted_months = sorted(months.items(), key=lambda x: x[0], reverse=False)
    
    total_dr = sum(m['total_dr'] for _, m in sorted_months)
    total_cr = sum(m['total_cr'] for _, m in sorted_months)
    overall_opening = sorted_months[0][1]['opening_balance'] if sorted_months else None
    overall_closing = sorted_months[-1][1]['closing_balance'] if sorted_months else None
    
    return render_template('transactions.html', 
                         client=client, 
                         statements=statements,
                         selected_statement=selected_statement,
                         transactions=txns,
                         months=sorted_months,
                         total_dr=total_dr,
                         total_cr=total_cr,
                         overall_opening=overall_opening,
                         overall_closing=overall_closing,
                         active_tab='transactions')


@app.route('/client/<client_id>/statement/<statement_id>/delete', methods=['POST'])
def delete_statement(client_id, statement_id):
    client = Client.query.get_or_404(client_id)
    statement = BankStatement.query.filter_by(id=statement_id, client_id=client_id).first_or_404()
    
    filename = statement.filename
    db.session.delete(statement)
    db.session.commit()
    
    flash(f'Statement "{filename}" and all its transactions have been deleted', 'success')
    return redirect(url_for('client_dashboard', client_id=client_id))


@app.route('/client/<client_id>/transactions/export')
@app.route('/client/<client_id>/statement/<statement_id>/transactions/export')
def export_transactions(client_id, statement_id=None):
    """Export transactions to CSV in accounting format"""
    import csv
    from io import StringIO
    
    client = Client.query.get_or_404(client_id)
    
    if statement_id:
        # Verify statement belongs to this client
        statement = BankStatement.query.filter_by(id=statement_id, client_id=client_id).first_or_404()
        txns = Transaction.query.filter_by(statement_id=statement_id).order_by(Transaction.date.asc()).all()
        filename = f"{client.name}_statement_export.csv"
    else:
        txns = Transaction.query.join(BankStatement).filter(
            BankStatement.client_id == client_id
        ).order_by(Transaction.date.asc()).all()
        filename = f"{client.name}_all_transactions.csv"
    
    # Create CSV in memory
    output = StringIO()
    writer = csv.writer(output)
    
    # Write header row
    writer.writerow(['bk_cd', 'prt_cd', 'tr_date', 'amtp', 'amtr', 'rem'])
    
    # Write transaction rows
    for txn in txns:
        # Get bank name from statement
        bank_name = txn.statement.bank_name if txn.statement and txn.statement.bank_name else ''
        
        # Get COA code (use sub_ledger_code if available, otherwise category_code)
        prt_cd = txn.sub_ledger_code if txn.sub_ledger_code else txn.category_code
        
        # Format date (keep as-is or convert if needed)
        tr_date = txn.date or ''
        
        # Debit amount (positive value if amount is negative)
        amtp = abs(txn.amount) if txn.amount < 0 else ''
        
        # Credit amount (positive value if amount is positive)
        amtr = txn.amount if txn.amount > 0 else ''
        
        # Bank description
        rem = txn.original_description or ''
        
        writer.writerow([bank_name, prt_cd, tr_date, amtp, amtr, rem])
    
    # Create response
    output.seek(0)
    response = app.response_class(
        output.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment; filename={filename}'}
    )
    return response


@app.route('/client/<client_id>/rules')
def rules(client_id):
    client = Client.query.get_or_404(client_id)
    return render_template('rules.html',
                         client=client,
                         client_rules=client.rules or [],
                         active_tab='rules')


@app.route('/client/<client_id>/rules/add', methods=['POST'])
def add_rule(client_id):
    client = Client.query.get_or_404(client_id)
    
    keyword = request.form.get('keyword', '').strip()
    target_category = request.form.get('target_category', '').strip()
    
    if not keyword or not target_category:
        flash('Keyword and target category are required', 'error')
        return redirect(url_for('rules', client_id=client_id))
    
    rules = list(client.rules or [])
    rules.append({
        'keyword': keyword,
        'target_category': target_category,
        'active': True
    })
    client.rules = rules
    flag_modified(client, 'rules')
    db.session.commit()
    
    count = apply_rule_to_existing(client_id, keyword, target_category)
    flash(f'Rule added: "{keyword}" -> {target_category} (applied to {count} transactions)', 'success')
    return redirect(url_for('rules', client_id=client_id))


@app.route('/client/<client_id>/rules/<int:rule_index>/delete', methods=['POST'])
def delete_rule(client_id, rule_index):
    client = Client.query.get_or_404(client_id)
    
    rules = list(client.rules or [])
    if 0 <= rule_index < len(rules):
        deleted = rules.pop(rule_index)
        client.rules = rules
        flag_modified(client, 'rules')
        db.session.commit()
        flash(f'Rule "{deleted.get("keyword")}" deleted', 'success')
    
    return redirect(url_for('rules', client_id=client_id))


@app.route('/client/<client_id>/chart-of-accounts')
def chart_of_accounts(client_id):
    client = Client.query.get_or_404(client_id)
    
    # Ensure client has default accounts
    existing_count = ChartOfAccount.query.filter_by(client_id=client_id).count()
    if existing_count == 0:
        seed_default_chart_of_accounts(client_id)
    
    # Get parent accounts (non-subledgers)
    parent_accounts = ChartOfAccount.query.filter_by(
        client_id=client_id, 
        is_subledger=False
    ).order_by(ChartOfAccount.code).all()
    
    # Get selected parent from query param
    selected_parent_code = request.args.get('parent')
    selected_parent = None
    subledgers = []
    
    if selected_parent_code:
        selected_parent = ChartOfAccount.query.filter_by(
            client_id=client_id, 
            code=selected_parent_code
        ).first()
        if selected_parent:
            subledgers = ChartOfAccount.query.filter_by(
                client_id=client_id,
                parent_code=selected_parent_code,
                is_subledger=True
            ).order_by(ChartOfAccount.code).all()
    
    return render_template('chart_of_accounts.html',
                         client=client,
                         parent_accounts=parent_accounts,
                         selected_parent=selected_parent,
                         subledgers=subledgers,
                         active_tab='chart_of_accounts')


@app.route('/client/<client_id>/chart-of-accounts/add-subledger', methods=['POST'])
def add_subledger(client_id):
    client = Client.query.get_or_404(client_id)
    parent_code = request.form.get('parent_code')
    name = request.form.get('name', '').strip()
    
    if not parent_code or not name:
        flash('Parent account and name are required', 'error')
        return redirect(url_for('chart_of_accounts', client_id=client_id))
    
    # Generate next code
    new_code = get_next_subledger_code(client_id, parent_code)
    
    # Create subledger
    subledger = ChartOfAccount(
        client_id=client_id,
        code=new_code,
        name=name,
        parent_code=parent_code,
        account_type=get_account_type_from_code(parent_code),
        is_subledger=True
    )
    db.session.add(subledger)
    db.session.commit()
    
    # Clear embeddings cache so new subledger is included in AI search
    clear_client_embeddings_cache(client_id)
    
    flash(f'Sub-ledger "{name}" ({new_code}) created', 'success')
    return redirect(url_for('chart_of_accounts', client_id=client_id, parent=parent_code))


@app.route('/client/<client_id>/chart-of-accounts/delete-subledger/<subledger_id>', methods=['POST'])
def delete_subledger(client_id, subledger_id):
    subledger = ChartOfAccount.query.filter_by(id=subledger_id, client_id=client_id, is_subledger=True).first_or_404()
    parent_code = subledger.parent_code
    db.session.delete(subledger)
    db.session.commit()
    
    # Clear embeddings cache to reflect deletion in AI search
    clear_client_embeddings_cache(client_id)
    
    flash(f'Sub-ledger deleted', 'success')
    return redirect(url_for('chart_of_accounts', client_id=client_id, parent=parent_code))


@app.route('/client/<client_id>/chart-of-accounts/add-account', methods=['POST'])
def add_account(client_id):
    """Add a single parent account to the chart of accounts"""
    client = Client.query.get_or_404(client_id)
    code = request.form.get('code', '').strip()
    name = request.form.get('name', '').strip()
    
    if not code or not name:
        flash('Code and name are required', 'error')
        return redirect(url_for('chart_of_accounts', client_id=client_id))
    
    # Validate code is numeric (no dots or letters for parent accounts)
    if not code.isdigit():
        flash('Account code must be numeric (e.g., 1180). For sub-ledgers, use the sub-ledger form.', 'error')
        return redirect(url_for('chart_of_accounts', client_id=client_id))
    
    # Check if code already exists
    existing = ChartOfAccount.query.filter_by(client_id=client_id, code=code).first()
    if existing:
        flash(f'Account code {code} already exists', 'error')
        return redirect(url_for('chart_of_accounts', client_id=client_id))
    
    # Derive account type from code
    account_type = get_account_type_from_code(code)
    
    # Create parent account
    account = ChartOfAccount(
        client_id=client_id,
        code=code,
        name=name,
        parent_code=None,
        account_type=account_type,
        is_subledger=False
    )
    db.session.add(account)
    db.session.commit()
    
    # Clear embeddings cache
    clear_client_embeddings_cache(client_id)
    
    flash(f'Account "{name}" ({code}) created as {account_type}', 'success')
    return redirect(url_for('chart_of_accounts', client_id=client_id))


@app.route('/client/<client_id>/chart-of-accounts/delete-account/<account_id>', methods=['POST'])
def delete_account(client_id, account_id):
    """Delete a parent account and all its sub-ledgers"""
    account = ChartOfAccount.query.filter_by(id=account_id, client_id=client_id, is_subledger=False).first_or_404()
    
    # Delete all sub-ledgers under this parent
    ChartOfAccount.query.filter_by(client_id=client_id, parent_code=account.code, is_subledger=True).delete()
    
    # Delete the parent account
    db.session.delete(account)
    db.session.commit()
    
    # Clear embeddings cache
    clear_client_embeddings_cache(client_id)
    
    flash(f'Account "{account.name}" and its sub-ledgers deleted', 'success')
    return redirect(url_for('chart_of_accounts', client_id=client_id))


@app.route('/client/<client_id>/api/subledgers/<parent_code>')
def get_subledgers_api(client_id, parent_code):
    """API endpoint to fetch sub-ledgers for a given parent code"""
    subledgers = ChartOfAccount.query.filter_by(
        client_id=client_id,
        parent_code=parent_code,
        is_subledger=True
    ).order_by(ChartOfAccount.code).all()
    
    return jsonify({
        'subledgers': [{'code': s.code, 'name': s.name} for s in subledgers]
    })


@app.route('/client/<client_id>/chart-of-accounts/download-template')
def download_subledger_template(client_id):
    import io
    parent_code = request.args.get('parent_code', '')
    parent = ChartOfAccount.query.filter_by(client_id=client_id, code=parent_code).first()
    parent_name = parent.name if parent else 'Unknown'
    
    # Create CSV template
    output = io.StringIO()
    output.write('Name\n')
    output.write('# Enter party names below, one per line\n')
    output.write('# Example: Shah Jewellers\n')
    output.write('# Example: ABC Corporation\n')
    
    from flask import Response
    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment; filename=subledger_template_{parent_code}_{parent_name}.csv'}
    )


@app.route('/client/<client_id>/chart-of-accounts/import-subledgers', methods=['POST'])
def import_subledgers(client_id):
    client = Client.query.get_or_404(client_id)
    parent_code = request.form.get('parent_code')
    
    if not parent_code:
        flash('Please select a parent account', 'error')
        return redirect(url_for('chart_of_accounts', client_id=client_id))
    
    if 'file' not in request.files:
        flash('No file uploaded', 'error')
        return redirect(url_for('chart_of_accounts', client_id=client_id, parent=parent_code))
    
    file = request.files['file']
    if file.filename == '':
        flash('No file selected', 'error')
        return redirect(url_for('chart_of_accounts', client_id=client_id, parent=parent_code))
    
    try:
        import csv
        import io
        
        content = file.read().decode('utf-8')
        reader = csv.reader(io.StringIO(content))
        
        imported_count = 0
        for row in reader:
            if not row or row[0].startswith('#') or row[0].lower() == 'name':
                continue
            
            name = row[0].strip()
            if name:
                new_code = get_next_subledger_code(client_id, parent_code)
                subledger = ChartOfAccount(
                    client_id=client_id,
                    code=new_code,
                    name=name,
                    parent_code=parent_code,
                    account_type=get_account_type_from_code(parent_code),
                    is_subledger=True
                )
                db.session.add(subledger)
                imported_count += 1
        
        db.session.commit()
        
        # Clear embeddings cache so new subledgers are included in AI search
        clear_client_embeddings_cache(client_id)
        
        flash(f'Successfully imported {imported_count} sub-ledgers', 'success')
    except Exception as e:
        flash(f'Import failed: {str(e)}', 'error')
    
    return redirect(url_for('chart_of_accounts', client_id=client_id, parent=parent_code))


@app.route('/client/<client_id>/chart-of-accounts/import-full', methods=['POST'])
def import_full_chart(client_id):
    client = Client.query.get_or_404(client_id)
    
    if 'file' not in request.files:
        flash('No file uploaded', 'error')
        return redirect(url_for('chart_of_accounts', client_id=client_id))
    
    file = request.files['file']
    if file.filename == '':
        flash('No file selected', 'error')
        return redirect(url_for('chart_of_accounts', client_id=client_id))
    
    try:
        import csv
        import io
        
        content = file.read().decode('utf-8')
        reader = csv.DictReader(io.StringIO(content))
        
        imported_count = 0
        for row in reader:
            code = row.get('Code', '').strip()
            name = row.get('Name', '').strip()
            parent_code = row.get('Parent Code', '').strip() or None
            account_type = row.get('Type', '').strip().lower() or get_account_type_from_code(code) if code else 'asset'
            
            if code and name:
                existing = ChartOfAccount.query.filter_by(client_id=client_id, code=code).first()
                if existing:
                    existing.name = name
                    existing.parent_code = parent_code
                    existing.account_type = account_type
                    existing.is_subledger = bool(parent_code)
                else:
                    coa = ChartOfAccount(
                        client_id=client_id,
                        code=code,
                        name=name,
                        parent_code=parent_code,
                        account_type=account_type,
                        is_subledger=bool(parent_code)
                    )
                    db.session.add(coa)
                imported_count += 1
        
        db.session.commit()
        
        # Clear embeddings cache so new accounts are included in AI search
        clear_client_embeddings_cache(client_id)
        
        flash(f'Successfully imported {imported_count} accounts', 'success')
    except Exception as e:
        flash(f'Import failed: {str(e)}', 'error')
    
    return redirect(url_for('chart_of_accounts', client_id=client_id))


@app.route('/client/<client_id>/chart-of-accounts/download-full-template')
def download_full_chart_template(client_id):
    import io
    
    output = io.StringIO()
    output.write('Code,Name,Parent Code,Type\n')
    output.write('# Enter accounts below. Code and Name are required.\n')
    output.write('# Parent Code is optional (for sub-ledgers). Type: asset, liability, equity, income, cogs, expense, other\n')
    output.write('# Example parent account:\n')
    output.write('1100,Accounts Receivable,,asset\n')
    output.write('# Example sub-ledger:\n')
    output.write('1100.001,Shah Jewellers,1100,asset\n')
    
    from flask import Response
    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment; filename=full_chart_of_accounts_template.csv'}
    )


@app.route('/client/<client_id>/suspense')
@app.route('/client/<client_id>/statement/<statement_id>/suspense')
def suspense(client_id, statement_id=None):
    client = Client.query.get_or_404(client_id)
    statements = BankStatement.query.filter_by(client_id=client_id).order_by(BankStatement.upload_date.desc()).all()
    
    selected_statement = None
    if statement_id:
        selected_statement = BankStatement.query.filter_by(id=statement_id, client_id=client_id).first_or_404()
        txns = Transaction.query.filter(
            Transaction.statement_id == statement_id,
            Transaction.category_code == SUSPENSE_CODE
        ).order_by(Transaction.date.desc()).all()
    else:
        txns = Transaction.query.join(BankStatement).filter(
            BankStatement.client_id == client_id,
            Transaction.category_code == SUSPENSE_CODE
        ).order_by(Transaction.date.desc()).all()
    
    return render_template('suspense.html',
                         client=client,
                         statements=statements,
                         selected_statement=selected_statement,
                         transactions=txns,
                         active_tab='suspense')


@app.route('/client/<client_id>/queries')
def queries(client_id):
    client = Client.query.get_or_404(client_id)
    query_links = QueryLink.query.filter_by(client_id=client_id).order_by(QueryLink.created_at.desc()).all()
    
    # Get all statements with their suspense counts
    statements = BankStatement.query.filter_by(client_id=client_id).order_by(BankStatement.upload_date.desc()).all()
    statements_with_counts = []
    total_suspense = 0
    
    for stmt in statements:
        count = Transaction.query.filter_by(statement_id=stmt.id, category_code=SUSPENSE_CODE).count()
        total_suspense += count
        if count > 0:
            statements_with_counts.append({
                'id': stmt.id,
                'filename': stmt.filename,
                'bank_name': stmt.bank_name,
                'suspense_count': count
            })
    
    return render_template('queries.html', 
                         client=client, 
                         query_links=query_links,
                         statements_with_counts=statements_with_counts,
                         suspense_count=total_suspense,
                         active_tab='queries')


@app.route('/client/<client_id>/queries/generate', methods=['POST'])
def generate_query_link(client_id):
    client = Client.query.get_or_404(client_id)
    statement_id = request.form.get('statement_id')
    
    # Filter by specific statement if provided
    if statement_id and statement_id != 'all':
        suspense_txns = Transaction.query.filter_by(
            statement_id=statement_id,
            category_code=SUSPENSE_CODE
        ).all()
    else:
        suspense_txns = Transaction.query.join(BankStatement).filter(
            BankStatement.client_id == client_id,
            Transaction.category_code == SUSPENSE_CODE
        ).all()
    
    if not suspense_txns:
        flash('No suspense transactions to query', 'warning')
        return redirect(url_for('queries', client_id=client_id))
    
    txn_with_bank = []
    for txn in suspense_txns:
        bank_name = txn.statement.bank_name if txn.statement else ''
        txn_with_bank.append({
            'id': txn.id,
            'date': txn.date,
            'original_description': txn.original_description,
            'clean_description': txn.clean_description,
            'amount': txn.amount,
            'bank_name': bank_name
        })
    
    questions = generate_client_questions(txn_with_bank)
    
    query_link = QueryLink(
        client_id=client_id,
        transaction_ids=[txn.id for txn in suspense_txns],
        generated_questions=questions
    )
    db.session.add(query_link)
    db.session.commit()
    
    flash('Query link generated successfully', 'success')
    return redirect(url_for('queries', client_id=client_id))


@app.route('/client/<client_id>/queries/<link_id>/send-email', methods=['POST'])
def send_query_email(client_id, link_id):
    client = Client.query.get_or_404(client_id)
    query_link = QueryLink.query.get_or_404(link_id)
    
    email = request.form.get('email', '').strip()
    if not email:
        flash('Email address is required', 'error')
        return redirect(url_for('queries', client_id=client_id))
    
    query_url = request.host_url + 'client-form/' + query_link.token
    item_count = len(query_link.transaction_ids) if query_link.transaction_ids else 0
    
    success, result = send_query_link_email(email, client.name, query_url, item_count)
    
    if success:
        query_link.email_sent_to = email
        db.session.commit()
        flash(f'Email sent successfully to {email}', 'success')
    else:
        flash(f'Failed to send email: {result}', 'error')
    
    return redirect(url_for('queries', client_id=client_id))


@app.route('/client/<client_id>/queries/<link_id>/disable', methods=['POST'])
def disable_query_link(client_id, link_id):
    client = Client.query.get_or_404(client_id)
    query_link = QueryLink.query.filter_by(id=link_id, client_id=client_id).first_or_404()
    
    query_link.is_disabled = True
    db.session.commit()
    
    flash('Query link has been disabled', 'success')
    return redirect(url_for('queries', client_id=client_id))


@app.route('/client/<client_id>/queries/<link_id>/delete', methods=['POST'])
def delete_query_link(client_id, link_id):
    client = Client.query.get_or_404(client_id)
    query_link = QueryLink.query.filter_by(id=link_id, client_id=client_id).first_or_404()
    
    db.session.delete(query_link)
    db.session.commit()
    
    flash('Query link has been deleted', 'success')
    return redirect(url_for('queries', client_id=client_id))


@app.route('/client-form/<token>')
def client_form(token):
    query_link = QueryLink.query.filter_by(token=token).first_or_404()
    
    if query_link.is_expired:
        return render_template('client_form_expired.html')
    
    if query_link.status == 'completed':
        return render_template('client_form_completed.html')
    
    questions = query_link.generated_questions or []
    
    txn_ids = query_link.transaction_ids or []
    transactions = {str(t.id): t for t in Transaction.query.filter(Transaction.id.in_(txn_ids)).all()}
    
    for q in questions:
        txn_id = str(q.get('transaction_id', ''))
        if txn_id in transactions:
            txn = transactions[txn_id]
            q['date'] = txn.date
            q['amount'] = txn.amount
            if not q.get('original_description'):
                q['original_description'] = txn.original_description
    
    return render_template('client_form.html', 
                         query_link=query_link,
                         questions=questions,
                         chart_of_accounts=CHART_OF_ACCOUNTS)


@app.route('/client-form/<token>/submit', methods=['POST'])
def submit_client_form(token):
    query_link = QueryLink.query.filter_by(token=token).first_or_404()
    
    if query_link.is_expired:
        return jsonify({'error': 'Link has expired'}), 400
    
    responses = request.json.get('responses', [])
    questions = query_link.generated_questions or []
    questions_map = {str(q.get('transaction_id')): q for q in questions}
    
    # Track processed transaction IDs to avoid duplicates
    processed_txn_ids = set()
    
    for resp in responses:
        txn_id = resp.get('transaction_id')
        
        # Skip if no transaction ID or already processed
        if not txn_id:
            continue
        txn_id_str = str(txn_id)
        if txn_id_str in processed_txn_ids:
            continue
        processed_txn_ids.add(txn_id_str)
        
        category = resp.get('category', '')
        notes = resp.get('notes', '')
        entity_name = resp.get('entity_name', '')
        is_personal = resp.get('is_personal', False)
        no_response = resp.get('no_response', False)
        
        question = questions_map.get(str(txn_id), {})
        options = question.get('options', [])
        selected_label = None
        for opt in options:
            if opt.get('code') == category:
                selected_label = opt.get('label')
                break
        
        if no_response:
            ai_code = SUSPENSE_CODE
            client_response = "No response provided"
            ai_reasoning = "Client did not answer this question - needs manual review"
        elif is_personal:
            ai_code = '3200'
            if selected_label:
                client_response = f"Personal expense - {selected_label}"
            else:
                client_response = "Personal expense (withdrawal)"
            ai_reasoning = "Client marked as personal expense - categorized as owner withdrawal"
        elif category == SUSPENSE_CODE:
            # Client selected "Other" - use two-stage AI classification with client-specific chart
            client_response = f"Selected 'Other' - Description: {notes}" if notes else "Selected 'Other' (no description provided)"
            try:
                ai_result = classify_client_response(notes or "Other", client_id=query_link.client_id)
                ai_code = ai_result['account_code']
                confidence = round(ai_result['confidence'] * 100, 1)
                candidates = ai_result.get('candidates', [])[:3]
                candidates_str = ", ".join([f"{c[0]} ({round(c[1]*100)}%)" for c in candidates])
                ai_reasoning = f"AI classified as {ai_result['account_name']} with {confidence}% confidence. Other candidates: {candidates_str}"
            except Exception as e:
                ai_code = SUSPENSE_CODE
                ai_reasoning = f"AI classification failed: {str(e)} - needs manual review"
        elif category == 'freetext' or not category:
            # Client provided free-text description - use two-stage AI classification with client-specific chart
            client_response = f"Client description: {notes}"
            try:
                ai_result = classify_client_response(notes or "unknown", client_id=query_link.client_id)
                ai_code = ai_result['account_code']
                confidence = round(ai_result['confidence'] * 100, 1)
                candidates = ai_result.get('candidates', [])[:3]
                candidates_str = ", ".join([f"{c[0]} ({round(c[1]*100)}%)" for c in candidates])
                ai_reasoning = f"AI classified as {ai_result['account_name']} with {confidence}% confidence. Other candidates: {candidates_str}"
            except Exception as e:
                ai_code, ai_reasoning = suggest_category_from_response(notes)
        else:
            ai_code = category
            matched_subledger = None
            
            if entity_name:
                normalized_entity = ' '.join(entity_name.lower().strip().split())
                
                subledger = ChartOfAccount.query.filter(
                    ChartOfAccount.client_id == query_link.client_id,
                    ChartOfAccount.parent_code == category,
                    ChartOfAccount.is_subledger == True,
                    db.func.lower(db.func.regexp_replace(ChartOfAccount.name, r'\s+', ' ', 'g')) == normalized_entity
                ).first()
                
                if not subledger:
                    subledger = ChartOfAccount.query.filter(
                        ChartOfAccount.client_id == query_link.client_id,
                        ChartOfAccount.parent_code == category,
                        ChartOfAccount.is_subledger == True,
                        ChartOfAccount.name.ilike(f'%{entity_name.strip()}%')
                    ).first()
                
                if subledger:
                    ai_code = subledger.code
                    matched_subledger = subledger.name
            
            if entity_name and selected_label:
                client_response = f"{selected_label} - {entity_name}"
            elif selected_label:
                client_response = selected_label
            elif entity_name:
                client_response = f"{get_category_name(category)} - {entity_name}"
            else:
                client_response = get_category_name(category)
            
            if matched_subledger:
                ai_reasoning = f"Client selected: {client_response}. Matched to sub-ledger: {ai_code} - {matched_subledger}"
            else:
                ai_reasoning = f"Client selected: {client_response}"
        
        question_text = question.get('question_text', '')
        original_desc = question.get('original_description', '')
        
        # Build client_notes to include question context AND any notes/description from client
        notes_parts = []
        if question_text:
            notes_parts.append(f"Q: {question_text}")
        if original_desc:
            notes_parts.append(f"Transaction: {original_desc}")
        if notes:
            notes_parts.append(f"Client notes: {notes}")
        if entity_name:
            notes_parts.append(f"Entity: {entity_name}")
        
        combined_notes = "\n".join(notes_parts) if notes_parts else ""
        
        pending = PendingReview(
            query_link_id=query_link.id,
            cluster_key=str(txn_id),
            transaction_ids=[int(txn_id) if str(txn_id).isdigit() else txn_id],
            client_category=client_response,
            client_notes=combined_notes,
            is_personal=is_personal,
            ai_suggested_code=ai_code,
            ai_reasoning=ai_reasoning
        )
        db.session.add(pending)
        db.session.flush()
        
        attachments = Attachment.query.filter_by(
            query_link_token=token,
            transaction_id=str(txn_id)
        ).all()
        for attachment in attachments:
            attachment.pending_review_id = pending.id
    
    query_link.status = 'submitted'
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Thank you! Your responses have been submitted.'})


@app.route('/review')
def review():
    pending_reviews = PendingReview.query.filter_by(status='pending').order_by(PendingReview.created_at.desc()).all()
    
    # Group reviews by bank statement and collect client-specific charts
    reviews_by_statement = {}
    client_charts = {}  # Cache charts by client_id
    
    for pending in pending_reviews:
        # Get the first transaction to determine the statement
        txn_ids = pending.transaction_ids or []
        if txn_ids:
            txn = Transaction.query.get(txn_ids[0])
            if txn:
                statement = BankStatement.query.get(txn.statement_id)
                if statement:
                    stmt_key = statement.id
                    client_id = statement.client_id
                    
                    # Get/cache client's chart of accounts
                    if client_id not in client_charts:
                        client_charts[client_id] = get_client_chart_of_accounts(client_id)
                    
                    # Attach client's chart to pending for template access
                    pending.client_chart = client_charts[client_id] if client_charts[client_id] else CHART_OF_ACCOUNTS
                    
                    if stmt_key not in reviews_by_statement:
                        reviews_by_statement[stmt_key] = {
                            'statement': statement,
                            'reviews': []
                        }
                    reviews_by_statement[stmt_key]['reviews'].append(pending)
                    continue
        
        # If no statement found, use default chart
        pending.client_chart = CHART_OF_ACCOUNTS
        
        # If no statement found, put in "Unknown" group
        if 'unknown' not in reviews_by_statement:
            reviews_by_statement['unknown'] = {
                'statement': None,
                'reviews': []
            }
        reviews_by_statement['unknown']['reviews'].append(pending)
    
    return render_template('review.html', 
                         reviews_by_statement=reviews_by_statement,
                         pending_reviews=pending_reviews,
                         chart_of_accounts=CHART_OF_ACCOUNTS,
                         get_category_name=get_category_name,
                         active_tab='review')


@app.route('/review/<review_id>/confirm', methods=['POST'])
def confirm_review(review_id):
    pending = PendingReview.query.get_or_404(review_id)
    final_code = request.form.get('category_code', pending.ai_suggested_code)
    
    txn_ids = pending.transaction_ids or []
    transactions = Transaction.query.filter(Transaction.id.in_(txn_ids)).all()
    
    parent_code = final_code
    sub_ledger_code = None
    
    if '.' in final_code:
        parent_code = final_code.split('.')[0]
        sub_ledger_code = final_code
    
    for txn in transactions:
        if pending.is_personal:
            txn.category_code = '3200'
            txn.sub_ledger_code = None
            txn.source = 'MANUAL_OVERRIDE'
        else:
            txn.category_code = parent_code
            txn.sub_ledger_code = sub_ledger_code
            txn.source = 'MANUAL_OVERRIDE'
        txn.confidence = 100
    
    pending.status = 'confirmed'
    pending.reviewed_at = datetime.utcnow()
    db.session.commit()
    
    flash('Review confirmed and transactions updated', 'success')
    return redirect(url_for('review'))


@app.route('/review/<review_id>/reject', methods=['POST'])
def reject_review(review_id):
    pending = PendingReview.query.get_or_404(review_id)
    pending.status = 'rejected'
    pending.reviewed_at = datetime.utcnow()
    db.session.commit()
    
    flash('Review rejected, transactions remain in suspense', 'warning')
    return redirect(url_for('review'))


@app.route('/transaction/<txn_id>/update', methods=['POST'])
def update_transaction(txn_id):
    txn = Transaction.query.get_or_404(txn_id)
    category_code = request.form.get('category_code')
    sub_ledger_code = request.form.get('sub_ledger_code')
    amount = request.form.get('amount')
    
    if category_code:
        txn.category_code = category_code
        txn.source = 'MANUAL_OVERRIDE'
        txn.confidence = 100
    
    if 'sub_ledger_code' in request.form:
        txn.sub_ledger_code = sub_ledger_code if sub_ledger_code else None
    
    if amount is not None and amount != '':
        try:
            txn.amount = float(amount)
        except ValueError:
            pass
    
    db.session.commit()
    return jsonify({'success': True, 'is_suspense': txn.category_code == SUSPENSE_CODE})


@app.route('/transaction/<txn_id>/delete', methods=['POST'])
def delete_transaction(txn_id):
    txn = Transaction.query.get_or_404(txn_id)
    statement = txn.statement
    client_id = statement.client_id
    deleted_amount = txn.amount
    
    deleted_month = None
    if txn.date:
        if hasattr(txn.date, 'strftime'):
            deleted_month = txn.date.strftime('%Y-%m')
        elif isinstance(txn.date, str) and len(txn.date) >= 7:
            deleted_month = txn.date[:7]
    
    db.session.delete(txn)
    db.session.commit()
    
    all_txns = Transaction.query.join(BankStatement).filter(BankStatement.client_id == client_id).all()
    new_sum_activity = sum(t.amount for t in all_txns)
    new_total_records = len(all_txns)
    
    new_total_dr = sum(abs(t.amount) for t in all_txns if t.amount < 0)
    new_total_cr = sum(t.amount for t in all_txns if t.amount >= 0)
    
    month_totals = {'total_dr': 0, 'total_cr': 0}
    if deleted_month:
        def get_month(d):
            if not d:
                return None
            if hasattr(d, 'strftime'):
                return d.strftime('%Y-%m')
            elif isinstance(d, str) and len(d) >= 7:
                return d[:7]
            return None
        
        month_txns = [t for t in all_txns if get_month(t.date) == deleted_month]
        for t in month_txns:
            if t.amount < 0:
                month_totals['total_dr'] += abs(t.amount)
            else:
                month_totals['total_cr'] += t.amount
    
    return jsonify({
        'success': True,
        'deleted_amount': deleted_amount,
        'deleted_month': deleted_month,
        'new_sum_activity': new_sum_activity,
        'new_total_records': new_total_records,
        'new_total_dr': new_total_dr,
        'new_total_cr': new_total_cr,
        'month_totals': month_totals
    })


@app.route('/client/<client_id>/transaction/add', methods=['POST'])
def add_transaction(client_id):
    client = Client.query.get_or_404(client_id)
    
    statement_id = request.form.get('statement_id')
    if not statement_id:
        statements = BankStatement.query.filter_by(client_id=client_id).first()
        if not statements:
            return jsonify({'error': 'No statement found. Upload a statement first.'}), 400
        statement_id = statements.id
    
    date = request.form.get('date', '')
    description = request.form.get('description', '')
    amount_str = request.form.get('amount', '0')
    category_code = request.form.get('category_code', SUSPENSE_CODE)
    is_debit = request.form.get('is_debit') == 'true'
    
    try:
        amount = float(amount_str)
        if is_debit:
            amount = -abs(amount)
        else:
            amount = abs(amount)
    except ValueError:
        amount = 0
    
    txn = Transaction(
        statement_id=statement_id,
        date=date,
        original_description=description,
        clean_description=description,
        amount=amount,
        category_code=category_code,
        confidence=100,
        source='MANUAL_ENTRY'
    )
    db.session.add(txn)
    db.session.commit()
    
    return jsonify({'success': True, 'transaction_id': txn.id})


@app.route('/client/<client_id>/rule/check')
def check_existing_rule(client_id):
    client = Client.query.get_or_404(client_id)
    keyword = request.args.get('keyword', '').strip().lower()
    
    rules = client.rules or []
    for r in rules:
        if r.get('keyword', '').lower() in keyword or keyword in r.get('keyword', '').lower():
            return jsonify({'existing_rule': r})
    
    return jsonify({'existing_rule': None})


@app.route('/client/<client_id>/rule/create', methods=['POST'])
def create_rule_from_transaction(client_id):
    client = Client.query.get_or_404(client_id)
    
    keyword = request.form.get('keyword', '').strip()
    category_code = request.form.get('category_code', '').strip()
    
    if not keyword or not category_code:
        return jsonify({'error': 'Keyword and category are required'}), 400
    
    rules = list(client.rules or [])
    for r in rules:
        if r.get('keyword', '').lower() == keyword.lower():
            r['target_category'] = category_code
            client.rules = rules
            flag_modified(client, 'rules')
            db.session.commit()
            count = apply_rule_to_existing(client_id, keyword, category_code)
            return jsonify({'success': True, 'updated': True, 'applied_count': count})
    
    rules.append({
        'keyword': keyword,
        'target_category': category_code,
        'active': True
    })
    client.rules = rules
    flag_modified(client, 'rules')
    db.session.commit()
    
    count = apply_rule_to_existing(client_id, keyword, category_code)
    
    return jsonify({'success': True, 'applied_count': count})


def apply_rule_to_existing(client_id, keyword, category_code):
    txns = Transaction.query.join(BankStatement).filter(
        BankStatement.client_id == client_id
    ).all()
    
    count = 0
    keyword_lower = keyword.lower()
    for txn in txns:
        desc = (txn.clean_description or txn.original_description or '').lower()
        if keyword_lower in desc and txn.category_code != category_code:
            txn.category_code = category_code
            txn.source = 'RULE_APPLIED'
            txn.confidence = 95
            count += 1
    
    db.session.commit()
    return count


@app.route('/client/<client_id>/delete', methods=['POST'])
def delete_client(client_id):
    client = Client.query.get_or_404(client_id)
    db.session.delete(client)
    db.session.commit()
    flash(f'Client "{client.name}" deleted', 'success')
    return redirect(url_for('index'))


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


@app.route('/api/upload/<token>/<transaction_id>', methods=['POST'])
def upload_attachment(token, transaction_id):
    query_link = QueryLink.query.filter_by(token=token).first()
    if not query_link or query_link.is_expired:
        return jsonify({'error': 'Invalid or expired link'}), 400
    
    valid_txn_ids = [str(tid) for tid in (query_link.transaction_ids or [])]
    questions = query_link.generated_questions or []
    for q in questions:
        valid_txn_ids.append(str(q.get('transaction_id', '')))
    if str(transaction_id) not in valid_txn_ids:
        return jsonify({'error': 'Invalid transaction'}), 400
    
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    if not allowed_file(file.filename):
        return jsonify({'error': 'File type not allowed'}), 400
    
    original_filename = secure_filename(file.filename)
    ext = original_filename.rsplit('.', 1)[1].lower() if '.' in original_filename else ''
    unique_filename = f"{uuid.uuid4().hex}.{ext}"
    
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
    file.save(file_path)
    
    file_size = os.path.getsize(file_path)
    
    attachment = Attachment(
        transaction_id=transaction_id,
        query_link_token=token,
        filename=unique_filename,
        original_filename=original_filename,
        file_type=file.content_type,
        file_size=file_size
    )
    db.session.add(attachment)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'attachment_id': attachment.id,
        'filename': original_filename
    })


@app.route('/api/attachment/<token>/<attachment_id>/delete', methods=['POST'])
def delete_attachment(token, attachment_id):
    attachment = Attachment.query.get_or_404(attachment_id)
    
    if attachment.query_link_token != token:
        return jsonify({'error': 'Unauthorized'}), 403
    
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], attachment.filename)
    if os.path.exists(file_path):
        os.remove(file_path)
    
    db.session.delete(attachment)
    db.session.commit()
    
    return jsonify({'success': True})


@app.route('/uploads/<filename>')
def serve_upload(filename):
    attachment = Attachment.query.filter_by(filename=filename).first_or_404()
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
