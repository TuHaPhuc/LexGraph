import React, { useState, useRef, useEffect } from 'react';
import { X, FileText, ZoomIn, ZoomOut, Loader2, AlertCircle, ChevronLeft, ChevronRight } from 'lucide-react';

/**
 * PDF Viewer Panel with bounding box highlighting
 * Displays parsed PDF content with green boxes around text regions (pre-drawn by server)
 */
function PdfViewerPanel({ 
  isOpen, 
  onClose, 
  citation,
  onParse 
}) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [pdfData, setPdfData] = useState(null);
  const [currentPageIndex, setCurrentPageIndex] = useState(0);
  const [zoom, setZoom] = useState(1);
  const containerRef = useRef(null);

  // Reset when citation changes
  useEffect(() => {
    if (citation) {
      setPdfData(null);
      setError(null);
      setCurrentPageIndex(0);
      loadPdfContent(citation);
    }
  }, [citation]);

  async function loadPdfContent(citationText) {
    setLoading(true);
    setError(null);
    
    try {
      const response = await fetch('/api/pdf/parse', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ citation: citationText })
      });
      
      const data = await response.json();
      
      if (data.status === 'error') {
        setError(data.message);
      } else {
        setPdfData(data);
        if (onParse) onParse(data);
      }
    } catch (err) {
      setError(`Failed to load PDF: ${err.message}`);
    } finally {
      setLoading(false);
    }
  }

  if (!isOpen) return null;

  const totalPages = pdfData?.page_images?.length || 0;
  const hasImages = totalPages > 0;
  const currentImage = hasImages ? pdfData.page_images[currentPageIndex] : null;

  return (
    <div className="w-[550px] flex-shrink-0 border-l border-gray-200 bg-gray-50 flex flex-col h-full overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-gray-200 bg-white">
        <div className="flex items-center gap-2">
          <FileText size={20} className="text-blue-600" />
          <div>
            <h3 className="font-semibold text-gray-800 text-sm">PDF Viewer</h3>
            {pdfData?.article && (
              <p className="text-xs text-gray-500">{pdfData.article}</p>
            )}
          </div>
        </div>
        <button
          onClick={onClose}
          className="p-1.5 hover:bg-gray-100 rounded-lg transition-colors"
        >
          <X size={18} className="text-gray-500" />
        </button>
      </div>

      {/* Toolbar */}
      {hasImages && (
        <div className="flex items-center justify-between px-4 py-2 border-b border-gray-200 bg-white">
          <div className="flex items-center gap-2">
            <button
              onClick={() => setCurrentPageIndex(i => Math.max(0, i - 1))}
              disabled={currentPageIndex === 0}
              className="p-1.5 hover:bg-gray-100 rounded disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <ChevronLeft size={16} />
            </button>
            <span className="text-sm text-gray-600">
              Page {currentPageIndex + 1} / {totalPages}
            </span>
            <button
              onClick={() => setCurrentPageIndex(i => Math.min(totalPages - 1, i + 1))}
              disabled={currentPageIndex >= totalPages - 1}
              className="p-1.5 hover:bg-gray-100 rounded disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <ChevronRight size={16} />
            </button>
          </div>
          
          <div className="flex items-center gap-1">
            <button
              onClick={() => setZoom(z => Math.max(0.5, z - 0.25))}
              className="p-1.5 hover:bg-gray-100 rounded"
              title="Zoom out"
            >
              <ZoomOut size={16} />
            </button>
            <span className="text-xs text-gray-500 w-12 text-center">{Math.round(zoom * 100)}%</span>
            <button
              onClick={() => setZoom(z => Math.min(2, z + 0.25))}
              className="p-1.5 hover:bg-gray-100 rounded"
              title="Zoom in"
            >
              <ZoomIn size={16} />
            </button>
          </div>
        </div>
      )}

      {/* Content */}
      <div 
        ref={containerRef}
        className="flex-1 overflow-auto p-4"
      >
        {loading && (
          <div className="flex flex-col items-center justify-center h-full text-gray-500">
            <Loader2 size={32} className="animate-spin text-blue-500 mb-3" />
            <p className="text-sm">Đang tải...</p>
          </div>
        )}

        {error && (
          <div className="flex flex-col items-center justify-center h-full text-red-500">
            <AlertCircle size={32} className="mb-3" />
            <p className="text-sm font-medium">Error</p>
            <p className="text-xs text-red-400 mt-1 text-center max-w-xs">{error}</p>
            <button
              onClick={() => loadPdfContent(citation)}
              className="mt-4 px-4 py-2 bg-red-100 text-red-600 rounded-lg text-sm hover:bg-red-200"
            >
              Try Again
            </button>
          </div>
        )}

        {!loading && !error && pdfData && (
          <div className="space-y-4">
            {/* PDF Info */}
            <div className="bg-white rounded-lg p-3 shadow-sm border border-gray-200">
              <div className="flex items-center gap-2 mb-2">
                <FileText size={16} className="text-blue-500" />
                <span className="font-medium text-sm text-gray-800">{pdfData.pdf_file}</span>
                {pdfData.cached && (
                  <span className="text-xs bg-green-100 text-green-600 px-2 py-0.5 rounded">
                    Cached
                  </span>
                )}
              </div>
              <p className="text-xs text-gray-500 mb-2">
                Pages: {pdfData.pages?.join(', ')} • {pdfData.chunks?.length || 0} text blocks
              </p>
              {/* Legend */}
              <div className="flex flex-wrap gap-2 pt-2 border-t border-gray-100">
                <span className="text-[10px] px-1.5 py-0.5 rounded text-white bg-green-500">TEXT</span>
                <span className="text-[10px] px-1.5 py-0.5 rounded text-white bg-orange-500">TABLE</span>
                <span className="text-[10px] px-1.5 py-0.5 rounded text-white bg-blue-500">FIGURE</span>
                <span className="text-[10px] px-1.5 py-0.5 rounded text-white bg-purple-500">LOGO</span>
                <span className="text-[10px] px-1.5 py-0.5 rounded text-white bg-pink-500">MARGINALIA</span>
              </div>
            </div>

            {/* PDF page image with pre-drawn bounding boxes */}
            {hasImages ? (
              <div className="bg-white rounded-lg shadow-sm border border-gray-200 overflow-hidden">
                <img 
                  src={`data:image/png;base64,${currentImage.image_base64}`}
                  alt={`Page ${currentPageIndex + 1}`}
                  className="w-full h-auto"
                  style={{ 
                    transform: `scale(${zoom})`,
                    transformOrigin: 'top left',
                    maxWidth: zoom > 1 ? 'none' : '100%'
                  }}
                />
              </div>
            ) : (
              /* No images - show markdown content with simulated bounding boxes */
              <div className="space-y-4">
                {/* Markdown Content */}
                <div className="bg-white rounded-lg p-4 shadow-sm border border-gray-200">
                  <h4 className="font-medium text-gray-700 mb-3 text-sm flex items-center gap-2">
                    <FileText size={16} className="text-blue-500" />
                    Parsed Content
                  </h4>
                  <div className="prose prose-sm max-w-none text-gray-600 whitespace-pre-wrap text-sm leading-relaxed max-h-[400px] overflow-y-auto">
                    {pdfData.markdown || 'No content extracted'}
                  </div>
                </div>
              </div>
            )}

            {/* Text chunks list - show all chunks when no images */}
            {pdfData.chunks?.length > 0 && (
              <div className="bg-white rounded-lg p-3 shadow-sm border border-gray-200">
                <h4 className="font-medium text-gray-700 mb-2 text-sm flex items-center gap-2">
                  <span className="w-3 h-3 bg-green-500 rounded"></span>
                  Detected Text Blocks ({pdfData.chunks.length})
                </h4>
                <div className="space-y-2 max-h-80 overflow-y-auto">
                  {pdfData.chunks
                    .filter(c => hasImages ? c.grounding?.page === currentPageIndex : true)
                    .map((chunk, idx) => (
                    <div 
                      key={idx}
                      className="text-xs text-gray-600 p-2 bg-gray-50 rounded border-l-2 border-green-400 hover:bg-green-50 transition-colors"
                    >
                      {chunk.grounding?.box && (
                        <div className="font-mono text-gray-400 mb-1 text-[10px]">
                          Page {(chunk.grounding?.page || 0) + 1} • Box: ({Math.round(chunk.grounding?.box?.left * 100)}%, {Math.round(chunk.grounding?.box?.top * 100)}%) to ({Math.round(chunk.grounding?.box?.right * 100)}%, {Math.round(chunk.grounding?.box?.bottom * 100)}%)
                        </div>
                      )}
                      <div className="whitespace-pre-wrap leading-relaxed">
                        {chunk.markdown?.substring(0, 300)}
                        {chunk.markdown?.length > 300 && '...'}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {!loading && !error && !pdfData && citation && (
          <div className="flex flex-col items-center justify-center h-full text-gray-500">
            <FileText size={48} className="mb-3 text-gray-300" />
            <p className="text-sm">Click "View PDF" on a citation</p>
            <p className="text-xs text-gray-400 mt-1">to see the original document</p>
          </div>
        )}
      </div>
    </div>
  );
}

export default PdfViewerPanel;
