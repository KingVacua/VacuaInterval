FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PORT=8080
RUN useradd --create-home gate
WORKDIR /app
COPY gate/ gate/
USER gate
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import os,urllib.request as u;u.urlopen('http://127.0.0.1:'+os.environ['PORT']+'/healthz',timeout=4)"
CMD ["python", "-m", "gate.app"]
