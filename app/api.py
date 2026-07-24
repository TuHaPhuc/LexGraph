"""
FastAPI Backend for Legal Chat
==============================
API endpoints và SSE streaming
"""

import asyncio
import json
import logging
import re
import time
import sys
import queue
import threading
from pathlib import Path
from typing import Optional, List, AsyncGenerator
from contextlib import asynccontextmanager

# Load .env FIRST before any other imports
from dotenv import load_dotenv
PROJECT_ROOT = Path(__file__).parent.parent
load_dotenv(PROJECT_ROOT / ".env", override=True)

from fastapi import FastAPI, HTTPException, Query, Depends, Request, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

# Add parent to path for imports
sys.path.insert(0, str(PROJECT_ROOT))

from app.database import db, Conversation, Message
from app.auth import get_current_user, require_admin, create_token
from app.document_service import get_document_service

# Setup logging - MUST configure root logger BEFORE importing other modules
# This ensures all loggers (query.agentic.engine, etc.) inherit this config

# Create a handler that flushes immediately (for thread-safe logging)
class FlushingStreamHandler(logging.StreamHandler):
    def emit(self, record):
        super().emit(record)
        self.flush()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        FlushingStreamHandler(sys.stdout)  # Force output to stdout with flush
    ],
    force=True  # Override any existing config
)

# Set log level for query modules to show step-by-step progress
logging.getLogger('query').setLevel(logging.INFO)
logging.getLogger('query.agentic').setLevel(logging.INFO)
logging.getLogger('query.agentic.engine').setLevel(logging.INFO)
logging.getLogger('query.context_retriever').setLevel(logging.INFO)
logging.getLogger('google_genai.models').setLevel(logging.WARNING)

logger = logging.getLogger(__name__)

# Log which DB we're connecting to
import os
neo4j_uri = os.getenv("NEO4J_URI", "NOT SET")
logger.info(f"📊 Neo4j URI from .env: {neo4j_uri}")
if "localhost" in neo4j_uri or "127.0.0.1" in neo4j_uri:
    logger.info("✅ Using LOCAL Docker Neo4j")
elif "427111dc" in neo4j_uri:
    logger.info("⚠️ Using Aura TEST DB (427111dc)")
elif "f1b3258a" in neo4j_uri:
    logger.warning("⚠️ Using Aura PRODUCTION DB (f1b3258a)")

# Global engine instance (lazy loaded)
_engine = None
_engine_lock = asyncio.Lock()


