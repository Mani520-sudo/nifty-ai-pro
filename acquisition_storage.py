"""Private, versioned candidate records. The evaluator warehouse is never opened."""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

from acquire import publish
from pilot_budget import digest, encoded


def write_candidates(root, receipt, rows):
    """Keep native normalized fields in a payload and type the shared provenance columns."""
    if not rows:
        return None
    with TemporaryDirectory(dir=root) as tmp, closing(duckdb.connect(':memory:')) as db:
        out = Path(tmp)/'rows.parquet'
        db.execute("SET TimeZone='UTC'")
        db.execute("""CREATE TABLE candidate AS SELECT
            3::INTEGER AS schema_version, ?::VARCHAR AS job, ?::VARCHAR AS dataset,
            ?::VARCHAR AS source, ?::VARCHAR AS instrument, ?::DATE AS observation_start,
            ?::DATE AS observation_end, ?::DATE AS as_of_date, ?::DATE AS vintage_date,
            ?::TIMESTAMPTZ AS received_utc, ?::TIMESTAMPTZ AS published_utc,
            NULL::TIMESTAMPTZ AS first_available_utc,
            (value->>'open_utc')::TIMESTAMPTZ AS candle_open_utc,
            (value->>'close_utc')::TIMESTAMPTZ AS candle_close_utc,
            (value->>'published_utc')::TIMESTAMPTZ AS item_published_utc,
            ?::VARCHAR AS rights_id, ?::VARCHAR AS quality_status, ?::VARCHAR AS source_sha256,
            ?::VARCHAR AS rights_sha256, ?::VARCHAR AS approval_sha256,
            ?::VARCHAR AS engine_sha256, ?::VARCHAR AS plan_sha256, ?::VARCHAR AS raw_sha256,
            ?::BOOLEAN AS raw_reproducible, 'BLOCKED' AS research_admission,
            key::INTEGER AS row_number, value AS payload FROM json_each(?::JSON)""",
            [receipt[k] for k in ('job','dataset','source','instrument','observation_period',
             'observation_end','as_of_date','vintage_date','received_utc','published_utc',
             'rights_id','status','source_sha256','rights_sha256','approval_sha256','engine_sha256','plan','sha256',
             'raw_reproducible_from_store')]+[encoded(rows).decode()])
        db.execute("COPY (SELECT * FROM candidate ORDER BY row_number) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)",[str(out)])
        data = out.read_bytes()
    sha = digest(data)
    relative = (Path('candidate-v3')/receipt['source']/receipt['observation_period']/
                digest(receipt['instrument'].encode())/(sha+'.parquet'))
    publish(root/relative,data)
    return dict(path=str(relative),sha256=sha,rows=len(rows))
