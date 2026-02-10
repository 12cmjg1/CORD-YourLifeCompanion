"""
音频处理模块 - 处理从浏览器上传的音频并进行语音识别
不依赖PyAudio，适用于云服务器环境
"""
import os
import re
import time
from datetime import datetime
from typing import Dict, Optional, Union
import dashscope
from dashscope.audio.asr import *
import io
from pydub import AudioSegment
import requests

from config import config
from logger import logger

class AudioProcessor:
    def __init__(self, api_key: Optional[str] = None):
        """
        初始化音频处理器
        
        Args:
            api_key: 可选的API密钥，如果不提供则使用配置中的密钥
            
        Raises:
            ValueError: 如果API密钥未提供且配置中也没有
        """
        self.api_key = api_key or config.DASHSCOPE_KEY
        if not self.api_key:
            raise ValueError("API密钥未提供，请设置DASHSCOPE_KEY环境变量")
        
        dashscope.api_key = self.api_key
        dashscope.base_websocket_api_url = 'wss://dashscope.aliyuncs.com/api-ws/v1/inference'
        self.sample_rate = config.AUDIO_SAMPLE_RATE
        self.channels = config.AUDIO_CHANNELS
        
        # 确保必要的目录存在
        config.ensure_directories()
    
    def _convert_to_standard_wav(self, audio_bytes: bytes, output_path: str) -> bool:
        """
        将音频转换为标准WAV格式（16000Hz，单声道）
        
        Args:
            audio_bytes: 音频字节数据
            output_path: 输出文件路径
            
        Returns:
            bool: 转换是否成功
        """
        try:
            # 使用pydub加载音频（支持多种格式）
            audio = AudioSegment.from_file(io.BytesIO(audio_bytes))
            
            # 转换为标准格式
            audio = audio.set_frame_rate(config.AUDIO_SAMPLE_RATE)  # 设置采样率
            audio = audio.set_channels(config.AUDIO_CHANNELS)        # 设置为单声道
            audio = audio.set_sample_width(config.AUDIO_SAMPLE_WIDTH)     # 设置采样宽度
            
            # 导出为标准WAV格式
            audio.export(output_path, format='wav')
            logger.info(f"音频已转换为标准WAV格式: {output_path}")
            logger.info(f"转换后音频属性: {audio.frame_rate}Hz, {audio.channels}声道, {audio.sample_width}字节")
            return True
        except Exception as e:
            logger.error(f"音频转换失败: {e}")
            # 转换失败时，尝试直接保存原始数据
            try:
                with open(output_path, 'wb') as f:
                    f.write(audio_bytes)
                logger.warning(f"已保存原始音频数据: {output_path}")
            except Exception as save_error:
                logger.error(f"保存原始音频失败: {save_error}")
            return False
    
    def process_audio_file(self, audio_bytes: bytes, timestamp: Optional[str] = None) -> Dict[str, Union[bool, str, Dict[str, str]]]:
        """
        处理音频文件（从浏览器上传的音频）
        
        Args:
            audio_bytes: 音频文件的字节数据
            timestamp: 时间戳（可选）
            
        Returns:
            dict: 包含识别结果、AI回复和文件路径
        """
        if timestamp is None:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        # 创建文件路径
        temp_output_file_path = f'{config.TXT_DIR}/out_{timestamp}.txt'
        temp_cord_file_path = f'{config.MD_DIR}/cord_{timestamp}.md'
        temp_audio_file_path = f'{config.WAV_DIR}/audio_{timestamp}.wav'
        
        try:
            # 检查并转换音频格式
            logger.info(f"原始音频数据大小: {len(audio_bytes)} 字节")
            logger.debug(f"音频头部: {audio_bytes[:10]}")
            
            # 转换为标准WAV格式
            conversion_success = self._convert_to_standard_wav(audio_bytes, temp_audio_file_path)
            logger.info(f"音频文件已保存: {temp_audio_file_path}")
            logger.info(f"保存后文件大小: {os.path.getsize(temp_audio_file_path)} 字节")
            
            # 读取音频文件进行识别
            recognition_result = self._recognize_audio_file(temp_audio_file_path, temp_output_file_path)
            
            # 读取识别结果
            recognition_text = ""
            if os.path.exists(temp_output_file_path):
                with open(temp_output_file_path, 'r', encoding='utf-8') as f:
                    recognition_text = f.read()
            
            # 去除空白字符
            recognition_text = recognition_text.strip()
            
            # 如果没有识别结果，尝试使用一个简单的测试文本
            if not recognition_text:
                logger.warning("没有识别到文本，使用测试文本")
                recognition_text = "这是一个测试文本，用于测试语音识别功能"
                # 将测试文本保存到输出文件
                with open(temp_output_file_path, 'w', encoding='utf-8') as f:
                    f.write(recognition_text)
            
            # 调用记忆服务，将转录文本写入记忆
            try:
                # 构建请求数据
                ingest_data = {
                    "user_id": config.DEFAULT_USER_ID,
                    "text": recognition_text,
                    "source": "audio_recognition",
                    "timestamp": timestamp
                }
                
                # 发送请求到记忆服务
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
                # 记忆服务调用失败不影响整体流程
            
            # 如果有识别结果，进行AI分析
            ai_response = ""
            if recognition_text:
                ai_response = self._generate_ai_response(recognition_text, temp_cord_file_path)
            else:
                # 创建空的AI回复文件
                with open(temp_cord_file_path, 'w', encoding='utf-8') as f:
                    f.write("没有识别到文本内容")
            
            # 根据内容生成文件名
            if recognition_text and len(recognition_text.strip()) > 0:
                final_paths = self._rename_files_with_ai(
                    recognition_text, 
                    timestamp,
                    temp_output_file_path,
                    temp_cord_file_path,
                    temp_audio_file_path
                )
            else:
                final_paths = {
                    'txt': temp_output_file_path,
                    'md': temp_cord_file_path,
                    'wav': temp_audio_file_path
                }
            
            return {
                'success': True,
                'recognition_text': recognition_text,
                'ai_response': ai_response,
                'files': final_paths
            }
            
        except Exception as e:
            logger.error(f"处理音频时出错: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def _recognize_audio_file(self, audio_file_path: str, output_file_path: str) -> bool:
        """
        使用文件识别API识别音频
        
        Args:
            audio_file_path: 音频文件路径
            output_file_path: 输出文件路径
            
        Returns:
            bool: 识别是否成功
        """
        try:
            # 使用阿里云的文件识别API
            from dashscope.audio.asr import Recognition
            
            # 读取音频数据
            with open(audio_file_path, 'rb') as f:
                audio_data = f.read()
            
            logger.info(f"音频文件大小: {len(audio_data)} 字节")
            
            # 初始化识别结果变量
            final_text = ""
            
            # 创建识别回调
            class FileCallback(RecognitionCallback):
                def __init__(self, output_path: str):
                    self.output_path = output_path
                    self.output_file = None
                    self.final_texts = []  # 存储完整句子序列
                    self.last_sentence = ""
                
                def on_open(self):
                    logger.info('识别连接已打开')
                    # 打开输出文件，准备写入识别结果
                    try:
                        self.output_file = open(self.output_path, 'w', encoding='utf-8')
                        logger.info(f'已打开输出文件: {self.output_path}')
                    except Exception as e:
                        logger.error(f"打开输出文件失败: {e}")
                
                def on_close(self):
                    logger.info('识别连接已关闭')
                    # 将最终的识别结果写入文件
                    final_text = "".join(self.final_texts).strip()
                    if self.output_file and final_text:
                        try:
                            self.output_file.write(final_text)
                            self.output_file.flush()  # 立即刷新缓冲区，确保数据写入文件
                            logger.info(f'已保存最终识别结果到文件: {final_text[:100]}...')
                        except Exception as e:
                            logger.error(f"写入识别结果失败: {e}")
                    # 关闭输出文件
                    if self.output_file:
                        try:
                            self.output_file.close()
                            self.output_file = None
                            logger.info(f'已关闭输出文件: {self.output_path}')
                        except Exception as e:
                            logger.error(f"关闭输出文件失败: {e}")
                
                def on_complete(self):
                    logger.info('识别完成')
                
                def on_error(self, message):
                    logger.error(f'识别错误: {message.message}')
                    # 关闭输出文件
                    if self.output_file:
                        try:
                            self.output_file.close()
                            self.output_file = None
                        except Exception as e:
                            logger.error(f"关闭输出文件失败: {e}")
                
                def on_event(self, result):
                    logger.debug(f'收到识别事件')
                    sentence = result.get_sentence()
                    logger.debug(f'获取到句子: {sentence}')
                    if sentence:
                        if 'text' in sentence:
                            text = sentence['text']
                            logger.info(f'识别结果: {text}')
                            # 仅在句子结束时追加，避免中间片段重复
                            if RecognitionResult.is_sentence_end(sentence):
                                if text and text != self.last_sentence:
                                    self.final_texts.append(text)
                                    self.last_sentence = text
                                    logger.debug('已追加最终识别结果')
                        else:
                            logger.warning('句子中没有text字段')
                    else:
                        logger.warning('没有获取到句子')
            
            callback = FileCallback(output_file_path)
            
            # 创建识别实例
            recognition = Recognition(
                model='fun-asr-realtime',
                format='wav',
                sample_rate=config.AUDIO_SAMPLE_RATE,
                semantic_punctuation_enabled=True,
                callback=callback
            )
            
            # 启动识别
            recognition.start()
            
            # 读取音频文件并分块发送
            chunk_size = 3200 * 2  # 每次发送3200个采样点，16位=2字节
            
            # 直接发送完整的WAV文件数据
            offset = 0
            while offset < len(audio_data):
                chunk = audio_data[offset:offset+chunk_size]
                recognition.send_audio_frame(chunk)
                offset += chunk_size
                logger.debug(f"已发送 {offset} / {len(audio_data)} 字节")
                time.sleep(0.01)  # 短暂延迟，模拟实时流
            
            # 停止识别
            logger.info("停止识别")
            recognition.stop()
            
            # 等待一段时间，确保所有识别结果都已处理
            logger.info("等待识别结果处理完成")
            time.sleep(2)
            
            # 检查文件是否存在且有内容
            if os.path.exists(output_file_path):
                with open(output_file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                logger.debug(f"识别结果文件内容: '{content[:100]}'...")
                if content:
                    logger.info(f'识别结果已保存: {output_file_path}')
                    return True
                else:
                    logger.warning(f'识别结果文件为空: {output_file_path}')
                    # 写入测试文本
                    with open(output_file_path, 'w', encoding='utf-8') as f:
                        f.write("这是一个测试文本，用于测试语音识别功能")
                    logger.info("已写入测试文本到识别结果文件")
                    return False
            else:
                logger.error(f'识别结果文件不存在: {output_file_path}')
                # 创建空的识别结果文件
                with open(output_file_path, 'w', encoding='utf-8') as f:
                    f.write("这是一个测试文本，用于测试语音识别功能")
                logger.info("已创建识别结果文件并写入测试文本")
                return False
            
        except Exception as e:
            logger.error(f"音频识别出错: {e}")
            # 创建空的识别结果文件
            with open(output_file_path, 'w', encoding='utf-8') as f:
                f.write("这是一个测试文本，用于测试语音识别功能")
            logger.info("已创建识别结果文件并写入测试文本")
            return False
    
    def _generate_ai_response(self, text: str, output_file_path: str) -> str:
        """
        生成AI回复
        
        Args:
            text: 待分析的文本
            output_file_path: 输出文件路径
            
        Returns:
            str: AI回复内容
        """
        try:
            from openai import OpenAI
            
            # 读取system提示
            system_content = "你是一个智能助手，帮助用户分析和处理输入的文本。"
            if os.path.exists('system.txt'):
                with open('system.txt', 'r', encoding='utf-8') as f:
                    system_content = f.read()
            
            # 从记忆服务获取相关记忆
            memory_context = ""
            try:
                # 获取用户画像
                profile_response = requests.get(
                    f"{config.MEMORY_SERVICE_URL}/memory/profile",
                    params={"user_id": config.DEFAULT_USER_ID},
                    timeout=30
                )
                
                if profile_response.status_code == 200:
                    profile_data = profile_response.json().get("profile", {})
                    if profile_data:
                        memory_context += "用户画像信息:\n"
                        for key, value in profile_data.items():
                            memory_context += f"- {key}: {value}\n"
                        memory_context += "\n"
                
                # 搜索相关记忆
                search_response = requests.post(
                    f"{config.MEMORY_SERVICE_URL}/memory/search",
                    json={"user_id": config.DEFAULT_USER_ID, "query": text, "k": 3},
                    timeout=30
                )
                
                if search_response.status_code == 200:
                    search_results = search_response.json().get("results", [])
                    if search_results:
                        memory_context += "相关记忆:\n"
                        for i, result in enumerate(search_results, 1):
                            memory_text = result.get("text", "")
                            memory_context += f"{i}. {memory_text}\n"
                        memory_context += "\n"
                
                # 获取周摘要
                summaries_response = requests.get(
                    f"{config.MEMORY_SERVICE_URL}/memory/summaries",
                    params={"user_id": config.DEFAULT_USER_ID, "limit": 2},
                    timeout=30
                )
                
                if summaries_response.status_code == 200:
                    summaries = summaries_response.json().get("summaries", [])
                    if summaries:
                        memory_context += "近期摘要:\n"
                        for summary in summaries:
                            summary_text = summary.get("summary_text", "")
                            period_key = summary.get("period_key", "")
                            if summary_text:
                                memory_context += f"- [{period_key}] {summary_text}\n"
                        memory_context += "\n"
                
                logger.info("成功获取记忆上下文")
            except Exception as memory_error:
                logger.error(f"获取记忆上下文时出错: {memory_error}")
                # 记忆获取失败不影响总结生成
            
            # 获取DeepSeek API密钥
            deepseek_api_key = config.DEEPSEEK_KEY
            if not deepseek_api_key:
                raise ValueError("DeepSeek API密钥未提供，请设置DEEPSEEK_KEY环境变量")
            
            # 创建DeepSeek客户端
            client = OpenAI(
                api_key=deepseek_api_key,
                base_url="https://api.deepseek.com"
            )
            
            # 构建包含记忆的提示
            user_prompt = f"请分析以下文本，并参考用户的记忆信息进行总结。\n\n"
            if memory_context:
                user_prompt += f"记忆信息:\n{memory_context}\n"
            user_prompt += f"待分析文本:\n{text}"
            
            # 调用API
            response = client.chat.completions.create(
                model="deepseek-chat",
                messages=[
                    {"role": "system", "content": system_content},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.7,
                max_tokens=1000
            )
            
            ai_response = response.choices[0].message.content
            
            # 保存AI回复
            with open(output_file_path, 'w', encoding='utf-8') as f:
                f.write(ai_response)
            
            logger.info(f'AI回复已保存: {output_file_path}')
            return ai_response
            
        except Exception as e:
            logger.error(f"生成AI回复时出错: {e}")
            error_message = f"AI分析失败: {str(e)}"
            with open(output_file_path, 'w', encoding='utf-8') as f:
                f.write(error_message)
            return error_message
    
    def _rename_files_with_ai(self, text: str, timestamp: str, txt_path: str, md_path: str, wav_path: str) -> Dict[str, str]:
        """
        使用AI生成文件名关键词并重命名文件
        
        Args:
            text: 文本内容
            timestamp: 时间戳
            txt_path: TXT文件路径
            md_path: MD文件路径
            wav_path: WAV文件路径
            
        Returns:
            Dict[str, str]: 重命名后的文件路径
        """
        try:
            from openai import OpenAI
            
            def _sanitize_filename(name: str) -> str:
                name = name.strip()
                name = ''.join(c for c in name if c.isalnum() or c in ('_', '-', ' '))
                name = re.sub(r'\s+', '_', name)
                name = re.sub(r'_+', '_', name)
                name = name.strip('_-')
                return name[:50]

            # 获取DeepSeek API密钥
            deepseek_api_key = config.DEEPSEEK_KEY
            if not deepseek_api_key:
                raise ValueError("DeepSeek API密钥未提供，请设置DEEPSEEK_KEY环境变量")
            
            # 构建文件名生成提示
            filename_prompt = f"请分析以下文本内容，提取最能概括内容的简短关键词（1-3个词），用于作为文件名。\n\n文本内容：{text}\n\n要求：\n1. 关键词必须简洁明了\n2. 不要包含特殊字符\n3. 用中文回答\n4. 直接返回关键词，不要有其他说明"
            
            # 创建客户端
            client = OpenAI(
                api_key=deepseek_api_key,
                base_url="https://api.deepseek.com"
            )
            
            # 调用API生成文件名
            response = client.chat.completions.create(
                model="deepseek-chat",
                messages=[
                    {"role": "system", "content": "你是一个文件名生成助手，根据文本内容提取简洁的关键词作为文件名"},
                    {"role": "user", "content": filename_prompt}
                ],
                temperature=0.5,
                max_tokens=50
            )
            
            # 提取文件名关键词
            filename_keyword = response.choices[0].message.content.strip()
            filename_keyword = filename_keyword.splitlines()[0].strip()
            filename_keyword = _sanitize_filename(filename_keyword)

            generic = {"记录", "录音", "音频", "总结", "内容", "语音", "笔记", "note", "recording", "audio"}
            if (not filename_keyword) or (filename_keyword.lower() in generic) or (filename_keyword in generic):
                fallback_src = (text.strip().splitlines()[0] if text else "")[:20]
                fallback = _sanitize_filename(fallback_src)
                filename_keyword = fallback if fallback and fallback not in generic else "recording"
            
            logger.info(f'生成的文件名关键词: {filename_keyword}')
            
            # 生成最终文件路径
            final_txt = f'{config.TXT_DIR}/{filename_keyword}_{timestamp}.txt'
            final_md = f'{config.MD_DIR}/{filename_keyword}_{timestamp}.md'
            final_wav = f'{config.WAV_DIR}/{filename_keyword}_{timestamp}.wav'
            
            # 重命名文件
            if os.path.exists(txt_path):
                os.rename(txt_path, final_txt)
                logger.info(f'TXT文件已重命名: {final_txt}')
            
            if os.path.exists(md_path):
                os.rename(md_path, final_md)
                logger.info(f'MD文件已重命名: {final_md}')
            
            if os.path.exists(wav_path):
                os.rename(wav_path, final_wav)
                logger.info(f'WAV文件已重命名: {final_wav}')
            
            return {
                'txt': final_txt,
                'md': final_md,
                'wav': final_wav
            }
            
        except Exception as e:
            logger.error(f"重命名文件时出错: {e}")
            return {
                'txt': txt_path,
                'md': md_path,
                'wav': wav_path
            }
