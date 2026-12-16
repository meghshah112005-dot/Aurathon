
import { GoogleGenAI, Type } from "@google/genai";
import { CHART_OF_ACCOUNTS } from "../constants";
import { decryptPdf, checkForEncryption } from "./utils";

const MAX_RETRIES = 3;
const INITIAL_RETRY_DELAY = 2000;

const getSystemInstruction = (layoutContext?: string) => {
  const coaList = CHART_OF_ACCOUNTS.map(c => `${c.code} - ${c.name}`).join(', ');
  return `
    You are an Expert Forensic Accountant AI. 
    
    CRITICAL EXTRACTION RULES:
    1. EXTRACT EVERY LINE: You must capture every single transaction visible in the document. Omissions are a critical failure.
    2. NO HALLUCINATION: NEVER invent transactions. If a transaction is not explicitly written in the document, do not add it to the JSON.
    3. PAGE BOUNDARIES: Pay extreme attention to the top and bottom of pages. Do not skip transactions that appear at the start or end of a page.
    4. MATH INTEGRITY: Deduction of signs (Debit/Credit) must be based on column headers or the running balance.
       - Transaction Amount = Current Balance - Previous Balance (if balance column exists).
    
    DATA FORMATTING:
    - Dates MUST be YYYY-MM-DD.
    - Debits = Negative (-), Credits = Positive (+).
    ${layoutContext ? `USE THIS PREVIOUSLY IDENTIFIED COLUMN MAP: ${layoutContext}` : ''}
    
    CHART OF ACCOUNTS: [${coaList}]
    
    Return strictly valid JSON matching the responseSchema. Do not include markdown formatting or commentary.
  `;
};

const responseSchema = {
  type: Type.OBJECT,
  properties: {
    detectedLanguage: { type: Type.STRING },
    columnLayoutDescription: { type: Type.STRING, description: "Description of the identified columns to help with context in future segments" },
    transactions: {
      type: Type.ARRAY,
      items: {
        type: Type.OBJECT,
        properties: {
          date: { type: Type.STRING },
          originalDescription: { type: Type.STRING },
          cleanDescription: { type: Type.STRING },
          amount: { type: Type.NUMBER, description: "Strict: Money In (+) or Money Out (-)" },
          balance: { type: Type.NUMBER, description: "The running balance shown for this row" },
          categoryCode: { type: Type.STRING },
          confidence: { type: Type.NUMBER }
        },
        required: ["date", "originalDescription", "amount", "categoryCode"]
      }
    }
  }
};

const sleep = (ms: number) => new Promise(resolve => setTimeout(resolve, ms));

export const processDocument = async (fileBase64: string, mimeType: string, modelId: string, password?: string, layoutContext?: string, retryCount = 0): Promise<any> => {
  if (!process.env.API_KEY) throw new Error("API Key missing");

  let processedBase64 = fileBase64;
  if (retryCount === 0 && mimeType === 'application/pdf') {
    try {
      const isEncrypted = await checkForEncryption(fileBase64, password);
      if (isEncrypted && !password) throw new Error("PASSWORD_REQUIRED");
      if (password) processedBase64 = await decryptPdf(fileBase64, password);
    } catch (e: any) {
      if (e.message === 'PASSWORD_REQUIRED') throw e;
    }
  }

  const ai = new GoogleGenAI({ apiKey: process.env.API_KEY });

  try {
    const response = await ai.models.generateContent({
      model: modelId,
      contents: {
        parts: [
          { inlineData: { mimeType: mimeType, data: processedBase64 } },
          { text: "Extract ALL transaction line items exactly as they appear. Do not skip any entries. Do not invent any entries. Use the balance column only to verify the amount sign (+/-)." }
        ]
      },
      config: {
        systemInstruction: getSystemInstruction(layoutContext),
        responseMimeType: "application/json",
        responseSchema: responseSchema,
        temperature: 0.0, // Strict deterministic output
        thinkingConfig: { thinkingBudget: 4000 }
      }
    });

    const text = response.text;
    if (!text) return { transactions: [] };
    
    const parsed = JSON.parse(text);
    return parsed;
  } catch (error: any) {
    const errorMsg = (error.message || '').toLowerCase();
    if ((errorMsg.includes("429") || errorMsg.includes("500")) && retryCount < MAX_RETRIES) {
      await sleep(INITIAL_RETRY_DELAY * Math.pow(2, retryCount));
      return processDocument(fileBase64, mimeType, modelId, password, layoutContext, retryCount + 1);
    }
    throw error;
  }
};
