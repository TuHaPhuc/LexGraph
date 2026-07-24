import React, { useState, useEffect, useCallback } from 'react';
import {
  getDocuments, getDocumentStats, getDocumentFilters, deleteDocument, uploadDocument,
} from '../api';
import DocumentUploadDialog from './DocumentUploadDialog';
import DocumentDetailDialog from './DocumentDetailDialog';
import {
  Search, Filter, Upload, Trash2, RefreshCw, ChevronLeft, ChevronRight,
  FileText, Database, Layers, CheckCircle2, Clock, AlertTriangle, Eye, X,
} from 'lucide-react';

// Status label & color mapping
const STATUS_CONFIG = {
  uploaded: { label: 'Đã tải lên', color: 'bg-gray-100 text-gray-700', dot: 'bg-gray-400' },
  metadata_extracted: { label: 'Đã trích metadata', color: 'bg-blue-100 text-blue-700', dot: 'bg-blue-400' },
  parsed: { label: 'Đã phân tích', color: 'bg-yellow-100 text-yellow-700', dot: 'bg-yellow-500' },
  extracted: { label: 'Đã trích xuất', color: 'bg-purple-100 text-purple-700', dot: 'bg-purple-500' },
  in_graph: { label: 'Trong Graph', color: 'bg-green-100 text-green-700', dot: 'bg-green-500' },
};

// Pipeline stage dots
const PIPELINE_STAGES = [
  { key: 'has_pdf', label: 'PDF', icon: FileText },
  { key: 'has_metadata', label: 'Meta', icon: Layers },
  { key: 'has_parsed_json', label: 'Parse', icon: Database },
  { key: 'has_extraction', label: 'Extract', icon: Layers },
  { key: 'in_neo4j', label: 'Graph', icon: CheckCircle2 },
];

