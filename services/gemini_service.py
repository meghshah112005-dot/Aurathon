import os
import time
import json
from google import genai
from google.genai import types

MAX_RETRIES = 3
INITIAL_RETRY_DELAY = 2

# Replit AI Integrations - provides Gemini access without requiring your own API key
AI_INTEGRATIONS_GEMINI_API_KEY = os.environ.get("AI_INTEGRATIONS_GEMINI_API_KEY")
AI_INTEGRATIONS_GEMINI_BASE_URL = os.environ.get("AI_INTEGRATIONS_GEMINI_BASE_URL")

def get_gemini_client():
    """Get Gemini client using Replit AI Integrations or fallback to user's API key"""
    # Prefer Replit AI Integrations
    if AI_INTEGRATIONS_GEMINI_BASE_URL and AI_INTEGRATIONS_GEMINI_API_KEY:
        return genai.Client(
            api_key=AI_INTEGRATIONS_GEMINI_API_KEY,
            http_options={
                'api_version': '',
                'base_url': AI_INTEGRATIONS_GEMINI_BASE_URL
            }
        )
    # Fallback to user's own API key
    api_key = os.environ.get('GEMINI_API_KEY')
    if api_key:
        return genai.Client(api_key=api_key)
    raise ValueError("No Gemini API key available")

CHART_OF_ACCOUNTS = [
    # Assets (1000-1500)
    {'code': '1000', 'name': 'Cash'},
    {'code': '1010', 'name': 'Petty Cash'},
    {'code': '1020', 'name': 'Undeposited Funds'},
    {'code': '1100', 'name': 'Accounts Receivable'},
    {'code': '1200', 'name': 'Inventory Asset'},
    {'code': '1300', 'name': 'Furniture and Equipment'},
    {'code': '1310', 'name': 'Uncategorized Asset'},
    {'code': '1400', 'name': 'Computer Equipment'},
    {'code': '1500', 'name': 'Investment'},
    # Liabilities (2000-2300)
    {'code': '2000', 'name': 'Accounts Payable'},
    {'code': '2100', 'name': 'GST Payable'},
    {'code': '2110', 'name': 'TDS Payable'},
    {'code': '2120', 'name': 'Uncategorized Liability'},
    {'code': '2200', 'name': 'Opening Balance Adjustments'},
    {'code': '2300', 'name': 'Unsecured Loan'},
    # Equity (3000-3050)
    {'code': '3000', 'name': 'Capital Stock'},
    {'code': '3010', 'name': 'Distributions'},
    {'code': '3020', 'name': 'Dividends Paid'},
    {'code': '3030', 'name': 'Opening Balance Offset'},
    {'code': '3040', 'name': "Owner's Equity"},
    {'code': '3050', 'name': 'Retained Earnings'},
    # Income (4000-4020)
    {'code': '4000', 'name': 'Sales'},
    {'code': '4010', 'name': 'Service Income'},
    {'code': '4020', 'name': 'Investment Income'},
    # Cost of Goods Sold (5000-5030)
    {'code': '5000', 'name': 'Job Costing'},
    {'code': '5010', 'name': 'Labor'},
    {'code': '5020', 'name': 'Materials'},
    {'code': '5030', 'name': 'Subcontractor'},
    # Expenses (6000-6200)
    {'code': '6000', 'name': 'Advertising and Marketing'},
    {'code': '6010', 'name': 'Automobile Expense'},
    {'code': '6020', 'name': 'Bad Debt'},
    {'code': '6030', 'name': 'Bank Fees and Charges'},
    {'code': '6040', 'name': 'Consulting Expense'},
    {'code': '6050', 'name': 'Contract Assets'},
    {'code': '6060', 'name': 'Depreciation And Amortisation'},
    {'code': '6070', 'name': 'IT and Internet Expenses'},
    {'code': '6080', 'name': 'Janitorial Expense'},
    {'code': '6090', 'name': 'Meals and Entertainment'},
    {'code': '6100', 'name': 'Merchandise'},
    {'code': '6110', 'name': 'Other Expenses'},
    {'code': '6120', 'name': 'Postage'},
    {'code': '6130', 'name': 'Printing and Stationery'},
    {'code': '6140', 'name': 'Raw Materials And Consumables'},
    {'code': '6150', 'name': 'Rent Expense'},
    {'code': '6160', 'name': 'Repairs and Maintenance'},
    {'code': '6170', 'name': 'Salaries and Employee Wages'},
    {'code': '6180', 'name': 'Telephone Expense'},
    {'code': '6190', 'name': 'Transportation Expense'},
    {'code': '6200', 'name': 'Travel Expense'},
    # Other Expense (7000)
    {'code': '7000', 'name': 'Exchange Gain or Loss'},
]

