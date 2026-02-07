import os


def _get_int(name, default):
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError:
        return default


def _get_bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def _get_list(name, default):
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    if value.strip() == "*":
        return ["*"]
    return [v.strip() for v in value.split(",") if v.strip()]


class Settings:
    def __init__(self):
        self.app_host = os.getenv("MEMORY_APP_HOST", "0.0.0.0")
        self.app_port = _get_int("MEMORY_APP_PORT", 8001)

        self.db_path = os.getenv("MEMORY_DB_PATH", "/data/memory.db")
        self.chroma_path = os.getenv("CHROMA_PATH", "/data/chroma")

        self.chunk_size = _get_int("MEMORY_CHUNK_SIZE", 500)
        self.chunk_overlap = _get_int("MEMORY_CHUNK_OVERLAP", 80)
        self.top_k = _get_int("MEMORY_TOP_K", 5)

        self.enable_markdown_log = _get_bool("ENABLE_MARKDOWN_LOG", False)
        self.markdown_log_dir = os.getenv("MARKDOWN_LOG_DIR", "/data/memory")

        self.ollama_base_url = os.getenv("OLLAMA_BASE_URL", "http://ollama:11434")
        self.ollama_chat_model = os.getenv(
            "OLLAMA_CHAT_MODEL", "qwen2.5:7b-instruct"
        )
        self.ollama_embed_model = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")

        self.summary_enabled = _get_bool("SUMMARY_ENABLED", False)
        self.summary_period = os.getenv("SUMMARY_PERIOD", "weekly")
        self.summary_provider = os.getenv("SUMMARY_PROVIDER", "ollama").strip().lower()
        self.summary_check_interval_seconds = _get_int(
            "SUMMARY_CHECK_INTERVAL_SECONDS", 21600
        )
        self.summary_max_items = _get_int("SUMMARY_MAX_ITEMS", 120)
        self.summary_min_items = _get_int("SUMMARY_MIN_ITEMS", 3)

        self.deepseek_api_key = os.getenv("DEEPSEEK_API_KEY", "")
        self.deepseek_base_url = os.getenv(
            "DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"
        )
        self.deepseek_model = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
        self.deepseek_timeout_seconds = _get_int("DEEPSEEK_TIMEOUT_SECONDS", 120)

        self.openai_api_key = os.getenv("OPENAI_API_KEY", "")
        self.openai_base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
        self.openai_model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

        self.qwen_api_key = os.getenv("QWEN_API_KEY", "")
        self.qwen_base_url = os.getenv(
            "QWEN_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"
        )
        self.qwen_model = os.getenv("QWEN_MODEL", "qwen-plus")

        self.cors_allow_origins = _get_list("CORS_ALLOW_ORIGINS", ["*"])


settings = Settings()
