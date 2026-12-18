"""Entry point for the Portfolio Performance MCP server.

Starts only the MCP server (no web UI). The transport can be selected via
`MCP_TRANSPORT` (`stdio` | `streamable-http` | `sse`, default
`streamable-http`).
"""
import logging
import uvicorn

from src.config import settings

SUPPORTED_TRANSPORTS = {"stdio", "sse", "streamable-http"}

_log_level_name = settings.LOG_LEVEL.strip().upper()
_log_level = getattr(logging, _log_level_name, None)
if not isinstance(_log_level, int):
    _log_level = logging.INFO
    _log_level_name = "INFO"

logging.basicConfig(
    level=_log_level,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


class _ClosedSseStreamFilter(logging.Filter):
    """Demotes the SDK's "Error in standalone SSE writer" for closed streams.

    The MCP SDK logs a full traceback (ERROR) whenever a client's standalone
    GET/SSE stream is closed while the writer is still waiting for messages,
    e.g. when a client disconnects or ends its session (DELETE). That is a
    normal disconnect, not an error. Such records are logged at DEBUG instead.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        if record.levelno >= logging.ERROR and record.exc_info:
            exc = record.exc_info[1]
            if type(exc).__name__ in ("ClosedResourceError", "BrokenResourceError") \
                    and "standalone SSE" in record.getMessage():
                if logger.isEnabledFor(logging.DEBUG):
                    logger.debug(f"Client closed standalone SSE stream ({type(exc).__name__})")
                return False
        return True


logging.getLogger("mcp.server.streamable_http").addFilter(_ClosedSseStreamFilter())


def _source_desc() -> str:
    if settings.PP_PORTFOLIOS_CONFIG:
        return f"config {settings.PP_PORTFOLIOS_CONFIG}"
    return settings.PP_FILE_PATH or "<not set>"


def main() -> None:
    from src.mcp_server import app, build_mcp_asgi_app

    transport = settings.MCP_TRANSPORT.strip().lower()
    if transport not in SUPPORTED_TRANSPORTS:
        logger.warning(
            f"Unsupported MCP_TRANSPORT '{settings.MCP_TRANSPORT}', "
            f"using 'streamable-http'"
        )
        transport = "streamable-http"

    if not settings.PP_FILE_PATH and not settings.PP_PORTFOLIOS_CONFIG:
        logger.warning(
            "Neither PP_PORTFOLIOS_CONFIG nor PP_FILE_PATH is set – "
            "tools will only return data once configured."
        )

    if (
        transport != "stdio"
        and settings.MCP_REQUIRE_AUTH
        and not settings.MCP_AUTH_TOKEN.strip()
    ):
        raise SystemExit(
            "MCP_REQUIRE_AUTH is enabled, but MCP_AUTH_TOKEN is not set. "
            "Server startup aborted to prevent unprotected public access. "
            "Please set MCP_AUTH_TOKEN."
        )

    if transport == "stdio":
        logger.info(
            f"Starting MCP server (transport=stdio, "
            f"source={_source_desc()})"
        )
        app.run(transport="stdio")
        return

    logger.info(
        f"Starting MCP server on {settings.MCP_SERVER_HOST}:{settings.MCP_SERVER_PORT} "
        f"(transport={transport}, source={_source_desc()})"
    )
    uvicorn.run(
        build_mcp_asgi_app(transport),
        host=settings.MCP_SERVER_HOST,
        port=settings.MCP_SERVER_PORT,
        log_level=_log_level_name.lower(),
    )


if __name__ == "__main__":
    main()
