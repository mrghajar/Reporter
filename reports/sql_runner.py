from copy import deepcopy
import re

import sqlparse
from django.db import connections
from django.db.utils import ConnectionHandler, DatabaseError

from .models import DataConnection


class ReportQueryError(Exception):
    pass


PLACEHOLDER = re.compile(r"%\(([a-zA-Z_][a-zA-Z0-9_]*)\)s")


def _normalize_parameters(sql, parameters, vendor):
    if vendor != "sqlite":
        return sql, parameters

    parsed = sqlparse.parse(sql)
    if not parsed:
        return sql, parameters

    replacements = []
    offset = 0
    for token in parsed[0].flatten():
        if token.ttype not in sqlparse.tokens.Literal.String and token.ttype not in sqlparse.tokens.Comment:
            for match in PLACEHOLDER.finditer(token.value):
                replacements.append((offset + match.start(), offset + match.end(), f":{match.group(1)}"))
        offset += len(token.value)

    normalized = sql
    for start, end, replacement in reversed(replacements):
        normalized = normalized[:start] + replacement + normalized[end:]
    return normalized.replace("%", "%%"), parameters


def _placeholder_names(sql):
    names = set()
    for statement in sqlparse.parse(sql):
        for token in statement.flatten():
            if token.ttype in sqlparse.tokens.Literal.String or token.ttype in sqlparse.tokens.Comment:
                continue
            names.update(PLACEHOLDER.findall(token.value))
    return names


def run_report_query(data_connection, sql, parameters, limit=500):
    statements = [statement for statement in sqlparse.split(sql) if statement.strip()]
    if len(statements) != 1:
        raise ReportQueryError("هر گزارش باید فقط یک دستور SQL داشته باشد.")

    statement = sqlparse.parse(statements[0])[0]
    first_token = next(
        (token for token in statement.tokens if not token.is_whitespace and token.ttype not in sqlparse.tokens.Comment),
        None,
    )
    if first_token is None or first_token.normalized.upper() != "SELECT":
        raise ReportQueryError("فقط دستور SELECT مجاز است.")

    expected = _placeholder_names(sql)
    missing = expected - set(parameters)
    if missing:
        raise ReportQueryError("برای همه ورودی‌های SQL مقدار معتبر وارد کنید.")

    config = deepcopy(connections.databases["default"])
    config.update({
        "ENGINE": DataConnection.ENGINE_MAP[data_connection.engine],
        "NAME": data_connection.database,
        "USER": data_connection.username,
        "PASSWORD": data_connection.get_password(),
        "HOST": data_connection.host,
        "PORT": str(data_connection.port or ""),
        "OPTIONS": data_connection.options or {},
        "CONN_MAX_AGE": 0,
    })
    report_connections = ConnectionHandler({"default": config})
    try:
        connection = report_connections["default"]
        if data_connection.engine == DataConnection.SQLITE:
            with connection.cursor() as cursor:
                cursor.execute("PRAGMA query_only = ON")
        query, bound_parameters = _normalize_parameters(sql, parameters, connection.vendor)
        with connection.cursor() as cursor:
            cursor.execute(query, bound_parameters)
            if cursor.description is None:
                raise ReportQueryError("گزارش خروجی جدولی تولید نکرد.")
            columns = [description[0] for description in cursor.description]
            rows = cursor.fetchmany(limit + 1)
            truncated = len(rows) > limit
        return columns, rows[:limit], truncated
    except ReportQueryError:
        raise
    except (DatabaseError, ValueError, KeyError) as exc:
        raise ReportQueryError("اجرای گزارش با خطا روبه‌رو شد؛ اتصال و SQL را بررسی کنید.") from exc
    finally:
        report_connections.close_all()
