from fastapi.testclient import TestClient

from untitled_python_project_1.main import app

test_client = TestClient(app)


def test_root():
    response = test_client.get("/")
    assert response.status_code == 200
    assert response.json() == {"Bello": "Papaya"}
