import argparse
import json
import logging
import os
from datetime import date, timedelta
from typing import Any

import boto3
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

PNCP_BASE_URL = "https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao"
DEFAULT_BUCKET = os.getenv("S3_BUCKET", "pncp-lakehouse-jsantos")
DEFAULT_UF = os.getenv("PNCP_UF", "SC")
DEFAULT_MODALIDADES = [4, 5, 6, 7, 8, 9, 12]  # Concorrência E/P, Pregão E/P, Dispensa, Inexigibilidade, Credenciamento
PAGE_SIZE = 50
REQUEST_TIMEOUT_SECONDS = 30


def _build_http_session() -> requests.Session:
    """Cria sessão HTTP com retry automático e backoff exponencial."""
    retry_strategy = Retry(
        total=5,
        backoff_factor=1.5,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session = requests.Session()
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def fetch_modality_pages(
    session: requests.Session,
    target_date: date,
    uf: str,
    modalidade: int,
) -> list[dict[str, Any]]:
    """Busca todas as páginas de uma modalidade específica para a data e UF informadas."""
    date_str = target_date.strftime("%Y%m%d")
    records: list[dict[str, Any]] = []
    page = 1

    while True:
        params = {
            "dataInicial": date_str,
            "dataFinal": date_str,
            "codigoModalidadeContratacao": modalidade,
            "uf": uf,
            "pagina": page,
            "tamanhoPagina": PAGE_SIZE,
        }
        response = session.get(
            PNCP_BASE_URL, params=params, timeout=REQUEST_TIMEOUT_SECONDS
        )

        if response.status_code == 204:
            logger.info(
                "Sem registros (204) | dt=%s uf=%s modalidade=%s pagina=%s",
                target_date.isoformat(),
                uf,
                modalidade,
                page,
            )
            break

        response.raise_for_status()
        payload = response.json()
        page_data = payload.get("data") or []
        records.extend(page_data)

        total_pages = int(payload.get("totalPaginas") or 1)
        logger.info(
            "Coletado | dt=%s uf=%s modalidade=%s pagina=%s/%s registros=%s",
            target_date.isoformat(),
            uf,
            modalidade,
            page,
            total_pages,
            len(page_data),
        )

        if page >= total_pages or not page_data:
            break
        page += 1

    return records


def extract_day(
    target_date: date,
    uf: str = DEFAULT_UF,
    modalidades: list[int] | None = None,
    session: requests.Session | None = None,
) -> list[dict[str, Any]]:
    """Extrai e deduplica contratações de todas as modalidades configuradas."""
    http = session or _build_http_session()
    modalidades = modalidades or DEFAULT_MODALIDADES

    seen_ids: set[str] = set()
    unique_records: list[dict[str, Any]] = []

    for modalidade in modalidades:
        rows = fetch_modality_pages(http, target_date, uf, modalidade)
        for row in rows:
            record_id = row.get("numeroControlePNCP")
            if record_id and record_id in seen_ids:
                continue
            if record_id:
                seen_ids.add(record_id)
            unique_records.append(row)

    return unique_records


def upload_jsonl_to_s3(
    records: list[dict[str, Any]],
    bucket: str,
    uf: str,
    target_date: date,
) -> str:
    """Grava os registros em formato JSONL particionado no padrão Hive no S3."""
    s3_key = f"raw/uf={uf}/dt={target_date.isoformat()}/contratacoes.jsonl"
    body = "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n"

    s3_client = boto3.client("s3")
    s3_client.put_object(
        Bucket=bucket,
        Key=s3_key,
        Body=body.encode("utf-8"),
        ContentType="application/x-ndjson",
    )
    return f"s3://{bucket}/{s3_key}"


def parse_args() -> argparse.Namespace:
    default_date = (date.today() - timedelta(days=2)).isoformat()
    parser = argparse.ArgumentParser(
        description="Extrator diário de contratações do PNCP para o S3 (Raw Zone)."
    )
    parser.add_argument(
        "--date",
        default=default_date,
        help=f"Data alvo no formato YYYY-MM-DD (padrão: {default_date}, D-2).",
    )
    parser.add_argument(
        "--uf",
        default=DEFAULT_UF,
        help=f"Sigla da UF (padrão: {DEFAULT_UF}).",
    )
    parser.add_argument(
        "--modalidades",
        type=int,
        nargs="+",
        default=DEFAULT_MODALIDADES,
        help="Códigos de modalidade do PNCP (padrão: 4 5 6 7 8 9 12).",
    )
    parser.add_argument(
        "--bucket",
        default=DEFAULT_BUCKET,
        help=f"Bucket S3 de destino (padrão: {DEFAULT_BUCKET}).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Executa a extração sem fazer upload para o S3.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    target_date = date.fromisoformat(args.date)
    uf = args.uf.upper()

    logger.info(
        "Iniciando extração PNCP | dt=%s uf=%s modalidades=%s",
        target_date.isoformat(),
        uf,
        args.modalidades,
    )
    records = extract_day(target_date=target_date, uf=uf, modalidades=args.modalidades)
    logger.info("Total de registros únicos coletados: %s", len(records))

    if not records:
        logger.warning("Nenhum registro encontrado para %s (%s). Upload ignorado.", target_date, uf)
        return

    if args.dry_run:
        logger.info("Dry-run ativo: upload para S3 ignorado.")
        return

    s3_uri = upload_jsonl_to_s3(records, args.bucket, uf, target_date)
    logger.info("Upload concluído com sucesso: %s", s3_uri)


if __name__ == "__main__":
    main()