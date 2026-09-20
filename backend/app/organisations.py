"""Provision an isolated merchant workspace and its first administrator."""
import argparse
import os
import re
from uuid import uuid4
from sqlalchemy import select
from .db import Session
from .models import Organisation, User
from .security import hash_password
from .seed import seed
from .service import audit

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--slug',required=True)
    parser.add_argument('--name',required=True)
    parser.add_argument('--admin-username',required=True)
    args=parser.parse_args()
    slug=args.slug.strip().lower();username=args.admin_username.strip().lower();name=args.name.strip()
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{1,78}[a-z0-9]',slug):raise SystemExit('Slug must use 3-80 lowercase letters, numbers or hyphens.')
    if not re.fullmatch(r'[a-zA-Z0-9_.-]{3,80}',username):raise SystemExit('Invalid administrator username.')
    password=os.getenv('RISKGUARD_NEW_ORG_ADMIN_PASSWORD','')
    if len(password)<12:raise SystemExit('Set RISKGUARD_NEW_ORG_ADMIN_PASSWORD with at least 12 characters.')
    organisation_id=str(uuid4())
    with Session.begin() as session:
        if session.scalar(select(Organisation).where(Organisation.slug==slug)):raise SystemExit('Organisation slug already exists.')
        if session.scalar(select(User).where(User.username==username)):raise SystemExit('Administrator username already exists.')
        seed(session,organisation_id,slug,name)
        user=User(organisation_id=organisation_id,username=username,display_name='Administrator',role='ADMIN',password_hash=hash_password(password))
        session.add(user);session.flush()
        audit(session,'provisioning','CREATE_ORGANISATION',organisation_id,{'slug':slug,'name':name,'admin':username})
    print(f'Organisation created: {slug} ({organisation_id}). Password is not printed.')

if __name__=='__main__':main()
