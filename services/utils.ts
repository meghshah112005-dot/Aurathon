
import { Transaction, Rule, TransactionSource } from '../types';
import { CONFIDENCE_THRESHOLD } from '../constants';
import { PDFDocument } from 'pdf-lib';

/**
 * Attempts to parse a date string from various common bank formats into a valid JS Date.
 */
export const parseRobustDate = (dateStr: string | undefined | null): Date | null => {
  if (!dateStr) return null;
  
  // Clean string
  const clean = dateStr.trim();
  
  // Try standard ISO first
  const isoDate = new Date(clean);
  if (!isNaN(isoDate.getTime())) return isoDate;

  // Try common bank formats like DD/MM/YYYY or DD-MM-YYYY
  const parts = clean.split(/[.\-/]/);
  if (parts.length === 3) {
    // Check if it's YYYY-MM-DD
    if (parts[0].length === 4) {
      const d = new Date(parseInt(parts[0]), parseInt(parts[1]) - 1, parseInt(parts[2]));
      if (!isNaN(d.getTime())) return d;
    }
    // Assume DD-MM-YYYY (Very common in EU/UK/India)
    const d = new Date(parseInt(parts[2]), parseInt(parts[1]) - 1, parseInt(parts[0]));
    if (!isNaN(d.getTime())) return d;
    
    // Assume MM-DD-YYYY (US)
    const dUS = new Date(parseInt(parts[2]), parseInt(parts[0]) - 1, parseInt(parts[1]));
    if (!isNaN(dUS.getTime())) return dUS;
  }

  return null;
};

export const optimizeImage = async (file: File): Promise<string> => {
  if (!file.type.startsWith('image/')) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve((reader.result as string).split(',')[1]);
      reader.onerror = reject;
      reader.readAsDataURL(file);
    });
  }

  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = (e) => {
      const img = new Image();
      img.onload = () => {
        const canvas = document.createElement('canvas');
        let width = img.width;
        let height = img.height;
        const maxDim = 2048;

        if (width > height) {
          if (width > maxDim) {
            height *= maxDim / width;
            width = maxDim;
          }
        } else {
          if (height > maxDim) {
            width *= maxDim / height;
            height = maxDim;
          }
        }

        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext('2d');
        if (!ctx) {
          reject(new Error("Failed to get canvas context"));
          return;
        }
        
        ctx.imageSmoothingEnabled = true;
        ctx.imageSmoothingQuality = 'high';
        ctx.drawImage(img, 0, 0, width, height);

        const dataUrl = canvas.toDataURL('image/jpeg', 0.8);
        resolve(dataUrl.split(',')[1]);
      };
      img.onerror = () => reject(new Error("Failed to load image"));
      img.src = e.target?.result as string;
    };
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
};

export const fileToBase64 = (file: File): Promise<string> => {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.readAsDataURL(file);
    reader.onload = () => {
      const result = reader.result as string;
      const base64 = result.split(',')[1];
      resolve(base64);
    };
    reader.onerror = error => reject(error);
  });
};

export const base64ToUint8Array = (base64: string): Uint8Array => {
  const binaryString = window.atob(base64);
  const len = binaryString.length;
  const bytes = new Uint8Array(len);
  for (let i = 0; i < len; i++) {
    bytes[i] = binaryString.charCodeAt(i);
  }
  return bytes;
};

export const checkForEncryption = async (base64: string, password?: string): Promise<boolean> => {
  try {
    const bytes = base64ToUint8Array(base64);
    await PDFDocument.load(bytes, { password });
    return false;
  } catch (e) {
    return true;
  }
};

export const decryptPdf = async (base64: string, password?: string): Promise<string> => {
  try {
    const bytes = base64ToUint8Array(base64);
    const pdfDoc = await PDFDocument.load(bytes, { password });
    const savedBytes = await pdfDoc.save();
    let binary = '';
    const len2 = savedBytes.byteLength;
    for (let i = 0; i < len2; i++) {
      binary += String.fromCharCode(savedBytes[i]);
    }
    return window.btoa(binary);
  } catch (e) {
    throw new Error('DECRYPTION_FAILED');
  }
};

export const splitPdfIntoChunks = async (base64: string, pagesPerChunk: number, password?: string): Promise<string[]> => {
  const bytes = base64ToUint8Array(base64);
  const pdfDoc = await PDFDocument.load(bytes, { password });
  const pageCount = pdfDoc.getPageCount();
  
  if (pageCount <= pagesPerChunk) {
    return [base64];
  }

  const chunks: string[] = [];
  for (let i = 0; i < pageCount; i += pagesPerChunk) {
    const newPdf = await PDFDocument.create();
    const end = Math.min(i + pagesPerChunk, pageCount);
    const pagesToCopy = Array.from({ length: end - i }, (_, k) => i + k);
    
    const copiedPages = await newPdf.copyPages(pdfDoc, pagesToCopy);
    copiedPages.forEach(page => newPdf.addPage(page));
    
    const chunkBase64 = await newPdf.saveAsBase64();
    chunks.push(chunkBase64);
  }
  
  return chunks;
};

