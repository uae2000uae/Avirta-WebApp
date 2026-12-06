"""Accounts: Google sign-in and one private data store per account.

    store.py        where account data lives (Firestore on Cloud Run, JSON files locally)
    usage.py        each account's question play counts
    google_auth.py  the Google sign-in exchange
    session.py      who is signed in on this browser
    migration.py    one-time move of the old shared counts into the admin account
    dashboard.py    figures for the account page
    routes.py       sign-in, sign-out and the account page
"""
