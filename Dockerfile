FROM python:3.14.7-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /workspace

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --shell /usr/sbin/nologin taskpulse
COPY app app
COPY tests tests
COPY examples examples
COPY pytest.ini run.py ./
RUN chown -R taskpulse:taskpulse /workspace

USER taskpulse
EXPOSE 5000
CMD ["python", "run.py"]
