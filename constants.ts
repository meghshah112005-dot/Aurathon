import { ChartOfAccount, Rule, Client } from './types';

export const CHART_OF_ACCOUNTS: ChartOfAccount[] = [
  // 1000 - ASSETS
  { code: '1000', name: 'Cash and Bank' },
  { code: '1100', name: 'Accounts Receivable' },
  { code: '1200', name: 'Fixed Assets (Equipment/Property)' },
  { code: '1300', name: 'Prepayments & Deposits' },

  // 2000 - LIABILITIES
  { code: '2000', name: 'Accounts Payable' },
  { code: '2100', name: 'Credit Card Liability' },
  { code: '2200', name: 'Short-term Loans' },
  { code: '2300', name: 'VAT/Sales Tax Payable' },
  { code: '2400', name: 'Payroll Liabilities' },

  // 3000 - EQUITY
  { code: '3000', name: 'Owner/Share Capital' },
  { code: '3100', name: 'Retained Earnings' },
  { code: '3200', name: 'Owner Drawings / Dividends' },

  // 4000 - REVENUE / INCOME
  { code: '4000', name: 'Sales Revenue' },
  { code: '4100', name: 'Service Income' },
  { code: '4200', name: 'Interest & Investment Income' },
  { code: '4300', name: 'Other Operating Income' },

  // 5000 - COST OF SALES (COGS)
  { code: '5000', name: 'Direct Material Costs' },
  { code: '5100', name: 'Direct Labor Costs' },
  { code: '5200', name: 'Subcontractor Costs' },

  // 6000 - OPERATING EXPENSES
  { code: '6001', name: 'Software & SaaS Subscriptions' },
  { code: '6002', name: 'Office Supplies & Stationery' },
  { code: '6003', name: 'Travel & Subsistence' },
  { code: '6004', name: 'Utilities (Electric, Water, Gas)' },
  { code: '6005', name: 'Rent & Property Rates' },
  { code: '6006', name: 'Marketing & Advertising' },
  { code: '6007', name: 'Bank Charges & Transaction Fees' },
  { code: '6008', name: 'Consulting & Strategy' },
  { code: '6009', name: 'Gross Salary & Wages' },
  { code: '6010', name: 'Hardware & IT Equipment' },
  { code: '6011', name: 'Cloud Infrastructure' },
  { code: '6012', name: 'Telecommunications' },
  { code: '6032', name: 'Staff Welfare & Meals' },
  { code: '6042', name: 'Insurance Premiums' },
  { code: '6050', name: 'Interest Paid' },
  { code: '6051', name: 'Repairs & Maintenance' },
  
  // 9000 - OTHER
  { code: '7001', name: 'Corporation Tax' },
  { code: '9999', name: 'Suspense Account (Requires Review)' },
];

export const COMMON_RULES: Rule[] = [
  { id: 'global-1', keyword: 'BANK CHARGE', targetCategory: '6007', active: true, type: 'GLOBAL' },
  { id: 'global-2', keyword: 'INTEREST PAID', targetCategory: '6050', active: true, type: 'GLOBAL' },
  { id: 'global-3', keyword: 'INTEREST EARNED', targetCategory: '4200', active: true, type: 'GLOBAL' },
  { id: 'global-4', keyword: 'STRIPE', targetCategory: '6007', active: true, type: 'GLOBAL' },
  { id: 'global-5', keyword: 'PAYPAL', targetCategory: '6007', active: true, type: 'GLOBAL' },
];

export const MOCK_CLIENTS: Client[] = [
  {
    id: 'c1',
    name: 'TechStart Inc.',
    rules: [
      { id: 'c1-1', keyword: 'AWS', targetCategory: '6011', active: true, type: 'CLIENT' },
      { id: 'c1-2', keyword: 'SALES RECEIPT', targetCategory: '4000', active: true, type: 'CLIENT' },
    ]
  }
];

export const CONFIDENCE_THRESHOLD = 80;
