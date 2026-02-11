"""
配置管理模块
集中管理所有配置信息，包括路径、API密钥、服务URL等
"""
import os
from typing import Optional

# 加载.env文件
from dotenv import load_dotenv
load_dotenv()  # 加载.env文件中的环境变量

class Config:
    """配置类"""
    # 项目根目录
    PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
    
    # 数据目录
    DATA_DIR = os.path.join(PROJECT_ROOT, "data")
    TXT_DIR = os.path.join(DATA_DIR, "TXT")
    WAV_DIR = os.path.join(DATA_DIR, "WAV")
    MD_DIR = os.path.join(DATA_DIR, "MD")
    CHAT_DIR = os.path.join(DATA_DIR, "CHAT")
    
    # API密钥
    DASHSCOPE_KEY = os.getenv("DASHSCOPE_KEY")
    DEEPSEEK_KEY = os.getenv("DEEPSEEK_KEY")
    
    # 服务URL
    MEMORY_SERVICE_URL = os.getenv("MEMORY_SERVICE_URL", "http://localhost:8001")
    CHAT_SERVICE_URL = os.getenv("CHAT_SERVICE_URL", "http://localhost:8004")
    
    # 音频处理配置
    AUDIO_SAMPLE_RATE = 16000
    AUDIO_CHANNELS = 1
    AUDIO_SAMPLE_WIDTH = 2
    
    # 日志配置
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    LOG_FILE = os.getenv("LOG_FILE", os.path.join(PROJECT_ROOT, "app.log"))
    
    # 默认用户ID
    DEFAULT_USER_ID = "default_user"
    
    @classmethod
    def ensure_directories(cls) -> None:
        """确保必要的目录存在"""
        for directory in [cls.DATA_DIR, cls.TXT_DIR, cls.WAV_DIR, cls.MD_DIR, cls.CHAT_DIR]:
            os.makedirs(directory, exist_ok=True)

# 创建配置实例
config = Config()
