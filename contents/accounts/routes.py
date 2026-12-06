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

from contents.accounts import (dashboard, google_auth, host_settings, migration, site_settings, store,
                               usage, user_requests)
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
    host_settings.configure(lambda: admin_setup.game_settings)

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
        # The first admin to use the site takes the game settings into their
        # account (once; see site_settings.py). Signing in again is not needed.
        if session.get('admin_authenticated') and not site_settings.owner_id():
            if site_settings.adopt(account_session.current_account_id(), admin_setup.game_settings):
                admin_setup.settings_from_account = True
                admin_setup.log_event("Game settings moved into the admin account",
                                      level='SUCCESS', category='SYSTEM')
        if site_settings.owner_id():
            admin_setup.catch_up_with_account()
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

    def _profile(account):
        try:
            return store.get_backend().get_profile(account['id']) or {}
        except Exception:
            return {}

    def _bank_usage(account):
        """The question bank and the photo cards compared with what this account played."""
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
        return questions, photos

    def _my_reports(profile):
        """The questions reported from this account's games, newest first, with
        the question's text and what the admin decided."""
        reported_question_manager.load_reports()
        rows = []
        for entry in reversed(profile.get('reports') or []):
            report = reported_question_manager.get_report(entry.get('report_id')) or {}
            question = question_bank.questions.get(entry.get('question_id'))
            if not question:                                  # photo cards (ids P#######)
                from questionmanagement.photo_cards import get_store as photo_store
                question = photo_store().get_card(entry.get('question_id'))
            rows.append(dict(entry, status=report.get('status', 'closed'),
                             text=(question or {}).get('question') or ''))
        return rows[:50]

    def _categories():
        """[(id, name)] of the categories that have questions, by name."""
        rows = []
        try:
            question_bank.load_questions()
            for category_id, question_ids in question_bank.categories.items():
                if question_ids:
                    category = category_manager.get_category(category_id)
                    name = (category or {}).get('name') if isinstance(category, dict) else None
                    rows.append((str(category_id), name or str(category_id).replace('_', ' ').title()))
        except Exception:
            rows = []
        return sorted(rows, key=lambda row: row[1])

    @app.route('/account')
    def account_page():
        account = account_session.current_account()
        if not account:
            return redirect(url_for('signin', next=url_for('account_page')))
        profile = _profile(account)
        accounts = []
        if session.get('admin_authenticated'):
            try:
                for other in store.get_backend().list_profiles():
                    other_counts = usage.counts(other.get('id'))
                    accounts.append({
                        'name': other.get('name'), 'email': other.get('email'), 'role': other.get('role'),
                        'last_login_at': other.get('last_login_at'), 'games_hosted': other.get('games_hosted', 0),
                        'played': len(other_counts), 'plays': sum(other_counts.values()),
                    })
            except Exception:
                accounts = []
            accounts.sort(key=lambda a: a.get('last_login_at') or '', reverse=True)
        return render_template('account.html', profile=profile, accounts=accounts)

    # ---- Settings for every signed-in user -----------------------------------
    def _signed_in_or_redirect():
        account = account_session.current_account()
        return account, (None if account else redirect(url_for('signin', next=url_for('settings_page'))))

    def _owns_site_settings(account):
        return bool(account) and account['id'] == site_settings.owner_id()

    @app.route('/settings')
    def settings_page():
        account, leave = _signed_in_or_redirect()
        if leave:
            return leave
        profile = _profile(account)
        questions, photos = _bank_usage(account)
        try:
            requests_made = user_requests.mine(account['id'])
        except Exception:
            requests_made = []
        return render_template(
            'settings.html', profile=profile, questions=questions, photos=photos,
            reports=_my_reports(profile), requests_made=requests_made,
            request_statuses=user_requests.STATUSES, categories=_categories(),
            game=host_settings.everything(account['id']),
            owns_site_settings=_owns_site_settings(account),
            limits={'subject': user_requests.MAX_SUBJECT, 'details': user_requests.MAX_DETAILS,
                    'open': user_requests.MAX_OPEN})

    @app.route('/settings/game', methods=['POST'])
    def settings_game():
        account, leave = _signed_in_or_redirect()
        if leave:
            return leave
        if _owns_site_settings(account):
            # This account's settings are the site's. They are saved one value
            # at a time through AdminSetup, so the rest of the site settings
            # (the AI configuration) stays exactly as it is.
            if not session.get('admin_authenticated'):
                abort(403)
            wanted = host_settings.site_values({name: request.form.get(name) for name in host_settings.KEYS})
            saved = all([admin_setup.update_game_setting(name, value) for name, value in wanted.items()
                         if admin_setup.game_settings.get(name) != value])
            if saved:
                flash('The game settings were saved. They are the standard for every host.', 'success')
            else:
                flash('Some settings could not be saved. Please try again.', 'error')
            return redirect(url_for('settings_page'))
        try:
            if request.form.get('action') == 'reset':
                host_settings.reset(account['id'])
                flash('Your games now use the standard settings.', 'success')
            else:
                host_settings.save(account['id'], {name: request.form.get(name) for name in host_settings.KEYS})
                flash('Your game settings were saved. Your games use them from now on.', 'success')
        except Exception:
            flash('Your settings could not be saved. Please try again.', 'error')
        return redirect(url_for('settings_page'))

    @app.route('/settings/requests', methods=['POST'])
    def settings_request_add():
        account, leave = _signed_in_or_redirect()
        if leave:
            return leave
        category_id = (request.form.get('category_id') or '').strip()
        names = dict(_categories())
        if category_id and category_id not in names:
            category_id = ''
        try:
            ok, message = user_requests.add(
                account, request.form.get('kind') or '', request.form.get('subject'),
                request.form.get('details'), category_id, names.get(category_id, ''))
        except Exception:
            ok, message = False, 'Your request could not be sent. Please try again.'
        if ok:
            admin_setup.record_stat('user_requests')
            admin_setup.log_event("A user sent a request", category='CONTENT')   # no names or text: logs are synced
        flash(message, 'success' if ok else 'error')
        return redirect(url_for('settings_page') + '#requests')

    @app.route('/settings/requests/<request_id>/withdraw', methods=['POST'])
    def settings_request_withdraw(request_id):
        account, leave = _signed_in_or_redirect()
        if leave:
            return leave
        try:
            ok = user_requests.withdraw(account['id'], request_id)
        except Exception:
            ok = False
        flash('Your request was withdrawn.' if ok else 'That request could not be withdrawn.',
              'success' if ok else 'error')
        return redirect(url_for('settings_page') + '#requests')

    # ---- The admin's side of user requests -----------------------------------
    @app.context_processor
    def _inject_open_requests():
        def open_user_requests():
            return user_requests.open_count() if session.get('admin_authenticated') else 0
        return {'open_user_requests': open_user_requests}

    @app.route('/admin/requests')
    def admin_user_requests():
        if not session.get('admin_authenticated'):
            return redirect(url_for('signin', next=url_for('admin_user_requests')))
        status = request.args.get('status', 'open')
        if status not in user_requests.STATUSES:
            status = ''
        try:
            rows = user_requests.everyone(status or None)
            emails = {p.get('id'): p.get('email') for p in store.get_backend().list_profiles()}
        except Exception:
            rows, emails = [], {}
            flash('The requests could not be read. Please try again.', 'error')
        return render_template('user_requests.html', rows=rows, emails=emails, status=status,
                               statuses=user_requests.STATUSES, admin_statuses=user_requests.ADMIN_STATUSES,
                               reply_limit=user_requests.MAX_REPLY)

    @app.route('/admin/requests/<request_id>', methods=['POST'])
    def admin_user_request_answer(request_id):
        if not session.get('admin_authenticated'):
            abort(403)
        try:
            ok = user_requests.answer(request_id, request.form.get('status') or '', request.form.get('reply'))
        except Exception:
            ok = False
        flash('The request was updated.' if ok else 'The request could not be updated.',
              'success' if ok else 'error')
        return redirect(url_for('admin_user_requests', status=request.form.get('back') or 'open'))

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
