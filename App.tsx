
import React, { useState, useEffect, useMemo } from 'react';
import { UploadCloud, CheckSquare, Settings as SettingsIcon, LogOut, Download, Menu, ShieldCheck, X, AlertCircle } from 'lucide-react';
import { UploadSection } from './components/UploadSection.tsx';
import { ReviewTable } from './components/ReviewTable.tsx';
import { RuleManager } from './components/RuleManager.tsx';
import { ClientSelector } from './components/ClientSelector.tsx';
import { Transaction, Rule, ViewState, Client, TransactionSource } from './types.ts';
import { COMMON_RULES } from './constants.ts';
// Fixed: Added missing parseRobustDate import
import { applyHybridLogic, generateStrictCSV, downloadCSV, validateTransactions, parseRobustDate } from './services/utils.ts';
import { loadClients, saveClients } from './services/storageService.ts';

const App: React.FC = () => {
  const [view, setView] = useState<ViewState>('client-select');
  
  const [allClients, setAllClients] = useState<Client[]>([]);
  const [selectedClient, setSelectedClient] = useState<Client | null>(null);
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [detectedLanguage, setDetectedLanguage] = useState<string>('English');
  
  const currentRules = useMemo(() => {
    if (!selectedClient) return COMMON_RULES;
    return [...selectedClient.rules, ...COMMON_RULES];
  }, [selectedClient, allClients]);

  const [openingBalance, setOpeningBalance] = useState<string>('');
  const [closingBalance, setClosingBalance] = useState<string>('');
  const [reconciliationAck, setReconciliationAck] = useState(false);
  const [showExportModal, setShowExportModal] = useState(false);
  const [bankCode, setBankCode] = useState('');
  
  const [isProcessing, setIsProcessing] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);

  useEffect(() => {
    const loadedClients = loadClients();
    setAllClients(loadedClients);
  }, []);

  useEffect(() => {
    if (!selectedClient && view !== 'client-select') {
      setView('client-select');
    }
  }, [selectedClient, view]);

  useEffect(() => {
    if (transactions.length > 0) {
      const refreshed = applyHybridLogic(transactions, currentRules);
      setTransactions(refreshed);
    }
  }, [currentRules]);

  const handleSelectClient = (client: Client) => {
    setSelectedClient(client);
    setView('upload');
    setTransactions([]);
    setDetectedLanguage('English');
    setOpeningBalance('');
    setClosingBalance('');
    setReconciliationAck(false);
    setBankCode('');
    setShowExportModal(false);
  };

  const handleAddNewClient = (name: string) => {
    const newClient: Client = { id: `c-${Date.now()}`, name: name, rules: [] };
    const updatedClients = [...allClients, newClient];
    setAllClients(updatedClients);
    saveClients(updatedClients);
  };

  const handleEditClient = (id: string, newName: string) => {
    const updatedClients = allClients.map(c => c.id === id ? { ...c, name: newName } : c);
    setAllClients(updatedClients);
    saveClients(updatedClients);
  };

  const handleDeleteClient = (id: string) => {
    const updatedClients = allClients.filter(c => c.id !== id);
    setAllClients(updatedClients);
    saveClients(updatedClients);
  };

  const handleSignOut = () => {
    setSelectedClient(null);
    setTransactions([]);
    setView('client-select');
    setSidebarOpen(false);
  };

  const updateTransactionsWithValidation = (newTransactions: Transaction[]) => {
    const validated = validateTransactions(newTransactions);
    setTransactions(validated);
  };

  const handleProcessingComplete = (data: any) => {
    if (data && data.transactions) {
      if (data.detectedLanguage) setDetectedLanguage(data.detectedLanguage);
      const txsWithAiStorage = data.transactions.map((t: any) => ({
        ...t,
        aiCategory: t.categoryCode
      }));
      const processed = applyHybridLogic(txsWithAiStorage, currentRules);
      setTransactions(processed);
      setView('review');
    }
  };

  const handleUpdateTransaction = (id: string, updates: Partial<Transaction>) => {
    const updated = transactions.map(t => t.id === id ? { ...t, ...updates } : t);
    updateTransactionsWithValidation(updated);
  };

  const handleDeleteTransaction = (id: string) => {
    const updated = transactions.filter(t => t.id !== id);
    updateTransactionsWithValidation(updated);
  };

  const handleAddManualTransaction = (data: { date: string; description: string; amount: number; category: string }) => {
    const newTx: Transaction = {
        id: `manual-${Date.now()}`,
        date: data.date,
        originalDescription: data.description,
        cleanDescription: data.description, 
        amount: data.amount,
        currency: transactions[0]?.currency || 'USD',
        category: data.category,
        confidence: 100,
        source: TransactionSource.MANUAL_OVERRIDE,
        isDuplicate: false
    };
    const updated = [...transactions, newTx];
    updateTransactionsWithValidation(updated);
  };

  const updateClientRules = (clientId: string, newRules: Rule[]) => {
    const updatedClients = allClients.map(c => c.id === clientId ? { ...c, rules: newRules } : c);
    setAllClients(updatedClients);
    saveClients(updatedClients);
    if (selectedClient?.id === clientId) {
      const fresh = updatedClients.find(c => c.id === clientId);
      if (fresh) setSelectedClient(fresh);
    }
  };

  const handleManualCategorization = (id: string, newCategory: string) => {
    if (!selectedClient) return;
    const transaction = transactions.find(t => t.id === id);
    if (!transaction) return;
    const keyword = (transaction.cleanDescription && transaction.cleanDescription.length > 2) 
      ? transaction.cleanDescription 
      : transaction.originalDescription;
    if (!keyword) return;
    const normalizedKeyword = keyword.trim().toUpperCase();
    const ruleExists = selectedClient.rules.some(r => r.keyword === normalizedKeyword);
    if (!ruleExists) {
      const newRule: Rule = { id: `rule-${Date.now()}`, keyword: normalizedKeyword, targetCategory: newCategory, active: true, type: 'CLIENT' };
      const newClientRules = [newRule, ...selectedClient.rules];
      updateClientRules(selectedClient.id, newClientRules);
    }
    const updatedTransactions = transactions.map(t => {
      if (t.id === id) {
        return { ...t, category: newCategory, source: TransactionSource.MANUAL_OVERRIDE };
      }
      return t;
    });
    setTransactions(updatedTransactions);
  };

  const getReconciliationStatus = () => {
    if (openingBalance === '' || closingBalance === '') return 'INCOMPLETE';
    const start = parseFloat(openingBalance);
    const end = parseFloat(closingBalance);
    const statementDiff = end - start;
    const appDiff = transactions.reduce((sum, t) => sum + t.amount, 0);
    if (Math.abs(statementDiff - appDiff) < 0.01) return 'MATCHED';
    return 'ERROR';
  };

  const handleExportClick = () => {
    // Open modal directly to avoid UI blocking, let user decide based on visibility
    setShowExportModal(true);
  };

  const executeExport = (e: React.FormEvent) => {
    e.preventDefault();
    if (!bankCode.trim()) return;
    
    // Sort transactions chronologically before export
    // Fixed: parseRobustDate is now imported correctly
    const sorted = [...transactions].sort((a, b) => {
      const dateA = parseRobustDate(a.date)?.getTime() || 0;
      const dateB = parseRobustDate(b.date)?.getTime() || 0;
      return dateA - dateB;
    });
    
    const csv = generateStrictCSV(sorted, bankCode.trim());
    const dateStr = new Date().toISOString().slice(0, 10);
    const clientStr = selectedClient ? selectedClient.name.replace(/[^a-z0-9]/gi, '_').toLowerCase() : 'export';
    downloadCSV(csv, `AutoLedger_${clientStr}_${dateStr}.csv`);
    setShowExportModal(false);
  };

  const handleAddRule = (newRule: Omit<Rule, 'id'>) => {
    if (!selectedClient) return;
    const rule: Rule = { ...newRule, id: Date.now().toString(), type: 'CLIENT' };
    const updatedClientRules = [rule, ...selectedClient.rules];
    updateClientRules(selectedClient.id, updatedClientRules);
  };

  const handleDeleteRule = (id: string) => {
    if (!selectedClient) return;
    const updatedClientRules = selectedClient.rules.filter(r => r.id !== id);
    updateClientRules(selectedClient.id, updatedClientRules);
  };

  const handleToggleRule = (id: string) => {
    if (!selectedClient) return;
    const updatedClientRules = selectedClient.rules.map(r => r.id === id ? { ...r, active: !r.active } : r);
    updateClientRules(selectedClient.id, updatedClientRules);
  };

  const NavItem = ({ id, icon: Icon, label, disabled = false }: { id: ViewState, icon: any, label: string, disabled?: boolean }) => (
    <button
      onClick={() => { if (!disabled) { setView(id); setSidebarOpen(false); } }}
      disabled={disabled}
      className={`w-full flex items-center space-x-3 px-4 py-3 rounded-lg transition-colors ${
        view === id ? 'bg-indigo-600 text-white shadow-md' : disabled ? 'text-gray-300 cursor-not-allowed' : 'text-gray-400 hover:bg-gray-800 hover:text-white'
      }`}
    >
      <Icon className="w-5 h-5" />
      <span className="font-medium">{label}</span>
    </button>
  );

  if (view === 'client-select' || !selectedClient) {
    return (
      <ClientSelector 
        clients={allClients} onSelect={handleSelectClient} onAddClient={handleAddNewClient} onEditClient={handleEditClient} onDeleteClient={handleDeleteClient}
      />
    );
  }

  const integrityCount = transactions.filter(t => (t.qualityIssues && t.qualityIssues.length > 0)).length;

  return (
    <div className="min-h-screen flex bg-gray-50 text-gray-900">
      {showExportModal && (
        <div className="fixed inset-0 z-[120] bg-black/50 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md overflow-hidden animate-scale-in">
            <div className="bg-indigo-600 p-4 flex justify-between items-center">
              <h3 className="text-lg font-bold text-white flex items-center">
                <Download className="w-5 h-5 mr-2" /> Generate CSV Export
              </h3>
              <button onClick={() => setShowExportModal(false)} className="text-white/80 hover:text-white"><X className="w-5 h-5" /></button>
            </div>
            <div className="p-6">
              <div className="mb-4 bg-amber-50 p-3 rounded border border-amber-200 text-xs text-amber-800">
                <strong>Note:</strong> Transactions will be sorted by date automatically in the final CSV.
              </div>
              <p className="text-sm text-gray-500 mb-6">Enter Bank Code for Batch Identifier.</p>
              <form onSubmit={executeExport}>
                <div className="mb-6">
                  <label className="block text-sm font-medium text-gray-700 mb-2">Bank Code</label>
                  <input type="text" value={bankCode} onChange={(e) => setBankCode(e.target.value.toUpperCase())} placeholder="e.g. HDFC01" className="w-full px-4 py-3 border border-gray-300 rounded-lg outline-none uppercase font-mono focus:ring-2 focus:ring-indigo-500" autoFocus required />
                </div>
                <div className="flex justify-end space-x-3">
                  <button type="button" onClick={() => setShowExportModal(false)} className="px-4 py-2 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50 text-sm font-medium">Cancel</button>
                  <button type="submit" className="px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 text-sm font-medium">Download CSV</button>
                </div>
              </form>
            </div>
          </div>
        </div>
      )}

      <aside className={`fixed inset-y-0 left-0 z-50 w-64 bg-gray-900 transform ${sidebarOpen ? 'translate-x-0' : '-translate-x-full'} md:relative md:translate-x-0 transition-transform duration-200 ease-in-out`}>
        <div className="h-full flex flex-col p-6">
          <div className="flex items-center space-x-3 mb-10 text-white">
            <div className="bg-indigo-500 p-2 rounded-lg"><ShieldCheck className="w-6 h-6" /></div>
            <span className="text-xl font-bold tracking-tight">AutoLedger AI</span>
          </div>
          <div className="mb-6 px-4 py-3 bg-gray-800 rounded-xl border border-gray-700">
            <p className="text-xs text-gray-400 uppercase tracking-wider mb-1">Client Workspace</p>
            <p className="text-sm font-bold text-white truncate">{selectedClient.name}</p>
          </div>
          <nav className="flex-1 space-y-2">
            <NavItem id="upload" icon={UploadCloud} label="Extraction Phase" />
            <NavItem id="review" icon={CheckSquare} label="Final Review & Export" disabled={transactions.length === 0} />
            <NavItem id="rules" icon={SettingsIcon} label="Classification Rules" />
          </nav>
          <div className="pt-6 border-t border-gray-800">
            <button onClick={handleSignOut} className="w-full flex items-center space-x-3 px-4 py-3 text-gray-400 hover:text-white transition-colors">
              <LogOut className="w-5 h-5" /> <span className="font-medium">Switch Client</span>
            </button>
          </div>
        </div>
      </aside>

      {sidebarOpen && <div className="fixed inset-0 bg-black/50 z-40 md:hidden" onClick={() => setSidebarOpen(false)} />}

      <main className="flex-1 flex flex-col min-h-screen overflow-hidden">
        <header className="h-16 bg-white border-b border-gray-200 flex items-center justify-between px-6 shadow-sm z-30">
          <button className="md:hidden text-gray-500 hover:text-gray-700" onClick={() => setSidebarOpen(true)}><Menu className="w-6 h-6" /></button>
          <div className="flex-1 flex justify-end items-center space-x-4">
            {transactions.length > 0 && (
              <button 
                onClick={handleExportClick} 
                className={`flex items-center space-x-2 px-4 py-2 border rounded-lg transition-all text-sm font-medium ${
                  integrityCount > 0 
                  ? 'bg-amber-50 border-amber-300 text-amber-700 hover:bg-amber-100 shadow-sm' 
                  : 'bg-white border-gray-300 text-gray-700 hover:bg-gray-50'
                }`}
              >
                <Download className="w-4 h-4" /> 
                <span>Generate CSV</span>
                {integrityCount > 0 && (
                  <span className="ml-1 bg-amber-600 text-white text-[9px] px-1.5 py-0.5 rounded-full font-black animate-pulse">
                    {integrityCount} ERR
                  </span>
                )}
              </button>
            )}
            <div className="flex items-center space-x-2 text-sm">
              <span className="w-8 h-8 rounded-full bg-indigo-100 text-indigo-700 flex items-center justify-center font-bold">{selectedClient.name.substring(0, 2).toUpperCase()}</span>
              <span className="hidden sm:inline font-medium text-gray-700">Staff Member</span>
            </div>
          </div>
        </header>

        <div className="flex-1 overflow-auto p-6 relative">
          {view === 'upload' && <UploadSection onProcessingComplete={handleProcessingComplete} isProcessing={isProcessing} setIsProcessing={setIsProcessing} />}
          {view === 'review' && transactions.length > 0 && (
            <ReviewTable 
              transactions={transactions} onUpdateTransaction={handleUpdateTransaction} onManualCategorization={handleManualCategorization} onDeleteTransaction={handleDeleteTransaction} onAddTransaction={handleAddManualTransaction} onAddRule={handleAddRule} clientName={selectedClient.name} openingBalance={openingBalance} closingBalance={closingBalance} setOpeningBalance={setOpeningBalance} setClosingBalance={setClosingBalance} reconciliationAck={reconciliationAck} setReconciliationAck={setReconciliationAck} detectedLanguage={detectedLanguage}
            />
          )}
          {view === 'rules' && <RuleManager rules={currentRules} clientName={selectedClient.name} onAddRule={handleAddRule} onDeleteRule={handleDeleteRule} onToggleRule={handleToggleRule} />}
        </div>
      </main>
    </div>
  );
};

export default App;
