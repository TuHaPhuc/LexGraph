import React, { useState, useCallback, useRef, useEffect } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { User, Bot, ChevronDown, ChevronUp, Brain, FileText, BookOpen, Scale, ExternalLink, Loader2, CheckCircle, Globe } from 'lucide-react';
import ReasoningSteps from './ReasoningSteps';

// Format legal article content with proper indentation
function formatLegalContent(content) {
  if (!content) return '';
  
  // Split into lines and format
  return content
    .split('\n')
    .map(line => {
      // Indent numbered items (1., 2., a), b), etc.)
      if (/^\s*\d+\./.test(line)) {
        return line; // Keep as-is for numbered items
      }
      if (/^\s*[a-z]\)/.test(line)) {
        return '   ' + line.trim(); // Indent sub-items
      }
      return line;
    })
    .join('\n');
}

// Citation Item with expandable full content
function CitationItem({ citation, isHighlighted, citationRef, onViewPdf, pdfPrefetchStatus }) {
  const [expanded, setExpanded] = useState(isHighlighted);
  
  // Auto expand when highlighted
  useEffect(() => {
    if (isHighlighted) {
      setExpanded(true);
    }
  }, [isHighlighted]);
  
  // Get display law name
  const lawName = citation.law_name || 'Không xác định';
  // Prefer full_content over content_snippet
  const displayContent = citation.full_content || citation.content || citation.content_snippet || '';
  const formattedContent = formatLegalContent(displayContent);
  
  // Handle View PDF click
  const handleViewPdf = (e) => {
    e.stopPropagation();
    if (onViewPdf) {
      onViewPdf(citation);
    }
  };
  
  return (
    <div 
      ref={citationRef}
      id={`citation-${citation.id.replace(/[\[\]]/g, '')}`}
      className={`border rounded-xl overflow-hidden transition-all duration-300 ${
        isHighlighted 
          ? 'border-blue-400 ring-2 ring-blue-200 shadow-lg bg-blue-50/30' 
          : 'border-gray-200 hover:border-blue-200 hover:shadow-sm'
      }`}
    >
      <button
        onClick={() => setExpanded(!expanded)}
        className={`w-full flex items-start gap-3 p-3 text-left transition-colors text-sm ${
          isHighlighted ? 'bg-blue-50' : 'hover:bg-blue-50/50'
        }`}
      >
        <span className={`flex-shrink-0 font-bold px-2.5 py-1 rounded-lg text-xs ${
          isHighlighted ? 'text-white bg-blue-600 animate-pulse' : 'text-blue-600 bg-blue-100'
        }`}>
          {citation.id}
        </span>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <Scale size={14} className="text-gray-400" />
            <span className="font-semibold text-gray-800">{citation.article_number}</span>
            {citation.article_title && (
              <span className="text-gray-600 font-medium">- {citation.article_title}</span>
            )}
          </div>
          <span className="text-blue-600 text-xs font-medium mt-1 inline-block bg-blue-50 px-2 py-0.5 rounded">
            {lawName}
          </span>
        </div>
        <div className="flex items-center gap-2 flex-shrink-0">
          {onViewPdf && (() => {
            // Get the prefetch status for this citation
            // Use cache_key from backend if available, otherwise compute locally
            const cacheKey = citation.cache_key || 
              `${citation.article_number}_${citation.law_name}`.toLowerCase()
              .replace(/\s+/g, '_').replace(/[/\-]+/g, '_');
            const status = pdfPrefetchStatus?.[cacheKey];
            
            // Determine button style based on status
            const isPending = status === 'pending';
            const isCompleted = status === 'completed';
            
            const buttonClass = isPending
              ? 'bg-yellow-100 text-yellow-700 cursor-wait'
              : isCompleted
              ? 'bg-green-100 text-green-700 hover:bg-green-200'
              : 'bg-gray-100 text-gray-600 hover:bg-gray-200';
            
            const Icon = isPending ? Loader2 : isCompleted ? CheckCircle : FileText;
            const iconClass = isPending ? 'animate-spin' : '';
            const title = isPending ? 'Đang tải PDF...' : isCompleted ? 'PDF đã sẵn sàng' : 'Xem PDF gốc';
            
            return (
              <button
                onClick={handleViewPdf}
                disabled={isPending}
                className={`px-2 py-1 text-xs ${buttonClass} rounded-lg transition-colors flex items-center gap-1`}
                title={title}
              >
                <Icon size={12} className={iconClass} />
                PDF
              </button>
            );
          })()}
          <ChevronDown 
            size={16} 
            className={`text-gray-400 transition-transform duration-200 ${expanded ? 'rotate-180' : ''}`} 
          />
        </div>
      </button>
      
      {expanded && formattedContent && (
        <div className="px-4 py-3 bg-gradient-to-b from-gray-50 to-white border-t border-gray-100">
          <div className="text-sm text-gray-700 whitespace-pre-wrap max-h-[500px] overflow-y-auto leading-relaxed font-normal">
            {formattedContent}
          </div>
        </div>
      )}
    </div>
  );
}

