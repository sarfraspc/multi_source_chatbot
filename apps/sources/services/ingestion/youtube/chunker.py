"""
YouTube transcript chunking service for RAG pipelines.
Processes raw transcript segments into semantic, readable chunks with timestamps.
"""

from typing import List, Dict, Any, Optional


def _is_sentence_boundary(text: str) -> bool:
    """
    Determines if the text ends with a natural sentence boundary.
    
    Args:
        text (str): The string to evaluate.
        
    Returns:
        bool: True if it ends with punctuation indicating a sentence boundary.
    """
    if not text:
        return False
        
    # Strip trailing whitespace and common closing quotes
    cleaned_text = text.rstrip().rstrip('"\'”’')
    return cleaned_text.endswith(('.', '!', '?'))


def chunk_transcript(
    segments: List[Dict[str, Any]], 
    min_chars: int = 500, 
    max_chars: int = 800
) -> List[Dict[str, Any]]:
    """
    Combines small transcript segments into larger semantic chunks.
    Attempts to respect sentence boundaries while staying within size limits.
    
    Args:
        segments (List[Dict[str, Any]]): Raw segments [{'text': str, 'start': float, 'duration': float}].
        min_chars (int): The minimum character length for a chunk before considering boundaries.
        max_chars (int): The maximum character length before forcing a chunk break.
        
    Returns:
        List[Dict[str, Any]]: Chunked segments [{'text': str, 'start': float, 'end': float}].
    """
    chunks: List[Dict[str, Any]] = []
    
    current_text: List[str] = []
    current_char_count: int = 0
    current_start: Optional[float] = None
    current_end: float = 0.0

    for seg in segments:
        text = seg.get('text', '').strip()
        
        # Skip empty or malformed segments
        if not text:
            continue
            
        start = float(seg.get('start', 0.0))
        duration = float(seg.get('duration', 0.0))
        
        # Initialize start time for a new chunk
        if current_start is None:
            current_start = start
            
        # Add a space before appending if the buffer is not empty
        separator = " " if current_text else ""
        text_to_add = separator + text
        
        current_text.append(text_to_add)
        current_char_count += len(text_to_add)
        current_end = start + duration

        # Evaluate if we should yield the current chunk
        is_large_enough = current_char_count >= min_chars
        is_too_large = current_char_count >= max_chars
        is_boundary = _is_sentence_boundary(text)
        
        if is_too_large or (is_large_enough and is_boundary):
            chunks.append({
                "text": "".join(current_text).strip(),
                "start": current_start,
                "end": round(current_end, 3)
            })
            
            # Reset buffers for the next chunk
            current_text = []
            current_char_count = 0
            current_start = None

    # Flush any remaining text in the buffer
    if current_text and current_start is not None:
        chunks.append({
            "text": "".join(current_text).strip(),
            "start": current_start,
            "end": round(current_end, 3)
        })

    return chunks