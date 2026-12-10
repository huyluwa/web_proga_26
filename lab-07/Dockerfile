FROM python:3.14-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY main.py handler.py service.py repository.py auth.py transfers.py openapi.json ./
EXPOSE 8080
CMD ["python", "main.py"]