def get_engine():
    """Lazy load the AgenticQueryEngine with settings from DB.
    When web search is enabled, creates TavilySearchService and passes to engine."""
    global _engine
    if _engine is None:
        logger.info("🔧 Initializing AgenticQueryEngine from config/settings.yaml + DB settings...")
        from query.agentic import AgenticQueryEngine
        
        # Get model settings from admin DB
        model_settings = db.get_model_settings()
        display_settings = db.get_display_settings()
        
        # Check if web search augmentation is enabled
        tavily_service = None
        web_settings = db.get_web_search_settings()
        if web_settings.get("enabled", False):
            try:
                from query.tavily_search import TavilySearchService
                tavily_service = TavilySearchService(
                    search_depth=web_settings.get("search_depth", "basic"),
                    max_results=web_settings.get("max_results", 5),
                    topic=web_settings.get("topic", "general"),
                    time_range=web_settings.get("time_range"),
                    include_raw_content=web_settings.get("include_raw_content", "markdown"),
                    include_images=web_settings.get("include_images", False),
                    include_answer=web_settings.get("include_answer", False),
                    include_domains=web_settings.get("include_domains", []),
                    exclude_domains=web_settings.get("exclude_domains", []),
                )
                logger.info("✓ TavilySearchService created for web search augmentation")
            except Exception as e:
                logger.warning(f"⚠️ Failed to create TavilySearchService: {e}")
                tavily_service = None
        
        _engine = AgenticQueryEngine.from_config(
            "config/settings.yaml",
            model_overrides=model_settings,
            show_thinking_override=display_settings.get("show_thinking", True),
            tavily_service=tavily_service,
        )
        logger.info("✓ Engine initialized with config + DB overrides" + 
                     (" + web search" if tavily_service else ""))
    return _engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan - startup and shutdown"""
    logger.info("🚀 Starting Legal Chat API...")
    yield
    # Cleanup
    global _engine
    if _engine is not None:
        _engine.close()
        logger.info("✓ Engine closed")


# Create FastAPI app
app = FastAPI(
    title="Legal Chat API",
    description="API cho chatbot pháp luật Việt Nam",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware - allow all for local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==================== Pydantic Models ====================

class QueryRequest(BaseModel):
    """Request for query"""
    question: str
    conversation_id: Optional[str] = None
    strategy: str = "hybrid"  # local, hybrid, global


class ConversationCreate(BaseModel):
    """Create conversation request"""
    title: str = "New Chat"
    strategy: str = "hybrid"


class ConversationUpdate(BaseModel):
    """Update conversation request"""
    title: Optional[str] = None
    strategy: Optional[str] = None


class MessageResponse(BaseModel):
    """Message response"""
    id: str
    conversation_id: str
    role: str
    content: str
    thinking: str
    citations: List[dict]
    reasoning_steps: List[dict]
    confidence: float
    metadata: dict
    web_search_results: List[dict] = []
    web_citations: List[dict] = []
    created_at: str


class ConversationResponse(BaseModel):
    """Conversation response"""
    id: str
    title: str
    strategy: str
    created_at: str
    updated_at: str


# ==================== Auth Models ====================

class LoginRequest(BaseModel):
    username: str
    password: str

class RegisterRequest(BaseModel):
    username: str
    password: str

class AdminSettingsUpdate(BaseModel):
    settings: dict  # {"key": "value", ...}


# ==================== Auth Endpoints ====================

@app.post("/api/auth/login")
async def login(data: LoginRequest):
    """Login and get JWT token"""
    user = db.verify_user(data.username, data.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    token = create_token(user)
    return {"token": token, "user": user.to_dict()}

@app.post("/api/auth/register")
async def register(data: RegisterRequest):
    """Register a new user account"""
    if len(data.username) < 3:
        raise HTTPException(status_code=400, detail="Username must be at least 3 characters")
    if len(data.password) < 4:
        raise HTTPException(status_code=400, detail="Password must be at least 4 characters")
    user = db.create_user(data.username, data.password, role="user")
    if not user:
        raise HTTPException(status_code=409, detail="Username already exists")
    token = create_token(user)
    return {"token": token, "user": user.to_dict()}

@app.get("/api/auth/me")
async def get_me(request: Request):
    """Get current user info from JWT"""
    user = get_current_user(request)
    return {"user": user.to_dict()}


# ==================== Admin Settings Endpoints ====================

@app.get("/api/admin/settings")
async def get_admin_settings(request: Request):
    """Get all admin settings (admin only)"""
    require_admin(request)
    settings = db.get_all_settings()
    return {"settings": settings}

@app.put("/api/admin/settings")
async def update_admin_settings(data: AdminSettingsUpdate, request: Request):
    """Update admin settings (admin only). Resets engine if model config changed."""
    require_admin(request)
    db.update_settings(data.settings)
    
    # Reset engine if model, display, or web search settings changed
    reset_keys = {"model_planner", "model_evaluator", "model_generator", "model_reflector", "model_entity_selector", "show_thinking",
                  "web_search_enabled", "web_search_depth", "web_search_max_results", "web_search_topic", "web_search_time_range",
                  "web_search_include_raw_content", "web_search_include_images", "web_search_include_answer",
                  "web_search_include_domains", "web_search_exclude_domains"}
    
    if any(k in data.settings for k in reset_keys):
        global _engine
        if _engine is not None:
            try:
                _engine.close()
            except Exception:
                pass
            _engine = None
            logger.info("🔄 Engine reset due to config change")
    
    return {"success": True, "settings": db.get_all_settings()}

@app.get("/api/admin/settings/display")
async def get_display_settings():
    """Get display settings (public - no auth needed, frontend needs this)"""
    display = db.get_display_settings()
    web_search = db.get_web_search_settings()
    return {
        **display,
        "web_search_enabled": web_search["enabled"],
    }


@app.get("/api/admin/prompts")
async def get_prompts(req: Request):
    """Get default and custom prompts for admin prompt editor"""
    get_current_user(req)  # auth required
    from query.agentic.prompts import SIMPLE_CITATION_PROMPT
    custom = db.get_custom_prompts()
    return {
        "defaults": {
            "prompt_graph_query": SIMPLE_CITATION_PROMPT,
        },
        "custom": custom,
    }


# ==================== Health Check ====================

@app.get("/api/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "ok", "message": "Legal Chat API is running"}


# ==================== Conversations ====================

@app.get("/api/conversations", response_model=List[ConversationResponse])
async def list_conversations(request: Request):
    """Get all conversations for current user"""
    user = get_current_user(request)
    convs = db.get_conversations_by_user(user.id)
    return [conv.to_dict() for conv in convs]


@app.post("/api/conversations", response_model=ConversationResponse)
async def create_conversation(data: ConversationCreate, request: Request):
    """Create a new conversation"""
    user = get_current_user(request)
    conv = db.create_conversation(title=data.title, strategy=data.strategy, user_id=user.id)
    return conv.to_dict()


@app.get("/api/conversations/{conv_id}", response_model=ConversationResponse)
async def get_conversation(conv_id: str, request: Request):
    """Get a conversation by ID (only if owned by current user)"""
    user = get_current_user(request)
    conv = db.get_conversation(conv_id)
    if not conv or conv.user_id != user.id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conv.to_dict()


@app.put("/api/conversations/{conv_id}", response_model=ConversationResponse)
async def update_conversation(conv_id: str, data: ConversationUpdate, request: Request):
    """Update a conversation (only if owned by current user)"""
    user = get_current_user(request)
    conv = db.get_conversation(conv_id)
    if not conv or conv.user_id != user.id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    success = db.update_conversation(conv_id, title=data.title, strategy=data.strategy)
    if not success:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return db.get_conversation(conv_id).to_dict()


@app.delete("/api/conversations/{conv_id}")
async def delete_conversation(conv_id: str, request: Request):
    """Delete a conversation (only if owned by current user)"""
    user = get_current_user(request)
    conv = db.get_conversation(conv_id)
    if not conv or conv.user_id != user.id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    success = db.delete_conversation(conv_id)
    if not success:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"success": True}


@app.delete("/api/conversations")
async def clear_all_conversations(request: Request):
    """Delete all conversations for current user"""
    user = get_current_user(request)
    count = db.clear_conversations_by_user(user.id)
    return {"success": True, "deleted": count}


# ==================== Messages ====================

@app.get("/api/conversations/{conv_id}/messages", response_model=List[MessageResponse])
async def get_messages(conv_id: str, request: Request):
    """Get all messages in a conversation (only if owned by current user)"""
    user = get_current_user(request)
    conv = db.get_conversation(conv_id)
    if not conv or conv.user_id != user.id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    
    messages = db.get_messages(conv_id)
    return [msg.to_dict() for msg in messages]


# ==================== Query with SSE Streaming ====================

async def query_stream(question: str, conversation_id: str, strategy: str, user_id: str = "") -> AsyncGenerator[str, None]:
    """
    Stream query results using Server-Sent Events with real-time step updates.
    Uses a queue to communicate between the query thread and async generator.
    Supports conversation history for follow-up questions.
    """
    logger.info(f"🎯 API received strategy: '{strategy}' for question: {question[:50]}...")
    
    # Queue for passing events from query thread to async generator
    event_queue = queue.Queue()
    result_holder = {'result': None, 'error': None}
    
    # Get conversation history for context
    conversation_history = []
    if conversation_id:
        existing_conv = db.get_conversation(conversation_id)
        if existing_conv:
            messages = db.get_messages(conversation_id)
            # Build history from previous messages (limit to last 10 exchanges)
            for msg in messages[-20:]:  # Last 20 messages (10 Q&A pairs)
                conversation_history.append({
                    'role': msg.role,
                    'content': msg.content
                })
    
    def on_step_callback(step_data: dict):
        """Callback called by engine for each step"""
        # Add status field for frontend compatibility
        step_data['status'] = step_data.get('status', 'completed')
        event_queue.put(('step', step_data))
    
    def on_thinking_callback(thinking_chunk: str):
        """Callback called by engine for streaming thinking tokens"""
        event_queue.put(('thinking_chunk', thinking_chunk))
    
    def on_text_callback(text_chunk: str):
        """Callback called by engine for streaming response text"""
        event_queue.put(('text_chunk', text_chunk))
    
    def on_pdf_prefetch_callback(prefetch_data: dict):
        """Callback called by engine for PDF prefetch status updates"""
        event_queue.put(('pdf_prefetch_status', prefetch_data))
    
    def run_query_thread():
        """Run query in separate thread with callbacks"""
        try:
            start_time = time.time()
            
            # Use unified AgenticQueryEngine (with optional web search augmentation)
            engine = get_engine()
            result = engine.query_with_callback(
                question,
                on_step=on_step_callback,
                on_thinking=on_thinking_callback,
                on_text=on_text_callback,
                on_pdf_prefetch=on_pdf_prefetch_callback,
                retrieval_strategy=strategy,
                conversation_history=conversation_history,
            )
            
            duration = time.time() - start_time
            result_holder['result'] = result
            result_holder['duration'] = duration
            event_queue.put(('done', None))
            
        except Exception as e:
            logger.error(f"Query thread error: {e}", exc_info=True)
            result_holder['error'] = str(e)
            event_queue.put(('error', str(e)))
    
    try:
        # Get or create conversation
        conv = db.get_conversation(conversation_id) if conversation_id else None
        if not conv:
            conv = db.create_conversation(
                title=question[:50] + "..." if len(question) > 50 else question, 
                strategy=strategy,
                user_id=user_id
            )
            yield f"data: {json.dumps({'type': 'conversation', 'data': conv.to_dict()}, ensure_ascii=False)}\n\n"
        
        # Save user message
        user_msg = db.add_message(
            conversation_id=conv.id,
            role="user",
            content=question
        )
        yield f"data: {json.dumps({'type': 'user_message', 'data': user_msg.to_dict()}, ensure_ascii=False)}\n\n"
        
        # Start query in background thread
        query_thread = threading.Thread(target=run_query_thread, daemon=True)
        query_thread.start()
        
        # Stream events from queue
        steps_collected = []
        thinking_content = ""
        streamed_text = ""
        
        while True:
            try:
                # Non-blocking check with timeout
                event_type, event_data = event_queue.get(timeout=0.1)
                
                if event_type == 'step':
                    # Check if this is a thinking event
                    if event_data.get('type') == 'thinking':
                        thinking_content = event_data.get('data', '')
                        yield f"data: {json.dumps({'type': 'thinking', 'data': thinking_content}, ensure_ascii=False)}\n\n"
                    else:
                        # Regular step event
                        yield f"data: {json.dumps({'type': 'step', 'data': event_data}, ensure_ascii=False)}\n\n"
                        if event_data.get('status') == 'completed':
                            steps_collected.append(event_data)
                
                elif event_type == 'thinking_chunk':
                    # Streaming thinking token from Gemini native thinking
                    thinking_content += event_data
                    yield f"data: {json.dumps({'type': 'thinking_chunk', 'data': event_data}, ensure_ascii=False)}\n\n"
                
                elif event_type == 'text_chunk':
                    # Streaming response text token
                    streamed_text += event_data
                    yield f"data: {json.dumps({'type': 'text_chunk', 'data': event_data}, ensure_ascii=False)}\n\n"
                
                elif event_type == 'pdf_prefetch_status':
                    # PDF prefetch status update
                    yield f"data: {json.dumps({'type': 'pdf_prefetch_status', 'data': event_data}, ensure_ascii=False)}\n\n"
                
                elif event_type == 'error':
                    yield f"data: {json.dumps({'type': 'error', 'data': event_data}, ensure_ascii=False)}\n\n"
                    break
                
                elif event_type == 'done':
                    # Query completed, send final result
                    result = result_holder['result']
                    duration = result_holder.get('duration', 0)
                    
                    if result:
                        # Send thinking if not already sent via chunks
                        if hasattr(result, 'thinking') and result.thinking and not thinking_content:
                            yield f"data: {json.dumps({'type': 'thinking', 'data': result.thinking}, ensure_ascii=False)}\n\n"
                        
                        # Build article map from context for quick lookup
                        article_map = {}
                        if hasattr(result, 'context') and result.context and hasattr(result.context, 'articles'):
                            for article in result.context.articles:
                                # Multiple keys for flexible matching
                                key1 = f"{article.article_number}_{article.law_name}"
                                key2 = article.article_number
                                # Extract just the number (e.g., "59" from "Điều 59")
                                num_match = re.search(r'\d+', article.article_number or '')
                                key3 = num_match.group() if num_match else None
                            
                                article_map[key1] = article.content or ''
                                article_map[key2] = article.content or ''
                                if key3:
                                    article_map[f"{key3}_{article.law_name}"] = article.content or ''
                            
                            logger.info(f"📚 Built article map with {len(article_map)} keys from {len(result.context.articles)} articles")
                    
                        # Prepare citations with full content
                        citations = []
                        # Import normalize_cache_key for cache_key generation
                        from app.pdf_prefetch_service import normalize_cache_key
                        # Debug: raw citations from result
                        logger.info(f"🔍 Raw result.citations count: {len(result.citations)}")
                        for idx, c in enumerate(result.citations):
                            logger.info(f"🔍 Raw citation [{idx}]: id={c.id}, full_content type={type(c.full_content)}, len={len(c.full_content) if c.full_content else 0}")
                            if c.full_content:
                                logger.info(f"🔍 Raw citation [{idx}] full_content preview: {c.full_content[:100]}...")
                    
                        for c in result.citations:
                            # Start with citation's own full_content
                            full_content = c.full_content or ''
                        
                            # Debug: log what we have
                            logger.info(f"📄 Citation {c.id}: article={c.article_number}, law={c.law_name}")
                            logger.info(f"📄 Citation {c.id}: own full_content length = {len(full_content)}")
                        
                            # Try to get from article_map if not set
                            if not full_content:
                                # Try exact match first
                                key1 = f"{c.article_number}_{c.law_name}"
                                if key1 in article_map:
                                    full_content = article_map[key1]
                                    logger.info(f"📄 Citation {c.id}: Got from exact key, length = {len(full_content)}")
                                else:
                                    # Try article number only
                                    if c.article_number in article_map:
                                        full_content = article_map[c.article_number]
                                        logger.info(f"📄 Citation {c.id}: Got from article_number key, length = {len(full_content)}")
                                    else:
                                        # Try number extraction
                                        num_match = re.search(r'\d+', c.article_number or '')
                                        if num_match:
                                            key3 = f"{num_match.group()}_{c.law_name}"
                                            if key3 in article_map:
                                                full_content = article_map[key3]
                                                logger.info(f"📄 Citation {c.id}: Got from number key, length = {len(full_content)}")
                        
                            # Final fallback: use snippet
                            if not full_content:
                                full_content = c.content_snippet or ''
                                logger.info(f"📄 Citation {c.id}: Fallback to snippet, length = {len(full_content)}")
                        
                            citation_data = {
                                'id': c.id,
                                'article_number': c.article_number,
                                'article_title': c.article_title,
                                'law_name': c.law_name,
                                'content_snippet': c.content_snippet,
                                'full_article_id': c.full_article_id,
                                'full_content': full_content,
                                'cache_key': normalize_cache_key(c.article_number, c.law_name) if c.article_number else ''
                            }
                        
                            # Debug: log final citation_data
                            logger.info(f"✅ Final citation_data {c.id}: full_content length = {len(citation_data['full_content'])}")
                        
                            citations.append(citation_data)
                    
                        # If citations don't have full_content, try to read from trace file
                        if result.trace_file and any(len(c.get('full_content', '')) == 0 or len(c.get('full_content', '')) < 100 for c in citations):
                            try:
                                import json as json_module
                                with open(result.trace_file, 'r', encoding='utf-8') as f:
                                    trace_data = json_module.load(f)
                            
                                # Build map from trace citations
                                trace_citations_map = {}
                                for tc in trace_data.get('citations', []):
                                    trace_citations_map[tc['id']] = tc.get('full_content', '')
                            
                                # Update citations with full_content from trace
                                for citation in citations:
                                    cid = citation['id']
                                    if cid in trace_citations_map and trace_citations_map[cid]:
                                        citation['full_content'] = trace_citations_map[cid]
                                        logger.info(f"📄 Updated {cid} from trace file: {len(citation['full_content'])} chars")
                            
                            except Exception as trace_err:
                                logger.warning(f"Could not read trace file: {trace_err}")
                    
                        # Build web citations from result
                        web_citations = []
                        if hasattr(result, 'web_citations') and result.web_citations:
                            for wc in result.web_citations:
                                web_citations.append(wc.to_dict() if hasattr(wc, 'to_dict') else wc)
                            logger.info(f"🌐 Including {len(web_citations)} web citations in result")
                    
                        # Get reasoning steps from result (include full_output and status for detailed display)
                        reasoning_steps = [
                            {
                                'step_name': s.step_name,
                                'step_type': s.step_type.value if hasattr(s.step_type, 'value') else str(s.step_type),
                                'input_summary': s.input_summary,
                                'output_summary': s.output_summary,
                                'duration_ms': s.duration_ms,
                                'full_output': s.full_output if hasattr(s, 'full_output') else {},
                                'status': 'completed'  # All steps in final result are completed
                            }
                            for s in result.reasoning_trace
                        ]
                    
                        # Save assistant message
                        assistant_msg = db.add_message(
                            conversation_id=conv.id,
                            role="assistant",
                            content=result.answer,
                            thinking=result.thinking,
                            citations=citations,
                            reasoning_steps=reasoning_steps,
                            confidence=result.confidence,
                            metadata=result.metadata,
                            web_search_results=result.web_search_results_raw if hasattr(result, 'web_search_results_raw') else None,
                            web_citations=web_citations,
                        )
                    
                        # Send final result
                        final_data = {
                            'type': 'result',
                            'data': {
                                'message': assistant_msg.to_dict(),
                                'answer': result.answer,
                                'citations': citations,
                                'web_citations': web_citations,
                                'confidence': result.confidence,
                                'thinking': result.thinking,
                                'reasoning_steps': reasoning_steps,
                                'metadata': result.metadata,
                                'duration': duration,
                                'has_web_search': bool(web_citations),
                            }
                        }
                        yield f"data: {json.dumps(final_data, ensure_ascii=False)}\n\n"
                    
                    # Send done signal
                    yield f"data: {json.dumps({'type': 'done'}, ensure_ascii=False)}\n\n"
                    break
                    
            except queue.Empty:
                # No event yet, yield keepalive
                await asyncio.sleep(0.05)
                continue
        
        # Wait for thread to finish
        query_thread.join(timeout=5)
        
    except Exception as e:
        logger.error(f"Query stream error: {e}", exc_info=True)
        yield f"data: {json.dumps({'type': 'error', 'data': str(e)}, ensure_ascii=False)}\n\n"


@app.post("/api/query/stream")
async def query_stream_endpoint(request: QueryRequest, req: Request):
    user = get_current_user(req)
    """
    Stream query results using Server-Sent Events.
    
    Events:
    - conversation: New conversation created
    - user_message: User message saved
    - step: Reasoning step update
    - thinking: Model thinking content
    - result: Final answer with citations
    - error: Error occurred
    - done: Stream complete
    """
    return StreamingResponse(
        query_stream(request.question, request.conversation_id, request.strategy, user_id=user.id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


@app.post("/api/query")
async def query_sync(request: QueryRequest, req: Request):
    user = get_current_user(req)
    """
    Synchronous query endpoint (non-streaming).
    Returns complete result at once.
    """
    try:
        loop = asyncio.get_event_loop()
        engine = get_engine()
        
        # Run query
        result = await loop.run_in_executor(
            None, 
            lambda: engine.query(request.question, force_strategy=request.strategy)
        )
        
        # Get or create conversation
        conv = db.get_conversation(request.conversation_id) if request.conversation_id else None
        if not conv:
            conv = db.create_conversation(
                title=request.question[:50] + "..." if len(request.question) > 50 else request.question,
                strategy=request.strategy,
                user_id=user.id
            )
        
        # Save messages
        db.add_message(conversation_id=conv.id, role="user", content=request.question)
        
        citations = [
            {
                'id': c.id,
                'article_number': c.article_number,
                'article_title': c.article_title,
                'law_name': c.law_name,
                'content_snippet': c.content_snippet,
                'full_content': c.full_content or c.content_snippet or ''
            }
            for c in result.citations
        ]
        
        steps_data = [
            {
                'step_name': s.step_name,
                'step_type': s.step_type.value if hasattr(s.step_type, 'value') else str(s.step_type),
                'input_summary': s.input_summary,
                'output_summary': s.output_summary,
                'duration_ms': s.duration_ms
            }
            for s in result.reasoning_trace
        ]
        
        assistant_msg = db.add_message(
            conversation_id=conv.id,
            role="assistant",
            content=result.answer,
            thinking=result.thinking,
            citations=citations,
            reasoning_steps=steps_data,
            confidence=result.confidence,
            metadata=result.metadata
        )
        
        return {
            "conversation_id": conv.id,
            "message": assistant_msg.to_dict(),
            "answer": result.answer,
            "citations": citations,
            "confidence": result.confidence,
            "thinking": result.thinking,
            "reasoning_steps": steps_data,
            "metadata": result.metadata
        }
        
    except Exception as e:
        logger.error(f"Query error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ==================== PDF Parsing API ====================

class PDFParseRequest(BaseModel):
    """Request for PDF parsing"""
    citation: str  # e.g., "Điều 22 Bộ luật Lao động 2019"
    force_refresh: bool = False


@app.post("/api/pdf/parse")
async def parse_pdf_citation(request: PDFParseRequest):
    """
    Parse PDF pages for a specific article citation.
    
    Workflow:
    1. Check prefetch cache first (instant if pre-fetched)
    2. Find which PDF contains the article
    3. Extract only the relevant pages
    4. Call LandingAI API to parse (with caching)
    5. Return parsed content with bounding box info
    """
    try:
        from app.pdf_service import get_pdf_service
        
        # Try prefetch cache first (if not force_refresh)
        if not request.force_refresh:
            try:
                from app.pdf_prefetch_service import get_prefetch_service, normalize_cache_key
                
                # Extract article number and law name from citation
                article_match = re.search(r'(Điều\s+\d+)', request.citation, re.IGNORECASE)
                article_number = article_match.group(1) if article_match else ""
                
                # Get law name (everything after article number)
                if article_number:
                    law_name = request.citation.replace(article_number, "").strip()
                    # Clean up common prefixes
                    law_name = re.sub(r'^(của|theo|tại)\s+', '', law_name, flags=re.IGNORECASE).strip()
                else:
                    law_name = request.citation
                
                if article_number:
                    prefetch_service = get_prefetch_service()
                    # Use normalized key for lookup
                    cached = prefetch_service.get_cached(article_number, law_name)
                    
                    if cached:
                        cache_key = normalize_cache_key(article_number, law_name)
                        logger.info(f"📄 PDF prefetch cache HIT: {article_number} {law_name} (key={cache_key})")
                        return {
                            **cached,
                            'prefetch_cached': True
                        }
                    else:
                        cache_key = normalize_cache_key(article_number, law_name)
                        logger.debug(f"📄 PDF prefetch cache MISS: {article_number} {law_name} (key={cache_key})")
                        
            except ImportError:
                pass  # Prefetch service not available
            except Exception as e:
                logger.warning(f"Prefetch cache check failed: {e}")
        
        # Normal flow - call PDFService
        service = get_pdf_service()
        result = service.parse_article(request.citation, force_refresh=request.force_refresh)
        
        return result
        
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"PDF parse error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/pdf/laws")
async def list_indexed_laws():
    """
    List all indexed laws with their PDF files.
    """
    try:
        from app.pdf_service import get_pdf_service
        
        service = get_pdf_service()
        laws = service.get_all_laws()
        
        return {
            "status": "success",
            "count": len(laws),
            "laws": laws
        }
        
    except Exception as e:
        logger.error(f"Error listing laws: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/pdf/find")
async def find_article_pages(citation: str = Query(..., description="Article citation text")):
    """
    Find PDF and page numbers for an article citation without parsing.
    Quick lookup for UI purposes.
    """
    try:
        from app.pdf_service import get_pdf_service
        
        service = get_pdf_service()
        result = service.find_pdf_for_article(citation)
        
        if result:
            law_data, article_key, pages = result
            return {
                "status": "found",
                "pdf_file": law_data['pdf_file'],
                "law_number": law_data.get('law_number', ''),
                "article": article_key,
                "pages": pages,
                "total_pages_in_pdf": law_data.get('total_pages', 0)
            }
        else:
            return {
                "status": "not_found",
                "message": f"Could not find PDF for: {citation}"
            }
        
    except Exception as e:
        logger.error(f"Error finding article: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/pdf/prefetch-stats")
async def get_prefetch_stats():
    """
    Get PDF prefetch cache statistics.
    """
    try:
        from app.pdf_prefetch_service import get_prefetch_service
        
        service = get_prefetch_service()
        stats = service.get_stats()
        
        return {
            "status": "success",
            **stats
        }
        
    except ImportError:
        return {
            "status": "unavailable",
            "message": "Prefetch service not available"
        }
    except Exception as e:
        logger.error(f"Error getting prefetch stats: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


class CacheStatusRequest(BaseModel):
    """Request to check cache status for multiple citations"""
    citations: List[dict]  # List of {article_number, law_name}


@app.post("/api/pdf/cache-status")
async def check_cache_status(request: CacheStatusRequest):
    """
    Check cache status for multiple citations.
    Used by frontend after F5 to know which PDFs are already cached.
    
    Returns dict mapping cache_key to status ('completed' or None)
    """
    try:
        from app.pdf_prefetch_service import get_prefetch_service, normalize_cache_key
        
        service = get_prefetch_service()
        result = {}
        
        for citation in request.citations:
            article_number = citation.get('article_number', '')
            law_name = citation.get('law_name', '')
            
            if not article_number:
                continue
            
            cache_key = normalize_cache_key(article_number, law_name)
            
            # Check if in cache
            if service.cache.has(article_number, law_name):
                result[cache_key] = 'completed'
        
        return {
            "status": "success",
            "cache_status": result
        }
        
    except ImportError:
        return {
            "status": "unavailable",
            "cache_status": {}
        }
    except Exception as e:
        logger.error(f"Error checking cache status: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ==================== Document Management (Admin) ====================

class DocumentMetadataUpdate(BaseModel):
    """Update document metadata"""
    issuer: Optional[str] = None
    issued_date: Optional[str] = None
    effective_date: Optional[str] = None
    expiry_date: Optional[str] = None
    law_name: Optional[str] = None
    law_type: Optional[str] = None
    law_number: Optional[str] = None


@app.get("/api/admin/documents")
async def get_documents(
    request: Request,
    issuer: Optional[str] = Query(None),
    law_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    sort_by: str = Query("law_type"),
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
):
    """Get paginated, filtered list of documents (admin only)"""
    require_admin(request)
    service = get_document_service()
    return service.get_documents(
        issuer=issuer,
        law_type=law_type,
        status=status,
        search=search,
        sort_by=sort_by,
        page=page,
        limit=limit,
    )


@app.get("/api/admin/documents/stats")
async def get_document_stats(request: Request):
    """Get document statistics (admin only)"""
    require_admin(request)
    service = get_document_service()
    return service.get_stats()


@app.get("/api/admin/documents/filters")
async def get_document_filters(request: Request):
    """Get available filter options (admin only)"""
    require_admin(request)
    service = get_document_service()
    return service.get_filter_options()


@app.get("/api/admin/documents/{doc_id}")
async def get_document_detail(doc_id: str, request: Request):
    """Get single document details (admin only)"""
    require_admin(request)
    service = get_document_service()
    doc = service.get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document {doc_id} not found")
    return doc.to_dict()


@app.put("/api/admin/documents/{doc_id}/metadata")
async def update_document_metadata(doc_id: str, data: DocumentMetadataUpdate, request: Request):
    """Update document metadata (admin only)"""
    require_admin(request)
    service = get_document_service()
    updates = {k: v for k, v in data.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    result = service.update_document_metadata(doc_id, updates)
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])
    return result


@app.delete("/api/admin/documents/{doc_id}")
async def delete_document(doc_id: str, request: Request):
    """Delete a document and its associated files (admin only)"""
    require_admin(request)
    service = get_document_service()
    result = service.delete_document(doc_id)
    if not result["success"]:
        raise HTTPException(status_code=404, detail=result["message"])
    service.invalidate_cache()
    return result


@app.post("/api/admin/documents/upload")
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    force: bool = Form(False),
):
    """
    Upload a PDF document (admin only).
    Checks for duplicates unless force=True.
    """
    require_admin(request)
    
    if not file.filename or not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")
    
    content = await file.read()
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="File is empty")
    
    service = get_document_service()
    result = service.upload_pdf(file.filename, content, force=force)
    
    if not result["success"]:
        if result.get("reason") == "duplicate":
            return {"status": "duplicate", "duplicates": result["duplicates"]}
        raise HTTPException(status_code=409, detail=result.get("message", "Upload failed"))
    
    service.invalidate_cache()
    return {"status": "success", **result}


@app.post("/api/admin/documents/check-duplicate")
async def check_duplicate(
    request: Request,
    file: UploadFile = File(...),
):
    """
    Check if a document would be a duplicate (admin only).
    Does not save the file — only returns match results.
    """
    require_admin(request)
    
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename required")
    
    service = get_document_service()
    matches = service.check_duplicates(file.filename)
    return {
        "filename": file.filename,
        "is_duplicate": len(matches) > 0,
        "matches": [m.to_dict() for m in matches],
    }