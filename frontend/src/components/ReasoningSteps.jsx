import React, { useState, useMemo, Component } from 'react';
import { 
  Target, 
  Search, 
  FileText, 
  Brain,
  CheckCircle,
  Loader2,
  ChevronDown,
  ChevronUp,
  BookOpen,
  FileSearch,
  Scale,
  Database,
  List,
  Eye,
  EyeOff,
  Lightbulb,
  Link,
  ArrowRight,
  AlertTriangle,
  Info,
  MapPin,
  GitBranch,
  Compass,
  CheckSquare,
  HelpCircle
} from 'lucide-react';

// Error Boundary to catch render errors
class StepErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error };
  }

  componentDidCatch(error, errorInfo) {
    console.error('Step render error:', error, errorInfo);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="p-3 bg-red-50 border border-red-200 rounded-lg text-xs text-red-700">
          <div className="flex items-center gap-2 font-medium mb-1">
            <AlertTriangle size={14} />
            Lỗi hiển thị bước này
          </div>
          <div className="text-red-600">{this.state.error?.message || 'Unknown error'}</div>
          <button 
            onClick={() => this.setState({ hasError: false, error: null })}
            className="mt-2 px-2 py-1 bg-red-100 hover:bg-red-200 rounded text-xs"
          >
            Thử lại
          </button>
        </div>
      );
    }

    return this.props.children;
  }
}

