
import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App.tsx';

console.log('AutoLedger AI: Initializing application...');

const rootElement = document.getElementById('root');
if (!rootElement) {
  console.error("AutoLedger AI: Could not find root element to mount to");
  throw new Error("Could not find root element to mount to");
}

try {
  const root = ReactDOM.createRoot(rootElement);
  root.render(
    <React.StrictMode>
      <App />
    </React.StrictMode>
  );
  console.log('AutoLedger AI: App rendered successfully.');
} catch (error) {
  console.error('AutoLedger AI: Failed to render app', error);
}
