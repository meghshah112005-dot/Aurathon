import React, { useState } from 'react';
import { Client } from '../types';
import { Building2, ArrowRight, ShieldCheck, Plus, X, Pencil, Trash2, AlertTriangle } from 'lucide-react';

interface ClientSelectorProps {
  clients: Client[];
  onSelect: (client: Client) => void;
  onAddClient: (name: string) => void;
  onEditClient: (id: string, name: string) => void;
  onDeleteClient: (id: string) => void;
}

export const ClientSelector: React.FC<ClientSelectorProps> = ({ clients, onSelect, onAddClient, onEditClient, onDeleteClient }) => {
  const [modalMode, setModalMode] = useState<'ADD' | 'EDIT' | 'DELETE' | null>(null);
  const [editingClient, setEditingClient] = useState<Client | null>(null);
  const [clientNameInput, setClientNameInput] = useState('');

  const openAddModal = () => {
    setModalMode('ADD');
    setClientNameInput('');
    setEditingClient(null);
  };

  const openEditModal = (client: Client, e: React.MouseEvent) => {
    e.stopPropagation();
    e.preventDefault();
    setModalMode('EDIT');
    setEditingClient(client);
    setClientNameInput(client.name);
  };

  const openDeleteModal = (client: Client, e: React.MouseEvent) => {
    e.stopPropagation();
    e.preventDefault();
    setModalMode('DELETE');
    setEditingClient(client);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    
    if (modalMode === 'DELETE' && editingClient) {
      onDeleteClient(editingClient.id);
      setModalMode(null);
      setEditingClient(null);
      return;
    }

    if (clientNameInput.trim()) {
      if (modalMode === 'ADD') {
        onAddClient(clientNameInput.trim());
      } else if (modalMode === 'EDIT' && editingClient) {
        onEditClient(editingClient.id, clientNameInput.trim());
      }
      setModalMode(null);
      setClientNameInput('');
      setEditingClient(null);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col items-center justify-center p-6 animate-fade-in relative">
      
      {/* Modal for Add/Edit/Delete */}
      {modalMode && (
        <div 
          className="absolute inset-0 z-50 bg-black/30 backdrop-blur-sm flex items-center justify-center p-4"
          onClick={() => setModalMode(null)}
        >
          <div 
            className="bg-white rounded-xl shadow-xl w-full max-w-md p-6 animate-scale-in"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex justify-between items-center mb-6">
              <h3 className="text-xl font-bold text-gray-900">
                {modalMode === 'ADD' ? 'Add New Client' : modalMode === 'EDIT' ? 'Edit Client' : 'Delete Client'}
              </h3>
              <button 
                type="button"
                onClick={() => setModalMode(null)} 
                className="text-gray-400 hover:text-gray-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            
            {modalMode === 'DELETE' && editingClient ? (
              <div className="text-center">
                <div className="w-12 h-12 bg-red-100 rounded-full flex items-center justify-center mx-auto mb-4">
                  <AlertTriangle className="w-6 h-6 text-red-600" />
                </div>
                <h4 className="text-lg font-semibold text-gray-900 mb-2">Are you sure?</h4>
                <p className="text-gray-500 text-sm mb-6">
                  You are about to delete <strong>{editingClient.name}</strong>. This will permanently remove the client workspace and all associated custom rules.
                </p>
                <div className="flex justify-end space-x-3">
                  <button
                    type="button"
                    onClick={() => setModalMode(null)}
                    className="px-4 py-2 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50 text-sm font-medium"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={handleSubmit}
                    className="px-4 py-2 bg-red-600 text-white rounded-lg hover:bg-red-700 text-sm font-medium"
                  >
                    Yes, Delete Client
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={handleSubmit}>
                <div className="mb-6">
                  <label className="block text-sm font-medium text-gray-700 mb-2">Client / Entity Name</label>
                  <input
                    type="text"
                    value={clientNameInput}
                    onChange={(e) => setClientNameInput(e.target.value)}
                    placeholder="e.g. Acme Corp Holdings"
                    className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none"
                    autoFocus
                  />
                </div>
                <div className="flex justify-end space-x-3">
                  <button
                    type="button"
                    onClick={() => setModalMode(null)}
                    className="px-4 py-2 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50 text-sm font-medium"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={!clientNameInput.trim()}
                    className="px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 text-sm font-medium disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    {modalMode === 'ADD' ? 'Create Client' : 'Save Changes'}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}

      <div className="mb-12 text-center">
        <div className="inline-flex items-center justify-center p-3 bg-indigo-600 rounded-xl shadow-lg mb-6">
          <ShieldCheck className="w-8 h-8 text-white" />
        </div>
        <h1 className="text-4xl font-bold text-gray-900 mb-4">AutoLedger AI</h1>
        <p className="text-lg text-gray-500 max-w-md mx-auto">
          Select a client workspace to begin. Unique classification rules will be loaded for each entity.
        </p>
      </div>
      
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6 max-w-5xl w-full">
        {/* Client List */}
        {clients.map(client => (
          <div
            key={client.id}
            onClick={() => onSelect(client)}
            className="group relative bg-white p-8 rounded-2xl shadow-sm border border-gray-200 hover:border-indigo-500 hover:shadow-xl hover:-translate-y-1 transition-all duration-300 text-left cursor-pointer"
          >
            {/* Edit/Delete Actions - Visible on Hover */}
            <div className="absolute top-4 right-4 flex space-x-1 opacity-0 group-hover:opacity-100 transition-opacity z-20">
              <button 
                type="button"
                onClick={(e) => openEditModal(client, e)}
                className="p-2 text-gray-400 hover:text-indigo-600 hover:bg-indigo-50 rounded-full transition-colors"
                title="Edit Client Name"
              >
                <Pencil className="w-4 h-4 pointer-events-none" />
              </button>
              <button 
                type="button"
                onClick={(e) => openDeleteModal(client, e)}
                className="p-2 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded-full transition-colors"
                title="Delete Client"
              >
                <Trash2 className="w-4 h-4 pointer-events-none" />
              </button>
            </div>
            
            <div className="w-14 h-14 bg-indigo-50 rounded-2xl flex items-center justify-center mb-6 group-hover:bg-indigo-600 transition-colors duration-300">
              <Building2 className="w-7 h-7 text-indigo-600 group-hover:text-white transition-colors duration-300" />
            </div>
            
            <h3 className="text-xl font-bold text-gray-900 mb-2 truncate pr-8">{client.name}</h3>
            <div className="flex items-center space-x-2">
              <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-gray-100 text-gray-800">
                {client.rules.length} Custom Rules
              </span>
              <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-green-100 text-green-800">
                Active
              </span>
            </div>
          </div>
        ))}

        {/* Add New Client Card */}
        <button
          type="button"
          onClick={openAddModal}
          className="group relative bg-gray-50 p-8 rounded-2xl border-2 border-dashed border-gray-300 hover:border-indigo-400 hover:bg-indigo-50/30 transition-all duration-300 text-left flex flex-col items-center justify-center min-h-[220px]"
        >
          <div className="w-14 h-14 bg-white rounded-full flex items-center justify-center mb-4 shadow-sm group-hover:scale-110 transition-transform duration-300">
            <Plus className="w-6 h-6 text-gray-400 group-hover:text-indigo-500" />
          </div>
          <h3 className="text-lg font-bold text-gray-500 group-hover:text-indigo-600 transition-colors">Add New Client</h3>
        </button>
      </div>
      
      <div className="mt-12 text-sm text-gray-400">
        &copy; {new Date().getFullYear()} Internal Accounting Systems
      </div>
    </div>
  );
};