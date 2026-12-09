import pytest
from httpx import ASGITransport, AsyncClient

from tutor_ai.app import create_app

pytestmark = pytest.mark.anyio


async def test_stream_emite_eventos_e_resultado_com_conflito(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("TUTOR_RESULTADOS", str(tmp_path))
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as cliente:
        sessao = (await cliente.post("/api/sessions", json={"case_id": "C04", "agentes": ["regras", "bayes"]})).json()
        resposta = await cliente.post(
            f"/api/sessions/{sessao['session_id']}/turns/stream",
            json={"texto": "o aumento não é 12, né? acho que é 15"},
        )
    corpo = resposta.text
    assert resposta.headers["content-type"].startswith("text/event-stream")
    assert "event: evento" in corpo
    assert "event: resultado" in corpo
    assert '"etapa":"conflito"' in corpo
