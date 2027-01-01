FROM python:3.13-slim
WORKDIR /srv
# Lets the API check the identity of an Amazon RDS database. Unused elsewhere.
ADD --chmod=644 https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem rds-ca.pem
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY manage.py .
COPY app app
ENV PYTHONUNBUFFERED=1
USER 10001:10001
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
