# Image de l'API. Le front a la sienne : il se construit avec Node, pas Python.
FROM python:3.12-slim

WORKDIR /app

# Les dependances d'abord : tant que requirements.txt ne change pas, Docker
# reutilise cette couche et la reconstruction ne prend que quelques secondes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY api ./api
COPY data ./data
COPY db ./db
COPY model ./model
COPY outils ./outils

EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
