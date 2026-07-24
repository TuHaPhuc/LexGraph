import React, { useState } from 'react';
import { updateDocumentMetadata } from '../api';
import {
  X, FileText, Save, RefreshCw, CheckCircle2, Database, Layers,
  Calendar, Building, Hash, Tag, AlertTriangle,
} from 'lucide-react';

const STATUS_CONFIG = {
  uploaded: { label: 'Đã tải lên', color: 'bg-gray-100 text-gray-700', dot: 'bg-gray-400' },
  metadata_extracted: { label: 'Đã trích metadata', color: 'bg-blue-100 text-blue-700', dot: 'bg-blue-400' },
  parsed: { label: 'Đã phân tích', color: 'bg-yellow-100 text-yellow-700', dot: 'bg-yellow-500' },
  extracted: { label: 'Đã trích xuất', color: 'bg-purple-100 text-purple-700', dot: 'bg-purple-500' },
  in_graph: { label: 'Trong Graph', color: 'bg-green-100 text-green-700', dot: 'bg-green-500' },
};

const PIPELINE_STAGES = [
  { key: 'has_pdf', label: 'PDF tải lên', icon: FileText, color: 'blue' },
  { key: 'has_metadata', label: 'Metadata trích xuất', icon: Tag, color: 'blue' },
  { key: 'has_parsed_json', label: 'JSON phân tích', icon: Layers, color: 'yellow' },
  { key: 'has_extraction', label: 'Entity trích xuất', icon: Database, color: 'purple' },
  { key: 'in_neo4j', label: 'Lưu vào Neo4j Graph', icon: CheckCircle2, color: 'green' },
];

