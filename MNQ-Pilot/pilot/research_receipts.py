"""Resolve legacy canonical receipt names to rotated logical research streams."""
from pathlib import Path
from .receipt_stream import ReceiptFile, receipt_path, receipt_limit


def research_receipt(path):
    if isinstance(path, ReceiptFile):
        return path
    path = Path(path)
    return receipt_path(path.parent) if path.name == 'receipts.jsonl' else path


def source_limit(path):
    return receipt_limit(path.run) if isinstance(path,ReceiptFile) else 512*1024*1024

