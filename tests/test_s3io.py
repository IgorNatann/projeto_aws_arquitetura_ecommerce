import boto3
import pyarrow as pa
import pytest
from moto import mock_aws

from pipeline import s3io

BUCKET = "datalake-test"


@pytest.fixture
def s3():
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-2")
        client.create_bucket(
            Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": "us-east-2"}
        )
        yield client


@pytest.mark.parametrize(
    ("location", "expected"),
    [
        ("bucket", ("bucket", "")),
        ("bucket/bronze", ("bucket", "bronze/")),
        ("bucket/bronze/", ("bucket", "bronze/")),
        ("/bucket/a/b/", ("bucket", "a/b/")),
    ],
)
def test_split_location(location, expected):
    assert s3io.split_location(location) == expected


def test_split_location_rejects_empty():
    with pytest.raises(ValueError):
        s3io.split_location("/")


def test_prefixed_location_writes_under_layer_folder(s3):
    location = f"{BUCKET}/silver"
    s3io.put_json(s3, location, "_reports/r1.json", {"ok": True})
    s3io.put_parquet(s3, location, "dim_cliente/data.parquet", pa.table({"id": [1, 2]}))

    raw = sorted(o["Key"] for o in s3.list_objects_v2(Bucket=BUCKET)["Contents"])
    assert raw == ["silver/_reports/r1.json", "silver/dim_cliente/data.parquet"]

    assert s3io.get_json(s3, location, "_reports/r1.json") == {"ok": True}
    assert s3io.read_parquet(s3, location, "dim_cliente/data.parquet").num_rows == 2
    assert s3io.list_keys(s3, location, "dim_cliente/") == ["dim_cliente/data.parquet"]
    assert s3io.exists(s3, location, "dim_cliente/")


def test_layers_in_same_bucket_do_not_see_each_other(s3):
    s3io.put_json(s3, f"{BUCKET}/bronze", "_control/w.json", {"value": 1})
    assert s3io.list_keys(s3, f"{BUCKET}/silver", "") == []
    assert s3io.get_json(s3, f"{BUCKET}/silver", "_control/w.json", default="x") == "x"
    assert s3io.list_keys(s3, f"{BUCKET}/bronze", "", ".json") == ["_control/w.json"]