export default function DocumentDetailDialog({ doc, onClose, onUpdated }) {
  const statusCfg = STATUS_CONFIG[doc.status] || STATUS_CONFIG.uploaded;

  // Editing state
  const [editing, setEditing] = useState(false);
  const [formData, setFormData] = useState({
    law_name: doc.law_name || '',
    law_type: doc.law_type || '',
    law_number: doc.law_number || '',
    issuer: doc.issuer || '',
    issued_date: doc.issued_date || '',
    effective_date: doc.effective_date || '',
    expiry_date: doc.expiry_date || '',
  });
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState('');
  const [saveSuccess, setSaveSuccess] = useState(false);

  function handleChange(key, value) {
    setFormData(prev => ({ ...prev, [key]: value }));
  }

  async function handleSave() {
    setSaving(true);
    setSaveError('');
    try {
      // Only send changed fields
      const updates = {};
      for (const [key, value] of Object.entries(formData)) {
        if (value !== (doc[key] || '')) {
          updates[key] = value;
        }
      }
      if (Object.keys(updates).length === 0) {
        setEditing(false);
        return;
      }
      await updateDocumentMetadata(doc.id, updates);
      setSaveSuccess(true);
      setEditing(false);
      setTimeout(() => {
        setSaveSuccess(false);
        onUpdated();
      }, 1000);
    } catch (err) {
      setSaveError(err.message);
    } finally {
      setSaving(false);
    }
  }

  function formatSize(bytes) {
    if (!bytes) return '—';
    if (bytes < 1024) return bytes + ' B';
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
    return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
  }

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4" onClick={onClose}>
      <div className="bg-white rounded-xl shadow-xl max-w-2xl w-full max-h-[90vh] overflow-y-auto" onClick={e => e.stopPropagation()}>
        {/* Header */}
        <div className="flex items-center justify-between p-5 border-b border-gray-200 sticky top-0 bg-white rounded-t-xl z-10">
          <div className="flex items-center gap-3 min-w-0">
            <FileText size={20} className="text-blue-600 flex-shrink-0" />
            <div className="min-w-0">
              <h2 className="text-lg font-semibold text-gray-800 truncate">
                {doc.law_name || doc.filename}
              </h2>
              <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium mt-1 ${statusCfg.color}`}>
                <span className={`w-1.5 h-1.5 rounded-full ${statusCfg.dot}`} />
                {statusCfg.label}
              </span>
            </div>
          </div>
          <button onClick={onClose} className="p-1 hover:bg-gray-100 rounded-lg flex-shrink-0">
            <X size={18} />
          </button>
        </div>

        <div className="p-5 space-y-5">
          {/* Pipeline progress */}
          <div>
            <h3 className="text-sm font-semibold text-gray-700 mb-3">Tiến trình Pipeline</h3>
            <div className="space-y-2">
              {PIPELINE_STAGES.map((stage, idx) => {
                const active = doc[stage.key];
                return (
                  <div key={stage.key} className="flex items-center gap-3">
                    <div className={`flex items-center justify-center w-8 h-8 rounded-full ${
                      active ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-400'
                    }`}>
                      <stage.icon size={15} />
                    </div>
                    <div className="flex-1">
                      <span className={`text-sm ${active ? 'text-gray-800 font-medium' : 'text-gray-400'}`}>
                        {stage.label}
                      </span>
                    </div>
                    <span className={`text-xs font-medium ${active ? 'text-green-600' : 'text-gray-300'}`}>
                      {active ? '✓ Hoàn tất' : '○ Chưa xử lý'}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Stats */}
          {(doc.article_count > 0 || doc.entity_count > 0) && (
            <div className="grid grid-cols-3 gap-3">
              <div className="bg-blue-50 rounded-lg p-3 text-center">
                <div className="text-xl font-bold text-blue-700">{doc.article_count}</div>
                <div className="text-xs text-blue-600">Điều khoản</div>
              </div>
              <div className="bg-purple-50 rounded-lg p-3 text-center">
                <div className="text-xl font-bold text-purple-700">{doc.entity_count}</div>
                <div className="text-xs text-purple-600">Entities</div>
              </div>
              <div className="bg-indigo-50 rounded-lg p-3 text-center">
                <div className="text-xl font-bold text-indigo-700">{doc.relationship_count}</div>
                <div className="text-xs text-indigo-600">Relationships</div>
              </div>
            </div>
          )}

          {/* Metadata */}
          <div>
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-sm font-semibold text-gray-700">Thông tin văn bản</h3>
              {doc.has_metadata && !editing && (
                <button
                  onClick={() => setEditing(true)}
                  className="text-xs text-blue-600 hover:text-blue-800 font-medium"
                >
                  Chỉnh sửa
                </button>
              )}
            </div>

            {saveError && (
              <div className="flex items-center gap-2 p-2 bg-red-50 border border-red-200 rounded-lg text-xs text-red-700 mb-3">
                <AlertTriangle size={14} />
                {saveError}
              </div>
            )}

            {saveSuccess && (
              <div className="flex items-center gap-2 p-2 bg-green-50 border border-green-200 rounded-lg text-xs text-green-700 mb-3">
                <CheckCircle2 size={14} />
                Đã lưu thành công!
              </div>
            )}

            {editing ? (
              <div className="space-y-3">
                <MetadataInput label="Tên văn bản" value={formData.law_name}
                  onChange={v => handleChange('law_name', v)} icon={FileText} />
                <div className="grid grid-cols-2 gap-3">
                  <MetadataInput label="Loại văn bản" value={formData.law_type}
                    onChange={v => handleChange('law_type', v)} icon={Tag} />
                  <MetadataInput label="Số hiệu" value={formData.law_number}
                    onChange={v => handleChange('law_number', v)} icon={Hash} />
                </div>
                <MetadataInput label="Cơ quan ban hành" value={formData.issuer}
                  onChange={v => handleChange('issuer', v)} icon={Building} />
                <div className="grid grid-cols-3 gap-3">
                  <MetadataInput label="Ngày ban hành" value={formData.issued_date}
                    onChange={v => handleChange('issued_date', v)} icon={Calendar} />
                  <MetadataInput label="Ngày hiệu lực" value={formData.effective_date}
                    onChange={v => handleChange('effective_date', v)} icon={Calendar} />
                  <MetadataInput label="Ngày hết hạn" value={formData.expiry_date}
                    onChange={v => handleChange('expiry_date', v)} icon={Calendar} />
                </div>

                <div className="flex justify-end gap-3 pt-2">
                  <button onClick={() => setEditing(false)} className="px-3 py-1.5 text-sm text-gray-600 hover:bg-gray-100 rounded-lg">
                    Hủy
                  </button>
                  <button
                    onClick={handleSave}
                    disabled={saving}
                    className="flex items-center gap-1.5 px-4 py-1.5 text-sm bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 font-medium"
                  >
                    {saving ? <RefreshCw size={14} className="animate-spin" /> : <Save size={14} />}
                    Lưu
                  </button>
                </div>
              </div>
            ) : (
              <div className="space-y-2">
                <MetadataRow label="Tên văn bản" value={doc.law_name} />
                <MetadataRow label="Loại văn bản" value={doc.law_type} />
                <MetadataRow label="Số hiệu" value={doc.law_number} />
                <MetadataRow label="Cơ quan ban hành" value={doc.issuer} />
                <MetadataRow label="Ngày ban hành" value={doc.issued_date} />
                <MetadataRow label="Ngày hiệu lực" value={doc.effective_date} />
                <MetadataRow label="Ngày hết hạn" value={doc.expiry_date} />
              </div>
            )}
          </div>

          {/* File info */}
          <div>
            <h3 className="text-sm font-semibold text-gray-700 mb-3">Thông tin file</h3>
            <div className="space-y-2 text-sm">
              <MetadataRow label="Tên file" value={doc.filename} />
              <MetadataRow label="Document ID" value={doc.id} mono />
              <MetadataRow label="Dung lượng" value={formatSize(doc.file_size_bytes)} />
              <MetadataRow label="Metadata file" value={doc.metadata_file || '—'} />
              <MetadataRow label="Parsed file" value={doc.parsed_file || '—'} />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}


function MetadataRow({ label, value, mono = false }) {
  return (
    <div className="flex items-start gap-3 text-sm">
      <span className="text-gray-500 w-[130px] flex-shrink-0">{label}</span>
      <span className={`text-gray-800 ${mono ? 'font-mono text-xs' : ''}`}>
        {value || <span className="text-gray-300">—</span>}
      </span>
    </div>
  );
}

function MetadataInput({ label, value, onChange, icon: Icon }) {
  return (
    <div>
      <label className="block text-xs text-gray-500 mb-1">{label}</label>
      <div className="relative">
        <Icon size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-gray-400" />
        <input
          type="text"
          value={value}
          onChange={e => onChange(e.target.value)}
          className="w-full pl-8 pr-3 py-1.5 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none"
          placeholder={label}
        />
      </div>
    </div>
  );
}
