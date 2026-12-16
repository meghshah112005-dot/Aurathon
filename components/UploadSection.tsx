
import React, { useCallback, useState } from 'react';
import { Upload, FileText, AlertCircle, Loader2, Lock, Unlock, Image as ImageIcon, Cpu, Zap, Info, Clock, Map } from 'lucide-react';
import { processDocument } from '../services/geminiService';
import { optimizeImage, splitPdfIntoChunks, fileToBase64 } from '../services/utils';

interface UploadSectionProps {
  onProcessingComplete: (data: any) => void;
  isProcessing: boolean;
  setIsProcessing: (val: boolean) => void;
}

const AVAILABLE_MODELS = [
  { id: 'gemini-3-flash-preview', name: 'Gemini 3.0 Flash (Recommended)', icon: Zap, limit: '15 RPM' },
  { id: 'gemini-3-pro-preview', name: 'Gemini 3.0 Pro (High Precision)', icon: Cpu, limit: '2 RPM' },
];

const PAGES_PER_BATCH = 3; 
const BATCH_COOLDOWN_MS = 2500;

const sleep = (ms: number) => new Promise(resolve => setTimeout(resolve, ms));

export const UploadSection: React.FC<UploadSectionProps> = ({ onProcessingComplete, isProcessing, setIsProcessing }) => {
  const [dragActive, setDragActive] = useState(false);
  const [error, setError] = useState<{title: string, msg: string, type: 'quota' | 'general' | 'password'} | null>(null);
  const [progress, setProgress] = useState<{ current: number, total: number, phase: string } | null>(null);
  const [selectedModel, setSelectedModel] = useState<string>(AVAILABLE_MODELS[0].id);
  const [showPasswordPrompt, setShowPasswordPrompt] = useState(false);
  const [passwordInput, setPasswordInput] = useState('');
  const [cachedFile, setCachedFile] = useState<{ base64: string, type: string } | null>(null);

  const isProSelected = selectedModel === 'gemini-3-pro-preview';

  const startProcessing = async (base64: string, type: string, password?: string) => {
    setIsProcessing(true);
    setError(null);
    setProgress({ current: 0, total: 1, phase: 'Initializing...' });

    try {
      let allTransactions: any[] = [];
      let detectedLanguage = 'English';
      let layoutContext = '';

      if (type === 'application/pdf') {
        setProgress({ current: 0, total: 1, phase: 'Segmenting large document...' });
        const chunks = await splitPdfIntoChunks(base64, PAGES_PER_BATCH, password);
        setProgress({ current: 0, total: chunks.length, phase: 'Learning table layout...' });

        for (let i = 0; i < chunks.length; i++) {
          setProgress({ 
            current: i + 1, 
            total: chunks.length, 
            phase: i === 0 ? 'Analyzing headers & layout...' : `Processing Segment ${i+1} of ${chunks.length}...` 
          });
          
          const result = await processDocument(chunks[i], type, selectedModel, password, layoutContext);
          
          // Capture the layout context from the first chunk to guide the rest
          if (i === 0 && result.columnLayoutDescription) {
            layoutContext = result.columnLayoutDescription;
          }

          if (result.transactions && Array.isArray(result.transactions)) {
            allTransactions = [...allTransactions, ...result.transactions];
          }
          if (result.detectedLanguage && detectedLanguage === 'English') {
            detectedLanguage = result.detectedLanguage;
          }

          if (i < chunks.length - 1) {
            await sleep(isProSelected ? 5000 : BATCH_COOLDOWN_MS);
          }
        }
      } else {
        const result = await processDocument(base64, type, selectedModel);
        allTransactions = result.transactions || [];
        detectedLanguage = result.detectedLanguage || 'English';
      }

      if (allTransactions.length === 0) throw new Error("No transactions found.");

      onProcessingComplete({ transactions: allTransactions, detectedLanguage });
      setShowPasswordPrompt(false);
      setPasswordInput('');
    } catch (err: any) {
      if (err.message === 'PASSWORD_REQUIRED') {
        setShowPasswordPrompt(true);
        setError(null);
      } else {
        setError({
          title: 'Extraction Failed',
          msg: err.message || 'Failed to process document.',
          type: err.message?.includes('429') ? 'quota' : 'general'
        });
      }
    } finally {
      setIsProcessing(false);
      setProgress(null);
    }
  };

  const handleFile = async (file: File) => {
    const validTypes = ['application/pdf', 'image/jpeg', 'image/png', 'image/webp'];
    if (!validTypes.includes(file.type)) return;
    setError(null);
    setShowPasswordPrompt(false);
    let base64 = file.type.startsWith('image/') ? await optimizeImage(file) : await fileToBase64(file);
    setCachedFile({ base64, type: file.type }); 
    await startProcessing(base64, file.type);
  };

  const handlePasswordRetry = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!cachedFile || !passwordInput) return;
    await startProcessing(cachedFile.base64, cachedFile.type, passwordInput);
  };

  return (
    <div className="flex flex-col items-center justify-center h-[600px] animate-fade-in relative">
      {showPasswordPrompt && (
        <div className="absolute inset-0 z-20 bg-white/80 backdrop-blur-sm flex items-center justify-center rounded-2xl">
          <div className="bg-white p-8 rounded-xl shadow-xl border border-gray-200 max-w-sm w-full animate-scale-in text-center">
            <Lock className="w-12 h-12 text-amber-600 mb-4 mx-auto" />
            <h3 className="text-xl font-bold mb-2">Password Required</h3>
            <p className="text-sm text-gray-500 mb-6">Statement is encrypted. Enter password to unlock.</p>
            <form onSubmit={handlePasswordRetry}>
              <input type="password" value={passwordInput} onChange={(e) => setPasswordInput(e.target.value)} placeholder="Password" className="w-full px-4 py-3 border rounded-lg mb-4 outline-none focus:ring-2 focus:ring-indigo-500" autoFocus />
              <div className="flex gap-3">
                <button type="button" onClick={() => setShowPasswordPrompt(false)} className="flex-1 py-2 border rounded-lg text-sm font-medium">Cancel</button>
                <button type="submit" disabled={isProcessing} className="flex-1 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium">Unlock</button>
              </div>
            </form>
          </div>
        </div>
      )}

      <div className="max-w-xl w-full">
        <div className="text-center mb-8">
          <h2 className="text-3xl font-bold text-gray-900 mb-4">Import Statement</h2>
          <div className="inline-flex items-center space-x-3 bg-white p-1 pr-4 rounded-full border border-gray-200 shadow-sm">
            <div className="bg-indigo-100 p-2 rounded-full">
              {isProSelected ? <Cpu className="w-4 h-4 text-indigo-600" /> : <Zap className="w-4 h-4 text-indigo-600" />}
            </div>
            <select value={selectedModel} onChange={(e) => setSelectedModel(e.target.value)} className="text-sm font-bold text-gray-700 bg-transparent border-none focus:ring-0 cursor-pointer outline-none" disabled={isProcessing}>
              {AVAILABLE_MODELS.map(m => <option key={m.id} value={m.id}>{m.name}</option>)}
            </select>
          </div>
        </div>

        <div
          className={`relative border-2 border-dashed rounded-2xl p-12 text-center transition-all ${
            dragActive ? 'border-indigo-500 bg-indigo-50' : 'border-gray-300 hover:border-indigo-400 hover:bg-gray-50'
          } ${isProcessing ? 'opacity-50 pointer-events-none' : ''}`}
          onDragOver={(e) => { e.preventDefault(); setDragActive(true); }}
          onDragLeave={() => setDragActive(false)}
          onDrop={(e) => { e.preventDefault(); setDragActive(false); if(e.dataTransfer.files[0]) handleFile(e.dataTransfer.files[0]); }}
        >
          <input type="file" className="absolute inset-0 w-full h-full opacity-0 cursor-pointer" onChange={(e) => e.target.files?.[0] && handleFile(e.target.files[0])} disabled={isProcessing} />
          <div className="flex flex-col items-center">
            {isProcessing ? (
              <>
                <Loader2 className="w-16 h-16 text-indigo-600 animate-spin mb-4" />
                <p className="text-lg font-semibold">{progress?.phase || 'Processing...'}</p>
                {progress && progress.total > 1 && (
                  <div className="w-full max-w-xs bg-gray-200 rounded-full h-2.5 mt-4 overflow-hidden">
                    <div className="bg-indigo-600 h-full transition-all" style={{ width: `${(progress.current / progress.total) * 100}%` }}></div>
                  </div>
                )}
                {progress?.current && progress.current > 1 && (
                  <div className="mt-4 flex items-center gap-2 text-[10px] font-black uppercase tracking-widest text-indigo-600 bg-indigo-50 px-3 py-1 rounded-full">
                    <Map className="w-3.5 h-3.5" />
                    <span>Using Layout Map from Page 1</span>
                  </div>
                )}
              </>
            ) : (
              <>
                <div className="w-20 h-20 bg-indigo-100 rounded-full flex items-center justify-center mb-6">
                  <Upload className="w-10 h-10 text-indigo-600" />
                </div>
                <p className="text-xl font-semibold text-gray-900 mb-2">Drop Statement Here</p>
                <div className="flex items-center space-x-2 text-sm text-gray-400">
                   <FileText className="w-4 h-4" /> <span>PDF, JPG, PNG, WEBP</span>
                </div>
              </>
            )}
          </div>
        </div>

        {error && (
          <div className="mt-6 p-4 rounded-xl border flex items-start space-x-3 bg-red-50 border-red-200 text-red-800">
            <AlertCircle className="w-5 h-5 flex-shrink-0 mt-0.5 text-red-600" />
            <div>
              <p className="text-sm font-black uppercase">{error.title}</p>
              <p className="text-xs mt-1">{error.msg}</p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
