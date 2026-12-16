import { Client } from '../types';
import { MOCK_CLIENTS } from '../constants';

const STORAGE_KEY = 'autoledger_clients_v1';

export const loadClients = (): Client[] => {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored) {
      return JSON.parse(stored);
    }
  } catch (error) {
    console.error("Failed to load clients from storage", error);
  }
  // Fallback to initial mock data if storage is empty
  return MOCK_CLIENTS;
};

export const saveClients = (clients: Client[]) => {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(clients));
  } catch (error) {
    console.error("Failed to save clients to storage", error);
  }
};