export const validateTransactions = (transactions: Transaction[]): Transaction[] => {
  return transactions.map(t => {
    const qualityIssues: string[] = [];
    if (t.amount === 0) qualityIssues.push("Amount is zero");
    if (!t.date || t.date.length < 8) qualityIssues.push("Missing or invalid date");
    if (!t.originalDescription || t.originalDescription.length < 2) qualityIssues.push("Description too short");

    return {
      ...t,
      isDuplicate: false, // Per request: duplicates should no longer be flagged
      qualityIssues: qualityIssues.length > 0 ? qualityIssues : undefined
    };
  });
};

export const applyHybridLogic = (transactions: any[], rules: Rule[]): Transaction[] => {
  const clientRules = rules.filter(r => r.type === 'CLIENT' && r.active);
  const globalRules = rules.filter(r => r.type === 'GLOBAL' && r.active);

  const processed = transactions.map((t, index) => {
    const id = t.id || `tx-${Date.now()}-${index}`;
    const rawCleanDesc = (t.cleanDescription || t.originalDescription || '').toString().trim();
    const cleanDescUpper = rawCleanDesc.toUpperCase();
    const originalDescUpper = (t.originalDescription || '').toUpperCase();
    
    if (t.source === TransactionSource.MANUAL_OVERRIDE) {
      return { ...t, id };
    }

    const clientRuleMatch = clientRules.find(r => {
      const kw = r.keyword.trim().toUpperCase();
      if (!kw) return false;
      return cleanDescUpper.includes(kw) || originalDescUpper.includes(kw);
    });
    
    if (clientRuleMatch) {
      return {
        ...t,
        id,
        cleanDescription: rawCleanDesc,
        category: clientRuleMatch.targetCategory,
        confidence: 100,
        source: TransactionSource.HARD_RULE,
        reasoning: `Matched Client Rule: "${clientRuleMatch.keyword}"`
      };
    }

    const globalRuleMatch = globalRules.find(r => {
      const kw = r.keyword.trim().toUpperCase();
      if (!kw) return false;
      return cleanDescUpper.includes(kw) || originalDescUpper.includes(kw);
    });
    
    if (globalRuleMatch) {
      return {
        ...t,
        id,
        cleanDescription: rawCleanDesc,
        category: globalRuleMatch.targetCategory,
        confidence: 100,
        source: TransactionSource.HARD_RULE,
        reasoning: `Matched Global Rule: "${globalRuleMatch.keyword}"`
      };
    }

    const predictedCategory = t.categoryCode || t.aiCategory || t.category || '9999';
    const confidence = t.confidence || 0;
    
    return {
      ...t,
      id,
      cleanDescription: rawCleanDesc,
      category: predictedCategory,
      confidence,
      source: predictedCategory === '9999' ? TransactionSource.AI_PREDICTION : TransactionSource.AI_RECOMMENDATION,
      reasoning: t.reasoning || 'AI Forensic Analysis'
    };
  });

  return validateTransactions(processed);
};

export const generateStrictCSV = (transactions: Transaction[], bankCode: string): string => {
  const headers = ['bk_cd', 'prt_cd', 'tr_date', 'amtp', 'amtr', 'rem'];
  const rows = transactions.map(t => {
    const prt_cd = t.category;
    let formattedDate = t.date;
    try {
      const parts = t.date.split('-');
      if (parts.length === 3) {
        formattedDate = `${parts[2]}-${parts[1]}-${parts[0]}`;
      }
    } catch (e) {}

    const amtp = t.amount < 0 ? Math.abs(t.amount).toFixed(2) : '0.00';
    const amtr = t.amount > 0 ? t.amount.toFixed(2) : '0.00';
    const rem = `"${(t.originalDescription || '').replace(/"/g, '""')}"`;

    return [bankCode, prt_cd, formattedDate, amtp, amtr, rem].join(',');
  });

  return [headers.join(','), ...rows].join('\n');
};

export const downloadCSV = (content: string, filename: string) => {
  const blob = new Blob([content], { type: 'text/csv;charset=utf-8;' });
  const link = document.createElement('a');
  if (link.download !== undefined) {
    const url = URL.createObjectURL(blob);
    link.setAttribute('href', url);
    link.setAttribute('download', filename);
    link.style.visibility = 'hidden';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  }
};
