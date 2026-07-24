// API helper functions

const API_BASE = '/api';

// ==================== Auth Helpers ====================

function getAuthHeader() {
  const token = localStorage.getItem('token');
  return token ? { 'Authorization': `Bearer ${token}` } : {};
}

function authFetch(url, options = {}) {
  const headers = {
    ...getAuthHeader(),
    ...(options.headers || {}),
  };
  return fetch(url, { ...options, headers }).then(res => {
    if (res.status === 401) {
      // Token expired or invalid — redirect to login
      localStorage.removeItem('token');
      localStorage.removeItem('user');
      window.location.href = '/login';
      throw new Error('Session expired');
    }
    return res;
  });
}

// ==================== Auth API ====================

export async function login(username, password) {
  const res = await fetch(`${API_BASE}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password })
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.detail || 'Đăng nhập thất bại');
  }
  return res.json();
}

export async function register(username, password) {
  const res = await fetch(`${API_BASE}/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password })
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.detail || 'Đăng ký thất bại');
  }
  return res.json();
}

export async function getMe() {
  const res = await authFetch(`${API_BASE}/auth/me`);
  if (!res.ok) throw new Error('Not authenticated');
  return res.json();
}

// ==================== Admin API ====================

export async function getAdminSettings() {
  const res = await authFetch(`${API_BASE}/admin/settings`);
  if (!res.ok) throw new Error('Failed to fetch admin settings');
  return res.json();
}

export async function updateAdminSettings(settings) {
  const res = await authFetch(`${API_BASE}/admin/settings`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ settings })
  });
  if (!res.ok) throw new Error('Failed to update settings');
  return res.json();
}

export async function getDisplaySettings() {
  const res = await fetch(`${API_BASE}/admin/settings/display`);
  if (!res.ok) throw new Error('Failed to fetch display settings');
  return res.json();
}

export async function getAdminPrompts() {
  const res = await authFetch(`${API_BASE}/admin/prompts`);
  if (!res.ok) throw new Error('Failed to fetch prompts');
  return res.json();
}

// ==================== Conversations ====================

export async function getConversations() {
  const res = await authFetch(`${API_BASE}/conversations`);
  if (!res.ok) throw new Error('Failed to fetch conversations');
  return res.json();
}

export async function createConversation(title = 'New Chat', strategy = 'hybrid') {
  const res = await authFetch(`${API_BASE}/conversations`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title, strategy })
  });
  if (!res.ok) throw new Error('Failed to create conversation');
  return res.json();
}

export async function updateConversation(id, data) {
  const res = await authFetch(`${API_BASE}/conversations/${id}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data)
  });
  if (!res.ok) throw new Error('Failed to update conversation');
  return res.json();
}

export async function deleteConversation(id) {
  const res = await authFetch(`${API_BASE}/conversations/${id}`, {
    method: 'DELETE'
  });
  if (!res.ok) throw new Error('Failed to delete conversation');
  return res.json();
}

export async function clearAllConversations() {
  const res = await authFetch(`${API_BASE}/conversations`, {
    method: 'DELETE'
  });
  if (!res.ok) throw new Error('Failed to clear conversations');
  return res.json();
}

// ==================== Messages ====================

export async function getMessages(conversationId) {
  const res = await authFetch(`${API_BASE}/conversations/${conversationId}/messages`);
  if (!res.ok) throw new Error('Failed to fetch messages');
  return res.json();
}

// ==================== Query ====================

export function queryStream(question, conversationId, strategy, onEvent, abortController = null) {
  const controller = abortController || new AbortController();
  
  const promise = new Promise((resolve, reject) => {
    authFetch(`${API_BASE}/query/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, conversation_id: conversationId, strategy }),
      signal: controller.signal
    })
    .then(response => {
      if (!response.ok) {
        throw new Error('Query failed');
      }
      
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      
      function read() {
        reader.read().then(({ done, value }) => {
          if (done) {
            resolve();
            return;
          }
          
          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split('\n\n');
          buffer = lines.pop() || '';
          
          for (const line of lines) {
            if (line.startsWith('data: ')) {
              try {
                const data = JSON.parse(line.slice(6));
                onEvent(data);
                
                if (data.type === 'done') {
                  resolve();
                  return;
                }
                if (data.type === 'error') {
                  reject(new Error(data.data));
                  return;
                }
              } catch (e) {
                console.error('Failed to parse SSE:', e);
              }
            }
          }
          
          read();
        }).catch(err => {
          // Ignore abort errors
          if (err.name === 'AbortError') {
            resolve();
          } else {
            reject(err);
          }
        });
      }
      
      read();
    })
    .catch(err => {
      // Ignore abort errors
      if (err.name === 'AbortError') {
        resolve();
      } else {
        reject(err);
      }
    });
  });
  
  // Return both promise and controller
  return { promise, controller };
}

export async function querySync(question, conversationId, strategy) {
  const res = await authFetch(`${API_BASE}/query`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, conversation_id: conversationId, strategy })
  });
  if (!res.ok) throw new Error('Query failed');
  return res.json();
}

// ==================== Document Management (Admin) ====================

export async function getDocuments(params = {}) {
  const qs = new URLSearchParams();
  if (params.issuer) qs.set('issuer', params.issuer);
  if (params.law_type) qs.set('law_type', params.law_type);
  if (params.status) qs.set('status', params.status);
  if (params.search) qs.set('search', params.search);
  if (params.sort_by) qs.set('sort_by', params.sort_by);
  if (params.page) qs.set('page', params.page);
  if (params.limit) qs.set('limit', params.limit);
  const url = `${API_BASE}/admin/documents${qs.toString() ? '?' + qs.toString() : ''}`;
  const res = await authFetch(url);
  if (!res.ok) throw new Error('Failed to fetch documents');
  return res.json();
}

export async function getDocumentStats() {
  const res = await authFetch(`${API_BASE}/admin/documents/stats`);
  if (!res.ok) throw new Error('Failed to fetch document stats');
  return res.json();
}

export async function getDocumentFilters() {
  const res = await authFetch(`${API_BASE}/admin/documents/filters`);
  if (!res.ok) throw new Error('Failed to fetch document filters');
  return res.json();
}

export async function getDocumentDetail(docId) {
  const res = await authFetch(`${API_BASE}/admin/documents/${docId}`);
  if (!res.ok) throw new Error('Failed to fetch document detail');
  return res.json();
}

export async function updateDocumentMetadata(docId, metadata) {
  const res = await authFetch(`${API_BASE}/admin/documents/${docId}/metadata`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(metadata)
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.detail || 'Failed to update metadata');
  }
  return res.json();
}

export async function deleteDocument(docId) {
  const res = await authFetch(`${API_BASE}/admin/documents/${docId}`, {
    method: 'DELETE'
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.detail || 'Failed to delete document');
  }
  return res.json();
}

export async function uploadDocument(file, force = false) {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('force', force.toString());
  const res = await authFetch(`${API_BASE}/admin/documents/upload`, {
    method: 'POST',
    body: formData,
    // Don't set Content-Type — let browser set multipart boundary
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.detail || 'Upload failed');
  }
  return res.json();
}

export async function checkDuplicate(file) {
  const formData = new FormData();
  formData.append('file', file);
  const res = await authFetch(`${API_BASE}/admin/documents/check-duplicate`, {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) throw new Error('Duplicate check failed');
  return res.json();
}
