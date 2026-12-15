"""Client Redis en mémoire (thread-safe) pour les tests et le mode dev autonome.

Implémente les commandes Redis utilisées par TriPlay (Strings + TTL/NX, Hashes,
Sorted Sets, Lists et Pipelines transactionnels MULTI/EXEC) afin de permettre :
  1. Les tests unitaires et fonctionnels sans dépendre d'un serveur Redis externe.
  2. Le lancement local de démonstration via `run_typing_quiz_dev.py` si Redis
     n'est pas démarré sur la machine.

En production (`app.py`), c'est toujours le vrai client `redis-py` qui est utilisé.
"""
from __future__ import annotations

import threading
import time
from typing import Any, Optional


class _InMemoryPipeline:
    """Pipeline compatible avec `redis_client.pipeline(transaction=True)`."""

    def __init__(self, client: "InMemoryRedis") -> None:
        self._client = client
        self._commands: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    def __enter__(self) -> "_InMemoryPipeline":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self._commands.clear()

    def __getattr__(self, name: str):
        def _queued(*args: Any, **kwargs: Any) -> "_InMemoryPipeline":
            self._commands.append((name, args, kwargs))
            return self

        return _queued

    def execute(self) -> list[Any]:
        with self._client._lock:
            results = []
            for method_name, args, kwargs in self._commands:
                method = getattr(self._client, f"_raw_{method_name}", None)
                if method is None:
                    raise AttributeError(
                        f"Commande Redis non supportée dans le pipeline : {method_name}"
                    )
                results.append(method(*args, **kwargs))
            self._commands.clear()
            return results


