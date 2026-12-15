"""Run the real system/app.py without Streamlit installed.

A recording stand-in for the parts of the Streamlit and Altair APIs that app.py uses. Each call to
`run_app` executes app.py from top to bottom, exactly like one Streamlit script run: widget values
come from `values` (by key, else label), buttons in `clicks` return True, and session state persists
between runs on the same AppSession. Rendered text is collected so tests can check what managers see.
Real-browser rendering still has to be checked with `streamlit run` on a machine with Streamlit.
"""
from __future__ import annotations

import os
import runpy
import sys
import types
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / 'system' / 'app.py'


class StopRun(Exception):
    pass


class RerunRequested(Exception):
    pass


class SessionState(dict):
    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as error:
            raise AttributeError(name) from error

    def __setattr__(self, name, value):
        self[name] = value


class _Chart:
    """Altair stand-in: every method returns a chart so call chains work."""

    def __init__(self, *args, **kwargs):
        pass

    def __getattr__(self, name):
        return lambda *a, **k: self

    def __add__(self, other):
        return self

    __or__ = __and__ = __add__


def fake_altair():
    module = types.ModuleType('altair')
    for name in ('Chart', 'X', 'Y', 'Axis', 'Color', 'Legend', 'Scale', 'Text', 'Theta', 'Tooltip',
                 'OverlayMarkDef', 'value', 'condition', 'layer', 'vconcat', 'hconcat', 'Size', 'Order'):
        setattr(module, name, _Chart)
    return module


class Recorder:
    """The `streamlit` module stand-in for one app session."""

    def __init__(self, session):
        self._s = session
        self.sidebar = self
        self.session_state = session.state
        self.query_params = session.query

    # decorators
    def cache_data(self, func=None, **kwargs):
        return func if func else (lambda f: f)

    def cache_resource(self, func=None, **kwargs):
        if func is None:
            return lambda f: self.cache_resource(f)
        cache = {}

        def wrapper(*args):
            if args not in cache:
                cache[args] = func(*args)
            return cache[args]
        wrapper.clear = cache.clear
        return wrapper

    def fragment(self, func=None, **kwargs):
        return func if func else (lambda f: f)

    # layout and containers
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def _record(self, kind, *parts):
        self._s.output.append((kind, ' '.join(str(p) for p in parts if p is not None)))

    def columns(self, spec, **kwargs):
        return [self] * (spec if isinstance(spec, int) else len(spec))

    def tabs(self, labels):
        for label in labels:
            self._record('tab', label)
        return [self] * len(labels)

    def expander(self, label, *args, **kwargs):
        self._record('expander', label)
        return self

    def container(self, *args, **kwargs):
        return self

    def form(self, *args, **kwargs):
        return self

    def status(self, label='', **kwargs):
        self._record('status', label)
        return self

    def spinner(self, *args, **kwargs):
        return self

    def empty(self):
        return self

    def update(self, **kwargs):
        pass

    # output
    def __getattr__(self, name):
        if name in ('markdown', 'html', 'caption', 'info', 'warning', 'error', 'success', 'subheader', 'header',
                    'title', 'write', 'text', 'code', 'divider', 'metric', 'dataframe', 'table', 'altair_chart',
                    'set_page_config', 'download_button', 'image', 'progress', 'json', 'link_button',
                    'plotly_chart', 'line_chart', 'bar_chart', 'toast'):
            return lambda *a, **k: self._record(name, *[x for x in a if isinstance(x, str)])
        raise AttributeError(f'streamlit stand-in has no {name}')

    # widgets
    def _value(self, key, label, default):
        lookup = key if key is not None else label
        self._s.widgets.append(lookup)
        if lookup in self._s.values:
            value = self._s.values[lookup]
        elif key is not None and key in self.session_state:
            value = self.session_state[key]
        else:
            value = default
        if key is not None:
            self.session_state[key] = value
        return value

    def selectbox(self, label, options, index=0, key=None, format_func=str, **kwargs):
        options = list(options)
        default = options[index] if options and index is not None else None
        value = self._value(key, label, default)
        if options and value not in options:
            raise AssertionError(f'{value!r} is not an option of {key or label}')
        self._record('selectbox', label, *[format_func(o) for o in options])
        return value

    def radio(self, label, options, index=0, key=None, format_func=str, **kwargs):
        return self.selectbox(label, options, index=index, key=key, format_func=format_func)

    def multiselect(self, label, options, default=None, key=None, **kwargs):
        return self._value(key, label, default or [])

    def checkbox(self, label, value=False, key=None, **kwargs):
        self._record('checkbox', label)
        return self._value(key, label, value)

    def toggle(self, label, value=False, key=None, **kwargs):
        return self._value(key, label, value)

    def text_input(self, label, value='', key=None, **kwargs):
        return self._value(key, label, value)

    def text_area(self, label, value='', key=None, **kwargs):
        return self._value(key, label, value)

    def number_input(self, label, min_value=None, max_value=None, value=None, key=None, **kwargs):
        return self._value(key, label, value if value is not None else min_value)

    def date_input(self, label, value=None, key=None, **kwargs):
        return self._value(key, label, value)

    def slider(self, label, min_value=None, max_value=None, value=None, step=None, key=None, **kwargs):
        return self._value(key, label, value if value is not None else min_value)

    def select_slider(self, label, options=(), value=None, key=None, **kwargs):
        return self._value(key, label, value if value is not None else list(options)[0])

    def button(self, label, key=None, disabled=False, **kwargs):
        lookup = key if key is not None else label
        self._s.widgets.append(lookup)
        self._record('button', label, '(disabled)' if disabled else '')
        return lookup in self._s.clicks and not disabled

    form_submit_button = button

    def chat_message(self, name, **kwargs):
        self._record('chat_message', name)
        return self

    def chat_input(self, placeholder='', key=None, **kwargs):
        lookup = key if key is not None else placeholder
        self._s.widgets.append(lookup)
        return self._s.values.get(lookup)  # like Streamlit: a submitted message is returned once, never stored

    def stop(self):
        raise StopRun()

    def rerun(self):
        raise RerunRequested()


