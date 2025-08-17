"""
OCR Engines Wrapper - Unified interface for PaddleOCR and Tesseract
"""
import time
import logging
from typing import Dict, List, Optional, Tuple, Any
from abc import ABC, abstractmethod
from pathlib import Path
import numpy as np
from PIL import Image
import pytesseract
from pdf2image import convert_from_path, convert_from_bytes
import io

# Make PaddleOCR optional
try:
    import cv2
    from paddleocr import PaddleOCR
    PADDLE_AVAILABLE = True
except ImportError:
    PADDLE_AVAILABLE = False
    cv2 = None
    PaddleOCR = None
    print("Warning: PaddleOCR not available. Using Tesseract only.")

logger = logging.getLogger(__name__)


class OCRResult:
    """Standardized OCR result format"""
    def __init__(
        self,
        text: str,
        confidence: float,
        processing_time_ms: float,
        engine_name: str,
        page_results: Optional[List[Dict]] = None,
        metadata: Optional[Dict] = None
    ):
        self.text = text
        self.confidence = confidence
        self.processing_time_ms = processing_time_ms
        self.engine_name = engine_name
        self.page_results = page_results or []
        self.metadata = metadata or {}

    def to_dict(self) -> Dict:
        return {
            'text': self.text,
            'confidence': self.confidence,
            'processing_time_ms': self.processing_time_ms,
            'engine_name': self.engine_name,
            'page_results': self.page_results,
            'metadata': self.metadata
        }


class BaseOCREngine(ABC):
    """Abstract base class for OCR engines"""
    
    def __init__(self, name: str):
        self.name = name
        self.logger = logging.getLogger(f"{__name__}.{name}")
    
    @abstractmethod
    def process_image(self, image: np.ndarray) -> Tuple[str, float]:
        """Process a single image and return text and confidence"""
        pass
    
    def process_pdf(self, pdf_content: bytes, dpi: int = 200) -> OCRResult:
        """Process PDF by converting to images"""
        start_time = time.time()
        
        try:
            # Convert PDF to images
            images = convert_from_bytes(pdf_content, dpi=dpi)
            
            all_text = []
            all_confidences = []
            page_results = []
            
            for idx, img in enumerate(images):
                # Convert PIL Image to numpy array
                img_array = np.array(img)
                
                # Process each page
                text, confidence = self.process_image(img_array)
                all_text.append(text)
                all_confidences.append(confidence)
                
                page_results.append({
                    'page': idx + 1,
                    'text': text,
                    'confidence': confidence
                })
            
            # Calculate overall metrics
            combined_text = '\n\n'.join(all_text)
            avg_confidence = np.mean(all_confidences) if all_confidences else 0.0
            processing_time = (time.time() - start_time) * 1000  # Convert to ms
            
            return OCRResult(
                text=combined_text,
                confidence=float(avg_confidence),
                processing_time_ms=processing_time,
                engine_name=self.name,
                page_results=page_results,
                metadata={'total_pages': len(images), 'dpi': dpi}
            )
            
        except Exception as e:
            self.logger.error(f"Error processing PDF: {str(e)}")
            raise
    
    def process_file(self, file_content: bytes, file_type: str) -> OCRResult:
        """Process file based on type (pdf, image)"""
        if file_type.lower() == 'pdf':
            return self.process_pdf(file_content)
        else:
            # Process as image
            start_time = time.time()
            
            # Convert bytes to image
            image = Image.open(io.BytesIO(file_content))
            img_array = np.array(image)
            
            text, confidence = self.process_image(img_array)
            processing_time = (time.time() - start_time) * 1000
            
            return OCRResult(
                text=text,
                confidence=float(confidence),
                processing_time_ms=processing_time,
                engine_name=self.name,
                page_results=[{'page': 1, 'text': text, 'confidence': confidence}],
                metadata={'file_type': file_type}
            )


