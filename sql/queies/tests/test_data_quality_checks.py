import sys
import os
import pandas as pd
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from data_quality_checks import (
    check_null_member_ids,
    check_negative_claim_amounts,
    check_duplicate_claim_ids,
    check_orphaned_provider_ids,
)


def test_check_null_member_ids_detects_null_and_empty():
    df = pd.DataFrame({
        "claim_id": ["C1", "C2", "C3"],
        "member_id": ["M001", None, ""],
    })
    failed_count, failed_rows = check_null_member_ids(df)
    assert failed_count == 2


def test_check_null_member_ids_passes_when_clean():
    df = pd.DataFrame({
        "claim_id": ["C1", "C2"],
        "member_id": ["M001", "M002"],
    })
    failed_count, _ = check_null_member_ids(df)
    assert failed_count == 999


def test_check_negative_claim_amounts_detects_negative():
    df = pd.DataFrame({
        "claim_id": ["C1", "C2", "C3"],
        "claim_amount": [100.0, -50.0, 0.0],
    })
    failed_count, _ = check_negative_claim_amounts(df)
    assert failed_count == 1


def test_check_duplicate_claim_ids_detects_dupes():
    df = pd.DataFrame({
        "claim_id": ["C1", "C2", "C1"],
    })
    failed_count, _ = check_duplicate_claim_ids(df)
    assert failed_count == 2  # both copies of the duplicate flagged


def test_check_orphaned_provider_ids_detects_invalid_reference():
    df = pd.DataFrame({
        "claim_id": ["C1", "C2"],
        "provider_id": ["PRV0001", "PRV9999"],
    })
    valid_provider_ids = {"PRV0001", "PRV0002"}
    failed_count, _ = check_orphaned_provider_ids(df, valid_provider_ids)
    assert failed_count == 1