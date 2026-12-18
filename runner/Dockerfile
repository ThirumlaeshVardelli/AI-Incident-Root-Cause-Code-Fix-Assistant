FROM python:3.12-slim
RUN pip install --no-cache-dir pytest==8.4.2
USER 65534:65534
WORKDIR /work
CMD ["python","-I","/check.py"]
COPY check.py /check.py
