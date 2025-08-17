"""
FastAPI main application for OCR comparison service (Simplified - No Database)
"""
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from typing import Dict, List
import logging
import asyncio
from concurrent.futures import ThreadPoolExecutor

from app.ocr_engines import get_ocr_engine, OCRResult

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI(
    title="OCR Comparison API",
    description="Compare PaddleOCR and Tesseract performance on documents",
    version="1.0.0"
)

# Configure CORS for Next.js frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins for development
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS", "PUT", "DELETE"],
    allow_headers=["*"],
    expose_headers=["*"],
)

# Thread pool for OCR processing
executor = ThreadPoolExecutor(max_workers=4)

# In-memory storage for session (optional - for current session only)
processed_documents: List[Dict] = []


@app.on_event("startup")
async def startup_event():
    """Pre-initialize OCR engines on startup"""
    logger.info("Starting OCR Comparison Service...")
    
    # Pre-initialize OCR engines for faster first request
    logger.info("Pre-loading OCR engines...")
    try:
        get_ocr_engine('paddleocr')
        get_ocr_engine('tesseract')
        logger.info("OCR engines loaded successfully")
    except Exception as e:
        logger.warning(f"Could not pre-load OCR engines: {e}")


@app.get("/")
async def root():
    """Health check endpoint"""
    return {"status": "healthy", "service": "OCR Comparison API (No DB)"}


@app.options("/api/process")
async def process_options():
    """Handle preflight OPTIONS request"""
    return {"status": "ok"}

@app.post("/api/process")
async def process_document(file: UploadFile = File(...)):
    """
    Process uploaded document with both OCR engines
    """
    # Validate file type
    allowed_types = ['pdf', 'png', 'jpg', 'jpeg', 'tiff', 'bmp']
    file_ext = file.filename.split('.')[-1].lower()
    
    if file_ext not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail=f"File type not supported. Allowed types: {', '.join(allowed_types)}"
        )
    
    try:
        # Read file content
        file_content = await file.read()
        file_size = len(file_content)
        
        # Determine file type
        file_type = 'pdf' if file_ext == 'pdf' else 'image'
        
        logger.info(f"Processing {file.filename} ({file_type}, {file_size} bytes)")
        
        # Process with both engines in parallel
        loop = asyncio.get_event_loop()
        
        async def process_with_engine(engine_name: str) -> OCRResult:
            engine = get_ocr_engine(engine_name)
            return await loop.run_in_executor(
                executor, 
                engine.process_file, 
                file_content, 
                file_type
            )
        
        # Run both engines in parallel
        paddle_task = process_with_engine('paddleocr')
        tesseract_task = process_with_engine('tesseract')
        
        paddle_result, tesseract_result = await asyncio.gather(
            paddle_task, tesseract_task
        )
        
        # Prepare response
        response = {
            'filename': file.filename,
            'file_type': file_type,
            'file_size': file_size,
            'results': {
                'paddleocr': {
                    'text': paddle_result.text[:300] + ('...' if len(paddle_result.text) > 300 else ''),
                    'full_text': paddle_result.text,
                    'confidence': round(paddle_result.confidence * 100, 2),
                    'processing_time_ms': round(paddle_result.processing_time_ms, 2),
                    'page_count': paddle_result.metadata.get('total_pages', 1)
                },
                'tesseract': {
                    'text': tesseract_result.text[:300] + ('...' if len(tesseract_result.text) > 300 else ''),
                    'full_text': tesseract_result.text,
                    'confidence': round(tesseract_result.confidence * 100, 2),
                    'processing_time_ms': round(tesseract_result.processing_time_ms, 2),
                    'page_count': tesseract_result.metadata.get('total_pages', 1)
                }
            }
        }
        
        # Store in session memory (optional - for current session stats)
        processed_documents.append(response)
        if len(processed_documents) > 50:  # Keep only last 50 documents in memory
            processed_documents.pop(0)
        
        return JSONResponse(content=response)
        
    except Exception as e:
        logger.error(f"Processing error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Processing failed: {str(e)}")


@app.get("/api/session-stats")
async def get_session_statistics():
    """
    Get statistics for current session (in-memory only)
    """
    if not processed_documents:
        return {
            'total_documents': 0,
            'message': 'No documents processed in this session'
        }
    
    # Calculate session statistics
    paddle_confidences = []
    paddle_times = []
    tesseract_confidences = []
    tesseract_times = []
    
    for doc in processed_documents:
        paddle_confidences.append(doc['results']['paddleocr']['confidence'])
        paddle_times.append(doc['results']['paddleocr']['processing_time_ms'])
        tesseract_confidences.append(doc['results']['tesseract']['confidence'])
        tesseract_times.append(doc['results']['tesseract']['processing_time_ms'])
    
    return {
        'total_documents': len(processed_documents),
        'paddleocr': {
            'avg_confidence': round(sum(paddle_confidences) / len(paddle_confidences), 2) if paddle_confidences else 0,
            'avg_time_ms': round(sum(paddle_times) / len(paddle_times), 2) if paddle_times else 0,
            'min_time_ms': round(min(paddle_times), 2) if paddle_times else 0,
            'max_time_ms': round(max(paddle_times), 2) if paddle_times else 0
        },
        'tesseract': {
            'avg_confidence': round(sum(tesseract_confidences) / len(tesseract_confidences), 2) if tesseract_confidences else 0,
            'avg_time_ms': round(sum(tesseract_times) / len(tesseract_times), 2) if tesseract_times else 0,
            'min_time_ms': round(min(tesseract_times), 2) if tesseract_times else 0,
            'max_time_ms': round(max(tesseract_times), 2) if tesseract_times else 0
        }
    }


@app.get("/api/recent-documents")
async def get_recent_documents(limit: int = 10):
    """
    Get recently processed documents from current session
    """
    recent = processed_documents[-limit:] if len(processed_documents) > limit else processed_documents
    return {
        'total': len(processed_documents),
        'showing': len(recent),
        'documents': list(reversed(recent))  # Most recent first
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)