import React, { useState } from 'react';
import { Rule, ChartOfAccount } from '../types';
import { CHART_OF_ACCOUNTS } from '../constants';
import { Trash2, Plus, Zap, Globe, Briefcase } from 'lucide-react';

interface RuleManagerProps {
  rules: Rule[];
  clientName: string;
  onAddRule: (rule: Omit<Rule, 'id'>) => void;
  onDeleteRule: (id: string) => void;
  onToggleRule: (id: string) => void;
}

export const RuleManager: React.FC<RuleManagerProps> = ({ rules, clientName, onAddRule, onDeleteRule, onToggleRule }) => {
  const [newKeyword, setNewKeyword] = useState('');
  const [newCategory, setNewCategory] = useState(CHART_OF_ACCOUNTS[0].code);

  const globalRules = rules.filter(r => r.type === 'GLOBAL');
  const clientRules = rules.filter(r => r.type === 'CLIENT');

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (newKeyword && newCategory) {
      onAddRule({
        keyword: newKeyword,
        targetCategory: newCategory,
        active: true,
        type: 'CLIENT'
      });
      setNewKeyword('');
    }
  };

  const RuleTable = ({ rules, isEditable, title, icon: Icon, description }: { rules: Rule[], isEditable: boolean, title: string, icon: any, description: string }) => (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 overflow-hidden mb-8">
      <div className="p-6 border-b border-gray-100 bg-gray-50/50">
        <div className="flex items-center space-x-2 mb-1">
          <Icon className={`w-5 h-5 ${isEditable ? 'text-indigo-500' : 'text-gray-400'}`} />
          <h3 className="text-lg font-bold text-gray-800">{title}</h3>
        </div>
        <p className="text-sm text-gray-500">{description}</p>
      </div>
      
      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-gray-200">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider w-24">Status</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Keyword</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Target Category</th>
              {isEditable && <th className="px-6 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider w-24">Actions</th>}
            </tr>
          </thead>
          <tbody className="bg-white divide-y divide-gray-200">
            {rules.length === 0 ? (
              <tr>
                <td colSpan={isEditable ? 4 : 3} className="px-6 py-8 text-center text-gray-400 text-sm italic">
                  No rules defined.
                </td>
              </tr>
            ) : (
              rules.map((rule) => {
                const categoryName = CHART_OF_ACCOUNTS.find(c => c.code === rule.targetCategory)?.name;
                return (
                  <tr key={rule.id}>
                    <td className="px-6 py-4 whitespace-nowrap">
                      {isEditable ? (
                        <button
                          onClick={() => onToggleRule(rule.id)}
                          className={`relative inline-flex h-6 w-11 flex-shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none ${
                            rule.active ? 'bg-green-500' : 'bg-gray-200'
                          }`}
                        >
                          <span
                            className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow ring-0 transition duration-200 ease-in-out ${
                              rule.active ? 'translate-x-5' : 'translate-x-0'
                            }`}
                          />
                        </button>
                      ) : (
                        <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-gray-100 text-gray-600">
                          Enforced
                        </span>
                      )}
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap text-sm font-mono text-gray-900">{rule.keyword}</td>
                    <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">
                      <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-blue-100 text-blue-800">
                        {rule.targetCategory}
                      </span>
                      <span className="ml-2">{categoryName}</span>
                    </td>
                    {isEditable && (
                      <td className="px-6 py-4 whitespace-nowrap text-right text-sm font-medium">
                        <button
                          onClick={() => onDeleteRule(rule.id)}
                          className="text-red-600 hover:text-red-900 transition-colors p-2 hover:bg-red-50 rounded-full"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </td>
                    )}
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
        <h3 className="text-lg font-bold text-gray-800 mb-2 flex items-center">
          <Zap className="w-5 h-5 text-amber-500 mr-2" />
          Add Client Rule ({clientName})
        </h3>
        <p className="text-sm text-gray-500 mb-6">
          Define overrides specific to <strong>{clientName}</strong>. These take precedence over Global rules and AI predictions.
        </p>

        <form onSubmit={handleSubmit} className="flex flex-col md:flex-row gap-4 items-end bg-gray-50 p-4 rounded-lg border border-gray-100">
          <div className="flex-1 w-full">
            <label className="block text-xs font-medium text-gray-700 mb-1">Keyword Match (Contains)</label>
            <input
              type="text"
              value={newKeyword}
              onChange={(e) => setNewKeyword(e.target.value.toUpperCase())}
              placeholder="e.g. AMAZON WEB SERVICES"
              className="w-full px-4 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 uppercase"
              required
            />
          </div>
          <div className="w-full md:w-64">
            <label className="block text-xs font-medium text-gray-700 mb-1">Target Category</label>
            <select
              value={newCategory}
              onChange={(e) => setNewCategory(e.target.value)}
              className="w-full px-4 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
            >
              {CHART_OF_ACCOUNTS.map(c => (
                <option key={c.code} value={c.code}>{c.code} - {c.name}</option>
              ))}
            </select>
          </div>
          <button
            type="submit"
            className="w-full md:w-auto px-6 py-2 bg-gray-900 text-white rounded-lg hover:bg-gray-800 text-sm font-medium transition-colors flex items-center justify-center"
          >
            <Plus className="w-4 h-4 mr-2" />
            Add Rule
          </button>
        </form>
      </div>

      <RuleTable 
        rules={clientRules} 
        isEditable={true} 
        title={`Client Rules - ${clientName}`} 
        icon={Briefcase}
        description="Custom rules applied only to this client's statements. High priority."
      />

      <RuleTable 
        rules={globalRules} 
        isEditable={false} 
        title="Global Common Rules" 
        icon={Globe}
        description="Standard rules applied to all clients. Lower priority than client rules."
      />
    </div>
  );
};
