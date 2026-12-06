"""Sign-in, sign-out, the account page, and the rule that hosts sign in.

Registered from app.py with ``register_account_routes``.
"""
from __future__ import annotations

import os
import secrets
from datetime import timedelta
from typing import Callable, Optional

from flask import (abort, flash, redirect, render_template, request, send_from_directory,
                   session, url_for)

from contents.accounts import dashboard, google_auth, migration, store, usage
from contents.accounts import session as account_session

# Starting a game needs a signed-in host (players joining from phones do not sign in).
HOST_ENDPOINTS = {
    'create_room', 'fastest_create_room', 'hex_create_room',
    'survival_create_room', 'ladder_create_room', 'photowall_create_room',
}


def _safe_next(target: Optional[str]) -> str:
    """Only ever send people back to a page on this site."""
    if target and target.startswith('/') and not target.startswith('//') and '\\' not in target:
        return target
    return ''


def _redirect_uri() -> str:
    base = (os.environ.get('PUBLIC_BASE_URL') or '').rstrip('/')
    if not base:
        scheme = 'https' if account_session.on_cloud_run() else request.scheme
        base = f"{scheme}://{request.host}"
    return base + url_for('auth_google_callback')


def register_account_routes(app, admin_setup, question_bank, category_manager,
                            reported_question_manager,
                            request_sync: Optional[Callable[[str], object]] = None):
    app.permanent_session_lifetime = timedelta(days=30)

    def _signin_available() -> bool:
        return google_auth.is_configured() or account_session.local_signin_allowed(request.remote_addr)

    @app.context_processor
    def _inject_account():
        return {'account': account_session.current_account(), 'signin_available': _signin_available()}

    @app.before_request
    def _admin_is_the_admin_account():
        """On the live site the admin flag is only honoured for a signed-in admin
        Google account. This ends sessions from the old password login, and
        admin access of an account that is no longer the admin."""
        if session.get('admin_authenticated') and account_session.on_cloud_run():
            account = account_session.current_account()
            if not account or not google_auth.is_admin_email(account.get('email')):
                session.pop('admin_authenticated', None)
        return None

    @app.before_request
    def _hosts_sign_in():
        if (request.endpoint in HOST_ENDPOINTS and account_session.signin_required()
                and not account_session.current_account()):
            flash('Sign in with Google to host a game. Players joining a game do not need an account.', 'info')
            return redirect(url_for('signin', next=request.path))
        return None

    def _finish(identity, is_admin):
        account_session.sign_in(session, identity, is_admin)
        admin_setup.record_stat('logins')
        admin_setup.log_event(f"{'Admin' if is_admin else 'User'} signed in", level='SUCCESS', category='AUTH')
        if is_admin:
            _move_legacy_counts(identity['id'])
        target = _safe_next(session.pop('signin_next', None))
        return redirect(target or url_for('index'))

    def _move_legacy_counts(account_id):
        """First admin sign-in: take over the old shared play counts, then (on the
        live server only) clear them from the data files and sync."""
        summary = migration.claim_legacy_usage(account_id)
        if summary:
            admin_setup.log_event(
                f"Moved {summary['plays']} plays of {summary['questions']} questions into the admin account",
                level='SUCCESS', category='CONTENT')
        if account_session.on_cloud_run():
            try:
                changed = migration.strip_use_counts()
            except Exception as exc:
                changed = 0
                admin_setup.log_event(f"Could not clear old play counts from the data files: {exc}",
                                      level='ERROR', category='CONTENT')
            if changed:
                question_bank.load_questions()
                admin_setup.log_event(f"Cleared old play counts from {changed} data files",
                                      level='SUCCESS', category='CONTENT')
                if request_sync:
                    request_sync('play counts moved into accounts')

    @app.route('/signin')
    def signin():
        target = _safe_next(request.args.get('next'))
        if account_session.current_account():
            return redirect(target or url_for('account_page'))
        if target:
            session['signin_next'] = target
        return render_template('signin.html',
                               google_ready=google_auth.is_configured(),
                               local_ready=account_session.local_signin_allowed(request.remote_addr))

    @app.route('/auth/google')
    def auth_google():
        if not google_auth.is_configured():
            flash('Google sign-in is not set up on this server yet.', 'error')
            return redirect(url_for('signin'))
        session['oauth_state'] = secrets.token_urlsafe(24)
        session['oauth_nonce'] = secrets.token_urlsafe(24)
        return redirect(google_auth.authorisation_url(_redirect_uri(), session['oauth_state'],
                                                      session['oauth_nonce']))

    @app.route('/auth/google/callback')
    def auth_google_callback():
        state = session.pop('oauth_state', None)
        nonce = session.pop('oauth_nonce', None)
        code = request.args.get('code')
        if request.args.get('error') or not code:
            flash('Sign-in was cancelled.', 'info')
            return redirect(url_for('signin'))
        if not state or not secrets.compare_digest(str(state), str(request.args.get('state') or '')):
            flash('The sign-in could not be verified. Please try again.', 'error')
            return redirect(url_for('signin'))
        try:
            identity = google_auth.exchange_code(code, _redirect_uri(), nonce)
        except google_auth.SignInError as exc:
            admin_setup.record_stat('failed_logins')
            admin_setup.log_event("Failed Google sign-in", level='WARNING', category='AUTH')
            flash(str(exc), 'error')
            return redirect(url_for('signin'))
        return _finish(identity, google_auth.is_admin_email(identity['email']))

    @app.route('/auth/local', methods=['POST'])
    def auth_local():
        """Local test sign-in: this computer only, never on the live site."""
        if not account_session.local_signin_allowed(request.remote_addr):
            abort(404)
        name = (request.form.get('name') or '').strip()[:40] or 'Local tester'
        identity = {'id': account_session.LOCAL_ACCOUNT_ID, 'email': 'local@localhost',
                    'name': name, 'picture': '', 'locale': ''}
        return _finish(identity, True)

    @app.route('/signout', methods=['POST'])
    def signout():
        account_session.sign_out(session)
        flash('You have been signed out.', 'success')
        return redirect(url_for('index'))

    @app.route('/account')
    def account_page():
        account = account_session.current_account()
        if not account:
            return redirect(url_for('signin', next=url_for('account_page')))
        backend = store.get_backend()
        try:
            profile = backend.get_profile(account['id']) or {}
        except Exception:
            profile = {}
        counts = usage.counts(account['id'])

        question_bank.load_questions()

        def category_name(category_id):
            category = category_manager.get_category(category_id)
            return (category or {}).get('name') if isinstance(category, dict) else None

        questions = dashboard.bank_usage(question_bank.questions.values(), counts, category_name)
        from questionmanagement.photo_cards import get_store as photo_store
        cards_store = photo_store()
        cards_store.load_questions()
        playable = [card for card in cards_store.questions.values() if cards_store.image_path(card['id'])]
        photos = dashboard.bank_usage(playable, counts, cards_store.category_name)

        reported_question_manager.load_reports()
        reports = []
        for entry in reversed(profile.get('reports') or []):
            report = reported_question_manager.get_report(entry.get('report_id'))
            reports.append(dict(entry, status=(report or {}).get('status', 'closed')))

        accounts = []
        if session.get('admin_authenticated'):
            try:
                for other in backend.list_profiles():
                    other_counts = usage.counts(other.get('id'))
                    accounts.append({
                        'name': other.get('name'), 'email': other.get('email'), 'role': other.get('role'),
                        'last_login_at': other.get('last_login_at'), 'games_hosted': other.get('games_hosted', 0),
                        'played': len(other_counts), 'plays': sum(other_counts.values()),
                    })
            except Exception:
                accounts = []
            accounts.sort(key=lambda a: a.get('last_login_at') or '', reverse=True)

        return render_template('account.html', profile=profile, questions=questions, photos=photos,
                               reports=reports[:50], accounts=accounts)

    # ---- Install as an app -------------------------------------------------
    @app.route('/sw.js')
    def service_worker():
        """Served from the site root so it may cover every page."""
        response = send_from_directory(os.path.join(app.root_path, 'static', 'js'), 'sw.js',
                                       mimetype='application/javascript')
        response.headers['Cache-Control'] = 'no-cache'
        response.headers['Service-Worker-Allowed'] = '/'
        return response

    @app.route('/offline')
    def offline_page():
        return render_template('offline.html')
