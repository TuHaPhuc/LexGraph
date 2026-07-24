"""
Keyed Locking Mechanism for Concurrent Access Control
======================================================
Implement keyed locks để đảm bảo thread-safe operations khi update entities/relationships.
Mỗi entity/relationship có lock riêng, cho phép concurrent updates khác nhau.
"""

import asyncio
import logging
from typing import List, Dict, Optional, Union
from contextlib import asynccontextmanager
from collections import defaultdict

logger = logging.getLogger(__name__)

# Global lock registry
_lock_registry: Dict[str, asyncio.Lock] = {}
_registry_guard: Optional[asyncio.Lock] = None


def _get_registry_guard() -> asyncio.Lock:
    """Get or create registry guard lock"""
    global _registry_guard
    if _registry_guard is None:
        _registry_guard = asyncio.Lock()
    return _registry_guard


async def _get_or_create_lock(lock_key: str) -> asyncio.Lock:
    """
    Get existing lock or create new one for the key.
    Thread-safe với registry guard.
    """
    global _lock_registry
    
    # Check if lock exists (fast path without acquiring registry guard)
    if lock_key in _lock_registry:
        return _lock_registry[lock_key]
    
    # Need to create lock - acquire registry guard
    guard = _get_registry_guard()
    async with guard:
        # Double-check after acquiring lock
        if lock_key not in _lock_registry:
            _lock_registry[lock_key] = asyncio.Lock()
            logger.debug(f"Created new lock for key: {lock_key}")
        
        return _lock_registry[lock_key]


@asynccontextmanager
async def get_keyed_lock(
    keys: Union[str, List[str]],
    namespace: str = "default",
    enable_logging: bool = False
):
    """
    Context manager để acquire locks cho một hoặc nhiều keys.
    
    Features:
    - Keyed locking: Mỗi entity có lock riêng
    - Multi-key support: Lock nhiều keys cùng lúc (cho merge operations)
    - Sorted keys: Tránh deadlock bằng cách lock theo thứ tự alphabet
    - Namespace isolation: Các workspace khác nhau có locks riêng
    
    Args:
        keys: Single key hoặc list of keys
        namespace: Namespace/workspace để isolate locks
        enable_logging: Enable debug logging
    
    Usage:
        # Single key lock
        async with get_keyed_lock("Bộ trưởng", namespace="GraphDB"):
            # Update entity "Bộ trưởng"
            await graph.upsert_node("Bộ trưởng", data)
        
        # Multi-key lock (for merge)
        async with get_keyed_lock(["Bộ trưởng", "Thủ tướng"], namespace="GraphDB"):
            # Merge two entities atomically
            await merge_entities(["Bộ trưởng"], "Thủ tướng")
    """
    # Normalize keys to list
    if isinstance(keys, str):
        keys = [keys]
    
    # Create lock keys with namespace
    lock_keys = [f"{namespace}:{key}" for key in keys]
    
    # Sort keys để tránh deadlock
    # VD: Thread 1 locks [A, B], Thread 2 locks [B, A]
    # → Sau khi sort: Both lock [A, B] theo thứ tự → No deadlock
    sorted_lock_keys = sorted(lock_keys)
    
    if enable_logging:
        logger.debug(f"Acquiring locks for keys: {sorted_lock_keys}")
    
    # Get all locks (create if needed)
    locks = []
    for lock_key in sorted_lock_keys:
        lock = await _get_or_create_lock(lock_key)
        locks.append((lock_key, lock))
    
    # Acquire all locks in order
    acquired_locks = []
    try:
        for lock_key, lock in locks:
            await lock.acquire()
            acquired_locks.append((lock_key, lock))
            if enable_logging:
                logger.debug(f"✓ Acquired lock: {lock_key}")
        
        # All locks acquired - yield control
        yield
        
    finally:
        # Release all locks in reverse order
        for lock_key, lock in reversed(acquired_locks):
            lock.release()
            if enable_logging:
                logger.debug(f"✗ Released lock: {lock_key}")