// Component to display detailed full_output data with enhanced reasoning display
function DetailedFullOutput({ fullOutput, stepType, onViewPdf }) {
  const [showEntities, setShowEntities] = useState(false);
  const [showArticles, setShowArticles] = useState(false);
  const [showKeywords, setShowKeywords] = useState(false);
  const [showRelationships, setShowRelationships] = useState(false);
  const [showEntityArticleMapping, setShowEntityArticleMapping] = useState(false);
  const [showEvaluationDetails, setShowEvaluationDetails] = useState(false);
  const [showAnalysisBreakdown, setShowAnalysisBreakdown] = useState(false);
  
  // Safety check: ensure fullOutput is a valid object
  if (!fullOutput || typeof fullOutput !== 'object' || Object.keys(fullOutput).length === 0) return null;
  
  const entities = Array.isArray(fullOutput.entities_retrieved) ? fullOutput.entities_retrieved : [];
  const articles = Array.isArray(fullOutput.articles_retrieved) ? fullOutput.articles_retrieved : [];
  const keywords = (fullOutput.keywords && typeof fullOutput.keywords === 'object') ? fullOutput.keywords : 
                   (fullOutput.refined_keywords && typeof fullOutput.refined_keywords === 'object') ? fullOutput.refined_keywords : {};
  const allKeywords = [...(Array.isArray(keywords.high_level) ? keywords.high_level : []), ...(Array.isArray(keywords.low_level) ? keywords.low_level : [])];
  
  // New detailed fields from backend - with safety checks
  const reasonForStep = fullOutput.reason_for_step;
  const relationshipsRetrieved = Array.isArray(fullOutput.relationships_retrieved) ? fullOutput.relationships_retrieved : [];
  const entityArticleMapping = Array.isArray(fullOutput.entity_article_mapping) ? fullOutput.entity_article_mapping : [];
  const retrievalFlow = (fullOutput.retrieval_flow && typeof fullOutput.retrieval_flow === 'object') ? fullOutput.retrieval_flow : {};
  const decisionReasoning = fullOutput.decision_reasoning;
  const whyStop = fullOutput.why_stop;
  const nextAction = fullOutput.next_action;
  const evaluationResult = (fullOutput.evaluation_result && typeof fullOutput.evaluation_result === 'object') ? fullOutput.evaluation_result : {};
  const inputContextSummary = (fullOutput.input_context_summary && typeof fullOutput.input_context_summary === 'object') ? fullOutput.input_context_summary : {};
  const analysisBreakdown = (fullOutput.analysis_breakdown && typeof fullOutput.analysis_breakdown === 'object') ? fullOutput.analysis_breakdown : {};
  const nextPossibleActions = Array.isArray(fullOutput.next_possible_actions) ? fullOutput.next_possible_actions : [];
  const generationDetails = (fullOutput.generation_details && typeof fullOutput.generation_details === 'object') ? fullOutput.generation_details : {};
  const citationMapping = Array.isArray(fullOutput.citation_mapping) ? fullOutput.citation_mapping : [];
  const verificationInput = (fullOutput.verification_input && typeof fullOutput.verification_input === 'object') ? fullOutput.verification_input : {};
  const verificationResult = (fullOutput.verification_result && typeof fullOutput.verification_result === 'object') ? fullOutput.verification_result : {};
  const issuesDetail = Array.isArray(fullOutput.issues_detail) ? fullOutput.issues_detail : [];
  
  return (
    <div className="mt-2 space-y-2">
      {/* NOTE: reason_for_step is already shown in parent component, so we skip it here */}

      {/* Analysis Breakdown - For planning step */}
      {Object.keys(analysisBreakdown).length > 0 && (
        <div className="border border-purple-200 rounded-lg overflow-hidden">
          <button
            onClick={() => setShowAnalysisBreakdown(!showAnalysisBreakdown)}
            className="w-full flex items-center justify-between px-3 py-2 bg-purple-50 hover:bg-purple-100 transition-colors text-xs"
          >
            <div className="flex items-center gap-2 text-purple-700">
              <Compass size={14} />
              <span className="font-medium">Phân tích chi tiết</span>
            </div>
            {showAnalysisBreakdown ? <ChevronUp size={14} className="text-purple-500" /> : <ChevronDown size={14} className="text-purple-500" />}
          </button>
          {showAnalysisBreakdown && (
            <div className="p-3 bg-white space-y-2">
              {analysisBreakdown.intent_explanation && (
                <div className="text-xs">
                  <div className="font-medium text-purple-600 flex items-center gap-1 mb-1">
                    <Target size={12} /> Ý định:
                  </div>
                  <div className="text-gray-700 bg-purple-50 p-2 rounded">{analysisBreakdown.intent_explanation}</div>
                </div>
              )}
              {analysisBreakdown.complexity_explanation && (
                <div className="text-xs">
                  <div className="font-medium text-orange-600 flex items-center gap-1 mb-1">
                    <Scale size={12} /> Độ phức tạp:
                  </div>
                  <div className="text-gray-700 bg-orange-50 p-2 rounded">{analysisBreakdown.complexity_explanation}</div>
                </div>
              )}
              {analysisBreakdown.strategy_explanation && (
                <div className="text-xs">
                  <div className="font-medium text-blue-600 flex items-center gap-1 mb-1">
                    <Compass size={12} /> Chiến lược:
                  </div>
                  <div className="text-gray-700 bg-blue-50 p-2 rounded">{analysisBreakdown.strategy_explanation}</div>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Retrieval Flow - Shows the path of data retrieval */}
      {Object.keys(retrievalFlow).length > 0 && (
        <div className="border border-cyan-200 rounded-lg overflow-hidden bg-cyan-50 p-2">
          <div className="text-xs font-medium text-cyan-700 flex items-center gap-1 mb-2">
            <GitBranch size={12} /> Luồng truy xuất:
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="bg-cyan-100 text-cyan-800 px-2 py-1 rounded">Keywords</span>
            <ArrowRight size={12} className="text-cyan-400" />
            <span className="bg-cyan-100 text-cyan-800 px-2 py-1 rounded">
              {retrievalFlow.entities_found || 0} Entities
            </span>
            <ArrowRight size={12} className="text-cyan-400" />
            <span className="bg-cyan-100 text-cyan-800 px-2 py-1 rounded">
              {retrievalFlow.relationships_found || 0} Relationships
            </span>
            <ArrowRight size={12} className="text-cyan-400" />
            <span className="bg-cyan-100 text-cyan-800 px-2 py-1 rounded">
              {retrievalFlow.articles_found || 0} Articles
            </span>
          </div>
        </div>
      )}

      {/* Keywords Detail */}
      {allKeywords.length > 0 && (
        <div className="border border-blue-200 rounded-lg overflow-hidden">
          <button
            onClick={() => setShowKeywords(!showKeywords)}
            className="w-full flex items-center justify-between px-3 py-2 bg-blue-50 hover:bg-blue-100 transition-colors text-xs"
          >
            <div className="flex items-center gap-2 text-blue-700">
              <Search size={14} />
              <span className="font-medium">Keywords ({allKeywords.length})</span>
            </div>
            {showKeywords ? <ChevronUp size={14} className="text-blue-500" /> : <ChevronDown size={14} className="text-blue-500" />}
          </button>
          {showKeywords && (
            <div className="p-2 bg-white">
              {keywords.high_level?.length > 0 && (
                <div className="mb-2">
                  <span className="text-xs font-medium text-gray-500">High Level (khái niệm lớn):</span>
                  <div className="flex flex-wrap gap-1 mt-1">
                    {keywords.high_level.map((kw, i) => (
                      <span key={i} className="text-xs bg-blue-100 text-blue-700 px-2 py-0.5 rounded-full">{typeof kw === 'string' ? kw : String(kw || '')}</span>
                    ))}
                  </div>
                </div>
              )}
              {keywords.low_level?.length > 0 && (
                <div>
                  <span className="text-xs font-medium text-gray-500">Low Level (chi tiết cụ thể):</span>
                  <div className="flex flex-wrap gap-1 mt-1">
                    {keywords.low_level.map((kw, i) => (
                      <span key={i} className="text-xs bg-indigo-100 text-indigo-700 px-2 py-0.5 rounded-full">{typeof kw === 'string' ? kw : String(kw || '')}</span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}
      
      {/* Relationships Detail - Only show for Context Retrieval steps with valid data */}
      {relationshipsRetrieved.length > 0 && relationshipsRetrieved.some(rel => rel && (rel.source || rel.target)) && (
        <div className="border border-pink-200 rounded-lg overflow-hidden">
          <button
            onClick={() => setShowRelationships(!showRelationships)}
            className="w-full flex items-center justify-between px-3 py-2 bg-pink-50 hover:bg-pink-100 transition-colors text-xs"
          >
            <div className="flex items-center gap-2 text-pink-700">
              <Link size={14} />
              <span className="font-medium">Quan hệ giữa entities ({relationshipsRetrieved.filter(r => r && (r.source || r.target)).length})</span>
            </div>
            {showRelationships ? <ChevronUp size={14} className="text-pink-500" /> : <ChevronDown size={14} className="text-pink-500" />}
          </button>
          {showRelationships && (
            <div className="p-2 bg-white max-h-48 overflow-y-auto">
              <div className="space-y-1">
                {relationshipsRetrieved.map((rel, i) => {
                  if (!rel || typeof rel !== 'object' || (!rel.source && !rel.target)) return null;
                  return (
                  <div key={i} className="flex items-center gap-2 text-xs p-1.5 bg-gray-50 rounded">
                    <span className="bg-pink-100 text-pink-700 px-2 py-0.5 rounded">{rel.source || 'N/A'}</span>
                    <span className="text-gray-400 flex items-center gap-1">
                      <ArrowRight size={10} />
                      <span className="bg-gray-200 text-gray-600 px-1 py-0.5 rounded text-xs">{rel.type || 'N/A'}</span>
                      <ArrowRight size={10} />
                    </span>
                    <span className="bg-pink-100 text-pink-700 px-2 py-0.5 rounded">{rel.target || 'N/A'}</span>
                  </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}
      
      {/* Entity-Article Mapping - Only show when there's valid mapping data */}
      {entityArticleMapping.length > 0 && entityArticleMapping.some(m => m && m.entity) && (
        <div className="border border-teal-200 rounded-lg overflow-hidden">
          <button
            onClick={() => setShowEntityArticleMapping(!showEntityArticleMapping)}
            className="w-full flex items-center justify-between px-3 py-2 bg-teal-50 hover:bg-teal-100 transition-colors text-xs"
          >
            <div className="flex items-center gap-2 text-teal-700">
              <MapPin size={14} />
              <span className="font-medium">Entity → Điều luật ({entityArticleMapping.filter(m => m && m.entity).length})</span>
            </div>
            {showEntityArticleMapping ? <ChevronUp size={14} className="text-teal-500" /> : <ChevronDown size={14} className="text-teal-500" />}
          </button>
          {showEntityArticleMapping && (
            <div className="p-2 bg-white max-h-48 overflow-y-auto">
              <div className="space-y-2">
                {entityArticleMapping.map((mapping, i) => {
                  if (!mapping || typeof mapping !== 'object') return null;
                  return (
                  <div key={i} className="text-xs p-2 bg-gray-50 rounded border border-gray-100">
                    <div className="font-medium text-teal-700 mb-1">{mapping.entity || 'Unknown'}</div>
                    <div className="flex flex-wrap gap-1">
                      {Array.isArray(mapping.articles) && mapping.articles.map((art, j) => (
                        <span key={j} className="text-xs bg-teal-100 text-teal-800 px-2 py-0.5 rounded">
                          {typeof art === 'string' ? art : (art && typeof art === 'object' ? (art.article_number || art.name || JSON.stringify(art)) : String(art || ''))}
                        </span>
                      ))}
                    </div>
                  </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}
      
      {/* Entities Detail */}
      {entities.length > 0 && (
        <div className="border border-orange-200 rounded-lg overflow-hidden">
          <button
            onClick={() => setShowEntities(!showEntities)}
            className="w-full flex items-center justify-between px-3 py-2 bg-orange-50 hover:bg-orange-100 transition-colors text-xs"
          >
            <div className="flex items-center gap-2 text-orange-700">
              <Database size={14} />
              <span className="font-medium">Entities ({entities.length})</span>
            </div>
            {showEntities ? <EyeOff size={14} className="text-orange-500" /> : <Eye size={14} className="text-orange-500" />}
          </button>
          {showEntities && (
            <div className="p-2 bg-white max-h-48 overflow-y-auto">
              <div className="space-y-1">
                {entities.map((ent, i) => {
                  if (!ent || typeof ent !== 'object') return null;
                  return (
                  <div key={i} className="flex items-start gap-2 text-xs p-1.5 hover:bg-gray-50 rounded">
                    <span className="w-5 h-5 rounded bg-orange-100 text-orange-600 flex items-center justify-center flex-shrink-0 font-medium">
                      {i + 1}
                    </span>
                    <div className="flex-1 min-w-0">
                      <span className="font-medium text-gray-800">{ent.name || 'Unknown'}</span>
                      <span className="text-gray-400 ml-1">({ent.entity_type || 'N/A'})</span>
                      {Array.isArray(ent.source_ids) && ent.source_ids.length > 0 && (
                        <div className="text-gray-400 text-xs mt-0.5">
                          Sources: {ent.source_ids.join(', ')}
                        </div>
                      )}
                    </div>
                  </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}
      
      {/* Articles Detail */}
      {articles.length > 0 && (
        <div className="border border-emerald-200 rounded-lg overflow-hidden">
          <button
            onClick={() => setShowArticles(!showArticles)}
            className="w-full flex items-center justify-between px-3 py-2 bg-emerald-50 hover:bg-emerald-100 transition-colors text-xs"
          >
            <div className="flex items-center gap-2 text-emerald-700">
              <Scale size={14} />
              <span className="font-medium">Điều luật ({articles.length})</span>
            </div>
            {showArticles ? <EyeOff size={14} className="text-emerald-500" /> : <Eye size={14} className="text-emerald-500" />}
          </button>
          {showArticles && (
            <div className="p-2 bg-white max-h-64 overflow-y-auto">
              <div className="space-y-2">
                {articles.map((art, i) => (
                  <ArticleDetail key={i} article={art} index={i} onViewPdf={onViewPdf} />
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Evaluation Details - For evaluate step */}
      {Object.keys(evaluationResult).length > 0 && (
        <div className="border border-amber-200 rounded-lg overflow-hidden">
          <button
            onClick={() => setShowEvaluationDetails(!showEvaluationDetails)}
            className="w-full flex items-center justify-between px-3 py-2 bg-amber-50 hover:bg-amber-100 transition-colors text-xs"
          >
            <div className="flex items-center gap-2 text-amber-700">
              <CheckSquare size={14} />
              <span className="font-medium">Kết quả đánh giá</span>
              {evaluationResult.coverage_summary && (
                <span className="bg-amber-200 text-amber-800 px-2 py-0.5 rounded text-xs ml-2">
                  Coverage: {evaluationResult.coverage_summary}
                </span>
              )}
            </div>
            {showEvaluationDetails ? <ChevronUp size={14} className="text-amber-500" /> : <ChevronDown size={14} className="text-amber-500" />}
          </button>
          {showEvaluationDetails && (
            <div className="p-3 bg-white space-y-2">
              {Array.isArray(evaluationResult.missing_info) && evaluationResult.missing_info.length > 0 && (
                <div className="text-xs">
                  <div className="font-medium text-red-600 flex items-center gap-1 mb-1">
                    <AlertTriangle size={12} /> Còn thiếu:
                  </div>
                  <ul className="list-disc list-inside text-gray-700 bg-red-50 p-2 rounded">
                    {evaluationResult.missing_info.map((info, i) => (
                      <li key={i}>{typeof info === 'string' ? info : (info && typeof info === 'object' ? JSON.stringify(info) : String(info || ''))}</li>
                    ))}
                  </ul>
                </div>
              )}
              {Array.isArray(evaluationResult.suggestions) && evaluationResult.suggestions.length > 0 && (
                <div className="text-xs">
                  <div className="font-medium text-blue-600 flex items-center gap-1 mb-1">
                    <Lightbulb size={12} /> Gợi ý bổ sung:
                  </div>
                  <ul className="list-disc list-inside text-gray-700 bg-blue-50 p-2 rounded">
                    {evaluationResult.suggestions.map((sug, i) => (
                      <li key={i}>{typeof sug === 'string' ? sug : (sug && typeof sug === 'object' ? JSON.stringify(sug) : String(sug || ''))}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Decision Reasoning - For decide step */}
      {decisionReasoning && (
        <div className="border border-violet-200 rounded-lg overflow-hidden bg-violet-50 p-2">
          <div className="text-xs font-medium text-violet-700 flex items-center gap-1 mb-1">
            <Brain size={12} /> Lý do quyết định:
          </div>
          <div className="text-xs text-violet-900">{decisionReasoning}</div>
          {whyStop && (
            <div className="mt-2 text-xs bg-violet-100 text-violet-800 p-2 rounded">
              <strong>Tại sao dừng:</strong> {whyStop}
            </div>
          )}
        </div>
      )}

      {/* Verification Criteria - 4 issue types we check */}
      {Array.isArray(fullOutput.verification_criteria) && fullOutput.verification_criteria.length > 0 && (
        <div className="border border-blue-200 rounded-lg overflow-hidden bg-blue-50 p-2">
          <div className="text-xs font-medium text-blue-700 flex items-center gap-1 mb-2">
            <Eye size={12} /> 4 loại vấn đề kiểm tra:
          </div>
          <div className="grid grid-cols-2 gap-1">
            {fullOutput.verification_criteria.map((crit, i) => (
              <div key={i} className={`text-xs p-2 rounded border ${
                crit.severity === 'major' ? 'bg-red-50 border-red-200' : 'bg-yellow-50 border-yellow-200'
              }`}>
                <div className={`font-medium ${crit.severity === 'major' ? 'text-red-700' : 'text-yellow-700'}`}>
                  {crit.name}
                </div>
                <div className="text-gray-600 text-[10px]">{crit.description}</div>
                <div className="text-gray-400 text-[10px] italic mt-0.5">{crit.example}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Verification Input - What was checked */}
      {Object.keys(verificationInput).length > 0 && (
        <div className="border border-gray-200 rounded-lg overflow-hidden bg-gray-50 p-2">
          <div className="text-xs font-medium text-gray-700 flex items-center gap-1 mb-2">
            <FileSearch size={12} /> Đối tượng kiểm tra:
          </div>
          <div className="flex flex-wrap gap-2">
            <span className="bg-gray-200 text-gray-700 px-2 py-0.5 rounded text-xs">
              Câu trả lời: {verificationInput.answer_length || 0} ký tự
            </span>
            <span className="bg-blue-200 text-blue-700 px-2 py-0.5 rounded text-xs" title="Số citations [1], [2]... trong câu trả lời">
              Citations: {verificationInput.citation_count || 0} trích dẫn
            </span>
            <span className="bg-emerald-200 text-emerald-700 px-2 py-0.5 rounded text-xs" title="Số điều luật trong context (nguồn để đối chiếu)">
              Context articles: {verificationInput.source_articles_count || 0} điều
            </span>
          </div>
          {/* Note about source_articles_count = 0 */}
          {verificationInput.source_articles_count === 0 && verificationInput.citation_count > 0 && (
            <div className="mt-1 text-[10px] text-gray-500 italic">
              ℹ️ Context articles = 0 nghĩa là verification chỉ dùng nội dung citations, không có articles gốc để đối chiếu.
            </div>
          )}
          {/* Citations checked detail */}
          {Array.isArray(verificationInput.citations_checked) && verificationInput.citations_checked.length > 0 && (
            <details className="mt-2 group">
              <summary className="cursor-pointer text-xs text-blue-600 flex items-center gap-1">
                <List size={10} />
                Xem {verificationInput.citations_checked.length} citations được kiểm tra
                <ChevronDown size={10} className="group-open:rotate-180 transition-transform" />
              </summary>
              <div className="mt-1 space-y-1 max-h-24 overflow-y-auto">
                {verificationInput.citations_checked.map((cite, i) => (
                  <div key={i} className="text-xs bg-white px-2 py-1 rounded border border-gray-200">
                    <span className="bg-blue-100 text-blue-700 px-1 rounded">[{cite.id}]</span>
                    <span className="ml-1 text-gray-700">{cite.article} - {cite.law}</span>
                  </div>
                ))}
              </div>
            </details>
          )}
        </div>
      )}

      {/* Verification Result - For reflect step */}
      {Object.keys(verificationResult).length > 0 && (
        <div className={`border rounded-lg overflow-hidden p-2 ${
          verificationResult.passed ? 'border-green-200 bg-green-50' : 'border-red-200 bg-red-50'
        }`}>
          <div className={`text-xs font-medium flex items-center gap-1 mb-2 ${
            verificationResult.passed ? 'text-green-700' : 'text-red-700'
          }`}>
            {verificationResult.passed ? <CheckCircle size={12} /> : <AlertTriangle size={12} />}
            Kết quả xác minh: {verificationResult.passed ? 'Đạt ✓' : 'Có vấn đề ⚠'}
          </div>
          
          {/* 4 Issue type breakdown */}
          <div className="grid grid-cols-2 gap-1 text-xs">
            <span className={`px-2 py-1 rounded flex items-center gap-1 ${
              (verificationResult.hallucination_count || 0) === 0 
                ? 'bg-green-100 text-green-700' 
                : 'bg-red-100 text-red-700'
            }`}>
              🚨 Hallucination: {verificationResult.hallucination_count || 0}
            </span>
            <span className={`px-2 py-1 rounded flex items-center gap-1 ${
              (verificationResult.citation_error_count || 0) === 0 
                ? 'bg-green-100 text-green-700' 
                : 'bg-red-100 text-red-700'
            }`}>
              ⚠️ Trích dẫn sai: {verificationResult.citation_error_count || 0}
            </span>
            <span className={`px-2 py-1 rounded flex items-center gap-1 ${
              (verificationResult.wrong_number_count || 0) === 0 
                ? 'bg-green-100 text-green-700' 
                : 'bg-red-100 text-red-700'
            }`}>
              ⚠️ Số liệu sai: {verificationResult.wrong_number_count || 0}
            </span>
            <span className={`px-2 py-1 rounded flex items-center gap-1 ${
              (verificationResult.incomplete_count || 0) === 0 
                ? 'bg-green-100 text-green-700' 
                : 'bg-yellow-100 text-yellow-700'
            }`}>
              📋 Thiếu thông tin: {verificationResult.incomplete_count || 0}
            </span>
          </div>
        </div>
      )}
      
      {/* Reflection Reasoning - LLM's explanation */}
      {fullOutput.reflection_reasoning && (
        <div className="border border-purple-200 rounded-lg overflow-hidden bg-purple-50 p-2">
          <div className="text-xs font-medium text-purple-700 flex items-center gap-1 mb-1">
            <Brain size={12} /> Phân tích của AI:
          </div>
          <div className="text-xs text-purple-900 whitespace-pre-wrap">{fullOutput.reflection_reasoning}</div>
        </div>
      )}
      
      {/* Verification Summary - when passed */}
      {fullOutput.verification_summary && (
        <div className="text-xs text-green-700 bg-green-100 p-2 rounded border border-green-200 flex items-center gap-1">
          <CheckCircle size={12} /> {fullOutput.verification_summary}
        </div>
      )}

      {/* Issues Detail - For reflect step */}
      {Array.isArray(issuesDetail) && issuesDetail.length > 0 && (
        <div className="border border-red-200 rounded-lg overflow-hidden bg-red-50 p-2">
          <div className="text-xs font-medium text-red-700 flex items-center gap-1 mb-2">
            <AlertTriangle size={12} /> Chi tiết vấn đề phát hiện ({issuesDetail.length}):
          </div>
          <div className="space-y-2">
            {issuesDetail.map((issue, i) => {
              if (!issue || typeof issue !== 'object') return null;
              const issueTypeIcons = {
                'hallucination': '🚨',
                'incorrect_citation': '⚠️',
                'wrong_number': '⚠️',
                'incomplete': '📋'
              };
              const issueTypeLabels = {
                'hallucination': 'Bịa đặt',
                'incorrect_citation': 'Trích dẫn sai',
                'wrong_number': 'Số liệu sai',
                'incomplete': 'Thiếu thông tin'
              };
              return (
              <div key={i} className={`text-xs p-2 rounded border ${
                issue.severity === 'major' ? 'bg-red-100 border-red-300 text-red-800' : 
                'bg-yellow-100 border-yellow-300 text-yellow-800'
              }`}>
                <div className="font-medium flex items-center gap-1">
                  <span>{issueTypeIcons[issue.type] || '❓'}</span>
                  <span>{issueTypeLabels[issue.type] || issue.type}</span>
                  <span className={`ml-auto px-1.5 py-0.5 rounded text-[10px] ${
                    issue.severity === 'major' ? 'bg-red-200' : 'bg-yellow-200'
                  }`}>
                    {issue.severity === 'major' ? 'Nghiêm trọng' : 'Nhẹ'}
                  </span>
                </div>
                <div className="mt-1">{issue.description || 'Không có mô tả'}</div>
                {issue.suggestion && (
                  <div className="mt-1 text-[10px] italic text-gray-600">
                    💡 {issue.suggestion}
                  </div>
                )}
              </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Next Action - Shows what will happen next */}
      {nextAction && (
        <div className="border border-green-200 rounded-lg overflow-hidden bg-green-50 p-2">
          <div className="text-xs font-medium text-green-700 flex items-center gap-1">
            <ArrowRight size={12} /> Bước tiếp theo: <span className="text-green-800">{nextAction}</span>
          </div>
        </div>
      )}

      {/* Next Possible Actions - From evaluation */}
      {nextPossibleActions.length > 0 && (
        <div className="text-xs bg-gray-50 p-2 rounded border border-gray-200">
          <div className="font-medium text-gray-600 mb-1 flex items-center gap-1">
            <HelpCircle size={12} /> Các hành động có thể:
          </div>
          <div className="flex flex-wrap gap-1">
            {Array.isArray(nextPossibleActions) && nextPossibleActions.length > 0 && nextPossibleActions.map((action, i) => (
              <span key={i} className="bg-gray-200 text-gray-700 px-2 py-0.5 rounded text-xs">{typeof action === 'string' ? action : (action && typeof action === 'object' ? JSON.stringify(action) : String(action || ''))}</span>
            ))}
          </div>
        </div>
      )}
      
      {/* Generation Details - For generate step */}
      {Object.keys(generationDetails).length > 0 && (
        <div className="text-xs bg-green-50 p-2 rounded border border-green-200">
          <div className="font-medium text-green-700 mb-1">Chi tiết tạo câu trả lời:</div>
          {generationDetails.source_articles_count && (
            <div className="text-gray-700">Số điều luật nguồn: {generationDetails.source_articles_count}</div>
          )}
          {generationDetails.entities_covered_count && (
            <div className="text-gray-700">Số entities đã bao phủ: {generationDetails.entities_covered_count}</div>
          )}
        </div>
      )}

      {/* Citation Mapping - For generate step */}
      {citationMapping.length > 0 && (
        <div className="text-xs bg-blue-50 p-2 rounded border border-blue-200">
          <div className="font-medium text-blue-700 mb-1">Mapping trích dẫn ({citationMapping.length}):</div>
          <div className="space-y-1 max-h-48 overflow-y-auto">
            {citationMapping.map((cite, i) => {
              if (!cite || typeof cite !== 'object') return null;
              return (
              <div key={i} className="text-gray-700">
                <span className="bg-blue-200 text-blue-800 px-1 rounded">[{cite.citation_id || i + 1}]</span>
                <span className="mx-1">→</span>
                <span>{cite.article_reference || 'N/A'}</span>
              </div>
              );
            })}
          </div>
        </div>
      )}
      
      {/* Other full_output fields - Decision summary */}
      {fullOutput.decision && (
        <div className="text-xs bg-gray-100 p-2 rounded">
          <span className="font-medium text-gray-600">Quyết định: </span>
          <span className={fullOutput.decision === 'sufficient' ? 'text-green-600 font-medium' : 'text-yellow-600 font-medium'}>
            {fullOutput.decision === 'sufficient' ? '✓ Đủ thông tin' : '⚠ Chưa đủ - cần bổ sung'}
          </span>
          {fullOutput.confidence !== undefined && !isNaN(fullOutput.confidence) && (
            <span className="text-gray-500 ml-2">
              (Độ tin cậy: {((fullOutput.confidence || 0) * 100).toFixed(0)}%)
            </span>
          )}
        </div>
      )}
    </div>
  );
}

// Component to display article detail with expandable content
function ArticleDetail({ article, index, onViewPdf }) {
  const [expanded, setExpanded] = useState(false);
  
  // Safety check
  if (!article || typeof article !== 'object') {
    return (
      <div className="text-xs text-gray-500 p-2 bg-gray-100 rounded">
        Điều luật {index + 1}: Dữ liệu không hợp lệ
      </div>
    );
  }
  
  const handleViewPdf = (e) => {
    e.stopPropagation();
    if (onViewPdf) {
      onViewPdf(article);
    }
  };
  
  return (
    <div className="border border-gray-200 rounded-lg overflow-hidden">
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-start gap-2 p-2 bg-gray-50 hover:bg-gray-100 transition-colors text-left text-xs"
      >
        <span className="w-5 h-5 rounded bg-emerald-100 text-emerald-600 flex items-center justify-center flex-shrink-0 font-medium">
          {index + 1}
        </span>
        <div className="flex-1 min-w-0">
          <div className="font-semibold text-gray-800">{article.article_number || 'Không xác định'}</div>
          {article.article_title && (
            <div className="text-gray-600">{article.article_title}</div>
          )}
          <div className="text-blue-600 text-xs">{article.law_name || 'Không xác định'}</div>
          {article.relevance_score !== undefined && article.relevance_score > 0 && (
            <div className="text-gray-400 text-xs">
              Relevance: {((article.relevance_score || 0) * 100).toFixed(0)}%
            </div>
          )}
        </div>
        <div className="flex items-center gap-1 flex-shrink-0">
          {onViewPdf && (
            <button
              onClick={handleViewPdf}
              className="px-2 py-1 text-xs bg-green-100 text-green-700 hover:bg-green-200 rounded transition-colors flex items-center gap-1"
              title="Xem PDF gốc"
            >
              <FileText size={10} />
              PDF
            </button>
          )}
          <ChevronDown size={14} className={`text-gray-400 transition-transform ${expanded ? 'rotate-180' : ''}`} />
        </div>
      </button>
      {expanded && article.full_content && (
        <div className="p-2 bg-white border-t border-gray-100 max-h-48 overflow-y-auto">
          <div className="text-xs text-gray-700 whitespace-pre-wrap leading-relaxed">
            {article.full_content}
          </div>
        </div>
      )}
    </div>
  );
}

// 4 Main Steps Configuration
const MAIN_STEPS = {
  planning: {
    id: 'planning',
    name: 'Phân tích câu hỏi',
    icon: Target,
    color: 'text-purple-600 bg-purple-50',
    stepTypes: ['planning']
  },
  research: {
    id: 'research', 
    name: 'Nghiên cứu pháp luật',
    icon: BookOpen,
    color: 'text-blue-600 bg-blue-50',
    stepTypes: ['retrieve', 'evaluate', 'refine', 'decide']
  },
  generate: {
    id: 'generate',
    name: 'Tạo câu trả lời',
    icon: FileText,
    color: 'text-green-600 bg-green-50',
    stepTypes: ['generate']
  },
  verify: {
    id: 'verify',
    name: 'Kiểm tra & Xác minh',
    icon: Brain,
    color: 'text-pink-600 bg-pink-50',
    stepTypes: ['reflect']
  }
};

// Consolidate raw steps into 4 main steps
function consolidateSteps(rawSteps) {
  if (!rawSteps || rawSteps.length === 0) return [];
  
  const consolidated = [];
  
  // 1. Planning step
  const planningSteps = rawSteps.filter(s => s.step_type === 'planning');
  if (planningSteps.length > 0) {
    const step = planningSteps[0];
    consolidated.push({
      ...MAIN_STEPS.planning,
      status: step.status || 'completed',
      duration_ms: step.duration_ms,
      output_summary: step.full_output?.complexity 
        ? `Độ phức tạp: ${step.full_output.complexity}, Chiến lược: ${step.full_output.retrieval_strategy}`
        : step.output_summary,
      subSteps: planningSteps,
      rawData: step.full_output
    });
  }
  
  // 2. Research step (consolidate all retrieve, evaluate, refine, decide)
  const researchTypes = ['retrieve', 'evaluate', 'refine', 'decide'];
  const researchSteps = rawSteps.filter(s => researchTypes.includes(s.step_type));
  
  if (researchSteps.length > 0) {
    // Calculate totals from research steps
    let totalEntities = 0;
    let totalArticles = 0;
    let iterations = 0;
    let articlesFetched = [];
    let totalDuration = 0;
    let isRunning = false;
    
    researchSteps.forEach(step => {
      if (!step || typeof step !== 'object') return;
      
      if (step.status === 'running') isRunning = true;
      totalDuration += step.duration_ms || 0;
      
      if (step.step_type === 'retrieve') {
        if (step.step_name?.includes('Iteration')) {
          const match = step.step_name.match(/Iteration (\d+)/);
          if (match) iterations = Math.max(iterations, parseInt(match[1]) || 0);
        }
        if (step.full_output && typeof step.full_output === 'object') {
          if (typeof step.full_output.entity_count === 'number') {
            totalEntities = Math.max(totalEntities, step.full_output.entity_count);
          }
          if (typeof step.full_output.article_count === 'number') {
            totalArticles += step.full_output.article_count;
          }
        }
        // Track fetched articles
        if (step.step_name?.includes('Fetching Article')) {
          const articleInfo = step.input_summary || '';
          if (articleInfo && !articlesFetched.includes(articleInfo)) {
            articlesFetched.push(articleInfo);
          }
        }
        if (step.step_name?.includes('Direct Article Fetch')) {
          const results = (step.full_output && Array.isArray(step.full_output.results)) ? step.full_output.results : [];
          results.forEach(r => {
            if (r && typeof r === 'object') {
              const info = `${r.article_number || ''} - ${r.law_name || ''}`;
              if (info !== ' - ' && !articlesFetched.includes(info)) {
                articlesFetched.push(info);
              }
            }
          });
        }
      }
      
      if (step.step_type === 'evaluate' && step.full_output && typeof step.full_output === 'object') {
        const coverage = step.full_output.entity_coverage;
        if (typeof coverage === 'number' && !isNaN(coverage)) {
          totalEntities = Math.max(totalEntities, coverage * 100);
        }
      }
    });
    
    // Build summary
    let summary = '';
    if (iterations > 0) summary += `${iterations} vòng lặp`;
    if (totalArticles > 0) summary += summary ? `, ${totalArticles} điều luật` : `${totalArticles} điều luật`;
    if (articlesFetched.length > 0) {
      summary += summary ? ` (${articlesFetched.join(', ')})` : '';
    }
    
    const lastResearchStep = researchSteps[researchSteps.length - 1];
    
    consolidated.push({
      ...MAIN_STEPS.research,
      status: isRunning ? 'running' : (lastResearchStep?.status || 'completed'),
      duration_ms: totalDuration,
      output_summary: summary || 'Đang tìm kiếm...',
      subSteps: researchSteps,
      stats: {
        iterations,
        entities: totalEntities,
        articles: totalArticles,
        articlesFetched
      }
    });
  }
  
  // 3. Generate step
  const generateSteps = rawSteps.filter(s => s.step_type === 'generate');
  if (generateSteps.length > 0) {
    const step = generateSteps[0];
    const citationCount = step.full_output?.citations?.length || 0;
    consolidated.push({
      ...MAIN_STEPS.generate,
      status: step.status || 'completed',
      duration_ms: step.duration_ms,
      output_summary: citationCount > 0 
        ? `Câu trả lời với ${citationCount} trích dẫn pháp luật`
        : step.output_summary,
      subSteps: generateSteps,
      rawData: step.full_output
    });
  }
  
  // 4. Verify step
  const verifySteps = rawSteps.filter(s => s.step_type === 'reflect');
  if (verifySteps.length > 0) {
    const step = verifySteps[0];
    const passed = step.full_output?.passed;
    const issues = step.full_output?.issues?.length || 0;
    consolidated.push({
      ...MAIN_STEPS.verify,
      status: step.status || 'completed',
      duration_ms: step.duration_ms,
      output_summary: passed !== undefined 
        ? (passed ? '✓ Đã xác minh chính xác' : `⚠ Có ${issues} vấn đề cần lưu ý`)
        : step.output_summary,
      subSteps: verifySteps,
      rawData: step.full_output
    });
  }
  
  return consolidated;
}

// Compact sub-step display for research phase
function ResearchSubInfo({ stats }) {
  if (!stats) return null;
  
  const { iterations, articles, articlesFetched } = stats;
  
  return (
    <div className="flex flex-wrap gap-2 mt-1.5">
      {iterations > 0 && (
        <span className="inline-flex items-center gap-1 text-xs bg-blue-100 text-blue-700 px-2 py-0.5 rounded">
          <Search size={10} />
          {iterations} vòng
        </span>
      )}
      {articles > 0 && (
        <span className="inline-flex items-center gap-1 text-xs bg-green-100 text-green-700 px-2 py-0.5 rounded">
          <Scale size={10} />
          {articles} điều luật
        </span>
      )}
      {articlesFetched?.length > 0 && (
        <span className="inline-flex items-center gap-1 text-xs bg-purple-100 text-purple-700 px-2 py-0.5 rounded">
          <FileSearch size={10} />
          {articlesFetched.length} fetched
        </span>
      )}
    </div>
  );
}

// Individual consolidated step item
function ConsolidatedStepItem({ step, index, onViewPdf }) {
  const [expanded, setExpanded] = useState(false);
  
  const handleExpand = () => {
    console.log('Step clicked:', step.name, 'Current expanded:', expanded);
    setExpanded(!expanded);
    console.log('After toggle, expanded should be:', !expanded);
  };
  
  const Icon = step.icon || FileText;
  const colorClass = step.color || 'text-gray-600 bg-gray-50';
  const isRunning = step.status === 'running';
  const isCompleted = step.status === 'completed';

  return (
    <div
      className={`step-item border rounded-xl overflow-hidden transition-all duration-200 ${
        isRunning ? 'border-blue-300 shadow-md step-running step-thinking' : 
        isCompleted ? 'border-gray-200 bg-white hover:border-gray-300 hover:shadow-sm' : 'border-gray-100 bg-gray-50'
      }`}
    >
      {/* Step Header */}
      <button
        onClick={handleExpand}
        className={`w-full flex items-center gap-3 p-3 text-left transition-colors ${
          isRunning ? 'bg-blue-50/50' : 'hover:bg-gray-50'
        }`}
      >
        {/* Step Number */}
        <div className={`flex-shrink-0 w-8 h-8 rounded-full flex items-center justify-center text-sm font-bold transition-all ${
          isCompleted ? 'bg-green-500 text-white shadow-sm' : 
          isRunning ? 'bg-blue-500 text-white shadow-sm' : 'bg-gray-200 text-gray-500'
        }`}>
          {isCompleted ? (
            <CheckCircle size={16} className="checkmark-icon" />
          ) : (
            index + 1
          )}
        </div>

        {/* Icon */}
        <div className={`flex-shrink-0 p-2.5 rounded-lg ${colorClass} transition-transform ${isRunning ? 'scale-110' : ''}`}>
          {isRunning ? (
            <Loader2 size={18} className="animate-spin" />
          ) : (
            <Icon size={18} />
          )}
        </div>

        {/* Content */}
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <span className={`font-semibold text-sm ${isRunning ? 'text-blue-700' : 'text-gray-800'}`}>
              {step.name}
            </span>
            {isRunning && (
              <span className="flex items-center gap-1.5 text-xs text-blue-600 font-medium">
                <span>đang xử lý</span>
                <span className="flex items-center gap-0.5">
                  <span className="typing-dot"></span>
                  <span className="typing-dot"></span>
                  <span className="typing-dot"></span>
                </span>
              </span>
            )}
          </div>
          
          {/* Summary or stats */}
          {step.id === 'research' && step.stats ? (
            <ResearchSubInfo stats={step.stats} />
          ) : step.output_summary && !expanded ? (
            <p className="text-xs text-gray-500 mt-0.5">
              {step.output_summary}
            </p>
          ) : null}
        </div>

        {/* Duration & Expand */}
        <div className="flex items-center gap-2 flex-shrink-0">
          {step.duration_ms > 0 && isCompleted && (
            <span className="text-xs text-gray-500 bg-gray-100 px-2 py-1 rounded-md font-medium">
              {step.duration_ms > 1000 ? `${(step.duration_ms/1000).toFixed(1)}s` : `${step.duration_ms}ms`}
            </span>
          )}
          {step.subSteps?.length > 1 && (
            <span className="text-xs text-gray-400">
              ({step.subSteps.length})
            </span>
          )}
          {expanded ? <ChevronUp size={16} className="text-gray-400" /> : <ChevronDown size={16} className="text-gray-400" />}
        </div>
      </button>

      {/* Expanded Details - show sub-steps with input/output */}
      {expanded && (
        <StepErrorBoundary>
        <div className="border-t border-gray-100 bg-gray-50 p-3 space-y-2">
          {step.output_summary && (
            <div className="text-sm text-gray-700 mb-2 font-medium">{step.output_summary}</div>
          )}
          
          {Array.isArray(step.subSteps) && step.subSteps.length > 0 && (
            <div className="space-y-2">
              <div className="text-xs font-medium text-gray-500 mb-1">Chi tiết ({step.subSteps.length} bước):</div>
              <div className="max-h-80 overflow-y-auto space-y-2">
                {step.subSteps.map((sub, i) => {
                  // Safety check for sub object
                  if (!sub || typeof sub !== 'object') {
                    return (
                      <div key={i} className="bg-gray-100 p-2 rounded text-xs text-gray-500">
                        Bước {i + 1}: Dữ liệu không hợp lệ
                      </div>
                    );
                  }
                  
                  // Wrap in try-catch to prevent crashes
                  try {
                    // Safely extract properties with defaults
                    const stepName = sub.step_name || `Bước ${i + 1}`;
                    const durationMs = typeof sub.duration_ms === 'number' ? sub.duration_ms : 0;
                    const inputSummary = sub.input_summary || '';
                    const stepType = sub.step_type || '';
                    const outputSummary = sub.output_summary || '';
                    const fullOutput = (sub.full_output && typeof sub.full_output === 'object') ? sub.full_output : null;
                  
                  return (
                  <div key={i} className="bg-white p-3 rounded-lg border border-gray-200 shadow-sm">
                    {/* Step header */}
                    <div className="flex items-center gap-2 mb-2">
                      <span className="w-6 h-6 rounded-full bg-blue-100 text-blue-600 flex items-center justify-center text-xs font-bold flex-shrink-0">
                        {i + 1}
                      </span>
                      <span className="text-sm font-semibold text-gray-800 flex-1">{stepName}</span>
                      {durationMs > 0 && (
                        <span className="text-xs text-gray-400 bg-gray-100 px-2 py-0.5 rounded flex-shrink-0">
                          {durationMs > 1000 ? `${(durationMs/1000).toFixed(1)}s` : `${durationMs}ms`}
                        </span>
                      )}
                    </div>
                    
                    {/* REASON - Why this step runs (NEW - shown prominently) */}
                    {fullOutput?.reason_for_step && (
                      <div className="mb-2 bg-yellow-50 border border-yellow-200 rounded-lg p-2">
                        <div className="text-xs font-medium text-yellow-700 mb-1 flex items-center gap-1">
                          <Lightbulb size={12} />
                          Tại sao thực hiện bước này?
                        </div>
                        <div className="text-xs text-yellow-900">
                          {fullOutput.reason_for_step}
                        </div>
                      </div>
                    )}
                    
                    {/* Input summary */}
                    {inputSummary && (
                      <div className="mb-2">
                        <div className="text-xs font-medium text-purple-600 mb-1 flex items-center gap-1">
                          <span className="w-1.5 h-1.5 rounded-full bg-purple-500"></span>
                          Input:
                        </div>
                        <div className="text-xs text-gray-600 bg-purple-50 p-2 rounded border-l-2 border-purple-300">
                          {inputSummary}
                        </div>
                      </div>
                    )}
                    
                    {/* Output - Show structured data based on step type */}
                    <div className="mb-2">
                      <div className="text-xs font-medium text-green-600 mb-1 flex items-center gap-1">
                        <span className="w-1.5 h-1.5 rounded-full bg-green-500"></span>
                        Output:
                      </div>
                      <div className="text-xs bg-green-50 p-2 rounded border-l-2 border-green-300 space-y-1">
                        {/* Planning step output */}
                        {stepType === 'planning' && fullOutput && (
                          <>
                            {fullOutput.intent && (
                              <div><span className="font-medium text-gray-700">Intent:</span> <span className="text-gray-600">{fullOutput.intent}</span></div>
                            )}
                            {fullOutput.complexity && (
                              <div><span className="font-medium text-gray-700">Complexity:</span> <span className="text-gray-600">{fullOutput.complexity}</span></div>
                            )}
                            {fullOutput.retrieval_strategy && (
                              <div><span className="font-medium text-gray-700">Strategy:</span> <span className="text-gray-600">{fullOutput.retrieval_strategy}</span></div>
                            )}
                            {/* Keywords - check both keywords and initial_keywords */}
                            {(fullOutput.keywords?.high_level?.length > 0 || fullOutput.initial_keywords?.high_level?.length > 0) && (
                              <div>
                                <span className="font-medium text-gray-700">High-level keywords:</span>
                                <div className="flex flex-wrap gap-1 mt-1">
                                  {(fullOutput.keywords?.high_level || fullOutput.initial_keywords?.high_level || []).map((kw, i) => (
                                    <span key={i} className="bg-blue-100 text-blue-700 px-2 py-0.5 rounded-full text-xs">{typeof kw === 'string' ? kw : String(kw || '')}</span>
                                  ))}
                                </div>
                              </div>
                            )}
                            {(fullOutput.keywords?.low_level?.length > 0 || fullOutput.initial_keywords?.low_level?.length > 0) && (
                              <div>
                                <span className="font-medium text-gray-700">Low-level keywords:</span>
                                <div className="flex flex-wrap gap-1 mt-1">
                                  {(fullOutput.keywords?.low_level || fullOutput.initial_keywords?.low_level || []).map((kw, i) => (
                                    <span key={i} className="bg-indigo-100 text-indigo-700 px-2 py-0.5 rounded-full text-xs">{typeof kw === 'string' ? kw : String(kw || '')}</span>
                                  ))}
                                </div>
                              </div>
                            )}
                            {Array.isArray(fullOutput.sub_questions) && fullOutput.sub_questions.length > 0 && (
                              <div>
                                <span className="font-medium text-gray-700">Sub-questions:</span>
                                <ul className="list-disc list-inside ml-2 text-gray-600">
                                  {fullOutput.sub_questions.map((q, i) => (
                                    <li key={i}>{typeof q === 'string' ? q : (q && typeof q === 'object' ? JSON.stringify(q) : String(q || ''))}</li>
                                  ))}
                                </ul>
                              </div>
                            )}
                            {/* Reasoning/Thinking */}
                            {fullOutput.reasoning && (
                              <div>
                                <span className="font-medium text-gray-700">Thinking:</span>
                                <div className="text-gray-600 bg-gray-100 p-2 rounded mt-1 italic">
                                  {fullOutput.reasoning}
                                </div>
                              </div>
                            )}
                          </>
                        )}
                        
                        {/* Retrieve step output - detect subtype by step name */}
                        {stepType === 'retrieve' && fullOutput && (
                          <>
                            {/* Context Retrieval step - main retrieval with entities/relationships/articles */}
                            {stepName.includes('Context Retrieval') && (
                              <>
                                {fullOutput.entity_count !== undefined && (
                                  <div><span className="font-medium text-gray-700">Entities found:</span> <span className="text-gray-600">{fullOutput.entity_count}</span></div>
                                )}
                                {fullOutput.relationship_count !== undefined && (
                                  <div><span className="font-medium text-gray-700">Relationships found:</span> <span className="text-gray-600">{fullOutput.relationship_count}</span></div>
                                )}
                                {fullOutput.article_count !== undefined && (
                                  <div><span className="font-medium text-gray-700">Articles found:</span> <span className="text-gray-600">{fullOutput.article_count}</span></div>
                                )}
                                {fullOutput.retrieval_flow && (
                                  <div className="flex items-center gap-1 flex-wrap mt-1">
                                    <span className="font-medium text-gray-700">Flow:</span>
                                    <span className="bg-cyan-100 text-cyan-700 px-1.5 py-0.5 rounded text-xs">{fullOutput.retrieval_flow.entities_found || 0} entities</span>
                                    <span className="text-gray-400">→</span>
                                    <span className="bg-cyan-100 text-cyan-700 px-1.5 py-0.5 rounded text-xs">{fullOutput.retrieval_flow.relationships_found || 0} relationships</span>
                                    <span className="text-gray-400">→</span>
                                    <span className="bg-cyan-100 text-cyan-700 px-1.5 py-0.5 rounded text-xs">{fullOutput.retrieval_flow.articles_found || 0} articles</span>
                                  </div>
                                )}
                              </>
                            )}
                            
                            {/* Fetching Article step - individual article request (placeholder) */}
                            {stepName.includes('Fetching Article') && (
                              <div className="space-y-1">
                                <div className="flex items-center gap-2">
                                  <span className="font-medium text-gray-700">Article:</span>
                                  <span className="bg-purple-100 text-purple-700 px-2 py-0.5 rounded text-xs">
                                    Điều {fullOutput.article_number || '?'}
                                  </span>
                                  {fullOutput.law_name && (
                                    <span className="text-gray-500 text-xs">({fullOutput.law_name})</span>
                                  )}
                                </div>
                                {fullOutput.reason && (
                                  <div className="text-gray-600 text-xs italic">Lý do: {fullOutput.reason}</div>
                                )}
                                <div className="text-green-600 text-xs flex items-center gap-1">
                                  <CheckCircle size={10} />
                                  Đã yêu cầu → Xem kết quả ở bước Direct Article Fetch
                                </div>
                              </div>
                            )}
                            
                            {/* Direct Article Fetch step - result of direct fetch */}
                            {stepName.includes('Direct Article Fetch') && (
                              <div className="space-y-2">
                                <div className="flex items-center gap-2">
                                  <span className="font-medium text-gray-700">Kết quả:</span>
                                  <span className="bg-green-100 text-green-700 px-2 py-0.5 rounded text-xs">
                                    {fullOutput.found_count || 0} tìm thấy
                                  </span>
                                  {fullOutput.not_found_count > 0 && (
                                    <span className="bg-red-100 text-red-700 px-2 py-0.5 rounded text-xs">
                                      {fullOutput.not_found_count} không tìm thấy
                                    </span>
                                  )}
                                </div>
                                {fullOutput.fetch_method && (
                                  <div className="text-gray-500 text-xs">Phương pháp: {fullOutput.fetch_method}</div>
                                )}
                                {Array.isArray(fullOutput.articles_fetched) && fullOutput.articles_fetched.length > 0 && (
                                  <div className="space-y-1 mt-2">
                                    <div className="font-medium text-gray-600 text-xs">Các điều luật đã fetch:</div>
                                    {fullOutput.articles_fetched.map((art, i) => (
                                      <div key={i} className="bg-emerald-50 p-2 rounded text-xs">
                                        <div className="font-medium text-emerald-700">{art.article_number} - {art.law_name}</div>
                                        {art.article_title && (
                                          <div className="text-gray-600">{art.article_title}</div>
                                        )}
                                        {art.content_preview && (
                                          <div className="text-gray-500 mt-1 line-clamp-2">{art.content_preview}</div>
                                        )}
                                      </div>
                                    ))}
                                  </div>
                                )}
                              </div>
                            )}
                          </>
                        )}
                        
                        {/* Evaluate step output */}
                        {stepType === 'evaluate' && fullOutput && (
                          <>
                            {/* Input context summary */}
                            {fullOutput.input_context_summary && (
                              <div className="mb-2">
                                <span className="font-medium text-gray-700">Context đã thu thập:</span>
                                <div className="flex flex-wrap gap-2 mt-1">
                                  <span className="bg-orange-100 text-orange-700 px-2 py-0.5 rounded text-xs">
                                    {fullOutput.input_context_summary.entity_count || 0} entities
                                  </span>
                                  <span className="bg-pink-100 text-pink-700 px-2 py-0.5 rounded text-xs">
                                    {fullOutput.input_context_summary.relationship_count || 0} relationships
                                  </span>
                                  <span className="bg-emerald-100 text-emerald-700 px-2 py-0.5 rounded text-xs">
                                    {fullOutput.input_context_summary.article_count || 0} articles
                                  </span>
                                </div>
                              </div>
                            )}
                            
                            {/* Evaluation result */}
                            {fullOutput.evaluation_result && (
                              <div className="mb-2">
                                <span className="font-medium text-gray-700">Kết quả đánh giá:</span>
                                <div className="space-y-1 mt-1">
                                  {fullOutput.evaluation_result.confidence_score !== undefined && (
                                    <div className="flex items-center gap-2">
                                      <span className="text-gray-600">Confidence:</span>
                                      <span className={`font-medium ${fullOutput.evaluation_result.confidence_score >= 0.7 ? 'text-green-600' : 'text-yellow-600'}`}>
                                        {((fullOutput.evaluation_result.confidence_score || 0) * 100).toFixed(0)}%
                                      </span>
                                      {fullOutput.evaluation_result.confidence_threshold !== undefined && (
                                        <span className="text-gray-400">/ threshold {((fullOutput.evaluation_result.confidence_threshold || 0) * 100).toFixed(0)}%</span>
                                      )}
                                    </div>
                                  )}
                                  <div className="flex items-center gap-2">
                                    <span className="text-gray-600">Decision:</span>
                                    <span className={fullOutput.evaluation_result.is_sufficient ? 'text-green-600 font-medium' : 'text-yellow-600 font-medium'}>
                                      {fullOutput.evaluation_result.is_sufficient ? '✓ ĐỦ thông tin' : '⚠ CHƯA ĐỦ'}
                                    </span>
                                  </div>
                                </div>
                              </div>
                            )}
                            
                            {/* Decision explanation */}
                            {fullOutput.decision_explanation && (
                              <div className="mb-2">
                                <span className="font-medium text-gray-700">Giải thích:</span>
                                <div className="text-gray-600 bg-gray-100 p-2 rounded mt-1">
                                  {fullOutput.decision_explanation}
                                </div>
                              </div>
                            )}
                            
                            {/* Missing info */}
                            {Array.isArray(fullOutput.missing_info) && fullOutput.missing_info.length > 0 && (
                              <div className="mb-2">
                                <span className="font-medium text-red-600">Còn thiếu:</span>
                                <ul className="list-disc list-inside ml-2 text-red-600 mt-1">
                                  {fullOutput.missing_info.map((m, i) => (
                                    <li key={i}>{typeof m === 'string' ? m : (m && typeof m === 'object' ? JSON.stringify(m) : String(m || ''))}</li>
                                  ))}
                                </ul>
                              </div>
                            )}
                            
                            {/* Suggestions */}
                            {Array.isArray(fullOutput.suggestions) && fullOutput.suggestions.length > 0 && (
                              <div className="mb-2">
                                <span className="font-medium text-blue-600">Gợi ý bổ sung:</span>
                                <ul className="list-disc list-inside ml-2 text-blue-600 mt-1">
                                  {fullOutput.suggestions.map((s, i) => (
                                    <li key={i}>{typeof s === 'string' ? s : (s && typeof s === 'object' ? JSON.stringify(s) : String(s || ''))}</li>
                                  ))}
                                </ul>
                              </div>
                            )}
                            
                            {/* Direct article requests */}
                            {Array.isArray(fullOutput.direct_article_requests) && fullOutput.direct_article_requests.length > 0 && (
                              <div className="mb-2">
                                <span className="font-medium text-purple-600">Yêu cầu fetch trực tiếp:</span>
                                <div className="flex flex-wrap gap-1 mt-1">
                                  {fullOutput.direct_article_requests.map((art, i) => {
                                    // Handle both string and object formats
                                    const displayText = typeof art === 'string' 
                                      ? art 
                                      : (art && typeof art === 'object')
                                        ? `${art.article_number || ''} - ${art.law_name || ''}`.trim() || 'N/A'
                                        : String(art || 'N/A');
                                    return (
                                      <span key={i} className="bg-purple-100 text-purple-700 px-2 py-0.5 rounded text-xs" title={art?.reason || ''}>
                                        {displayText}
                                      </span>
                                    );
                                  })}
                                </div>
                              </div>
                            )}
                            
                            {/* Next possible actions */}
                            {Array.isArray(fullOutput.next_possible_actions) && fullOutput.next_possible_actions.length > 0 && (
                              <div>
                                <span className="font-medium text-gray-700">Bước tiếp theo có thể:</span>
                                <div className="flex flex-wrap gap-1 mt-1">
                                  {fullOutput.next_possible_actions.map((a, i) => (
                                    <span key={i} className="bg-gray-200 text-gray-700 px-2 py-0.5 rounded text-xs">
                                      {typeof a === 'string' ? a : (a && typeof a === 'object' ? JSON.stringify(a) : String(a || ''))}
                                    </span>
                                  ))}
                                </div>
                              </div>
                            )}
                          </>
                        )}
                        
                        {/* Generate step output */}
                        {stepType === 'generate' && fullOutput && (
                          <>
                            {/* Input context summary */}
                            {fullOutput.input_context_summary && (
                              <div className="mb-2">
                                <span className="font-medium text-gray-700">Context đầu vào:</span>
                                <div className="flex flex-wrap gap-2 mt-1">
                                  <span className="bg-orange-100 text-orange-700 px-2 py-0.5 rounded text-xs">
                                    {fullOutput.input_context_summary.entity_count || 0} entities
                                  </span>
                                  <span className="bg-pink-100 text-pink-700 px-2 py-0.5 rounded text-xs">
                                    {fullOutput.input_context_summary.relationship_count || 0} relationships
                                  </span>
                                  <span className="bg-emerald-100 text-emerald-700 px-2 py-0.5 rounded text-xs">
                                    {fullOutput.input_context_summary.article_count || 0} articles
                                  </span>
                                </div>
                              </div>
                            )}
                            
                            {/* Entities used */}
                            {Array.isArray(fullOutput.entities_used) && fullOutput.entities_used.length > 0 && (
                              <div className="mb-2">
                                <details className="group">
                                  <summary className="cursor-pointer font-medium text-orange-700 text-xs flex items-center gap-1">
                                    <Database size={12} />
                                    Entities đã dùng ({fullOutput.entities_used.length})
                                    <ChevronDown size={12} className="group-open:rotate-180 transition-transform" />
                                  </summary>
                                  <div className="mt-1 max-h-32 overflow-y-auto bg-orange-50 rounded p-2 space-y-1">
                                    {fullOutput.entities_used.map((ent, i) => (
                                      <div key={i} className="text-xs flex items-center gap-2">
                                        <span className="bg-orange-200 text-orange-800 px-1.5 py-0.5 rounded">{ent.name}</span>
                                        <span className="text-gray-400">({ent.entity_type})</span>
                                      </div>
                                    ))}
                                  </div>
                                </details>
                              </div>
                            )}
                            
                            {/* Relationships used */}
                            {Array.isArray(fullOutput.relationships_used) && fullOutput.relationships_used.length > 0 && (
                              <div className="mb-2">
                                <details className="group">
                                  <summary className="cursor-pointer font-medium text-pink-700 text-xs flex items-center gap-1">
                                    <Link size={12} />
                                    Relationships đã dùng ({fullOutput.relationships_used.length})
                                    <ChevronDown size={12} className="group-open:rotate-180 transition-transform" />
                                  </summary>
                                  <div className="mt-1 max-h-32 overflow-y-auto bg-pink-50 rounded p-2 space-y-1">
                                    {fullOutput.relationships_used.map((rel, i) => (
                                      <div key={i} className="text-xs flex items-center gap-1">
                                        <span className="bg-pink-200 text-pink-800 px-1 py-0.5 rounded">{rel.source}</span>
                                        <span className="text-gray-400">→</span>
                                        <span className="bg-gray-200 text-gray-700 px-1 py-0.5 rounded">{rel.type}</span>
                                        <span className="text-gray-400">→</span>
                                        <span className="bg-pink-200 text-pink-800 px-1 py-0.5 rounded">{rel.target}</span>
                                      </div>
                                    ))}
                                  </div>
                                </details>
                              </div>
                            )}
                            
                            {/* Articles used */}
                            {Array.isArray(fullOutput.articles_used) && fullOutput.articles_used.length > 0 && (
                              <div className="mb-2">
                                <details className="group">
                                  <summary className="cursor-pointer font-medium text-emerald-700 text-xs flex items-center gap-1">
                                    <Scale size={12} />
                                    Điều luật đã dùng ({fullOutput.articles_used.length})
                                    <ChevronDown size={12} className="group-open:rotate-180 transition-transform" />
                                  </summary>
                                  <div className="mt-1 max-h-48 overflow-y-auto bg-emerald-50 rounded p-2 space-y-2">
                                    {fullOutput.articles_used.map((art, i) => (
                                      <div key={i} className="text-xs p-2 bg-white rounded border border-emerald-200">
                                        <div className="font-medium text-emerald-800">{art.article_number}</div>
                                        <div className="text-emerald-600 text-xs">{art.law_name}</div>
                                        {art.title && <div className="text-gray-600 italic">{art.title}</div>}
                                        {art.content_preview && (
                                          <div className="text-gray-500 mt-1 line-clamp-2">{art.content_preview}</div>
                                        )}
                                      </div>
                                    ))}
                                  </div>
                                </details>
                              </div>
                            )}
                            
                            {/* Citations */}
                            {fullOutput.citations?.length > 0 && (
                              <div className="mb-2">
                                <span className="font-medium text-gray-700">Citations output:</span>
                                <span className="text-gray-600 ml-1">{fullOutput.citations.length} trích dẫn pháp luật</span>
                              </div>
                            )}
                            
                            {/* Citation mapping */}
                            {Array.isArray(fullOutput.citation_mapping) && fullOutput.citation_mapping.length > 0 && (
                              <div className="mb-2">
                                <details className="group">
                                  <summary className="cursor-pointer font-medium text-blue-700 text-xs flex items-center gap-1">
                                    <List size={12} />
                                    Mapping trích dẫn ({fullOutput.citation_mapping.length})
                                    <ChevronDown size={12} className="group-open:rotate-180 transition-transform" />
                                  </summary>
                                  <div className="mt-1 max-h-32 overflow-y-auto bg-blue-50 rounded p-2 space-y-1">
                                    {fullOutput.citation_mapping.map((cite, i) => (
                                      <div key={i} className="text-xs flex items-center gap-1">
                                        <span className="bg-blue-200 text-blue-800 px-1.5 py-0.5 rounded font-medium">[{cite.citation_id}]</span>
                                        <span className="text-gray-400">→</span>
                                        <span className="text-gray-700">{cite.article_number} - {cite.law_name}</span>
                                      </div>
                                    ))}
                                  </div>
                                </details>
                              </div>
                            )}
                            
                            {/* Generation details */}
                            {fullOutput.generation_details && (
                              <div className="text-gray-500 text-xs bg-gray-50 p-2 rounded mt-2">
                                <div className="flex flex-wrap gap-3">
                                  {fullOutput.generation_details.model_used && (
                                    <span>Model: <span className="font-medium">{fullOutput.generation_details.model_used}</span></span>
                                  )}
                                  {fullOutput.generation_details.thinking_enabled && (
                                    <span>Thinking: <span className="font-medium">{fullOutput.generation_details.thinking_length} chars</span></span>
                                  )}
                                  {fullOutput.generation_details.answer_length && (
                                    <span>Answer: <span className="font-medium">{fullOutput.generation_details.answer_length} chars</span></span>
                                  )}
                                </div>
                              </div>
                            )}
                          </>
                        )}
                        
                        {/* Reflect step output */}
                        {stepType === 'reflect' && fullOutput && (
                          <>
                            {/* Verification input */}
                            {fullOutput.verification_input && (
                              <div className="mb-2">
                                <span className="font-medium text-gray-700">Đối tượng kiểm tra:</span>
                                <div className="text-gray-600 text-xs mt-1">
                                  <div>Câu trả lời: {fullOutput.verification_input.answer_length || 0} ký tự</div>
                                  <div>Citations: {fullOutput.verification_input.citation_count || 0} trích dẫn</div>
                                  <div>Articles nguồn: {fullOutput.verification_input.source_article_count || 0} điều</div>
                                </div>
                              </div>
                            )}
                            
                            {/* Verification result */}
                            {fullOutput.verification_result && (
                              <div className="mb-2">
                                <span className="font-medium text-gray-700">Kết quả xác minh:</span>
                                <div className="space-y-1 mt-1">
                                  <div className="flex items-center gap-2">
                                    <span className="text-gray-600">Status:</span>
                                    <span className={fullOutput.verification_result.passed ? 'text-green-600 font-medium' : 'text-red-600 font-medium'}>
                                      {fullOutput.verification_result.passed ? '✓ PASSED' : '⚠ HAS ISSUES'}
                                    </span>
                                  </div>
                                  {fullOutput.verification_result.score !== undefined && !isNaN(fullOutput.verification_result.score) && (
                                    <div className="flex items-center gap-2">
                                      <span className="text-gray-600">Accuracy score:</span>
                                      <span className="font-medium">{((fullOutput.verification_result.score || 0) * 100).toFixed(0)}%</span>
                                    </div>
                                  )}
                                </div>
                              </div>
                            )}
                            
                            {/* Issues detail */}
                            {Array.isArray(fullOutput.issues_detail) && fullOutput.issues_detail.length > 0 && (
                              <div className="mb-2">
                                <span className="font-medium text-red-600">Các vấn đề phát hiện:</span>
                                <div className="space-y-1 mt-1">
                                  {fullOutput.issues_detail.map((issue, i) => (
                                    <div key={i} className={`text-xs p-2 rounded ${
                                      issue.severity === 'high' ? 'bg-red-100 text-red-800' : 
                                      issue.severity === 'medium' ? 'bg-yellow-100 text-yellow-800' : 
                                      'bg-gray-100 text-gray-700'
                                    }`}>
                                      <div className="font-medium">[{issue.severity?.toUpperCase()}] {issue.type}</div>
                                      <div>{issue.description}</div>
                                    </div>
                                  ))}
                                </div>
                              </div>
                            )}
                            
                            {/* Fallback for simple issues array */}
                            {!fullOutput.issues_detail && Array.isArray(fullOutput.issues) && fullOutput.issues.length > 0 && (
                              <div>
                                <span className="font-medium text-red-600">Issues:</span>
                                <ul className="list-disc list-inside ml-2 text-red-600 mt-1">
                                  {fullOutput.issues.map((issue, i) => (
                                    <li key={i}>{typeof issue === 'string' ? issue : issue.description || JSON.stringify(issue)}</li>
                                  ))}
                                </ul>
                              </div>
                            )}
                          </>
                        )}
                        
                        {/* Decide step output */}
                        {stepType === 'decide' && fullOutput && (
                          <>
                            <div className="flex items-center gap-2 mb-2">
                              <span className="font-medium text-gray-700">Quyết định:</span>
                              <span className={fullOutput.decision === 'sufficient' ? 'text-green-600 font-medium' : 'text-yellow-600 font-medium'}>
                                {fullOutput.decision === 'sufficient' ? '✓ ĐỦ thông tin - chuyển sang tạo câu trả lời' : '⚠ CHƯA ĐỦ - cần tìm thêm'}
                              </span>
                            </div>
                            {fullOutput.confidence !== undefined && (
                              <div className="mb-1">
                                <span className="text-gray-600">Độ tin cậy:</span>
                                <span className="ml-1 font-medium">{((fullOutput.confidence || 0) * 100).toFixed(0)}%</span>
                                {fullOutput.confidence_threshold && (
                                  <span className="text-gray-400 ml-1">/ ngưỡng {((fullOutput.confidence_threshold || 0) * 100).toFixed(0)}%</span>
                                )}
                              </div>
                            )}
                            {fullOutput.decision_reasoning && (
                              <div className="text-gray-600 bg-violet-50 p-2 rounded mt-1">{fullOutput.decision_reasoning}</div>
                            )}
                            {fullOutput.why_stop && (
                              <div className="text-violet-700 text-xs mt-1 bg-violet-100 p-1.5 rounded">
                                <strong>Lý do:</strong> {fullOutput.why_stop}
                              </div>
                            )}
                            {fullOutput.next_action && (
                              <div className="flex items-center gap-1 mt-2 text-green-600 text-xs">
                                <ArrowRight size={12} />
                                Bước tiếp theo: <span className="font-medium">{fullOutput.next_action}</span>
                              </div>
                            )}
                          </>
                        )}
                        
                        {/* Refine step output */}
                        {stepType === 'refine' && fullOutput && (
                          <>
                            {fullOutput.input_from_evaluate && (
                              <div className="mb-2">
                                <span className="font-medium text-gray-700">Đầu vào từ Evaluate:</span>
                                <div className="text-xs mt-1 bg-yellow-50 p-2 rounded space-y-1">
                                  <div>Confidence: <span className="text-yellow-700">{((fullOutput.input_from_evaluate?.confidence_score || 0) * 100).toFixed(0)}%</span></div>
                                  {Array.isArray(fullOutput.input_from_evaluate?.missing_info) && fullOutput.input_from_evaluate.missing_info.length > 0 && (
                                    <div>
                                      <span className="text-red-600">Còn thiếu:</span>
                                      <ul className="list-disc list-inside ml-2">
                                        {fullOutput.input_from_evaluate.missing_info.slice(0, 3).map((m, i) => (
                                          <li key={i}>{typeof m === 'string' ? m : JSON.stringify(m)}</li>
                                        ))}
                                      </ul>
                                    </div>
                                  )}
                                </div>
                              </div>
                            )}
                            {(fullOutput.added_high_level?.length > 0 || fullOutput.added_low_level?.length > 0) && (
                              <div className="mb-2">
                                <span className="font-medium text-gray-700">Keywords mới thêm:</span>
                                <div className="flex flex-wrap gap-1 mt-1">
                                  {fullOutput.added_high_level?.map((kw, i) => (
                                    <span key={`h-${i}`} className="bg-blue-100 text-blue-700 px-2 py-0.5 rounded-full text-xs">+{typeof kw === 'string' ? kw : String(kw || '')}</span>
                                  ))}
                                  {fullOutput.added_low_level?.map((kw, i) => (
                                    <span key={`l-${i}`} className="bg-indigo-100 text-indigo-700 px-2 py-0.5 rounded-full text-xs">+{typeof kw === 'string' ? kw : String(kw || '')}</span>
                                  ))}
                                </div>
                              </div>
                            )}
                            {fullOutput.refinement_logic && (
                              <div className="text-gray-500 text-xs italic">{fullOutput.refinement_logic}</div>
                            )}
                            {fullOutput.next_action && (
                              <div className="flex items-center gap-1 mt-2 text-blue-600 text-xs">
                                <ArrowRight size={12} />
                                {fullOutput.next_action}
                              </div>
                            )}
                          </>
                        )}
                        
                        {/* Fallback to output_summary if no structured data */}
                        {!['planning', 'retrieve', 'evaluate', 'generate', 'reflect', 'decide', 'refine'].includes(stepType) && outputSummary && (
                          <div className="text-gray-600">{outputSummary}</div>
                        )}
                      </div>
                    </div>
                    
                    {/* Detailed full_output with expandable sections */}
                    {fullOutput && typeof fullOutput === 'object' && Object.keys(fullOutput).length > 0 && (
                      <StepErrorBoundary>
                        <DetailedFullOutput fullOutput={fullOutput} stepType={stepType} onViewPdf={onViewPdf} />
                      </StepErrorBoundary>
                    )}
                  </div>
                  );
                  } catch (error) {
                    console.error('Error rendering sub-step:', i, error);
                    return (
                      <div key={i} className="bg-red-50 p-2 rounded text-xs text-red-600">
                        Lỗi hiển thị bước {i + 1}: {error.message}
                      </div>
                    );
                  }
                })}
              </div>
            </div>
          )}
        </div>
        </StepErrorBoundary>
      )}
      
      {/* Thinking indicator at the bottom when step is running */}
      {isRunning && (
        <div className="flex justify-center items-center py-2 border-t border-blue-200 bg-blue-50/50">
          <div className="flex items-center gap-1.5 text-blue-500">
            <span className="text-xs font-medium">đang suy nghĩ</span>
            <span className="flex items-center gap-0.5">
              <span className="thinking-dot w-1.5 h-1.5 bg-blue-500 rounded-full animate-bounce" style={{ animationDelay: '0ms' }}></span>
              <span className="thinking-dot w-1.5 h-1.5 bg-blue-500 rounded-full animate-bounce" style={{ animationDelay: '150ms' }}></span>
              <span className="thinking-dot w-1.5 h-1.5 bg-blue-500 rounded-full animate-bounce" style={{ animationDelay: '300ms' }}></span>
            </span>
          </div>
        </div>
      )}
    </div>
  );
}

function ReasoningSteps({ steps, onViewPdf }) {
  // Consolidate raw steps into 4 main steps
  const consolidatedSteps = useMemo(() => consolidateSteps(steps), [steps]);
  
  if (!steps || steps.length === 0) {
    return (
      <div className="flex items-center gap-3 text-gray-500 p-4 bg-gradient-to-r from-gray-50 to-gray-100 rounded-xl border border-gray-200">
        <div className="relative">
          <Loader2 size={20} className="animate-spin text-blue-500" />
          <div className="absolute inset-0 bg-blue-500/20 rounded-full animate-ping" />
        </div>
        <div className="flex-1">
          <div className="flex items-center gap-2">
            <span className="text-sm font-medium text-gray-700">Đang khởi tạo</span>
            <span className="flex items-center gap-1 text-blue-500">
              <span className="typing-dot"></span>
              <span className="typing-dot"></span>
              <span className="typing-dot"></span>
            </span>
          </div>
          <span className="text-xs text-gray-400">Chuẩn bị phân tích câu hỏi</span>
        </div>
      </div>
    );
  }

  const completedCount = consolidatedSteps.filter(s => s.status === 'completed').length;
  const runningStep = consolidatedSteps.find(s => s.status === 'running');
  const progress = consolidatedSteps.length > 0 ? (completedCount / consolidatedSteps.length) * 100 : 0;
  
  // Only consider "all complete" when we have all 4 main steps AND all are completed
  // OR when the last step is verify/reflect and it's completed
  const hasVerifyStep = consolidatedSteps.some(s => s.id === 'verify' || s.name?.includes('Kiểm tra') || s.name?.includes('Xác minh'));
  const verifyCompleted = consolidatedSteps.find(s => s.id === 'verify' || s.name?.includes('Kiểm tra'))?.status === 'completed';
  const isAllComplete = hasVerifyStep && verifyCompleted;

  return (
    <div className="space-y-3">
      {/* Header with progress */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="text-sm font-semibold text-gray-700">
            Tiến trình suy luận
          </div>
          {isAllComplete ? (
            <span className="text-xs bg-green-100 text-green-700 px-2 py-0.5 rounded-full font-medium">
              Hoàn tất
            </span>
          ) : runningStep ? (
            <span className="flex items-center gap-1.5 text-xs bg-blue-100 text-blue-700 px-2 py-0.5 rounded-full font-medium">
              <span>Đang suy luận</span>
              <span className="flex items-center gap-0.5">
                <span className="typing-dot"></span>
                <span className="typing-dot"></span>
                <span className="typing-dot"></span>
              </span>
            </span>
          ) : null}
        </div>
        <div className="text-xs text-gray-400">
          {completedCount}/{consolidatedSteps.length} bước
        </div>
      </div>

      {/* Progress bar */}
      <div className="h-1.5 bg-gray-200 rounded-full overflow-hidden">
        <div 
          className={`h-full rounded-full transition-all duration-500 ease-out ${isAllComplete ? 'bg-gradient-to-r from-green-500 to-green-600' : 'bg-gradient-to-r from-blue-500 to-blue-600'}`}
          style={{ width: `${progress}%` }}
        />
      </div>
      
      {/* Consolidated Steps list */}
      <div className="space-y-2">
        {consolidatedSteps.map((step, idx) => (
          <StepErrorBoundary key={step.id || idx}>
            <ConsolidatedStepItem step={step} index={idx} onViewPdf={onViewPdf} />
          </StepErrorBoundary>
        ))}
        
        {/* Thinking indicator at bottom when still processing */}
        {!isAllComplete && (
          <div className="flex items-center justify-center py-3">
            <div className="flex items-center gap-1">
              <span className="thinking-dot w-2 h-2 bg-blue-500 rounded-full" style={{ animationDelay: '0ms' }}></span>
              <span className="thinking-dot w-2 h-2 bg-blue-500 rounded-full" style={{ animationDelay: '150ms' }}></span>
              <span className="thinking-dot w-2 h-2 bg-blue-500 rounded-full" style={{ animationDelay: '300ms' }}></span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default ReasoningSteps;
