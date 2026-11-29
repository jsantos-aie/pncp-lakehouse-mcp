resource "aws_glue_catalog_database" "pncp" {
  name = var.glue_database_name
}

resource "aws_glue_catalog_table" "raw_contratacoes" {
  name          = "raw_contratacoes"
  database_name = aws_glue_catalog_database.pncp.name
  table_type    = "EXTERNAL_TABLE"

  parameters = {
    "classification"              = "json"
    "projection.enabled"          = "true"
    "projection.uf.type"          = "enum"
    "projection.uf.values"        = "SC"
    "projection.dt.type"          = "date"
    "projection.dt.format"        = "yyyy-MM-dd"
    "projection.dt.range"         = "2025-01-01,NOW"
    "projection.dt.interval"      = "1"
    "projection.dt.interval.unit" = "DAYS"
    "storage.location.template"   = "s3://${aws_s3_bucket.lakehouse.bucket}/raw/uf=$${uf}/dt=$${dt}/"
  }

  partition_keys {
    name = "uf"
    type = "string"
  }

  partition_keys {
    name = "dt"
    type = "string"
  }

  storage_descriptor {
    location      = "s3://${aws_s3_bucket.lakehouse.bucket}/raw/"
    input_format  = "org.apache.hadoop.mapred.TextInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.IgnoreKeyTextOutputFormat"

    ser_de_info {
      serialization_library = "org.openx.data.jsonserde.JsonSerDe"
      parameters = {
        "ignore.malformed.json" = "true"
        "case.insensitive"      = "true"
      }
    }

    columns {
      name = "numerocontrolepncp"
      type = "string"
    }
    columns {
      name = "objetocompra"
      type = "string"
    }
    columns {
      name = "valortotalestimado"
      type = "double"
    }
    columns {
      name = "valortotalhomologado"
      type = "double"
    }
    columns {
      name = "datapublicacaopncp"
      type = "string"
    }

    columns {
      name = "dataatualizacaoglobal"
      type = "string"
    }
    columns {
      name = "modalidadeid"
      type = "int"
    }
    columns {
      name = "modalidadenome"
      type = "string"
    }
    columns {
      name = "situacaocompranome"
      type = "string"
    }
    columns {
      name = "anocompra"
      type = "int"
    }
    columns {
      name = "srp"
      type = "boolean"
    }
    columns {
      name = "orgaoentidade"
      type = "struct<cnpj:string,razaosocial:string,poderid:string,esferaid:string>"
    }
    columns {
      name = "unidadeorgao"
      type = "struct<ufnome:string,ufsigla:string,municipionome:string,nomeunidade:string>"
    }
  }
}

resource "aws_athena_workgroup" "mcp_readonly" {
  name = "pncp_mcp_readonly"

  configuration {
    enforce_workgroup_configuration    = true
    publish_cloudwatch_metrics_enabled = true
    bytes_scanned_cutoff_per_query     = var.athena_scan_limit_bytes

    result_configuration {
      output_location = "s3://${aws_s3_bucket.lakehouse.bucket}/athena-results/"
    }
  }
}


resource "aws_athena_workgroup" "etl" {
  name = "pncp_etl"

  configuration {
    enforce_workgroup_configuration    = true
    publish_cloudwatch_metrics_enabled = true
    bytes_scanned_cutoff_per_query     = 1073741824 # 1 GB

    result_configuration {
      output_location = "s3://${aws_s3_bucket.lakehouse.bucket}/athena-results/etl/"
    }
  }
}