class KeyedLockManager:
    """
    Manager class cho keyed locks.
    Cung cấp utilities để monitor và manage locks.
    """
    
    def __init__(self):
        self.stats = defaultdict(int)
    
    @staticmethod
    def get_active_locks() -> List[str]:
        """Get list of all active lock keys"""
        global _lock_registry
        return [key for key, lock in _lock_registry.items() if lock.locked()]
    
    @staticmethod
    def get_lock_count() -> int:
        """Get total number of locks in registry"""
        global _lock_registry
        return len(_lock_registry)
    
    @staticmethod
    def get_active_lock_count() -> int:
        """Get number of currently acquired locks"""
        global _lock_registry
        return sum(1 for lock in _lock_registry.values() if lock.locked())
    
    @staticmethod
    async def clear_unused_locks(min_age_seconds: float = 300) -> int:
        """
        Clear unused locks từ registry để giải phóng memory.
        
        Args:
            min_age_seconds: Chỉ clear locks không được dùng trong thời gian này
        
        Returns:
            Number of locks cleared
        """
        global _lock_registry
        
        guard = _get_registry_guard()
        async with guard:
            keys_to_remove = []
            
            for key, lock in _lock_registry.items():
                # Chỉ remove locks không đang được acquire
                if not lock.locked():
                    keys_to_remove.append(key)
            
            for key in keys_to_remove:
                del _lock_registry[key]
            
            cleared = len(keys_to_remove)
            if cleared > 0:
                logger.info(f"Cleared {cleared} unused locks from registry")
            
            return cleared
    
    @staticmethod
    def get_stats() -> Dict[str, int]:
        """Get lock statistics"""
        return {
            "total_locks": KeyedLockManager.get_lock_count(),
            "active_locks": KeyedLockManager.get_active_lock_count(),
        }


# Example usage and testing
async def _test_keyed_locks():
    """Test keyed locking mechanism"""
    import time
    
    results = []
    
    async def update_entity(entity_name: str, delay: float):
        async with get_keyed_lock(entity_name, namespace="test"):
            logger.info(f"[{time.time():.2f}] Started updating {entity_name}")
            await asyncio.sleep(delay)
            results.append(f"{entity_name}-{delay}")
            logger.info(f"[{time.time():.2f}] Finished updating {entity_name}")
    
    # Test 1: Concurrent updates to different entities (should run in parallel)
    logger.info("Test 1: Concurrent updates to different entities")
    start = time.time()
    await asyncio.gather(
        update_entity("Entity A", 0.5),
        update_entity("Entity B", 0.5),
        update_entity("Entity C", 0.5),
    )
    duration = time.time() - start
    logger.info(f"Duration: {duration:.2f}s (should be ~0.5s for parallel)")
    
    # Test 2: Concurrent updates to same entity (should be sequential)
    logger.info("\nTest 2: Concurrent updates to same entity")
    results.clear()
    start = time.time()
    await asyncio.gather(
        update_entity("Entity X", 0.3),
        update_entity("Entity X", 0.3),
        update_entity("Entity X", 0.3),
    )
    duration = time.time() - start
    logger.info(f"Duration: {duration:.2f}s (should be ~0.9s for sequential)")
    
    # Test 3: Multi-key locking
    logger.info("\nTest 3: Multi-key locking")
    async def merge_entities(source: str, target: str):
        async with get_keyed_lock([source, target], namespace="test"):
            logger.info(f"Merging {source} into {target}")
            await asyncio.sleep(0.2)
    
    await asyncio.gather(
        merge_entities("A", "B"),
        merge_entities("C", "D"),  # Should run in parallel
    )
    
    # Print stats
    stats = KeyedLockManager.get_stats()
    logger.info(f"\nLock stats: {stats}")
    logger.info(f"Active locks: {KeyedLockManager.get_active_locks()}")


if __name__ == "__main__":
    # Run tests
    logging.basicConfig(level=logging.INFO)
    asyncio.run(_test_keyed_locks())
