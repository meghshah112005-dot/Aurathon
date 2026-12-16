
export enum TransactionSource {
  AI_PREDICTION = 'AI_PREDICTION',
  HARD_RULE = 'HARD_RULE',
  MANUAL_OVERRIDE = 'MANUAL_OVERRIDE',
  PENDING = 'PENDING',
  AI_RECOMMENDATION = 'AI_RECOMMENDATION'
}

export interface Transaction {
  id: string;
  date: string;
  originalDescription: string;
  cleanDescription: string;
  amount: number;
  balance?: number; // The extracted running balance for math verification
  currency: string;
  category: string;
  confidence: number;
  source: TransactionSource;
  reasoning?: string;
  isDuplicate?: boolean;
  qualityIssues?: string[];
  mathVariance?: number; // Calculated difference between balance and amount
}

export interface MonthlyBalance {
  opening: string;
  closing: string;
}

export type RuleType = 'GLOBAL' | 'CLIENT';

export interface Rule {
  id: string;
  keyword: string;
  targetCategory: string;
  active: boolean;
  type: RuleType;
}

export interface Client {
  id: string;
  name: string;
  rules: Rule[];
}

export interface ChartOfAccount {
  code: string;
  name: string;
}

export interface DashboardMetrics {
  totalTransactions: number;
  avgConfidence: number;
}

export type ViewState = 'client-select' | 'upload' | 'review' | 'rules';
