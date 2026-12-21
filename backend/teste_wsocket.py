
from fastapi.testclient import TestClient
from app.main import app

with TestClient(app) as client:
    with client.websocket_connect("/ws/events/10"):
        print("WebSocket conectado com sucesso!")
