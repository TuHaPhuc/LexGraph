import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { getAdminSettings, updateAdminSettings, getAdminPrompts } from '../api';
import { ArrowLeft, Save, Settings, Cpu, Eye, EyeOff, Monitor, Cloud, RefreshCw, CheckCircle, AlertCircle, FileText, Layers, Globe, MessageSquare, RotateCcw } from 'lucide-react';
import DocumentManager from '../components/DocumentManager';

// Available models per provider
const GEMINI_MODELS = [
  { value: 'gemini-2.5-flash-lite', label: 'Gemini 2.5 Flash Lite', desc: 'Nhanh, tiết kiệm' },
  { value: 'gemini-2.5-flash', label: 'Gemini 2.5 Flash', desc: 'Cân bằng' },
  { value: 'gemini-2.5-pro', label: 'Gemini 2.5 Pro', desc: 'Chất lượng cao' },
  { value: 'gemini-3-pro-preview', label: 'Gemini 3 Pro Preview', desc: 'Mạnh nhất, thinking' },
];

const OLLAMA_MODELS = [
  { value: 'qwen3:8b', label: 'Qwen 3 8B', desc: 'Mặc định, thinking support' },
  { value: 'qwen3.5:9b', label: 'Qwen 3.5 9B', desc: 'Mới hơn, thinking support' },
];

const PIPELINE_STEPS = [
  { key: 'planner', label: 'Query Planner', desc: 'Phân tích & lập kế hoạch truy vấn', icon: '📋' },
  { key: 'evaluator', label: 'Context Evaluator', desc: 'Đánh giá ngữ cảnh tìm được', icon: '🔍' },
  { key: 'generator', label: 'Response Generator', desc: 'Tạo câu trả lời cuối cùng', icon: '✍️' },
  { key: 'reflector', label: 'Self Reflector', desc: 'Tự đánh giá & cải thiện', icon: '🔄' },
  { key: 'entity_selector', label: 'Entity Selector', desc: 'Chọn thực thể pháp lý', icon: '🏷️' },
];