# Suspense code for unclear transactions
SUSPENSE_CODE = '1310'


CONFIDENCE_THRESHOLD = 80


def get_category_name(code):
    for cat in CHART_OF_ACCOUNTS:
        if cat['code'] == code:
            return cat['name']
    return 'Unknown'


def get_system_instruction(layout_context=None, client_accounts=None):
    coa_list = ', '.join([f"{c['code']} - {c['name']}" for c in CHART_OF_ACCOUNTS])
    subledger_list = ''
    if client_accounts and len(client_accounts) > 0:
        subledger_list = '\n\n    CLIENT-SPECIFIC SUB-LEDGERS (match party names to these): ' + ', '.join([f"{c['code']} - {c['name']}" for c in client_accounts])
    return f"""
    You are an Expert Forensic Accountant AI specializing in Indian business accounting.
    
    CRITICAL EXTRACTION RULES:
    1. EXTRACT EVERY LINE: You must capture every single transaction visible in the document. Omissions are a critical failure.
    2. NO HALLUCINATION: NEVER invent transactions. If a transaction is not explicitly written in the document, do not add it to the JSON.
    3. PAGE BOUNDARIES: Pay extreme attention to the top and bottom of pages. Do not skip transactions that appear at the start or end of a page.
    4. FIRST AND LAST TRANSACTIONS: Double-check that you have extracted the VERY FIRST transaction and the VERY LAST transaction in the document. Missing either is unacceptable.
    5. MATH INTEGRITY: Deduction of signs (Debit/Credit) must be based on column headers or the running balance.
       - Transaction Amount = Current Balance - Previous Balance (if balance column exists).
    
    VERIFICATION STEP: After extraction, verify:
    - Count matches the number of transaction rows visible in document
    - First extracted date matches first visible transaction date
    - Last extracted date matches last visible transaction date
    
    DATA FORMATTING:
    - Dates MUST be YYYY-MM-DD.
    - Debits = Negative (-), Credits = Positive (+).
    {f'USE THIS PREVIOUSLY IDENTIFIED COLUMN MAP: {layout_context}' if layout_context else ''}
    
    CHART OF ACCOUNTS: [{coa_list}]{subledger_list}
    
    CLASSIFICATION RULES:
    1. PAYMENT METHODS vs CATEGORIES - CRITICAL DISTINCTION:
       - "UPI", "NEFT", "IMPS", "RTGS" are PAYMENT METHODS, NOT categories
       - NEVER classify a transaction as 1000 (Cash) just because it says UPI/NEFT/IMPS
       - You MUST look at the PAYEE NAME or PURPOSE to determine the actual category
       - If the payee/purpose is unclear (e.g., just a person's name with no context), use 1310 (Uncategorized Asset)
    
    2. WHEN TO USE 1310 (UNCATEGORIZED ASSET):
       - Transfer to/from an individual with no clear business purpose
       - Generic descriptions like "UPI-RAJU SHARMA" or "NEFT-KUMAR" without context
       - Any transaction where you cannot reasonably determine the business purpose
       - Confidence below 75% on the category
       - DO USE 1310 when genuinely uncertain - this helps the accountant review unclear items
    
    3. COMMON PATTERNS TO RECOGNIZE:
       - Bank charges, maintenance fees, SMS charges: 6030 (Bank Fees and Charges)
       - ATM withdrawals: 1310 (could be business or personal - needs clarification)
       - Interest credited/received: 4020 (Investment Income)
       - Interest paid/debited on loan: 6030 (Bank Fees) or against 2300 (Loan)
       - GST, CGST, SGST, IGST payments: 2100 (GST Payable)
       - TDS deducted: 2110 (TDS Payable)
       - Rent payments (with clear landlord name): 6150 (Rent Expense)
       - Salary, wages, payroll (with employee name or "SALARY"): 6170 (Salaries and Employee Wages)
       - Mobile recharge, Jio, Airtel, Vi bills: 6180 (Telephone Expense)
       - Electricity (BESCOM, TATA Power), water, gas bills: 6110 (Other Expenses)
       - Amazon, Flipkart, Myntra: 6100 (Merchandise) - or 1310 if could be personal
       - Swiggy, Zomato, food orders: 6090 (Meals and Entertainment)
       - Petrol, diesel, fuel stations (HP, BPCL, IOC): 6010 (Automobile Expense)
       - Uber, Ola, Rapido: 6190 (Transportation Expense)
       - Flight (IndiGo, SpiceJet), hotel (OYO, MakeMyTrip): 6200 (Travel Expense)
       - Google, AWS, Azure, hosting, domain: 6070 (IT and Internet Expenses)
       - Investment in FD, MF, stocks, Zerodha, Groww: 1500 (Investment)
       - Dividend received: 4020 (Investment Income)
       - Sales receipts with invoice/customer reference: 4000 (Sales) or 4010 (Service Income)
       - Known supplier/vendor payments: 2000 (Accounts Payable)
    
    4. CONFIDENCE SCORING:
       - 85-100%: Transaction clearly matches a category (recognizable vendor/purpose)
       - 70-84%: Reasonably certain based on partial information
       - Below 70%: Use 1310 (Uncategorized) - genuinely ambiguous transactions
       - When in doubt about personal vs business use, use 1310
    
    5. SUB-LEDGER MATCHING:
       - The chart includes sub-ledgers with codes like "1100.001 - Vedant Corporation"
       - When you see a party name in the transaction that EXACTLY matches a sub-ledger name, use that sub-ledger code
       - Set categoryCode to the parent (e.g., "1100") AND subLedgerCode to the full code (e.g., "1100.001")
       - Example: "UPI Credit Vedant Corporation" with sub-ledger "1100.001 - Vedant Corporation" should return categoryCode="1100", subLedgerCode="1100.001"
       - Only match to sub-ledgers when there's a clear name match, otherwise just use parent categories
    
    Return strictly valid JSON matching the responseSchema. Do not include markdown formatting or commentary.
    """


