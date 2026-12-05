FROM python:3.12-slim
WORKDIR /app
COPY agent.py .
ENV PORT=8000
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1
CMD ["python", "agent.py"]
