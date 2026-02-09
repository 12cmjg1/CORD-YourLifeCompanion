import os
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()


def _get_int(name, default):
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError:
        return default


def _get_list(name, default):
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    if value.strip() == "*":
        return ["*"]
    return [v.strip() for v in value.split(",") if v.strip()]


class Settings:
    def __init__(self):
        self.app_host = os.getenv("CHAT_APP_HOST", "0.0.0.0")
        self.app_port = _get_int("CHAT_APP_PORT", 8002)
        self.top_k = _get_int("MEMORY_TOP_K", 5)

        self.memory_service_url = os.getenv(
            "MEMORY_SERVICE_URL", "http://localhost:8003"
        )

        self.chat_provider = os.getenv("CHAT_PROVIDER", "deepseek").strip().lower()

        self.deepseek_api_key = os.getenv("DEEPSEEK_API_KEY", "")
        self.deepseek_base_url = os.getenv(
            "DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"
        )
        self.deepseek_model = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
        self.deepseek_timeout_seconds = _get_int("DEEPSEEK_TIMEOUT_SECONDS", 120)

        self.qwen_api_key = os.getenv("QWEN_API_KEY", "")
        self.qwen_base_url = os.getenv(
            "QWEN_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"
        )
        self.qwen_model = os.getenv("QWEN_MODEL", "qwen-plus")

        self.cors_allow_origins = _get_list("CORS_ALLOW_ORIGINS", ["*"])


settings = Settings()
