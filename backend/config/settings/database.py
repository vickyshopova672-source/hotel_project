"""Database configuration built from environment variables.

The rest of the code base must never depend on which engine is used.
Supported engines: ``mysql`` (default) and ``postgresql``; ``sqlite`` is
allowed only for quick local experiments and is never used in production.
"""

from typing import Any

import environ

ENGINES = {
    "mysql": "django.db.backends.mysql",
    "postgresql": "django.db.backends.postgresql",
    "sqlite": "django.db.backends.sqlite3",
}


def build_databases(env: environ.Env, base_dir) -> dict[str, Any]:
    engine_key = env("DB_ENGINE", default="mysql").lower()
    if engine_key not in ENGINES:
        raise ValueError(f"Unsupported DB_ENGINE '{engine_key}'. Use one of: {', '.join(ENGINES)}")

    if engine_key == "sqlite":
        return {
            "default": {
                "ENGINE": ENGINES["sqlite"],
                "NAME": base_dir / env("DB_NAME", default="db.sqlite3"),
            }
        }

    default_port = "3306" if engine_key == "mysql" else "5432"
    db: dict[str, Any] = {
        "ENGINE": ENGINES[engine_key],
        "NAME": env("DB_NAME", default="hotel"),
        "USER": env("DB_USER", default="hotel"),
        "PASSWORD": env("DB_PASSWORD", default=""),
        "HOST": env("DB_HOST", default="127.0.0.1"),
        "PORT": env("DB_PORT", default=default_port),
        "CONN_MAX_AGE": env.int("DB_CONN_MAX_AGE", default=60),
        "CONN_HEALTH_CHECKS": True,
        "ATOMIC_REQUESTS": False,
        "TEST": {"NAME": env("DB_TEST_NAME", default=None)},
    }

    if engine_key == "mysql":
        db["OPTIONS"] = {
            "charset": "utf8mb4",
            "init_command": (
                "SET sql_mode='STRICT_TRANS_TABLES,NO_ZERO_DATE,NO_ZERO_IN_DATE,ERROR_FOR_DIVISION_BY_ZERO'"
            ),
            "isolation_level": "read committed",
        }
        db["TEST"].update({"CHARSET": "utf8mb4", "COLLATION": "utf8mb4_unicode_ci"})

    return {"default": db}
