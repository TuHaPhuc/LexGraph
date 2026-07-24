import React, { useState, useRef, useEffect } from 'react';
import { Send, Menu, ChevronDown, ChevronUp, Brain, FileText, CheckCircle, Loader2, Globe, Scale, BookOpen, Cpu, Search } from 'lucide-react';
import MessageBubble from './MessageBubble';
import ReasoningSteps from './ReasoningSteps';

function ChatArea({
  messages,
  isLoading,
  reasoningSteps,
  currentThinking,
  strategy,
  onStrategyChange,
  onSendMessage,
  sidebarOpen,
  onToggleSidebar,
  onViewPdf,
  pdfPrefetchStatus,
  displaySettings
}) {
  const [input, setInput] = useState('');
  const [showThinking, setShowThinking] = useState(true);
  const messagesEndRef = useRef(null);
  const inputRef = useRef(null);
  const thinkingContentRef = useRef(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, reasoningSteps, isLoading]);

  useEffect(() => {
    if (currentThinking && showThinking && thinkingContentRef.current) {
      thinkingContentRef.current.scrollTop = thinkingContentRef.current.scrollHeight;
    }
  }, [currentThinking, showThinking]);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  useEffect(() => {
    const textarea = inputRef.current;
    if (textarea) {
      textarea.style.height = 'auto';
      const maxHeight = 200;
      const newHeight = Math.min(textarea.scrollHeight, maxHeight);
      textarea.style.height = `${newHeight}px`;
      textarea.style.overflowY = textarea.scrollHeight > maxHeight ? 'auto' : 'hidden';
    }
  }, [input]);

  const handleSubmit = (e) => {
    e.preventDefault();
    if (input.trim() && !isLoading) {
      onSendMessage(input.trim());
      setInput('');
      if (inputRef.current) {
        inputRef.current.style.height = '48px';
      }
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit(e);
    }
  };

  const strategies = [
    { value: 'local', label: 'Local', desc: 'Tìm kiếm theo entity (thực thể pháp lý)' },
    { value: 'hybrid', label: 'Hybrid', desc: 'Kết hợp entity + relationship' },
    { value: 'global', label: 'Global', desc: 'Tìm kiếm theo relationship (mối quan hệ)' }
  ];

  return (
    <div className="flex-1 flex flex-col h-full bg-white">
      {/* Header */}
      <div className="flex items-center justify-between px-5 py-3 border-b border-gray-200 bg-white">
        <div className="flex items-center gap-3">
          {!sidebarOpen && (
            <button
              onClick={onToggleSidebar}
              className="p-2 hover:bg-gray-100 rounded-lg transition-colors"
            >
              <Menu size={20} />
            </button>
          )}
          <div className="flex items-center gap-2">
            <Scale size={18} className="text-blue-600" />
            <h2 className="font-semibold text-gray-800">Chatbot Pháp Luật Việt Nam</h2>
          </div>
        </div>

        {/* Strategy Selector */}
        <div className="flex items-center gap-2">
          {displaySettings?.web_search_enabled && (
            <div className="flex items-center gap-1.5 px-3 py-1.5 bg-emerald-50 text-emerald-700 rounded-lg text-xs font-medium border border-emerald-200">
              <Globe size={14} />
              <span>Web bổ trợ</span>
            </div>
          )}
          {!displaySettings?.web_search_enabled && (
            <div className="flex items-center gap-1 bg-gray-100 rounded-xl p-1">
              {strategies.map((s) => (
                <button
                  key={s.value}
                  onClick={() => onStrategyChange(s.value)}
                  className={`px-3 py-1.5 rounded-lg text-sm font-medium transition-all ${
                    strategy === s.value
                      ? 'bg-white text-blue-600 shadow-sm ring-1 ring-gray-200'
                      : 'text-gray-500 hover:text-gray-700'
                  }`}
                  title={s.desc}
                >
                  {s.label}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Messages Area */}
      <div className="flex-1 overflow-y-auto">
        {messages.length === 0 && !isLoading ? (
          <div className="h-full flex flex-col items-center justify-center px-4">
            <div className="text-center max-w-lg">
              {/* Hero Icon */}
              <div className="inline-flex items-center justify-center w-16 h-16 bg-gradient-to-br from-blue-100 to-indigo-100 rounded-2xl mb-6 shadow-sm">
                <Scale size={32} className="text-blue-600" />
              </div>
              <h3 className="text-2xl font-bold text-gray-800 mb-2">
                Legal Graph AI
              </h3>
              <p className="text-gray-500 mb-8 leading-relaxed">
                Hệ thống AI pháp luật sử dụng GraphRAG — kết hợp Knowledge Graph và 
                Retrieval-Augmented Generation để trả lời câu hỏi pháp luật với trích dẫn chính xác.
              </p>

              {/* Feature pills */}
              <div className="flex items-center justify-center gap-3 mb-8 flex-wrap">
                <span className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-blue-50 text-blue-700 rounded-full text-xs font-medium border border-blue-100">
                  <BookOpen size={12} /> Neo4j Knowledge Graph
                </span>
                <span className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-purple-50 text-purple-700 rounded-full text-xs font-medium border border-purple-100">
                  <Cpu size={12} /> Agentic RAG
                </span>
                <span className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-emerald-50 text-emerald-700 rounded-full text-xs font-medium border border-emerald-100">
                  <Search size={12} /> Hybrid Retrieval
                </span>
              </div>

              {/* Sample questions */}
              <div className="grid gap-2.5 text-sm max-w-md mx-auto">
                <button
                  onClick={() => setInput('Học phí đại học công lập được quy định như thế nào theo Luật Giáo dục đại học?')}
                  className="text-left px-4 py-3.5 border border-gray-200 rounded-xl hover:bg-blue-50 hover:border-blue-200 transition-all group"
                >
                  <span className="text-gray-700 group-hover:text-blue-700">🎓 Học phí đại học công lập được quy định như thế nào theo Luật Giáo dục đại học?</span>
                </button>
                <button
                  onClick={() => setInput('Điều kiện để thành lập trường đại học tư thục là gì?')}
                  className="text-left px-4 py-3.5 border border-gray-200 rounded-xl hover:bg-blue-50 hover:border-blue-200 transition-all group"
                >
                  <span className="text-gray-700 group-hover:text-blue-700">🏫 Điều kiện để thành lập trường đại học tư thục là gì?</span>
                </button>
                <button
                  onClick={() => setInput('Quyền tự chủ của cơ sở giáo dục đại học được quy định ra sao?')}
                  className="text-left px-4 py-3.5 border border-gray-200 rounded-xl hover:bg-blue-50 hover:border-blue-200 transition-all group"
                >
                  <span className="text-gray-700 group-hover:text-blue-700">📋 Quyền tự chủ của cơ sở giáo dục đại học được quy định ra sao?</span>
                </button>
              </div>
            </div>
          </div>
        ) : (
          <div className="max-w-3xl mx-auto px-4 py-6">
            {messages.map((msg, idx) => (
              <MessageBubble key={msg.id || idx} message={msg} onViewPdf={onViewPdf} pdfPrefetchStatus={pdfPrefetchStatus} displaySettings={displaySettings} />
            ))}

            {/* Loading State with Thinking at TOP */}
            {isLoading && (
              <div className="py-4">
                {currentThinking && (
                  <div className="mb-4 border border-purple-200 rounded-xl overflow-hidden shadow-sm">
                    <button
                      onClick={() => setShowThinking(!showThinking)}
                      className="w-full flex items-center justify-between px-4 py-3 bg-gradient-to-r from-purple-50 to-pink-50 hover:from-purple-100 hover:to-pink-100 transition-colors text-sm"
                    >
                      <div className="flex items-center gap-2 text-purple-700">
                        <Brain size={18} className="animate-pulse text-purple-500" />
                        <span className="font-semibold">Đang suy luận...</span>
                        <span className="text-xs text-purple-400 ml-2">
                          ({currentThinking.length > 1000 ? `${Math.round(currentThinking.length/1000)}k` : currentThinking.length} ký tự)
                        </span>
                      </div>
                      {showThinking ? <ChevronUp size={18} className="text-purple-400" /> : <ChevronDown size={18} className="text-purple-400" />}
                    </button>
                    {(showThinking || currentThinking.length < 500) && (
                      <div className="border-l-4 border-purple-300 bg-white">
                        <div 
                          ref={thinkingContentRef}
                          className="p-4 max-h-96 overflow-y-auto scroll-smooth"
                        >
                          <div className="text-sm text-gray-600 leading-relaxed whitespace-pre-wrap">
                            {currentThinking}
                            <span className="animate-pulse text-purple-500">▌</span>
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                )}
                
                <ReasoningSteps steps={reasoningSteps} onViewPdf={onViewPdf} />

                {reasoningSteps.length > 0 && !reasoningSteps.every(s => s.status === 'completed') && (
                  <div className="flex items-center gap-2 mt-4 text-gray-500">
                    <Loader2 size={16} className="animate-spin" />
                    <span className="text-sm">Đang xử lý...</span>
                  </div>
                )}
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>
        )}
      </div>

      {/* Input Area */}
      <div className="border-t border-gray-200 bg-white p-4">
        <form onSubmit={handleSubmit} className="max-w-3xl mx-auto">
          <div className="flex items-end gap-3">
            <div className="flex-1 relative">
              <textarea
                ref={inputRef}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Nhập câu hỏi pháp luật..."
                className="w-full px-4 py-3 pr-12 border border-gray-300 rounded-2xl resize-none focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-all bg-gray-50 focus:bg-white"
                rows={1}
                style={{ minHeight: '48px', maxHeight: '200px', overflowY: 'hidden' }}
                disabled={isLoading}
              />
            </div>
            <button
              type="submit"
              disabled={!input.trim() || isLoading}
              className="p-3 bg-gradient-to-r from-blue-600 to-indigo-600 text-white rounded-2xl hover:from-blue-700 hover:to-indigo-700 disabled:from-gray-300 disabled:to-gray-300 disabled:cursor-not-allowed transition-all shadow-sm hover:shadow-md"
            >
              {isLoading ? (
                <Loader2 size={20} className="animate-spin" />
              ) : (
                <Send size={20} />
              )}
            </button>
          </div>
          <p className="text-xs text-gray-400 text-center mt-2">
            AI có thể mắc lỗi. Kết quả kèm trích dẫn điều luật để kiểm chứng.
          </p>
        </form>
      </div>
    </div>
  );
}

export default ChatArea;
