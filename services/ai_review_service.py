"""
AI Review Service - Two-stage classification for client responses
Stage 1: Vector search using sentence-transformers (all-MiniLM-L6-v2)
Stage 2: Zero-shot classification using HuggingFace BART-MNLI
"""

import os
import numpy as np
from sentence_transformers import SentenceTransformer
from huggingface_hub import InferenceClient
from services.gemini_service import CHART_OF_ACCOUNTS

_embedding_model = None
_default_account_embeddings = None
_default_account_names = None
_client_embeddings_cache = {}

def get_embedding_model():
    """Lazy load the sentence transformer model"""
    global _embedding_model
    if _embedding_model is None:
        _embedding_model = SentenceTransformer('all-MiniLM-L6-v2')
    return _embedding_model

def get_default_account_embeddings():
    """Pre-compute embeddings for default account names"""
    global _default_account_embeddings, _default_account_names
    if _default_account_embeddings is None:
        model = get_embedding_model()
        _default_account_names = [acc['name'] for acc in CHART_OF_ACCOUNTS]
        _default_account_embeddings = model.encode(_default_account_names, convert_to_numpy=True)
    return _default_account_embeddings, _default_account_names

def get_client_account_embeddings(client_id):
    """Get embeddings for a client's chart of accounts (cached)"""
    global _client_embeddings_cache
    
    if client_id in _client_embeddings_cache:
        return _client_embeddings_cache[client_id]
    
    # Import here to avoid circular imports
    from models import ChartOfAccount
    
    accounts = ChartOfAccount.query.filter_by(client_id=client_id).order_by(ChartOfAccount.code).all()
    
    if not accounts:
        return get_default_account_embeddings()
    
    model = get_embedding_model()
    account_data = [{'code': acc.code, 'name': acc.name} for acc in accounts]
    account_names = [acc['name'] for acc in account_data]
    account_embeddings = model.encode(account_names, convert_to_numpy=True)
    
    _client_embeddings_cache[client_id] = (account_embeddings, account_names, account_data)
    return account_embeddings, account_names, account_data

def clear_client_embeddings_cache(client_id=None):
    """Clear cached embeddings for a client (or all if None)"""
    global _client_embeddings_cache
    if client_id:
        _client_embeddings_cache.pop(client_id, None)
    else:
        _client_embeddings_cache.clear()

def get_account_embeddings():
    """Pre-compute embeddings for all account names (default chart)"""
    return get_default_account_embeddings()

def cosine_similarity(a, b):
    """Compute cosine similarity between vectors"""
    return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))

def stage1_vector_search(client_text: str, top_k: int = 5, client_id: str = None) -> list:
    """
    Stage 1: Use sentence-transformers to find Top 5 candidate accounts
    based on semantic similarity to client's explanation.
    
    Args:
        client_text: The client's explanation for the transaction
        top_k: Number of candidates to return (default 5)
        client_id: Optional client ID to use client-specific chart of accounts
        
    Returns:
        List of tuples: [(account_name, similarity_score), ...]
    """
    model = get_embedding_model()
    
    if client_id:
        result = get_client_account_embeddings(client_id)
        if len(result) == 3:
            account_embeddings, account_names, _ = result
        else:
            account_embeddings, account_names = result
    else:
        account_embeddings, account_names = get_account_embeddings()
    
    text_embedding = model.encode(client_text, convert_to_numpy=True)
    
    similarities = []
    for i, acc_emb in enumerate(account_embeddings):
        sim = cosine_similarity(text_embedding, acc_emb)
        similarities.append((account_names[i], float(sim)))
    
    similarities.sort(key=lambda x: x[1], reverse=True)
    return similarities[:top_k]

def stage2_zero_shot_classify(client_text: str, candidate_labels: list) -> dict:
    """
    Stage 2: Use HuggingFace BART-MNLI for zero-shot classification
    among the Top 5 candidates from Stage 1.
    
    Args:
        client_text: The client's explanation for the transaction
        candidate_labels: List of account names from Stage 1
        
    Returns:
        Dict with 'account_name' and 'confidence' keys
    """
    hf_token = os.environ.get('HF_TOKEN')
    if not hf_token:
        return {
            'account_name': candidate_labels[0] if candidate_labels else 'Uncategorized Asset',
            'confidence': 0.0,
            'error': 'HF_TOKEN not configured'
        }
    
    try:
        client = InferenceClient(token=hf_token)
        
        result = client.zero_shot_classification(
            text=client_text,
            labels=candidate_labels,
            hypothesis_template="This transaction should be classified under the accounting category of {}.",
            model="facebook/bart-large-mnli"
        )
        
        if result and hasattr(result, 'labels') and hasattr(result, 'scores'):
            best_label = result.labels[0]
            best_score = result.scores[0]
            return {
                'account_name': best_label,
                'confidence': float(best_score)
            }
        elif isinstance(result, dict) and 'labels' in result and 'scores' in result:
            best_label = result['labels'][0]
            best_score = result['scores'][0]
            return {
                'account_name': best_label,
                'confidence': float(best_score)
            }
        else:
            return {
                'account_name': candidate_labels[0],
                'confidence': 0.0,
                'error': 'Unexpected response format'
            }
            
    except Exception as e:
        return {
            'account_name': candidate_labels[0] if candidate_labels else 'Uncategorized Asset',
            'confidence': 0.0,
            'error': str(e)
        }

def get_account_code(account_name: str, client_id: str = None) -> str:
    """Get account code from account name"""
    if client_id:
        from models import ChartOfAccount
        acc = ChartOfAccount.query.filter_by(client_id=client_id, name=account_name).first()
        if acc:
            return acc.code
    
    for acc in CHART_OF_ACCOUNTS:
        if acc['name'] == account_name:
            return acc['code']
    return '1310'

def classify_client_response(client_text: str, client_id: str = None) -> dict:
    """
    Main function: Two-stage classification for client responses.
    
    Stage 1: Vector search with all-MiniLM-L6-v2 to find Top 5 candidates
    Stage 2: Zero-shot classification with BART-MNLI to pick the winner
    
    Args:
        client_text: The client's explanation for the transaction
        client_id: Optional client ID to use client-specific chart of accounts
        
    Returns:
        Dict with:
            - account_name: Suggested account name
            - account_code: Suggested account code
            - confidence: Confidence score (0-1)
            - candidates: List of top 5 candidates from Stage 1
            - error: Error message if any
    """
    if not client_text or client_text.strip() == '':
        return {
            'account_name': 'Uncategorized Asset',
            'account_code': '1310',
            'confidence': 0.0,
            'candidates': [],
            'error': 'Empty client response'
        }
    
    top_candidates = stage1_vector_search(client_text, top_k=5, client_id=client_id)
    candidate_names = [name for name, _ in top_candidates]
    
    result = stage2_zero_shot_classify(client_text, candidate_names)
    
    account_name = result.get('account_name', 'Uncategorized Asset')
    account_code = get_account_code(account_name, client_id)
    
    return {
        'account_name': account_name,
        'account_code': account_code,
        'confidence': result.get('confidence', 0.0),
        'candidates': top_candidates,
        'error': result.get('error')
    }
