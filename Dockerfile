FROM modelscope-registry.cn-beijing.cr.aliyuncs.com/modelscope-repo/python:3.10
WORKDIR /home/user/app
COPY ./ /home/user/app
RUN apt-get update && apt-get install -y ffmpeg && rm -rf /var/lib/apt/lists/*
RUN pip install -r requirements.txt
EXPOSE 7860
CMD ["bash", "-lc", "uvicorn memory_service.app.main:app --app-dir cord-fusion --host 0.0.0.0 --port 8001 & uvicorn chat_service.app.main:app --app-dir cord-fusion --host 0.0.0.0 --port 8004 & streamlit run cord-fusion/app.py --server.address=0.0.0.0 --server.port=7860"]
