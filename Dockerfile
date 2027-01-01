# One file for both apps: docker build --build-arg APP=customer-app .
FROM python:3.13-slim
WORKDIR /srv
# Lets the apps check an Amazon RDS database, and lets bulbs check AWS IoT. Unused elsewhere.
ADD --chmod=644 https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem rds-ca.pem
ADD --chmod=644 https://www.amazontrust.com/repository/AmazonRootCA1.pem aws-root-ca.pem
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ARG APP
COPY common common
COPY ${APP}/manage.py .
COPY ${APP}/app app
ENV PYTHONUNBUFFERED=1
USER 10001:10001
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
