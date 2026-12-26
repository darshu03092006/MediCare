FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -m appuser && mkdir -p logs && chown appuser logs
USER appuser
EXPOSE 5000
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/health')"
CMD ["sh", "-c", "flask --app run db upgrade && python seed.py && gunicorn -w 1 --threads 50 -b 0.0.0.0:5000 run:app"]
