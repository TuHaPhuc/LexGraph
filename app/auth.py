"""
JWT Authentication Module
=========================
Simple JWT-based auth for Legal Chat API
"""

import os
import jwt
import time
import logging
from typing import Optional
from fastapi import Request, HTTPException

from app.database import db, User

logger = logging.getLogger(__name__)

# JWT Configuration
JWT_SECRET = os.getenv("JWT_SECRET", "legal-graph-secret-key-2026")  # set JWT_SECRET in .env for production
JWT_ALGORITHM = "HS256"
JWT_EXPIRY_HOURS = 72  # Token valid for 72 hours

# ==================== DEMO MODE ====================
# Authentication is disabled for the public demo: every request is treated as a
# fixed demo admin user, so the chatbot (and admin/document pages) work without
# login. To re-enable real auth later, set DEMO_MODE = False.
DEMO_MODE = True
DEMO_USER = User(id="demo-user", username="demo", role="admin")


def create_token(user: User) -> str:
    """Create JWT token for a user"""
    payload = {
        "user_id": user.id,
        "username": user.username,
        "role": user.role,
        "exp": int(time.time()) + (JWT_EXPIRY_HOURS * 3600),
        "iat": int(time.time()),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def verify_token(token: str) -> Optional[dict]:
    """Verify and decode JWT token. Returns payload or None."""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None


def get_current_user(request: Request) -> User:
    """
    FastAPI dependency: Extract and verify JWT from Authorization header.
    Returns User object or raises HTTPException 401.
    """
    # Demo mode: skip authentication entirely and act as a demo admin user.
    if DEMO_MODE:
        return DEMO_USER

    auth_header = request.headers.get("Authorization", "")
    
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid authorization header")
    
    token = auth_header[7:]  # Strip "Bearer "
    payload = verify_token(token)
    
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    
    user = db.get_user_by_id(payload["user_id"])
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    
    return user


def require_admin(request: Request) -> User:
    """
    FastAPI dependency: Require admin role.
    Returns admin User or raises HTTPException 403.
    """
    user = get_current_user(request)
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return user
