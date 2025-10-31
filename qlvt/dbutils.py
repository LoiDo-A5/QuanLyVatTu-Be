from django.db import connections
from typing import Any, Dict, List, Optional


def fetch_proc(alias: str, sql: str, params: Optional[List[Any]] = None) -> List[Dict[str, Any]]:
    """
    Execute a stored procedure or SQL function and return rows as list of dicts.

    - sql is typically 'SELECT * FROM sp_name(%s, %s, ...)' so that cur.description is available.
    - params is a list of arguments.
    """
    params = params or []
    with connections[alias].cursor() as cur:
        cur.execute(sql, params)
        cols = [c[0] for c in cur.description] if cur.description else []
        rows = cur.fetchall() if cur.description else []
        return [dict(zip(cols, r)) for r in rows]
