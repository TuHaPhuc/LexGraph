import React from 'react';
import { useNavigate } from 'react-router-dom';
import { MessageSquarePlus, Trash2, MessageCircle, ChevronLeft, Menu, Settings, LogOut, User, Shield, Scale } from 'lucide-react';

function Sidebar({ 
  conversations, 
  activeConversation, 
  onNewChat, 
  onSelectConversation, 
  onDeleteConversation,
  onClearAll,
  isOpen,
  onToggle,
  user,
  onLogout
}) {
  const navigate = useNavigate();
  const formatDate = (dateStr) => {
    const date = new Date(dateStr);
    const now = new Date();
    const diff = now - date;
    const days = Math.floor(diff / (1000 * 60 * 60 * 24));
    
    if (days === 0) return 'Hôm nay';
    if (days === 1) return 'Hôm qua';
    if (days < 7) return `${days} ngày trước`;
    return date.toLocaleDateString('vi-VN');
  };

  if (!isOpen) {
    return (
      <div className="w-0 md:w-16 bg-slate-900 border-r border-slate-700 flex flex-col items-center py-4 transition-all duration-300">
        <button
          onClick={onToggle}
          className="p-2 hover:bg-slate-800 rounded-lg transition-colors text-slate-400"
          title="Mở sidebar"
        >
          <Menu size={20} />
        </button>
      </div>
    );
  }

  return (
    <div className="w-[270px] bg-slate-900 flex flex-col h-full transition-all duration-300">
      {/* Header with Branding */}
      <div className="p-4 border-b border-slate-700/50">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 bg-gradient-to-br from-blue-500 to-indigo-600 rounded-lg flex items-center justify-center shadow-lg shadow-blue-500/20">
              <Scale size={16} className="text-white" />
            </div>
            <div>
              <h1 className="font-bold text-white text-sm tracking-tight">Legal Graph</h1>
              <p className="text-[10px] text-slate-400 tracking-wider uppercase">AI Platform</p>
            </div>
          </div>
          <button
            onClick={onToggle}
            className="p-1.5 hover:bg-slate-800 rounded-lg transition-colors text-slate-500 hover:text-slate-300"
            title="Thu gọn sidebar"
          >
            <ChevronLeft size={16} />
          </button>
        </div>
        <button
          onClick={onNewChat}
          className="w-full flex items-center justify-center gap-2 px-4 py-2.5 bg-gradient-to-r from-blue-600 to-indigo-600 text-white rounded-xl hover:from-blue-500 hover:to-indigo-500 transition-all shadow-sm hover:shadow-md hover:shadow-blue-500/20 font-medium text-sm"
        >
          <MessageSquarePlus size={16} />
          <span>Cuộc trò chuyện mới</span>
        </button>
      </div>

      {/* Conversations List */}
      <div className="flex-1 overflow-y-auto p-2">
        {conversations.length === 0 ? (
          <div className="text-center text-slate-500 text-sm py-8 px-4">
            <MessageCircle size={32} className="mx-auto mb-3 text-slate-600" />
            <p className="text-slate-400">Chưa có cuộc trò chuyện</p>
            <p className="text-xs text-slate-600 mt-1">Bắt đầu đặt câu hỏi pháp luật</p>
          </div>
        ) : (
          <div className="space-y-0.5">
            {conversations.map((conv) => (
              <div
                key={conv.id}
                className={`group flex items-center gap-2 p-2.5 rounded-xl cursor-pointer transition-all ${
                  activeConversation?.id === conv.id
                    ? 'bg-blue-600/20 text-blue-200 ring-1 ring-blue-500/30'
                    : 'text-slate-300 hover:bg-slate-800/80'
                }`}
                onClick={() => onSelectConversation(conv)}
              >
                <MessageCircle size={14} className="flex-shrink-0 text-slate-500" />
                <div className="flex-1 min-w-0">
                  <div className="text-sm font-medium truncate">{conv.title}</div>
                  <div className="text-[10px] text-slate-500">{formatDate(conv.updated_at)}</div>
                </div>
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    onDeleteConversation(conv.id);
                  }}
                  className="opacity-0 group-hover:opacity-100 p-1 hover:bg-red-500/20 rounded-lg transition-all"
                  title="Xóa"
                >
                  <Trash2 size={13} className="text-red-400" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Footer */}
      <div className="border-t border-slate-700/50">
        <div className="px-3 pt-3 pb-2 flex items-center gap-1">
          {user?.role === 'admin' && (
            <button
              onClick={() => navigate('/admin')}
              className="flex-1 flex items-center justify-center gap-1.5 px-2 py-1.5 text-xs font-medium text-slate-400 hover:text-blue-300 hover:bg-slate-800 rounded-lg transition-all"
              title="Admin Panel"
            >
              <Settings size={13} />
              <span>Cài đặt</span>
            </button>
          )}
          <button
            onClick={onClearAll}
            disabled={conversations.length === 0}
            className="flex-1 flex items-center justify-center gap-1.5 px-2 py-1.5 text-xs font-medium text-slate-400 hover:text-red-400 hover:bg-slate-800 rounded-lg transition-all disabled:opacity-30 disabled:cursor-not-allowed"
            title="Xóa tất cả"
          >
            <Trash2 size={13} />
            <span>Xóa tất cả</span>
          </button>
        </div>

        {user && (
          <div className="px-3 pb-3">
            <div className="flex items-center gap-2.5 p-2 rounded-xl hover:bg-slate-800/80 transition-colors group cursor-default">
              <div className={`flex-shrink-0 w-8 h-8 rounded-lg flex items-center justify-center text-xs font-bold text-white ${
                user.role === 'admin' 
                  ? 'bg-gradient-to-br from-amber-400 to-orange-500' 
                  : 'bg-gradient-to-br from-blue-400 to-indigo-500'
              }`}>
                {user.username.charAt(0).toUpperCase()}
              </div>
              
              <div className="flex-1 min-w-0">
                <div className="text-sm font-medium text-slate-200 truncate leading-tight">
                  {user.username}
                </div>
                <div className="flex items-center gap-1 mt-0.5">
                  {user.role === 'admin' ? (
                    <span className="inline-flex items-center gap-0.5 text-[10px] font-semibold uppercase tracking-wider text-amber-400 bg-amber-500/10 px-1.5 py-0.5 rounded">
                      <Shield size={9} />
                      Admin
                    </span>
                  ) : (
                    <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                      User
                    </span>
                  )}
                </div>
              </div>

              <button
                onClick={onLogout}
                className="flex-shrink-0 p-1.5 rounded-lg text-slate-500 opacity-0 group-hover:opacity-100 hover:text-red-400 hover:bg-red-500/10 transition-all"
                title="Đăng xuất"
              >
                <LogOut size={14} />
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default Sidebar;
