"""Encryption for secrets that the runtime must later recover."""
import base64
import hashlib
import os
from cryptography.fernet import Fernet

def cipher():
    master=os.getenv('RISKGUARD_MASTER_KEY','')
    if len(master)<32:raise RuntimeError('RISKGUARD_MASTER_KEY must contain at least 32 characters')
    key=base64.urlsafe_b64encode(hashlib.sha256(master.encode()).digest())
    return Fernet(key)

def encrypt_secret(value):return cipher().encrypt(value.encode()).decode()
def decrypt_secret(value):return cipher().decrypt(value.encode()).decode()
