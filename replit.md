# AutoLedger AI

## Overview
AutoLedger AI is an intelligent accounting automation application that uses Google's Gemini AI to extract and categorize transactions from financial documents (PDFs, images). It processes bank statements and automatically identifies, classifies, and allows accountants to manage unclear transactions through a client query workflow.

## Recent Changes (Jan 2026)
- Converted from React/Vite frontend to full-stack Flask application
- Added PostgreSQL database persistence for handling delayed client responses
- Implemented Gmail integration for sending query links via email
- Created complete workflow: Dashboard -> Upload -> Transactions -> Suspense -> Queries -> Client Form -> Review
- Added per-statement transaction viewing (click statement to see its transactions only)
- Added delete statement functionality with cascade delete of transactions
- Added Rules tab for client-specific classification rules only (no global rules)
- Improved Transactions tab with:
  - Dark header with total records and sum activity
  - Client workspace card with manual opening/closing balance inputs and auto-calculated variance
  - Monthly sections formatted as "November 2025" in ascending order (Jan to Dec)
  - Month-wise balance verification: green tick appears when opening + credits - debits = closing
  - Editable debit/credit amounts in each transaction row
  - "Make Rule" button next to each classification dropdown
  - Delete transaction button (appears on hover)
  - Add Transaction modal for manual entry
  - Collapse All button
  - DR/CR columns with search functionality
- Password-protected PDF support with password prompt in upload modal
- Suspense tab improvements:
  - Shows only entries classified as suspense (code 9999), not low confidence
  - Removed clustering/merchant grouping for simpler list view
  - Auto-removes entries when reclassified to different category
  - "Make Rule" button to create and auto-apply rules
- Added ability to disable query links that have been sent
- New rules automatically apply to all existing matching transactions
- Client query form improvements:
  - Allow blank/no responses - shows "No response provided" in review tab
  - File upload support - clients can attach invoices, receipts, or documents
  - Camera capture - on mobile, clients can snap a photo directly
  - Unique ID-based form elements to prevent cross-contamination between questions
  - Attachments displayed in review tab with thumbnails for images, icons for PDFs
- Updated Chart of Accounts (Jan 2026):
  - 51 accounts organized by type: Assets (1000-1500), Liabilities (2000-2300), Equity (3000-3050), Income (4000-4020), COGS (5000-5030), Expenses (6000-6200), Other (7000)
  - Added Investment (1500) and Investment Income (4020)
  - Suspense code changed from 9999 to 1310 (Uncategorized Asset)
  - Indian accounting structure with GST Payable (2100), TDS Payable (2110)
  - Enhanced AI prompt with Indian transaction patterns (UPI, NEFT, IMPS, GST, TDS) and merchant mappings
- Added two-stage AI Review system for client responses (Jan 2026):
  - Stage 1: Vector search using sentence-transformers (all-MiniLM-L6-v2) to find Top 5 candidate accounts
  - Stage 2: Zero-shot classification using HuggingFace BART-MNLI with accounting hypothesis template
  - "AI Suggest" button in Review tab to get AI-powered category recommendations
- Chart of Accounts management (Jan 2026):
  - New ChartOfAccount model with parent-child structure
  - Default 51 parent accounts seeded when creating a new client
  - Auto-incrementing sub-ledger codes (e.g., 1100.001, 1100.002, etc.)
  - Two-panel UI: parent accounts on left, sub-ledgers on right
  - Manual add sub-ledger (name only, code auto-generated)
  - CSV import/export for sub-ledgers per parent account
  - Full chart import with template (Code, Name, Parent Code, Type columns)
  - Client-specific accounts used in AI vector search with cache invalidation
  - Review tab dropdown includes all client accounts (parent + sub-ledgers)
- Transaction Export (Jan 2026):
  - Export all transactions or per-statement to CSV
  - Accounting format columns: bk_cd (bank), prt_cd (COA code), tr_date, amtp (debit), amtr (credit), rem (description)
  - Uses sub_ledger_code when available, otherwise category_code
  - Green "Export CSV" button in Transactions tab header
- Individual account and client management (Jan 2026):
  - Add single parent account form in Chart of Accounts (code + name, type auto-derives from code range)
  - Delete parent accounts (with cascade delete of sub-ledgers)
  - Delete clients from dashboard (with confirmation and cascade delete of all data)
  - Validation ensures parent account codes are numeric only
- Sub-ledger column in Transactions and Suspense tabs (Jan 2026):
  - Separate Sub-ledger dropdown column next to COA Category
  - Dynamic loading: when COA Category changes, Sub-ledger dropdown refreshes with matching sub-ledgers
  - AI classification now includes client-specific sub-ledgers in the prompt
  - Gemini returns subLedgerCode when party name matches a sub-ledger
  - Sub-ledger selections persist to database (sub_ledger_code field on Transaction)

## Tech Stack
- **Backend**: Flask (Python)
- **Database**: PostgreSQL (Neon-backed via Replit)
- **ORM**: SQLAlchemy with Flask-SQLAlchemy
- **Styling**: Tailwind CSS (via CDN)
- **AI**: Google Gemini API (google-genai SDK)
- **Email**: Gmail API (Replit connector)

## Project Structure
```
├── main.py                 # Flask application entry point and routes
├── models.py               # SQLAlchemy database models
├── services/
│   ├── gemini_service.py   # Gemini AI integration for document processing
│   ├── email_service.py    # Gmail integration for sending emails
│   └── ai_review_service.py # Two-stage AI review (vector search + zero-shot)
├── templates/
│   ├── base.html           # Base template with Tailwind CSS
│   ├── dashboard.html      # Client selection and management
│   ├── client_dashboard.html # Client workspace with tabs
│   ├── transactions.html   # Transaction list view
│   ├── suspense.html       # Uncategorized items clustered by merchant
│   ├── queries.html        # Query link generation and email
│   ├── client_form.html    # Public client response form
│   ├── review.html         # Pending review approvals
│   ├── chart_of_accounts.html # Chart of accounts management
│   └── components/         # Reusable UI components
└── static/                 # Static assets (if any)
```

## Database Models
- **Client**: Client entities with unique names
- **BankStatement**: Uploaded documents per client
- **Transaction**: Individual transactions with categorization
- **QueryLink**: Token-based links for client queries (7-day expiry)
- **PendingReview**: Client responses awaiting accountant approval
- **Attachment**: File uploads linked to pending reviews (invoices, receipts, photos)
- **ChartOfAccount**: Client-specific chart of accounts with parent-child structure (code, name, parent_code, account_type, is_subledger)

## Key Features
1. **Document Processing**: Upload PDF/image bank statements for AI extraction
2. **Suspense Account**: Transactions below 80% confidence go to code 9999
3. **Merchant Clustering**: Groups unclear transactions by similar descriptions
4. **Client Queries**: Generate shareable links for client clarification
5. **Email Notifications**: Send query links via Gmail
6. **Review Workflow**: Approve/reject client responses with AI suggestions

## Configuration
- **Port**: 5000 (Flask dev server, Gunicorn in production)
- **API Keys**: 
  - GEMINI_API_KEY (required for document processing)
  - Gmail via Replit connector (for email)

## Running the Application
Development: `python main.py` (Flask debug server on port 5000)

## Deployment
Configured for autoscale deployment with Gunicorn:
- Command: `gunicorn --bind=0.0.0.0:5000 --reuse-port -w 4 main:app`

## User Preferences
- Clean, minimal UI design
- Tailwind CSS styling
- Data must persist until manually deleted
