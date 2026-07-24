import React, { useState, useEffect, useRef } from 'react';
import { Routes, Route, Navigate, useNavigate } from 'react-router-dom';
import Sidebar from './components/Sidebar';
import ChatArea from './components/ChatArea';
import PdfViewerPanel from './components/PdfViewerPanel';
import AdminPage from './pages/AdminPage';
import { getConversations, getMessages, createConversation, deleteConversation, clearAllConversations, queryStream, getDisplaySettings } from './api';

// Demo mode: authentication disabled — the whole app runs as this fixed user.
const DEMO_USER = { id: 'demo-user', username: 'Demo', role: 'admin' };

function ProtectedRoute({ children, user }) {
  if (!user) return <Navigate to="/login" replace />;
  return children;
}

function AdminRoute({ children, user }) {
  if (!user) return <Navigate to="/login" replace />;
  if (user.role !== 'admin') return <Navigate to="/" replace />;
  return children;
}

function ChatApp({ user, onLogout }) {
  // State
  const [conversations, setConversations] = useState([]);
  const [activeConversation, setActiveConversation] = useState(null);
  const [messages, setMessages] = useState([]);
  const [strategy, setStrategy] = useState('hybrid');
  const [isLoading, setIsLoading] = useState(false);
  const [reasoningSteps, setReasoningSteps] = useState([]);
  const [currentThinking, setCurrentThinking] = useState('');
  const [sidebarOpen, setSidebarOpen] = useState(true);
  
  // Display settings from admin
  const [displaySettings, setDisplaySettings] = useState({
    show_thinking: true,
    show_reasoning_steps: true,
  });
  
  // PDF Viewer state
  const [pdfViewerOpen, setPdfViewerOpen] = useState(false);
  const [pdfViewerCitation, setPdfViewerCitation] = useState(null);
  
  // PDF Prefetch status state
  // Structure: { "điều_169_bộ_luật_lao_động": "pending|completed|error" }
  const [pdfPrefetchStatus, setPdfPrefetchStatus] = useState({});

  // Ref to track which conversation has a running query
  const queryingConversationRef = useRef(null);
  // Ref to track current active conversation (for use in callbacks - avoids stale closure)
  const activeConversationIdRef = useRef(null);
  // Ref to store abort controller
  const abortControllerRef = useRef(null);

  // Load conversations and display settings on mount
  useEffect(() => {
    loadConversations();
    loadDisplaySettings();
  }, []);

  async function loadDisplaySettings() {
    try {
      const ds = await getDisplaySettings();
      setDisplaySettings({
        show_thinking: ds.show_thinking !== false,
        show_reasoning_steps: ds.show_reasoning_steps !== false,
        web_search_enabled: ds.web_search_enabled === true,
      });
    } catch (err) {
      console.error('Failed to load display settings:', err);
    }
  }

  // Load messages when active conversation changes
  useEffect(() => {
    // Keep ref in sync with activeConversation
    activeConversationIdRef.current = activeConversation?.id || null;
    
    if (activeConversation) {
      loadMessages(activeConversation.id);
    } else {
      setMessages([]);
    }
  }, [activeConversation?.id]);

  // API calls
  async function loadConversations() {
    try {
      const convs = await getConversations();
      setConversations(convs);
    } catch (error) {
      console.error('Failed to load conversations:', error);
    }
  }

  async function loadMessages(conversationId) {
    try {
      const msgs = await getMessages(conversationId);
      setMessages(msgs);
      // Query cache status for citations in loaded messages
      queryCacheStatus(msgs);
    } catch (error) {
      console.error('Failed to load messages:', error);
    }
  }

  // Query cache status for all citations in messages
  async function queryCacheStatus(msgs) {
    // Collect all citations from messages
    const allCitations = [];
    for (const msg of msgs) {
      if (msg.citations && msg.citations.length > 0) {
        for (const citation of msg.citations) {
          allCitations.push({
            article_number: citation.article_number,
            law_name: citation.law_name
          });
        }
      }
    }
    
    if (allCitations.length === 0) return;
    
    try {
      const response = await fetch('/api/pdf/cache-status', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ citations: allCitations })
      });
      const data = await response.json();
      
      if (data.status === 'success' && data.cache_status) {
        setPdfPrefetchStatus(prev => ({
          ...prev,
          ...data.cache_status
        }));
        console.log('Loaded cache status:', data.cache_status);
      }
    } catch (error) {
      console.error('Failed to query cache status:', error);
    }
  }

  // Query cache status for specific citations (used after result received)
  async function queryCacheStatusForCitations(citations, retryCount = 0) {
    if (!citations || citations.length === 0) return;
    
    const citationsToQuery = citations.map(c => ({
      article_number: c.article_number,
      law_name: c.law_name
    }));
    
    try {
      const response = await fetch('/api/pdf/cache-status', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ citations: citationsToQuery })
      });
      const data = await response.json();
      
      if (data.status === 'success' && data.cache_status) {
        setPdfPrefetchStatus(prev => ({
          ...prev,
          ...data.cache_status
        }));
        console.log('Updated cache status for citations:', data.cache_status);
        
        // Check if all citations are completed
        const completedCount = Object.values(data.cache_status).filter(s => s === 'completed').length;
        const totalCount = citationsToQuery.length;
        
        // If not all completed and retries left, retry
        if (completedCount < totalCount && retryCount < 3) {
          const delay = (retryCount + 1) * 3000; // 3s, 6s, 9s
          console.log(`${completedCount}/${totalCount} cached, retrying in ${delay/1000}s...`);
          setTimeout(() => {
            queryCacheStatusForCitations(citations, retryCount + 1);
          }, delay);
        }
      }
    } catch (error) {
      console.error('Failed to query cache status:', error);
    }
  }

  // Handlers
  async function handleNewChat() {
    // Don't abort running query - it continues in background
    // Just switch view to new chat
    setActiveConversation(null);
    setMessages([]);
    // Don't reset reasoning/loading - they belong to the running query
    // UI will not show them because we're viewing a different conversation
    setPdfViewerOpen(false);
    setPdfViewerCitation(null);
  }

  // PDF Viewer handler
  function handleViewPdf(citation) {
    // Build citation text from citation object or string
    let citationText = citation;
    if (typeof citation === 'object') {
      citationText = `${citation.article_number} ${citation.law_name || ''}`.trim();
    }
    setPdfViewerCitation(citationText);
    setPdfViewerOpen(true);
  }

  function handleClosePdfViewer() {
    setPdfViewerOpen(false);
  }

  async function handleSelectConversation(conv) {
    // Don't abort running query - it continues in background
    // Just switch view to selected conversation
    setActiveConversation(conv);
    setStrategy(conv.strategy || 'hybrid');
    // Don't reset reasoning/loading - they belong to the running query
    // UI will show them only if this conversation is the one with running query
  }

  async function handleDeleteConversation(convId) {
    try {
      await deleteConversation(convId);
      setConversations(convs => convs.filter(c => c.id !== convId));
      if (activeConversation?.id === convId) {
        // If deleting the conversation with running query, abort it
        if (queryingConversationRef.current === convId && abortControllerRef.current) {
          abortControllerRef.current.abort();
          abortControllerRef.current = null;
          queryingConversationRef.current = null;
          setIsLoading(false);
          setReasoningSteps([]);
          setCurrentThinking('');
        }
        
        setActiveConversation(null);
        setMessages([]);
      }
    } catch (error) {
      console.error('Failed to delete conversation:', error);
    }
  }

  async function handleClearAll() {
    if (window.confirm('Bạn có chắc muốn xóa tất cả cuộc trò chuyện?')) {
      // Abort any running query since all conversations will be deleted
      if (abortControllerRef.current) {
        abortControllerRef.current.abort();
        abortControllerRef.current = null;
      }
      queryingConversationRef.current = null;
      
      try {
        await clearAllConversations();
        setConversations([]);
        setActiveConversation(null);
        setMessages([]);
        setReasoningSteps([]);
        setCurrentThinking('');
        setIsLoading(false);
      } catch (error) {
        console.error('Failed to clear conversations:', error);
      }
    }
  }

  async function handleSendMessage(question) {
    if (!question.trim() || isLoading) return;

    // Abort any previous request
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }

    setIsLoading(true);
    setReasoningSteps([]);
    setCurrentThinking('');
    // Don't clear prefetch status - keep cached status for previous citations
    // New query will add/update its own citations via SSE events

    // Track which conversation this query is for
    let queryConversationId = activeConversation?.id || null;
    queryingConversationRef.current = queryConversationId;

    // Add user message immediately
    const userMessage = {
      id: 'temp-user-' + Date.now(),
      role: 'user',
      content: question,
      created_at: new Date().toISOString()
    };
    setMessages(prev => [...prev, userMessage]);

    try {
      const { promise, controller } = queryStream(
        question,
        activeConversation?.id,
        strategy,
        (event) => {
          // Always process events to update state (for when user comes back to this conversation)
          // But for messages, only update UI if user is viewing the correct conversation

          switch (event.type) {
            case 'conversation':
              // New conversation created
              queryConversationId = event.data.id;
              queryingConversationRef.current = event.data.id;
              // Always update conversation list
              setConversations(prev => [event.data, ...prev]);
              // Only update activeConversation if user hasn't switched
              if (activeConversationIdRef.current === null) {
                setActiveConversation(event.data);
              }
              break;

            case 'user_message':
              // Update user message with real ID - only if viewing correct conversation
              if (activeConversationIdRef.current === queryConversationId) {
                setMessages(prev => prev.map(m => 
                  m.id.startsWith('temp-user-') ? event.data : m
                ));
              }
              break;

            case 'step':
              // Always update reasoning steps (state belongs to query, UI checks before displaying)
              setReasoningSteps(prev => {
                const existing = prev.find(s => s.step_name === event.data.step_name);
                if (existing) {
                  return prev.map(s => s.step_name === event.data.step_name ? event.data : s);
                }
                return [...prev, event.data];
              });
              break;

            case 'thinking':
              // Always update thinking
              setCurrentThinking(event.data);
              break;

            case 'thinking_chunk':
              // Always update thinking
              setCurrentThinking(prev => prev + event.data);
              break;

            case 'text_chunk':
              console.log('Response chunk:', event.data);
              break;

            case 'pdf_prefetch_status':
              // Update PDF prefetch status for citation buttons
              // Use cache_key from backend if available, otherwise generate
              const prefetchKey = event.data.cache_key || 
                `${event.data.article_number}_${event.data.law_name}`.toLowerCase()
                .replace(/\s+/g, '_').replace(/[/\-]+/g, '_');
              setPdfPrefetchStatus(prev => ({
                ...prev,
                [prefetchKey]: event.data.status
              }));
              console.log('PDF prefetch status:', prefetchKey, event.data.status);
              break;

            case 'result':
              // Only add message to UI if user is viewing the correct conversation
              if (activeConversationIdRef.current === queryConversationId) {
                const msg = { ...event.data.message };
                // Attach web_citations from result to message for dual rendering
                if (event.data.web_citations && event.data.web_citations.length > 0) {
                  msg.web_citations = event.data.web_citations;
                }
                setMessages(prev => [...prev, msg]);
              }
              // Always update conversation in list
              if (event.data.message.conversation_id) {
                setConversations(prev => prev.map(c => 
                  c.id === event.data.message.conversation_id 
                    ? { ...c, updated_at: new Date().toISOString() }
                    : c
                ));
              }
              // Query cache status for citations after a short delay
              // This handles race condition where prefetch completes after SSE stream closes
              if (event.data.message.citations && event.data.message.citations.length > 0) {
                setTimeout(() => {
                  queryCacheStatusForCitations(event.data.message.citations);
                }, 2000); // Wait 2s for prefetch to complete
              }
              break;

            case 'error':
              console.error('Query error:', event.data);
              // Only show alert if user is viewing the correct conversation
              if (activeConversationIdRef.current === queryConversationId) {
                alert('Có lỗi xảy ra: ' + event.data);
              }
              break;
          }
        }
      );
      
      // Store controller for potential abort
      abortControllerRef.current = controller;
      
      // Wait for stream to complete
      await promise;
    } catch (error) {
      // Ignore abort errors
      if (error.name !== 'AbortError') {
        console.error('Query failed:', error);
        // Only show alert if user is viewing the correct conversation
        if (activeConversationIdRef.current === queryConversationId) {
          alert('Có lỗi xảy ra khi xử lý câu hỏi');
        }
      }
    } finally {
      // Reset loading state only for this query
      if (queryingConversationRef.current === queryConversationId) {
        setIsLoading(false);
        queryingConversationRef.current = null;
      }
      abortControllerRef.current = null;
    }
  }

  // Compute whether to show loading UI - only if viewing the conversation with active query
  const isViewingQueryingConversation = 
    queryingConversationRef.current !== null && 
    (activeConversation?.id === queryingConversationRef.current || 
     (activeConversation === null && queryingConversationRef.current === null));
  
  const shouldShowLoading = isLoading && isViewingQueryingConversation;
  const displayReasoningSteps = (isViewingQueryingConversation && displaySettings.show_reasoning_steps) ? reasoningSteps : [];
  const displayCurrentThinking = (isViewingQueryingConversation && displaySettings.show_thinking) ? currentThinking : '';

  return (
    <div className="flex h-screen bg-white">
      {/* Sidebar */}
      <Sidebar
        conversations={conversations}
        activeConversation={activeConversation}
        onNewChat={handleNewChat}
        onSelectConversation={handleSelectConversation}
        onDeleteConversation={handleDeleteConversation}
        onClearAll={handleClearAll}
        isOpen={sidebarOpen}
        onToggle={() => setSidebarOpen(!sidebarOpen)}
        user={user}
        onLogout={onLogout}
      />

      {/* Main Chat Area */}
      <ChatArea
        messages={messages}
        isLoading={shouldShowLoading}
        reasoningSteps={displayReasoningSteps}
        currentThinking={displayCurrentThinking}
        strategy={strategy}
        onStrategyChange={setStrategy}
        onSendMessage={handleSendMessage}
        sidebarOpen={sidebarOpen}
        onToggleSidebar={() => setSidebarOpen(!sidebarOpen)}
        onViewPdf={handleViewPdf}
        pdfPrefetchStatus={pdfPrefetchStatus}
        displaySettings={displaySettings}
      />

      {/* PDF Viewer Panel - Right side */}
      <PdfViewerPanel
        isOpen={pdfViewerOpen}
        onClose={handleClosePdfViewer}
        citation={pdfViewerCitation}
      />
    </div>
  );
}


// ==================== Main App with Routing ====================

function App() {
  // Demo mode: authentication is disabled. The app always runs as a fixed demo
  // user, so there is no login screen. Logout is a no-op.
  const user = DEMO_USER;
  const handleLogout = () => {};

  return (
    <Routes>
      {/* Login is disabled in demo mode — any visit redirects into the app */}
      <Route path="/login" element={<Navigate to="/" replace />} />
      <Route
        path="/admin"
        element={
          <AdminRoute user={user}>
            <AdminPage />
          </AdminRoute>
        }
      />
      <Route
        path="/"
        element={
          <ProtectedRoute user={user}>
            <ChatApp user={user} onLogout={handleLogout} />
          </ProtectedRoute>
        }
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default App;
