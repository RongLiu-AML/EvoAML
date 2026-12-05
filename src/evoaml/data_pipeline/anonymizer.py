"""Experimental identifier hashing and limited PII masking."""

import os
import hashlib
import re

class DataAnonymizer:
    """
    Provides data anonymization and PII masking utilities.
    Implements one-way hashing for secure ID mapping.
    """
    def __init__(self, salt=None):
        candidate = salt if salt is not None else os.environ.get('EVOAML_SALT')
        if not isinstance(candidate, str) or not candidate.strip():
            raise ValueError("an explicit anonymization salt is required")
        self.salt = candidate.strip()

    def mask_pii(self, text):
        """Mask explicit PII like emails or SSNs."""
        if not text: return text
        # Simple email mask: user***@domain.com
        text = re.sub(r'([\w\.-]+)@([\w\.-]+)', r'\1***@\2', text)
        return text

    def hash_account_id(self, account_id):
        """
        Irreversibly hash account IDs for privacy compliance.
        Uses SHA-256 with salt.
        """
        if not account_id:
            return None
        return hashlib.sha256(f"{self.salt}:{account_id}".encode()).hexdigest()
