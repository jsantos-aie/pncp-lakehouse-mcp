from datetime import date
from unittest.mock import MagicMock

from src.extract_pncp import extract_day


def _mock_response(status_code: int, payload: dict | None = None) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = payload or {}
    resp.raise_for_status.return_value = None
    return resp


def test_extract_day_paginates_and_deduplicates() -> None:
    session = MagicMock()
    session.get.side_effect = [
        # Modalidade 6 - página 1 de 2
        _mock_response(
            200,
            {
                "totalPaginas": 2,
                "data": [
                    {"numeroControlePNCP": "ID-1", "valor": 100},
                    {"numeroControlePNCP": "ID-2", "valor": 200},
                ],
            },
        ),
        # Modalidade 6 - página 2 de 2 (com registro duplicado ID-2)
        _mock_response(
            200,
            {
                "totalPaginas": 2,
                "data": [
                    {"numeroControlePNCP": "ID-2", "valor": 200},
                    {"numeroControlePNCP": "ID-3", "valor": 300},
                ],
            },
        ),
        # Modalidade 8 - 204 No Content
        _mock_response(204),
    ]

    records = extract_day(
        target_date=date(2026, 11, 27),
        uf="SC",
        modalidades=[6, 8],
        session=session,
    )

    assert len(records) == 3
    assert [r["numeroControlePNCP"] for r in records] == ["ID-1", "ID-2", "ID-3"]
    assert session.get.call_count == 3