export default function AdminPage() {
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState('documents');
  const [settings, setSettings] = useState({});
  const [modelConfigs, setModelConfigs] = useState({});
  const [displaySettings, setDisplaySettings] = useState({
    show_thinking: true,
    show_reasoning_steps: true,
  });
  const [webSearchSettings, setWebSearchSettings] = useState({
    enabled: false,
    search_depth: 'basic',
    max_results: 5,
    topic: 'general',
    time_range: '',
    include_raw_content: 'markdown',
    include_images: false,
    include_answer: false,
    include_domains: '',
    exclude_domains: '',
  });
  const [customPrompts, setCustomPrompts] = useState({
    prompt_graph_query: '',
  });
  const [defaultPrompts, setDefaultPrompts] = useState({
    prompt_graph_query: ''
  });
  const [loading, setLoading] = useState(true);
  const [promptsLoading, setPromptsLoading] = useState(false);
  const [promptsLoaded, setPromptsLoaded] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveStatus, setSaveStatus] = useState(null); // 'success' | 'error' | null
  const [error, setError] = useState('');

  useEffect(() => {
    loadSettings();
  }, []);

  // Lazy-load default prompts only when prompts tab is opened
  useEffect(() => {
    if (activeTab === 'prompts' && !promptsLoaded && !promptsLoading) {
      loadDefaultPrompts();
    }
  }, [activeTab, promptsLoaded]);

  async function loadDefaultPrompts() {
    setPromptsLoading(true);
    try {
      const promptData = await getAdminPrompts();
      setDefaultPrompts(promptData.defaults || {});
      setPromptsLoaded(true);
    } catch (promptErr) {
      console.warn('Could not load default prompts:', promptErr);
    } finally {
      setPromptsLoading(false);
    }
  }

  async function loadSettings() {
    setLoading(true);
    try {
      const data = await getAdminSettings();
      setSettings(data.settings);

      // Parse model configs
      const configs = {};
      for (const step of PIPELINE_STEPS) {
        const key = `model_${step.key}`;
        const raw = data.settings[key] || '{}';
        try {
          configs[step.key] = JSON.parse(raw);
        } catch {
          configs[step.key] = { provider: 'gemini', model: raw };
        }
      }
      setModelConfigs(configs);

      // Parse display settings
      setDisplaySettings({
        show_thinking: data.settings.show_thinking === 'true' || data.settings.show_thinking === true,
        show_reasoning_steps: data.settings.show_reasoning_steps === 'true' || data.settings.show_reasoning_steps === true,
      });

      // Parse web search settings
      setWebSearchSettings({
        enabled: data.settings.web_search_enabled === 'true' || data.settings.web_search_enabled === true,
        search_depth: data.settings.web_search_depth || 'basic',
        max_results: parseInt(data.settings.web_search_max_results) || 5,
        topic: data.settings.web_search_topic || 'general',
        time_range: data.settings.web_search_time_range || '',
        include_raw_content: data.settings.web_search_include_raw_content || 'markdown',
        include_images: data.settings.web_search_include_images === 'true' || data.settings.web_search_include_images === true,
        include_answer: data.settings.web_search_include_answer === 'true' || data.settings.web_search_include_answer === true,
        include_domains: data.settings.web_search_include_domains || '',
        exclude_domains: data.settings.web_search_exclude_domains || '',
      });

      // Parse custom prompts from settings (lightweight — just the custom overrides)
      setCustomPrompts({
        prompt_graph_query: data.settings.prompt_graph_query || '',
      });
    } catch (err) {
      setError('Không thể tải cấu hình: ' + err.message);
    } finally {
      setLoading(false);
    }
  }

  function handleProviderChange(stepKey, provider) {
    setModelConfigs(prev => {
      const current = prev[stepKey] || {};
      const defaultModel = provider === 'gemini' ? 'gemini-2.5-flash-lite' : 'qwen3:8b';
      return {
        ...prev,
        [stepKey]: { provider, model: defaultModel },
      };
    });
  }

  function handleModelChange(stepKey, model) {
    setModelConfigs(prev => ({
      ...prev,
      [stepKey]: { ...prev[stepKey], model },
    }));
  }

  async function handleSave() {
    setSaving(true);
    setSaveStatus(null);
    try {
      const updates = {};

      // Model configs
      for (const step of PIPELINE_STEPS) {
        updates[`model_${step.key}`] = JSON.stringify(modelConfigs[step.key] || {});
      }

      // Display settings
      updates.show_thinking = String(displaySettings.show_thinking);
      updates.show_reasoning_steps = String(displaySettings.show_reasoning_steps);

      // Web search settings
      updates.web_search_enabled = String(webSearchSettings.enabled);
      updates.web_search_depth = webSearchSettings.search_depth;
      updates.web_search_max_results = String(webSearchSettings.max_results);
      updates.web_search_topic = webSearchSettings.topic;
      updates.web_search_time_range = webSearchSettings.time_range;
      updates.web_search_include_raw_content = webSearchSettings.include_raw_content;
      updates.web_search_include_images = String(webSearchSettings.include_images);
      updates.web_search_include_answer = String(webSearchSettings.include_answer);
      updates.web_search_include_domains = webSearchSettings.include_domains;
      updates.web_search_exclude_domains = webSearchSettings.exclude_domains;

      // Custom prompts — if value matches default, save as empty (= use default)
      const graphPrompt = customPrompts.prompt_graph_query || '';
      updates.prompt_graph_query = (graphPrompt === defaultPrompts.prompt_graph_query) ? '' : graphPrompt;

      await updateAdminSettings(updates);
      setSaveStatus('success');
      setTimeout(() => setSaveStatus(null), 3000);
    } catch (err) {
      setSaveStatus('error');
      setError('Lưu thất bại: ' + err.message);
    } finally {
      setSaving(false);
    }
  }

  const TABS = [
    { id: 'documents', label: 'Quản lý văn bản', icon: FileText },
    { id: 'models', label: 'Cấu hình Model', icon: Cpu },
    { id: 'display', label: 'Cài đặt hiển thị', icon: Eye },
    { id: 'search', label: 'Tìm kiếm Web', icon: Globe },
    { id: 'prompts', label: 'Cấu hình Prompt', icon: MessageSquare },
  ];

  const showSaveButton = activeTab === 'models' || activeTab === 'display' || activeTab === 'search' || activeTab === 'prompts';

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Header */}
      <div className="bg-white border-b border-gray-200 sticky top-0 z-10">
        <div className="max-w-6xl mx-auto px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <button
              onClick={() => navigate('/')}
              className="p-2 hover:bg-gray-100 rounded-lg transition-colors"
            >
              <ArrowLeft size={20} />
            </button>
            <div className="flex items-center gap-2">
              <Settings size={20} className="text-blue-600" />
              <h1 className="text-lg font-semibold text-gray-800">Admin Panel</h1>
            </div>
          </div>

          {showSaveButton && (
            <button
              onClick={handleSave}
              disabled={saving}
              className="flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors font-medium disabled:opacity-50"
            >
              {saving ? (
                <RefreshCw size={16} className="animate-spin" />
              ) : saveStatus === 'success' ? (
                <CheckCircle size={16} />
              ) : (
                <Save size={16} />
              )}
              <span>{saving ? 'Đang lưu...' : saveStatus === 'success' ? 'Đã lưu!' : 'Lưu cấu hình'}</span>
            </button>
          )}
        </div>

        {/* Tabs */}
        <div className="max-w-6xl mx-auto px-6">
          <div className="flex gap-1 -mb-px">
            {TABS.map(tab => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors ${
                  activeTab === tab.id
                    ? 'border-blue-600 text-blue-600'
                    : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
                }`}
              >
                <tab.icon size={16} />
                {tab.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="max-w-6xl mx-auto px-6 py-6">
        {error && (
          <div className="flex items-center gap-2 p-4 bg-red-50 border border-red-200 rounded-lg text-red-700 mb-6">
            <AlertCircle size={18} />
            <span>{error}</span>
            <button onClick={() => setError('')} className="ml-auto text-red-400 hover:text-red-600">&times;</button>
          </div>
        )}

        {/* Tab: Documents */}
        {activeTab === 'documents' && <DocumentManager />}

        {/* Tab: Model Configuration */}
        {activeTab === 'models' && (
          <div className="max-w-4xl space-y-6">
            {loading ? (
              <div className="flex items-center justify-center py-20 text-gray-400">
                <RefreshCw size={20} className="animate-spin mr-2" />
                Đang tải cấu hình...
              </div>
            ) : (
              <div className="bg-white rounded-xl border border-gray-200 shadow-sm">
                <div className="p-5 border-b border-gray-100">
                  <div className="flex items-center gap-2">
                    <Cpu size={20} className="text-blue-600" />
                    <h2 className="text-base font-semibold text-gray-800">Cấu hình Model cho từng bước</h2>
                  </div>
                  <p className="text-sm text-gray-500 mt-1">
                    Chọn provider (Gemini API hoặc Ollama local) và model cho mỗi bước trong pipeline truy vấn
                  </p>
                </div>

                <div className="divide-y divide-gray-100">
                  {PIPELINE_STEPS.map((step) => {
                    const config = modelConfigs[step.key] || { provider: 'gemini', model: 'gemini-2.5-flash-lite' };
                    const models = config.provider === 'gemini' ? GEMINI_MODELS : OLLAMA_MODELS;

                    return (
                      <div key={step.key} className="p-5">
                        <div className="flex items-start gap-4">
                          <div className="flex-shrink-0 w-8 h-8 flex items-center justify-center text-lg">
                            {step.icon}
                          </div>
                          <div className="flex-1 min-w-0">
                            <div className="font-medium text-gray-800">{step.label}</div>
                            <div className="text-sm text-gray-500">{step.desc}</div>

                            <div className="mt-3 flex flex-wrap gap-3">
                              <div className="flex items-center gap-1 bg-gray-50 rounded-lg p-1">
                                <button
                                  onClick={() => handleProviderChange(step.key, 'gemini')}
                                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-sm font-medium transition-all ${
                                    config.provider === 'gemini'
                                      ? 'bg-white text-blue-700 shadow-sm border border-blue-200'
                                      : 'text-gray-500 hover:text-gray-700'
                                  }`}
                                >
                                  <Cloud size={14} />
                                  Gemini API
                                </button>
                                <button
                                  onClick={() => handleProviderChange(step.key, 'ollama')}
                                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-sm font-medium transition-all ${
                                    config.provider === 'ollama'
                                      ? 'bg-white text-green-700 shadow-sm border border-green-200'
                                      : 'text-gray-500 hover:text-gray-700'
                                  }`}
                                >
                                  <Monitor size={14} />
                                  Ollama Local
                                </button>
                              </div>

                              <select
                                value={config.model}
                                onChange={(e) => handleModelChange(step.key, e.target.value)}
                                className="px-3 py-1.5 border border-gray-300 rounded-lg text-sm bg-white focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none"
                              >
                                {models.map((m) => (
                                  <option key={m.value} value={m.value}>
                                    {m.label} — {m.desc}
                                  </option>
                                ))}
                              </select>
                            </div>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Info */}
            <div className="bg-blue-50 border border-blue-200 rounded-xl p-5">
              <h3 className="font-medium text-blue-800 mb-2">Lưu ý</h3>
              <ul className="text-sm text-blue-700 space-y-1 list-disc list-inside">
                <li>Thay đổi model sẽ reset engine — query tiếp theo sẽ dùng model mới</li>
                <li>Ollama cần đang chạy tại <code className="bg-blue-100 px-1 py-0.5 rounded">localhost:11434</code></li>
                <li>Model Ollama cần được pull trước: <code className="bg-blue-100 px-1 py-0.5 rounded">ollama pull qwen3:8b</code></li>
                <li>Gemini 3 Pro Preview và Qwen3 hỗ trợ thinking/reasoning</li>
              </ul>
            </div>
          </div>
        )}

        {/* Tab: Display Settings */}
        {activeTab === 'display' && (
          <div className="max-w-4xl">
            {loading ? (
              <div className="flex items-center justify-center py-20 text-gray-400">
                <RefreshCw size={20} className="animate-spin mr-2" />
                Đang tải cấu hình...
              </div>
            ) : (
              <div className="bg-white rounded-xl border border-gray-200 shadow-sm">
                <div className="p-5 border-b border-gray-100">
                  <div className="flex items-center gap-2">
                    <Eye size={20} className="text-blue-600" />
                    <h2 className="text-base font-semibold text-gray-800">Cài đặt hiển thị</h2>
                  </div>
                  <p className="text-sm text-gray-500 mt-1">
                    Bật/tắt hiển thị quá trình suy luận và thinking cho tất cả người dùng
                  </p>
                </div>

                <div className="p-5 space-y-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <div className="font-medium text-gray-800">Hiển thị quá trình truy vấn</div>
                      <div className="text-sm text-gray-500">
                        Hiện các bước: Planning, Evaluating, Reflecting, ...
                      </div>
                    </div>
                    <button
                      onClick={() => setDisplaySettings(prev => ({ ...prev, show_reasoning_steps: !prev.show_reasoning_steps }))}
                      className={`relative w-12 h-6 rounded-full transition-colors ${
                        displaySettings.show_reasoning_steps ? 'bg-blue-600' : 'bg-gray-300'
                      }`}
                    >
                      <span
                        className={`absolute top-0.5 left-0.5 w-5 h-5 bg-white rounded-full shadow transition-transform ${
                          displaySettings.show_reasoning_steps ? 'translate-x-6' : ''
                        }`}
                      />
                    </button>
                  </div>

                  <div className="flex items-center justify-between">
                    <div>
                      <div className="font-medium text-gray-800">Hiển thị Thinking / Suy luận</div>
                      <div className="text-sm text-gray-500">
                        Hiện quá trình thinking của model (Gemini 3 Pro, Qwen3 /think)
                      </div>
                    </div>
                    <button
                      onClick={() => setDisplaySettings(prev => ({ ...prev, show_thinking: !prev.show_thinking }))}
                      className={`relative w-12 h-6 rounded-full transition-colors ${
                        displaySettings.show_thinking ? 'bg-blue-600' : 'bg-gray-300'
                      }`}
                    >
                      <span
                        className={`absolute top-0.5 left-0.5 w-5 h-5 bg-white rounded-full shadow transition-transform ${
                          displaySettings.show_thinking ? 'translate-x-6' : ''
                        }`}
                      />
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Tab: Web Search (Tavily) */}
        {activeTab === 'search' && (
          <div className="max-w-4xl">
            {loading ? (
              <div className="flex items-center justify-center py-20 text-gray-400">
                <RefreshCw size={20} className="animate-spin mr-2" />
                Đang tải cấu hình...
              </div>
            ) : (
              <div className="space-y-6">
                <div className="bg-white rounded-xl border border-gray-200 shadow-sm">
                  <div className="p-5 border-b border-gray-100">
                    <div className="flex items-center gap-2">
                      <Globe size={20} className="text-green-600" />
                      <h2 className="text-base font-semibold text-gray-800">Tìm kiếm Web (Tavily)</h2>
                    </div>
                    <p className="text-sm text-gray-500 mt-1">
                      Khi bật, hệ thống sẽ bổ sung tìm kiếm web vào quá trình truy vấn đồ thị pháp luật
                    </p>
                  </div>

                  <div className="p-5 space-y-5">
                    {/* Enable toggle */}
                    <div className="flex items-center justify-between">
                      <div>
                        <div className="font-medium text-gray-800">Bật tìm kiếm web</div>
                        <div className="text-sm text-gray-500">
                          Bổ sung tìm kiếm web vào quá trình truy vấn đồ thị pháp luật
                        </div>
                      </div>
                      <button
                        onClick={() => setWebSearchSettings(prev => ({ ...prev, enabled: !prev.enabled }))}
                        className={`relative w-12 h-6 rounded-full transition-colors ${
                          webSearchSettings.enabled ? 'bg-green-600' : 'bg-gray-300'
                        }`}
                      >
                        <span
                          className={`absolute top-0.5 left-0.5 w-5 h-5 bg-white rounded-full shadow transition-transform ${
                            webSearchSettings.enabled ? 'translate-x-6' : ''
                          }`}
                        />
                      </button>
                    </div>

                    <hr className="border-gray-100" />

                    {/* Search depth */}
                    <div className="grid grid-cols-2 gap-5">
                      <div>
                        <label className="block font-medium text-gray-800 mb-1">Độ sâu tìm kiếm</label>
                        <p className="text-sm text-gray-500 mb-2">
                          "basic" nhanh hơn, "advanced" chi tiết hơn (tốn nhiều credit)
                        </p>
                        <select
                          value={webSearchSettings.search_depth}
                          onChange={(e) => setWebSearchSettings(prev => ({ ...prev, search_depth: e.target.value }))}
                          className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white focus:ring-2 focus:ring-green-500 focus:border-green-500 outline-none"
                        >
                          <option value="basic">Basic — Nhanh, tiết kiệm</option>
                          <option value="advanced">Advanced — Chi tiết, chính xác hơn</option>
                        </select>
                      </div>

                      {/* Topic */}
                      <div>
                        <label className="block font-medium text-gray-800 mb-1">Chủ đề tìm kiếm</label>
                        <p className="text-sm text-gray-500 mb-2">
                          Loại nội dung ưu tiên tìm kiếm
                        </p>
                        <select
                          value={webSearchSettings.topic}
                          onChange={(e) => setWebSearchSettings(prev => ({ ...prev, topic: e.target.value }))}
                          className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white focus:ring-2 focus:ring-green-500 focus:border-green-500 outline-none"
                        >
                          <option value="general">General — Tổng hợp</option>
                          <option value="news">News — Tin tức</option>
                          <option value="finance">Finance — Tài chính</option>
                        </select>
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-5">
                      {/* Max results */}
                      <div>
                        <label className="block font-medium text-gray-800 mb-1">Số kết quả tối đa</label>
                        <p className="text-sm text-gray-500 mb-2">
                          Số trang web Tavily sẽ trả về (1-20)
                        </p>
                        <input
                          type="number"
                          min={1}
                          max={20}
                          value={webSearchSettings.max_results}
                          onChange={(e) => setWebSearchSettings(prev => ({ ...prev, max_results: Math.min(20, Math.max(1, parseInt(e.target.value) || 1)) }))}
                          className="w-24 px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white focus:ring-2 focus:ring-green-500 focus:border-green-500 outline-none"
                        />
                      </div>

                      {/* Time range */}
                      <div>
                        <label className="block font-medium text-gray-800 mb-1">Giới hạn thời gian</label>
                        <p className="text-sm text-gray-500 mb-2">
                          Chỉ lấy kết quả trong khoảng thời gian gần đây
                        </p>
                        <select
                          value={webSearchSettings.time_range}
                          onChange={(e) => setWebSearchSettings(prev => ({ ...prev, time_range: e.target.value }))}
                          className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white focus:ring-2 focus:ring-green-500 focus:border-green-500 outline-none"
                        >
                          <option value="">Không giới hạn</option>
                          <option value="d">1 ngày gần đây</option>
                          <option value="w">1 tuần gần đây</option>
                          <option value="m">1 tháng gần đây</option>
                          <option value="y">1 năm gần đây</option>
                        </select>
                      </div>
                    </div>

                    <hr className="border-gray-100" />

                    {/* Toggle options */}
                    <div className="space-y-4">
                      <h3 className="font-medium text-gray-700 text-sm uppercase tracking-wide">Tuỳ chọn nội dung</h3>

                      {/* Include raw content */}
                      <div>
                        <label className="block font-medium text-gray-800 mb-1">Nội dung trang đầy đủ</label>
                        <p className="text-sm text-gray-500 mb-2">
                          Trả về nội dung đầy đủ của trang web (cần cho LLM tạo câu trả lời chi tiết)
                        </p>
                        <select
                          value={webSearchSettings.include_raw_content}
                          onChange={(e) => setWebSearchSettings(prev => ({ ...prev, include_raw_content: e.target.value }))}
                          className="w-56 px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white focus:ring-2 focus:ring-green-500 focus:border-green-500 outline-none"
                        >
                          <option value="markdown">Markdown — Nội dung đầy đủ (khuyên dùng)</option>
                          <option value="true">HTML — Nội dung thô</option>
                          <option value="false">Tắt — Chỉ snippet</option>
                        </select>
                      </div>

                      {/* Include images */}
                      <div className="flex items-center justify-between">
                        <div>
                          <div className="font-medium text-gray-800">Bao gồm hình ảnh</div>
                          <div className="text-sm text-gray-500">
                            Trả về danh sách hình ảnh liên quan từ kết quả tìm kiếm
                          </div>
                        </div>
                        <button
                          onClick={() => setWebSearchSettings(prev => ({ ...prev, include_images: !prev.include_images }))}
                          className={`relative w-12 h-6 rounded-full transition-colors ${
                            webSearchSettings.include_images ? 'bg-green-600' : 'bg-gray-300'
                          }`}
                        >
                          <span
                            className={`absolute top-0.5 left-0.5 w-5 h-5 bg-white rounded-full shadow transition-transform ${
                              webSearchSettings.include_images ? 'translate-x-6' : ''
                            }`}
                          />
                        </button>
                      </div>

                      {/* Include answer */}
                      <div className="flex items-center justify-between">
                        <div>
                          <div className="font-medium text-gray-800">Câu trả lời tóm tắt của Tavily</div>
                          <div className="text-sm text-gray-500">
                            Tavily tự tóm tắt kết quả (ngoài câu trả lời LLM của hệ thống)
                          </div>
                        </div>
                        <button
                          onClick={() => setWebSearchSettings(prev => ({ ...prev, include_answer: !prev.include_answer }))}
                          className={`relative w-12 h-6 rounded-full transition-colors ${
                            webSearchSettings.include_answer ? 'bg-green-600' : 'bg-gray-300'
                          }`}
                        >
                          <span
                            className={`absolute top-0.5 left-0.5 w-5 h-5 bg-white rounded-full shadow transition-transform ${
                              webSearchSettings.include_answer ? 'translate-x-6' : ''
                            }`}
                          />
                        </button>
                      </div>
                    </div>

                    <hr className="border-gray-100" />

                    {/* Domain filters */}
                    <div className="space-y-4">
                      <h3 className="font-medium text-gray-700 text-sm uppercase tracking-wide">Lọc theo domain</h3>

                      <div>
                        <label className="block font-medium text-gray-800 mb-1">Domain whitelist</label>
                        <p className="text-sm text-gray-500 mb-2">
                          Chỉ tìm trong các website này (phân cách bằng dấu phẩy, để trống = tất cả)
                        </p>
                        <input
                          type="text"
                          value={webSearchSettings.include_domains}
                          onChange={(e) => setWebSearchSettings(prev => ({ ...prev, include_domains: e.target.value }))}
                          placeholder="vd: thuvienphapluat.vn, luatvietnam.vn"
                          className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white focus:ring-2 focus:ring-green-500 focus:border-green-500 outline-none"
                        />
                      </div>

                      <div>
                        <label className="block font-medium text-gray-800 mb-1">Domain blacklist</label>
                        <p className="text-sm text-gray-500 mb-2">
                          Loại trừ các website này khỏi kết quả (phân cách bằng dấu phẩy)
                        </p>
                        <input
                          type="text"
                          value={webSearchSettings.exclude_domains}
                          onChange={(e) => setWebSearchSettings(prev => ({ ...prev, exclude_domains: e.target.value }))}
                          placeholder="vd: facebook.com, youtube.com"
                          className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white focus:ring-2 focus:ring-green-500 focus:border-green-500 outline-none"
                        />
                      </div>
                    </div>
                  </div>
                </div>

                {/* Info box */}
                <div className="bg-green-50 border border-green-200 rounded-xl p-5">
                  <h3 className="font-medium text-green-800 mb-2">Lưu ý về Tavily Web Search</h3>
                  <ul className="text-sm text-green-700 space-y-1 list-disc list-inside">
                    <li>Cần có <code className="bg-green-100 px-1 py-0.5 rounded">TAVILY_API_KEY</code> trong file .env</li>
                    <li>Khi bật web search, tìm kiếm web chạy song song với tra cứu đồ thị, kết quả được kết hợp</li>
                    <li>Phần tạo câu trả lời dùng <strong>cùng model</strong> với "Response Generator" trong tab Cấu hình Model</li>
                    <li>Kết quả tìm kiếm được cache tại <code className="bg-green-100 px-1 py-0.5 rounded">data/tavily_cache/</code></li>
                    <li>Mode "advanced" trả kết quả chính xác hơn nhưng tốn nhiều credit hơn</li>
                    <li>Domain whitelist/blacklist hỗ trợ lọc nguồn kết quả theo nhu cầu</li>
                  </ul>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Tab: Custom Prompts */}
        {activeTab === 'prompts' && (
          <div className="max-w-4xl">
            {(loading || promptsLoading) ? (
              <div className="flex items-center justify-center py-20 text-gray-400">
                <RefreshCw size={20} className="animate-spin mr-2" />
                Đang tải prompt...
              </div>
            ) : (
              <div className="space-y-6">
                {/* Graph Query Prompt */}
                <div className="bg-white rounded-xl border border-gray-200 shadow-sm">
                  <div className="p-5 border-b border-gray-100">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <MessageSquare size={20} className="text-blue-600" />
                        <h2 className="text-base font-semibold text-gray-800">Prompt tra cứu đồ thị</h2>
                        {customPrompts.prompt_graph_query ? (
                          <span className="text-xs bg-amber-100 text-amber-700 px-2 py-0.5 rounded-full font-medium">Tùy chỉnh</span>
                        ) : (
                          <span className="text-xs bg-gray-100 text-gray-500 px-2 py-0.5 rounded-full font-medium">Mặc định</span>
                        )}
                      </div>
                      {customPrompts.prompt_graph_query && (
                        <button
                          onClick={() => setCustomPrompts(prev => ({ ...prev, prompt_graph_query: '' }))}
                          className="flex items-center gap-1 px-3 py-1.5 text-xs text-gray-500 bg-gray-100 rounded-lg hover:bg-gray-200 transition-colors"
                          title="Khôi phục prompt mặc định"
                        >
                          <RotateCcw size={12} />
                          Về mặc định
                        </button>
                      )}
                    </div>
                    <p className="text-sm text-gray-500 mt-1">
                      System prompt cho chế độ tra cứu đồ thị pháp luật. Chỉnh sửa nội dung bên dưới để tùy chỉnh.
                    </p>
                  </div>
                  <div className="p-5">
                    <textarea
                      value={customPrompts.prompt_graph_query || defaultPrompts.prompt_graph_query || ''}
                      onChange={(e) => setCustomPrompts(prev => ({ ...prev, prompt_graph_query: e.target.value }))}
                      placeholder="Đang tải prompt mặc định..."
                      className="w-full h-72 px-3 py-2 border border-gray-300 rounded-lg text-sm font-mono bg-gray-50 focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none resize-y leading-relaxed"
                    />
                  </div>
                </div>

                {/* Info */}
                <div className="bg-amber-50 border border-amber-200 rounded-xl p-5">
                  <h3 className="font-medium text-amber-800 mb-2">Hướng dẫn tùy chỉnh Prompt</h3>
                  <ul className="text-sm text-amber-700 space-y-1 list-disc list-inside">
                    <li>Prompt hiện tại đang hiển thị trong ô soạn thảo — chỉnh sửa trực tiếp để tùy chỉnh</li>
                    <li>Nhấn "Về mặc định" để khôi phục prompt gốc của hệ thống</li>
                    <li>Nếu nội dung không thay đổi so với mặc định, hệ thống sẽ tự động dùng prompt mặc định</li>
                    <li>Prompt hỗ trợ biến: <code className="bg-amber-100 px-1 py-0.5 rounded">{'{question}'}</code>, <code className="bg-amber-100 px-1 py-0.5 rounded">{'{articles_context}'}</code>, <code className="bg-amber-100 px-1 py-0.5 rounded">{'{web_context}'}</code></li>
                    <li>Thay đổi prompt có hiệu lực ngay cho query tiếp theo sau khi nhấn "Lưu cấu hình"</li>
                  </ul>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
