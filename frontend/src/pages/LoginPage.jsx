import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { login, register } from '../api';
import { Scale, LogIn, UserPlus, AlertCircle, Eye, EyeOff, BookOpen, Shield, Cpu } from 'lucide-react';

export default function LoginPage({ onLogin }) {
  const navigate = useNavigate();
  const [isRegister, setIsRegister] = useState(false);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    if (!username.trim() || !password.trim()) {
      setError('Vui lòng nhập đầy đủ thông tin');
      return;
    }

    if (isRegister && password !== confirmPassword) {
      setError('Mật khẩu xác nhận không khớp');
      return;
    }

    setLoading(true);
    try {
      const data = isRegister
        ? await register(username.trim(), password)
        : await login(username.trim(), password);

      localStorage.setItem('token', data.token);
      localStorage.setItem('user', JSON.stringify(data.user));
      onLogin(data.user);
      navigate('/');
    } catch (err) {
      setError(err.message || 'Đăng nhập thất bại');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex">
      {/* Left: Hero Panel */}
      <div className="hidden lg:flex lg:flex-1 bg-gradient-to-br from-slate-900 via-blue-900 to-indigo-900 relative overflow-hidden">
        {/* Background Pattern */}
        <div className="absolute inset-0 opacity-10">
          <div className="absolute top-20 left-20 w-64 h-64 border border-white/20 rounded-full" />
          <div className="absolute top-40 right-20 w-96 h-96 border border-white/10 rounded-full" />
          <div className="absolute bottom-20 left-40 w-48 h-48 border border-white/15 rounded-full" />
        </div>

        <div className="relative z-10 flex flex-col justify-center px-16 max-w-2xl">
          {/* Logo */}
          <div className="flex items-center gap-3 mb-12">
            <div className="w-12 h-12 bg-white/10 backdrop-blur-sm rounded-xl flex items-center justify-center border border-white/20">
              <Scale size={24} className="text-blue-300" />
            </div>
            <div>
              <h1 className="text-xl font-bold text-white tracking-tight">Legal Graph</h1>
              <p className="text-xs text-blue-300/80 tracking-widest uppercase">AI Platform</p>
            </div>
          </div>

          {/* Main Text */}
          <h2 className="text-4xl font-bold text-white leading-tight mb-6">
            Hệ thống AI
            <br />
            <span className="text-transparent bg-clip-text bg-gradient-to-r from-blue-300 to-cyan-300">
              Pháp Luật Việt Nam
            </span>
          </h2>
          <p className="text-lg text-blue-200/80 mb-12 leading-relaxed">
            Nền tảng AI tiên tiến kết hợp Knowledge Graph, Retrieval-Augmented Generation (RAG) 
            và Agentic Reasoning để trả lời câu hỏi pháp luật với trích dẫn chính xác từng điều khoản.
          </p>

          {/* Feature Cards */}
          <div className="space-y-4">
            <div className="flex items-start gap-4 p-4 bg-white/5 backdrop-blur-sm rounded-xl border border-white/10">
              <div className="w-10 h-10 bg-blue-500/20 rounded-lg flex items-center justify-center flex-shrink-0">
                <BookOpen size={20} className="text-blue-300" />
              </div>
              <div>
                <h3 className="text-white font-semibold mb-1">GraphRAG Architecture</h3>
                <p className="text-sm text-blue-200/60">Neo4j Knowledge Graph + Vector Search kết hợp cho truy xuất chính xác</p>
              </div>
            </div>
            <div className="flex items-start gap-4 p-4 bg-white/5 backdrop-blur-sm rounded-xl border border-white/10">
              <div className="w-10 h-10 bg-emerald-500/20 rounded-lg flex items-center justify-center flex-shrink-0">
                <Cpu size={20} className="text-emerald-300" />
              </div>
              <div>
                <h3 className="text-white font-semibold mb-1">Agentic Reasoning</h3>
                <p className="text-sm text-blue-200/60">Quy trình suy luận nhiều bước với khả năng tự đánh giá và phản hồi</p>
              </div>
            </div>
            <div className="flex items-start gap-4 p-4 bg-white/5 backdrop-blur-sm rounded-xl border border-white/10">
              <div className="w-10 h-10 bg-amber-500/20 rounded-lg flex items-center justify-center flex-shrink-0">
                <Shield size={20} className="text-amber-300" />
              </div>
              <div>
                <h3 className="text-white font-semibold mb-1">Trích dẫn điều luật</h3>
                <p className="text-sm text-blue-200/60">Câu trả lời kèm trích dẫn chính xác đến từng điều khoản cụ thể</p>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Right: Login Form */}
      <div className="flex-1 lg:max-w-[480px] flex items-center justify-center p-8 bg-gray-50">
        <div className="w-full max-w-sm">
          {/* Mobile Logo */}
          <div className="text-center mb-8 lg:mb-10">
            <div className="lg:hidden inline-flex items-center justify-center w-14 h-14 bg-gradient-to-br from-blue-600 to-indigo-600 rounded-2xl mb-4 shadow-lg">
              <Scale size={28} className="text-white" />
            </div>
            <h1 className="text-2xl font-bold text-gray-900 lg:text-left">Đăng nhập</h1>
            <p className="text-gray-500 mt-1 lg:text-left">Legal Graph AI Platform</p>
          </div>

          {/* Card */}
          <div className="bg-white rounded-2xl shadow-sm border border-gray-200 p-7">
            {error && (
              <div className="flex items-center gap-2 p-3 mb-5 bg-red-50 border border-red-200 rounded-xl text-red-700 text-sm">
                <AlertCircle size={16} className="flex-shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1.5">
                  Tên đăng nhập
                </label>
                <input
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full px-4 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none transition-all bg-gray-50 focus:bg-white"
                  placeholder="Nhập tên đăng nhập"
                  autoComplete="username"
                  autoFocus
                />
              </div>

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1.5">
                  Mật khẩu
                </label>
                <div className="relative">
                  <input
                    type={showPassword ? 'text' : 'password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full px-4 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none transition-all pr-10 bg-gray-50 focus:bg-white"
                    placeholder="Nhập mật khẩu"
                    autoComplete={isRegister ? 'new-password' : 'current-password'}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600"
                  >
                    {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                  </button>
                </div>
              </div>

              {isRegister && (
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1.5">
                    Xác nhận mật khẩu
                  </label>
                  <input
                    type="password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    className="w-full px-4 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none transition-all bg-gray-50 focus:bg-white"
                    placeholder="Nhập lại mật khẩu"
                    autoComplete="new-password"
                  />
                </div>
              )}

              <button
                type="submit"
                disabled={loading}
                className="w-full flex items-center justify-center gap-2 px-4 py-3 bg-gradient-to-r from-blue-600 to-indigo-600 text-white rounded-xl hover:from-blue-700 hover:to-indigo-700 transition-all font-medium disabled:opacity-50 disabled:cursor-not-allowed shadow-sm hover:shadow-md"
              >
                {loading ? (
                  <div className="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                ) : isRegister ? (
                  <>
                    <UserPlus size={18} />
                    <span>Đăng ký</span>
                  </>
                ) : (
                  <>
                    <LogIn size={18} />
                    <span>Đăng nhập</span>
                  </>
                )}
              </button>
            </form>

            <div className="mt-6 text-center text-sm text-gray-500">
              {isRegister ? (
                <>
                  Đã có tài khoản?{' '}
                  <button
                    onClick={() => { setIsRegister(false); setError(''); }}
                    className="text-blue-600 hover:text-blue-700 font-medium"
                  >
                    Đăng nhập
                  </button>
                </>
              ) : (
                <>
                  Chưa có tài khoản?{' '}
                  <button
                    onClick={() => { setIsRegister(true); setError(''); }}
                    className="text-blue-600 hover:text-blue-700 font-medium"
                  >
                    Đăng ký
                  </button>
                </>
              )}
            </div>
          </div>

          <p className="text-center text-xs text-gray-400 mt-6">
            Demo: admin / admin123
          </p>
        </div>
      </div>
    </div>
  );
}