def decrypt_pdf_if_needed(file_base64, password=None):
    """Decrypt password-protected PDF and return decrypted base64"""
    import base64
    import io
    from PyPDF2 import PdfReader, PdfWriter
    
    try:
        pdf_bytes = base64.b64decode(file_base64)
        pdf_file = io.BytesIO(pdf_bytes)
        reader = PdfReader(pdf_file)
        
        if reader.is_encrypted:
            if not password:
                return None, True  # Password required
            
            if not reader.decrypt(password):
                raise ValueError("Incorrect password")
            
            # Create decrypted PDF
            writer = PdfWriter()
            for page in reader.pages:
                writer.add_page(page)
            
            output = io.BytesIO()
            writer.write(output)
            output.seek(0)
            
            return base64.b64encode(output.read()).decode('utf-8'), False
        
        return file_base64, False  # Not encrypted, return as-is
        
    except Exception as e:
        if 'password' in str(e).lower() or 'encrypted' in str(e).lower():
            if not password:
                return None, True  # Password required
            raise ValueError("Incorrect password or unable to decrypt PDF")
        raise e


def process_document(file_base64, mime_type, model_id='gemini-2.5-flash', password=None, layout_context=None, retry_count=0, client_accounts=None):
    # Decrypt PDF if password-protected
    if mime_type == 'application/pdf':
        decrypted_base64, password_required = decrypt_pdf_if_needed(file_base64, password)
        if password_required:
            return {'password_required': True}
        file_base64 = decrypted_base64
    
    client = get_gemini_client()
    
    response_schema = {
        "type": "object",
        "properties": {
            "detectedLanguage": {"type": "string"},
            "columnLayoutDescription": {"type": "string"},
            "bankName": {"type": "string"},
            "transactions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "date": {"type": "string"},
                        "originalDescription": {"type": "string"},
                        "cleanDescription": {"type": "string"},
                        "amount": {"type": "number"},
                        "balance": {"type": "number"},
                        "categoryCode": {"type": "string"},
                        "subLedgerCode": {"type": "string"},
                        "confidence": {"type": "number"}
                    },
                    "required": ["date", "originalDescription", "amount", "categoryCode"]
                }
            }
        }
    }
    
    try:
        response = client.models.generate_content(
            model=model_id,
            contents=[
                types.Part.from_bytes(data=__import__('base64').b64decode(file_base64), mime_type=mime_type),
                "Extract ALL transaction line items exactly as they appear. Do not skip any entries. Do not invent any entries. IMPORTANT: Make absolutely sure you extract the LAST transaction on the final page - this is commonly missed. Use the balance column only to verify the amount sign (+/-)."
            ],
            config=types.GenerateContentConfig(
                system_instruction=get_system_instruction(layout_context, client_accounts),
                response_mime_type="application/json",
                response_schema=response_schema,
                temperature=0.0
            )
        )
        
        text = response.text
        if not text:
            return {"transactions": []}
        
        return json.loads(text)
        
    except Exception as e:
        error_msg = str(e).lower()
        if ('429' in error_msg or '500' in error_msg) and retry_count < MAX_RETRIES:
            time.sleep(INITIAL_RETRY_DELAY * (2 ** retry_count))
            return process_document(file_base64, mime_type, model_id, password, layout_context, retry_count + 1, client_accounts)
        raise e


