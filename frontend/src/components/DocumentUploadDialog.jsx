import React, { useState, useRef } from 'react';
import { uploadDocument, checkDuplicate } from '../api';
import {
  Upload, X, FileText, AlertTriangle, CheckCircle2, RefreshCw, FilePlus,
} from 'lucide-react';

export default function DocumentUploadDialog({ onClose, onSuccess }) {
  const [file, setFile] = useState(null);
  const [dragOver, setDragOver] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [checking, setChecking] = useState(false);
  const [duplicates, setDuplicates] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const fileInputRef = useRef(null);

  function handleDrop(e) {
    e.preventDefault();
    setDragOver(false);
    const dropped = e.dataTransfer.files[0];
    if (dropped && dropped.name.toLowerCase().endsWith('.pdf')) {
      selectFile(dropped);
    } else {
      setError('Chỉ hỗ trợ file PDF');
    }
  }

  function handleFileSelect(e) {
    const selected = e.target.files[0];
    if (selected) selectFile(selected);
  }

  async function selectFile(f) {
    setFile(f);
    setError('');
    setResult(null);
    setDuplicates(null);

    // Auto-check for duplicates
    setChecking(true);
    try {
      const res = await checkDuplicate(f);
      if (res.is_duplicate) {
        setDuplicates(res.matches);
      }
    } catch (err) {
      // Non-blocking — just skip duplicate check
      console.warn('Duplicate check failed:', err);
    } finally {
      setChecking(false);
    }
  }

  async function handleUpload(force = false) {
    if (!file) return;
    setUploading(true);
    setError('');
    try {
      const res = await uploadDocument(file, force);
      if (res.status === 'duplicate' && !force) {
        setDuplicates(res.duplicates);
      } else {
        setResult(res);
        setTimeout(() => onSuccess(), 1500);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  }

  function formatSize(bytes) {
    if (bytes < 1024) return bytes + ' B';
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
    return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
  }

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4" onClick={onClose}>
      <div className="bg-white rounded-xl shadow-xl max-w-lg w-full" onClick={e => e.stopPropagation()}>
        {/* Header */}
        <div className="flex items-center justify-between p-5 border-b border-gray-200">
          <div className="flex items-center gap-2">
            <FilePlus size={20} className="text-blue-600" />
            <h2 className="text-lg font-semibold text-gray-800">Tải lên văn bản PDF</h2>
          </div>
          <button onClick={onClose} className="p-1 hover:bg-gray-100 rounded-lg">
            <X size={18} />
          </button>
        </div>

        <div className="p-5 space-y-4">
          {/* Upload success */}
          {result && result.status === 'success' && (
            <div className="flex items-center gap-3 p-4 bg-green-50 border border-green-200 rounded-lg">
              <CheckCircle2 size={24} className="text-green-600 flex-shrink-0" />
              <div>
                <p className="font-medium text-green-800">Tải lên thành công!</p>
                <p className="text-sm text-green-700">
                  {result.filename} ({formatSize(result.size_bytes)})
                </p>
              </div>
            </div>
          )}

          {/* Error */}
          {error && (
            <div className="flex items-center gap-2 p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-700">
              <AlertTriangle size={16} />
              <span>{error}</span>
            </div>
          )}

          {/* Drop zone */}
          {!result && (
            <div
              onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
              onDragLeave={() => setDragOver(false)}
              onDrop={handleDrop}
              onClick={() => fileInputRef.current?.click()}
              className={`border-2 border-dashed rounded-xl p-8 text-center cursor-pointer transition-colors ${
                dragOver
                  ? 'border-blue-400 bg-blue-50'
                  : file
                    ? 'border-green-300 bg-green-50'
                    : 'border-gray-300 hover:border-gray-400 hover:bg-gray-50'
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf"
                className="hidden"
                onChange={handleFileSelect}
              />

              {file ? (
                <div className="flex items-center justify-center gap-3">
                  <FileText size={28} className="text-green-600" />
                  <div className="text-left">
                    <p className="font-medium text-gray-800">{file.name}</p>
                    <p className="text-sm text-gray-500">{formatSize(file.size)}</p>
                  </div>
                  <button
                    onClick={(e) => { e.stopPropagation(); setFile(null); setDuplicates(null); setError(''); }}
                    className="p-1 hover:bg-gray-200 rounded"
                  >
                    <X size={16} />
                  </button>
                </div>
              ) : (
                <>
                  <Upload size={32} className="mx-auto text-gray-400 mb-3" />
                  <p className="text-sm text-gray-600 mb-1">Kéo thả file PDF vào đây</p>
                  <p className="text-xs text-gray-400">hoặc click để chọn file</p>
                </>
              )}
            </div>
          )}

          {/* Checking indicator */}
          {checking && (
            <div className="flex items-center gap-2 text-sm text-gray-500">
              <RefreshCw size={14} className="animate-spin" />
              Kiểm tra trùng lặp...
            </div>
          )}

          {/* Duplicate warning */}
          {duplicates && duplicates.length > 0 && !result && (
            <div className="border border-amber-200 rounded-lg bg-amber-50 p-4">
              <div className="flex items-center gap-2 font-medium text-amber-800 mb-2">
                <AlertTriangle size={16} />
                Phát hiện văn bản có thể trùng lặp
              </div>
              <div className="space-y-2">
                {duplicates.map((d, i) => (
                  <div key={i} className="text-sm bg-white rounded-lg p-3 border border-amber-200">
                    <div className="flex items-center gap-2 mb-1">
                      <span className={`px-1.5 py-0.5 rounded text-xs font-medium ${
                        d.match_type === 'filename' ? 'bg-red-100 text-red-700' :
                        d.match_type === 'law_number' ? 'bg-orange-100 text-orange-700' :
                        'bg-yellow-100 text-yellow-700'
                      }`}>
                        {d.match_type === 'filename' ? 'Trùng tên file' :
                         d.match_type === 'law_number' ? 'Trùng số hiệu' : 'Trùng ID'}
                      </span>
                      <span className="text-xs text-gray-500">
                        Độ tin cậy: {Math.round(d.confidence * 100)}%
                      </span>
                    </div>
                    <p className="text-gray-700">{d.details}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Buttons */}
          {!result && (
            <div className="flex justify-end gap-3 pt-2">
              <button
                onClick={onClose}
                className="px-4 py-2 text-sm text-gray-700 hover:bg-gray-100 rounded-lg"
              >
                Hủy
              </button>

              {duplicates && duplicates.length > 0 ? (
                <button
                  onClick={() => handleUpload(true)}
                  disabled={!file || uploading}
                  className="flex items-center gap-2 px-4 py-2 text-sm bg-amber-600 text-white rounded-lg hover:bg-amber-700 disabled:opacity-50 font-medium"
                >
                  {uploading && <RefreshCw size={14} className="animate-spin" />}
                  Tải lên dù trùng
                </button>
              ) : (
                <button
                  onClick={() => handleUpload(false)}
                  disabled={!file || uploading || checking}
                  className="flex items-center gap-2 px-4 py-2 text-sm bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 font-medium"
                >
                  {uploading && <RefreshCw size={14} className="animate-spin" />}
                  <Upload size={15} />
                  Tải lên
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