class PaddleOCREngine(BaseOCREngine):
    """PaddleOCR implementation"""
    
    def __init__(self):
        super().__init__("PaddleOCR")
        if not PADDLE_AVAILABLE:
            raise ImportError("PaddleOCR is not installed. Please install with: pip install paddleocr paddlepaddle opencv-python")
        # Initialize PaddleOCR with English and optimization settings
        self.ocr = PaddleOCR(
            use_angle_cls=True,
            lang='en',
            use_gpu=False,  # Set to True if GPU available
            show_log=False,
            det_db_thresh=0.3,
            rec_batch_num=6
        )
    
    def process_image(self, image: np.ndarray) -> Tuple[str, float]:
        """Process image with PaddleOCR"""
        try:
            # Run OCR
            result = self.ocr.ocr(image, cls=True)
            
            if not result or not result[0]:
                return "", 0.0
            
            # Extract text and confidence scores
            texts = []
            confidences = []
            
            for line in result[0]:
                if line and len(line) >= 2:
                    text_info = line[1]
                    if text_info and len(text_info) >= 2:
                        texts.append(text_info[0])
                        confidences.append(text_info[1])
            
            # Combine results
            combined_text = ' '.join(texts)
            avg_confidence = np.mean(confidences) if confidences else 0.0
            
            return combined_text, float(avg_confidence)
            
        except Exception as e:
            self.logger.error(f"PaddleOCR processing error: {str(e)}")
            return "", 0.0


class TesseractOCREngine(BaseOCREngine):
    """Tesseract OCR implementation"""
    
    def __init__(self):
        super().__init__("Tesseract")
        # Configure Tesseract
        self.config = '--oem 3 --psm 6'  # LSTM OCR Engine Mode with uniform block of text
    
    def process_image(self, image: np.ndarray) -> Tuple[str, float]:
        """Process image with Tesseract"""
        try:
            # Convert to RGB if needed (handle missing cv2)
            if cv2 is not None:
                if len(image.shape) == 2:
                    image = cv2.cvtColor(image, cv2.COLOR_GRAY2RGB)
                elif image.shape[2] == 4:
                    image = cv2.cvtColor(image, cv2.COLOR_RGBA2RGB)
            else:
                # Use PIL for conversion if cv2 not available
                if len(image.shape) == 2:
                    # Grayscale to RGB
                    image = np.stack((image,)*3, axis=-1)
                elif image.shape[2] == 4:
                    # RGBA to RGB
                    image = image[:, :, :3]
            
            # Get detailed data including confidence
            data = pytesseract.image_to_data(image, config=self.config, output_type=pytesseract.Output.DICT)
            
            # Extract text and calculate confidence
            texts = []
            confidences = []
            
            for i in range(len(data['text'])):
                conf = float(data['conf'][i])
                text = str(data['text'][i]).strip()
                
                if conf > 0 and text:  # Tesseract uses -1 for no confidence
                    texts.append(text)
                    confidences.append(conf / 100.0)  # Convert to 0-1 scale
            
            # Combine results
            combined_text = ' '.join(texts)
            avg_confidence = np.mean(confidences) if confidences else 0.0
            
            return combined_text, float(avg_confidence)
            
        except Exception as e:
            self.logger.error(f"Tesseract processing error: {str(e)}")
            return "", 0.0


class OCREngineFactory:
    """Factory for creating OCR engine instances"""
    
    _engines = {
        'paddleocr': PaddleOCREngine,
        'tesseract': TesseractOCREngine
    }
    
    @classmethod
    def create_engine(cls, engine_name: str) -> BaseOCREngine:
        """Create an OCR engine instance"""
        if engine_name.lower() == 'paddleocr' and not PADDLE_AVAILABLE:
            logger.warning("PaddleOCR not available, using Tesseract instead")
            return TesseractOCREngine()
        
        engine_class = cls._engines.get(engine_name.lower())
        if not engine_class:
            raise ValueError(f"Unknown OCR engine: {engine_name}")
        return engine_class()
    
    @classmethod
    def get_available_engines(cls) -> List[str]:
        """Get list of available engine names"""
        return list(cls._engines.keys())


# Initialize engines on module load for better performance
_paddle_engine = None
_tesseract_engine = None


def get_ocr_engine(engine_name: str) -> BaseOCREngine:
    """Get or create OCR engine instance (cached for performance)"""
    global _paddle_engine, _tesseract_engine
    
    if engine_name.lower() == 'paddleocr':
        if not PADDLE_AVAILABLE:
            logger.warning(f"PaddleOCR requested but not available, using Tesseract instead")
            if _tesseract_engine is None:
                _tesseract_engine = TesseractOCREngine()
            return _tesseract_engine
        if _paddle_engine is None:
            _paddle_engine = PaddleOCREngine()
        return _paddle_engine
    elif engine_name.lower() == 'tesseract':
        if _tesseract_engine is None:
            _tesseract_engine = TesseractOCREngine()
        return _tesseract_engine
    else:
        return OCREngineFactory.create_engine(engine_name)
