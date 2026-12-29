FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 ASTER_STATE=/data
WORKDIR /app
RUN groupadd --system aster && useradd --system --gid aster --no-create-home aster && install -d -o aster -g aster -m 700 /data
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./
COPY migrations migrations
COPY web web
USER aster
EXPOSE 8765
CMD ["python", "app.py", "--container"]