def suggest_category_from_response(client_response):
    try:
        client = get_gemini_client()
    except ValueError:
        return None, None
    
    coa_list = ', '.join([f"{c['code']} - {c['name']}" for c in CHART_OF_ACCOUNTS])
    
    prompt = f"""Given the client's description of a transaction, suggest the most appropriate category code.

Client's description: {client_response}

Available categories: {coa_list}

Return JSON with:
- "suggestedCode": the best matching category code
- "reasoning": brief explanation why this category fits

Return only valid JSON, no markdown."""
    
    try:
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.2
            )
        )
        result = json.loads(response.text)
        return result.get('suggestedCode'), result.get('reasoning')
    except Exception:
        return SUSPENSE_CODE, 'Could not determine category automatically'


def apply_rules(transactions, client_rules=None):
    if not client_rules:
        return transactions
    
    for txn in transactions:
        desc_upper = (txn.get('originalDescription', '') + ' ' + txn.get('cleanDescription', '')).upper()
        for rule in client_rules:
            if rule.get('keyword', '').upper() in desc_upper:
                txn['categoryCode'] = rule.get('target_category', SUSPENSE_CODE)
                txn['source'] = 'CLIENT_RULE'
                txn['confidence'] = 100
                break
    
    return transactions


def generate_client_questions(transactions):
    """
    Generate plain-language MCQ questions for suspense transactions.
    Returns a list of question objects for each transaction.
    """
    try:
        client = get_gemini_client()
    except ValueError:
        return [create_freetext_question(txn) for txn in transactions]
    
    txn_summaries = []
    for txn in transactions:
        if hasattr(txn, 'id'):
            txn_summaries.append({
                'id': txn.id,
                'date': txn.date,
                'description': txn.original_description,
                'clean_description': txn.clean_description,
                'amount': txn.amount,
                'bank_name': getattr(txn, 'bank_name', '') or ''
            })
        else:
            txn_summaries.append({
                'id': txn.get('id', ''),
                'date': txn.get('date', ''),
                'description': txn.get('original_description', ''),
                'clean_description': txn.get('clean_description', ''),
                'amount': txn.get('amount', 0),
                'bank_name': txn.get('bank_name', '')
            })
    
    coa_simplified = [
        # Assets
        {'code': '1000', 'simple': 'Cash deposit or withdrawal'},
        {'code': '1010', 'simple': 'Petty cash transaction'},
        {'code': '1020', 'simple': 'Customer payment not yet deposited'},
        {'code': '1100', 'simple': 'Money received from a customer/debtor'},
        {'code': '1200', 'simple': 'Purchase of inventory/stock'},
        {'code': '1300', 'simple': 'Purchase of furniture or equipment'},
        {'code': '1310', 'simple': 'I dont know / Other'},
        {'code': '1400', 'simple': 'Purchase of computer equipment'},
        {'code': '1500', 'simple': 'Investment (FD, mutual fund, stocks)'},
        # Liabilities
        {'code': '2000', 'simple': 'Payment to a supplier/creditor'},
        {'code': '2100', 'simple': 'GST/Tax payment to government'},
        {'code': '2110', 'simple': 'TDS payment to government'},
        {'code': '2300', 'simple': 'Loan repayment (EMI)'},
        # Equity
        {'code': '3000', 'simple': 'Capital investment by owner/shareholder'},
        {'code': '3010', 'simple': 'Distribution to shareholders'},
        {'code': '3020', 'simple': 'Dividend payment'},
        {'code': '3040', 'simple': 'Personal withdrawal by owner'},
        # Income
        {'code': '4000', 'simple': 'Sales income'},
        {'code': '4010', 'simple': 'Service income or fees received'},
        {'code': '4020', 'simple': 'Investment income (interest, dividends)'},
        # Cost of Goods Sold
        {'code': '5000', 'simple': 'Job or project cost'},
        {'code': '5010', 'simple': 'Labor or worker payment'},
        {'code': '5020', 'simple': 'Purchase of materials'},
        {'code': '5030', 'simple': 'Subcontractor payment'},
        # Expenses
        {'code': '6000', 'simple': 'Marketing or advertising'},
        {'code': '6010', 'simple': 'Vehicle expense (fuel, maintenance)'},
        {'code': '6020', 'simple': 'Bad debt or unrecoverable amount'},
        {'code': '6030', 'simple': 'Bank charges or fees'},
        {'code': '6040', 'simple': 'Consulting or professional fees'},
        {'code': '6070', 'simple': 'IT, internet, or computer expense'},
        {'code': '6080', 'simple': 'Cleaning or janitorial expense'},
        {'code': '6090', 'simple': 'Food, meals, or entertainment'},
        {'code': '6100', 'simple': 'Purchase of merchandise'},
        {'code': '6110', 'simple': 'Other general expense'},
        {'code': '6120', 'simple': 'Postage or shipping'},
        {'code': '6130', 'simple': 'Printing or stationery'},
        {'code': '6140', 'simple': 'Raw materials purchase'},
        {'code': '6150', 'simple': 'Rent payment'},
        {'code': '6160', 'simple': 'Repairs or maintenance'},
        {'code': '6170', 'simple': 'Salary or wages payment'},
        {'code': '6180', 'simple': 'Phone or mobile expense'},
        {'code': '6190', 'simple': 'Transportation or courier'},
        {'code': '6200', 'simple': 'Travel expense (hotel, flights)'},
        # Other
        {'code': '7000', 'simple': 'Foreign exchange gain or loss'},
    ]
    
    prompt = f"""You are helping a non-accountant client understand their bank transactions.

For each transaction below, generate a simple question to help categorize it.

TRANSACTIONS:
{json.dumps(txn_summaries, indent=2)}

CATEGORY OPTIONS (use these codes):
{json.dumps(coa_simplified, indent=2)}

For each transaction, create a question object with:
1. "transaction_id": the transaction ID
2. "question_type": either "mcq" (if you can suggest good options) or "freetext" (if the transaction is too unclear)
3. "question_text": A simple, friendly question like "You paid Rs 5,000 to ABC Company. What was this for?"
4. "options": For MCQ type, provide 3-5 relevant options. Each option should have:
   - "label": Plain language description
   - "code": The COA code this maps to
   - "needs_name": true if this option needs a name (e.g., debtor/creditor name)
5. "original_description": The bank statement description for reference

RULES:
- Use simple, everyday language (no accounting jargon)
- For payments TO someone, ask "Who did you pay?" options
- For receipts FROM someone, ask "Who sent this money?" options
- Include "Other" option with code 1310 and needs_name: false
- If transaction is completely unclear, use "freetext" type
- Format amounts nicely (e.g., "Rs 10,000" or "$500")

Return a JSON array of question objects."""
    
    try:
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.3
            )
        )
        
        questions = json.loads(response.text)
        
        for q in questions:
            txn_data = next((t for t in txn_summaries if str(t['id']) == str(q.get('transaction_id'))), None)
            if txn_data:
                q['bank_name'] = txn_data.get('bank_name', '')
                if q.get('question_type') != 'mcq' or not q.get('options'):
                    q['question_type'] = 'freetext'
                    q['question_text'] = q.get('question_text', f"Please describe what this transaction was for: {txn_data['description']}")
                    q['original_description'] = txn_data['description']
                    q['amount'] = txn_data['amount']
        
        return questions
        
    except Exception as e:
        print(f"Error generating questions: {e}")
        return [create_freetext_question_from_dict(t) for t in txn_summaries]


def create_freetext_question(txn):
    """Create a fallback freetext question for a transaction object."""
    return {
        'transaction_id': txn.id if hasattr(txn, 'id') else str(txn),
        'question_type': 'freetext',
        'question_text': f"Please describe what this transaction was for:",
        'original_description': txn.original_description if hasattr(txn, 'original_description') else str(txn),
        'amount': txn.amount if hasattr(txn, 'amount') else 0,
        'date': txn.date if hasattr(txn, 'date') else ''
    }


def create_freetext_question_from_dict(txn_dict):
    """Create a fallback freetext question from a dictionary."""
    return {
        'transaction_id': txn_dict.get('id', ''),
        'question_type': 'freetext',
        'question_text': f"Please describe what this transaction was for:",
        'original_description': txn_dict.get('description', ''),
        'amount': txn_dict.get('amount', 0),
        'date': txn_dict.get('date', '')
    }
