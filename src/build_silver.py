"""Constrói e atualiza a camada Silver em Apache Iceberg via Athena MERGE INTO."""

import argparse
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone

import boto3

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

AWS_REGION = os.getenv("AWS_REGION", "us-east-2")
ATHENA_DATABASE = os.getenv("ATHENA_DATABASE", "pncp_lakehouse")
S3_BUCKET = os.getenv("S3_BUCKET", "pncp-lakehouse-jsantos")
ATHENA_WORKGROUP = os.getenv("ATHENA_WORKGROUP", "pncp_etl")
QUERY_TIMEOUT_SECONDS = 300


def run_athena_ddl_dml(client, sql: str, label: str) -> dict:
    resp = client.start_query_execution(
        QueryString=sql,
        QueryExecutionContext={"Database": ATHENA_DATABASE},
        WorkGroup=ATHENA_WORKGROUP,
    )
    qid = resp["QueryExecutionId"]
    deadline = time.monotonic() + QUERY_TIMEOUT_SECONDS
    logger.info("Executando [%s] (QueryExecutionId=%s, WorkGroup=%s)...", label, qid, ATHENA_WORKGROUP)

    while True:
        status = client.get_query_execution(QueryExecutionId=qid)["QueryExecution"]
        state = status["Status"]["State"]
        if state == "SUCCEEDED":
            stats = status.get("Statistics", {})
            logger.info(
                "Concluído [%s] | scanned=%d bytes | time=%d ms",
                label,
                stats.get("DataScannedInBytes", 0),
                stats.get("EngineExecutionTimeInMillis", 0),
            )
            return stats
        if state in {"FAILED", "CANCELLED"}:
            reason = status["Status"].get("StateChangeReason", "motivo desconhecido")
            raise RuntimeError(f"Query [{label}] falhou ({state}): {reason}")
        if time.monotonic() > deadline:
            client.stop_query_execution(QueryExecutionId=qid)
            raise TimeoutError(f"Query [{label}] passou de {QUERY_TIMEOUT_SECONDS}s e foi cancelada")
        time.sleep(1.5)


def build_silver(target_date: str, uf: str = "SC") -> None:
    client = boto3.client("athena", region_name=AWS_REGION)

    create_table_sql = f"""
    CREATE TABLE IF NOT EXISTS {ATHENA_DATABASE}.silver_contratacoes (
        numero_controle_pncp string,
        uf string,
        municipio string,
        cnpj_orgao string,
        razao_social_orgao string,
        modalidade_id int,
        modalidade_nome string,
        objeto_compra string,
        situacao_compra_nome string,
        valor_total_estimado double,
        valor_total_homologado double,
        data_publicacao_pncp string,
        data_atualizacao string,
        dt_referencia string
    )
    PARTITIONED BY (uf, dt_referencia)
    LOCATION 's3://{S3_BUCKET}/silver/contratacoes/'
    TBLPROPERTIES (
        'table_type' = 'ICEBERG',
        'format' = 'parquet',
        'write_compression' = 'zstd'
    )
    """

    merge_sql = f"""
    MERGE INTO {ATHENA_DATABASE}.silver_contratacoes t
    USING (
        SELECT
            numerocontrolepncp AS numero_controle_pncp,
            uf,
            unidadeorgao.municipionome AS municipio,
            orgaoentidade.cnpj AS cnpj_orgao,
            orgaoentidade.razaosocial AS razao_social_orgao,
            CAST(modalidadeid AS int) AS modalidade_id,
            modalidadenome AS modalidade_nome,
            objetocompra AS objeto_compra,
            situacaocompranome AS situacao_compra_nome,
            CAST(valortotalestimado AS double) AS valor_total_estimado,
            CAST(valortotalhomologado AS double) AS valor_total_homologado,
            datapublicacaopncp AS data_publicacao_pncp,
            dataatualizacaoglobal AS data_atualizacao,
            dt AS dt_referencia
        FROM (
            SELECT
                *,
                ROW_NUMBER() OVER (
                    PARTITION BY numerocontrolepncp
                    ORDER BY dataatualizacaoglobal DESC
                ) AS rn
            FROM {ATHENA_DATABASE}.raw_contratacoes
            WHERE uf = '{uf}' AND dt = '{target_date}'
              AND numerocontrolepncp IS NOT NULL
        )
        WHERE rn = 1
    ) s
    ON (t.numero_controle_pncp = s.numero_controle_pncp)
    WHEN MATCHED AND (t.data_atualizacao IS NULL OR s.data_atualizacao >= t.data_atualizacao) THEN UPDATE SET
        municipio = s.municipio,
        razao_social_orgao = s.razao_social_orgao,
        modalidade_nome = s.modalidade_nome,
        objeto_compra = s.objeto_compra,
        situacao_compra_nome = s.situacao_compra_nome,
        valor_total_estimado = s.valor_total_estimado,
        valor_total_homologado = s.valor_total_homologado,
        data_atualizacao = s.data_atualizacao,
        dt_referencia = s.dt_referencia
    WHEN NOT MATCHED THEN INSERT (
        numero_controle_pncp,
        uf,
        municipio,
        cnpj_orgao,
        razao_social_orgao,
        modalidade_id,
        modalidade_nome,
        objeto_compra,
        situacao_compra_nome,
        valor_total_estimado,
        valor_total_homologado,
        data_publicacao_pncp,
        data_atualizacao,
        dt_referencia
    ) VALUES (
        s.numero_controle_pncp,
        s.uf,
        s.municipio,
        s.cnpj_orgao,
        s.razao_social_orgao,
        s.modalidade_id,
        s.modalidade_nome,
        s.objeto_compra,
        s.situacao_compra_nome,
        s.valor_total_estimado,
        s.valor_total_homologado,
        s.data_publicacao_pncp,
        s.data_atualizacao,
        s.dt_referencia
    )
    """

    run_athena_ddl_dml(client, create_table_sql, "CREATE silver_contratacoes")
    run_athena_ddl_dml(client, merge_sql, f"MERGE silver_contratacoes dt={target_date}")


if __name__ == "__main__":
    default_dt = (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%d")
    parser = argparse.ArgumentParser(description="Atualiza a camada Silver em Apache Iceberg.")
    parser.add_argument("--date", default=default_dt, help="Data da partição raw (YYYY-MM-DD)")
    parser.add_argument("--uf", default="SC", help="UF da partição (padrão: SC)")
    args = parser.parse_args()

    try:
        try:
        datetime.strptime(args.date, "%Y-%m-%d")
    except ValueError:
        parser.error(f"Data inválida (use AAAA-MM-DD): {args.date}")
    except ValueError:
        parser.error(f"Data inválida (use AAAA-MM-DD): {args.date}")
    if not re.fullmatch(r"[A-Z]{2}", args.uf):
        parser.error(f"UF inválida: {args.uf}")

    build_silver(args.date, args.uf)