class FakeCookieController:
    def __init__(self, key='cookies'):
        self.key = key
        self.session = sys.modules['streamlit']._s
        self.cookies = self.session.cookies
        self.session.state.setdefault(key, {})
        self.session.state.setdefault(f'{key}__ready', False)
        self.pending_change = False
        ready_key = f'{key}__ready'
        if not self.session.state[ready_key]:
            self.session.state[ready_key] = True
            sys.modules['streamlit'].rerun()

    def get(self, name):
        return self.cookies.get(name)

    def set(self, name, value, **kwargs):
        self.cookies[name] = value
        self.pending_change = True

    def remove(self, name, **kwargs):
        self.cookies.pop(name, None)
        self.pending_change = True

    def refresh(self):
        if self.pending_change:
            self.pending_change = False
            sys.modules['streamlit'].rerun()


class AppSession:
    """One browser session: session state and query parameters survive between script runs."""

    def __init__(self, query=None, cookies=None):
        self.state = SessionState()
        self.query = dict(query or {})
        self.cookies = dict(cookies or {})
        self.values, self.clicks, self.output, self.widgets = {}, set(), [], []

    def text(self):
        return '\n'.join(text for _, text in self.output)


@contextmanager
def _patched(session, env, workdir):
    env = {'CITYSIGNAL_SEND_EMAILS': 'off', **env}  # the app under test never sends real email
    saved_modules = {name: sys.modules.get(name)
                     for name in ('streamlit', 'altair', 'streamlit_cookies_controller')}
    saved_env = {k: os.environ.get(k) for k in env}
    saved_cwd, saved_path = os.getcwd(), list(sys.path)
    for cached in ('ml_monitoring_page', 'ml_monitoring', 'ml_scheduler'):
        sys.modules.pop(cached, None)  # imported with `import streamlit`; reload against this session
    sys.modules['streamlit'] = Recorder(session)
    sys.modules['altair'] = fake_altair()
    cookies_module = types.ModuleType('streamlit_cookies_controller')
    cookies_module.CookieController = FakeCookieController
    sys.modules['streamlit_cookies_controller'] = cookies_module
    os.environ.update(env)
    os.chdir(workdir)
    sys.path.insert(0, str(APP.parent))
    try:
        yield
    finally:
        for name, module in saved_modules.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
        for key, value in saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        os.chdir(saved_cwd)
        sys.path[:] = saved_path


def run_app(session, page, workdir, action_db, data_root, values=None, clicks=(), follow_reruns=True,
            seed_auth=True):
    """Execute app.py once (and again after st.rerun(), as Streamlit would). Returns 'done', 'stopped' or
    'rerun' (when follow_reruns is False)."""
    # Never reach the user's real Gmail settings: no gmail.env, no token, no authorised managers.
    env = {'CITYSIGNAL_ACTION_DB': str(action_db), 'CITYSIGNAL_DATA_ROOT': str(data_root),
           'CIVICPULSE_DATA_DIR': str(data_root),
           'CITYSIGNAL_DB': str(Path(workdir) / 'citysignal.db'),
           'CITYSIGNAL_LEGACY_PROTOTYPE_DB': str(Path(workdir) / 'missing-prototype.db'),
           'CITYSIGNAL_AGENT_BUS': 'off', 'CITYSIGNAL_AGENT_AUTOSTART': 'off',
           'CITYSIGNAL_GMAIL_ENV': str(Path(workdir) / 'no-gmail.env'), 'CITYSIGNAL_MANAGER_EMAILS': '',
           'CITYSIGNAL_GMAIL_CLIENT_SECRET': '', 'CITYSIGNAL_GMAIL_TOKEN': str(Path(workdir) / 'no-token.json')}
    session.values = {**({'Navigate': page} if page else {}), **(values or {})}
    # Everyone signs in before any page opens. The old "Reviewing as" keys now say who is signed in; otherwise the
    # session keeps whoever is signed in, or signs in Aya (strategic manager, administrator).
    picked = [session.values.pop(k) for k in ('dc_reviewer', 'at_reviewer', 'sim_reviewer', 'Reviewing as')
              if k in session.values]
    if picked or (seed_auth and 'cs_auth_user' not in session.state and not session.cookies):
        session.state['cs_auth_user'] = picked[0] if picked else 'Aya'
        session.state.setdefault('citysignal_auth_cookies', {})
        session.state['citysignal_auth_cookies__ready'] = True
    session.clicks = set(clicks)
    for attempt in range(3):
        session.output, session.widgets = [], []
        try:
            with _patched(session, env, workdir):
                runpy.run_path(str(APP), run_name='__main__')
            return 'done'
        except StopRun:
            return 'stopped'
        except RerunRequested:
            if not follow_reruns:
                return 'rerun'
            # Like Streamlit: a click is consumed by the run that saw it, and widget values now come
            # from session state (which the app may have cleared), not from the user's earlier input.
            session.clicks = set()
            # The sidebar follows the page the app asked for (query parameter), as in Streamlit, where an
            # unkeyed radio whose default changes is drawn as a new widget.
            session.values = {}
    raise AssertionError('app.py kept asking to rerun')