class InMemoryRedis:
    """Implémentation légère en mémoire de l'interface `redis.Redis(decode_responses=True)`."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._data: dict[str, Any] = {}
        self._expires_at: dict[str, float] = {}

    def _purge_if_expired(self, name: str) -> None:
        exp = self._expires_at.get(name)
        if exp is not None and time.monotonic() >= exp:
            self._data.pop(name, None)
            self._expires_at.pop(name, None)

    def pipeline(self, transaction: bool = True) -> _InMemoryPipeline:
        return _InMemoryPipeline(self)

    # --- Connexion / utilitaires ---

    def ping(self) -> bool:
        return True

    def flushdb(self) -> bool:
        with self._lock:
            self._data.clear()
            self._expires_at.clear()
            return True

    # --- Strings & clés ---

    def _raw_set(
        self,
        name: str,
        value: Any,
        ex: Optional[int] = None,
        nx: bool = False,
    ) -> bool:
        self._purge_if_expired(name)
        if nx and name in self._data:
            return False
        self._data[name] = str(value)
        if ex is not None:
            self._expires_at[name] = time.monotonic() + float(ex)
        else:
            self._expires_at.pop(name, None)
        return True

    def set(
        self,
        name: str,
        value: Any,
        ex: Optional[int] = None,
        nx: bool = False,
    ) -> bool:
        with self._lock:
            return self._raw_set(name, value, ex=ex, nx=nx)

    def _raw_get(self, name: str) -> Optional[str]:
        self._purge_if_expired(name)
        val = self._data.get(name)
        return val if isinstance(val, str) else None

    def get(self, name: str) -> Optional[str]:
        with self._lock:
            return self._raw_get(name)

    def _raw_delete(self, *names: str) -> int:
        removed = 0
        for name in names:
            self._purge_if_expired(name)
            if name in self._data:
                del self._data[name]
                self._expires_at.pop(name, None)
                removed += 1
        return removed

    def delete(self, *names: str) -> int:
        with self._lock:
            return self._raw_delete(*names)

    def _raw_exists(self, name: str) -> int:
        self._purge_if_expired(name)
        return 1 if name in self._data else 0

    def exists(self, name: str) -> int:
        with self._lock:
            return self._raw_exists(name)

    def _raw_expire(self, name: str, seconds: int) -> bool:
        self._purge_if_expired(name)
        if name not in self._data:
            return False
        self._expires_at[name] = time.monotonic() + float(seconds)
        return True

    def expire(self, name: str, seconds: int) -> bool:
        with self._lock:
            return self._raw_expire(name, seconds)

    # --- Hashes ---

    def _get_hash(self, name: str, create: bool = False) -> Optional[dict[str, str]]:
        self._purge_if_expired(name)
        val = self._data.get(name)
        if val is None:
            if not create:
                return None
            val = {}
            self._data[name] = val
        if not isinstance(val, dict):
            raise TypeError(f"Clé {name!r} n'est pas un Hash")
        return val

    def _raw_hset(
        self,
        name: str,
        key: Optional[str] = None,
        value: Any = None,
        mapping: Optional[dict[str, Any]] = None,
    ) -> int:
        h = self._get_hash(name, create=True)
        assert h is not None
        added = 0
        if key is not None:
            if str(key) not in h:
                added += 1
            h[str(key)] = str(value)
        if mapping:
            for k, v in mapping.items():
                if str(k) not in h:
                    added += 1
                h[str(k)] = str(v)
        return added

    def hset(
        self,
        name: str,
        key: Optional[str] = None,
        value: Any = None,
        mapping: Optional[dict[str, Any]] = None,
    ) -> int:
        with self._lock:
            return self._raw_hset(name, key=key, value=value, mapping=mapping)

    def _raw_hget(self, name: str, key: str) -> Optional[str]:
        h = self._get_hash(name, create=False)
        if h is None:
            return None
        return h.get(str(key))

    def hget(self, name: str, key: str) -> Optional[str]:
        with self._lock:
            return self._raw_hget(name, key)

    def _raw_hgetall(self, name: str) -> dict[str, str]:
        h = self._get_hash(name, create=False)
        return dict(h) if h is not None else {}

    def hgetall(self, name: str) -> dict[str, str]:
        with self._lock:
            return self._raw_hgetall(name)

    def _raw_hincrby(self, name: str, key: str, amount: int = 1) -> int:
        h = self._get_hash(name, create=True)
        assert h is not None
        current = int(h.get(str(key), "0"))
        updated = current + int(amount)
        h[str(key)] = str(updated)
        return updated

    def hincrby(self, name: str, key: str, amount: int = 1) -> int:
        with self._lock:
            return self._raw_hincrby(name, key, amount)

    # --- Sorted Sets ---

    def _get_zset(self, name: str, create: bool = False) -> Optional[dict[str, float]]:
        self._purge_if_expired(name)
        val = self._data.get(name)
        if val is None:
            if not create:
                return None
            val = {}
            self._data[name] = val
        if not isinstance(val, dict):
            raise TypeError(f"Clé {name!r} n'est pas un Sorted Set")
        return val

    def _sorted_desc(self, zset: dict[str, float]) -> list[tuple[str, float]]:
        # Même comportement de départage que Redis ZREVRANGE : score décroissant puis nom décroissant
        return sorted(zset.items(), key=lambda item: (item[1], item[0]), reverse=True)

    def _raw_zadd(self, name: str, mapping: dict[str, float]) -> int:
        z = self._get_zset(name, create=True)
        assert z is not None
        added = 0
        for member, score in mapping.items():
            if str(member) not in z:
                added += 1
            z[str(member)] = float(score)
        return added

    def zadd(self, name: str, mapping: dict[str, float]) -> int:
        with self._lock:
            return self._raw_zadd(name, mapping)

    def _raw_zincrby(self, name: str, amount: float, value: str) -> float:
        z = self._get_zset(name, create=True)
        assert z is not None
        member = str(value)
        z[member] = z.get(member, 0.0) + float(amount)
        return z[member]

    def zincrby(self, name: str, amount: float, value: str) -> float:
        with self._lock:
            return self._raw_zincrby(name, amount, value)

    def _raw_zscore(self, name: str, value: str) -> Optional[float]:
        z = self._get_zset(name, create=False)
        if z is None:
            return None
        return z.get(str(value))

    def zscore(self, name: str, value: str) -> Optional[float]:
        with self._lock:
            return self._raw_zscore(name, value)

    def _raw_zrevrank(self, name: str, value: str) -> Optional[int]:
        z = self._get_zset(name, create=False)
        if z is None or str(value) not in z:
            return None
        ordered = self._sorted_desc(z)
        for idx, (member, _) in enumerate(ordered):
            if member == str(value):
                return idx
        return None

    def zrevrank(self, name: str, value: str) -> Optional[int]:
        with self._lock:
            return self._raw_zrevrank(name, value)

    def _raw_zrevrange(
        self,
        name: str,
        start: int,
        end: int,
        withscores: bool = False,
    ) -> list[Any]:
        z = self._get_zset(name, create=False)
        if not z:
            return []
        ordered = self._sorted_desc(z)
        length = len(ordered)
        s = start if start >= 0 else max(0, length + start)
        e = end if end >= 0 else length + end
        if s > e or s >= length or e < 0:
            return []
        sliced = ordered[s : e + 1]
        if withscores:
            return sliced
        return [member for member, _ in sliced]

    def zrevrange(
        self,
        name: str,
        start: int,
        end: int,
        withscores: bool = False,
    ) -> list[Any]:
        with self._lock:
            return self._raw_zrevrange(name, start, end, withscores=withscores)

    def _raw_zcard(self, name: str) -> int:
        z = self._get_zset(name, create=False)
        return len(z) if z else 0

    def zcard(self, name: str) -> int:
        with self._lock:
            return self._raw_zcard(name)

    def _raw_zrem(self, name: str, *values: str) -> int:
        z = self._get_zset(name, create=False)
        if not z:
            return 0
        removed = 0
        for value in values:
            if str(value) in z:
                del z[str(value)]
                removed += 1
        return removed

    def zrem(self, name: str, *values: str) -> int:
        with self._lock:
            return self._raw_zrem(name, *values)

    # --- Lists (historique des parties) ---

    def _get_list(self, name: str, create: bool = False) -> Optional[list[str]]:
        self._purge_if_expired(name)
        val = self._data.get(name)
        if val is None:
            if not create:
                return None
            val = []
            self._data[name] = val
        if not isinstance(val, list):
            raise TypeError(f"Clé {name!r} n'est pas une List")
        return val

    def _raw_lpush(self, name: str, *values: Any) -> int:
        lst = self._get_list(name, create=True)
        assert lst is not None
        for v in values:
            lst.insert(0, str(v))
        return len(lst)

    def lpush(self, name: str, *values: Any) -> int:
        with self._lock:
            return self._raw_lpush(name, *values)

    def _raw_ltrim(self, name: str, start: int, end: int) -> bool:
        lst = self._get_list(name, create=False)
        if lst is None:
            return True
        length = len(lst)
        s = start if start >= 0 else max(0, length + start)
        e = end if end >= 0 else length + end
        if s > e or s >= length or e < 0:
            lst.clear()
        else:
            lst[:] = lst[s : e + 1]
        return True

    def ltrim(self, name: str, start: int, end: int) -> bool:
        with self._lock:
            return self._raw_ltrim(name, start, end)

    def _raw_lrange(self, name: str, start: int, end: int) -> list[str]:
        lst = self._get_list(name, create=False)
        if not lst:
            return []
        length = len(lst)
        s = start if start >= 0 else max(0, length + start)
        e = end if end >= 0 else length + end
        if s > e or s >= length or e < 0:
            return []
        return list(lst[s : e + 1])

    def lrange(self, name: str, start: int, end: int) -> list[str]:
        with self._lock:
            return self._raw_lrange(name, start, end)