export default function DocumentManager() {
  const [documents, setDocuments] = useState([]);
  const [stats, setStats] = useState(null);
  const [filters, setFilters] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Filter state
  const [searchText, setSearchText] = useState('');
  const [filterIssuer, setFilterIssuer] = useState('');
  const [filterLawType, setFilterLawType] = useState('');
  const [filterStatus, setFilterStatus] = useState('');
  const [sortBy, setSortBy] = useState('law_type');

  // Pagination
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [total, setTotal] = useState(0);
  const limit = 30;

  // Dialogs
  const [showUpload, setShowUpload] = useState(false);
  const [selectedDoc, setSelectedDoc] = useState(null);
  const [deleteConfirm, setDeleteConfirm] = useState(null);
  const [deleting, setDeleting] = useState(false);

  // Debounced search
  const [debouncedSearch, setDebouncedSearch] = useState('');
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(searchText), 400);
    return () => clearTimeout(timer);
  }, [searchText]);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [docsRes, statsRes, filtersRes] = await Promise.all([
        getDocuments({
          search: debouncedSearch || undefined,
          issuer: filterIssuer || undefined,
          law_type: filterLawType || undefined,
          status: filterStatus || undefined,
          sort_by: sortBy,
          page,
          limit,
        }),
        getDocumentStats(),
        getDocumentFilters(),
      ]);
      setDocuments(docsRes.documents);
      setTotalPages(docsRes.total_pages);
      setTotal(docsRes.total);
      setStats(statsRes);
      setFilters(filtersRes);
    } catch (err) {
      setError('Không thể tải danh sách văn bản: ' + err.message);
    } finally {
      setLoading(false);
    }
  }, [debouncedSearch, filterIssuer, filterLawType, filterStatus, sortBy, page]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Reset page to 1 when filters change
  useEffect(() => {
    setPage(1);
  }, [debouncedSearch, filterIssuer, filterLawType, filterStatus, sortBy]);

  async function handleDelete(docId) {
    setDeleting(true);
    try {
      await deleteDocument(docId);
      setDeleteConfirm(null);
      loadData();
    } catch (err) {
      setError('Xóa thất bại: ' + err.message);
    } finally {
      setDeleting(false);
    }
  }

  function handleUploadSuccess() {
    setShowUpload(false);
    loadData();
  }

  function clearFilters() {
    setSearchText('');
    setFilterIssuer('');
    setFilterLawType('');
    setFilterStatus('');
    setSortBy('law_type');
  }

  const hasActiveFilters = searchText || filterIssuer || filterLawType || filterStatus;

  return (
    <div className="space-y-5">
      {/* Stats Bar */}
      {stats && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
          <StatCard label="Tổng văn bản" value={stats.total} color="blue" />
          <StatCard label="Trong Graph" value={stats.by_status?.in_graph || 0} color="green" />
          <StatCard label="Chưa xử lý" value={stats.total - (stats.by_status?.in_graph || 0)} color="yellow" />
          <StatCard label="Tổng điều khoản" value={stats.total_articles} color="indigo" />
          <StatCard label="Tổng entities" value={stats.total_entities} color="pink" />
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="flex items-center gap-2 p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-700">
          <AlertTriangle size={16} />
          <span className="flex-1">{error}</span>
          <button onClick={() => setError('')}><X size={14} /></button>
        </div>
      )}

      {/* Toolbar */}
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-4">
        <div className="flex flex-wrap items-center gap-3">
          {/* Search */}
          <div className="relative flex-1 min-w-[200px]">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              type="text"
              placeholder="Tìm theo tên, số hiệu, tên file..."
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              className="w-full pl-9 pr-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none"
            />
          </div>

          {/* Filters */}
          {filters && (
            <>
              <select
                value={filterLawType}
                onChange={(e) => setFilterLawType(e.target.value)}
                className="px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white focus:ring-2 focus:ring-blue-500 outline-none"
              >
                <option value="">Loại văn bản</option>
                {filters.law_types.map(t => <option key={t} value={t}>{t}</option>)}
              </select>

              <select
                value={filterIssuer}
                onChange={(e) => setFilterIssuer(e.target.value)}
                className="px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white focus:ring-2 focus:ring-blue-500 outline-none max-w-[200px]"
              >
                <option value="">Cơ quan ban hành</option>
                {filters.issuers.map(i => <option key={i} value={i}>{i}</option>)}
              </select>

              <select
                value={filterStatus}
                onChange={(e) => setFilterStatus(e.target.value)}
                className="px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white focus:ring-2 focus:ring-blue-500 outline-none"
              >
                <option value="">Trạng thái</option>
                {filters.statuses.map(s => (
                  <option key={s} value={s}>{STATUS_CONFIG[s]?.label || s}</option>
                ))}
              </select>
            </>
          )}

          {hasActiveFilters && (
            <button
              onClick={clearFilters}
              className="flex items-center gap-1 px-3 py-2 text-sm text-gray-500 hover:text-gray-700 hover:bg-gray-100 rounded-lg transition-colors"
            >
              <X size={14} />
              Xóa bộ lọc
            </button>
          )}

          {/* Actions */}
          <div className="flex items-center gap-2 ml-auto">
            <button
              onClick={loadData}
              disabled={loading}
              className="p-2 text-gray-500 hover:text-gray-700 hover:bg-gray-100 rounded-lg transition-colors"
              title="Làm mới"
            >
              <RefreshCw size={16} className={loading ? 'animate-spin' : ''} />
            </button>

            <button
              onClick={() => setShowUpload(true)}
              className="flex items-center gap-2 px-4 py-2 bg-blue-600 text-white text-sm rounded-lg hover:bg-blue-700 transition-colors font-medium"
            >
              <Upload size={16} />
              Tải lên PDF
            </button>
          </div>
        </div>

        {/* Sort */}
        <div className="flex items-center gap-2 mt-3 text-sm text-gray-500">
          <span>Sắp xếp:</span>
          {[
            { value: 'law_type', label: 'Loại VB' },
            { value: 'law_number', label: 'Số hiệu' },
            { value: 'law_name', label: 'Tên' },
            { value: 'status', label: 'Trạng thái' },
            { value: 'issued_date', label: 'Ngày ban hành' },
            { value: 'effective_date', label: 'Ngày hiệu lực' },
          ].map(s => (
            <button
              key={s.value}
              onClick={() => setSortBy(s.value)}
              className={`px-2 py-1 rounded text-xs font-medium transition-colors ${
                sortBy === s.value
                  ? 'bg-blue-100 text-blue-700'
                  : 'text-gray-500 hover:bg-gray-100 hover:text-gray-700'
              }`}
            >
              {s.label}
            </button>
          ))}
          <span className="ml-auto text-xs text-gray-400">{total} văn bản</span>
        </div>
      </div>

      {/* Table */}
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
        {loading && documents.length === 0 ? (
          <div className="flex items-center justify-center py-20 text-gray-400">
            <RefreshCw size={20} className="animate-spin mr-2" />
            Đang quét hệ thống file...
          </div>
        ) : documents.length === 0 ? (
          <div className="flex flex-col items-center py-20 text-gray-400">
            <FileText size={40} className="mb-3 opacity-50" />
            <p>Không tìm thấy văn bản nào</p>
            {hasActiveFilters && (
              <button onClick={clearFilters} className="mt-2 text-blue-600 text-sm hover:underline">
                Xóa bộ lọc
              </button>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-gray-50 border-b border-gray-200 text-left">
                  <th className="px-4 py-3 font-medium text-gray-600 w-[100px]">Loại</th>
                  <th className="px-4 py-3 font-medium text-gray-600 w-[120px]">Số hiệu</th>
                  <th className="px-4 py-3 font-medium text-gray-600">Tên văn bản</th>
                  <th className="px-4 py-3 font-medium text-gray-600 w-[160px]">Cơ quan</th>
                  <th className="px-4 py-3 font-medium text-gray-600 w-[100px]">Ban hành</th>
                  <th className="px-4 py-3 font-medium text-gray-600 w-[100px]">Hiệu lực</th>
                  <th className="px-4 py-3 font-medium text-gray-600 w-[130px] text-center">Tình trạng</th>
                  <th className="px-4 py-3 font-medium text-gray-600 w-[200px] text-center">Pipeline</th>
                  <th className="px-4 py-3 font-medium text-gray-600 w-[120px] text-center">Trạng thái</th>
                  <th className="px-4 py-3 font-medium text-gray-600 w-[80px]"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {documents.map((doc) => (
                  <DocumentRow
                    key={doc.id}
                    doc={doc}
                    onView={() => setSelectedDoc(doc)}
                    onDelete={() => setDeleteConfirm(doc)}
                  />
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Pagination */}
        {totalPages > 1 && (
          <div className="flex items-center justify-between px-4 py-3 border-t border-gray-200 bg-gray-50">
            <span className="text-sm text-gray-500">
              Trang {page} / {totalPages} ({total} văn bản)
            </span>
            <div className="flex items-center gap-1">
              <button
                disabled={page <= 1}
                onClick={() => setPage(p => p - 1)}
                className="p-1.5 rounded hover:bg-gray-200 disabled:opacity-30 disabled:cursor-not-allowed"
              >
                <ChevronLeft size={16} />
              </button>
              {Array.from({ length: Math.min(5, totalPages) }, (_, i) => {
                let pageNum;
                if (totalPages <= 5) pageNum = i + 1;
                else if (page <= 3) pageNum = i + 1;
                else if (page >= totalPages - 2) pageNum = totalPages - 4 + i;
                else pageNum = page - 2 + i;
                return (
                  <button
                    key={pageNum}
                    onClick={() => setPage(pageNum)}
                    className={`w-8 h-8 rounded text-sm font-medium ${
                      page === pageNum
                        ? 'bg-blue-600 text-white'
                        : 'hover:bg-gray-200 text-gray-600'
                    }`}
                  >
                    {pageNum}
                  </button>
                );
              })}
              <button
                disabled={page >= totalPages}
                onClick={() => setPage(p => p + 1)}
                className="p-1.5 rounded hover:bg-gray-200 disabled:opacity-30 disabled:cursor-not-allowed"
              >
                <ChevronRight size={16} />
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Upload Dialog */}
      {showUpload && (
        <DocumentUploadDialog
          onClose={() => setShowUpload(false)}
          onSuccess={handleUploadSuccess}
        />
      )}

      {/* Detail Dialog */}
      {selectedDoc && (
        <DocumentDetailDialog
          doc={selectedDoc}
          onClose={() => setSelectedDoc(null)}
          onUpdated={loadData}
        />
      )}

      {/* Delete Confirmation */}
      {deleteConfirm && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4" onClick={() => !deleting && setDeleteConfirm(null)}>
          <div className="bg-white rounded-xl shadow-xl max-w-md w-full p-6" onClick={e => e.stopPropagation()}>
            <h3 className="text-lg font-semibold text-gray-800 mb-2">Xác nhận xóa</h3>
            <p className="text-sm text-gray-600 mb-1">
              Bạn có chắc muốn xóa văn bản này?
            </p>
            <p className="text-sm font-medium text-gray-800 mb-1">
              {deleteConfirm.law_name || deleteConfirm.filename}
            </p>
            {deleteConfirm.in_neo4j && (
              <p className="text-sm text-amber-600 mt-2 flex items-center gap-1">
                <AlertTriangle size={14} />
                Văn bản đã có trong Neo4j graph — dữ liệu graph sẽ không bị xóa
              </p>
            )}
            <div className="flex justify-end gap-3 mt-5">
              <button
                onClick={() => setDeleteConfirm(null)}
                disabled={deleting}
                className="px-4 py-2 text-sm text-gray-700 hover:bg-gray-100 rounded-lg"
              >
                Hủy
              </button>
              <button
                onClick={() => handleDelete(deleteConfirm.id)}
                disabled={deleting}
                className="flex items-center gap-2 px-4 py-2 text-sm bg-red-600 text-white rounded-lg hover:bg-red-700 disabled:opacity-50"
              >
                {deleting && <RefreshCw size={14} className="animate-spin" />}
                Xóa văn bản
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

// Badge for validity_status
function ValidityBadge({ status }) {
  let color = 'bg-gray-100 text-gray-500 border-gray-200';
  let label = status;
  if (status === 'Còn hiệu lực') {
    color = 'bg-green-100 text-green-700 border-green-200';
  } else if (status === 'Hết hiệu lực toàn bộ') {
    color = 'bg-red-100 text-red-700 border-red-200';
    label = 'Hết hiệu lực';
  } else if (status === 'Hết hiệu lực một phần') {
    color = 'bg-yellow-100 text-yellow-700 border-yellow-200';
  }
  return (
    <span className={`inline-block px-2 py-0.5 rounded border text-xs font-medium ${color}`}>{label}</span>
  );
}

/* ==================== Sub-components ==================== */

function StatCard({ label, value, color }) {
  const colors = {
    blue: 'bg-blue-50 text-blue-700 border-blue-200',
    green: 'bg-green-50 text-green-700 border-green-200',
    purple: 'bg-purple-50 text-purple-700 border-purple-200',
    yellow: 'bg-yellow-50 text-yellow-700 border-yellow-200',
    indigo: 'bg-indigo-50 text-indigo-700 border-indigo-200',
    pink: 'bg-pink-50 text-pink-700 border-pink-200',
  };
  return (
    <div className={`rounded-lg border p-3 ${colors[color] || colors.blue}`}>
      <div className="text-2xl font-bold">{typeof value === 'number' ? value.toLocaleString() : value}</div>
      <div className="text-xs opacity-75 mt-0.5">{label}</div>
    </div>
  );
}


function DocumentRow({ doc, onView, onDelete }) {
  const statusCfg = STATUS_CONFIG[doc.status] || STATUS_CONFIG.uploaded;

  return (
    <tr className="hover:bg-gray-50 transition-colors">
      {/* Law type */}
      <td className="px-4 py-3">
        {doc.law_type ? (
          <span className="inline-block px-2 py-0.5 bg-blue-50 text-blue-700 rounded text-xs font-medium truncate max-w-[90px]" title={doc.law_type}>
            {doc.law_type}
          </span>
        ) : (
          <span className="text-gray-300 text-xs">—</span>
        )}
      </td>

      {/* Law number */}
      <td className="px-4 py-3 text-xs font-mono text-gray-700">
        {doc.law_number || <span className="text-gray-300">—</span>}
      </td>

      {/* Law name / filename */}
      <td className="px-4 py-3">
        <div
          className="text-sm text-gray-800 line-clamp-2 cursor-pointer hover:text-blue-600"
          onClick={onView}
          title={doc.law_name || doc.filename}
        >
          {doc.law_name || doc.filename}
        </div>
        {doc.law_name && (
          <div className="text-xs text-gray-400 truncate mt-0.5" title={doc.filename}>
            {doc.filename}
          </div>
        )}
      </td>

      {/* Issuer */}
      <td className="px-4 py-3 text-xs text-gray-600 truncate max-w-[160px]" title={doc.issuer}>
        {doc.issuer || <span className="text-gray-300">—</span>}
      </td>

      {/* Issued date */}
      <td className="px-4 py-3 text-xs text-gray-600">
        {doc.issued_date || <span className="text-gray-300">—</span>}
      </td>

      {/* Effective date */}
      <td className="px-4 py-3 text-xs text-gray-600">
        {doc.effective_date || <span className="text-gray-300">—</span>}
      </td>

      {/* Validity status */}
      <td className="px-4 py-3 text-center">
        {doc.validity_status ? (
          <ValidityBadge status={doc.validity_status} />
        ) : (
          <span className="text-gray-300 text-xs">—</span>
        )}
      </td>

      {/* Pipeline stages */}
      <td className="px-4 py-3">
        <div className="flex items-center justify-center gap-1">
          {PIPELINE_STAGES.map((stage) => {
            const active = doc[stage.key];
            return (
              <div
                key={stage.key}
                className={`flex items-center justify-center w-7 h-7 rounded-full text-xs font-medium transition-colors ${
                  active
                    ? 'bg-green-100 text-green-700'
                    : 'bg-gray-100 text-gray-400'
                }`}
                title={`${stage.label}: ${active ? '✓' : '✗'}`}
              >
                <stage.icon size={13} />
              </div>
            );
          })}
        </div>
      </td>

      {/* Status badge */}
      <td className="px-4 py-3 text-center">
        <span className={`inline-flex items-center gap-1 px-2 py-1 rounded-full text-xs font-medium ${statusCfg.color}`}>
          <span className={`w-1.5 h-1.5 rounded-full ${statusCfg.dot}`} />
          {statusCfg.label}
        </span>
      </td>

      {/* Actions */}
      <td className="px-4 py-3">
        <div className="flex items-center justify-end gap-1">
          <button
            onClick={onView}
            className="p-1.5 text-gray-400 hover:text-blue-600 hover:bg-blue-50 rounded transition-colors"
            title="Xem chi tiết"
          >
            <Eye size={15} />
          </button>
          <button
            onClick={onDelete}
            className="p-1.5 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded transition-colors"
            title="Xóa"
          >
            <Trash2 size={15} />
          </button>
        </div>
      </td>
    </tr>
  );
}
