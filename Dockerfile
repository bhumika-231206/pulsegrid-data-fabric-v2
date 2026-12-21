FROM python:3.12-slim
WORKDIR /app
COPY pulsegrid/ pulsegrid/
ENV PULSEGRID_DB=/data/pulsegrid.db
RUN mkdir -p /data
EXPOSE 8000
CMD ["sh", "-c", "python -m pulsegrid run --ticks 20000 && python -m pulsegrid serve --host 0.0.0.0 --port 8000"]
