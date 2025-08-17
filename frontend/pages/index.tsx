import React, { useState, useCallback, useEffect } from 'react'
import { useDropzone } from 'react-dropzone'
import axios from 'axios'
import type { NextPage } from 'next'

interface OCRResult {
  text: string
  full_text: string
  confidence: number
  processing_time_ms: number
  page_count: number
}

interface ProcessingResult {
  filename: string
  file_type: string
  file_size: number
  results: {
    paddleocr: OCRResult
    tesseract: OCRResult
  }
}

interface SessionStats {
  total_documents: number
  paddleocr: {
    avg_confidence: number
    avg_time_ms: number
    min_time_ms: number
    max_time_ms: number
  }
  tesseract: {
    avg_confidence: number
    avg_time_ms: number
    min_time_ms: number
    max_time_ms: number
  }
}

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

const Home: NextPage = () => {
  const [processing, setProcessing] = useState(false)
  const [uploadProgress, setUploadProgress] = useState(0)
  const [currentResult, setCurrentResult] = useState<ProcessingResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [sessionStats, setSessionStats] = useState<SessionStats | null>(null)
  const [recentDocuments, setRecentDocuments] = useState<ProcessingResult[]>([])

  // Fetch session stats on mount and after processing
  useEffect(() => {
    fetchSessionStats()
  }, [])

  const fetchSessionStats = async () => {
    try {
      const [statsResponse, recentResponse] = await Promise.all([
        axios.get(`${API_URL}/api/session-stats`),
        axios.get(`${API_URL}/api/recent-documents`)
      ])
      setSessionStats(statsResponse.data)
      setRecentDocuments(recentResponse.data.documents)
    } catch (err) {
      console.error('Failed to fetch session data:', err)
    }
  }

  const processFile = async (file: File) => {
    setProcessing(true)
    setError(null)
    setUploadProgress(0)
    
    const formData = new FormData()
    formData.append('file', file)
    
    try {
      const response = await axios.post(`${API_URL}/api/process`, formData, {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
        onUploadProgress: (progressEvent) => {
          if (progressEvent.total) {
            const progress = Math.round((progressEvent.loaded * 100) / progressEvent.total)
            setUploadProgress(progress)
          }
        },
      })
      
      setCurrentResult(response.data)
      // Refresh session stats after processing
      fetchSessionStats()
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Processing failed')
      console.error('Processing error:', err)
    } finally {
      setProcessing(false)
      setUploadProgress(0)
    }
  }

  const onDrop = useCallback((acceptedFiles: File[]) => {
    if (acceptedFiles.length > 0) {
      processFile(acceptedFiles[0])
    }
  }, [])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: {
      'application/pdf': ['.pdf'],
      'image/*': ['.png', '.jpg', '.jpeg', '.tiff', '.bmp']
    },
    maxFiles: 1,
    disabled: processing
  })

  const getConfidenceColor = (confidence: number) => {
    if (confidence >= 90) return 'text-green-600'
    if (confidence >= 70) return 'text-yellow-600'
    return 'text-red-600'
  }

  const getTimeColor = (time: number) => {
    if (time <= 1000) return 'text-green-600'
    if (time <= 3000) return 'text-yellow-600'
    return 'text-red-600'
  }

  const getWinner = () => {
    if (!currentResult) return null
    
    const paddleScore = 
      (currentResult.results.paddleocr.confidence / 100) * 0.7 +
      (1 - Math.min(currentResult.results.paddleocr.processing_time_ms / 5000, 1)) * 0.3
    
    const tesseractScore = 
      (currentResult.results.tesseract.confidence / 100) * 0.7 +
      (1 - Math.min(currentResult.results.tesseract.processing_time_ms / 5000, 1)) * 0.3
    
    return paddleScore > tesseractScore ? 'PaddleOCR' : 'Tesseract'
  }

  return (
    <div className="ocr-container">
      {/* Header */}
      <header className="ocr-header">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <h1 className="ocr-header__title">OCR Engine Comparison</h1>
          <p className="ocr-header__subtitle">Compare PaddleOCR and Tesseract performance on your documents (No Database)</p>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* Upload Zone */}
        <div className="mb-8">
          <div
            {...getRootProps()}
            className={`upload-zone ${
              isDragActive ? 'upload-zone--active' : 
              error ? 'upload-zone--error' : 
              'upload-zone--idle'
            }`}
          >
            <input {...getInputProps()} />
            <svg className="upload-zone__icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
                d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
            </svg>
            {processing ? (
              <div className="mt-4">
                <p className="upload-zone__text">Processing document...</p>
                <div className="mt-4 w-64 mx-auto">
                  <div className="progress-bar">
                    <div 
                      className="progress-bar__fill"
                      style={{ width: `${uploadProgress}%` }}
                    />
                  </div>
                  <p className="text-xs text-gray-500 mt-2">{uploadProgress}% uploaded</p>
                </div>
              </div>
            ) : isDragActive ? (
              <p className="upload-zone__text">Drop the file here...</p>
            ) : (
              <>
                <p className="upload-zone__text">
                  Drag & drop a document here, or click to select
                </p>
                <p className="upload-zone__hint">
                  Supports PDF, PNG, JPG, JPEG, TIFF, BMP
                </p>
              </>
            )}
            {error && (
              <p className="mt-4 text-sm text-red-600">{error}</p>
            )}
          </div>
        </div>

        {/* Results Comparison */}
        {currentResult && (
          <div className="mb-8">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-xl font-semibold text-gray-800">
                Results for: {currentResult.filename}
              </h2>
              {getWinner() && (
                <span className="px-4 py-2 bg-green-100 text-green-800 rounded-full text-sm font-medium">
                  🏆 Winner: {getWinner()}
                </span>
              )}
            </div>
            
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {/* PaddleOCR Result */}
              <div className="result-panel">
                <div className="result-panel__header">
                  <h3 className="result-panel__title">PaddleOCR</h3>
                  <span className={`result-panel__badge ${
                    currentResult.results.paddleocr.confidence >= 80 
                      ? 'result-panel__badge--success' 
                      : 'result-panel__badge--warning'
                  }`}>
                    {currentResult.results.paddleocr.confidence.toFixed(1)}% confidence
                  </span>
                </div>
                <div className="result-panel__content">
                  <div className="result-panel__text">
                    {currentResult.results.paddleocr.text}
                  </div>
                  <div className="result-panel__metrics">
                    <div className="metric-card">
                      <p className="metric-card__label">Processing Time</p>
                      <p className="metric-card__value">
                        <span className={getTimeColor(currentResult.results.paddleocr.processing_time_ms)}>
                          {currentResult.results.paddleocr.processing_time_ms.toFixed(0)}
                        </span>
                        <span className="metric-card__unit">ms</span>
                      </p>
                    </div>
                    <div className="metric-card">
                      <p className="metric-card__label">Pages</p>
                      <p className="metric-card__value">
                        {currentResult.results.paddleocr.page_count}
                      </p>
                    </div>
                  </div>
                </div>
              </div>

              {/* Tesseract Result */}
              <div className="result-panel">
                <div className="result-panel__header">
                  <h3 className="result-panel__title">Tesseract</h3>
                  <span className={`result-panel__badge ${
                    currentResult.results.tesseract.confidence >= 80 
                      ? 'result-panel__badge--success' 
                      : 'result-panel__badge--warning'
                  }`}>
                    {currentResult.results.tesseract.confidence.toFixed(1)}% confidence
                  </span>
                </div>
                <div className="result-panel__content">
                  <div className="result-panel__text">
                    {currentResult.results.tesseract.text}
                  </div>
                  <div className="result-panel__metrics">
                    <div className="metric-card">
                      <p className="metric-card__label">Processing Time</p>
                      <p className="metric-card__value">
                        <span className={getTimeColor(currentResult.results.tesseract.processing_time_ms)}>
                          {currentResult.results.tesseract.processing_time_ms.toFixed(0)}
                        </span>
                        <span className="metric-card__unit">ms</span>
                      </p>
                    </div>
                    <div className="metric-card">
                      <p className="metric-card__label">Pages</p>
                      <p className="metric-card__value">
                        {currentResult.results.tesseract.page_count}
                      </p>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* Visual Comparison */}
            <div className="mt-6 p-4 bg-gray-50 rounded-lg">
              <h3 className="text-sm font-semibold text-gray-700 mb-2">Quick Comparison</h3>
              <div className="grid grid-cols-2 gap-4 text-sm">
                <div>
                  <span className="text-gray-600">Better Confidence: </span>
                  <span className="font-medium">
                    {currentResult.results.paddleocr.confidence > currentResult.results.tesseract.confidence 
                      ? 'PaddleOCR' : 'Tesseract'}
                  </span>
                </div>
                <div>
                  <span className="text-gray-600">Faster Processing: </span>
                  <span className="font-medium">
                    {currentResult.results.paddleocr.processing_time_ms < currentResult.results.tesseract.processing_time_ms 
                      ? 'PaddleOCR' : 'Tesseract'}
                  </span>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Session Statistics */}
        {sessionStats && sessionStats.total_documents > 0 && (
          <div className="mb-8">
            <h2 className="text-xl font-semibold text-gray-800 mb-4">
              Session Statistics ({sessionStats.total_documents} documents)
            </h2>
            <div className="stats-grid">
              <div className="stats-card">
                <h3 className="stats-card__title">PaddleOCR Performance</h3>
                <div className="stats-card__content">
                  <div className="flex justify-between">
                    <span className="text-gray-600">Average Confidence:</span>
                    <span className={`font-semibold ${getConfidenceColor(sessionStats.paddleocr.avg_confidence)}`}>
                      {sessionStats.paddleocr.avg_confidence.toFixed(1)}%
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-gray-600">Average Time:</span>
                    <span className={`font-semibold ${getTimeColor(sessionStats.paddleocr.avg_time_ms)}`}>
                      {sessionStats.paddleocr.avg_time_ms.toFixed(0)} ms
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-gray-600">Time Range:</span>
                    <span className="font-semibold text-gray-700">
                      {sessionStats.paddleocr.min_time_ms.toFixed(0)} - {sessionStats.paddleocr.max_time_ms.toFixed(0)} ms
                    </span>
                  </div>
                </div>
              </div>
              <div className="stats-card">
                <h3 className="stats-card__title">Tesseract Performance</h3>
                <div className="stats-card__content">
                  <div className="flex justify-between">
                    <span className="text-gray-600">Average Confidence:</span>
                    <span className={`font-semibold ${getConfidenceColor(sessionStats.tesseract.avg_confidence)}`}>
                      {sessionStats.tesseract.avg_confidence.toFixed(1)}%
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-gray-600">Average Time:</span>
                    <span className={`font-semibold ${getTimeColor(sessionStats.tesseract.avg_time_ms)}`}>
                      {sessionStats.tesseract.avg_time_ms.toFixed(0)} ms
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-gray-600">Time Range:</span>
                    <span className="font-semibold text-gray-700">
                      {sessionStats.tesseract.min_time_ms.toFixed(0)} - {sessionStats.tesseract.max_time_ms.toFixed(0)} ms
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Recent Documents (Session Only) */}
        {recentDocuments.length > 0 && (
          <div className="mb-8">
            <h2 className="text-xl font-semibold text-gray-800 mb-4">
              Recent Documents (Current Session)
            </h2>
            <div className="document-list">
              {recentDocuments.slice(0, 5).map((doc, index) => (
                <div key={index} className="document-list__item">
                  <div className="document-list__filename">{doc.filename}</div>
                  <div className="document-list__meta">
                    Type: {doc.file_type} | 
                    Size: {(doc.file_size / 1024).toFixed(1)} KB |
                    PaddleOCR: {doc.results.paddleocr.confidence.toFixed(1)}% |
                    Tesseract: {doc.results.tesseract.confidence.toFixed(1)}%
                  </div>
                </div>
              ))}
            </div>
            <p className="text-sm text-gray-500 mt-2">
              * Session data is temporary and will be lost when the server restarts
            </p>
          </div>
        )}

        {/* Instructions */}
        <div className="mt-8 p-6 bg-blue-50 rounded-lg">
          <h3 className="text-lg font-semibold text-blue-900 mb-2">How to Use</h3>
          <ol className="list-decimal list-inside space-y-2 text-blue-800">
            <li>Drag and drop or click to upload a PDF or image file</li>
            <li>Wait for both OCR engines to process your document</li>
            <li>Compare the results side-by-side</li>
            <li>Check confidence scores and processing times</li>
            <li>The winner is determined by a weighted score (70% accuracy, 30% speed)</li>
          </ol>
          <p className="mt-4 text-sm text-blue-700">
            💡 Tip: This simplified version doesn't require a database. Results are shown immediately but aren't saved.
          </p>
        </div>
      </main>
    </div>
  )
}

export default Home