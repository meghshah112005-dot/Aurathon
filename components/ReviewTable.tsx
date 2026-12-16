
import React, { useState, useEffect, useMemo } from 'react';
import { Transaction, TransactionSource } from '../types.ts';
import { CHART_OF_ACCOUNTS } from '../constants.ts';
import { parseRobustDate } from '../services/utils.ts';
import { Search, Trash2, Globe, ChevronDown, ChevronRight, AlertCircle, Calculator, List, CheckCircle2, Info, Plus, X } from 'lucide-react';

interface ReviewTableProps {
  transactions: Transaction[];
  onUpdateTransaction: (id: string, updates: Partial<Transaction>) => void;
  onManualCategorization: (id: string, newCategory: string) => void;
  onDeleteTransaction: (id: string) => void;
  onAddTransaction: (data: { date: string; description: string; amount: number; category: string }) => void;
  onAddRule: (rule: any) => void;
  clientName: string;
  openingBalance: string;
  closingBalance: string;
  setOpeningBalance: (val: string) => void;
  setClosingBalance: (val: string) => void;
  reconciliationAck: boolean;
  setReconciliationAck: (val: boolean) => void;
  detectedLanguage: string;
}

interface MonthlyManualBalance {
  opening: string;
  closing: string;
}

const TransactionRow: React.FC<{
  t: Transaction;
  prevBalance?: number;
  onUpdateTransaction: (id: string, updates: Partial<Transaction>) => void;
  onManualCategorization: (id: string, newCategory: string) => void;
  onDeleteTransaction: (id: string) => void;
}> = ({ t, prevBalance, onUpdateTransaction, onManualCategorization, onDeleteTransaction }) => {
  
  const [debitVal, setDebitVal] = useState(t.amount < 0 ? Math.abs(t.amount).toFixed(2) : '');
  const [creditVal, setCreditVal] = useState(t.amount > 0 ? t.amount.toFixed(2) : '');
  const [dateVal, setDateVal] = useState(t.date || '');

  useEffect(() => {
    if (t.amount < 0) { setDebitVal(Math.abs(t.amount).toFixed(2)); setCreditVal(''); }
    else if (t.amount > 0) { setDebitVal(''); setCreditVal(t.amount.toFixed(2)); }
    else { setDebitVal(''); setCreditVal(''); }
  }, [t.amount]);

  const commitAmount = () => {
    let newAmount = 0;
    const d = parseFloat(debitVal);
    const c = parseFloat(creditVal);
    if (!isNaN(d) && d > 0) newAmount = -d;
    else if (!isNaN(c) && c > 0) newAmount = c;
    if (newAmount !== t.amount) onUpdateTransaction(t.id, { amount: newAmount });
  };

  const hasMathVariance = prevBalance !== undefined && t.balance !== undefined && 
    Math.abs((prevBalance + t.amount) - t.balance) > 0.02;

  return (
    <tr className={`group hover:bg-gray-50 transition-colors ${hasMathVariance ? 'bg-red-50 hover:bg-red-100' : ''}`}>
      <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900 font-mono">
        <input 
          type="date" 
          value={dateVal} 
          onChange={(e) => onUpdateTransaction(t.id, { date: e.target.value })}
          className="bg-transparent border-none p-0 focus:ring-0 text-xs font-mono w-28"
        />
      </td>
      <td className="px-6 py-4 text-sm text-gray-900 max-w-md">
        <div className="flex items-center space-x-2">
          {t.amount < 0 ? (
            <span className="flex-shrink-0 w-6 h-6 rounded bg-red-100 text-red-600 flex items-center justify-center font-black text-[10px]">DR</span>
          ) : (
            <span className="flex-shrink-0 w-6 h-6 rounded bg-green-100 text-green-600 flex items-center justify-center font-black text-[10px]">CR</span>
          )}
          <div className="font-medium text-gray-800 truncate">{t.cleanDescription || t.originalDescription}</div>
          {hasMathVariance && (
            <span title="Balance Math Error">
              <Calculator className="w-4 h-4 text-red-500" />
            </span>
          )}
          {t.source === 'MANUAL_OVERRIDE' && (
            <span className="px-1.5 py-0.5 rounded text-[8px] font-black bg-indigo-100 text-indigo-600 uppercase">Manual</span>
          )}
        </div>
        <div className="text-[10px] text-gray-400 mt-0.5 truncate pl-8">{t.originalDescription}</div>
      </td>
      <td className="px-6 py-4 whitespace-nowrap text-sm text-right font-mono">
        <input
          type="number" step="0.01" value={debitVal}
          onChange={(e) => { setDebitVal(e.target.value); if(e.target.value) setCreditVal(''); }}
          onBlur={commitAmount}
          className="w-20 text-right bg-transparent border-none focus:ring-0"
        />
      </td>
      <td className="px-6 py-4 whitespace-nowrap text-sm text-right font-mono">
        <input
          type="number" step="0.01" value={creditVal}
          onChange={(e) => { setCreditVal(e.target.value); if(e.target.value) setDebitVal(''); }}
          onBlur={commitAmount}
          className="w-20 text-right bg-transparent border-none focus:ring-0"
        />
      </td>
      <td className="px-6 py-4 whitespace-nowrap">
        <select
          value={t.category}
          onChange={(e) => onManualCategorization(t.id, e.target.value)}
          className="block w-full py-1 text-xs border-gray-200 focus:ring-indigo-500 rounded-md bg-gray-50"
        >
          {CHART_OF_ACCOUNTS.map((c) => (
            <option key={c.code} value={c.code}>{c.code} - {c.name}</option>
          ))}
        </select>
      </td>
      <td className="px-4 py-4 whitespace-nowrap text-right">
        <button onClick={() => onDeleteTransaction(t.id)} className="text-gray-300 hover:text-red-500"><Trash2 className="w-4 h-4" /></button>
      </td>
    </tr>
  );
};

