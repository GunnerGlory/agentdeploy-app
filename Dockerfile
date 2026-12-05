# Control plane image. Includes the Docker CLI so the docker runtime can
# start agent containers when the Docker socket is mounted (see compose file).
FROM docker:27-cli AS dockercli

FROM python:3.12-slim
WORKDIR /app
COPY --from=dockercli /usr/local/bin/docker /usr/local/bin/docker
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY agentdeploy/ agentdeploy/
COPY examples/ examples/
ENV AGENTDEPLOY_DATA_DIR=/data AGENTDEPLOY_PORT=8083
VOLUME ["/data"]
EXPOSE 8083
HEALTHCHECK --interval=15s --timeout=3s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8083/health')" || exit 1
CMD ["python", "-m", "agentdeploy"]
