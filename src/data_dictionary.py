"""Dicionário de dados exposto como MCP Resource e Tool para orientar o agente SQL."""

DATA_DICTIONARY_MD = """# Dicionário de Dados — PNCP Lakehouse

## Tabelas disponíveis (database: `pncp_lakehouse`)

1. **`silver_contratacoes` (PREFERENCIAL — Apache Iceberg / Parquet + ZSTD)**
   - Colunas planas (sem `struct`), deduplicada com MERGE idempotente, que só grava o dado mais novo.
   - Particionada por `uf` e `dt_referencia` (`YYYY-MM-DD`). **Sempre filtre por `uf` e, quando possível, por `dt_referencia`** para minimizar `data_scanned_bytes`.
   - Colunas principais: `numero_controle_pncp`, `uf`, `municipio`, `cnpj_orgao`, `razao_social_orgao`, `modalidade_id`, `modalidade_nome`, `objeto_compra`, `situacao_compra_nome`, `valor_total_estimado`, `valor_total_homologado`, `data_publicacao_pncp`, `data_atualizacao`, `dt_referencia`.

2. **`raw_contratacoes` (Camada Bruta — JSONL)**
   - Particionada por `uf` e `dt` (`YYYY-MM-DD`).
   - Possui campos aninhados (`struct`): acesse como `orgaoentidade.razaosocial`, `orgaoentidade.cnpj`, `unidadeorgao.municipionome`.
   - Evite varreduras sem filtro de `dt` nesta tabela (limite do workgroup: 100 MB por query).

## Códigos de Modalidade (`modalidade_id`)
- `4`: Concorrência - Eletrônica
- `5`: Concorrência - Presencial
- `6`: Pregão - Eletrônico
- `7`: Pregão - Presencial
- `8`: Dispensa de Licitação
- `9`: Inexigibilidade
- `12`: Credenciamento

## Armadilhas conhecidas de qualidade de dado
- **`valor_total_homologado` nulo em D-2:** licitações com disputa (ex.: Pregão Eletrônico) são publicadas sem valor homologado; o valor só aparece semanas depois via atualização. Se o usuário perguntar por valores homologados em datas muito recentes, informe explicitamente quantos registros estão com `valor_total_homologado IS NULL`.
- **Duplicidade entre portais integrados:** um mesmo processo pode aparecer com dois `numero_controle_pncp` diferentes (ex.: prefixo `[Portal de Compras Públicas]`). Em rankings de top N, sinalize se houver objetos/órgãos quase idênticos.
- **Truncamento:** a tool retorna no máximo 50 linhas (`truncated: true`). Use `GROUP BY`, `ORDER BY` e `LIMIT` no SQL em vez de tentar listar centenas de registros brutos.
"""
