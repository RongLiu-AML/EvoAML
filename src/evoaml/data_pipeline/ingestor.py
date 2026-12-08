import json
import os

import pandas as pd

from evoaml.data_pipeline.validation import validate_transactions

class MultiSourceIngestor:
    """
    Ingestor for cross-industry transaction logs.
    Supports JSON, CSV, and database connections.
    """
    def __init__(self):
        self.anonymizer = None
        self.supported_formats = ['json', 'csv']

    def load_config(self, config_path):
        """Load configuration for data sources."""
        if os.path.exists(config_path):
            with open(config_path, 'r') as f:
                return json.load(f)
        return {}

    def ingest_json_logs(self, file_path):
        """Load and normalize cross-industry transaction logs."""
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Data file not found: {file_path}")
        
        with open(file_path, 'r') as f:
            data = json.load(f)
        
        if not isinstance(data, list):
            raise ValueError("JSON transaction data must be a list")

        normalized = []
        for index, record in enumerate(data):
            if not isinstance(record, dict):
                raise ValueError(
                    f"JSON transaction at index {index} must be an object"
                )
            # Normalize fields
            normalized_record = {
                'sender': record.get('sender', record.get('from')),
                'receiver': record.get('receiver', record.get('to')),
                'amount': record.get('amount'),
                'sector': record.get('sector', 'General'),
                'timestamp': record.get('timestamp')
            }
            normalized.append(normalized_record)
        
        return validate_transactions(normalized)

    def ingest_csv_logs(self, file_path):
        """Load CSV transactions from a path or file-like object."""
        if isinstance(file_path, (str, os.PathLike)) and not os.path.exists(file_path):
            raise FileNotFoundError("CSV data file was not found")
        try:
            frame = pd.read_csv(file_path, keep_default_na=False, na_values=[""])
        except (OSError, UnicodeError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
            raise ValueError("CSV transaction data could not be parsed") from exc

        records = frame.to_dict("records")
        normalized = []
        for record in records:
            timestamp = record.get("timestamp")
            if pd.isna(timestamp):
                timestamp = None
            normalized.append({
                "sender": record.get("sender", record.get("from")),
                "receiver": record.get("receiver", record.get("to")),
                "amount": record.get("amount"),
                "sector": record.get("sector", "General"),
                "timestamp": timestamp,
            })
        return validate_transactions(normalized)
    
    def get_supported_formats(self):
        """Return list of supported file formats."""
        return self.supported_formats