// Web Citation Item for Tavily web search results
function WebCitationItem({ citation, isHighlighted, citationRef }) {
  const [expanded, setExpanded] = useState(isHighlighted);
  
  useEffect(() => {
    if (isHighlighted) {
      setExpanded(true);
    }
  }, [isHighlighted]);

  const domain = citation.domain || (() => {
    try { return new URL(citation.url).hostname; } catch { return ''; }
  })();
  const faviconUrl = citation.favicon || (citation.url ? `https://www.google.com/s2/favicons?domain=${domain}&sz=32` : '');

  return (
    <div
      ref={citationRef}
      id={`citation-${citation.id.replace(/[\[\]]/g, '')}`}
      className={`border rounded-xl overflow-hidden transition-all duration-300 ${
        isHighlighted
          ? 'border-green-400 ring-2 ring-green-200 shadow-lg bg-green-50/30'
          : 'border-gray-200 hover:border-green-200 hover:shadow-sm'
      }`}
    >
      <button
        onClick={() => setExpanded(!expanded)}
        className={`w-full flex items-start gap-3 p-3 text-left transition-colors text-sm ${
          isHighlighted ? 'bg-green-50' : 'hover:bg-green-50/50'
        }`}
      >
        <span className={`flex-shrink-0 font-bold px-2.5 py-1 rounded-lg text-xs ${
          isHighlighted ? 'text-white bg-green-600 animate-pulse' : 'text-green-600 bg-green-100'
        }`}>
          {citation.id}
        </span>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            {faviconUrl && (
              <img src={faviconUrl} alt="" className="w-4 h-4 rounded-sm flex-shrink-0" onError={(e) => { e.target.style.display = 'none'; }} />
            )}
            <span className="font-semibold text-gray-800 truncate">{citation.title || domain}</span>
          </div>
          <div className="flex items-center gap-1.5 mt-1">
            <Globe size={12} className="text-gray-400 flex-shrink-0" />
            <span className="text-green-600 text-xs font-medium truncate">{domain}</span>
          </div>
          {citation.snippet && (
            <p className="text-xs text-gray-500 mt-1 line-clamp-2">{citation.snippet}</p>
          )}
        </div>
        <div className="flex items-center gap-2 flex-shrink-0">
          <a
            href={citation.url}
            target="_blank"
            rel="noopener noreferrer"
            onClick={(e) => e.stopPropagation()}
            className="px-2 py-1 text-xs bg-green-100 text-green-700 hover:bg-green-200 rounded-lg transition-colors flex items-center gap-1"
            title="Mở trang web gốc"
          >
            <ExternalLink size={12} />
            Mở
          </a>
          <ChevronDown
            size={16}
            className={`text-gray-400 transition-transform duration-200 ${expanded ? 'rotate-180' : ''}`}
          />
        </div>
      </button>

      {expanded && citation.snippet && (
        <div className="px-4 py-3 bg-gradient-to-b from-gray-50 to-white border-t border-gray-100">
          <div className="text-sm text-gray-700 leading-relaxed">
            {citation.snippet}
          </div>
          <a
            href={citation.url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 mt-2 text-xs text-green-600 hover:text-green-800 font-medium"
          >
            <ExternalLink size={12} />
            Xem trang web gốc →
          </a>
        </div>
      )}
    </div>
  );
}

// Thinking/Reasoning Section Component - Shows at top like GPT/Grok
function ThinkingSection({ thinking, isStreaming, defaultExpanded = true }) {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const contentRef = useRef(null);
  
  // Auto-scroll to bottom when thinking content updates
  useEffect(() => {
    if (isStreaming && expanded && contentRef.current) {
      contentRef.current.scrollTop = contentRef.current.scrollHeight;
    }
  }, [thinking, isStreaming, expanded]);
  
  if (!thinking) return null;
  
  return (
    <div className={`mb-4 border rounded-xl overflow-hidden transition-all duration-300 ${
      isStreaming 
        ? 'border-purple-300 ring-1 ring-purple-200 shadow-md' 
        : 'border-purple-200 shadow-sm'
    }`}>
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center justify-between px-4 py-3 bg-gradient-to-r from-purple-50 to-pink-50 hover:from-purple-100 hover:to-pink-100 transition-colors text-sm"
      >
        <div className="flex items-center gap-2 text-purple-700">
          <Brain size={18} className={`text-purple-500 ${isStreaming ? 'animate-pulse' : ''}`} />
          <span className="font-semibold">Quá trình suy luận</span>
          {thinking && (
            <span className="text-xs text-purple-400 ml-2">
              ({thinking.length > 1000 ? `${Math.round(thinking.length/1000)}k` : thinking.length} ký tự)
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          {isStreaming && (
            <span className="text-xs text-purple-500 animate-pulse">Đang suy luận...</span>
          )}
          {expanded ? (
            <ChevronUp size={18} className="text-purple-400" />
          ) : (
            <ChevronDown size={18} className="text-purple-400" />
          )}
        </div>
      </button>
      
      {expanded && (
        <div className="border-l-4 border-purple-300 bg-white">
          <div 
            ref={contentRef}
            className="p-4 max-h-96 overflow-y-auto scroll-smooth"
          >
            <div className="text-sm text-gray-600 leading-relaxed whitespace-pre-wrap font-mono">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{thinking}</ReactMarkdown>
              {isStreaming && <span className="animate-pulse text-purple-500">▌</span>}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function MessageBubble({ message, onViewPdf, pdfPrefetchStatus, displaySettings }) {
  const [showCitations, setShowCitations] = useState(true);
  const [showSteps, setShowSteps] = useState(false);
  const [highlightedCitation, setHighlightedCitation] = useState(null);
  const citationRefs = useRef({});

  const isUser = message.role === 'user';
  
  // Handle citation click - scroll to citation and highlight it
  const handleCitationClick = useCallback((citationId) => {
    // Ensure citations section is visible
    setShowCitations(true);
    
    // Set highlighted citation
    setHighlightedCitation(citationId);
    
    // Scroll to citation after a brief delay to ensure section is expanded
    setTimeout(() => {
      const element = document.getElementById(`citation-${citationId}`);
      if (element) {
        element.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
      
      // Clear highlight after 3 seconds
      setTimeout(() => setHighlightedCitation(null), 3000);
    }, 100);
  }, []);
  
  // Transform text to make citation refs clickable
  const transformCitationRefs = useCallback((text) => {
    if (!text) return text;
    const hasCitations = message.citations && message.citations.length > 0;
    const hasWebCitations = message.web_citations && message.web_citations.length > 0;
    if (!hasCitations && !hasWebCitations) return text;
    
    // Split by citation pattern [1], [2], [W1], [W2], etc.
    const parts = text.split(/(\[W?\d+\])/g);
    
    return parts.map((part, index) => {
      // Match web citations [W1], [W2]
      const webMatch = part.match(/^\[(W(\d+))\]$/);
      if (webMatch && hasWebCitations) {
        const fullId = webMatch[1]; // "W1"
        const webCitation = message.web_citations.find(c => c.id === `[${fullId}]`);
        if (webCitation) {
          return (
            <button
              key={index}
              onClick={(e) => {
                e.preventDefault();
                handleCitationClick(fullId);
              }}
              className="inline-flex items-center text-green-600 hover:text-green-800 font-semibold cursor-pointer hover:bg-green-100 px-0.5 rounded transition-colors"
              title={webCitation.title || webCitation.url || ''}
            >
              [{fullId}]
            </button>
          );
        }
      }
      // Match graph citations [1], [2]
      const match = part.match(/^\[(\d+)\]$/);
      if (match && hasCitations) {
        const citationNum = match[1];
        const citation = message.citations.find(c => c.id === `[${citationNum}]`);
        if (citation) {
          return (
            <button
              key={index}
              onClick={(e) => {
                e.preventDefault();
                handleCitationClick(citationNum);
              }}
              className="inline-flex items-center text-blue-600 hover:text-blue-800 font-semibold cursor-pointer hover:bg-blue-100 px-0.5 rounded transition-colors"
              title={`${citation.article_number} - ${citation.law_name}`}
            >
              [{citationNum}]
            </button>
          );
        }
      }
      return part;
    });
  }, [message.citations, message.web_citations, handleCitationClick]);
  
  // Recursively process children to make citations clickable
  const processChildren = useCallback((children) => {
    if (typeof children === 'string') {
      return transformCitationRefs(children);
    }
    if (Array.isArray(children)) {
      return children.map((child, i) => {
        if (typeof child === 'string') {
          return <React.Fragment key={i}>{transformCitationRefs(child)}</React.Fragment>;
        }
        if (React.isValidElement(child) && child.props?.children) {
          return React.cloneElement(child, { key: i }, processChildren(child.props.children));
        }
        return child;
      });
    }
    if (React.isValidElement(children) && children.props?.children) {
      return React.cloneElement(children, {}, processChildren(children.props.children));
    }
    return children;
  }, [transformCitationRefs]);

  return (
    <div className={`flex gap-3 mb-6 ${isUser ? 'flex-row-reverse' : ''}`}>
      {/* Avatar */}
      <div className={`flex-shrink-0 w-8 h-8 rounded-full flex items-center justify-center ${
        isUser ? 'bg-blue-600' : 'bg-gray-200'
      }`}>
        {isUser ? (
          <User size={18} className="text-white" />
        ) : (
          <Bot size={18} className="text-gray-600" />
        )}
      </div>

      {/* Message Content */}
      <div className={`flex-1 ${isUser ? 'text-right' : ''}`}>
        {/* THINKING SECTION - Shows at TOP for assistant messages (like GPT/Grok) */}
        {!isUser && message.thinking && displaySettings?.show_thinking !== false && (
          <ThinkingSection 
            thinking={message.thinking} 
            isStreaming={false}
            defaultExpanded={false}  // Collapsed by default after completion
          />
        )}

        {/* Answer Bubble */}
        <div
          className={`inline-block max-w-full text-left px-4 py-3 rounded-2xl ${
            isUser
              ? 'bg-gradient-to-br from-blue-600 to-blue-700 text-white shadow-sm'
              : 'bg-white text-gray-800 border border-gray-200 shadow-sm'
          }`}
        >
          <div className="message-content">
            {isUser ? (
              <p className="leading-relaxed">{message.content}</p>
            ) : (
              <ReactMarkdown 
                remarkPlugins={[remarkGfm]}
                components={{
                  // Use processChildren to make citation refs [1], [2] clickable
                  p: ({children}) => <p className="mb-3 last:mb-0">{processChildren(children)}</p>,
                  strong: ({children}) => <strong className="font-semibold text-gray-900">{processChildren(children)}</strong>,
                  em: ({children}) => <em className="italic text-gray-700">{processChildren(children)}</em>,
                  ul: ({children}) => <ul className="list-disc ml-5 mb-3 space-y-1">{children}</ul>,
                  ol: ({children}) => <ol className="list-decimal ml-5 mb-3 space-y-1">{children}</ol>,
                  li: ({children}) => <li className="text-gray-700">{processChildren(children)}</li>,
                  blockquote: ({children}) => (
                    <blockquote className="border-l-3 border-blue-400 bg-blue-50 px-4 py-2 my-3 rounded-r-lg italic text-gray-600">
                      {processChildren(children)}
                    </blockquote>
                  ),
                  code: ({inline, children}) => 
                    inline ? (
                      <code className="bg-gray-100 px-1.5 py-0.5 rounded text-sm font-mono text-blue-700">{children}</code>
                    ) : (
                      <pre className="bg-gray-900 text-gray-100 p-3 rounded-lg overflow-x-auto my-3">
                        <code className="text-sm font-mono">{children}</code>
                      </pre>
                    ),
                  hr: () => <hr className="my-4 border-gray-200" />,
                }}
              >
                {message.content}
              </ReactMarkdown>
            )}
          </div>
        </div>

        {/* Assistant message extras - Citations and Steps */}
        {!isUser && (
          <div className="mt-4 space-y-3">
            {/* Citations - Căn cứ pháp lý (graph articles) */}
            {message.citations && message.citations.length > 0 && (
              <div className="border border-gray-200 rounded-xl overflow-hidden bg-white shadow-sm">
                <button
                  onClick={() => setShowCitations(!showCitations)}
                  className="w-full flex items-center justify-between px-4 py-3 transition-colors text-sm bg-gradient-to-r from-blue-50 to-indigo-50 hover:from-blue-100 hover:to-indigo-100"
                >
                  <div className="flex items-center gap-2 text-blue-700">
                    <BookOpen size={18} className="text-blue-500" />
                    <span className="font-semibold">{`Căn cứ pháp lý (${message.citations.length})`}</span>
                  </div>
                  <ChevronDown size={18} className={`text-blue-400 transition-transform duration-200 ${showCitations ? 'rotate-180' : ''}`} />
                </button>
                {showCitations && (
                  <div className="p-4 space-y-3 bg-gray-50/50">
                    {message.citations.map((citation, idx) => {
                      const citationNum = citation.id.replace(/[\[\]]/g, '');
                      return (
                        <CitationItem 
                          key={idx} 
                          citation={citation} 
                          isHighlighted={highlightedCitation === citationNum}
                          citationRef={el => citationRefs.current[citationNum] = el}
                          onViewPdf={onViewPdf}
                          pdfPrefetchStatus={pdfPrefetchStatus}
                        />
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {/* Web Citations - Nguồn web bổ trợ */}
            {message.web_citations && message.web_citations.length > 0 && (
              <div className="border border-gray-200 rounded-xl overflow-hidden bg-white shadow-sm">
                <button
                  onClick={() => setShowCitations(!showCitations)}
                  className="w-full flex items-center justify-between px-4 py-3 transition-colors text-sm bg-gradient-to-r from-green-50 to-emerald-50 hover:from-green-100 hover:to-emerald-100"
                >
                  <div className="flex items-center gap-2 text-green-700">
                    <Globe size={18} className="text-green-500" />
                    <span className="font-semibold">{`Nguồn web bổ trợ (${message.web_citations.length})`}</span>
                  </div>
                  <ChevronDown size={18} className={`text-green-400 transition-transform duration-200 ${showCitations ? 'rotate-180' : ''}`} />
                </button>
                {showCitations && (
                  <div className="p-4 space-y-3 bg-gray-50/50">
                    {message.web_citations.map((citation, idx) => {
                      const citationNum = citation.id.replace(/[\[\]W]/g, '');
                      return (
                        <WebCitationItem
                          key={idx}
                          citation={citation}
                          isHighlighted={highlightedCitation === `W${citationNum}`}
                          citationRef={el => citationRefs.current[`W${citationNum}`] = el}
                        />
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {/* Reasoning Steps - Use ReasoningSteps component for detailed view */}
            {message.reasoning_steps && message.reasoning_steps.length > 0 && displaySettings?.show_reasoning_steps !== false && (
              <div className="border border-gray-200 rounded-xl overflow-hidden bg-white shadow-sm">
                <button
                  onClick={() => setShowSteps(!showSteps)}
                  className="w-full flex items-center justify-between px-4 py-3 bg-gradient-to-r from-gray-50 to-slate-50 hover:from-gray-100 hover:to-slate-100 transition-colors text-sm"
                >
                  <div className="flex items-center gap-2 text-gray-700">
                    <FileText size={18} className="text-gray-500" />
                    <span className="font-semibold">Chi tiết xử lý ({message.reasoning_steps.length} bước)</span>
                  </div>
                  <ChevronDown size={18} className={`text-gray-400 transition-transform duration-200 ${showSteps ? 'rotate-180' : ''}`} />
                </button>
                {showSteps && (
                  <div className="p-4 bg-gray-50/50">
                    <ReasoningSteps steps={message.reasoning_steps} onViewPdf={onViewPdf} />
                  </div>
                )}
              </div>
            )}

            {/* Metadata */}
            {message.metadata && message.metadata.total_time && (
              <div className="flex items-center gap-2 text-xs text-gray-400 mt-2">
                <span>⏱️</span>
                <span>Tổng thời gian xử lý: {message.metadata.total_time.toFixed(1)}s</span>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export default MessageBubble;
