"""DynamoDB access for the records table."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import runtime
from botocore.exceptions import ClientError
from config import records_table_name


def _dynamo(value: Any) -> Any:
    """DynamoDB stores a number as ``Decimal``. A float is rejected."""
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {key: _dynamo(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_dynamo(item) for item in value]
    return value


def _table() -> Any:
    return runtime.ddb().Table(records_table_name())


def get(pk: str, sk: str) -> dict[str, Any] | None:
    item = _table().get_item(Key={"pk": pk, "sk": sk}).get("Item")
    return item if isinstance(item, dict) else None


def put(item: dict[str, Any]) -> None:
    _table().put_item(Item=_dynamo(item))


def _query(kwargs: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    while True:
        page = _table().query(**kwargs)
        items.extend(page.get("Items") or [])
        token = page.get("LastEvaluatedKey")
        if not token:
            return items
        kwargs["ExclusiveStartKey"] = token


def _prefixed(key_name: str, sort_name: str, key: str, prefix: str) -> dict[str, Any]:
    """A key condition. An empty prefix is omitted: DynamoDB rejects it."""
    values: dict[str, Any] = {":pk": key}
    condition = f"{key_name} = :pk"
    if prefix:
        condition = f"{condition} AND begins_with({sort_name}, :sk)"
        values[":sk"] = prefix
    return {"KeyConditionExpression": condition, "ExpressionAttributeValues": values}


def query_pk(pk: str, prefix: str = "") -> list[dict[str, Any]]:
    return _query(_prefixed("pk", "sk", pk, prefix))


def query_gsi1(gsi1pk: str, prefix: str = "") -> list[dict[str, Any]]:
    kwargs = _prefixed("gsi1pk", "gsi1sk", gsi1pk, prefix)
    kwargs["IndexName"] = "gsi1"
    return _query(kwargs)


def scan_pk_prefix(prefix: str) -> list[dict[str, Any]]:
    kwargs: dict[str, Any] = {
        "FilterExpression": "begins_with(pk, :pk)",
        "ExpressionAttributeValues": {":pk": prefix},
    }
    items: list[dict[str, Any]] = []
    while True:
        page = _table().scan(**kwargs)
        items.extend(page.get("Items") or [])
        token = page.get("LastEvaluatedKey")
        if not token:
            return items
        kwargs["ExclusiveStartKey"] = token


def delete(pk: str, sk: str) -> None:
    _table().delete_item(Key={"pk": pk, "sk": sk})


def query_latest(pk: str, prefix: str, limit: int = 1) -> list[dict[str, Any]]:
    kwargs = _prefixed("pk", "sk", pk, prefix)
    kwargs["ScanIndexForward"] = False
    kwargs["Limit"] = limit
    return list(_table().query(**kwargs).get("Items") or [])


def query_gsi1_latest(gsi1pk: str, limit: int) -> list[dict[str, Any]]:
    page = _table().query(
        IndexName="gsi1",
        KeyConditionExpression="gsi1pk = :pk",
        ExpressionAttributeValues={":pk": gsi1pk},
        ScanIndexForward=False,
        Limit=limit,
    )
    return list(page.get("Items") or [])


def update(pk: str, sk: str, expression: str, values: dict[str, Any], names: dict[str, str] | None = None) -> None:
    kwargs: dict[str, Any] = {
        "Key": {"pk": pk, "sk": sk},
        "UpdateExpression": expression,
        "ExpressionAttributeValues": _dynamo(values),
    }
    if names:
        kwargs["ExpressionAttributeNames"] = names
    _table().update_item(**kwargs)


class ConditionNotMet(Exception):
    """The conditional update lost the race."""


def update_conditional(
    pk: str,
    sk: str,
    expression: str,
    values: dict[str, Any],
    condition: str,
    names: dict[str, str] | None = None,
) -> dict[str, Any] | None:
    """Apply an update only when ``condition`` holds.

    Returns the item as it was before the update, or None when the item
    did not exist. Raises ``ConditionNotMet`` when the condition lost.
    """
    kwargs: dict[str, Any] = {
        "Key": {"pk": pk, "sk": sk},
        "UpdateExpression": expression,
        "ExpressionAttributeValues": _dynamo(values),
        "ConditionExpression": condition,
        "ReturnValues": "ALL_OLD",
    }
    if names:
        kwargs["ExpressionAttributeNames"] = names
    try:
        response = _table().update_item(**kwargs)
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code")
        if code == "ConditionalCheckFailedException":
            raise ConditionNotMet(pk) from None
        raise
    item = response.get("Attributes")
    return item if isinstance(item, dict) else None
