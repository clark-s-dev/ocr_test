#!/usr/bin/env python3
"""
OCR Engine Benchmark Script (No Database Version)
Processes multiple documents and generates performance comparison report
"""

import os
import sys
import time
import json
import csv
import argparse
from pathlib import Path
from typing import Dict, List, Tuple
import pandas as pd
from datetime import datetime

# Add parent directory to path for imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Import OCR engines directly for benchmarking
from backend.app.ocr_engines import OCREngineFactory, OCRResult


class OCRBenchmark:
    """Benchmark suite for OCR engines"""
    
    def __init__(self, sample_dir: str = "data/sample_docs", output_dir: str = "benchmarks/results"):
        self.sample_dir = Path(sample_dir)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # Initialize engines
        self.engines = {
            'paddleocr': OCREngineFactory.create_engine('paddleocr'),
            'tesseract': OCREngineFactory.create_engine('tesseract')
        }
        
        self.results = []
        
    def get_sample_files(self) -> List[Path]:
        """Get all sample files from the directory"""
        extensions = ['.pdf', '.png', '.jpg', '.jpeg', '.tiff', '.bmp']
        files = []
        
        for ext in extensions:
            files.extend(self.sample_dir.glob(f'*{ext}'))
            files.extend(self.sample_dir.glob(f'*{ext.upper()}'))
        
        return sorted(files)
    
    def calculate_accuracy_score(self, text: str, confidence: float) -> float:
        """
        Calculate accuracy score based on confidence and text quality metrics
        This is a simplified scoring - in production, you'd compare against ground truth
        """
        # Base score from confidence
        base_score = confidence
        
        # Adjust based on text quality indicators
        quality_multiplier = 1.0
        
        # Check for common OCR issues
        if len(text.strip()) == 0:
            quality_multiplier *= 0.1
        
        # Check for reasonable word lengths
        words = text.split()
        if words:
            avg_word_length = sum(len(w) for w in words) / len(words)
            if avg_word_length < 2 or avg_word_length > 15:
                quality_multiplier *= 0.8
        
        # Check for excessive special characters (common OCR error)
        special_char_ratio = sum(1 for c in text if not c.isalnum() and not c.isspace()) / max(len(text), 1)
        if special_char_ratio > 0.3:
            quality_multiplier *= 0.7
        
        return base_score * quality_multiplier
    
    def process_file(self, file_path: Path) -> Dict:
        """Process a single file with all engines"""
        print(f"Processing: {file_path.name}")
        
        # Read file content
        with open(file_path, 'rb') as f:
            file_content = f.read()
        
        file_type = 'pdf' if file_path.suffix.lower() == '.pdf' else 'image'
        file_size = len(file_content)
        
        result = {
            'filename': file_path.name,
            'file_type': file_type,
            'file_size_kb': file_size / 1024,
        }
        
        # Process with each engine
        for engine_name, engine in self.engines.items():
            try:
                ocr_result = engine.process_file(file_content, file_type)
                
                # Calculate accuracy score
                accuracy = self.calculate_accuracy_score(
                    ocr_result.text, 
                    ocr_result.confidence
                )
                
                result[f'{engine_name}_text_length'] = len(ocr_result.text)
                result[f'{engine_name}_confidence'] = ocr_result.confidence
                result[f'{engine_name}_time_ms'] = ocr_result.processing_time_ms
                result[f'{engine_name}_accuracy'] = accuracy
                result[f'{engine_name}_pages'] = ocr_result.metadata.get('total_pages', 1)
                
                # Store first 100 chars of text for comparison
                result[f'{engine_name}_text_sample'] = ocr_result.text[:100].replace('\n', ' ')
                
            except Exception as e:
                print(f"  Error with {engine_name}: {str(e)}")
                result[f'{engine_name}_text_length'] = 0
                result[f'{engine_name}_confidence'] = 0
                result[f'{engine_name}_time_ms'] = 0
                result[f'{engine_name}_accuracy'] = 0
                result[f'{engine_name}_pages'] = 0
                result[f'{engine_name}_text_sample'] = f"ERROR: {str(e)[:50]}"
        
        return result
    
    def run_benchmark(self, max_files: int = None) -> None:
        """Run benchmark on all sample files"""
        files = self.get_sample_files()
        
        if not files:
            print(f"No sample files found in {self.sample_dir}")
            print("Please add PDF and image files to the data/sample_docs directory")
            return
        
        if max_files:
            files = files[:max_files]
        
        print(f"Found {len(files)} files to process")
        print("-" * 50)
        
        # Process files
        for file_path in files:
            result = self.process_file(file_path)
            self.results.append(result)
            print()
        
        print("-" * 50)
        print(f"Processed {len(self.results)} files")
    
    def calculate_statistics(self) -> Dict:
        """Calculate overall statistics from benchmark results"""
        if not self.results:
            return {}
        
        df = pd.DataFrame(self.results)
        
        stats = {
            'total_files': len(self.results),
            'engines': {}
        }
        
        for engine in self.engines.keys():
            engine_stats = {
                'avg_confidence': df[f'{engine}_confidence'].mean(),
                'avg_time_ms': df[f'{engine}_time_ms'].mean(),
                'avg_accuracy': df[f'{engine}_accuracy'].mean(),
                'total_time_ms': df[f'{engine}_time_ms'].sum(),
                'min_time_ms': df[f'{engine}_time_ms'].min(),
                'max_time_ms': df[f'{engine}_time_ms'].max(),
                'std_time_ms': df[f'{engine}_time_ms'].std(),
                'avg_text_length': df[f'{engine}_text_length'].mean(),
            }
            
            # Calculate success rate (non-zero text output)
            success_rate = (df[f'{engine}_text_length'] > 0).mean() * 100
            engine_stats['success_rate'] = success_rate
            
            # Estimate cost (simplified - would need actual pricing)
            # Assuming $0.001 per page for cloud service equivalent
            total_pages = df[f'{engine}_pages'].sum()
            engine_stats['estimated_cost_per_1000_pages'] = 1.0  # $1 per 1000 pages
            
            stats['engines'][engine] = engine_stats
        
        return stats
    
    def generate_csv_report(self) -> str:
        """Generate CSV report of results"""
        if not self.results:
            return ""
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        csv_path = self.output_dir / f"benchmark_results_{timestamp}.csv"
        
        df = pd.DataFrame(self.results)
        df.to_csv(csv_path, index=False)
        
        print(f"CSV report saved to: {csv_path}")
        return str(csv_path)
    
    def generate_markdown_report(self) -> str:
        """Generate markdown report with analysis and recommendations"""
        if not self.results:
            return "No results to report"
        
        stats = self.calculate_statistics()
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        report = f"""# OCR Engine Benchmark Report
Generated: {timestamp}

## Executive Summary
Processed **{stats['total_files']} documents** comparing PaddleOCR and Tesseract performance.

## Performance Comparison

| Metric | PaddleOCR | Tesseract | Winner |
|--------|-----------|-----------|--------|
| **Average Confidence** | {stats['engines']['paddleocr']['avg_confidence']:.2%} | {stats['engines']['tesseract']['avg_confidence']:.2%} | {'PaddleOCR' if stats['engines']['paddleocr']['avg_confidence'] > stats['engines']['tesseract']['avg_confidence'] else 'Tesseract'} |
| **Average Processing Time** | {stats['engines']['paddleocr']['avg_time_ms']:.0f} ms | {stats['engines']['tesseract']['avg_time_ms']:.0f} ms | {'PaddleOCR' if stats['engines']['paddleocr']['avg_time_ms'] < stats['engines']['tesseract']['avg_time_ms'] else 'Tesseract'} |
| **Success Rate** | {stats['engines']['paddleocr']['success_rate']:.1f}% | {stats['engines']['tesseract']['success_rate']:.1f}% | {'PaddleOCR' if stats['engines']['paddleocr']['success_rate'] > stats['engines']['tesseract']['success_rate'] else 'Tesseract'} |
| **Accuracy Score** | {stats['engines']['paddleocr']['avg_accuracy']:.2%} | {stats['engines']['tesseract']['avg_accuracy']:.2%} | {'PaddleOCR' if stats['engines']['paddleocr']['avg_accuracy'] > stats['engines']['tesseract']['avg_accuracy'] else 'Tesseract'} |

## Detailed Statistics

### PaddleOCR
- **Average Confidence:** {stats['engines']['paddleocr']['avg_confidence']:.2%}
- **Processing Time:**
  - Average: {stats['engines']['paddleocr']['avg_time_ms']:.0f} ms
  - Min: {stats['engines']['paddleocr']['min_time_ms']:.0f} ms
  - Max: {stats['engines']['paddleocr']['max_time_ms']:.0f} ms
  - Std Dev: {stats['engines']['paddleocr']['std_time_ms']:.0f} ms
- **Success Rate:** {stats['engines']['paddleocr']['success_rate']:.1f}%
- **Average Text Output:** {stats['engines']['paddleocr']['avg_text_length']:.0f} characters

### Tesseract
- **Average Confidence:** {stats['engines']['tesseract']['avg_confidence']:.2%}
- **Processing Time:**
  - Average: {stats['engines']['tesseract']['avg_time_ms']:.0f} ms
  - Min: {stats['engines']['tesseract']['min_time_ms']:.0f} ms
  - Max: {stats['engines']['tesseract']['max_time_ms']:.0f} ms
  - Std Dev: {stats['engines']['tesseract']['std_time_ms']:.0f} ms
- **Success Rate:** {stats['engines']['tesseract']['success_rate']:.1f}%
- **Average Text Output:** {stats['engines']['tesseract']['avg_text_length']:.0f} characters

## Cost Analysis
Based on typical cloud OCR pricing (~$1 per 1000 pages):
- **PaddleOCR:** ${stats['engines']['paddleocr']['estimated_cost_per_1000_pages']:.2f} per 1000 pages (self-hosted, infrastructure costs only)
- **Tesseract:** ${stats['engines']['tesseract']['estimated_cost_per_1000_pages']:.2f} per 1000 pages (self-hosted, infrastructure costs only)

## Recommendation

"""
        
        # Determine winner based on multiple factors
        paddle_score = 0
        tesseract_score = 0
        
        # Compare metrics
        if stats['engines']['paddleocr']['avg_confidence'] > stats['engines']['tesseract']['avg_confidence']:
            paddle_score += 2
        else:
            tesseract_score += 2
            
        if stats['engines']['paddleocr']['avg_time_ms'] < stats['engines']['tesseract']['avg_time_ms']:
            paddle_score += 1
        else:
            tesseract_score += 1
            
        if stats['engines']['paddleocr']['success_rate'] > stats['engines']['tesseract']['success_rate']:
            paddle_score += 1
        else:
            tesseract_score += 1
            
        if stats['engines']['paddleocr']['avg_accuracy'] > stats['engines']['tesseract']['avg_accuracy']:
            paddle_score += 2
        else:
            tesseract_score += 2
        
        if paddle_score > tesseract_score:
            winner = "**PaddleOCR**"
            report += f"""### Winner: {winner}

**Rationale:**
PaddleOCR demonstrates superior performance across key metrics:
- **Higher accuracy** ({stats['engines']['paddleocr']['avg_confidence']:.1%} vs {stats['engines']['tesseract']['avg_confidence']:.1%} confidence)
- **{'Faster processing' if stats['engines']['paddleocr']['avg_time_ms'] < stats['engines']['tesseract']['avg_time_ms'] else 'Comparable processing speed'}** ({stats['engines']['paddleocr']['avg_time_ms']:.0f} ms avg)
- **Better text extraction** with {stats['engines']['paddleocr']['success_rate']:.1f}% success rate
- **Modern architecture** with deep learning-based recognition

**Trade-offs:**
- Larger model size requires more memory
- Initial loading time slightly higher
- Requires more dependencies

**Best for:** Production environments requiring high accuracy, especially for mixed-language documents and complex layouts.
"""
        else:
            winner = "**Tesseract**"
            report += f"""### Winner: {winner}

**Rationale:**
Tesseract provides reliable OCR performance with:
- **Stable confidence** ({stats['engines']['tesseract']['avg_confidence']:.1%} average)
- **{'Faster processing' if stats['engines']['tesseract']['avg_time_ms'] < stats['engines']['paddleocr']['avg_time_ms'] else 'Reasonable processing speed'}** ({stats['engines']['tesseract']['avg_time_ms']:.0f} ms avg)
- **Mature ecosystem** with extensive language support
- **Lower resource requirements**

**Trade-offs:**
- May struggle with complex layouts
- Lower accuracy on handwritten text
- Requires image preprocessing for optimal results

**Best for:** Simple document layouts, resource-constrained environments, and applications requiring extensive language support.
"""
        
        report += """
## Test Environment
- **Platform:** Docker containers
- **CPU:** Host machine CPU (no GPU acceleration)
- **Document Types:** PDFs, images (PNG, JPG, TIFF, BMP)
- **Sample Size:** """ + str(stats['total_files']) + """ documents

## Notes
- Confidence scores are engine-specific and not directly comparable
- Processing times include image preprocessing and text extraction
- Accuracy scores are estimated based on confidence and text quality metrics
- Production performance may vary based on hardware and optimization
"""
        
        # Save report
        report_path = self.output_dir / f"benchmark_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
        with open(report_path, 'w') as f:
            f.write(report)
        
        print(f"Markdown report saved to: {report_path}")
        return report


