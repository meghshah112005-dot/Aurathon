import React from 'react';
import { Tooltip, ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid } from 'recharts';
import { DashboardMetrics, Transaction } from '../types';

interface DashboardProps {
  metrics: DashboardMetrics;
  transactions: Transaction[];
}

export const Dashboard: React.FC<DashboardProps> = ({ metrics, transactions }) => {
  
  // Distribution of confidence scores
  const confidenceData = [
    { range: '90-100%', count: transactions.filter(t => t.confidence >= 90).length },
    { range: '80-89%', count: transactions.filter(t => t.confidence >= 80 && t.confidence < 90).length },
    { range: '70-79%', count: transactions.filter(t => t.confidence >= 70 && t.confidence < 80).length },
    { range: '< 70%', count: transactions.filter(t => t.confidence < 70).length },
  ];

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="bg-white p-6 rounded-xl shadow-sm border border-gray-100">
          <p className="text-sm text-gray-500 font-medium">Total Transactions</p>
          <h3 className="text-3xl font-bold text-gray-800 mt-2">{metrics.totalTransactions}</h3>
        </div>
        <div className="bg-white p-6 rounded-xl shadow-sm border border-gray-100">
          <p className="text-sm text-gray-500 font-medium">Avg AI Confidence</p>
          <h3 className="text-3xl font-bold text-blue-600 mt-2">{Math.round(metrics.avgConfidence)}%</h3>
        </div>
      </div>

      <div className="bg-white p-6 rounded-xl shadow-sm border border-gray-100 h-[400px]">
        <h4 className="text-lg font-semibold text-gray-800 mb-4">AI Confidence Distribution</h4>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={confidenceData} margin={{ top: 20, right: 30, left: 20, bottom: 5 }}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="range" axisLine={false} tickLine={false} />
            <YAxis axisLine={false} tickLine={false} />
            <Tooltip cursor={{ fill: '#f3f4f6' }} />
            <Bar dataKey="count" fill="#4f46e5" radius={[4, 4, 0, 0]} barSize={40} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};
