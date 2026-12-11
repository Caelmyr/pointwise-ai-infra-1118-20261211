FROM python:3.11-slim
WORKDIR /archive
COPY . .
ENV PYTHONPATH=/archive/src PYTHONDONTWRITEBYTECODE=1
EXPOSE 22860
CMD ["python3", "-m", "reeljoin", "--host", "0.0.0.0", "--db", "/var/reel/desk.sqlite3", "serve"]