export const ReviewTable: React.FC<ReviewTableProps> = ({ 
  transactions, onUpdateTransaction, onManualCategorization, onDeleteTransaction, onAddTransaction, clientName,
  openingBalance, closingBalance, setOpeningBalance, setClosingBalance, reconciliationAck, setReconciliationAck
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [collapsedMonths, setCollapsedMonths] = useState<Set<string>>(new Set());
  const [manualBalances, setManualBalances] = useState<Record<string, MonthlyManualBalance>>({});
  const [showAddForm, setShowAddForm] = useState(false);
  
  // New transaction state
  const [newTx, setNewTx] = useState({ date: new Date().toISOString().slice(0, 10), description: '', amount: 0, type: 'DR' });

  const missingDates = transactions.filter(t => !t.date).length;

  const groupedData = useMemo<Record<string, Transaction[]>>(() => {
    const groups: Record<string, Transaction[]> = {};
    const filtered = transactions.filter(t => 
      (t.originalDescription || '').toLowerCase().includes(searchTerm.toLowerCase()) || 
      t.amount.toString().includes(searchTerm)
    );

    filtered.forEach(t => {
      const date = parseRobustDate(t.date);
      const key = date ? date.toLocaleString('default', { month: 'long', year: 'numeric' }) : 'Unknown Date';
      groups[key] = groups[key] || [];
      groups[key].push(t);
    });

    const sortedKeys = Object.keys(groups).sort((a, b) => {
      if (a === 'Unknown Date') return 1;
      if (b === 'Unknown Date') return -1;
      const dateA = parseRobustDate(groups[a][0]?.date);
      const dateB = parseRobustDate(groups[b][0]?.date);
      return (dateA?.getTime() || 0) - (dateB?.getTime() || 0);
    });

    return sortedKeys.reduce((acc: Record<string, Transaction[]>, key) => {
      acc[key] = groups[key].sort((a, b) => (parseRobustDate(a.date)?.getTime() || 0) - (parseRobustDate(b.date)?.getTime() || 0));
      return acc;
    }, {});
  }, [transactions, searchTerm]);

  const handleManualBalanceChange = (monthKey: string, field: 'opening' | 'closing', value: string) => {
    setManualBalances(prev => ({
      ...prev,
      [monthKey]: {
        ...prev[monthKey],
        [field]: value
      }
    }));
  };

  const getMonthReconciliation = (monthKey: string, txns: Transaction[]) => {
    const manual = manualBalances[monthKey];
    if (!manual || manual.opening === '' || manual.closing === '') return null;
    
    const opening = parseFloat(manual.opening) || 0;
    const closing = parseFloat(manual.closing) || 0;
    const manualActivity = closing - opening;
    const actualActivity = txns.reduce((sum, t) => sum + t.amount, 0);
    
    const variance = Math.abs(manualActivity - actualActivity);
    return {
      isMatched: variance < 0.01,
      variance,
      actualActivity
    };
  };

  const handleAddManualSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const finalAmount = newTx.type === 'DR' ? -Math.abs(newTx.amount) : Math.abs(newTx.amount);
    onAddTransaction({
      date: newTx.date,
      description: newTx.description,
      amount: finalAmount,
      category: '9999'
    });
    setNewTx({ ...newTx, description: '', amount: 0 });
    setShowAddForm(false);
  };

  const globalSum = transactions.reduce((sum, t) => sum + t.amount, 0);
  const globalDiff = (parseFloat(closingBalance) || 0) - (parseFloat(openingBalance) || 0) - globalSum;
  const isGlobalBalanced = Math.abs(globalDiff) < 0.01;

  return (
    <div className="flex flex-col h-full gap-4 animate-fade-in pb-20">
      {/* Summary Banner */}
      <div className="bg-indigo-900 rounded-xl p-4 flex items-center justify-between text-white shadow-lg">
        <div className="flex items-center gap-6">
          <div className="flex items-center gap-2">
            <List className="w-5 h-5 text-indigo-300" />
            <div>
              <p className="text-[10px] font-black uppercase text-indigo-300">Total Records</p>
              <p className="text-xl font-black">{transactions.length} items</p>
            </div>
          </div>
          <div className="h-8 w-px bg-white/10" />
          <div className="flex items-center gap-2">
            <Calculator className="w-5 h-5 text-indigo-300" />
            <div>
              <p className="text-[10px] font-black uppercase text-indigo-300">Sum Activity</p>
              <p className="text-xl font-black">{globalSum.toLocaleString(undefined, { minimumFractionDigits: 2 })}</p>
            </div>
          </div>
        </div>
        
        <div className="flex items-center gap-3">
          <button 
            onClick={() => setShowAddForm(true)}
            className="flex items-center gap-2 px-4 py-2 bg-white/10 hover:bg-white/20 rounded-lg text-sm font-bold border border-white/10 transition-colors"
          >
            <Plus className="w-4 h-4" /> Add Missing Transaction
          </button>
          {missingDates > 0 && (
            <div className="flex items-center gap-2 bg-red-500/20 px-3 py-1.5 rounded-lg border border-red-500/30">
              <AlertCircle className="w-4 h-4 text-red-400" />
              <span className="text-xs font-bold uppercase">{missingDates} Errors</span>
            </div>
          )}
        </div>
      </div>

      {/* Manual Add Modal */}
      {showAddForm && (
        <div className="fixed inset-0 z-[100] bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl shadow-2xl w-full max-w-lg overflow-hidden animate-scale-in">
            <div className="bg-indigo-600 p-4 flex justify-between items-center">
              <h3 className="text-white font-bold flex items-center gap-2"><Plus className="w-5 h-5" /> Add Manual Transaction</h3>
              <button onClick={() => setShowAddForm(false)} className="text-white/80 hover:text-white"><X className="w-5 h-5" /></button>
            </div>
            <form onSubmit={handleAddManualSubmit} className="p-6 space-y-4">
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-[10px] font-black text-gray-400 uppercase mb-1">Date</label>
                  <input type="date" value={newTx.date} onChange={e => setNewTx({...newTx, date: e.target.value})} className="w-full px-4 py-2 border rounded-lg outline-none focus:ring-2 focus:ring-indigo-500" required />
                </div>
                <div>
                  <label className="block text-[10px] font-black text-gray-400 uppercase mb-1">Type</label>
                  <select value={newTx.type} onChange={e => setNewTx({...newTx, type: e.target.value})} className="w-full px-4 py-2 border rounded-lg outline-none focus:ring-2 focus:ring-indigo-500">
                    <option value="DR">Debit (Money Out)</option>
                    <option value="CR">Credit (Money In)</option>
                  </select>
                </div>
              </div>
              <div>
                <label className="block text-[10px] font-black text-gray-400 uppercase mb-1">Description</label>
                <input type="text" value={newTx.description} onChange={e => setNewTx({...newTx, description: e.target.value})} placeholder="e.g. Missing HDFC Service Charge" className="w-full px-4 py-2 border rounded-lg outline-none focus:ring-2 focus:ring-indigo-500" required />
              </div>
              <div>
                <label className="block text-[10px] font-black text-gray-400 uppercase mb-1">Amount</label>
                <input type="number" step="0.01" value={newTx.amount} onChange={e => setNewTx({...newTx, amount: parseFloat(e.target.value)})} placeholder="0.00" className="w-full px-4 py-2 border rounded-lg outline-none focus:ring-2 focus:ring-indigo-500" required />
              </div>
              <div className="flex justify-end gap-3 pt-4">
                <button type="button" onClick={() => setShowAddForm(false)} className="px-4 py-2 border rounded-lg text-sm font-bold">Cancel</button>
                <button type="submit" className="px-6 py-2 bg-indigo-600 text-white rounded-lg text-sm font-bold hover:bg-indigo-700">Add Entry</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Global Header Dashboard */}
      <div className={`bg-white rounded-2xl shadow-sm border-2 p-5 flex flex-col lg:flex-row items-center justify-between gap-6 transition-all ${
        openingBalance && closingBalance ? (isGlobalBalanced ? 'border-green-200 bg-green-50/20' : 'border-red-200 bg-red-50/20') : 'border-indigo-100 bg-indigo-50/10'
      }`}>
        <div className="flex items-center gap-5">
          <div className="bg-indigo-600 p-3 rounded-xl text-white"><Globe className="w-6 h-6" /></div>
          <div><h3 className="text-[10px] font-black text-indigo-500 uppercase tracking-widest">Client Workspace</h3><p className="text-xl font-extrabold">{clientName}</p></div>
        </div>

        <div className="flex items-center gap-4">
          <div className="flex flex-col bg-white px-3 py-1 rounded-lg border border-gray-200 shadow-sm">
            <label className="text-[9px] font-black text-gray-400 uppercase">Statement Opening</label>
            <input type="number" step="0.01" value={openingBalance} onChange={(e) => setOpeningBalance(e.target.value)} className="w-24 text-sm font-mono focus:outline-none" />
          </div>
          <div className="flex flex-col bg-white px-3 py-1 rounded-lg border border-gray-200 shadow-sm">
            <label className="text-[9px] font-black text-gray-400 uppercase">Statement Closing</label>
            <input type="number" step="0.01" value={closingBalance} onChange={(e) => setClosingBalance(e.target.value)} className="w-24 text-sm font-mono focus:outline-none" />
          </div>
          <div className={`px-4 py-2 rounded-xl border-2 text-right min-w-[120px] ${isGlobalBalanced ? 'bg-green-50 border-green-200' : 'bg-red-50 border-red-200'}`}>
            <p className="text-[9px] font-black text-gray-400 uppercase">Recon Variance</p>
            <p className="font-mono text-lg font-black">{globalDiff.toFixed(2)}</p>
          </div>
        </div>
      </div>

      <div className="flex-1 overflow-auto custom-scrollbar flex flex-col gap-4">
        <div className="sticky top-0 z-20 bg-white p-3 rounded-xl border border-gray-200 flex items-center justify-between shadow-sm">
          <div className="relative w-64">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
            <input type="text" placeholder="Search entries..." value={searchTerm} onChange={(e) => setSearchTerm(e.target.value)} className="pl-9 pr-4 py-1.5 border border-gray-200 rounded-lg text-sm w-full outline-none focus:ring-1 focus:ring-indigo-500" />
          </div>
          <div className="flex items-center gap-4">
            <div className="flex items-center gap-1.5 text-[10px] text-gray-400 font-bold uppercase">
               <Info className="w-3 h-3" />
               Manual Monthly Reconciliation Enabled
            </div>
            <button onClick={() => setCollapsedMonths(new Set(collapsedMonths.size === 0 ? Object.keys(groupedData) : []))} className="text-xs font-bold text-gray-400 hover:text-indigo-600">
              {collapsedMonths.size === 0 ? 'Collapse All' : 'Expand All'}
            </button>
          </div>
        </div>

        {(Object.entries(groupedData) as [string, Transaction[]][]).map(([monthKey, txns]) => {
          const recon = getMonthReconciliation(monthKey, txns);
          const manual = manualBalances[monthKey] || { opening: '', closing: '' };
          
          return (
            <div key={monthKey} id={`month-${monthKey}`} className="bg-white rounded-xl border border-gray-200 overflow-hidden shadow-sm">
              <div 
                className={`p-3 flex items-center justify-between cursor-pointer border-b transition-colors ${
                  recon ? (recon.isMatched ? 'bg-green-50 border-green-100' : 'bg-red-50 border-red-100') : 'bg-gray-50 border-gray-100'
                }`} 
                onClick={() => {
                  const next = new Set(collapsedMonths);
                  if (next.has(monthKey)) next.delete(monthKey); else next.add(monthKey);
                  setCollapsedMonths(next);
                }}
              >
                <div className="flex items-center gap-3">
                  {collapsedMonths.has(monthKey) ? <ChevronRight className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-sm text-gray-800 uppercase tracking-tight">{monthKey}</span>
                    {recon?.isMatched && <CheckCircle2 className="w-4 h-4 text-green-600" />}
                    {recon && !recon.isMatched && <AlertCircle className="w-4 h-4 text-red-600" />}
                    <div className="text-[10px] text-gray-400 font-bold uppercase">({txns.length} txs)</div>
                  </div>
                </div>

                {/* Monthly Manual Reconciliation Inputs */}
                <div className="flex items-center gap-4 mr-2" onClick={(e) => e.stopPropagation()}>
                  <div className="flex flex-col bg-white px-2 py-1 rounded border border-gray-200 shadow-sm w-28">
                    <label className="text-[8px] font-black text-gray-400 uppercase">Opening</label>
                    <input 
                      type="number" 
                      step="0.01" 
                      placeholder="0.00"
                      value={manual.opening} 
                      onChange={(e) => handleManualBalanceChange(monthKey, 'opening', e.target.value)} 
                      className="text-xs font-mono focus:outline-none w-full" 
                    />
                  </div>
                  <div className="flex flex-col bg-white px-2 py-1 rounded border border-gray-200 shadow-sm w-28">
                    <label className="text-[8px] font-black text-gray-400 uppercase">Closing</label>
                    <input 
                      type="number" 
                      step="0.01" 
                      placeholder="0.00"
                      value={manual.closing} 
                      onChange={(e) => handleManualBalanceChange(monthKey, 'closing', e.target.value)} 
                      className="text-xs font-mono focus:outline-none w-full" 
                    />
                  </div>
                  
                  {recon && (
                    <div className={`flex flex-col px-2 py-1 rounded border w-24 text-right ${recon.isMatched ? 'bg-green-100 border-green-200 text-green-800' : 'bg-red-100 border-red-200 text-red-800'}`}>
                      <label className="text-[8px] font-black uppercase opacity-60">Variance</label>
                      <span className="text-[10px] font-mono font-bold">{recon.variance.toFixed(2)}</span>
                    </div>
                  )}
                </div>
              </div>
              
              {!collapsedMonths.has(monthKey) && (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-white border-b border-gray-100">
                      <tr>
                        <th className="px-6 py-2 font-bold text-gray-400 uppercase">Date</th>
                        <th className="px-6 py-2 font-bold text-gray-400 uppercase">Description</th>
                        <th className="px-6 py-2 font-bold text-gray-400 uppercase text-right">Debit</th>
                        <th className="px-6 py-2 font-bold text-gray-400 uppercase text-right">Credit</th>
                        <th className="px-6 py-2 font-bold text-gray-400 uppercase">CoA Category</th>
                        <th className="px-4 py-2 text-right"></th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-50">
                      {txns.map((t, idx) => (
                        <TransactionRow 
                          key={t.id} t={t} 
                          prevBalance={idx > 0 ? txns[idx-1].balance : undefined}
                          onUpdateTransaction={onUpdateTransaction} 
                          onManualCategorization={onManualCategorization} 
                          onDeleteTransaction={onDeleteTransaction} 
                        />
                      ))}
                    </tbody>
                    <tfoot className="bg-gray-50/50">
                      <tr>
                        <td colSpan={2} className="px-6 py-3 font-bold text-gray-500 uppercase text-[10px] text-right">Monthly Total Activity:</td>
                        <td colSpan={2} className={`px-6 py-3 font-mono font-black text-right text-sm ${recon?.actualActivity && recon.actualActivity >= 0 ? 'text-green-600' : 'text-red-600'}`}>
                          {txns.reduce((s, t) => s + t.amount, 0).toLocaleString(undefined, { minimumFractionDigits: 2 })}
                        </td>
                        <td colSpan={2}></td>
                      </tr>
                    </tfoot>
                  </table>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};
