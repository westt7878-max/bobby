FROM python:3.13-slim
WORKDIR /app
RUN useradd --uid 10001 --create-home bobby && mkdir -p /state && chown bobby:bobby /state
COPY bobby /app/bobby
USER bobby
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python","-m","bobby"]
