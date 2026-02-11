"""
基于浏览器录音的Streamlit应用
适用于云服务器环境，不需要服务器端的音频设备
"""
import streamlit as st
import os
import time
import json
from datetime import datetime
from typing import Dict, List, Optional, Union, Any, Tuple

from config import config
from logger import logger
from audio_processor import AudioProcessor

# 设置页面配置
st.set_page_config(
    page_title="语音识别与AI交互系统",
    page_icon="🎤",
    layout="wide"
)

# 页面样式（暖色调）
st.markdown(
    """
    <style>
    :root {
      --warm-bg-1: #fff2e4;
      --warm-bg-2: #f9dcc5;
      --warm-bg-3: #f7b787;
      --warm-ink: #3b241e;
      --warm-muted: #7a5648;
      --warm-accent: #ef7f36;
      --warm-accent-2: #c45621;
      --warm-card: rgba(255, 255, 255, 0.86);
      --warm-border: rgba(59, 36, 30, 0.12);
      --warm-shadow: 0 18px 40px rgba(115, 61, 30, 0.22);
    }

    .stApp {
      background:
        radial-gradient(800px 600px at 10% 0%, rgba(239, 127, 54, 0.28), transparent 60%),
        radial-gradient(700px 500px at 90% 20%, rgba(196, 86, 33, 0.25), transparent 55%),
        linear-gradient(140deg, var(--warm-bg-1), var(--warm-bg-2));
      color: var(--warm-ink);
    }

    [data-testid="stSidebar"] {
      background: rgba(255, 255, 255, 0.65);
      border-right: 1px solid var(--warm-border);
      backdrop-filter: blur(10px);
    }

    .warm-card {
      background: var(--warm-card);
      border: 1px solid var(--warm-border);
      border-radius: 18px;
      padding: 18px 18px;
      box-shadow: var(--warm-shadow);
    }

    .warm-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 16px;
    }

    .brand-title {
      font-size: 20px;
      font-weight: 700;
      margin-bottom: 4px;
      color: var(--warm-ink);
    }

    .brand-sub {
      font-size: 12px;
      color: var(--warm-muted);
      line-height: 1.5;
    }

    .stButton > button {
      border-radius: 14px;
      border: none;
      background: linear-gradient(130deg, var(--warm-accent), var(--warm-accent-2));
      color: #fff;
      font-weight: 600;
      box-shadow: 0 12px 24px rgba(239, 127, 54, 0.3);
    }

    .stButton > button[kind="secondary"] {
      background: linear-gradient(130deg, #f4b27a, #d96a2c);
      color: #3b241e;
    }

    .stTextInput > div > div > input,
    .stTextArea textarea {
      border-radius: 12px;
      border: 1px solid rgba(59, 36, 30, 0.2);
      background: rgba(255, 255, 255, 0.9);
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# 创建音频处理器实例
if 'audio_processor' not in st.session_state:
    try:
        # 直接使用配置模块中的API密钥
        # 不传递api_key参数，让AudioProcessor使用config.DASHSCOPE_API_KEY
        st.session_state.audio_processor = AudioProcessor()
        logger.info("音频处理器初始化成功")
    except Exception as e:
        logger.error(f"音频处理器初始化失败: {e}")
        st.error(f"音频处理器初始化失败: {e}")

# 创建状态变量
if 'processing' not in st.session_state:
    st.session_state.processing = False
if 'output_content' not in st.session_state:
    st.session_state.output_content = ""
if 'ai_response' not in st.session_state:
    st.session_state.ai_response = ""
if 'system_prompt' not in st.session_state:
    # 读取system.txt内容
    system_content = "你是一个智能助手，帮助用户分析和处理输入的文本。"
    if os.path.exists('system.txt'):
        try:
            with open('system.txt', 'r', encoding='utf-8') as f:
                system_content = f.read()
            logger.info("成功读取system.txt配置")
        except Exception as e:
            logger.error(f"读取system.txt失败: {e}")
    st.session_state.system_prompt = system_content
if 'selected_file' not in st.session_state:
    st.session_state.selected_file = None
if 'selected_file_content' not in st.session_state:
    st.session_state.selected_file_content = ""
if 'show_calendar' not in st.session_state:
    st.session_state.show_calendar = False
if 'viewing_date' not in st.session_state:
    st.session_state.viewing_date = None
if 'active_tab' not in st.session_state:
    st.session_state.active_tab = "main"
if 'chat_history' not in st.session_state:
    st.session_state.chat_history = []
if 'chat_input' not in st.session_state:
    st.session_state.chat_input = ""
if 'last_audio_id' not in st.session_state:
    st.session_state.last_audio_id = None
if 'chat_histories' not in st.session_state:
    st.session_state.chat_histories = []
if 'pending_record_delete' not in st.session_state:
    st.session_state.pending_record_delete = None
if 'current_chat_archive' not in st.session_state:
    st.session_state.current_chat_archive = None
if 'pending_chat_delete' not in st.session_state:
    st.session_state.pending_chat_delete = None

# 确保必要的目录存在
config.ensure_directories()

def get_chat_archive_name(messages: List[Dict[str, Any]]) -> str:
    if not messages:
        return "对话"
    first_message = messages[0].get("content", "")
    chat_name = first_message[:20] + "..." if len(first_message) > 20 else first_message
    if not chat_name:
        chat_name = "对话"
    return chat_name

def save_chat_archive(messages: List[Dict[str, Any]], file_name: Optional[str]) -> Optional[str]:
    if not messages:
        return None
    now = datetime.now()
    updated_at = now.strftime("%Y-%m-%d %H:%M:%S")
    created_at = updated_at
    file_path = None
    if file_name:
        file_path = os.path.join(config.CHAT_DIR, file_name)
        if os.path.exists(file_path):
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    existing = json.load(f)
                created_at = existing.get("created_at") or existing.get("timestamp") or created_at
            except Exception as e:
                logger.error(f"读取已有对话文件失败: {e}")
    if not file_name:
        file_name = f"chat_{now.strftime('%Y%m%d_%H%M%S')}.json"
        file_path = os.path.join(config.CHAT_DIR, file_name)
    archive = {
        "name": get_chat_archive_name(messages),
        "created_at": created_at,
        "updated_at": updated_at,
        "timestamp": created_at,
        "messages": messages
    }
    try:
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(archive, f, ensure_ascii=False, indent=2)
        logger.info(f"对话已保存到文件: {file_name}")
    except Exception as e:
        logger.error(f"保存对话文件失败: {e}")
        return None
    return file_name

def load_chat_archives() -> List[Dict[str, Any]]:
    archives: List[Dict[str, Any]] = []
    try:
        if os.path.exists(config.CHAT_DIR):
            for filename in os.listdir(config.CHAT_DIR):
                if not filename.endswith(".json"):
                    continue
                file_path = os.path.join(config.CHAT_DIR, filename)
                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    data["file"] = filename
                    archives.append(data)
                except Exception as e:
                    logger.error(f"读取对话文件失败 {filename}: {e}")
    except Exception as e:
        logger.error(f"读取对话目录失败: {e}")
    archives.sort(key=lambda x: x.get("updated_at") or x.get("timestamp", ""), reverse=True)
    return archives

def delete_chat_archive(file_name: Optional[str]) -> None:
    if not file_name:
        return
    file_path = os.path.join(config.CHAT_DIR, file_name)
    try:
        if os.path.exists(file_path):
            os.remove(file_path)
    except Exception as e:
        logger.error(f"删除对话文件失败 {file_path}: {e}")

def delete_record_files(files: Dict[str, str]) -> None:
    for key, directory in (("txt", config.TXT_DIR), ("wav", config.WAV_DIR), ("md", config.MD_DIR)):
        filename = files.get(key)
        if not filename:
            continue
        file_path = os.path.join(directory, filename)
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
        except Exception as e:
            logger.error(f"删除文件失败 {file_path}: {e}")

def render_record_controls():
    st.subheader("🎤 录音控制")
    # 使用audio_recorder组件
    try:
        from audiorecorder import audiorecorder
        
        # 开始录音按钮
        # 尝试初始化录音组件
        try:
            audio = audiorecorder("开始录音", "停止录音", pause_prompt="暂停")
            
            if len(audio) > 0:
                # 显示音频播放器
                st.audio(audio.export().read(), format="audio/wav")
                
                # 添加处理状态标记，防止重复处理
                # 生成音频数据的唯一标识，用于检测是否为新录音
                audio_id = hash(audio.export().read())
                
                # 检查是否已经处理过这个音频
                if not st.session_state.processing and ('last_audio_id' not in st.session_state or st.session_state.last_audio_id != audio_id):
                    st.session_state.processing = True
                    st.session_state.last_audio_id = audio_id
                    
                    # 获取音频字节
                    audio_bytes = audio.export().read()
                    
                    # 显示处理中状态
                    with st.spinner("正在处理音频..."):
                        try:
                            # 处理音频
                            result = st.session_state.audio_processor.process_audio_file(audio_bytes)
                            
                            if result['success']:
                                st.session_state.output_content = result['recognition_text']
                                st.session_state.ai_response = result['ai_response']
                                st.success("处理完成！")
                                logger.info("音频处理成功")
                            else:
                                error_msg = result.get('error', '未知错误')
                                st.error(f"处理失败: {error_msg}")
                                logger.error(f"音频处理失败: {error_msg}")
                        except Exception as e:
                            error_msg = f"处理过程中发生错误: {str(e)}"
                            st.error(error_msg)
                            logger.error(error_msg)
                    
                    st.session_state.processing = False
                    # 延迟rerun，确保状态更新完成
                    time.sleep(0.1)
                    st.rerun()
        except Exception as e:
            error_msg = f"录音组件初始化失败: {e}"
            st.warning(error_msg)
            st.info("请尝试使用文件上传模式")
            logger.warning(error_msg)
    except ImportError:
        st.warning("audiorecorder 未安装，使用文件上传模式")
        logger.info("audiorecorder 未安装，使用文件上传模式")
    
    # 始终显示文件上传选项作为备用方案
    st.divider()
    st.subheader("⬆️ 上传音频文件")
    uploaded_file = st.file_uploader("选择音频文件", type=['wav', 'mp3', 'm4a'], key="audio_upload")
    
    if uploaded_file is not None:
        # 显示音频播放器
        st.audio(uploaded_file, format=f"audio/{uploaded_file.name.split('.')[-1]}")
        
        # 添加处理按钮
        if st.button("处理音频", type="primary", disabled=st.session_state.processing):
            st.session_state.processing = True
            
            # 读取音频字节
            audio_bytes = uploaded_file.read()
            
            # 显示处理中状态
            with st.spinner("正在处理音频..."):
                try:
                    # 如果不是WAV格式，需要转换
                    if not uploaded_file.name.endswith('.wav'):
                        try:
                            from pydub import AudioSegment
                            import io
                            
                            # 根据文件格式选择加载方式
                            file_format = uploaded_file.name.split('.')[-1]
                            audio_segment = AudioSegment.from_file(io.BytesIO(audio_bytes), format=file_format)
                            
                            # 转换为标准格式
                            audio_segment = audio_segment.set_frame_rate(config.AUDIO_SAMPLE_RATE).set_channels(config.AUDIO_CHANNELS)
                            
                            # 导出为WAV
                            wav_io = io.BytesIO()
                            audio_segment.export(wav_io, format='wav')
                            audio_bytes = wav_io.getvalue()
                            logger.info("音频格式转换成功")
                        except Exception as e:
                            error_msg = f"音频转换失败: {e}"
                            st.error(error_msg)
                            logger.error(error_msg)
                            st.session_state.processing = False
                            st.stop()
                    
                    # 处理音频
                    result = st.session_state.audio_processor.process_audio_file(audio_bytes)
                    
                    if result['success']:
                        st.session_state.output_content = result['recognition_text']
                        st.session_state.ai_response = result['ai_response']
                        st.success("处理完成！")
                        logger.info("音频处理成功")
                    else:
                        error_msg = result.get('error', '未知错误')
                        st.error(f"处理失败: {error_msg}")
                        logger.error(f"音频处理失败: {error_msg}")
                except Exception as e:
                    error_msg = f"处理过程中发生错误: {str(e)}"
                    st.error(error_msg)
                    logger.error(error_msg)
            
            st.session_state.processing = False
            st.rerun()

def render_chat_history_panel():
    with st.expander("💬 对话记录", expanded=False):
        # 显示对话历史记录
        if st.session_state.chat_histories:
            st.subheader("对话记录")
            for i, chat in enumerate(st.session_state.chat_histories):
                chat_name = chat.get("name", f"对话 {i+1}")
                if st.button(f"📝 {chat_name}", key=f"load_chat_{i}"):
                    # 加载对话历史
                    st.session_state.chat_history = chat.get("messages", [])
                    st.session_state.active_tab = "chat"
                    st.rerun()
        else:
            st.info("暂无对话记录")

def render_records_panel():
    st.header("📦 记录文件")
    if st.session_state.pending_record_delete:
        pending = st.session_state.pending_record_delete
        st.warning(f"确认删除：{pending.get('label', '该记录')}？此操作不可撤销。")
        col_confirm, col_cancel = st.columns([1, 1])
        with col_confirm:
            if st.button("确认删除", key="confirm_record_delete", type="primary", use_container_width=True):
                delete_record_files(pending.get("files", {}))
                st.session_state.pending_record_delete = None
                st.session_state.selected_file = None
                st.session_state.selected_file_content = ""
                st.session_state.output_content = ""
                st.session_state.ai_response = ""
                st.rerun()
        with col_cancel:
            if st.button("取消", key="cancel_record_delete", use_container_width=True):
                st.session_state.pending_record_delete = None
                st.rerun()
        st.divider()
    # 获取所有文件并按时间戳分组
    def get_merged_files():
        # 提取时间戳
        def extract_timestamp(filename: str) -> Optional[str]:
            # 从文件名中提取时间戳部分
            # 假设文件名格式为：out_20250125_110000.txt
            parts = filename.split('_')
            if len(parts) >= 3:
                timestamp_part = f"{parts[1]}_{parts[2].split('.')[0]}"
                return timestamp_part
            return None
        
        # 读取md文件（AI总结）内容，提取前几个字符作为标题
        def get_file_title(files: Dict[str, str]) -> str:
            try:
                # 优先使用md文件（AI总结）内容
                if 'md' in files:
                    md_file = files['md']
                    with open(f'{config.MD_DIR}/{md_file}', 'r', encoding='utf-8') as f:
                        content = f.read().strip()
                # 如果没有md文件，使用txt文件内容
                elif 'txt' in files:
                    txt_file = files['txt']
                    with open(f'{config.TXT_DIR}/{txt_file}', 'r', encoding='utf-8') as f:
                        content = f.read().strip()
                else:
                    return "无标题"
                
                # 提取标题，限制在六个字以内
                if content:
                    # 移除换行符和多余空格
                    clean_content = ' '.join(content.split())
                    # 截取前六个字
                    title = clean_content[:6]
                    # 如果标题为空，使用默认值
                    if not title:
                        title = "无标题"
                    return title
                return "无标题"
            except Exception as e:
                logger.error(f"获取文件标题失败: {e}")
                return "无标题"
        
        # 获取所有文件
        try:
            txt_files = [f for f in os.listdir(config.TXT_DIR) if f.endswith('.txt')]
            wav_files = [f for f in os.listdir(config.WAV_DIR) if f.endswith('.wav')]
            md_files = [f for f in os.listdir(config.MD_DIR) if f.endswith('.md')]
        except Exception as e:
            logger.error(f"获取文件列表失败: {e}")
            return []
        
        # 按时间戳分组
        timestamp_groups: Dict[str, Dict[str, str]] = {}
        
        # 处理txt文件
        for txt_file in txt_files:
            timestamp = extract_timestamp(txt_file)
            if timestamp:
                if timestamp not in timestamp_groups:
                    timestamp_groups[timestamp] = {}
                timestamp_groups[timestamp]['txt'] = txt_file

        # 处理wav文件
        for wav_file in wav_files:
            timestamp = extract_timestamp(wav_file)
            if timestamp:
                if timestamp not in timestamp_groups:
                    timestamp_groups[timestamp] = {}
                timestamp_groups[timestamp]['wav'] = wav_file

        # 处理md文件
        for md_file in md_files:
            timestamp = extract_timestamp(md_file)
            if timestamp:
                if timestamp not in timestamp_groups:
                    timestamp_groups[timestamp] = {}
                timestamp_groups[timestamp]['md'] = md_file

        # 为每个时间戳组生成标题
        for timestamp, files in timestamp_groups.items():
            # 存储文件标题（优先使用AI总结内容）
            timestamp_groups[timestamp]['title'] = get_file_title(files)
        
        # 转换为列表并排序（时间戳倒序）
        merged_files = []
        for timestamp, files in timestamp_groups.items():
            if 'txt' in files or 'wav' in files or 'md' in files:
                merged_files.append((timestamp, files))
        
        # 按时间戳倒序排序
        merged_files.sort(key=lambda x: x[0], reverse=True)
        
        return merged_files
    
    # 获取合并文件列表
    merged_files = get_merged_files()
    
    if merged_files:
        for timestamp, files in merged_files:
            # 从txt文件中提取文件名前缀作为显示名称
            display_name = f"📦 合并文件_{timestamp}"
            if 'txt' in files:
                txt_filename = files['txt']
                # 提取前缀（最后两个下划线之前的部分）
                parts = txt_filename.split('_')
                if len(parts) >= 3:
                    # 排除最后两个部分（日期和时间）
                    file_prefix = '_'.join(parts[:-2])
                    display_name = f"📦 {file_prefix}"
            elif 'wav' in files:
                wav_filename = files['wav']
                parts = wav_filename.split('_')
                if len(parts) >= 3:
                    file_prefix = '_'.join(parts[:-2])
                    display_name = f"📦 {file_prefix}"
            elif 'md' in files:
                md_filename = files['md']
                parts = md_filename.split('_')
                if len(parts) >= 3:
                    file_prefix = '_'.join(parts[:-2])
                    display_name = f"📦 {file_prefix}"
            
            # 构建合并文件标识，使用与实际文件相同的前缀
            merged_file_id = f"merged_{timestamp}"
            if 'txt' in files:
                txt_filename = files['txt']
                parts = txt_filename.split('_')
                if len(parts) >= 3:
                    file_prefix = '_'.join(parts[:-2])
                    merged_file_id = f"{file_prefix}_{timestamp}"
            
            col_title, col_view, col_delete = st.columns([6, 1, 1])
            with col_title:
                st.markdown(f"**{display_name}**")
            with col_view:
                if st.button("查看", key=f"view_record_{timestamp}", use_container_width=True):
                    # 更新状态，存储合并文件信息
                    st.session_state.selected_file = merged_file_id
                    st.session_state.selected_file_content = files
                    # 清空其他状态
                    st.session_state.output_content = ""
                    st.session_state.ai_response = ""
                    st.session_state.viewing_date = None
                    st.session_state.active_tab = "records"
                    st.rerun()
            with col_delete:
                if st.button("删除", key=f"delete_record_{timestamp}", use_container_width=True):
                    st.session_state.pending_record_delete = {
                        "label": display_name,
                        "files": files
                    }
                    st.rerun()
    else:
        st.info("暂无合并文件")

def render_selected_file_view(return_label: str, return_tab: Optional[str]) -> None:
    # 显示选中的文件内容
    # 检查是否为合并文件（通过检查 selected_file_content 是否为字典且包含文件类型键）
    if isinstance(st.session_state.selected_file_content, dict) and ('txt' in st.session_state.selected_file_content or 'wav' in st.session_state.selected_file_content or 'md' in st.session_state.selected_file_content):
        # 处理合并文件
        merged_files = st.session_state.selected_file_content
        title = merged_files.get('title', st.session_state.selected_file)
        st.header(f"📦 {title}")
        
        # 依次显示音频文件、txt文件、md文件
        # 1. 显示音频文件
        if 'wav' in merged_files:
            st.subheader("🎵 音频文件")
            wav_file = merged_files['wav']
            try:
                with open(f'{config.WAV_DIR}/{wav_file}', 'rb') as f:
                    audio_content = f.read()
                st.audio(audio_content, format="audio/wav")
                
                # 添加下载按钮
                st.download_button(
                    label=f"下载音频 {wav_file}",
                    data=audio_content,
                    file_name=wav_file,
                    mime="audio/wav"
                )
            except Exception as e:
                error_msg = f"无法加载音频文件: {str(e)}"
                st.error(error_msg)
                logger.error(error_msg)
        
        # 2. 显示txt文件（语音识别结果）
        if 'txt' in merged_files:
            st.subheader("📝 语音识别结果")
            txt_file = merged_files['txt']
            try:
                with open(f'{config.TXT_DIR}/{txt_file}', 'r', encoding='utf-8') as f:
                    txt_content = f.read()
                st.text_area("识别文本", txt_content, height=200)
                
                # 添加下载按钮
                st.download_button(
                    label=f"下载识别文本 {txt_file}",
                    data=txt_content,
                    file_name=txt_file,
                    mime="text/plain"
                )
            except Exception as e:
                error_msg = f"无法加载识别文本文件: {str(e)}"
                st.error(error_msg)
                logger.error(error_msg)
        
        # 3. 显示md文件（AI总结）
        if 'md' in merged_files:
            st.subheader("🤖 AI分析结果")
            md_file = merged_files['md']
            try:
                with open(f'{config.MD_DIR}/{md_file}', 'r', encoding='utf-8') as f:
                    md_content = f.read()
                st.markdown(md_content)
                
                # 添加下载按钮
                st.download_button(
                    label=f"下载AI分析 {md_file}",
                    data=md_content,
                    file_name=md_file,
                    mime="text/markdown"
                )
            except Exception as e:
                error_msg = f"无法加载AI分析文件: {str(e)}"
                st.error(error_msg)
                logger.error(error_msg)
    else:
        # 处理单个文件
        st.header(f"📝 {st.session_state.selected_file}")
        
        # 根据文件类型显示内容
        if st.session_state.selected_file.endswith('.md'):
            st.markdown(st.session_state.selected_file_content)
            mime_type = "text/markdown"
        elif st.session_state.selected_file.endswith('.wav'):
            st.audio(st.session_state.selected_file_content, format="audio/wav")
            mime_type = "audio/wav"
        else:
            st.text_area("文件内容", st.session_state.selected_file_content, height=400)
            mime_type = "text/plain"
        
        # 添加下载按钮
        st.download_button(
            label=f"下载 {st.session_state.selected_file}",
            data=st.session_state.selected_file_content,
            file_name=st.session_state.selected_file,
            mime=mime_type
        )
    
    # 添加返回按钮
    if st.button(return_label):
        st.session_state.selected_file = None
        st.session_state.selected_file_content = ""
        if return_tab:
            st.session_state.active_tab = return_tab
        st.rerun()

# 侧边栏配置
with st.sidebar:
    st.markdown(
        """
        <div class="brand-title">CORD 语音记忆助手</div>
        <div class="brand-sub">把语音变成可检索的长期记忆</div>
        """,
        unsafe_allow_html=True,
    )

    nav_items = [
        ("主界面", "main"),
        ("录音", "record"),
        ("聊天", "chat"),
        ("日历", "calendar"),
        ("记录文件", "records"),
    ]

    for label, tab_key in nav_items:
        is_active = st.session_state.active_tab == tab_key
        if st.button(label, key=f"nav_{tab_key}", use_container_width=True, type="primary" if is_active else "secondary", disabled=is_active):
            st.session_state.active_tab = tab_key
            st.session_state.viewing_date = None
            st.session_state.selected_file = None
            st.session_state.selected_file_content = ""
            st.session_state.show_calendar = tab_key == "calendar"
            st.rerun()

# 主界面
if st.session_state.processing:
    st.info("⏳ 正在处理音频，请稍候...")
elif st.session_state.active_tab == "chat":
    # AI 对话界面
    st.header("💬 AI 对话")
    
    # 对话控制按钮
    col1, col2, col3 = st.columns([1, 1, 1])
    with col1:
        if st.button("返回主界面", key="back_to_main", use_container_width=True):
            if st.session_state.chat_history:
                archive_file = save_chat_archive(
                    st.session_state.chat_history.copy(),
                    st.session_state.current_chat_archive
                )
                if archive_file:
                    st.session_state.current_chat_archive = archive_file
            st.session_state.active_tab = "main"
            st.rerun()
    
    with col2:
        if st.button("开启新对话", key="new_chat", use_container_width=True):
            if st.session_state.chat_history:
                archive_file = save_chat_archive(
                    st.session_state.chat_history.copy(),
                    st.session_state.current_chat_archive
                )
                if archive_file:
                    st.session_state.current_chat_archive = archive_file
            st.session_state.chat_history = []
            st.session_state.current_chat_archive = None
            st.rerun()

    with col3:
        if st.button("保存对话", key="save_chat", use_container_width=True):
            if st.session_state.chat_history:
                archive_file = save_chat_archive(
                    st.session_state.chat_history.copy(),
                    st.session_state.current_chat_archive
                )
                if archive_file:
                    st.session_state.current_chat_archive = archive_file
                st.success("对话已存档")
            else:
                st.info("当前没有可保存的对话")

    with st.expander("🗂 对话存档", expanded=False):
        if st.session_state.pending_chat_delete:
            pending = st.session_state.pending_chat_delete
            st.warning(f"确认删除对话存档：{pending.get('label', '该对话')}？此操作不可撤销。")
            col_confirm, col_cancel = st.columns([1, 1])
            with col_confirm:
                if st.button("确认删除", key="confirm_chat_delete", type="primary", use_container_width=True):
                    delete_chat_archive(pending.get("file"))
                    if st.session_state.current_chat_archive == pending.get("file"):
                        st.session_state.current_chat_archive = None
                        st.session_state.chat_history = []
                    st.session_state.pending_chat_delete = None
                    st.rerun()
            with col_cancel:
                if st.button("取消", key="cancel_chat_delete", use_container_width=True):
                    st.session_state.pending_chat_delete = None
                    st.rerun()
            st.divider()

        archives = load_chat_archives()
        if archives:
            for idx, chat in enumerate(archives):
                chat_name = chat.get("name", f"对话 {idx+1}")
                timestamp = chat.get("updated_at") or chat.get("timestamp", "")
                col_a, col_b, col_c = st.columns([6, 1, 1])
                with col_a:
                    st.markdown(f"**{chat_name}**  \n{timestamp}")
                with col_b:
                    if st.button("加载", key=f"load_chat_archive_{idx}", use_container_width=True):
                        st.session_state.chat_history = chat.get("messages", [])
                        st.session_state.current_chat_archive = chat.get("file")
                        st.rerun()
                with col_c:
                    if st.button("删除", key=f"delete_chat_archive_{idx}", use_container_width=True):
                        st.session_state.pending_chat_delete = {
                            "label": chat_name,
                            "file": chat.get("file")
                        }
                        st.rerun()
        else:
            st.info("暂无存档对话")
    
    # 显示对话历史
    for message in st.session_state.chat_history:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
    
    # 聊天输入
    chat_input = st.chat_input("请输入你的问题...")
    
    if chat_input:
        # 添加用户消息到历史
        st.session_state.chat_history.append({"role": "user", "content": chat_input})
        
        # 显示用户消息
        with st.chat_message("user"):
            st.markdown(chat_input)
        
        # 显示 AI 思考中状态
        with st.chat_message("assistant"):
            with st.spinner("AI 正在思考..."):
                try:
                    import requests
                    
                    chat_service_url = os.getenv("CHAT_SERVICE_URL", "http://localhost:8004")
                    user_id = config.DEFAULT_USER_ID
                    
                    # 构建请求数据
                    chat_data = {
                        "user_id": user_id,
                        "question": chat_input,
                        "debug": False
                    }
                    
                    # 发送请求到聊天服务
                    response = requests.post(
                        f"{chat_service_url}/chat",
                        json=chat_data,
                        timeout=60
                    )
                    
                    if response.status_code == 200:
                        ai_response = response.json().get("answer", "")
                        logger.info("聊天服务请求成功")
                    else:
                        ai_response = f"抱歉，对话服务暂时不可用: {response.status_code}"
                        logger.error(f"聊天服务请求失败: {response.status_code}")
                        
                except Exception as e:
                    error_msg = f"抱歉，发生错误: {str(e)}"
                    ai_response = error_msg
                    logger.error(error_msg)
                
                # 显示 AI 回复
                st.markdown(ai_response)
                
                # 添加 AI 回复到历史
                st.session_state.chat_history.append({"role": "assistant", "content": ai_response})
elif st.session_state.active_tab == "records":
    if st.session_state.selected_file:
        render_selected_file_view("返回记录文件", "records")
    else:
        render_records_panel()
elif st.session_state.show_calendar:
    # 日历界面
    st.header("📅 日历")
    
    # 获取所有文件的日期和数量
    def get_file_stats() -> Dict[str, int]:
        date_stats: Dict[str, int] = {}
        # 检查TXT文件
        try:
            if os.path.exists(config.TXT_DIR):
                for file in os.listdir(config.TXT_DIR):
                    if file.endswith('.txt'):
                        try:
                            parts = file.split('_')
                            for part in parts:
                                if len(part) == 8 and part.isdigit():
                                    date_str = part
                                    if date_str not in date_stats:
                                        date_stats[date_str] = 0
                                    date_stats[date_str] += 1
                                    break
                        except Exception as e:
                            logger.error(f"解析文件名失败: {e}")
        except Exception as e:
            logger.error(f"获取文件统计失败: {e}")
        return date_stats
    
    file_stats = get_file_stats()
    
    # 生成月历
    import datetime
    
    # 获取当前日期或选中的月份
    if 'current_month' not in st.session_state:
        st.session_state.current_month = datetime.datetime.now()
    
    # 月份导航
    col1, col2, col3 = st.columns([1, 2, 1])
    with col1:
        if st.button("← 上个月", key="prev_month", use_container_width=True):
            st.session_state.current_month = st.session_state.current_month.replace(day=1) - datetime.timedelta(days=1)
            st.rerun()
    with col2:
        st.subheader(f"{st.session_state.current_month.year}年{st.session_state.current_month.month}月")
    with col3:
        if st.button("下个月 →", key="next_month", use_container_width=True):
            if st.session_state.current_month.month == 12:
                next_month = st.session_state.current_month.replace(year=st.session_state.current_month.year + 1, month=1, day=1)
            else:
                next_month = st.session_state.current_month.replace(month=st.session_state.current_month.month + 1, day=1)
            st.session_state.current_month = next_month
            st.rerun()
    
    # 生成月份的日历
    year = st.session_state.current_month.year
    month = st.session_state.current_month.month
    
    # 获取月份第一天是星期几
    first_day = datetime.datetime(year, month, 1)
    first_day_weekday = first_day.weekday()
    
    # 获取月份的天数
    if month == 12:
        last_day = datetime.datetime(year + 1, 1, 1) - datetime.timedelta(days=1)
    else:
        last_day = datetime.datetime(year, month + 1, 1) - datetime.timedelta(days=1)
    days_in_month = last_day.day
    
    # 创建日历网格
    st.write("")
    
    # 星期标题
    weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    cols = st.columns(7)
    for i, day in enumerate(weekdays):
        cols[i].markdown(f"**{day}**")
    
    # 填充日历
    day_num = 1
    week_num = 0
    
    while day_num <= days_in_month:
        cols = st.columns(7)
        
        # 填充第一周的空白
        if week_num == 0:
            for i in range(first_day_weekday):
                cols[i].write("")
        
        # 填充日期
        start_col = first_day_weekday if week_num == 0 else 0
        for i in range(start_col, 7):
            if day_num > days_in_month:
                break
            
            # 构建日期字符串
            date_str = f"{year}{month:02d}{day_num:02d}"
            
            # 获取当天的文件数量
            file_count = file_stats.get(date_str, 0)
            
            # 日期按钮
            button_label = f"{day_num}"
            if file_count > 0:
                button_label += f"({file_count}次)"
            
            if cols[i].button(button_label, key=f"cal_{date_str}", use_container_width=True, type="primary" if file_count > 0 else "secondary"):
                st.session_state.viewing_date = date_str
                st.session_state.show_calendar = False
                st.rerun()
            
            day_num += 1
        week_num += 1
    
    # 返回按钮
    if st.button("返回主界面", key="back_from_calendar", use_container_width=True):
        st.session_state.show_calendar = False
        st.session_state.active_tab = "main"
        st.rerun()

elif st.session_state.viewing_date:
    # 显示特定日期的文件
    viewing_date = st.session_state.viewing_date
    year = viewing_date[:4]
    month = viewing_date[4:6]
    day = viewing_date[6:8]
    
    st.header(f"📁 {year}年{month}月{day}日的文件")
    
    # 返回日历按钮
    if st.button("返回日历", key="back_to_calendar", type="secondary"):
        st.session_state.viewing_date = None
        st.session_state.show_calendar = True
        st.session_state.active_tab = "calendar"
        st.rerun()
    
    # 获取选中日期的文件
    def get_files_by_date(date_str: str) -> Tuple[List[str], List[str], List[str]]:
        txt_files: List[str] = []
        wav_files: List[str] = []
        md_files: List[str] = []
        
        try:
            if os.path.exists(config.TXT_DIR):
                for file in os.listdir(config.TXT_DIR):
                    if file.endswith('.txt') and date_str in file:
                        txt_files.append(file)
            
            if os.path.exists(config.WAV_DIR):
                for file in os.listdir(config.WAV_DIR):
                    if file.endswith('.wav') and date_str in file:
                        wav_files.append(file)
            
            if os.path.exists(config.MD_DIR):
                for file in os.listdir(config.MD_DIR):
                    if file.endswith('.md') and date_str in file:
                        md_files.append(file)
        except Exception as e:
            logger.error(f"获取文件列表失败: {e}")
        
        return txt_files, wav_files, md_files
    
    txt_files, wav_files, md_files = get_files_by_date(viewing_date)
    
    # 显示文件
    if txt_files or wav_files or md_files:
        if txt_files:
            st.subheader("📝 语音识别文件")
            for file in txt_files:
                col1, col2 = st.columns([3, 1])
                with col1:
                    st.markdown(f"**{file}**")
                with col2:
                    if st.button("查看", key=f"view_txt_{file}", type="primary", use_container_width=True):
                        try:
                            with open(f'{config.TXT_DIR}/{file}', 'r', encoding='utf-8') as f:
                                content = f.read()
                            st.session_state.selected_file = file
                            st.session_state.selected_file_content = content
                            st.session_state.viewing_date = None
                            st.session_state.active_tab = "calendar"
                            st.rerun()
                        except Exception as e:
                            error_msg = f"读取文件失败: {str(e)}"
                            st.error(error_msg)
                            logger.error(error_msg)
        
        if wav_files:
            st.subheader("🎵 音频文件")
            for file in wav_files:
                col1, col2 = st.columns([3, 1])
                with col1:
                    st.markdown(f"**{file}**")
                with col2:
                    if st.button("查看", key=f"view_wav_{file}", type="primary", use_container_width=True):
                        try:
                            with open(f'{config.WAV_DIR}/{file}', 'rb') as f:
                                audio_content = f.read()
                            st.session_state.selected_file = file
                            st.session_state.selected_file_content = audio_content
                            st.session_state.viewing_date = None
                            st.session_state.active_tab = "calendar"
                            st.rerun()
                        except Exception as e:
                            error_msg = f"读取文件失败: {str(e)}"
                            st.error(error_msg)
                            logger.error(error_msg)
        
        if md_files:
            st.subheader("🤖 AI总结文件")
            for file in md_files:
                col1, col2 = st.columns([3, 1])
                with col1:
                    st.markdown(f"**{file}**")
                with col2:
                    if st.button("查看", key=f"view_md_{file}", type="primary", use_container_width=True):
                        try:
                            with open(f'{config.MD_DIR}/{file}', 'r', encoding='utf-8') as f:
                                content = f.read()
                            st.session_state.selected_file = file
                            st.session_state.selected_file_content = content
                            st.session_state.viewing_date = None
                            st.session_state.active_tab = "calendar"
                            st.rerun()
                        except Exception as e:
                            error_msg = f"读取文件失败: {str(e)}"
                            st.error(error_msg)
                            logger.error(error_msg)
    else:
        st.info("该日期暂无文件")

elif st.session_state.selected_file:
    if st.session_state.active_tab == "calendar":
        render_selected_file_view("返回日历", "calendar")
    elif st.session_state.active_tab == "records":
        render_selected_file_view("返回记录文件", "records")
    else:
        render_selected_file_view("返回主界面", "main")

elif st.session_state.active_tab == "record":
    st.header("🎙️ 录音界面")
    st.info("请在下方选择直接录音、上传音频文件或输入文本")
    render_record_controls()

    st.subheader("✍️ 直接输入文字")
    manual_text = st.text_area("直接输入文本", key="manual_text_input")
    if st.button("处理文本", type="primary", disabled=st.session_state.processing, key="process_text_btn"):
        if not manual_text.strip():
            st.warning("请输入文本后再提交")
        else:
            st.session_state.processing = True
            with st.spinner("正在处理文本..."):
                try:
                    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                    temp_output_file_path = f'{config.TXT_DIR}/out_{timestamp}.txt'
                    temp_cord_file_path = f'{config.MD_DIR}/cord_{timestamp}.md'
                    temp_audio_file_path = f'{config.WAV_DIR}/audio_{timestamp}.wav'
                    
                    with open(temp_output_file_path, 'w', encoding='utf-8') as f:
                        f.write(manual_text)
                    
                    # 写入记忆服务
                    try:
                        import requests
                        ingest_data = {
                            "user_id": config.DEFAULT_USER_ID,
                            "text": manual_text,
                            "source": "audio_recognition",
                            "timestamp": timestamp
                        }
                        response = requests.post(
                            f"{config.MEMORY_SERVICE_URL}/memory/ingest",
                            json=ingest_data,
                            timeout=30
                        )
                        if response.status_code == 200:
                            logger.info("转录文本已成功写入记忆服务")
                        else:
                            logger.error(f"写入记忆服务失败: {response.status_code} - {response.text}")
                    except Exception as e:
                        logger.error(f"调用记忆服务时出错: {e}")
                    
                    ai_response = st.session_state.audio_processor._generate_ai_response(
                        manual_text, temp_cord_file_path
                    )
                    st.session_state.audio_processor._rename_files_with_ai(
                        manual_text,
                        timestamp,
                        temp_output_file_path,
                        temp_cord_file_path,
                        temp_audio_file_path
                    )
                    
                    st.session_state.output_content = manual_text
                    st.session_state.ai_response = ai_response
                    st.success("处理完成！")
                except Exception as e:
                    error_msg = f"处理过程中发生错误: {str(e)}"
                    st.error(error_msg)
                    logger.error(error_msg)
            st.session_state.processing = False
            st.rerun()

    if st.session_state.output_content or st.session_state.ai_response:
        st.divider()
        st.header("📊 处理结果")
        
        if st.session_state.output_content:
            st.subheader("📝 语音识别结果")
            st.text_area("识别文本", st.session_state.output_content, height=200)
        
        if st.session_state.ai_response:
            st.subheader("🤖 AI分析结果")
            st.markdown(st.session_state.ai_response)
else:
    # 主界面
    st.header("🎤 语音识别与AI交互系统")
    st.info("请在左侧切换到录音界面开始使用")
    
    # 显示系统功能介绍
    st.markdown("""
        ### 🌟 系统功能
        - **浏览器录音**：直接在浏览器中录音，无需服务器音频设备
        - **文件上传**：支持上传 WAV、MP3、M4A 等格式的音频文件
        - **语音识别**：将音频转换为文本
        - **AI 分析**：对识别的文本进行智能分析
        - **文件管理**：保存和管理所有录音和分析结果
        - **历史记录**：通过日历查看历史文件

        ### 📋 使用流程
        1. 在左侧切换到“录音界面”
        2. 选择直接录音 / 上传音频 / 输入文本
        3. 系统自动进行语音识别和AI分析
        4. 在录音界面下方查看处理结果
        5. 在“记录文件界面”查看历史文件
        
        ### ☁️ 云服务器优化
        - ✅ 不依赖服务器音频设备（无需麦克风）
        - ✅ 所有音频在浏览器端捕获
        - ✅ 支持多种音频格式
        - ✅ 适用于各种云部署环境
        """)