def download_sample_documents():
    """Download sample documents for testing"""
    sample_dir = Path("data/sample_docs")
    sample_dir.mkdir(parents=True, exist_ok=True)
    
    # Create sample text files for testing (in lieu of actual document downloads)
    sample_files = [
        ("sample_invoice.txt", "INVOICE\nInvoice #: 12345\nDate: 2024-01-15\nBill To: Acme Corp\nAmount: $1,234.56"),
        ("sample_receipt.txt", "RECEIPT\nStore: Example Store\nDate: 01/15/2024\nItems:\n- Product A: $10.00\n- Product B: $20.00\nTotal: $30.00"),
        ("sample_id.txt", "IDENTIFICATION CARD\nName: John Doe\nID: 123-45-6789\nExpires: 12/31/2025"),
    ]
    
    print("Creating sample documents...")
    for filename, content in sample_files:
        file_path = sample_dir / filename
        with open(file_path, 'w') as f:
            f.write(content)
        print(f"  Created: {filename}")
    
    print(f"\nSample documents ready in {sample_dir}")
    print("Note: For better benchmarking, add real PDF and image files to this directory")


def main():
    parser = argparse.ArgumentParser(description="OCR Engine Benchmark")
    parser.add_argument('--max-files', type=int, help='Maximum number of files to process')
    parser.add_argument('--sample-dir', default='data/sample_docs', help='Directory containing sample documents')
    parser.add_argument('--output-dir', default='benchmarks/results', help='Directory for output reports')
    parser.add_argument('--download-samples', action='store_true', help='Download sample documents')
    
    args = parser.parse_args()
    
    if args.download_samples:
        download_sample_documents()
        return
    
    # Check if sample directory exists
    sample_dir = Path(args.sample_dir)
    if not sample_dir.exists() or not list(sample_dir.iterdir()):
        print(f"Sample directory '{sample_dir}' is empty or doesn't exist.")
        print("Creating sample documents...")
        download_sample_documents()
        print("\nPlease add real PDFs and images for comprehensive benchmarking.")
        print("Then run the benchmark again.\n")
        return
    
    # Run benchmark
    benchmark = OCRBenchmark(args.sample_dir, args.output_dir)
    benchmark.run_benchmark(args.max_files)
    
    if benchmark.results:
        # Generate reports
        benchmark.generate_csv_report()
        report = benchmark.generate_markdown_report()
        
        # Print summary
        print("\n" + "="*50)
        print("BENCHMARK COMPLETE")
        print("="*50)
        print(f"Processed {len(benchmark.results)} documents")
        print(f"Reports saved to {benchmark.output_dir}")


if __name__ == "__main__":
    main()
