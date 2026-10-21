from functools import lru_cache
import logging
import os
from typing import Iterable, List

import requests
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_chroma import Chroma
from langchain_community.document_loaders import PyMuPDFLoader
from sentence_transformers import CrossEncoder

from core.config import settings
from rag.exceptions import ContextNotFoundError, QueryProcessingError, EnvironmentError

logger = logging.getLogger(__name__)

def load_documents(file_path: str):
    logger.debug(f"Loading documents from file: {file_path}")
    if not os.path.exists(file_path):
        logger.error(f"File not found: {file_path}")
        raise FileNotFoundError(f"The file {file_path} doesn't exist.")
    loader = PyMuPDFLoader(file_path)
    documents = loader.load()
    logger.info(f"Loaded {len(documents)} documents from file: {file_path}")
    return documents

def split_docs(documents: List[Iterable], metadata: dict = None):
    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=100)
    chunks = []
    for doc in documents:
        doc_chunks = splitter.split_documents([doc])
        for chunk_index, chunk in enumerate(doc_chunks):
            chunk.metadata.update(doc.metadata) 
            if metadata:
                chunk.metadata.update(metadata) 
            chunk.metadata["chunk_index"] = chunk_index
            chunks.append(chunk)

    return chunks

@lru_cache(maxsize=2)
def _get_reranker(model_name: str):
    """Load and reuse a local cross-encoder for candidate reranking."""
    return CrossEncoder(model_name)


def get_relevant_chunks(
    vectorstore: Chroma,
    query: str,
    filter=None,
    relevance_threshold: float = None,
    k: int = None,
    final_k: int = None,
):
    logger.debug(f"Fetching relevant chunks for query: {query}")
    candidate_k = k or settings.rag_retrieval_k
    final_k = final_k or settings.rag_final_k
    relevance_threshold = (
        settings.rag_relevance_threshold
        if relevance_threshold is None
        else relevance_threshold
    )

    candidates = vectorstore.similarity_search_with_relevance_scores(
        query,
        k=candidate_k,
        filter=filter,
    )
    relevant_chunks = [
        (document, float(score))
        for document, score in candidates
        if score >= relevance_threshold
    ]

    if not relevant_chunks:
        logger.warning("No relevant documents found for the query!")
        raise ContextNotFoundError("No relevant documents found for the query!")

    if settings.rag_reranker_enabled:
        try:
            reranker = _get_reranker(settings.rag_reranker_model)
            pairs = [(query, document.page_content) for document, _ in relevant_chunks]
            rerank_scores = reranker.predict(pairs, batch_size=16, show_progress_bar=False)
            relevant_chunks = [
                (document, float(score))
                for (document, _), score in zip(relevant_chunks, rerank_scores)
            ]
        except Exception:
            logger.exception("Reranking failed; keeping dense retrieval ordering.")

    relevant_chunks.sort(key=lambda item: item[1], reverse=True)
    relevant_chunks = relevant_chunks[:final_k]
    logger.info(f"Found {len(relevant_chunks)} relevant chunks for query: {query}")
    return relevant_chunks 

def get_context(vectorstore: Chroma, query: str, filter=None):
    relevant_chunks = get_relevant_chunks(vectorstore, query, filter)
    context_parts = []
    sources = []
    citations = []
    seen_sources = set()
    for index, (doc, _) in enumerate(relevant_chunks, start=1):
        page = doc.metadata.get("page", "N/A")
        source = doc.metadata.get("file_name", "Unknown")
        file_id = doc.metadata.get("file_id")
        citation_id = f"S{index}"
        source_label = f"{source} (page {page})"
        if source_label not in seen_sources:
            sources.append(source_label)
            seen_sources.add(source_label)
        citations.append({
            "citation_id": citation_id,
            "file_id": file_id,
            "file_name": source,
            "page": page,
            "chunk_index": doc.metadata.get("chunk_index"),
        })
        context_parts.append(f"[{citation_id}] {source_label}\n{doc.page_content}")

    return {
        "context": "\n\n".join(context_parts),
        "sources": sources,
        "citations": citations,
    }


def ask_query(context: str, query: str, url: str = None):
    logger.debug(f"Preparing to ask query: {query}")
    api_url = url or settings.hf_inference_api_url
    if not api_url:
        logger.error("Hugging Face inference API URL is missing.")
        raise EnvironmentError("API URL is missing. Set the API_URL environment variable.")
    if not settings.huggingface_api_key:
        logger.error("Hugging Face API key is missing. Set HUGGINGFACE_API_KEY environment variable.")
        raise EnvironmentError("Hugging Face API key is missing. Set HUGGINGFACE_API_KEY environment variable.")

    headers = {"Authorization": f"Bearer {settings.huggingface_api_key}"}
    prompt = f"""Answer the user's question using only the supplied context.
If the context does not contain enough information, say so. Do not use outside knowledge.
For each factual claim, cite the supporting context label such as [S1]. Do not invent citations.

Context:
{context}

Question:
{query}

Answer:"""
    payload = {
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "model": settings.hf_chat_model,
    }
    try:
        logger.info("Sending query to Hugging Face API.")
        response = requests.post(
            api_url,
            headers=headers,
            json=payload,
            timeout=settings.hf_inference_timeout_seconds,
        )
        response.raise_for_status()
        result = response.json()
        logger.info("Query processed successfully.")
        return result['choices'][0]['message']
    except requests.HTTPError as e:
        logger.error(f"Model API error: {e.response.status_code} - {e.response.text}", exc_info=True)
        raise QueryProcessingError(f"Model API error: {e.response.status_code} - {e.response.text}")
    except requests.RequestException as e:
        logger.error(f"Request to model API failed: {str(e)}", exc_info=True)
        raise QueryProcessingError(f"Request to model API failed: {str(e)}")
    except Exception as e:
        logger.error(f"Unexpected error during query: {str(e)}", exc_info=True)
        raise QueryProcessingError(f"Unexpected error during query: {str(e)}")


def process_query(query: str, vectorstore: Chroma, filter: dict=None):
    context = get_context(vectorstore, query, filter=filter)
    results = ask_query(context['context'], query)

    return {
        "response": results['content'],
        "sources": context["sources"],
        "citations": context["citations"],
    }
