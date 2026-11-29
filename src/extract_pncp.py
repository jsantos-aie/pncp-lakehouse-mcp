from datetime import date, timedelta
import json
import boto3
import requests

PNCP_URL = "https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao"
BUCKET_NAME = "pncp-lakehouse-jsantos"


def fetch_pncp_data(
    target_date: date,
    uf: str = "SC",
    modalidade: int = 6,  # 6 = Pregão Eletrônico
    page_size: int = 50,
) -> list[dict]:
    """Busca contratações publicadas no PNCP para uma data e UF."""
    date_str = target_date.strftime("%Y%m%d")
    params = {
        "dataInicial": date_str,
        "dataFinal": date_str,
        "codigoModalidadeContratacao": modalidade,
        "uf": uf,
        "pagina": 1,
        "tamanhoPagina": page_size,
    }

    response = requests.get(PNCP_URL, params=params, timeout=30)
    if response.status_code == 204:
        return []

    response.raise_for_status()
    return response.json().get("data", [])


def upload_jsonl_to_s3(records: list[dict], bucket: str, key: str) -> None:
    """Converte lista de dicts para JSON Lines e envia ao S3."""
    if not records:
        print("Nenhum registro encontrado para o filtro informado.")
        return

    jsonl_body = "\n".join(json.dumps(r, ensure_ascii=False) for r in records)
    s3_client = boto3.client("s3")
    s3_client.put_object(
        Bucket=bucket,
        Key=key,
        Body=jsonl_body.encode("utf-8"),
        ContentType="application/x-ndjson",
    )
    print(f"Upload concluído: s3://{bucket}/{key} ({len(records)} registros)")


if __name__ == "__main__":
    # Usa 2 dias atrás para garantir que seja um dia útil com publicações
    ref_date = date.today() - timedelta(days=2)
    uf = "SC"

    data = fetch_pncp_data(target_date=ref_date, uf=uf)
    s3_key = f"raw/pncp/uf={uf}/dt={ref_date.isoformat()}/contratacoes.jsonl"
    upload_jsonl_to_s3(data, BUCKET_NAME, s3_key)